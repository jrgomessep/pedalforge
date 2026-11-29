#!/usr/bin/env python3
"""
g3_ir_survey.py - avalia uma pasta de IRs: quanto de cada um cabe num CAB da G3
(6 biquads ajustados por g3_cab_fit.fit) e quanto se perde.

Metricas por IR:
  fs, canais, duracao, t-60dB (tempo ate a energia restante cair 60 dB);
  erro_cab   : RMS (dB) entre a curva suavizada a 1/6 de oitava e o ajuste
               (o que o g3_cab_fit ja reporta);
  detalhe    : RMS (dB) entre a curva FINA (1/48 de oitava) e o ajuste,
               80 Hz..8 kHz -> detalhe que o CAB nao alcanca (picos/vales estreitos);
  cauda12    : % da energia depois de 12 ms contados do inicio do som (o que um FIR de ~512 pontos a 44,1 kHz perderia);
  vale_max   : maior vale estreito (dB abaixo da curva suavizada), 80 Hz..8 kHz.

Uso: python g3_ir_survey.py <pasta_irs> [--csv saida.csv] [--png pasta_png] [--top 3]
"""
import argparse
import csv
from pathlib import Path

import numpy as np
from scipy.io import wavfile

from g3_cab_fit import GRID, BAND, fit, smooth_oct, cascade_db

FINE = np.geomspace(40, 16000, 1200)
MID = (FINE >= 80) & (FINE <= 8000)


def load(path):
    try:
        import soundfile as sf                       # le 24 bits e arquivos truncados
        x, fs = sf.read(str(path), dtype="float64", always_2d=True)
    except Exception:                                # noqa: BLE001
        fs, x = wavfile.read(path)
        if np.issubdtype(x.dtype, np.integer):
            x = x.astype(np.float64) / np.iinfo(x.dtype).max
        x = np.atleast_2d(x.astype(np.float64).T).T
    ch = x.shape[1]
    x = x[:, 0]
    pk = np.max(np.abs(x)) or 1
    on = int(np.argmax(np.abs(x) > pk * 0.01))      # inicio do som (-40 dB do pico)
    return fs, ch, x[max(0, on - 8):]


def curves(x, fs):
    n = 1 << int(np.ceil(np.log2(max(len(x), 4096) * 2)))
    H = np.fft.rfft(x, n)
    f = np.fft.rfftfreq(n, 1 / fs)
    db = 20 * np.log10(np.abs(H) + 1e-12)
    keep = (f >= 20) & (f <= min(fs / 2, 20000))
    f, db = f[keep], db[keep]
    s6 = smooth_oct(f, db, 6)
    s48 = smooth_oct(f, db, 48)
    lg = np.log(f)
    return (np.interp(np.log(GRID), lg, s6), np.interp(np.log(FINE), lg, s48),
            np.interp(np.log(FINE), lg, s6))


def decay(x, fs):
    e = np.cumsum((x ** 2)[::-1])[::-1]
    e /= e[0] or 1
    i60 = np.argmax(e < 1e-6) if np.any(e < 1e-6) else len(x)
    i12 = int(0.012 * fs)
    tail = float(e[i12]) if i12 < len(e) else 0.0
    return 1000 * i60 / fs, 100 * tail


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pasta", type=Path)
    ap.add_argument("--csv", type=Path)
    ap.add_argument("--png", type=Path)
    ap.add_argument("--top", type=int, default=3)
    a = ap.parse_args()

    rows, keep = [], {}
    for p in sorted(a.pasta.glob("*.wav")):
        try:
            fs, ch, x = load(p)
        except Exception as e:                       # noqa: BLE001
            print(f"{p.name}: nao lido ({e})")
            continue
        t6, f48, f6 = curves(x, fs)
        off = np.mean(t6[BAND])
        t6, f48, f6 = t6 - off, f48 - off, f6 - off
        secs, rms, _ = fit(t6, restarts=6)
        fit_fine = cascade_db(secs, 0.0, FINE)
        det = float(np.sqrt(np.mean((f48 - fit_fine)[MID] ** 2)))
        vale = float(np.max((f6 - f48)[MID]))
        t60, tail = decay(x, fs)
        r = dict(ir=p.name, fs=fs, canais=ch, ms=round(1000 * len(x) / fs, 1), t60_ms=round(t60, 1),
                 erro_cab=round(rms, 2), detalhe=round(det, 2), vale_max=round(vale, 1),
                 cauda12=round(tail, 2))
        rows.append(r)
        keep[p.name] = (t6, f48, fit_fine)
        print(f"{p.name[:44]:44s} fs={fs:5d} ch={ch} {r['ms']:7.1f}ms t60={r['t60_ms']:7.1f}ms "
              f"cab={rms:5.2f} det={det:5.2f} vale={vale:5.1f} cauda12={tail:6.2f}%")

    rows.sort(key=lambda r: r["detalhe"], reverse=True)
    print("\nmais caracteristicos (maior detalhe fora do alcance do CAB):")
    for r in rows[:a.top]:
        print(f"  {r['ir']}: detalhe {r['detalhe']} dB, vale {r['vale_max']} dB, cauda12 {r['cauda12']}%")

    if a.csv:
        with a.csv.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader(); w.writerows(rows)
    if a.png:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        a.png.mkdir(parents=True, exist_ok=True)
        top = rows[:a.top]
        fig, ax = plt.subplots(len(top), 1, figsize=(10, 3.4 * len(top)), squeeze=False)
        for k, r in enumerate(top):
            t6, f48, ff = keep[r["ir"]]
            g = ax[k][0]
            g.semilogx(FINE, f48, lw=.8, label="IR (1/48 oit.)")
            g.semilogx(FINE, ff, lw=1.6, label="CAB ajustado")
            g.set_ylim(-45, 15); g.grid(True, which="both", alpha=.3); g.legend(loc="lower left")
            g.set_title(f"{r['ir']}  detalhe {r['detalhe']} dB  cauda>12ms {r['cauda12']}%")
        fig.tight_layout(); fig.savefig(a.png / "irs_top.png", dpi=90)
        print("->", a.png / "irs_top.png")


if __name__ == "__main__":
    main()
