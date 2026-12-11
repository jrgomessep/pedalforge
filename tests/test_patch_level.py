"""Patch level (app/board.py OutputBox, app/editor.py, app/patch.py), offscreen and with no pedal: the "Saída" knob
sends 31 <slot after the effects> 02 (6 on the G3, 9 on the G5) and the level turned on the pedal shows up in it."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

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
            out = self.ed.output
            self.assertEqual(out.value, 100)
            self.assertTrue(out.enabled_)
            out.turned.emit(-1)                                  # mouse wheel, one notch down
            self.assertEqual(self.ed.patch.level, 99)
            out.level_set.emit(90)                               # dragged
            self.assertEqual((self.ed.patch.level, out.value), (90, 90))
            out.level_set.emit(500)                              # clamped to 120
            self.assertEqual(self.ed.patch.level, 120)
            self.assertEqual(self.sent, [(spec.slots, 2, 99), (spec.slots, 2, 90), (spec.slots, 2, 120)])

    def test_wheel_invert(self):
        self.load(patch.G3)
        self.win.cfg["wheel_invert"] = True
        try:
            self.ed.output.turned.emit(1)
            self.assertEqual(self.ed.patch.level, 99)
        finally:
            self.win.cfg["wheel_invert"] = False

    def test_pedal_level_shows_up(self):
        for spec in (patch.G3, patch.G5):
            self.load(spec)
            self.ed._pedal_param(spec.slots, 2, 64)
            self.assertEqual(self.ed.patch.level, 64)
            self.assertEqual(self.ed.output.value, 64)
            self.assertEqual(self.sent, [])                    # shown, not sent back to the pedal

    def test_held_when_not_playing(self):
        self.load(patch.G3)
        self.win.cfg["live_edit"] = False
        self.ed.output.level_set.emit(70)
        self.assertEqual(self.sent, [])
        self.assertTrue(self.ed.held)
        self.assertEqual(self.ed.patch.level, 70)

    def test_box_stays_out_of_the_scroll(self):
        self.load(patch.G5)
        self.assertIsNot(self.ed.output.parent(), self.ed.board)
        self.assertNotIn(self.ed.output, self.ed.board.slots)


if __name__ == "__main__":
    unittest.main()
