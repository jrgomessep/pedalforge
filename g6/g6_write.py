#!/usr/bin/env python3
"""Installs or removes one of our own effects (.ZD2) on a Zoom G6 over USB. WRITES TO THE PEDAL (only with --write).

    python g6/g6_read.py --all                              full backup, needed first
    python g6/g6_write.py install PFPASS.ZD2 --backup DIR   checks everything, writes nothing
    python g6/g6_write.py install PFPASS.ZD2 --backup DIR --write
    python g6/g6_write.py remove PFPASS.ZD2 --backup DIR --write
    python g6/g6_write.py captures                          lists the captures of NAM LOADER; only reads

A capture for NAM LOADER (PNAM01.ZD2 .. PNAM99.ZD2, from build_nam.py --slot) goes in and out the same way, but it is not an
effect: the effect list is not touched.
A .ZIC with the same name next to the .ZD2 is its picture in the chain view: it is installed and removed with it.
Stock files are never touched, except the effect list FLST_SEQ.ZT2. Close Guitar Lab, and do not unplug or turn
off the pedal while it writes. Never save a patch with an effect still being tested: the pedal loads the last
patch when it turns on, and an effect that crashes could keep it from starting.

From the ARM code of firmware 2.00 (addresses in the plan), not yet confirmed on a real G6:
  60 24 <name>                    deletes
  60 20 01 <9 zeros> <name>       creates and locks; an existing name is refused (-7), never overwritten
  60 23 <5 ignored> <size> <data packed 8->7> <CRC>   appends up to 4096 bytes; a full disk (-4) also closes and
                                  deletes the file, so it must not be closed again
  60 21                           closes; only now is the file recorded, so an interrupted one does not exist
  60 09                           reads every effect again; answers 60 05 00 when done
A .ZD2 that is not in FLST_SEQ.ZT2 is ignored. If the list itself is missing the pedal makes a new one, by id.
"""
import argparse
import hashlib
import json
import re
import signal
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "loader")]
import nam_file                                               # noqa: E402
import zd2                                                    # noqa: E402
import zic                                                    # noqa: E402
import zoom_usb                                               # noqa: E402
from g6_read import (FILE_CLOSE, FILE_LIST, FILE_STATUS, HEAD, NOT_FOUND, PATCHES, G6Error, Reader,   # noqa: E402
                     crc5, file_reply, file_request, is_read, number, result)
from ptcf import Patch                                        # noqa: E402

FIRMWARE = "2.00"                 # the only one whose code was read
RELOAD = b"\x60\x09"
BLOCK = 512
FULL = -4
SPARE = 100 * 1024                # bytes that must stay free
CLUSTER = 4090                    # a file takes whole blocks of this many bytes: how the free space moved on a real G6
ROW, MAX_ROWS = 26, 0x310         # FLST_SEQ.ZT2
OPEN, CLOSE = b">>>", b"<<<"
ERRORS = {-1: "general error", -2: "bad request", -3: "flash write error", FULL: "storage full",
          NOT_FOUND: "no such file", -7: "the file already exists", -100: "CRC error", -101: "block too big"}


class Unresolved(G6Error):
    """The pedal's state could not be confirmed."""


class Unchecked(Unresolved):
    """The files were written and read back; only the pedal's answers after that are missing.

    good(effects): whether the list the pedal shows later is the right one. A real G6 twice stopped answering that request after
    the second write of a connection, and answered at once in a new connection, where the caller can ask again."""

    def __init__(self, text, good=lambda shown: True):
        super().__init__(text)
        self.good = good


def error(code):
    return f"{ERRORS.get(code, 'error')} ({code})"


def room(*sizes):
    """Bytes that files of these sizes take in the storage."""
    return sum(-(-n // CLUSTER) * CLUSTER for n in sizes)


def picture_name(name):
    return name.rsplit(".", 1)[0] + ".ZIC"


def ours(effect_id):
    """Ids kept for our effects; no stock effect of the G6 has one."""
    return 0x1000 <= effect_id & 0xFFFF < 0x2000


# ---- FLST_SEQ.ZT2 ------------------------------------------------------------------------------------------

def list_rows(data):
    """The 26-byte rows of the effect list, after checking its structure."""
    if not data or len(data) % ROW or len(data) // ROW > MAX_ROWS:
        raise G6Error(f"effect list of {len(data)} bytes")
    rows = [bytes(data[k:k + ROW]) for k in range(0, len(data), ROW)]
    group, seen, names, ended = None, set(), set(), False
    for k, r in enumerate(rows):
        if not any(r):
            ended = True
            continue
        mark, bad = r[:3], ended
        if mark in (OPEN, CLOSE):
            bad |= r[3] != 0 or any(r[5:]) or (group is None) != (mark == OPEN)
            bad |= r[4] in seen if mark == OPEN else r[4] != group
            group = r[4] if mark == OPEN else None
            seen.add(r[4])
        else:
            bad |= group is None or r[22] != group or row_name(r) in names
            names.add(row_name(r))
        if bad:
            raise G6Error(f"effect list: row {k} is not understood")
    if group is not None:
        raise G6Error("effect list: the last group does not end")
    return rows


def row_name(row):
    return row[:13].split(b"\0")[0].decode("latin-1")


def entries(rows):
    """{file: id}"""
    return {row_name(r): int.from_bytes(r[19:23], "little") for r in rows if any(r) and r[:3] not in (OPEN, CLOSE)}


def with_effect(data, name, version, effect_id):
    """The list with one more effect, last in its group. Same size: a blank row at the end makes room."""
    rows = list_rows(data)
    if name in entries(rows) or effect_id in entries(rows).values():
        raise G6Error(f"{name} or its id is already in the effect list")
    end = CLOSE + bytes([0, effect_id >> 24]) + bytes(ROW - 5)
    if end not in rows:
        raise G6Error(f"the effect list has no group {effect_id >> 24}")
    if any(rows[-1]):
        raise G6Error("the effect list is full")
    row = (name.encode("ascii").ljust(13, b"\0") + version.encode("ascii") + b"\0\1"
           + effect_id.to_bytes(4, "little") + bytes(3))
    rows.insert(rows.index(end), row)
    new = b"".join(rows[:-1])
    list_rows(new)
    return new


def without_effect(data, name):
    rows = list_rows(data)
    new = b"".join([r for r in rows if r[:3] in (OPEN, CLOSE) or row_name(r) != name]).ljust(len(data), b"\0")
    list_rows(new)
    return new


# ---- the pedal ---------------------------------------------------------------------------------------------

class Writer(Reader):
    """Reader plus the write requests, only for the effect list, the one effect given and its picture."""

    def __init__(self, port, name):
        super().__init__(port)
        file_request(name)                                    # raises on a bad name
        if not re.fullmatch(r"[A-Z0-9_\-]{1,8}\.ZD2", name):
            raise ValueError(f"not an effect file name: {name!r}")
        self.name, self.writable = name, (name, picture_name(name), FILE_LIST)
        self.stuck = False                                    # the lock may still be taken: another open would hang

    def send(self, body):
        body = bytes(body)
        allowed = [RELOAD] + [f(n) for n in self.writable for f in (self.delete_request, self.create_request)]
        if is_read(body):
            super().send(body)
        elif body in allowed or body[:7] == b"\x60\x23\x40\0\0\0\0":
            self.port.send(HEAD + body + b"\xF7")
        else:
            raise G6Error(f"refused: {body[:16].hex(' ')}")

    @staticmethod
    def delete_request(name):
        return b"\x60\x24" + name.encode("ascii") + b"\0"

    @staticmethod
    def create_request(name):
        return b"\x60\x20\x01" + bytes(9) + name.encode("ascii") + b"\0"

    @staticmethod
    def block_request(block):
        size = bytes(len(block) >> 7 * k & 0x7F for k in range(5))
        return b"\x60\x23\x40\0\0\0\0" + size + zoom_usb.pack7(block) + crc5(block)

    def settle(self, quiet=0.3, limit=3):
        """Drops late answers, so that none is taken for the answer to the next request."""
        end = time.monotonic() + limit
        while self.port.recv(quiet) and time.monotonic() < end:
            pass

    def delete(self, name):
        """False when there was no such file."""
        r = self.ask(self.delete_request(name), lambda b: b[:2] == b"\x60\x03", f"deleting {name}", 10)
        if result(r) not in (0, NOT_FOUND):
            raise G6Error(f"deleting {name}: {error(result(r))}")
        return result(r) == 0

    def create(self, name):
        self.send(self.create_request(name))
        r = self.wait(file_reply, 10)
        if r is None:                                         # was it opened? the status request answers that
            self.send(FILE_STATUS)
            r = self.wait(file_reply, 5)
            if r is None:
                self.stuck = True
                raise Unresolved(f"no answer from the G6 when creating {name}")
            if r[:2] == b"\x60\x03" and result(r) == 0:
                return
        if r[:3] != b"\x60\x04\x20":
            raise G6Error(f"creating {name}: {error(result(r))}")

    def close(self, name):
        """Once per create, never twice: a second close would release a lock that is not ours."""
        self.send(FILE_CLOSE)
        r = self.wait(lambda b: b[:2] == b"\x60\x03", 15)
        if r is None:
            self.stuck = True
            raise Unresolved(f"no answer from the G6 when closing {name}")
        return result(r)

    def upload(self, name, data):
        """Creates a file and reads it back. When it fails, nothing of it is left on the pedal."""
        self.settle(0)
        self.create(name)
        opened = True
        try:
            for at in range(0, len(data), BLOCK):
                block = data[at:at + BLOCK]
                r = self.ask(self.block_request(block), file_reply, f"writing {name} at {at}", 10)
                if r[:2] == b"\x60\x03":
                    opened = result(r) != FULL
                    raise G6Error(f"writing {name} at {at}: {error(result(r))}")
                if r[:3] != b"\x60\x04\x23" or number(r[7:12]) != len(block):
                    raise G6Error(f"writing {name} at {at}: unexpected answer {r[:12].hex(' ')}")
            opened = False
            if code := self.close(name):
                raise G6Error(f"closing {name}: {error(code)}")
            if self.file(name) != data:
                raise G6Error(f"{name}: what was read back is different")
        except Unresolved:
            raise
        except G6Error:
            self.settle()
            if opened:
                self.close(name)
            self.delete(name)
            raise

    def replace_list(self, new, log):
        """Rewrites the effect list. The old one has to go first: the pedal has no rename and does not overwrite."""
        for left in (2, 1, 0):
            try:
                self.delete(FILE_LIST)
                self.upload(FILE_LIST, new)
                return
            except Unresolved:
                raise
            except G6Error as e:
                log(f"effect list: {e}")
                self.settle()
                if not left:
                    raise

    def reload(self):
        self.settle(0)
        self.ask(RELOAD, lambda b: b == b"\x60\x05\0", "reading the effects again", 120)

    def shown(self):
        """The effects the pedal lists after a reload. Only reads, so it can ask again: a real G6 once left the first request
        without an answer in time, and answered normally later."""
        for left in (4, 3, 2, 1, 0):
            try:
                return [e["file"] for e in self.effects()]
            except G6Error:
                if not left:
                    raise
                time.sleep(1)
                self.settle()


# ---- install / remove --------------------------------------------------------------------------------------

def load_backup(folder):
    """{file: size} of a full backup (g6_read.py --all), after checking that its files are intact."""
    folder = Path(folder)
    try:
        files = json.loads((folder / "files.json").read_text(encoding="utf-8"))
        patches = json.loads((folder / "g6.json").read_text(encoding="utf-8"))["patches"]
        good = len(patches) == PATCHES and FILE_LIST in files and all(
            hashlib.sha256((folder / "files" / n).read_bytes()).hexdigest() == f["sha256"] for n, f in files.items())
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise G6Error(f"{folder} is not a full backup (g6_read.py --all): {e}") from None
    if not good:
        raise G6Error(f"the backup in {folder} is incomplete or damaged")
    return {n: f["size"] for n, f in files.items()}


def patches_using(r, effect_id):
    out = []
    for n in range(PATCHES):
        data, crc_ok = r.patch(n)
        if not crc_ok:
            raise G6Error(f"patch {n + 1} was not read correctly")
        if any(b.effect == effect_id for b in Patch(data).blocks):
            out.append(n + 1)
    return out


@contextmanager
def no_interrupt():
    """Ctrl+C waits: stopping half way is worse than finishing."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    old = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, old)


def survey(r, saved, known=()):
    """(files, effect list, {file: id} of the list, our effects in it). Raises if a file that is not ours is not in the backup."""
    files, old = r.files(), r.file(FILE_LIST)
    listed = entries(list_rows(old))
    mine = {n for n, i in listed.items() if ours(i)}
    known = set(known) | mine | {picture_name(n) for n in mine}
    if lost := [n for n, size in files.items() if n not in known and not nam_file.slot_of(n) and saved.get(n) != size]:
        raise G6Error(f"not in the backup, make a new one: {', '.join(lost[:5])}")
    return files, old, listed, mine


def check_firmware(r):
    _, version = r.identify()
    if version != FIRMWARE:
        raise G6Error(f"firmware {version}: only {FIRMWARE} is known")


def change_captures(port, changes, backup, write=False, log=print, progress=lambda done, total: None):
    """changes: {file name: data, or None to remove it}. Installs captures for NAM LOADER (or new ones with the same number) and
    removes others, with one reload at the end. The removals go first, to make room."""
    for name, data in changes.items():
        if nam_file.slot_of(name) is None:
            raise G6Error(f"{name} is not the name of a capture file")
        if data is not None:
            nam_file.parse(data)
    if not changes:
        raise ValueError("nothing to change")
    r = Writer(port, next(iter(changes)))
    r.writable = tuple(changes)                               # never the effect list
    saved = load_backup(backup)
    check_firmware(r)
    with r:
        files, *_ = survey(r, saved)
        for name, data in changes.items():
            if name in files and r.file(name)[:4] != nam_file.MAGIC:
                raise G6Error(f"{name} on the pedal is not a capture")
            if data is None and name not in files:
                raise G6Error(f"{name} is not on the pedal")
        new = room(*(len(d) for d in changes.values() if d is not None))
        need = new - room(*(files[n] for n in changes if n in files)) + SPARE
        if new and (free := r.free()) < need:
            raise G6Error(f"{free} bytes free on the pedal, {need} needed")
        todo = sorted(changes, key=lambda n: (changes[n] is not None, n))
        for name in todo:
            data = changes[name]
            log(f"{name}: {f'install {nam_file.parse(data)[0]!r}' if data else 'remove'}"
                f"{' (replaces the one there)' if data and name in files else ''}")
        if not write:
            log("checks OK, nothing written (use --write)")
            return False
        before = [e["file"] for e in r.effects()]
        log("writing: do not unplug or turn off the pedal")
        with no_interrupt():
            try:
                for k, name in enumerate(todo):
                    progress(k, len(todo))
                    if name in files:
                        r.delete(name)
                    if changes[name] is not None:
                        r.upload(name, changes[name])
                        log(f"{name} written and read back")
            except (G6Error, zoom_usb.FlashError) as e:
                raise Unresolved(f"{e}\nThe effect list was not touched. A file that was not closed is not recorded. Wait a "
                                 "minute, turn the pedal off and on, and run this program again without --write.") from e
            after = reloaded(r, lambda shown: shown == before)
        if after != before:
            raise G6Error("the pedal's effects are not the same as before: turn it off and on and look")
    log("done")
    return True


def change_capture(port, name, backup, data=None, write=False, log=print):
    """One capture: installs it, or removes it when data is None."""
    return change_captures(port, {name: data}, backup, write, log)


def reloaded(r, good):
    """Makes the pedal read its effects again. Returns the list it shows then."""
    try:
        r.reload()
        return r.shown()
    except (G6Error, zoom_usb.FlashError) as e:
        raise Unchecked(f"{e}\nThe files are written and were read back. Wait a minute, then turn the pedal off and on.", good) from e


def captures(port):
    """[(number, name)] of the captures on the pedal. Only reads."""
    out = []
    with Reader(port) as r:
        for name in sorted(n for n in r.files() if nam_file.slot_of(n)):
            try:
                title = nam_file.parse(r.file(name))[0]
            except nam_file.NamFileError as e:
                title = f"({e})"
            out.append((nam_file.slot_of(name), title))
    return out


def change(port, name, backup, data=None, write=False, log=print, picture=None, in_patches=False):
    """Installs data as `name` (a new file, or a new build of one of ours), or removes it when data is None.
    picture: its .ZIC; None leaves the one on the pedal, and removing the effect removes it.
    in_patches: a new build with the same id may replace one that stored patches use (they point to the id). The caller has
    checked that those patches still fit in the DSP and that the open patch is not one of them."""
    if nam_file.slot_of(name):
        raise G6Error(f"{name} is a name kept for captures")
    r, pic = Writer(port, name), picture_name(name)
    saved = load_backup(backup)
    z = None
    if data is not None:
        z, _ = zd2.check(data)
        if not ours(z.id):
            raise G6Error(f"id {z.id:08x} is not one of ours")
    if picture is not None and z is not None:
        width = zic.WIDE if z.header[0x58] == 2 else zic.WIDTH
        if zic.decode(picture)[:2] != (width, zic.HEIGHT):
            raise G6Error(f"the picture must be {width} x {zic.HEIGHT}")
    if pic in saved and name not in saved:
        raise G6Error(f"{pic} is a stock picture")
    check_firmware(r)
    with r:
        # everything up to "writing" only reads
        files, old, listed, mine = survey(r, saved, (name, pic))
        if name in files:
            current = r.file(name)
            if not ours(zd2.Zd2.parse(current).id):
                raise G6Error(f"{name} is not one of our effects")
        if name in listed and name not in mine:
            raise G6Error(f"{name} is a stock effect")
        if z is None and name not in files and name not in listed:
            raise G6Error(f"{name} is not on the pedal")
        new = without_effect(old, name)
        if z:
            new = with_effect(new, name, z.header[0x59:0x5D].decode("ascii"), z.id)
            there = [files[n] for n in (name, pic if picture else None) if n in files]      # they go first
            need, free = room(len(data), len(picture or b"")) - room(*there) + SPARE, r.free()
            if free < need:
                raise G6Error(f"{free} bytes free on the pedal, {need} needed")
        ids = {i for i in (z and z.id, listed.get(name), name in files and zd2.Zd2.parse(current).id) if i}
        for i in ids - ({z.id} if in_patches and z else set()):
            if used := patches_using(r, i):
                raise G6Error(f"stored patches use this effect, take it out of them first: {used}")
        log(f"{name}: {'install, ' + str(len(data)) + ' bytes' if z else 'remove'}"
            f"{' (replaces the one there)' if z and name in files else ''}{'; with picture' if z and picture else ''}; effect list "
            f"{'changes' if new != old else 'stays'}")
        if not write:
            log("checks OK, nothing written (use --write)")
            return False
        if name in files:
            log("the patch in use now cannot be checked: it must not have this effect")
        log("writing: do not unplug or turn off the pedal")
        with no_interrupt():
            try:
                if z:
                    r.delete(name)
                    r.upload(name, data)
                    log(f"{name} written and read back")
                    if picture:
                        r.delete(pic)
                        r.upload(pic, picture)
                        log(f"{pic} written and read back")
                if new != old:
                    r.replace_list(new, log)
                    log("effect list written and read back")
                if not z:
                    r.delete(name)
                    r.delete(pic)
            except (G6Error, zoom_usb.FlashError) as e:
                raise Unresolved(f"{e}\n{state(r, old)}") from e
            shown = name in reloaded(r, lambda effects: (name in effects) == bool(z))
        if shown != bool(z):
            raise G6Error(f"{name} is {'not ' if z else 'still '}in the pedal's effect list: turn it off and on and look")
    log("done. " + ("Try it in a patch and do NOT save that patch (auto save off)." if z else "The effect is gone."))
    return True


def state(r, old):
    """After a failure: what can be said about the effect list."""
    try:
        if r.stuck:
            raise G6Error("a file may still be open")
        r.settle()
        now = r.file(FILE_LIST)
        list_rows(now)
        return "The effect list on the pedal is " + ("unchanged." if now == old else "valid, with the change.")
    except (G6Error, zoom_usb.FlashError) as e:
        return (f"The effect list could not be checked ({e}). A file that was not closed is not recorded, and the "
                "firmware code makes a new list when it is missing at power on (neither was tested). Wait a minute, "
                "turn the pedal off and on, and run this program again without --write.")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("action", choices=("install", "remove", "captures"))
    ap.add_argument("file", type=Path, nargs="?", help="the .ZD2 (its name is the name on the pedal)")
    ap.add_argument("--backup", type=Path, help="folder made by g6_read.py --all")
    ap.add_argument("--write", action="store_true", help="really write; without it only the checks run")
    a = ap.parse_args()
    if a.action != "captures" and not (a.file and a.backup):
        ap.error("a file and --backup are needed")
    try:
        if a.action == "captures":
            with zoom_usb.MidiPort("G6") as port:
                print("\n".join(f"{n:2d}  {title}" for n, title in captures(port)) or "no captures on the pedal")
            return
        name = a.file.name.upper()
        data = a.file.read_bytes() if a.action == "install" else None
        picture = a.file.with_suffix(".ZIC")
        picture = picture.read_bytes() if data is not None and picture.exists() else None
        with zoom_usb.MidiPort("G6") as port:
            if nam_file.slot_of(name):
                change_capture(port, name, a.backup, data, a.write)
            else:
                change(port, name, a.backup, data, a.write, picture=picture)
    except (OSError, G6Error, zoom_usb.FlashError, ValueError) as e:
        sys.exit(f"ERROR: {e}")


if __name__ == "__main__":
    main()
