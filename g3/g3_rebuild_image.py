#!/usr/bin/env python3
"""
g3_rebuild_image.py - gera uma imagem de firmware da Zoom G3 (2.10) com
blocos de gabinete (CAB) trocados. NAO grava nada no pedal.

Entrada: o updater original e um ou mais blocos gerados pelo g3_cab_fit.py.
Saida (numa pasta FORA do projeto):
    bin_resource_mod.bin     o recurso BIN (stream AIS) modificado
    <updater>_MODIFICADO.exe o updater com o recurso trocado (mesmo tamanho)
    relatorio.json           hashes, faixas alteradas e checagens

Checagens feitas:
  - SHA-256 do updater e do recurso BIN conferem com o 2.10 conhecido;
  - o stream AIS modificado ainda fecha exatamente no fim;
  - os bytes alterados ficam TODOS dentro dos blocos de CAB pedidos;
  - os bytes antigos de cada bloco sao mesmo o CAB original esperado;
  - todos os biquads do bloco novo sao estaveis.
O stream AIS nao tem comandos de CRC (DIARIO, sessao 1). Se o updater ou o
pedal fazem alguma checagem propria, isso AINDA NAO FOI DESCARTADO.

Rotulo do CAB 15 (opcional, --rotulo-cab15): troca as 3 linhas do display de
"MS / 1959 / 4x12" para "IR / MS / 1959" (DIARIO, sessao 11 e 28/11):
  - texto "1959" em 0xC008C898 (so o CAB 15 o usa) reescrito como "IR";
  - ponteiros do CAB 15 na tabela 0xC00D47D8 (.cinit, secao 11):
      linha 1 -> 0xC008C898 ("IR"), linha 2 -> 0xC008C895 ("MS"),
      linha 3 -> 0xC008ADE3 (o "1959" dentro do nome do amp "MS 1959").
Cada alteracao confere os bytes antigos antes de escrever.

Rotulo de qualquer CAB (opcional, --rotulo N=L1/L2/L3): so troca os 3 ponteiros
do CAB N. Cada texto precisa JA EXISTIR na secao 9 como string terminada em NUL
(vale sufixo: "OR" e o fim de "FOR"); a busca prefere a area dos nomes de CAB.
"IR" so existe se --rotulo-cab15 tambem for usado. Nenhum texto e criado aqui.

Alteracoes genericas (--alteracoes arq.json): lista de {addr, antes, depois, desc};
cada "antes" e conferido byte a byte e nada pode se sobrepor. Usado pelo CabIR (pasta cabir/).

Secao nova (--secao-nova ENDERECO=arquivo.bin): acrescenta uma SectionLoad antes do
JumpClose (a imagem cresce; gravar com g3_atualizar.py, nao com --exe). So aceita a
janela de RAM sem nenhuma referencia no firmware nem no carregador (DIARIO, 29/11):
RAM_LIVRE = 0xC00D8240..0xC0110000. A imagem tem de terminar em ate 0xF3000 na flash
(o setor 0xF3000-0xF3FFF fica livre antes dos presets); --sem-margem libera ate 0xF4000.
Por padrao a ULTIMA secao nova e completada com zeros ate a imagem terminar exatamente em
0xF3000: a F11 (fim 0xF2108) travou o carregador em "Now Writing", e a mesma imagem
completada ate 0xF3000 (F11b) gravou (DIARIO 29/11). --sem-completar desliga.

Uso:
    python g3_rebuild_image.py <updater.exe> <pasta_saida> [--cab 15=cab.json] [--rotulo-cab15]
        [--rotulo 14=IR/OR/4x12]
"""
import argparse
import hashlib
import json
import shutil
import struct
import sys
from pathlib import Path

import pefile

from g3_map_effects import Mem
from g3_cab_response import load_cabs, BIQUADS

EXE_SHA = "b78706aff25de25ee101c372bd669f288e394816191389d35b555c6defda04eb"
BIN_SHA = "1f6da8f8d7fead8f9f32062b283e3e482e1f6afb278106c8764b9ec2b54839e3"
HERE = Path(__file__).resolve().parent
NEUTRAL_CAB = 22

# secao nova (DIARIO, 29/11): janela de SDRAM sem referencias; limites na flash
RAM_LIVRE = (0xC00D8240, 0xC0110000)
FLASH_IMAGEM, FLASH_MARGEM, FLASH_PRESETS = 0x25000, 0xF3000, 0xF4000
AIS_SECTION_LOAD, AIS_JUMP_CLOSE = 0x58535901, 0x58535906

# rotulo do CAB 15: (endereco, bytes antigos, bytes novos)
CAB_NAMES = 0xC00D47D8
STR_1959_CAB = 0xC008C898      # "1959\0", referenciado so pelo CAB 15
STR_MS = 0xC008C895            # "MS\0" (compartilhado pelos CABs 14-16)
STR_1959_AMP = 0xC008ADE3      # "1959\0" no fim de "MS 1959\0"
STR_4X12 = 0xC008C870
ROTULO_CAB15 = [
    (STR_1959_CAB, b"1959\0", b"IR\0\0\0"),
    (CAB_NAMES + 15 * 12, struct.pack("<3I", STR_MS, STR_1959_CAB, STR_4X12),
     struct.pack("<3I", STR_1959_CAB, STR_MS, STR_1959_AMP)),
]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def bin_resource(pe):
    for entry in pe.DIRECTORY_ENTRY_RESOURCE.entries:
        if entry.name and entry.name.decode() == "BIN":
            r = entry.directory.entries[0].directory.entries[0].data.struct
            return pe.get_offset_from_rva(r.OffsetToData), r.Size
    raise SystemExit("recurso BIN nao encontrado")


def stable(blk):
    import numpy as np
    return max(max(abs(np.roots([1, -blk[s + 3], -blk[s + 4]]))) for s in BIQUADS) < 0.9999


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("updater", type=Path)
    ap.add_argument("saida", type=Path)
    ap.add_argument("--cab", action="append", default=[], help="N=bloco.json (N de 0 a 22)")
    ap.add_argument("--rotulo-cab15", action="store_true", help='display do CAB 15: "IR / MS / 1959"')
    ap.add_argument("--rotulo", action="append", default=[], help="N=L1/L2/L3 com textos ja existentes")
    ap.add_argument("--exe", action="store_true", help="gera tambem o updater modificado (padrao: so .bin)")
    ap.add_argument("--alteracoes", action="append", default=[], type=Path,
                    help="json: lista de {addr, antes, depois, desc}; confere 'antes' byte a byte")
    ap.add_argument("--secao-nova", action="append", default=[],
                    help="ENDERECO=arquivo.bin: SectionLoad extra antes do JumpClose (janela RAM_LIVRE)")
    ap.add_argument("--sem-completar", action="store_true",
                    help="nao completa a ultima secao nova com zeros ate o fim 0xF3000 (NAO recomendado)")
    ap.add_argument("--sem-margem", action="store_true",
                    help="aceita imagem ate 0xF4000 na flash (padrao: ate 0xF3000)")
    a = ap.parse_args()
    if not a.cab and not a.rotulo_cab15 and not a.rotulo and not a.alteracoes and not a.secao_nova:
        sys.exit("nada a fazer: use --cab, --rotulo-cab15, --rotulo, --alteracoes e/ou --secao-nova")
    if a.secao_nova and a.exe:
        sys.exit("--secao-nova aumenta a imagem: grave com g3_atualizar.py (sem --exe)")

    out = a.saida.resolve()
    if HERE == out or HERE in out.parents:
        sys.exit("a pasta de saida fica dentro do projeto; use uma pasta fora dele (regra do DIARIO)")

    exe = a.updater.read_bytes()
    if sha(exe) != EXE_SHA:
        sys.exit("SHA-256 do updater nao confere com o 2.10 conhecido; nada foi gerado")
    pe = pefile.PE(data=exe)
    roff, rsize = bin_resource(pe)
    blob = exe[roff:roff + rsize]
    if sha(blob) != BIN_SHA:
        sys.exit("SHA-256 do recurso BIN nao confere; nada foi gerado")

    mem = Mem.from_ais(blob)
    ptrs, cabs = load_cabs(mem)
    sec9_addr = next(addr for i, addr, _ in mem.secs if i == 9)
    sec9_off = mem.file_off[9]

    new = bytearray(blob)
    allowed, patches = [], []
    for spec in a.cab:
        n_s, path = spec.split("=", 1)
        n = int(n_s)
        if not 0 <= n < len(ptrs):
            sys.exit(f"CAB {n} fora da faixa 0..22")
        if n == NEUTRAL_CAB:
            sys.exit("o CAB 22 e o neutro ('sem gabinete'); escolha outro")
        info = json.loads(Path(path).read_text())
        raw = bytes.fromhex(info["bloco_hex"])
        blk = struct.unpack("<55f", raw)
        if len(raw) != 220 or not stable(blk):
            sys.exit(f"bloco {path}: tamanho errado ou biquad instavel")
        if mem.section_of(ptrs[n]) != 9:
            sys.exit(f"CAB {n} nao esta na secao 9")
        fo = sec9_off + (ptrs[n] - sec9_addr)
        old = bytes(new[fo:fo + 220])
        if old != struct.pack("<55f", *cabs[n]):
            sys.exit(f"bytes no offset do CAB {n} nao batem com o original")
        new[fo:fo + 220] = raw
        allowed.append((fo, fo + 220))
        patches.append(dict(cab=n, addr=hex(ptrs[n]), bin_off=hex(fo), exe_off=hex(roff + fo),
                            fonte=str(path), erro_rms_db=info.get("erro_rms_db")))

    if a.rotulo_cab15:
        if mem.raw(STR_1959_AMP - 3, 8) != b"MS 1959\0" or mem.raw(STR_MS, 3) != b"MS\0":
            sys.exit("textos 'MS 1959' / 'MS' nao estao onde o esperado")
        for addr, old_b, new_b in ROTULO_CAB15:
            sec = mem.section_of(addr)
            sa = next(a0 for i, a0, _ in mem.secs if i == sec)
            fo = mem.file_off[sec] + (addr - sa)
            if bytes(new[fo:fo + len(old_b)]) != old_b:
                sys.exit(f"bytes antigos em {addr:#x} nao batem; abortado")
            new[fo:fo + len(new_b)] = new_b
            allowed.append((fo, fo + len(new_b)))
            patches.append(dict(rotulo_cab15=True, addr=hex(addr), secao=sec, bin_off=hex(fo),
                                exe_off=hex(roff + fo), antes=old_b.hex(), depois=new_b.hex()))

    esperado = {}
    if a.rotulo_cab15:
        esperado[15] = ["IR", "MS", "1959"]
    for spec in a.rotulo:
        n_s, txt = spec.split("=", 1)
        n = int(n_s)
        linhas = txt.split("/")
        if not 0 <= n < 22 or len(linhas) != 3 or (n == 15 and a.rotulo_cab15):
            sys.exit(f"--rotulo {spec}: use N de 0 a 21 e 3 linhas L1/L2/L3")
        mcur = Mem.from_ais(bytes(new))
        s9 = next(d for i, _, d in mcur.secs if i == 9)
        alvo = []
        for t in linhas:
            pat = t.encode("ascii") + b"\0"
            hits = [k for k in range(len(s9) - len(pat) + 1) if s9[k:k + len(pat)] == pat]
            if not hits:
                sys.exit(f"texto '{t}' nao existe na secao 9 (nada e criado); use outro")
            addrs = [sec9_addr + k for k in hits]
            perto = [x for x in addrs if 0xC008C800 <= x < 0xC008C8C0]
            alvo.append((perto or addrs)[0])
        tab = CAB_NAMES + n * 12
        sec = mem.section_of(tab)
        sa = next(a0 for i, a0, _ in mem.secs if i == sec)
        fo = mem.file_off[sec] + (tab - sa)
        old_b = bytes(new[fo:fo + 12])
        if old_b != blob[fo:fo + 12]:
            sys.exit(f"ponteiros do CAB {n} ja foram alterados nesta execucao; abortado")
        new_b = struct.pack("<3I", *alvo)
        new[fo:fo + 12] = new_b
        allowed.append((fo, fo + 12))
        esperado[n] = linhas
        patches.append(dict(rotulo=n, linhas=linhas, ponteiros=[hex(x) for x in alvo], addr=hex(tab),
                            secao=sec, bin_off=hex(fo), exe_off=hex(roff + fo),
                            antes=old_b.hex(), depois=new_b.hex()))

    for arq in a.alteracoes:                                   # alteracoes genericas (codigo/dados)
        for alt in json.loads(arq.read_text(encoding="utf-8")):
            addr = int(alt["addr"], 16)
            old_b, new_b = bytes.fromhex(alt["antes"]), bytes.fromhex(alt["depois"])
            if len(old_b) != len(new_b):
                sys.exit(f"{arq.name} {addr:#x}: 'antes' e 'depois' com tamanhos diferentes")
            sec = mem.section_of(addr)
            if sec is None or mem.section_of(addr + len(new_b) - 1) != sec:
                sys.exit(f"{arq.name} {addr:#x}: fora de uma secao carregada")
            sa = next(a0 for i, a0, _ in mem.secs if i == sec)
            fo = mem.file_off[sec] + (addr - sa)
            if bytes(new[fo:fo + len(old_b)]) != old_b:
                sys.exit(f"{arq.name} {addr:#x}: bytes antigos nao batem ({bytes(new[fo:fo + len(old_b)]).hex()})")
            if any(s <= fo + k < e for k in range(len(new_b)) for s, e in allowed):
                sys.exit(f"{arq.name} {addr:#x}: sobrepoe outra alteracao")
            new[fo:fo + len(new_b)] = new_b
            allowed.append((fo, fo + len(new_b)))
            patches.append(dict(alteracao=alt.get("desc", ""), arquivo=arq.name, addr=hex(addr), secao=sec,
                                bin_off=hex(fo), exe_off=hex(roff + fo), antes=old_b.hex(), depois=new_b.hex()))
            print(f"alteracao {addr:#x} ({len(new_b)} B): {alt.get('desc', '')}")

    # checagens
    Mem.from_ais(bytes(new))                                   # AIS ainda fecha
    diff = [i for i in range(len(blob)) if blob[i] != new[i]]
    fora = [i for i in diff if not any(s <= i < e for s, e in allowed)]
    if fora:
        sys.exit(f"{len(fora)} bytes alterados fora das faixas pedidas; abortado")
    m2 = Mem.from_ais(bytes(new))                              # confere os rotulos lidos de volta

    def cstr(x):
        r = m2.raw(x, 16)
        return r[:r.index(0)].decode()
    def cstr0(x):
        r = mem.raw(x, 16)
        return r[:r.index(0)].decode()
    for k in range(23):                                        # todos os CABs: os nao pedidos ficam iguais
        lin = [cstr(m2.u32(CAB_NAMES + k * 12 + 4 * j)) for j in range(3 if k < 22 else 1)]
        alvo = esperado.get(k)
        if alvo is not None:
            if lin != alvo:
                sys.exit(f"rotulo do CAB {k} lido de volta errado: {lin}")
            print(f"CAB {k} no display:", " / ".join(lin))
        else:
            lin0 = [cstr0(mem.u32(CAB_NAMES + k * 12 + 4 * j)) for j in range(len(lin))]
            if lin != lin0:
                sys.exit(f"rotulo do CAB {k} mudou sem ter sido pedido: {lin0} -> {lin}")

    novas = []
    if a.secao_nova:                                           # SectionLoad extra antes do JumpClose
        jc = len(new) - 8
        if struct.unpack_from("<I", new, jc)[0] != AIS_JUMP_CLOSE:
            sys.exit("o stream nao termina em JumpClose; abortado")
        cauda = bytes(new[jc:])
        ocupado = [(a0, a0 + len(d)) for _, a0, d in m2.secs]
        bloco = bytearray()
        lidos = [Path(sp.split("=", 1)[1]).read_bytes() for sp in a.secao_nova]
        if not a.sem_completar:                                # fim fixo em 0xF3000 (DIARIO 29/11)
            total = jc + sum(12 + len(x) for x in lidos) + 8
            falta = FLASH_MARGEM - FLASH_IMAGEM - total
            if falta < 0:
                sys.exit(f"secoes novas grandes demais: passam {-falta} B do fim 0xF3000")
            lidos[-1] = lidos[-1] + bytes(falta)
            print(f"ultima secao nova completada com {falta} B de zeros (imagem termina em {FLASH_MARGEM:#x})")
        for spec, dados in zip(a.secao_nova, lidos):
            ad_s, arq = spec.split("=", 1)
            ad = int(ad_s, 16)
            fim = ad + len(dados)
            if not dados or ad % 4 or len(dados) % 4:
                sys.exit(f"--secao-nova {spec}: endereco e tamanho precisam ser multiplos de 4 (e > 0)")
            if not (RAM_LIVRE[0] <= ad and fim <= RAM_LIVRE[1]):
                sys.exit(f"--secao-nova {spec}: {ad:#x}..{fim:#x} fora da janela livre "
                         f"{RAM_LIVRE[0]:#x}..{RAM_LIVRE[1]:#x}")
            if any(ad < e and s < fim for s, e in ocupado):
                sys.exit(f"--secao-nova {spec}: sobrepoe uma secao ja carregada")
            ocupado.append((ad, fim))
            bloco += struct.pack("<III", AIS_SECTION_LOAD, ad, len(dados)) + dados
            novas.append(dict(addr=hex(ad), fim=hex(fim), tamanho=len(dados), arquivo=str(arq),
                              sha256=sha(dados), bin_off=hex(jc + len(bloco) - len(dados))))
            print(f"secao nova {ad:#x}..{fim:#x} ({len(dados)} B): {arq}")
        prefixo = bytes(new[:jc])
        new = bytearray(prefixo + bytes(bloco) + cauda)
        limite = FLASH_PRESETS if a.sem_margem else FLASH_MARGEM
        if FLASH_IMAGEM + len(new) > limite:
            sys.exit(f"imagem grande demais: iria ate {FLASH_IMAGEM + len(new):#x} na flash (limite {limite:#x})")
        m3 = Mem.from_ais(bytes(new))                          # AIS fecha e as secoes novas sao relidas
        if bytes(new[:jc]) != prefixo or bytes(new[-8:]) != cauda:
            sys.exit("prefixo ou JumpClose mudaram; abortado")
        for n_, dados in zip(novas, lidos):
            if m3.raw(int(n_["addr"], 16), n_["tamanho"]) != dados:
                sys.exit(f"secao nova {n_['addr']} relida diferente; abortado")
        print(f"imagem: {len(new)} B, flash {FLASH_IMAGEM:#x}..{FLASH_IMAGEM + len(new):#x} (limite {limite:#x})")

    new_exe = None
    if a.exe:                                                  # mesmo tamanho (sem --secao-nova)
        new_exe = bytearray(exe)
        new_exe[roff:roff + rsize] = new
        pe2 = pefile.PE(data=bytes(new_exe))
        if pe2.OPTIONAL_HEADER.CheckSum:
            pe2.OPTIONAL_HEADER.CheckSum = pe2.generate_checksum()
            new_exe = bytearray(pe2.write())

    out.mkdir(parents=True, exist_ok=True)
    (out / "bin_resource_mod.bin").write_bytes(new)
    if a.exe:                                        # padrao: so o .bin (gravar com g3_atualizar.py)
        exe_name = a.updater.stem + "_MODIFICADO.exe"
        (out / exe_name).write_bytes(new_exe)
    rel = dict(aviso="IMAGEM MODIFICADA. Nao gravar no pedal sem backup verificado da flash.",
               gravar_com="python g3_atualizar.py <esta pasta>\\bin_resource_mod.bin",
               updater_original=EXE_SHA, bin_original=BIN_SHA,
               bin_modificado=sha(bytes(new)), exe_modificado=sha(bytes(new_exe)) if a.exe else None,
               pe_checksum_original=hex(pe.OPTIONAL_HEADER.CheckSum),
               bytes_alterados=len(diff), patches=patches,
               secoes_novas=novas, tamanho_bin=len(new),
               fim_na_flash=hex(FLASH_IMAGEM + len(new)))
    (out / "relatorio.json").write_text(json.dumps(rel, indent=1, ensure_ascii=False))
    print(json.dumps(rel, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
