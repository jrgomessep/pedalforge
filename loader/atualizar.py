#!/usr/bin/env python3
"""
atualizar.py - Zoom G3/G5 update launcher.

Pick a firmware (.bin = AIS stream, like the bin_resource_mod.bin that the loader,
g3/g3_rebuild_image.py or g5/g5_imagem.py generate) and the official updater of the
same pedal. The launcher:
  1. recognizes the pedal by the ORIGINAL Zoom updater (known SHA-256, pedais.py);
  2. validates the firmware: an AIS stream that closes exactly at the end, starts
     with the "TIPA" magic and fits in flash before the pedal's limit
     (G3: 0x25000 + size <= 0xF3000, the 0xF3000-0xF3FFF sector stays free before the
     presets at 0xF4000; G5: up to 0x1CF000, presets at 0x1D0000; --sem-margem allows
     up to the presets);
  3. builds a temporary copy of the updater with that firmware in the "BIN" resource
     (in place if it fits; otherwise appended to the end of the .rsrc section, which
     is the last one in the exe) and recomputes the PE checksum;
  4. opens that copy. The transfer is still done by Zoom's code
     (the pedal requests the chunks; the updater sends them with CRC32 computed on the fly).

No dependencies beyond the Python standard library (tkinter for the window).

Usage:
    python atualizar.py                                         # windows to pick the .bin and the updater
    python atualizar.py firmware.bin --updater "<official updater.exe>"
    python atualizar.py firmware.bin --updater ... --so-montar output.exe  # build only, don't open
    python atualizar.py firmware.bin --updater ... --sem-margem            # up to the presets (NOT recommended)
The updater can also come from the PEDALFORGE_UPDATER variable (or the older STOMPSMITH_UPDATER / G3_UPDATER).
The G5 shows up as "ZOOM G3 Series" in the updater: never send a G3 image to a G5 or the reverse.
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
sys.path.insert(0, str(HERE))
import pedais                                                 # noqa: E402


def limite(pedal, sem_margem=False):
    """Last flash address the image may reach: the margin, or the presets with --sem-margem."""
    return pedal.flash_presets if sem_margem else pedal.flash_limite


# ---------------------------------------------------------------- firmware validation
def valida_ais(b, pedal, sem_margem=False):
    """Checks the AIS stream end to end. Returns a list of (address, size) of the SectionLoads."""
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
    lim = limite(pedal, sem_margem)
    if pedal.flash_imagem + len(b) > lim:
        raise ValueError(f"grande demais para a {pedal.nome}: iria ate {pedal.flash_imagem + len(b):#x} na flash "
                         f"(limite {lim:#x}; presets em {pedal.flash_presets:#x})")
    return secs


# ---------------------------------------------------------------- PE (no dependencies)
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
    """File offset of the IMAGE_RESOURCE_DATA_ENTRY of the resource named 'BIN'."""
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


def _env_updater():
    return next((os.environ[v] for v in ("PEDALFORGE_UPDATER", "STOMPSMITH_UPDATER", "G3_UPDATER")
                 if os.environ.get(v)), None)


def acha_updater(updater=None):
    """Original updater: the given path or the PEDALFORGE_UPDATER (STOMPSMITH_UPDATER, G3_UPDATER) variable."""
    p = updater or _env_updater()
    if not p:
        raise ValueError("indique o updater oficial da pedaleira (--updater ou PEDALFORGE_UPDATER)")
    return Path(p)


def pedal_do_updater(updater):
    """(pedal, exe bytes) of an official updater; refuses any other file."""
    updater = acha_updater(updater)
    if not updater.exists():
        raise ValueError(f"updater original nao encontrado: {updater}")
    exe = updater.read_bytes()
    pedal = pedais.por_updater(exe)
    if pedal is None:
        raise ValueError(f"nao e um updater oficial conhecido (SHA-256): {updater}\n"
                         f"Suportados:\n{pedais.nomes_updaters()}")
    return pedal, exe


def monta_updater(firmware, updater, pedal=None):
    """The official updater with `firmware` in its BIN resource. Returns (exe, how it was placed)."""
    achado, exe = pedal_do_updater(updater)
    if pedal is not None and achado is not pedal:
        raise ValueError(f"o updater e o da {achado.nome}, mas a imagem e para a {pedal.nome}")
    pedal = achado
    exe = bytearray(exe)
    pe, opt, secs = _pe(exe)
    rsrc_rva, rsrc_size = struct.unpack_from("<II", exe, opt + 96 + 8 * 2)   # DataDirectory[2] = resources
    de = _entrada_bin(exe, secs, rsrc_rva)
    rva, size = struct.unpack_from("<II", exe, de)
    off = _rva_off(secs, rva)
    if hashlib.sha256(exe[off:off + size]).hexdigest() != pedal.bin_sha:
        raise ValueError(f"o recurso BIN do updater nao e o {pedal.firmware} esperado")
    if len(firmware) <= size:                                 # fits in place
        exe[off:off + len(firmware)] = firmware
        exe[off + len(firmware):off + size] = bytes(size - len(firmware))
        struct.pack_into("<I", exe, de + 4, len(firmware))
        modo = "no lugar"
    else:                                                     # append to the end of .rsrc (last section)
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


# ---------------------------------------------------------------- flow
def resumo(fw_path, firmware, secs, pedal, sem_margem=False):
    sha = hashlib.sha256(firmware).hexdigest()
    from i18n import t
    lim = limite(pedal, sem_margem)
    linhas = [t("Pedaleira: Zoom {pedal}", pedal=pedal.titulo),
              t("Firmware: {p}", p=fw_path),
              t("Tamanho: {n} bytes (flash {ini:#x}..{fim:#x}; livre ate o limite {lim:#x}: {livre} B)",
                n=len(firmware), ini=pedal.flash_imagem, fim=pedal.flash_imagem + len(firmware), lim=lim,
                livre=lim - pedal.flash_imagem - len(firmware)),
              f"SHA-256: {sha}",
              t("Secoes AIS: {n}", n=len(secs)),
              t("E o firmware ORIGINAL {versao} da Zoom.", versao=pedal.firmware) if sha == pedal.bin_sha
              else t("Firmware MODIFICADO.")]
    rel = fw_path.with_name("relatorio.json")
    if rel.exists():
        try:
            r = json.loads(rel.read_text(encoding="utf-8"))
            if r.get("bin_modificado") == sha:
                linhas.append(t("relatorio.json confere: {n} bytes alterados, {p} alteracoes.",
                                n=r.get("bytes_alterados"), p=len(r.get("patches", []))))
            else:
                linhas.append(t("ATENCAO: relatorio.json ao lado NAO corresponde a este .bin."))
        except Exception as e:                                # noqa: BLE001
            linhas.append(t("relatorio.json ilegivel: {erro}", erro=e))
    return "\n".join(linhas)


def prepara(fw_path, updater, sem_margem=False):
    """Checks the firmware against the pedal of `updater` and builds the updater copy.
    Returns (firmware, AIS sections, exe, how the resource was placed, pedal)."""
    pedal, _ = pedal_do_updater(updater)
    firmware = Path(fw_path).read_bytes()
    secs = valida_ais(firmware, pedal, sem_margem)
    rel = Path(fw_path).with_name("relatorio.json")             # images built here record their original firmware
    if rel.exists():
        try:
            origem = json.loads(rel.read_text(encoding="utf-8")).get("bin_original")
        except (ValueError, OSError):
            origem = None
        outro = next((p for p in pedais.PEDAIS if p.bin_sha == origem), None)
        if outro is not None and outro is not pedal:
            raise ValueError(f"esta imagem foi feita a partir do firmware da {outro.nome}, "
                             f"mas o updater e o da {pedal.nome}")
    exe, modo = monta_updater(firmware, updater, pedal)
    confere_montagem(exe, firmware)
    return firmware, secs, exe, modo, pedal


def abre_updater(firmware, exe, pedal):
    """Writes the built updater copy to a temporary folder and opens it."""
    destino = Path(tempfile.gettempdir()) / f"{pedal.nome}_updater_{hashlib.sha256(firmware).hexdigest()[:8]}.exe"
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
    sem_margem = "--sem-margem" in args
    if sem_margem:
        args.remove("--sem-margem")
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
        fw = filedialog.askopenfilename(title="Escolha o firmware (.bin)",
                                        filetypes=[("Firmware Zoom (stream AIS)", "*.bin"), ("Todos", "*.*")],
                                        initialdir=os.environ.get("G3_IMAGENS", str(Path.cwd())))
        if not fw:
            return
        args = [fw]
        if not (updater or _env_updater()):
            updater = filedialog.askopenfilename(title="Escolha o updater oficial da mesma pedaleira (.exe)",
                                                 filetypes=[("Updater da Zoom", "*.exe"), ("Todos", "*.*")])
            if not updater:
                return
    fw_path = Path(args[0])
    try:
        firmware, secs, exe, modo, pedal = prepara(fw_path, updater, sem_margem)
    except Exception as e:                                    # noqa: BLE001
        if gui:
            messagebox.showerror("Firmware recusado", str(e))
        else:
            print("RECUSADO:", e)
        sys.exit(1)
    texto = resumo(fw_path, firmware, secs, pedal, sem_margem) + f"\nRecurso no updater: {modo}."
    if so_montar:
        so_montar.write_bytes(exe)
        print(texto, f"\nupdater montado em {so_montar}")
        return
    instr = pedal.instrucoes()
    if gui:
        if not messagebox.askokcancel(f"{pedal.nome} - confirmar firmware",
                                      texto + instr + "\n\nAbrir o updater agora?"):
            return
    else:
        print(texto + instr)
    abre_updater(firmware, exe, pedal)


if __name__ == "__main__":
    main()
