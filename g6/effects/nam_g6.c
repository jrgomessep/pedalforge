/* A NAM A2 Lite capture as a G6 effect.
 *
 * Network: nam_kernel_pedal.h, the kernel of the G3 (g3/nam/build_nam.py), run as two blocks of 8 samples: the shape
 * that has already run on real pedals. The weights are in .const and are copied, with a check sum, to work memory.
 *
 * inst[2]   small state, shared by the handlers and the audio code (stock effects use up to 92 bytes)
 * inst[3]   work memory: {start, end, size}, as the stock DELAY reads it. Checked on every block: too little of it
 *           and the network never starts.
 *
 * Knobs: Input 50 = unity (squared below, up to 2x above), Mix, Level 100 = the network's output, and CPU?, a meter:
 * the sound drops to half while the network's share of the DSP time, in %, is at or above the knob (0 = meter off).
 *
 * Off: the pedal goes on calling the audio code, so the effect itself has to hand on the dry sound, as the stock
 * effects do: their on/off handler reads row 0. The network fades out and then no longer runs.
 *
 * Fuse: the time stamp counter gives the time of our code and the time between calls. TRIP blocks in a row above 3/4
 * and the network stops until the effect is loaded or switched again. Stopped (fuse, no memory, bad weights) = the
 * dry sound at a quarter of the volume, so that the user can tell it from the meter.
 *
 * With READER defined this is NAM LOADER instead (LITE too: NAM LITE, one block of the chain and fewer knobs): no weights inside,
 * a Model knob, no CPU?, and tone knobs after the network: 50 = its own sound, bit for bit. The capture is the
 * file PNAM<Model>.ZD2 (g6/nam_file.py), read from the copy of its files that the pedal keeps in memory:
 *   +0 1 = ready   +4 files   +8 bytes used   +0x10 rows of 28 bytes: name 16, position, size, mark (bit 0 = not valid)
 *   +0x6D70 the files, one after the other: positions are not aligned
 * Only read, a little per block, and with no call to the firmware, whose own function waits for the ARM. The firmware
 * invalidates the cache after it rebuilds the table; whatever is still old or half written fails the sums and is
 * tried again. No capture = the dry sound at full volume.
 */
#include <c6x.h>
typedef unsigned int u32;
#include "nam_kernel_pedal.h"
#include "nam_weights_g6.h"                       /* weights and LABEL, from build_nam.py */
#include "pftable.h"

#define FRAMES 16u
#define READY 0x50464E41u
#define WARM 8192u                                /* samples of silence through the network after a start, ~190 ms */
#define CLEAR 512u                                /* floats cleared per block */
#define TRIP 64u                                  /* ~23 ms */
#define WINDOW 1024u                              /* blocks per measurement, ~0.37 s */
#define NAM_HISTORY (sizeof(((NamState *)0)->history) / sizeof(float))

#ifdef LITE                                       /* the pedal may have all these effects loaded */
#define PfNam PfLite
#define Dll_PfNam Dll_PfLite
#define Fx_PfNam Fx_PfLite
#define Fx_PfNam_edit Fx_PfLite_edit
#define Fx_PfNam_init Fx_PfLite_init
#define Fx_PfNam_onoff Fx_PfLite_onoff
#define Fx_PfNam_text Fx_PfLite_text
#define KNOBS 4u
#elif defined READER
#define PfNam PfRead
#define Dll_PfNam Dll_PfRead
#define Fx_PfNam Fx_PfRead
#define Fx_PfNam_edit Fx_PfRead_edit
#define Fx_PfNam_init Fx_PfRead_init
#define Fx_PfNam_onoff Fx_PfRead_onoff
#define Fx_PfNam_text Fx_PfRead_text
#define KNOBS 7u
#else
#define KNOBS 4u
#endif

#ifdef READER
#include "nam_eq_g6.h"                           /* nam_eq, one row per knob value: from build_nam.py */
#ifndef FILES
#define FILES 0xC1200000u                         /* firmware 2.00 */
#endif
#define FILE_DATA 0x6D70u
#define MAX_FILES 1000u
#define MAX_USED 11506320u
#define ROWS 16u                                  /* rows looked at per block */
#define CHUNK 256u                                /* weights copied per block */
#define RETRY 2048u                               /* blocks between two searches, ~0.75 s */
#define CAP_NAME 24u
#define SHOWN 8u                                  /* letters of the name on the screen */
#define CAP_HEAD 40u
#define CAP_SIZE (CAP_HEAD + 4u * NAM_NWEIGHTS)
#endif

enum { COPY, FIND, LOAD, WAIT, WIPE, RUN, STOPPED };
typedef struct {
    u32 ready, restart, on, input, mix, level, meter, model, bass, middle, treble;         /* written by the handlers */
} knobs_t;
typedef struct {                                                 /* work memory, after the network */
    u32 phase, clear, warm;
    float mix, in_g, out_g;
    u32 last, over, blocks, cost, period, avg_cost, avg_period;
    u32 model, at, sum, sum2, good, good2, wait;                              /* READER: the capture loaded or being loaded */
    const unsigned char *file;
#ifdef READER
    float eq[6], aim[6], s[4];                                   /* tone: numbers in use, where they head, filter memories */
#endif
} run_t;
typedef u32 (*get_param_t)(u32 object, u32 row);                  /* ctx[40] */
#define NET_BYTES ((sizeof(NamState) + 7u) & ~7u)
#define NEED (NET_BYTES + sizeof(run_t))

static void scale(float *restrict bus, float g)
{
    u32 i;
    for (i = 0; i < 2u * FRAMES; i++)
        bus[i] *= g;
}

#ifdef READER
#define DIGITS(n) ((0x30u + (n) / 10u) | (0x30u + (n) % 10u) << 8)

/* The file of row e, if it is the capture with these digits; else 0. */
static const unsigned char *capture(const volatile u32 *e, u32 digits, u32 used)
{
    const unsigned char *p;
    u32 at, size;

    if (e[0] != 0x4D414E50u || e[1] != (0x5A2E0000u | digits) || (e[2] & 0xFFFFFFu) != 0x3244u)      /* PNAMnn.ZD2 */
        return 0;
    at = e[4];
    size = e[5];
    if ((e[6] & 1u) || size != CAP_SIZE || at > used || size > used - at)
        return 0;
    p = (const unsigned char *)FILES + FILE_DATA + at;
    if (_mem4_const(p) != 0x4D414E50u || _mem4_const(p + 4) != CAP_SIZE - 8u || _mem4_const(p + 8) != 1u
            || _mem4_const(p + 12) != NAM_NWEIGHTS)
        return 0;
    return p;
}

/* What the Model knob shows: the capture's name, cut to what stock effects show, "7 ---" for a number without one, and NONE
 * for 0, which never has one. Called by the pedal, from where is not known: only reads, and from the end of the table, where files added later are. */
void Fx_PfNam_text(u32 value, char *out)
{
    const volatile u32 *t = (const volatile u32 *)FILES;
    const unsigned char *p = 0;
    u32 n = t[1], used = t[2], i, len = 0;

    if (value == 0u) {
        out[0] = out[2] = 'N';
        out[1] = 'O';
        out[3] = 'E';
        out[4] = 0;
        return;
    }
    if (value <= 99u && t[0] == 1u && n <= MAX_FILES && used <= MAX_USED)
        while (n && !p)
            p = capture(t + 4u + 7u * --n, DIGITS(value), used);
    if (p) {
        for (i = 0; i < SHOWN; i++) {
            u32 c = p[CAP_NAME + i];
            if (c < 0x20u || c > 0x7Eu)
                break;
            out[i] = (char)c;
            if (c != 0x20u)
                len = i + 1u;                     /* no space at the end */
        }
    }
    if (!len) {
        if (value > 99u)
            value = 99u;
        if (value > 9u)
            out[len++] = (char)(0x30u + value / 10u);
        out[len++] = (char)(0x30u + value % 10u);
        out[len++] = ' ';
        for (i = 0; i < 3u; i++)
            out[len++] = '-';
    }
    out[len] = 0;
}

/* The next rows of the table. Returns the next phase. */
static u32 find(run_t *r)
{
    const volatile u32 *t = (const volatile u32 *)FILES;
    u32 n = t[1], used = t[2], i, stop, digits = DIGITS(r->model);

    if (t[0] != 1u || n > MAX_FILES || used > MAX_USED)
        return WAIT;                              /* being rebuilt, or another firmware */
    stop = r->at + ROWS < n ? r->at + ROWS : n;
    for (i = r->at; i < stop; i++) {
        const unsigned char *p = capture(t + 4u + 7u * i, digits, used);
        if (!p)
            continue;
        r->file = p;
        r->good = _mem4_const(p + 16);            /* now: later another capture may have moved to this place */
        r->good2 = _mem4_const(p + 20);
        r->at = r->sum = r->sum2 = 0;
        return LOAD;
    }
    r->at = stop;
    return stop < n ? FIND : WAIT;
}

/* The next weights. Returns the next phase. */
static u32 load(run_t *r, u32 *restrict dst)
{
    const unsigned char *restrict src = r->file + CAP_HEAD;
    u32 i, sum = r->sum, sum2 = r->sum2, stop = r->at + CHUNK < NAM_NWEIGHTS ? r->at + CHUNK : NAM_NWEIGHTS;

    for (i = r->at; i < stop; i++) {
        u32 v = _mem4_const(src + 4u * i);
        sum += v;
        sum2 += sum;
        dst[i] = v;
    }
    r->at = stop;
    r->sum = sum;
    r->sum2 = sum2;
    if (stop < NAM_NWEIGHTS)
        return LOAD;
    return sum == r->good && sum2 == r->good2 ? WIPE : WAIT;
}
#else
static u32 copy_weights(u32 *restrict dst)
{
    u32 i, sum = 0;
    for (i = 0; i < NAM_NWEIGHTS; i++) {
        u32 v = nam_g6_weights[i];
        sum += v ^ i;
        dst[i] = v;
    }
    return sum == nam_g6_sum;
}
#endif

#ifdef READER
/* The row of nam_eq for each knob: bass {gain - 1, pole}, middle {(gain - 1) * damping, a1}, treble {gain - 1, pole}. */
static void tone_wanted(volatile knobs_t *k, float *restrict w)
{
    w[0] = nam_eq[k->bass][0];
    w[1] = nam_eq[k->bass][1];
    w[2] = nam_eq[k->middle][2];
    w[3] = nam_eq[k->middle][3];
    w[4] = nam_eq[k->treble][4];
    w[5] = nam_eq[k->treble][5];
}

/* Two shelves and a bell (trapezoidal filters: steady while the numbers move). A gain of 1 adds zero.
 * The numbers move on every sample: one step per block is heard as a click on low notes. */
static void tone(volatile knobs_t *k, run_t *r, float *restrict v)
{
    float w[6], g[6], s0 = r->s[0], s1 = r->s[1], s2 = r->s[2], s3 = r->s[3];
    float gb, pb, gm, a1, gt, pt;
    u32 i;

    tone_wanted(k, w);
    for (i = 0; i < 6u; i++) {                    /* smoothed twice, to start gently; there in ~30 ms, and then exactly there */
        float d = w[i] - r->aim[i];
        r->aim[i] = d < 1e-4f && d > -1e-4f ? w[i] : r->aim[i] + 0.12f * d;
        d = r->aim[i] - r->eq[i];
        w[i] = d < 1e-5f && d > -1e-5f ? r->aim[i] : r->eq[i] + 0.12f * d;
        g[i] = (w[i] - r->eq[i]) * (1.0f / FRAMES);
    }
    gb = r->eq[0]; pb = r->eq[1]; gm = r->eq[2]; a1 = r->eq[3]; gt = r->eq[4]; pt = r->eq[5];
    for (i = 0; i < FRAMES; i++) {
        float x = v[i], a2, a3, d, low, v1, v2, v3;
        gb += g[0]; pb += g[1]; gm += g[2]; a1 += g[3]; gt += g[4]; pt += g[5];
        a2 = NAM_EQ_MID * a1;
        a3 = NAM_EQ_MID * a2;
        d = (x - s0) * pb;
        low = d + s0;
        s0 = low + d;
        x += gb * low;
        d = (x - s1) * pt;
        low = d + s1;
        s1 = low + d;
        x += gt * (x - low);
        v3 = x - s3;
        v1 = a1 * s2 + a2 * v3;
        v2 = s3 + a2 * s2 + a3 * v3;
        s2 = 2.0f * v1 - s2;
        s3 = 2.0f * v2 - s3;
        v[i] = x + gm * v1;
    }
    r->s[0] = s0; r->s[1] = s1; r->s[2] = s2; r->s[3] = s3;
    for (i = 0; i < 6u; i++)
        r->eq[i] = w[i];                          /* no rounding left over */
}
#endif

/* 1 = the network ran */
#pragma FUNC_CANNOT_INLINE(play)
static u32 play(volatile knobs_t *k, NamState *net, run_t *r, float *restrict bus)
{
    float wet[FRAMES], in_g = r->in_g, out_g = r->out_g, mix = r->mix;
    float input = 0.02f * (float)k->input, level = 0.01f * (float)k->level, target = 0.01f * (float)k->mix;
    u32 i, b, bad = 0;

    if ((k->mix == 0 || !k->on) && mix < 0.0001f) {
        r->mix = 0.0f;
        return 0;
    }
    if (input < 1.0f)
        input *= input;
    if (r->warm < WARM || k->model != r->model || !k->on)
        target = 0.0f;                            /* the dry sound meanwhile */
    for (b = 0; b < FRAMES; b += 8u) {
        for (i = 0; i < 8u; i++) {
            float x = (bus[b + i] + bus[b + i + FRAMES]) * 0.5f;
            in_g += 0.002f * (input - in_g);
            x *= in_g;
            if (!(x < 1.0f)) x = 1.0f;
            if (!(x > -1.0f)) x = -1.0f;
            net->input[i] = r->warm < WARM ? 0.0f : x;
        }
        nam_block(net, 8);
        for (i = 0; i < 8u; i++) {
            float y = net->output[i];
            bad |= (u32)!(y > -16.0f) | (u32)!(y < 16.0f);      /* NaN too */
            wet[b + i] = y;
        }
    }
    if (bad) {
        r->phase = COPY;
        return 1;
    }
#ifdef READER
    tone(k, r, wet);
#endif
    for (i = 0; i < FRAMES; i++) {
        float y, left = bus[i], right = bus[i + FRAMES];
        out_g += 0.002f * (level - out_g);
        mix += 0.002f * (target - mix);
        y = wet[i] * out_g;
        if (y > 1.0f) y = 1.0f;
        if (y < -1.0f) y = -1.0f;
        bus[i] = left + mix * (y - left);
        bus[i + FRAMES] = right + mix * (y - right);
    }
    r->in_g = in_g;
    r->out_g = out_g;
    r->mix = mix;
    if (r->warm < WARM)
        r->warm += FRAMES;
    return 1;
}

/* The time of this call, the fuse and the meter's average. */
static void measure(run_t *r, u32 start, u32 ran)
{
    u32 cost = TSCL - start, period = start - r->last;

    r->last = start;
    if (!ran || r->warm < 2u * FRAMES) {          /* the first period is not known yet */
        r->over = 0;
        return;
    }
    r->over = cost * 4u > period * 3u ? r->over + 1u : 0u;
    if (r->over >= TRIP)
        r->phase = STOPPED;
    r->cost += cost >> 6;
    r->period += period >> 6;
    if (++r->blocks >= WINDOW) {
        r->avg_cost = r->cost >> 10;
        r->avg_period = r->period >> 10;
        r->blocks = r->cost = r->period = 0;
    }
}

void Fx_PfNam(u32 *inst, u32 *ctx)
{
    float *bus = (float *)ctx[1];
    volatile u32 *port = *(volatile u32 **)ctx[7];
    const volatile u32 *src = (const volatile u32 *)ctx[8];
    volatile knobs_t *k = (volatile knobs_t *)inst[2];
    const volatile u32 *work = (const volatile u32 *)inst[3];
    NamState *net;
    run_t *r;
    u32 i, base, end, stop, start = TSCL, ran = 0;

    for (i = 0; i < FRAMES; i++)
        *port = src[i];
    if (k->ready != READY)                        /* the pedal may call this before init */
        return;
    base = end = 0;
    if (work && !((u32)work & 3u)) {
        base = (work[0] + 7u) & ~7u;
        end = work[1];
    }
    if (!work || !work[0] || end <= base || end - base < NEED) {
        if (k->on)
            scale(bus, 0.25f);
        return;
    }
    net = (NamState *)base;
    r = (run_t *)(base + NET_BYTES);
    if (k->restart) {                             /* work memory holds whatever the last effect left there */
        k->restart = 0;
        r->phase = COPY;
        r->avg_cost = r->avg_period = 0;
    }
#ifdef READER
    if (r->phase < STOPPED && k->model != r->model && (r->phase != RUN || r->mix < 0.001f))
        r->phase = COPY;                          /* another capture; one that plays fades out first */
#endif
    switch (r->phase) {
    case COPY:
        r->clear = r->warm = r->over = r->blocks = r->cost = r->period = 0;
        r->mix = 0.0f;
        r->in_g = r->out_g = 1.0f;
        r->model = k->model;
#ifdef READER
        r->at = r->wait = 0;
        tone_wanted(k, r->eq);
        tone_wanted(k, r->aim);
        for (i = 0; i < 4u; i++)
            r->s[i] = 0.0f;
        r->phase = FIND;
        break;
    case FIND:
        r->phase = find(r);
        break;
    case LOAD:
        r->phase = load(r, (u32 *)net->wram);
        break;
    case WAIT:
        if (++r->wait >= RETRY)
            r->phase = COPY;
        break;
#else
        r->phase = copy_weights((u32 *)net->wram) ? WIPE : STOPPED;
        break;
#endif
    case WIPE:
        if (r->clear > NAM_HISTORY)
            r->clear = 0;
        stop = r->clear + CLEAR < NAM_HISTORY ? r->clear + CLEAR : NAM_HISTORY;
        for (i = r->clear; i < stop; i++)
            net->history[i] = 0.0f;
        r->clear = stop;
        if (stop == NAM_HISTORY) {
            net->pos = 0;
            for (i = 0; i < sizeof(net->lpos) / sizeof(net->lpos[0]); i++)
                net->lpos[i] = 0;
            r->phase = RUN;
        }
        break;
    case RUN:
        ran = play(k, net, r, bus);
        break;
    default:
        if (k->on)
            scale(bus, 0.25f);
    }
    if (ran && k->meter && r->avg_period && r->avg_cost * 100u >= r->avg_period * k->meter)
        scale(bus, 0.5f);
    measure(r, start, ran);
}

static u32 knob(u32 *inst, u32 *ctx, u32 row, u32 max)
{
    u32 v = ((get_param_t)ctx[40])(inst[0], row);
    return v <= max ? v : max;
}

void Fx_PfNam_edit(u32 *inst, u32 *ctx)
{
    volatile knobs_t *k = (volatile knobs_t *)inst[2];

#ifdef READER
    k->model = knob(inst, ctx, 2, 99);
    k->bass = knob(inst, ctx, 3, 100);
#ifdef LITE
    k->middle = 50;
    k->treble = knob(inst, ctx, 4, 100);
    k->input = 50;
    k->mix = 100;
    k->level = knob(inst, ctx, 5, 150);
#else
    k->middle = knob(inst, ctx, 4, 100);
    k->treble = knob(inst, ctx, 5, 100);
    k->input = knob(inst, ctx, 6, 100);
    k->mix = knob(inst, ctx, 7, 100);
    k->level = knob(inst, ctx, 8, 150);
#endif
    k->meter = 0;
#else
    k->input = knob(inst, ctx, 2, 100);
    k->mix = knob(inst, ctx, 3, 100);
    k->level = knob(inst, ctx, 4, 150);
    k->meter = knob(inst, ctx, 5, 100);
    k->model = 0;
#endif
}

void Fx_PfNam_init(u32 *inst, u32 *ctx)
{
    volatile knobs_t *k = (volatile knobs_t *)inst[2];

    TSCL = 0;                                     /* the first write starts the counter; later ones do nothing */
    Fx_PfNam_edit(inst, ctx);
    k->on = knob(inst, ctx, 0, 1);
    k->restart = 1;
    k->ready = READY;
}

/* Coming on starts again, because the history is old by then. Going off fades out. */
void Fx_PfNam_onoff(u32 *inst, u32 *ctx)
{
    volatile knobs_t *k = (volatile knobs_t *)inst[2];

    k->on = knob(inst, ctx, 0, 1);
    if (k->on)
        k->restart = 1;
}

#if KNOBS > 4u                                    /* two blocks of the chain: stock tables end with one more row, never shown */
#define ROWS_ALL (KNOBS + 3u)
#else
#define ROWS_ALL (KNOBS + 2u)
#endif
extern const row_t PfNam[ROWS_ALL];
extern const images_t effectTypeImageInfo;

const row_t PfNam[ROWS_ALL] = {
    { "OnOff", 1, 0, 0, 0, Fx_PfNam_onoff, 0, 0, { 0, 0 }, 0, 0 },
    { LABEL, 0xFFFFFFFF, 0, 1, 0, Fx_PfNam_init, Fx_PfNam, 0, { 0, 0 }, 0, 0 },
#ifdef READER
    { "Model", 99, 1, 99, 0, Fx_PfNam_edit, 0, Fx_PfNam_text, { 0, 0 }, KNOB, 0 },
    { "Bass", 100, 50, 100, 0, Fx_PfNam_edit, 0, 0, { 0, 0 }, KNOB, 0 },
#ifdef LITE
    { "Treble", 100, 50, 100, 0, Fx_PfNam_edit, 0, 0, { 0, 0 }, KNOB, 0 },
    { "Level", 150, 100, 150, 0, Fx_PfNam_edit, 0, 0, { 0, 0 }, KNOB | LAST_KNOB | LAST_ROW, 0 },
#else
    { "Middle", 100, 50, 100, 0, Fx_PfNam_edit, 0, 0, { 0, 0 }, KNOB, 0 },
    { "Treble", 100, 50, 100, 0, Fx_PfNam_edit, 0, 0, { 0, 0 }, KNOB, 0 },
    { "Input", 100, 50, 100, 0, Fx_PfNam_edit, 0, 0, { 0, 0 }, KNOB, 0 },
    { "Mix", 100, 100, 100, 0, Fx_PfNam_edit, 0, 0, { 0, 0 }, KNOB, 0 },
    { "Level", 150, 100, 150, 0, Fx_PfNam_edit, 0, 0, { 0, 0 }, KNOB | LAST_KNOB, 0 },
    { "Dummy", 1, 0, 0, 0, 0, 0, 0, { 0, 0 }, LAST_ROW | 1u, 0 },
#endif
#else
    { "Input", 100, 50, 100, 0, Fx_PfNam_edit, 0, 0, { 0, 0 }, KNOB, 0 },
    { "Mix", 100, 100, 100, 0, Fx_PfNam_edit, 0, 0, { 0, 0 }, KNOB, 0 },
    { "Level", 150, 100, 150, 0, Fx_PfNam_edit, 0, 0, { 0, 0 }, KNOB, 0 },
    { "CPU?", 100, 0, 100, 0, Fx_PfNam_edit, 0, 0, { 0, 0 }, KNOB | LAST_KNOB | LAST_ROW, 0 },
#endif
};
const images_t effectTypeImageInfo = {
    { 24, 30, pic_total }, { 20, 10, pic_category }, { 24, 22, pic_browser }, { 0 }
};

void Dll_PfNam(dll_t *d)
{
    d->rows = ROWS_ALL;
    d->table = PfNam;
    d->images = &effectTypeImageInfo;
}
