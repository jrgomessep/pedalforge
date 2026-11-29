#!/usr/bin/env python3
"""
g3_measure.py - mede a resposta do CAB da G3 com sweep exponencial (Farina).

1) Gerar o sweep:
    python g3_measure.py gerar testes/sweep_44k1.wav
   (44,1 kHz, mono, 24 bits, -12 dBFS, 20 Hz..20 kHz, 10 s,
    com 1 s de silencio antes e 3 s depois)

2) Tocar o sweep pela G3 e gravar a saida duas vezes, mesmo amp e ajustes:
    CAB 22 (neutro) e CAB alvo (ex.: 15).

3) Analisar:
    python g3_measure.py analisar <secoes> testes/rec_cab22.wav testes/rec_cab15.wav --cab 15 --png testes/cab15_medido.png

   A resposta medida e |H_cab| / |H_cab22|: o amp, os conversores e a interface
   se cancelam (desde que o amp esteja no regime linear: Gain no minimo).
   O grafico compara com a previsao dos biquads a 44,1 kHz e a 48 kHz.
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
    n = int(0.05 * fs)                                   # fades de 50 ms
    w = np.ones_like(x); w[:n] = np.hanning(2 * n)[:n]; w[-n:] = np.hanning(2 * n)[n:]
    x *= w
    inv = x[::-1] * np.exp(-t / L)                       # filtro inverso
    return x, inv


def gerar(path):
    x, _ = sweep()
    x = 10 ** (-12 / 20) * x
    y = np.concatenate([np.zeros(int(PRE * FS)), x, np.zeros(int(POST * FS))])
    path.parent.mkdir(parents=True, exist_ok=True)
    # 24 bits em int32 (scipy grava PCM de 32 bits); suficiente para o teste
    wavfile.write(path, FS, (y * (2**31 - 1)).astype(np.int32))
    print(f"sweep: {path} ({len(y)/FS:.1f} s, {FS} Hz, -12 dBFS)")


def ler(path):
    fs, x = wavfile.read(path)
    if x.ndim > 1:
        x = x[:, np.argmax(np.max(np.abs(x), axis=0))]   # canal com sinal
    x = x.astype(np.float64)
    if np.issubdtype(np.asarray(x).dtype, np.integer):
        pass
    x /= np.max(np.abs(x)) or 1
    if fs != FS:
        sys.exit(f"{path}: taxa {fs} Hz; grave a Song em {FS} Hz")
    return x


def resposta(rec, freqs):
    _, inv = sweep()
    h = fftconvolve(rec, inv)
    k = int(np.argmax(np.abs(h)))
    seg = h[max(0, k - 256): k + int(0.2 * FS)]          # 200 ms: descarta harmonicos (vem antes)
    win = np.ones(len(seg)); m = int(0.05 * FS); win[-m:] = np.hanning(2 * m)[m:]
    H = np.fft.rfft(seg * win, 1 << 16)
    f = np.fft.rfftfreq(1 << 16, 1 / FS)
    db = 20 * np.log10(np.abs(H) + 1e-12)
    return np.interp(freqs, f, db), np.max(np.abs(rec))


def analisar(a):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from g3_map_effects import Mem
    from g3_cab_response import load_cabs, response
    freqs = np.geomspace(30, 16000, 400)
    r0, _ = resposta(ler(a.ref), freqs)
    r1, _ = resposta(ler(a.alvo), freqs)
    med = r1 - r0
    _, cabs = load_cabs(Mem(a.secoes))
    blk = cabs[a.cab] if a.bloco is None else __import__("json").loads(Path(a.bloco).read_text())["bloco"]
    p44 = response(blk, freqs, 44100)[0]
    p48 = response(blk, freqs, 48000)[0]
    ref = (freqs > 200) & (freqs < 3000)
    med -= np.mean(med[ref]); p44 -= np.mean(p44[ref]); p48 -= np.mean(p48[ref])
    banda = (freqs > 60) & (freqs < 8000)
    e44 = np.sqrt(np.mean((med - p44)[banda] ** 2)); e48 = np.sqrt(np.mean((med - p48)[banda] ** 2))
    print(f"desvio RMS medido x previsto (60 Hz-8 kHz): 44,1 kHz = {e44:.2f} dB | 48 kHz = {e48:.2f} dB")
    if a.png:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
        plt.figure(figsize=(9, 5))
        plt.semilogx(freqs, med, label="medido (CAB / CAB 22)", lw=2)
        plt.semilogx(freqs, p44, "--", label="previsto, fs = 44,1 kHz")
        plt.semilogx(freqs, p48, ":", label="previsto, fs = 48 kHz")
        plt.grid(True, which="both", alpha=.3); plt.legend(); plt.xlabel("Hz"); plt.ylabel("dB")
        plt.title(f"CAB {a.cab}: medido x previsto"); plt.savefig(a.png, dpi=90)
        print("->", a.png)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    g = sp.add_parser("gerar"); g.add_argument("saida", type=Path)
    an = sp.add_parser("analisar")
    an.add_argument("secoes", type=Path); an.add_argument("ref", type=Path); an.add_argument("alvo", type=Path)
    an.add_argument("--cab", type=int, default=15)
    an.add_argument("--bloco", help="json do g3_cab_fit.py (para medir depois da troca)")
    an.add_argument("--png", type=Path)
    a = ap.parse_args()
    gerar(a.saida) if a.cmd == "gerar" else analisar(a)


if __name__ == "__main__":
    main()
