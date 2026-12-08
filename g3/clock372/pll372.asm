; G3 boot hook: CPU at 372 MHz (the G5's clock), SDRAM at 124 MHz from SYSCLK5, as the G5 runs them.
; Called from c_int00 (0xC006233C/40: MVK/MVKH of the call target) instead of 0xC0063900, so it runs
; once at boot, calls nothing in the firmware and jumps to 0xC0063900 at the end.
; The G3's DSP is a TMS320C6745BPTP3 (speed grade 3 = 375 MHz), so 372 MHz is inside its datasheet.
;
; 1) SDRFC (refresh) = 0x753 (the G5's: 1875 cycles of 124 MHz = 15.1 us)
; 2) unlocks SYSCFG (KICK0/KICK1) and clears PLL_MASTER_LOCK (CFGCHIP0 bit 4)
; 3) PLL in bypass; CFGCHIP3 bit 0 = 0 (SDRAM/EMIFB from SYSCLK5, as on the G5; the G3 used the
;    /4.5 divider). Only bit 0: the G3 reads 0xFF05, and clearing the whole register hung it.
; 4) PREDIV /2, PLLM x31, POSTDIV /1 -> 24 / 2 * 31 = 372 MHz; PLLDIV5 already is /3 (read 0x8002)
;    -> SYSCLK5 = 124 MHz
; 5) jumps to 0xC0063900
; Flashed on a G3 and checked (07/12/2026): budget 8,435 cycles/sample (= the G5), no
; "Subsystem is writing" (clock372.py also moves the UART2/SPI0 dividers to SYSCLK2 = 186 MHz).
;
; Position independent (relative branches): it may be placed at any 32-byte aligned address.
; Build (TI C6000 CGT 8.5), the result must equal pll372.bin:
;   cl6x -mv6740 --abi=eabi -c pll372.asm
;   cl6x -z pll372.obj link.cmd -o pll372.out --entry_point=hook
;   hex6x -b -o pll372.bin pll372.out
REFRESH .set    0x753
        .sect ".text"
        .global hook
hook:
        MVKL .S1  0xB000000C, A0
        MVKH .S1  0xB000000C, A0
        LDW  .D1T1 *A0, A1
        MVKL .S2  0xFFFFE000, B0
        MVKH .S2  0xFFFFE000, B0
        NOP  3
        AND  .L1X A1, B0, A1
        MVK  .S1  REFRESH, A2
        OR   .L1  A1, A2, A1
        STW  .D1T1 A1, *A0

        ; unlock SYSCFG (KICK0/KICK1) and clear PLL_MASTER_LOCK (CFGCHIP0 bit 4)
        MVKL .S2  0x01C14038, B4
        MVKH .S2  0x01C14038, B4
        MVKL .S1  0x83E70B13, A0
        MVKH .S1  0x83E70B13, A0
        STW  .D2T1 A0, *+B4[0]
        MVKL .S1  0x95A4F1E0, A0
        MVKH .S1  0x95A4F1E0, A0
        STW  .D2T1 A0, *+B4[1]
        MVKL .S2  0x01C1417C, B4
        MVKH .S2  0x01C1417C, B4
        LDW  .D2T1 *+B4[0], A0
        NOP  4
        CLR  .S1  A0, 4, 4, A0
        STW  .D2T1 A0, *+B4[0]

        MVKL .S1  0x01C11100, A4
        MVKH .S1  0x01C11100, A4
        ; PLLENSRC = 0, PLLEN = 0 (bypass)
        LDW  .D1T1 *+A4[0], A0
        NOP  4
        CLR  .S1  A0, 5, 5, A0
        CLR  .S1  A0, 0, 0, A0
        STW  .D1T1 A0, *+A4[0]
        MVK  .S1  200, A1
w1:     SUB  .L1  A1, 1, A1
 [A1]   B    .S1  w1
        NOP  5

        ; CFGCHIP3 (0x01C14188) bit 0 (EMB_CLKSRC) = 0: EMIFB from SYSCLK5 (done in bypass)
        MVKL .S2  0x01C14188, B4
        MVKH .S2  0x01C14188, B4
        LDW  .D2T1 *+B4[0], A0
        NOP  4
        CLR  .S1  A0, 0, 0, A0
        STW  .D2T1 A0, *+B4[0]
        MVK  .S1  200, A1
w1b:    SUB  .L1  A1, 1, A1
 [A1]   B    .S1  w1b
        NOP  5

        ; PLLRST = 0 (reset), PLLDIS = 1
        LDW  .D1T1 *+A4[0], A0
        NOP  4
        CLR  .S1  A0, 3, 3, A0
        SET  .S1  A0, 4, 4, A0
        STW  .D1T1 A0, *+A4[0]
        ; PLLPWRDN = 0
        LDW  .D1T1 *+A4[0], A0
        NOP  4
        CLR  .S1  A0, 1, 1, A0
        STW  .D1T1 A0, *+A4[0]
        ; PLLDIS = 0
        LDW  .D1T1 *+A4[0], A0
        NOP  4
        CLR  .S1  A0, 4, 4, A0
        STW  .D1T1 A0, *+A4[0]
        ; PREDIV (0x114) /2, PLLM (0x110) x31, POSTDIV (0x128) /1
        MVKL .S1  0x8001, A0
        MVKH .S1  0x8001, A0
        STW  .D1T1 A0, *+A4[5]
        MVK  .S1  30, A0
        STW  .D1T1 A0, *+A4[4]
        MVKL .S1  0x8000, A0
        MVKH .S1  0x8000, A0
        STW  .D1T1 A0, *+A4[10]
        ; wait for the reset (>= 1 us)
        MVK  .S1  400, A1
w2:     SUB  .L1  A1, 1, A1
 [A1]   B    .S1  w2
        NOP  5
        ; PLLRST = 1 (out of reset)
        LDW  .D1T1 *+A4[0], A0
        NOP  4
        SET  .S1  A0, 3, 3, A0
        STW  .D1T1 A0, *+A4[0]
        ; wait for the lock (2000 x 2 cycles of 24 MHz = 167 us; here ~5 ms)
        MVKL .S1  20000, A1
        MVKH .S1  20000, A1
w3:     SUB  .L1  A1, 1, A1
 [A1]   B    .S1  w3
        NOP  5
        ; PLLEN = 1
        LDW  .D1T1 *+A4[0], A0
        NOP  4
        SET  .S1  A0, 0, 0, A0
        STW  .D1T1 A0, *+A4[0]

        MVKL .S2  0xC0063900, B3
        MVKH .S2  0xC0063900, B3
        B    .S2  B3
        NOP  5
