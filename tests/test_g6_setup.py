"""Zoom G6: NAM LOADER / NAM LITE with a chosen DSP load (g6/nam_setup.py), against the fake pedal of test_g6_write."""
import json
import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "g6"), str(ROOT / "loader"), str(ROOT / "tests")]
import g6_read  # noqa: E402
import g6_write  # noqa: E402
import nam_file  # noqa: E402
import nam_setup as ns  # noqa: E402
import zd2  # noqa: E402
import zic  # noqa: E402
import zoom_usb  # noqa: E402
from ptcf import SECOND_HALF, Block  # noqa: E402
from test_g6_read import make  # noqa: E402
from test_g6_write import FLST, LIST, Pedal, mark  # noqa: E402

LOADER, LITE = ns.EFFECTS["loader"][1], ns.EFFECTS["lite"][1]
HALL, DRIVE, IR = 0x09000010, 0x03000010, 0x1B000012       # any stock ids: their loads are set in setUp
HEAD = bytes([0xF0, 0x52, 0x00, 0x6E])


def capture(name, weight=0.5):
    return nam_file.pack(name, [weight] * nam_file.WEIGHTS)


def patch(name, *ids, model=0):
    blocks = []
    for i in ids:
        blocks += [Block.new(i, (model,) if i in (LOADER, LITE) else ())] + [Block.new(SECOND_HALF)] * (i == LOADER)
    return make(name, blocks).ljust(808, b"\0")


class G6(Pedal):
    """The fake pedal with different patches, an open patch and a group for the amps."""

    def __init__(self, patches=None, active=None, **kw):
        super().__init__(room=1 << 21, **kw)
        self.stored[LIST] = mark(b">>>", 4) + mark(b"<<<", 4) + FLST[:-52]
        self.patches, self.empty = patches or {}, patch("Empty")
        self.shown = ["COMP.ZD2", "STOCK.ZD2"]
        self.active_patch = active or self.empty

    def send(self, m):
        b = bytes(m)[4:-1]
        if b[:1] == b"\x46":
            self.data = self.patches.get(b[3] * 4 + b[5] + 1, self.empty)
        if b == g6_read.ACTIVE:
            self.sent.append(bytes(m))
            self.queue.append(HEAD + b"\x64\x12\x01\0\0" + bytes(zoom_usb.pack7(self.active_patch))
                              + g6_read.crc5(self.active_patch) + b"\xf7")
            return None
        if b == g6_read.OK:
            return None
        return super().send(m)


class FilesTest(unittest.TestCase):
    def test_bundled_effects(self):
        for key, (_, effect_id, label) in ns.EFFECTS.items():
            for option, load in ns.LOADS.items():
                z, _ = zd2.check(ns.effect_file(key, option))
                self.assertEqual((z.id, z.name, z.load), (effect_id, label, load))
                self.assertEqual(ns.declared_load(ns.effect_file(key, option)), load)
                width = zic.WIDE if z.header[0x58] == 2 else zic.WIDTH
                self.assertEqual(zic.decode(ns.picture(key))[:2], (width, zic.HEIGHT))

    def test_the_options_differ_only_in_the_load(self):
        for key in ns.EFFECTS:
            a, b = (zd2.Zd2.parse(ns.effect_file(key, o)) for o in ns.LOADS)
            self.assertEqual({t for t in a.parts if a.parts[t] != b.parts[t]}, {b"INFO"})

    def test_as_the_builder(self):
        text = (ROOT / "g6" / "build_nam.py").read_text(encoding="utf-8")       # importing it needs the G3 tools
        self.assertIn('LOADS = {"full": %s, "small": %s}' % (ns.LOADS["full"], ns.LOADS["small"]), text)

    def test_stock_loads(self):
        shown = json.loads((ROOT / "g6" / "effects.json").read_text(encoding="utf-8"))
        self.assertEqual({int(k, 16) for k in shown}, set(ns.STOCK))
        for k, e in shown.items():                             # the rounded percentages come from another project
            self.assertLess(abs(e["load"] - 100 * ns.STOCK[int(k, 16)] / ns.LIMIT), 1, e["name"])

    def test_percent(self):
        self.assertEqual([ns.percent(v) for v in (309.95, 310, 310.5, 339)], [99, 100, 101, 110])


class SetupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        real = g6_read.Reader.wait

        def wait(s, accept, timeout=0):                        # the fake answers at once: an empty queue is a lost answer
            while s.port.queue:
                if (r := real(s, accept, 0.005)) is not None:
                    return r
        for p in (mock.patch.object(g6_read.time, "sleep", lambda s: None), mock.patch.object(g6_read.Reader, "wait", wait),
                  mock.patch.dict(ns.STOCK, {HALL: 100.0, DRIVE: 70.0})):
            p.start()
            self.addCleanup(p.stop)

    def install(self, port, keys=("loader",), option="full", **kw):
        self.stages = []
        return ns.install(lambda: nullcontext(port), list(keys), option, self.dir, self.stages.append, **kw)

    def with_nam(self, option="small", keys=("loader",), **kw):
        port = G6(**kw)
        patches, port.patches = port.patches, {}
        self.install(port, keys, option)
        port.patches = patches
        port.sent.clear()
        return port

    def test_first_install(self):
        port = G6()
        self.assertEqual((ns.read_state(port).installed, port.writes()), ({}, []))
        state = self.install(port)
        self.assertEqual((state.installed, state.option, self.stages), ({"loader": 150.0}, "full", ["check", "backup", "write"]))
        self.assertEqual(port.stored["PFREAD.ZD2"], ns.effect_file("loader", "full"))
        self.assertEqual(port.stored["PFREAD.ZIC"], ns.picture("loader"))
        self.assertEqual(ns.read_state(port), state)
        self.assertTrue(state.is_done(["loader"], "full"))
        self.assertFalse(state.is_done(["loader"], "small") or state.is_done(["loader", "lite"], "full"))
        self.assertFalse(port.hung)

    def test_the_backup_is_used_again(self):
        port = G6()
        self.install(port)
        self.install(port, option="small")
        self.assertEqual(len(list(self.dir.iterdir())), 1)
        port.stored["NEW.ZD2"] = b"added with Guitar Lab"
        with mock.patch.object(ns.time, "strftime", lambda f: "99999999-000000"):
            self.install(port)
        self.assertEqual(len(list(self.dir.iterdir())), 2)

    def test_change_with_the_effect_in_a_patch(self):
        port = self.with_nam(patches={12: patch("Lead", LOADER, HALL)})
        state = self.install(port, option="full")
        self.assertEqual((state.option, port.stored["PFREAD.ZD2"]), ("full", ns.effect_file("loader", "full")))

    def test_patches_that_do_not_fit(self):
        port = self.with_nam(patches={12: patch("Lead", LOADER, HALL, DRIVE), 35: patch("Clean", LOADER, HALL),
                                      40: patch("Other", HALL, HALL, HALL)})
        bad = ns.misfits(ns.read_state(port), "full")
        self.assertEqual(bad, [ns.Misfit(12, "Lead", 91, 104)])       # 283 and 320 of 310
        with self.assertRaises(ns.Blocked) as e:
            self.install(port, option="full")
        self.assertEqual((e.exception.why, e.exception.detail, port.writes()), ("fit", bad, []))

    def test_exactly_310_does_not_fit(self):
        for load, fits in ((160.0, False), (159.9, True)):
            state = ns.State("G6", "2.00", patches=[ns.NamPatch(1, "x", load, {"loader": 1})])
            self.assertEqual(ns.misfits(state, "full") == [], fits)

    def test_irs_and_both_effects_count(self):
        port = self.with_nam(keys=("loader", "lite"), patches={1: patch("IR", LOADER, IR, HALL), 2: patch("Two", LOADER, LITE)})
        self.assertEqual([(m.n, m.before, m.after) for m in ns.misfits(ns.read_state(port), "full")], [(1, 95, 108)])
        port.patches[2] = patch("Two", LOADER, LITE, DRIVE)
        self.assertEqual([m.n for m in ns.misfits(ns.read_state(port), "full")], [1, 2])

    def test_effect_that_is_not_stock(self):
        port = self.with_nam(patches={1: patch("New", LOADER, 0x01000077)})
        self.assertEqual(ns.misfits(ns.read_state(port), "small"), [])                  # its NAM's load stays as it is
        self.assertEqual(ns.misfits(ns.read_state(port), "full"), [ns.Misfit(1, "New", None, None)])
        port.stored["NEW.ZD2"] = zd2.new(elf=b"\x91" * 100, effect_id=0x01000077, name="New", group="DYN", icon=b"i", text="t",
                                         load=20, params=b"{}").to_bytes()
        port.stored[LIST] = g6_write.with_effect(port.stored[LIST], "NEW.ZD2", "1.00", 0x01000077)
        self.assertEqual(ns.read_state(port).patches[0].others, 20)

    def test_backup_has_the_patches_of_now(self):
        port = self.with_nam()
        first, = self.dir.iterdir()
        port.patches = {5: patch("Edited", HALL)}
        self.install(port, option="full")
        first_again, second = sorted(self.dir.iterdir())
        self.assertEqual(first_again, first)
        self.assertEqual(json.loads((second / "g6.json").read_text())["patches"][4]["name"], "Edited")
        self.assertEqual(g6_write.load_backup(second), g6_write.load_backup(first))      # the files were copied
        self.install(port, option="small")
        self.assertEqual(len(list(self.dir.iterdir())), 2)                               # nothing new: the same backup

    def test_effect_taken_off(self):
        port = self.with_nam(keys=("loader", "lite"))
        state = self.install(port, ("lite",), "small")
        self.assertEqual(state.installed, {"lite": 113.0})
        self.assertNotIn("PFREAD.ZD2", port.stored)
        self.assertNotIn("PFREAD.ZIC", port.stored)
        port.patches = {7: patch("Lite", LITE)}
        port.sent.clear()
        with self.assertRaises(ns.Blocked) as e:
            self.install(port)
        self.assertEqual((e.exception.why, e.exception.detail, port.writes()), ("used", {"lite": [7]}, []))

    def test_only_what_changes_is_written(self):
        port = self.with_nam()
        self.install(port, ("loader", "lite"), "small")
        self.assertFalse([m for m in port.sent if m[4:6] == b"\x60\x24" and b"PFREAD" in m])
        self.assertIn("PFLITE.ZD2", port.stored)

    def test_open_patch_with_nam(self):
        port = self.with_nam()
        port.active_patch = patch("Playing", LOADER)
        with self.assertRaises(ns.Blocked) as e:
            self.install(port, option="full")
        self.assertEqual((e.exception.why, e.exception.detail, port.writes()), ("active", "Playing", []))

    def test_other_firmware(self):
        port = G6()
        with mock.patch.object(g6_read.Reader, "identify", lambda s: (b"", "2.10")), self.assertRaises(ns.Blocked) as e:
            ns.read_state(port)
        self.assertEqual((e.exception.why, e.exception.detail), ("firmware", "2.10"))

    def test_cancel_during_the_backup(self):
        port = G6()
        with self.assertRaises(ns.Cancelled):
            self.install(port, cancelled=lambda: "backup" in self.stages)
        self.assertEqual((list(self.dir.iterdir()), port.writes()), ([], []))
        self.assertEqual(port.stored, G6().stored)

    def test_damaged_patch(self):
        port = G6(patches={5: b"XXXX" + bytes(804)})
        with self.assertRaisesRegex(g6_read.G6Error, "patch 5 was not read"):
            self.install(port)
        self.assertEqual(port.writes(), [])

    def test_captures(self):
        port, red, blue = G6(), capture("Red"), capture("Blue", .25)
        state = self.install(port, changes={1: red, 2: blue})
        self.assertEqual((state.captures, port.stored["PNAM01.ZD2"], port.stored["PNAM02.ZD2"]), ({1: red, 2: blue}, red, blue))
        self.assertEqual(ns.read_state(port), state)
        port.sent.clear()
        green = capture("Green")
        state = self.install(port, changes={1: None, 2: green, 5: red}, seen=state)
        self.assertEqual((ns.read_state(port).captures, state.captures), ({2: green, 5: red},) * 2)
        self.assertEqual(sum(m[4:6] == b"\x60\x09" for m in port.sent), 1)      # all of them, and one reload
        self.assertFalse([m for m in port.sent if m[4:6] == b"\x60\x24" and b"PFREAD" in m])
        kept = {f.name[16:]: f.read_bytes() for f in self.dir.glob("*_G6/captures/*")}
        self.assertEqual(kept, {"PNAM01 Red.ZD2": red, "PNAM02 Blue.ZD2": blue})
        self.assertFalse(port.hung)

    def test_patches_that_play_a_capture(self):
        port = self.with_nam(keys=("loader", "lite"), patches={3: patch("A", LOADER, model=2), 9: patch("B", LITE, LOADER, model=2),
                                                               10: patch("None", LOADER)})
        state = ns.read_state(port)
        self.assertEqual(([p.n for p in state.plays(2)], state.plays(0)), ([3, 9], []))

    def test_the_pedal_changed_meanwhile(self):
        port = self.with_nam()
        port.stored["PNAM02.ZD2"] = capture("Red")
        for change in (lambda: port.stored.update({"PNAM07.ZD2": capture("Other")}),
                       lambda: port.patches.update({3: patch("A", LOADER, model=2)})):
            seen = ns.read_state(port)
            change()
            with self.assertRaises(ns.Blocked) as e:
                self.install(port, option="small", changes={2: None}, seen=seen)
            self.assertEqual((e.exception.why, port.writes()), ("captures", []))

    def test_room(self):
        one = g6_write.room(nam_file.SIZE)
        self.assertEqual((one, g6_write.room(1, 4090, 4091)), (8180, 4 * 4090))
        state = ns.State("G6", "2.00", captures={1: b"", 2: b""}, free=g6_write.SPARE + 3 * one + 10)
        self.assertEqual([ns.room_left(state, (), "full", c) for c in ({}, {3: b"x"}, {1: None}, {1: b"x"}, {3: b"", 4: b"", 5: b"", 6: b""})],
                         [3, 2, 4, 3, -1])
        self.assertLess(ns.room_left(state, ("loader",), "full"), 3)
        state.free = 1 << 30
        self.assertEqual(ns.room_left(state, (), "full"), 97)
        port = self.with_nam()
        port.room = port.used() + g6_write.SPARE + 100
        with self.assertRaises(ns.Blocked) as e:
            self.install(port, option="small", changes={1: capture("Red")})
        self.assertEqual((e.exception.why, port.writes()), ("room", []))
        self.install(port, option="full")                      # the file it takes the place of makes room

    def test_a_pedal_that_answers_only_in_a_new_connection(self):
        """As the real one: after the second write of a connection it no longer gave its list of effects."""
        class Stubborn(G6):
            reloads, deaf = 0, True

            def send(self, m):
                b = bytes(m)[4:-1]
                self.reloads += b == b"\x60\x09"
                if self.reloads >= self.limit and b == g6_read.LIST_START:
                    return None
                return super().send(m)
        for limit in (2, 1):                                   # 1: even the first write of a connection needs a new one
            port, opened = Stubborn(), []

            def connect():
                port.reloads, port.limit = 0, limit
                opened.append(1)
                return nullcontext(port)
            state = ns.install(connect, ["loader", "lite"], "full", self.dir / str(limit), changes={1: capture("Red")})
            self.assertEqual((sorted(state.installed), port.stored["PNAM01.ZD2"]), (["lite", "loader"], capture("Red")))
            self.assertEqual(len(opened), 4 if limit == 2 else 7)

    def test_a_pedal_that_does_not_answer_any_more(self):
        port = G6()
        port.lose = {("list", k) for k in range(1, 40)}
        with self.assertRaises(g6_write.Unchecked):
            self.install(port)


if __name__ == "__main__":
    unittest.main()
