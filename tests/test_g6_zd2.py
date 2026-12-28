"""Zoom G6 effect files: container, checks (g6/zd2.py) and the PFPASS test effect (g6/build_effect.py)."""
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "g6"))
import build_effect  # noqa: E402
import zd2  # noqa: E402

STOCK = Path.home() / "AppData" / "Roaming" / "GL"          # Guitar Lab's copy of the stock effects
NAMES = ("COMP_140", "TS_DRIVE_140", "DELAY_130", "OUT_VP_140", "7_HEAVEN_110", "MA2X12_130")

try:
    CGT = build_effect.find_cgt(None)
except SystemExit:
    CGT = None


class ContainerTest(unittest.TestCase):
    def file(self, **kw):
        args = dict(elf=b"code", effect_id=0x07001000, name="Test", group="SFX", icon=b"", text="t", load=8, params=b"{}")
        return zd2.new(**{**args, **kw})

    def test_round_trip(self):
        z = zd2.Zd2.parse(self.file().to_bytes())
        self.assertEqual((z.id, z.name, z.target, z.load, z.parts[b"DATA"]), (0x07001000, "Test", 4, 8, b"code"))
        self.assertEqual(z.header[0x5F], 7)

    def test_any_changed_byte_is_noticed(self):
        data = self.file().to_bytes()
        for at in (0x0C, 0x60, 0x90, len(data) - 17):
            bad = bytearray(data)
            bad[at] ^= 1
            with self.assertRaises(zd2.Zd2Error):
                zd2.Zd2.parse(bad)

    def test_long_name(self):
        with self.assertRaises(zd2.Zd2Error):
            self.file(name="12345678901")

    def test_pictures(self):
        rows = ["#" + "." * 23] + ["." * 24] * 28 + ["." * 23 + "#"]
        page, bmp = zd2.pages(rows), zd2.bitmap(rows)
        self.assertEqual((len(page), page[0], page[-1], sum(page)), (96, 1, 1 << 5, 33))
        self.assertEqual((len(bmp), bmp[62:66], bmp[-4:]), (0xB6, b"\xff\xff\xfe\0", b"\x7f\xff\xff\0"))


@unittest.skipUnless(all((STOCK / f"{n}.zd2").exists() for n in NAMES), "no Guitar Lab effects here")
class StockTest(unittest.TestCase):
    def test_stock_effects_pass_the_checks(self):
        for n in NAMES:
            with self.subTest(n):
                data = (STOCK / f"{n}.zd2").read_bytes()
                z, _ = zd2.check(data)
                self.assertEqual(z.to_bytes(), data)

    def test_icon_format(self):
        z = zd2.Zd2.parse((STOCK / "COMP_140.zd2").read_bytes())
        ours = zd2.bitmap(build_effect.PASS.picture)
        self.assertEqual(ours[:62], z.parts[b"ICON"][:62])


@unittest.skipUnless(CGT, "no TI compiler here")
class PassTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.listing = build_effect.build(CGT)

    def test_file(self):
        z, e = zd2.check(self.data)
        self.assertEqual((z.name, z.id), ("PF Pass", 0x07001000))
        self.assertEqual({t for _, t, _ in e.relocs}, {1, 9, 10})

    def test_same_file_every_time(self):
        self.assertEqual(build_effect.build(CGT)[0], self.data)

    def test_half(self):
        data, listing = build_effect.build(CGT, build_effect.HALF)
        z, _ = zd2.check(data)
        self.assertEqual((z.name, z.id), ("PF Half", 0x07001001))
        self.assertRegex(listing, r"SET\.S\d\s+A4,24,29,A4")    # 0x3F000000 = 0.5
        with self.assertRaisesRegex(zd2.Zd2Error, "arithmetic"):
            build_effect.check_pass(data, listing.replace("MPYSP", "ADDSP", 1), build_effect.HALF)

    def test_load(self):
        fx = build_effect.LOAD
        data, listing = build_effect.build(CGT, fx)
        z, e = zd2.check(data)
        self.assertEqual((z.name, z.id), ("PF Load", 0x07001002))
        self.assertIn(b'"name":"Load"', z.parts[b"PRME"])
        first = min(v for _, t, v in e.relocs if t == 9 and v >= zd2.CONST_AT and e.read(v, 6) == b"OnOff\0")
        self.assertEqual(zd2.table(e, first, 3)[2][:3], ("Load", 90, 0))         # off by default
        self.assertEqual(build_effect.burn_cycles(listing), 8)
        self.assertEqual([e.word(first + zd2.ENTRY * k + 0x30) for k in range(3)], [0, 0, 0x16])
        for bad, why in ((listing.replace("NOP           1", "NOP           2"), "burn loop"),
                         (listing.replace("MPYSP.M1 ", "CALLP.S2 ", 1), "must not call"),
                         (listing.replace("LDW.D2T1      *B4[7],A5", "LDW.D2T1      *B15[7],A5"), "must not call")):
            self.assertNotEqual(bad, listing)
            with self.assertRaisesRegex(zd2.Zd2Error, why):
                build_effect.check_pass(data, bad, fx)

    def test_checks_refuse_a_broken_effect(self):
        z = zd2.Zd2.parse(self.data)
        head = bytearray(z.header)
        struct.pack_into("<I", head, 0x0C, 0x90)              # an MS+ file
        with self.assertRaisesRegex(zd2.Zd2Error, "not for the G6"):
            zd2.check(zd2.Zd2(bytes(head), z.parts).to_bytes())
        with self.assertRaisesRegex(zd2.Zd2Error, "must not call"):
            build_effect.check_pass(self.data, self.listing.replace("MVK.S2 ", "CALLP.S2 ", 1))


if __name__ == "__main__":
    unittest.main()
