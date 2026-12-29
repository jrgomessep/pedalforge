"""Puts NAM LOADER and NAM LITE on a Zoom G6 with one of two declared DSP loads, for the app's Firmware page.

read_state() only reads. install() writes, through g6_write.change(), after checking again that every stored patch still fits.
The effects come ready in g6/nam (made by build_nam.py --reader|--lite --load full|small): no compiler is needed here.

The pedal adds up the declared loads of a patch's effects and wants less than 310 (ARM code of firmware 2.00, 0xC0B612BC).
loads.json has the load of every stock effect of firmware 2.00, from the files' INFO sections; FxLoop, Send, Return and the IRs
have no file and come from the code that registers them (0xC0AD5CEC). With them the fullest of a real G6's 240 patches is 309.95.
"""
import json
import math
import shutil
import struct
import time
from dataclasses import dataclass, field, replace
from pathlib import Path

import g6_write
import zd2
from g6_read import FILE_LIST, PATCHES, G6Error, Reader, save_all
from ptcf import EMPTY, SECOND_HALF, Patch, PatchError

HERE = Path(__file__).resolve().parent
LIMIT = 310
LOADS = {"full": 150.0, "small": 113.0}               # as in build_nam.py, where the tests on the pedal are described
EFFECTS = {"loader": ("PFREAD.ZD2", 0x04001004, "NAM LOADER"), "lite": ("PFLITE.ZD2", 0x04001005, "NAM LITE")}
IDS = {i: key for key, (_, i, _) in EFFECTS.items()}
STOCK = {int(k, 16): v for k, v in json.loads((HERE / "loads.json").read_text(encoding="utf-8")).items()}
IR_GROUP, IR_LOAD = 0x1B, 83.0


class Cancelled(G6Error):
    pass


class Blocked(G6Error):
    """Nothing was written. why: "firmware" (detail: its version), "fit" (Misfits), "used" ({effect: patch numbers}) or
    "active" (the open patch's name)."""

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


@dataclass
class State:
    port: str
    version: str
    installed: dict = field(default_factory=dict)     # {"loader" / "lite": declared load}
    patches: list = field(default_factory=list)       # NamPatch
    files: dict = field(default_factory=dict)         # {"loader" / "lite": the .ZD2 on the pedal}

    @property
    def option(self):
        """The key of LOADS that all the installed effects have, or None (nothing installed, or a mix)."""
        found = {next((k for k, v in LOADS.items() if v == load), None) for load in self.installed.values()}
        return found.pop() if len(found) == 1 else None

    def has(self, key, option):
        """Whether the pedal already has this very file."""
        return self.files.get(key) == effect_file(key, option)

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
    """The patches that would not fit with the NAM effects in keys declaring that option's load."""
    def total(p, loads):
        if p.others is None or any(k not in loads for k in p.nams):
            return None
        return p.others + sum(n * loads[k] for k, n in p.nams.items())
    now, new = state.installed, {**state.installed, **{k: LOADS[option] for k in keys}}
    out = []
    for p in state.patches:
        if not set(p.nams) & set(keys):
            continue
        before, after = total(p, now), total(p, new)
        if after is None or after >= LIMIT:
            out.append(Misfit(p.n, p.name, *(None if v is None else percent(v) for v in (before, after))))
    return out


def left_out(state, keys):
    """{effect: [patch numbers]} of the installed effects not in keys that a stored patch uses: they cannot go."""
    used = {k: [p.n for p in state.patches if k in p.nams] for k in state.installed if k not in keys}
    return {k: ns for k, ns in used.items() if ns}


def _version(r):
    _, version = r.identify()
    if version != g6_write.FIRMWARE:
        raise Blocked("firmware", version)
    return version


def read_state(port, progress=lambda done, total: None):
    """What is on the pedal. Only reads."""
    r = Reader(port)
    state = State(port.name, _version(r))
    with r:
        files = r.files()
        listed = g6_write.entries(g6_write.list_rows(r.file(FILE_LIST)))
        for key, (name, effect_id, _) in EFFECTS.items():
            if name in files and listed.get(name) == effect_id:
                state.files[key] = r.file(name)
                state.installed[key] = zd2.Zd2.parse(state.files[key]).load
        by_id, loads = {i: n for n, i in listed.items()}, dict(STOCK)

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
            ids = [b.effect for b in patch.blocks if b.effect not in (EMPTY, SECOND_HALF)]
            nams = {k: ids.count(i) for i, k in IDS.items() if i in ids}
            if nams:
                others = [load_of(i) for i in ids if i not in IDS]
                state.patches.append(NamPatch(n + 1, patch.name, None if None in others else sum(others), nams))
            progress(n + 1, PATCHES)
    return state


def check(state, keys, option):
    """Raises Blocked when the stored patches do not allow this choice."""
    if not keys:
        raise ValueError("no effect chosen")
    if used := left_out(state, keys):
        raise Blocked("used", used)
    if bad := misfits(state, option, keys):
        raise Blocked("fit", bad)


def find_backup(port, root, progress=lambda text: None, cancelled=lambda: False):
    """The folder of a full backup that has every file of this pedal: a recent one, or a new one (about 2 minutes)."""
    names = [f(name) for name, *_ in EFFECTS.values() for f in (str, g6_write.picture_name)]
    root = Path(root)
    for folder in sorted((p.parent for p in root.glob("*_G6/files.json")), reverse=True)[:3]:
        try:
            saved = g6_write.load_backup(folder)
            with Reader(port) as r:
                g6_write.survey(r, saved, names)
            return folder
        except G6Error:                               # damaged, or files added to the pedal since then
            continue

    def log(text):
        if cancelled():
            raise Cancelled("cancelled")
        progress(text)
    folder = root / f"{time.strftime('%Y%m%d-%H%M%S')}_G6"
    log("")
    try:
        save_all(port, folder, log)
    except BaseException:                             # an unfinished backup is of no use
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return folder


def install(port, keys, option, backups, stage=lambda name: None, progress=lambda done, total: None, log=lambda text: None,
            cancelled=lambda: False):
    """Leaves on the pedal the effects in keys, with that option's load, and takes off the other one. Returns the new State.

    stage("check" / "backup" / "write") says what starts. cancelled() counts only until "write"."""
    stage("check")
    state = read_state(port, progress)
    check(state, keys, option)
    # replacing the file of an effect that is playing was never tried
    active = Reader(port).active()
    if any(b.effect in IDS for b in active.blocks):
        raise Blocked("active", active.name)
    stage("backup")
    backup = find_backup(port, backups, log, cancelled)
    if cancelled():
        raise Cancelled("cancelled")
    stage("write")
    installed, files = dict(state.installed), dict(state.files)
    for key in [k for k in keys if not state.has(k, option)]:
        files[key] = effect_file(key, option)
        g6_write.change(port, EFFECTS[key][0], backup, files[key], True, log, picture(key), in_patches=True)
        installed[key] = LOADS[option]
    for key in [k for k in installed if k not in keys]:
        g6_write.change(port, EFFECTS[key][0], backup, None, True, log)
        del installed[key], files[key]
    return replace(state, installed=installed, files=files)
