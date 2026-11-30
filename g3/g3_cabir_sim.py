#!/usr/bin/env python3
"""
g3_cabir_sim.py - simulates, for one or more IRs, how each cabinet approach
would sound on the G3 and compares it with the full IR (frequency response only).

Variants:
  Current CAB : block of 6 biquads already fitted (json from g3_cab_fit.py)
  Hybrid 32   : the same 6 biquads + a 32-tap FIR with the "remainder"
                (IR / biquads, back to the time domain, first 32 samples,
                half-Hann window at the end) - the MultiStomp CabIR idea
  FIR N       : the IR itself truncated to N taps (half-Hann window at the end)

All at 44.1 kHz. Level matched by the 200 Hz..3 kHz average.
Error = RMS (dB) against the full IR at 1/48 octave, per band.

Usage: python g3_cabir_sim.py --ir irs/a.wav=analysis/a.json [--ir ...] --png output.png
"""
import argparse
import json
from pathlib import Path

import numpy as np

from g3_ir_survey import load
from g3_cab_fit import smooth_oct

FS = 44100
NFFT = 1 << 16
F = np.geomspace(20, 20000, 1600)
BANDS = [(80, 250, "graves"), (250, 800, "medio-graves"), (800, 2500, "medios"),
         (2500, 5000, "medio-agudos"), (5000, 10000, "agudos"), (10000, 20000, "ar")]


def biquad_H(blk, f):
    from g3_cab_response import BIQUADS
    z = np.exp(1j * 2 * np.pi * f / FS)
    h = np.ones_like(z)
    for s in BIQUADS:
        b0, b1, b2, a1, a2 = blk[s:s + 5]
        h *= (b0 + b1 / z + b2 / z**2) / (1 - a1 / z - a2 / z**2)
    return h


def fade(x, n):
    x = np.array(x[:n], dtype=float)
    m = max(2, n // 10)
    x[-m:] *= 0.5 * (1 + np.cos(np.linspace(0, np.pi, m)))
    return x


def db_curve(H_f, f_lin, frac=48):
    k = (f_lin >= 15) & (f_lin <= 21000)
    d = 20 * np.log10(np.abs(H_f[k]) + 1e-12)
    return np.interp(np.log(F), np.log(f_lin[k]), smooth_oct(f_lin[k], d, frac))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ir", action="append", required=True, help="wav=json_do_cab")
    ap.add_argument("--png", type=Path, required=True)
    a = ap.parse_args()

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(len(a.ir), 2, figsize=(15, 4.6 * len(a.ir)), squeeze=False,
                             gridspec_kw=dict(width_ratios=[3, 2]))
    flin = np.fft.rfftfreq(NFFT, 1 / FS)
    for row, spec in zip(axes, a.ir):
        wav, js = spec.split("=", 1)
        fs, _, x = load(Path(wav))
        if fs != FS:
            from scipy.signal import resample_poly
            from math import gcd
            g = gcd(FS, fs)
            x = resample_poly(x, FS // g, fs // g)
        fit = json.loads(Path(js).read_text())
        blk = fit.get("block") or fit["bloco"]      # bloco: fits saved before the English rename
        Hir = np.fft.rfft(x, NFFT)
        Hb = biquad_H(blk, flin)
        # Hybrid (short FIR + biquads) was tested on 28/11 with 32 truncated taps and with 32
        # least-squares taps over the fixed biquads: no improvement (Orange got worse). It would need
        # a joint fit; outside this simulation. See work diary.
        variants = {
            "CAB atual (6 biquads)": Hb,
            "FIR 128 taps (2,9 ms)": np.fft.rfft(fade(x, 128), NFFT),
            "FIR 256 taps (5,8 ms)": np.fft.rfft(fade(x, 256), NFFT),
            "FIR 1024 taps (23 ms)": np.fft.rfft(fade(x, 1024), NFFT),
        }
        ref = db_curve(Hir, flin)
        mid = (F >= 200) & (F <= 3000)
        ref = ref - np.mean(ref[mid])
        ax, ax2 = row
        ax.semilogx(F, ref, color="k", lw=1.0, label="IR completo")
        print(f"== {Path(wav).name}")
        print(f"{'variante':40s}" + "".join(f"{n:>13s}" for _, _, n in BANDS) + f"{'80-10k':>9s}")
        for (name, H), col in zip(variants.items(), ["C1", "C7", "C2", "C3", "C4"]):
            c = db_curve(H, flin)
            c = c - np.mean(c[mid])
            err = c - ref
            vals = [np.sqrt(np.mean(err[(F >= lo) & (F < hi)] ** 2)) for lo, hi, _ in BANDS]
            tot = np.sqrt(np.mean(err[(F >= 80) & (F < 10000)] ** 2))
            print(f"{name:40s}" + "".join(f"{v:10.1f} dB" for v in vals) + f"{tot:6.1f} dB")
            ax.semilogx(F, c, color=col, lw=1.3, label=name)
            e12 = np.sqrt(np.convolve(err ** 2, np.ones(25) / 25, mode="same"))
            ax2.semilogx(F, e12, color=col, lw=1.3, label=f"{name}: {tot:.1f} dB")
        ax.set_xlim(40, 20000); ax.set_ylim(-45, 18); ax.grid(True, which="both", alpha=.25)
        ax.legend(loc="lower left", fontsize=8); ax.set_title(Path(wav).name); ax.set_ylabel("dB")
        for lo, _, _ in BANDS[1:]:
            ax2.axvline(lo, color="gray", lw=.5, ls=":")
        ax2.set_xlim(80, 16000); ax2.set_ylim(0, 8); ax2.grid(True, which="both", alpha=.25)
        ax2.legend(loc="upper left", fontsize=8); ax2.set_title("error against the full IR (dB, local RMS)")
    fig.tight_layout()
    fig.savefig(a.png, dpi=85)
    print("->", a.png)


if __name__ == "__main__":
    main()
