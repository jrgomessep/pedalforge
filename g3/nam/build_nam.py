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
                         gear_model=meta.get("gear_model"), gear_type=meta.get("gear_type"),
                         tone_type=meta.get("tone_type"))


def split_weights(weights):
    """The weights' bits in chunks over WEIGHT_AREAS, and their sum (= nam_copy_weights)."""
    bits = np.asarray(weights, dtype=np.float32).view(np.uint32).tolist()
    total = sum(v ^ i for i, v in enumerate(bits)) & 0xFFFFFFFF
    chunks, at = [], 0
    for name, lo, hi in WEIGHT_AREAS:
        n = min((hi - lo) // 4, len(bits) - at)
        chunks.append((name, bits[at:at + n]))
        at += n
    if at != len(bits) or any(not c for _, c in chunks):
        raise ValueError("the weights do not fit the areas")
    return chunks, total


def write_weights(work, weights):
    chunks, total = split_weights(weights)
    bits_n = sum(len(c) for _, c in chunks)
    # the sum is data (not an immediate in the code), so the compiled code is the same for every capture
    h = [f"#define NAM_NWEIGHTS {bits_n}u", f"#define NAM_WCHUNKS {len(chunks)}u",
         "extern const unsigned int nam_wsum;", "#define NAM_WSUM nam_wsum"]
    h += [f"extern const unsigned int nam_w{i}[{len(c)}];" for i, (_, c) in enumerate(chunks)]
    h.append("static const unsigned int *const nam_wchunk[NAM_WCHUNKS] = { "
             + ", ".join(f"nam_w{i}" for i in range(len(chunks))) + " };")
    h.append("static const unsigned int nam_wchunk_n[NAM_WCHUNKS] = { "
             + ", ".join(f"{len(c)}u" for _, c in chunks) + " };")
    (work / "nam_weights_g3.h").write_text("\n".join(h) + "\n")
    c = ['#include "nam_weights_g3.h"', f"const unsigned int nam_wsum = 0x{total:08X}u;"]
    for i, (_, ch) in enumerate(chunks):
        c += [f'#pragma DATA_SECTION(nam_w{i}, ".nam_w{i}")', f"#pragma DATA_ALIGN(nam_w{i}, 8)",
              f"const unsigned int nam_w{i}[{len(ch)}] = {{",
              ",\n".join(", ".join(f"0x{v:08X}u" for v in ch[k:k + 8]) for k in range(0, len(ch), 8)),
              "};"]
    (work / "nam_weights_g3.c").write_text("\n".join(c) + "\n")
    return chunks, total


# ZoomMultistompZDL tools/nam_prototype/generate.py (Roman Rusinov, MIT): the A2 Lite shape
A2_D = (1, 3, 7, 17, 41, 101, 239, 1, 3, 7, 17, 41, 101, 239, 1, 13, 1, 3, 7, 17, 41, 101, 239)
A2_K = (6,) * 14 + (15, 15) + (6,) * 7


def read_capture(path):
    """The weights of an A2 Lite capture in the kernel's order, and its metadata, with no compiler and
    no ZoomMultistompZDL (its generate.load and generate_compact's order, ported). ValueError if the
    capture is not an A2 Lite (3-channel WaveNet, 1,871 weights)."""
    try:
        root = json.loads(Path(path).read_text(encoding="utf-8"))
        m = root
        if root.get("architecture") == "SlimmableContainer":
            m = root["config"]["submodels"][0]["model"]
        cfg = m["config"]
        l = cfg["layers"][0]
        ok = (m["architecture"] == "WaveNet" and len(cfg["layers"]) == 1 and cfg["head"] is None
              and (l["channels"], l["bottleneck"], l["input_size"], l["condition_size"]) == (3, 3, 1, 1)
              and tuple(l["kernel_sizes"]) == A2_K and tuple(l["dilations"]) == A2_D
              and l["head"] == {"out_channels": 1, "kernel_size": 16, "bias": True}
              and l["layer1x1"]["active"] and l["layer1x1"]["groups"] == 1
              and not l["head1x1"]["active"] and l["groups_input"] == l["groups_input_mixin"] == 1
              and l["gating_mode"] == ["none"] * 23
              and all(a["type"] == "LeakyReLU" and a["negative_slope"] == .01 for a in l["activation"])
              and not any(v.get("active", False) for k, v in l.items() if "film" in k))
        w = np.asarray(m["weights"], np.float32)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as e:
        raise ValueError(f"{Path(path).name}: not a NAM capture we can read ({e!r})") from e
    if not ok or w.size != N_WEIGHTS:
        raise ValueError(f"{Path(path).name}: not an A2 Lite capture (3-channel WaveNet, {N_WEIGHTS} weights)")
    at = 0

    def take(*shape):
        nonlocal at
        n = int(np.prod(shape))
        v = w[at:at + n].reshape(shape)
        at += n
        return v
    out = [take(3)]
    for k in A2_K:
        cw, b, mix, rw, rb = take(3, 3, k), take(3), take(3), take(3, 3), take(3)
        out += [cw.transpose(2, 0, 1).ravel(), b, mix, rw.ravel(), rb]
    out += [take(3, 16).ravel(), take(1), take(1)]
    weights = np.concatenate(out).astype(np.float32)
    meta = root.get("metadata") or {}
    return weights, dict(sample_rate=root.get("sample_rate"), name=meta.get("name"),
                         modeled_by=meta.get("modeled_by"), gear_make=meta.get("gear_make"),
                         gear_model=meta.get("gear_model"), gear_type=meta.get("gear_type"),
                         tone_type=meta.get("tone_type"))


def fit_ir(path, pool=None, progress=None):
    """One IR -> 6 biquads (block sign, gain in the 1st), 0 dB from 200 Hz to 3 kHz.
    pool: executor for the 48 restarts (same result); progress(done, total)."""
    import g3_cab_fit as cf
    target, _ = cf.ir_target(path)
    target = target - np.mean(target[cf.BAND])
    secs, rms, mx = cf.fit(target, restarts=48, pool=pool, progress=progress)
    for b0, b1, b2, a1, a2 in secs:
        if max(abs(np.roots([1, -a1, -a2]))) >= 0.9999:
            raise ValueError(f"{Path(path).name}: unstable fit")
    return dict(name=Path(path).name, secs=[[float(v) for v in sec] for sec in secs],
                rms=round(float(rms), 3), max=round(float(mx), 3))


def _one_thread():
    """Pool worker start: one BLAS thread each (many processes x many BLAS threads ran out of memory)."""
    for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[k] = "1"


def fit_irs(paths):
    """Fits the IRs, the restarts spread over up to 8 processes (as the app's fitpool); serially when the
    processes can't run (the result is the same)."""
    from concurrent.futures import ProcessPoolExecutor
    from concurrent.futures.process import BrokenProcessPool
    out = []
    workers = max(1, min(8, (os.cpu_count() or 2) - 1))
    pool = ProcessPoolExecutor(workers, initializer=_one_thread) if workers > 1 else None
    try:
        for path in paths:
            try:
                try:
                    ir = fit_ir(path, pool)
                except BrokenProcessPool:
                    print("  (worker processes failed; fitting in this process)", flush=True)
                    pool.shutdown(wait=False, cancel_futures=True)
                    pool = None
                    ir = fit_ir(path, None)
            except ValueError as e:
                sys.exit(str(e))
            print(f"  IR {len(out) + 1}: {ir['name']}: fit RMS {ir['rms']:.2f} dB, max {ir['max']:.2f} dB", flush=True)
            out.append(ir)
    finally:
        if pool is not None:
            pool.shutdown()
    return out


def peak_db(secs):
    """The highest gain (dB) of a fitted cabinet (6 biquads b0 b1 b2 a1 a2), 20 Hz to 20 kHz."""
    from scipy.signal import sosfreqz
    sos = np.array([[b0, b1, b2, 1.0, -a1, -a2] for b0, b1, b2, a1, a2 in secs])
    f, h = sosfreqz(sos, worN=np.geomspace(20, 20000, 2048), fs=48000)
    return float(20 * np.log10(np.max(np.abs(h)) + 1e-12))


def headroom(secs):
    """The fit sets 0 dB on average from 200 Hz to 3 kHz, but a cabinet's low resonance can stand up to
    +6..+17 dB above that, and after NAM's full-scale output it clipped (G3, 08/12). A cabinet whose peak
    is above 0 dB is turned down (in its first biquad's gain) until the peak is 0 dB."""
    peak = peak_db(secs)
    if peak <= 0:
        return [list(sec) for sec in secs]
    g = 10 ** (-peak / 20)
    first = [secs[0][0] * g, secs[0][1] * g, secs[0][2] * g, secs[0][3], secs[0][4]]
    return [first] + [list(sec) for sec in secs[1:]]


def cab_tables(irs, room=CAB_MAX_IRS):
    """{symbol: float32 rows} of the .nam_cab tables: `room` cabinets (unused ones zero, the
    effect only reads the first nam_cab_count; each with its peak at 0 dB at most, see headroom)
    and CabIR's HPF/LPF."""
    from g3_cab_fit import rbj
    q = 2 ** -0.5
    ir = [headroom(x["secs"]) for x in irs] + [[[0.0] * 5] * 6] * (room - len(irs))
    return {"nam_cab_ir": [v for secs in ir for sec in secs for v in sec],
            "nam_cab_hpf": [v for f in HPF_HZ for v in rbj("hp", f, q)],
            "nam_cab_lpf": [v for f in LPF_HZ for v in rbj("lp", f, q)]}


NAME_LIMITS = (6, 5, 6)              # IR name on the display, per line (CabIR's, measured 29/11)


def name_lines(ir):
    """The 3 display lines of a fitted cabinet: its "lines" if given, else from the first 3
    words of its name. Printable ASCII without quotes or backslash, cut to NAME_LIMITS."""
    import re
    lines = ir.get("lines")
    if not lines:
        words = Path(str(ir.get("name") or "IR")).stem.replace("_", " ").replace("-", " ").split()
        lines = [re.sub(r"(\d)X(\d)", r"\1x\2", w.upper()) for w in words[:3]]
    out = []
    for j, x in enumerate((list(lines) + ["", "", ""])[:3]):
        x = "".join(c for c in str(x) if 32 <= ord(c) < 127 and c not in '"\\')
        out.append(x[:NAME_LIMITS[j]].rstrip())
    if not any(out):
        out[0] = "IR"
    return out


def name_table(irs, room=CAB_MAX_IRS):
    """nam_cab_name[room][3][12] as bytes (unused rows zero)."""
    b = bytearray(room * 36)
    for i, ir in enumerate(irs):
        for j, x in enumerate(name_lines(ir)):
            b[36 * i + 12 * j:36 * i + 12 * j + len(x)] = x.encode("ascii")
    return bytes(b)


def write_cab(work, irs, room=CAB_MAX_IRS):
    """nam_cab_g3.h/.c: the cabinet biquads and CabIR's HPF/LPF in .nam_cab, the count in .const."""
    tabs = cab_tables(irs, room)

    def rows(vals):
        return ",\n    ".join("{" + ", ".join(f"{float(np.float32(v)):.9e}f" for v in vals[i:i + 5]) + "}"
                              for i in range(0, len(vals), 5))
    (work / "nam_cab_g3.h").write_text(
        "/* generated by build_nam.py; NAM_CAB_N (room for cabinets) comes from the command line */\n"
        "extern const unsigned int nam_cab_count;\n"
        "extern const float nam_cab_ir[NAM_CAB_N][6][5];\n"
        "extern const float nam_cab_hpf[10][5];\nextern const float nam_cab_lpf[10][5];\n"
        "extern const char nam_cab_name[NAM_CAB_N][3][12];\n")
    c = ['#include "nam_cab_g3.h"', f"const unsigned int nam_cab_count = {len(irs)}u;"]
    for sym, n in (("nam_cab_ir", "[NAM_CAB_N][6][5]"), ("nam_cab_hpf", "[10][5]"), ("nam_cab_lpf", "[10][5]")):
        c += [f'#pragma DATA_SECTION({sym}, ".nam_cab")', f"#pragma DATA_ALIGN({sym}, 8)",
              f"const float {sym}{n} = {{\n    {rows(tabs[sym])}}};"]
    names = name_table(irs, room)
    c.append("const char nam_cab_name[NAM_CAB_N][3][12] = {" + ", ".join(str(v) for v in names) + "};")
    (work / "nam_cab_g3.c").write_text("\n".join(c) + "\n")
    return 4 * sum(len(v) for v in tabs.values())


def compile_link(cgt, work, source, defines=(), includes=(), chunks=None, cab=False, ui=False):
    sources = [source, work / "nam_weights_g3.c"] + ([work / "nam_cab_g3.c"] if cab else [])
    sources += [HERE / "nam_ui_stubs.asm"] if ui else []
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


# the knob page's calls that draw the amps' CAB name (as CabIR, g3/cabir/build_cabir_section.py)
UI = ((0xC004F610, "nam_cond", 0xC00419CC), (0xC004F684, "nam_draw", 0xC000EB58))
UI_CMPEQ = (0xC004F624, bytes.fromhex("5a2a0100"), bytes.fromhex("5aa30400"))   # CMPEQ 9 -> MVK 1


def ui_changes(mem, sym):
    """The IR knob shows the cabinet's name: the 2 CALLPs -> nam_cond/nam_draw, CMPEQ -> MVK."""
    alts = []
    for addr, s, old_target in UI:
        old = struct.unpack("<I", mem.raw(addr, 4))[0]
        cst = (old >> 7) & 0x1FFFFF
        cst = cst - (1 << 21) if cst & (1 << 20) else cst
        if ((addr & ~31) + 4 * cst) & 0xFFFFFFFF != old_target or (old & 0x7C) != 0x10:
            raise ValueError(f"{addr:#x} is not the expected CALLP")
        new = (old & ~(0x1FFFFF << 7)) | ((((sym[s] - (addr & ~31)) >> 2) & 0x1FFFFF) << 7)
        alts.append(dict(addr=hex(addr), before=old.to_bytes(4, "little").hex(),
                         after=struct.pack("<I", new).hex(), desc=f"UI: CALLP {old_target:#x} -> {s}"))
    addr, before, after = UI_CMPEQ
    if mem.raw(addr, 4) != before:
        raise ValueError(f"{addr:#x} is not the expected CMPEQ")
    alts.append(dict(addr=hex(addr), before=before.hex(), after=after.hex(), desc="UI: CMPEQ.L2 9,B0,B0 -> MVK.L2 1,B0"))
    return alts


EMPTY_NAMES = ("Vazio", "Vazio2")                           # emptied Z-Organ / M-Filter (English: Empty, Empty2)


def entry_changes(mem, sym, chunks_in_place, name="NAM", cost=None, arts=None, knobs=KNOBS, empty=EMPTY_NAMES):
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
        alt(ZORGAN_IMG + 8, struct.pack("<I", arts["empty"]), f"Z-Organ: art {empty[0]} at {arts['empty']:#x}")
    else:
        alt(BOMBER_IMG + 4, zi[4:56], "NAM: image struct = Z-Organ's (3 boxes, Z-Organ art)")

    # Z-Organ and M-Filter: their code areas hold weights now
    for onoff, desc, new_name in ((ZORGAN_ONOFF, zdesc, empty[0]), (MFILTER_ONOFF, mdesc, empty[1])):
        d = bytearray(desc)
        d[0:8] = new_name.encode("ascii").ljust(8, b"\0")
        struct.pack_into("<I", d, 0x18, sym["nam_empty"])
        alt(onoff + 40, d[:0x1C], f"{desc[:8].rstrip(bytes(1)).decode()}: name {new_name}, "
                                  f"p24 -> nam_empty={sym['nam_empty']:#x} (its code area holds NAM weights)")
    if "nam_draw" in sym:
        alts += ui_changes(mem, sym)
    return alts


TEMPLATE_FORMAT = "pedalforge-nam-template-1"
TEMPLATES = HERE / "templates"


def template_path(option, cab):
    """The shipped template for an option ("full"/"eco"), with or without cabinets."""
    return TEMPLATES / f"nam_{option}{'_ir' if cab else ''}.json"


def compile_template(cgt, repo, model, work, steps=8, cab=False, probe=False, probe_cab=None,
                     source=HERE / "nam_g3.c"):
    """Compiles nam_g3.c into a template: the new section's bytes and the addresses where the
    capture-dependent data goes. Needs the TI compiler and ZoomMultistompZDL (for the kernel); the
    weights of `model` only shape the kernel, which is the same for every A2 Lite capture."""
    weights, _ = generate_kernel(repo, model, work, steps)
    chunks, _ = write_weights(work, weights)
    defines = (["NAM_PROBE=1"] if probe else []) + ([f"NAM_RATE_STEPS={steps}"] if steps < 8 else [])
    if cab:
        cab_bytes = write_cab(work, [])
        defines.append(f"NAM_CAB_N={CAB_MAX_IRS}")
        if probe:
            fixed = [int(v) for v in (probe_cab or "1,0,10").split(",")]
            if len(fixed) != 3:
                raise ValueError("probe_cab: IR,HPF,LPF")
            defines += [f"NAM_CAB_FIXED_{k}={v}" for k, v in zip(("IR", "HPF", "LPF"), fixed)]
        room = WEIGHT_AREAS[-1][2] - weight_regions(chunks)[-1][1]
        if cab_bytes > room:
            raise ValueError(f"cabinet tables {cab_bytes} B, only {room} B after the weights")
    ui = cab and not probe
    data = compile_link(cgt, work, Path(source).resolve(), defines,
                        [Path(repo) / "src" / "hardware_probes" / "namlite"], chunks, cab, ui)
    secs = elf_sections(data)
    alloc = [x for x in secs if x["flags"] & 2 and x["size"]]
    allowed = {".text", ".const", ".nam_cab"} | {f".nam_w{i}" for i in range(len(WEIGHT_AREAS))}
    bad = [x["name"] for x in alloc if x["name"] not in allowed or x["type"] == 8]
    if bad:
        raise ValueError(f"sections not allowed: {bad}")
    tpl = dict(format=TEMPLATE_FORMAT, steps=steps, cab=cab, probe=probe,
               probe_cab=probe_cab if cab and probe else None, sym={})
    newsec = []
    for x in alloc:
        if x["name"].startswith(".nam_w"):
            n, lo, hi = WEIGHT_AREAS[int(x["name"][6:])]
            if x["addr"] != lo or x["addr"] + x["size"] > hi:
                raise ValueError(f"{x['name']} outside {n}")
        elif x["name"] == ".nam_cab":
            _, lo, hi = weight_regions(chunks)[-1]
            if x["addr"] < lo or x["addr"] + x["size"] > hi:
                raise ValueError(".nam_cab outside the room after the weights")
            tpl["cab_lo"], tpl["cab_size"] = x["addr"], x["size"]
        else:
            newsec.append(x)
    end = max(x["addr"] + x["size"] for x in newsec)
    if min(x["addr"] for x in newsec) < SEC_LO or end > SEC_LO + SEC_SIZE:
        raise ValueError(f"new section outside the region: ends at {end:#x}")
    sec = bytearray((end - SEC_LO + 3) // 4 * 4)
    for x in newsec:
        o = x["addr"] - SEC_LO
        sec[o:o + x["size"]] = data[x["off"]:x["off"] + x["size"]]
    names = ["nam_p24", "nam_empty", "nam_wsum"] + (["nam_cab_count", "nam_cab_ir", "nam_cab_hpf", "nam_cab_lpf"]
                                                    if cab else []) + (["nam_cab_name", "nam_cond", "nam_draw"] if ui else [])
    for n in names:
        tpl["sym"][n] = symbol(data, secs, n)
    for n in ("nam_wsum", "nam_cab_count", "nam_cab_name"):
        if n in tpl["sym"] and not SEC_LO <= tpl["sym"][n] < SEC_LO + len(sec):
            raise ValueError(f"{n} is not in the new section")
    tpl["section"] = bytes(sec).hex()
    return tpl


def assemble(tpl, weights, irs, mem, name="NAM", cost=None, empty=EMPTY_NAMES):
    """A template + a capture's weights (read_capture) + fitted cabinets (dicts with name and
    secs, as fit_irs gives them) -> (patches for g3_rebuild_image.py --changes, new section,
    info). No compiler: this is what the app runs."""
    if tpl.get("format") != TEMPLATE_FORMAT:
        raise ValueError("not a NAM template of this version")
    if tpl["cab"] and not 1 <= len(irs) <= CAB_MAX_IRS:
        raise ValueError(f"this template takes 1 to {CAB_MAX_IRS} IRs")
    if not tpl["cab"] and irs:
        raise ValueError("this template has no cabinets (use the one with IRs)")
    sym = {k: int(v) for k, v in tpl["sym"].items()}
    chunks, total = split_weights(weights)
    sec = bytearray.fromhex(tpl["section"])

    def put32(addr, value):
        struct.pack_into("<I", sec, addr - SEC_LO, value)
    put32(sym["nam_wsum"], total)
    in_place, at = [], 0
    for (n, lo, _), (_, ch) in zip(WEIGHT_AREAS, chunks):
        in_place.append((lo, struct.pack(f"<{len(ch)}I", *ch),
                         f"NAM weights {at}..{at + len(ch) - 1} ({4 * len(ch)} B) in the {n} code area"))
        at += len(ch)
    knobs = KNOBS
    if tpl["cab"]:
        put32(sym["nam_cab_count"], len(irs))
        if "nam_cab_name" in sym:
            names = name_table(irs)
            o = sym["nam_cab_name"] - SEC_LO
            sec[o:o + len(names)] = names
        lo = int(tpl["cab_lo"])
        cab = bytearray(int(tpl["cab_size"]))
        for n, vals in cab_tables(irs).items():
            struct.pack_into(f"<{len(vals)}f", cab, sym[n] - lo, *vals)
        in_place.append((lo, bytes(cab), f"NAM + IR: {len(irs)} cabinets + HPF/LPF tables "
                                         f"({len(cab)} B) after the weights in the Bomber area"))
        if not tpl["probe"]:
            knobs = cab_knobs(len(irs))
    # display art: the name is drawn in it, so NAM and the emptied Z-Organ need their own.
    # Each goes in what is left of the Bomber area if it fits there, else in the new section.
    from make_art import custom_art
    arts, where = {}, []
    _, room_lo, room_hi = weight_regions(chunks)[-1]
    room_lo = max([room_lo] + [ad + len(b) for ad, b, _ in in_place if room_lo <= ad < room_hi])
    for key, title, labels in (("nam", name, ("IN", "MIX", "LVL")), ("empty", empty[0], ())):
        rle, _ = custom_art(mem, title, labels)
        at = (room_lo + 3) & ~3
        if at + len(rle) <= room_hi:
            arts[key] = at
            room_lo = at + len(rle)
            in_place.append((at, rle, f"display art {title} ({len(rle)} B) in the Bomber area"))
            where.append((title, at, len(rle), "Bomber area"))
            continue
        sec += bytes(-len(sec) % 4)
        arts[key] = SEC_LO + len(sec)
        sec += rle
        where.append((title, arts[key], len(rle), "new section"))
    sec += bytes(-len(sec) % 4)
    if len(sec) > SEC_SIZE:
        raise ValueError(f"new section too big with the art: {len(sec)} of {SEC_SIZE} B")
    alts = entry_changes(mem, {k: sym[k] for k in ("nam_p24", "nam_empty", "nam_cond", "nam_draw") if k in sym},
                         in_place,
                         name=name, cost=cost, arts=arts, knobs=knobs, empty=empty)
    info = dict(weight_sum=f"{total:#010x}", section_bytes=len(sec),
                section_sha256=hashlib.sha256(sec).hexdigest(), knobs=[k[0] for k in knobs],
                arts=where, ir_names=[name_lines(i) for i in irs], in_place=[(hex(a), len(b), d) for a, b, d in in_place])
    return alts, bytes(sec), info


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", type=Path, help="A2 Lite capture (.nam)")
    ap.add_argument("--name", default="NAM", help="effect name, also drawn on the display: letters "
                                                    "ACEIMNRVabimoptyz, about 4 (default NAM)")
    ap.add_argument("--option", choices=sorted(OPTIONS), default="full",
                    help="full = full rate, room for one light effect; eco = half rate, room for ~62 more")
    ap.add_argument("--cost", type=float, help="declared DSP cost (default: from --option)")
    ap.add_argument("--ir", type=Path, action="append", default=[],
                    help=f"cabinet IR (.wav), up to {CAB_MAX_IRS}: NAM + IR (knobs IR, HPF, LPF)")
    ap.add_argument("--output", type=Path, help="patches (.json) for g3_rebuild_image.py --changes")
    ap.add_argument("--section", type=Path, help="new section (.bin) for --new-section C0108000=")
    ap.add_argument("--template", type=Path, help="template to assemble from (default: the shipped one "
                                                  "for --option, with or without IRs)")
    ap.add_argument("--compile", action="store_true", help="compile the template now instead of a shipped one")
    ap.add_argument("--make-template", type=Path, metavar="OUT",
                    help="compile the template for --option/--ir/--probe/--steps, write it and stop "
                         "(the capture only shapes the kernel; any A2 Lite will do)")
    ap.add_argument("--zdl-repo", type=Path, default=os.environ.get("ZOOM_ZDL_REPO"),
                    help="compiling: clone of ZoomMultistompZDL (or ZOOM_ZDL_REPO)")
    ap.add_argument("--source", type=Path, default=HERE / "nam_g3.c")
    ap.add_argument("--cgt", type=Path)
    ap.add_argument("--probe", action="store_true",
                    help="measure the DSP time (TSCL) and report it in knobs 4..8 of the patch being edited")
    ap.add_argument("--steps", type=int, choices=(4, 6, 7, 8),
                    help="tests: network steps per 8 samples (default: from --option; 8 full, 4 half rate)")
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
    if not 1 <= len(a.name) <= 7 or not a.name.isascii():
        sys.exit("--name: 1 to 7 ASCII characters")
    from make_art import F57, width
    bad = sorted(set(a.name) - set(F57))
    if bad or width(a.name, F57, scl=2) > 66:
        sys.exit(f"--name {a.name!r}: drawn on the display in a big font that has only the letters "
                 f"{''.join(sorted(F57))} and fits about 4 of them" + (f" (missing: {''.join(bad)})" if bad else
                                                                        " (too wide)") + "; e.g. NAM")
    cab = bool(a.ir)
    shipped = template_path(a.option, cab)
    compiling = a.make_template or a.compile or (not a.template and (a.probe or a.steps != opt["steps"]
                                                                     or not shipped.exists()))
    if compiling:
        if not a.zdl_repo or not (Path(a.zdl_repo) / "tools" / "nam_prototype" / "generate_block.py").exists():
            sys.exit("--zdl-repo: point to a clone of ZoomMultistompZDL (tools/nam_prototype)")
        work = Path(tempfile.mkdtemp(prefix="nam_g3_", dir=os.environ.get("NAM_TMP")))
        tpl = compile_template(find_cgt(a.cgt), Path(a.zdl_repo), a.model.resolve(), work, a.steps, cab,
                               a.probe, a.probe_cab if a.probe else None, a.source)
        print(f"  compiled template: section {len(tpl['section']) // 2} B; temporary files in {work}")
        if a.make_template:
            tpl.update(option=a.option if a.steps == opt["steps"] else None, source_sha256=hashlib.sha256(
                a.source.read_bytes()).hexdigest())
            a.make_template.parent.mkdir(parents=True, exist_ok=True)
            a.make_template.write_text(json.dumps(tpl, indent=1), encoding="utf-8")
            print(f"template -> {a.make_template}")
            return
    else:
        path = a.template or shipped
        tpl = json.loads(path.read_text(encoding="utf-8"))
        print(f"  template {path.name} (steps {tpl['steps']}, {'NAM + IR' if tpl['cab'] else 'NAM'})")
    if not a.output or not a.section:
        sys.exit("--output and --section are needed to build")
    try:
        weights, meta = read_capture(a.model)
    except ValueError as e:
        sys.exit(str(e))
    irs = fit_irs(a.ir) if a.ir else []
    alts, sec, info = assemble(tpl, weights, irs, Mem(SECTIONS), name=a.name, cost=a.cost)
    for title, at, n, place in info["arts"]:
        print(f"  art {title:6s} {at:#x} {n:5d} B ({place})")
    a.section.write_bytes(sec)
    print(f"  section {SEC_LO:#x}..{SEC_LO + len(sec):#x} ({len(sec)} of {SEC_SIZE} B) -> {a.section}")
    a.output.write_text(json.dumps(alts, indent=1), encoding="utf-8")
    report = dict(model=a.model.name, model_sha256=hashlib.sha256(a.model.read_bytes()).hexdigest(),
                  **meta, weights=N_WEIGHTS, weight_sum=info["weight_sum"],
                  section_bytes=len(sec), section_sha256=info["section_sha256"],
                  symbols={k: hex(v) for k, v in tpl["sym"].items()}, patches=len(alts),
                  option=a.option, cost=a.cost, steps=tpl["steps"], probe=tpl["probe"], knobs=info["knobs"],
                  irs=[dict(n=i + 1, name=ir["name"], fit_rms_db=ir["rms"], fit_max_db=ir["max"])
                       for i, ir in enumerate(irs)],
                  probe_cab=tpl.get("probe_cab"))
    a.output.with_suffix(".report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(f"{len(alts)} patches -> {a.output}")


if __name__ == "__main__":
    main()
