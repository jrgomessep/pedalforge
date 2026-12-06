#!/usr/bin/env python3
"""
build_nam.py - NAM A2 Lite capture as an effect of the Zoom G3 2.10 (feasibility test).

Builds nam_g3.c with the A2 Lite kernel generated from a .nam capture and writes:
  - <section>.bin for g3_rebuild_image.py --new-section C0108000=<section>.bin
    (code and small tables);
  - <output>.json for g3_rebuild_image.py --changes:
      * the 1,871 weights (float32, bit for bit as in the .nam) in three chunks,
        written in place over the audio routines of Z-Organ, M-Filter and Bomber;
      * Bomber's entry (ID 9) = "NAM": Z-Organ's OnOff and descriptor (init
        0xC0048D50, the CabIR setup), p24 -> nam_p24, 3 knobs (Input, Mix,
        Level) and Z-Organ's image struct (3 boxes and its art);
      * Z-Organ and M-Filter: p24 -> nam_empty (dry signal), names "Vazio" and
        "Vazio2", because their code areas now hold weights.
The image has no CabIR: the new section is the NAM's. To go back, flash CabIR
(F14, or an image from the loader) or the official updater.

With --ir (one per cabinet, up to 7) the effect is NAM + IR: each IR's magnitude
is fitted to 6 biquads (g3_cab_fit: high-pass, low-pass, 4 peaking, 0 dB from
200 Hz to 3 kHz), and the tables (with CabIR's HPF and LPF) go in place after
the weights, in the Bomber area. Knobs IR, HPF and LPF follow Level. A --probe
image keeps 3 knobs (the probe uses knobs 4..8) and plays --probe-cab.

--option picks the rate and the declared DSP cost (measured on a G3 2.10, 06/12/2026,
see OPTIONS): "full" plays the capture at 44.1 kHz and leaves room for one light
effect; "eco" runs the network at half rate (darker: the capture's EQ moves down
about an octave) and leaves room for a drive and two or three more. The pedal
checks the declared cost only when an effect is chosen on the pedal itself:
patches loaded over MIDI or from memory are not checked (229 played), so the
editor has to keep the sum too.

The kernel comes from ZoomMultistompZDL (themanro, MIT): tools/nam_prototype
(generate_block + exact_rings, the engine 0.26 block kernel without tone stack
and gate). Point --zdl-repo (or the ZOOM_ZDL_REPO variable) to a clone.

Usage:
  python nam/build_nam.py capture.nam --zdl-repo <ZoomMultistompZDL>
      --output nam/nam_changes.json --section nam/nam_section.bin
  python g3_rebuild_image.py "<updater.exe>" output_nam
      --changes nam/nam_changes.json --new-section C0108000=nam/nam_section.bin
  NAM + IR: add --ir "Marshall G12.wav" --ir "Orange 4x12 V30.wav" ...
"""
import argparse
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "cabir"))
from g3_map_effects import Mem                              # noqa: E402
from build_cabir import elf_sections, symbol                # noqa: E402

SECTIONS = Path(os.environ.get("G3_SECTIONS") or os.environ.get("G3_SECOES",
                HERE.parent / "work" / "sections_2.10"))
SEC_LO, SEC_SIZE = 0xC0108000, 10952                        # new AIS section (0xF3000 margin)
N_WEIGHTS = 1871
# In-place areas for the weights (safe ends from build_cabir.py; all were
# overwritten in images flashed during the CabIR phases): (name, start, end)
WEIGHT_AREAS = (("ZORGAN", 0xC001DEE0, 0xC001ECE0),          # Z-Organ p24 (CabIR F2-F10 code)
                ("MFILTER", 0xC001FA60, 0xC0020760),         # M-Filter p24 (F5-F7 IR)
                ("BOMBER", 0xC002CB40, 0xC002D380))          # Bomber p24 (CabIR F12-F14 code)
ZORGAN_ONOFF = 0xC008ED08                                    # OnOff, descriptor (+40), knobs (+80..)
ZORGAN_IMG = 0xC0067A48                                      # image struct of ID 2 (ID field)
ZORGAN_ART = 0xC0081C80                                      # its display art (Zoom RLE), at +8
BOMBER_ONOFF, BOMBER_IMG = 0xC008C978, 0xC0067918
MFILTER_ONOFF = 0xC008AA98
# knobs: (name, Z-Organ record index, max, default)
KNOBS = (("Input", 0, 100, 50), ("Mix", 1, 100, 100), ("Level", 5, 150, 100))
# NAM + IR: IR's max is the number of IRs (filled in by cab_knobs); HPF/LPF as CabIR (F14)
CAB_MAX_IRS = 7
# Declared DSP cost per option. The G3 admits an effect chosen on the pedal while the patch's
# declared costs add up to at most ADMISSION: measured on the pedal on 06/12/2026, 209.97
# accepted and 210.23 refused. cost = ADMISSION - what the other effects can take without clicks, measured with
# a riff through the pedal (RESULTADOS.md, 06/12): full rate, one effect up to ~25 clean and pairs
# of ~30 at the limit -> 28; half rate, 65.2 clean but HD Reverb clicks at 65.1 -> 62.
ADMISSION = 210.0
OPTIONS = {"full": dict(steps=8, room=28.0), "eco": dict(steps=4, room=62.0)}
HPF_HZ = (40, 50, 63, 80, 100, 125, 160, 200, 250, 315)          # knob 1..10 (0 = off)
LPF_HZ = (3000, 3500, 4000, 4500, 5000, 6000, 7000, 8000, 10000, 12000)   # knob 0..9 (10 = off)


def cab_knobs(n_irs):
    return KNOBS + (("IR", 0, n_irs, 1), ("HPF", 3, 10, 0), ("LPF", 4, 10, 10))


def find_cgt(arg):
    for p in ([arg] if arg else []) + [os.environ.get("C6000_CGT"),
                                       Path.home() / "Downloads" / "ti-cgt-c6000_8.5.0.LTS"]:
        if p and (Path(p) / "bin" / "cl6x.exe").exists():
            return Path(p)
    sys.exit("TI C6000 CGT not found: use --cgt or the C6000_CGT variable")


def generate_kernel(repo, model, work, steps=8):
    """A2 Lite block kernel (engine 0.26, no tone stack/gate) + the weights, float32."""
    sys.path.insert(0, str(repo / "tools" / "nam_prototype"))
    from generate import load                                # noqa: E402
    from generate_block import generate_block                # noqa: E402
    import exact_rings                                       # noqa: E402
    try:
        root, m, pre, layers, head, bias, scale = load(model)
    except (AssertionError, KeyError, TypeError) as e:
        sys.exit(f"{model}: not an A2 Lite capture (3-channel WaveNet, 1,871 weights) ({e!r})")
    generate_block(model, work)
    exact_rings.apply(work, interleave=True, regacc=True, extra_counts=(steps,) if steps < 8 else ())
    # weight order of generate_compact.compact (the kernel's table)
    w = list(pre)
    for cw, b, mix, rw, rb in layers:
        w.extend(cw.transpose(2, 0, 1).ravel())
        w.extend(b); w.extend(mix); w.extend(rw.ravel()); w.extend(rb)
    w.extend(head.ravel()); w.extend([bias, scale])
    weights = np.asarray(w, dtype=np.float32)
    if weights.size != N_WEIGHTS:
        sys.exit(f"{model}: {weights.size} weights, expected {N_WEIGHTS} (A2 Lite)")

    hdr_path = work / "nam_kernel_pedal.h"
    hdr = hdr_path.read_text()
    lit = re.search(r"static const float nam_weights\[\] = \{([^}]*)\};\n", hdr)
    if not lit:
        sys.exit("kernel: nam_weights table not found")
    parsed = np.asarray([float(v.rstrip("f")) for v in lit.group(1).split(",")], dtype=np.float32)
    if parsed.size != N_WEIGHTS or parsed.view(np.uint32).tolist() != weights.view(np.uint32).tolist():
        sys.exit("kernel: the header's weights differ from the model's")
    hdr = hdr.replace(lit.group(0), "")
    for old, new in (("typedef struct { unsigned pos,pad;",
                      "typedef struct { unsigned pos,pad; float wram[1872];"),
                     ("const float * restrict w=nam_weights;", "const float * restrict w=s->wram;")):
        if hdr.count(old) != 1:
            sys.exit(f"kernel: expected one '{old}' (generator changed?)")
        hdr = hdr.replace(old, new)
    hdr_path.write_text(hdr)
    meta = root.get("metadata") or {}
    return weights, dict(sample_rate=root.get("sample_rate"), name=meta.get("name"),
                         modeled_by=meta.get("modeled_by"), gear_make=meta.get("gear_make"),
                         gear_model=meta.get("gear_model"))


def write_weights(work, weights):
    bits = weights.view(np.uint32).tolist()
    total = sum(v ^ i for i, v in enumerate(bits)) & 0xFFFFFFFF      # = nam_copy_weights
    chunks, at = [], 0
    for name, lo, hi in WEIGHT_AREAS:
        n = min((hi - lo) // 4, len(bits) - at)
        chunks.append((name, bits[at:at + n]))
        at += n
    if at != len(bits) or any(not c for _, c in chunks):
        sys.exit("the weights do not fit the areas")
    h = [f"#define NAM_NWEIGHTS {len(bits)}u", f"#define NAM_WCHUNKS {len(chunks)}u",
         f"#define NAM_WSUM 0x{total:08X}u"]
    h += [f"extern const unsigned int nam_w{i}[{len(c)}];" for i, (_, c) in enumerate(chunks)]
    h.append("static const unsigned int *const nam_wchunk[NAM_WCHUNKS] = { "
             + ", ".join(f"nam_w{i}" for i in range(len(chunks))) + " };")
    h.append("static const unsigned int nam_wchunk_n[NAM_WCHUNKS] = { "
             + ", ".join(f"{len(c)}u" for _, c in chunks) + " };")
    (work / "nam_weights_g3.h").write_text("\n".join(h) + "\n")
    c = ['#include "nam_weights_g3.h"']
    for i, (_, ch) in enumerate(chunks):
        c += [f'#pragma DATA_SECTION(nam_w{i}, ".nam_w{i}")', f"#pragma DATA_ALIGN(nam_w{i}, 8)",
              f"const unsigned int nam_w{i}[{len(ch)}] = {{",
              ",\n".join(", ".join(f"0x{v:08X}u" for v in ch[k:k + 8]) for k in range(0, len(ch), 8)),
              "};"]
    (work / "nam_weights_g3.c").write_text("\n".join(c) + "\n")
    return chunks, total


def fit_irs(paths):
    """Each IR -> 6 biquads (block sign, gain in the 1st), 0 dB from 200 Hz to 3 kHz."""
    from concurrent.futures import ProcessPoolExecutor
    import g3_cab_fit as cf
    out = []
    with ProcessPoolExecutor() as pool:
        for path in paths:
            target, _ = cf.ir_target(path)
            target = target - np.mean(target[cf.BAND])
            secs, rms, mx = cf.fit(target, restarts=48, pool=pool)
            for b0, b1, b2, a1, a2 in secs:
                if max(abs(np.roots([1, -a1, -a2]))) >= 0.9999:
                    sys.exit(f"{path.name}: unstable fit")
            print(f"  IR {len(out) + 1}: {path.name}: fit RMS {rms:.2f} dB, max {mx:.2f} dB", flush=True)
            out.append(dict(name=path.name, secs=secs, rms=round(rms, 3), max=round(mx, 3)))
    return out


def write_cab(work, irs):
    """nam_cab_g3.h/.c: the cabinet biquads and CabIR's HPF/LPF, in .nam_cab."""
    from g3_cab_fit import rbj
    q = 2 ** -0.5

    def rows(secs):
        return ",\n    ".join("{" + ", ".join(f"{float(np.float32(v)):.9e}f" for v in sec) + "}" for sec in secs)
    n = len(irs)
    (work / "nam_cab_g3.h").write_text(
        "/* generated by build_nam.py; NAM_CAB_N comes from the command line */\n"
        "extern const float nam_cab_ir[NAM_CAB_N][6][5];\n"
        "extern const float nam_cab_hpf[10][5];\nextern const float nam_cab_lpf[10][5];\n")
    c = ['#include "nam_cab_g3.h"']
    for sym, body in (("nam_cab_ir[NAM_CAB_N][6][5]",
                       ",\n  ".join("{ /* " + ir["name"].replace("*/", "") + " */\n    " + rows(ir["secs"]) + "}"
                                     for ir in irs)),
                      ("nam_cab_hpf[10][5]", rows([rbj("hp", f, q) for f in HPF_HZ])),
                      ("nam_cab_lpf[10][5]", rows([rbj("lp", f, q) for f in LPF_HZ]))):
        name = sym.split("[")[0]
        c += [f'#pragma DATA_SECTION({name}, ".nam_cab")', f"#pragma DATA_ALIGN({name}, 8)",
              f"const float {sym} = {{\n  {body}}};"]
    (work / "nam_cab_g3.c").write_text("\n".join(c) + "\n")
    return 4 * (30 * n + 100)


def compile_link(cgt, work, source, defines=(), includes=(), chunks=None, cab=False):
    sources = [source, work / "nam_weights_g3.c"] + ([work / "nam_cab_g3.c"] if cab else [])
    cl6x = cgt / "bin" / "cl6x.exe"
    subprocess.run([str(cl6x), "--c99", "-mv6740", "--abi=eabi", "-O2", "--opt_for_speed=5",
                    "--mem_model:data=far", "--mem_model:const=far",
                    "--fp_mode=strict", "--fp_reassoc=off", *[f"--define={d}" for d in defines],
                    f"--include_path={cgt / 'include'}", f"--include_path={work}",
                    *[f"--include_path={i}" for i in includes],
                    f"--obj_directory={work}", "--keep_asm", f"--asm_directory={work}", "-c"]
                   + [str(f) for f in sources], check=True)
    mem = [f"NEWSEC: o = 0x{SEC_LO:08X} l = 0x{SEC_SIZE:X}"]
    areas = weight_regions(chunks)
    mem += [f"{n}: o = 0x{lo:08X} l = 0x{hi - lo:X}" for n, lo, hi in areas]
    secs = [".text > NEWSEC, align(32)", ".const > NEWSEC, align(8)"]
    secs += [f".nam_w{i} > {n}" for i, (n, _, _) in enumerate(WEIGHT_AREAS)]
    if cab:
        secs.append(".nam_cab > CAB")
    cmd = work / "link.cmd"
    cmd.write_text("MEMORY { " + "\n         ".join(mem) + " }\nSECTIONS { "
                   + "\n           ".join(secs) + " }\n")
    out = work / "nam.out"
    subprocess.run([str(cl6x), "-z"] + [str(work / (Path(f).stem + ".obj")) for f in sources] +
                   [str(cmd), f"--output_file={out}", f"--map_file={work / 'nam.map'}",
                    "--entry_point=nam_p24", "--no_demangle", "--unused_section_elimination=off",
                    f"--search_path={cgt / 'lib'}"], check=True)
    return out.read_bytes()


def weight_regions(chunks):
    """The weight areas trimmed to their chunks, and CAB = what is left of the last one."""
    regs = []
    for (name, lo, hi), (_, ch) in zip(WEIGHT_AREAS, chunks):
        end = lo + (4 * len(ch) + 7) // 8 * 8
        regs.append((name, lo, end))
    name, lo, hi = WEIGHT_AREAS[-1]
    regs.append(("CAB", regs[-1][2], hi))
    return regs


def entry_changes(mem, sym, chunks_in_place, name="NAM", cost=None, arts=None, knobs=KNOBS):
    """Patches to the original 2.10 image; each "before" is read from mem."""
    alts = []

    def alt(addr, new, desc):
        alts.append(dict(addr=hex(addr), before=mem.raw(addr, len(new)).hex(), after=bytes(new).hex(), desc=desc))

    for addr, data, desc in chunks_in_place:
        alt(addr, data, desc)
    zdesc = mem.raw(ZORGAN_ONOFF + 40, 40)
    if zdesc[:8] != b"Z-Organ\0" or struct.unpack_from("<I", zdesc, 0x18)[0] != WEIGHT_AREAS[0][1]:
        raise ValueError("Z-Organ descriptor does not match")
    bdesc = mem.raw(BOMBER_ONOFF + 40, 40)
    if bdesc[:8] != b"Bomber\0\0" or struct.unpack_from("<I", bdesc, 0x18)[0] != WEIGHT_AREAS[2][1]:
        raise ValueError("Bomber descriptor does not match")
    mdesc = mem.raw(MFILTER_ONOFF + 40, 40)
    if mdesc[:8] != b"M-Filter" or struct.unpack_from("<I", mdesc, 0x18)[0] != WEIGHT_AREAS[1][1]:
        raise ValueError("M-Filter descriptor does not match")

    # Bomber entry -> NAM, with the CabIR setup (Z-Organ's OnOff and descriptor)
    alt(BOMBER_ONOFF, mem.raw(ZORGAN_ONOFF, 40), "Bomber: OnOff record = Z-Organ's")
    d = bytearray(zdesc)
    d[0:8] = name.encode("ascii").ljust(8, b"\0")
    struct.pack_into("<I", d, 0x18, sym["nam_p24"])
    if cost is not None:
        struct.pack_into("<f", d, 0x20, cost)
    c = struct.unpack_from("<f", d, 0x20)[0]
    alt(BOMBER_ONOFF + 40, d, f"Bomber: descriptor = Z-Organ's (init 0xC0048D50, cost {c:.2f}), "
                              f"name {name}, p24 -> nam_p24={sym['nam_p24']:#x}")
    if len(knobs) > 7:
        raise ValueError("Bomber's entry has room for 7 knob records")
    for i, (kname, src, kmax, kdef) in enumerate(knobs):
        r = bytearray(mem.raw(ZORGAN_ONOFF + 80 + 40 * src, 40))
        r[0:8] = kname.encode("ascii").ljust(8, b"\0")
        struct.pack_into("<HH", r, 0x0A, kmax, kdef)
        if kname == "IR":
            struct.pack_into("<H", r, 0x0E, 0)              # as CabIR F14's IR record
        flags = struct.unpack_from("<I", r, 0x24)[0]
        last = i == len(knobs) - 1
        struct.pack_into("<I", r, 0x24, (flags | 4) if last else (flags & ~4))
        alt(BOMBER_ONOFF + 80 + 40 * i, r, f"NAM: knob {i} = {kname} (Z-Organ record {src}, max {kmax}, "
                                          f"default {kdef}{', last' if last else ''})")
    zi, bi = mem.raw(ZORGAN_IMG, 56), mem.raw(BOMBER_IMG, 56)
    if struct.unpack_from("<I", zi, 0)[0] != 2 or struct.unpack_from("<I", bi, 0)[0] != 9:
        raise ValueError("image structs do not match")
    if struct.unpack_from("<I", zi, 16)[0] != 3:
        raise ValueError("Z-Organ image struct with a box count other than 3")
    if struct.unpack_from("<I", zi, 8)[0] != ZORGAN_ART:
        raise ValueError("Z-Organ image struct does not point to its art")
    zi = bytearray(zi)
    if arts:
        struct.pack_into("<I", zi, 8, arts["nam"])
        alt(BOMBER_IMG + 4, zi[4:56], f"NAM: image struct = Z-Organ's (3 boxes), art {name} at {arts['nam']:#x}")
        alt(ZORGAN_IMG + 8, struct.pack("<I", arts["empty"]), f"Z-Organ: art Vazio at {arts['empty']:#x}")
    else:
        alt(BOMBER_IMG + 4, zi[4:56], "NAM: image struct = Z-Organ's (3 boxes, Z-Organ art)")

    # Z-Organ and M-Filter: their code areas hold weights now
    for onoff, desc, new_name in ((ZORGAN_ONOFF, zdesc, "Vazio"), (MFILTER_ONOFF, mdesc, "Vazio2")):
        d = bytearray(desc)
        d[0:8] = new_name.encode("ascii").ljust(8, b"\0")
        struct.pack_into("<I", d, 0x18, sym["nam_empty"])
        alt(onoff + 40, d[:0x1C], f"{desc[:8].rstrip(bytes(1)).decode()}: name {new_name}, "
                                  f"p24 -> nam_empty={sym['nam_empty']:#x} (its code area holds NAM weights)")
    return alts


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", type=Path, help="A2 Lite capture (.nam)")
    ap.add_argument("--zdl-repo", type=Path, default=os.environ.get("ZOOM_ZDL_REPO"),
                    help="clone of ZoomMultistompZDL (or ZOOM_ZDL_REPO)")
    ap.add_argument("--source", type=Path, default=HERE / "nam_g3.c")
    ap.add_argument("--name", default="NAM", help="effect name (up to 7 characters)")
    ap.add_argument("--option", choices=sorted(OPTIONS), default="full",
                    help="full = full rate, room for one light effect; eco = half rate, room for ~62 more")
    ap.add_argument("--cost", type=float, help="declared DSP cost (default: from --option)")
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--section", type=Path, required=True)
    ap.add_argument("--cgt", type=Path)
    ap.add_argument("--probe", action="store_true",
                    help="measure the DSP time (TSCL) and report it in knobs 4..8 of the patch being edited")
    ap.add_argument("--steps", type=int, choices=(4, 6, 7, 8),
                    help="tests: network steps per 8 samples (default: from --option; 8 full, 4 half rate)")
    ap.add_argument("--ir", type=Path, action="append", default=[],
                    help=f"cabinet IR (.wav), up to {CAB_MAX_IRS}: NAM + IR (knobs IR, HPF, LPF)")
    ap.add_argument("--probe-cab", default="1,0,10",
                    help="IR,HPF,LPF a --probe image with --ir plays (its knobs 4..8 are the probe's)")
    a = ap.parse_args()
    opt = OPTIONS[a.option]
    if a.steps is None:
        a.steps = opt["steps"]
    if a.cost is None:
        a.cost = round(ADMISSION - opt["room"], 2)
    if len(a.ir) > CAB_MAX_IRS:
        sys.exit(f"--ir: up to {CAB_MAX_IRS}")
    for f in a.ir:
        if not f.is_file():
            sys.exit(f"--ir: {f} not found")
    if not a.zdl_repo or not (Path(a.zdl_repo) / "tools" / "nam_prototype" / "generate_block.py").exists():
        sys.exit("--zdl-repo: point to a clone of ZoomMultistompZDL (tools/nam_prototype)")
    if not 1 <= len(a.name) <= 7 or not a.name.isascii():
        sys.exit("--name: 1 to 7 ASCII characters")
    cgt = find_cgt(a.cgt)
    mem = Mem(SECTIONS)

    work = Path(tempfile.mkdtemp(prefix="nam_g3_", dir=os.environ.get("NAM_TMP")))
    weights, meta = generate_kernel(Path(a.zdl_repo), a.model.resolve(), work, a.steps)
    chunks, wsum = write_weights(work, weights)
    defines = (["NAM_PROBE=1"] if a.probe else []) + ([f"NAM_RATE_STEPS={a.steps}"] if a.steps < 8 else [])
    irs, knobs = [], KNOBS
    if a.ir:
        irs = fit_irs(a.ir)
        cab_bytes = write_cab(work, irs)
        defines.append(f"NAM_CAB_N={len(irs)}")
        if a.probe:
            fixed = [int(v) for v in a.probe_cab.split(",")]
            if len(fixed) != 3:
                sys.exit("--probe-cab: IR,HPF,LPF")
            defines += [f"NAM_CAB_FIXED_{k}={v}" for k, v in zip(("IR", "HPF", "LPF"), fixed)]
        else:
            knobs = cab_knobs(len(irs))
        room = WEIGHT_AREAS[-1][2] - weight_regions(chunks)[-1][1]
        print(f"  cabinet tables {cab_bytes} B, {room} B free after the weights", flush=True)
        if cab_bytes > room:
            sys.exit("too many IRs for the room after the weights")
    data = compile_link(cgt, work, a.source.resolve(), defines,
                        [Path(a.zdl_repo) / "src" / "hardware_probes" / "namlite"], chunks, bool(irs))

    secs = elf_sections(data)
    alloc = [s for s in secs if s["flags"] & 2 and s["size"]]
    allowed = {".text", ".const", ".nam_cab"} | {f".nam_w{i}" for i in range(len(WEIGHT_AREAS))}
    bad = [s["name"] for s in alloc if s["name"] not in allowed or s["type"] == 8]
    if bad:
        sys.exit(f"sections not allowed: {bad}")
    in_place, newsec = [], []
    for s in alloc:
        blob = data[s["off"]:s["off"] + s["size"]]
        if s["name"].startswith(".nam_w"):
            i = int(s["name"][6:])
            n, lo, hi = WEIGHT_AREAS[i]
            if s["addr"] != lo or s["addr"] + s["size"] > hi or len(blob) != 4 * len(chunks[i][1]):
                sys.exit(f"{s['name']} outside {n}")
            if list(struct.unpack(f"<{len(blob) // 4}I", blob)) != chunks[i][1]:
                sys.exit(f"{s['name']} read back wrong")
            in_place.append((lo, blob, f"NAM weights {sum(len(c) for _, c in chunks[:i])}.."
                                       f"{sum(len(c) for _, c in chunks[:i + 1]) - 1} "
                                       f"({len(blob)} B) in the {n} code area"))
            print(f"  {s['name']:8s} {s['addr']:#x} {s['size']:5d} B ({n}, {hi - lo - s['size']} B to spare)")
        elif s["name"] == ".nam_cab":
            _, lo, hi = weight_regions(chunks)[-1]
            if s["addr"] < lo or s["addr"] + s["size"] > hi:
                sys.exit(".nam_cab outside the room after the weights")
            in_place.append((s["addr"], blob, f"NAM + IR: {len(irs)} cabinets + HPF/LPF tables "
                                              f"({len(blob)} B) after the weights in the Bomber area"))
            print(f"  {s['name']:8s} {s['addr']:#x} {s['size']:5d} B (Bomber area, after the weights)")
        else:
            newsec.append(s)
    end = max(s["addr"] + s["size"] for s in newsec)
    if min(s["addr"] for s in newsec) < SEC_LO or end > SEC_LO + SEC_SIZE:
        sys.exit(f"new section outside the region: ends at {end:#x}")
    sec = bytearray((end - SEC_LO + 3) // 4 * 4)
    for s in newsec:
        o = s["addr"] - SEC_LO
        sec[o:o + s["size"]] = data[s["off"]:s["off"] + s["size"]]
        print(f"  {s['name']:8s} {s['addr']:#x} {s['size']:5d} B (new section)")
    sym = {n: symbol(data, secs, n) for n in ("nam_p24", "nam_empty")}
    # display art: the name is drawn in it, so NAM and the emptied Z-Organ need their own.
    # Each goes in what is left of the Bomber area if it fits there, else in the new section.
    from make_art import custom_art
    arts = {}
    _, room_lo, room_hi = weight_regions(chunks)[-1]
    room_lo = max([room_lo] + [ad + len(b) for ad, b, _ in in_place if room_lo <= ad < room_hi])
    for key, title, labels in (("nam", a.name, ("IN", "MIX", "LVL")), ("empty", "Vazio", ())):
        rle, _ = custom_art(mem, title, labels)
        at = (room_lo + 3) & ~3
        if at + len(rle) <= room_hi:
            arts[key] = at
            room_lo = at + len(rle)
            in_place.append((at, rle, f"display art {title} ({len(rle)} B) in the Bomber area"))
            print(f"  art {title:6s} {at:#x} {len(rle):5d} B (Bomber area)")
            continue
        sec += bytes(-len(sec) % 4)
        arts[key] = SEC_LO + len(sec)
        sec += rle
        print(f"  art {title:6s} {arts[key]:#x} {len(rle):5d} B (new section)")
    sec += bytes(-len(sec) % 4)
    if len(sec) > SEC_SIZE:
        sys.exit(f"new section too big with the art: {len(sec)} of {SEC_SIZE} B")
    a.section.write_bytes(bytes(sec))
    print(f"  section {SEC_LO:#x}..{SEC_LO + len(sec):#x} ({len(sec)} of {SEC_SIZE} B) -> {a.section}")

    alts = entry_changes(mem, sym, in_place, name=a.name, cost=a.cost, arts=arts, knobs=knobs)
    a.output.write_text(json.dumps(alts, indent=1), encoding="utf-8")
    report = dict(model=a.model.name, model_sha256=hashlib.sha256(a.model.read_bytes()).hexdigest(),
                  **meta, weights=N_WEIGHTS, weight_sum=f"{wsum:#010x}",
                  section_bytes=len(sec), section_sha256=hashlib.sha256(sec).hexdigest(),
                  symbols={k: hex(v) for k, v in sym.items()}, patches=len(alts),
                  option=a.option, cost=a.cost, steps=a.steps, probe=a.probe, knobs=[k[0] for k in knobs],
                  irs=[dict(n=i + 1, name=ir["name"], fit_rms_db=ir["rms"], fit_max_db=ir["max"])
                       for i, ir in enumerate(irs)],
                  probe_cab=a.probe_cab if irs and a.probe else None)
    a.output.with_suffix(".report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(f"{len(alts)} patches -> {a.output}; temporary files in {work}")


if __name__ == "__main__":
    main()
