"""G3 unlocked processing (372 MHz): g3/g3_clock372.py, its place in core.generate/generate_nam and the editor's limit."""
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "g3"), str(ROOT / "g3" / "cabir"), str(ROOT / "g3" / "nam"), str(ROOT / "loader"), str(ROOT)]
import g3_clock372 as ck  # noqa: E402
from g3_map_effects import Mem  # noqa: E402

UPDATER = Path("D:/Projetos/Zoom/Updaters originais/G3_v2.10_Win_E/SYSTEM version 2.00 or later/"
               "Zoom G3v2 G3X System v2.10 Updater.exe")
NAM_PROJECT = Path("D:/Projetos/Zoom/Projetos do loader/nam_project.json")   # 90sDualRec + 5 IRs
FLASHED_372 = "2f0a4fb4acc2e2a923c9ab02d4c134973c227d8b2dea26fed9096b9ff71dcb56"   # flashed and checked, 07/12/2026
IRS = Path("D:/Projetos/Zoom/IRs")


class FakeMem:
    """The original 2.10 words clock372 checks, and zeros elsewhere."""
    WORDS = {0xC006233C: 0x019C8028, 0xC0062340: 0x01E00368, 0xC00590D8: 0x0268C028, 0xC00590E0: 0x02047868,
             0xC005E038: 0x004A842A, 0xC005E050: 0x0001042A, 0xC00D0A44: 300_000_000, 0xC0022B28: 0x0221A96A}

    def raw(self, addr, n):
        return b"".join(struct.pack("<I", self.WORDS.get(addr + i, 0)) for i in range(0, n, 4))[:n]


def field(word):
    return (word >> 7) & 0xFFFF


class Clock372Test(unittest.TestCase):
    def test_hook(self):
        self.assertEqual(len(ck.HOOK), 288)
        self.assertEqual(ck.SECTION_COST, 300)
        self.assertEqual(ck.HOOK_SECTION % 32, 0)
        self.assertTrue(0xC00D8240 <= ck.HOOK_SECTION and ck.HOOK_SECTION + 11000 < 0xC0108000)   # padded, below the NAM/CabIR section

    def test_changes(self):
        alts = {int(a["addr"], 16): struct.unpack("<I", bytes.fromhex(a["after"]))[0] for a in ck.changes(FakeMem(), 0xC002D260)}
        self.assertEqual((field(alts[0xC006233C]), field(alts[0xC0062340])), (0xD260, 0xC002))
        self.assertEqual((field(alts[0xC00590E0]) << 16) | field(alts[0xC00590D8]), 186_000_000)
        self.assertEqual(alts[0xC00D0A44], 372_000_000)
        self.assertEqual(struct.unpack("<f", struct.pack("<I", field(alts[0xC0022B28]) << 16))[0], 260.0)
        self.assertEqual((field(alts[0xC005E038]) >> 8, field(alts[0xC005E050]) >> 8), (185, 3))
        for a, w in alts.items():                           # in the instructions only the constant changes
            if a != 0xC00D0A44:
                self.assertEqual(w & ~(0xFFFF << 7), FakeMem.WORDS[a] & ~(0xFFFF << 7))
        with self.assertRaises(ValueError):
            ck.changes(FakeMem(), 0xC002D250)               # not 32-byte aligned
        with self.assertRaises(ValueError):
            ck.changes(FakeMem(), 0xC0100000, limit=261.0)  # does not fit a MVKH

    def test_wrong_firmware(self):
        mem = FakeMem()
        mem.WORDS = {**FakeMem.WORDS, 0xC00590D8: 0}
        with self.assertRaises(ValueError):
            ck.changes(mem, ck.HOOK_SECTION)

    def test_plan(self):
        alts, secs = ck.plan(FakeMem(), 300)
        self.assertEqual(secs, [(ck.HOOK_SECTION, ck.HOOK)])
        self.assertEqual(len(alts), 8)
        nam = [dict(addr="0xc002cb40", after="00" * 572), dict(addr="0xc002cd80", after="00" * 1240)]
        alts, secs = ck.plan(FakeMem(), 8, nam)            # full flash: after the cabinets, 32-byte aligned
        self.assertEqual((secs, alts[-1]["addr"]), ([], "0xc002d260"))
        self.assertEqual(bytes.fromhex(alts[-1]["after"]), ck.HOOK)
        with self.assertRaises(ValueError):                 # no room left in the Bomber area
            ck.plan(FakeMem(), 8, nam + [dict(addr="0xc002d258", after="00" * 12)])
        with self.assertRaises(ValueError):
            ck.plan(FakeMem(), 299)

    def test_editor_limit(self):
        from app import effects
        old = effects.G3_BOOST, effects.DSP_LIMIT
        try:
            effects.DSP_LIMIT = 210.0
            effects.G3_BOOST = False
            self.assertEqual(effects.g3_limit(), 210.0)
            effects.G3_BOOST = True
            self.assertAlmostEqual(effects.g3_limit(), 260.0)
            self.assertLess(89.43 + 73.56 * 2 + 23.02, effects.g3_limit())   # T372C (259.57) fits
            self.assertGreater(89.43 * 3, effects.g3_limit())                 # three 89.43 amps do not
        finally:
            effects.G3_BOOST, effects.DSP_LIMIT = old

    def test_settings_default_off(self):
        from app import settings
        self.assertIs(settings.DEFAULTS["g3_boost"], False)

    @unittest.skipUnless(shutil.which("cl6x") or os.environ.get("C6000_CGT"), "TI C6000 CGT not on this machine")
    def test_hook_source(self):
        cgt = Path(os.environ["C6000_CGT"]) / "bin" if os.environ.get("C6000_CGT") else Path(shutil.which("cl6x")).parent
        work = Path(tempfile.mkdtemp(prefix="clock372_"))
        for f in ("pll372.asm", "link.cmd"):
            shutil.copy(ROOT / "g3" / "clock372" / f, work)
        run = lambda *a: subprocess.run([str(cgt / a[0]), *a[1:]], cwd=work, check=True, capture_output=True)
        run("cl6x.exe", "-mv6740", "--abi=eabi", "-c", "pll372.asm")
        run("cl6x.exe", "-z", "pll372.obj", "link.cmd", "-o", "pll372.out", "--entry_point=hook")
        run("hex6x.exe", "-b", "-o", "pll372.bin", "pll372.out")
        self.assertEqual((work / "pll372.bin").read_bytes(), ck.HOOK)


@unittest.skipUnless(UPDATER.exists(), "Zoom files not on this machine")
class Clock372ImageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import core
        cls.core = core
        cls.fw = core.Firmware(UPDATER)

    def check_boot(self, path, hook_at):
        mem = Mem.from_ais(Path(path).read_bytes())
        self.assertEqual(mem.raw(hook_at, len(ck.HOOK)), ck.HOOK)
        self.assertEqual(field(mem.u32(0xC006233C)) | field(mem.u32(0xC0062340)) << 16, hook_at)
        self.assertEqual(mem.u32(0xC00D0A44), 372_000_000)

    @unittest.skipUnless(NAM_PROJECT.exists(), "NAM project not on this machine")
    def test_nam_5_irs_equals_the_flashed_image(self):
        nam = self.core.NamProject.from_json(json.loads(NAM_PROJECT.read_text(encoding="utf-8")))
        if "90sDualRec" not in Path(nam.capture).name or len(nam.irs) != 5:
            self.skipTest("the app's NAM project is no longer the flashed one (90sDualRec + 5 IRs)")
        out = Path(tempfile.mkdtemp(prefix="g3_372_nam_"))
        path, _ = self.core.generate_nam(self.fw, nam, out, log=lambda *_: None, boost=True)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), FLASHED_372)
        self.check_boot(path, 0xC002D260)

    @unittest.skipUnless((IRS / "Marshall G12.wav").exists(), "IRs not on this machine")
    def test_cabir_image_takes_the_hook_section(self):
        project = self.core.Project(irs=[self.core.IR(path=str(IRS / "Marshall G12.wav"), lines=["MARSHA", "G12", ""])])
        out = Path(tempfile.mkdtemp(prefix="g3_372_cabir_"))
        path = self.core.generate(self.fw, project, out, log=lambda *_: None, boost=True)
        self.check_boot(path, ck.HOOK_SECTION)
        plain = self.core.generate(self.fw, project, Path(tempfile.mkdtemp(prefix="g3_cabir_")), log=lambda *_: None)
        self.assertEqual(Mem.from_ais(plain.read_bytes()).u32(0xC0062340), 0x01E00368)   # off: c_int00 untouched


if __name__ == "__main__":
    unittest.main()
