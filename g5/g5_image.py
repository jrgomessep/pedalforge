#!/usr/bin/env python3
"""
g5_image.py - builds a modified Zoom G5 (1.20) firmware image. Does NOT write anything
to the pedal.

Two kinds of change, alone or together:
  --cab N=cab.json / --label N=L1/L2/L3   IR in place of a CAB (data only, same size).
      The G5 has the same 23 CABs as the G3, so blocks fitted by g3/g3_cab_fit.py or the
      G3 loader work unchanged. Labels only use texts that already exist in the firmware.
  --cabir project.json                     CabIR in place of Bomber (ID 9), with the IRs of
      a G3 loader project (only its "irs" list is used). Uses the precompiled
      g5/cabir_model_g5.json: audio code in Bomber's area, a new AIS section at
      0xC0190000 with the UI code, filters, IR bank and names. The display art is made
      from Z-Organ's (g3/cabir/make_art.py) and written over Bomber's art (it fits, so it
      costs the section nothing); Bomber's image struct gets Z-Organ's knob boxes, as on
      the G3. --no-art keeps Bomber's picture.

  --nam capture.nam --nam-ir a.wav ...     NAM + IR in place of Bomber (ID 9): g5/nam_g5.py's
      template (g3/nam/nam_g3.c built for the G5) with the capture's weights and up to 14 IRs
      fitted to biquads, all in the new section. Knobs Input, Mix, Level, IR, HPF, LPF; the
      IR knob shows the cabinet's name, as CabIR's.
  --nam-built nam.json                      the same, from a section the app already assembled
      (nam_g5.assemble): nam.json = {section: file next to it, sym, n_irs, cost, name}.

  --zero-section                            growth test without CabIR: the same new
      section, all zeros (loaded into free RAM nobody reads). Proves that an image bigger
      than the original flashes on the G5 before any new code runs.

CabIR and --zero-section make the image grow. G5 flash map (from the 2 MB dump, see
g5/README.md): the image is written at 0x25000, the flash is free (FF) from 0x12F000 and the
presets start at 0x1D0000. The new section is zero-padded so the image ends exactly at
0x136000 (a 4 KB sector start, as the G3 needed: an image ending at 0xF2108 hung its
bootloader at "Now Writing"). That fills the free RAM window 0xC0190000..0xC0198000 almost
to the end (30,068 B), so the RAM window is the real limit, not the flash.

Output (in a folder OUTSIDE the project):
    bin_resource_mod.bin        the modified BIN resource (AIS stream)
    <updater>_MODIFIED.exe    the updater with it
    report.json                 hashes, every patch (before/after) and checks

Usage:
    python g5_image.py <updater.exe> <output_dir> [--cab 15=cab.json] [--label 15=L1/L2/L3]
                        [--cabir project.json | --zero-section] [--flash-end 0x136000]
"""
import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
for _p in (HERE.parent / "loader", HERE.parent / "g3", HERE.parent / "g3" / "cabir"):
    sys.path.insert(0, str(_p))
import update as up                         # noqa: E402  (PE helpers)
import core                                  # noqa: E402  (IR processing, Model, Project)
import pedals                                  # noqa: E402
from g3_map_effects import Mem                 # noqa: E402
from make_art import build_art, custom_art     # noqa: E402

G5 = pedals.G5
EXE_SHA, BIN_SHA = G5.exe_sha, G5.bin_sha
REC = 48                                       # effect/knob record size on the G5
N_CABS = 23
CAB_PTRS_SRC = 0xC011B740                      # .cinit source (section 9): 23 pointers to the blocks
CAB_NAMES_SRC = 0xC0121948                     # .cinit source (section 9): 3 text pointers per CAB
SEC_CONST = 7                                  # section with the CAB blocks and the texts
IDS = 0xC011F830                               # ID array: entry = the effect's OnOff record
ID_ZORGAN, TARGET_ID = 2, 9                      # CabIR takes Bomber's entry with Z-Organ's setup
FREE_RAM = (0xC0190000, 0xC0198000)
FLASH_IMAGE = G5.flash_image                 # 0x25000: where the bootloader writes the image (2 MB dump)
FLASH_END = G5.flash_end                       # 0x136000: default end of a grown image (4 KB sector start)
FLASH_LIMIT = G5.flash_limit                 # 0x1CF000: keeps 4 KB free before the presets at 0x1D0000
UI = ((0xC006AC90, "cabir_cond", 0xC005C014), (0xC006AD04, "cabir_draw", 0xC000E560))
IMG_SIZE = 212                                  # image struct: ID, 1, 0, 128, 64, art, x, y, n boxes, (knob, x, y, font)...
IMG_ZORGAN, TARGET_IMG = 0xC008887C, 0xC00886D4  # the G3 layout with each field widened to 32 bits
ART_TARGET, ART_TARGET_SIZE = 0xC00B91E8, 536     # Bomber's art (529 B RLE + zeros; Bomber's OnOff record follows)
UI_CMPEQ = (0xC006ACA4, bytes.fromhex("5a2a0100"), bytes.fromhex("5aa30400"))   # CMPEQ.L2 9,B0,B0 -> MVK.L2 1,B0
MODEL = G5.model
AIS_SECTION_LOAD, AIS_JUMP_CLOSE = 0x58535901, 0x58535906


def sha(b):
    return hashlib.sha256(b).hexdigest()


def stable(blk):
    worst = 0.0
    for s in range(13, 48, 5):
        _, _, _, a1, a2 = blk[s:s + 5]
        worst = max(worst, max(abs(np.roots([1, -a1, -a2])), default=0))
    return worst


def knobs_cabir(mem, zorgan, n_irs):
    """The 4 CabIR knob records, built from Z-Organ's as on the G3 (f14_knobs.json):
    IR = 'Upper' renamed (max n-1, default 0), HPF (default 0), LPF (default 10 = off), Level (last).
    48-byte layout: name[12], max @12, default @16, max copy @20, handler @28, flags @44."""
    rec = {}
    for i in range(6):                          # Z-Organ has 6 knobs (no OnOff record after Level)
        r = mem.raw(zorgan + 2 * REC + REC * i, REC)
        rec[r[:12].split(b"\0")[0].decode()] = bytearray(r)
    if list(rec) != ["Upper", "Lower", "Dry", "HPF", "LPF", "Level"]:
        raise SystemExit(f"unexpected Z-Organ records: {list(rec)}")
    ir, hpf, lpf, lvl = rec["Upper"], rec["HPF"], rec["LPF"], rec["Level"]
    ir[0:12] = b"IR".ljust(12, b"\0")
    struct.pack_into("<III", ir, 12, n_irs - 1, 0, 0)
    struct.pack_into("<I", hpf, 16, 0)
    struct.pack_into("<I", lpf, 16, 10)
    for r in (ir, hpf, lpf):
        if struct.unpack_from("<I", r, 44)[0] & 4:
            raise SystemExit("only Level may carry the last-knob mark")
    if not struct.unpack_from("<I", lvl, 44)[0] & 4:
        raise SystemExit("Z-Organ's Level does not carry the last-knob mark (bit 0x04)")
    return [bytes(ir), bytes(hpf), bytes(lpf), bytes(lvl)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("updater", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--cab", action="append", default=[], help="N=cab.json")
    ap.add_argument("--label", action="append", default=[], help="N=L1/L2/L3")
    ap.add_argument("--cabir", type=Path, help="loader project (.json) with the CabIR IRs")
    ap.add_argument("--name", default="CabIR")
    ap.add_argument("--no-art", action="store_true", help="CabIR keeps Bomber's picture")
    ap.add_argument("--nam", type=Path, help="A2 Lite capture (.nam): NAM + IR in place of Bomber")
    ap.add_argument("--nam-ir", type=Path, action="append", default=[], help="IR (.wav) for the NAM, up to 14")
    ap.add_argument("--nam-built", type=Path, help="nam.json of a section assembled by nam_g5.assemble")
    ap.add_argument("--nam-name", default="NAM", help="effect name (1 to 7 characters)")
    ap.add_argument("--nam-cost", type=float, help="declared DSP cost (default: the option's, as on the G3)")
    ap.add_argument("--zero-section", action="store_true",
                    help="growth test: new section with zeros only, no CabIR")
    ap.add_argument("--flash-end", type=lambda s: int(s, 0), default=FLASH_END,
                    help=f"the image is padded to end here (default {FLASH_END:#x})")
    a = ap.parse_args()
    if not (a.cab or a.label or a.cabir or a.nam or a.nam_built or a.zero_section):
        ap.error("nothing to do: use --cab, --label, --cabir, --nam and/or --zero-section")
    if sum(map(bool, (a.cabir, a.nam, a.nam_built, a.zero_section))) > 1:
        ap.error("--cabir, --nam, --nam-built and --zero-section do not go together")
    if len(a.nam_ir) > 14:
        ap.error("--nam-ir: up to 14")
    if not 1 <= len(a.nam_name) <= 7 or not a.nam_name.isascii():
        ap.error("--nam-name: 1 to 7 ASCII characters")
    if a.flash_end % 4 or not FLASH_IMAGE < a.flash_end <= FLASH_LIMIT:
        ap.error(f"--flash-end must be a multiple of 4 and up to {FLASH_LIMIT:#x}")
    proj = HERE.parent.resolve()
    out = a.output.resolve()
    if out == proj or proj in out.parents:
        sys.exit("pick an output folder outside the project (Zoom material does not go into git)")

    exe = bytearray(a.updater.read_bytes())
    if sha(exe) != EXE_SHA:
        sys.exit("this file is not the original 'Zoom G5 System v1.20 Updater.exe' (different SHA-256)")
    pe, opt, psecs = up._pe(exe)
    rsrc_rva, _ = struct.unpack_from("<II", exe, opt + 96 + 16)
    rva, size = struct.unpack_from("<II", exe, up._bin_entry(exe, psecs, rsrc_rva))
    off = up._rva_off(psecs, rva)
    blob = bytes(exe[off:off + size])
    if sha(blob) != BIN_SHA:
        sys.exit("the updater's BIN resource is not the expected 1.20")
    mem = Mem.from_ais(blob)
    mod = bytearray(blob)
    patches = []

    def file_off(addr):
        i, _, o = mem.find(addr)
        return mem.file_off[i] + o

    def patch(addr, new, desc, old=None):
        fo = file_off(addr)
        old = mem.raw(addr, len(new)) if old is None else old
        if bytes(mod[fo:fo + len(old)]) != old or mem.raw(addr, len(old)) != old:
            sys.exit(f"{desc}: old bytes do not match at {addr:#x}")
        if any(fo < int(p["bin_off"], 16) + p["size"] and int(p["bin_off"], 16) < fo + len(new) for p in patches):
            sys.exit(f"{desc}: overlaps another patch")
        mod[fo:fo + len(new)] = new
        patches.append(dict(desc=desc, addr=hex(addr), bin_off=hex(fo), size=len(new),
                            before=old.hex(), after=bytes(new).hex()))

    def ui_patch(sym, cond, draw):
        """The knob page's 2 CALLPs -> cond/draw (ui_stubs), CMPEQ 9 -> MVK 1."""
        for (addr, _, old_target_addr), s in zip(UI, (cond, draw)):
            old_word = mem.u32(addr)
            cst = (old_word >> 7) & 0x1FFFFF
            cst = cst - (1 << 21) if cst & (1 << 20) else cst
            if ((addr & ~31) + 4 * cst) & 0xFFFFFFFF != old_target_addr or (old_word & 0x7C) != 0x10:
                sys.exit(f"{addr:#x} is not the expected CALLP")
            new_word = (old_word & ~(0x1FFFFF << 7)) | ((((sym[s] - (addr & ~31)) >> 2) & 0x1FFFFF) << 7)
            patch(addr, struct.pack("<I", new_word), f"UI: CALLP {old_target_addr:#x} -> {s}")
        patch(UI_CMPEQ[0], UI_CMPEQ[2], "UI: CMPEQ.L2 9,B0,B0 -> MVK.L2 1,B0", old=UI_CMPEQ[1])

    def art_patch(art, title):
        """The effect's display art over Bomber's, and Bomber's image struct = Z-Organ's boxes."""
        zi, ai = mem.raw(IMG_ZORGAN, IMG_SIZE), mem.raw(TARGET_IMG, IMG_SIZE)
        cab = struct.pack("<4I", 1, 0, 128, 64)
        if (struct.unpack_from("<I", zi, 0)[0] != ID_ZORGAN or struct.unpack_from("<I", ai, 0)[0] != TARGET_ID
                or zi[4:20] != cab or ai[4:20] != cab or struct.unpack_from("<I", ai, 20)[0] != ART_TARGET
                or struct.unpack_from("<I", zi, 20)[0] != G5.zorgan_art):
            sys.exit("Z-Organ/Bomber image structs do not match")
        if struct.unpack_from("<I", zi, 32)[0] != 3 or struct.unpack_from("<I", ai, 32)[0] != 3:
            sys.exit("image struct with a box count other than 3")
        if sum(d.count(struct.pack("<I", ART_TARGET)) for _, _, d in mem.secs) != 1:
            sys.exit("Bomber's art has other references")
        if len(art) > ART_TARGET_SIZE or mem.raw(ART_TARGET + ART_TARGET_SIZE, 6) != b"OnOff\0":
            sys.exit(f"{title} art with {len(art)} B does not fit in place of Bomber's ({ART_TARGET_SIZE} B)")
        patch(ART_TARGET, art, f"{title} art ({len(art)} B) in place of Bomber's")
        ni = bytearray(zi[4:])
        struct.pack_into("<I", ni, 16, ART_TARGET)
        patch(TARGET_IMG + 4, bytes(ni), f"Bomber: image struct = Z-Organ's (boxes), art -> {title}'s")

    def bomber_zorgan():
        target_entry, zo_entry = mem.u32(IDS + 4 * TARGET_ID), mem.u32(IDS + 4 * ID_ZORGAN)
        d_target, d_zo = mem.raw(target_entry + REC, REC), mem.raw(zo_entry + REC, REC)
        if d_target[:12] != b"Bomber".ljust(12, b"\0") or d_zo[:12] != b"Z-Organ".ljust(12, b"\0"):
            sys.exit("Bomber/Z-Organ descriptors do not match")
        if mem.raw(target_entry + 2 * REC + REC * 7, 6) != b"OnOff\0":
            sys.exit("Bomber does not have the expected 7 knobs")
        return target_entry, zo_entry, d_target, d_zo

    # ---- CABs
    ptrs = [mem.u32(CAB_PTRS_SRC + 4 * k) for k in range(N_CABS)]
    if any(mem.section_of(p) != SEC_CONST for p in ptrs):
        sys.exit("CAB table not where expected")
    for spec in a.cab:
        n, js = spec.split("=", 1)
        n = int(n)
        if not 0 <= n < 22:
            sys.exit("CAB must be 0..21 (22 is the neutral/OFF one)")
        fit = json.loads(Path(js).read_text(encoding="utf-8"))
        new = bytes.fromhex(fit.get("block_hex") or fit["bloco_hex"])   # bloco_hex: fits saved before the English rename
        if len(new) != 220:
            sys.exit(f"{js}: block with {len(new)} B (expected 220)")
        r = stable(struct.unpack("<55f", new))
        if r >= 0.9999:
            sys.exit(f"{js}: bloco instavel (raio {r:.5f})")
        patch(ptrs[n], new, f"CAB {n} <- {Path(js).name} (raio {r:.5f})")

    texts = {}
    _, base, d7 = next(s for s in mem.secs if s[0] == SEC_CONST)
    seg_start = 0
    for k, b in enumerate(d7):
        if b == 0:
            t = d7[seg_start:k]
            if t and all(32 <= c < 127 for c in t):
                texts.setdefault(t.decode(), base + seg_start)
            seg_start = k + 1
    for spec in a.label:
        n, lin = spec.split("=", 1)
        n, lin = int(n), lin.split("/")
        if len(lin) != 3:
            sys.exit("--label needs 3 lines: N=L1/L2/L3")
        short = [t for t in lin if t not in texts]
        if short:
            sys.exit(f"label of CAB {n}: texts that do not exist in the firmware: {short}")
        patch(CAB_NAMES_SRC + 12 * n, struct.pack("<3I", *(texts[t] for t in lin)),
              f"CAB {n}: label {'/'.join(lin)}")

    # ---- CabIR
    section, sec_lo = None, FREE_RAM[0]
    if a.zero_section:
        section = b""
    if a.cabir:
        model = core.Model.load(MODEL)
        project = core.Project.load(a.cabir)
        if not project.irs:
            sys.exit(f"{a.cabir}: the project has no IRs")
        if len(project.irs) > model.nir_max:
            sys.exit(f"no maximo {model.nir_max} IRs")
        proc = []
        for k, ir in enumerate(project.irs):
            ir.validate()
            r = core.process(ir)
            proc.append((r["q"], r["scl"], tuple(ir.lines)))
            print(f"IR {k}: {ir.file_name()} -> {ir.taps} taps, '{' / '.join(ir.lines)}', "
                  f"tail cut {r['tail_pct']:.2f}%")
        section = model.build_section(proc, b"")
        sec_lo = model.sec_lo
        if sec_lo != FREE_RAM[0] or len(section) > model.sec_tam or sec_lo + len(section) > FREE_RAM[1]:
            sys.exit(f"new section with {len(section)} B: past the limit ({model.sec_tam} B)")
        sym = model.sym
        target_entry, zo_entry = mem.u32(IDS + 4 * TARGET_ID), mem.u32(IDS + 4 * ID_ZORGAN)
        d_target, d_zo = mem.raw(target_entry + REC, REC), mem.raw(zo_entry + REC, REC)
        if d_target[:12] != b"Bomber".ljust(12, b"\0") or d_zo[:12] != b"Z-Organ".ljust(12, b"\0"):
            sys.exit("Bomber/Z-Organ descriptors do not match")
        p24_target = struct.unpack_from("<I", d_target, 32)[0]
        if p24_target != model.code_addr:
            sys.exit(f"Bomber's audio routine at {p24_target:#x}, the model expects {model.code_addr:#x}")
        if mem.raw(target_entry + 2 * REC + REC * 7, 6) != b"OnOff\0":
            sys.exit("Bomber does not have the expected 7 knobs")
        patch(model.code_addr, model.code, f"CabIR code ({len(model.code)} B) in Bomber's area")
        patch(target_entry, mem.raw(zo_entry, REC), "Bomber: OnOff record = Z-Organ's")
        nd = bytearray(d_zo)
        name = a.name.encode("ascii")
        if not 1 <= len(name) <= 9:
            sys.exit("--name with 1 to 9 characters")
        nd[0:12] = name.ljust(12, b"\0")
        struct.pack_into("<I", nd, 32, sym["cabir_p24"])
        patch(target_entry + REC, bytes(nd), f"Bomber: descriptor = Z-Organ's, name {a.name}, "
                                         f"audio -> cabir_p24={sym['cabir_p24']:#x}")
        for i, r in enumerate(knobs_cabir(mem, zo_entry, len(proc))):
            patch(target_entry + 2 * REC + REC * i, r, f"Bomber: knob {i} = {r[:12].split(bytes(1))[0].decode()}")
        ui_patch(sym, "cabir_cond", "cabir_draw")
        if not a.no_art:
            art_patch(build_art(mem, G5.zorgan_art)[0], "CabIR")

    # ---- NAM + IR
    if a.nam or a.nam_built:
        import nam_g5
        if a.nam_built:
            built = json.loads(a.nam_built.read_text(encoding="utf-8"))
            section = (a.nam_built.parent / built["section"]).read_bytes()
            sym = {k: int(v) for k, v in built["sym"].items()}
            n_irs, cost, nam_name = int(built["n_irs"]), float(built["cost"]), built.get("name", "NAM")
            print(f"NAM: section assembled by the app ({len(section)} B, {n_irs} IRs)")
        else:
            import build_nam as bn
            tpl_path = nam_g5.template_path("full")
            tpl = json.loads(tpl_path.read_text(encoding="utf-8"))
            try:
                weights, meta = bn.read_capture(a.nam)
            except ValueError as e:
                sys.exit(str(e))
            for f in a.nam_ir:
                if not f.is_file():
                    sys.exit(f"--nam-ir: {f} not found")
            irs = bn.fit_irs(a.nam_ir) if a.nam_ir else []
            section, sym, info = nam_g5.assemble(tpl, weights, irs)
            n_irs, nam_name = len(irs), a.nam_name
            cost = a.nam_cost if a.nam_cost is not None else nam_g5.COST
            print(f"NAM {a.nam.name} ({meta.get('name') or '-'}), template {tpl_path.name}, "
                  f"weight sum {info['weight_sum']}, IRs {info['ir_names']}")
        if not 1 <= len(nam_name) <= 7 or not nam_name.isascii():
            sys.exit("NAM name: 1 to 7 ASCII characters")
        sec_lo = nam_g5.SEC_LO
        if len(section) > nam_g5.SEC_MAX:
            sys.exit(f"new section with {len(section)} B: past the limit ({nam_g5.SEC_MAX} B)")
        if not all(sec_lo <= sym[k] < sec_lo + len(section) for k in ("nam_p24", "nam_cond", "nam_draw")):
            sys.exit("NAM symbols outside the section")
        target_entry, zo_entry, d_target, d_zo = bomber_zorgan()
        patch(target_entry, mem.raw(zo_entry, REC), "Bomber: OnOff record = Z-Organ's")
        nd = bytearray(d_zo)
        nd[0:12] = nam_name.encode("ascii").ljust(12, b"\0")
        struct.pack_into("<I", nd, 32, sym["nam_p24"])
        struct.pack_into("<f", nd, 40, cost)
        patch(target_entry + REC, bytes(nd), f"Bomber: descriptor = Z-Organ's, name {nam_name}, "
                                         f"audio -> nam_p24={sym['nam_p24']:#x}, cost {cost:.2f}")
        rec = [bytearray(mem.raw(zo_entry + 2 * REC + REC * i, REC)) for i in range(6)]
        names = [r[:12].split(b"\0")[0].decode() for r in rec]
        if names != ["Upper", "Lower", "Dry", "HPF", "LPF", "Level"]:
            sys.exit(f"unexpected Z-Organ records: {names}")
        knobs = nam_g5.knobs(n_irs)
        for i, (kname, src, kmax, kdef) in enumerate(knobs):
            r = bytearray(rec[src])
            r[0:12] = kname.encode("ascii").ljust(12, b"\0")
            struct.pack_into("<II", r, 12, kmax, kdef)
            if kname == "IR":
                struct.pack_into("<I", r, 20, 0)            # as CabIR's IR record
            flags = struct.unpack_from("<I", r, 44)[0]
            last = i == len(knobs) - 1
            struct.pack_into("<I", r, 44, (flags | 4) if last else (flags & ~4))
            patch(target_entry + 2 * REC + REC * i, bytes(r),
                  f"Bomber: knob {i} = {kname} (Z-Organ's {names[src]}, max {kmax}, default {kdef}"
                  f"{', last' if last else ''})")
        ui_patch(sym, "nam_cond", "nam_draw")
        art_patch(custom_art(mem, nam_name, ("IN", "MIX", "LVL"), G5.zorgan_art)[0], nam_name)

    mod = bytes(mod)
    m2 = Mem.from_ais(mod)
    if [(i, x) for i, x, _ in m2.secs] != [(i, x) for i, x, _ in mem.secs]:
        sys.exit("sections changed after the patches")
    dif = [i for i in range(len(blob)) if blob[i] != mod[i]]
    ranges = [(int(p["bin_off"], 16), int(p["bin_off"], 16) + p["size"]) for p in patches]
    if any(not any(lo <= i < hi for lo, hi in ranges) for i in dif):
        sys.exit("bytes changed outside the requested patches")

    new_sec = None
    if section is not None:                         # extra SectionLoad before the JumpClose
        jc = len(mod) - 8
        if struct.unpack_from("<I", mod, jc)[0] != AIS_JUMP_CLOSE:
            sys.exit("the stream does not end in JumpClose")
        short = a.flash_end - FLASH_IMAGE - (jc + 12 + len(section) + 8)
        if short < 0:
            sys.exit(f"the image goes {-short} B past the end {a.flash_end:#x}")
        if sec_lo + len(section) + short > FREE_RAM[1]:
            sys.exit("padding up to the requested end would go past the free RAM window")
        section += bytes(short)
        if not section:
            sys.exit("empty new section")
        print(f"new section padded with {short} B of zeros (image ends in flash at {a.flash_end:#x})")
        lo, hi = sec_lo, sec_lo + len(section)
        if any(lo < x + len(d) and x < hi for _, x, d in mem.secs):
            sys.exit("the new section overlaps a loaded section")
        mod = mod[:jc] + struct.pack("<III", AIS_SECTION_LOAD, lo, len(section)) + section + mod[jc:]
        m3 = Mem.from_ais(mod)
        if m3.raw(lo, len(section)) != section:
            sys.exit("new section read back different")
        if FLASH_IMAGE + len(mod) != a.flash_end:
            sys.exit("image end in flash differs from the requested one")
        new_sec = dict(addr=hex(lo), end=hex(hi), size=len(section), sha256=sha(section))
        print(f"new section {lo:#x}..{hi:#x} ({len(section)} B); image {len(mod)} B (original {len(blob)} B)")

    out.mkdir(parents=True, exist_ok=True)
    (out / "bin_resource_mod.bin").write_bytes(mod)
    new_exe, mode = up.build_updater(mod, a.updater, G5)
    up.check_build(new_exe, mod)
    exe_name = a.updater.stem + "_MODIFIED.exe"
    (out / exe_name).write_bytes(new_exe)
    print(f"updater built ({mode}) -> {out / exe_name}")
    report = dict(warning="MODIFIED G5 IMAGE. Do not flash it without a verified flash backup.",
               original_updater=EXE_SHA, original_bin=BIN_SHA, modified_bin=sha(mod),
               modified_exe=sha(new_exe),
               bin_size=len(mod), bytes_changed=len(dif), patches=patches, new_section=new_sec,
               flash=dict(start=hex(FLASH_IMAGE), end=hex(FLASH_IMAGE + len(mod))))
    (out / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    for p in patches:
        print(f"  {p['addr']} ({p['size']} B): {p['desc']}")
    print(f"{len(patches)} alteracoes; BIN {sha(mod)[:16]}...")


if __name__ == "__main__":
    main()
