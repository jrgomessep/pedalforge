#!/usr/bin/env python3
"""
build_cabir.py - compiles a CabIR C routine with TI CGT and generates the
patch json for g3_rebuild_image.py (--changes).

The routine is linked at a fixed address inside the free space of the former
Z-Organ audio routine (0xC001DEE0..0xC001ECE0, 3584 B; work diary, Phase 1). The
code must be self-contained: only the .text section may come out of the compiler
(no .const, .bss, .far, calls into the RTS). The script rejects any other section
with contents.

IR bank (--bank a.h,b.h,... --bank-output bank.bin; work diary 29/11): generates
cabir_bank_generated.c (struct cabir_banco + cabir_banco_ir, cabir_banco.h) in the
.cabir_banco section, linked at BANK_LO = 0xC0108000 (up to 10,952 B, the maximum
for the new AIS section with the 0xF3000 margin), and writes its contents to bank.bin
for g3_rebuild_image.py --new-section C0108000=bank.bin. Up to 5 IRs of 1024 taps.

Usage: python cabir/build_cabir.py cabir/cabir_f3.c --symbol cabir_p24 --output cabir/f3.json
     [--name CabIR] [--cgt C:/.../ti-cgt-c6000_8.5.0.LTS]

The C names this script links against (.cabir_banco, cabir_banco_t, cabir_banco_ir,
CABIR_BANCO_MAGICO, cabir_vazio, cabir_desenha) are the ones defined by the historical
F3-F13 sources of the work diary, so they keep their original Portuguese spelling.
The current CabIR (cabir_f14.c) is built by build_cabir_section.py / compile_model.py.
"""
import argparse
import json
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from g3_map_effects import Mem                              # noqa: E402

SECTIONS = Path(os.environ.get("G3_SECTIONS") or os.environ.get("G3_SECOES",
                           Path(__file__).resolve().parent.parent / "work" / "sections_2.10"))
CODE_LO, CODE_HI = 0xC001DEE0, 0xC001ECE0                   # free space (former Z-Organ p24)
P24_PTR = 0xC008ED30 + 0x18                                  # descriptor of ID 2, p24 field
NAME_ADDR = 0xC008ED30
OLD_NAME = b"Z-Organ\0\0\0"
# free space from sacrificed effects (work diary 28/11): (start, safe end, descriptor, old name, new name)
#  - Bomber: 0xC002D380..0xC002D3B8 is a table read by the neighboring function (0xC002D3CC..), left out
#  - M-Filter: from 0xC0020760 on there are functions called through the pointer table 0xC0098E18
BANK_LO, BANK_SIZE = 0xC0108000, 10952                       # new AIS section (work diary 29/11)
REGIONS = {
    "bomber":  (0xC002CB40, 0xC002D380, 0xC008C9A0, b"Bomber\0\0\0\0", b"Vazio"),
    "mfilter": (0xC001FA60, 0xC0020760, 0xC008AAC0, b"M-Filter\0\0", b"Vazio2"),
}


def elf_sections(data):
    shoff, = struct.unpack_from("<I", data, 0x20)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", data, 0x2E)
    hdrs = [struct.unpack_from("<10I", data, shoff + i * shentsize) for i in range(shnum)]
    strtab = hdrs[shstrndx]
    def nm(o):
        s = strtab[4] + o
        return data[s:data.index(b"\0", s)].decode()
    out = []
    for h in hdrs:
        name, typ, flags, addr, off, size = nm(h[0]), h[1], h[2], h[3], h[4], h[5]
        out.append(dict(name=name, type=typ, flags=flags, addr=addr, off=off, size=size))
    return out


def symbol(data, secs, wanted):
    st = next(s for s in secs if s["type"] == 2)              # SHT_SYMTAB
    strs = secs[[i for i, s in enumerate(secs) if s["type"] == 3 and s["name"] == ".strtab"][0]]
    for i in range(st["size"] // 16):
        nmo, val, size, info, oth, shn = struct.unpack_from("<IIIBBH", data, st["off"] + 16 * i)
        s = strs["off"] + nmo
        if data[s:data.index(b"\0", s)].decode() == wanted:
            return val
    sys.exit(f"symbol {wanted} not found")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source", type=Path)
    ap.add_argument("--symbol", default="cabir_p24")
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--name", dest="effect_name", default="CabIR")
    ap.add_argument("--ir", action="append", default=[], help="REGIAO=header int16 (make_ir_header.py); REGIAO: bomber, mfilter")
    ap.add_argument("--empty", default="cabir_vazio", help="symbol of the empty routine for the p24 of the regions used")
    ap.add_argument("--extra", action="append", default=[], type=Path, help="fontes extras (.c/.asm) ligados junto")
    ap.add_argument("--ui-cab", action="store_true",
                    help="redirects 0xC004F610/0xC004F684 to cabir_cond/cabir_draw and swaps CMPEQ 9 for MVK 1 at 0xC004F624")
    ap.add_argument("--text-table", action="append", default=[],
                    help="ADDR=sym1,sym2,...: repoints a table of text pointers (knob formatter) "
                         "to symbols of our code; checks that the old table points to texts")
    ap.add_argument("--bank", default="", help="IR headers (make_ir_header.py), comma separated")
    ap.add_argument("--bank-output", type=Path, help=".bin file with the contents of the .cabir_banco section")
    ap.add_argument("--cgt", type=Path, default=Path(os.environ.get(
        "C6000_CGT", str(Path.home() / "Downloads" / "ti-cgt-c6000_8.5.0.LTS"))))
    a = ap.parse_args()

    cl6x = a.cgt / "bin" / "cl6x.exe"
    tmp = Path(tempfile.mkdtemp(prefix="cabir_", dir=os.environ.get("CABIR_TMP")))
    cmd = tmp / "link.cmd"
    import re
    sources = [a.source] + list(a.extra)
    bank = [Path(h) for h in a.bank.split(",") if h]
    if bool(bank) != bool(a.bank_output):
        sys.exit("--bank and --bank-output go together")
    if bank:
        if len(bank) > 5:
            sys.exit("at most 5 IRs in the bank")
        scales, sums, lines = [], [], []
        for h in bank:
            txt = h.read_text(encoding="ascii")
            vals = [int(v) for v in re.findall(r"-?\d+", txt.split("{", 1)[1].split("}", 1)[0])]
            scl = re.search(r"#define\s+\w+_(?:SCALE|ESCALA)\s+([-+0-9.eE]+)f", txt)
            if len(vals) != 1024 or not scl or not all(-32768 <= v < 32768 for v in vals):
                sys.exit(f"{h}: needs 1024 int16 samples and the #define ..._SCALE")
            scales.append(scl.group(1) + "f")
            sums.append(sum(vals))
            lines.append("    { " + ", ".join(map(str, vals)) + " }")
            print(f"  bank IR {len(scales) - 1}: {h.name} (sum {sum(vals)})")
        pad = 5 - len(bank)
        generated = tmp / "cabir_bank_generated.c"
        generated.write_text(
            "/* generated by build_cabir.py --bank: " + ", ".join(h.name for h in bank) + " */\n"
            '#include "cabir_banco.h"\n'
            '#pragma DATA_SECTION(cabir_banco, ".cabir_banco")\n#pragma DATA_ALIGN(cabir_banco, 8)\n'
            f"const cabir_banco_t cabir_banco = {{ CABIR_BANCO_MAGICO, {len(bank)}u,\n"
            f"    {{ {', '.join(scales + ['0.0f'] * pad)} }},\n"
            f"    {{ {', '.join(map(str, sums + [0] * pad))} }} }};\n"
            '#pragma DATA_SECTION(cabir_banco_ir, ".cabir_banco")\n#pragma DATA_ALIGN(cabir_banco_ir, 8)\n'
            f"const short cabir_banco_ir[{len(bank)}][CABIR_N] = {{\n" + ",\n".join(lines) + "\n};\n",
            encoding="ascii")
        sources.append(generated)
    cmd.write_text(f"""MEMORY {{ CABIR: o = 0x{CODE_LO:08X} l = 0x{CODE_HI - CODE_LO:X}
         BANK: o = 0x{BANK_LO:08X} l = 0x{BANK_SIZE:X} }}
SECTIONS {{ .text: load = 0x{CODE_LO:08X}
           .cabir_ir > CABIR, align(32)
           .cabir_banco > BANK, align(8) }}
""")
    obj, out = tmp / "cabir.obj", tmp / "cabir.out"
    subprocess.run([str(cl6x), "-mv6740", "--abi=eabi", "-O2", "--opt_for_speed=5",
                    "--mem_model:data=far", "--mem_model:const=far",
                    f"--include_path={a.cgt / 'include'}", f"--include_path={HERE}", f"--obj_directory={tmp}",
                    "-c"] + [str(f) for f in sources], check=True)
    objs = [str(tmp / (f.stem + ".obj")) for f in sources]
    subprocess.run([str(cl6x), "-z"] + objs + [str(cmd), f"--output_file={out}",
                    f"--map_file={tmp / 'cabir.map'}", f"--entry_point={a.symbol}",
                    "--no_demangle", "--unused_section_elimination=off", f"--search_path={a.cgt / 'lib'}"], check=True)
    data = out.read_bytes()
    secs = elf_sections(data)
    alloc = [s for s in secs if s["flags"] & 2 and s["size"]]   # SHF_ALLOC
    extra = [s["name"] for s in alloc if s["name"] not in (".text", ".cabir_ir", ".cabir_banco")]
    extra += [s["name"] for s in alloc if s["type"] == 8]      # SHT_NOBITS: nobody zeroes it
    if extra:
        sys.exit(f"sections not allowed: {extra} (only .text, .cabir_ir and .cabir_banco; self-contained code)")
    bsec = [s for s in alloc if s["name"] == ".cabir_banco"]
    if bool(bsec) != bool(bank):
        sys.exit(".cabir_banco present without --bank (or the other way round)")
    if bsec:
        b0 = bsec[0]
        if b0["addr"] != BANK_LO or b0["size"] > BANK_SIZE:
            sys.exit(f".cabir_banco at {b0['addr']:#x} with {b0['size']} B (expected {BANK_LO:#x}, up to {BANK_SIZE})")
        bb = data[b0["off"]:b0["off"] + b0["size"]]
        bb += bytes(-len(bb) % 4)
        if struct.unpack_from("<I", bb, 0)[0] != 0xCAB1BA5E and symbol(data, secs, "cabir_banco") == BANK_LO:
            sys.exit("bank magic is not at the start")
        a.bank_output.write_bytes(bb)
        print(f"  .cabir_banco {BANK_LO:#x} {len(bb)} B -> {a.bank_output} "
              f"(cabir_banco={symbol(data, secs, 'cabir_banco'):#x}, cabir_banco_ir={symbol(data, secs, 'cabir_banco_ir'):#x})")
    alloc = [s for s in alloc if s["name"] != ".cabir_banco"]
    text = next(s for s in alloc if s["name"] == ".text")
    if text["addr"] != CODE_LO:
        sys.exit(f".text does not start at {CODE_LO:#x}")
    end = max(s["addr"] + s["size"] for s in alloc)
    if end > CODE_HI:
        sys.exit(f"does not fit: ends at {end:#x} (limit {CODE_HI:#x})")
    code = bytearray((end - CODE_LO + 31) // 32 * 32)          # gaps = 0 = NOP
    for sec in alloc:
        o = sec["addr"] - CODE_LO
        code[o:o + sec["size"]] = data[sec["off"]:sec["off"] + sec["size"]]
        print(f"  {sec['name']:10s} {sec['addr']:#x} {sec['size']} B")
    code = bytes(code)
    entry = symbol(data, secs, a.symbol)

    mem = Mem(SECTIONS)
    alts = [dict(addr=hex(CODE_LO), before=mem.raw(CODE_LO, len(code)).hex(), after=code.hex(),
                 desc=f"{a.source.name}: code+data ({len(code)} B) at {CODE_LO:#x}, entry {a.symbol}={entry:#x}")]
    old_p24 = mem.raw(P24_PTR, 4)
    if struct.unpack("<I", old_p24)[0] != 0xC001DEE0:
        sys.exit("p24 of ID 2 is not the expected one (0xC001DEE0)")
    if entry != 0xC001DEE0:
        alts.append(dict(addr=hex(P24_PTR), before=old_p24.hex(), after=struct.pack("<I", entry).hex(),
                         desc=f"descriptor ID 2 +0x18 (p24) -> {entry:#x}"))
    effect_name = a.effect_name.encode("ascii")
    if len(effect_name) > 9:
        sys.exit("name longer than 9 characters")
    if mem.raw(NAME_ADDR, 10) != OLD_NAME:
        sys.exit("old name of ID 2 does not match")
    alts.append(dict(addr=hex(NAME_ADDR), before=OLD_NAME.hex(), after=effect_name.ljust(10, b"\0").hex(),
                     desc=f"name of ID 2 -> {a.effect_name}"))

    import re
    for spec in a.ir:                                # extra IRs in free space from sacrificed effects
        name_rec, hdr = spec.split("=", 1)
        if name_rec not in REGIONS:
            sys.exit(f"regiao desconhecida {name_rec}; use {list(REGIONS)}")
        lo, hi, desc_addr, old_name, new_name = REGIONS[name_rec]
        txt = Path(hdr).read_text(encoding="ascii")
        vals = [int(v) for v in re.findall(r"-?\d+", txt.split("{", 1)[1].split("}", 1)[0])]
        payload = struct.pack(f"<{len(vals)}h", *vals)
        if lo + len(payload) > hi:
            sys.exit(f"IR does not fit in {name_rec} ({len(payload)} B, free {hi - lo})")
        alts.append(dict(addr=hex(lo), before=mem.raw(lo, len(payload)).hex(), after=payload.hex(),
                         desc=f"{Path(hdr).name}: {len(vals)} int16 samples at {name_rec} ({lo:#x})"))
        empty = symbol(data, secs, a.empty)
        old = mem.raw(desc_addr + 0x18, 4)
        if struct.unpack("<I", old)[0] != lo:
            sys.exit(f"p24 of {name_rec} is not the expected one")
        alts.append(dict(addr=hex(desc_addr + 0x18), before=old.hex(), after=struct.pack("<I", empty).hex(),
                         desc=f"descriptor {name_rec} +0x18 (p24) -> {a.empty}={empty:#x} (never runs the IR)"))
        if mem.raw(desc_addr, 10) != old_name:
            sys.exit(f"name of {name_rec} does not match")
        alts.append(dict(addr=hex(desc_addr), before=old_name.hex(), after=new_name.ljust(10, b"\0").hex(),
                         desc=f"name {old_name.rstrip(bytes(1)).decode()} -> {new_name.decode()}"))
    if a.ui_cab:                                     # IR knob drawn as a CAB selector (work diary 28/11)
        def callp(addr, target, old_word):
            pce1 = addr & ~31                            # CALLP: target = PCE1 + cst21*4 (bits 27..7)
            cst = ((target - pce1) >> 2) & 0x1FFFFF
            return (old_word & ~(0x1FFFFF << 7)) | (cst << 7)
        for addr, sym, old_target in ((0xC004F610, "cabir_cond", 0xC00419CC), (0xC004F684, "cabir_desenha", 0xC000EB58)):
            old_word = struct.unpack("<I", mem.raw(addr, 4))[0]
            cst = (old_word >> 7) & 0x1FFFFF
            cst = cst - (1 << 21) if cst & (1 << 20) else cst
            if (addr & ~31) + 4 * cst & 0xFFFFFFFF != old_target or (old_word & 0x7C) != 0x10:
                sys.exit(f"instruction at {addr:#x} is not the expected CALLP ({old_word:#010x})")
            new_word = callp(addr, symbol(data, secs, sym), old_word)
            alts.append(dict(addr=hex(addr), before=struct.pack("<I", old_word).hex(), after=struct.pack("<I", new_word).hex(),
                             desc=f"UI: CALLP {old_target:#x} -> {sym}"))
        old_word = mem.raw(0xC004F624, 4)
        if old_word != bytes.fromhex("5a2a0100"):
            sys.exit("0xC004F624 is not the expected CMPEQ.L2 9,B0,B0")
        alts.append(dict(addr="0xc004f624", before=old_word.hex(), after=bytes.fromhex("5aa30400").hex(),
                         desc="UI: CMPEQ.L2 9,B0,B0 -> MVK.L2 1,B0 (the condition already comes from cabir_cond)"))

    for spec in a.text_table:                      # text tables of knob formatters
        addr_s, syms = spec.split("=", 1)
        addr = int(addr_s, 16)
        syms = syms.split(",")
        old = mem.raw(addr, 4 * len(syms))
        for k, p in enumerate(struct.unpack(f"<{len(syms)}I", old)):
            if mem.section_of(p) is None or not mem.raw(p, 1).isascii():
                sys.exit(f"table {addr:#x}[{k}] does not point to text ({p:#x})")
        new_items = [symbol(data, secs, sy) for sy in syms]
        for sy, p in zip(syms, new_items):
            if not CODE_LO <= p < CODE_HI:
                sys.exit(f"symbol {sy} outside our space ({p:#x})")
        alts.append(dict(addr=hex(addr), before=old.hex(), after=struct.pack(f"<{len(new_items)}I", *new_items).hex(),
                         desc=f"text table {addr:#x} -> {', '.join(f'{s}={p:#x}' for s, p in zip(syms, new_items))}"))
    a.output.write_text(json.dumps(alts, indent=1), encoding="utf-8")
    print(f"total {len(code)} B of {CODE_HI - CODE_LO} at {CODE_LO:#x}, entry {entry:#x}; {len(alts)} patches -> {a.output}")
    print("temporary files in", tmp)


if __name__ == "__main__":
    main()
