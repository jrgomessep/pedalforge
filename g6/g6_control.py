"""Live control of a Zoom G6: choose a patch, turn a knob, switch an effect on or off. Nothing is stored by these messages (with
AUTOSAVE on, the pedal itself may store what changes).

Only the messages of the "Verified" sections of emapasq/zoom-g6-control (MIT, see THIRD_PARTY.md) go out, and the pedal's AUTOSAVE
setting (found in the code of firmware 2.00, the same function as its menu, and checked on a real G6): Control.send
refuses the rest. Two more, from the same code and checked on a real G6 on 29/12/2026, go out only through a method that looks at the
load first, which the pedal does not: the kind of effect of a block (Control.change) and a whole patch (Control.play).
Above all 64 20 00 <block> 00, the pedal's own on/off notice: sent to it, it freezes the G6 (firmware 2.00)."""
import copy
import time
from collections import Counter, deque

import zoom_usb
from g6_catalogue import effect
import g6_chain
import g6_read
from g6_read import ACTIVE, BANK, EDITOR, HEAD, OK, PATCHES, PC_OFF, SIZE, G6Error, Reader, number
from ptcf import EMPTY, MAX_BLOCKS, SECOND_HALF, WIDTHS, Patch

PLAY = b"\x28"                    # and a patch of SIZE bytes, 8 to 7 bits, with no slot nor CRC: the DSP loads it, nothing is stored
SLOT, STATE = b"\x33", b"\x64\x0A"
AUTOSAVE = b"\x64\x0F"           # the setting, as a block and a parameter; in the answer to STATE it is byte AUTOSAVE_AT
AUTOSAVE_AT, STATE_LEN = 9, 56
TEMPO = b"\x64\x02"              # the same for the tempo in BPM: two bytes of 7 bits at TEMPO_AT (seen on a real G6).
# One for the whole pedal, looper and rhythm included: not part of the patch
TEMPO_AT, TEMPOS = 2, range(40, 251)
# The rhythm and the looper, of the whole pedal too: {name: (parameter of 64 20 00 64, where it is in the answer to STATE, values)}.
# Whether they are playing cannot be read, and what is changed on the pedal is not told. The looper's POSITION (61) and LOOP MODE erase
# the loop, and its play message starts recording when it is empty: none of them goes out.
RHYTHM = {"pattern": (0x5A, 37, range(68)), "volume": (0x5B, 38, range(101)), "count": (0x5C, 39, range(2)),
          "ending": (0x5E, 41, range(3)), "loop": (0x5F, 42, range(101))}
START, STOP = b"\x64\x20\x00\x5B\x00\x01\0\0\0\0", b"\x64\x20\x00\x5B\x01\x01\0\0\0\0"
# The patterns by number, as in the manual (v2); a number is sent less 1
PATTERNS = """GUIDE 8Beats1 8Beats2 8Beats3 16Beats1 16Beats2 16Beats3 Rock1 Rock2 Rock3 ROCKABLY R'n'R HardRock HeavyMtl MtlCore Punk
FastPunk Emo TomTomBt Funk1 Funk2 FunkRock JazzFunk R&B1 R&B2 70's_Soul 90's_Soul Motown HipHop Disco Pop PopRock IndiePop EuroPop
NewWave OneDrop Steppers Rockers Ska 2nd_Line Country Shuffle1 Shuffle2 Blues1 Blues2 Jazz1 Jazz2 Fusion Swing1 Swing2 Bossa1 Bossa2
Samba1 Samba2 Breaks1 Breaks2 Breaks3 12/8_Grv Waltz JzWaltz1 JzWaltz2 CtWaltz1 CtWaltz2 5/4_Grv Metro3 Metro4 Metro5 Metro"""
PATTERNS = tuple(name.replace("_", " ") for name in PATTERNS.split())
METERS = {58: "12/8", **dict.fromkeys((59, 60, 61, 62, 63, 65), "3/4"), 64: "5/4", 67: "5/4", 68: ""}      # by number; the others: 4/4
DISPLAY = bytes([0x64, 2, 0, MAX_BLOCKS - 1, 0])          # what the screen shows of every block
PRESS, RELEASE = b"\x64\x20\x00\x5A\x00\x01\0\0\0\0", b"\x64\x20\x00\x5A\x00\x00\0\0\0\0"        # on/off of the selected block
FIRST = 2                         # number of the first knob in the messages: 0 is on/off, 1 the kind of effect
ANSWER = 1.5
SETTLE, LOAD = 0.3, 3.0           # after a change of patch: before the first look; how long the old one may still show


def val5(value):
    return bytes(value >> 7 * k & 0x7F for k in range(5))


def select_block(block):
    return bytes([0x64, 0x20, 0, 0x64, 1, block]) + bytes(4)


def knob_message(block, index, value):
    return bytes([0x64, 0x20, 0, block, FIRST + index]) + val5(value)


def is_live(body):
    if body in (EDITOR, PC_OFF, ACTIVE, OK, SLOT, STATE, DISPLAY, PRESS, RELEASE, START, STOP):
        return True
    if len(body) != 10 or body[:3] != b"\x64\x20\x00" or max(body) > 0x7F:
        return False
    if body[3:5] == b"\x64\x01":
        return body[5] < MAX_BLOCKS and not any(body[6:])
    if body[3:5] == AUTOSAVE:
        return number(body[5:]) in (0, 1)
    if body[3:5] == TEMPO:
        return number(body[5:]) in TEMPOS
    if body[3] == 0x64:
        return any(body[4] == p and number(body[5:]) in values for p, _, values in RHYTHM.values())
    return body[3] < MAX_BLOCKS and FIRST <= body[4] < FIRST + len(WIDTHS)


def same_effects(a, b):
    return [x.effect for x in a.blocks] == [x.effect for x in b.blocks]


def differences(now, want):
    """[(block, knob index or None for on/off, the value in want)]; None when the two do not have the same effects."""
    if not same_effects(now, want):
        return None
    out = []
    for k, (a, b) in enumerate(zip(now.blocks, want.blocks)):
        if b.effect in (EMPTY, SECOND_HALF):
            continue
        out += [(k, i, b.param(i)) for i in range(len(WIDTHS)) if a.param(i) != b.param(i)]
        if a.on != b.on:
            out.append((k, None, b.on))
    return out


def beyond(now, want):
    """Whether they differ in what knobs and switches cannot put back: other effects, or the volume, the name... of the patch."""
    if not same_effects(now, want):
        return True
    now = copy.copy(now)
    now.blocks = want.blocks
    return now.bare() != want.bare()


class Control(Reader):
    """Reader outside PC Mode. What the pedal says on its own while an answer is awaited is kept for events()."""

    def __init__(self, port):
        super().__init__(port)
        self.heard, self.bank, self.changing = deque(), 0, None

    def send(self, body):
        if not is_live(bytes(body)) and bytes(body) != self.changing:
            raise G6Error(f"refused, not a live message: {bytes(body).hex(' ')}")
        self.port.send(HEAD + body + b"\xF7")

    def _next(self, timeout):
        """(body or None, slot or None) of the next message; None when there is none. The slot comes with a Program Change."""
        m = self.port.recv(timeout)
        if m is None:
            return None
        if m[:4] == HEAD and m[-1] == 0xF7:
            return m[4:-1], None
        if len(m) == 3 and m[0] & 0xF0 == 0xB0 and m[1] == 0x20:
            self.bank = m[2]
        if len(m) == 2 and m[0] & 0xF0 == 0xC0:
            return None, self.bank * BANK + m[1] + 1
        return None, None

    def wait(self, accept, timeout=ANSWER):
        end = time.monotonic() + timeout
        while (left := end - time.monotonic()) > 0:
            got = self._next(left)
            if got and got[0] is not None and accept(got[0]):
                return got[0]
            self._hear(got)
        return None

    def _hear(self, got):
        if got is None:
            return
        body, slot = got
        if slot is not None:
            self.heard.append(("patch", slot))
        elif body is None:
            return
        elif body[:2] == b"\x64\x26" and len(body) >= 7:
            self.heard.append(("patch", body[4] * BANK + body[6] + 1))
        elif body[:2] == b"\x64\x20" and len(body) == 10 and body[3:5] == AUTOSAVE:
            self.heard.append(("autosave", bool(number(body[5:]))))
        elif body[:2] == b"\x64\x20" and len(body) == 10 and body[3:5] == TEMPO:
            self.heard.append(("tempo", number(body[5:])))
        elif body[:2] == b"\x64\x20" and len(body) == 10 and body[3] < MAX_BLOCKS:
            self.heard.append(("knob", (body[3], body[4] - FIRST, number(body[5:]))) if body[4] >= FIRST else ("switch", body[3]))
        elif body[:2] == b"\x64\x20" and len(body) == 10 and body[3] == 0x64 and body[4] != 1:       # 1: a block was selected
            self.heard.append(("other", body[4]))

    def events(self, timeout):
        """What was done on the pedal: ("patch", 1..240), ("knob", (block, index, value)), ("switch", block),
        ("autosave", on), ("tempo", BPM) or ("other", what): the volume of the patch and such."""
        if not self.heard:
            self._hear(self._next(timeout))
        while (got := self._next(0)) is not None:
            self._hear(got)
        out = list(self.heard)
        self.heard.clear()
        return out

    def start(self):
        self.ask(EDITOR, lambda b: b == OK, "editor mode")
        self.send(PC_OFF)
        time.sleep(0.1)

    def active(self):
        """The patch being played, as edited, without its texts. No PC_OFF here: it may load the stored patch again."""
        r = self.ask(ACTIVE, lambda b: b[:3] == b"\x64\x12\x01", "active patch", 2)
        self.send(OK)
        time.sleep(0.05)
        return Patch(bytes(zoom_usb.unpack7(r[5:-5])))

    def states(self):
        """{block: on} as the pedal's screen has it. The switch under the expression pedal turns its effect on and off without
        touching the patch being edited, so active() does not tell (seen on a real G6)."""
        r = self.ask(DISPLAY, lambda b: b[:2] == b"\x64\x01", "display")
        entries = [r[k:k + 14] for k in range(2, len(r) - 13, 14)]
        text = {e[0]: bytes(e[4:]).split(b"\0")[0].strip() for e in entries if e[1:3] == b"\0\0"}
        return {block: s == b"1" for block, s in text.items() if s in (b"0", b"1")}

    def look(self):
        """active(), with states() as its .shown."""
        patch = self.active()
        patch.shown = self.states()
        return patch

    def slot(self):
        """Number (1 to 240) of the patch the pedal is in."""
        self.send(SLOT)
        end = time.monotonic() + ANSWER
        while (left := end - time.monotonic()) > 0:
            got = self._next(left)
            if got and got[1] is not None:
                if not 1 <= got[1] <= PATCHES:
                    raise G6Error(f"no patch {got[1]}")
                return got[1]
            self._hear(got)
        raise G6Error("no answer from the G6 (patch number)")

    def autosave(self):
        """Whether the pedal's own AUTOSAVE is on; None when the answer is not as expected."""
        r = self.ask(STATE, lambda b: b[:2] == b"\x64\x09", "settings")
        return bool(r[AUTOSAVE_AT]) if len(r) == STATE_LEN and r[AUTOSAVE_AT] in (0, 1) else None

    def tempo(self):
        """The pedal's tempo in BPM; None when the answer is not as expected."""
        r = self.ask(STATE, lambda b: b[:2] == b"\x64\x09", "settings")
        bpm = r[TEMPO_AT] | r[TEMPO_AT + 1] << 7 if len(r) == STATE_LEN else 0
        return bpm if bpm in TEMPOS else None

    def rhythm(self):
        """{name of RHYTHM: value}; None when the answer is not as expected."""
        r = self.ask(STATE, lambda b: b[:2] == b"\x64\x09", "settings")
        out = {name: r[at] for name, (_, at, _) in RHYTHM.items()} if len(r) == STATE_LEN else {}
        return out if out and all(out[name] in values for name, (_, _, values) in RHYTHM.items()) else None

    def set_rhythm(self, name, value):
        """What all of them are afterwards."""
        message = bytes([0x64, RHYTHM[name][0]])
        self.send(b"\x64\x20\0" + message + val5(value))
        self.wait(lambda b: b[:5] == b"\x64\x20\x01" + message)
        return self.rhythm()

    def play_rhythm(self, on):
        self.send(START if on else STOP)

    def set_tempo(self, bpm):
        """What it is afterwards."""
        self.send(b"\x64\x20\0" + TEMPO + val5(bpm))
        self.wait(lambda b: b[:5] == b"\x64\x20\x01" + TEMPO)
        return self.tempo()

    def set_autosave(self, on):
        """What it is afterwards."""
        self.send(b"\x64\x20\0" + AUTOSAVE + val5(int(on)))
        self.wait(lambda b: b[:5] == b"\x64\x20\x01" + AUTOSAVE)
        return self.autosave()

    def settled(self, stored, n=None):
        """(number, patch) once a change of patch is over. stored(n): the patch expected there, to tell it from the one before;
        it may have been stored again since, so after LOAD what the pedal has is taken."""
        end = time.monotonic() + LOAD
        time.sleep(SETTLE)
        while True:
            at, patch = self.slot(), self.active()
            want = stored(at)
            if n in (None, at) and patch.name == want.name and same_effects(patch, want) or time.monotonic() > end:
                patch.shown = self.states()
                return at, patch
            time.sleep(0.1)

    def select(self, n, stored):
        if not 1 <= n <= PATCHES:
            raise ValueError(f"no patch {n}")
        for message in ((0xB0, 0, 0), (0xB0, 0x20, (n - 1) // BANK), (0xC0, (n - 1) % BANK)):
            self.port.short(*message)
        return self.settled(stored, n)

    def set(self, block, index, value):
        """Turns a knob; whether the pedal confirmed this very value."""
        self.send(select_block(block))
        self.send(knob_message(block, index, value))
        r = self.wait(lambda b: b[:2] == b"\x64\x20" and b[2:5] == bytes([1, block, FIRST + index]))
        return r is not None and number(r[5:]) == value

    def _send_checked(self, body):
        self.changing = body
        try:
            self.send(body)
        finally:
            self.changing = None

    def play(self, patch, load_of=None, block=0):
        """The pedal plays this patch in place of the open one, without storing it: other effects, another order, anything. False when
        it does not fit, and nothing is sent then. load_of: None for a patch that was playing just now. It does not always answer, so
        the patch is read until it is there (about 0.06 s, with some 20 ms of silence). block: the one its screen shows then."""
        data = patch.to_bytes()
        if len(patch.blocks) > MAX_BLOCKS or len(data) > SIZE:
            return False
        if load_of and g6_chain.why_not(patch, load_of):
            now, new = (Counter(b.effect for b in p.blocks if b.effect != EMPTY) for p in (self.active(), patch))
            if new - now:                                    # what is playing already fits in any order
                return False
        self._send_checked(PLAY + bytes(zoom_usb.pack7(data.ljust(SIZE, b"\0"))))
        end = time.monotonic() + LOAD
        while self.active().bare() != patch.bare():
            if time.monotonic() > end:
                return False
            time.sleep(0.02)
        self._redraw(patch, block)
        return True

    def _redraw(self, patch, block):
        """PLAY leaves the pedal's screen as it was. Letting go of the on/off gesture draws it again, and without the press nothing is
        switched (seen in the ARM code and on a real G6)."""
        blocks = [k for k, b in enumerate(patch.blocks) if b.effect not in (EMPTY, SECOND_HALF)]
        if blocks:
            self.send(select_block(block if block in blocks else blocks[0]))
            self.send(RELEASE)

    def change(self, block, effect_id, load_of, values=None):
        """Another effect in this block, of the same size, with the pedal's defaults or these values; on or off as the one before.
        False when it does not fit the patch being played: the pedal does not check that for messages, and nothing is sent then.
        It does not confirm either, so the patch is read until the effect is there (about 0.15 s)."""
        patch = self.active()
        k = next((i for i, u in enumerate(g6_chain.units(patch)) if u.was[:1] == (block,) and not u.empty), None)
        if k is None or g6_chain.units(patch)[k].effect == SECOND_HALF or g6_chain.units(patch)[k].span != effect(effect_id).blocks \
                or g6_chain.refusal(patch, k, effect_id, load_of):
            return False
        self._send_checked(bytes([0x64, 0x20, 0, block, 1]) + val5(effect_id))
        end = time.monotonic() + LOAD
        while (now := self.active()).blocks[block].effect != effect_id:
            if time.monotonic() > end:
                return False
            time.sleep(0.02)
        # right after the change it takes the knobs without confirming them (seen on a real G6): they are read back, not waited for
        while wrong := [i for i, value in enumerate(values or ()) if now.blocks[block].param(i) != value]:
            if time.monotonic() > end:
                return False
            for i in wrong:
                self.send(select_block(block))
                self.send(knob_message(block, i, values[i]))
                time.sleep(0.01)
            now = self.active()
        return True

    def switch(self, block, on):
        """On or off. The pedal only has a toggle, so its state is read before and after."""
        def is_on():
            patch = self.look()
            return patch.shown.get(block, patch.blocks[block].on)
        if is_on() == on:
            return True
        self.send(select_block(block))
        self.send(PRESS)
        time.sleep(0.03)
        self.send(RELEASE)
        for _ in range(4):
            time.sleep(0.05)
            if is_on() == on:
                return True
        return False

    def reload(self, stored):
        """Drops every change to the open patch: leaving PC Mode, the pedal loads it from its memory. (number, patch)."""
        with g6_read.Reader(self.port):
            pass
        self.start()
        return self.settled(stored)

    def restore(self, want):
        """Puts every knob and switch that differs back as in want, if the effects are still the same."""
        now = self.active()
        for block, index, value in differences(now, want) or ():
            if index is None:
                self.switch(block, value)
            elif index < len(effect(want.blocks[block].effect).knobs):
                self.set(block, index, value)
