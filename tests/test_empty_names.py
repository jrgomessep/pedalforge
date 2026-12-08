"""The emptied effects' names follow the app's language: Vazio/Vazio2 or Empty/Empty2 (pedal display and editor)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "g3"), str(ROOT / "g3" / "cabir"), str(ROOT / "g3" / "nam"), str(ROOT / "loader")]
import core  # noqa: E402
import i18n  # noqa: E402
from make_art import F57, width  # noqa: E402


class EmptyNamesTest(unittest.TestCase):
    def tearDown(self):
        i18n.define("pt")

    def test_names_per_language(self):
        i18n.define("pt")
        self.assertEqual(core.empty_names(), ("Vazio", "Vazio2"))
        i18n.define("en")
        self.assertEqual(core.empty_names(), ("Empty", "Empty2"))
        self.assertTrue(all(len(n) <= 8 for n in core.empty_names()))   # G3 descriptor name field

    def test_art_font_has_both(self):
        for title in ("Vazio", "Empty"):
            self.assertTrue(set(title) <= set(F57), title)
            self.assertLessEqual(width(title, F57, scl=2), 66)          # the white panel


if __name__ == "__main__":
    unittest.main()


class ReplacedEffectsTest(unittest.TestCase):
    """The warning before flashing: which pedal effects an image replaces or empties."""
    def tearDown(self):
        i18n.define("pt")

    def test_lists(self):
        sys.path.insert(0, str(ROOT))
        from app.firmware import replaced_effects
        i18n.define("pt")
        self.assertEqual(replaced_effects("g3", {9: ("nam_full", [])}),
                         [("Bomber", "NAM"), ("Z-Organ", "Vazio"), ("M-Filter", "Vazio2")])
        self.assertEqual(replaced_effects("g3", {9: ("cabir", ["A"])}), [("Bomber", "CabIR")])
        self.assertEqual(replaced_effects("g3", None), [])
        i18n.define("en")
        self.assertEqual(replaced_effects("g5", {11: ("nam_full", []), 2: ("cabir", []), 9: ("vazio", None)}),
                         [("Bomber", "Empty"), ("Z-Organ", "CabIR"), ("MonoSynth", "NAM")])
