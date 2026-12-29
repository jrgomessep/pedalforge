"""Stores patches on a Zoom G6. WRITES TO THE PEDAL: 56 / 45 / 57, as in the "Verified" section of emapasq/zoom-g6-control (MIT, see
THIRD_PARTY.md) and as used on a real G6 (firmware 2.00). What is there goes to a backup first, and what was written is read back.

If the slot is the open one, the pedal also loads what was written (ARM code of 2.00)."""
import re
import time
import zipfile
from pathlib import Path

from g6_read import HEAD, OK, PATCHES, SIZE, G6Error, Reader, crc5, patch_request
from ptcf import Patch
from zoom_usb import pack7

BEGIN, END = b"\x56", b"\x57"


class NotStored(G6Error):
    """touched: whether something was sent to be written. backup: the file with the patches from before, or None.
    written: {number: bytes} of the ones that were stored and checked before the error."""

    def __init__(self, text, touched=False, backup=None, written=None):
        super().__init__(text)
        self.touched, self.backup, self.written = touched, backup, written or {}


def trimmed(data):
    """A patch without what the pedal leaves after its end."""
    return bytes(data[:int.from_bytes(data[4:8], "little")])


def write_request(n, data):
    """Stores data (SIZE bytes) in patch n (0..239)."""
    if len(data) != SIZE:
        raise ValueError(f"patch of {len(data)} bytes")
    return b"\x45" + patch_request(n)[1:] + bytes([SIZE & 0x7F, SIZE >> 7]) + bytes(pack7(data)) + crc5(data)


class Writer(Reader):
    """Reader that may also send one patch, given beforehand."""

    def __init__(self, port):
        super().__init__(port)
        self.allowed = ()

    def send(self, body):
        if bytes(body) in self.allowed:
            self.port.send(HEAD + body + b"\xF7")
        else:
            super().send(body)

    def write(self, n, data):
        request = write_request(n, data)
        self.allowed = (BEGIN, request, END)
        try:
            self.ask(BEGIN, lambda b: b == OK, "start of the writing", 3)
            try:
                self.ask(request, lambda b: b == OK, "the patch", 3)
            finally:                                          # never left open
                self.ask(END, lambda b: b == OK, "end of the writing", 3)
        finally:
            self.allowed = ()


def backup(folder, number, data):
    """Keeps a patch as a .zptc in the folder; returns the file. An existing one is never overwritten."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9 _-]", "", Patch(data).name).strip()
    stem = f"{time.strftime('%Y%m%d-%H%M%S')}_G6_{number:03d} {name}".rstrip()
    for k in range(1, 1000):
        path = folder / f"{stem}{f' ({k})' if k > 1 else ''}.zptc"
        try:
            with path.open("xb") as f:
                f.write(trimmed(data))
            return path
        except FileExistsError:
            continue
    raise OSError(f"no free name for {stem}")


def file_name(number, data):
    name = re.sub(r"[^A-Za-z0-9 _-]", "", Patch(data).name).strip()
    return f"{number:03d} {name}".rstrip() + ".zptc"


def pack(path, patches):
    """Many patches ({number: bytes}) in one .zip of .zptc files."""
    try:
        with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED) as z:
            for n, data in sorted(patches.items()):
                z.writestr(file_name(n, data), trimmed(data))
    except FileExistsError:
        raise
    except BaseException:
        Path(path).unlink(missing_ok=True)                    # half a backup is worse than none
        raise


def unpack(path):
    """{number: Patch} of a .zip made by pack(). Raises ValueError."""
    out = {}
    try:
        with zipfile.ZipFile(path) as z:
            for item in z.infolist():
                m = re.fullmatch(r"(\d{3})( .*)?\.zptc", item.filename)
                if not m or not 1 <= int(m[1]) <= PATCHES or int(m[1]) in out or item.file_size > SIZE:
                    raise ValueError(item.filename)
                out[int(m[1])] = Patch(z.read(item))
    except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError) as e:
        raise ValueError(str(e)) from e
    if not out:
        raise ValueError("no patches")
    return out


def backup_many(folder, patches):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for k in range(1, 1000):
        path = folder / f"{time.strftime('%Y%m%d-%H%M%S')}_G6_{len(patches)} patches{f' ({k})' if k > 1 else ''}.zip"
        try:
            pack(path, patches)
            return path
        except FileExistsError:
            continue
    raise OSError("no free name for the backup")


def store(port, numbers, change, folder, progress=lambda done, total: None):
    """Reads the patches `numbers` (1 to 240) and stores change({number: Patch}), which gives the ones to be written, each of them
    in numbers. Returns ({number: bytes as read back}, the backup file: a .zptc or, for several, a .zip). Raises NotStored.
    The pedal goes through PC Mode: changes to the open patch that are not in what is written are lost."""
    numbers = sorted(set(numbers))
    if not numbers or not 1 <= numbers[0] <= numbers[-1] <= PATCHES:
        raise ValueError(f"no patches {numbers}")
    written, touched, path = {}, False, None
    try:
        with Writer(port) as w:
            old = {}
            for n in numbers:
                old[n], good = w.patch(n - 1)
                if not good:
                    raise G6Error(f"patch {n} was not read correctly")
            new = {n: p.to_bytes() for n, p in change({n: Patch(data) for n, data in old.items()}).items()}
            for n, data in new.items():
                Patch(data)                                   # it can be read again
                if n not in old or len(data) > SIZE:
                    raise G6Error(f"patch {n} of {len(data)} bytes")
            before = {n: old[n] for n in new}
            path = backup_many(folder, before) if len(before) > 1 else backup(folder, *next(iter(before.items())))
            for n, data in new.items():
                touched = True
                w.write(n - 1, data.ljust(SIZE, b"\0"))
                back, good = w.patch(n - 1)
                if not good or trimmed(back) != data:
                    raise G6Error(f"patch {n}: what was read back is different")
                written[n] = data
                progress(len(written), len(new))
        return written, path
    except Exception as e:                                    # noqa: BLE001  (also the port's own errors and the disk's)
        raise NotStored(f"{type(e).__name__}: {e}", touched, path, written) from e


def read_all(port, progress=lambda done, total: None):
    """{number: bytes} of the 240 patches."""
    out = {}
    with Reader(port) as r:
        for n in range(PATCHES):
            data, good = r.patch(n)
            if not good:
                raise G6Error(f"patch {n + 1} was not read correctly")
            out[n + 1] = trimmed(data)
            progress(n + 1, PATCHES)
    return out
