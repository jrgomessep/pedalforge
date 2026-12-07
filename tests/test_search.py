"""Effect search in Patches > library: names, categories and the synonym words (effects.search_words)."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import effects  # noqa: E402
from app.editor import matches  # noqa: E402


def found(cat, query):
    return {e.name for e in cat.values() if not e.hidden and matches(query, e)}


class SearchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g3 = effects.with_cabir(effects.load(pedal="g3"), 5)
        cls.g5 = effects.with_cabir(effects.load(pedal="g5"), 5)

    def test_names_as_before(self):
        self.assertEqual(found(self.g3, "tscream"), {"T Scream"})
        self.assertEqual(found(self.g3, "z wild"), {"Z Wild"})
        self.assertEqual(found(self.g3, "tape"), {"TapeEcho"})

    def test_category_words(self):
        drives = {e.name for e in self.g3.values() if e.cat == "drv"}
        self.assertEqual(found(self.g3, "distorção"), drives)
        self.assertEqual(found(self.g3, "distorcao"), drives)
        self.assertEqual(found(self.g3, "eco"), {e.name for e in self.g3.values() if e.cat == "dly"})
        self.assertEqual(found(self.g3, "gabinete"), {"CabIR"})

    def test_gear_and_kinds(self):
        self.assertEqual(found(self.g3, "marshall"), {"Governor", "MS CRUNCH", "MS DRIVE", "B-BREAKER", "MS 1959"})
        self.assertEqual(found(self.g3, "tube screamer"), {"T Scream"})
        self.assertIn("Octave", found(self.g3, "oitava"))
        self.assertNotIn("Chorus", found(self.g3, "oitava"))
        self.assertEqual(found(self.g5, "leslie"), {"Rt Closet", "Rotary-Z"})

    def test_short_words_do_not_use_synonyms(self):
        self.assertEqual(found(self.g3, "ts"), {"T Scream"})        # "ts" starts no synonym on purpose


if __name__ == "__main__":
    unittest.main()
