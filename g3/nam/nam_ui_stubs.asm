; nam_ui_stubs.asm - NAM + IR UI trampolines (Zoom G3 2.10), the same as CabIR's
; (g3/cabir/ui_stubs.asm). The routine that draws the knob page (around 0xC004F600) does:
;   CALLP 0xC00419CC(ID)        ; "is amp?"           (0xC004F610)
;   CMPEQ 9, idx                ; knob at position 9? (0xC004F624, made MVK 1)
;   CALLP 0xC000EB58(ctx, y, 32, value)   ; draws a CAB name on 3 lines (0xC004F684)
; with the ID at *+B15[8] and the knob index at *+B15[9] in its frame. CALLP does not
; touch B15, so these read ID/index from the caller's frame and branch (B3 intact) to C.

        .text
        .global nam_cond, nam_draw
        .global nam_cond_c, nam_draw_c

nam_cond:                           ; A4 = ID  ->  nam_cond_c(ID, index)
        LDW     .D2T2   *+B15(36), B4
        NOP     4
        B       .S2     nam_cond_c
        NOP     5

nam_draw:                           ; A4,B4,A6,B6 = args of 0xC000EB58  -> + A8 = ID
        LDW     .D2T1   *+B15(32), A8
        NOP     4
        B       .S2     nam_draw_c
        NOP     5
