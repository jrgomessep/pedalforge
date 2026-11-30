"""G5 survey with the 48-byte record layout (hypothesis from ZNR at 0xC00CCAD8):
  descriptor: @0 name[12]  @12 u32 (=165?)  @28 ptr init  @32 ptr audio  @40 float cost
  parameter : @0 name[12]  @12 u32 max  @16 u32 default
Usage: g5_survey.py <bin_resource.bin>"""
import collections
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "g3"))
from g3_map_effects import Mem             # noqa: E402

REC = 48
m = Mem.from_ais(open(sys.argv[1], "rb").read())
secs = [(a, d) for _, a, d in m.secs]
hi = max(a + len(d) for a, d in secs)
ptr_ok = lambda p: 0xC0000000 <= p < hi or 0x11800000 <= p < 0x11820000


def rd(addr, n):
    for a, d in secs:
        if a <= addr < a + len(d):
            return d[addr - a:addr - a + n]


def name(r):
    z = r[:12].find(b"\0")
    if z <= 0 or any(r[z:12]) or not re.fullmatch(rb"[ -~]+", r[:z]):
        return None
    return r[:z].decode()


hdrs = []
for a, d in secs:
    for off in range(0, len(d) - REC, 4):
        r = d[off:off + REC]
        nm = name(r)
        if not nm:
            continue
        pi, pa = struct.unpack_from("<II", r, 28)
        cost = struct.unpack_from("<f", r, 40)[0]
        if ptr_ok(pi) and ptr_ok(pa) and 0 < cost < 400:
            hdrs.append(dict(addr=a + off, name=nm, init=pi, audio=pa, cost=cost, u12=struct.unpack_from("<I", r, 12)[0]))
c = collections.Counter(h["u12"] for h in hdrs)
print("u12 histogram:", c.most_common(4))
main = sorted((h for h in hdrs if h["u12"] == c.most_common(1)[0][0]), key=lambda h: h["addr"])
print(f"descriptors: {len(main)}  {main[0]['addr']:#x}..{main[-1]['addr']:#x}")

for h in main:                             # parameters follow the descriptor until OnOff
    h["params"] = []
    for k in range(1, 20):
        r = rd(h["addr"] + REC * k, REC)
        nm = r and name(r)
        if not nm:
            break
        h["params"].append(dict(name=nm, max=struct.unpack_from("<I", r, 12)[0], default=struct.unpack_from("<I", r, 16)[0]))
        if nm == "OnOff":
            break
    # OnOff record sits right BEFORE the descriptor (as in G3: entry = OnOff, entry+0x28 = descriptor)
    prev = rd(h["addr"] - REC, REC)
    h["onoff_before"] = bool(prev) and prev[:6] == b"OnOff\0"

print("OnOff right before descriptor:", sum(h["onoff_before"] for h in main), "of", len(main))
onoffs = {h["addr"] - REC for h in main if h["onoff_before"]}
best = (0, 0)
for a, d in secs:                          # longest run of pointers to those OnOff records = the ID array
    run = 0
    for off in range(0, len(d) - 4, 4):
        if struct.unpack_from("<I", d, off)[0] in onoffs:
            run += 1
            if run > best[1]:
                best = (a + off - 4 * (run - 1), run)
        else:
            run = 0
print(f"ID array (OnOff pointers): {best[0]:#x}, {best[1]} entries")
byaddr = {h["addr"] - REC: h for h in main}
ids = [byaddr.get(struct.unpack("<I", rd(best[0] + 4 * i, 4))[0]) for i in range(best[1])]
amps = [h for h in main if any(p["name"] == "CAB" for p in h["params"])]
print(f"amps with a CAB knob: {len(amps)}; CAB max: {sorted(set(p['max'] for h in amps for p in h['params'] if p['name'] == 'CAB'))}")
print("audio routines shared:", sum(1 for v in collections.Counter(h['audio'] for h in main).values() if v > 1))
print("\nID name  cost  init  audio  params")
for i, h in enumerate(ids):
    if h:
        print(f"{i:3d} {h['name']:10s} {h['cost']:6.2f} {h['init']:#x} {h['audio']:#x}  " +
              ", ".join(f"{p['name']} {p['max']}/{p['default']}" for p in h["params"]))
