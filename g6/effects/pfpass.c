/* PFPASS: the G6 test effect. It has no knobs and hands on every sample exactly as it came.
 *
 * Same shape as the smallest stock effect with audio (OUT_VP): two table rows (on/off and the name), empty
 * handlers, no state, no host calls. So nothing here depends on init having run, and nothing can overflow.
 *
 * ctx[1]        effect bus, float: 16 samples of channel A, then 16 of channel B
 * ctx[7],ctx[8] what every stock loop does once per sample: *(ctx[7][0]) = *ctx[8]++. Meaning unknown, kept.
 */
#define FRAMES 16

typedef unsigned int u32;
typedef struct {                                  /* 0x38 bytes */
    char name[12];
    u32 max, def, pedal_max, r18;
    void (*handler)(u32 *inst, u32 *ctx);         /* row 0: on/off, row 1: init */
    void (*audio)(u32 *inst, u32 *ctx);           /* row 1 only */
    void *text;
    u32 r24[2], flags, r34;
} row_t;
typedef struct { u32 w, h; const unsigned char *bits; } image_t;
typedef struct { image_t total, category, browser; u32 rest[67]; } images_t;                  /* 0x130 bytes */
typedef struct { unsigned char rows; const row_t *table; u32 r8; const images_t *images; } dll_t;

#ifndef LABEL
#define LABEL "PF Pass"                            /* pfhalf.c sets its own, and GAIN */
#endif
#include "pfpass_art.h"                           /* picture, category, browser: from build_effect.py */

void Fx_PfPass(u32 *inst, u32 *ctx)
{
    volatile u32 *bus = (volatile u32 *)ctx[1];
    volatile u32 *port = *(volatile u32 **)ctx[7];
    const volatile u32 *src = (const volatile u32 *)ctx[8];
    int i;

    for (i = 0; i < FRAMES; i++) {
        *port = src[i];
#ifdef GAIN
        ((volatile float *)bus)[i] *= GAIN;
        ((volatile float *)bus)[i + FRAMES] *= GAIN;
#else
        bus[i] = bus[i];                          /* whole words: bit exact, NaN included */
        bus[i + FRAMES] = bus[i + FRAMES];
#endif
    }
}

void Fx_PfPass_none(u32 *inst, u32 *ctx) {}

extern const row_t PfPass[2];
extern const images_t effectTypeImageInfo;

const row_t PfPass[2] = {
    { "OnOff", 1, 0, 0, 0, Fx_PfPass_none, 0, 0, { 0, 0 }, 0, 0 },
    { LABEL, 0xFFFFFFFF, 0, 1, 0, Fx_PfPass_none, Fx_PfPass, 0, { 0, 0 }, 0, 0 },
};
const images_t effectTypeImageInfo = {
    { 24, 30, pic_total }, { 20, 10, pic_category }, { 24, 22, pic_browser }, { 0 }
};

void Dll_PfPass(dll_t *d)
{
    d->rows = 2;
    d->table = PfPass;
    d->images = &effectTypeImageInfo;
}
