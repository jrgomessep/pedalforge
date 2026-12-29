#!/usr/bin/env python3
"""Compiles a NAM A2 Lite capture into a G6 effect (.ZD2, and its .ZIC picture). Nothing here talks to the pedal.

    python g6/build_nam.py CAPTURE.nam [--name JCM800] [-o FILE.ZD2] [--listing FILE.txt]
    python g6/build_nam.py CAPTURE.nam --slot 7 [--name "5150 Red"] [-o FOLDER]     a file for NAM LOADER: PNAM07.ZD2
    python g6/build_nam.py CAPTURE.nam --reader [-o PFREAD.ZD2]                     NAM LOADER itself (any capture will do)
    python g6/build_nam.py CAPTURE.nam --lite [-o PFLITE.ZD2]                       NAM LITE: one block of the chain, fewer knobs
    ... --reader or --lite, with --load small                                       leaves room for more effects (see LOADS)

The first form makes one effect per capture, called NAM and the capture's name, up to 6 letters or digits (the pedal shows 10 in
all). NAM LOADER plays the captures stored as separate files, picked by number with its Model knob: see nam_file.py.

The kernel generator comes from ZoomMultistompZDL (MIT, see THIRD_PARTY.md), through g3/nam/build_nam.py.
"""
import argparse
import hashlib
import importlib.util
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / "g3"), str(ROOT / "g3" / "cabir")]
import build_effect as be                                     # noqa: E402
import nam_file                                               # noqa: E402
import zd2                                                    # noqa: E402
import zic                                                    # noqa: E402

REPO = Path(os.environ.get("ZOOM_MULTISTOMP_ZDL") or ROOT.parent / "Ferramentas" / "ZoomMultistompZDL")
# load: the pedal refuses a patch that reaches 310, and shows load / 310 as the effect's DSP use. It changes nothing in the
# sound, only what still fits next to the effect. Both were played for 30 minutes on a real G6 in a chain near the limit:
#   full  (shown as 48%): analog output and USB audio clean
#   small (shown as 36%): analog output clean, but USB audio drops out in heavy chains. 109 (35%) clicked on the output.
LOADS = {"full": 150.0, "small": 113.0}
NAM = be.Effect("pfnam", "PfNam", "PF NAM", 0x07001003, LOADS["full"], "PedalForge: NAM A2 Lite capture.", 0, (
    ("Input", "Level into the capture. 50 leaves it unchanged."),
    ("Mix", "Balance between the dry sound and the capture."),
    ("Level", "Output level of the capture. 100 leaves it unchanged."),
    ("CPU?", "Meter: the volume halves while the DSP use in percent is at or above this value.")), "")
# in the list of amps: the id's top byte is the category
READER = NAM._replace(symbol="PfRead", label="NAM LOADER", id=0x04001004, tag="LD",
                      text="PedalForge: plays the NAM A2 Lite captures stored on the pedal.",
                      knobs=(("Model", "The capture to play. NONE, or a number without a capture, leaves the sound dry."),
                             ("Bass", "Low end of the capture. 50 leaves it unchanged."),
                             ("Middle", "Middle of the capture. 50 leaves it unchanged."),
                             ("Treble", "High end of the capture. 50 leaves it unchanged."), *NAM.knobs[:3]))
LITE = READER._replace(symbol="PfLite", label="NAM LITE", id=0x04001005, tag="LT",
                       knobs=tuple(k for k in READER.knobs if k[0] in ("Model", "Bass", "Treble", "Level")))
LOADERS = (READER.symbol, LITE.symbol)
FS, TONE_DB, BASS, MIDDLE, TREBLE, WIDTH_Q = 44100, 12, 250, 700, 2000, 0.7       # Hz: the middle of each band
GROUPS = {0x04: "AMP", 0x07: "SFX"}
RANGES = {"Model": (99, 1), "Bass": (100, 50), "Middle": (100, 50), "Treble": (100, 50), "Input": (100, 50), "Mix": (100, 100), "Level": (150, 100), "CPU?": (100, 0)}      # max, default
# The kernel without its weights. NAM LOADER runs captures it was not built with: all must want this same one.
KERNEL = "2e9dc625250f6aa1b2c8051ccd7a5e0c3c5976ccf8e6897502295fe843a467ef"
FLAGS = ("-mv6740", "--abi=eabi", "--c99", "-O2", "--opt_for_speed=5", "--mem_model:data=far", "--mem_model:const=far",
         "--fp_mode=strict", "--fp_reassoc=off", "--array_alignment=8", "--symdebug:none")     # the kernel's, from the G3
STACK = 1024                       # stock effects go up to 3 KB
CONTROL = {"ILC", "RILC", "TSCL"}  # loop counters (as in the stock code) and the time stamp counter
IRP_USE = ["save", "DINT", "park", "unpark", "restore", "RINT"]


def g3_builder():
    """g3/nam/build_nam.py, which has this file's name."""
    spec = importlib.util.spec_from_file_location("g3_build_nam", ROOT / "g3" / "nam" / "build_nam.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def short_name(text):
    """The capture's part of the name: what fits after "NAM "."""
    name = re.sub(r"[^A-Z0-9]", "", str(text).upper())[:6]
    if not name:
        raise ValueError(f"no letters or digits in {text!r}: give a name")
    return name


def kernel(work, capture):
    """The kernel in work. Returns the weights and the capture's metadata."""
    weights, meta = g3_builder().generate_kernel(REPO, Path(capture), work)
    text = (work / "nam_kernel_pedal.h").read_text(encoding="utf-8")
    if (found := hashlib.sha256(text.encode()).hexdigest()) != KERNEL:
        raise ValueError(f"the generator made another kernel ({found}): NAM LOADER and its files must be made again together")
    return weights, meta


def capture_file(capture, name=None):
    """A capture as a file for NAM LOADER. Needs no compiler."""
    with tempfile.TemporaryDirectory() as tmp:
        weights, meta = kernel(Path(tmp), capture)
    return nam_file.pack(name or meta["name"] or Path(capture).stem, weights)


def tone_rows():
    """What effects/nam_g6.c needs for each value of the tone knobs. The poles move with the gain, so that a cut and a boost
    of the same size are mirror images."""
    def warp(hz):
        return math.tan(math.pi * hz / FS)
    rows = []
    for v in range(101):
        gain = 10 ** (TONE_DB * (v - 50) / 50 / 20)
        root, mid = math.sqrt(gain), warp(MIDDLE)
        damp = 1 / (WIDTH_Q * root)
        low, high = warp(BASS) / root, warp(TREBLE) * root
        rows.append((gain - 1, low / (1 + low), (gain - 1) * damp, 1 / (1 + mid * (mid + damp)), gain - 1, high / (1 + high)))
    return rows


def write_sources(work, capture, fx=NAM):
    """Kernel, weights and pictures in work. Returns the weights' bits (none for NAM LOADER) and the capture's metadata."""
    weights, meta = kernel(work, capture)
    (work / "pfpass_art.h").write_text(be.art(fx), encoding="ascii")
    if fx.symbol in LOADERS:
        table = ",\n".join("{ " + ", ".join(f"{x:.9e}f" for x in r) + " }" for r in tone_rows())
        (work / "nam_eq_g6.h").write_text(f"#define NAM_EQ_MID {math.tan(math.pi * MIDDLE / FS):.9e}f\n"
                                          f"static const float nam_eq[101][6] = {{\n{table}\n}};\n", encoding="ascii")
        (work / "nam_weights_g6.h").write_text(f"#define LABEL \"{fx.label}\"\n#define NAM_NWEIGHTS {len(weights)}u\n", encoding="ascii")
        return [], meta
    bits = [int(v) for v in weights.view("<u4")]
    total = sum(v ^ i for i, v in enumerate(bits)) & 0xFFFFFFFF
    (work / "nam_weights_g6.h").write_text(
        f"#define LABEL \"{fx.label}\"\n#define NAM_NWEIGHTS {len(bits)}u\nextern const u32 nam_g6_weights[NAM_NWEIGHTS];\nextern const u32 nam_g6_sum;\n",
        encoding="ascii")
    (work / "nam_weights_g6.c").write_text(
        "typedef unsigned int u32;\n#include \"nam_weights_g6.h\"\n"
        f"const u32 nam_g6_sum = {total:#x}u;\nconst u32 nam_g6_weights[NAM_NWEIGHTS] = {{\n"
        + ",\n".join(", ".join(f"{v:#x}u" for v in bits[k:k + 8]) for k in range(0, len(bits), 8)) + "\n};\n",
        encoding="ascii")
    return bits, meta


def compile_nam(cgt, work, fx=NAM):
    """(ELF bytes, disassembly)"""
    def run(tool, *args):
        r = subprocess.run([str(cgt / "bin" / tool), *map(str, args)], cwd=work, capture_output=True, text=True)
        if r.returncode or "warning" in (r.stdout + r.stderr).lower():
            sys.exit(f"{tool} failed:\n{r.stdout}{r.stderr}")
        return r.stdout
    out = work / "pfnam.out"
    reader = fx.symbol in LOADERS
    sources = [HERE / "effects" / "nam_g6.c"] + [work / "nam_weights_g6.c"] * (not reader)
    run("cl6x", *FLAGS, *["--define=READER"] * reader, *["--define=LITE"] * (fx.symbol == LITE.symbol), f"--include_path={cgt / 'include'}", f"--include_path={work}", f"--include_path={HERE / 'effects'}",
        "-c", *sources)
    run("lnk6x", "--dynamic=lib", f"--entry_point=Dll_{fx.symbol}", f"--soname=ZDL_{GROUPS[fx.id >> 24]}_{fx.symbol}", "--stack_size=0", "--heap_size=0",
        "--forced_static_binding=on", f"--export=Dll_{fx.symbol}", "--retain=Fx_*", f"--retain=Dll_{fx.symbol}", f"--output_file={out}",
        HERE / "effects" / "link.cmd", *[work / f"{Path(c).stem}.obj" for c in sources])
    listing = run("dis6x", out)
    elf = out.read_bytes()
    for name in [Path(c).name.encode() for c in sources]:       # the compiler's random names: the same file every time
        elf = re.sub(rb"\{[0-9A-F]{8}(-[0-9A-F]{4}){3}-[0-9A-F]{12}\}", b"{" + name.ljust(36, b"_") + b"}", elf, count=1)
    return elf, listing.replace(str(out), out.name)


def stack_use(listing):
    """Bytes of stack, adding every frame as if all functions were nested."""
    code = listing.split("DATA Section")[0]
    use = sum(int(n) for n in re.findall(r"ADDK\.S2\s+-(\d+),B15", code))
    use += sum(4 * int(n) for n in re.findall(r"\*B15--\[(\d+)\]", code))
    return use + sum(4 * int(n, 0) for n in re.findall(r"SUBAW\.D2\s+B15,(\w+),B15", code))


def check_interrupts(code):
    """Short of registers, the compiler parks the stack pointer in IRP, as in one stock effect. That is only right
    with interrupts off, and with IRP itself saved and put back."""
    steps = [next(name for name, found in zip(("DINT", "RINT", "park", "unpark", "restore", "save"), m.groups()) if found)
             for m in re.finditer(r"\b(DINT)\b|\b(RINT)\b|MVC\.S2\s+(B15,IRP)|MVC\.S2\s+(IRP,B15)|MVC\.S2X?\s+(\w+,IRP)|"
                                  r"MVC\.S2\s+(IRP,\w+)", code)]
    while steps:
        step = 2 if steps[:2] == ["DINT", "RINT"] else 6 if steps[:6] == IRP_USE else 0
        if not step:
            raise zd2.Zd2Error(f"interrupts or IRP handled in an unknown way: {steps}")
        del steps[:step]


def check_nam(data, listing, bits, fx=NAM):
    z, e = zd2.check(data)
    code = listing.split("DATA Section")[0]
    control = set(re.findall(r"MVC\.S2X?\s+[AB]\d+,(\w+)", code)) | set(re.findall(r"MVC\.S2\s+([A-Z]{3,}),", code))
    if control - CONTROL - {"IRP"} or re.search(r"\b(IDLE|SWE|SWENR)\b", code):
        raise zd2.Zd2Error(f"control registers touched: {control}")
    check_interrupts(code)
    if (use := stack_use(listing)) > STACK:
        raise zd2.Zd2Error(f"{use} bytes of stack")
    raw = b"".join(v.to_bytes(4, "little") for v in bits)
    fixed = {int(v, 16) >> 16 for v in re.findall(r"MVKH\.\w+\s+0x([0-9a-f]+),", code) if int(v, 16) >> 24 == 0xC1}
    if fixed - {0xC180} != ({0xC120} if fx.symbol in LOADERS else set()):        # 0xC1800000 is -16.0f
        raise zd2.Zd2Error(f"fixed addresses: {fixed}")
    if bits and e.segments[1][1].count(raw) != 1:
        raise zd2.Zd2Error("the weights are not in the file")
    first = min(v for _, t, v in e.relocs if t == 9 and v >= zd2.CONST_AT and e.read(v, 6) == b"OnOff\0")
    onoff, effect, *knobs = zd2.table(e, first, 2 + len(fx.knobs))
    if (onoff[:3] != ("OnOff", 1, 0) or effect[:2] != (fx.label, 0xFFFFFFFF)
            or [k[:3] for k in knobs] != [(k, *RANGES[k]) for k, _ in fx.knobs]):
        raise zd2.Zd2Error(f"bad table: {onoff}, {effect}, {knobs}")
    texts = [bool(e.word(first + zd2.ENTRY * k + 0x24)) for k in range(2 + len(fx.knobs))]
    if texts != [False] * 2 + [k == "Model" for k, _ in fx.knobs]:
        raise zd2.Zd2Error(f"only Model writes its own text: {texts}")
    flags = [e.word(first + zd2.ENTRY * k + 0x30) for k in range(2 + len(fx.knobs))]
    marks = [0] * (len(flags) - 1) + [6]
    if len(fx.knobs) > 4:                         # two blocks: one more row carries the end mark
        flags.append(e.word(first + zd2.ENTRY * len(flags) + 0x30))
        marks[-1:] = [2, 5]
    if [f & 7 for f in flags] != marks or z.header[0x58] != blocks(fx):
        raise zd2.Zd2Error(f"wrong end marks: {flags}")
    return z, e


def blocks(fx):
    return 2 if len(fx.knobs) > 4 else 1


def build(cgt, capture, name=None, fx=READER, load="full"):
    """(.ZD2, disassembly, metadata, .ZIC). Without a name: fx, NAM LOADER or NAM LITE. load: a key of LOADS."""
    if name is not None:
        fx = NAM._replace(label=f"NAM {short_name(name)}")
    tile = zic.loader_tile() if blocks(fx) == 2 else zic.nam_tile(fx.label[4:])
    with tempfile.TemporaryDirectory() as tmp:
        bits, meta = write_sources(Path(tmp), capture, fx)
        elf, listing = compile_nam(cgt, Path(tmp), fx)
    data = zd2.new(elf=elf, effect_id=fx.id, name=fx.label, group=GROUPS[fx.id >> 24], icon=zd2.bitmap(fx.picture), text=fx.text,
                   load=LOADS[load], params=be.params_text(fx.knobs), colour=bytes.fromhex("ffe500"), blocks=blocks(fx)).to_bytes()
    check_nam(data, listing, bits, fx)
    return data, listing, meta, tile


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("capture", type=Path)
    kind = ap.add_mutually_exclusive_group()
    kind.add_argument("--slot", type=int, help="make a file for NAM LOADER, with this number (1 to 99)")
    kind.add_argument("--reader", action="store_true", help="make NAM LOADER")
    kind.add_argument("--lite", action="store_true", help="make NAM LITE")
    ap.add_argument("--load", choices=LOADS, help="with --reader or --lite, the DSP use to declare: full (48%%, the default) or small (36%%)")
    ap.add_argument("--name", help="up to 6 letters or digits (default: from the file name); with --slot, up to 16 characters")
    ap.add_argument("--cgt", type=Path)
    ap.add_argument("-o", "--output", type=Path, help="file to make; with --slot, the folder")
    ap.add_argument("--listing", type=Path, help="also save the disassembly")
    a = ap.parse_args()
    if a.load and not (a.reader or a.lite):
        ap.error("--load goes with --reader or --lite")
    if a.slot is not None:
        out = (a.output or Path()) / nam_file.file_name(a.slot)
        data = capture_file(a.capture, a.name)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        print(f"{out}: {len(data)} bytes, capture {nam_file.parse(data)[0]!r}, checks OK")
        return
    loader = a.reader or a.lite
    a.output = a.output or Path("PFREAD.ZD2" if a.reader else "PFLITE.ZD2" if a.lite else "PFNAM.ZD2")
    data, listing, meta, tile = build(be.find_cgt(a.cgt), a.capture, None if loader else a.name or a.capture.stem,
                                      LITE if a.lite else READER, a.load or "full")
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_bytes(data)
    a.output.with_suffix(".ZIC").write_bytes(tile)
    if a.listing:
        a.listing.write_text(listing, encoding="utf-8")
    print(f"{a.output}: {len(data)} bytes, id {zd2.Zd2.parse(data).id:08x}, stack {stack_use(listing)}, capture {meta['name']}, shown as {zd2.Zd2.parse(data).name!r}, checks OK")


if __name__ == "__main__":
    main()
