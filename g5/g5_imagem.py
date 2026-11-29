#!/usr/bin/env python3
"""
g5_imagem.py - builds a modified Zoom G5 (1.20) firmware image. Does NOT write anything
to the pedal.

Two kinds of change, alone or together:
  --cab N=cab.json / --rotulo N=L1/L2/L3   IR in place of a CAB (data only, same size).
      The G5 has the same 23 CABs as the G3, so blocks fitted by g3/g3_cab_fit.py or the
      G3 loader work unchanged. Labels only use texts that already exist in the firmware.
  --cabir projeto.json                     CabIR in place of Bomber (ID 9), with the IRs of
      a G3 loader project (only its "irs" list is used). Uses the precompiled
      g5/cabir_modelo_g5.json: audio code in Bomber's area, a new AIS section at
      0xC0190000 with the UI code, filters, IR bank and names. The display keeps Bomber's
      picture (the G3 art/image struct has no counterpart on the G5 yet).

  --secao-zeros                            growth test without CabIR: the same new
      section, all zeros (loaded into free RAM nobody reads). Proves that an image bigger
      than the original flashes on the G5 before any new code runs.

CabIR and --secao-zeros make the image grow. G5 flash map (from the 2 MB dump, see
g5/README.md): the image is written at 0x25000, the flash is free (FF) from 0x12F000 and the
presets start at 0x1D0000. The new section is zero-padded so the image ends exactly at
0x136000 (a 4 KB sector start, as the G3 needed: an image ending at 0xF2108 hung its
bootloader at "Now Writing"). That fills the free RAM window 0xC0190000..0xC0198000 almost
to the end (30,068 B), so the RAM window is the real limit, not the flash.

Output (in a folder OUTSIDE the project):
    bin_resource_mod.bin        the modified BIN resource (AIS stream)
    <updater>_MODIFICADO.exe    the updater with it
    relatorio.json              hashes, every patch (before/after) and checks

Usage:
    python g5_imagem.py <updater.exe> <output_dir> [--cab 15=cab.json] [--rotulo 15=L1/L2/L3]
                        [--cabir projeto.json | --secao-zeros] [--fim-flash 0x136000]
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
sys.path.insert(0, str(HERE.parent / "g3" / "cabir"))
import g3_atualizar as up                      # noqa: E402  (PE helpers)
import g3_loader_nucleo as nucleo              # noqa: E402  (IR processing, Modelo, Projeto)
from g3_map_effects import Mem                 # noqa: E402

EXE_SHA = "bd43552be26a226d3fa4c3a906de5ef102b013538645d258688dd4862e48f791"
BIN_SHA = "c5b1b2c77b12bfbe9a8e2ec2ad698d964bcebf26f19fd804fff7fb0318503162"
REC = 48                                       # effect/knob record size on the G5
N_CABS = 23
CAB_PTRS_SRC = 0xC011B740                      # .cinit source (section 9): 23 pointers to the blocks
CAB_NAMES_SRC = 0xC0121948                     # .cinit source (section 9): 3 text pointers per CAB
SEC_CONST = 7                                  # section with the CAB blocks and the texts
IDS = 0xC011F830                               # ID array: entry = the effect's OnOff record
ID_ZORGAN, ID_ALVO = 2, 9                      # CabIR takes Bomber's entry with Z-Organ's setup
RAM_LIVRE = (0xC0190000, 0xC0198000)
FLASH_IMAGEM = 0x25000                         # where the bootloader writes the image (2 MB dump)
FLASH_FIM = 0x136000                           # default end of a grown image (4 KB sector start)
FLASH_LIMITE = 0x1CF000                        # never past this: keeps 4 KB free before the presets at 0x1D0000
UI = ((0xC006AC90, "cabir_cond", 0xC005C014), (0xC006AD04, "cabir_desenha", 0xC000E560))
UI_CMPEQ = (0xC006ACA4, bytes.fromhex("5a2a0100"), bytes.fromhex("5aa30400"))   # CMPEQ.L2 9,B0,B0 -> MVK.L2 1,B0
MODELO = HERE / "cabir_modelo_g5.json"
AIS_SECTION_LOAD, AIS_JUMP_CLOSE = 0x58535901, 0x58535906


def sha(b):
    return hashlib.sha256(b).hexdigest()


def stable(blk):
    worst = 0.0
    for s in range(13, 48, 5):
        _, _, _, a1, a2 = blk[s:s + 5]
        worst = max(worst, max(abs(np.roots([1, -a1, -a2])), default=0))
    return worst


def knobs_cabir(mem, zorgan, n_irs):
    """The 4 CabIR knob records, built from Z-Organ's as on the G3 (f14_knobs.json):
    IR = 'Upper' renamed (max n-1, default 0), HPF (default 0), LPF (default 10 = off), Level (last).
    48-byte layout: name[12], max @12, default @16, max copy @20, handler @28, flags @44."""
    rec = {}
    for i in range(6):                          # Z-Organ has 6 knobs (no OnOff record after Level)
        r = mem.raw(zorgan + 2 * REC + REC * i, REC)
        rec[r[:12].split(b"\0")[0].decode()] = bytearray(r)
    if list(rec) != ["Upper", "Lower", "Dry", "HPF", "LPF", "Level"]:
        raise SystemExit(f"registros do Z-Organ inesperados: {list(rec)}")
    ir, hpf, lpf, lvl = rec["Upper"], rec["HPF"], rec["LPF"], rec["Level"]
    ir[0:12] = b"IR".ljust(12, b"\0")
    struct.pack_into("<III", ir, 12, n_irs - 1, 0, 0)
    struct.pack_into("<I", hpf, 16, 0)
    struct.pack_into("<I", lpf, 16, 10)
    for r in (ir, hpf, lpf):
        if struct.unpack_from("<I", r, 44)[0] & 4:
            raise SystemExit("so o Level pode ter a marca de ultimo knob")
    if not struct.unpack_from("<I", lvl, 44)[0] & 4:
        raise SystemExit("o Level do Z-Organ nao tem a marca de ultimo knob (bit 0x04)")
    return [bytes(ir), bytes(hpf), bytes(lpf), bytes(lvl)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("updater", type=Path)
    ap.add_argument("saida", type=Path)
    ap.add_argument("--cab", action="append", default=[], help="N=cab.json")
    ap.add_argument("--rotulo", action="append", default=[], help="N=L1/L2/L3")
    ap.add_argument("--cabir", type=Path, help="projeto do loader (.json) com os IRs do CabIR")
    ap.add_argument("--nome", default="CabIR")
    ap.add_argument("--secao-zeros", action="store_true",
                    help="teste de crescimento: secao nova so com zeros, sem CabIR")
    ap.add_argument("--fim-flash", type=lambda s: int(s, 0), default=FLASH_FIM,
                    help=f"a imagem e completada para terminar aqui (padrao {FLASH_FIM:#x})")
    a = ap.parse_args()
    if not (a.cab or a.rotulo or a.cabir or a.secao_zeros):
        ap.error("nada a fazer: use --cab, --rotulo, --cabir e/ou --secao-zeros")
    if a.cabir and a.secao_zeros:
        ap.error("--cabir e --secao-zeros nao andam juntos")
    if a.fim_flash % 4 or not FLASH_IMAGEM < a.fim_flash <= FLASH_LIMITE:
        ap.error(f"--fim-flash tem de ser multiplo de 4 e ate {FLASH_LIMITE:#x}")
    proj = HERE.parent.resolve()
    out = a.saida.resolve()
    if out == proj or proj in out.parents:
        sys.exit("escolha uma pasta de saida fora do projeto (o material da Zoom nao vai para o git)")

    exe = bytearray(a.updater.read_bytes())
    if sha(exe) != EXE_SHA:
        sys.exit("este arquivo nao e o 'Zoom G5 System v1.20 Updater.exe' original (SHA-256 diferente)")
    pe, opt, psecs = up._pe(exe)
    rsrc_rva, _ = struct.unpack_from("<II", exe, opt + 96 + 16)
    rva, size = struct.unpack_from("<II", exe, up._entrada_bin(exe, psecs, rsrc_rva))
    off = up._rva_off(psecs, rva)
    blob = bytes(exe[off:off + size])
    if sha(blob) != BIN_SHA:
        sys.exit("o recurso BIN do updater nao e o 1.20 esperado")
    mem = Mem.from_ais(blob)
    mod = bytearray(blob)
    patches = []

    def file_off(addr):
        i, _, o = mem.find(addr)
        return mem.file_off[i] + o

    def patch(addr, new, desc, old=None):
        fo = file_off(addr)
        old = mem.raw(addr, len(new)) if old is None else old
        if bytes(mod[fo:fo + len(old)]) != old or mem.raw(addr, len(old)) != old:
            sys.exit(f"{desc}: bytes antigos nao conferem em {addr:#x}")
        if any(fo < int(p["bin_off"], 16) + p["tamanho"] and int(p["bin_off"], 16) < fo + len(new) for p in patches):
            sys.exit(f"{desc}: sobrepoe outra alteracao")
        mod[fo:fo + len(new)] = new
        patches.append(dict(desc=desc, addr=hex(addr), bin_off=hex(fo), tamanho=len(new),
                            antes=old.hex(), depois=bytes(new).hex()))

    # ---- CABs
    ptrs = [mem.u32(CAB_PTRS_SRC + 4 * k) for k in range(N_CABS)]
    if any(mem.section_of(p) != SEC_CONST for p in ptrs):
        sys.exit("tabela de CABs fora do lugar esperado")
    for spec in a.cab:
        n, js = spec.split("=", 1)
        n = int(n)
        if not 0 <= n < 22:
            sys.exit("CAB tem de ser 0..21 (o 22 e o neutro/OFF)")
        new = bytes.fromhex(json.loads(Path(js).read_text(encoding="utf-8"))["bloco_hex"])
        if len(new) != 220:
            sys.exit(f"{js}: bloco com {len(new)} B (esperado 220)")
        r = stable(struct.unpack("<55f", new))
        if r >= 0.9999:
            sys.exit(f"{js}: bloco instavel (raio {r:.5f})")
        patch(ptrs[n], new, f"CAB {n} <- {Path(js).name} (raio {r:.5f})")

    textos = {}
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
        patch(CAB_NAMES_SRC + 12 * n, struct.pack("<3I", *(textos[t] for t in lin)),
              f"CAB {n}: rotulo {'/'.join(lin)}")

    # ---- CabIR
    secao, sec_lo = None, RAM_LIVRE[0]
    if a.secao_zeros:
        secao = b""
    if a.cabir:
        modelo = nucleo.Modelo.carregar(MODELO)
        projeto = nucleo.Projeto.abrir(a.cabir)
        if not projeto.irs:
            sys.exit(f"{a.cabir}: o projeto nao tem IRs")
        if len(projeto.irs) > modelo.nir_max:
            sys.exit(f"no maximo {modelo.nir_max} IRs")
        proc = []
        for k, ir in enumerate(projeto.irs):
            ir.valida()
            r = nucleo.processa(ir)
            proc.append((r["q"], r["esc"], tuple(ir.linhas)))
            print(f"IR {k}: {ir.nome_arquivo()} -> {ir.pontos} pontos, '{' / '.join(ir.linhas)}', "
                  f"cauda cortada {r['cauda_pct']:.2f}%")
        secao = modelo.montar_secao(proc, b"")
        sec_lo = modelo.sec_lo
        if sec_lo != RAM_LIVRE[0] or len(secao) > modelo.sec_tam or sec_lo + len(secao) > RAM_LIVRE[1]:
            sys.exit(f"secao nova com {len(secao)} B: passa do limite ({modelo.sec_tam} B)")
        sym = modelo.sym
        ent_alvo, ent_zo = mem.u32(IDS + 4 * ID_ALVO), mem.u32(IDS + 4 * ID_ZORGAN)
        d_alvo, d_zo = mem.raw(ent_alvo + REC, REC), mem.raw(ent_zo + REC, REC)
        if d_alvo[:12] != b"Bomber".ljust(12, b"\0") or d_zo[:12] != b"Z-Organ".ljust(12, b"\0"):
            sys.exit("descritores do Bomber/Z-Organ nao conferem")
        p24_alvo = struct.unpack_from("<I", d_alvo, 32)[0]
        if p24_alvo != modelo.codigo_addr:
            sys.exit(f"rotina de audio do Bomber em {p24_alvo:#x}, o modelo espera {modelo.codigo_addr:#x}")
        if mem.raw(ent_alvo + 2 * REC + REC * 7, 6) != b"OnOff\0":
            sys.exit("o Bomber nao tem os 7 knobs esperados")
        patch(modelo.codigo_addr, modelo.codigo, f"codigo do CabIR ({len(modelo.codigo)} B) na area do Bomber")
        patch(ent_alvo, mem.raw(ent_zo, REC), "Bomber: registro OnOff = o do Z-Organ")
        nd = bytearray(d_zo)
        nome = a.nome.encode("ascii")
        if not 1 <= len(nome) <= 9:
            sys.exit("--nome com 1 a 9 caracteres")
        nd[0:12] = nome.ljust(12, b"\0")
        struct.pack_into("<I", nd, 32, sym["cabir_p24"])
        patch(ent_alvo + REC, bytes(nd), f"Bomber: descritor = o do Z-Organ, nome {a.nome}, "
                                         f"audio -> cabir_p24={sym['cabir_p24']:#x}")
        for i, r in enumerate(knobs_cabir(mem, ent_zo, len(proc))):
            patch(ent_alvo + 2 * REC + REC * i, r, f"Bomber: knob {i} = {r[:12].split(bytes(1))[0].decode()}")
        for addr, s, velho_alvo in UI:
            velho = mem.u32(addr)
            cst = (velho >> 7) & 0x1FFFFF
            cst = cst - (1 << 21) if cst & (1 << 20) else cst
            if ((addr & ~31) + 4 * cst) & 0xFFFFFFFF != velho_alvo or (velho & 0x7C) != 0x10:
                sys.exit(f"{addr:#x} nao e o CALLP esperado")
            novo = (velho & ~(0x1FFFFF << 7)) | ((((sym[s] - (addr & ~31)) >> 2) & 0x1FFFFF) << 7)
            patch(addr, struct.pack("<I", novo), f"UI: CALLP {velho_alvo:#x} -> {s}")
        patch(UI_CMPEQ[0], UI_CMPEQ[2], "UI: CMPEQ.L2 9,B0,B0 -> MVK.L2 1,B0", old=UI_CMPEQ[1])

    mod = bytes(mod)
    m2 = Mem.from_ais(mod)
    if [(i, x) for i, x, _ in m2.secs] != [(i, x) for i, x, _ in mem.secs]:
        sys.exit("secoes mudaram depois das alteracoes")
    dif = [i for i in range(len(blob)) if blob[i] != mod[i]]
    faixas = [(int(p["bin_off"], 16), int(p["bin_off"], 16) + p["tamanho"]) for p in patches]
    if any(not any(lo <= i < hi for lo, hi in faixas) for i in dif):
        sys.exit("bytes alterados fora das alteracoes pedidas")

    nova = None
    if secao is not None:                         # extra SectionLoad before the JumpClose
        jc = len(mod) - 8
        if struct.unpack_from("<I", mod, jc)[0] != AIS_JUMP_CLOSE:
            sys.exit("o stream nao termina em JumpClose")
        falta = a.fim_flash - FLASH_IMAGEM - (jc + 12 + len(secao) + 8)
        if falta < 0:
            sys.exit(f"a imagem passa {-falta} B do fim {a.fim_flash:#x}")
        if sec_lo + len(secao) + falta > RAM_LIVRE[1]:
            sys.exit("completar ate o fim pedido passaria da janela de RAM livre")
        secao += bytes(falta)
        if not secao:
            sys.exit("secao nova vazia")
        print(f"secao nova completada com {falta} B de zeros (imagem termina na flash em {a.fim_flash:#x})")
        lo, hi = sec_lo, sec_lo + len(secao)
        if any(lo < x + len(d) and x < hi for _, x, d in mem.secs):
            sys.exit("a secao nova sobrepoe uma secao carregada")
        mod = mod[:jc] + struct.pack("<III", AIS_SECTION_LOAD, lo, len(secao)) + secao + mod[jc:]
        m3 = Mem.from_ais(mod)
        if m3.raw(lo, len(secao)) != secao:
            sys.exit("secao nova relida diferente")
        if FLASH_IMAGEM + len(mod) != a.fim_flash:
            sys.exit("fim da imagem na flash diferente do pedido")
        nova = dict(addr=hex(lo), fim=hex(hi), tamanho=len(secao), sha256=sha(secao))
        print(f"secao nova {lo:#x}..{hi:#x} ({len(secao)} B); imagem {len(mod)} B (original {len(blob)} B)")

    out.mkdir(parents=True, exist_ok=True)
    (out / "bin_resource_mod.bin").write_bytes(mod)
    up.UPDATER_SHA, up.BIN_ORIGINAL_SHA = EXE_SHA, BIN_SHA       # monta_updater checks these
    novo_exe, modo = up.monta_updater(mod, a.updater)
    up.confere_montagem(novo_exe, mod)
    exe_nome = a.updater.stem + "_MODIFICADO.exe"
    (out / exe_nome).write_bytes(novo_exe)
    print(f"updater montado ({modo}) -> {out / exe_nome}")
    rel = dict(aviso="IMAGEM MODIFICADA DA G5. Nao gravar sem backup verificado da flash.",
               updater_original=EXE_SHA, bin_original=BIN_SHA, bin_modificado=sha(mod),
               exe_modificado=sha(novo_exe),
               tamanho_bin=len(mod), bytes_alterados_no_lugar=len(dif), patches=patches, secao_nova=nova,
               flash=dict(inicio=hex(FLASH_IMAGEM), fim=hex(FLASH_IMAGEM + len(mod))))
    (out / "relatorio.json").write_text(json.dumps(rel, indent=1, ensure_ascii=False), encoding="utf-8")
    for p in patches:
        print(f"  {p['addr']} ({p['tamanho']} B): {p['desc']}")
    print(f"{len(patches)} alteracoes; BIN {sha(mod)[:16]}...")


if __name__ == "__main__":
    main()
