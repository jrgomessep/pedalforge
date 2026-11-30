#!/usr/bin/env python3
"""
build_cabir_section.py - the whole CabIR in the new AIS section (Phase 11, work diary 29/11).

Links code (.text), filters (.cabir_ir), the IR bank with names and the display
art (.cabir_bank) into a single region at 0xC0108000 (up to 10,952 B: the SDRAM
window with no references, with the 0xF3000 margin in flash) and generates:
  - <section>.bin  for g3_rebuild_image.py --new-section C0108000=<section>.bin
  - <output>.json for g3_rebuild_image.py --changes, which replaces the ENTRY of
    the target effect (default: Bomber, ID 9) with the CabIR setup approved on
    Z-Organ (F7-F10):
      * OnOff record    = copy of Z-Organ's OnOff (same handler);
      * descriptor      = copy of Z-Organ's descriptor (init 0xC0048D50 and cost
                          23.28), named "CabIR" with p24 -> cabir_p24;
      * knobs 1..4      = records from f10_knobs.json (IR, HPF, LPF, Level-last);
                          Bomber's records 5..7 stay and are ignored;
      * target's image struct: box positions = Z-Organ's, and the art
        pointer -> cabir_art (in the new section);
      * 3 UI detours (same as build_cabir.py --ui-cab).
    Bomber's code and data and ALL of Z-Organ stay as in the original.
Each "before" is read from the original 2.10 sections.

--bomber-code: .text goes into Bomber's audio routine area
(0xC002CB40..0xC002D380, 2,112 B; dead code since F11 and already overwritten
without trouble in F8/F9 with the Orange IR), as an in-place patch; filters, bank,
names and art stay in the new section. Frees ~2 KB of the section for IRs (work diary 29/11).

Usage:
  python cabir/build_cabir_section.py cabir/cabir_f11.c --extra cabir/ui_stubs.asm
      --bank "cabir/ir_marshall.h=IR/MARSHALL/G12,cabir/ir_orange.h=IR/ORANGE/V30"
      --art cabir/cabir_art.rle --knobs cabir/f10_knobs.json
      --output cabir/f11_cabir.json --section cabir/f11_secao.bin
"""
import argparse
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
from g3_map_effects import Mem                              # noqa: E402
from build_cabir import elf_sections, symbol                # noqa: E402
import zoom_rle                                              # noqa: E402

SECTIONS = Path(os.environ.get("G3_SECTIONS") or os.environ.get("G3_SECOES",
                           Path(__file__).resolve().parent.parent / "work" / "sections_2.10"))
SEC_LO, SEC_SIZE = 0xC0108000, 10952
BANK_MAGIC = 0xCAB1BA5E
BANK2_MAGIC = 0xCAB1BA52                                   # cabir_bank2.h
ZORGAN_ONOFF = 0xC008ED08                                    # OnOff, descriptor (+40), knobs (+80..)
ZORGAN_IMG = 0xC0067A48                                      # image struct of ID 2 (ID field)
TARGETS = {   # name: (ID, OnOff, image struct (ID field), old name, old p24, target's knobs)
    "bomber": (9, 0xC008C978, 0xC0067918, b"Bomber\0\0", 0xC002CB40, 7),
}
BOMBER_CODE = (0xC002CB40, 0xC002D380)                        # after this there is a table used by the neighbor
UI = ((0xC004F610, "cabir_cond", 0xC00419CC), (0xC004F684, "cabir_draw", 0xC000EB58))


def entry_changes(mem, sym, code, kn, name="CabIR", target="bomber"):
    """Patches to the original image that hook CabIR into the target effect's entry.

    mem: original 2.10 firmware (Mem); sym: addresses of cabir_p24, cabir_cond,
    cabir_draw and cabir_art; code: .text in Bomber's area (b"" if not used);
    kn: the 4 knob records (f14_knobs.json format). Each "before" is read from mem.
    Used by build_cabir_section.py and by the loader (loader/core.py)."""
    ID, ONOFF, IMG, OLD_NAME_PTR, OLD_P24, NKNOBS = TARGETS[target]
    cod = BOMBER_CODE
    alts = []
    def alt(addr, new, desc):
        alts.append(dict(addr=hex(addr), before=mem.raw(addr, len(new)).hex(), after=bytes(new).hex(), desc=desc))

    if code:
        alt(cod[0], code, f"CabIR code ({len(code)} B) in the area of Bomber's audio routine")
    target_desc = ONOFF + 40
    if mem.raw(target_desc, 8) != OLD_NAME_PTR or struct.unpack("<I", mem.raw(target_desc + 0x18, 4))[0] != OLD_P24:
        raise ValueError("target descriptor does not match (name/p24)")
    if mem.raw(ZORGAN_ONOFF + 40, 8) != b"Z-Organ\0":
        raise ValueError("Z-Organ descriptor does not match")
    last = struct.unpack("<I", mem.raw(ONOFF + 40 * (1 + NKNOBS) + 0x24, 4))[0]
    if not last & 4:
        raise ValueError("the target does not have the expected number of knobs")
    alt(ONOFF, mem.raw(ZORGAN_ONOFF, 40), f"{target}: OnOff record = Z-Organ's")
    d = bytearray(mem.raw(ZORGAN_ONOFF + 40, 40))
    name_b = name.encode("ascii")
    if len(name_b) > 7:
        raise ValueError("name longer than 7 characters")
    d[0:8] = name_b.ljust(8, b"\0")
    struct.pack_into("<I", d, 0x18, sym["cabir_p24"])
    alt(target_desc, d, f"{target}: descriptor = Z-Organ's (init 0xC0048D50, cost 23,28), name {name}, "
                      f"p24 -> cabir_p24={sym['cabir_p24']:#x}")
    if [int(k["addr"], 16) for k in kn] != [ZORGAN_ONOFF + 80 + 40 * i for i in range(4)]:
        raise ValueError("--knobs: expected the 4 Z-Organ records (f10_knobs.json)")
    for i, k in enumerate(kn):
        r = bytes.fromhex(k["after"])
        alt(ONOFF + 80 + 40 * i, r, f"{target}: knob {i} = {r[:8].rstrip(bytes(1)).decode()} (Z-Organ F10 record)")
    if struct.unpack("<I", bytes.fromhex(kn[3]["after"])[0x24:0x28])[0] & 4 == 0:
        raise ValueError("the 4th record must be the last one (bit 0x04)")
    zi = mem.raw(ZORGAN_IMG, 56)
    ai = mem.raw(IMG, 56)
    if struct.unpack_from("<I", zi, 0)[0] != 2 or struct.unpack_from("<I", ai, 0)[0] != ID:
        raise ValueError("image structs do not match")
    if struct.unpack_from("<I", ai, 16)[0] != 3 or struct.unpack_from("<I", zi, 16)[0] != 3:
        raise ValueError("image struct with a box count other than 3")
    ni = bytearray(zi[4:56])
    struct.pack_into("<I", ni, 4, sym["cabir_art"])
    alt(IMG + 4, ni, f"{target}: image struct = Z-Organ's (boxes), art -> cabir_art={sym['cabir_art']:#x}")
    for addr, s, old_target_addr in UI:
        old = struct.unpack("<I", mem.raw(addr, 4))[0]
        cst = (old >> 7) & 0x1FFFFF
        cst = cst - (1 << 21) if cst & (1 << 20) else cst
        if ((addr & ~31) + 4 * cst) & 0xFFFFFFFF != old_target_addr or (old & 0x7C) != 0x10:
            raise ValueError(f"{addr:#x} is not the expected CALLP")
        new = (old & ~(0x1FFFFF << 7)) | ((((sym[s] - (addr & ~31)) >> 2) & 0x1FFFFF) << 7)
        alt(addr, struct.pack("<I", new), f"UI: CALLP {old_target_addr:#x} -> {s}")
    if mem.raw(0xC004F624, 4) != bytes.fromhex("5a2a0100"):
        raise ValueError("0xC004F624 is not the expected CMPEQ")
    alt(0xC004F624, bytes.fromhex("5aa30400"), "UI: CMPEQ.L2 9,B0,B0 -> MVK.L2 1,B0")
    return alts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source", type=Path)
    ap.add_argument("--extra", action="append", default=[], type=Path)
    ap.add_argument("--bank", required=True, help="header.h=L1/L2/L3,... (up to 5)")
    ap.add_argument("--art", type=Path, required=True, help="Zoom RLE art (128x64)")
    ap.add_argument("--knobs", type=Path, required=True, help="f10_knobs.json (4 Z-Organ records)")
    ap.add_argument("--target", default="bomber", choices=list(TARGETS))
    ap.add_argument("--name", default="CabIR")
    ap.add_argument("--format", type=int, choices=(1, 2), default=1,
                    help="1: cabir_bank.h (1024 taps only, F11-F13); 2: cabir_bank2.h (512 or 1024 taps)")
    ap.add_argument("--bomber-code", action="store_true", help=".text in Bomber's code area")
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--section", type=Path, required=True)
    ap.add_argument("--cgt", type=Path, default=Path(os.environ.get(
        "C6000_CGT", str(Path.home() / "Downloads" / "ti-cgt-c6000_8.5.0.LTS"))))
    a = ap.parse_args()
    ID, ONOFF, IMG, OLD_NAME_PTR, OLD_P24, NKNOBS = TARGETS[a.target]
    mem = Mem(SECTIONS)

    # ---- bank (IRs + names) and art -> generated C
    items = [x.split("=", 1) for x in a.bank.split(",") if x]
    if not 1 <= len(items) <= 5 or any(len(i) != 2 for i in items):
        sys.exit("--bank: 1 to 5 items header.h=L1/L2/L3")
    scales, sums, irs, names, sizes = [], [], [], [], []
    for hdr, lbl_text in items:
        txt = Path(hdr).read_text(encoding="ascii")
        vals = [int(v) for v in re.findall(r"-?\d+", txt.split("{", 1)[1].split("}", 1)[0])]
        scl = re.search(r"#define\s+\w+_(?:SCALE|ESCALA)\s+([-+0-9.eE]+)f", txt)
        valid = (1024,) if a.format == 1 else (512, 1024)
        if len(vals) not in valid or not scl or not all(-32768 <= v < 32768 for v in vals):
            sys.exit(f"{hdr}: needs {valid} int16 samples and the #define ..._SCALE")
        sizes.append(len(vals))
        lin = lbl_text.split("/")
        if len(lin) != 3 or any(len(t) > 9 or not t.isascii() or '"' in t or "\\" in t for t in lin):
            sys.exit(f"{hdr}: the name needs 3 lines of up to 9 ASCII characters")
        scales.append(scl.group(1) + "f")
        sums.append(sum(vals))
        irs.append("    { " + ", ".join(map(str, vals)) + " }")
        names.append("    { " + ", ".join(f'"{t}"' for t in lin) + " }")
        print(f"  IR {len(scales) - 1}: {Path(hdr).name} '{' / '.join(lin)}' ({len(vals)} taps, sum {sum(vals)})")
    pad = 5 - len(items)
    art = a.art.read_bytes()
    raw, used = zoom_rle.decode(art)
    if len(raw) != 1024 or used > len(art):
        sys.exit("arte RLE invalida")
    art = art + bytes(-len(art) % 4)
    tmp = Path(tempfile.mkdtemp(prefix="cabir11_", dir=os.environ.get("CABIR_TMP")))
    generated = tmp / "cabir_bank_generated.c"
    if a.format == 2:                               # IRs of different lengths (cabir_bank2.h)
        starts = [sum(sizes[:k]) for k in range(len(sizes))]
        bank_c = (
            '#include "cabir_bank2.h"\n'
            '#pragma DATA_SECTION(cabir_bank, ".cabir_bank")\n#pragma DATA_ALIGN(cabir_bank, 8)\n'
            f"const cabir_bank_t cabir_bank = {{ CABIR_BANK_MAGIC, {len(items)}u,\n"
            f"    {{ {', '.join(scales + ['0.0f'] * pad)} }},\n"
            f"    {{ {', '.join(map(str, sums + [0] * pad))} }},\n"
            f"    {{ {', '.join(f'{x}u' for x in starts + [0] * pad)} }},\n"
            f"    {{ {', '.join(f'{x}u' for x in sizes + [0] * pad)} }} }};\n"
            '#pragma DATA_SECTION(cabir_bank_samples, ".cabir_bank")\n'
            '#pragma DATA_ALIGN(cabir_bank_samples, 8)\n'
            f"const short cabir_bank_samples[{sum(sizes)}] = {{\n"
            + ",\n".join(x.strip()[1:-1] for x in irs) + "\n};\n")
    else:
        bank_c = (
            '#include "cabir_bank.h"\n'
            '#pragma DATA_SECTION(cabir_bank, ".cabir_bank")\n#pragma DATA_ALIGN(cabir_bank, 8)\n'
            f"const cabir_bank_t cabir_bank = {{ CABIR_BANK_MAGIC, {len(items)}u,\n"
            f"    {{ {', '.join(scales + ['0.0f'] * pad)} }},\n"
            f"    {{ {', '.join(map(str, sums + [0] * pad))} }} }};\n"
            '#pragma DATA_SECTION(cabir_bank_ir, ".cabir_bank")\n#pragma DATA_ALIGN(cabir_bank_ir, 8)\n'
            f"const short cabir_bank_ir[{len(items)}][CABIR_N] = {{\n" + ",\n".join(irs) + "\n};\n")
    generated.write_text(
        bank_c +
        '#pragma DATA_SECTION(cabir_bank_name, ".cabir_bank")\n'
        "const char cabir_bank_name[CABIR_NIR_MAX][3][12] = {\n" + ",\n".join(names) + "\n};\n"
        '#pragma DATA_SECTION(cabir_art, ".cabir_bank")\n#pragma DATA_ALIGN(cabir_art, 4)\n'
        f"const unsigned char cabir_art[{len(art)}] = {{ " + ", ".join(map(str, art)) + " };\n",
        encoding="ascii")

    # ---- compile and link everything into the new section's region
    cl6x = a.cgt / "bin" / "cl6x.exe"
    cmd = tmp / "link.cmd"
    if a.bomber_code and a.target != "bomber":
        sys.exit("--bomber-code only with --target bomber")
    cod = BOMBER_CODE if a.bomber_code else None
    mem_cod = f"\n         BOMBER: o = 0x{cod[0]:08X} l = 0x{cod[1] - cod[0]:X}" if cod else ""
    cmd.write_text(f"""MEMORY {{ NEWSEC: o = 0x{SEC_LO:08X} l = 0x{SEC_SIZE:X}{mem_cod} }}
SECTIONS {{ .text > {"BOMBER" if cod else "NEWSEC"}, align(32)
           .cabir_ui > NEWSEC, align(32)
           .cabir_ir > NEWSEC, align(32)
           .cabir_bank > NEWSEC, align(8) }}
""")
    sources = [a.source] + list(a.extra) + [generated]
    subprocess.run([str(cl6x), "-mv6740", "--abi=eabi", "-O2", "--opt_for_speed=5",
                    "--mem_model:data=far", "--mem_model:const=far",
                    f"--include_path={a.cgt / 'include'}", f"--include_path={HERE}", f"--obj_directory={tmp}",
                    "-c"] + [str(f) for f in sources], check=True)
    out = tmp / "cabir.out"
    subprocess.run([str(cl6x), "-z"] + [str(tmp / (f.stem + ".obj")) for f in sources] +
                   [str(cmd), f"--output_file={out}", f"--map_file={tmp / 'cabir.map'}",
                    "--entry_point=cabir_p24", "--no_demangle", "--unused_section_elimination=off",
                    f"--search_path={a.cgt / 'lib'}"], check=True)
    data = out.read_bytes()
    secs = elf_sections(data)
    alloc = [s for s in secs if s["flags"] & 2 and s["size"]]
    ruins = [s["name"] for s in alloc if s["name"] not in (".text", ".cabir_ui", ".cabir_ir", ".cabir_bank") or s["type"] == 8]
    if ruins:
        sys.exit(f"sections not allowed: {ruins}")
    code = b""
    if cod:
        t = [s for s in alloc if s["name"] == ".text"]
        if len(t) != 1 or t[0]["addr"] != cod[0] or t[0]["addr"] + t[0]["size"] > cod[1]:
            sys.exit(f".text must fit in {cod[0]:#x}..{cod[1]:#x}")
        code = data[t[0]["off"]:t[0]["off"] + t[0]["size"]]
        code += bytes(-len(code) % 4)
        print(f"  .text        {cod[0]:#x} {t[0]['size']} B (Bomber's area, {cod[1] - cod[0] - len(code)} B to spare)")
        alloc = [s for s in alloc if s["name"] != ".text"]
    end = max(s["addr"] + s["size"] for s in alloc)
    if min(s["addr"] for s in alloc) < SEC_LO or end > SEC_LO + SEC_SIZE:
        sys.exit(f"outside the region: ends at {end:#x}")
    sec = bytearray((end - SEC_LO + 3) // 4 * 4)               # gaps = 0 (NOP in code)
    for s in alloc:
        o = s["addr"] - SEC_LO
        sec[o:o + s["size"]] = data[s["off"]:s["off"] + s["size"]]
        print(f"  {s['name']:12s} {s['addr']:#x} {s['size']} B")
    table = "cabir_bank_samples" if a.format == 2 else "cabir_bank_ir"
    sym = {n: symbol(data, secs, n) for n in ("cabir_p24", "cabir_cond", "cabir_draw", "cabir_bank",
                                               table, "cabir_bank_name", "cabir_art")}
    def em(addr, n):
        return bytes(sec[addr - SEC_LO:addr - SEC_LO + n])
    if struct.unpack("<II", em(sym["cabir_bank"], 8)) != (BANK_MAGIC if a.format == 1 else BANK2_MAGIC,
                                                           len(items)):
        sys.exit("bank read back wrong")
    if em(sym["cabir_art"], len(art)) != art:
        sys.exit("arte relida errada")
    a.section.write_bytes(bytes(sec))
    print(f"  section {SEC_LO:#x}..{SEC_LO + len(sec):#x} ({len(sec)} B of {SEC_SIZE}) -> {a.section}")
    print("  " + ", ".join(f"{k}={v:#x}" for k, v in sym.items()))

    # ---- patches to the original image
    kn = json.loads(a.knobs.read_text(encoding="utf-8"))
    alts = entry_changes(mem, sym, code, kn, name=a.name, target=a.target)
    a.output.write_text(json.dumps(alts, indent=1), encoding="utf-8")
    print(f"{len(alts)} patches -> {a.output}; temporary files in {tmp}")


if __name__ == "__main__":
    main()
