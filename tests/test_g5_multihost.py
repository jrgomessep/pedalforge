"""G5 image with CabIR and the NAM together (g5/g5_image.py --cabir-host/--nam-host)."""
import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "g5"), str(ROOT / "g3"), str(ROOT / "g3" / "cabir"), str(ROOT / "loader")]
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

    def test_cabir_alone_only_bomber(self):
        r, _ = self.build("--cabir", str(PROJECT), "--cabir-host", "2")
        self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
