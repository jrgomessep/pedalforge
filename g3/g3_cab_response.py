#!/usr/bin/env python3
"""
g3_cab_response.py - resposta em frequencia dos 23 gabinetes (CAB) dos amps.

Le a tabela de ponteiros 0xC00BA498 (iniciada pelo .cinit) e os blocos de
55 floats na secao 9. Calcula so a cascata dos biquads (indices 13..47).
O caminho com atrasos (indices 5..12) e a mistura (48..49) NAO entram:
o papel deles ainda nao foi confirmado na rotina de audio.

Convencao testada: y = b0 x + b1 x1 + b2 x2 + a1 y1 + a2 y2 (a1, a2 com o
sinal de realimentacao ja aplicado, como no bloco). O script confere a
estabilidade (raio dos polos < 1) e avisa se falhar.

Uso (precisa de numpy e matplotlib):
    python g3_cab_response.py <pasta_secoes> <pasta_saida> [--fs 44100]
"""
import argparse
import csv
import struct
from pathlib import Path

import numpy as np

from g3_map_effects import Mem

CAB_TABLE = 0xC00BA498
N_CABS = 23
BIQUADS = [(13 + 5 * k) for k in range(7)]   # inicio de cada biquad


def cinit_read(mem, addr, n):
    for c in mem.cinit():
        if c["dest"] <= addr and addr + n <= c["dest"] + c["size"]:
            return mem.raw(c["src"] + addr - c["dest"], n)
    raise KeyError(hex(addr))


def load_cabs(mem):
    ptrs = struct.unpack(f"<{N_CABS}I", cinit_read(mem, CAB_TABLE, 4 * N_CABS))
    return ptrs, [struct.unpack("<55f", mem.raw(p, 220)) for p in ptrs]


def response(block, freqs, fs):
    z = np.exp(1j * 2 * np.pi * freqs / fs)
    h = np.ones_like(z)
    worst = 0.0
    for s in BIQUADS:
        b0, b1, b2, a1, a2 = block[s:s + 5]
        worst = max(worst, max(abs(np.roots([1, -a1, -a2])), default=0))
        h *= (b0 + b1 / z + b2 / z**2) / (1 - a1 / z - a2 / z**2)
    return 20 * np.log10(np.abs(h) + 1e-12), worst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("secoes", type=Path)
    ap.add_argument("saida", type=Path)
    ap.add_argument("--fs", type=float, default=44100.0)
    a = ap.parse_args()
    a.saida.mkdir(parents=True, exist_ok=True)

    mem = Mem(a.secoes)
    ptrs, cabs = load_cabs(mem)
    freqs = np.geomspace(20, a.fs / 2 * 0.999, 600)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(6, 4, figsize=(16, 18), sharex=True, sharey=True)
    rows = []
    for k, (p, blk) in enumerate(zip(ptrs, cabs)):
        db, rmax = response(blk, freqs, a.fs)
        db_norm = db - db[np.argmin(abs(freqs - 1000))]
        pk = freqs[np.argmax(db_norm)]
        above = freqs[(freqs > pk) & (db_norm < db_norm.max() - 6)]
        lp = above[0] if len(above) else float("nan")
        ints = [struct.unpack("<I", struct.pack("<f", x))[0] for x in blk[5:9]]
        rows.append(dict(cab=k, addr=hex(p), pico_hz=round(pk), menos6db_acima_hz=round(lp) if lp == lp else "",
                         faixa_db=round(db_norm.max() - db_norm.min(), 1), raio_polo_max=round(rmax, 5),
                         atrasos=ints, mistura=[round(blk[48], 3), round(blk[49], 3)]))
        ax = axes.flat[k]
        ax.semilogx(freqs, db_norm)
        ax.set_title(f"CAB {k}  {p:#x}" + ("  INSTAVEL" if rmax >= 1 else ""), fontsize=9)
        ax.grid(True, which="both", alpha=0.3)
        ax.set_ylim(-40, 20)
    axes.flat[-1].axis("off")
    fig.suptitle(f"Zoom G3 2.10 - gabinetes (so biquads 13..47), fs={a.fs:.0f} Hz, 0 dB em 1 kHz")
    fig.tight_layout()
    png = a.saida / "g3_cabs.png"
    fig.savefig(png, dpi=80)

    with open(a.saida / "g3_cabs.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r)
    print("->", png)


if __name__ == "__main__":
    main()
