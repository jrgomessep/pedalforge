import json, os, sys
from pathlib import Path
import numpy as np, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
sys.path.insert(0, str(Path(__file__).resolve().parent))
from g3_map_effects import Mem
from g3_cab_response import load_cabs, response
from g3_cabir_sim import load, biquad_H, fade, db_curve, F, FS, NFFT, BANDS
mem = Mem(Path(os.environ.get("G3_SECTIONS") or os.environ.get("G3_SECOES", Path(__file__).resolve().parent / "work" / "sections_2.10"))); ptrs, cabs = load_cabs(mem)
flin = np.fft.rfftfreq(NFFT, 1 / FS)
cases = [("Marshall G12.wav", "marshall_g12.json", 15, "Original CAB 15 (MS 1959 4x12)"),
         ("Orange 4x12 V30 shure57 cn.wav", "orange_v30.json", 14, "Original CAB 14 (MS CRUNCH 4x12)")]
fig, axes = plt.subplots(2, 1, figsize=(12, 10))
mid = (F >= 200) & (F <= 3000)
for ax, (wav, js, n, name) in zip(axes, cases):
    fs, _, x = load(Path("irs") / wav)
    Hir = np.fft.rfft(x, NFFT)
    fit = json.loads(Path("analysis/" + js).read_text())
    blk = fit.get("block") or fit["bloco"]      # bloco: fits saved before the English rename
    curves = {
        "Full IR (reference)": db_curve(Hir, flin),
        name: db_curve(biquad_H(list(cabs[n]), flin), flin),
        "IR converted to a CAB (flashed on the pedal)": db_curve(biquad_H(blk, flin), flin),
        "CabIR (1024-tap FIR)": db_curve(np.fft.rfft(fade(x, 1024), NFFT), flin),
    }
    ref = curves["Full IR (reference)"]; ref = ref - np.mean(ref[mid])
    print("==", wav)
    print(f"{'':42s}" + "".join(f"{b[2]:>13s}" for b in BANDS) + f"{'80-10k':>9s}")
    styles = [dict(color="k", lw=0.9), dict(color="C3", lw=1.8, ls="--"), dict(color="C1", lw=1.8), dict(color="C0", lw=1.3)]
    for (k, c), st in zip(curves.items(), styles):
        c = c - np.mean(c[mid]); e = c - ref
        if k != "Full IR (reference)":
            v = [np.sqrt(np.mean(e[(F >= lo) & (F < hi)] ** 2)) for lo, hi, _ in BANDS]
            t = np.sqrt(np.mean(e[(F >= 80) & (F < 10000)] ** 2))
            print(f"{k:42s}" + "".join(f"{q:10.1f} dB" for q in v) + f"{t:6.1f} dB")
            lab = f"{k}  (error {t:.1f} dB)"
        else:
            lab = k
        ax.semilogx(F, c, label=lab, **st)
    ax.set_xlim(40, 20000); ax.set_ylim(-45, 18); ax.grid(True, which="both", alpha=.25)
    ax.set_title(f"{wav}: original CAB × IR converted to a CAB × CabIR"); ax.set_ylabel("dB (level matched at 200 Hz–3 kHz)")
    ax.legend(loc="lower left", fontsize=9)
axes[1].set_xlabel("Hz")
fig.tight_layout(); fig.savefig("analysis/compare_cab_original_cab_ir_cabir.png", dpi=85)
print("ok")
