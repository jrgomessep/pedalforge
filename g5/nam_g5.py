#!/usr/bin/env python3
"""
nam_g5.py - NAM A2 Lite capture + IR (g3/nam/nam_g3.c) for the Zoom G5 1.20.

The same source as the G3's, built with the G5 addresses (as g5/cabir_g5.py does for CabIR)
and NAM_SLOTS=9. The G5 has room the G3 lacks: the code, the 1,871 weights, the cabinet
tables and the IR names go together in a new section at the start of the free RAM window
0xC0190000..0xC0198000, so nothing is written over other effects' code. With CabIR in the same
image, CabIR takes the rest of the window from 0xC0195000 (g5/cabir_g5.py --dual: 4 IRs). The
SDRAM past the firmware's static data (0xC0E791C0) is NOT free: a NAM at 0xC0F00000 booted but
the pedal froze on the first knob page redraw (07/12/2026), so it is used at run time. The NAM takes
the entry of Bomber (ID 9), Z-Organ (2) or MonoSynth (11), with Z-Organ's setup
(g5_image.py --nam --nam-host); the section's nam_ui_cfg tells the knob page's calls which
ID is the NAM and which is CabIR (built with NAM_MULTI_HOST).

Two steps, as on the G3:
  compile  (TI compiler + ZoomMultistompZDL) -> a template: the section's bytes and the
           addresses where the capture's data goes;
  assemble (no compiler)                     -> the section for one capture and its IRs.

Usage:
  python g5/nam_g5.py <capture.nam> --zdl-repo <ZoomMultistompZDL> --make-template g5/nam_templates/nam_full_ir.json
  python g5/g5_image.py <updater.exe> <out> --nam <capture.nam> --nam-ir a.wav --nam-ir b.wav
"""
import argparse
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAM_DIR = HERE.parent / "g3" / "nam"
for _p in (NAM_DIR, HERE.parent / "g3", HERE.parent / "g3" / "cabir"):
    sys.path.insert(0, str(_p))
import build_nam as bn                       # noqa: E402
from build_cabir import elf_sections, symbol  # noqa: E402
from cabir_g5 import DEFS                    # noqa: E402  (G5 1.20 addresses)

SEC_LO = 0xC0190000                          # free RAM window 0xC0190000..0xC0198000 (g5/README.md)
SEC_MAX = 0x4FE0                             # the NAM's part; CabIR takes 0xC0195000..0xC0198000 beside it
ART_CFG = 0xC0194FE0                         # 3 words for CabIR (g5_image.py): art field, normal and "NAM ON" arts
SHARED = 0xC0194FF0                          # 4 words between both (zeroed by g5_image.py): CabIR's last
NAM_BEAT = SHARED + 12                       # beat seen, its quiet count, its blocked flag; the NAM's beat
SLOTS = 9                                    # slots 1..9 (index 8 = the Z pedal's unit)
CAB_MAX_IRS = 14                             # as CabIR on the G5 (the G3's NAM takes 7)
TEMPLATE_FORMAT = "pedalforge-nam-g5-template-4"
TEMPLATES = HERE / "nam_templates"
# Only the full rate: on the G5 the NAM plays clean with 7 of the heaviest amps in the other slots
# (measured 07/12/2026), so the half-rate option has nothing to win. The declared cost stays the
# G3's (182): no admission limit was found on the G5.
OPTIONS = {"full": bn.OPTIONS["full"]}
COST = round(bn.ADMISSION - bn.OPTIONS["full"]["room"], 2)


def template_path(option):
    return TEMPLATES / f"nam_{option}_ir.json"


def compile_template(cgt, repo, model, work, steps=8):
    """nam_g3.c for the G5, NAM + IR, every allocated section at SEC_LO."""
    weights, _ = bn.generate_kernel(repo, model, work, steps)
    saved = bn.WEIGHT_AREAS
    bn.WEIGHT_AREAS = (("NEWSEC", 0, 4 * bn.N_WEIGHTS),)      # one chunk
    try:
        bn.write_weights(work, weights)
    finally:
        bn.WEIGHT_AREAS = saved
    bn.write_cab(work, [], CAB_MAX_IRS)
    defines = [f"{k}=0x{v:08X}u" for k, v in DEFS.items()] + [f"NAM_SLOTS={SLOTS}u", f"NAM_CAB_N={CAB_MAX_IRS}",
                                                                  "NAM_MULTI_HOST",
                                                                  f"NAM_BEAT=0x{NAM_BEAT:08X}u"]
    defines += [f"NAM_RATE_STEPS={steps}"] if steps < 8 else []
    sources = [NAM_DIR / "nam_g3.c", work / "nam_weights_g3.c", work / "nam_cab_g3.c", NAM_DIR / "nam_ui_stubs.asm"]
    cl6x = cgt / "bin" / "cl6x.exe"
    subprocess.run([str(cl6x), "--c99", "-mv6740", "--abi=eabi", "-O2", "--opt_for_speed=5",
                    "--mem_model:data=far", "--mem_model:const=far",
                    "--fp_mode=strict", "--fp_reassoc=off", *[f"--define={d}" for d in defines],
                    f"--include_path={cgt / 'include'}", f"--include_path={work}",
                    f"--include_path={Path(repo) / 'src' / 'hardware_probes' / 'namlite'}",
                    f"--obj_directory={work}", "--keep_asm", f"--asm_directory={work}", "-c"]
                   + [str(f) for f in sources], check=True)
    cmd = work / "link.cmd"
    cmd.write_text(f"MEMORY {{ NEWSEC: o = 0x{SEC_LO:08X} l = 0x{SEC_MAX:X} }}\n"
                   "SECTIONS { .text > NEWSEC, align(32)\n           .const > NEWSEC, align(8)\n"
                   "           .nam_w0 > NEWSEC, align(8)\n           .nam_cab > NEWSEC, align(8)\n"
                   "           .nam_cfg > NEWSEC, align(8) }\n")
    out = work / "nam.out"
    subprocess.run([str(cl6x), "-z"] + [str(work / (f.stem + ".obj")) for f in sources] +
                   [str(cmd), f"--output_file={out}", f"--map_file={work / 'nam.map'}",
                    "--entry_point=nam_p24", "--no_demangle", "--unused_section_elimination=off",
                    f"--search_path={cgt / 'lib'}"], check=True)
    data = out.read_bytes()
    secs = elf_sections(data)
    alloc = [x for x in secs if x["flags"] & 2 and x["size"]]
    bad = [x["name"] for x in alloc if x["name"] not in (".text", ".const", ".nam_w0", ".nam_cab", ".nam_cfg") or x["type"] == 8]
    if bad:
        raise ValueError(f"sections not allowed: {bad}")
    end = max(x["addr"] + x["size"] for x in alloc)
    if min(x["addr"] for x in alloc) < SEC_LO or end > SEC_LO + SEC_MAX:
        raise ValueError(f"section outside the window: ends at {end:#x}")
    sec = bytearray((end - SEC_LO + 3) // 4 * 4)
    for x in alloc:
        o = x["addr"] - SEC_LO
        sec[o:o + x["size"]] = data[x["off"]:x["off"] + x["size"]]
    names = ("nam_p24", "nam_empty", "nam_wsum", "nam_w0", "nam_cab_count", "nam_cab_ir", "nam_cab_hpf",
             "nam_cab_lpf", "nam_cab_name", "nam_cond", "nam_draw", "nam_ui_cfg")
    sym = {n: symbol(data, secs, n) for n in names}
    for n in ("nam_wsum", "nam_w0", "nam_cab_count", "nam_cab_ir", "nam_cab_name", "nam_ui_cfg"):
        if not SEC_LO <= sym[n] < SEC_LO + len(sec):
            raise ValueError(f"{n} is not in the section")
    return dict(format=TEMPLATE_FORMAT, pedal="g5", steps=steps, slots=SLOTS, cab_max=CAB_MAX_IRS,
                sym=sym, sec_lo=SEC_LO, section=bytes(sec).hex())


def assemble(tpl, weights, irs):
    """Template + capture weights (bn.read_capture) + fitted cabinets (bn.fit_irs) -> (section, sym).
    No compiler."""
    if tpl.get("format") != TEMPLATE_FORMAT:
        raise ValueError("not a G5 NAM template of this version")
    if len(irs) > tpl["cab_max"]:
        raise ValueError(f"this template takes up to {tpl['cab_max']} IRs")
    sym = {k: int(v) for k, v in tpl["sym"].items()}
    sec = bytearray.fromhex(tpl["section"])
    bits = struct.unpack(f"<{len(weights)}I", struct.pack(f"<{len(weights)}f", *weights))
    if len(bits) != bn.N_WEIGHTS:
        raise ValueError("not an A2 Lite capture")
    total = sum(v ^ i for i, v in enumerate(bits)) & 0xFFFFFFFF

    def put(addr, raw):
        sec[addr - SEC_LO:addr - SEC_LO + len(raw)] = raw
    put(sym["nam_wsum"], struct.pack("<I", total))
    put(sym["nam_w0"], struct.pack(f"<{len(bits)}I", *bits))
    put(sym["nam_cab_count"], struct.pack("<I", len(irs)))
    for n, vals in bn.cab_tables(irs, tpl["cab_max"]).items():
        put(sym[n], struct.pack(f"<{len(vals)}f", *vals))
    put(sym["nam_cab_name"], bn.name_table(irs, tpl["cab_max"]))
    return bytes(sec), sym, dict(weight_sum=f"{total:#010x}", ir_names=[bn.name_lines(i) for i in irs])


def knobs(n_irs):
    """(name, Z-Organ record, max, default) of the NAM's knobs: always the 6, so the code never reads
    a knob the page lacks (with no IR the IR knob only has 0 = no cabinet; HPF/LPF still work)."""
    return bn.KNOBS + (("IR", 0, n_irs, min(1, n_irs)), ("HPF", 3, 10, 0), ("LPF", 4, 10, 10))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", type=Path, help="any A2 Lite capture (only shapes the kernel)")
    ap.add_argument("--option", choices=sorted(OPTIONS), default="full")
    ap.add_argument("--zdl-repo", type=Path, default=os.environ.get("ZOOM_ZDL_REPO"))
    ap.add_argument("--cgt", type=Path)
    ap.add_argument("--make-template", type=Path, required=True, metavar="OUT")
    a = ap.parse_args()
    if not a.zdl_repo or not (a.zdl_repo / "tools" / "nam_prototype" / "generate_block.py").exists():
        sys.exit("--zdl-repo: point to a clone of ZoomMultistompZDL (tools/nam_prototype)")
    work = Path(tempfile.mkdtemp(prefix="nam_g5_", dir=os.environ.get("NAM_TMP")))
    tpl = compile_template(bn.find_cgt(a.cgt), a.zdl_repo, a.model.resolve(), work, OPTIONS[a.option]["steps"])
    tpl.update(option=a.option, source_sha256=hashlib.sha256((NAM_DIR / "nam_g3.c").read_bytes()).hexdigest())
    a.make_template.parent.mkdir(parents=True, exist_ok=True)
    a.make_template.write_text(json.dumps(tpl, indent=1), encoding="utf-8")
    n = len(tpl["section"]) // 2
    print(f"template -> {a.make_template}: section {n} of {SEC_MAX} B; temporary files in {work}")


if __name__ == "__main__":
    main()
