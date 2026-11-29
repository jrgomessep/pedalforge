#!/usr/bin/env python3
"""
g3_atualizar.py - lancador unico de atualizacao da Zoom G3 (2.10).

Escolha um firmware (.bin = stream AIS, como o bin_resource_mod.bin que o
g3_rebuild_image.py gera) em qualquer pasta. O lancador:
  1. confere o updater ORIGINAL da Zoom (SHA-256 conhecido);
  2. valida o firmware: stream AIS que fecha exatamente no fim, comeca com o
     magico "TIPA" e cabe na flash com margem: 0x25000 + tamanho <= 0xF3000 (o setor
     0xF3000-0xF3FFF fica sempre livre antes dos presets em 0xF4000; --sem-margem
     libera ate 0xF4000);
  3. monta uma copia temporaria do updater com esse firmware no recurso "BIN"
     (no mesmo lugar se couber; senao acrescentado no fim da secao .rsrc, que e
     a ultima do exe) e recalcula o checksum do PE;
  4. abre essa copia. A transferencia continua sendo feita pelo codigo da Zoom
     (o pedal pede os pedacos; o updater manda com CRC32 calculado na hora).

Sem dependencias alem da biblioteca padrao do Python (tkinter para a janela).

Uso:
    python g3_atualizar.py                    # janela para escolher o .bin
    python g3_atualizar.py firmware.bin       # direto
    python g3_atualizar.py firmware.bin --so-montar saida.exe   # so monta, nao abre
    python g3_atualizar.py firmware.bin --sem-margem            # aceita ate 0xF4000 (NAO recomendado)
    python g3_atualizar.py firmware.bin --updater "<Zoom G3v2 G3X System v2.10 Updater.exe>"
O updater original e procurado em --updater, na variavel G3_UPDATER ou em
G3_v2.10_Win_E/SYSTEM version 2.00 or later/ ao lado deste script.
Antes de gravar: pedal com POWER em OFF, segurar os dois PATCH SELECT (v e ^)
e conectar o USB ("Ready for version update!").
"""
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
UPDATER = HERE / "G3_v2.10_Win_E" / "SYSTEM version 2.00 or later" / "Zoom G3v2 G3X System v2.10 Updater.exe"
UPDATER_SHA = "b78706aff25de25ee101c372bd669f288e394816191389d35b555c6defda04eb"
BIN_ORIGINAL_SHA = "1f6da8f8d7fead8f9f32062b283e3e482e1f6afb278106c8764b9ec2b54839e3"
FLASH_IMAGEM = 0x25000            # onde o carregador grava a imagem
FLASH_PRESETS = 0xF4000           # inicio dos presets de fabrica: a imagem nao pode encostar
FLASH_MARGEM = 0xF3000            # limite padrao: deixa o setor de 4 KB antes dos presets livre
LIMITE = FLASH_MARGEM             # trocado por FLASH_PRESETS com --sem-margem


# ---------------------------------------------------------------- validacao do firmware
def valida_ais(b):
    """Confere o stream AIS de ponta a ponta. Devolve lista de (endereco, tamanho) das SectionLoad."""
    if len(b) < 8 or struct.unpack_from("<I", b, 0)[0] != 0x41504954:
        raise ValueError("nao comeca com o magico AIS 'TIPA'")
    p, secs = 4, []
    while p < len(b):
        op = struct.unpack_from("<I", b, p)[0]
        if op == 0x58535901:                                  # SectionLoad
            a, n = struct.unpack_from("<II", b, p + 4)
            secs.append((a, n))
            p += 12 + ((n + 3) & ~3)
        elif op == 0x5853590D:                                # FunctionExecute
            p += 8 + 4 * (struct.unpack_from("<I", b, p + 4)[0] >> 16)
        elif op == 0x58535907:                                # Set
            p += 20
        elif op == 0x58535909:                                # SectionFill
            p += 20
        elif op == 0x58535905:                                # Jump
            p += 8
        elif op == 0x58535906:                                # JumpClose
            p += 8
            break
        elif op == 0x58535963:                                # SeqReadEnable
            p += 4
        else:
            raise ValueError(f"opcode AIS desconhecido {op:#x} em {p:#x}")
    if p != len(b):
        raise ValueError(f"o stream AIS termina em {p:#x}, mas o arquivo tem {len(b):#x} bytes")
    if FLASH_IMAGEM + len(b) > LIMITE:
        raise ValueError(f"grande demais: iria ate {FLASH_IMAGEM + len(b):#x} na flash "
                         f"(limite {LIMITE:#x}; presets em {FLASH_PRESETS:#x})")
    return secs


# ---------------------------------------------------------------- PE (sem dependencias)
def _pe(exe):
    pe = struct.unpack_from("<I", exe, 0x3C)[0]
    assert exe[pe:pe + 4] == b"PE\0\0"
    nsec, = struct.unpack_from("<H", exe, pe + 6)
    opt_sz, = struct.unpack_from("<H", exe, pe + 20)
    opt = pe + 24
    secs = []
    for k in range(nsec):
        o = opt + opt_sz + 40 * k
        nm = exe[o:o + 8].rstrip(b"\0").decode()
        vsz, va, rsz, rptr = struct.unpack_from("<IIII", exe, o + 8)
        secs.append(dict(nome=nm, hdr=o, vsz=vsz, va=va, rsz=rsz, rptr=rptr))
    return pe, opt, secs


def _rva_off(secs, rva):
    for s in secs:
        if s["va"] <= rva < s["va"] + max(s["vsz"], s["rsz"]):
            return s["rptr"] + rva - s["va"]
    raise ValueError(f"RVA {rva:#x} fora das secoes")


def _entrada_bin(exe, secs, rsrc_rva):
    """Endereco (no arquivo) da IMAGE_RESOURCE_DATA_ENTRY do recurso nomeado 'BIN'."""
    base = _rva_off(secs, rsrc_rva)

    def dir_entries(off):
        nnamed, nid = struct.unpack_from("<HH", exe, off + 12)
        return [struct.unpack_from("<II", exe, off + 16 + 8 * i) for i in range(nnamed + nid)]

    for name, ptr in dir_entries(base):
        if name & 0x80000000:
            so = base + (name & 0x7FFFFFFF)
            ln, = struct.unpack_from("<H", exe, so)
            if exe[so + 2:so + 2 + 2 * ln].decode("utf-16-le") == "BIN":
                d1 = base + (ptr & 0x7FFFFFFF)
                _, p2 = dir_entries(d1)[0]
                d2 = base + (p2 & 0x7FFFFFFF)
                _, p3 = dir_entries(d2)[0]
                return base + p3                               # DATA_ENTRY: RVA, Size, CodePage, Reserved
    raise ValueError("recurso BIN nao encontrado no updater")


def _checksum(exe, pe):
    off = pe + 24 + 64                                        # OptionalHeader.CheckSum
    b = bytearray(exe)
    b[off:off + 4] = b"\0\0\0\0"
    if len(b) % 2:
        b += b"\0"
    s = 0
    for (w,) in struct.iter_unpack("<H", bytes(b)):
        s += w
        s = (s & 0xFFFF) + (s >> 16)
    s = (s & 0xFFFF) + (s >> 16)
    return (s + len(exe)) & 0xFFFFFFFF


def acha_updater(updater=None):
    """Updater original: o caminho dado, a variavel G3_UPDATER ou a pasta padrao ao lado do script."""
    return Path(updater or os.environ.get("G3_UPDATER") or UPDATER)


def monta_updater(firmware, updater=None):
    updater = acha_updater(updater)
    if not updater.exists():
        raise ValueError(f"updater original nao encontrado: {updater} (use --updater ou G3_UPDATER)")
    exe = bytearray(updater.read_bytes())
    if hashlib.sha256(exe).hexdigest() != UPDATER_SHA:
        raise ValueError(f"o updater original nao confere (SHA-256): {updater}")
    pe, opt, secs = _pe(exe)
    rsrc_rva, rsrc_size = struct.unpack_from("<II", exe, opt + 96 + 8 * 2)   # DataDirectory[2] = recursos
    de = _entrada_bin(exe, secs, rsrc_rva)
    rva, size = struct.unpack_from("<II", exe, de)
    off = _rva_off(secs, rva)
    if hashlib.sha256(exe[off:off + size]).hexdigest() != BIN_ORIGINAL_SHA:
        raise ValueError("o recurso BIN do updater nao e o 2.10 esperado")
    if len(firmware) <= size:                                 # cabe no lugar
        exe[off:off + len(firmware)] = firmware
        exe[off + len(firmware):off + size] = bytes(size - len(firmware))
        struct.pack_into("<I", exe, de + 4, len(firmware))
        modo = "no lugar"
    else:                                                     # acrescenta no fim da .rsrc (ultima secao)
        last = secs[-1]
        if last["nome"] != ".rsrc":
            raise ValueError("a .rsrc nao e a ultima secao; nao sei aumentar o recurso")
        salign, falign = struct.unpack_from("<II", exe, opt + 32)   # SectionAlignment, FileAlignment
        fim_dados = last["rptr"] + last["rsz"]
        if len(exe) != fim_dados:
            raise ValueError("ha dados depois da ultima secao (overlay); abortado")
        novo_rva = last["va"] + ((last["rsz"] + 15) & ~15)
        novo_off = last["rptr"] + (novo_rva - last["va"])
        novo_rsz = (novo_off + len(firmware) - last["rptr"] + falign - 1) // falign * falign
        exe += bytes(last["rptr"] + novo_rsz - len(exe))
        exe[novo_off:novo_off + len(firmware)] = firmware
        novo_vsz = max(last["vsz"], novo_rva - last["va"] + len(firmware))
        struct.pack_into("<II", exe, last["hdr"] + 8, novo_vsz, last["va"])
        struct.pack_into("<I", exe, last["hdr"] + 16, novo_rsz)
        img = (last["va"] + novo_vsz + salign - 1) // salign * salign
        struct.pack_into("<I", exe, opt + 56, img)                          # SizeOfImage
        struct.pack_into("<II", exe, de, novo_rva, len(firmware))
        struct.pack_into("<I", exe, opt + 96 + 8 * 2 + 4, max(rsrc_size, novo_vsz))
        modo = f"acrescentado no fim da .rsrc (RVA {novo_rva:#x})"
    struct.pack_into("<I", exe, pe + 24 + 64, _checksum(bytes(exe), pe))
    return bytes(exe), modo


def confere_montagem(exe, firmware):
    pe, opt, secs = _pe(exe)
    rsrc_rva, _ = struct.unpack_from("<II", exe, opt + 96 + 16)
    de = _entrada_bin(exe, secs, rsrc_rva)
    rva, size = struct.unpack_from("<II", exe, de)
    off = _rva_off(secs, rva)
    assert size == len(firmware) and exe[off:off + size] == firmware, "releitura do recurso falhou"
    assert struct.unpack_from("<I", exe, pe + 88)[0] == _checksum(exe, pe), "checksum do PE"


# ---------------------------------------------------------------- fluxo
def resumo(fw_path, firmware, secs):
    sha = hashlib.sha256(firmware).hexdigest()
    linhas = [f"Firmware: {fw_path}",
              f"Tamanho: {len(firmware)} bytes (flash {FLASH_IMAGEM:#x}..{FLASH_IMAGEM + len(firmware):#x}; "
              f"livre ate o limite {LIMITE:#x}: {LIMITE - FLASH_IMAGEM - len(firmware)} B)",
              f"SHA-256: {sha}",
              f"Secoes AIS: {len(secs)}",
              "E o firmware ORIGINAL 2.10 da Zoom." if sha == BIN_ORIGINAL_SHA else "Firmware MODIFICADO."]
    rel = fw_path.with_name("relatorio.json")
    if rel.exists():
        try:
            r = json.loads(rel.read_text(encoding="utf-8"))
            if r.get("bin_modificado") == sha:
                linhas.append(f"relatorio.json confere: {r.get('bytes_alterados')} bytes alterados, "
                              f"{len(r.get('patches', []))} alteracoes.")
            else:
                linhas.append("ATENCAO: relatorio.json ao lado NAO corresponde a este .bin.")
        except Exception as e:                                # noqa: BLE001
            linhas.append(f"relatorio.json ilegivel: {e}")
    return "\n".join(linhas)


def prepara(fw_path, updater=None):
    firmware = Path(fw_path).read_bytes()
    secs = valida_ais(firmware)
    exe, modo = monta_updater(firmware, updater)
    confere_montagem(exe, firmware)
    return firmware, secs, exe, modo


def abre_updater(firmware, exe):
    """Grava a copia montada do updater numa pasta temporaria e a abre."""
    destino = Path(tempfile.gettempdir()) / f"G3_updater_{hashlib.sha256(firmware).hexdigest()[:8]}.exe"
    destino.write_bytes(exe)
    subprocess.Popen([str(destino)], cwd=str(destino.parent))
    return destino


def main():
    args = [a for a in sys.argv[1:]]
    so_montar = None
    updater = None
    if "--updater" in args:
        i = args.index("--updater")
        updater = args[i + 1]
        del args[i:i + 2]
    global LIMITE
    if "--sem-margem" in args:
        args.remove("--sem-margem")
        LIMITE = FLASH_PRESETS
    if "--so-montar" in args:
        i = args.index("--so-montar")
        so_montar = Path(args[i + 1])
        del args[i:i + 2]
    gui = not args
    if gui:
        import tkinter as tk
        from tkinter import filedialog, messagebox
        root = tk.Tk()
        root.withdraw()
        fw = filedialog.askopenfilename(title="Escolha o firmware da G3 (.bin)",
                                        filetypes=[("Firmware G3 (stream AIS)", "*.bin"), ("Todos", "*.*")],
                                        initialdir=os.environ.get("G3_IMAGENS", str(Path.cwd())))
        if not fw:
            return
        args = [fw]
    fw_path = Path(args[0])
    try:
        firmware, secs, exe, modo = prepara(fw_path, updater)
    except Exception as e:                                    # noqa: BLE001
        if gui:
            messagebox.showerror("G3 - firmware recusado", str(e))
        else:
            print("RECUSADO:", e)
        sys.exit(1)
    texto = resumo(fw_path, firmware, secs) + f"\nRecurso no updater: {modo}."
    if so_montar:
        so_montar.write_bytes(exe)
        print(texto, f"\nupdater montado em {so_montar}")
        return
    instr = ("\n\nNo pedal: POWER em OFF, segure os dois PATCH SELECT (v e ^) e conecte o USB "
             "ate aparecer 'Ready for version update!'. Depois clique em Execute no updater.")
    if gui:
        if not messagebox.askokcancel("G3 - confirmar firmware", texto + instr + "\n\nAbrir o updater agora?"):
            return
    else:
        print(texto + instr)
    abre_updater(firmware, exe)


if __name__ == "__main__":
    main()
