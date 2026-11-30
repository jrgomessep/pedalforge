#!/usr/bin/env python3
"""
g3_ir_survey.py - evaluates a folder of IRs: how much of each fits in a G3 CAB
(6 biquads fitted by g3_cab_fit.fit) and how much is lost.

Metrics per IR:
  fs, channels, duration, t-60dB (time until the remaining energy drops 60 dB);
  cab_error  : RMS (dB) between the 1/6-octave smoothed curve and the fit
               (what g3_cab_fit already reports);
  detail     : RMS (dB) between the FINE curve (1/48 octave) and the fit,
               80 Hz..8 kHz -> detail the CAB can't reach (narrow peaks/notches);
  tail12     : % of the energy after 12 ms from the sound onset (what a ~512-tap FIR at 44.1 kHz would lose);
  max_notch  : deepest narrow notch (dB below the smoothed curve), 80 Hz..8 kHz.

Usage: python g3_ir_survey.py <irs_dir> [--csv output.csv] [--png png_dir] [--top 3]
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
        import soundfile as sf                       # reads 24-bit and truncated files
        x, fs = sf.read(str(path), dtype="float64", always_2d=True)
    except Exception:                                # noqa: BLE001
        fs, x = wavfile.read(path)
        if np.issubdtype(x.dtype, np.integer):
            x = x.astype(np.float64) / np.iinfo(x.dtype).max
        x = np.atleast_2d(x.astype(np.float64).T).T
    ch = x.shape[1]
    x = x[:, 0]
    pk = np.max(np.abs(x)) or 1
    on = int(np.argmax(np.abs(x) > pk * 0.01))      # sound onset (-40 dB from peak)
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
    ap.add_argument("folder", type=Path)
    ap.add_argument("--csv", type=Path)
    ap.add_argument("--png", type=Path)
    ap.add_argument("--top", type=int, default=3)
    a = ap.parse_args()

    rows, keep = [], {}
    for p in sorted(a.folder.glob("*.wav")):
        try:
            fs, ch, x = load(p)
        except Exception as e:                       # noqa: BLE001
            print(f"{p.name}: not read ({e})")
            continue
        t6, f48, f6 = curves(x, fs)
        off = np.mean(t6[BAND])
        t6, f48, f6 = t6 - off, f48 - off, f6 - off
        secs, rms, _ = fit(t6, restarts=6)
        fit_fine = cascade_db(secs, 0.0, FINE)
        det = float(np.sqrt(np.mean((f48 - fit_fine)[MID] ** 2)))
        notch = float(np.max((f6 - f48)[MID]))
        t60, tail = decay(x, fs)
        r = dict(ir=p.name, fs=fs, channels=ch, ms=round(1000 * len(x) / fs, 1), t60_ms=round(t60, 1),
                 cab_error=round(rms, 2), detail=round(det, 2), max_notch=round(notch, 1),
                 tail12=round(tail, 2))
        rows.append(r)
        keep[p.name] = (t6, f48, fit_fine)
        print(f"{p.name[:44]:44s} fs={fs:5d} ch={ch} {r['ms']:7.1f}ms t60={r['t60_ms']:7.1f}ms "
              f"cab={rms:5.2f} det={det:5.2f} vale={notch:5.1f} cauda12={tail:6.2f}%")

    rows.sort(key=lambda r: r["detail"], reverse=True)
    print("\nmost characteristic (most detail out of the CAB's reach):")
    for r in rows[:a.top]:
        print(f"  {r['ir']}: detalhe {r['detail']} dB, vale {r['max_notch']} dB, cauda12 {r['tail12']}%")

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
            g.set_title(f"{r['ir']}  detalhe {r['detail']} dB  cauda>12ms {r['tail12']}%")
        fig.tight_layout(); fig.savefig(a.png / "irs_top.png", dpi=90)
        print("->", a.png / "irs_top.png")


if __name__ == "__main__":
    main()
