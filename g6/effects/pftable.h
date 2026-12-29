/* What the pedal expects from Dll_*: the parameter table and the pictures. u32 must be defined before. */
typedef struct {                                  /* 0x38 bytes */
    char name[12];
    u32 max, def, pedal_max, r18;
    void (*handler)(u32 *inst, u32 *ctx);         /* row 0: on/off, row 1: init, then one per knob */
    void (*audio)(u32 *inst, u32 *ctx);           /* row 1 only */
    void (*text)(u32 value, char *out);           /* writes what the knob shows, 0 = the number. Stock: up to 8 letters */
    u32 r28[2], flags, r34;
} row_t;
/* flags. Every stock table has LAST_ROW on its last row and nearly all have LAST_KNOB on the last knob shown: without them
 * the G6 only showed our knob once it was turned, and it may read past the table. */
#define KNOB 0x10
#define LAST_KNOB 0x02
#define LAST_ROW 0x04                             /* with 1 on the extra row that ends the effects of two blocks */
typedef struct { u32 w, h; const unsigned char *bits; } image_t;
typedef struct { image_t total, category, browser; u32 rest[67]; } images_t;                  /* 0x130 bytes */
typedef struct { unsigned char rows; const row_t *table; u32 r8; const images_t *images; } dll_t;

#include "pfpass_art.h"                           /* picture, category, browser: from build_effect.py */
