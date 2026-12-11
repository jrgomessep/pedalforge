"""G5 image with CabIR and the NAM together (g5/g5_image.py --cabir-host/--nam-host)."""
import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "g5"), str(ROOT / "g3"), str(ROOT / "g3" / "cabir"), str(ROOT / "g3" / "nam"), str(ROOT / "loader")]
from g3_map_effects import Mem  # noqa: E402

UPDATER = Path("D:/Projetos/Zoom/Updaters originais/G5_v1.20_Win_E/SYSTEM version 1.10 or later/"
               "Zoom G5 System v1.20 Updater.exe")
CAPTURE = Path("D:/Projetos/NAM/A2/Jcm800.nam")
PROJECT = Path("D:/Projetos/Zoom/Projetos do loader/projeto_g5.json")   # 8 IRs: only 4 fit beside the NAM
IDS, REC = 0xC011F830, 48


def name_of(mem, effect_id):
    return mem.raw(mem.u32(IDS + 4 * effect_id) + REC, 12).split(b"\0")[0].decode()


@unittest.skipUnless(UPDATER.exists() and CAPTURE.exists() and PROJECT.exists(), "Zoom files not on this machine")
class G5MultiHostTest(unittest.TestCase):
    def setUp(self):
        proj = json.loads(PROJECT.read_text(encoding="utf-8"))
        proj["irs"] = proj["irs"][:4]
        self.project5 = Path(tempfile.mkdtemp(prefix="g5_multihost_proj_")) / "p5.json"
        self.project5.write_text(json.dumps(proj), encoding="utf-8")

    def build(self, *args):
        out = Path(tempfile.mkdtemp(prefix="g5_multihost_"))
        r = subprocess.run([sys.executable, str(ROOT / "g5" / "g5_image.py"), str(UPDATER), str(out), *args],
                           capture_output=True, text=True)
        return r, out

    def test_cabir_zorgan_nam_monosynth(self):
        r, out = self.build("--cabir", str(self.project5), "--cabir-host", "2", "--nam", str(CAPTURE), "--nam-host", "11")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        mem = Mem.from_ais((out / "bin_resource_mod.bin").read_bytes())
        self.assertEqual([name_of(mem, i) for i in (2, 9, 11)], ["CabIR", "Vazio", "NAM"])
        tpl = json.loads((ROOT / "g5" / "nam_templates" / "nam_full_ir.json").read_text(encoding="utf-8"))
        nam_id, cab_id, cond, draw = struct.unpack("<iiII", mem.raw(tpl["sym"]["nam_ui_cfg"], 16))
        self.assertEqual((nam_id, cab_id), (11, 2))
        self.assertTrue(0xC0195000 <= cond < 0xC0195200 and 0xC0195000 <= draw < 0xC0195200)
        self.assertEqual(mem.raw(0xC0194FF0, 16), bytes(16))          # words shared by NAM and CabIR
        report = json.loads((out / "report.json").read_text(encoding="utf-8"))
        real = report["new_section"]
        self.assertEqual([s["addr"] for s in real], ["0xc0190000", "0xc0195000"])
        self.assertLessEqual(int(real[0]["end"], 16), 0xC0195000)
        self.assertLessEqual(int(real[1]["end"], 16), 0xC0198000)
        self.assertEqual(report["flash"]["end"], "0x136000")

    def test_too_many_irs_beside_the_nam(self):
        r, _ = self.build("--cabir", str(PROJECT), "--cabir-host", "2", "--nam", str(CAPTURE))
        self.assertNotEqual(r.returncode, 0)

    def test_same_host_refused(self):
        r, _ = self.build("--cabir", str(self.project5), "--cabir-host", "9", "--nam", str(CAPTURE))
        self.assertNotEqual(r.returncode, 0)

    def test_cabir_alone_in_monosynth(self):
        r, out = self.build("--cabir", str(PROJECT), "--cabir-host", "11")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        mem = Mem.from_ais((out / "bin_resource_mod.bin").read_bytes())
        self.assertEqual([name_of(mem, i) for i in (2, 9, 11)], ["Z-Organ", "Vazio", "CabIR"])
        model = json.loads((ROOT / "g5" / "cabir_model_g5.json").read_text(encoding="utf-8"))
        self.assertEqual(mem.u32(int(model["host_id_addr"], 16)), 11)
        report = json.loads((out / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["flash"]["end"], "0x136000")

    def test_cabir_alone_in_bomber_14_irs(self):
        proj = json.loads(PROJECT.read_text(encoding="utf-8"))
        proj["irs"] = (proj["irs"] * 2)[:14]
        p14 = Path(tempfile.mkdtemp(prefix="g5_p14_")) / "p14.json"
        p14.write_text(json.dumps(proj), encoding="utf-8")
        r, out = self.build("--cabir", str(p14))
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        mem = Mem.from_ais((out / "bin_resource_mod.bin").read_bytes())
        model = json.loads((ROOT / "g5" / "cabir_model_g5.json").read_text(encoding="utf-8"))
        self.assertEqual(mem.u32(int(model["host_id_addr"], 16)), 9)
        self.assertEqual(name_of(mem, 9), "CabIR")


if __name__ == "__main__":
    unittest.main()


class G5HostsAppTest(unittest.TestCase):
    def test_settings_and_catalogue(self):
        sys.path.insert(0, str(ROOT))
        from app import effects, settings
        cfg = dict(settings.DEFAULTS)
        self.assertEqual(settings.hosts(cfg, "g5"), {9: ("cabir", None)})
        settings.set_hosts(cfg, "g5", {9: ("nam_full", ["NO CAB", "A"]), 2: ("cabir", ["X", "Y"])})
        cfg = json.loads(json.dumps(cfg))                        # as saved to disk
        self.assertEqual(settings.hosts(cfg, "g5"), {9: ("nam_full", ["NO CAB", "A"]), 2: ("cabir", ["X", "Y"])})
        cat = effects.catalogue_for_hosts(effects.load(pedal="g5"), settings.hosts(cfg, "g5"), 14, g5=True)
        self.assertEqual((cat[9].name, cat[2].name, cat[11].name), ("NAM", "CabIR", "MonoSynth"))
        self.assertEqual(cat[2].params[0], ("IR", 1, 0))
        settings.set_hosts(cfg, "g5", {11: ("nam_full", []), 2: ("cabir", ["X"]), 9: ("vazio", None)})
        cat = effects.catalogue_for_hosts(effects.load(pedal="g5"), settings.hosts(cfg, "g5"), 14, g5=True)
        self.assertEqual((cat[9].params, cat[11].name), ([], "NAM"))
        settings.set_slot9(cfg, "g5", "bomber", [])              # by hand in Configurações: forgets the hosts
        self.assertEqual(settings.hosts(cfg, "g5"), {})
        self.assertEqual(settings.hosts(cfg, "g3"), {9: ("cabir", None)})

    def test_nam_project_and_label(self):
        import core
        n = core.NamProject(capture="a.nam", host=11, label="JCM800", with_cabir=True, cabir_host=9)
        m = core.NamProject.from_json(n.to_json())
        self.assertEqual((m.host, m.label, m.with_cabir, m.cabir_host), (11, "JCM800", True, 9))
        self.assertEqual(core.NamProject.from_json(dict(format=core.NAM_FORMAT, host=5)).host, 9)
        # CabIR is kept in the Bomber; saved settings with it elsewhere swap places with the NAM
        old = core.NamProject.from_json(dict(format=core.NAM_FORMAT, host=9, with_cabir=True, cabir_host=11))
        self.assertEqual((old.host, old.cabir_host), (11, 9))
        old = core.NamProject.from_json(dict(format=core.NAM_FORMAT, host=11, with_cabir=True, cabir_host=2))
        self.assertEqual((old.host, old.cabir_host), (11, 9))
        alone = core.NamProject.from_json(dict(format=core.NAM_FORMAT, host=9))   # the NAM alone may take the Bomber
        self.assertEqual((alone.host, alone.with_cabir), (9, False))
        self.assertEqual(core.clean_label("jcm 800 ação!!"), "JCM 800 AO")
        self.assertEqual(core.suggested_label("x/90sDualRec-FullRig.nam"), "90SDUALREC")

    @unittest.skipUnless(UPDATER.exists() and CAPTURE.exists() and PROJECT.exists(), "Zoom files not on this machine")
    def test_generate_nam_with_cabir(self):
        import core
        fw = core.Firmware(UPDATER)
        self.assertTrue(core.nam_art_fits(fw, "JCM800", 9))
        self.assertFalse(core.nam_art_fits(fw, "DUALREC 808", 9))
        irs = core.Project.load(PROJECT).irs[:4]
        out = Path(tempfile.mkdtemp(prefix="g5_generate_"))
        nam = core.NamProject(capture=str(CAPTURE), host=11, label="JCM800", with_cabir=True, cabir_host=2)
        path, _ = core.generate_nam(fw, nam, out, log=lambda *_: None, cabir_irs=irs)
        mem = Mem.from_ais(Path(path).read_bytes())
        self.assertEqual([name_of(mem, i) for i in (2, 9, 11)], ["CabIR", "Vazio", "NAM"])
        with self.assertRaises(ValueError):
            core.generate_nam(fw, nam, out, log=lambda *_: None, cabir_irs=core.Project.load(PROJECT).irs)
