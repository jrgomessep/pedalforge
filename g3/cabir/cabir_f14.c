/*
 * cabir_f14.c - CabIR (Fase 14: F11/F13 + IRs de 512 ou 1024 pontos, banco formato 2) para a Zoom G3 2.10.
 * Rotina de audio (p24) da entrada do efeito ID 9 (ex-Bomber), que recebe a configuracao
 * aprovada no Z-Organ (OnOff, init, knobs; DIARIO 29/11). O Z-Organ volta ao original. Contrato
 * levantado nas Fases 1-4 (DIARIO): p24 sem argumentos, 8 amostras por chamada;
 * slot em 0xC00D7DD8; audio float no lugar (L 0x11F00140, R 0x11F00160);
 * knobs crus em 0xC00C3728 + slot*44 + 4*k; estado do slot (L1D, 0xCC bytes
 * zerados pelo init a cada carga) em *(0xC00C8808 + 4*slot); memoria de
 * trabalho (SDRAM, 441.000 B) em *(0xC00C8820 + 12*slot).
 *
 * Knobs (registros reordenados pelo json da F7; Level marcado como ultimo, +0x24 bit 0x04):
 *   0 IR    : 0 = Marshall G12, 1 = Orange 4x12 V30
 *   1 HPF   : 0 desligado; 1..10 = 40..315 Hz (12 dB/oit.)
 *   2 LPF   : 10 desligado; 0..9 = 3..12 kHz (12 dB/oit.)
 *   3 Level : 0..150, 100 = 0 dB, suavizado
 * Mono, 1024 pontos: (L+R)/2 -> FIR -> filtros -> L e R.
 * Liga/desliga: o firmware rampa (16 ms) coef[0] (ganho do efeito) e coef[1]
 * (ganho do sinal original) do slot; saida = efeito*coef[0] + original*coef[1]
 * (o mesmo que o THRU faz com coef[0]+coef[1]). DIARIO 28/11.
 * IRs em int16 no banco (cabir_banco.h, secao nova em 0xC0108000; DIARIO 29/11).
 * Bomber e M-Filter voltam a ser os originais. Ao carregar um IR, o codigo
 * confere o magico do banco e a soma das amostras; se algo nao bater (secao nao
 * carregada ou corrompida), o CabIR deixa passar o sinal limpo, sem processar.
 * Filtros (filtros.h) junto do codigo (.cabir_ir). Convertidos para float na memoria de
 * trabalho quando o efeito carrega ou o knob IR muda.
 */
#include "cabir_banco2.h"
#include "filtros.h"

#define NMAX        1024
#define MAGICO      0xCAB1F70Eu
#define SLOT_ATUAL  (*(volatile unsigned int *)0xC00D7DD8u)
#define KNOB(s, k)  (*(volatile int *)(0xC00C3728u + (s) * 44u + 4u * (k)))
#define COEF(s)     (*(volatile float **)(0xC00C87F0u + 4u * (s)))
#define ESTADO(s)   (*(unsigned int **)(0xC00C8808u + 4u * (s)))
#define TRABALHO(s) (*(float **)(0xC00C8820u + 12u * (s)))
#define BUF_L       ((float *)0x11F00140u)
#define BUF_R       ((float *)0x11F00160u)

/* estado (L1D): [0] magico [1] pos [2] IR atual [3] IR valido (1) ou nao (0) [4] ganho suave
 *               [5..8] filtros: HPF z1 z2, LPF z1 z2 ([9..12] sem uso)
 * trabalho (SDRAM): h[NMAX] | hist[2*NMAX] */
typedef struct { unsigned int mag, pos, ir, ok; float g, z[8]; } estado_t;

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

#pragma FUNC_CANNOT_INLINE(zera)
static void zera(float *restrict p, int n)
{
    int i;
    #pragma MUST_ITERATE(8, , 8)
    for (i = 0; i < n; i++)
        p[i] = 0.0f;
}

/* converte o IR k do banco para float; devolve 1 se o banco e a soma conferem */
#pragma FUNC_CANNOT_INLINE(carrega_ir)
static unsigned int carrega_ir(float *restrict h, unsigned int k)
{
    const short *restrict ir;
    float esc;
    int i, np, soma = 0;
    if (cabir_banco.mag != CABIR_BANCO_MAGICO || k >= cabir_banco.n || k >= CABIR_NIR_MAX)
        return 0;
    np = (int)cabir_banco.npts[k];
    if (np < 8 || np > NMAX || (np & 7))
        return 0;
    ir = cabir_banco_amostras + cabir_banco.ini[k];
    esc = cabir_banco.esc[k];
    #pragma MUST_ITERATE(8, NMAX, 8)
    for (i = 0; i < np; i++) {
        soma += ir[i];
        h[i] = (float)ir[i] * esc;
    }
    if (np < NMAX)
        zera(h + np, NMAX - np);                 /* IR curto: resto do FIR em zero */
    return soma == cabir_banco.soma[k];
}


/* biquad DF2T; hp: b1 = -2*b0, lp: b1 = 2*b0; b2 = b0 */
static float biquad(const float *c, float *z, float x, float sinal)
{
    float y = c[0] * x + z[0];
    z[0] = sinal * 2.0f * c[0] * x - c[1] * y + z[1];
    z[1] = c[0] * x - c[2] * y;
    return y;
}

#pragma FUNC_CANNOT_INLINE(filtra)
static float filtra(estado_t *st, int lado, int hpf, int lpf, float x)
{
    float *z = st->z + 4 * lado;
    if (hpf > 0)
        x = biquad(filtro_hpf[hpf - 1], z, x, -1.0f);
    if (lpf < 10)
        x = biquad(filtro_lpf[lpf], z + 2, x, 1.0f);
    return x;
}

void cabir_p24(void)
{
    unsigned int s = SLOT_ATUAL;
    estado_t *st;
    volatile float *cf;
    float *w, *h, *hl;
    float *L = BUF_L, *R = BUF_R;
    float alvo, g, cw, cd;
    int i, ir, hpf, lpf, pos;

    if (s > 5u)
        return;
    st = (estado_t *)ESTADO(s);
    cf = COEF(s);
    w = TRABALHO(s);
    h = w;
    hl = w + NMAX;

    ir = KNOB(s, 0);
    if (ir < 0 || ir >= CABIR_NIR_MAX) ir = 0;  /* indice >= n: carrega_ir recusa -> sinal limpo */
    hpf = KNOB(s, 1);
    lpf = KNOB(s, 2);
    if (hpf < 0 || hpf > 10) hpf = 0;
    if (lpf < 0 || lpf > 10) lpf = 10;
    alvo = (float)KNOB(s, 3) * 0.01f;
    cw = cf[0];                                  /* ganho do efeito (rampa do liga/desliga) */
    cd = cf[1];                                  /* ganho do sinal original */

    if (st->mag != MAGICO || st->ir != (unsigned int)ir) {
        st->ok = carrega_ir(h, (unsigned int)ir);
        st->ir = (unsigned int)ir;
    }
    if (st->mag != MAGICO) {
        zera(hl, 2 * NMAX);
        zera(st->z, 8);
        st->pos = 0;
        st->g = alvo;
        st->mag = MAGICO;
    }
    if (!st->ok) {                               /* banco ausente/corrompido: sinal limpo */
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
        g += (alvo - g) * 0.002f;                /* ~11 ms */
        pos = (pos - 1) & (NMAX - 1);
        hl[pos] = x;
        hl[pos + NMAX] = x;
        y = filtra(st, 0, hpf, lpf, fir(h, hl + pos, NMAX)) * g * cw;
        L[i] = y + L[i] * cd;
        R[i] = y + R[i] * cd;
    }
    st->g = g;
    st->pos = (unsigned int)pos;
}

/* ---- interface: knob IR desenhado no estilo do seletor de CAB (pontes em ui_stubs.asm) ----
 * Na pagina de knobs, o indice conta registros a partir da entrada do efeito:
 * 0 = OnOff, 1 = descritor, 2.. = knobs. CAB dos amps = 9; IR do CabIR = 2.
 * O CabIR desenha os 3 nomes do proprio banco, do mesmo jeito que 0xC000EB58
 * desenha os do CAB: texto 0xC000BBA0(ctx, s, y + 17, x + 8*linha). */
#define ID_CABIR     9
#define IDX_IR       2
#define EH_AMP       ((int (*)(int))0xC00419CCu)
#define DESENHA_CAB  ((void (*)(void *, int, int, int))0xC000EB58u)
#define TEXTO        ((void (*)(void *, const char *, int, int))0xC000BBA0u)

/* interface fora do laco de audio: vai para a secao nova (.cabir_ui), nao para a area do Bomber */
#pragma CODE_SECTION(cabir_cond_c, ".cabir_ui")
#pragma CODE_SECTION(cabir_desenha_c, ".cabir_ui")
int cabir_cond_c(int id, int idx)
{
    if (id == ID_CABIR)
        return idx == IDX_IR;
    return EH_AMP(id) && idx == 9;
}

void cabir_desenha_c(void *ctx, int y, int x, int valor, int id)
{
    int k;
    if (id != ID_CABIR) {
        DESENHA_CAB(ctx, y, x, valor);
        return;
    }
    if (cabir_banco.mag != CABIR_BANCO_MAGICO || valor < 0 || (unsigned int)valor >= cabir_banco.n
        || valor >= CABIR_NIR_MAX)
        return;
    for (k = 0; k < 3; k++)
        TEXTO(ctx, cabir_banco_nome[valor][k], y + 17, x + 8 * k);
}
