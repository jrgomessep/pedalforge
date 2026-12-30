"""Live connection to the Zoom G6 while its Patches page is in use. One thread owns the port: it sends what the page asks (only the
latest value of each knob goes out) and tells the page what happens on the pedal. G6Page stops it before it opens the port."""
import copy
import threading
import time

from PySide6.QtCore import QObject, Signal

from .g6_page import g6_control, g6_patch, ptcf
from .live import LivePort

ALIVE = 2                         # with nothing else to say, the pedal is asked every so often whether it is still there
CHECK = 0.4                       # quiet time after a change, before the patch is read again to compare


def connect():
    return LivePort("G6")


class G6Live(QObject):
    opened = Signal(int, object, bool)       # number, Patch, whether the pedal has just loaded it
    patch = Signal(object)                   # the open patch, read again
    knob = Signal(int, int, int)             # block, index, value: turned on the pedal
    autosave = Signal(object)                # the pedal's AUTOSAVE: True, False or None (not known)
    tempo = Signal(object)                   # the pedal's tempo in BPM, or None (not known)
    rhythm = Signal(object)                  # {name of g6_control.RHYTHM: value}, or None (not known)
    beat = Signal(bool)                      # the rhythm was told to play or to stop
    moving = Signal()                        # another patch was chosen on the pedal: opened comes next
    not_played = Signal()                    # the pedal did not take the patch of play(): what it has comes next
    stored = Signal(object, object)          # {number: bytes}, the backup file: opened comes next
    all_read = Signal(object)                # {number: bytes} of the 240: opened comes next
    progress = Signal(int, int)              # done, total: while patches are read or written
    not_stored = Signal(object)              # the NotStored; then opened, or lost
    lost = Signal(object)                    # the error
    _event = Signal(int, int, str, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.lock = threading.Lock()
        self.thread, self.stopping, self.gone = None, threading.Event(), None      # gone: the session that lost the pedal
        self.session = self.edits = self.selects = self.tempos = self.rhythms = 0     # an event of another session, or read before the last edit, is old news
        self.jobs = {}                       # in the order to do them
        self.watching = False                # the rhythm is on screen: read every so often, as the pedal does not tell of its changes
        self._event.connect(self._dispatch)

    # ------------------------------------------------------------ window side
    @property
    def running(self):
        return self.thread is not None and self.thread.is_alive() and not self.stopping.is_set()

    def start(self, stored):
        """stored: the 240 patches (Patch), as the page has them."""
        if self.running:
            return
        self.stop()
        self.session += 1
        self.jobs, self.stopping = {}, threading.Event()
        self.thread = threading.Thread(target=self._run, args=(self.session, self.stopping, lambda n: stored[n - 1]), daemon=True)
        self.thread.start()

    def stop(self, limit=15):
        """Does what is still asked, then lets go of the port. True once it is free."""
        self.stopping.set()
        if self.thread is not None:
            gone = self.gone == self.session
            self.thread.join(3 if gone else limit)
            if gone:                             # closing the port of an unplugged pedal may never end; a new one can be opened
                self.thread = None
        return self.thread is None or not self.thread.is_alive()

    def _ask(self, key, value):
        with self.lock:
            self.edits += 1
            self.jobs[key] = value

    def set_knob(self, block, index, value):
        self._ask(("knob", block, index), value)

    def switch(self, block, on):
        self._ask(("switch", block), on)

    def change(self, block, effect_id, load_of, values=None):
        """Another effect of the same size in this block, heard at once: Control.change."""
        with self.lock:                      # the knobs asked before were the other effect's
            self.edits += 1
            self.jobs = {k: v for k, v in self.jobs.items() if k != ("change", block) and k[:2] != ("knob", block)}
            self.jobs[("change", block)] = (effect_id, load_of, values)

    def play(self, number, patch, load_of, block=0):
        """Patch `number`, if the pedal is still in it, plays like this one from now on, not stored: Control.play."""
        with self.lock:                      # it has the knobs and switches asked before
            self.edits += 1
            self._drop("select")
            self.jobs[("play",)] = (number, copy.deepcopy(patch), load_of, block)

    def set_autosave(self, on):
        with self.lock:                      # not a change to the patch
            self.jobs[("autosave",)] = on

    def set_tempo(self, bpm):
        with self.lock:
            self.tempos += 1
            self.jobs[("tempo",)] = (bpm, self.tempos)

    def set_rhythm(self, name, value):
        with self.lock:
            self.rhythms += 1
            self.jobs[("rhythm", name)] = (value, self.rhythms)

    def play_rhythm(self, on):
        with self.lock:                      # after what was asked before it
            self.jobs.pop(("beat",), None)
            self.jobs[("beat",)] = on

    def watch_rhythm(self, on):
        self.watching = on
        if on:
            with self.lock:
                self.jobs.setdefault(("rhythm", None), (None, self.rhythms))

    def _drop(self, *keep):
        """Forgets what was asked for the patch that is being left. With the lock taken. Writing and reading the memory stay: the page
        waits for their end, and a change to a patch that is not open any more is refused there (_store)."""
        self.jobs = {k: v for k, v in self.jobs.items() if k[0] in ("autosave", "tempo", "rhythm", "beat", "store", "read", *keep)}

    def check(self):
        """Asks for the open patch as it is now: patch comes."""
        self._ask(("check",), None)

    def undo(self, number, patch, folder):
        """Patch `number`, if the pedal is still in it, is again as `patch`, the stored one. folder: see _undo."""
        with self.lock:
            self.edits += 1
            self._drop()
            self.jobs[("undo",)] = (number, patch, folder)

    def select(self, number):
        with self.lock:
            self.edits += 1
            self.selects += 1
            self._drop("undo")
            self.jobs[("select",)] = number

    def store(self, number, name, edited, folder, texts=(b"", b"")):
        """Writes a patch to the pedal's memory, with this name: the one it is in, as it is being played (edited), or any one as stored.
        folder: where the backup goes. texts: of the edited patch, as the pedal does not tell them."""
        def change(old, playing):
            patch = copy.deepcopy(playing) if edited else old[number]
            patch.name = name
            if edited:
                patch.texts = texts
            return {number: patch}
        self.put([number], change, folder, number if edited else None)

    def put(self, numbers, change, folder, at=None):
        """Reads these patches from the pedal's memory and writes change({number: Patch}, the Patch playing), some of them or all.
        at: the patch the pedal has to be in."""
        self._ask(("store",), (numbers, change, folder, at))

    def read_all(self):
        self._ask(("read",), None)

    def _dispatch(self, session, edits, kind, data):
        if session != self.session or self.stopping.is_set():
            return
        if kind == "lost":
            self.lost.emit(data)
        elif kind in ("stored", "not_stored", "all_read", "progress"):
            getattr(self, kind).emit(*data)
        elif kind in ("autosave", "beat") or edits == (self.tempos if kind == "tempo" else self.rhythms if kind == "rhythm" else
                                             self.selects if kind in ("opened", "moving") else self.edits):
            getattr(self, kind).emit(*data)

    # ------------------------------------------------------------ the thread
    def _take(self):
        with self.lock:
            if not self.jobs:
                return None, None, self.edits, self.selects
            key = next(iter(self.jobs))
            return key, self.jobs.pop(key), self.edits, self.selects

    def _run(self, session, stopping, stored):
        try:
            with connect() as port:
                self._use(port, session, stopping, stored)
        except Exception as e:                                # noqa: BLE001  (the page explains it)
            self._gone(session, e)

    def _gone(self, session, error):
        if self.gone != session:
            self.gone = session
            self._event.emit(session, 0, "lost", error)

    def _use(self, port, session, stopping, stored):
        try:
            c = g6_control.Control(port)
            c.identify()
            c.start()
            at, patch = c.slot(), c.look()
            self._event.emit(session, self.selects, "opened", (at, patch, False))
            on = c.autosave()
            self._event.emit(session, 0, "autosave", (on,))
            self._event.emit(session, self.tempos, "tempo", (c.tempo(),))
            self._serve(session, stopping, stored, c, at, on)
        except Exception as e:                                # noqa: BLE001  (told before the port is closed: see stop)
            self._gone(session, e)

    def _serve(self, session, stopping, stored, c, at, autosave):
        kept = None                                           # the patch that was open with AUTOSAVE on: its changes may be stored
        check = None                                          # when to read the open patch again
        heard = time.monotonic()                              # when the pedal was last known to be there
        while True:
            key, value, edits, selects = self._take()
            if autosave:
                kept = at
            if key is None:
                if stopping.is_set():
                    return
            elif key[0] == "select":
                at, patch = c.select(value, stored)
                self._event.emit(session, selects, "opened", (at, patch, True))
                check = None
            elif key[0] == "store":
                at, patch, loaded = self._store(session, stored, c, at, *value)
                self._event.emit(session, selects, "opened", (at, patch, loaded))
                check = None
            elif key[0] == "read":
                self._event.emit(session, 0, "all_read", (g6_patch.read_all(c.port, self._teller(session)),))
                at, patch = c.settled(stored)
                self._event.emit(session, selects, "opened", (at, patch, True))
                check = None
            elif key[0] == "autosave":
                autosave = c.set_autosave(value)
                self._event.emit(session, 0, "autosave", (autosave,))
            elif key[0] == "tempo":
                self._event.emit(session, value[1], "tempo", (c.set_tempo(value[0]),))
            elif key[0] == "rhythm":
                now = c.rhythm() if key[1] is None else c.set_rhythm(key[1], value[0])
                self._event.emit(session, value[1], "rhythm", (now,))
            elif key[0] == "beat":
                c.play_rhythm(value)
                self._event.emit(session, 0, "beat", (value,))
            else:
                if key[0] == "knob":
                    c.set(*key[1:], value)
                elif key[0] == "switch":
                    c.switch(key[1], value)
                elif key[0] == "change":
                    c.change(key[1], *value)
                elif key[0] == "play":
                    if c.slot() == value[0] and not c.play(*value[1:]):
                        self._event.emit(session, edits, "not_played", ())
                elif key[0] == "undo" and c.slot() == value[0]:
                    if (opened := self._undo(session, stored, c, *value, kept == at)) is not None:
                        at, patch = opened
                        self._event.emit(session, selects, "opened", (at, patch, True))
                        check = None
                        continue
                check = time.monotonic() + (CHECK if key[0] == "knob" else 0)
            if key is not None:
                heard = time.monotonic()
            elif time.monotonic() - heard > ALIVE:            # raises when it was turned off or unplugged: nothing else would tell
                if (now := self._still_there(c)) != at:
                    c.heard.append(("patch", now))
                if self.watching:
                    asked = self.rhythms                      # before it is read: one asked meanwhile is newer
                    self._event.emit(session, asked, "rhythm", (c.rhythm(),))
                heard = time.monotonic()
            for kind, what in c.events(0 if key else 0.03):
                if kind in ("autosave", "tempo"):
                    autosave = what if kind == "autosave" else autosave
                    self._event.emit(session, self.tempos if kind == "tempo" else 0, kind, (what,))
                    continue
                if kind == "patch" and what != at and c.slot() != at:      # not a late echo of our own change
                    self._event.emit(session, selects, "moving", ())
                    at, patch = c.settled(stored)
                    with self.lock:                           # what was asked for the patch before is not for this one
                        self._drop("undo", "select")
                    self._event.emit(session, selects, "opened", (at, patch, True))
                    check = None
                    break
                if kind == "knob":
                    self._event.emit(session, edits, "knob", what)
                check = time.monotonic() + CHECK
            with self.lock:
                waiting, edits = bool(self.jobs), self.edits
            if check is not None and not waiting and time.monotonic() >= check:
                check = None
                self._event.emit(session, edits, "patch", (c.look(),))

    def _undo(self, session, stored, c, number, want, folder, kept):
        """The open patch as stored (want) again. (slot, Patch) when the pedal has loaded it from its memory, None when only its knobs
        and switches were put back. With AUTOSAVE on (kept: it was) the changes may be in the memory, and PC Mode puts them there while
        a patch of play() is never stored (seen on a real G6, 30/12/2026): then want is written, with a backup in folder."""
        if kept or c.autosave():
            try:
                g6_patch.store(c.port, [number], lambda old: {number: want}, folder)
            except g6_patch.NotStored as e:                   # opened shows what the pedal has
                self._event.emit(session, 0, "not_stored", (e,))
            return c.settled(stored)
        if g6_control.beyond(c.active(), want):
            return c.reload(stored)
        c.restore(want)
        return None

    @staticmethod
    def _still_there(c):
        try:
            return c.slot()
        except g6_control.G6Error:                            # busy, maybe: once more
            return c.slot()

    def _teller(self, session):
        return lambda done, total: self._event.emit(session, 0, "progress", (done, total))

    def _store(self, session, stored, c, here, numbers, change, folder, needed):
        """here: the patch the pedal should be in. (slot, Patch, whether it is what is stored there) of what the pedal has afterwards."""
        playing = None
        try:
            if c.slot() != here or needed not in (None, here):
                raise g6_control.G6Error("the G6 is in another patch")
            playing = c.active()
            written, path = g6_patch.store(c.port, numbers, lambda old: change(old, playing), folder, self._teller(session))
        except Exception as e:                                # noqa: BLE001  (the page explains it)
            if not isinstance(e, g6_patch.NotStored):
                e = g6_patch.NotStored(str(e))
            self._event.emit(session, 0, "not_stored", (e,))
            new = {n: ptcf.Patch(data) for n, data in e.written.items()}
            at, patch = c.settled(lambda n: new.get(n) or stored(n))       # raises if the pedal is gone
            if at in new:
                return at, patch, True
            if playing is not None and at == here:            # PC Mode dropped the changes: they go back
                if not c.play(playing):
                    c.restore(playing)
                patch = c.look()
            return at, patch, False
        self._event.emit(session, 0, "stored", (written, path))
        new = {n: ptcf.Patch(data) for n, data in written.items()}
        return *c.settled(lambda n: new.get(n) or stored(n)), True
