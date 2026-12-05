#!/usr/bin/env python3
"""
g3_cab_fit.py - fits a cabinet IR to the 55 floats of a Zoom G3 CAB.

The generated block copies from CAB 22 (the neutral one) everything that isn't a biquad:
header (0..4), delays (5..8), delay gains (9..12 = 0) and the
mix (48..49 = 0 / 1). That way only the direct path is active, which is the
only configuration whose effect we know. Biquads 13..42 get the
fit; the 7th (43..47) stays neutral, as in all original CABs.

Fitted topology (RBJ cookbook): high-pass, low-pass and 4 peaking.
Block convention: b0 b1 b2 a1 a2 with y = b0x+b1x1+b2x2 + a1y1 + a2y2.

Level: the passband gain (200 Hz..3 kHz average) is matched to the median
of the 22 original CABs (0..21), so the volume doesn't jump when switching CABs.
[HYPOTHESIS] block index 2 may also be a gain; it is copied from CAB 22.

Usage (numpy, scipy, matplotlib):
    python g3_cab_fit.py <sections_dir> --ir cabinet.wav --out cab.json [--png cab.png]
    python g3_cab_fit.py <sections_dir> --self-test        # refits the original CABs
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
GRID = np.geomspace(40, 16000, 240)          # fitting grid
BAND = (GRID >= 200) & (GRID <= 3000)        # band used for the level


# ------------------------------------------------------------------ RBJ biquads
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
    return [b[0], b[1], b[2], -a[1] / a[0], -a[2] / a[0]]   # block sign


KINDS = ["hp", "lp", "pk", "pk", "pk", "pk"]


def unpack(p):
    """p = [fhp,qhp, flp,qlp, (f,q,g)x4, ganho_db] (f as log10)."""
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


LO = [np.log10(20), 0.4, np.log10(1500), 0.4] + [np.log10(60), 0.3, -18] * 4 + [-40]
HI = [np.log10(300), 2.0, np.log10(15000), 2.5] + [np.log10(12000), 8.0, 18] * 4 + [40]


def starts(target_db, restarts=12, seed=1):
    """The starting points of the restarts, drawn in the same order as always (same seed, same fit)."""
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(restarts):
        p0 = [np.log10(70), 0.7, np.log10(5000), 0.8]
        for f in (120, 500, 2000, 4000):
            p0 += [np.log10(f * rng.uniform(0.6, 1.6)), rng.uniform(0.7, 2.5), 0.0]
        p0 += [float(np.mean(target_db[BAND]))]
        out.append(np.clip(p0, np.array(LO) + 1e-6, np.array(HI) - 1e-6))
    return out


def solve(target_db, p0):
    """One restart: (cost, parameters)."""
    res = least_squares(lambda p: cascade_db(*unpack(p), GRID) - target_db, p0,
                        bounds=(LO, HI), loss="soft_l1", f_scale=2.0, max_nfev=4000)
    return float(res.cost), res.x


def fit(target_db, restarts=12, seed=1, progress=None, pool=None):
    """Best of `restarts` least-squares fits. progress(done, total) after each restart.
    pool: an optional concurrent.futures executor to run the restarts side by side; the result is
    the same as running them in order (lowest cost, the earlier restart on a tie)."""
    p0s = starts(target_db, restarts, seed)
    results = [None] * len(p0s)
    if pool is None:
        for k, p0 in enumerate(p0s):
            results[k] = solve(target_db, p0)
            if progress:
                progress(k + 1, len(p0s))
    else:
        from concurrent.futures import as_completed
        futs = {pool.submit(solve, target_db, p0): k for k, p0 in enumerate(p0s)}
        for done, fut in enumerate(as_completed(futs), 1):
            results[futs[fut]] = fut.result()
            if progress:
                progress(done, len(p0s))
    best = min(range(len(results)), key=lambda k: (results[k][0], k))
    secs, g = unpack(results[best][1])
    secs[0] = [c * 10 ** (g / 20) if i < 3 else c for i, c in enumerate(secs[0])]   # gain in the 1st biquad
    err = cascade_db(secs, 0.0, GRID) - target_db
    return secs, float(np.sqrt(np.mean(err**2))), float(np.max(np.abs(err)))


# ------------------------------------------------------------------ target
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
    ap.add_argument("sections", type=Path)
    ap.add_argument("--ir", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--png", type=Path)
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()

    mem = Mem(a.sections)
    ptrs, cabs = load_cabs(mem)
    neutral = cabs[22]
    ref = reference_level(cabs)

    if a.self_test:
        print(f"reference level (median of CABs 0..21, 200 Hz-3 kHz): {ref:.2f} dB")
        for k in range(22):
            tgt = response(cabs[k], GRID, FS)[0]
            secs, rms, mx = fit(tgt, restarts=6)
            print(f"CAB {k:2d}: RMS error {rms:5.2f} dB  max {mx:5.2f} dB")
        return

    if not a.ir or not a.out:
        ap.error("use --ir and --out, or --self-test")
    tgt, fs_ir = ir_target(a.ir)
    tgt = tgt - np.mean(tgt[BAND]) + ref          # match the level
    secs, rms, mx = fit(tgt)
    blk = build_block(neutral, secs)
    rmax = check_stable(blk)
    if rmax >= 0.9999:
        raise SystemExit(f"unstable fit (radius {rmax:.5f}); nothing was written")
    raw = struct.pack("<55f", *blk)
    a.out.write_text(json.dumps(dict(ir=str(a.ir), fs_ir=fs_ir, fs_target=FS, rms_error_db=round(rms, 2),
                                     max_error_db=round(mx, 2), max_pole_radius=round(rmax, 5),
                                     block_hex=raw.hex(), block=blk), indent=1))
    print(f"fit: RMS error {rms:.2f} dB, max {mx:.2f} dB, radius {rmax:.5f} -> {a.out}")

    if a.png:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        plt.figure(figsize=(9, 5))
        plt.semilogx(GRID, tgt, label="IR (1/6 oit.)")
        plt.semilogx(GRID, response(blk, GRID, FS)[0], label="7 biquads (bloco G3)")
        plt.grid(True, which="both", alpha=.3); plt.legend(); plt.xlabel("Hz"); plt.ylabel("dB")
        plt.title(f"{a.ir.name}: RMS error {rms:.2f} dB")
        plt.savefig(a.png, dpi=90)
        print("->", a.png)


if __name__ == "__main__":
    main()
