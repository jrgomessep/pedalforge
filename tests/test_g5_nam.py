"""G5 NAM template (g5/nam_g5.py): assembling a capture with no compiler gives the compiled bytes."""
import json
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "g5"))
import nam_g5  # noqa: E402
import build_nam as bn  # noqa: E402

CAPTURE = Path("D:/Projetos/NAM/A2/Jcm800.nam")        # the capture the templates were compiled with


class G5NamTemplateTest(unittest.TestCase):
    def test_templates(self):
        for option in ("full", "eco"):
            tpl = json.loads(nam_g5.template_path(option).read_text(encoding="utf-8"))
            self.assertEqual(tpl["format"], nam_g5.TEMPLATE_FORMAT)
            self.assertEqual(tpl["steps"], bn.OPTIONS[option]["steps"])
            self.assertLessEqual(len(tpl["section"]) // 2, nam_g5.SEC_MAX)
            for v in tpl["sym"].values():
                self.assertTrue(nam_g5.SEC_LO <= v < nam_g5.SEC_LO + nam_g5.SEC_MAX)

    @unittest.skipUnless(CAPTURE.exists(), "capture not on this machine")
    def test_assemble_matches_compiled(self):
        tpl = json.loads(nam_g5.template_path("full").read_text(encoding="utf-8"))
        weights, _ = bn.read_capture(CAPTURE)
        ir = dict(name="Test 4x12.wav", secs=[[1.0, 0.0, 0.0, 0.0, 0.0]] * 6)
        sec, sym, _ = nam_g5.assemble(tpl, weights, [ir])
        ref = bytearray.fromhex(tpl["section"])
        self.assertEqual(len(sec), len(ref))
        # the cabinet data differs (the template has none); everything else is the compiled bytes
        out = bytearray(sec)
        for name, size in (("nam_cab_count", 4), ("nam_cab_ir", 4 * 7 * 30), ("nam_cab_name", 7 * 36)):
            o = sym[name] - nam_g5.SEC_LO
            self.assertNotEqual(out[o:o + size], ref[o:o + size])
            out[o:o + size] = ref[o:o + size]
        self.assertEqual(bytes(out), bytes(ref))
        self.assertEqual(struct.unpack_from("<I", sec, sym["nam_cab_count"] - nam_g5.SEC_LO)[0], 1)


if __name__ == "__main__":
    unittest.main()
