"""List the address constants (MVK + MVKH pairs per register) and B14-relative accesses in a
code range of a dis6x listing, plus the value B14 gets at boot.
Usage: g5_consts.py <dir_with_.dis> <start_hex> <length>
The .dis listings are TI dis6x output for the firmware sections (TI's C6000 CGT)."""
import re
import sys
from pathlib import Path

LINE = re.compile(r"^([0-9a-f]{8})\s+[0-9a-f]+\s+(?:\|\|)?\s*(\S+)\s+(.*)$")


def load(d):
    rows = []
    for f in sorted(Path(d).glob("*.dis")):
        for ln in f.read_text(errors="replace").splitlines():
            m = LINE.match(ln.strip())
            if m:
                rows.append((int(m.group(1), 16), m.group(2), m.group(3).strip()))
    rows.sort()
    return rows


def consts(rows, lo, hi):
    low, out, b14 = {}, [], []
    for a, op, args in rows:
        if not lo <= a < hi:
            continue
        mm = re.match(r"(0x[0-9a-f]+|-?\d+),(\w+)$", args)
        if op.startswith("MVK.") and mm:
            v = int(mm.group(1), 0) & 0xFFFFFFFF
            low[mm.group(2)] = v
        elif op.startswith("MVKH") and mm:
            r = mm.group(2)
            v = (int(mm.group(1), 0) & 0xFFFF0000) | (low.get(r, 0) & 0xFFFF)
            out.append((a, v))
        for m in re.finditer(r"\*\+B14\[(\d+)\]|\*\+B14\((\d+)\)", args):
            off = int(m.group(1)) * (4 if "LDW" in op or "STW" in op else 1) if m.group(1) else int(m.group(2))
            b14.append((a, op, off))
    return out, b14


rows = load(sys.argv[1])
lo = int(sys.argv[2], 16)
hi = lo + int(sys.argv[3], 0)
c, b = consts(rows, lo, hi)
print("constants:", " ".join(f"{v:#010x}" for _, v in c))
print("B14 accesses:", " ".join(f"{op.split('.')[0]}+{o:#x}" for _, op, o in b))
bv = [(a, args) for a, op, args in rows if op.startswith(("MVK", "MVKH")) and args.endswith(",B14")]
print("B14 set at boot:", bv[:4])
