"""Puts NAM LOADER and NAM LITE on a Zoom G6 with one of two declared DSP loads, and their captures, for the app's Firmware page.

read_state() only reads. install() writes, through g6_write, after checking again that every stored patch still fits. Each write
has a connection of its own: a real G6 twice stopped answering after the second write of a connection (cause not known).
The effects come ready in g6/nam (made by build_nam.py --reader|--lite --load full|small): no compiler is needed here.

The pedal adds up the declared loads of a patch's effects and wants less than 310 (ARM code of firmware 2.00, 0xC0B612BC).
loads.json has the load of every stock effect of firmware 2.00, from the files' INFO sections; FxLoop, Send, Return and the IRs
have no file and come from the code that registers them (0xC0AD5CEC). With them the fullest of a real G6's 240 patches is 309.95.
"""
import json
import math
import re
import shutil
import struct
import time
from dataclasses import dataclass, field, replace
from pathlib import Path

import g6_write
import nam_file
import zd2
import zoom_usb
from g6_read import FILE_LIST, PATCHES, G6Error, Reader, Unresolved, save_all, save_patches
from ptcf import EMPTY, SECOND_HALF, Patch, PatchError

HERE = Path(__file__).resolve().parent
LIMIT = 310
LOADS = {"full": 150.0, "small": 113.0}               # as in build_nam.py, where the tests on the pedal are described
EFFECTS = {"loader": ("PFREAD.ZD2", 0x04001004, "NAM LOADER"), "lite": ("PFLITE.ZD2", 0x04001005, "NAM LITE")}
IDS = {i: key for key, (_, i, _) in EFFECTS.items()}
STOCK = {int(k, 16): v for k, v in json.loads((HERE / "loads.json").read_text(encoding="utf-8")).items()}
IR_GROUP, IR_LOAD, LOOP_GROUP = 0x1B, 83.0, 0x1A


class Cancelled(G6Error):
    pass


class Blocked(G6Error):
    """Nothing was written. why: "firmware" (detail: its version), "fit" (Misfits), "used" ({effect: patch numbers}),
    "active" (the open patch's name), "room" (how many captures too many) or "captures" (they are not as the caller saw them)."""

    def __init__(self, why, detail):
        super().__init__(f"{why}: {detail}")
        self.why, self.detail = why, detail


@dataclass
class NamPatch:
    """A stored patch with NAM in it."""
    n: int                                            # 1 to 240
    name: str
    others: float | None                              # the load of its other effects; None: one of them is not known
    nams: dict                                        # {"loader": how many, "lite": how many}
    models: tuple = ()                                # the numbers of the captures it plays


@dataclass
class State:
    port: str
    version: str
    installed: dict = field(default_factory=dict)     # {"loader" / "lite": declared load}
    patches: list = field(default_factory=list)       # NamPatch
    files: dict = field(default_factory=dict)         # {"loader" / "lite": the .ZD2 on the pedal}
    captures: dict = field(default_factory=dict)      # {number: the file}
    free: int = field(default=0, compare=False)
    stored: list = field(default_factory=list, compare=False, repr=False)       # the patches, without their padding
    loads: dict = field(default_factory=dict, compare=False, repr=False)        # {effect id: declared load} of the others
    effects: set = field(default_factory=set, compare=False, repr=False)        # the ids in the pedal's list whose file it has

    def load_of(self, effect_id):
        """The declared load of an effect in a patch; None when it is not known."""
        if effect_id in IDS:
            return self.installed.get(IDS[effect_id])
        return IR_LOAD if effect_id >> 24 == IR_GROUP else self.loads.get(effect_id)

    def has_effect(self, effect_id):
        """Whether the pedal offers this effect. The IRs, FxLoop, Send and Return are in the firmware, not in files."""
        if effect_id in IDS:
            return IDS[effect_id] in self.installed
        return effect_id >> 24 in (IR_GROUP, LOOP_GROUP) or effect_id in self.effects

    def put(self, n, data):
        """Patch n (1 to 240) was stored again."""
        self.stored[n - 1] = valid(data)
        self.patches = [p for p in self.patches if p.n != n]
        if p := nam_patch(n, Patch(data), self.load_of):
            self.patches = sorted([*self.patches, p], key=lambda p: p.n)

    @property
    def option(self):
        """The key of LOADS that all the installed effects have, or None (nothing installed, or a mix)."""
        found = {next((k for k, v in LOADS.items() if v == load), None) for load in self.installed.values()}
        return found.pop() if len(found) == 1 else None

    def has(self, key, option):
        """Whether the pedal already has this very file."""
        return self.files.get(key) == effect_file(key, option)

    def plays(self, number):
        """The stored patches that play this capture."""
        return [p for p in self.patches if number in p.models]

    def is_done(self, keys, option):
        return set(self.installed) == set(keys) and all(self.has(k, option) for k in keys)


@dataclass
class Misfit:
    n: int
    name: str
    before: int | None                                # DSP use in percent, now and with the new option; None: not known
    after: int | None


def percent(load):
    """As the pedal shows it, but never a patch that does not fit as 99% nor one that fits as 100%."""
    return math.ceil(100 * load / LIMIT) if load >= LIMIT else int(100 * load / LIMIT)


def effect_file(key, option):
    return (HERE / "nam" / option / EFFECTS[key][0]).read_bytes()


def picture(key):
    return (HERE / "nam" / g6_write.picture_name(EFFECTS[key][0])).read_bytes()


def declared_load(data):
    """The load in a .ZD2. Not through Zd2.parse: some stock files have a wrong checksum."""
    at = zd2.HEADER
    while data[:4] == b"ZDLF" and at + 28 <= len(data):
        if data[at:at + 4] == b"INFO":
            return struct.unpack_from("<f", data, at + 24)[0]
        at += 8 + int.from_bytes(data[at + 4:at + 8], "little")
    return None


def misfits(state, option, keys=tuple(EFFECTS)):
    """The patches that would not fit, or may not, with the NAM effects in keys declaring that option's load. A patch whose NAM
    effects keep the load they have is not one of them, whatever else it has: nothing changes for it."""
    def total(p, loads):
        if p.others is None or any(k not in loads for k in p.nams):
            return None
        return p.others + sum(n * loads[k] for k, n in p.nams.items())
    now, new = state.installed, {**state.installed, **{k: LOADS[option] for k in keys}}
    out = []
    for p in state.patches:
        if all(now.get(k) == new.get(k) for k in p.nams):
            continue
        before, after = total(p, now), total(p, new)
        if after is None or after >= LIMIT:
            out.append(Misfit(p.n, p.name, *(None if v is None else percent(v) for v in (before, after))))
    return out


def left_out(state, keys):
    """{effect: [patch numbers]} of the installed effects not in keys that a stored patch uses: they cannot go."""
    used = {k: [p.n for p in state.patches if k in p.nams] for k in state.installed if k not in keys}
    return {k: ns for k, ns in used.items() if ns}


def room_left(state, keys, option, changes=None):
    """How many more captures fit after the effects in keys and the changes ({number: file, or None to remove}) are in."""
    free, changes = state.free - g6_write.SPARE, changes or {}
    for key in keys:
        if not state.has(key, option):
            free -= g6_write.room(len(effect_file(key, option)))
            free += g6_write.room(len(state.files[key])) if key in state.files else -g6_write.room(len(picture(key)))
    there = set(state.captures)
    after = there - {n for n, data in changes.items() if data is None} | {n for n, data in changes.items() if data is not None}
    one = g6_write.room(nam_file.SIZE)
    return min(free // one - len(after) + len(there), nam_file.MAX_SLOT - len(after))


def _version(r):
    _, version = r.identify()
    if version != g6_write.FIRMWARE:
        raise Blocked("firmware", version)
    return version


def nam_patch(n, patch, load_of):
    """The NamPatch of a stored patch; None when it has no NAM."""
    ids = [b.effect for b in patch.blocks if b.effect not in (EMPTY, SECOND_HALF)]
    nams = {k: ids.count(i) for i, k in IDS.items() if i in ids}
    if not nams:
        return None
    others = [load_of(i) for i in ids if i not in IDS]
    return NamPatch(n, patch.name, None if None in others else sum(others), nams,
                    tuple(sorted({b.param(0) for b in patch.blocks if b.effect in IDS} - {0})))


def read_state(port, progress=lambda done, total: None):
    """What is on the pedal. Only reads. progress() is called between files and patches, and may raise to stop."""
    r = Reader(port)
    state = State(port.name, _version(r))
    with r:
        files, state.free = r.files(), r.free()
        for name in sorted(n for n in files if nam_file.slot_of(n)):
            progress(0, PATCHES)
            state.captures[nam_file.slot_of(name)] = r.file(name)
        listed = g6_write.entries(g6_write.list_rows(r.file(FILE_LIST)))
        for key, (name, effect_id, _) in EFFECTS.items():
            if name in files and listed.get(name) == effect_id:
                state.files[key] = r.file(name)
                state.installed[key] = zd2.Zd2.parse(state.files[key]).load
        by_id, loads = {i: n for n, i in listed.items()}, dict(STOCK)
        state.effects = {i for n, i in listed.items() if n in files}

        def load_of(i):
            if i >> 24 == IR_GROUP:
                return IR_LOAD
            if i not in loads:                        # added with Guitar Lab, or one of our test effects
                name = by_id.get(i)
                loads[i] = declared_load(r.file(name)) if name in files else None
            return loads[i]
        for n in range(PATCHES):
            data, crc_ok = r.patch(n)
            try:
                patch = Patch(data) if crc_ok else None
            except PatchError:
                patch = None
            if patch is None:
                raise G6Error(f"patch {n + 1} was not read correctly")
            state.stored.append(valid(data))
            if p := nam_patch(n + 1, patch, load_of):
                state.patches.append(p)
            progress(n + 1, PATCHES)
    state.loads = loads
    return state


def check(state, keys, option, changes=None):
    """Raises Blocked when the stored patches or the free space do not allow this choice."""
    if not keys:
        raise ValueError("no effect chosen")
    if used := left_out(state, keys):
        raise Blocked("used", used)
    if bad := misfits(state, option, keys):
        raise Blocked("fit", bad)
    if (left := room_left(state, keys, option, changes)) < 0 and left < room_left(state, (), option):
        raise Blocked("room", -left)


def valid(data):
    """A patch without what the pedal leaves after its end."""
    return data[:int.from_bytes(data[4:8], "little")]


def new_folder(root):
    stamp = time.strftime("%Y%m%d-%H%M%S")
    while (folder := root / f"{stamp}_G6").exists():
        stamp += "b"                                  # comes after the first one when sorted
    return folder


def find_backup(port, root, stored, progress=lambda text: None, cancelled=lambda: False):
    """The folder of a full backup with every file of this pedal and the patches in stored: a recent one, or a new one. Reading
    all the files takes about 2 minutes: when a recent backup has them, the new one copies them and only reads the patches."""
    names = [f(name) for name, *_ in EFFECTS.values() for f in (str, g6_write.picture_name)]
    root, files = Path(root), None
    for folder in sorted((p.parent for p in root.glob("*_G6/files.json")), reverse=True)[:3]:
        try:
            saved = g6_write.load_backup(folder)
            with Reader(port) as r:
                g6_write.survey(r, saved, names)
            if [valid((folder / f"{n + 1:03d}.bin").read_bytes()) for n in range(PATCHES)] == stored:
                return folder
            files = files or folder / "files"
        except Unresolved:                            # a file may be open on the pedal: nothing more can be read
            raise
        except (G6Error, OSError):                    # damaged, or files added to the pedal since then
            continue

    def log(text):
        if cancelled():
            raise Cancelled("cancelled")
        progress(text)
    folder = new_folder(root)
    log("")
    try:
        if files:
            save_patches(port, folder, log)
            shutil.copytree(files, folder / "files")
            shutil.copyfile(files.parent / "files.json", folder / "files.json")       # last: it marks a complete backup
        else:
            save_all(port, folder, log)
    except BaseException:                             # an unfinished backup is of no use
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return folder


def keep_captures(folder, state, numbers):
    """Copies to the backup the captures about to go: the pedal may have the only copy."""
    folder = Path(folder) / "captures"
    for n in numbers:
        data = state.captures[n]
        try:
            title = re.sub(r"[^A-Za-z0-9 _-]", "", nam_file.parse(data)[0]).strip()
        except nam_file.NamFileError:
            title = "damaged"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{time.strftime('%Y%m%d-%H%M%S')} {nam_file.file_name(n)[:-4]} {title}.ZD2"
        path.write_bytes(data)


def write_checked(connect, write, tries=3):
    """write(port) in a connection of its own. When only the pedal's answers after it are missing, asks again in new ones."""
    try:
        with connect() as port:
            return write(port)
    except g6_write.Unchecked as e:
        missing = e
    for _ in range(tries):
        time.sleep(2)
        try:
            with connect() as port, Reader(port) as r:
                shown = [e["file"] for e in r.effects()]
        except (G6Error, zoom_usb.FlashError):
            continue
        if missing.good(shown):
            return True
        break
    raise missing


def install(connect, keys, option, backups, stage=lambda name: None, progress=lambda done, total: None, log=lambda text: None,
            cancelled=lambda: False, changes=None, seen=None):
    """Leaves on the pedal the effects in keys, with that option's load, and takes off the other one. Returns the new State.

    connect() gives a new connection, to use in a "with". changes: {capture number: file, or None to remove it}. seen: the State
    the user chose from; if the captures, or the patches that play the ones to change, are not the same now, nothing is written.
    stage("check" / "backup" / "write") says what starts. cancelled() counts only until "write"."""
    changes = dict(changes or {})
    stage("check")
    with connect() as port:
        state = read_state(port, progress)
        if seen and (seen.captures != state.captures or any(
                [p.n for p in seen.plays(n)] != [p.n for p in state.plays(n)] for n in changes)):
            raise Blocked("captures", sorted(changes))
        check(state, keys, option, changes)
        # replacing the file of an effect that is playing, or its capture, was never tried
        active = Reader(port).active()
        if any(b.effect in IDS for b in active.blocks):
            raise Blocked("active", active.name)
        stage("backup")
        backup = find_backup(port, backups, state.stored, log, cancelled)
    if cancelled():
        raise Cancelled("cancelled")
    keep_captures(backup, state, [n for n in changes if n in state.captures])
    stage("write")
    installed, files, captures = dict(state.installed), dict(state.files), dict(state.captures)
    # the captures first: the ones that go make room for the effects
    if changes:
        named = {nam_file.file_name(n): data for n, data in changes.items()}
        write_checked(connect, lambda port: g6_write.change_captures(port, named, backup, True, log, progress))
        captures = {n: d for n, d in sorted({**captures, **changes}.items()) if d is not None}
    for key in [k for k in keys if not state.has(k, option)]:
        files[key] = effect_file(key, option)
        write_checked(connect, lambda port, key=key: g6_write.change(port, EFFECTS[key][0], backup, files[key], True, log,
                                                                     picture(key), in_patches=True))
        installed[key] = LOADS[option]
    for key in [k for k in installed if k not in keys]:
        write_checked(connect, lambda port, key=key: g6_write.change(port, EFFECTS[key][0], backup, None, True, log))
        del installed[key], files[key]
    return replace(state, installed=installed, files=files, captures=captures,      # free: an estimate until the next reading
                   free=g6_write.SPARE + room_left(state, keys, option, changes) * g6_write.room(nam_file.SIZE))
