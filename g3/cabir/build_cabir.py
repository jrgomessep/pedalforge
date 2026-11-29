#!/usr/bin/env python3
"""
build_cabir.py - compiles a CabIR C routine with TI CGT and generates the
patch json for g3_rebuild_image.py (--alteracoes).

The routine is linked at a fixed address inside the free space of the former
Z-Organ audio routine (0xC001DEE0..0xC001ECE0, 3584 B; DIARIO, Phase 1). The
code must be self-contained: only the .text section may come out of the compiler
(no .const, .bss, .far, calls into the RTS). The script rejects any other section
with contents.

IR bank (--banco a.h,b.h,... --banco-saida banco.bin; DIARIO 29/11): generates
cabir_banco_gerado.c (struct cabir_banco + cabir_banco_ir, cabir_banco.h) in the
.cabir_banco section, linked at BANCO_LO = 0xC0108000 (up to 10,952 B, the maximum
for the new AIS section with the 0xF3000 margin), and writes its contents to banco.bin
for g3_rebuild_image.py --secao-nova C0108000=banco.bin. Up to 5 IRs of 1024 taps.

Usage: python cabir/build_cabir.py cabir/cabir_f3.c --simbolo cabir_p24 --saida cabir/f3.json
     [--nome CabIR] [--cgt C:/.../ti-cgt-c6000_8.5.0.LTS]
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

SECOES = Path(os.environ.get("G3_SECOES",
                           Path(__file__).resolve().parent.parent / "work" / "secoes_2.10"))
CODE_LO, CODE_HI = 0xC001DEE0, 0xC001ECE0                   # free space (former Z-Organ p24)
P24_PTR = 0xC008ED30 + 0x18                                  # descriptor of ID 2, p24 field
NOME_ADDR = 0xC008ED30
NOME_ANTIGO = b"Z-Organ\0\0\0"
# free space from sacrificed effects (DIARIO 28/11): (start, safe end, descriptor, old name, new name)
#  - Bomber: 0xC002D380..0xC002D3B8 is a table read by the neighboring function (0xC002D3CC..), left out
#  - M-Filter: from 0xC0020760 on there are functions called through the pointer table 0xC0098E18
BANCO_LO, BANCO_TAM = 0xC0108000, 10952                       # new AIS section (DIARIO 29/11)
REGIOES = {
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
    sys.exit(f"simbolo {wanted} nao encontrado")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fonte", type=Path)
    ap.add_argument("--simbolo", default="cabir_p24")
    ap.add_argument("--saida", type=Path, required=True)
    ap.add_argument("--nome", default="CabIR")
    ap.add_argument("--ir", action="append", default=[], help="REGIAO=header int16 (make_ir_header.py); REGIAO: bomber, mfilter")
    ap.add_argument("--vazio", default="cabir_vazio", help="simbolo da rotina vazia para o p24 das regioes usadas")
    ap.add_argument("--extra", action="append", default=[], type=Path, help="fontes extras (.c/.asm) ligados junto")
    ap.add_argument("--ui-cab", action="store_true",
                    help="desvia 0xC004F610/0xC004F684 para cabir_cond/cabir_desenha e troca CMPEQ 9 por MVK 1 em 0xC004F624")
    ap.add_argument("--tabela-texto", action="append", default=[],
                    help="ADDR=sim1,sim2,...: reaponta uma tabela de ponteiros de texto (formatador de knob) "
                         "para simbolos do nosso codigo; confere que a tabela antiga aponta para textos")
    ap.add_argument("--banco", default="", help="headers de IR (make_ir_header.py) separados por virgula")
    ap.add_argument("--banco-saida", type=Path, help="arquivo .bin com o conteudo da secao .cabir_banco")
    ap.add_argument("--cgt", type=Path, default=Path(os.environ.get(
        "C6000_CGT", str(Path.home() / "Downloads" / "ti-cgt-c6000_8.5.0.LTS"))))
    a = ap.parse_args()

    cl6x = a.cgt / "bin" / "cl6x.exe"
    tmp = Path(tempfile.mkdtemp(prefix="cabir_", dir=os.environ.get("CABIR_TMP")))
    cmd = tmp / "link.cmd"
    import re
    fontes = [a.fonte] + list(a.extra)
    banco = [Path(h) for h in a.banco.split(",") if h]
    if bool(banco) != bool(a.banco_saida):
        sys.exit("--banco e --banco-saida andam juntos")
    if banco:
        if len(banco) > 5:
            sys.exit("no maximo 5 IRs no banco")
        escs, somas, linhas = [], [], []
        for h in banco:
            txt = h.read_text(encoding="ascii")
            vals = [int(v) for v in re.findall(r"-?\d+", txt.split("{", 1)[1].split("}", 1)[0])]
            esc = re.search(r"#define\s+\w+_ESCALA\s+([-+0-9.eE]+)f", txt)
            if len(vals) != 1024 or not esc or not all(-32768 <= v < 32768 for v in vals):
                sys.exit(f"{h}: precisa de 1024 amostras int16 e do #define ..._ESCALA")
            escs.append(esc.group(1) + "f")
            somas.append(sum(vals))
            linhas.append("    { " + ", ".join(map(str, vals)) + " }")
            print(f"  banco IR {len(escs) - 1}: {h.name} (soma {sum(vals)})")
        pad = 5 - len(banco)
        gerado = tmp / "cabir_banco_gerado.c"
        gerado.write_text(
            "/* gerado pelo build_cabir.py --banco: " + ", ".join(h.name for h in banco) + " */\n"
            '#include "cabir_banco.h"\n'
            '#pragma DATA_SECTION(cabir_banco, ".cabir_banco")\n#pragma DATA_ALIGN(cabir_banco, 8)\n'
            f"const cabir_banco_t cabir_banco = {{ CABIR_BANCO_MAGICO, {len(banco)}u,\n"
            f"    {{ {', '.join(escs + ['0.0f'] * pad)} }},\n"
            f"    {{ {', '.join(map(str, somas + [0] * pad))} }} }};\n"
            '#pragma DATA_SECTION(cabir_banco_ir, ".cabir_banco")\n#pragma DATA_ALIGN(cabir_banco_ir, 8)\n'
            f"const short cabir_banco_ir[{len(banco)}][CABIR_N] = {{\n" + ",\n".join(linhas) + "\n};\n",
            encoding="ascii")
        fontes.append(gerado)
    cmd.write_text(f"""MEMORY {{ CABIR: o = 0x{CODE_LO:08X} l = 0x{CODE_HI - CODE_LO:X}
         BANCO: o = 0x{BANCO_LO:08X} l = 0x{BANCO_TAM:X} }}
SECTIONS {{ .text: load = 0x{CODE_LO:08X}
           .cabir_ir > CABIR, align(32)
           .cabir_banco > BANCO, align(8) }}
""")
    obj, out = tmp / "cabir.obj", tmp / "cabir.out"
    subprocess.run([str(cl6x), "-mv6740", "--abi=eabi", "-O2", "--opt_for_speed=5",
                    "--mem_model:data=far", "--mem_model:const=far",
                    f"--include_path={a.cgt / 'include'}", f"--include_path={HERE}", f"--obj_directory={tmp}",
                    "-c"] + [str(f) for f in fontes], check=True)
    objs = [str(tmp / (f.stem + ".obj")) for f in fontes]
    subprocess.run([str(cl6x), "-z"] + objs + [str(cmd), f"--output_file={out}",
                    f"--map_file={tmp / 'cabir.map'}", f"--entry_point={a.simbolo}",
                    "--no_demangle", "--unused_section_elimination=off", f"--search_path={a.cgt / 'lib'}"], check=True)
    data = out.read_bytes()
    secs = elf_sections(data)
    alloc = [s for s in secs if s["flags"] & 2 and s["size"]]   # SHF_ALLOC
    extra = [s["name"] for s in alloc if s["name"] not in (".text", ".cabir_ir", ".cabir_banco")]
    extra += [s["name"] for s in alloc if s["type"] == 8]      # SHT_NOBITS: nobody zeroes it
    if extra:
        sys.exit(f"secoes nao permitidas: {extra} (so .text, .cabir_ir e .cabir_banco; codigo autossuficiente)")
    bsec = [s for s in alloc if s["name"] == ".cabir_banco"]
    if bool(bsec) != bool(banco):
        sys.exit(".cabir_banco presente sem --banco (ou o contrario)")
    if bsec:
        b0 = bsec[0]
        if b0["addr"] != BANCO_LO or b0["size"] > BANCO_TAM:
            sys.exit(f".cabir_banco em {b0['addr']:#x} com {b0['size']} B (esperado {BANCO_LO:#x}, ate {BANCO_TAM})")
        bb = data[b0["off"]:b0["off"] + b0["size"]]
        bb += bytes(-len(bb) % 4)
        if struct.unpack_from("<I", bb, 0)[0] != 0xCAB1BA5E and symbol(data, secs, "cabir_banco") == BANCO_LO:
            sys.exit("magico do banco nao esta no inicio")
        a.banco_saida.write_bytes(bb)
        print(f"  .cabir_banco {BANCO_LO:#x} {len(bb)} B -> {a.banco_saida} "
              f"(cabir_banco={symbol(data, secs, 'cabir_banco'):#x}, cabir_banco_ir={symbol(data, secs, 'cabir_banco_ir'):#x})")
    alloc = [s for s in alloc if s["name"] != ".cabir_banco"]
    text = next(s for s in alloc if s["name"] == ".text")
    if text["addr"] != CODE_LO:
        sys.exit(f".text nao comeca em {CODE_LO:#x}")
    fim = max(s["addr"] + s["size"] for s in alloc)
    if fim > CODE_HI:
        sys.exit(f"nao cabe: termina em {fim:#x} (limite {CODE_HI:#x})")
    code = bytearray((fim - CODE_LO + 31) // 32 * 32)          # gaps = 0 = NOP
    for sec in alloc:
        o = sec["addr"] - CODE_LO
        code[o:o + sec["size"]] = data[sec["off"]:sec["off"] + sec["size"]]
        print(f"  {sec['name']:10s} {sec['addr']:#x} {sec['size']} B")
    code = bytes(code)
    entry = symbol(data, secs, a.simbolo)

    mem = Mem(SECOES)
    alts = [dict(addr=hex(CODE_LO), antes=mem.raw(CODE_LO, len(code)).hex(), depois=code.hex(),
                 desc=f"{a.fonte.name}: codigo+dados ({len(code)} B) em {CODE_LO:#x}, entrada {a.simbolo}={entry:#x}")]
    old_p24 = mem.raw(P24_PTR, 4)
    if struct.unpack("<I", old_p24)[0] != 0xC001DEE0:
        sys.exit("p24 do ID 2 nao e o esperado (0xC001DEE0)")
    if entry != 0xC001DEE0:
        alts.append(dict(addr=hex(P24_PTR), antes=old_p24.hex(), depois=struct.pack("<I", entry).hex(),
                         desc=f"descritor ID 2 +0x18 (p24) -> {entry:#x}"))
    nome = a.nome.encode("ascii")
    if len(nome) > 9:
        sys.exit("nome com mais de 9 caracteres")
    if mem.raw(NOME_ADDR, 10) != NOME_ANTIGO:
        sys.exit("nome antigo do ID 2 nao confere")
    alts.append(dict(addr=hex(NOME_ADDR), antes=NOME_ANTIGO.hex(), depois=nome.ljust(10, b"\0").hex(),
                     desc=f"nome do ID 2 -> {a.nome}"))

    import re
    for spec in a.ir:                                # extra IRs in free space from sacrificed effects
        reg_nome, hdr = spec.split("=", 1)
        if reg_nome not in REGIOES:
            sys.exit(f"regiao desconhecida {reg_nome}; use {list(REGIOES)}")
        lo, hi, desc_addr, nome_antigo, nome_novo = REGIOES[reg_nome]
        txt = Path(hdr).read_text(encoding="ascii")
        vals = [int(v) for v in re.findall(r"-?\d+", txt.split("{", 1)[1].split("}", 1)[0])]
        dados = struct.pack(f"<{len(vals)}h", *vals)
        if lo + len(dados) > hi:
            sys.exit(f"IR nao cabe em {reg_nome} ({len(dados)} B, livre {hi - lo})")
        alts.append(dict(addr=hex(lo), antes=mem.raw(lo, len(dados)).hex(), depois=dados.hex(),
                         desc=f"{Path(hdr).name}: {len(vals)} amostras int16 em {reg_nome} ({lo:#x})"))
        vazio = symbol(data, secs, a.vazio)
        old = mem.raw(desc_addr + 0x18, 4)
        if struct.unpack("<I", old)[0] != lo:
            sys.exit(f"p24 de {reg_nome} nao e o esperado")
        alts.append(dict(addr=hex(desc_addr + 0x18), antes=old.hex(), depois=struct.pack("<I", vazio).hex(),
                         desc=f"descritor {reg_nome} +0x18 (p24) -> {a.vazio}={vazio:#x} (nunca executa o IR)"))
        if mem.raw(desc_addr, 10) != nome_antigo:
            sys.exit(f"nome de {reg_nome} nao confere")
        alts.append(dict(addr=hex(desc_addr), antes=nome_antigo.hex(), depois=nome_novo.ljust(10, b"\0").hex(),
                         desc=f"nome {nome_antigo.rstrip(bytes(1)).decode()} -> {nome_novo.decode()}"))
    if a.ui_cab:                                     # IR knob drawn as a CAB selector (DIARIO 28/11)
        def callp(addr, alvo, velho):
            pce1 = addr & ~31                            # CALLP: target = PCE1 + cst21*4 (bits 27..7)
            cst = ((alvo - pce1) >> 2) & 0x1FFFFF
            return (velho & ~(0x1FFFFF << 7)) | (cst << 7)
        for addr, sym, alvo_velho in ((0xC004F610, "cabir_cond", 0xC00419CC), (0xC004F684, "cabir_desenha", 0xC000EB58)):
            velho = struct.unpack("<I", mem.raw(addr, 4))[0]
            cst = (velho >> 7) & 0x1FFFFF
            cst = cst - (1 << 21) if cst & (1 << 20) else cst
            if (addr & ~31) + 4 * cst & 0xFFFFFFFF != alvo_velho or (velho & 0x7C) != 0x10:
                sys.exit(f"instrucao em {addr:#x} nao e o CALLP esperado ({velho:#010x})")
            novo = callp(addr, symbol(data, secs, sym), velho)
            alts.append(dict(addr=hex(addr), antes=struct.pack("<I", velho).hex(), depois=struct.pack("<I", novo).hex(),
                             desc=f"UI: CALLP {alvo_velho:#x} -> {sym}"))
        velho = mem.raw(0xC004F624, 4)
        if velho != bytes.fromhex("5a2a0100"):
            sys.exit("0xC004F624 nao e o CMPEQ.L2 9,B0,B0 esperado")
        alts.append(dict(addr="0xc004f624", antes=velho.hex(), depois=bytes.fromhex("5aa30400").hex(),
                         desc="UI: CMPEQ.L2 9,B0,B0 -> MVK.L2 1,B0 (a condicao ja vem de cabir_cond)"))

    for spec in a.tabela_texto:                      # text tables of knob formatters
        addr_s, syms = spec.split("=", 1)
        addr = int(addr_s, 16)
        syms = syms.split(",")
        old = mem.raw(addr, 4 * len(syms))
        for k, p in enumerate(struct.unpack(f"<{len(syms)}I", old)):
            if mem.section_of(p) is None or not mem.raw(p, 1).isascii():
                sys.exit(f"tabela {addr:#x}[{k}] nao aponta para texto ({p:#x})")
        novos = [symbol(data, secs, sy) for sy in syms]
        for sy, p in zip(syms, novos):
            if not CODE_LO <= p < CODE_HI:
                sys.exit(f"simbolo {sy} fora do nosso espaco ({p:#x})")
        alts.append(dict(addr=hex(addr), antes=old.hex(), depois=struct.pack(f"<{len(novos)}I", *novos).hex(),
                         desc=f"tabela de texto {addr:#x} -> {', '.join(f'{s}={p:#x}' for s, p in zip(syms, novos))}"))
    a.saida.write_text(json.dumps(alts, indent=1), encoding="utf-8")
    print(f"total {len(code)} B de {CODE_HI - CODE_LO} em {CODE_LO:#x}, entrada {entry:#x}; {len(alts)} alteracoes -> {a.saida}")
    print("temporarios em", tmp)


if __name__ == "__main__":
    main()
