# Catálogo de efeitos extraído do firmware da Zoom G3 (System v2.10)

Gerado por análise estática do recurso BIN do updater. Interpretação dos campos é **hipótese**:
`func` = ponteiro de código provável (offset 24 do descritor), `custo` = float no offset 32 (provável custo de DSP), parâmetros = nome, máximo (u16@10) e valor padrão (u16@12).

Ordem do menu: ver o array de 117 ponteiros em 0xC00D3870 (lista abaixo).

| Efeito | Descritor | func | custo | Parâmetros (nome máx/padrão) |
|---|---|---|---|---|
| ALIEN | 0xc0089800 | 0x11812160 | 89.43 | Gain 100/62, Tube 100/30, Level 150/87, Trebl 100/52, Middl 100/50, Bass 100/44, Prese 100/54, CAB 22/20, OnOff 1/0 |
| B-BREAKER | 0xc0089990 | 0x11812160 | 89.43 | Gain 100/61, Tube 100/31, Level 150/100, Trebl 100/50, Middl 100/50, Bass 100/52, Prese 100/51, CAB 22/13, OnOff 1/0 |
| BG CRUNCH | 0xc0089b20 | 0x118124a0 | 73.56 | Gain 100/57, Tube 100/30, Level 150/99, Trebl 100/50, Middl 100/50, Bass 100/50, Prese 100/60, CAB 22/6, OnOff 1/0 |
| BG DRIVE | 0xc0089cb0 | 0x118124a0 | 73.56 | Gain 100/47, Tube 100/30, Level 150/97, Trebl 100/48, Middl 100/50, Bass 100/52, Prese 100/48, CAB 22/18, OnOff 1/0 |
| BGN DRIVE | 0xc0089e40 | 0x11812160 | 89.43 | Gain 100/84, Tube 100/30, Level 150/91, Trebl 100/52, Middl 100/50, Bass 100/49, Prese 100/50, CAB 22/17, OnOff 1/0 |
| DuoPhase | 0xc0089fd0 | 0xc00442c0 | 19.05 | RateA 77/46, RateB 51/5, Level 150/100, ResoA 10/0, ResoB 10/6, Link 2/0, DPT_A 99/36, DPT_B 99/62, OnOff 1/0 |
| CAR DRIVE | 0xc008a160 | 0x11812160 | 89.43 | Gain 100/51, Tube 100/30, Level 150/74, Trebl 100/50, Middl 100/50, Bass 100/50, Prese 100/50, CAB 22/8, OnOff 1/0 |
| DELUXE-R | 0xc008a2f0 | 0x11812160 | 89.43 | Gain 100/50, Tube 100/30, Level 150/100, Trebl 100/50, Middl 100/50, Bass 100/50, Prese 100/50, CAB 22/1, OnOff 1/0 |
| DZ DRIVE | 0xc008a480 | 0x118124a0 | 73.56 | Gain 100/45, Tube 100/30, Level 150/93, Trebl 100/53, Middl 100/47, Bass 100/51, Prese 100/55, CAB 22/19, OnOff 1/0 |
| FD COMBO | 0xc008a610 | 0x118124a0 | 73.56 | Gain 100/24, Tube 100/30, Level 150/86, Trebl 100/48, Middl 100/45, Bass 100/44, Prese 100/52, CAB 22/0, OnOff 1/0 |
| FD VIBRO | 0xc008a7a0 | 0x118124a0 | 73.56 | Gain 100/56, Tube 100/30, Level 150/98, Trebl 100/54, Middl 100/50, Bass 100/47, Prese 100/52, CAB 22/2, OnOff 1/0 |
| HW STACK | 0xc008a930 | 0x118124a0 | 73.56 | Gain 100/54, Tube 100/30, Level 150/106, Trebl 100/46, Middl 100/50, Bass 100/56, Prese 100/52, CAB 22/11, OnOff 1/0 |
| M-Filter | 0xc008aac0 | 0xc001fa60 | 21.96 | Freq 100/56, Sense 10/5, Reso 10/7, Type 2/2, Chara 1/1, VLCTY 1/0, Bal 100/100, Level 150/100, OnOff 1/0 |
| MATCH 30 | 0xc008ac50 | 0x118124a0 | 73.56 | Gain 100/28, Tube 100/30, Level 150/100, Trebl 100/46, Middl 100/46, Bass 100/45, Prese 100/53, CAB 22/7, OnOff 1/0 |
| MS 1959 | 0xc008ade0 | 0x11812160 | 89.43 | Gain 100/58, Tube 100/30, Level 150/100, Trebl 100/50, Middl 100/50, Bass 100/50, Prese 100/50, CAB 22/15, OnOff 1/0 |
| MS CRUNCH | 0xc008af70 | 0x118124a0 | 73.56 | Gain 100/72, Tube 100/30, Level 150/98, Trebl 100/46, Middl 100/50, Bass 100/53, Prese 100/54, CAB 22/14, OnOff 1/0 |
| MS DRIVE | 0xc008b100 | 0x118124a0 | 73.56 | Gain 100/82, Tube 100/30, Level 150/103, Trebl 100/45, Middl 100/50, Bass 100/56, Prese 100/53, CAB 22/16, OnOff 1/0 |
| REVO-1 | 0xc008b290 | 0x11812160 | 89.43 | Gain 100/64, Tube 100/30, Level 150/89, Trebl 100/50, Middl 100/50, Bass 100/51, Prese 100/51, CAB 22/21, OnOff 1/0 |
| TONE CITY | 0xc008b420 | 0x11812160 | 89.43 | Gain 100/78, Tube 100/30, Level 150/89, Trebl 100/54, Middl 100/50, Bass 100/46, Prese 100/52, CAB 22/10, OnOff 1/0 |
| StereoDly | 0xc008b5b0 | 0xc0049620 | 22.49 | TimeL 1010/164, TimeR 1010/504, Mix 100/100, LchFB 100/55, RchFB 100/37, Level 150/100, LchLv 100/100, RchLv 100/100, OnOff 1/0 |
| TANGERINE | 0xc008b740 | 0x118124a0 | 73.56 | Gain 100/70, Tube 100/30, Level 150/99, Trebl 100/52, Middl 100/50, Bass 100/45, Prese 100/50, CAB 22/12, OnOff 1/0 |
| TW ROCK | 0xc008b8d0 | 0x118124a0 | 73.56 | Gain 100/53, Tube 100/30, Level 150/95, Trebl 100/50, Middl 100/50, Bass 100/51, Prese 100/50, CAB 22/9, OnOff 1/0 |
| US BLUES | 0xc008ba60 | 0x118124a0 | 73.56 | Gain 100/59, Tube 100/30, Level 150/107, Trebl 100/46, Middl 100/50, Bass 100/48, Prese 100/58, CAB 22/3, OnOff 1/0 |
| VX COMBO | 0xc008bbf0 | 0x118124a0 | 73.56 | Gain 100/31, Tube 100/30, Level 150/100, Trebl 100/44, Middl 100/50, Bass 100/49, Prese 100/53, CAB 22/4, OnOff 1/0 |
| VX JMI | 0xc008bd80 | 0x11812160 | 89.43 | Gain 100/50, Tube 100/30, Level 150/100, Trebl 100/50, Middl 100/50, Bass 100/50, Prese 100/50, CAB 22/5 |
| Bomber | 0xc008c9a0 | 0xc002cb40 | 20.51 | PTTRN 3/3, Decay 99/49, Bal 100/15, THRSH 50/40, Power 30/30, Tone 10/4, Level 150/100, OnOff 1/0 |
| FilterDly | 0xc008cb08 | 0xc002e3c0 | 21.96 | Time 2014/499, F.B 100/50, Mix 100/90, Rate 49/6, Depth 100/100, Reso 10/8, Level 150/100, OnOff 1/0 |
| GraphicEQ | 0xc008cc70 | 0xc00389a0 | 14.95 |  |
| ParaEQ | 0xc008cdd8 | 0xc00389a0 | 14.95 | Freq1 30/8, Q1 5/1, Gain1 24/12, Freq2 30/15, Q2 5/1, Gain2 24/12, Level 150/100, OnOff 1/0 |
| RndmFLTR | 0xc008cf40 | 0xc0045e80 | 18.26 | Speed 77/34, Range 100/50, Reso 10/6, Type 2/2, Chara 1/1, Bal 100/90, Level 150/100 |
| Flanger | 0xc008dcf0 | 0xc0064400 | 17.46 | Depth 100/47, Rate 78/7, Reso 20/18, PreD 50/4, Mix 100/65, Level 150/100, OnOff 1/0 |
| AnalogDly | 0xc008de30 | 0xc004ae40 | 16.41 | Time 2516/359, F.B 100/28, Mix 100/40, HiDMP 10/8, P-P 1/0, Level 150/100, OnOff 1/0 |
| BendCho | 0xc008df70 | 0xc003ca20 | 17.73 | Depth 100/40, Time 50/50, Bal 100/100, Mode 1/0, Tone 10/8, Level 150/100, OnOff 1/0 |
| Cho+Dly | 0xc008e0b0 | 0xc005b7e0 | 24.87 | ChoRt 49/24, ChoMx 100/50, DlyTm 2014/164, DlyFB 100/40, DlyMx 100/24, Level 150/100, OnOff 1/0 |
| VinFLNGR | 0xc008e1f0 | 0xc0064500 | 15.61 | Depth 100/47, Rate 78/7, Reso 20/18, PreD 50/4, Mix 100/65, Level 150/100, OnOff 1/0 |
| HD Reverb | 0xc008e330 | 0x1180f7c0 | 36.51 | Decay 100/10, Tone 10/7, Mix 100/46, PreD 199/53, HPF 10/7, Level 150/100, OnOff 1/0 |
| Delay | 0xc008e470 | 0xc004ae40 | 16.41 | Time 2516/559, F.B 100/30, Mix 100/70, HiDMP 10/10, P-P 1/0, Level 150/100, OnOff 1/0 |
| MonoSynth | 0xc008e5b0 | 0xc002dba0 | 17.6 | Synth 100/40, Dry 100/100, Level 150/100, Wave 3/2, Tone 10/8, Speed 100/0, OnOff 1/0 |
| Octave | 0xc008e6f0 | 0xc0036a00 | 16.14 | Oct1 100/80, Oct2 100/15, Dry 100/100, Chara 100/100, Tone 10/8, Level 150/100, OnOff 1/0 |
| PhaseDly | 0xc008e830 | 0x1180eda0 | 22.49 | Time 2014/499, F.B 100/28, Mix 100/57, Rate 49/49, Color 3/3, Level 150/100, OnOff 1/0 |
| PitchDly | 0xc008e970 | 0xc0036380 | 19.05 | Time 1999/89, Pitch 30/21, Mix 100/80, F.B 100/80, Tone 10/8, Level 150/100, OnOff 1/0 |
| SeqFLTR | 0xc008eab0 | 0xc003c480 | 19.85 | Step 6/6, PTTRN 7/6, Speed 77/25, Shape 10/10, Reso 10/10, Level 150/100, OnOff 1/0 |
| TheVibe | 0xc008ebf0 | 0xc0031fa0 | 23.02 | Speed 50/25, Depth 100/60, Bias 100/48, Wave 100/24, Mode 1/1, Level 150/100, OnOff 1/0 |
| Z-Organ | 0xc008ed30 | 0xc001dee0 | 23.28 | Upper 100/70, Lower 100/80, Dry 100/80, HPF 10/3, LPF 10/8, Level 150/100 |
| Air | 0xc008f6a0 | 0xc0056fa0 | 14.69 | Size 99/19, Tone 10/8, Mix 100/60, Ref 10/5, Level 150/100, OnOff 1/0 |
| Arena | 0xc008f7b8 | 0x11812ce0 | 24.34 | Decay 29/14, Tone 10/7, Mix 100/56, PreD 99/89, Level 150/100, OnOff 1/0 |
| BitCrush | 0xc008f8d0 | 0xc0064440 | 13.36 | Bit 12/5, SMPL 50/2, Bal 100/90, Tone 10/8, Level 150/100, OnOff 1/0 |
| Chorus | 0xc008f9e8 | 0xc00644c0 | 16.93 | Depth 100/40, Rate 49/24, Mix 100/50, Tone 10/7, Level 150/100, OnOff 1/0 |
| CombFLTR | 0xc008fb00 | 0xc0064500 | 15.74 | Freq 49/24, Reso 20/15, Mix 100/30, HiDMP 10/6, Level 150/100, OnOff 1/0 |
| Cry | 0xc008fc18 | 0xc0051bc0 | 15.88 | Range 9/6, Reso 10/8, Sense 19/16, Bal 100/100, Level 150/100, OnOff 1/0 |
| Detune | 0xc008fd30 | 0xc004c5a0 | 15.74 | Cent 50/35, PreD 50/0, Mix 100/52, Tone 10/8, Level 150/100, OnOff 1/0 |
| Dly+Rev | 0xc008fe48 | 0xc005aae0 | 36.78 | DlyTm 1512/164, DlyMx 100/24, RevMx 100/60, DlyFB 100/40, Level 150/100, OnOff 1/0 |
| DynaDelay | 0xc008ff60 | 0xc0037080 | 20.64 | Time 2014/359, Sense 19/5, Mix 100/80, F.B 100/30, Level 150/100, OnOff 1/0 |
| DynaFLNGR | 0xc0090078 | 0xc0037080 | 19.05 | Depth 100/30, Rate 78/38, Sense 19/0, Reso 20/15, Level 150/100, OnOff 1/0 |
| EarlyRef | 0xc0090190 | 0xc003fb20 | 23.28 | Decay 29/14, Shape 20/20, Mix 100/50, Tone 10/6, Level 150/100, OnOff 1/0 |
| Ensemble | 0xc00902a8 | 0xc0048160 | 17.2 | Depth 100/40, Rate 49/29, Mix 100/60, Tone 10/8, Level 150/100, OnOff 1/0 |
| HPS | 0xc00903c0 | 0xc0064540 | 17.46 | Scale 9/6, Key 11/0, Mix 100/70, Tone 10/6, Level 150/100, OnOff 1/0 |
| Hall | 0xc00904d8 | 0x11812ce0 | 24.34 | Decay 29/9, Tone 10/5, Mix 100/46, PreD 99/48, Level 150/100, OnOff 1/0 |
| MultiTapD | 0xc00905f0 | 0xc003fb20 | 23.55 | Time 2516/2499, PTTRN 7/1, Mix 100/20, Tone 10/10, Level 150/100, OnOff 1/0 |
| ModDelay | 0xc0090708 | 0xc00644c0 | 17.2 | Time 2014/499, F.B 100/50, Mix 100/62, Rate 49/20, Level 150/100, OnOff 1/0 |
| MonoPitch | 0xc0090820 | 0xc0064540 | 17.46 | Shift 25/0, Tone 10/6, Bal 100/50, Fine 50/25, Level 150/100, OnOff 1/0 |
| PDL MnPit | 0xc0090938 | 0xc0064540 | 16.8 | Color 8/0, Tone 10/10, Bend 100/0, Mode 1/0, Level 150/100, OnOff 1/0 |
| PDL Pitch | 0xc0090a50 | 0xc004c5a0 | 16.01 | Color 8/0, Tone 10/10, Bend 100/0, Mode 1/0, Level 150/100, OnOff 1/0 |
| PitchSHFT | 0xc0090b68 | 0xc004c5a0 | 16.93 | Shift 25/19, Tone 10/7, Bal 100/40, Fine 50/25, Level 150/100, OnOff 1/0 |
| ReverseDL | 0xc0090c80 | 0xc0055d80 | 15.08 | Time 1251/990, F.B 100/20, Bal 100/50, HiDMP 10/8, Level 150/100, OnOff 1/0 |
| Room | 0xc0090d98 | 0x11812ce0 | 24.34 | Decay 29/9, Tone 10/8, Mix 100/60, PreD 99/4, Level 150/100, OnOff 1/0 |
| Slicer | 0xc0090eb0 | 0xc0043de0 | 19.45 | PTTRN 19/0, Speed 77/24, Bal 100/100, THRSH 50/20, Level 150/130, OnOff 1/0 |
| Spring | 0xc0090fc8 | 0x11812ce0 | 24.34 | Decay 29/19, Tone 10/8, Mix 100/50, PreD 99/0, Level 150/100, OnOff 1/0 |
| Step | 0xc00910e0 | 0xc00644c0 | 16.67 | Depth 100/60, Rate 78/25, Reso 10/8, Shape 10/10, Level 150/100, OnOff 1/0 |
| StereoCho | 0xc00911f8 | 0xc00644c0 | 16.14 | Depth 100/80, Rate 49/29, Mix 100/60, Tone 10/7, Level 150/100, OnOff 1/0 |
| TapeEcho | 0xc0091310 | 0xc00645c0 | 17.2 | Time 2014/559, F.B 100/64, Mix 100/56, HiDMP 10/5, Level 150/100, OnOff 1/0 |
| TiledRoom | 0xc0091428 | 0x11812ce0 | 24.34 | Decay 29/19, Tone 10/4, Mix 100/46, PreD 99/9, Level 150/100, OnOff 1/0 |
| TrgHldDly | 0xc0091540 | 0xc00447a0 | 17.6 | Time 990/40, Duty 75/75, Mix 100/100, THRSH 30/20, Level 150/100, OnOff 1/0 |
| Vibrato | 0xc0091658 | 0xc00644c0 | 16.93 | Depth 100/40, Rate 78/30, Bal 100/72, Tone 10/7, Level 150/120, OnOff 1/0 |
| FLG+VCho | 0xc0091770 | 0xc00597c0 | 24.87 | FlgDp 100/40, FlgRt 78/5, ChoMx 100/50, ChoRt 49/24, Level 150/100 |
| Cho+Rev | 0xc0092598 | 0xc005a940 | 38.63 | ChoRt 49/24, ChoMx 100/50, RevMx 100/60, Level 150/100, OnOff 1/0 |
| Comp+AWah | 0xc0092688 | 0xc005b960 | 24.08 | Comp 10/6, Sense 19/17, Level 150/100, Reso 10/8, OnOff 1/0 |
| Comp+OD | 0xc0092778 | 0xc005bae0 | 35.46 | Comp 10/3, Gain 100/20, Level 150/100, Tone 100/50, OnOff 1/0 |
| Comp+Phsr | 0xc0092868 | 0xc005bc60 | 23.02 | Comp 10/6, Rate 77/11, Level 150/100, Color 3/3, OnOff 1/0 |
| Comp | 0xc0092958 | 0xc0064380 | 15.48 | Sense 10/6, Tone 10/6, Level 150/100, ATTCK 1/0, OnOff 1/0 |
| M Comp | 0xc0092a48 | 0xc004c1c0 | 18.39 | THRSH 50/40, Ratio 9/3, Level 150/100, ATTCK 9/0, OnOff 1/0 |
| WarpPhase | 0xc0092b38 | 0xc0039bc0 | 20.9 | Speed 77/24, Reso 10/7, Level 150/100, DRCTN 1/0, OnOff 1/0 |
| RackComp | 0xc0092c28 | 0xc004c1c0 | 18.65 | THRSH 50/40, Ratio 9/5, Level 150/100, ATTCK 9/6, OnOff 1/0 |
| RingMod | 0xc0092d18 | 0xc00643c0 | 13.63 | Freq 49/27, Tone 10/10, Bal 100/50, Level 150/120, OnOff 1/0 |
| Tremolo | 0xc0092e08 | 0xc00643c0 | 13.63 | Depth 100/80, Rate 78/33, Level 150/130, Wave 29/21, OnOff 1/0 |
| VintageCE | 0xc0092ef8 | 0xc0064480 | 19.45 | Comp 9/2, Rate 49/24, Mix 100/50, Level 150/100 |
| Aco.Sim | 0xc0093f58 | 0xc004eae8 | 28.58 | Top 100/80, Body 100/50, Level 150/100, OnOff 1/0 |
| Resonance | 0xc0094020 | 0xc0044c60 | 17.6 | Sense 19/14, Reso 10/8, Level 150/100, OnOff 1/0 |
| AutoWah | 0xc00940e8 | 0xc0044c60 | 17.6 | Sense 19/17, Reso 10/8, Level 150/100, OnOff 1/0 |
| Booster | 0xc00941b0 | 0xc004eae8 | 28.58 | Gain 100/80, Tone 100/50, Level 150/100, OnOff 1/0 |
| ExtremeDS | 0xc0094278 | 0xc004eae8 | 28.58 | Gain 100/60, Tone 100/50, Level 150/100 |
| Governor | 0xc0094408 | 0xc004eae8 | 28.58 | Gain 100/60, Tone 100/50, Level 150/100, OnOff 1/0 |
| HotBox | 0xc00944d0 | 0xc004eae8 | 28.58 | Gain 100/60, Tone 100/50, Level 150/100, OnOff 1/0 |
| Lead | 0xc0094598 | 0xc004eae8 | 28.58 | Gain 100/60, Tone 100/50, Level 150/100, OnOff 1/0 |
| OverDrive | 0xc0094660 | 0xc004eae8 | 28.58 | Gain 100/60, Tone 100/50, Level 150/100, OnOff 1/0 |
| PedalCry | 0xc0094728 | 0xc00309c0 | 15.21 | Freq 49/14, DryMX 100/0, Level 150/100, OnOff 1/0 |
| PedalVx | 0xc00947f0 | 0xc00309c0 | 15.21 | Freq 49/14, DryMX 100/0, Level 150/100, OnOff 1/0 |
| Phaser | 0xc00948b8 | 0xc0064580 | 16.14 | Rate 77/11, Color 3/3, Level 150/100, OnOff 1/0 |
| SlowATTCK | 0xc0094980 | 0xc0037700 | 13.89 | Time 49/20, Curve 10/10, Level 150/100, OnOff 1/0 |
| T Scream | 0xc0094a48 | 0xc004eae8 | 28.58 | Gain 100/70, Tone 100/50, Level 150/100, OnOff 1/0 |
| ZNR | 0xc0094b10 | 0xc003bec0 | 12.57 | THRSH 24/9, DETCT 1/1, Level 150/100 |
| Z Bottom | 0xc0094ca0 | 0xc004eae8 | 28.58 | Gain 100/60, Tone 100/50, Level 150/100, OnOff 1/0 |
| Z Clean | 0xc0094d68 | 0xc004eae8 | 28.58 | Gain 100/60, Tone 100/50, Level 150/100, OnOff 1/0 |
| Z Dream | 0xc0094e30 | 0xc004eae8 | 28.58 | Gain 100/60, Tone 100/50, Level 150/100, OnOff 1/0 |
| Z MP1 | 0xc0094ef8 | 0xc004eae8 | 28.58 | Gain 100/60, Tone 100/50, Level 150/100, OnOff 1/0 |
| Z Neos | 0xc0094fc0 | 0xc004eae8 | 28.58 | Gain 100/60, Tone 100/50, Level 150/100, OnOff 1/0 |
| Z Scream | 0xc0095088 | 0xc004eae8 | 28.58 | Gain 100/60, Tone 100/50, Level 150/100, OnOff 1/0 |
| Z Wild | 0xc0095150 | 0xc004eae8 | 28.58 | Gain 100/60, Tone 100/50, Level 150/100, OnOff 1/0 |
| Dist 1 | 0xc0095218 | 0xc004eae8 | 28.58 | Gain 100/60, Tone 100/50, Level 150/100, OnOff 1/0 |
| Dist+ | 0xc00952e0 | 0xc004eae8 | 28.58 | Gain 100/80, Tone 100/50, Level 150/100, OnOff 1/0 |
| FuzzSmile | 0xc00953a8 | 0xc004eae8 | 28.58 | Gain 100/70, Tone 100/50, Level 150/100, OnOff 1/0 |
| GreatMuff | 0xc0095470 | 0xc004eae8 | 28.58 | Gain 100/70, Tone 100/50, Level 150/100, OnOff 1/0 |
| MetalWRLD | 0xc0095538 | 0xc004eae8 | 28.58 | Gain 100/60, Tone 100/50, Level 150/100, OnOff 1/0 |
| Squeak | 0xc0095600 | 0xc004eae8 | 28.58 | Gain 100/40, Tone 100/50, Level 150/100 |
| DirtyGate | 0xc0095fd8 | 0xc0059400 | 12.3 | THRSH 24/9, Level 150/100, OnOff 1/0 |
| NoiseGate | 0xc0096078 | 0xc0059400 | 12.3 | THRSH 24/9, Level 150/100 |

## Ordem dos ponteiros (array em 0xC00D3870)

HW STACK, SeqFLTR, TheVibe, Room, Octave, Bomber, PhaseDly, TONE CITY, Arena, VX JMI, BGN DRIVE, Delay, PitchDly, ParaEQ, M Comp, TiledRoom, BendCho, FLG+VCho, Detune, Comp+OD, Cho+Rev, Vibrato, Comp+AWah, Comp+Phsr, WarpPhase, Comp, Phaser, T Scream, DirtyGate, Squeak, FilterDly, GraphicEQ, Chorus, Resonance, Aco.Sim, Spring, CombFLTR, MonoSynth, RingMod, PedalVx, RackComp, BitCrush, Cry, Tremolo, Step, EarlyRef, Cho+Dly, DynaDelay, TrgHldDly, PDL Pitch, AnalogDly, ModDelay, Ensemble, HD Reverb, StereoCho, MultiTapD, Flanger, PitchSHFT, Hall, Dly+Rev, HPS, ReverseDL, TapeEcho, Slicer, Air, DynaFLNGR, Z-Organ, PedalCry, OverDrive, PDL MnPit, MonoPitch, AutoWah, Lead, SlowATTCK, ExtremeDS, Dist 1, Z Wild, MetalWRLD, Dist+, FuzzSmile, GreatMuff, Governor, Z Scream, HotBox, Booster, VintageCE, Z Bottom, Z Dream, ZNR, Z Clean, Z Neos, Z MP1, DZ DRIVE, US BLUES, TW ROCK, B-BREAKER, FD VIBRO, StereoDly, MS 1959, MS CRUNCH, BG CRUNCH, DELUXE-R, TANGERINE, M-Filter, FD COMBO, VinFLNGR, RndmFLTR, NoiseGate, REVO-1, ALIEN, BG DRIVE, CAR DRIVE, (antes de ALIEN), MS DRIVE, DuoPhase, MATCH 30, VX COMBO