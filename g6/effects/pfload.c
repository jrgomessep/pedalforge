/* PFLOAD: burns a known amount of DSP time, to find out how much of it an effect of ours can use.
 *
 * Knob Load = hundreds of DSP cycles per sample (30 = 3000, about one NAM A2 Lite). The user raises it until the
 * sound breaks up. The burn is a counted loop, so it needs neither the clock's speed nor the DSP's time counter.
 *
 * It cannot go on forever: it stops by itself BLOCKS calls after the knob (or on/off) was last touched, and it never
 * starts by itself when a patch loads. Knob above 0 but not burning = half the volume, so that the user can tell.
 */
#define FRAMES 16
#define MAX_LOAD 90
#define BLOCKS 55125                              /* 20 s of 16-sample blocks at 44.1 kHz (longer if overloaded) */
#define LOOP_CYCLES 8                             /* one turn of the burn loop; build_effect.py checks the code */
#define READY 0x50464C44u

typedef unsigned int u32;
typedef struct { u32 ready, load, left; } state_t;               /* inst[2] */
typedef u32 (*get_param_t)(u32 object, u32 row);                  /* ctx[40] */
#define LABEL "PF Load"
#include "pftable.h"

void Fx_PfLoad(u32 *inst, u32 *ctx)
{
    volatile float *bus = (volatile float *)ctx[1];
    volatile u32 *port = *(volatile u32 **)ctx[7];
    const volatile u32 *src = (const volatile u32 *)ctx[8];
    volatile state_t *s = (volatile state_t *)inst[2];
    u32 load = 0, left = 0, turns;
    int i;

    for (i = 0; i < FRAMES; i++)
        *port = src[i];
    if (s->ready == READY) {                      /* the pedal may call this before init */
        load = s->load;
        left = s->left;
    }
    if (load == 0 || load > MAX_LOAD)
        return;                                   /* the sound stays as it came */
    if (left == 0 || left > BLOCKS) {
        for (i = 0; i < 2 * FRAMES; i++)
            bus[i] *= 0.5f;
        return;
    }
    s->left = left - 1;
    turns = load * (100 * FRAMES / LOOP_CYCLES);
    do {
        asm("       NOP 1");
    } while (--turns);
}

static void read_knob(u32 *inst, u32 *ctx, u32 left)
{
    volatile state_t *s = (volatile state_t *)inst[2];
    u32 load = ((get_param_t)ctx[40])(inst[0], 2);

    s->load = load <= MAX_LOAD ? load : 0;
    s->left = left;
    s->ready = READY;
}

void Fx_PfLoad_edit(u32 *inst, u32 *ctx) { read_knob(inst, ctx, BLOCKS); }
void Fx_PfLoad_init(u32 *inst, u32 *ctx) { read_knob(inst, ctx, 0); }

extern const row_t PfLoad[3];
extern const images_t effectTypeImageInfo;

const row_t PfLoad[3] = {
    { "OnOff", 1, 0, 0, 0, Fx_PfLoad_edit, 0, 0, { 0, 0 }, 0, 0 },
    { LABEL, 0xFFFFFFFF, 0, 1, 0, Fx_PfLoad_init, Fx_PfLoad, 0, { 0, 0 }, 0, 0 },
    { "Load", MAX_LOAD, 0, MAX_LOAD, 0, Fx_PfLoad_edit, 0, 0, { 0, 0 }, KNOB | LAST_KNOB | LAST_ROW, 0 },
};
const images_t effectTypeImageInfo = {
    { 24, 30, pic_total }, { 20, 10, pic_category }, { 24, 22, pic_browser }, { 0 }
};

void Dll_PfLoad(dll_t *d)
{
    d->rows = 3;
    d->table = PfLoad;
    d->images = &effectTypeImageInfo;
}
