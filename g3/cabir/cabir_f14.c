/*
 * cabir_f14.c - CabIR (Phase 14: F11/F13 + 512- or 1024-tap IRs, bank format 2) for the Zoom G3 2.10.
 * Audio routine (p24) for the entry of effect ID 9 (former Bomber), which gets the setup
 * approved on Z-Organ (OnOff, init, knobs; work diary 29/11). Z-Organ goes back to the original.
 * Contract worked out in Phases 1-4 (work diary): p24 takes no arguments, 8 samples per call;
 * slot at 0xC00D7DD8; float audio in place (L 0x11F00140, R 0x11F00160);
 * raw knobs at 0xC00C3728 + slot*44 + 4*k; slot state (L1D, 0xCC bytes
 * zeroed by init on every load) at *(0xC00C8808 + 4*slot); work memory
 * (SDRAM, 441,000 B) at *(0xC00C8820 + 12*slot).
 *
 * Knobs (records reordered by the F7 json; Level flagged as last, +0x24 bit 0x04):
 *   0 IR    : 0 = Marshall G12, 1 = Orange 4x12 V30
 *   1 HPF   : 0 off; 1..10 = 40..315 Hz (12 dB/oct.)
 *   2 LPF   : 10 off; 0..9 = 3..12 kHz (12 dB/oct.)
 *   3 Level : 0..150, 100 = 0 dB, smoothed
 * Mono, 1024 taps: (L+R)/2 -> FIR -> filters -> L and R.
 * On/off: the firmware ramps (16 ms) the slot's coef[0] (effect gain) and coef[1]
 * (dry signal gain); output = effect*coef[0] + dry*coef[1]
 * (the same as THRU does with coef[0]+coef[1]). work diary 28/11.
 * IRs as int16 in the bank (cabir_bank.h, new section at 0xC0108000; work diary 29/11).
 * Bomber and M-Filter go back to the originals. When loading an IR, the code
 * checks the bank magic and the sample sum; if anything doesn't match (section not
 * loaded or corrupted), CabIR passes the dry signal through without processing.
 * Filters (filters.h) next to the code (.cabir_ir). Converted to float in work
 * memory when the effect loads or the IR knob changes.
 */
#include "cabir_bank2.h"
#include "filters.h"

#define NMAX        1024
/* Firmware addresses. The defaults are the G3 (2.10) ones; another firmware passes its own
 * with -D (g5/cabir_g5.py does this for the G5 1.20). */
#ifndef FW_CURRENT_SLOT
#define FW_CURRENT_SLOT 0xC00D7DD8u   /* current slot (B14 + 0x2DC) */
#endif
#ifndef FW_KNOBS
#define FW_KNOBS      0xC00C3728u   /* raw knobs: + slot*44 + 4*k */
#endif
#ifndef FW_COEF
#define FW_COEF       0xC00C87F0u   /* per-slot pointers: + 4*slot */
#endif
#ifndef FW_STATE
#define FW_STATE     0xC00C8808u   /* + 4*slot */
#endif
#ifndef FW_WORK
#define FW_WORK   0xC00C8820u   /* + 12*slot */
#endif
#ifndef FW_BUF_L
#define FW_BUF_L      0x11F00140u   /* in-place float audio, L then R (+0x20) */
#endif

#define MAGIC      0xCAB1F70Eu
#define CURRENT_SLOT  (*(volatile unsigned int *)FW_CURRENT_SLOT)
#define KNOB(s, k)  (*(volatile int *)(FW_KNOBS + (s) * 44u + 4u * (k)))
#define COEF(s)     (*(volatile float **)(FW_COEF + 4u * (s)))
#define STATE(s)   (*(unsigned int **)(FW_STATE + 4u * (s)))
#define WORK(s) (*(float **)(FW_WORK + 12u * (s)))
#define BUF_L       ((float *)FW_BUF_L)
#define BUF_R       ((float *)(FW_BUF_L + 0x20u))

/* state (L1D): [0] magic [1] pos [2] current IR [3] IR valid (1) or not (0) [4] smoothed gain
 *              [5..8] filters: HPF z1 z2, LPF z1 z2 ([9..12] unused)
 * work (SDRAM): h[NMAX] | hist[2*NMAX] */
typedef struct { unsigned int mag, pos, ir, ok; float g, z[8]; } state_t;

static float fir(const float *restrict h, const float *restrict x, int n)
{
    float a0 = 0.0f, a1 = 0.0f, a2 = 0.0f, a3 = 0.0f;
    float a4 = 0.0f, a5 = 0.0f, a6 = 0.0f, a7 = 0.0f;
    int k;
    _nassert(((int)h & 7) == 0);
    #pragma MUST_ITERATE(32, 128, 32)
    for (k = 0; k < n; k += 8) {
        a0 += h[k] * x[k];
        a1 += h[k + 1] * x[k + 1];
        a2 += h[k + 2] * x[k + 2];
        a3 += h[k + 3] * x[k + 3];
        a4 += h[k + 4] * x[k + 4];
        a5 += h[k + 5] * x[k + 5];
        a6 += h[k + 6] * x[k + 6];
        a7 += h[k + 7] * x[k + 7];
    }
    return ((a0 + a1) + (a2 + a3)) + ((a4 + a5) + (a6 + a7));
}

#pragma FUNC_CANNOT_INLINE(clear)
static void clear(float *restrict p, int n)
{
    int i;
    #pragma MUST_ITERATE(8, , 8)
    for (i = 0; i < n; i++)
        p[i] = 0.0f;
}

/* converts bank IR k to float; returns 1 if the bank and the sum check out */
#pragma FUNC_CANNOT_INLINE(load_ir)
static unsigned int load_ir(float *restrict h, unsigned int k)
{
    const short *restrict ir;
    float scl;
    int i, np, sum = 0;
    if (cabir_bank.mag != CABIR_BANK_MAGIC || k >= cabir_bank.n || k >= CABIR_NIR_MAX)
        return 0;
    np = (int)cabir_bank.npts[k];
    if (np < 8 || np > NMAX || (np & 7))
        return 0;
    ir = cabir_bank_samples + cabir_bank.start[k];
    scl = cabir_bank.scl[k];
    #pragma MUST_ITERATE(8, NMAX, 8)
    for (i = 0; i < np; i++) {
        sum += ir[i];
        h[i] = (float)ir[i] * scl;
    }
    if (np < NMAX)
        clear(h + np, NMAX - np);                 /* short IR: rest of the FIR at zero */
    return sum == cabir_bank.sum[k];
}


/* biquad DF2T; hp: b1 = -2*b0, lp: b1 = 2*b0; b2 = b0 */
static float biquad(const float *c, float *z, float x, float sig_in)
{
    float y = c[0] * x + z[0];
    z[0] = sig_in * 2.0f * c[0] * x - c[1] * y + z[1];
    z[1] = c[0] * x - c[2] * y;
    return y;
}

#pragma FUNC_CANNOT_INLINE(filter_ir)
static float filter_ir(state_t *st, int side, int hpf, int lpf, float x)
{
    float *z = st->z + 4 * side;
    if (hpf > 0)
        x = biquad(filter_hpf[hpf - 1], z, x, -1.0f);
    if (lpf < 10)
        x = biquad(filter_lpf[lpf], z + 2, x, 1.0f);
    return x;
}

#ifndef CABIR_SLOTS
#define CABIR_SLOTS 6u                       /* G3: 6 slots; the G5 build passes 9 */
#endif
#ifdef CABIR_NAM_BEAT
/* G5, CabIR beside the NAM: the NAM adds 1 to the word at CABIR_NAM_BEAT on every call. While
 * it keeps changing, a NAM is on in the chain and CabIR passes the dry signal (both together
 * overload the DSP and crackle). CabIR plays again 64 calls (~11 ms) after it stops. The other
 * 3 words (last value seen, calls without change, blocked flag for the knob page) sit before it,
 * in the 16 bytes the NAM's part of the window keeps for this (g5/nam_g5.py). */
#define BEAT_SEEN    (*(volatile unsigned int *)(CABIR_NAM_BEAT - 12u))
#define BEAT_QUIET   (*(volatile unsigned int *)(CABIR_NAM_BEAT - 8u))
#define CAB_BLOCKED  (*(volatile unsigned int *)(CABIR_NAM_BEAT - 4u))
#define NAM_BEAT     (*(volatile unsigned int *)(CABIR_NAM_BEAT))
#define BEAT_RESUME  64u
/* the display art follows: 3 words written by g5_image.py 16 bytes before them (the host's image
 * struct art field, the normal art, the "NAM ON" art); a zero field leaves the art alone */
#define ART_FIELD    (*(volatile unsigned int *)(CABIR_NAM_BEAT - 28u))
#define ART_NORMAL   (*(volatile unsigned int *)(CABIR_NAM_BEAT - 24u))
#define ART_BLOCKED  (*(volatile unsigned int *)(CABIR_NAM_BEAT - 20u))
#endif

void cabir_p24(void)
{
    unsigned int s = CURRENT_SLOT;
    state_t *st;
    volatile float *cf;
    float *w, *h, *hl;
    float *L = BUF_L, *R = BUF_R;
    float target, g, cw, cd;
    int i, ir, hpf, lpf, pos;

    if (s >= CABIR_SLOTS)
        return;
    st = (state_t *)STATE(s);
    cf = COEF(s);
    w = WORK(s);
    h = w;
    hl = w + NMAX;

    ir = KNOB(s, 0);
    if (ir < 0 || ir >= CABIR_NIR_MAX) ir = 0;  /* index >= n: load_ir refuses -> dry signal */
    hpf = KNOB(s, 1);
    lpf = KNOB(s, 2);
    if (hpf < 0 || hpf > 10) hpf = 0;
    if (lpf < 0 || lpf > 10) lpf = 10;
    target = (float)KNOB(s, 3) * 0.01f;
    cw = cf[0];                                  /* effect gain (on/off ramp) */
    cd = cf[1];                                  /* dry signal gain */

#ifdef CABIR_NAM_BEAT
    {
        unsigned int b = NAM_BEAT;
        if (b != BEAT_SEEN) {
            BEAT_SEEN = b;
            BEAT_QUIET = 0;
        } else if (BEAT_QUIET < BEAT_RESUME) {
            BEAT_QUIET = BEAT_QUIET + 1u;
        }
        CAB_BLOCKED = BEAT_QUIET < BEAT_RESUME;
        if (ART_FIELD && ART_BLOCKED)
            *(volatile unsigned int *)ART_FIELD = CAB_BLOCKED ? ART_BLOCKED : ART_NORMAL;
        if (CAB_BLOCKED) {
            st->mag = 0;                         /* starts clean (IR, history) when it plays again */
            for (i = 0; i < 8; i++) {
                L[i] *= cw + cd;
                R[i] *= cw + cd;
            }
            return;
        }
    }
#endif
    if (st->mag != MAGIC || st->ir != (unsigned int)ir) {
        st->ok = load_ir(h, (unsigned int)ir);
        st->ir = (unsigned int)ir;
    }
    if (st->mag != MAGIC) {
        clear(hl, 2 * NMAX);
        clear(st->z, 8);
        st->pos = 0;
        st->g = target;
        st->mag = MAGIC;
    }
    if (!st->ok) {                               /* missing/corrupted bank: dry signal */
        for (i = 0; i < 8; i++) {
            L[i] *= cw + cd;
            R[i] *= cw + cd;
        }
        return;
    }

    g = st->g;
    pos = (int)st->pos;
    for (i = 0; i < 8; i++) {
        float x = (L[i] + R[i]) * 0.5f, y;
        g += (target - g) * 0.002f;                /* ~11 ms */
        pos = (pos - 1) & (NMAX - 1);
        hl[pos] = x;
        hl[pos + NMAX] = x;
        y = filter_ir(st, 0, hpf, lpf, fir(h, hl + pos, NMAX)) * g * cw;
        L[i] = y + L[i] * cd;
        R[i] = y + R[i] * cd;
    }
    st->g = g;
    st->pos = (unsigned int)pos;
}

#ifdef CABIR_HOST_ADDR
/* Bomber's entry when CabIR takes another effect's: its audio area holds this code, so it plays
 * the dry signal (with the on/off ramp), as "Vazio". */
void cabir_empty(void)
{
    unsigned int s = CURRENT_SLOT;
    volatile float *cf;
    float g;
    int i;
    if (s >= CABIR_SLOTS)
        return;
    cf = COEF(s);
    g = cf[0] + cf[1];
    for (i = 0; i < 8; i++) {
        BUF_L[i] *= g;
        BUF_R[i] *= g;
    }
}
#endif

/* ---- UI: IR knob drawn in the style of the CAB selector (trampolines in ui_stubs.asm) ----
 * On the knob page, the index counts records from the effect's entry:
 * 0 = OnOff, 1 = descriptor, 2.. = knobs. Amps' CAB = 9; CabIR's IR = 2.
 * CabIR draws the 3 names from its own bank, the same way 0xC000EB58
 * draws the CAB's: text 0xC000BBA0(ctx, s, y + 17, x + 8*line). */
#ifdef CABIR_HOST_ADDR
/* G5, CabIR alone: it may take Bomber's, Z-Organ's or MonoSynth's entry; g5/g5_image.py writes
 * the host's ID in this word, the last of Bomber's audio area (past CabIR's code), so the IR
 * section keeps its size (14 IRs of 1024 points still fit). */
#define ID_CABIR     (*(volatile const int *)CABIR_HOST_ADDR)
#else
#define ID_CABIR     9
#endif
#define IDX_IR       2
#ifndef FW_IS_AMP
#define FW_IS_AMP       0xC00419CCu
#endif
#ifndef FW_DRAW_CAB
#define FW_DRAW_CAB  0xC000EB58u
#endif
#ifndef FW_TEXT
#define FW_TEXT        0xC000BBA0u
#endif
#define IS_AMP       ((int (*)(int))FW_IS_AMP)
#define DRAW_CAB  ((void (*)(void *, int, int, int))FW_DRAW_CAB)
#define TEXT        ((void (*)(void *, const char *, int, int))FW_TEXT)

/* UI outside the audio loop: goes into the new section (.cabir_ui), not into Bomber's area */
#pragma CODE_SECTION(cabir_cond_c, ".cabir_ui")
#pragma CODE_SECTION(cabir_draw_c, ".cabir_ui")
int cabir_cond_c(int id, int idx)
{
    if (id == ID_CABIR)
        return idx == IDX_IR;
    return IS_AMP(id) && idx == 9;
}

void cabir_draw_c(void *ctx, int y, int x, int value, int id)
{
    int k;
    if (id != ID_CABIR) {
        DRAW_CAB(ctx, y, x, value);
        return;
    }
    if (cabir_bank.mag != CABIR_BANK_MAGIC || value < 0 || (unsigned int)value >= cabir_bank.n
        || value >= CABIR_NIR_MAX)
        return;
    for (k = 0; k < 3; k++)
        TEXT(ctx, cabir_bank_name[value][k], y + 17, x + 8 * k);
}
