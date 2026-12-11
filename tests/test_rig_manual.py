"""What is on the pedal, told by hand (Configurações > Assistente de IA), for the tone assistant."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import settings  # noqa: E402


class RigManualTest(unittest.TestCase):
    def test_empty_is_forgotten(self):
        cfg = {}
        settings.set_rig_manual(cfg, "g3", "  JCM800 ", ["Marshall.wav", " ", "Orange"])
        self.assertEqual(settings.rig_manual(cfg, "g3"), {"nam": "JCM800", "irs": ["Marshall.wav", "Orange"]})
        self.assertEqual(settings.rig_manual(cfg, "g5"), {})
        settings.set_rig_manual(cfg, "g3", "", [])
        self.assertEqual(settings.rig_manual(cfg, "g3"), {})
        self.assertNotIn("g3", cfg["rig_manual"])

    def test_nothing_told_keeps_the_record(self):
        cfg = {"slot9": "nam_full", "slot9_irs": ["A"], "rig": {"g3": {"nam": "Friedman", "label": "BE100",
                                                                        "ir_files": {"9": ["A.wav"]}}}}
        self.assertEqual(settings.ai_rig(cfg, "g3"), (settings.hosts(cfg, "g3"), settings.rig(cfg, "g3")))

    def test_capture_and_irs_on_the_nam(self):
        cfg = {"slot9": "nam_full", "slot9_irs": None,             # chosen by hand: nothing else known
               "rig_manual": {"g3": {"nam": "JCM800", "irs": ["Marshall 4x12.wav", "Orange"]}}}
        hosts, rig = settings.ai_rig(cfg, "g3")
        self.assertEqual(hosts, {9: ("nam_full", ["Marshall 4x12", "Orange"])})
        self.assertEqual(rig["nam"], "JCM800")
        self.assertEqual(rig["ir_files"], {"9": ["Marshall 4x12.wav", "Orange"]})

    def test_capture_replaces_another_captures_art_and_metadata(self):
        cfg = {"slot9": "nam_full", "rig": {"g3": {"nam": "Friedman", "label": "BE100", "meta": {"gear_model": "BE"}}},
               "rig_manual": {"g3": {"nam": "JCM800"}}}
        _, rig = settings.ai_rig(cfg, "g3")
        self.assertEqual(rig, {"nam": "JCM800"})

    def test_no_nam_on_the_pedal_ignores_the_capture(self):
        cfg = {"slot9": "cabir", "rig_manual": {"g3": {"nam": "JCM800", "irs": ["A"]}}}
        hosts, rig = settings.ai_rig(cfg, "g3")
        self.assertNotIn("nam", rig)
        self.assertEqual(hosts, {9: ("cabir", ["A"])})

    def test_bomber_takes_nothing(self):
        cfg = {"slot9": "bomber", "rig_manual": {"g3": {"nam": "JCM800", "irs": ["A"]}}}
        self.assertEqual(settings.ai_rig(cfg, "g3"), ({}, {}))

    def test_g5_irs_go_to_the_cabir(self):
        cfg = {"hosts_g5": {"9": ["nam_full", ["X"]], "2": ["cabir", None]},
               "rig_manual": {"g5": {"irs": ["Mesa"]}}}
        hosts, rig = settings.ai_rig(cfg, "g5")
        self.assertEqual(hosts, {9: ("nam_full", ["X"]), 2: ("cabir", ["Mesa"])})
        self.assertEqual(rig["ir_files"], {"2": ["Mesa"]})


class RigManualPageTest(unittest.TestCase):
    """The fields in Configurações save it, and the assistant's context uses it. Offscreen, no pedal touched."""
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        from app import editor, i18n, live, start
        cls.saved = (settings.save, live.Live.connect, start.StartScreen.detect, editor.EditorPage.connect_pedal)
        cls.mods = (live, start, editor)
        settings.save = lambda cfg: None                         # the user's settings stay as they are
        live.Live.connect = lambda self: None
        start.StartScreen.detect = lambda self: None
        editor.EditorPage.connect_pedal = lambda self: None
        cls.app = QApplication.instance() or QApplication(sys.argv)
        i18n.set_lang("pt")
        from app.window import MainWindow
        cls.win = MainWindow()

    @classmethod
    def tearDownClass(cls):
        live, start, editor = cls.mods
        (settings.save, live.Live.connect, start.StartScreen.detect, editor.EditorPage.connect_pedal) = cls.saved

    def test_fields_save_and_reach_the_assistant(self):
        page, cfg = self.win.settings_page, self.win.cfg
        pedal = page._slot9_pedal()
        settings.set_slot9(cfg, pedal, "nam_full", None)
        cfg["rig_manual"] = {}
        page.refresh()
        self.assertIn(pedal.upper(), page.rig_title.text())
        page.rig_nam.setText("JCM800")
        page.rig_irs.setText("Marshall 4x12, Orange ,")
        page.rig_irs.editingFinished.emit()
        self.assertEqual(settings.rig_manual(cfg, pedal), {"nam": "JCM800", "irs": ["Marshall 4x12", "Orange"]})
        ctx = self.win.editor_page.ai_context()
        self.assertEqual(ctx.nam_name, "JCM800")
        self.assertEqual(ctx.hosts[9], ("nam_full", ["Marshall 4x12", "Orange"]))
        page.refresh()                                           # shown again as it was told
        self.assertEqual(page.rig_irs.text(), "Marshall 4x12, Orange")
        page.rig_nam.clear()
        page.rig_irs.clear()
        page.rig_nam.editingFinished.emit()
        self.assertEqual(settings.rig_manual(cfg, pedal), {})


if __name__ == "__main__":
    unittest.main()
