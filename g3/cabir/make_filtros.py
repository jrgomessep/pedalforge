#!/usr/bin/env python3
"""
make_filtros.py - tabelas dos filtros HPF/LPF do CabIR (biquads RBJ, Q=0,707,
12 dB/oitava, 44,1 kHz). Grava so b0, a1, a2 (LP: b1=2*b0, b2=b0; HP: b1=-2*b0, b2=b0)
na convencao DF2T  y = b0*x + z1;  z1 = b1*x - a1*y + z2;  z2 = b2*x - a2*y.

Posicoes do knob (0..10):
  HPF: 0 = desligado; 1..10 = 40 50 63 80 100 125 160 200 250 315 Hz
  LPF: 10 = desligado; 0..9 = 3000 3500 4000 4500 5000 6000 7000 8000 10000 12000 Hz
Saida: cabir/filtros.h (tabelas na secao .cabir_ir, junto do IR).
"""
from pathlib import Path

import numpy as np

FS = 44100.0
Q = 0.7071
HPF = [40, 50, 63, 80, 100, 125, 160, 200, 250, 315]
LPF = [3000, 3500, 4000, 4500, 5000, 6000, 7000, 8000, 10000, 12000]


def coef(kind, f):
    w = 2 * np.pi * f / FS
    c, al = np.cos(w), np.sin(w) / (2 * Q)
    a0 = 1 + al
    b0 = ((1 + c) / 2 if kind == "hp" else (1 - c) / 2) / a0
    return b0, (-2 * c) / a0, (1 - al) / a0


def main():
    linhas = []
    for nome, kind, fs in (("filtro_hpf", "hp", HPF), ("filtro_lpf", "lp", LPF)):
        vals = [coef(kind, f) for f in fs]
        for f, (b0, a1, a2) in zip(fs, vals):              # confere ganho: HP em 10 kHz e LP em 100 Hz ~ 0 dB
            z = np.exp(-1j * 2 * np.pi * (10000 if kind == "hp" else 100) / FS)
            b = (b0, 2 * b0 * (-1 if kind == "hp" else 1), b0)
            hz = (b[0] + b[1] * z + b[2] * z * z) / (1 + a1 * z + a2 * z * z)
            assert abs(20 * np.log10(abs(hz))) < 0.5, (kind, f)
        linhas.append(f"#pragma DATA_SECTION({nome}, \".cabir_ir\")\n#pragma DATA_ALIGN({nome}, 8)\n"
                      f"const float {nome}[{len(fs)}][3] = {{\n" +
                      ",\n".join(f"    {{{b0:.9e}f, {a1:.9e}f, {a2:.9e}f}}  /* {f} Hz */" for f, (b0, a1, a2) in zip(fs, vals)) +
                      "\n};\n")
    out = Path(__file__).resolve().parent / "filtros.h"
    out.write_text("/* gerado por make_filtros.py: biquads RBJ Q=0,707 a 44,1 kHz, {b0, a1, a2} */\n" + "\n".join(linhas),
                   encoding="ascii")
    print(out)


if __name__ == "__main__":
    main()
