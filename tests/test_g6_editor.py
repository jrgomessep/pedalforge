"""The Patches page of the G6 (app/g6_editor.py) and g6/g6_catalogue.py, against the fake pedal of test_g6_setup."""
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

from PySide6.QtGui import QImage

sys.path[:0] = [str(Path(__file__).resolve().parent)]
import test_g6_page as base  # noqa: E402  (sets the other paths up)
from test_g6_setup import DRIVE, HALL, IR, LOADER, Block, capture, make, ns, patch  # noqa: E402

from app import g6_board, g6_editor, g6_looks  # noqa: E402
from app.g6_page import g6_catalogue as cat  # noqa: E402
from app.g6_page import nam_file  # noqa: E402

AMP = next(e.id for e in cat.stock().values() if e.name == "MS 1959")
FXLOOP = 0x1A000020


def by_name(effect, knob):
    e = next(e for e in cat.stock().values() if e.name == effect)
    return next(k for k in e.knobs if k.name == knob)


class CatalogueTest(unittest.TestCase):
    def test_every_effect(self):
        self.assertEqual(set(cat.stock()), set(ns.STOCK))
        for e in cat.stock().values():
            self.assertIn(e.group, g6_editor.GROUPS)
            self.assertIn(e.name, g6_looks.LOOKS)
            self.assertLessEqual(len(e.knobs), len(g6_editor.ptcf.WIDTHS))
            for k in e.knobs:
                self.assertTrue(0 <= k.default <= k.max, (e.name, k))
                self.assertTrue(k.name in cat.HIDDEN or k.shown, (e.name, k))
        for e in cat.stock().values():                              # a light, never black
            self.assertGreater(g6_looks.light_of(e).lightnessF(), .55, e.name)
        self.assertEqual(set(g6_looks.LOOKS), {e.name for e in cat.stock().values()} | {"NAM LOADER", "NAM LITE"})

    def test_only_these_values_are_not_known(self):
        """A value whose text is not known is shown as such, never made up. The list only gets shorter."""
        unknown = {(e.name, k.name) for e in cat.stock().values() for k in e.shown_knobs
                   if any(k.text(v) is None for v in range(k.max + 1))}
        self.assertLessEqual(len(unknown), 28, sorted(unknown))

    def test_texts(self):
        gain = by_name("ParaEQ", "Gain")
        self.assertEqual([gain.text(v) for v in (0, 24, 25, 48)], ["-12", "0", "0.5", "12"])
        time = by_name("Delay", "Time")
        self.assertEqual([time.text(v) for v in (0, 3999, 4000, 4022)], ["1", "4000", cat.NOTE, cat.NOTE])
        self.assertIsNone(time.text(4023))
        shift = by_name("PitchSHFT", "Shift")
        self.assertEqual([shift.text(v) for v in (0, 12, 25)], ["-12", "0", "24"])

    def test_our_effects_and_irs(self):
        for key, (_, i, name) in ns.EFFECTS.items():
            e, z = cat.effect(i), ns.zd2.Zd2.parse(ns.effect_file(key, "full"))
            self.assertEqual((e.name, z.id), (name, i))
        self.assertEqual([cat.effect(i).name for i in (0x1B000010, 0x1B000087)], ["IR 1", "IR 120"])
        self.assertFalse(cat.effect(0x1B000088).known)
        lo, _, bal, vol = cat.effect(IR).knobs                     # as read on a real G6: 50, 100 and -18.0 on patch 240
        self.assertEqual([lo.text(50), *(bal.text(v) for v in (0, 100, 200))], ["50", "-100", "0", "100"])
        self.assertEqual([vol.text(v) for v in (0, 149, 150, 270, 444, 450, 510)],
                         ["-60.0", "-30.2", "-30.0", "-18.0", "-0.6", "0.0", "6.0"])
        self.assertEqual(cat.effect(0x01234567).knobs, ())


class EditorTest(unittest.TestCase):
    setUpClass = classmethod(base.G6PageTest.setUpClass.__func__)      # the same window and fake pedal
    setUp, open, settle = base.G6PageTest.setUp, base.G6PageTest.open, base.G6PageTest.settle

    def editor(self, patches):
        self.port.patches = patches
        self.open()
        return self.win.g6_patches

    def test_list_chain_and_knobs(self):
        blocks = [Block.new(AMP, (72, 50)), Block.new(1), Block.new(0), Block.new(HALL)]
        blocks[3].on = False
        ed = self.editor({57: make("Solo", blocks).ljust(808, b"\0"), 2: patch("Clean", DRIVE)})
        self.assertIs(self.win.pages.currentWidget(), ed)
        self.assertEqual((len(ed.patches), ed.list.count(), ed.number), (240, 300, 1))
        self.assertEqual(ed.name.text(), "Vazio")
        sent = len(self.port.sent)
        ed.open(57)
        self.assertEqual((ed.where.text(), ed.name.text()), ("Patch 057 · Banco 15", "Solo"))
        self.assertIn("Solo", ed.list.currentItem().text())
        self.assertEqual([(s.place, s.effect and s.effect.name) for s in ed.slots[:3]],
                         [("1 e 2", "MS 1959"), ("3", None), ("4", cat.effect(HALL).name)])
        self.assertEqual(len(ed.cards), 8)
        self.assertIn("3 de 9", ed.used.text())
        self.assertEqual(ed.dsp.text(), f"{ns.percent(ns.STOCK[AMP] + ns.STOCK[HALL])}%")
        self.assertEqual([(k.name, s.text(), w.value()) for k, s, w in ed.knobs[:2]], [("GAIN", "72", 72), ("BASS", "50", 50)])
        ed.cards[2].click()
        self.assertIn("desligado", ed.fx_text.text())
        ed.cards[1].click()
        self.assertEqual((ed.knobs, ed.fx_text.text()), ([], "Vazio."))
        ed.strip.grab()
        self.assertEqual(len(self.port.sent), sent)                # looking at a patch sends nothing to the pedal

    def test_search(self):
        ed = self.editor({2: patch("Clean", DRIVE), 57: patch("Solo", HALL)})
        ed.search.setText("SOLO")
        shown = [ed.list.item(k).text() for k in range(ed.list.count()) if not ed.list.item(k).isHidden()]
        self.assertEqual([re.sub(r"\s+", " ", x) for x in shown], ["Banco 15", "057 Solo"])
        ed.search.setText("zzz")
        self.assertFalse(ed.none.isHidden())

    def test_ir_nam_loop_and_unknown(self):
        self.port.stored[nam_file.file_name(3)] = capture("Lead")
        self.port.shown.append(nam_file.file_name(3))
        nam = [b for i in (3, 4, 0) for b in (Block.new(LOADER, (i,)), Block.new(1))]
        ed = self.editor({1: patch("A", IR, FXLOOP, 0x01000077), 2: make("B", nam).ljust(808, b"\0")})
        self.assertEqual([s.effect.name for s in ed.slots[:3]], ["IR 3", "FxLoop", "01000077"])
        self.assertEqual([s.text() for _, s, _ in ed.knobs], ["0", "0", "-100", "-60.0"])
        self.assertEqual(ed.dsp.text(), "?")
        ed.cards[2].click()
        self.assertIn("não conhece", ed.fx_text.text())
        ed.open(2)
        seen = []
        for c in ed.cards[:3]:
            c.click()
            seen.append(ed.knobs[0][1].text())
        self.assertEqual(seen, ["3 Lead", "4 ---", "NONE"])
        ed.strip.grab()

    def test_pedal_away_and_one_reading_at_a_time(self):
        ed = self.editor({1: patch("A", HALL)})
        self.port = None
        ed.btn_read.click()
        self.assertFalse(ed.btn_read.isEnabled())
        with mock.patch.object(self.page, "_run") as run:
            self.win._go(1)
            self.win._go(0)
            self.page.read()
        run.assert_not_called()
        self.settle()
        self.assertIn("Não achei a G6", ed.banner_text.text())
        self.assertIn("última leitura", ed.banner_text.text())
        self.assertEqual((ed.name.text(), ed.content.isHidden()), ("A", False))
        self.port = base.G6({1: patch("B", HALL)})
        self.assertFalse(ed.btn_read.isEnabled())
        ed.btn_connect.click()
        self.settle()
        self.assertEqual((ed.name.text(), ed.live), ("B", "opening"))

    def test_never_read(self):
        self.port = None
        self.open()
        ed = self.win.g6_patches
        self.assertEqual((ed.content.isHidden(), ed.btn_connect.isHidden(), ed.btn_read.isEnabled()), (True, False, False))

    def test_every_picture(self):
        effects = [*cat.stock().values(), cat.effect(LOADER), cat.effect(LOADER + 1), cat.effect(IR), cat.effect(5)]
        for e in effects:
            slot = g6_board.Slot(1, Block.new(e.id, tuple(k.default for k in e.knobs)), e, e.blocks)
            pix = g6_board.art(slot, 84, 124, 1)
            self.assertTrue(pix.width() <= 85 and pix.height() <= 125, e.name)
            img = pix.toImage().convertToFormat(QImage.Format_ARGB32)
            self.assertGreater(img.pixelColor(img.width() // 2, img.height() // 2).alpha(), 200, e.name)


if __name__ == "__main__":
    unittest.main()
