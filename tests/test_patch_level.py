"""Patch level (app/board.py OutputPedal and ChainLevel, app/editor.py, app/patch.py), offscreen and with no pedal:
the knobs of the "Saída" pedal and of the chain's SAÍDA send 31 <slot after the effects> 02 (6 on the G3, 9 on the
G5), both show the same level, and the level turned on the pedal shows up in them."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import ai_tone, editor, i18n, live, patch, settings, start  # noqa: E402


class PatchLevelMessageTest(unittest.TestCase):
    def test_slot_and_bytes(self):
        self.assertEqual(patch.level_slot(patch.G3), 6)
        self.assertEqual(patch.level_slot(patch.G5), 9)
        for spec, model in ((patch.G3, 0x5A), (patch.G5, 0x5B)):
            msg = patch.param(model, patch.level_slot(spec), patch.LEVEL_PARAM, 110)
            self.assertEqual(patch.parse_param(msg, model), (spec.slots, 2, 110))

    def test_level_kept_in_the_dump(self):
        for spec in (patch.G3, patch.G5):
            p = ai_tone.blank_patch(spec)
            p.level = 87
            back = patch.Patch.from_dump(p.to_message(0x5A if spec is patch.G3 else 0x5B))
            self.assertEqual(back.level, 87)


class EditorLevelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = (settings.save, live.Live.connect, start.StartScreen.detect, editor.EditorPage.connect_pedal,
                     live.Live.set_param)
        settings.save = lambda cfg: None
        live.Live.connect = lambda self: None
        start.StartScreen.detect = lambda self: None
        editor.EditorPage.connect_pedal = lambda self: None
        live.Live.set_param = lambda self, slot, p, value: cls.sent.append((slot, p, value))
        cls.app = QApplication.instance() or QApplication(sys.argv)
        i18n.set_lang("pt")
        from app.window import MainWindow
        cls.win = MainWindow()

    @classmethod
    def tearDownClass(cls):
        (settings.save, live.Live.connect, start.StartScreen.detect, editor.EditorPage.connect_pedal,
         live.Live.set_param) = cls.saved

    def load(self, spec, level=100):
        self.ed = self.win.editor_page
        self.win.cfg["pedal"] = spec.pedal
        p = ai_tone.blank_patch(spec)
        p.level = level
        self.ed.patch, self.ed.program, self.ed.sel = p, 0, 0
        self.win.cfg["live_edit"] = True
        self.ed._refresh_all()
        type(self).sent = []

    def test_knob_sends_the_level(self):
        for spec in (patch.G3, patch.G5):
            self.load(spec)
            out = self.ed.board.output
            self.assertEqual(out.value, 100)
            self.assertEqual(self.ed.chain.level.value, 100)
            out.turned.emit(-1)                                  # mouse wheel, one notch down
            self.assertEqual(self.ed.patch.level, 99)
            out.level_set.emit(90)                               # dragged
            self.assertEqual((self.ed.patch.level, out.value, self.ed.chain.level.value), (90, 90, 90))
            out.level_set.emit(500)                              # clamped to 120
            self.assertEqual(self.ed.patch.level, 120)
            self.assertEqual(self.sent, [(spec.slots, 2, 99), (spec.slots, 2, 90), (spec.slots, 2, 120)])

    def test_wheel_invert(self):
        self.load(patch.G3)
        self.win.cfg["wheel_invert"] = True
        try:
            self.ed.chain.level.turned.emit(1)
            self.assertEqual(self.ed.patch.level, 99)
        finally:
            self.win.cfg["wheel_invert"] = False

    def test_pedal_level_shows_up(self):
        for spec in (patch.G3, patch.G5):
            self.load(spec)
            self.ed._pedal_param(spec.slots, 2, 64)
            self.assertEqual(self.ed.patch.level, 64)
            self.assertEqual((self.ed.board.output.value, self.ed.chain.level.value), (64, 64))
            self.assertEqual(self.sent, [])                    # shown, not sent back to the pedal

    def test_held_when_not_playing(self):
        self.load(patch.G3)
        self.win.cfg["live_edit"] = False
        self.ed.chain.level.level_set.emit(70)
        self.assertEqual(self.sent, [])
        self.assertTrue(self.ed.held)
        self.assertEqual(self.ed.patch.level, 70)

    def test_output_pedal_is_not_a_slot(self):
        from app.board import plan_drop
        for spec in (patch.G3, patch.G5):
            self.load(spec)
            self.win.show()
            QTest.qWait(50)
            b = self.ed.board
            self.assertNotIn(b.output, b.slots)
            last = b.slots[-1]
            self.assertGreater(b.output.x(), last.x())             # after the last slot shown
            spans = {k: (s.x(), s.x() + s.width()) for k, s in enumerate(b.slots)}
            x = b.output.x() + b.output.width() // 2
            self.assertIsNone(plan_drop(x, list(range(len(b.slots))), 0, spans, b.fixed))   # dropped on it: nothing

    def test_double_click_default(self):
        self.load(patch.G3, level=40)
        self.ed.board.output.level_set.emit(self.ed.board.output.DEFAULT)
        self.assertEqual(self.ed.patch.level, 100)


if __name__ == "__main__":
    unittest.main()
