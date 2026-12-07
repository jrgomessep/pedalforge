"""The live connection against a fake G5 that answers as firmware 1.20 does (g5/docs/g5_midi_1.20.md):
identity, editor mode, 28/29 dump, 31 parameters, 08/09 memory by bank and position, Bank Select +
Program Change. Checks that the app reads, selects, edits, stores and renames G5 patches with the
G5's layout (138 bytes, 9 slots, 297 patches) and never sends the G3's store (32)."""
import random
import sys
import threading
import time
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCoreApplication  # noqa: E402

from app import effects, live, patch  # noqa: E402

MODEL = 0x5B


def random_patch(rng, n, fx):
    usable = [e for e in fx.values() if not e.hidden and not e.empty and not e.zpedal]
    pedal = [e for e in fx.values() if not e.hidden and not e.empty and e.zpedal]    # slot 9 only
    data = bytearray(patch.G5.size)
    p = patch.Patch([], 100, f"P{n:03d}", bytes(data), patch.G5)
    for k in range(9):
        if k == 8:
            e = rng.choice(pedal) if rng.random() < 0.6 else fx[effects.G5_EMPTY]
        else:
            e = rng.choice(usable) if rng.random() < 0.6 else fx[effects.THRU]
        knobs = [rng.randint(0, mx) for _, mx, _ in e.params] + [0] * (9 - len(e.params))
        p.slots.append(patch.Slot(rng.random() < 0.8, e.id, knobs))
    p.level = rng.randint(60, 120)
    return p


class FakeG5:
    """Stands in for live.LivePort: answers what the app sends, like a G5 would."""
    name = "ZOOM G Series (fake G5)"

    def __init__(self, _name="ZOOM"):
        rng = random.Random(5)
        fx = effects.load(pedal="g5")
        self.mem = {n: random_patch(rng, n, fx) for n in range(patch.G5.patches)}
        self.current = patch.Patch.from_dump(self.mem[0].to_message(MODEL))
        self.bank = [0, 0]
        self.inbox = []
        self.lock = threading.Lock()
        self.sent = []                                  # every SysEx command byte received
        FakeG5.last = self

    def _reply(self, msg):
        with self.lock:
            self.inbox.append(bytes(msg))

    def send(self, m):
        m = bytes(m)
        if m[:2] == b"\xF0\x7E":                        # identity
            self._reply(bytes([0xF0, 0x7E, 0x00, 0x06, 0x02, 0x52, MODEL, 0, 0, 0]) + b"1.20" + b"\xF7")
            return
        assert m[:4] == bytes([0xF0, 0x52, 0x00, MODEL]), m.hex()
        cmd = m[4]
        self.sent.append(cmd)
        if cmd == 0x29:
            self._reply(self.current.to_message(MODEL))
        elif cmd == 0x28:
            self.current = patch.Patch.from_dump(m)
        elif cmd == 0x31:
            slot, prm, value = m[5], m[6], m[7] | m[8] << 7
            s = self.current.slots[slot]
            if prm == 0:
                s.on = bool(value)
            elif prm == 1:
                s.effect = value
            else:
                s.knobs[prm - 2] = value
        elif cmd == 0x09:
            n = ((m[5] << 7) | m[6]) * 3 + m[7]
            assert 0 <= n < 297 and m[7] < 3, m.hex()
            self._reply(patch.memory_write(MODEL, n, self.mem[n]))
        elif cmd == 0x08:
            n = ((m[5] << 7) | m[6]) * 3 + m[7]
            got = patch.parse_memory(m, MODEL)
            assert got is not None and got[0] == n and m[8] | m[9] << 7 == 138
            self.mem[n] = got[1]
            self._reply(bytes([0xF0, 0x52, 0x00, MODEL, 0x00, 0x00, 0xF7]))
        elif cmd == 0x32:
            raise AssertionError("the G3's store (32) was sent to a G5")

    def short(self, *data):
        st, a = data[0], data[1]
        if st & 0xF0 == 0xB0 and a in (0x00, 0x20):
            self.bank[0 if a == 0 else 1] = data[2]
        elif st & 0xF0 == 0xC0:
            n = ((self.bank[0] << 7) | self.bank[1]) * 3 + a
            self.current = patch.Patch.from_dump(self.mem[n].to_message(MODEL))

    def recv(self, timeout):
        end = time.monotonic() + timeout
        while True:
            with self.lock:
                if self.inbox:
                    return self.inbox.pop(0)
            if time.monotonic() >= end:
                return None
            time.sleep(0.001)

    def close(self):
        pass


class G5LiveTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def wait(self, cond, timeout=8.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.app.processEvents()
            if cond():
                return True
            time.sleep(0.005)
        self.fail("timed out")

    def test_g5_session(self):
        orig = live.LivePort
        live.LivePort = FakeG5
        lv = live.Live()
        loaded, names = [], {}
        lv.patch_loaded.connect(lambda n, p: loaded.append((n, p)))
        lv.patch_named.connect(lambda n, name: names.__setitem__(n, name))
        try:
            lv.connect()
            self.wait(lambda: len(names) == 297 and loaded)
            fake = FakeG5.last
            self.assertIs(lv.spec, patch.G5)
            self.assertEqual(names[296], "P296")
            self.assertEqual(len(loaded[-1][1].slots), 9)

            lv.select_patch(200)                        # bank 66, program 2
            self.wait(lambda: loaded[-1][0] == 200 and loaded[-1][1].name == "P200")
            self.assertEqual(fake.bank, [0, 66])

            lv.set_param(8, 10, 7)                      # 9th slot, 9th knob
            self.wait(lambda: fake.current.slots[8].knobs[8] == 7)

            p = loaded[-1][1]                           # the editor keeps its copy in step with the knobs
            p.slots[8].knobs[8] = 7
            p.name = "Renamed"
            lv.send_patch(p)
            lv.store(200)                               # G5: written with 08, not 32
            self.wait(lambda: fake.mem[200].name == "Renamed")
            self.assertEqual(fake.mem[200].slots[8].knobs[8], 7)

            other = patch.Patch.from_dump(fake.mem[5].to_message(MODEL))
            other.name = "List name"
            lv.replace_patch(5, other, ROOT / "tests" / "_g5_backups", "renomear")
            self.wait(lambda: fake.mem[5].name == "List name")
            self.assertNotIn(0x32, fake.sent)
        finally:
            lv.disconnect()
            live.LivePort = orig
            for f in (ROOT / "tests" / "_g5_backups").glob("*.syx"):
                f.unlink()
            if (ROOT / "tests" / "_g5_backups").exists():
                (ROOT / "tests" / "_g5_backups").rmdir()


class G5LayoutTest(unittest.TestCase):
    def test_round_trip_and_addresses(self):
        rng = random.Random(1)
        fx = effects.load(pedal="g5")
        for n in (0, 1, 2, 3, 127, 128, 296):
            p = random_patch(rng, n, fx)
            msg = patch.memory_write(MODEL, n, p)
            self.assertEqual(msg[5:8], bytes([n // 3 >> 7, n // 3 & 0x7F, n % 3]))
            self.assertEqual(msg[8:10], b"\x0A\x01")                    # 138
            got = patch.parse_memory(msg, MODEL)
            self.assertEqual(got[0], n)
            self.assertEqual(got[1].to_bytes(), p.to_bytes())
            check = sum(b << (7 * i) for i, b in enumerate(msg[-6:-1]))
            self.assertEqual(check, zlib.crc32(p.to_bytes()) ^ 0xFFFFFFFF)
        self.assertEqual(patch.select(MODEL, 296), [(0xB0, 0, 0), (0xB0, 0x20, 98), (0xC0, 2)])
        self.assertEqual(patch.select(0x5A, 57), [(0xB0, 0, 0), (0xB0, 0x20, 0), (0xC0, 57)])
        self.assertEqual(patch.label(296, "g5"), "99-3")

    def test_params_that_freeze_the_g5_are_never_sent(self):
        for slot in (9, 10):
            self.assertFalse(patch.param_allowed(MODEL, slot, 11))
            with self.assertRaises(ValueError):
                patch.param(MODEL, slot, 11, 1)
        self.assertTrue(patch.param_allowed(MODEL, 9, 2))                  # patch level
        self.assertTrue(patch.param_allowed(0x5A, 9, 11))                  # not a G5
        sent = []
        port = type("P", (), {"send": lambda self, m: sent.append(m)})()
        worker = type("W", (), {"model": MODEL})()
        live.Live._send_param(worker, port, 9, 11, 1, 0)
        live.Live._send_param(worker, port, 9, 2, 50, 0)
        self.assertEqual(sent, [patch.param(MODEL, 9, 2, 50)])


if __name__ == "__main__":
    unittest.main()


class G5FindingsTest(unittest.TestCase):
    """What the G5 itself showed on 06/12/2026."""

    def test_never_used_patch(self):
        raw = bytearray(patch.G5.size)              # a never-used patch: zeros where the name goes
        for k in range(8):
            raw[12 * k] = effects.THRU << 1
        raw[96:98] = bytes([0x25, 0x01])            # slot 9: Custom (146), on
        p = patch.Patch.from_dump(bytes([0xF0, 0x52, 0x00, MODEL, 0x28]) + patch.pack7(bytes(raw)) + bytes([0xF7]))
        self.assertEqual(p.name, "")
        self.assertEqual(p.slots[8].effect, 146)
        loaded = patch.Patch.from_dump(p.to_message(MODEL))
        loaded.slots[8].on = False                  # the pedal loads it with slot 9 off
        self.assertTrue(p.same_content(loaded))

    def test_empty_ids(self):
        fx = effects.load(pedal="g5")
        self.assertTrue(fx[effects.G5_EMPTY].empty and fx[effects.THRU].empty)
        self.assertEqual(fx[effects.G5_EMPTY].name, fx[effects.THRU].name)
        self.assertEqual(fx[161].budget, 0.0)       # Echo-Z: slot 9 has DSP of its own


class Slot9PerPedalTest(unittest.TestCase):
    """What ID 9 is, kept per pedal: a G3 with NAM must not turn the G5's CabIR into a Bomber."""

    def test_each_pedal_keeps_its_own(self):
        from app import settings
        cfg = dict(settings.DEFAULTS)
        settings.set_slot9(cfg, "g3", "nam_full", ["A", "B"])
        self.assertEqual(settings.slot9(cfg, "g3"), ("nam_full", ["A", "B"]))
        self.assertEqual(settings.slot9(cfg, "g5"), ("cabir", None))
        settings.set_slot9(cfg, "g5", "cabir", ["MARSHA G12", "ORANGE 4x12"])
        self.assertEqual(settings.slot9(cfg, "g5")[1], ["MARSHA G12", "ORANGE 4x12"])
        self.assertEqual(settings.slot9(cfg, "g3")[0], "nam_full")
        cfg["slot9_g5"] = "nam_eco"                 # no NAM image for the G5: read as CabIR
        self.assertEqual(settings.slot9(cfg, "g5")[0], "cabir")

    def test_g5_cabir_catalogue(self):
        fx = effects.load(pedal="g5")
        cat = effects.catalogue_for(fx, "cabir", None, 14)
        self.assertEqual(cat[effects.CABIR_ID].name, "CabIR")
        self.assertEqual([p[:2] for p in cat[effects.CABIR_ID].params], [("IR", 13), ("HPF", 10), ("LPF", 10), ("Level", 150)])
        self.assertEqual(effects.catalogue_for(fx, "cabir", ["a"] * 5, 14)[effects.CABIR_ID].params[0][1], 4)
