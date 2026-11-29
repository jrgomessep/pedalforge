; ui_stubs.asm - CabIR UI trampolines (Zoom G3 2.10), DIARIO 28/11.
;
; The routine that draws the knob page (around 0xC004F600) does:
;   CALLP 0xC00419CC(ID)        ; "is amp?"           (0xC004F610)
;   CMPEQ 9, idx                ; knob at position 9? (0xC004F624)
;   CALLP 0xC000EB58(ctx, y, 32, value)   ; draws a CAB name on 3 lines (0xC004F684)
; with the ID at *+B15[8] and the knob index at *+B15[9] in its frame.
; The trampolines below are called in place of the two CALLPs. On entry, B15 is
; still the caller's (CALLP does not touch B15), so they read ID/index from the
; caller's frame and branch (pushing nothing, B3 intact) to the C functions.

        .text
        .global cabir_cond, cabir_desenha
        .global cabir_cond_c, cabir_desenha_c

cabir_cond:                         ; A4 = ID  ->  cabir_cond_c(ID, index)
        LDW     .D2T2   *+B15(36), B4
        NOP     4
        B       .S2     cabir_cond_c
        NOP     5

cabir_desenha:                      ; A4,B4,A6,B6 = args of 0xC000EB58  -> + A8 = ID
        LDW     .D2T1   *+B15(32), A8
        NOP     4
        B       .S2     cabir_desenha_c
        NOP     5
