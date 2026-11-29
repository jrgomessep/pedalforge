/*
 * cabir_banco2.h - banco de IRs do CabIR, formato 2 (DIARIO 29/11): IRs de
 * tamanhos diferentes (512 ou 1024 pontos) numa tabela de amostras unica.
 * O IR k ocupa cabir_banco_amostras[ini[k] .. ini[k] + npts[k]); ao carregar,
 * o resto dos 1024 coeficientes do FIR fica em zero (custo de DSP igual).
 * Gerado pelo build_cabir_secao.py --formato 2.
 */
#ifndef CABIR_BANCO2_H
#define CABIR_BANCO2_H

/* o loader (compilar_modelo.py) compila com -DCABIR_NIR_MAX=10 -DCABIR_BANCO_MAGICO=0xCAB1BA53u */
#ifndef CABIR_BANCO_MAGICO
#define CABIR_BANCO_MAGICO 0xCAB1BA52u
#endif
#ifndef CABIR_NIR_MAX
#define CABIR_NIR_MAX      5
#endif
#define CABIR_N            1024

typedef struct {
    unsigned int mag;                   /* CABIR_BANCO_MAGICO */
    unsigned int n;                     /* quantos IRs */
    float esc[CABIR_NIR_MAX];           /* int16 -> float */
    int soma[CABIR_NIR_MAX];            /* soma das amostras int16 (conferida ao carregar) */
    unsigned int ini[CABIR_NIR_MAX];    /* inicio de cada IR em cabir_banco_amostras */
    unsigned int npts[CABIR_NIR_MAX];   /* pontos de cada IR (multiplo de 8, ate 1024) */
} cabir_banco_t;

extern const cabir_banco_t cabir_banco;
extern const short cabir_banco_amostras[];
extern const char cabir_banco_nome[CABIR_NIR_MAX][3][12];

#endif
