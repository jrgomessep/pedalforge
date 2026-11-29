import json, os, sys
from pathlib import Path
import numpy as np, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
sys.path.insert(0, str(Path(__file__).resolve().parent))
from g3_map_effects import Mem
from g3_cab_response import load_cabs, response
from g3_cabir_sim import load, biquad_H, fade, db_curve, F, FS, NFFT, BANDS
mem = Mem(Path(os.environ.get("G3_SECOES", Path(__file__).resolve().parent / "work" / "secoes_2.10"))); ptrs, cabs = load_cabs(mem)
flin = np.fft.rfftfreq(NFFT, 1 / FS)
casos = [("Marshall G12.wav", "marshall_g12.json", 15, "CAB 15 original (MS 1959 4x12)"),
         ("Orange 4x12 V30 shure57 cn.wav", "orange_v30.json", 14, "CAB 14 original (MS CRUNCH 4x12)")]
fig, axes = plt.subplots(2, 1, figsize=(12, 10))
mid = (F >= 200) & (F <= 3000)
for ax, (wav, js, n, nome) in zip(axes, casos):
    fs, _, x = load(Path("irs") / wav)
    Hir = np.fft.rfft(x, NFFT)
    blk = json.loads(Path("analises/" + js).read_text())["bloco"]
    curvas = {
        "IR completo (referência)": db_curve(Hir, flin),
        nome: db_curve(biquad_H(list(cabs[n]), flin), flin),
        "IR convertido em CAB (gravado no pedal)": db_curve(biquad_H(blk, flin), flin),
        "CabIR (FIR 1024 pontos)": db_curve(np.fft.rfft(fade(x, 1024), NFFT), flin),
    }
    ref = curvas["IR completo (referência)"]; ref = ref - np.mean(ref[mid])
    print("==", wav)
    print(f"{'':42s}" + "".join(f"{b[2]:>13s}" for b in BANDS) + f"{'80-10k':>9s}")
    estilos = [dict(color="k", lw=0.9), dict(color="C3", lw=1.8, ls="--"), dict(color="C1", lw=1.8), dict(color="C0", lw=1.3)]
    for (k, c), st in zip(curvas.items(), estilos):
        c = c - np.mean(c[mid]); e = c - ref
        if k != "IR completo (referência)":
            v = [np.sqrt(np.mean(e[(F >= lo) & (F < hi)] ** 2)) for lo, hi, _ in BANDS]
            t = np.sqrt(np.mean(e[(F >= 80) & (F < 10000)] ** 2))
            print(f"{k:42s}" + "".join(f"{q:10.1f} dB" for q in v) + f"{t:6.1f} dB")
            lab = f"{k}  (erro {t:.1f} dB)"
        else:
            lab = k
        ax.semilogx(F, c, label=lab, **st)
    ax.set_xlim(40, 20000); ax.set_ylim(-45, 18); ax.grid(True, which="both", alpha=.25)
    ax.set_title(f"{wav}: CAB original × IR convertido em CAB × CabIR"); ax.set_ylabel("dB (nível igualado 200 Hz–3 kHz)")
    ax.legend(loc="lower left", fontsize=9)
axes[1].set_xlabel("Hz")
fig.tight_layout(); fig.savefig("analises/comparativo_cab_original_cab_ir_cabir.png", dpi=85)
print("ok")
