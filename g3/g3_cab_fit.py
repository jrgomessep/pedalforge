#!/usr/bin/env python3
"""
g3_cab_fit.py - ajusta um IR de gabinete aos 55 floats de um CAB da Zoom G3.

O bloco gerado copia do CAB 22 (o neutro) tudo o que nao e biquad:
cabecalho (0..4), atrasos (5..8), ganhos dos atrasos (9..12 = 0) e a
mistura (48..49 = 0 / 1). Assim so o caminho direto fica ativo, que e a
unica configuracao cujo efeito conhecemos. Os biquads 13..42 recebem o
ajuste; o 7o (43..47) fica neutro, como em todos os CABs originais.

Topologia ajustada (cookbook do RBJ): passa-altas, passa-baixas e 4 peaking.
Convencao do bloco: b0 b1 b2 a1 a2 com y = b0x+b1x1+b2x2 + a1y1 + a2y2.

Nivel: o ganho de banda passante (media 200 Hz..3 kHz) e igualado a mediana
dos 22 CABs originais (0..21), para o volume nao saltar ao trocar de CAB.
[HIPOTESE] o indice 2 do bloco tambem pode ser um ganho; ele e copiado do CAB 22.

Uso (numpy, scipy, matplotlib):
    python g3_cab_fit.py <pasta_secoes> --ir gabinete.wav --out cab.json [--png cab.png]
    python g3_cab_fit.py <pasta_secoes> --self-test        # reajusta os CABs originais
"""
import argparse
import json
import struct
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares
from scipy.io import wavfile

from g3_map_effects import Mem
from g3_cab_response import load_cabs, response, BIQUADS

FS = 44100.0
GRID = np.geomspace(40, 16000, 240)          # grade de ajuste
BAND = (GRID >= 200) & (GRID <= 3000)        # banda usada para o nivel


# ------------------------------------------------------------------ biquads RBJ
def rbj(kind, f, q, gdb=0.0, fs=FS):
    w = 2 * np.pi * f / fs
    cw, sw = np.cos(w), np.sin(w)
    al = sw / (2 * q)
    A = 10 ** (gdb / 40)
    if kind == "hp":
        b = [(1 + cw) / 2, -(1 + cw), (1 + cw) / 2]; a = [1 + al, -2 * cw, 1 - al]
    elif kind == "lp":
        b = [(1 - cw) / 2, 1 - cw, (1 - cw) / 2]; a = [1 + al, -2 * cw, 1 - al]
    else:  # peaking
        b = [1 + al * A, -2 * cw, 1 - al * A]; a = [1 + al / A, -2 * cw, 1 - al / A]
    b = np.array(b) / a[0]
    return [b[0], b[1], b[2], -a[1] / a[0], -a[2] / a[0]]   # sinal do bloco


KINDS = ["hp", "lp", "pk", "pk", "pk", "pk"]


def unpack(p):
    """p = [fhp,qhp, flp,qlp, (f,q,g)x4, ganho_db] (f em log10)."""
    secs = [rbj("hp", 10 ** p[0], p[1]), rbj("lp", 10 ** p[2], p[3])]
    for k in range(4):
        f, q, g = p[4 + 3 * k: 7 + 3 * k]
        secs.append(rbj("pk", 10 ** f, q, g))
    return secs, p[-1]


def cascade_db(secs, gain_db, freqs, fs=FS):
    z = np.exp(1j * 2 * np.pi * freqs / fs)
    h = np.full_like(z, 10 ** (gain_db / 20))
    for b0, b1, b2, a1, a2 in secs:
        h *= (b0 + b1 / z + b2 / z**2) / (1 - a1 / z - a2 / z**2)
    return 20 * np.log10(np.abs(h) + 1e-12)


def fit(target_db, restarts=12, seed=1):
    rng = np.random.default_rng(seed)
    lo = [np.log10(20), 0.4, np.log10(1500), 0.4] + [np.log10(60), 0.3, -18] * 4 + [-40]
    hi = [np.log10(300), 2.0, np.log10(15000), 2.5] + [np.log10(12000), 8.0, 18] * 4 + [40]
    best = None
    for r in range(restarts):
        p0 = [np.log10(70), 0.7, np.log10(5000), 0.8]
        for f in (120, 500, 2000, 4000):
            p0 += [np.log10(f * rng.uniform(0.6, 1.6)), rng.uniform(0.7, 2.5), 0.0]
        p0 += [float(np.mean(target_db[BAND]))]
        p0 = np.clip(p0, np.array(lo) + 1e-6, np.array(hi) - 1e-6)
        res = least_squares(lambda p: cascade_db(*unpack(p), GRID) - target_db, p0,
                            bounds=(lo, hi), loss="soft_l1", f_scale=2.0, max_nfev=4000)
        if best is None or res.cost < best.cost:
            best = res
    secs, g = unpack(best.x)
    secs[0] = [c * 10 ** (g / 20) if i < 3 else c for i, c in enumerate(secs[0])]   # ganho no 1o biquad
    err = cascade_db(secs, 0.0, GRID) - target_db
    return secs, float(np.sqrt(np.mean(err**2))), float(np.max(np.abs(err)))


# ------------------------------------------------------------------ alvo
def smooth_oct(freqs, db, frac=6):
    p = 10 ** (db / 10)
    out = np.empty_like(db)
    for i, f in enumerate(freqs):
        m = (freqs >= f * 2 ** (-0.5 / frac)) & (freqs <= f * 2 ** (0.5 / frac))
        out[i] = 10 * np.log10(np.mean(p[m]) + 1e-20)
    return out


def ir_target(path):
    fs, x = wavfile.read(path)
    x = x.astype(np.float64)
    if x.ndim > 1:
        x = x[:, 0]
    if np.issubdtype(np.asarray(wavfile.read(path)[1]).dtype, np.integer):
        x /= np.max(np.abs(x)) or 1
    n = 1 << int(np.ceil(np.log2(max(len(x), 4096) * 2)))
    H = np.fft.rfft(x, n)
    f = np.fft.rfftfreq(n, 1 / fs)
    db = 20 * np.log10(np.abs(H) + 1e-12)
    keep = (f >= 20) & (f <= min(fs / 2, 20000))
    sm = smooth_oct(f[keep], db[keep])
    return np.interp(np.log(GRID), np.log(f[keep]), sm), fs


def reference_level(cabs):
    lv = [np.mean(response(c, GRID, FS)[0][BAND]) for c in cabs[:22]]
    return float(np.median(lv))


def build_block(neutral, secs):
    blk = list(neutral)
    for k, s in enumerate(secs):
        blk[BIQUADS[k]:BIQUADS[k] + 5] = [float(np.float32(v)) for v in s]
    blk[BIQUADS[6]:BIQUADS[6] + 5] = [1.0, 0.0, 0.0, 0.0, 0.0]
    return blk


def check_stable(blk):
    r = 0.0
    for s in BIQUADS:
        a1, a2 = blk[s + 3], blk[s + 4]
        r = max(r, max(abs(np.roots([1, -a1, -a2]))))
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("secoes", type=Path)
    ap.add_argument("--ir", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--png", type=Path)
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()

    mem = Mem(a.secoes)
    ptrs, cabs = load_cabs(mem)
    neutral = cabs[22]
    ref = reference_level(cabs)

    if a.self_test:
        print(f"nivel de referencia (mediana dos CABs 0..21, 200 Hz-3 kHz): {ref:.2f} dB")
        for k in range(22):
            tgt = response(cabs[k], GRID, FS)[0]
            secs, rms, mx = fit(tgt, restarts=6)
            print(f"CAB {k:2d}: erro RMS {rms:5.2f} dB  max {mx:5.2f} dB")
        return

    if not a.ir or not a.out:
        ap.error("use --ir e --out, ou --self-test")
    tgt, fs_ir = ir_target(a.ir)
    tgt = tgt - np.mean(tgt[BAND]) + ref          # iguala o nivel
    secs, rms, mx = fit(tgt)
    blk = build_block(neutral, secs)
    rmax = check_stable(blk)
    if rmax >= 0.9999:
        raise SystemExit(f"ajuste instavel (raio {rmax:.5f}); nada foi gravado")
    raw = struct.pack("<55f", *blk)
    a.out.write_text(json.dumps(dict(ir=str(a.ir), fs_ir=fs_ir, fs_alvo=FS, erro_rms_db=round(rms, 2),
                                     erro_max_db=round(mx, 2), raio_polo_max=round(rmax, 5),
                                     bloco_hex=raw.hex(), bloco=blk), indent=1))
    print(f"ajuste: erro RMS {rms:.2f} dB, max {mx:.2f} dB, raio {rmax:.5f} -> {a.out}")

    if a.png:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        plt.figure(figsize=(9, 5))
        plt.semilogx(GRID, tgt, label="IR (1/6 oit.)")
        plt.semilogx(GRID, response(blk, GRID, FS)[0], label="7 biquads (bloco G3)")
        plt.grid(True, which="both", alpha=.3); plt.legend(); plt.xlabel("Hz"); plt.ylabel("dB")
        plt.title(f"{a.ir.name}: erro RMS {rms:.2f} dB")
        plt.savefig(a.png, dpi=90)
        print("->", a.png)


if __name__ == "__main__":
    main()
