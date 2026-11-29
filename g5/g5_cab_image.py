#!/usr/bin/env python3
"""
g5_cab_image.py - builds a Zoom G5 (1.20) firmware image with replaced cabinet (CAB)
blocks. Data only: no code changes and the image keeps the original size, so it
does not depend on the G5 flash layout. Does NOT write anything to the pedal.

The G5 has the same 23 CABs as the G3 (the 55-float blocks are byte-identical,
only at other addresses), so a block fitted by g3/g3_cab_fit.py (or the loader)
works here unchanged.

Input: the original updater and one or more cab.json files (field "bloco_hex",
as written by g3_cab_fit.py / g3_loader_nucleo.ajusta_cab).
Output (in a folder OUTSIDE the project):
    bin_resource_mod.bin        the modified BIN resource (AIS stream)
    <updater>_MODIFICADO.exe    the updater with the replaced resource (same size)
    relatorio.json              hashes, changed ranges and checks

Checks:
  - SHA-256 of the updater and of the BIN resource match the known 1.20;
  - the old bytes of each block are the expected original CAB;
  - all biquads of the new block are stable;
  - only the requested blocks (and label pointers) change; the AIS stream still closes.

Usage:
    python g5_cab_image.py <updater.exe> <output_dir> --cab 15=cab.json [--rotulo 15=L1/L2/L3]
--rotulo only accepts texts that already exist in the firmware (whole NUL-terminated strings).
"""
import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "g3"))
import g3_atualizar as up                      # noqa: E402  (PE helpers only)
from g3_map_effects import Mem                 # noqa: E402

EXE_SHA = "bd43552be26a226d3fa4c3a906de5ef102b013538645d258688dd4862e48f791"
BIN_SHA = "c5b1b2c77b12bfbe9a8e2ec2ad698d964bcebf26f19fd804fff7fb0318503162"
N_CABS = 23
CAB_PTRS_SRC = 0xC011B740                      # .cinit source (section 9): 23 pointers to the blocks
CAB_NAMES_SRC = 0xC0121948                     # .cinit source (section 9): 3 text pointers per CAB
SEC_CONST = 7                                  # section with the CAB blocks and the texts


def sha(b):
    return hashlib.sha256(b).hexdigest()


def bin_resource(exe):
    pe, opt, secs = up._pe(exe)
    rsrc_rva, _ = struct.unpack_from("<II", exe, opt + 96 + 16)
    de = up._entrada_bin(exe, secs, rsrc_rva)
    rva, size = struct.unpack_from("<II", exe, de)
    off = up._rva_off(secs, rva)
    return pe, off, size


def stable(blk):
    worst = 0.0
    for s in range(13, 48, 5):
        _, _, _, a1, a2 = blk[s:s + 5]
        worst = max(worst, max(abs(np.roots([1, -a1, -a2])), default=0))
    return worst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("updater", type=Path)
    ap.add_argument("saida", type=Path)
    ap.add_argument("--cab", action="append", default=[], help="N=cab.json")
    ap.add_argument("--rotulo", action="append", default=[], help="N=L1/L2/L3")
    a = ap.parse_args()
    if not a.cab and not a.rotulo:
        ap.error("nada a fazer: use --cab e/ou --rotulo")
    proj = HERE.parent.resolve()
    out = a.saida.resolve()
    if out == proj or proj in out.parents:
        sys.exit("escolha uma pasta de saida fora do projeto (o material da Zoom nao vai para o git)")

    exe = bytearray(a.updater.read_bytes())
    if sha(exe) != EXE_SHA:
        sys.exit("este arquivo nao e o 'Zoom G5 System v1.20 Updater.exe' original (SHA-256 diferente)")
    pe, off, size = bin_resource(exe)
    blob = bytes(exe[off:off + size])
    if sha(blob) != BIN_SHA:
        sys.exit("o recurso BIN do updater nao e o 1.20 esperado")
    mem = Mem.from_ais(blob)
    mod = bytearray(blob)

    def file_off(addr):
        i, _, o = mem.find(addr)
        return mem.file_off[i] + o

    def patch(addr, old, new, desc):
        fo = file_off(addr)
        if bytes(mod[fo:fo + len(old)]) != old:
            sys.exit(f"{desc}: bytes antigos nao conferem em {addr:#x}")
        mod[fo:fo + len(new)] = new
        patches.append(dict(desc=desc, addr=hex(addr), bin_off=hex(fo), exe_off=hex(off + fo), tamanho=len(new),
                            antes=old.hex(), depois=new.hex()))

    patches = []
    ptrs = [mem.u32(CAB_PTRS_SRC + 4 * k) for k in range(N_CABS)]
    if any(mem.section_of(p) != SEC_CONST for p in ptrs):
        sys.exit("tabela de CABs fora do lugar esperado")
    for spec in a.cab:
        n, js = spec.split("=", 1)
        n = int(n)
        if not 0 <= n < 22:
            sys.exit("CAB tem de ser 0..21 (o 22 e o neutro/OFF)")
        d = json.loads(Path(js).read_text(encoding="utf-8"))
        new = bytes.fromhex(d["bloco_hex"])
        if len(new) != 220:
            sys.exit(f"{js}: bloco com {len(new)} B (esperado 220)")
        r = stable(struct.unpack("<55f", new))
        if r >= 0.9999:
            sys.exit(f"{js}: bloco instavel (raio {r:.5f})")
        patch(ptrs[n], mem.raw(ptrs[n], 220), new, f"CAB {n} <- {Path(js).name} (raio {r:.5f})")

    textos = {}                                   # whole strings in the const section: text -> address
    _, base, d7 = next(s for s in mem.secs if s[0] == SEC_CONST)
    ini = 0
    for k, b in enumerate(d7):
        if b == 0:
            t = d7[ini:k]
            if t and all(32 <= c < 127 for c in t):
                textos.setdefault(t.decode(), base + ini)
            ini = k + 1
    for spec in a.rotulo:
        n, lin = spec.split("=", 1)
        n, lin = int(n), lin.split("/")
        if len(lin) != 3:
            sys.exit("--rotulo precisa de 3 linhas: N=L1/L2/L3")
        falta = [t for t in lin if t not in textos]
        if falta:
            sys.exit(f"rotulo do CAB {n}: textos que nao existem no firmware: {falta}")
        ent = CAB_NAMES_SRC + 12 * n
        patch(ent, mem.raw(ent, 12), struct.pack("<3I", *(textos[t] for t in lin)), f"CAB {n}: rotulo {'/'.join(lin)}")

    mod = bytes(mod)
    m2 = Mem.from_ais(mod)                        # AIS still closes and the sections line up
    if [(i, a_) for i, a_, _ in m2.secs] != [(i, a_) for i, a_, _ in mem.secs]:
        sys.exit("secoes mudaram depois das alteracoes")
    dif = [i for i in range(len(blob)) if blob[i] != mod[i]]
    faixas = [(int(p["bin_off"], 16), int(p["bin_off"], 16) + p["tamanho"]) for p in patches]
    if any(not any(lo <= i < hi for lo, hi in faixas) for i in dif):
        sys.exit("bytes alterados fora das alteracoes pedidas")

    exe[off:off + size] = mod
    struct.pack_into("<I", exe, pe + 88, up._checksum(bytes(exe), pe))
    out.mkdir(parents=True, exist_ok=True)
    (out / "bin_resource_mod.bin").write_bytes(mod)
    nome = a.updater.stem + "_MODIFICADO.exe"
    (out / nome).write_bytes(exe)
    rel = dict(aviso="IMAGEM MODIFICADA DA G5. Nao gravar sem backup verificado da flash.",
               updater_original=EXE_SHA, bin_original=sha(blob), bin_modificado=sha(mod),
               exe_modificado=sha(exe), bytes_alterados=len(dif), patches=patches)
    (out / "relatorio.json").write_text(json.dumps(rel, indent=1, ensure_ascii=False), encoding="utf-8")
    for p in patches:
        print(f"{p['desc']}: {p['addr']} (BIN {p['bin_off']}, EXE {p['exe_off']})")
    print(f"{len(dif)} bytes alterados; BIN {sha(mod)[:16]}..., mesmo tamanho ({len(mod)} B)")
    print(f"-> {out / nome}")


if __name__ == "__main__":
    main()
