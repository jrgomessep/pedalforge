"""Another pedal than the chosen one answers the editor (G5 chosen, G3 plugged in): the app switches to it,
the header shows it connected and the patch list is the G3's. Offscreen, with no pedal touched."""
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app import editor, i18n, live, settings, start  # noqa: E402


def found(pedal, name, update_mode=False):
    return SimpleNamespace(pedal=pedal, name=name, version="2.10", update_mode=update_mode, model=0)


class PedalSwitchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = (settings.save, live.Live.connect, start.StartScreen.detect, editor.EditorPage.connect_pedal)
        settings.save = lambda cfg: None                         # the user's settings stay as they are
        live.Live.connect = lambda self: None                    # and no pedal is touched
        start.StartScreen.detect = lambda self: None
        editor.EditorPage.connect_pedal = lambda self: None
        cls.app = QApplication.instance() or QApplication(sys.argv)
        i18n.set_lang("pt")
        from app.window import MainWindow
        cls.win = MainWindow()

    @classmethod
    def tearDownClass(cls):
        (settings.save, live.Live.connect, start.StartScreen.detect, editor.EditorPage.connect_pedal) = cls.saved

    def setUp(self):
        self.win.cfg["pedal"] = "g5"
        self.win.firmware_page.flashing = False

    def test_g3_answers_where_g5_was_chosen(self):
        self.win.editor_page._connected(found("g3", "Zoom G3"))
        self.assertEqual(self.win.cfg["pedal"], "g3")
        self.assertIn("Zoom G3", self.win.pill.text())
        self.assertNotIn("desconectada", self.win.pill.text())
        self.assertIn("passou da", self.win.statusBar().currentMessage())
        first = self.win.editor_page.patches.item(0).text()
        self.assertTrue(first.startswith("A0"), first)            # G3 labels (the G5's start at 01)

    def test_update_mode_also_switches(self):
        self.win.editor_page._connected(found("g3", "Zoom G3", update_mode=True))
        self.assertEqual(self.win.cfg["pedal"], "g3")
        self.assertIn("modo de atualização", self.win.pill.text())

    def test_not_while_flashing(self):
        self.win.firmware_page.flashing = True
        self.assertFalse(self.win.adopt_pedal(found("g3", "Zoom G3")))
        self.assertEqual(self.win.cfg["pedal"], "g5")

    def test_unknown_pedal_is_not_adopted(self):
        self.assertFalse(self.win.adopt_pedal(found("ms50g", "Zoom MS-50G")))
        self.assertEqual(self.win.cfg["pedal"], "g5")

    def test_same_pedal_changes_nothing(self):
        self.assertFalse(self.win.adopt_pedal(found("g5", "Zoom G5")))


if __name__ == "__main__":
    unittest.main()
