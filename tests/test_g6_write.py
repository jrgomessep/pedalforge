"""Zoom G6: the file writer (g6/g6_write.py) against a fake pedal that follows the code of firmware 2.00."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "g6"), str(ROOT / "loader"), str(ROOT / "tests")]
import g6_read  # noqa: E402
import g6_write  # noqa: E402
import nam_file  # noqa: E402
import ptcf  # noqa: E402
import zd2  # noqa: E402
import zic  # noqa: E402
import zoom_usb  # noqa: E402
from test_g6_read import COMP, FakeG6, make  # noqa: E402

LIST, NAME, ID = "FLST_SEQ.ZT2", "PFPASS.ZD2", 0x07001000


def effect(effect_id=ID, size=2000, blocks=1):
    z = zd2.new(elf=b"\x91" * size, effect_id=effect_id, name="PF Pass", group="SFX", icon=b"i", text="t", load=8.2,
                params=b"{}", blocks=blocks)
    return z.to_bytes()


def row(name, effect_id):
    return name.encode().ljust(13, b"\0") + b"1.40\0\1" + effect_id.to_bytes(4, "little") + bytes(3)


def mark(tag, group):
    return tag + bytes([0, group]) + bytes(21)


FLST = b"".join([mark(b">>>", 1), row("COMP.ZD2", 0x01000010), mark(b"<<<", 1), mark(b">>>", 7),
                 row("STOCK.ZD2", 0x07000010), mark(b"<<<", 7)]) + bytes(26 * 40)


def code(n):
    return b"\x60\x03" + bytes((n & 0xFFFFFFFF) >> 7 * k & 0x7F for k in range(5))


def five(n):
    return bytes(n >> 7 * k & 0x7F for k in range(5))


class Pedal(FakeG6):
    """lose/fail: {(kind, how many of that kind before it)}; kinds: create, block, close, delete, reload."""

    def __init__(self, lose=(), fail=None, room=1 << 20):
        super().__init__()
        self.stored = {LIST: FLST, "COMP.ZD2": effect(0x01000010), "STOCK.ZD2": effect(0x07000010)}
        self.lose, self.fail, self.room, self.count = set(lose), dict(fail or {}), room, {}
        self.new, self.listing, self.last, self.shown, self.pick = None, None, 0, ["COMP.ZD2"], []
        self.corrupt = False
        self.data = make(blocks=[COMP]).ljust(808, b"\0")

    def say(self, kind, reply):
        self.queue.append(b"\xf0\x52\x00\x6e" + reply + b"\xf7")
        k = self.count[kind] = self.count.get(kind, 0) + 1
        if (kind, k) in self.lose:
            self.queue.pop()

    def fault(self, kind):
        return self.fail.pop((kind, self.count.get(kind, 0) + 1), 0)

    def send(self, m):
        m = bytes(m)
        b = m[4:-1]
        if m[1] == 0x7E or b[0] not in (0x60, 0x64) or self.hung:
            return super().send(m)
        if b[0] == 0x64:
            self.sent.append(m)
            if b[1] == 4:
                self.pick = list(self.shown)
                return self.say("list", b"\0\0")
            if not self.pick:
                return self.say("list", b"\x64\x07")
            rec = bytearray(22 + 11 * 2)
            name = self.pick.pop(0).encode()
            rec[:2], rec[2:2 + len(name)], rec[32] = b"\x64\x06", name, 2
            return self.say("list", bytes(rec))
        op, name = b[1], b[2:].split(b"\0")[0].decode("latin-1")
        if op == 5 and self.last != 0x20:
            return super().send(m)
        if op in range(0x20, 0x27):
            self.last = op
        if op == 0x20 and b[2] == 2 or op == 0x22 or op == 0x21 and self.new is None:
            if op == 0x20:
                self.code = 0 if b[12:-1].decode() in self.stored else -6
                if self.new is not None:
                    self.hung = True
                    return None
                if self.code:                                 # the base answers -1
                    self.sent.append(m)
                    return self.say("open", code(-6))
            if op == 0x21 and self.file is None:
                raise AssertionError("closed twice")
            return super().send(m)
        self.sent.append(m)
        if op == 5:
            self.queue.append(m[:4] + code(self.code) + b"\xf7")
        elif op == 0x20:
            name = b[12:-1].decode()
            if self.new is not None or self.file is not None:
                self.hung = True
                return None
            self.code = -7 if name in self.stored else -1 if self.listing is not None else self.fault("create")
            if not self.code:
                self.new = (name, b"")
            self.say("create", code(self.code) if self.code else b"\x60\x04\x20\0\0\4\0" + bytes(10))
        elif op == 0x23:
            size = zoom_usb.from7(b[7:12])
            block = zoom_usb.unpack7(b[12:-5])
            if self.new is None:
                return self.say("block", code(-1))
            if len(block) != size or b[-5:] != g6_read.crc5(block):
                return self.say("block", code(-100))
            bad = self.fault("block")
            if bad == -4 or self.used() + len(self.new[1]) + size > self.room:
                self.new = None                               # closed and deleted by the pedal itself
                return self.say("block", code(-4))
            if bad:
                return self.say("block", code(bad))
            self.new = (self.new[0], self.new[1] + block)
            self.say("block", b"\x60\x04\x23\0\0\4\0" + five(size) + bytes(5))
        elif op == 0x21:
            bad, (name, data), self.new = self.fault("close"), self.new, None
            if not bad:
                self.stored[name] = data[:-1] + b"?" if self.corrupt else data
                self.corrupt = False
            self.say("close", code(bad))
        elif op == 0x24:
            self.say("delete", code(0 if self.stored.pop(name, None) is not None else -6))
        elif op in (0x25, 0x26):
            if op == 0x25:
                self.listing = list(self.stored.items())
            if not self.listing:
                return self.say("dir", code(-6))
            name, data = self.listing.pop(0)
            self.say("dir", b"\x60\x04\x25\0\0\x17" + bytes(5) + name.encode().ljust(12, b"\0") + bytes(3)
                     + five(len(data)) + bytes(5))
        elif op == 0x27:
            self.listing = None
            self.say("dir", code(0))
        elif op == 0x29:
            self.say("free", b"\x60\x04\x29\0\0\x08\0" + five(self.room) + five(self.room - self.used()) + bytes(5))
        elif op == 9:
            ids = g6_write.entries(g6_write.list_rows(self.stored[LIST])) if LIST in self.stored else {}
            self.shown = [n for n in ids if n in self.stored]
            self.say("reload", b"\x60\x05\0")
        else:
            raise AssertionError(b.hex(" "))
        return None

    def used(self):
        return sum(map(len, self.stored.values()))

    def writes(self):
        return [m[4:6] for m in self.sent if m[4] == 0x60 and (m[5] in (9, 0x23, 0x24) or m[5:7] == b"\x20\x01")]


class WriterTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for p in (mock.patch.object(g6_write.zd2, "check", lambda d: (zd2.Zd2.parse(d), None)),
                  mock.patch.object(g6_read.time, "sleep", lambda s: None)):
            p.start()
            self.addCleanup(p.stop)
        # the fake answers at once: an empty queue is a lost answer
        real = g6_read.Reader.wait

        def wait(s, accept, timeout=0):
            while s.port.queue:                                      # a busy PC must not count as a lost answer
                if (r := real(s, accept, 0.005)) is not None:
                    return r
        p = mock.patch.object(g6_read.Reader, "wait", wait)
        p.start()
        self.addCleanup(p.stop)
        g6_read.save_all(Pedal(), self.dir, log=lambda s: None)

    def change(self, port, data=None, name=NAME, write=True, picture=None):
        self.log = []
        return g6_write.change(port, name, self.dir, data, write, self.log.append, picture)

    def test_full_backup(self):
        sums = json.loads((self.dir / "files.json").read_text())
        self.assertEqual({n: (self.dir / "files" / n).read_bytes() for n in sums}, Pedal().stored)
        self.assertEqual(sums[LIST]["sha256"], hashlib.sha256(FLST).hexdigest())

    def bad_patch(self, times):
        """A pedal whose patch 7 is damaged on the way that many times."""
        port, left = Pedal(), [times]

        def send(m):
            out = Pedal.send(port, m)
            if bytes(m)[4:-1] == g6_read.patch_request(6) and left[0]:
                left[0] -= 1
                r = bytearray(port.queue[-1])
                r[40] ^= 1
                port.queue[-1] = bytes(r)
            return out
        port.send = send
        return port

    def test_backup_with_a_bad_patch(self):
        g6_read.save_all(self.bad_patch(2), self.dir / "again", log=lambda s: None)      # read again, and good
        self.assertTrue(g6_write.load_backup(self.dir / "again"))
        with self.assertRaisesRegex(g6_read.G6Error, r"\[7\]"):
            g6_read.save_all(self.bad_patch(3), self.dir / "bad", log=lambda s: None)
        self.assertFalse((self.dir / "bad" / "files.json").exists())
        report = json.loads((self.dir / "g6.json").read_text())
        report["patches"][6]["crc_ok"] = False                                          # made by an earlier version
        (self.dir / "g6.json").write_text(json.dumps(report))
        with self.assertRaises(g6_read.G6Error):
            g6_write.load_backup(self.dir)

    def test_lost_answer_when_closing_a_read(self):
        """Another open could hang the pedal: nothing else is opened or deleted."""
        for lost in range(1, 6):
            port, closes, send = Pedal(), [0], Pedal.send

            def lose(m):
                if bytes(m)[4:-1] == g6_read.FILE_CLOSE and port.new is None:
                    closes[0] += 1
                    if closes[0] == lost:
                        return None
                return send(port, m)
            port.send = lose
            done = False
            try:
                done = self.change(port, effect())
            except g6_read.Unresolved:
                pass
            self.assertFalse(port.hung, lost)
            self.assertIn(LIST, port.stored, lost)
            self.assertEqual(done, closes[0] < lost, lost)
        self.assertTrue(done)                                  # every close of the installation was tried

    def test_checks_write_nothing(self):
        port = Pedal()
        self.assertFalse(self.change(port, effect(), write=False))
        self.assertEqual(port.writes(), [])

    def test_install_replace_and_remove(self):
        port, first = Pedal(), effect()
        self.assertTrue(self.change(port, first))
        self.assertEqual(port.stored[NAME], first)
        self.assertEqual(port.stored[LIST], g6_write.with_effect(FLST, NAME, "1.00", ID))
        self.assertEqual(len(port.stored[LIST]), len(FLST))
        self.assertIn(NAME, port.shown)
        second = effect(size=3000)
        self.change(port, second)
        self.assertEqual(port.stored[NAME], second)
        self.change(port)
        self.assertEqual(port.stored, Pedal().stored)
        self.assertEqual(port.sent[-1][4:-1], g6_read.PC_OFF)
        self.assertFalse(port.hung)

    def test_same_file_moves_to_another_category(self):
        port, moved = Pedal(), 0x01001000
        self.change(port, effect())
        self.change(port, effect(moved))
        listed = g6_write.entries(g6_write.list_rows(port.stored[LIST]))
        self.assertEqual((listed[NAME], len(listed)), (moved, 3))
        self.assertEqual(port.stored[LIST], g6_write.with_effect(FLST, NAME, "1.00", moved))
        for used in (ID, moved):                               # neither the old id nor the new one may be in a patch
            port = Pedal()
            self.change(port, effect())
            port.data = make(blocks=[ptcf.Block.new(used)]).ljust(808, b"\0")
            before = dict(port.stored)
            with self.assertRaisesRegex(g6_write.G6Error, "stored patches use this effect"):
                self.change(port, effect(moved))
            self.assertEqual(port.stored, before)

    def test_picture(self):
        port, tile, other = Pedal(), zic.nam_tile("JCM800"), zic.nam_tile("5150")
        self.change(port, effect(), picture=tile)
        self.assertEqual(port.stored["PFPASS.ZIC"], tile)
        self.assertNotIn(b"PFPASS.ZIC", port.stored[LIST])
        self.change(port, effect(), picture=other)
        self.change(port, effect(size=2500))                   # no picture given: the old one stays
        self.assertEqual(port.stored["PFPASS.ZIC"], other)
        self.change(port, effect(0x07001001), "PFHALF.ZD2")    # ours, although it is not in the backup
        self.change(port, name="PFHALF.ZD2")
        self.change(port)
        self.assertEqual(port.stored, Pedal().stored)
        with self.assertRaises(zic.ZicError):
            self.change(port, effect(), picture=tile[:-1])
        self.assertFalse(self.change(port, effect(blocks=2), write=False, picture=zic.loader_tile()))
        for blocks, wrong in ((1, zic.loader_tile()), (2, tile)):
            with self.assertRaisesRegex(g6_write.G6Error, "picture must be"):
                self.change(port, effect(blocks=blocks), picture=wrong)
        with self.assertRaisesRegex(g6_write.Unresolved, "list on the pedal is unchanged"):
            self.change(Pedal(fail={("close", 2): -3}), effect(), picture=tile)

    def test_refusals(self):
        used = Pedal()
        used.data = make(blocks=[ptcf.Block.new(ID)]).ljust(808, b"\0")
        newer, other = Pedal(), Pedal()
        newer.stored["NEW.ZD2"] = b"x"
        with_name = Pedal()
        with_name.stored[NAME] = effect(0x07000020)
        other.send = lambda m, s=other.send: (s(m), other.queue and other.queue.append(
            other.queue.pop().replace(b"2.00", b"2.10")))
        for port, data, name, why in ((Pedal(), effect(0x07000020), NAME, "not one of ours"),
                                      (Pedal(), effect(), "COMP.ZD2", "not one of our effects"),
                                      (Pedal(), None, "STOCK.ZD2", "not one of our effects"),
                                      (Pedal(), None, NAME, "not on the pedal"),
                                      (Pedal(), effect(0x0F001000), NAME, "no group 15"),
                                      (Pedal(room=50000), effect(), NAME, "needed"),
                                      (used, effect(), NAME, "stored patches use"),
                                      (newer, effect(), NAME, "not in the backup"),
                                      (with_name, effect(), NAME, "not one of our effects"),
                                      (other, effect(), NAME, "firmware 2.10")):
            with self.subTest(why), self.assertRaisesRegex(g6_read.G6Error, why):
                self.change(port, data, name)
            self.assertEqual(port.writes(), [])
        for name in ("G6.ZUF", "../X.ZD2", LIST, "TOOLONGNAME.ZD2"):
            with self.assertRaises(ValueError):
                self.change(Pedal(), effect(), name)

    def test_damaged_backup(self):
        (self.dir / "files" / "COMP.ZD2").write_bytes(b"x")
        with self.assertRaisesRegex(g6_read.G6Error, "damaged"):
            self.change(Pedal(), effect())
        (self.dir / "files.json").unlink()
        with self.assertRaisesRegex(g6_read.G6Error, "not a full backup"):
            self.change(Pedal(), effect())

    def test_failed_effect_leaves_the_pedal_as_it_was(self):
        for kw in ({"fail": {("block", 2): -4}}, {"fail": {("block", 3): -3}}, {"lose": {("block", 2)}},
                   {"fail": {("close", 1): -3}}, {"fail": {("create", 1): -4}}, {"lose": {("delete", 1)}}):
            with self.subTest(kw):
                port = Pedal(**kw)
                with self.assertRaisesRegex(g6_write.Unresolved, "list on the pedal is unchanged"):
                    self.change(port, effect())
                self.assertEqual(port.stored, Pedal().stored)
                self.assertFalse(port.hung)
                self.assertIsNone(port.new)

    def test_different_readback_is_removed(self):
        port = Pedal()
        port.corrupt = True
        with self.assertRaisesRegex(g6_read.G6Error, "read back is different"):
            self.change(port, effect())
        self.assertEqual(port.stored, Pedal().stored)

    def test_lost_create_answer_is_recovered(self):
        port = Pedal(lose={("create", 1)})
        self.assertTrue(self.change(port, effect()))

    def test_lost_close_answer_opens_nothing_more(self):
        port = Pedal(lose={("close", 1)})
        with self.assertRaisesRegex(g6_write.Unresolved, "may still be open"):
            self.change(port, effect())
        last = max(k for k, m in enumerate(port.sent) if m[4:6] == b"\x60\x21")
        self.assertFalse([m for m in port.sent[last + 1:] if m[4] == 0x60])
        self.assertEqual(port.stored[LIST], FLST)

    def test_effect_list_is_written_again_after_an_error(self):
        blocks = -(-len(effect()) // g6_write.BLOCK)
        for kw in ({"fail": {("block", blocks + 1): -3}}, {"lose": {("block", blocks + 2)}},
                   {"fail": {("close", 2): -3}}):
            with self.subTest(kw):
                port = Pedal(**kw)
                self.assertTrue(self.change(port, effect()))
                self.assertEqual(port.stored[LIST], g6_write.with_effect(FLST, NAME, "1.00", ID))

    def test_effect_list_that_cannot_be_written(self):
        blocks = -(-len(effect()) // g6_write.BLOCK)
        port = Pedal(fail={("block", blocks + k): -3 for k in (1, 2, 3)})
        with self.assertRaisesRegex(g6_write.Unresolved, "could not be checked"):
            self.change(port, effect())
        self.assertFalse(port.hung)

    def test_lost_reload_answer(self):
        with self.assertRaisesRegex(g6_write.Unresolved, "files are written"):
            self.change(Pedal(lose={("reload", 1)}), effect())

    def test_late_effect_list_after_the_reload(self):
        port = Pedal(lose={("list", 1), ("list", 2)})                # seen on a real G6
        self.assertTrue(self.change(port, effect()))
        self.assertEqual(len([k for k in port.writes() if k == g6_write.RELOAD]), 1)
        port = Pedal(lose={("list", k) for k in range(1, 9)})
        with self.assertRaisesRegex(g6_write.Unchecked, "files are written"):
            self.change(port, effect())
        self.assertEqual(port.stored[NAME], effect())

    def test_only_these_writes_are_allowed(self):
        w = g6_write.Writer(Pedal(), NAME)
        for body in (b"\x60\x10", b"\x60\x24COMP.ZD2\0", b"\x60\x20\x01" + bytes(9) + b"G6.ZUF\0",
                     b"\x60\x20\x03" + bytes(9) + b"PFPASS.ZD2\0", b"\x45\0\0\0\0\0\0", b"\x56", b"\x64\x20\0"):
            with self.assertRaisesRegex(g6_read.G6Error, "refused"):
                w.send(body)
        self.assertEqual(w.port.sent, [])

    def test_capture(self):
        port, log = Pedal(), []
        port.shown = ["COMP.ZD2", "STOCK.ZD2"]                       # as after a reload
        first, second = (nam_file.pack(n, [v] * nam_file.WEIGHTS) for n, v in (("Jcm800", .5), ("5150 Red", .25)))

        def go(data, write=True, name="PNAM07.ZD2"):
            return g6_write.change_capture(port, name, self.dir, data, write, log.append)
        self.assertFalse(go(first, write=False))
        self.assertEqual(port.writes(), [])
        self.assertTrue(go(first))
        self.assertTrue(go(second))
        self.assertTrue(go(first, name="PNAM12.ZD2"))
        self.assertEqual(port.stored, {**Pedal().stored, "PNAM07.ZD2": second, "PNAM12.ZD2": first})
        self.assertEqual(g6_write.captures(port), [(7, "5150 Red"), (12, "Jcm800")])
        self.assertTrue(self.change(port, effect()))                 # captures do not get in the way of an effect
        self.change(port)
        go(None)
        go(None, name="PNAM12.ZD2")
        self.assertEqual(port.stored, Pedal().stored)
        self.assertFalse(port.hung)

    def test_capture_refused(self):
        good = nam_file.pack("x", [.5] * nam_file.WEIGHTS)
        stock = Pedal()
        stock.stored["PNAM07.ZD2"] = effect()
        for port, name, data in ((Pedal(), "PNAM07.ZD2", good + b"\0"), (Pedal(), "PNAM07.ZD2", effect()),
                                 (Pedal(), "COMP.ZD2", good), (Pedal(), "COMP.ZD2", None), (Pedal(), "PNAM07.ZD2", None),
                                 (Pedal(room=50000), "PNAM07.ZD2", good), (stock, "PNAM07.ZD2", good)):
            with self.assertRaises((g6_read.G6Error, nam_file.NamFileError)):
                g6_write.change_capture(port, name, self.dir, data, True, lambda s: None)
            self.assertEqual(port.writes(), [])
        with self.assertRaises(g6_read.G6Error):
            self.change(Pedal(), effect(), name="PNAM07.ZD2")

    def test_capture_that_changes_the_effects(self):
        port = Pedal()                                               # COMP.ZD2 alone before the reload, both after
        with self.assertRaisesRegex(g6_read.G6Error, "not the same as before"):
            g6_write.change_capture(port, "PNAM07.ZD2", self.dir, nam_file.pack("x", [.5] * nam_file.WEIGHTS), True, lambda s: None)

    def test_capture_failures_leave_nothing(self):
        good = nam_file.pack("x", [.5] * nam_file.WEIGHTS)
        for fail in ({("block", 3): -3}, {("block", 3): -4}, {("close", 1): -3}, {("create", 1): -1}):
            port = Pedal(fail=fail)
            with self.assertRaisesRegex(g6_write.Unresolved, "not touched"):
                g6_write.change_capture(port, "PNAM07.ZD2", self.dir, good, True, lambda s: None)
            self.assertEqual(port.stored, Pedal().stored)
            self.assertFalse(port.hung)

    def test_bad_effect_lists(self):
        for bad in (b"", FLST[:-1], FLST[26:], FLST[:26 * 5] + bytes(26 * 3), bytes(26) + FLST,
                    FLST.replace(b"STOCK.ZD2", b"COMP.ZD2\0")):
            with self.assertRaises(g6_read.G6Error):
                g6_write.list_rows(bad)


if __name__ == "__main__":
    unittest.main()
