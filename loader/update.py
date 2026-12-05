#!/usr/bin/env python3
"""
update.py - Zoom G3/G5 update launcher.

Pick a firmware (.bin = AIS stream, like the bin_resource_mod.bin that the loader,
g3/g3_rebuild_image.py or g5/g5_image.py generate) and the official updater of the
same pedal. The launcher:
  1. recognizes the pedal by the ORIGINAL Zoom updater (known SHA-256, pedals.py);
  2. validates the firmware: an AIS stream that closes exactly at the end, starts
     with the "TIPA" magic and fits in flash before the pedal's limit
     (G3: 0x25000 + size <= 0xF3000, the 0xF3000-0xF3FFF sector stays free before the
     presets at 0xF4000; G5: up to 0x1CF000, presets at 0x1D0000; --no-margin allows
     up to the presets);
  3. builds a temporary copy of the updater with that firmware in the "BIN" resource
     (in place if it fits; otherwise appended to the end of the .rsrc section, which
     is the last one in the exe) and recomputes the PE checksum;
  4. writes the firmware to the pedal over USB with zoom_usb.py (the same SysEx protocol as
     Zoom's updater, without opening it). With --official it opens that copy of Zoom's updater.

No dependencies beyond the Python standard library (tkinter for the window).

Usage:
    python update.py                                         # windows to pick the .bin and the updater
    python update.py firmware.bin --updater "<official updater.exe>"
    python update.py firmware.bin --updater ... --build-only output.exe  # build only, don't open
    python update.py firmware.bin --updater ... --no-margin            # up to the presets (NOT recommended)
    python update.py firmware.bin --updater ... --official             # opens Zoom's updater instead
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
import i18n                                                   # noqa: E402
import pedals                                                 # noqa: E402
from i18n import t                                            # noqa: E402


def limit(pedal, no_margin=False):
    """Last flash address the image may reach: the margin, or the presets with --no-margin."""
    return pedal.flash_presets if no_margin else pedal.flash_limit


# ---------------------------------------------------------------- firmware validation
def validate_ais(b, pedal, no_margin=False):
    """Checks the AIS stream end to end. Returns a list of (address, size) of the SectionLoads."""
    if len(b) < 8 or struct.unpack_from("<I", b, 0)[0] != 0x41504954:
        raise ValueError(t("nao comeca com o magico AIS 'TIPA'"))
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
            raise ValueError(t("opcode AIS desconhecido {op} em {p}", op=f"{op:#x}", p=f"{p:#x}"))
    if p != len(b):
        raise ValueError(t("o stream AIS termina em {p}, mas o arquivo tem {n} bytes", p=f"{p:#x}", n=f"{len(b):#x}"))
    lim = limit(pedal, no_margin)
    if pedal.flash_image + len(b) > lim:
        raise ValueError(t("grande demais para a {pedal}: iria ate {end} na flash (limite {lim}; presets em {presets})",
                           pedal=pedal.name, end=f"{pedal.flash_image + len(b):#x}", lim=f"{lim:#x}",
                           presets=f"{pedal.flash_presets:#x}"))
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
        secs.append(dict(name=nm, hdr=o, vsz=vsz, va=va, rsz=rsz, rptr=rptr))
    return pe, opt, secs


def _rva_off(secs, rva):
    for s in secs:
        if s["va"] <= rva < s["va"] + max(s["vsz"], s["rsz"]):
            return s["rptr"] + rva - s["va"]
    raise ValueError(f"RVA {rva:#x} outside the sections")


def _bin_entry(exe, secs, rsrc_rva):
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


def find_updater(updater=None):
    """Original updater: the given path or the PEDALFORGE_UPDATER (STOMPSMITH_UPDATER, G3_UPDATER) variable."""
    p = updater or _env_updater()
    if not p:
        raise ValueError(t("indique o updater oficial da pedaleira (--updater ou PEDALFORGE_UPDATER)"))
    return Path(p)


def pedal_from_updater(updater):
    """(pedal, exe bytes) of an official updater; refuses any other file."""
    updater = find_updater(updater)
    if not updater.exists():
        raise ValueError(t("updater original nao encontrado: {p}", p=updater))
    exe = updater.read_bytes()
    pedal = pedals.by_updater(exe)
    if pedal is None:
        raise ValueError(t("nao e um updater oficial conhecido (SHA-256): {p}\nSuportados:\n{names}",
                           p=updater, names=pedals.updater_names()))
    return pedal, exe


def build_updater(firmware, updater, pedal=None):
    """The official updater with `firmware` in its BIN resource. Returns (exe, how it was placed)."""
    found, exe = pedal_from_updater(updater)
    if pedal is not None and found is not pedal:
        raise ValueError(t("o updater e o da {found}, mas a imagem e para a {pedal}", found=found.name, pedal=pedal.name))
    pedal = found
    exe = bytearray(exe)
    pe, opt, secs = _pe(exe)
    rsrc_rva, rsrc_size = struct.unpack_from("<II", exe, opt + 96 + 8 * 2)   # DataDirectory[2] = resources
    de = _bin_entry(exe, secs, rsrc_rva)
    rva, size = struct.unpack_from("<II", exe, de)
    off = _rva_off(secs, rva)
    if hashlib.sha256(exe[off:off + size]).hexdigest() != pedal.bin_sha:
        raise ValueError(t("o recurso BIN do updater nao e o {version} esperado", version=pedal.firmware))
    if len(firmware) <= size:                                 # fits in place
        exe[off:off + len(firmware)] = firmware
        exe[off + len(firmware):off + size] = bytes(size - len(firmware))
        struct.pack_into("<I", exe, de + 4, len(firmware))
        mode = t("no lugar")
    else:                                                     # append to the end of .rsrc (last section)
        last = secs[-1]
        if last["name"] != ".rsrc":
            raise ValueError(".rsrc is not the last section; cannot grow the resource")
        salign, falign = struct.unpack_from("<II", exe, opt + 32)   # SectionAlignment, FileAlignment
        data_end = last["rptr"] + last["rsz"]
        if len(exe) != data_end:
            raise ValueError("there is data after the last section (overlay); aborted")
        new_rva = last["va"] + ((last["rsz"] + 15) & ~15)
        new_off = last["rptr"] + (new_rva - last["va"])
        new_rsz = (new_off + len(firmware) - last["rptr"] + falign - 1) // falign * falign
        exe += bytes(last["rptr"] + new_rsz - len(exe))
        exe[new_off:new_off + len(firmware)] = firmware
        new_vsz = max(last["vsz"], new_rva - last["va"] + len(firmware))
        struct.pack_into("<II", exe, last["hdr"] + 8, new_vsz, last["va"])
        struct.pack_into("<I", exe, last["hdr"] + 16, new_rsz)
        img = (last["va"] + new_vsz + salign - 1) // salign * salign
        struct.pack_into("<I", exe, opt + 56, img)                          # SizeOfImage
        struct.pack_into("<II", exe, de, new_rva, len(firmware))
        struct.pack_into("<I", exe, opt + 96 + 8 * 2 + 4, max(rsrc_size, new_vsz))
        mode = t("acrescentado no fim da .rsrc (RVA {rva})", rva=f"{new_rva:#x}")
    struct.pack_into("<I", exe, pe + 24 + 64, _checksum(bytes(exe), pe))
    return bytes(exe), mode


def check_build(exe, firmware):
    pe, opt, secs = _pe(exe)
    rsrc_rva, _ = struct.unpack_from("<II", exe, opt + 96 + 16)
    de = _bin_entry(exe, secs, rsrc_rva)
    rva, size = struct.unpack_from("<II", exe, de)
    off = _rva_off(secs, rva)
    assert size == len(firmware) and exe[off:off + size] == firmware, "reading the resource back failed"
    assert struct.unpack_from("<I", exe, pe + 88)[0] == _checksum(exe, pe), "PE checksum"


# ---------------------------------------------------------------- flow
def summary(fw_path, firmware, secs, pedal, no_margin=False):
    sha = hashlib.sha256(firmware).hexdigest()
    lim = limit(pedal, no_margin)
    lines = [t("Pedaleira: Zoom {pedal}", pedal=pedal.title_text),
              t("Firmware: {p}", p=fw_path),
              t("Tamanho: {n} bytes (flash {seg_start:#x}..{end:#x}; livre ate o limite {lim:#x}: {free} B)",
                n=len(firmware), seg_start=pedal.flash_image, end=pedal.flash_image + len(firmware), lim=lim,
                free=lim - pedal.flash_image - len(firmware)),
              f"SHA-256: {sha}",
              t("Secoes AIS: {n}", n=len(secs)),
              t("E o firmware ORIGINAL {version} da Zoom.", version=pedal.firmware) if sha == pedal.bin_sha
              else t("Firmware MODIFICADO.")]
    report = find_report(fw_path)
    if report:
        try:
            r = read_report(report)
            if r.get("modified_bin") == sha:
                lines.append(t("{report} confere: {n} bytes alterados, {p} alteracoes.", report=report.name,
                                n=r.get("bytes_changed"), p=len(r.get("patches", []))))
            else:
                lines.append(t("ATENCAO: {report} ao lado NAO corresponde a este .bin.", report=report.name))
        except Exception as e:                                # noqa: BLE001
            lines.append(t("{report} ilegivel: {error}", report=report.name, error=e))
    return "\n".join(lines)


def find_report(fw_path):
    """report.json next to the image (relatorio.json for images built before the English rename)."""
    for name in ("report.json", "relatorio.json"):
        p = Path(fw_path).with_name(name)
        if p.exists():
            return p
    return None


def read_report(path):
    r = json.loads(Path(path).read_text(encoding="utf-8"))
    for old, new in (("bin_modificado", "modified_bin"), ("bytes_alterados", "bytes_changed"), ("bin_original", "original_bin")):
        if old in r:
            r.setdefault(new, r[old])
    return r


def prepare(fw_path, updater, no_margin=False):
    """Checks the firmware against the pedal of `updater` and builds the updater copy.
    Returns (firmware, AIS sections, exe, how the resource was placed, pedal)."""
    pedal, _ = pedal_from_updater(updater)
    firmware = Path(fw_path).read_bytes()
    secs = validate_ais(firmware, pedal, no_margin)
    report = find_report(fw_path)                 # images built here record their original firmware
    if report:
        try:
            origin = read_report(report).get("original_bin")
        except (ValueError, OSError):
            origin = None
        other = next((p for p in pedals.PEDALS if p.bin_sha == origin), None)
        if other is not None and other is not pedal:
            raise ValueError(t("esta imagem foi feita a partir do firmware da {other}, mas o updater e o da {pedal}",
                               other=other.name, pedal=pedal.name))
    exe, mode = build_updater(firmware, updater, pedal)
    check_build(exe, firmware)
    return firmware, secs, exe, mode, pedal


def open_updater(firmware, exe, pedal):
    """Writes the built updater copy to a temporary folder and opens it."""
    dest = Path(tempfile.gettempdir()) / f"{pedal.name}_updater_{hashlib.sha256(firmware).hexdigest()[:8]}.exe"
    dest.write_bytes(exe)
    subprocess.Popen([str(dest)], cwd=str(dest.parent))
    return dest


def main():
    args = [a for a in sys.argv[1:]]
    build_only = None
    updater = None
    if "--updater" in args:
        i = args.index("--updater")
        updater = args[i + 1]
        del args[i:i + 2]
    official = "--official" in args
    if official:
        args.remove("--official")
    no_margin = "--no-margin" in args
    if no_margin:
        args.remove("--no-margin")
    if "--build-only" in args:
        i = args.index("--build-only")
        build_only = Path(args[i + 1])
        del args[i:i + 2]
    gui = not args
    i18n.define(i18n.system_language())
    if gui:
        import tkinter as tk
        from tkinter import filedialog, messagebox
        root = tk.Tk()
        root.withdraw()
        fw = filedialog.askopenfilename(title=t("Escolha o firmware (.bin)"),
                                        filetypes=[(t("Firmware Zoom (stream AIS)"), "*.bin"), (t("Todos"), "*.*")],
                                        initialdir=os.environ.get("G3_IMAGES") or os.environ.get("G3_IMAGENS", str(Path.cwd())))
        if not fw:
            return
        args = [fw]
        if not (updater or _env_updater()):
            updater = filedialog.askopenfilename(title=t("Escolha o updater oficial da mesma pedaleira (.exe)"),
                                                 filetypes=[(t("Updater da Zoom"), "*.exe"), (t("Todos"), "*.*")])
            if not updater:
                return
    fw_path = Path(args[0])
    try:
        firmware, secs, exe, mode, pedal = prepare(fw_path, updater, no_margin)
    except Exception as e:                                    # noqa: BLE001
        if gui:
            messagebox.showerror(t("Firmware recusado"), str(e))
        else:
            print(t("RECUSADO:"), e)
        sys.exit(1)
    text = summary(fw_path, firmware, secs, pedal, no_margin) + t("\nRecurso no updater: {mode}.", mode=mode)
    if build_only:
        build_only.write_bytes(exe)
        print(text, t("\nupdater montado em {p}", p=build_only))
        return
    if official:
        instr = pedal.instructions()
        if gui:
            if not messagebox.askokcancel(t("{pedal} - confirmar firmware", pedal=pedal.name),
                                          text + instr + t("\n\nAbrir o updater agora?")):
                return
        else:
            print(text + instr)
        open_updater(firmware, exe, pedal)
        return
    write_usb(firmware, pedal, text, gui)


def write_usb(firmware, pedal, text, gui):
    """Writes over USB (zoom_usb.py) after a confirmation; progress on the console."""
    import zoom_usb
    steps = "\n\n" + pedal.update_mode_steps()
    if gui:
        from tkinter import messagebox
        if not messagebox.askokcancel(t("{pedal} - confirmar firmware", pedal=pedal.name),
                                      text + steps + t("\n\nGravar agora pela USB?")):
            return
    else:
        print(text + steps)
        input(t("Enter para gravar (Ctrl+C cancela) "))

    def bar(done, total):
        print(f"\r{done}/{total}", end="", flush=True)
    try:
        zoom_usb.write(firmware, pedal, progress=bar, log=lambda s: print("\n" + s))
    except zoom_usb.FlashError as e:
        if gui:
            messagebox.showerror(t("Firmware recusado"), str(e))
        sys.exit(f"\n{e}")
    print()
    if gui:
        messagebox.showinfo(pedal.name, t("Gravação concluída! Quando o display mostrar \"Complete!\", "
                                          "desligue a pedaleira e ligue de novo."))


if __name__ == "__main__":
    main()
