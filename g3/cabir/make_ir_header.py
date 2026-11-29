#!/usr/bin/env python3
"""
make_ir_header.py - converts an IR (.wav) into an int16 C table for CabIR.

- resamples to 44.1 kHz if needed; uses channel 1; truncates to N taps with a
  Hann half-window over the last 10% (avoids a step at the end);
- normalizes the average gain from 200 Hz to 3 kHz to 0 dB (the effect's Level compensates);
- quantizes to int16 with a shared scale: h[k] = table[k] * ESCALA.

Output: a .h with  #define <NAME>_N, #define <NAME>_ESCALA (float) and
const short <name>[N] in the ".cabir_ir" section (build_cabir.py links that
section into the free space along with the code).

Usage: python cabir/make_ir_header.py irs/Marshall\\ G12.wav --nome ir_marshall --n 1024 --saida cabir/ir_marshall.h
"""
import argparse
import sys
from math import gcd
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from g3_ir_survey import load                                   # noqa: E402

FS = 44100


def converte(x, fs, n, normalizar=True):
    """IR (float, any fs) -> (q int16[n], scale, quantization error in dB).
    Also used by the loader (g3_loader_nucleo.py)."""
    if fs != FS:
        from scipy.signal import resample_poly
        g = gcd(FS, fs)
        x = resample_poly(x, FS // g, fs // g)
    h = np.zeros(n)
    m = min(n, len(x))
    h[:m] = x[:m]
    t = max(2, n // 10)
    h[-t:] *= 0.5 * (1 + np.cos(np.linspace(0, np.pi, t)))
    if normalizar:
        f = np.fft.rfftfreq(1 << 15, 1 / FS)
        H = np.abs(np.fft.rfft(h, 1 << 15))
        band = (f >= 200) & (f <= 3000)
        h /= np.sqrt(np.mean(H[band] ** 2))                     # average gain 200 Hz..3 kHz = 0 dB
    esc = (np.max(np.abs(h)) or 1.0) / 32767.0
    q = np.round(h / esc).astype(np.int16)
    err = 20 * np.log10(np.sqrt(np.mean((q * esc - h) ** 2)) / (np.sqrt(np.mean(h ** 2)) or 1) + 1e-30)
    return q, esc, err


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wav", type=Path)
    ap.add_argument("--nome", required=True)
    ap.add_argument("--n", type=int, default=1024)
    ap.add_argument("--saida", type=Path, required=True)
    a = ap.parse_args()

    fs, _, x = load(a.wav)
    q, esc, err = converte(x, fs, a.n)
    nm = a.nome
    linhas = [", ".join(str(v) for v in q[i:i + 16]) for i in range(0, a.n, 16)]
    a.saida.write_text(
        f"/* gerado por make_ir_header.py a partir de {a.wav.name}: {a.n} pontos a 44,1 kHz,\n"
        f"   ganho 200 Hz-3 kHz normalizado a 0 dB; erro de quantizacao {err:.1f} dB */\n"
        f"#define {nm.upper()}_N {a.n}\n#define {nm.upper()}_ESCALA {esc:.9e}f\n"
        f"#pragma DATA_SECTION({nm}, \".cabir_ir\")\n#pragma DATA_ALIGN({nm}, 8)\n"
        f"const short {nm}[{a.n}] = {{\n" + ",\n".join("    " + l for l in linhas) + "\n};\n",
        encoding="ascii")
    print(f"{a.saida}: {a.n} pontos, escala {esc:.3e}, erro de quantizacao {err:.1f} dB")


if __name__ == "__main__":
    main()
