#!/usr/bin/env python3
"""
g3_measure.py - measures the G3 CAB response with an exponential sweep (Farina).

1) Generate the sweep:
    python g3_measure.py generate testes/sweep_44k1.wav
   (44.1 kHz, mono, 24 bits, -12 dBFS, 20 Hz..20 kHz, 10 s,
    with 1 s of silence before and 3 s after)

2) Play the sweep through the G3 and record the output twice, same amp and settings:
    CAB 22 (neutral) and the target CAB (e.g. 15).

3) Analyze:
    python g3_measure.py analyze <sections> testes/rec_cab22.wav testes/rec_cab15.wav --cab 15 --png testes/cab15_medido.png

   The measured response is |H_cab| / |H_cab22|: the amp, the converters and the
   interface cancel out (as long as the amp is in its linear range: Gain at minimum).
   The plot compares it with the biquad prediction at 44.1 kHz and 48 kHz.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import fftconvolve

FS = 44100
F1, F2, T = 20.0, 20000.0, 10.0
PRE, POST = 1.0, 3.0


def sweep(fs=FS):
    t = np.arange(int(T * fs)) / fs
    L = T / np.log(F2 / F1)
    x = np.sin(2 * np.pi * F1 * L * (np.exp(t / L) - 1))
    n = int(0.05 * fs)                                   # 50 ms fades
    w = np.ones_like(x); w[:n] = np.hanning(2 * n)[:n]; w[-n:] = np.hanning(2 * n)[n:]
    x *= w
    inv = x[::-1] * np.exp(-t / L)                       # inverse filter
    return x, inv


def generate(path):
    x, _ = sweep()
    x = 10 ** (-12 / 20) * x
    y = np.concatenate([np.zeros(int(PRE * FS)), x, np.zeros(int(POST * FS))])
    path.parent.mkdir(parents=True, exist_ok=True)
    # 24 bits in int32 (scipy writes 32-bit PCM); good enough for the test
    wavfile.write(path, FS, (y * (2**31 - 1)).astype(np.int32))
    print(f"sweep: {path} ({len(y)/FS:.1f} s, {FS} Hz, -12 dBFS)")


def load_wav(path):
    fs, x = wavfile.read(path)
    if x.ndim > 1:
        x = x[:, np.argmax(np.max(np.abs(x), axis=0))]   # channel with signal
    x = x.astype(np.float64)
    if np.issubdtype(np.asarray(x).dtype, np.integer):
        pass
    x /= np.max(np.abs(x)) or 1
    if fs != FS:
        sys.exit(f"{path}: rate {fs} Hz; record the Song at {FS} Hz")
    return x


def measured_response(rec, freqs):
    _, inv = sweep()
    h = fftconvolve(rec, inv)
    k = int(np.argmax(np.abs(h)))
    seg = h[max(0, k - 256): k + int(0.2 * FS)]          # 200 ms: drops harmonics (they come earlier)
    win = np.ones(len(seg)); m = int(0.05 * FS); win[-m:] = np.hanning(2 * m)[m:]
    H = np.fft.rfft(seg * win, 1 << 16)
    f = np.fft.rfftfreq(1 << 16, 1 / FS)
    db = 20 * np.log10(np.abs(H) + 1e-12)
    return np.interp(freqs, f, db), np.max(np.abs(rec))


def analyze(a):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from g3_map_effects import Mem
    from g3_cab_response import load_cabs, response
    freqs = np.geomspace(30, 16000, 400)
    r0, _ = measured_response(load_wav(a.ref), freqs)
    r1, _ = measured_response(load_wav(a.target), freqs)
    meas = r1 - r0
    _, cabs = load_cabs(Mem(a.sections))
    blk = cabs[a.cab] if a.block is None else (lambda f: f.get("block") or f["bloco"])(__import__("json").loads(Path(a.block).read_text()))
    p44 = response(blk, freqs, 44100)[0]
    p48 = response(blk, freqs, 48000)[0]
    ref = (freqs > 200) & (freqs < 3000)
    meas -= np.mean(meas[ref]); p44 -= np.mean(p44[ref]); p48 -= np.mean(p48[ref])
    band = (freqs > 60) & (freqs < 8000)
    e44 = np.sqrt(np.mean((meas - p44)[band] ** 2)); e48 = np.sqrt(np.mean((meas - p48)[band] ** 2))
    print(f"desvio RMS medido x previsto (60 Hz-8 kHz): 44,1 kHz = {e44:.2f} dB | 48 kHz = {e48:.2f} dB")
    if a.png:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
        plt.figure(figsize=(9, 5))
        plt.semilogx(freqs, meas, label="medido (CAB / CAB 22)", lw=2)
        plt.semilogx(freqs, p44, "--", label="previsto, fs = 44,1 kHz")
        plt.semilogx(freqs, p48, ":", label="previsto, fs = 48 kHz")
        plt.grid(True, which="both", alpha=.3); plt.legend(); plt.xlabel("Hz"); plt.ylabel("dB")
        plt.title(f"CAB {a.cab}: medido x previsto"); plt.savefig(a.png, dpi=90)
        print("->", a.png)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    g = sp.add_parser("generate"); g.add_argument("output", type=Path)
    an = sp.add_parser("analyze")
    an.add_argument("sections", type=Path); an.add_argument("ref", type=Path); an.add_argument("target", type=Path)
    an.add_argument("--cab", type=int, default=15)
    an.add_argument("--block", help="json from g3_cab_fit.py (to measure after the swap)")
    an.add_argument("--png", type=Path)
    a = ap.parse_args()
    generate(a.output) if a.cmd == "generate" else analyze(a)


if __name__ == "__main__":
    main()
