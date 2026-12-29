/* Runs g6/effects/nam_g6.c on the PC (32-bit build) with a made-up pedal around it. Used by test_g6_nam.py.
 * g6_nam_host IN OUT input mix level meter cost period memory toggle
 * Built with -DREADER (NAM LOADER; with -DLITE too, NAM LITE) the knobs are model input mix level, with the tone ones at 50, and more arguments follow: TABLE [block:event...],
 * TABLE being the pedal's file memory and an event either t=TABLE (another one) or ROW=VALUE (a knob is turned; row 0 is
 * on/off, and block 0 is before the effect starts).
 * IN, OUT: float32 mono. cost, period: fake DSP cycles per block. memory: bytes. toggle: block at which on/off is called. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned now, reads, cost, period;
static unsigned *clock_word(void)
{
    static unsigned t;
    t = now + (reads++ & 1u ? cost : 0u);
    return &t;
}
#define TSCL (*clock_word())
#ifdef READER
static unsigned char files[1 << 20], *before;     /* the start of the pedal's file memory */
#define FILES ((unsigned)files)
static unsigned _mem4_const(const void *p)        /* the DSP's unaligned read */
{
    unsigned v;
    if ((const unsigned char *)p < files || (const unsigned char *)p + 4 > files + sizeof files) exit(8);
    memcpy(&v, p, 4);
    return v;
}
static void load_files(const char *path)
{
    FILE *f = fopen(path, "rb");
    memset(files, 0, sizeof files);
    if (!f || !fread(files, 1, sizeof files, f)) exit(9);
    fclose(f);
    before = before ? before : malloc(sizeof files);
    memcpy(before, files, sizeof files);
}
#endif
#include "nam_g6.c"

static u32 values[10];
static u32 get_param(u32 object, u32 row) { return object == 77 && row < 10 ? values[row] : 0xFFFFFFFFu; }

int main(int argc, char **argv)
{
    FILE *in = fopen(argv[1], "rb"), *out = fopen(argv[2], "wb");
    u32 inst[4], ctx[64], state[24], port_word, *port = &port_word, src[16], work[3], n = 0, i, size;
    float bus[36], mono[16];
    unsigned char *arena, *guard;
    static dll_t dll;

    values[0] = 1;                                /* on */
#ifdef READER
    values[2] = atoi(argv[3]);
    for (i = 3; i < KNOBS + 1; i++) values[i] = 50;
#ifndef LITE
    values[6] = atoi(argv[4]); values[7] = atoi(argv[5]);
#endif
    values[KNOBS + 1] = atoi(argv[6]);
#else
    for (i = 0; i < 4; i++)
        values[2 + i] = atoi(argv[3 + i]);
#endif
    cost = atoi(argv[7]); period = atoi(argv[8]); size = atoi(argv[9]);
    arena = malloc(size + 64);
    memset(arena, 0x7F, size + 64);               /* leftovers of another effect */
    memset(state, 0x5A, sizeof state);
    memset(ctx, 0, sizeof ctx);
    work[0] = ((u32)arena + 15u & ~7u) + 4u; work[1] = work[0] + size; work[2] = size;
    guard = (unsigned char *)work[1];
    inst[0] = 77; inst[1] = 0; inst[2] = (u32)state; inst[3] = (u32)work;
    ctx[1] = (u32)bus; ctx[7] = (u32)&port; ctx[8] = (u32)src; ctx[40] = (u32)get_param;
#ifdef READER
    load_files(argv[11]);
    for (i = 12; i < (u32)argc; i++)
        if (!strncmp(argv[i], "0:", 2) && argv[i][2] != 't') values[atoi(argv[i] + 2)] = atoi(strchr(argv[i], '=') + 1);
#endif
    Dll_PfNam(&dll);
    for (i = 0; i < 36; i++) bus[i] = 9.0f;
    dll.table[1].audio(inst, ctx);                /* before init: must do nothing */
    for (i = 0; i < 36; i++) if (bus[i] != 9.0f) return 3;
    dll.table[1].handler(inst, ctx);
    reads = 0;
    while (fread(mono, 4, 16, in) == 16) {
        now += period;
        if (++n == (u32)atoi(argv[10])) { dll.table[0].handler(inst, ctx); reads = 0; }
#ifdef READER
        for (i = 12; i < (u32)argc; i++) {
            char *e = strchr(argv[i], ':') + 1;
            if ((u32)atoi(argv[i]) != n) continue;
            if (*e == 't') { if (memcmp(files, before, sizeof files)) return 10; load_files(e + 2); }
            else { u32 row = atoi(e); values[row] = atoi(strchr(e, '=') + 1); dll.table[row].handler(inst, ctx); reads = 0; }
        }
#endif
        memcpy(bus, mono, 64); memcpy(bus + 16, mono, 64);
        dll.table[1].audio(inst, ctx);
        if (memcmp(bus, bus + 16, 64)) return 4;
        for (i = 32; i < 36; i++) if (bus[i] != 9.0f) return 5;
        fwrite(bus, 4, 16, out);
    }
    for (i = 0; i < 16; i++) if (guard[i] != 0x7F) return 6;
    for (i = sizeof(knobs_t) / 4; i < 24; i++) if (state[i] != 0x5A5A5A5Au) return 7;
#ifdef READER
    if (memcmp(files, before, sizeof files)) return 10;            /* only read */
#endif
#ifdef READER
    for (i = 0; i <= 100; i++) {                   /* what the Model knob shows, for the table of the end */
        char text[12];
        memset(text, 0x7F, sizeof text);
        dll.table[2].text(i, text);
        if (text[9] != 0x7F || !memchr(text, 0, 9)) return 11;
        printf("%s\n", text);
    }
    return 0;
#endif
    printf("%u\n", (u32)NEED);
    return 0;
}
