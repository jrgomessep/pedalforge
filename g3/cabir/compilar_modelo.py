#!/usr/bin/env python3
"""
compilar_modelo.py - compila o CabIR uma vez e grava o modelo usado pelo loader
(cabir/cabir_modelo.json). So quem mexe no codigo C precisa rodar isto (precisa do
TI C6000 CGT); quem usa o loader nao precisa de compilador.

Layout do modelo (o que muda de uma montagem para outra fica no FIM):
  .text            area da rotina de audio do Bomber (0xC002CB40..0xC002D380)
  secao nova em 0xC0108000, nesta ordem:
    .cabir_ui      interface (desenho dos nomes)
    .cabir_ir      filtros HPF/LPF
    .cabir_banco   cabecalho do banco (CABIR_NIR_MAX entradas) + nomes [NIR_MAX][3][12]
    .cabir_amostras amostras int16 de todos os IRs, em sequencia   <- tamanho variavel
    arte do display (colocada pelo loader logo depois das amostras; o C nao a usa)
Como as amostras sao a ultima secao ligada, nenhum endereco usado pelo codigo depende
dos IRs escolhidos: o loader so preenche cabecalho, nomes e amostras.

Autoteste (sempre roda): compila tambem um banco sintetico (3 IRs aleatorios de
1024, 512 e 256 pontos) e confere que
  1. .text, .cabir_ui, .cabir_ir e os simbolos sao identicos aos do modelo;
  2. a secao montada em Python (montar_secao) e identica byte a byte a compilada.

Uso: python cabir/compilar_modelo.py [--saida cabir/cabir_modelo.json] [--nir-max 10]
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

FONTES = [HERE / "cabir_f14.c", HERE / "ui_stubs.asm"]
SEC_LO, SEC_TAM = 0xC0108000, 10952
COD = (0xC002CB40, 0xC002D380)
MAGICO = 0xCAB1BA53                                           # banco do loader (formato 3)
SIMBOLOS = ("cabir_p24", "cabir_cond", "cabir_desenha", "cabir_banco", "cabir_banco_nome",
            "cabir_banco_amostras")


def banco_c(nir_max, irs):
    """C do banco. irs: lista de (amostras int16, escala float32, (L1, L2, L3))."""
    pad = nir_max - len(irs)
    tams = [len(q) for q, _, _ in irs]
    inis = [sum(tams[:k]) for k in range(len(irs))]
    esc = [repr(float(np.float32(e))) + "f" for _, e, _ in irs] + ["0.0f"] * pad
    somas = [int(np.sum(q, dtype=np.int64)) for q, _, _ in irs] + [0] * pad
    amostras = [int(v) for q, _, _ in irs for v in q] or [0] * 8
    nomes = ["{ " + ", ".join(f'"{t}"' for t in lin) + " }" for _, _, lin in irs] or ['{ "" }']
    return (
        '#include "cabir_banco2.h"\n'
        '#pragma DATA_SECTION(cabir_banco, ".cabir_banco")\n#pragma DATA_ALIGN(cabir_banco, 8)\n'
        f"const cabir_banco_t cabir_banco = {{ CABIR_BANCO_MAGICO, {len(irs)}u,\n"
        f"    {{ {', '.join(esc)} }},\n"
        f"    {{ {', '.join(map(str, somas))} }},\n"
        f"    {{ {', '.join(f'{x}u' for x in inis + [0] * pad)} }},\n"
        f"    {{ {', '.join(f'{x}u' for x in tams + [0] * pad)} }} }};\n"
        '#pragma DATA_SECTION(cabir_banco_nome, ".cabir_banco")\n'
        "const char cabir_banco_nome[CABIR_NIR_MAX][3][12] = {\n    " + ",\n    ".join(nomes) + "\n};\n"
        '#pragma DATA_SECTION(cabir_banco_amostras, ".cabir_amostras")\n'
        '#pragma DATA_ALIGN(cabir_banco_amostras, 8)\n'
        f"const short cabir_banco_amostras[{len(amostras)}] = {{\n"
        + ",\n".join(", ".join(map(str, amostras[i:i + 16])) for i in range(0, len(amostras), 16)) + "\n};\n")


def compilar(cgt, nir_max, irs, tmp):
    tmp.mkdir(parents=True, exist_ok=True)
    gerado = tmp / "cabir_banco_modelo.c"
    gerado.write_text(banco_c(nir_max, irs), encoding="ascii")
    cmd = tmp / "link.cmd"
    cmd.write_text(f"""MEMORY {{ SECAO: o = 0x{SEC_LO:08X} l = 0x{SEC_TAM:X}
         COD: o = 0x{COD[0]:08X} l = 0x{COD[1] - COD[0]:X} }}
SECTIONS {{ .text > COD, align(32)
           GROUP > SECAO
           {{ .cabir_ui: align(32)
             .cabir_ir: align(32)
             .cabir_banco: align(8)
             .cabir_amostras: align(8)
           }} }}
""")
    cl6x = cgt / "bin" / "cl6x.exe"
    fontes = FONTES + [gerado]
    subprocess.run([str(cl6x), "-mv6740", "--abi=eabi", "-O2", "--opt_for_speed=5",
                    "--mem_model:data=far", "--mem_model:const=far",
                    f"-DCABIR_NIR_MAX={nir_max}", f"-DCABIR_BANCO_MAGICO=0x{MAGICO:08X}u",
                    f"--include_path={cgt / 'include'}", f"--include_path={HERE}", f"--obj_directory={tmp}",
                    "-c"] + [str(f) for f in fontes], check=True, capture_output=True)
    out = tmp / "cabir.out"
    subprocess.run([str(cl6x), "-z"] + [str(tmp / (f.stem + ".obj")) for f in fontes] +
                   [str(cmd), f"--output_file={out}", f"--map_file={tmp / 'cabir.map'}",
                    "--entry_point=cabir_p24", "--no_demangle", "--unused_section_elimination=off",
                    f"--search_path={cgt / 'lib'}"], check=True, capture_output=True)
    data = out.read_bytes()
    secs = elf_sections(data)
    alloc = {s["name"]: s for s in secs if s["flags"] & 2 and s["size"]}
    if set(alloc) != {".text", ".cabir_ui", ".cabir_ir", ".cabir_banco", ".cabir_amostras"} \
            or any(s["type"] == 8 for s in alloc.values()):
        raise SystemExit(f"secoes inesperadas: {sorted(alloc)}")
    t = alloc[".text"]
    if t["addr"] != COD[0] or t["addr"] + t["size"] > COD[1]:
        raise SystemExit(f".text nao cabe em {COD[0]:#x}..{COD[1]:#x}")
    ordem = [".cabir_ui", ".cabir_ir", ".cabir_banco", ".cabir_amostras"]
    if [alloc[n]["addr"] for n in ordem] != sorted(alloc[n]["addr"] for n in ordem) or alloc[ordem[0]]["addr"] != SEC_LO:
        raise SystemExit("ordem das secoes na regiao nao e a esperada")
    fim = alloc[".cabir_amostras"]["addr"] + alloc[".cabir_amostras"]["size"]
    sec = bytearray(fim - SEC_LO)
    for n in ordem:
        s = alloc[n]
        sec[s["addr"] - SEC_LO:s["addr"] - SEC_LO + s["size"]] = data[s["off"]:s["off"] + s["size"]]
    sym = {n: symbol(data, secs, n) for n in SIMBOLOS}
    codigo = data[t["off"]:t["off"] + t["size"]]
    codigo += bytes(-len(codigo) % 4)
    return dict(codigo=codigo, secao=bytes(sec), sym=sym,
                secoes={n: (alloc[n]["addr"], alloc[n]["size"]) for n in alloc})


def modelo_de(c, nir_max):
    amo = c["sym"]["cabir_banco_amostras"]
    return dict(
        descricao="CabIR pre-compilado para o loader da G3 (gerado por cabir/compilar_modelo.py)",
        testado_no_pedal=False,
        nir_max=nir_max, magico=hex(MAGICO), secao_lo=hex(SEC_LO), secao_tam=SEC_TAM,
        codigo_addr=hex(COD[0]), codigo_limite=hex(COD[1]), codigo_hex=c["codigo"].hex(),
        prefixo_hex=c["secao"][:amo - SEC_LO].hex(),
        simbolos={k: hex(v) for k, v in c["sym"].items()},
        secoes={k: [hex(a), n] for k, (a, n) in c["secoes"].items()},
        fontes_sha256={f.name: hashlib.sha256(f.read_bytes()).hexdigest()
                       for f in FONTES + [HERE / "cabir_banco2.h", HERE / "filtros.h"]})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida", type=Path, default=HERE / "cabir_modelo.json")
    ap.add_argument("--nir-max", type=int, default=10)
    ap.add_argument("--cgt", type=Path, default=Path(os.environ.get(
        "C6000_CGT", str(Path.home() / "Downloads" / "ti-cgt-c6000_8.5.0.LTS"))))
    a = ap.parse_args()
    sys.path.insert(0, str(HERE.parent))
    from g3_loader_nucleo import Modelo                     # noqa: E402

    tmp = Path(tempfile.mkdtemp(prefix="cabir_modelo_", dir=os.environ.get("CABIR_TMP")))
    base = compilar(a.cgt, a.nir_max, [], tmp / "modelo")
    modelo = modelo_de(base, a.nir_max)

    rng = np.random.default_rng(7)                          # autoteste com banco sintetico
    teste = [(rng.integers(-32768, 32767, n).astype(np.int16), e, lin) for n, e, lin in
             ((1024, 1.5e-5, ("IR", "TESTE", "A")), (512, 3.25e-4, ("X", "", "B 2x12")),
              (256, 7.0e-3, ("123456789", "Z", "")))]
    real = compilar(a.cgt, a.nir_max, teste, tmp / "teste")
    for k in ("codigo", "sym"):
        if real[k] != base[k]:
            raise SystemExit(f"autoteste: {k} muda com o banco; o layout nao esta fixo")
    for n in (".cabir_ui", ".cabir_ir", ".cabir_banco"):
        if real["secoes"][n] != base["secoes"][n]:
            raise SystemExit(f"autoteste: secao {n} muda com o banco")
    m = Modelo(modelo)
    montada = m.montar_secao([(q, float(np.float32(e)), lin) for q, e, lin in teste], arte=b"")
    if montada != real["secao"]:
        dif = next(i for i in range(min(len(montada), len(real["secao"]))) if montada[i] != real["secao"][i])
        raise SystemExit(f"autoteste: secao montada em Python difere da compilada em +{dif:#x}")
    if a.saida.exists():                                    # a marca de teste no pedal so vale para o mesmo binario
        velho = json.loads(a.saida.read_text(encoding="utf-8"))
        if velho.get("testado_no_pedal") and all(velho.get(k) == modelo[k] for k in
                                                 ("codigo_hex", "prefixo_hex", "simbolos", "nir_max")):
            modelo["testado_no_pedal"] = True
        elif velho.get("testado_no_pedal"):
            print("ATENCAO: o codigo mudou; o modelo novo volta a ser 'nao testado no pedal'")
    a.saida.write_text(json.dumps(modelo, indent=1) + "\n", encoding="utf-8")
    print(f".text {len(base['codigo'])} B em {COD[0]:#x} (folga {COD[1] - COD[0] - len(base['codigo'])} B)")
    for n, (ad, sz) in sorted(base["secoes"].items(), key=lambda x: x[1][0]):
        print(f"  {n:16s} {ad:#x} {sz} B")
    print(f"prefixo da secao: {len(modelo['prefixo_hex']) // 2} B; amostras em {modelo['simbolos']['cabir_banco_amostras']}")
    print(f"autoteste ok (3 IRs sinteticos: compilado == montado em Python) -> {a.saida}")


if __name__ == "__main__":
    main()
