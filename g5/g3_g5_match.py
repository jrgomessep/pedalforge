"""Find the G5 counterpart of a G3 code address by matching instruction sequences with
addresses and constants masked.
Usage: g3_g5_match.py <g3_addr_hex> [window_instr] [--g3 <dir_dis_g3>] [--g5 <dir_dis_g5>]
Defaults: g3/work/dis_2.10 and g5/work/dis_1.20 (TI dis6x listings of the firmware sections)."""
import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

LINE = re.compile(r"^([0-9a-f]{8})\s+([0-9a-f]+)\s+(\|\|)?\s*(?:\[\s*!?[A-Z0-9]+\]\s+)?(\S+)\s*(.*)$")


def load(d):
    rows = []
    for f in sorted(Path(d).glob("*.dis")):
        if f.name.startswith(("sec17", "sec15")):          # identical tail section; skip
            continue
        for ln in f.read_text(errors="replace").splitlines():
            m = LINE.match(ln.strip())
            if m and not m.group(4).startswith("."):
                op = m.group(4)
                args = re.sub(r"0x[0-9a-f]+|-?\b\d+\b", "#", m.group(5))
                rows.append((int(m.group(1), 16), f"{op} {args}"))
    rows.sort()
    return rows


ap = argparse.ArgumentParser()
ap.add_argument("addr", help="G3 code address (hex)")
ap.add_argument("window", nargs="?", type=int, default=24, help="instructions compared")
ap.add_argument("--g3", type=Path, default=ROOT / "g3" / "work" / "dis_2.10")
ap.add_argument("--g5", type=Path, default=ROOT / "g5" / "work" / "dis_1.20")
a = ap.parse_args()
g3, g5 = load(a.g3), load(a.g5)
target = int(a.addr, 16)
w = a.window
i3 = next(i for i, (a, _) in enumerate(g3) if a >= target)
pad = g3[i3:i3 + w]
sig = [s for _, s in pad]
idx = {}
for i in range(len(g5) - w):
    if g5[i][1] == sig[0]:
        idx.setdefault(sig[0], []).append(i)
best = []
for i in idx.get(sig[0], []):
    score = sum(1 for k in range(w) if g5[i + k][1] == sig[k])
    best.append((score, g5[i][0]))
best.sort(reverse=True)
print(f"G3 {target:#x} ({pad[0][1]}): best G5 matches (score/{w}):", [(s, hex(a)) for s, a in best[:4]])
