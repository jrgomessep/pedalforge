"""Effects put, taken out, moved and swapped in a G6 patch: g6/g6_chain.py and the library of the Patches page. No pedal is touched."""
import copy
import sys
import unittest
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest

sys.path[:0] = [str(Path(__file__).resolve().parent)]
import test_g6_live as live  # noqa: E402  (sets the other paths up)
from test_g6_live import AMP, HALL, g6_catalogue, g6_control, g6_editor, ptcf, solo  # noqa: E402
from test_g6_setup import DRIVE, IR, LITE, Block, make, ns  # noqa: E402

from app.g6_page import g6_chain as gc  # noqa: E402

FACTORY = ptcf.Patch.empty()._parts[b"PRM2"]
NAMES = {e.name: e.id for e in g6_catalogue.stock().values()}
WAH, VOLUME, DELAY, CHURCH = (NAMES[n] for n in ("BlackWah", "PDL Vol", "Delay", "Church"))
KRAMPUS, GEQ = NAMES["KRAMPUS"], NAMES["Gt GEQ"]


def ids(patch):
    return [b.effect for b in patch.blocks]


def field(patch, at, bits):
    return int.from_bytes(patch._parts[b"PRM2"], "little") >> at & (1 << bits) - 1


def switches(patch):
    return [field(patch, s, 4) for s in gc.SWITCHES]


def patch(*effects, count=9, fields=()):
    """A patch with these effects; fields: (bit, how many, value) of PRM2."""
    blocks = [b for i in effects for b in (gc.new(i) if i else gc.empty()).blocks]
    p = ptcf.Patch(make("Test", blocks + [Block.new(0)] * (count - len(blocks)), FACTORY))
    n = int.from_bytes(FACTORY, "little")
    for at, bits, value in fields:
        n = n & ~((1 << bits) - 1 << at) | value << at
    p._parts[b"PRM2"] = n.to_bytes(32, "little")
    return p


class ChainTest(unittest.TestCase):
    def setUp(self):
        # wah 0, drive 1, amp 2-3, hall 4: footswitches on the drive and the amp; the amp in one more mask
        self.p = patch(WAH, DRIVE, AMP, HALL, fields=[(gc.PEDAL, 11, 1), (161, 11, 1 << 2), (77, 8, 90),
                                                      *zip(gc.SWITCHES, (4,) * 4, (1, 2, 15, 15))])

    def test_what_names_a_block_moves_with_it(self):
        p = gc.move(self.p, 2, 0)                                   # the amp first
        self.assertEqual(ids(p)[:5], [AMP, 1, WAH, DRIVE, HALL])
        self.assertEqual((field(p, gc.PEDAL, 11), field(p, 161, 11), switches(p)), (1 << 2, 1 << 0, [0, 3, 15, 15]))
        self.assertEqual((field(p, 77, 8), field(p, 85, 20)), (90, 0x43210))
        p = gc.swap(self.p, 0, 3)
        self.assertEqual((ids(p)[:5], field(p, gc.PEDAL, 11)), ([HALL, DRIVE, AMP, 1, WAH], 1 << 4))
        self.assertTrue(gc.alike(gc.swap(p, 0, 3), self.p))
        self.assertEqual(ids(self.p)[0], WAH)                       # the patch given is left alone

    def test_remove(self):
        p = gc.remove(self.p, 2)
        self.assertEqual(ids(p)[:5], [WAH, DRIVE, 0, 0, HALL])
        self.assertEqual((field(p, 161, 11), switches(p)), (0, [1, 15, 15, 15]))
        self.assertEqual(field(gc.remove(self.p, 0), gc.PEDAL, 11), 0)

    def test_replace_keeps_the_footswitch(self):
        p, k = gc.put(self.p, 2, gc.new(DELAY))                     # two blocks to one: the other stays empty
        self.assertEqual((ids(p)[:5], k), ([WAH, DRIVE, DELAY, 0, HALL], 2))
        self.assertEqual((field(p, 161, 11), switches(p)), (0, [1, 2, 15, 15]))
        p, k = gc.put(self.p, 1, gc.new(KRAMPUS))                   # one to two: takes the first empty block after it
        self.assertEqual((ids(p), k), ([WAH, KRAMPUS, 1, AMP, 1, HALL, 0, 0, 0], 1))
        self.assertEqual((switches(p), field(p, 161, 11)), ([1, 3, 15, 15], 1 << 3))
        p, _ = gc.put(gc.remove(self.p, 0), 4, gc.new(WAH))
        self.assertEqual((ids(p)[5], field(p, gc.PEDAL, 11)), (WAH, 1 << 5))

    def test_footswitches_follow_the_chain(self):
        self.assertEqual(gc.on_foot(self.p), [1, 2])
        p = gc.switch(self.p, 0)                                    # the wah comes before the others
        self.assertEqual(switches(p), [0, 1, 2, 15])
        self.assertEqual(switches(gc.switch(p, 1)), [0, 2, 15, 15])
        full = gc.switch(p, 3)
        self.assertEqual(switches(full), [0, 1, 2, 4])
        self.assertIsNone(gc.switch(self.p, 4))                     # an empty place
        self.assertIsNone(gc.switch(gc.put(full, 4, gc.new(DELAY))[0], 4))
        self.assertEqual(switches(gc.move(full, 3, 0)), [0, 1, 2, 3])
        self.assertEqual(switches(gc.remove(full, 1)), [0, 2, 4, 15])
        self.assertTrue(gc.alike(gc.switch(p, 0), self.p))          # nothing else changes
        self.assertEqual(switches(self.p), [1, 2, 15, 15])

    def test_the_empty_block_before(self):
        p = patch(0, HALL, *[DELAY] * 7)
        q, k = gc.put(p, 8, gc.new(AMP))
        self.assertEqual((ids(q)[0], ids(q)[-2:], k), (HALL, [AMP, 1], 7))
        self.assertIsNone(gc.put(patch(*[DELAY] * 9), 0, gc.new(AMP)))

    def test_defaults_and_size(self):
        p, _ = gc.put(ptcf.Patch.empty(), 0, gc.new(AMP))
        self.assertEqual([p.blocks[0].param(k.index) for k in g6_catalogue.effect(AMP).knobs],
                         [k.default for k in g6_catalogue.effect(AMP).knobs])
        self.assertEqual((len(p.blocks), p.blocks[1].raw), (7, b"\3" + bytes(23)))
        self.assertEqual(len(gc.put(p, 7, gc.new(HALL))[0].blocks), 9)
        self.assertEqual(ids(ptcf.Patch(p.to_bytes())), ids(p))

    def test_send_and_return(self):
        for effect, send, back in ((gc.FX_LOOP, 1, 1), (gc.FX_SEND, 1, 0), (gc.FX_RETURN, 0, 1)):
            p, _ = gc.put(self.p, 1, gc.new(effect))
            self.assertEqual((field(p, gc.SEND, 11), field(p, gc.RETURN, 11)), (send << 1, back << 1))

    def test_refusals(self):
        load = lambda i: 83.0 if i >> 24 == 0x1B else ns.STOCK.get(i)          # noqa: E731
        no = lambda p, k, i: gc.refusal(p, k, i, load)                         # noqa: E731
        self.assertEqual((no(self.p, 1, VOLUME), no(self.p, 0, VOLUME)), ("pedal", None))
        loop = gc.put(self.p, 1, gc.new(gc.FX_LOOP))[0]
        self.assertEqual([no(loop, 3, i) for i in (gc.FX_SEND, gc.FX_RETURN, gc.FX_LOOP)], ["send", "return", "send"])
        self.assertIsNone(no(loop, 1, gc.FX_SEND))
        full = patch(*[DELAY] * 9)
        self.assertEqual((no(full, 0, GEQ), no(full, 0, HALL)), ("room", None))
        self.assertIsNone(no(patch(GEQ, *[DELAY] * 7), 0, NAMES["EG FLTR"]))
        p = patch(AMP, IR, IR)
        self.assertEqual(no(p, 5, IR), "load" if ns.STOCK[AMP] + 3 * 83 >= 310 else None)
        self.assertEqual(no(patch(0x01000077), 3, HALL), "unknown")
        self.assertEqual([gc.why_not(x, load) for x in (self.p, patch(WAH, VOLUME), patch(*[CHURCH] * 5), patch(0x01000077))],
                         [None, "pedal", "load", "unknown"])


class LibraryTest(live.LiveEditorTest):
    """The page: what changes in the chain is heard at once and stored only when asked."""

    def setUp(self):
        super().setUp()
        p = live.mock.patch.object(live, "solo", lambda: make("Solo", ptcf.Patch(solo()).blocks, FACTORY))
        p.start()
        self.addCleanup(p.stop)

    def editor(self, slot=57):
        ed = super().editor(slot)
        ed.state.effects = set(g6_catalogue.stock())
        ed.entries = ed._effects()
        ed.select(ed.sel)
        self.app.processEvents()
        return ed

    def rows(self, ed):
        lib = ed.library.list
        return {lib.item(k).data(Qt.UserRole).name: lib.item(k) for k in range(lib.count())}

    def use(self, ed, name):
        ed.library.list.itemClicked.emit(self.rows(ed)[name])

    def names(self, ed):
        return [s.effect.name if s.effect else "" for s in ed.slots]

    def test_put_and_store(self):
        ed = self.editor()
        self.assertEqual(self.names(ed)[:3], ["MS 1959", "", "Hall" if g6_catalogue.effect(HALL).name == "Hall" else "Air"])
        ed.cards[1].click()
        self.assertIn("biblioteca", ed.fx_text.text())
        self.use(ed, "Delay")
        self.assertEqual((self.names(ed)[1], ed.sel, ed.btn_store.text()), ("Delay", 1, "Salvar no pedal"))
        self.assertIn("Tocando na G6", ed.banner_text.text())
        self.assertTrue(self.dot(ed, 57) and ed.btn_store.isEnabled() and ed.btn_discard.isEnabled())
        self.until(lambda: ids(self.pedal.now)[:4] == [AMP, 1, DELAY, HALL])
        self.until(lambda: self.pedal.screen == (ids(self.pedal.now), 2))          # its screen too, at the new effect
        self.assertTrue(all(b.on for b in self.pedal.now.blocks if b.effect > 1))
        ed.knobs[1][2].setValue(33)
        ed.cards[0].power.click()
        self.until(lambda: self.pedal.now.blocks[2].param(1) == 33 and not self.pedal.now.blocks[0].on)
        self.quiet()
        self.assertEqual((self.pedal.writes, self.pedal.plays, ids(self.pedal.stored[57])[:4]), (0, 1, [AMP, 1, 0, HALL]))
        self.assertEqual((ed.knobs[1][2].value(), ed.changed), (33, True))
        ed.btn_store.click()
        self.until(lambda: not ed.storing and ed.live == "on")
        self.quiet()
        now = self.pedal.stored[57]
        self.assertEqual(ids(now)[:4], [AMP, 1, DELAY, HALL])
        self.assertEqual((now.blocks[2].param(1), now.blocks[0].on, now.blocks[0].param(0)), (33, False, 72))
        self.assertEqual((ed.changed, ed.btn_store.text(), ids(self.pedal.now)[:4]), (False, "Salvar no pedal", ids(now)[:4]))
        self.assertEqual((len(self.copies()), self.names(ed)[1]), (1, "Delay"))
        ed.knobs[1][2].setValue(34)                                 # live again
        self.until(lambda: self.pedal.now.blocks[2].param(1) == 34)

    def feet(self, ed):
        return [b.slot and b.slot.effect.name for b in ed.feet.feet]

    def test_footswitches(self):
        ed = self.editor()
        ed.cards[1].click()
        self.use(ed, "Delay")
        self.until(lambda: ids(self.pedal.now)[2] == DELAY)
        self.assertEqual((self.feet(ed), ed.btn_feet.text()), ([None] * 4, "Editar footswitches"))
        ed.btn_feet.click()
        self.assertEqual((ed.btn_feet.text(), ed.strip.drag_enabled, ed.library.isEnabled(), ed.fx_card.isEnabled()),
                         ("Concluir", False, False, False))
        self.assertEqual([c.foot for c in ed.cards[:4]], ["can", "can", "can", "cannot"])
        self.assertIn("ligar com o pé", ed.hint.text())
        hall = self.names(ed)[2]
        ed.cards[2].click()
        self.assertEqual(self.feet(ed), [hall, None, None, None])
        ed.cards[0].click()                                         # it comes before in the chain: it is footswitch 1
        self.assertEqual((self.feet(ed), ed.cards[0].foot), (["MS 1959", hall, None, None], "has"))
        self.until(lambda: switches(self.pedal.now) == [0, 3, 15, 15])
        self.assertTrue(ed.changed and not self.pedal.writes)
        ed.feet.feet[0].click()                                     # a footswitch is the same as its effect
        self.until(lambda: switches(self.pedal.now) == [3, 15, 15, 15])
        ed.cards[0].clip_action.emit("delete")
        self.assertEqual(self.names(ed)[0], "MS 1959")
        QTest.keyClick(ed.cards[0], Qt.Key_Escape)
        self.assertEqual((ed.giving, ed.library.isEnabled(), ed.cards[0].foot), (False, True, None))
        foot, k = ed.feet.feet[0], ed.sel                           # now it turns the effect on and off, as on the pedal
        self.assertEqual((foot.toolTip(), ed.slots[2].on), (f"Footswitch 1: desligar {hall}", True))
        foot.click()
        self.until(lambda: not self.pedal.now.blocks[3].on)
        self.assertEqual((ed.sel, ed.slots[2].on, ed.changed, foot.toolTip()), (k, False, True, f"Footswitch 1: ligar {hall}"))
        self.assertTrue(ed.chain.items[2].font().strikeOut())
        foot.click()
        self.until(lambda: self.pedal.now.blocks[3].on)
        self.assertEqual(self.feet(ed), [hall, None, None, None])
        ed.cards[2].click()
        self.assertEqual((ed.sel, "footswitch 1" in ed.fx_text.text()), (2, True))
        ed.btn_left.click()                                         # and it goes along
        self.until(lambda: switches(self.pedal.now) == [2, 15, 15, 15])
        self.quiet()
        ed.btn_store.click()
        self.until(lambda: not ed.storing and ed.live == "on")
        self.assertEqual((switches(self.pedal.stored[57]), self.feet(ed)[0], ed.changed), ([2, 15, 15, 15], hall, False))

    def test_four_footswitches_at_most(self):
        ed = self.editor()
        ed.patch = patch(WAH, *[DELAY] * 5, fields=[*zip(gc.SWITCHES, (4,) * 4, (0, 1, 2, 3))])
        self.pedal.now = copy.deepcopy(ed.patch)
        ed._show()
        ed.btn_feet.click()
        self.assertEqual([c.foot for c in ed.cards], ["has"] * 4 + ["cannot"] * 5)
        self.assertIn("Os 4 estão em uso", ed.hint.text())
        ed.cards[5].click()
        self.assertEqual(gc.on_foot(ed.patch), [0, 1, 2, 3])
        ed.cards[0].click()
        self.assertEqual((gc.on_foot(ed.patch), ed.cards[5].foot), ([1, 2, 3], "can"))
        self.pick(ed, 57)
        self.pedal.step_on(58)                                      # another patch on the pedal: the mode ends
        self.until(lambda: ed.number == 58 and ed.live == "on")
        self.assertEqual((ed.giving, ed.btn_feet.text()), (False, "Editar footswitches"))

    def other_effects(self, ed, name):
        """The reverb replaced live."""
        ed.cards[2].click()
        self.use(ed, name)
        self.until(lambda: self.pedal.now.blocks[3].effect == NAMES[name])

    def test_same_size_is_heard_at_once(self):
        ed = self.editor()
        self.pedal.now.blocks[3].on = False
        self.other_effects(ed, "Church")
        self.assertEqual((self.names(ed)[2], ed.sel, ed.btn_store.text()), ("Church", 2, "Salvar no pedal"))
        self.quiet()
        self.assertEqual((ed.slots[2].on, self.pedal.writes, ed.changed), (False, 0, True))
        self.assertIn("Tocando na G6", ed.banner_text.text())
        ed.knobs[2][2].setValue(9)
        self.until(lambda: self.pedal.now.blocks[3].param(2) == 9)
        ed.btn_store.click()
        self.until(lambda: not ed.storing and ed.live == "on")
        self.assertEqual((self.pedal.stored[57].blocks[3].effect, self.pedal.stored[57].blocks[3].param(2)), (CHURCH, 9))
        self.assertFalse(ed.changed)

    def test_back_to_the_same_effect_live(self):
        ed = self.editor()
        ed.cards[2].click()
        first = [k[2].value() for k in ed.knobs]
        ed.cards[2].clip_action.emit("copy")
        self.other_effects(ed, "Church")
        ed.cards[2].clip_action.emit("paste")
        self.until(lambda: self.pedal.now.blocks[3].effect == HALL)
        self.quiet()
        self.assertEqual(([k[2].value() for k in ed.knobs], ed.changed), (first, False))

    def test_discard_after_a_live_change(self):
        ed = self.editor()
        self.other_effects(ed, "Church")
        ed.btn_discard.click()
        self.until(lambda: self.pedal.now.blocks[3].effect == HALL and ed.live == "on")
        self.quiet()
        self.assertEqual((ed.slots[2].effect.id, ed.changed, ed.stuck), (HALL, False, False))

    def test_live_change_then_another_order(self):
        """The order goes with what was changed live; back in order, only the knobs are different."""
        ed = self.editor()
        self.other_effects(ed, "Church")
        self.quiet()
        ed.btn_left.click()
        self.assertEqual(self.names(ed)[:3], ["MS 1959", "Church", ""])
        self.until(lambda: ids(self.pedal.now)[:4] == [AMP, 1, CHURCH, 0])
        self.use(ed, g6_catalogue.effect(HALL).name)
        self.until(lambda: self.pedal.now.blocks[2].effect == HALL)
        ed.cards[0].click()
        ed.knobs[0][2].setValue(44)
        ed.cards[1].clip_action.emit("right")
        self.until(lambda: self.pedal.now.blocks[3].effect == HALL and self.pedal.now.blocks[0].param(0) == 44)
        self.quiet()
        self.assertEqual((ed.patch.blocks[0].param(0), ed.changed, ed.patches[56].blocks[0].param(0)), (44, True, 72))

    def test_a_refused_writing_keeps_a_live_change(self):
        ed = self.editor()
        self.warnings()
        self.other_effects(ed, "Church")
        self.quiet()
        self.pedal.fault = "refuse"
        ed.btn_store.click()
        self.until(lambda: self.warned and ed.live == "on")
        self.quiet()
        self.assertEqual((self.names(ed)[2], ed.changed, self.pedal.now.blocks[3].effect), ("Church", True, CHURCH))
        self.pedal.fault = ""
        ed.btn_store.click()
        self.until(lambda: not ed.storing and ed.live == "on")
        self.assertEqual((self.pedal.stored[57].blocks[3].effect, ed.changed), (CHURCH, False))

    def test_the_pedal_does_not_take_it(self):
        ed = self.editor()
        self.pedal.stubborn = True
        ed.cards[2].click()
        self.use(ed, "Church")
        self.until(lambda: ed.slots[2].effect.id == HALL)
        self.quiet()
        self.assertEqual((ed.live, ed.changed), ("on", False))

    def test_knobs_after_a_change_are_not_waited_for(self):
        self.editor()
        self.win.g6_live.stop()
        c = g6_control.Control(self.pedal)
        with live.mock.patch.object(c, "wait", side_effect=AssertionError("waits for a confirmation the G6 does not give")), \
                live.mock.patch.object(c, "active", lambda: copy.deepcopy(self.pedal.now)):
            self.assertTrue(c.change(3, CHURCH, lambda i: ns.STOCK.get(i), [11, 22, 33, 1]))
        self.assertEqual([self.pedal.now.blocks[3].param(i) for i in range(4)], [11, 22, 33, 1])

    def test_control_refuses(self):
        self.editor()
        self.win.g6_live.stop()
        c = g6_control.Control(self.pedal)
        load = lambda i: ns.STOCK.get(i)                             # noqa: E731
        sent = len(self.pedal.sent)
        for block, effect in ((2, HALL), (1, HALL), (0, HALL), (3, AMP), (8, HALL)):
            self.assertFalse(c.change(block, effect, load), block)
        self.assertFalse(c.change(3, CHURCH, lambda i: 200.0))
        self.assertNotIn(1, [m[8] for m in self.pedal.sent[sent:] if m[4:7] == b"\x64\x20\0" and m[7] < 9])
        with self.assertRaises(live.g6_read.G6Error):
            c.send(bytes([0x64, 0x20, 0, 3, 1]) + g6_control.val5(CHURCH))

    def test_discard(self):
        ed = self.editor()
        ed.knobs[0][2].setValue(5)
        self.until(lambda: self.pedal.now.blocks[0].param(0) == 5)
        ed.btn_remove.click()
        self.assertEqual(self.names(ed)[:2], ["", ""])
        self.until(lambda: self.pedal.now.blocks[0].effect == 0)
        ed.btn_discard.click()
        self.until(lambda: self.pedal.now.blocks[0].param(0) == 72)
        self.quiet()
        self.assertEqual((self.names(ed)[0], ed.changed, self.pedal.writes), ("MS 1959", False, 0))

    def test_back_to_what_it_was(self):
        """Moved and moved back: nothing to store, unless a knob was turned in between."""
        ed = self.editor()
        ed.btn_right.click()
        self.assertEqual((self.names(ed)[:2], ed.sel, ed.changed), (["", "MS 1959"], 1, True))
        ed.btn_left.click()
        self.quiet()
        self.assertEqual((ed.changed, ed.sel, ids(self.pedal.now)[:4]), (False, 0, [AMP, 1, 0, HALL]))
        ed.btn_right.click()
        ed.knobs[0][2].setValue(44)
        ed.btn_left.click()
        self.until(lambda: ids(self.pedal.now)[0] == AMP and self.pedal.now.blocks[0].param(0) == 44)
        self.quiet()
        self.assertEqual((ed.knobs[0][2].value(), ed.changed, ed.stuck), (44, True, False))

    def test_what_was_changed_on_the_pedal_goes_along(self):
        ed = self.editor()
        self.pedal.now.blocks[3].set_param(1, 9)                    # the pedal did not tell
        ed.cards[0].clip_action.emit("right")
        self.assertEqual(ed.patch.blocks[3].param(1), 9)
        self.until(lambda: ids(self.pedal.now)[:3] == [0, AMP, 1])
        self.pedal.now.blocks[3].set_param(0, 7)
        self.pedal.say(bytes.fromhex("64200103020700000000"))       # and what is turned there is seen here
        self.quiet()
        self.assertEqual((ed.patch.blocks[3].param(0), self.pedal.now.blocks[3].param(1)), (7, 9))

    def test_the_pedal_does_not_take_a_new_order(self):
        ed = self.editor()
        self.pedal.stubborn = True
        ed.btn_right.click()
        self.until(lambda: self.names(ed)[0] == "MS 1959")
        self.quiet()
        self.assertEqual((ed.live, ed.changed, self.pedal.plays), ("on", False, 1))

    def test_control_does_not_play_what_does_not_fit(self):
        self.editor()
        self.win.g6_live.stop()
        c, load = g6_control.Control(self.pedal), ns.STOCK.get
        self.assertFalse(c.play(patch(*[CHURCH] * 5), load) or c.play(patch(WAH, VOLUME), load) or c.play(patch(0x01000077), load))
        self.assertEqual(self.pedal.plays, 0)
        self.assertTrue(c.play(patch(WAH, AMP), load))
        self.pedal.load(57)
        self.assertTrue(c.play(gc.swap(self.pedal.now, 0, 1), lambda i: None))             # the same effects always fit
        with self.assertRaises(live.g6_read.G6Error):
            c.send(g6_control.PLAY + bytes(924))

    def test_leaving_asks(self):
        ed = self.editor()
        ed.btn_remove.click()
        self.answer("Cancelar")
        self.pick(ed, 58)
        self.until(lambda: self.asked)
        self.quiet()
        self.assertEqual((ed.number, ed.changed), (57, True))
        self.answer("Salvar")
        self.pick(ed, 58)
        self.until(lambda: ed.number == 58 and ed.live == "on")
        self.assertEqual((ids(self.pedal.stored[57])[:4], ed.changed), ([0, 0, 0, HALL], False))

    def test_a_refused_writing_keeps_them(self):
        ed = self.editor()
        self.warnings()
        ed.btn_remove.click()
        self.pedal.fault = "refuse"
        ed.btn_store.click()
        self.until(lambda: self.warned and ed.live == "on")
        self.quiet()
        self.assertEqual((ed.changed, self.names(ed)[0], self.pedal.stored[57].blocks[0].effect, self.pedal.now.blocks[0].effect), (True, "", AMP, 0))
        self.assertNotIn("volume", self.warned[0])
        self.pedal.fault = ""
        ed.btn_store.click()
        self.until(lambda: not ed.storing and ed.live == "on")
        self.assertEqual((ids(self.pedal.stored[57])[:4], ed.changed), ([0, 0, 0, HALL], False))

    def test_another_patch_on_the_pedal(self):
        ed = self.editor()
        ed.btn_remove.click()
        self.pedal.step_on(58)
        self.until(lambda: ed.number == 58 and ed.live == "on")
        self.assertEqual(ed.changed, False)

    def test_copy_paste_delete(self):
        ed = self.editor()
        ed.knobs[0][2].setValue(61)
        card = ed.cards[0]
        card.setFocus()
        QTest.keyClick(card, Qt.Key_C, Qt.ControlModifier)
        QTest.keyClick(ed.cards[-1], Qt.Key_V, Qt.ControlModifier)
        self.assertEqual((self.names(ed).count("MS 1959"), ed.slots[ed.sel].block.param(0)), (2, 61))
        QTest.keyClick(ed.cards[ed.sel], Qt.Key_Delete)
        self.assertEqual(self.names(ed).count("MS 1959"), 1)
        items = []
        with live.mock.patch.object(g6_editor, "popup_menu", lambda w, pos, it: items.extend(it)):
            ed.cards[0].menu_requested.emit(QPoint())
        self.assertEqual([bool(i[2]) for i in items], [True, True, True])
        self.assertEqual(items[1][0], "Colar MS 1959")

    def test_drag(self):
        ed = self.editor()
        self.win.resize(1500, 1000)
        self.win.show()
        self.addCleanup(self.win.hide)
        self.quiet(0.1)

        def drag(a, x):
            card = ed.cards[a]
            start = QPoint(20, 60)
            QTest.mousePress(card, Qt.LeftButton, Qt.NoModifier, start)
            for f in (0.3, 0.7, 1, 1):
                at = ed.strip.mapFrom(card, start)
                to = QPoint(at.x() + round((x - at.x()) * f), at.y())
                self.move(card, card.mapFrom(ed.strip, to))
            QTest.mouseRelease(card, Qt.LeftButton)
        hall = self.names(ed)[2]
        c = ed.cards[2]
        drag(0, c.x() + c.width() // 2)                             # onto the reverb: they swap
        self.assertEqual(self.names(ed)[:3], [hall, "", "MS 1959"])
        self.quiet(0.1)
        c = ed.cards[2]
        drag(0, c.x() + c.width() - 4)                              # after the amp
        self.assertEqual(self.names(ed)[:3], ["", "MS 1959", hall])
        self.assertIsNone(ed.strip.floating)

    def test_small_chain(self):
        ed = self.editor()
        self.win.resize(1500, 1000)
        self.win.show()
        self.addCleanup(self.win.hide)
        self.quiet(0.1)

        def shown():
            return [b.text() for b in ed.chain.items]

        def same():
            self.assertEqual(shown(), [n or "Vazio" for n in self.names(ed)])
            self.assertEqual([b.isVisible() for b in ed.chain.all_items], [k < len(ed.slots) for k in range(9)])

        def drag(a, x, drop=True):
            item, start = ed.chain.items[a], QPoint(12, 10)
            QTest.mousePress(item, Qt.LeftButton, Qt.NoModifier, start)
            at = ed.chain.mapFrom(item, start)
            for f in (0.3, 0.7, 1, 1):
                self.move(item, item.mapFrom(ed.chain, QPoint(at.x() + round((x - at.x()) * f), at.y())))
            if drop:
                QTest.mouseRelease(item, Qt.LeftButton)
            return item
        same()
        ed.chain.items[2].click()
        self.assertEqual((ed.sel, ed.chain.items[2].property("sel"), ed.chain.items[0].property("sel")), (2, True, False))
        first = next(k for k, s in enumerate(ed.slots) if s.effect)
        on = ed.slots[first].on
        ed.cards[first].power.click()                               # turned off: crossed out
        self.assertEqual((ed.chain.items[first].font().strikeOut(), ed.chain.items[first].property("off")), (on, on))
        before = self.names(ed)
        c = ed.chain.items[2]
        drag(0, c.x() + c.width() // 2)                             # onto another: they swap, on the pedal too
        self.assertEqual(self.names(ed)[:3], [before[2], before[1], before[0]])
        same()
        self.quiet(0.1)
        now, c = self.names(ed), ed.chain.items[2]
        drag(0, c.x() + c.width() + 3)                              # between two: it goes there
        self.assertEqual(self.names(ed)[:3], [now[1], now[2], now[0]])
        same()
        self.quiet(0.1)
        now, c = self.names(ed), ed.chain.items[2]
        item = drag(0, c.x() + c.width() // 2, drop=False)
        ed._show()                                                  # the pedal told of something meanwhile: the drag ends
        QTest.mouseRelease(item, Qt.LeftButton)
        self.assertEqual((self.names(ed), ed.chain.floating), (now, None))
        self.assertLess(ed.chain.minimumSizeHint().width(), 9 * 98)  # never what makes the page wide
        ed.btn_feet.click()                                         # while giving footswitches it does what the effects do
        k = next(k for k, s in enumerate(ed.slots) if s.effect)
        self.assertFalse(ed.chain.drag_enabled)
        ed.chain.items[k].click()
        self.assertIn(ed.slots[k].effect.name, self.feet(ed))

    def move(self, w, pos):
        self.app.sendEvent(w, QMouseEvent(QEvent.MouseMove, QPointF(pos), QPointF(w.mapToGlobal(pos)), Qt.NoButton, Qt.LeftButton, Qt.NoModifier))

    def test_library_list(self):
        ed = self.editor()
        rows = self.rows(ed)
        self.assertEqual(len(rows), len(g6_catalogue.stock()) + 120 + len(ed.state.installed))
        self.assertEqual(rows["MS 1959"].data(Qt.UserRole + 2), "Neste espaço")
        self.win.cfg["library_fit_only"] = False
        ed.library.search.setText("marshall")
        self.assertIn("MS 1959", self.rows(ed))
        ed.library.search.setText("ir 12")
        self.assertIn("IR 12", self.rows(ed))
        ed.library.search.clear()
        ed.library.kind.setCurrentIndex(ed.library.kind.findData("Delay"))
        self.assertTrue(all(r.data(Qt.UserRole).effect.group == "Delay" for r in self.rows(ed).values()))
        ed.library.kind.setCurrentIndex(0)
        ed.library.search.setText("zzz")
        self.assertIn("Nenhum efeito", ed.library.none.text())
        ed.library.list.grab()

    def test_what_does_not_fit(self):
        ed = self.editor()
        ed.cards[1].click()
        for name in ("BlackWah", "Church"):
            self.use(ed, name)
            ed.cards[-1].click()
        self.assertIn("Já tem um pedal", self.rows(ed)["PDL Vol"].toolTip())
        held = self.names(ed)
        self.use(ed, "PDL Vol")
        self.assertEqual(self.names(ed), held)
        self.assertIn("Já tem um pedal", self.win.statusBar().currentMessage())
        for _ in range(3):
            free = next((k for k, s in enumerate(ed.slots) if s.effect is None), None)
            ed.cards[free].click()
            if not self.rows(ed)["Church"].toolTip():
                self.use(ed, "Church")
        why = self.rows(ed)["KRAMPUS"].toolTip()
        self.assertIn("Passa do limite do DSP em", why)
        self.assertLess(gc.total(ed.patch, ed.state.load_of), 310)
        ed.library.fit_only.setChecked(True)
        self.assertNotIn("KRAMPUS", self.rows(ed))
        self.assertTrue(self.win.cfg["library_fit_only"])
        ed.library.fit_only.setChecked(False)

    def test_effects_the_pedal_does_not_have(self):
        ed = self.editor()
        ed.state.effects = {HALL}
        ed.state.installed = {"lite": 113.0}
        names = {e.name for e in ed._effects()}
        self.assertEqual(names - {f"IR {n}" for n in range(1, 121)},
                         {g6_catalogue.effect(HALL).name, "NAM LITE", "FxLoop", "Send", "Return"})
        ed.state.captures = {7: b"", 9: b""}
        ed.cards[1].click()
        ed._use_effect(LITE)
        self.assertEqual(ed.slots[ed.sel].block.param(0), 7)


# only the tests of this file: the ones inherited run in test_g6_live.py
for name in dir(live.LiveEditorTest):
    if name.startswith("test_") and name not in vars(LibraryTest):
        setattr(LibraryTest, name, None)

if __name__ == "__main__":
    unittest.main()
