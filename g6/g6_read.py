#!/usr/bin/env python3
"""Reads a Zoom G6 over USB and saves it: every stored patch (.zptc) and the list of installed effects.

READ ONLY: Reader.send refuses anything but the read requests below (nothing is written to the pedal).
Close Guitar Lab first: only one program at a time can use the port. The pedal shows "PC Mode" meanwhile.

    python g6/g6_read.py [folder]             (default: Documents/PedalForge/Backups/<date>_G6)
    python g6/g6_read.py --files [names|all]  effect files instead: the list FLST_SEQ.ZT2 and a few
                                              stock .ZD2 (or the ones named, or all of them)
    python g6/g6_read.py --all                full backup: the patches and every file on the pedal
                                              (g6_write.py asks for one before it writes)

The file requests were checked against the code of firmware 2.00 and on a real G6. Do not unplug the pedal while files are read.
"""
import argparse
import hashlib
import json
import re
import sys
import time
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "loader")]
import zoom_usb                                               # noqa: E402
from ptcf import Patch, PatchError                            # noqa: E402

MODEL = 0x6E                      # shared with the MS "+" pedals: the port's name tells the G6
PATCHES, BANK, SIZE = 240, 4, 808
HEAD = bytes([0xF0, 0x52, 0x00, MODEL])
PC_ON, PC_OFF, EDITOR = b"\x52", b"\x53", b"\x50"
LIST_START, LIST_NEXT = b"\x64\x04", b"\x64\x05"
ACTIVE = b"\x64\x13"                # the patch being played, edits included
OK = b"\x00\x00"
FILE_STATUS, FILE_NEXT = b"\x60\x05\x00", bytes.fromhex("6022142f60000c000400 0000")
FILE_CLOSE = b"\x60\x21\x40\0\0\0\0"          # never 60 09 when only reading: it reloads every effect
DIR_FIRST, DIR_NEXT = b"\x60\x25\0\0*.*\0", b"\x60\x26\0\0*.*\0"
DIR_END, FREE = b"\x60\x27", b"\x60\x29" + bytes(5)
NOT_FOUND = -6                    # result code (60 03) for a name that is not there, and for the end of the directory
FILE_LIST = "FLST_SEQ.ZT2"
SAMPLES = ("COMP.ZD2", "TS_DRIVE.ZD2", "DELAY.ZD2", "FD_TWNR.ZD2")
MAX_FILE = 2 << 20


class G6Error(Exception):
    pass


class Unresolved(G6Error):
    """The pedal's state could not be confirmed."""


def patch_request(n):
    """Request for stored patch n (0..239)."""
    if not 0 <= n < PATCHES:
        raise ValueError(f"no patch {n}")
    return bytes([0x46, 0, 0, n // BANK, 0, n % BANK, 0])


def file_request(name):
    """Opens a file for READING (mode 02; mode 01 would write). Never a .ZUF: that would start a firmware update."""
    # not strictly 8.3: a factory G6 really stores a "BRGHTHALL.ZD". 12 characters is what the pedal's name field holds
    if len(name) > 12 or not re.fullmatch(r"[A-Za-z0-9_\-]+\.(?![Zz][Uu])[A-Za-z0-9]{2,3}", name):
        raise ValueError(f"not a pedal file name: {name!r}")
    return b"\x60\x20\x02" + bytes(9) + name.encode() + b"\0"


READS = frozenset([PC_ON, PC_OFF, EDITOR, ACTIVE, OK, LIST_START, LIST_NEXT, FILE_STATUS, FILE_NEXT, FILE_CLOSE,
                   DIR_FIRST, DIR_NEXT, DIR_END, FREE, *map(patch_request, range(PATCHES))])


def is_read(body):
    if body in READS:
        return True
    try:
        return body == file_request(body[12:-1].decode("ascii"))
    except ValueError:
        return False


def crc5(data):
    crc = zlib.crc32(data) ^ 0xFFFFFFFF
    return bytes(crc >> 7 * k & 0x7F for k in range(5))


def number(b):
    """5 bytes of 7 bits, lowest first."""
    return sum(x << 7 * k for k, x in enumerate(b[:5])) & 0xFFFFFFFF


def result(body):
    """Signed code of a 60 03 reply: 0 is success."""
    n = number(body[2:7])
    return n - (n >> 31 << 32)


def file_reply(b):
    return b[:2] in (b"\x60\x03", b"\x60\x04")             # result code / data


def parse_effect(body):
    """64 06 record -> {file, params: [{max, default}], raw}."""
    n = body[32]
    if n < 2 or len(body) != 22 + 11 * n:
        raise G6Error(f"effect record of {len(body)} bytes with {n} parameters")
    recs = [body[33 + 11 * i:44 + 11 * i] for i in range(1, n - 1)]      # record 0 is on/off
    return {"file": body[2:15].split(b"\0")[0].decode("ascii", "replace"),
            "params": [{"max": r[0] | r[1] << 7, "default": r[2] | r[3] << 7} for r in recs],
            "raw": bytes(body).hex()}


class Reader:
    def __init__(self, port):
        self.port = port
        self.stuck = False                                    # the lock may still be taken: another open would hang

    def send(self, body):
        if not is_read(bytes(body)):
            raise G6Error(f"refused, not a read request: {bytes(body).hex(' ')}")
        self.port.send(HEAD + body + b"\xF7")

    def wait(self, accept, timeout=1.5):
        end = time.monotonic() + timeout
        while (left := end - time.monotonic()) > 0:
            m = self.port.recv(left)
            if m and m[:4] == HEAD and m[-1] == 0xF7 and accept(m[4:-1]):
                return m[4:-1]
        return None

    def ask(self, body, accept, what, timeout=1.5):
        self.send(body)
        r = self.wait(accept, timeout)
        if r is None:
            raise G6Error(f"no answer from the G6 ({what})")
        return r

    def identify(self):
        """(model bytes, firmware version) from the MIDI identity reply."""
        if "g6" not in self.port.name.lower():
            raise G6Error(f"the port is {self.port.name!r}, not a G6")
        self.port.send(zoom_usb.identity_request())
        end = time.monotonic() + 3
        while (left := end - time.monotonic()) > 0:
            m = self.port.recv(left)
            if m and len(m) >= 15 and m[1] == 0x7E and m[3:6] == b"\x06\x02\x52":
                if m[6] != MODEL:
                    raise G6Error(f"model {m[6]:#04x}, not a G6")
                return bytes(m[6:10]), bytes(m[10:14]).decode("ascii", "replace")
        raise G6Error("no answer to the identity request")

    def __enter__(self):
        try:
            self.ask(PC_ON, lambda b: b == OK, "PC Mode")
            self.ask(EDITOR, lambda b: b == OK, "editor mode")
        except BaseException:
            self.send(PC_OFF)
            raise
        return self

    def __exit__(self, *exc):
        self.send(PC_OFF)
        time.sleep(0.1)

    def active(self):
        """The patch being played, as edited. Used outside "with": the pedal is in editor mode, not in PC Mode."""
        self.ask(EDITOR, lambda b: b == OK, "editor mode")
        self.send(PC_OFF)
        time.sleep(0.1)
        r = self.ask(ACTIVE, lambda b: b[:3] == b"\x64\x12\x01", "active patch", 2)
        self.send(OK)
        time.sleep(0.05)
        return Patch(bytes(zoom_usb.unpack7(r[5:-5])))

    def patch(self, n):
        """(PTCF as stored, padding included; whether its CRC matches, after up to three tries)."""
        want = b"\x45" + patch_request(n)[1:]
        for _ in range(3):
            r = self.ask(patch_request(n), lambda b: b[:7] == want, f"patch {n + 1}")
            data = bytes(zoom_usb.unpack7(r[9:-5]))
            if crc5(data) == r[-5:]:
                return data, True
        return data, False

    def effects(self):
        self.ask(LIST_START, lambda b: b == OK, "effect list")
        out = []
        for _ in range(1000):
            r = self.ask(LIST_NEXT, lambda b: b[:2] in (b"\x64\x06", b"\x64\x07"), "effect record")
            if r[1] == 7:
                return out
            out.append(parse_effect(r))
        raise G6Error("the effect list does not end")

    def files(self):
        """{name: size} of what is really stored (the effect list also shows built-in names, such as IR1..IR120)."""
        out, body = {}, DIR_FIRST
        try:
            for _ in range(2000):
                r = self.ask(body, file_reply, "directory", 5)
                if r[:2] == b"\x60\x03":
                    if result(r) != NOT_FOUND:
                        raise G6Error(f"directory: error {result(r)}")
                    return out
                if r[:3] != b"\x60\x04\x25" or len(r) < 31:
                    raise G6Error(f"directory: unexpected answer {r[:7].hex(' ')}")
                name = r[11:23].split(b"\0")[0].decode("latin-1")
                if name in out:
                    raise G6Error(f"directory: {name!r} appears twice")
                out[name], body = number(r[26:31]), DIR_NEXT
            raise G6Error("the directory does not end")
        finally:                                              # the pedal refuses to create files while a listing is open
            self.send(DIR_END)
            self.wait(lambda b: b[:2] == b"\x60\x03")

    def free(self):
        """Free bytes in the file storage."""
        r = self.ask(FREE, file_reply, "free space")
        if r[:3] != b"\x60\x04\x29" or len(r) < 17:
            raise G6Error(f"free space: unexpected answer {r[:7].hex(' ')}")
        return number(r[12:17])

    def file(self, name):
        """The bytes of a file on the pedal; every block's CRC is checked.

        Opening takes a lock that only closing releases (firmware 2.00): a second open would hang the pedal. So when the answer
        to an open or a close is missing, this raises Unresolved and opens nothing more.
        """
        if self.stuck:
            raise Unresolved(f"{name} not read: a file may still be open on the G6")
        data = b""
        self.send(file_request(name))
        r = self.wait(file_reply, 5)
        if r is None:
            self.stuck = True
            raise Unresolved(f"no answer from the G6 (opening {name})")
        if r[:3] != b"\x60\x04\x20":
            raise G6Error(f"the G6 could not open {name} (code {result(r)})")
        try:
            while len(data) < MAX_FILE:
                for body, what in ((FILE_NEXT, "file block"), (FILE_STATUS, "file data")):
                    r = self.ask(body, file_reply, what)
                    if r[:3] != b"\x60\x04\x22" or len(r) < 12:   # an error is not the end of the file
                        raise G6Error(f"{name}: read error at {len(data)} ({r[:7].hex(' ')})")
                size = r[5] | r[6] << 7
                if not size:
                    break
                block = bytes(zoom_usb.unpack7(r[7:7 + size + (size + 6) // 7]))
                if len(block) != size or crc5(block)[:4] != r[-5:-1] or crc5(block)[4] != r[-1] & 0x0F:
                    raise G6Error(f"{name}: bad block at {len(data)}")
                data += block
            else:
                raise G6Error(f"{name} does not end")
        finally:                                              # always leave the file closed
            self.send(FILE_CLOSE)
            if self.wait(file_reply) is None:
                self.stuck = True
                raise Unresolved(f"no answer from the G6 (closing {name})")
        return data


def save(port, folder, log=print):
    r = Reader(port)
    model, version = r.identify()
    log(f"{port.name}: model {model.hex(' ')}, firmware {version}")
    folder.mkdir(parents=True, exist_ok=True)
    report = {"model": model.hex(" "), "firmware": version, "patches": []}
    with r:
        for n in range(PATCHES):
            data, crc_ok = r.patch(n)
            (folder / f"{n + 1:03d}.bin").write_bytes(data)              # exactly what the pedal sent
            item = {"n": n + 1, "crc_ok": crc_ok, "size": len(data)}
            try:
                p = Patch(data)
                size = int.from_bytes(data[4:8], "little")
                (folder / f"{n + 1:03d}.zptc").write_bytes(data[:size])
                item |= {"name": p.name, "effects": [f"{b.effect:08x}" for b in p.blocks],
                         "roundtrip": p.to_bytes() == data[:size]}
            except PatchError as e:
                item["error"] = str(e)
            report["patches"].append(item)
            if n % 40 == 39:
                log(f"{n + 1} patches")
        try:
            report["effects"] = r.effects()
        except G6Error as e:                          # the patches are kept anyway
            report["effects"], report["effects_error"] = [], str(e)
            log(f"effect list: {e}")
    (folder / "g6.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    ps = report["patches"]
    log(f"{len(ps)} patches: {sum(bool(p.get('roundtrip')) for p in ps)} rebuilt byte for byte, "
        f"{sum('error' in p for p in ps)} not understood, {sum(not p['crc_ok'] for p in ps)} with another CRC; "
        f"{len(report['effects'])} effects. Saved in {folder}")
    return report


def save_files(port, folder, names=(), log=print):
    r = Reader(port)
    model, version = r.identify()
    log(f"{port.name}: model {model.hex(' ')}, firmware {version}")
    folder.mkdir(parents=True, exist_ok=True)
    with r:
        installed = [e["file"] for e in r.effects()]
        (folder / "installed.txt").write_text("\n".join(installed), encoding="utf-8")
        if list(names) == ["all"]:
            names = installed
        wanted = names or [n for n in SAMPLES if n in installed] or installed[:3]
        for name in dict.fromkeys([FILE_LIST, *wanted]):
            data = r.file(name)
            if not data or name.endswith(".ZD2") and data[:4] != b"ZDLF":
                raise G6Error(f"{name}: not what was expected ({len(data)} bytes)")
            (folder / name).write_bytes(data)
            log(f"{name}: {len(data)} bytes")
    log(f"{len(installed)} effects installed. Saved in {folder}")


def save_patches(port, folder, log=print):
    """save(), for a backup: every patch has to be good."""
    if bad := [p["n"] for p in save(port, folder, log)["patches"] if not p["crc_ok"]]:
        raise G6Error(f"patches not read correctly: {bad}")


def save_all(port, folder, log=print):
    """Full backup. files.json is written last, only when every file was read: it marks the backup as complete."""
    save_patches(port, folder, log)
    r = Reader(port)
    sums = {}
    (folder / "files").mkdir(exist_ok=True)
    with r:
        sizes = r.files()
        log(f"{len(sizes)} files, {sum(sizes.values())} bytes; {r.free()} bytes free")
        for k, (name, size) in enumerate(sizes.items(), 1):
            data = r.file(name)
            if len(data) != size:
                raise G6Error(f"{name}: {len(data)} bytes, the directory says {size}")
            (folder / "files" / name).write_bytes(data)
            sums[name] = {"size": size, "sha256": hashlib.sha256(data).hexdigest()}
            if k % 20 == 0:
                log(f"{k} files")
    (folder / "files.json").write_text(json.dumps(sums, indent=1), encoding="utf-8")
    log(f"full backup in {folder}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder", nargs="?")
    ap.add_argument("--files", nargs="*", metavar="NAME")
    ap.add_argument("--all", action="store_true", help="full backup: patches and every file")
    args = ap.parse_args()
    folder = (Path(args.folder) if args.folder else
              Path.home() / "Documents" / "PedalForge" / "Backups" / f"{time.strftime('%Y%m%d-%H%M%S')}_G6")
    try:
        with zoom_usb.MidiPort("G6") as port:
            if args.all:
                save_all(port, folder)
            elif args.files is None:
                save(port, folder)
            else:
                save_files(port, folder, args.files)
    except (G6Error, zoom_usb.FlashError, ValueError) as e:
        sys.exit(f"ERROR: {e}")


if __name__ == "__main__":
    main()
