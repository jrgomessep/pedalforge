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
        for option in nam_g5.OPTIONS:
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
        room = tpl["cab_max"]
        self.assertEqual(room, 14)
        for name, size in (("nam_cab_count", 4), ("nam_cab_ir", 4 * room * 30), ("nam_cab_name", room * 36)):
            o = sym[name] - nam_g5.SEC_LO
            self.assertNotEqual(out[o:o + size], ref[o:o + size])
            out[o:o + size] = ref[o:o + size]
        self.assertEqual(bytes(out), bytes(ref))
        self.assertEqual(struct.unpack_from("<I", sec, sym["nam_cab_count"] - nam_g5.SEC_LO)[0], 1)


    def test_knobs_always_six(self):
        self.assertEqual([k[0] for k in nam_g5.knobs(0)], ["Input", "Mix", "Level", "IR", "HPF", "LPF"])
        self.assertEqual(nam_g5.knobs(0)[3][2:], (0, 0))          # IR: only 0 = no cabinet
        self.assertEqual(nam_g5.knobs(14)[3][2:], (14, 1))


class G5NamAppTest(unittest.TestCase):
    def test_catalogue_and_settings(self):
        sys.path.insert(0, str(ROOT))
        from app import effects, settings
        base = effects.load(pedal="g5")
        cat = effects.catalogue_for(base, "nam_full", ["A", "B"], 14, g5=True)
        self.assertEqual(cat[9].name, "NAM")
        self.assertEqual([p[0] for p in cat[9].params], ["Input", "Mix", "Level", "IR", "HPF", "LPF"])
        self.assertEqual(cat[9].params[3][1], 2)
        self.assertEqual(cat[2].name, base[2].name)               # Z-Organ stays on the G5
        g3 = effects.catalogue_for(effects.load(pedal="g3"), "nam_full", ["A"])
        self.assertEqual(g3[2].name, "Vazio")
        cfg = dict(settings.DEFAULTS)
        settings.set_slot9(cfg, "g5", "nam_full", ["A"])
        self.assertEqual(settings.slot9(cfg, "g5"), ("nam_full", ["A"]))
        self.assertEqual(settings.slot9(cfg, "g3")[0], "cabir")

    def test_core_limits(self):
        sys.path.insert(0, str(ROOT / "loader"))
        import core
        self.assertEqual(core.nam_max_irs("g5"), 14)
        self.assertEqual(core.nam_max_irs("g3"), 7)
        self.assertEqual(core.nam_options("g5"), ("full",))


if __name__ == "__main__":
    unittest.main()


class AutoSavePerPedalTest(unittest.TestCase):
    def test_each_pedal_keeps_its_own(self):
        sys.path.insert(0, str(ROOT))
        from app import settings
        cfg = dict(settings.DEFAULTS)
        self.assertTrue(settings.auto_save(cfg, "g3"))
        self.assertFalse(settings.auto_save(cfg, "g5"))          # off by default on the G5
        settings.set_auto_save(cfg, "g5", True)
        settings.set_auto_save(cfg, "g3", False)
        self.assertEqual((settings.auto_save(cfg, "g3"), settings.auto_save(cfg, "g5")), (False, True))
