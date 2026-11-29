#!/usr/bin/env python3
"""
build_cabir_secao.py - CabIR inteiro na secao AIS nova (Fase 11, DIARIO 29/11).

Liga codigo (.text), filtros (.cabir_ir), banco de IRs com nomes e a arte do
display (.cabir_banco) numa unica regiao em 0xC0108000 (ate 10.952 B: a janela
de SDRAM sem referencias, com a margem 0xF3000 na flash) e gera:
  - <secao>.bin  para g3_rebuild_image.py --secao-nova C0108000=<secao>.bin
  - <saida>.json para g3_rebuild_image.py --alteracoes, que troca a ENTRADA do
    efeito alvo (padrao: Bomber, ID 9) pela configuracao do CabIR aprovada no
    Z-Organ (F7-F10):
      * registro OnOff  = copia do OnOff do Z-Organ (mesmo handler);
      * descritor       = copia do descritor do Z-Organ (init 0xC0048D50 e custo
                          23,28), com nome "CabIR" e p24 -> cabir_p24;
      * knobs 1..4      = registros do f10_knobs.json (IR, HPF, LPF, Level-ultimo);
                          os registros 5..7 do Bomber ficam e sao ignorados;
      * estrutura de imagem do alvo: posicao das caixas = a do Z-Organ e ponteiro
        da arte -> cabir_arte (na secao nova);
      * 3 desvios de interface (iguais ao --ui-cab do build_cabir.py).
    O codigo e os dados do Bomber e TODO o Z-Organ ficam como no original.
Cada "antes" e lido das secoes originais do 2.10.

--codigo-bomber: o .text vai para a area da rotina de audio do Bomber
(0xC002CB40..0xC002D380, 2.112 B; codigo morto desde a F11 e ja sobrescrito sem
problema na F8/F9 com o IR Orange), como alteracao no lugar; filtros, banco, nomes
e arte continuam na secao nova. Libera ~2 KB da secao para IRs (DIARIO 29/11).

Uso:
  python cabir/build_cabir_secao.py cabir/cabir_f11.c --extra cabir/ui_stubs.asm
      --banco "cabir/ir_marshall.h=IR/MARSHALL/G12,cabir/ir_orange.h=IR/ORANGE/V30"
      --arte cabir/arte_cabir.rle --knobs cabir/f10_knobs.json
      --saida cabir/f11_cabir.json --secao cabir/f11_secao.bin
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

SECOES = Path(os.environ.get("G3_SECOES",
                           Path(__file__).resolve().parent.parent / "work" / "secoes_2.10"))
SEC_LO, SEC_TAM = 0xC0108000, 10952
BANCO_MAGICO = 0xCAB1BA5E
BANCO2_MAGICO = 0xCAB1BA52                                   # cabir_banco2.h
ZORGAN_ONOFF = 0xC008ED08                                    # OnOff, descritor (+40), knobs (+80..)
ZORGAN_IMG = 0xC0067A48                                      # estrutura de imagem do ID 2 (campo ID)
ALVOS = {   # nome: (ID, OnOff, estrutura de imagem (campo ID), nome antigo, p24 antigo, knobs do alvo)
    "bomber": (9, 0xC008C978, 0xC0067918, b"Bomber\0\0", 0xC002CB40, 7),
}
BOMBER_COD = (0xC002CB40, 0xC002D380)                        # depois disso ha tabela usada pela vizinha
UI = ((0xC004F610, "cabir_cond", 0xC00419CC), (0xC004F684, "cabir_desenha", 0xC000EB58))


def alteracoes_entrada(mem, sym, codigo, kn, nome="CabIR", alvo="bomber"):
    """Alteracoes na imagem original que ligam o CabIR na entrada do efeito alvo.

    mem: firmware 2.10 original (Mem); sym: enderecos de cabir_p24, cabir_cond,
    cabir_desenha e cabir_arte; codigo: .text na area do Bomber (b"" se nao for o caso);
    kn: os 4 registros de knobs (formato do f14_knobs.json). Cada "antes" e lido de mem.
    Usada pelo build_cabir_secao.py e pelo loader (g3_loader_nucleo.py)."""
    ID, ONOFF, IMG, NOME_ANT, P24_ANT, NKNOBS = ALVOS[alvo]
    cod = BOMBER_COD
    alts = []
    def alt(addr, novo, desc):
        alts.append(dict(addr=hex(addr), antes=mem.raw(addr, len(novo)).hex(), depois=bytes(novo).hex(), desc=desc))

    if codigo:
        alt(cod[0], codigo, f"codigo do CabIR ({len(codigo)} B) na area da rotina de audio do Bomber")
    desc_alvo = ONOFF + 40
    if mem.raw(desc_alvo, 8) != NOME_ANT or struct.unpack("<I", mem.raw(desc_alvo + 0x18, 4))[0] != P24_ANT:
        raise ValueError("descritor do alvo nao confere (nome/p24)")
    if mem.raw(ZORGAN_ONOFF + 40, 8) != b"Z-Organ\0":
        raise ValueError("descritor do Z-Organ nao confere")
    last = struct.unpack("<I", mem.raw(ONOFF + 40 * (1 + NKNOBS) + 0x24, 4))[0]
    if not last & 4:
        raise ValueError("o alvo nao tem o numero de knobs esperado")
    alt(ONOFF, mem.raw(ZORGAN_ONOFF, 40), f"{alvo}: registro OnOff = o do Z-Organ")
    d = bytearray(mem.raw(ZORGAN_ONOFF + 40, 40))
    nome_b = nome.encode("ascii")
    if len(nome_b) > 7:
        raise ValueError("nome com mais de 7 caracteres")
    d[0:8] = nome_b.ljust(8, b"\0")
    struct.pack_into("<I", d, 0x18, sym["cabir_p24"])
    alt(desc_alvo, d, f"{alvo}: descritor = o do Z-Organ (init 0xC0048D50, custo 23,28), nome {nome}, "
                      f"p24 -> cabir_p24={sym['cabir_p24']:#x}")
    if [int(k["addr"], 16) for k in kn] != [ZORGAN_ONOFF + 80 + 40 * i for i in range(4)]:
        raise ValueError("--knobs: esperava os 4 registros do Z-Organ (f10_knobs.json)")
    for i, k in enumerate(kn):
        r = bytes.fromhex(k["depois"])
        alt(ONOFF + 80 + 40 * i, r, f"{alvo}: knob {i} = {r[:8].rstrip(bytes(1)).decode()} (registro F10 do Z-Organ)")
    if struct.unpack("<I", bytes.fromhex(kn[3]["depois"])[0x24:0x28])[0] & 4 == 0:
        raise ValueError("o 4o registro precisa ser o ultimo (bit 0x04)")
    zi = mem.raw(ZORGAN_IMG, 56)
    ai = mem.raw(IMG, 56)
    if struct.unpack_from("<I", zi, 0)[0] != 2 or struct.unpack_from("<I", ai, 0)[0] != ID:
        raise ValueError("estruturas de imagem nao conferem")
    if struct.unpack_from("<I", ai, 16)[0] != 3 or struct.unpack_from("<I", zi, 16)[0] != 3:
        raise ValueError("estrutura de imagem com numero de caixas diferente de 3")
    ni = bytearray(zi[4:56])
    struct.pack_into("<I", ni, 4, sym["cabir_arte"])
    alt(IMG + 4, ni, f"{alvo}: estrutura de imagem = a do Z-Organ (caixas), arte -> cabir_arte={sym['cabir_arte']:#x}")
    for addr, s, velho_alvo in UI:
        velho = struct.unpack("<I", mem.raw(addr, 4))[0]
        cst = (velho >> 7) & 0x1FFFFF
        cst = cst - (1 << 21) if cst & (1 << 20) else cst
        if ((addr & ~31) + 4 * cst) & 0xFFFFFFFF != velho_alvo or (velho & 0x7C) != 0x10:
            raise ValueError(f"{addr:#x} nao e o CALLP esperado")
        novo = (velho & ~(0x1FFFFF << 7)) | ((((sym[s] - (addr & ~31)) >> 2) & 0x1FFFFF) << 7)
        alt(addr, struct.pack("<I", novo), f"UI: CALLP {velho_alvo:#x} -> {s}")
    if mem.raw(0xC004F624, 4) != bytes.fromhex("5a2a0100"):
        raise ValueError("0xC004F624 nao e o CMPEQ esperado")
    alt(0xC004F624, bytes.fromhex("5aa30400"), "UI: CMPEQ.L2 9,B0,B0 -> MVK.L2 1,B0")
    return alts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fonte", type=Path)
    ap.add_argument("--extra", action="append", default=[], type=Path)
    ap.add_argument("--banco", required=True, help="header.h=L1/L2/L3,... (ate 5)")
    ap.add_argument("--arte", type=Path, required=True, help="arte RLE da Zoom (128x64)")
    ap.add_argument("--knobs", type=Path, required=True, help="f10_knobs.json (4 registros do Z-Organ)")
    ap.add_argument("--alvo", default="bomber", choices=list(ALVOS))
    ap.add_argument("--nome", default="CabIR")
    ap.add_argument("--formato", type=int, choices=(1, 2), default=1,
                    help="1: cabir_banco.h (so 1024 pontos, F11-F13); 2: cabir_banco2.h (512 ou 1024 pontos)")
    ap.add_argument("--codigo-bomber", action="store_true", help=".text na area de codigo do Bomber")
    ap.add_argument("--saida", type=Path, required=True)
    ap.add_argument("--secao", type=Path, required=True)
    ap.add_argument("--cgt", type=Path, default=Path(os.environ.get(
        "C6000_CGT", str(Path.home() / "Downloads" / "ti-cgt-c6000_8.5.0.LTS"))))
    a = ap.parse_args()
    ID, ONOFF, IMG, NOME_ANT, P24_ANT, NKNOBS = ALVOS[a.alvo]
    mem = Mem(SECOES)

    # ---- banco (IRs + nomes) e arte -> C gerado
    itens = [x.split("=", 1) for x in a.banco.split(",") if x]
    if not 1 <= len(itens) <= 5 or any(len(i) != 2 for i in itens):
        sys.exit("--banco: de 1 a 5 itens header.h=L1/L2/L3")
    escs, somas, irs, nomes, tams = [], [], [], [], []
    for hdr, rot in itens:
        txt = Path(hdr).read_text(encoding="ascii")
        vals = [int(v) for v in re.findall(r"-?\d+", txt.split("{", 1)[1].split("}", 1)[0])]
        esc = re.search(r"#define\s+\w+_ESCALA\s+([-+0-9.eE]+)f", txt)
        validos = (1024,) if a.formato == 1 else (512, 1024)
        if len(vals) not in validos or not esc or not all(-32768 <= v < 32768 for v in vals):
            sys.exit(f"{hdr}: precisa de {validos} amostras int16 e do #define ..._ESCALA")
        tams.append(len(vals))
        lin = rot.split("/")
        if len(lin) != 3 or any(len(t) > 9 or not t.isascii() or '"' in t or "\\" in t for t in lin):
            sys.exit(f"{hdr}: nome precisa de 3 linhas de ate 9 caracteres ASCII")
        escs.append(esc.group(1) + "f")
        somas.append(sum(vals))
        irs.append("    { " + ", ".join(map(str, vals)) + " }")
        nomes.append("    { " + ", ".join(f'"{t}"' for t in lin) + " }")
        print(f"  IR {len(escs) - 1}: {Path(hdr).name} '{' / '.join(lin)}' ({len(vals)} pontos, soma {sum(vals)})")
    pad = 5 - len(itens)
    arte = a.arte.read_bytes()
    raw, usado = zoom_rle.decode(arte)
    if len(raw) != 1024 or usado > len(arte):
        sys.exit("arte RLE invalida")
    arte = arte + bytes(-len(arte) % 4)
    tmp = Path(tempfile.mkdtemp(prefix="cabir11_", dir=os.environ.get("CABIR_TMP")))
    gerado = tmp / "cabir_banco_gerado.c"
    if a.formato == 2:                               # IRs de tamanhos diferentes (cabir_banco2.h)
        inis = [sum(tams[:k]) for k in range(len(tams))]
        banco_c = (
            '#include "cabir_banco2.h"\n'
            '#pragma DATA_SECTION(cabir_banco, ".cabir_banco")\n#pragma DATA_ALIGN(cabir_banco, 8)\n'
            f"const cabir_banco_t cabir_banco = {{ CABIR_BANCO_MAGICO, {len(itens)}u,\n"
            f"    {{ {', '.join(escs + ['0.0f'] * pad)} }},\n"
            f"    {{ {', '.join(map(str, somas + [0] * pad))} }},\n"
            f"    {{ {', '.join(f'{x}u' for x in inis + [0] * pad)} }},\n"
            f"    {{ {', '.join(f'{x}u' for x in tams + [0] * pad)} }} }};\n"
            '#pragma DATA_SECTION(cabir_banco_amostras, ".cabir_banco")\n'
            '#pragma DATA_ALIGN(cabir_banco_amostras, 8)\n'
            f"const short cabir_banco_amostras[{sum(tams)}] = {{\n"
            + ",\n".join(x.strip()[1:-1] for x in irs) + "\n};\n")
    else:
        banco_c = (
            '#include "cabir_banco.h"\n'
            '#pragma DATA_SECTION(cabir_banco, ".cabir_banco")\n#pragma DATA_ALIGN(cabir_banco, 8)\n'
            f"const cabir_banco_t cabir_banco = {{ CABIR_BANCO_MAGICO, {len(itens)}u,\n"
            f"    {{ {', '.join(escs + ['0.0f'] * pad)} }},\n"
            f"    {{ {', '.join(map(str, somas + [0] * pad))} }} }};\n"
            '#pragma DATA_SECTION(cabir_banco_ir, ".cabir_banco")\n#pragma DATA_ALIGN(cabir_banco_ir, 8)\n'
            f"const short cabir_banco_ir[{len(itens)}][CABIR_N] = {{\n" + ",\n".join(irs) + "\n};\n")
    gerado.write_text(
        banco_c +
        '#pragma DATA_SECTION(cabir_banco_nome, ".cabir_banco")\n'
        "const char cabir_banco_nome[CABIR_NIR_MAX][3][12] = {\n" + ",\n".join(nomes) + "\n};\n"
        '#pragma DATA_SECTION(cabir_arte, ".cabir_banco")\n#pragma DATA_ALIGN(cabir_arte, 4)\n'
        f"const unsigned char cabir_arte[{len(arte)}] = {{ " + ", ".join(map(str, arte)) + " };\n",
        encoding="ascii")

    # ---- compilar e ligar tudo na regiao da secao nova
    cl6x = a.cgt / "bin" / "cl6x.exe"
    cmd = tmp / "link.cmd"
    if a.codigo_bomber and a.alvo != "bomber":
        sys.exit("--codigo-bomber so com --alvo bomber")
    cod = BOMBER_COD if a.codigo_bomber else None
    mem_cod = f"\n         COD: o = 0x{cod[0]:08X} l = 0x{cod[1] - cod[0]:X}" if cod else ""
    cmd.write_text(f"""MEMORY {{ SECAO: o = 0x{SEC_LO:08X} l = 0x{SEC_TAM:X}{mem_cod} }}
SECTIONS {{ .text > {"COD" if cod else "SECAO"}, align(32)
           .cabir_ui > SECAO, align(32)
           .cabir_ir > SECAO, align(32)
           .cabir_banco > SECAO, align(8) }}
""")
    fontes = [a.fonte] + list(a.extra) + [gerado]
    subprocess.run([str(cl6x), "-mv6740", "--abi=eabi", "-O2", "--opt_for_speed=5",
                    "--mem_model:data=far", "--mem_model:const=far",
                    f"--include_path={a.cgt / 'include'}", f"--include_path={HERE}", f"--obj_directory={tmp}",
                    "-c"] + [str(f) for f in fontes], check=True)
    out = tmp / "cabir.out"
    subprocess.run([str(cl6x), "-z"] + [str(tmp / (f.stem + ".obj")) for f in fontes] +
                   [str(cmd), f"--output_file={out}", f"--map_file={tmp / 'cabir.map'}",
                    "--entry_point=cabir_p24", "--no_demangle", "--unused_section_elimination=off",
                    f"--search_path={a.cgt / 'lib'}"], check=True)
    data = out.read_bytes()
    secs = elf_sections(data)
    alloc = [s for s in secs if s["flags"] & 2 and s["size"]]
    ruins = [s["name"] for s in alloc if s["name"] not in (".text", ".cabir_ui", ".cabir_ir", ".cabir_banco") or s["type"] == 8]
    if ruins:
        sys.exit(f"secoes nao permitidas: {ruins}")
    codigo = b""
    if cod:
        t = [s for s in alloc if s["name"] == ".text"]
        if len(t) != 1 or t[0]["addr"] != cod[0] or t[0]["addr"] + t[0]["size"] > cod[1]:
            sys.exit(f".text precisa caber em {cod[0]:#x}..{cod[1]:#x}")
        codigo = data[t[0]["off"]:t[0]["off"] + t[0]["size"]]
        codigo += bytes(-len(codigo) % 4)
        print(f"  .text        {cod[0]:#x} {t[0]['size']} B (area do Bomber, folga {cod[1] - cod[0] - len(codigo)} B)")
        alloc = [s for s in alloc if s["name"] != ".text"]
    fim = max(s["addr"] + s["size"] for s in alloc)
    if min(s["addr"] for s in alloc) < SEC_LO or fim > SEC_LO + SEC_TAM:
        sys.exit(f"fora da regiao: termina em {fim:#x}")
    sec = bytearray((fim - SEC_LO + 3) // 4 * 4)               # lacunas = 0 (NOP no codigo)
    for s in alloc:
        o = s["addr"] - SEC_LO
        sec[o:o + s["size"]] = data[s["off"]:s["off"] + s["size"]]
        print(f"  {s['name']:12s} {s['addr']:#x} {s['size']} B")
    tabela = "cabir_banco_amostras" if a.formato == 2 else "cabir_banco_ir"
    sym = {n: symbol(data, secs, n) for n in ("cabir_p24", "cabir_cond", "cabir_desenha", "cabir_banco",
                                               tabela, "cabir_banco_nome", "cabir_arte")}
    def em(addr, n):
        return bytes(sec[addr - SEC_LO:addr - SEC_LO + n])
    if struct.unpack("<II", em(sym["cabir_banco"], 8)) != (BANCO_MAGICO if a.formato == 1 else BANCO2_MAGICO,
                                                           len(itens)):
        sys.exit("banco relido errado")
    if em(sym["cabir_arte"], len(arte)) != arte:
        sys.exit("arte relida errada")
    a.secao.write_bytes(bytes(sec))
    print(f"  secao {SEC_LO:#x}..{SEC_LO + len(sec):#x} ({len(sec)} B de {SEC_TAM}) -> {a.secao}")
    print("  " + ", ".join(f"{k}={v:#x}" for k, v in sym.items()))

    # ---- alteracoes na imagem original
    kn = json.loads(a.knobs.read_text(encoding="utf-8"))
    alts = alteracoes_entrada(mem, sym, codigo, kn, nome=a.nome, alvo=a.alvo)
    a.saida.write_text(json.dumps(alts, indent=1), encoding="utf-8")
    print(f"{len(alts)} alteracoes -> {a.saida}; temporarios em {tmp}")


if __name__ == "__main__":
    main()
