#!/usr/bin/env python3
"""Compiles a G6 test effect into a .ZD2 file and checks it: PFPASS (sound untouched) or PFHALF (half the volume).

Only makes a file: nothing here talks to the pedal.

    python g6/build_effect.py [pfpass|pfhalf] [--cgt C:/ti/ti-cgt-c6000_8.5.0.LTS] [-o FILE.ZD2]
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import zd2                                                    # noqa: E402

PARAMS = ('{  \r\n\t"Parameters":[  \r\n\t\t{  \r\n\t\t   "name":"-",\r\n\t\t   "explanation":"-",\r\n\t\t   '
          '"blackback":false,\r\n\t\t   "pedal":false\r\n\t\t}\r\n\t]\r\n}\r\n').encode()
FONT = {"P": ("###", "#.#", "###", "#..", "#.."), "F": ("###", "#..", "##.", "#..", "#.."),
        "A": (".#.", "#.#", "###", "#.#", "#.#"), "S": ("###", "#..", "###", "..#", "###"),
        "H": ("#.#", "#.#", "###", "#.#", "#.#"), "L": ("#..", "#..", "#..", "#..", "###")}


def frame(w, h, *texts):
    """Rounded box with small text; texts: (x, y, string)."""
    g = [["."] * w for _ in range(h)]
    for x in range(1, w - 1):
        g[0][x] = g[h - 1][x] = "#"
    for y in range(1, h - 1):
        g[y][0] = g[y][w - 1] = "#"
    for x0, y0, text in texts:
        for n, letter in enumerate(text):
            for y, line in enumerate(FONT[letter]):
                for x, c in enumerate(line):
                    if c == "#":
                        g[y0 + y][x0 + 4 * n + x] = "#"
    return ["".join(r) for r in g]


class Effect(NamedTuple):
    source: str                    # effects/<source>.c, and the default file name
    symbol: str                    # Dll_<symbol>, Fx_<symbol>
    label: str
    id: int                        # group 7 = SFX; low half in the range stomphacks leaves for private tests
    load: float
    text: str
    multiplies: int                # how many the audio loop must have

    @property
    def word(self):
        return self.source[2:].upper()

    @property
    def picture(self):
        return frame(24, 30, (9, 6, "PF"), (5, 18, self.word))


# load: 8.2 is what the stock OUT_VP declares for the same loop
PASS = Effect("pfpass", "PfPass", "PF Pass", 0x07001000, 8.2, "PedalForge test: the sound goes through untouched.", 0)
HALF = Effect("pfhalf", "PfHalf", "PF Half", 0x07001001, 9.0, "PedalForge test: half the volume (-6 dB).", 2)
EFFECTS = {e.source: e for e in (PASS, HALF)}


def art(fx):
    pictures = (("pic_total", fx.picture), ("pic_category", frame(20, 10, (7, 2, "PF"))),
                ("pic_browser", frame(24, 22, (9, 4, "PF"), (5, 12, fx.word))))
    return "".join(f"static const unsigned char {n}[] = {{{','.join(map(str, zd2.pages(p)))}}};\n"
                   for n, p in pictures)


def find_cgt(arg):
    downloads = Path.home() / "Downloads"
    name = "ti-cgt-c6000_8.5.0.LTS"
    for p in (arg, os.environ.get("C6000_CGT"), downloads / name, downloads / "bkp" / name, Path("C:/ti") / name):
        if p and any((Path(p) / "bin" / x).exists() for x in ("cl6x.exe", "cl6x")):
            return Path(p)
    sys.exit("TI C6000 CGT not found: use --cgt or the C6000_CGT variable")


def compile_effect(fx, cgt, work):
    """(ELF bytes, disassembly)"""
    (work / "pfpass_art.h").write_text(art(fx), encoding="ascii")
    out = work / f"{fx.source}.out"

    def run(tool, *args):
        r = subprocess.run([str(cgt / "bin" / tool), *map(str, args)], cwd=work, capture_output=True, text=True)
        if r.returncode or "warning" in (r.stdout + r.stderr).lower():
            sys.exit(f"{tool} failed:\n{r.stdout}{r.stderr}")
        return r.stdout
    run("cl6x", "-mv6740", "--abi=eabi", "-O2", "--disable_software_pipeline", "--mem_model:data=far",
        "--array_alignment=8", "--symdebug:none", f"--include_path={cgt / 'include'}", f"--include_path={work}", "-c",
        HERE / "effects" / f"{fx.source}.c")
    run("lnk6x", "--dynamic=lib", f"--entry_point=Dll_{fx.symbol}", f"--soname=ZDL_SFX_{fx.symbol}", "--stack_size=0",
        "--heap_size=0", "--forced_static_binding=on", f"--export=Dll_{fx.symbol}", "--retain=Fx_*", f"--retain=Dll_{fx.symbol}",
        f"--output_file={out}", HERE / "effects" / "link.cmd", work / f"{fx.source}.obj")
    listing = run("dis6x", out)
    # the compiler leaves a random name in the symbol table: a fixed one makes every build the same file
    elf = re.sub(rb"\{[0-9A-F]{8}(-[0-9A-F]{4}){3}-[0-9A-F]{12}\}", b"{" + f"{fx.source}.c".encode().ljust(36, b"_") + b"}",
                 out.read_bytes())
    return elf, listing.replace(str(out), out.name)


def check_pass(data, listing, fx=PASS):
    """The rules of these effects, on top of the ones of every G6 effect."""
    z, e = zd2.check(data)
    rows = re.search(rf"Dll_{fx.symbol}:\n(.*?)(?=^\w{{8}} {{8,}}\S+:$|^DATA)", listing, re.S | re.M)[1]
    stores = sorted(set(re.findall(r"ST\w+\.D\dT\d\s+\S+?,\*\+?(A4\[\d\])", rows)))
    if stores != ["A4[0]", "A4[1]", "A4[3]"]:
        raise zd2.Zd2Error(f"the entry stub writes {stores}")
    code = listing.split("DATA Section")[0]
    if re.search(r"CALL|\bB15\b|DINT|MVC", code):
        raise zd2.Zd2Error("this effect must not call, use the stack or touch control registers")
    if len(re.findall(r"\bMPYSP\b", code)) != fx.multiplies or re.search(r"\b(ADDSP|SUBSP|MPYDP)\b", code):
        raise zd2.Zd2Error("unexpected arithmetic on the sound")
    images = min(v for a, t, v in e.relocs if t == 9 and v >= zd2.CONST_AT and e.word(v) == zd2.ICON_W)
    first = next(v for a, t, v in e.relocs if t == 9 and v != images and v >= zd2.CONST_AT)
    onoff, effect = zd2.table(e, first, 2)
    if onoff[:3] != ("OnOff", 1, 0) or effect[:2] != (fx.label, 0xFFFFFFFF):
        raise zd2.Zd2Error(f"bad table: {onoff}, {effect}")
    return z, e


def build(cgt, fx=PASS):
    with tempfile.TemporaryDirectory() as tmp:
        elf, listing = compile_effect(fx, cgt, Path(tmp))
    data = zd2.new(elf=elf, effect_id=fx.id, name=fx.label, group="SFX", icon=zd2.bitmap(fx.picture),
                   text=fx.text, load=fx.load, params=PARAMS,
                   colour=bytes.fromhex("ffe500")).to_bytes()
    check_pass(data, listing, fx)
    return data, listing


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("effect", nargs="?", choices=EFFECTS, default="pfpass")
    ap.add_argument("--cgt", type=Path)
    ap.add_argument("-o", "--output", type=Path)
    ap.add_argument("--listing", type=Path, help="also save the disassembly")
    a = ap.parse_args()
    data, listing = build(find_cgt(a.cgt), EFFECTS[a.effect])
    a.output = a.output or Path(f"{a.effect.upper()}.ZD2")
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_bytes(data)
    if a.listing:
        a.listing.write_text(listing, encoding="utf-8")
    print(f"{a.output}: {len(data)} bytes, id {EFFECTS[a.effect].id:08x}, checks OK")


if __name__ == "__main__":
    main()
