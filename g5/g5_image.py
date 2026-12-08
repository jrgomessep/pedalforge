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

  --nam capture.nam --nam-ir a.wav ...     NAM + IR in place of Bomber (ID 9), or of Z-Organ (2)
      or MonoSynth (11) with --nam-host: g5/nam_g5.py's template (g3/nam/nam_g3.c built for
      the G5) with the capture's weights and up to 14 IRs fitted to biquads, all in a new
      section at 0xC0190000. Knobs Input, Mix, Level, IR, HPF, LPF; the IR knob shows the
      cabinet's name, as CabIR's.

  --cabir and --nam together: each takes a different host (--cabir-host, --nam-host, among
      Bomber 9, Z-Organ 2, MonoSynth 11). The knob page's calls go to the NAM section's
      dispatcher, which knows both IDs (nam_ui_cfg). Both share the free RAM window: the NAM
      0xC0190000..0xC0195000, CabIR 0xC0195000..0xC0198000 (g5/cabir_model_g5_dual.json, up
      to 4 IRs). CabIR's audio code always sits in Bomber's area, so a Bomber that hosts
      neither becomes "Vazio" (dry). Each display art goes over its host's own art.
  --nam-built nam.json                      the same, from a section the app already assembled
      (nam_g5.assemble): nam.json = {section: file next to it, sym, n_irs, cost, name}.

  --zero-section                            growth test without CabIR: the same new
      section, all zeros (loaded into free RAM nobody reads). Proves that an image bigger
      than the original flashes on the G5 before any new code runs.

CabIR, the NAM and --zero-section make the image grow. G5 flash map (from the 2 MB dump, see
g5/README.md): the image is written at 0x25000, the flash is free (FF) from 0x12F000 and the
presets start at 0x1D0000. The new section is zero-padded so the image ends exactly at
0x136000 (a 4 KB sector start, as the G3 needed: an image ending at 0xF2108 hung its
bootloader at "Now Writing"). That fills the free RAM window 0xC0190000..0xC0198000 almost
to the end (30,068 B), so the RAM window is the real limit, not the flash. With the NAM
section too, the image ends at the next 4 KB sector start (the last new section is padded).

Output (in a folder OUTSIDE the project):
    bin_resource_mod.bin        the modified BIN resource (AIS stream)
    <updater>_MODIFIED.exe    the updater with it
    report.json                 hashes, every patch (before/after) and checks

Usage:
    python g5_image.py <updater.exe> <output_dir> [--cab 15=cab.json] [--label 15=L1/L2/L3]
                        [--cabir project.json [--cabir-host 9]] [--nam capture.nam [--nam-host 2]]
                        [--zero-section] [--flash-end 0x136000]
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
# effects that may give their entry to CabIR or the NAM: name, knob records, image struct
HOSTS = {9: ("Bomber", 7, 0xC00886D4), 2: ("Z-Organ", 6, 0xC008887C), 11: ("MonoSynth", 6, 0xC00887A8)}
FLASH_IMAGE = G5.flash_image                 # 0x25000: where the bootloader writes the image (2 MB dump)
FLASH_END = G5.flash_end                       # 0x136000: default end of a grown image (4 KB sector start)
FLASH_LIMIT = G5.flash_limit                 # 0x1CF000: keeps 4 KB free before the presets at 0x1D0000
UI = ((0xC006AC90, "cabir_cond", 0xC005C014), (0xC006AD04, "cabir_draw", 0xC000E560))
IMG_SIZE = 212                                  # image struct: ID, 1, 0, 128, 64, art, x, y, n boxes, (knob, x, y, font)...
IMG_ZORGAN = 0xC008887C                         # Z-Organ image struct: the G3 layout with each field widened to 32 bits
UI_CMPEQ = (0xC006ACA4, bytes.fromhex("5a2a0100"), bytes.fromhex("5aa30400"))   # CMPEQ.L2 9,B0,B0 -> MVK.L2 1,B0
MODEL = G5.model
MODEL_DUAL = HERE / "cabir_model_g5_dual.json"   # CabIR beside the NAM (g5/cabir_g5.py --dual)
AIS_SECTION_LOAD, AIS_JUMP_CLOSE = 0x58535901, 0x58535906


def sha(b):
    return hashlib.sha256(b).hexdigest()


def stable(blk):
    worst = 0.0
    for s in range(13, 48, 5):
        _, _, _, a1, a2 = blk[s:s + 5]
        worst = max(worst, max(abs(np.roots([1, -a1, -a2])), default=0))
    return worst


def branch_target(code, code_addr, stub):
    """Target of the first B .S2 displacement in the 4 words from stub (CabIR's ui_stubs.asm:
    LDW, NOP, B; the assembler packs them with compact 16-bit instructions, so the B's place
    varies). The caller checks that the target falls in CabIR's section."""
    for addr in range(stub, stub + 16, 4):
        word = struct.unpack_from("<I", code, addr - code_addr)[0]
        if (word & 0x7E) == 0x12 and (word >> 28) == 0:
            cst = (word >> 7) & 0x1FFFFF
            cst = cst - (1 << 21) if cst & (1 << 20) else cst
            return ((addr & ~31) + 4 * cst) & 0xFFFFFFFF
    sys.exit(f"no B .S2 displacement in the stub at {stub:#x}")


def art_room(mem, addr):
    """Bytes an effect's art takes: its RLE (1024 raw bytes) plus the zeros after it, up to the
    next 4-byte boundary (what follows may start with zeros of its own)."""
    from zoom_rle import decode
    _, used = decode(mem.raw(addr, 1500))
    tail = mem.raw(addr + used, 4)
    zeros = len(tail) - len(tail.lstrip(b"\0"))
    return min(used + zeros, -(-used // 4) * 4)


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
    ap.add_argument("--empty-name", default="Vazio", help="name of an emptied effect on the display (English: Empty)")
    ap.add_argument("--nam-label", help="capture name on the NAM's art, under the title (up to 11: A-Z 0-9 - . + / ' space)")
    ap.add_argument("--nam-host", type=int, choices=sorted(HOSTS), default=TARGET_ID,
                    help="the effect whose entry the NAM takes (default 9, Bomber)")
    ap.add_argument("--cabir-host", type=int, choices=sorted(HOSTS), default=TARGET_ID,
                    help="the effect whose entry CabIR takes (default 9, Bomber)")
    ap.add_argument("--nam-cost", type=float, help="declared DSP cost (default: the option's, as on the G3)")
    ap.add_argument("--zero-section", action="store_true",
                    help="growth test: new section with zeros only, no CabIR")
    ap.add_argument("--flash-end", type=lambda s: int(s, 0),
                    help=f"the image is padded to end here (default {FLASH_END:#x}, or the next 4 KB "
                         "sector start when it does not fit)")
    a = ap.parse_args()
    if not (a.cab or a.label or a.cabir or a.nam or a.nam_built or a.zero_section):
        ap.error("nothing to do: use --cab, --label, --cabir, --nam and/or --zero-section")
    if a.nam and a.nam_built:
        ap.error("--nam and --nam-built do not go together")
    if a.zero_section and (a.cabir or a.nam or a.nam_built):
        ap.error("--zero-section goes alone")
    if len(a.nam_ir) > 14:
        ap.error("--nam-ir: up to 14")
    if not 1 <= len(a.nam_name) <= 7 or not a.nam_name.isascii():
        ap.error("--nam-name: 1 to 7 ASCII characters")
    if a.flash_end is not None and (a.flash_end % 4 or not FLASH_IMAGE < a.flash_end <= FLASH_LIMIT):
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

    # ---- effects in place of a host's entry (CabIR, NAM)
    new_secs = []                                   # [lo, bytearray, window end]; the last one is padded
    arts = []                                       # (host, title, rle): written over the host's art

    def host_entry(host):
        """(entry, Z-Organ's entry): checks the host's name and that it has room for 6 knob records."""
        entry, zo = mem.u32(IDS + 4 * host), mem.u32(IDS + 4 * ID_ZORGAN)
        name, n_knobs, _ = HOSTS[host]
        if mem.raw(entry + REC, 12) != name.encode().ljust(12, b"\0") or \
                mem.raw(zo + REC, 12) != b"Z-Organ".ljust(12, b"\0"):
            sys.exit(f"{name}/Z-Organ descriptors do not match")
        for i in range(n_knobs):
            last = struct.unpack_from("<I", mem.raw(entry + 2 * REC + REC * i, REC), 44)[0] & 4
            if bool(last) != (i == n_knobs - 1):
                sys.exit(f"{name} does not have the expected {n_knobs} knobs")
        return entry, zo

    def take_host(host, title, p24, cost, knob_recs):
        """The host's entry becomes the new effect: OnOff record and descriptor = Z-Organ's (name,
        audio routine and cost of the new effect), then its knob records."""
        entry, zo = host_entry(host)
        hname = HOSTS[host][0]
        if len(knob_recs) > HOSTS[host][1]:
            sys.exit(f"{title}: {len(knob_recs)} knobs do not fit in {hname}'s {HOSTS[host][1]}")
        if host != ID_ZORGAN:
            patch(entry, mem.raw(zo, REC), f"{hname}: OnOff record = Z-Organ's")
        nd = bytearray(mem.raw(zo + REC, REC))
        nd[0:12] = title.encode("ascii").ljust(12, b"\0")
        struct.pack_into("<I", nd, 32, p24)
        if cost is not None:
            struct.pack_into("<f", nd, 40, cost)
        patch(entry + REC, bytes(nd), f"{hname} (ID {host}): descriptor = Z-Organ's, name {title}, "
                                      f"audio -> {p24:#x}, cost {struct.unpack_from('<f', nd, 40)[0]:.2f}")
        for i, r in enumerate(knob_recs):
            patch(entry + 2 * REC + REC * i, r, f"{hname}: knob {i} = {r[:12].split(bytes(1))[0].decode()}")

    if a.nam_host == a.cabir_host and a.cabir and (a.nam or a.nam_built):
        ap.error("CabIR and the NAM need different hosts")

    # ---- CabIR (code in Bomber's audio area, section in the free window: at 0xC0190000 alone,
    # at 0xC0195000 beside the NAM with the --dual model)
    cab_sym = cab_sec = None
    if a.zero_section:
        new_secs.append([FREE_RAM[0], bytearray(), FREE_RAM[1]])
    if a.cabir:
        dual = bool(a.nam or a.nam_built)
        model = core.Model.load(MODEL_DUAL if dual else MODEL)
        project = core.Project.load(a.cabir)
        if not project.irs:
            sys.exit(f"{a.cabir}: the project has no IRs")
        if len(project.irs) > model.nir_max:
            sys.exit(f"no maximo {model.nir_max} IRs" + (" with the NAM in the same image" if dual else ""))
        proc = []
        for k, ir in enumerate(project.irs):
            ir.validate()
            r = core.process(ir)
            proc.append((r["q"], r["scl"], tuple(ir.lines)))
            print(f"IR {k}: {ir.file_name()} -> {ir.taps} taps, '{' / '.join(ir.lines)}', "
                  f"tail cut {r['tail_pct']:.2f}%")
        section = model.build_section(proc, b"")
        if not FREE_RAM[0] <= model.sec_lo or len(section) > model.sec_tam or model.sec_lo + model.sec_tam > FREE_RAM[1]:
            sys.exit(f"new section with {len(section)} B: past the limit ({model.sec_tam} B)")
        cab_sec = [model.sec_lo, bytearray(section), model.sec_lo + model.sec_tam]
        new_secs.append(cab_sec)
        cab_sym = dict(model.sym)
        bomber = mem.u32(IDS + 4 * TARGET_ID)
        if struct.unpack_from("<I", mem.raw(bomber + REC, REC), 32)[0] != model.code_addr:
            sys.exit(f"Bomber's audio routine is not at {model.code_addr:#x}, where the model's code goes")
        patch(model.code_addr, model.code, f"CabIR code ({len(model.code)} B) in Bomber's area")
        if not dual:                                   # its knob page compares with the host's ID in this word
            host_addr = json.loads(Path(MODEL).read_text(encoding="utf-8")).get("host_id_addr")
            if host_addr is None:
                if a.cabir_host != TARGET_ID:
                    sys.exit("this CabIR model only takes Bomber (no host_id_addr)")
            else:
                host_addr = int(host_addr, 16)
                if not model.code_addr + len(model.code) <= host_addr == model.code_limit:   # the word right after the code area
                    sys.exit("the host ID word is not past CabIR's code")
                patch(host_addr, struct.pack("<i", a.cabir_host), f"CabIR: host ID {a.cabir_host} at {host_addr:#x}")
        for stub in ("cabir_cond", "cabir_draw"):          # the C functions the stubs branch to
            cab_sym[stub + "_c"] = branch_target(model.code, model.code_addr, cab_sym[stub])
            if not model.sec_lo <= cab_sym[stub + "_c"] < model.sec_lo + len(section):
                sys.exit(f"{stub}: branch outside CabIR's section")
        name = a.name.encode("ascii")
        if not 1 <= len(name) <= 9:
            sys.exit("--name with 1 to 9 characters")
        take_host(a.cabir_host, a.name, cab_sym["cabir_p24"], None,
                  knobs_cabir(mem, mem.u32(IDS + 4 * ID_ZORGAN), len(proc)))
        if not a.no_art:
            arts.append((a.cabir_host, "CabIR", build_art(mem, G5.zorgan_art)[0]))

    # ---- NAM + IR (section at 0xC0190000)
    nam_sec = None
    if a.nam or a.nam_built:
        import nam_g5
        if a.nam_built:
            built = json.loads(a.nam_built.read_text(encoding="utf-8"))
            section = (a.nam_built.parent / built["section"]).read_bytes()
            sym = {k: int(v) for k, v in built["sym"].items()}
            n_irs, cost, nam_name = int(built["n_irs"]), float(built["cost"]), built.get("name", "NAM")
            a.nam_label = a.nam_label or built.get("label")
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
            try:
                section, sym, info = nam_g5.assemble(tpl, weights, irs)
            except ValueError as e:
                sys.exit(f"{tpl_path.name}: {e}")
            n_irs, nam_name = len(irs), a.nam_name
            cost = a.nam_cost if a.nam_cost is not None else nam_g5.COST
            print(f"NAM {a.nam.name} ({meta.get('name') or '-'}), template {tpl_path.name}, "
                  f"weight sum {info['weight_sum']}, IRs {info['ir_names']}")
        if not 1 <= len(nam_name) <= 7 or not nam_name.isascii():
            sys.exit("NAM name: 1 to 7 ASCII characters")
        lo = nam_g5.SEC_LO
        if len(section) > nam_g5.SEC_MAX:
            sys.exit(f"new section with {len(section)} B: past the limit ({nam_g5.SEC_MAX} B)")
        need = ("nam_p24", "nam_empty", "nam_cond", "nam_draw", "nam_ui_cfg")
        if not all(k in sym and lo <= sym[k] < lo + len(section) for k in need):
            sys.exit("NAM section of an older template (no nam_ui_cfg) or symbols outside it")
        nam_sec = [lo, bytearray(section), FREE_RAM[1]]
        if a.cabir:                                   # up to CabIR's part: zeroes the 4 shared words
            nam_sec[1] += bytes(nam_g5.SHARED + 16 - lo - len(section))
            nam_sec[2] = nam_g5.SHARED + 16
        new_secs.insert(0, nam_sec)                    # before CabIR's (higher address, padded last)
        zo = mem.u32(IDS + 4 * ID_ZORGAN)
        rec = [bytearray(mem.raw(zo + 2 * REC + REC * i, REC)) for i in range(6)]
        names = [r[:12].split(b"\0")[0].decode() for r in rec]
        if names != ["Upper", "Lower", "Dry", "HPF", "LPF", "Level"]:
            sys.exit(f"unexpected Z-Organ records: {names}")
        knobs = nam_g5.knobs(n_irs)
        recs = []
        for i, (kname, src, kmax, kdef) in enumerate(knobs):
            r = bytearray(rec[src])
            r[0:12] = kname.encode("ascii").ljust(12, b"\0")
            struct.pack_into("<II", r, 12, kmax, kdef)
            if kname == "IR":
                struct.pack_into("<I", r, 20, 0)            # as CabIR's IR record
            flags = struct.unpack_from("<I", r, 44)[0]
            struct.pack_into("<I", r, 44, (flags | 4) if i == len(knobs) - 1 else (flags & ~4))
            recs.append(bytes(r))
        take_host(a.nam_host, nam_name, sym["nam_p24"], cost, recs)
        try:
            nam_art = custom_art(mem, nam_name, ("IN", "MIX", "LVL"), G5.zorgan_art, a.nam_label)[0]
        except ValueError as e:
            sys.exit(f"--nam-label: {e}")
        arts.append((a.nam_host, f"{nam_name} / {a.nam_label}" if a.nam_label else nam_name, nam_art))
        # the knob page's dispatcher: which ID is the NAM and which is CabIR
        o = sym["nam_ui_cfg"] - lo
        if struct.unpack_from("<iiII", nam_sec[1], o) != (9, -1, 0, 0):
            sys.exit("nam_ui_cfg does not hold the template's defaults")
        cfg = (a.nam_host, a.cabir_host if a.cabir else -1,
               cab_sym["cabir_cond_c"] if a.cabir else 0, cab_sym["cabir_draw_c"] if a.cabir else 0)
        struct.pack_into("<iiII", nam_sec[1], o, *cfg)
        print(f"NAM: nam_ui_cfg = NAM ID {cfg[0]}, CabIR ID {cfg[1]}, cond {cfg[2]:#x}, draw {cfg[3]:#x}")
        ui_patch(sym, "nam_cond", "nam_draw")
    elif a.cabir:
        ui_patch(cab_sym, "cabir_cond", "cabir_draw")
    # Bomber's audio area holds CabIR's code: if Bomber hosts nothing, it plays dry ("Vazio")
    if a.cabir and TARGET_ID not in ((a.nam_host,) if nam_sec is not None else ()) + (a.cabir_host,):
        if nam_sec is not None:
            empty, ename = sym["nam_empty"], "nam_empty"
        else:
            empty, ename = cab_sym.get("cabir_empty"), "cabir_empty"
            if empty is None:
                sys.exit("this CabIR model has no cabir_empty: it only takes Bomber")
        entry = mem.u32(IDS + 4 * TARGET_ID)
        d = bytearray(mem.raw(entry + REC, REC))
        d[0:12] = a.empty_name.encode("ascii")[:11].ljust(12, b"\0")
        struct.pack_into("<I", d, 32, empty)
        patch(entry + REC, bytes(d), f"Bomber: name {a.empty_name}, audio -> {ename}={empty:#x} (its area holds CabIR's code)")

    # ---- display art: over the host's own art (its effect is gone, so nothing else shows it), and
    # the host's image struct gets Z-Organ's knob boxes
    for host, title, art in arts:
        img = HOSTS[host][2]
        zi, hi_ = mem.raw(IMG_ZORGAN, IMG_SIZE), mem.raw(img, IMG_SIZE)
        box = struct.pack("<4I", 1, 0, 128, 64)
        if (struct.unpack_from("<I", zi, 0)[0] != ID_ZORGAN or struct.unpack_from("<I", hi_, 0)[0] != host
                or zi[4:20] != box or hi_[4:20] != box or struct.unpack_from("<I", zi, 20)[0] != G5.zorgan_art
                or struct.unpack_from("<I", zi, 32)[0] != 3 or struct.unpack_from("<I", hi_, 32)[0] != 3):
            sys.exit(f"Z-Organ/{HOSTS[host][0]} image structs do not match")
        addr = struct.unpack_from("<I", hi_, 20)[0]
        if sum(d.count(struct.pack("<I", addr)) for _, _, d in mem.secs) != 1:
            sys.exit(f"{HOSTS[host][0]}'s art has other references")
        room = art_room(mem, addr)
        if len(art) > room:
            sys.exit(f"{title} art with {len(art)} B does not fit in place of {HOSTS[host][0]}'s ({room} B)")
        patch(addr, art, f"{title} art ({len(art)} B) in place of {HOSTS[host][0]}'s ({room} B)")
        if host != ID_ZORGAN:
            ni = bytearray(zi[4:])
            struct.pack_into("<I", ni, 16, addr)
            patch(img + 4, bytes(ni), f"{HOSTS[host][0]}: image struct = Z-Organ's (boxes), art at {addr:#x}")

    # ---- with the NAM too: CabIR shows "NAM ON" on its art while it is blocked (cabir_f14.c swaps the
    # host's art pointer); the second art goes after CabIR's samples, the 3 words in the NAM's part
    if a.cabir and nam_sec is not None and not a.no_art:
        blocked = custom_art(mem, "CabIR", ("", "", ""), G5.zorgan_art, "NAM ON")[0]
        cab_sec[1] += bytes(-len(cab_sec[1]) % 4)
        addr = cab_sec[0] + len(cab_sec[1])
        cab_sec[1] += blocked
        if len(cab_sec[1]) > cab_sec[2] - cab_sec[0]:
            sys.exit("CabIR's 'NAM ON' art does not fit in its window")
        img = HOSTS[a.cabir_host][2]
        words = (img + 20, struct.unpack_from("<I", mem.raw(img, 24), 20)[0], addr)
        struct.pack_into("<3I", nam_sec[1], nam_g5.ART_CFG - nam_sec[0], *words)
        print(f"CabIR 'NAM ON' art ({len(blocked)} B) at {addr:#x}; art field {words[0]:#x}, normal {words[1]:#x}")

    mod = bytes(mod)
    m2 = Mem.from_ais(mod)
    if [(i, x) for i, x, _ in m2.secs] != [(i, x) for i, x, _ in mem.secs]:
        sys.exit("sections changed after the patches")
    dif = [i for i in range(len(blob)) if blob[i] != mod[i]]
    ranges = [(int(p["bin_off"], 16), int(p["bin_off"], 16) + p["size"]) for p in patches]
    if any(not any(lo <= i < hi for lo, hi in ranges) for i in dif):
        sys.exit("bytes changed outside the requested patches")

    new_sec = []
    if new_secs:                                     # extra SectionLoads before the JumpClose
        jc = len(mod) - 8
        if struct.unpack_from("<I", mod, jc)[0] != AIS_JUMP_CLOSE:
            sys.exit("the stream does not end in JumpClose")
        grown = jc + sum(12 + len(s) for _, s, _ in new_secs) + 8
        flash_end = a.flash_end
        if flash_end is None:                        # the default end, or the next 4 KB sector start
            flash_end = max(FLASH_END, -(-(FLASH_IMAGE + grown) // 0x1000) * 0x1000)
            if flash_end != FLASH_END:
                print(f"WARNING: the image ends at {flash_end:#x}, past the end tested on the pedal ({FLASH_END:#x})")
        if flash_end > FLASH_LIMIT:
            sys.exit(f"the image goes past {FLASH_LIMIT:#x}")
        short = flash_end - FLASH_IMAGE - grown
        if short < 0:
            sys.exit(f"the image goes {-short} B past the end {flash_end:#x}")
        last = new_secs[-1]
        if last[0] + len(last[1]) + short <= last[2]:
            last[1] += bytes(short)
            print(f"last new section padded with {short} B of zeros (image ends in flash at {flash_end:#x})")
        else:
            sys.exit(f"no RAM left in the last section's window for the {short} B of padding up to {flash_end:#x}")
        stream = b""
        for k, (lo, s, top) in enumerate(new_secs):
            if any(lo < o[0] + len(o[1]) and o[0] < lo + len(s) for o in new_secs[k + 1:]):
                sys.exit(f"new sections overlap at {lo:#x}")
        for lo, s, top in new_secs:
            s = bytes(s)
            if not s:
                sys.exit("empty new section")
            hi = lo + len(s)
            if hi > top or any(lo < x + len(d) and x < hi for _, x, d in mem.secs):
                sys.exit(f"the new section {lo:#x} overlaps a loaded section or leaves its window")
            stream += struct.pack("<III", AIS_SECTION_LOAD, lo, len(s)) + s
            new_sec.append(dict(addr=hex(lo), end=hex(hi), size=len(s), sha256=sha(s)))
            print(f"new section {lo:#x}..{hi:#x} ({len(s)} B)")
        mod = mod[:jc] + stream + mod[jc:]
        m3 = Mem.from_ais(mod)
        tail = [(x, bytes(d)) for _, x, d in m3.secs[len(mem.secs):]]
        if tail != [(x[0], bytes(x[1])) for x in new_secs]:
            sys.exit("new section read back different")
        if FLASH_IMAGE + len(mod) != flash_end:
            sys.exit("image end in flash differs from the requested one")
        print(f"image {len(mod)} B (original {len(blob)} B)")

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
