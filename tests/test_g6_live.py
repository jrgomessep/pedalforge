"""The live side of the G6 editor: g6/g6_control.py, app/g6_live.py and the Patches page, against a fake pedal. No pedal is touched."""
import copy
import queue
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

sys.path[:0] = [str(Path(__file__).resolve().parent)]
import test_g6_page as base  # noqa: E402  (sets the other paths up)
from test_g6_setup import HALL, LOADER, Block, g6_read, make, patch  # noqa: E402

from app import g6_editor, g6_live  # noqa: E402
from app.g6_page import g6_catalogue, g6_control, g6_patch, ptcf, zoom_usb  # noqa: E402

HEAD = g6_read.HEAD
AMP = next(e.id for e in g6_catalogue.stock().values() if e.name == "MS 1959")
REAL_START, REAL_WAIT = g6_live.G6Live.start, g6_read.Reader.wait


def solo():
    return make("Solo", [Block.new(AMP, (72, 50)), Block.new(1), Block.new(0), Block.new(HALL, (10, 5))])


class LivePedal:
    """Outside PC Mode: CC/Program Change, 33, 64 13, the knobs and the on/off gesture. Its own notice, sent to it, freezes it."""
    name = "ZOOM G6"

    def __init__(self, patches, slot=1):
        self.stored = {n: ptcf.Patch(patches.get(n, patch("Empty"))) for n in range(1, 241)}
        self.queue, self.sent, self.autosave, self.bpm = queue.Queue(), [], 0, 214
        self.bank, self.block, self.deaf, self.stubborn, self.gone, self.unplugged = 0, None, set(), False, False, False
        self.pc, self.writing, self.writes, self.fault = False, None, 0, ""
        self.plays, self.screen, self.beat = 0, None, None
        self.drums = dict(pattern=0, volume=80, count=1, ending=0, loop=78)
        self.load(slot)

    def load(self, slot):
        self.slot, self.now, self.toe = slot, copy.deepcopy(self.stored[slot]), {}

    def say(self, body):
        self.queue.put(HEAD + body + b"\xf7")

    def tell_slot(self):
        for m in ((0xB0, 0, 0), (0xB0, 0x20, (self.slot - 1) // 4), (0xC0, (self.slot - 1) % 4)):
            self.queue.put(bytes(m))

    def step_on(self, slot):
        self.load(slot)
        self.say(bytes([0x64, 0x26, 0, 0, (slot - 1) // 4, 0, (slot - 1) % 4, 0]))
        self.tell_slot()

    def toe_switch(self, block):
        """The switch under the expression pedal: heard and shown, but not in the patch being edited."""
        self.toe[block] = not self.toe.get(block, self.now.blocks[block].on)
        self.say(bytes([0x64, 0x20, 0, block, 0, 0, 0, 0, 0, 0]))

    def short(self, *m):
        self.sent.append(bytes(m))
        if m[:2] == (0xB0, 0x20):
            self.bank = m[2]
        if m[0] == 0xC0:
            self.load(self.bank * 4 + m[1] + 1)

    def send(self, m):
        if self.unplugged:
            raise zoom_usb.FlashError("unplugged")
        m = bytes(m)
        self.sent.append(m)
        if m == zoom_usb.identity_request():
            return self.queue.put(bytes.fromhex("f07e000602526e002100322e3030f7"))
        b = m[4:-1]
        if b[:1] == g6_control.PLAY:                          # as on a real G6 (29/12/2026): plays it, stores nothing, may not answer
            if self.pc:
                raise AssertionError("in PC Mode")
            data = bytes(zoom_usb.unpack7(b[1:]))[:808]
            self.plays += 1
            if not self.stubborn:
                self.now, self.toe = ptcf.Patch(data[:int.from_bytes(data[4:8], "little")]), {}
        elif b == g6_read.EDITOR:
            self.say(g6_read.OK)
        elif b == g6_read.PC_ON:
            self.pc = True
            self.keep()
            self.say(g6_read.OK)
        elif b == g6_read.PC_OFF:
            if self.pc:                                       # the changes not stored are gone
                self.pc = False
                self.load(self.slot)
        elif b[0] in (0x45, 0x46, 0x56, 0x57):
            if not self.pc:
                raise AssertionError("not in PC Mode")
            self.memory(b)
        elif b == b"\x33":
            self.tell_slot()
        elif b == g6_control.DISPLAY:
            self.say(b"\x64\x01" + b"".join(bytes([k, 0, i, 0]) + text.ljust(10, b"\0") for k, x in enumerate(self.now.blocks)
                                            if x.effect > 1 for i, text in enumerate((b"%d" % self.toe.get(k, x.on), b"OnOff"))))
        elif b == b"\x64\x0a":
            r = bytearray(56)
            r[:2], r[2:4], r[9] = b"\x64\x09", (self.bpm & 127, self.bpm >> 7), self.autosave
            for name, (_, at, _) in g6_control.RHYTHM.items():
                r[at] = self.drums[name]
            self.say(bytes(r))
        elif b in (g6_control.START, g6_control.STOP):       # it says nothing back
            self.beat = b == g6_control.START
        elif b[:4] == b"\x64\x20\0\x64" and 0x5A <= b[4] <= 0x5F:
            name = next(n for n, (p, _, _) in g6_control.RHYTHM.items() if p == b[4])
            self.drums[name] = g6_read.number(b[5:])
            self.say(b"\x64\x20\x01" + b[3:])
        elif b[:5] == b"\x64\x20\0\x64\x0f":
            self.autosave = b[5]
            self.say(b"\x64\x20\x01" + b[3:])
        elif b[:5] == b"\x64\x20\0\x64\x02":
            self.bpm = g6_read.number(b[5:])
            self.say(b"\x64\x20\x01" + b[3:])
        elif b == g6_read.ACTIVE:
            data = self.now.bare().ljust(808, b"\0")                 # without the texts, as a real G6 (29/12/2026)
            self.say(b"\x64\x12\x01\x28\x06" + bytes(zoom_usb.pack7(data)) + g6_read.crc5(data))
        elif b[:5] == b"\x64\x20\0\x64\x01":
            self.block = b[5]
        elif b == g6_control.RELEASE:                         # draws the screen, whose patch PLAY did not change
            self.screen = [x.effect for x in self.now.blocks], self.block
        elif b == g6_control.PRESS:
            if not self.stubborn:
                self.now.blocks[self.block].on = not self.toe.pop(self.block, self.now.blocks[self.block].on)
            self.say(bytes([0x64, 0x20, 0, self.block, 0, 1, 0, 0, 0, 0]))
        elif b[:3] == b"\x64\x20\0" and b[3] < 9:
            if b[4] == 1:                                     # another effect; as on a real G6 (29/12/2026) it does not confirm
                return self.change(b[3], g6_read.number(b[5:]))
            if b[4] < 1:
                raise AssertionError("this freezes the G6")
            if (b[3], b[4]) not in self.deaf:
                self.now.blocks[b[3]].set_param(b[4] - 2, g6_read.number(b[5:]))
                self.keep()
                self.say(b"\x64\x20\x01" + b[3:])
        elif b not in (g6_read.OK, g6_control.RELEASE):
            raise AssertionError(b.hex(" "))

    def keep(self):
        """AUTOSAVE, as on a real G6 (30/12/2026): a knob or PC Mode stores the open patch, PLAY does not."""
        if self.autosave:
            self.stored[self.slot] = copy.deepcopy(self.now)

    def change(self, block, effect):
        old, e = self.now.blocks[block], g6_catalogue.effect(effect)
        if old.effect < 2 or g6_catalogue.effect(old.effect).blocks != e.blocks:
            raise AssertionError("not an effect of the same size")
        if self.stubborn:
            return
        self.now.blocks[block] = Block.new(effect, [k.default for k in e.knobs], old.on)
        x = int.from_bytes(self.now._parts[b"PRM2"], "little") & ~(0xFFFFF << 85)       # what its screen shows moves
        self.now._parts[b"PRM2"] = (x | 0x54321 << 85).to_bytes(32, "little")

    def memory(self, b):
        """46 reads a stored patch; 56, 45 and 57 write one. fault: "refuse", "damage" or "unplug" when it is written."""
        n = b[3] * 4 + b[5] + 1 if b[0] in (0x45, 0x46) else 0
        if b[0] == 0x46:
            data = self.stored[n].to_bytes().ljust(808, b"\0")
            return self.say(b"\x45" + b[1:] + b"\x28\x06" + bytes(zoom_usb.pack7(data)) + g6_read.crc5(data))
        if b[0] == 0x45:
            assert self.writing and b[7:9] == b"\x28\x06"
            data = bytes(zoom_usb.unpack7(b[9:-5]))
            assert len(data) == 808 and g6_read.crc5(data) == b[-5:]
            if self.fault == "unplug":
                self.unplugged = True
                return None
            if self.fault == "refuse":
                return self.say(b"\0\1")
            self.stored[n], self.writes = ptcf.Patch(data), self.writes + 1
            if self.fault == "damage":
                self.stored[n].blocks[0].set_param(0, 1)
        self.writing = b[0] != 0x57
        self.say(g6_read.OK)

    def recv(self, timeout):
        try:
            return self.queue.get(timeout=max(0, timeout))
        except queue.Empty:
            return None


class ControlTest(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch.object(g6_control.time, "sleep", lambda s: None), mock.patch.object(g6_control, "LOAD", 0.2),
                  mock.patch.object(g6_control, "ANSWER", 0.05)):
            p.start()
            self.addCleanup(p.stop)
        self.pedal = LivePedal({57: solo(), 58: patch("Next", HALL)}, 57)
        self.c = g6_control.Control(self.pedal)

    def test_only_these_messages_go_out(self):
        for body in ("64 20 00 00 00 01 00 00 00 00", "64 20 00 08 01 01 00 00 00 00", "64 20 00 09 02 01 00 00 00 00", "64 12", "52",
                     "64 20 00 64 01 09 00 00 00 00", "64 20 00 64 02 27 00 00 00 00", "64 20 00 64 02 7B 01 00 00 00", "64 20 00 64 00 50 00 00 00 00", "64 20 00 5C 00 01 00 00 00 00", "28", "56", "57",
                     "64 20 00 64 61 00 00 00 00 00", "64 20 00 64 60 00 00 00 00 00", "64 20 00 5C 01 01 00 00 00 00", "64 20 00 64 5A 44 00 00 00 00",
                     "64 20 00 64 5B 65 00 00 00 00", "64 20 00 64 5E 03 00 00 00 00", "64 20 00 64 5D 01 00 00 00 00",
                     "64 20 00 64 0F 02 00 00 00 00", "64 20 00 64 0F 01 01 00 00 00", "64 20 00 64 0E 01 00 00 00 00",
                     "64 20 00 00 02 01 00 00 00", "45 00 00 00 00 00 00"):
            with self.assertRaises(g6_read.G6Error, msg=body):
                self.c.send(bytes.fromhex(body))
        self.assertEqual(self.pedal.sent, [])

    def test_knob(self):
        self.assertTrue(self.c.set(3, 1, 4000))
        self.assertEqual(self.pedal.sent[-2:], [HEAD + bytes.fromhex("64200064010300000000") + b"\xf7",
                                                HEAD + bytes.fromhex("6420000303201f000000") + b"\xf7"])
        self.assertEqual(self.pedal.now.blocks[3].param(1), 4000)
        self.pedal.deaf.add((3, 3))
        self.assertFalse(self.c.set(3, 1, 5))

    def test_switch_is_sent_only_when_needed(self):
        self.assertTrue(self.c.switch(3, True))
        self.assertNotIn(HEAD + g6_control.PRESS + b"\xf7", self.pedal.sent)
        self.assertTrue(self.c.switch(3, False))
        self.assertFalse(self.pedal.now.blocks[3].on)
        self.pedal.stubborn = True
        self.assertFalse(self.c.switch(3, True))

    def test_select_and_slot(self):
        stored = self.pedal.stored.__getitem__
        self.assertEqual(self.c.slot(), 57)
        at, p = self.c.select(58, stored)
        self.assertEqual((at, p.name, self.pedal.sent[:3] != []), (58, "Next", True))
        self.assertEqual(self.c.select(240, stored)[0], 240)
        with self.assertRaises(ValueError):
            self.c.select(241, stored)
        self.pedal.stored[1].name = "Changed"                       # stored again on the pedal: taken after LOAD
        self.assertEqual(self.c.select(1, lambda n: ptcf.Patch(patch("Empty")))[1].name, "Changed")

    def test_restore(self):
        want = copy.deepcopy(self.pedal.now)
        self.c.set(0, 0, 1)
        self.c.set(3, 1, 9)
        self.c.switch(3, False)
        self.assertEqual(g6_control.differences(self.pedal.now, want), [(0, 0, 72), (3, 1, 5), (3, None, True)])
        self.c.restore(want)
        self.assertEqual(g6_control.differences(self.pedal.now, want), [])
        self.assertIsNone(g6_control.differences(self.pedal.now, self.pedal.stored[58]))

    def test_tempo(self):
        self.assertEqual((self.c.tempo(), self.c.set_tempo(40), self.c.set_tempo(250)), (214, 40, 250))
        self.assertIn(HEAD + bytes.fromhex("64200064027a01000000") + b"\xf7", self.pedal.sent)
        for bpm in (0, 39, 251):
            with self.assertRaises(g6_read.G6Error):
                self.c.set_tempo(bpm)
        self.pedal.bpm = 3
        self.assertIsNone(self.c.tempo())

    def test_events(self):
        self.pedal.say(bytes.fromhex("64200103050a00000000"))
        self.pedal.say(bytes.fromhex("64200002000100000000"))
        self.pedal.say(bytes.fromhex("64200164025000000000"))        # the tempo
        self.pedal.say(bytes.fromhex("64200164000000000000"))        # the volume of the patch
        self.pedal.step_on(58)
        self.assertEqual(self.c.events(0), [("knob", (3, 3, 10)), ("switch", 2), ("tempo", 80), ("other", 0), ("patch", 58), ("patch", 58)])


class WriterTest(unittest.TestCase):
    def test_only_the_given_patch_goes_out(self):
        pedal = LivePedal({57: solo()}, 57)
        w = g6_patch.Writer(pedal)
        data = solo().ljust(808, b"\0")
        for body in (b"\x56", b"\x57", b"\x28", g6_patch.write_request(56, data)):
            with self.assertRaises(g6_read.G6Error):
                w.send(body)
        self.assertEqual(pedal.sent, [])
        with self.assertRaises(ValueError):
            g6_patch.write_request(240, data)
        with self.assertRaises(ValueError):
            g6_patch.write_request(0, data[:-1])

    def test_backups_do_not_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            paths = {g6_patch.backup(d, 57, make('A/B:"*', [Block.new(HALL)])) for _ in range(3)}
            self.assertEqual((len(paths), len(list(Path(d).iterdir()))), (3, 3))


class LiveEditorTest(unittest.TestCase):
    setUpClass = classmethod(base.G6PageTest.setUpClass.__func__)
    settle, open_window = base.G6PageTest.settle, base.G6PageTest.open

    def setUp(self):
        base.G6PageTest.setUp(self)
        self.pedal, self.opens = None, 0

        @contextmanager
        def connect():
            self.opens += 1
            yield self.pedal
        for p in (mock.patch.object(g6_live.G6Live, "start", REAL_START), mock.patch.object(g6_live, "connect", connect),
                  mock.patch.object(g6_live, "CHECK", 0.02), mock.patch.object(g6_read.Reader, "wait", REAL_WAIT), mock.patch.object(g6_control, "LOAD", 0.2)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lambda: self.win.g6_live.stop())

    def until(self, ready, what=""):
        end = time.monotonic() + 10
        while not ready():
            self.assertLess(time.monotonic(), end, what)
            self.app.processEvents()
            time.sleep(0)

    def quiet(self, seconds=0.25):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()

    def editor(self, slot=57):
        self.port.patches = {57: solo().ljust(808, b"\0"), 58: patch("Next", HALL), 60: patch("Nam", LOADER)}
        self.pedal = LivePedal(self.port.patches, slot)
        self.open_window()
        self.win.cfg["confirm_store"] = False
        ed = self.win.g6_patches
        self.until(lambda: ed.live == "on")
        return ed

    def answer(self, name):
        """The next question is answered with this button."""
        def exec_(box):
            self.asked.append(box.text() + " " + box.informativeText())
            next(b for b in box.buttons() if b.text() == name).click()
        self.asked = []
        p = mock.patch.object(g6_editor.QMessageBox, "exec", exec_)
        p.start()
        self.addCleanup(p.stop)

    def pick(self, ed, n):
        ed.list.setCurrentItem(ed._item(n))
        ed.list.itemClicked.emit(ed._item(n))

    def dot(self, ed, n):
        return bool(ed._item(n).data(g6_editor.CHANGED))

    def test_opens_the_pedals_patch_and_turns_a_knob(self):
        ed = self.editor()
        self.assertEqual((ed.number, ed.name.text(), ed.btn_discard.isEnabled()), (57, "Solo", False))
        self.assertIn("Ao vivo", ed.banner_text.text())
        _, shown, slider = ed.knobs[0]
        for v in range(71, 40, -1):
            slider.setValue(v)
        self.assertEqual((shown.text(), self.dot(ed, 57), ed.btn_discard.isEnabled()), ("41", True, True))
        self.assertIn("ainda não estão salvas", ed.banner_text.text())
        self.until(lambda: self.pedal.now.blocks[0].param(0) == 41)
        self.quiet()
        self.assertEqual(slider.value(), 41)
        self.assertEqual(ed.patches[56].blocks[0].param(0), 72)
        ed.btn_discard.click()
        self.until(lambda: self.pedal.now.blocks[0].param(0) == 72)
        self.quiet()
        self.assertEqual((ed.knobs[0][2].value(), self.dot(ed, 57), ed.stuck), (72, False, False))
        self.assertIn("Ao vivo", ed.banner_text.text())

    def test_on_off(self):
        ed = self.editor()
        card = ed.cards[-6]                                         # the reverb, on block 4
        self.assertEqual(card.slot.effect.id, HALL)
        card.power.click()
        self.until(lambda: not self.pedal.now.blocks[3].on)
        self.quiet()
        self.assertEqual((card.slot.block.on, self.dot(ed, 57)), (False, True))
        card.power.click()
        self.until(lambda: self.pedal.now.blocks[3].on)
        self.quiet()
        self.assertFalse(self.dot(ed, 57))

    def test_a_switch_the_pedal_refuses_goes_back_on_screen(self):
        ed = self.editor()
        self.pedal.stubborn = True
        ed.cards[0].power.click()
        self.until(lambda: ed.slots[0].block.on and not ed.changed)

    def test_other_patch(self):
        ed = self.editor()
        ed.knobs[0][2].setValue(5)
        self.until(lambda: self.pedal.now.blocks[0].param(0) == 5)
        self.answer("Cancelar")
        self.pick(ed, 58)
        self.quiet(0.05)
        self.assertIn("O patch 057 (Solo) tem mudanças que não foram salvas. Ao abrir 058 Next", self.asked[0])
        self.assertEqual((ed.number, ed.list.currentItem().data(g6_editor.NUMBER), self.pedal.slot), (57, 57, 57))
        self.answer("Descartar")
        order, real = [], self.pedal.load
        self.pedal.load = lambda n: (order.append((n, self.pedal.now.blocks[0].param(0))), real(n))
        self.pick(ed, 58)
        self.until(lambda: ed.number == 58 and ed.live == "on")
        self.assertEqual((self.pedal.slot, order), (58, [(58, 72)]))         # put back before the pedal leaves the patch
        self.assertEqual((ed.name.text(), self.dot(ed, 57), self.dot(ed, 58)), ("Next", False, False))

    def test_changes_made_on_the_pedal(self):
        ed = self.editor()
        self.pedal.now.blocks[0].set_param(1, 33)
        self.pedal.say(bytes.fromhex("64200100032100000000"))
        self.until(lambda: ed.knobs[1][2].value() == 33)
        self.assertTrue(self.dot(ed, 57))
        self.pedal.now.blocks[3].on = False
        self.pedal.say(bytes.fromhex("64200003000100000000"))
        self.until(lambda: not ed.slots[2].block.on)
        self.pedal.step_on(58)
        self.until(lambda: ed.number == 58 and ed.live == "on")
        self.assertEqual((ed.name.text(), self.dot(ed, 57), self.dot(ed, 58)), ("Next", False, False))

    def test_autosave(self):
        ed = self.editor()
        self.until(lambda: not ed.autosave.isHidden())
        self.assertFalse(ed.autosave.isChecked())
        ed.autosave.click()
        self.until(lambda: self.pedal.autosave == 1)
        ed.knobs[0][2].setValue(5)
        self.quiet()
        self.assertTrue(ed.autosave.isChecked())
        self.assertIn("AUTOSAVE da G6 está ligado", ed.banner_text.text())
        self.pedal.say(bytes.fromhex("642001640f0000000000"))           # turned off in the pedal's menu
        self.until(lambda: not ed.autosave.isChecked())
        self.assertIn("ainda não estão salvas", ed.banner_text.text())
        self.assertEqual(self.pedal.autosave, 1)                        # hearing about it sends nothing back

    def test_the_switch_under_the_expression_pedal(self):
        ed = self.editor()
        reverb = lambda: ed.cards[-6]
        for on in (False, True, False):
            self.pedal.toe_switch(3)
            self.until(lambda: reverb().slot.on == on)
            self.assertEqual((reverb().state, self.dot(ed, 57)), ("Ligado" if on else "Desligado", False))   # the patch is the same
        reverb().power.click()                                          # off on the pedal, on in the patch: the click turns it on
        self.until(lambda: 3 not in self.pedal.toe)
        self.quiet()
        self.assertEqual((reverb().slot.on, self.pedal.now.blocks[3].on, ed.changed), (True, True, False))

    def test_a_late_echo_keeps_the_changes_as_changes(self):
        ed = self.editor()
        ed.knobs[0][2].setValue(5)
        self.until(lambda: self.pedal.now.blocks[0].param(0) == 5)
        self.pedal.say(bytes.fromhex("6426000000000100"))               # patch 2, but the pedal is still in 57
        self.quiet()
        self.assertEqual((ed.number, ed.changed, ed.patches[56].blocks[0].param(0)), (57, True, 72))

    def copies(self):
        return sorted((self.dir / "b").glob("*.zptc"))

    def warnings(self):
        self.warned = []
        p = mock.patch.object(g6_editor.QMessageBox, "warning", lambda *a: self.warned.append(a[2]))
        p.start()
        self.addCleanup(p.stop)

    def turn_volume(self, value=80):
        """Something of the patch that is not a knob nor a switch. The pedal says nothing."""
        prm = bytearray(self.pedal.now._parts[b"PRM2"])
        prm[0] = value
        self.pedal.now._parts[b"PRM2"] = bytes(prm)

    def test_a_change_the_pedal_does_not_tell(self):
        ed = self.editor()
        before = self.pedal.stored[57].to_bytes()
        self.turn_volume()
        self.quiet()
        self.assertFalse(ed.changed)
        self.answer("Cancelar")
        self.pick(ed, 58)
        self.until(lambda: self.asked)
        self.quiet(0.05)
        self.assertEqual((ed.number, self.pedal.slot, self.dot(ed, 57), ed.btn_store.isEnabled()), (57, 57, True, True))
        self.assertNotEqual(self.pedal.now.to_bytes(), before)
        ed.btn_discard.click()
        self.until(lambda: self.pedal.now.to_bytes() == before and ed.live == "on")
        self.quiet()
        self.assertEqual((ed.changed, ed.stuck, self.pedal.writes), (False, False, 0))
        self.turn_volume()
        self.answer("Salvar")
        self.pick(ed, 58)
        self.until(lambda: ed.number == 58 and ed.live == "on")
        self.assertEqual(self.pedal.stored[57]._parts[b"PRM2"][0], 80)

    def test_tempo(self):
        ed = self.editor()
        self.until(lambda: not ed.tempo_row.isHidden())
        self.assertEqual((ed.tempo.value(), ed.tempo.text()), (214, "214 BPM"))
        reads = self.pedal.sent.count(HEAD + g6_read.ACTIVE + b"\xf7")
        self.pedal.say(bytes.fromhex("64200064025700000000"))            # a tap on the pedal
        self.until(lambda: ed.tempo.value() == 87)
        self.quiet()
        self.assertEqual((ed.changed, self.pedal.bpm), (False, 214))     # hearing about it sends nothing back
        for bpm in range(88, 121):
            ed.tempo.setValue(bpm)
        self.until(lambda: self.pedal.bpm == 120)
        self.quiet()
        self.assertEqual((ed.tempo.value(), ed.changed), (120, False))
        self.assertEqual(self.pedal.sent.count(HEAD + g6_read.ACTIVE + b"\xf7"), reads)

    def test_tap(self):
        ed = self.editor()
        self.until(lambda: not ed.tempo_row.isHidden())
        now = [100.0]
        with mock.patch.object(g6_editor.time, "monotonic", lambda: now[0]):
            for wait, bpm in ((0, 214), (0.5, 120), (0.5, 120), (0.5, 120), (0.5, 120), (0.75, 107), (9, 107), (0.6, 100), (0.1, 171)):
                now[0] += wait
                ed._tap()
                self.assertEqual(ed.tempo.value(), bpm)
        self.until(lambda: self.pedal.bpm == 171)

    def test_the_volume_turned_on_the_pedal(self):
        ed = self.editor()
        self.turn_volume(90)
        self.pedal.say(bytes.fromhex("64200164000000000000"))
        self.until(lambda: ed.changed)
        self.assertTrue(self.dot(ed, 57))

    def test_another_effect_chosen_on_the_pedal_can_be_discarded(self):
        ed = self.editor()
        self.pedal.now.blocks[3] = Block.new(LOADER, (0,))
        ed.pedal.check()
        self.until(lambda: ed.changed)
        ed.btn_discard.click()
        self.until(lambda: self.pedal.now.blocks[3].effect == HALL and ed.live == "on" and not ed.changed)

    def test_store(self):
        ed = self.editor()
        before = self.pedal.stored[57].to_bytes()
        self.assertFalse(ed.btn_store.isEnabled())
        ed.knobs[0][2].setValue(5)
        ed.cards[-6].power.click()
        self.assertTrue(ed.btn_store.isEnabled())
        ed.btn_store.click()
        self.assertTrue(self.win.flashing and not self.win.nav.button(1).isEnabled() and not ed.content.isEnabled())
        self.warnings()
        self.assertFalse(self.win.close())                              # not in the middle of it
        self.assertIn("Espere a gravação", self.warned[0])
        self.until(lambda: not ed.storing and ed.live == "on")
        self.quiet()
        now = self.pedal.stored[57]
        self.assertEqual((now.blocks[0].param(0), now.blocks[3].on, now.name, self.pedal.writes), (5, False, "Solo", 1))
        self.assertEqual([p.read_bytes() for p in self.copies()], [before])
        self.assertTrue(self.copies()[0].name.endswith("_G6_057 Solo.zptc"))
        self.assertEqual((self.dot(ed, 57), ed.btn_store.isEnabled(), self.win.flashing), (False, False, False))
        self.assertTrue(self.win.nav.button(1).isEnabled() and ed.content.isEnabled())
        self.assertIn("Salvo na G6", ed.banner_text.text())
        self.assertEqual((ed.knobs[0][2].value(), self.page.state.stored[56]), (5, now.to_bytes()))
        ed.knobs[0][2].setValue(6)
        self.assertIn("Tocando na G6", ed.banner_text.text())
        ed.discard()
        self.until(lambda: self.pedal.now.blocks[0].param(0) == 5)      # back to what was stored last

    def test_store_and_open_another(self):
        ed = self.editor()
        ed.knobs[0][2].setValue(5)
        self.answer("Salvar")
        self.pick(ed, 58)
        self.until(lambda: ed.number == 58 and ed.live == "on")
        self.assertEqual((self.pedal.stored[57].blocks[0].param(0), self.pedal.slot, self.dot(ed, 57)), (5, 58, False))
        self.assertIn("Ao vivo", ed.banner_text.text())

    def test_store_and_close(self):
        ed = self.editor()
        ed.knobs[0][2].setValue(5)
        self.answer("Salvar")
        self.assertTrue(self.win.close())
        self.assertEqual((self.pedal.stored[57].blocks[0].param(0), self.pedal.pc), (5, False))

    def test_a_refused_writing_keeps_the_changes(self):
        for fault in ("refuse", "damage"):
            with self.subTest(fault):
                ed = self.editor()
                self.warnings()
                self.pedal.fault = fault
                ed.knobs[0][2].setValue(5)
                self.answer("Salvar")
                self.pick(ed, 58)
                self.until(lambda: self.warned and ed.live == "on")
                self.quiet()
                self.assertEqual((ed.number, self.pedal.slot, self.pedal.now.blocks[0].param(0)), (57, 57, 5))
                self.assertTrue(self.dot(ed, 57) and ed.btn_store.isEnabled() and not self.win.flashing)
                self.assertIn("conferir", self.warned[0])
                self.assertIn(".zptc", self.warned[0])
                self.win.g6_live.stop()

    def test_no_backup_no_writing(self):
        ed = self.editor()
        self.warnings()
        ed.knobs[0][2].setValue(5)
        with mock.patch.object(g6_patch, "backup", side_effect=OSError("disk full")):
            ed.btn_store.click()
            self.until(lambda: self.warned and ed.live == "on")
        self.quiet()
        self.assertIn("Nada foi gravado", self.warned[0])
        self.assertEqual((self.pedal.writes, self.pedal.now.blocks[0].param(0), ed.changed), (0, 5, True))

    def test_unplugged_while_storing(self):
        ed = self.editor()
        self.warnings()
        self.pedal.fault = "unplug"
        ed.knobs[0][2].setValue(5)
        ed.btn_store.click()
        self.until(lambda: ed.live == "off" and self.warned)
        self.assertEqual((self.page.phase, ed.storing, self.win.flashing), ("lost", False, False))
        self.assertIn(".zptc", self.warned[0])

    def type_name(self, ed, name):
        """In the field at the top."""
        ed.name.setText(name)
        ed.name.setModified(True)
        ed.name.editingFinished.emit()

    def list_name(self, ed, n, name):
        """In the list, with F2."""
        ed.list.setCurrentItem(ed._item(n))
        QTest.keyClick(ed.list, Qt.Key_F2)
        ed.list.name_edit.setText(name)
        ed.list.name_edit.returnPressed.emit()

    def test_the_name_at_the_top_waits_for_the_button(self):
        ed = self.editor()
        self.assertFalse(hasattr(ed, "btn_rename"))
        for same in ("Solo", "  "):
            self.type_name(ed, same)
            self.assertEqual((ed.changed, ed.name.text()), (False, "Solo"))
        want = copy.deepcopy(self.pedal.stored[57])
        want.name = "Lead 2"
        self.type_name(ed, "Lead 2")
        self.quiet()
        self.assertEqual((self.pedal.writes, ed.name.text(), self.dot(ed, 57), ed.btn_store.isEnabled()), (0, "Lead 2", True, True))
        ed.btn_store.click()
        self.until(lambda: not ed.storing and ed.live == "on")
        self.assertEqual(self.pedal.stored[57].to_bytes(), want.to_bytes())
        self.assertEqual((ed.name.text(), ed._item(57).text(), len(self.copies())), ("Lead 2", "057   Lead 2", 1))

    def test_rename_in_the_list(self):
        ed = self.editor()
        for n, name in ((57, "Lead 2"), (58, "Other")):             # the open one, then one that is not
            want = copy.deepcopy(self.pedal.stored[n])
            want.name = name
            self.list_name(ed, n, name)
            self.until(lambda: self.pedal.stored[n].name == name and not ed.storing and ed.live == "on")
            self.quiet()
            self.assertEqual(self.pedal.stored[n].to_bytes(), want.to_bytes())
            self.assertEqual((ed.number, self.pedal.slot, ed.name.text(), ed._item(n).text()), (57, 57, "Lead 2", f"{n:03d}   {name}"))
            self.assertEqual((ed.changed, ed.list.currentItem()), (False, ed._item(57)))
        self.assertEqual((self.pedal.writes, len(self.copies())), (2, 2))

    def test_rename_another_with_changes_in_the_open_one(self):
        ed = self.editor()
        ed.knobs[0][2].setValue(5)
        self.until(lambda: self.pedal.now.blocks[0].param(0) == 5)
        self.answer("Cancelar")
        self.list_name(ed, 58, "Other")
        self.until(lambda: self.asked)
        self.quiet()
        self.assertEqual((self.pedal.writes, self.pedal.now.blocks[0].param(0), ed.changed), (0, 5, True))
        self.answer("Salvar")
        self.list_name(ed, 58, "Other")
        self.until(lambda: self.pedal.stored[58].name == "Other" and not ed.storing and ed.live == "on")
        self.assertEqual((self.pedal.stored[57].blocks[0].param(0), self.pedal.stored[57].name, self.pedal.writes), (5, "Solo", 2))

    def test_a_refused_rename_of_another_patch(self):
        ed = self.editor()
        self.warnings()
        self.pedal.fault = "refuse"
        self.list_name(ed, 58, "Other")
        self.until(lambda: self.warned and ed.live == "on")
        self.assertEqual((ed._item(58).text(), self.pedal.stored[58].name, ed.name.text(), ed.changed), ("058   Next", "Next", "Solo", False))

    def test_list_rename_with_changes_waits_for_them(self):
        ed = self.editor()
        ed.knobs[0][2].setValue(5)
        self.list_name(ed, 57, "Lead")
        self.until(lambda: ed.new_name == "Lead")
        self.quiet()
        self.assertEqual((self.pedal.writes, ed.name.text(), self.pedal.now.blocks[0].param(0)), (0, "Lead", 5))

    # ---------------------------------------------------- patches moved, copied, erased, saved and brought back
    def yes(self, answer=None):
        self.questions = []
        p = mock.patch.object(g6_editor.QMessageBox, "question",
                              lambda *a: (self.questions.append(a[2]), answer or g6_editor.QMessageBox.Yes)[1])
        p.start()
        self.addCleanup(p.stop)

    def file(self, path):
        for name in ("getSaveFileName", "getOpenFileName"):
            p = mock.patch.object(g6_editor.QFileDialog, name, lambda *a: (str(path), ""))
            p.start()
            self.addCleanup(p.stop)

    def written(self, ed, writes):
        self.until(lambda: self.pedal.writes == writes and not ed.storing and ed.live == "on")
        self.quiet(0.05)
        for n in range(1, 241):
            self.assertEqual(ed.patches[n - 1].to_bytes(), self.pedal.stored[n].to_bytes(), n)
            self.assertEqual(self.page.state.stored[n - 1], self.pedal.stored[n].to_bytes(), n)
            self.assertEqual(ed._item(n).text(), f"{n:03d}   {g6_editor.patch_name(self.pedal.stored[n])[0]}")
        self.assertEqual((ed.number, ed.name.text(), ed.changed), (self.pedal.slot, g6_editor.patch_name(self.pedal.now)[0], False))

    def names(self, *numbers):
        return [self.pedal.stored[n].name for n in numbers]

    def test_swap(self):
        ed = self.editor()
        self.yes()
        ed.list.swap_requested.emit(56, 57)                         # places in the list, from 0
        self.written(ed, 2)
        self.assertEqual((self.names(57, 58), ed.name.text()), (["Next", "Solo"], "Next"))
        self.assertIn("057 (Solo) e 058 (Next)", self.questions[0])
        saved = g6_patch.unpack(next((self.dir / "b").glob("*.zip")))
        self.assertEqual({n: p.name for n, p in saved.items()}, {57: "Solo", 58: "Next"})

    def test_move_both_ways(self):
        ed = self.editor()
        self.yes()
        ed.list.move_requested.emit(56, 59)
        self.written(ed, 4)
        self.assertEqual(self.names(57, 58, 59, 60), ["Next", "Empty", "Nam", "Solo"])
        ed.list.move_requested.emit(59, 56)
        self.written(ed, 8)
        self.assertEqual(self.names(57, 58, 59, 60), ["Solo", "Next", "Empty", "Nam"])

    def test_copy_paste_and_delete_with_the_keys(self):
        ed = self.editor()
        self.yes()
        ed.list.setCurrentItem(ed._item(57))
        QTest.keyClick(ed.list, Qt.Key_C, Qt.ControlModifier)
        ed.list.setCurrentItem(ed._item(100))
        QTest.keyClick(ed.list, Qt.Key_V, Qt.ControlModifier)
        self.written(ed, 1)
        self.assertEqual(self.pedal.stored[100].to_bytes(), self.pedal.stored[57].to_bytes())
        ed.list.setCurrentItem(ed._item(57))
        QTest.keyClick(ed.list, Qt.Key_Delete)
        self.written(ed, 2)
        self.assertEqual((self.pedal.stored[57].to_bytes(), ed.name.text()), (ptcf.Patch.empty().to_bytes(), "Vazio"))

    def test_nothing_is_written_without_a_yes(self):
        ed = self.editor()
        self.yes(g6_editor.QMessageBox.No)
        ed._delete_patch(57)
        ed._swap_patches(57, 58)
        ed._move_patch(57, 60)
        ed._copy_patch(57, 58)
        self.quiet()
        self.assertEqual((len(self.questions), self.pedal.writes, ed.storing), (4, 0, False))

    def test_changes_of_the_open_patch_come_first(self):
        ed = self.editor()
        self.yes()
        ed.knobs[0][2].setValue(5)
        self.until(lambda: self.pedal.now.blocks[0].param(0) == 5)
        self.answer("Cancelar")
        ed._copy_patch(57, 58)
        self.quiet()
        self.assertEqual((self.pedal.writes, ed.changed), (0, True))
        self.answer("Salvar")
        ed._copy_patch(57, 58)
        self.written(ed, 2)
        self.assertEqual([self.pedal.stored[n].blocks[0].param(0) for n in (57, 58)], [5, 5])

    def test_what_the_pedal_has_is_what_moves(self):
        """The patch was stored again on the pedal after the reading."""
        ed = self.editor()
        self.yes()
        self.pedal.stored[60].name = "Newer"
        ed._copy_patch(60, 61)
        self.until(lambda: self.pedal.writes == 1 and ed.live == "on")
        self.assertEqual(self.pedal.stored[61].name, "Newer")

    def test_a_writing_that_stops_halfway(self):
        ed = self.editor()
        self.yes()
        self.warnings()
        memory = self.pedal.memory

        def second_fails(b):
            if b[0] == 0x45 and self.pedal.writes == 1:
                self.pedal.fault = "refuse"
            return memory(b)
        self.pedal.memory = second_fails
        ed._swap_patches(57, 58)
        self.until(lambda: self.warned and ed.live == "on")
        self.quiet(0.05)
        self.assertIn("parou no meio: 1 patch", self.warned[0])
        self.assertEqual((self.names(57, 58), ed.name.text(), ed._item(57).text(), self.win.flashing), (["Next", "Next"], "Next", "057   Next", False))
        self.pedal.memory, self.pedal.fault = memory, ""
        self.file(next((self.dir / "b").glob("*.zip")))              # the copy brings both back
        ed.btn_restore.click()
        self.until(lambda: self.names(57, 58) == ["Solo", "Next"] and not ed.storing and ed.live == "on")

    def test_export_and_import(self):
        ed = self.editor()
        self.yes()
        path = self.dir / "x.zptc"
        self.file(path)
        ed.knobs[0][2].setValue(5)
        self.type_name(ed, "Mine")
        ed.btn_export.click()
        p = ptcf.Patch(path.read_bytes())
        self.assertEqual((p.name, p.blocks[0].param(0), self.pedal.writes), ("Mine", 5, 0))
        self.answer("Descartar")
        self.pick(ed, 58)
        self.until(lambda: ed.number == 58 and ed.live == "on")
        before = self.pedal.stored[58].to_bytes()
        ed.btn_import.click()                                        # plays at once, not stored
        self.until(lambda: self.pedal.now.to_bytes() == p.to_bytes())
        self.quiet()
        self.assertEqual((ed.changed, ed.name.text(), self.pedal.writes, self.pedal.stored[58].to_bytes()), (True, "Mine", 0, before))
        self.assertNotIn("se perdem", self.questions[0])
        ed.discard()
        self.until(lambda: self.pedal.now.to_bytes() == before and not ed.changed and ed.live == "on")
        ed.knobs[0][2].setValue(1)
        self.type_name(ed, "Typed")
        ed.btn_import.click()
        self.until(lambda: self.pedal.now.to_bytes() == p.to_bytes())
        self.assertIn("se perdem", self.questions[1])
        self.assertEqual(ed.name.text(), "Mine")
        ed.btn_store.click()
        self.written(ed, 1)
        self.assertEqual((self.pedal.stored[58].to_bytes(), self.names(57)), (p.to_bytes(), ["Solo"]))

    def test_the_texts_of_a_patch_stay(self):
        """The pedal leaves them out of the patch being played."""
        texts = b"\x82\xc6a\0", b"The best drive sound.\0\0\0"
        first = ptcf.Patch(solo())
        first.texts = texts
        with mock.patch(f"{__name__}.solo", first.to_bytes):
            ed = self.editor()
        self.assertEqual(self.pedal.stored[57].texts, texts)
        self.yes()
        self.assertFalse(ed.changed)
        ed.knobs[0][2].setValue(5)
        self.until(lambda: self.pedal.now.blocks[0].param(0) == 5)
        self.quiet()
        ed.discard()
        self.until(lambda: self.pedal.now.blocks[0].param(0) == 72 and not ed.changed)
        ed._move_effect(0, 1)
        self.until(lambda: self.pedal.screen is not None)             # taken as played: its screen is drawn again
        self.quiet()
        self.assertNotIn("não aceitou", self.win.statusBar().currentMessage())
        ed.btn_store.click()
        self.written(ed, 1)
        self.assertEqual((self.pedal.stored[57].texts, ed.changed), (texts, False))
        path = self.dir / "x.zptc"
        self.file(path)
        ed.btn_export.click()
        self.assertEqual(ptcf.Patch(path.read_bytes()).texts, texts)
        other = ptcf.Patch(patch("Mine", HALL))
        other.texts = b"b\0\0\0", b"Other\0\0\0"
        path.write_bytes(other.to_bytes())
        ed.btn_import.click()
        self.until(lambda: self.pedal.now.name == "Mine")
        self.quiet()
        ed.btn_store.click()
        self.written(ed, 2)
        self.assertEqual(self.pedal.stored[57].to_bytes(), other.to_bytes())

    def imported(self):
        path = self.dir / "x.zptc"
        self.file(path)
        path.write_bytes(patch("Mine", HALL))
        return self.editor()

    def test_import_not_wanted(self):
        ed = self.imported()
        self.yes(g6_editor.QMessageBox.No)
        ed.btn_import.click()
        self.quiet()
        self.assertEqual((len(self.questions), self.pedal.plays, ed.changed, ed.name.text()), (1, 0, False, "Solo"))

    def test_import_with_the_old_name(self):
        ed = self.imported()
        self.yes()
        ed.btn_import.click()
        self.until(lambda: self.pedal.now.name == "Mine")
        self.type_name(ed, "Solo")
        self.assertEqual(ed.name.text(), "Solo")
        ed.btn_store.click()
        self.written(ed, 1)
        self.assertEqual((self.pedal.stored[57].name, self.pedal.stored[57].blocks[0].effect), ("Solo", HALL))

    def test_import_that_the_pedal_does_not_take(self):
        ed = self.imported()
        self.yes()
        self.pedal.stubborn = True
        with mock.patch.object(g6_control, "LOAD", 0.1):
            ed.btn_import.click()
            self.until(lambda: not ed.changed and ed.name.text() == "Solo")
        self.assertIn("não aceitou", self.win.statusBar().currentMessage())

    def test_import_when_the_pedal_changes_patches_meanwhile(self):
        ed = self.imported()

        def ask(*a):
            other = copy.deepcopy(self.pedal.stored[58])
            other.shown = {}                                    # as g6_control.Control.now gives it
            ed._opened(58, other, True)
            return g6_editor.QMessageBox.Yes
        with mock.patch.object(g6_editor.QMessageBox, "question", ask):
            ed.btn_import.click()
        self.assertEqual((ed.number, ed.name.text()), (58, self.pedal.stored[58].name))
        self.quiet()
        self.assertEqual(self.pedal.plays, 0)

    def test_import_refuses_what_the_pedal_cannot_take(self):
        ed = self.editor()
        self.yes()
        self.warnings()
        path = self.dir / "x.zptc"
        self.file(path)
        past = make("Past", [Block.new(HALL, (4095,))])
        half = make("Half", [Block.new(AMP), Block.new(0)])
        for data in (b"nothing", patch("Other", 0x01234567), patch("Heavy", *[AMP] * 9), b"", past, half):
            path.write_bytes(data)
            ed.btn_import.click()
        self.assertEqual((len(self.warned), self.questions, self.pedal.writes, self.pedal.plays), (6, [], 0, 0))
        self.assertIn("não tem", self.warned[1])
        self.assertIn("não cabe", self.warned[2])

    def test_back_up_all_and_restore(self):
        ed = self.editor()
        self.yes()
        path = self.dir / "all.zip"
        self.file(path)
        want = {n: p.to_bytes() for n, p in self.pedal.stored.items()}
        ed.btn_backup.click()
        self.assertTrue(self.win.flashing)
        self.until(lambda: path.exists() and ed.live == "on")
        self.assertEqual({n: p.to_bytes() for n, p in g6_patch.unpack(path).items()}, want)
        self.assertEqual((self.pedal.writes, self.win.flashing, len(list(self.dir.glob("*.part")))), (0, False, 0))
        self.pedal.stored[59].name = "Other"
        ed.btn_restore.click()
        self.written(ed, 239)
        self.assertIn("Estes ficam de fora:\n060 Nam: usa um efeito que esta G6 não tem", self.questions[0])     # no NAM LOADER on it
        self.assertEqual({n: p.to_bytes() for n, p in self.pedal.stored.items()}, want)

    def test_not_a_backup(self):
        ed = self.editor()
        self.yes()
        self.warnings()
        path = self.dir / "x.zip"
        self.file(path)
        path.write_bytes(b"nothing")
        ed.btn_restore.click()
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("241 A.zptc", solo())
        ed.btn_restore.click()
        self.assertEqual((len(self.warned), self.questions, self.pedal.writes), (2, [], 0))

    def test_confirm_before_saving(self):
        ed = self.editor()
        self.win.cfg["confirm_store"] = True
        ed.knobs[0][2].setValue(5)
        for answer, writes in ((g6_editor.QMessageBox.No, 0), (g6_editor.QMessageBox.Yes, 1)):
            with mock.patch.object(g6_editor.QMessageBox, "question", return_value=answer):
                ed.btn_store.click()
            self.quiet()
            self.assertEqual(self.pedal.writes, writes)

    def test_rename_with_changes_waits_for_them(self):
        ed = self.editor()
        ed.knobs[0][2].setValue(5)
        self.type_name(ed, "Lead")
        self.quiet()
        self.assertEqual((self.pedal.writes, ed.name.text(), self.dot(ed, 57)), (0, "Lead", True))
        ed.btn_discard.click()
        self.assertEqual(ed.name.text(), "Solo")
        self.quiet()
        ed.knobs[0][2].setValue(5)
        self.type_name(ed, "Lead")
        ed.knobs[0][2].setValue(72)                                     # only the name is left
        self.quiet()
        self.assertTrue(ed.changed)
        ed.btn_store.click()
        self.until(lambda: not ed.storing and ed.live == "on")
        self.assertEqual((self.pedal.stored[57].name, self.pedal.stored[57].blocks[0].param(0), ed.changed), ("Lead", 72, False))

    def test_a_stored_capture_number_reaches_the_firmware_page(self):
        ed = self.editor(60)
        self.assertEqual(self.page.state.plays(3), [])
        self.pedal.now.blocks[0].set_param(0, 3)                         # Model, turned on the pedal
        self.pedal.say(bytes.fromhex("64200100020300000000"))
        self.until(lambda: ed.changed)
        ed.btn_store.click()
        self.until(lambda: not ed.storing and ed.live == "on")
        self.assertEqual([p.n for p in self.page.state.plays(3)], [60])

    def test_unplugged(self):
        ed = self.editor()
        self.pedal.unplugged = True
        ed.knobs[0][2].setValue(5)
        self.until(lambda: ed.live == "off")
        self.assertEqual(self.page.phase, "lost")
        self.assertIn("A conexão com a G6 caiu", ed.banner_text.text())
        self.assertIn("clique em Conectar", ed.banner_text.text())
        self.assertFalse(ed.btn_discard.isEnabled() or ed.btn_read.isEnabled())

    def test_turned_off_and_on_and_connected_again(self):
        """With nothing being done here, the page still finds out; the button of the G3 and G5 brings the pedal back."""
        for silent in (False, True):                          # the port gives an error, or just no answer
            with self.subTest(silent=silent), mock.patch.object(g6_live, "ALIVE", 0.05):
                ed = self.editor()
                self.assertTrue(ed.btn_connect.isHidden())
                self.quiet()
                self.assertEqual(ed.live, "on")
                old = self.pedal
                old.unplugged = True
                if silent:
                    old.send = lambda m: None
                self.until(lambda: ed.live == "off")
                self.assertIn("desconectada", self.win.pill.text())
                self.assertFalse(ed.btn_connect.isHidden())
                self.pedal = LivePedal(self.port.patches, 58)
                ed.btn_connect.click()
                self.assertTrue(ed.btn_connect.isHidden())
                self.settle()
                self.until(lambda: ed.live == "on")
                self.assertEqual((ed.number, ed.btn_connect.isHidden(), ed.btn_read.isEnabled()), (58, True, True))
                self.assertIn("2.00", self.win.pill.text())
                self.win.g6_live.stop()

    def test_a_port_that_never_closes(self):
        """The dead pedal's port may hang on closing: Connect opens a new one all the same."""
        ed, real, hang = self.editor(), g6_live.connect, threading.Event()
        self.addCleanup(hang.set)
        self.win.g6_live.stop()

        @contextmanager
        def stuck():
            with real() as port:
                try:
                    yield port
                finally:
                    hang.wait(30)
        ed.live = "off"
        with mock.patch.object(g6_live, "connect", stuck):
            ed.resume()
            self.until(lambda: ed.live == "on")
            self.pedal.unplugged = True
            ed.knobs[0][2].setValue(5)
            self.until(lambda: ed.live == "off")
        self.pedal = LivePedal(self.port.patches, 57)
        ed.btn_connect.click()
        self.settle()
        self.until(lambda: ed.live == "on")

    def test_the_port_is_free_for_a_reading(self):
        ed = self.editor()
        ed.knobs[0][2].setValue(5)
        self.answer("Cancelar")
        ed.btn_read.click()
        self.assertEqual(self.page.phase, "ready")
        self.answer("Descartar")
        ports = []
        real = g6_editor.nam_setup.read_state
        with mock.patch.object(g6_editor.nam_setup, "read_state",
                               lambda *a: (ports.append(self.win.g6_live.thread.is_alive()), real(*a))[1]):
            ed.btn_read.click()
            self.settle()
        self.assertEqual((ports, self.pedal.now.blocks[0].param(0)), ([False], 72))
        self.until(lambda: ed.live == "on")
        self.assertEqual(self.opens, 2)

    def test_a_patch_chosen_on_the_pedal_does_not_lose_a_writing(self):
        ed = self.editor()
        done = []
        self.win.g6_live.stored.connect(lambda *a: done.append(a))
        real = g6_control.Control.settled

        def settled(c, *a):                                  # the writing is asked for while the change of patch settles
            if not ed.storing and not done:
                ed._begin("...")
                self.win.g6_live.put([60], lambda old, _: {60: ptcf.Patch.empty()}, self.dir / "b")
            return real(c, *a)
        with mock.patch.object(g6_control.Control, "settled", settled):
            self.pedal.step_on(58)
            self.until(lambda: done and not ed.storing and ed.live == "on")
        self.assertEqual((ed.number, self.pedal.writes), (58, 1))

    def test_a_question_answered_after_the_pedal_changed_patches(self):
        ed = self.editor()
        self.win.cfg["confirm_store"] = True

        def step(*_):
            self.pedal.step_on(58)
            self.until(lambda: ed.number == 58 and ed.live == "on")
            ed.knobs[0][2].setValue(3)
            return g6_editor.QMessageBox.Yes
        ed.knobs[0][2].setValue(5)
        with mock.patch.object(g6_editor.QMessageBox, "question", step):
            ed.btn_store.click()
        self.quiet()
        self.assertEqual((self.pedal.writes, ed.changed), (0, True))
        self.assertIn("mudou de patch", self.win.statusBar().currentMessage())

        def exec_(box):
            self.pedal.step_on(57)
            self.until(lambda: ed.number == 57 and ed.live == "on")
            next(b for b in box.buttons() if b.text() == "Salvar").click()
        with mock.patch.object(g6_editor.QMessageBox, "exec", exec_):
            self.assertFalse(ed.leave("..."))
        self.assertEqual(self.pedal.writes, 0)

    def test_discard_with_autosave_puts_the_stored_patch_back(self):
        ed = self.editor()
        want = self.pedal.stored[57].bare()
        ed.autosave.click()
        self.until(lambda: self.pedal.autosave == 1)
        for off in (False, True):                             # True: turned off after the changes were stored
            for change in (lambda: ed._move_effect(0, 2), lambda: ed.knobs[0][2].setValue(5)):
                change()
                self.until(lambda: self.pedal.now.bare() != want)
                self.quiet()
                self.assertTrue(ed.changed)
                if off:
                    ed.autosave.click()
                    self.until(lambda: self.pedal.autosave == 0)
                ed.discard()
                self.until(lambda: ed.live == "on" and not ed.undoing and self.pedal.now.bare() == want)
                self.quiet()
                self.assertEqual((ed.changed, ed.patches[56].bare(), ed.patch.bare(), self.pedal.stored[57].bare()), (False, want, want, want))
                if off:
                    ed.autosave.click()
                    self.until(lambda: self.pedal.autosave == 1)

    def test_discard_with_autosave_that_cannot_be_written(self):
        ed = self.editor()
        self.pedal.autosave = 1
        ed.knobs[0][2].setValue(5)
        self.until(lambda: self.pedal.stored[57].blocks[0].param(0) == 5)
        self.quiet()
        self.pedal.fault = "refuse"
        with mock.patch.object(g6_editor.QMessageBox, "warning") as told:
            ed.discard()
            self.until(lambda: told.called and ed.live == "on")
        self.assertEqual((ed.patch.blocks[0].param(0), ed.patches[56].blocks[0].param(0), ed.changed), (5, 5, False))

    def test_tempo_follows_after_a_typed_number(self):
        ed = self.editor()
        ed.tempo.lineEdit().selectAll()
        QTest.keyClicks(ed.tempo.lineEdit(), "150")
        self.assertTrue(ed.tempo.lineEdit().isModified())
        ed.tempo.clearFocus()
        from PySide6.QtGui import QFocusEvent
        self.app.sendEvent(ed.tempo, QFocusEvent(QFocusEvent.FocusOut))
        self.until(lambda: self.pedal.bpm == 150)
        self.quiet(0.1)
        self.pedal.bpm = 90
        self.pedal.say(bytes([0x64, 0x20, 0, 0x64, 2, 90, 0, 0, 0, 0]))
        self.until(lambda: ed.tempo.value() == 90)

    def test_a_refused_nam_writing_leaves_the_patches_working(self):
        ed = self.editor()
        self.page.phase, self.page.stage, self.page.lines = "writing", "check", []
        self.page._update()
        self.assertEqual(ed.live, "off")
        self.win.g6_live.stop()
        self.page._not_written(g6_editor.nam_setup.Blocked("active", "Nam"))
        self.until(lambda: ed.live == "on")
        self.assertIn("usa o NAM", self.page.note.text())
        self.page.phase = "writing"
        self.page._update()
        self.win.g6_live.stop()
        self.page._not_written(OSError("no answer"))         # it may be stuck: the user says when to try again
        self.quiet()
        self.assertEqual((ed.live, ed.btn_connect.isHidden()), ("off", False))
        self.assertIn("no answer", ed.banner_text.text())

    def test_the_updater_asks_before_it_starts(self):
        from app import settings_page
        ed, page = self.editor(), self.win.settings_page
        ed.knobs[0][2].setValue(5)
        staging = self.dir / "staging"
        page.update_info = {"version": "9.9.9"}
        calls = []
        with mock.patch.object(settings_page.updates, "can_self_update", lambda i: None), \
                mock.patch.object(settings_page.updates, "download", lambda i, log: (staging.mkdir(), staging)[1]), \
                mock.patch.object(settings_page.updates, "start_apply", calls.append), \
                mock.patch.object(settings_page.QMessageBox, "question", return_value=settings_page.QMessageBox.Yes):
            self.answer("Cancelar")
            page._update()
            self.until(lambda: not page.tasks)
            self.assertEqual((calls, staging.exists(), page.btn_update.isEnabled(), getattr(self.win, "updating", False)), ([], False, True, False))
            self.answer("Descartar")
            page._update()
            self.until(lambda: calls)
            self.quiet()
        self.assertEqual((len(self.asked), self.win.g6_live.running, self.pedal.now.blocks[0].param(0)), (1, False, 72))

    def test_local_data_has_the_g6_backups(self):
        from app import settings
        folder = self.dir / "all"
        folder.mkdir()
        ours = ["a.syx", "20261229-101112_G6_057 Solo.zptc", "20261229-101112_G6_3 patches.zip", "2026-12-29 1011 G6 todos os patches.zip"]
        for name in [*ours, "My G6 photos.zip", "notes.txt"]:
            (folder / name).write_bytes(b"x")
        self.assertEqual({f.name for f in settings.patch_files(folder)}, set(ours))
        self.editor()
        self.win.cfg["backup_dir"] = str(folder)
        page = self.win.settings_page
        self.assertEqual(page._data_size("backups"), 4)
        for key, check in page.data_checks.items():
            check.setChecked(key == "backups")
        with mock.patch.object(g6_editor.QMessageBox, "exec", lambda box: next(b for b in box.buttons() if b.text() == "Apagar").click()), \
                mock.patch.object(g6_editor.QMessageBox, "information"):
            page._clear_data()
        self.assertEqual({f.name for f in folder.iterdir()}, {"My G6 photos.zip", "notes.txt"})

    def test_close_and_change_pedal(self):
        ed = self.editor()
        ed.knobs[0][2].setValue(5)
        self.answer("Cancelar")
        self.assertFalse(self.win.close())
        self.win.show_start()
        self.assertEqual(self.win.root.currentIndex(), 1)
        self.answer("Descartar")
        self.win.show_start()
        self.assertEqual((self.win.g6_live.running, self.pedal.now.blocks[0].param(0)), (False, 72))
        self.win._enter()
        self.until(lambda: ed.live == "on" and self.win.g6_live.running)
        self.assertTrue(self.win.close())
        self.assertFalse(self.win.g6_live.running)


if __name__ == "__main__":
    unittest.main()
