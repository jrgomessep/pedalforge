; ui_stubs.asm - pontes da interface do CabIR (Zoom G3 2.10), DIARIO 28/11.
;
; A rotina que desenha a pagina de knobs (por volta de 0xC004F600) faz:
;   CALLP 0xC00419CC(ID)        ; "e amp?"            (0xC004F610)
;   CMPEQ 9, idx                ; knob na posicao 9?  (0xC004F624)
;   CALLP 0xC000EB58(ctx, y, 32, valor)   ; desenha nome de CAB em 3 linhas (0xC004F684)
; com o ID em *+B15[8] e o indice do knob em *+B15[9] no quadro dela.
; As pontes abaixo sao chamadas no lugar das duas CALLP. Na entrada, B15 ainda
; e o do chamador (CALLP nao mexe em B15), entao leem ID/indice do quadro dele
; e saltam (sem empilhar nada, B3 intacto) para as funcoes em C.

        .text
        .global cabir_cond, cabir_desenha
        .global cabir_cond_c, cabir_desenha_c

cabir_cond:                         ; A4 = ID  ->  cabir_cond_c(ID, indice)
        LDW     .D2T2   *+B15(36), B4
        NOP     4
        B       .S2     cabir_cond_c
        NOP     5

cabir_desenha:                      ; A4,B4,A6,B6 = args de 0xC000EB58  -> + A8 = ID
        LDW     .D2T1   *+B15(32), A8
        NOP     4
        B       .S2     cabir_desenha_c
        NOP     5
