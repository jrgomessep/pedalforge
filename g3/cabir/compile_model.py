#!/usr/bin/env python3
"""
compile_model.py - compiles CabIR once and writes the model used by the loader
(cabir/cabir_model.json). Only people changing the C code need to run this (it needs
TI C6000 CGT); loader users don't need a compiler.

Model layout (whatever changes from one build to the next goes at the END):
  .text            Bomber's audio routine area (0xC002CB40..0xC002D380)
  new section at 0xC0108000, in this order:
    .cabir_ui      UI (name drawing)
    .cabir_ir      HPF/LPF filters
    .cabir_bank   bank header (CABIR_NIR_MAX entries) + names [NIR_MAX][3][12]
    .cabir_samples int16 samples of all IRs, back to back   <- variable size
    display art (placed by the loader right after the samples; the C code doesn't use it)
Since the samples are the last linked section, no address used by the code depends
on the chosen IRs: the loader only fills in header, names and samples.

Self-test (always runs): also compiles a synthetic bank (3 random IRs of
1024, 512 and 256 taps) and checks that
  1. .text, .cabir_ui, .cabir_ir and the symbols are identical to the model's;
  2. the section assembled in Python (build_section) is byte-identical to the compiled one.

Usage: python cabir/compile_model.py [--output cabir/cabir_model.json] [--nir-max 10]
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

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build_cabir import elf_sections, symbol                 # noqa: E402

SOURCES = [HERE / "cabir_f14.c", HERE / "ui_stubs.asm"]
SEC_LO, SEC_SIZE = 0xC0108000, 10952
CODE = (0xC002CB40, 0xC002D380)
MAGIC = 0xCAB1BA53                                           # loader bank (format 3)
SYMBOLS = ("cabir_p24", "cabir_cond", "cabir_draw", "cabir_bank", "cabir_bank_name",
            "cabir_bank_samples")
OPTIONAL = ("cabir_empty",)                                  # only in builds that define CABIR_HOST_ADDR (G5)


def bank_c(nir_max, irs):
    """Bank C source. irs: list of (int16 samples, float32 scale, (L1, L2, L3))."""
    pad = nir_max - len(irs)
    sizes = [len(q) for q, _, _ in irs]
    starts = [sum(sizes[:k]) for k in range(len(irs))]
    scl = [repr(float(np.float32(e))) + "f" for _, e, _ in irs] + ["0.0f"] * pad
    sums = [int(np.sum(q, dtype=np.int64)) for q, _, _ in irs] + [0] * pad
    samples = [int(v) for q, _, _ in irs for v in q] or [0] * 8
    names = ["{ " + ", ".join(f'"{t}"' for t in lin) + " }" for _, _, lin in irs] or ['{ "" }']
    return (
        '#include "cabir_bank2.h"\n'
        '#pragma DATA_SECTION(cabir_bank, ".cabir_bank")\n#pragma DATA_ALIGN(cabir_bank, 8)\n'
        f"const cabir_bank_t cabir_bank = {{ CABIR_BANK_MAGIC, {len(irs)}u,\n"
        f"    {{ {', '.join(scl)} }},\n"
        f"    {{ {', '.join(map(str, sums))} }},\n"
        f"    {{ {', '.join(f'{x}u' for x in starts + [0] * pad)} }},\n"
        f"    {{ {', '.join(f'{x}u' for x in sizes + [0] * pad)} }} }};\n"
        '#pragma DATA_SECTION(cabir_bank_name, ".cabir_bank")\n'
        "const char cabir_bank_name[CABIR_NIR_MAX][3][12] = {\n    " + ",\n    ".join(names) + "\n};\n"
        '#pragma DATA_SECTION(cabir_bank_samples, ".cabir_samples")\n'
        '#pragma DATA_ALIGN(cabir_bank_samples, 8)\n'
        f"const short cabir_bank_samples[{len(samples)}] = {{\n"
        + ",\n".join(", ".join(map(str, samples[i:i + 16])) for i in range(0, len(samples), 16)) + "\n};\n")


def compile_cabir(cgt, nir_max, irs, tmp):
    tmp.mkdir(parents=True, exist_ok=True)
    generated = tmp / "cabir_bank_model.c"
    generated.write_text(bank_c(nir_max, irs), encoding="ascii")
    cmd = tmp / "link.cmd"
    cmd.write_text(f"""MEMORY {{ NEWSEC: o = 0x{SEC_LO:08X} l = 0x{SEC_SIZE:X}
         BOMBER: o = 0x{CODE[0]:08X} l = 0x{CODE[1] - CODE[0]:X} }}
SECTIONS {{ .text > BOMBER, align(32)
           GROUP > NEWSEC
           {{ .cabir_ui: align(32)
             .cabir_ir: align(32)
             .cabir_bank: align(8)
             .cabir_samples: align(8)
           }} }}
""")
    cl6x = cgt / "bin" / "cl6x.exe"
    sources = SOURCES + [generated]
    subprocess.run([str(cl6x), "-mv6740", "--abi=eabi", "-O2", "--opt_for_speed=5",
                    "--mem_model:data=far", "--mem_model:const=far",
                    f"-DCABIR_NIR_MAX={nir_max}", f"-DCABIR_BANK_MAGIC=0x{MAGIC:08X}u",
                    f"--include_path={cgt / 'include'}", f"--include_path={HERE}", f"--obj_directory={tmp}",
                    "-c"] + [str(f) for f in sources], check=True, capture_output=True)
    out = tmp / "cabir.out"
    subprocess.run([str(cl6x), "-z"] + [str(tmp / (f.stem + ".obj")) for f in sources] +
                   [str(cmd), f"--output_file={out}", f"--map_file={tmp / 'cabir.map'}",
                    "--entry_point=cabir_p24", "--no_demangle", "--unused_section_elimination=off",
                    f"--search_path={cgt / 'lib'}"], check=True, capture_output=True)
    data = out.read_bytes()
    secs = elf_sections(data)
    alloc = {s["name"]: s for s in secs if s["flags"] & 2 and s["size"]}
    if set(alloc) != {".text", ".cabir_ui", ".cabir_ir", ".cabir_bank", ".cabir_samples"} \
            or any(s["type"] == 8 for s in alloc.values()):
        raise SystemExit(f"unexpected sections: {sorted(alloc)}")
    t = alloc[".text"]
    if t["addr"] != CODE[0] or t["addr"] + t["size"] > CODE[1]:
        raise SystemExit(f".text does not fit in {CODE[0]:#x}..{CODE[1]:#x}")
    order = [".cabir_ui", ".cabir_ir", ".cabir_bank", ".cabir_samples"]
    if [alloc[n]["addr"] for n in order] != sorted(alloc[n]["addr"] for n in order) or alloc[order[0]]["addr"] != SEC_LO:
        raise SystemExit("unexpected order of the sections in the region")
    end = alloc[".cabir_samples"]["addr"] + alloc[".cabir_samples"]["size"]
    sec = bytearray(end - SEC_LO)
    for n in order:
        s = alloc[n]
        sec[s["addr"] - SEC_LO:s["addr"] - SEC_LO + s["size"]] = data[s["off"]:s["off"] + s["size"]]
    sym = {n: symbol(data, secs, n) for n in SYMBOLS}
    for n in OPTIONAL:
        try:
            sym[n] = symbol(data, secs, n)
        except SystemExit:
            pass
    code = data[t["off"]:t["off"] + t["size"]]
    code += bytes(-len(code) % 4)
    return dict(code=code, section=bytes(sec), sym=sym,
                sections={n: (alloc[n]["addr"], alloc[n]["size"]) for n in alloc})


def model_from(c, nir_max):
    smp = c["sym"]["cabir_bank_samples"]
    return dict(
        description="CabIR precompiled for the G3 loader (generated by cabir/compile_model.py)",
        tested_on_pedal=False,
        nir_max=nir_max, magic=hex(MAGIC), section_lo=hex(SEC_LO), section_size=SEC_SIZE,
        code_addr=hex(CODE[0]), code_limit=hex(CODE[1]), code_hex=c["code"].hex(),
        prefix_hex=c["section"][:smp - SEC_LO].hex(),
        symbols={k: hex(v) for k, v in c["sym"].items()},
        sections={k: [hex(a), n] for k, (a, n) in c["sections"].items()},
        sources_sha256={f.name: hashlib.sha256(f.read_bytes()).hexdigest()
                       for f in SOURCES + [HERE / "cabir_bank2.h", HERE / "filters.h"]})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, default=HERE / "cabir_model.json")
    ap.add_argument("--nir-max", type=int, default=10)
    ap.add_argument("--cgt", type=Path, default=Path(os.environ.get(
        "C6000_CGT", str(Path.home() / "Downloads" / "ti-cgt-c6000_8.5.0.LTS"))))
    a = ap.parse_args()
    sys.path.insert(0, str(HERE.parent.parent / "loader"))
    from core import Model                               # noqa: E402

    tmp = Path(tempfile.mkdtemp(prefix="cabir_model_", dir=os.environ.get("CABIR_TMP")))
    base = compile_cabir(a.cgt, a.nir_max, [], tmp / "model")
    model = model_from(base, a.nir_max)

    rng = np.random.default_rng(7)                          # self-test with a synthetic bank
    test = [(rng.integers(-32768, 32767, n).astype(np.int16), e, lin) for n, e, lin in
             ((1024, 1.5e-5, ("IR", "TESTE", "A")), (512, 3.25e-4, ("X", "", "B 2x12")),
              (256, 7.0e-3, ("123456789", "Z", "")))]
    real = compile_cabir(a.cgt, a.nir_max, test, tmp / "test")
    for k in ("code", "sym"):
        if real[k] != base[k]:
            raise SystemExit(f"self-test: {k} changes with the bank; the layout is not fixed")
    for n in (".cabir_ui", ".cabir_ir", ".cabir_bank"):
        if real["sections"][n] != base["sections"][n]:
            raise SystemExit(f"self-test: section {n} changes with the bank")
    m = Model(model)
    assembled = m.build_section([(q, float(np.float32(e)), lin) for q, e, lin in test], art=b"")
    if assembled != real["section"]:
        dif = next(i for i in range(min(len(assembled), len(real["section"]))) if assembled[i] != real["section"][i])
        raise SystemExit(f"self-test: section assembled in Python differs from the compiled one at +{dif:#x}")
    if a.output.exists():                                    # the tested-on-pedal flag only holds for the same binary
        old = json.loads(a.output.read_text(encoding="utf-8"))
        if old.get("tested_on_pedal") and all(old.get(k) == model[k] for k in
                                                 ("code_hex", "prefix_hex", "symbols", "nir_max")):
            model["tested_on_pedal"] = True
        elif old.get("tested_on_pedal"):
            print("WARNING: the code changed; the new model is back to 'not tested on the pedal'")
    a.output.write_text(json.dumps(model, indent=1) + "\n", encoding="utf-8")
    print(f".text {len(base['code'])} B at {CODE[0]:#x} ({CODE[1] - CODE[0] - len(base['code'])} B to spare)")
    for n, (ad, sz) in sorted(base["sections"].items(), key=lambda x: x[1][0]):
        print(f"  {n:16s} {ad:#x} {sz} B")
    print(f"section prefix: {len(model['prefix_hex']) // 2} B; samples at {model['symbols']['cabir_bank_samples']}")
    print(f"self-test ok (3 synthetic IRs: compiled == assembled in Python) -> {a.output}")


if __name__ == "__main__":
    main()
