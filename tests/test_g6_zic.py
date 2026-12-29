"""Zoom G6 chain pictures (g6/zic.py)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "g6"))
import zic  # noqa: E402

STOCK = Path.home() / "AppData" / "Roaming" / "GL" / "ZIC" / "50_71_2byte_zic"


class ZicTest(unittest.TestCase):
    def test_round_trip(self):
        pixels = [(255, 0, 8 * (k % 3 == 0)) for k in range(zic.WIDTH * zic.HEIGHT)]
        w, h, got = zic.decode(zic.encode(pixels))
        self.assertEqual((w, h, got[:2]), (50, 71, [0xFC01, 0xFC00]))

    def test_long_runs(self):
        data = zic.encode([(0, 0, 0)] * zic.WIDTH * zic.HEIGHT)
        self.assertEqual(data[16:19], b"\0\x80\xff")
        self.assertEqual(len(zic.decode(data)[2]), 3550)

    def test_tile(self):
        self.assertEqual(len({zic.nam_tile(n) for n in ("JCM800", "5150", "A")}), 3)
        for bad in ("", "123456789", "jcm"):
            with self.assertRaises(zic.ZicError):
                zic.nam_tile(bad)

    def test_wide_tile(self):
        self.assertEqual(zic.decode(zic.loader_tile())[:2], (102, 71))

    def test_damaged(self):
        good = zic.nam_tile("X")
        for bad in (b"", good[:-1], good[:-3], b"X" + good[1:]):
            with self.assertRaises(zic.ZicError):
                zic.decode(bad)

    @unittest.skipUnless(STOCK.exists(), "no Guitar Lab pictures here")
    def test_stock_pictures(self):
        for f in STOCK.glob("*.ZIC"):
            data = f.read_bytes()
            w, h, pixels = zic.decode(data)
            if data[4] == zic.RUNS and all(v >> 15 for v in pixels):
                rgb = [((v >> 10 & 31) << 3, (v >> 5 & 31) << 3, (v & 31) << 3) for v in pixels]
                self.assertEqual(zic.encode(rgb, w, h), data, f.name)


if __name__ == "__main__":
    unittest.main()
