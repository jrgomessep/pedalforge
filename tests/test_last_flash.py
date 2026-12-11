"""The last image flashed on each pedal is kept (settings.last_flash) and its CabIR list comes back when
PedalForge opens again; settings from before 2.7 fall back to the output folder's loader_project.json."""
import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app import firmware, settings  # noqa: E402
import core  # noqa: E402


def ir(name):
    return core.IR(path=f"C:/irs/{name}.wav", lines=[name.upper()[:6], "", ""])


class LastFlash(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.saved = []
        self._save = settings.save
        settings.save = lambda cfg: self.saved.append(1)
        self.addCleanup(lambda: setattr(settings, "save", self._save))

    def page(self, cfg):
        cfg = {**copy.deepcopy(settings.DEFAULTS), **cfg}
        win = NS(cfg=cfg, settings_page=NS(refresh=lambda: None), set_busy=lambda b: None)
        p = firmware.FirmwarePage(win)
        p.refresh()
        return p

    def test_flash_is_recorded_and_restored(self):
        pg = self.page({"pedal": "g3", "keep_images": False, "rig_manual": {"g3": {"nam": "Old", "irs": ["X"]}}})
        self.assertEqual(pg.project.irs, [])
        image = Path(self.tmp.name) / "img.bin"
        image.write_bytes(b"abc")
        pg.project = core.Project(irs=[ir("Marshall"), ir("Orange")])
        pg.flashed_image = image
        pg.built_hosts = {9: ("cabir", ["MARSHA", "ORANGE"])}
        pg.built_kind = "cabir"
        pg.built_rig = {"ir_files": {"9": ["Marshall.wav", "Orange.wav"]}}
        pg.built_ref = ("cabir", pg.project.to_json(), None)
        firmware.QMessageBox.information = staticmethod(lambda *a, **k: None)
        pg._flash_end(None, pg.pedal)
        rec = settings.last_flash(pg.win.cfg, "g3")
        self.assertEqual(rec["sha256"], "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
        self.assertFalse(rec["original"])
        self.assertEqual(settings.rig_manual(pg.win.cfg, "g3"), {})   # flashed here: what was told by hand goes
        self.assertTrue(self.saved)
        again = self.page(dict(pg.win.cfg))                 # PedalForge opened again
        self.assertEqual([i.file_name() for i in again.project.irs], ["Marshall.wav", "Orange.wav"])
        self.assertFalse(again.dirty)
        again._fill_on_pedal()
        self.assertIn(rec["date"], again.on_pedal[0][1].text())

    def test_original_flash_restores_nothing(self):
        cfg = {"pedal": "g3", "last_flash": {"g3": {"date": "x", "original": True}}}
        self.assertEqual(self.page(cfg).project.irs, [])

    def test_old_settings_use_the_matching_loader_project(self):
        out = Path(self.tmp.name)
        core.Project(irs=[ir("Marshall"), ir("Orange")]).save(out / "loader_project.json")
        rig = {"g3": {"ir_files": {"9": ["Marshall.wav", "Orange.wav"]}}}
        pg = self.page({"pedal": "g3", "output": str(out), "slot9": "cabir", "slot9_irs": ["A", "B"], "rig": rig})
        self.assertEqual(len(pg.project.irs), 2)
        rig["g3"]["ir_files"]["9"] = ["Other.wav"]           # built later, not the one flashed
        pg = self.page({"pedal": "g3", "output": str(out), "slot9": "cabir", "slot9_irs": ["A"], "rig": rig})
        self.assertEqual(pg.project.irs, [])

    def test_unsaved_changes_are_kept(self):
        cfg = {"pedal": "g3", "last_flash": {"g3": {"date": "x", "project": core.Project(irs=[ir("A")]).to_json()}}}
        win = NS(cfg={**copy.deepcopy(settings.DEFAULTS), **cfg}, settings_page=NS(refresh=lambda: None), set_busy=lambda b: None)
        pg = firmware.FirmwarePage(win)
        pg.project = core.Project(irs=[ir("B"), ir("C")])
        pg.dirty = True
        pg.refresh()
        self.assertEqual(len(pg.project.irs), 2)

    def g5_nam_cabir(self):
        """A G5 whose last flash was NAM (Z-Organ) + CabIR (Bomber)."""
        nam = core.NamProject(capture="C:/caps/jcm.nam", host=2, with_cabir=True)
        cfg = {"pedal": "g5", "last_flash": {"g5": {"date": "x", "original": False, "mode": "nam",
                                                    "project": core.Project(irs=[ir("A"), ir("B")]).to_json(),
                                                    "nam": nam.to_json()}}}
        pg = self.page(cfg)
        settings.set_hosts(pg.win.cfg, "g5", {2: ("nam_full", []), 9: ("cabir", ["A", "B"])})
        return pg

    def test_remove_one_part_only_prepares_the_next_image(self):
        pg = self.g5_nam_cabir()
        self.assertEqual(pg._pedal_parts(), ["nam", "cabir"])
        pg._remove_part("cabir")                                  # the NAM stays, where it was
        self.assertEqual((pg.mode, pg.nam.host, pg.nam.with_cabir), ("nam", 2, False))
        self.assertFalse(pg.flash_original or pg.flashing)
        self.assertEqual(pg.phase, "idle")
        self.assertIn("NAM", pg._next_text())
        self.assertNotIn("CabIR", pg._next_text())
        pg = self.g5_nam_cabir()
        pg._remove_part("nam")                                    # the CabIR stays
        self.assertEqual(pg.mode, "cabir")
        self.assertEqual([i.file_name() for i in pg.project.irs], ["A.wav", "B.wav"])

    def test_original_is_prepared_not_flashed(self):
        cfg = {"pedal": "g3", "last_flash": {"g3": {"date": "x", "original": False, "mode": "cabir",
                                                    "project": core.Project(irs=[ir("A")]).to_json()}}}
        pg = self.page(cfg)
        settings.set_hosts(pg.win.cfg, "g3", {9: ("cabir", ["A"])})
        pg.fw = NS()
        pg._update_all = lambda: None
        pg._flash = lambda: self.fail("nothing is flashed when removing")
        pg._remove_part("cabir")                                  # the only part: the original firmware
        self.assertTrue(pg._original_pending())
        self.assertEqual(pg.phase, "built")
        self.assertIn("original", pg._next_text())
        pg._changed()                                             # any edit drops it
        self.assertFalse(pg._original_pending())
        pg._flash_original()
        pg._undo_original()
        self.assertEqual((pg.flash_original, pg.phase), (False, "idle"))


if __name__ == "__main__":
    unittest.main()


class RunningBoostTest(unittest.TestCase):
    """The editor's G3 limit follows the last image flashed on it, not the setting."""

    def test_limit_follows_the_last_flash(self):
        import copy
        from app import effects, settings as S, settings_page
        cfg = copy.deepcopy(S.DEFAULTS)
        cfg["g3_boost"] = True
        self.assertTrue(S.g3_running_boost(cfg))                       # no record: the setting
        S.set_last_flash(cfg, "g3", {"date": "x", "original": True, "boost": True})
        self.assertFalse(S.g3_running_boost(cfg))                      # the original runs at 300 MHz
        settings_page.apply(cfg)
        self.assertFalse(effects.G3_BOOST)
        S.set_last_flash(cfg, "g3", {"date": "x", "original": False, "boost": True})
        settings_page.apply(cfg)
        self.assertTrue(effects.G3_BOOST)
        cfg["g3_boost"] = False                                       # turned off, nothing flashed yet
        settings_page.apply(cfg)
        self.assertTrue(effects.G3_BOOST)
        S.set_last_flash(cfg, "g3", {"date": "x", "original": False, "boost": False})
        settings_page.apply(cfg)
        self.assertFalse(effects.G3_BOOST)
        settings_page.apply(copy.deepcopy(S.DEFAULTS))
