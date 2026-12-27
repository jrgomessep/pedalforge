"""Zoom G6: the patch codec (g6/ptcf.py) and the read-only reader (g6/g6_read.py), with a fake pedal."""
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "g6"), str(ROOT / "loader")]
import g6_read  # noqa: E402
import ptcf  # noqa: E402
import zoom_usb  # noqa: E402


def make(name="Lead", blocks=(), prm2=bytes(range(32)), text=b""):
    n = len(blocks)
    body = name.encode().ljust(10) + b"".join(struct.pack("<I", b.effect) for b in blocks)
    for tag, data in ((b"TXJ1", b""), (b"TXE1", text), (b"EDTB", b"".join(b.raw for b in blocks)), (b"PRM2", prm2)):
        body += tag + struct.pack("<I", len(data)) + data
    return b"PTCF" + struct.pack("<IIII", 26 + len(body), 2, n, 0x1000) + bytes(6) + body


COMP = ptcf.Block.new(0x01000010, (5, 1, 7, 80))
AMP = ptcf.Block.new(0x04000022, (50, 40, 30, 20, 10, 100, 1, 99))
SECOND = ptcf.Block.new(ptcf.SECOND_HALF)
DELAY = ptcf.Block.new(0x08000010, (4015, 30, 40, 1), on=False)


class CodecTest(unittest.TestCase):
    def test_known_entry_bits(self):
        self.assertEqual(ptcf.Block.new(1).raw, b"\x03" + bytes(23))       # an amp's second block
        self.assertEqual(ptcf.Block.new(0).raw, b"\x01" + bytes(23))       # a free block

    def test_fields(self):
        self.assertEqual((AMP.effect, AMP.on, [AMP.param(i) for i in range(8)]),
                         (0x04000022, True, [50, 40, 30, 20, 10, 100, 1, 99]))
        self.assertEqual((DELAY.on, DELAY.param(0)), (False, 4015))

    def test_round_trip_with_padding_and_text(self):
        data = make(blocks=[COMP, AMP, SECOND, DELAY], text=b"my text")
        self.assertEqual(ptcf.Patch(data.ljust(808, b"\0")).to_bytes(), data)

    def test_edit_changes_only_its_bits(self):
        full = ptcf.Block(b"\xff" * 24)
        full.set_param(6, 0)
        self.assertEqual((~int.from_bytes(full.raw, "little")) & (1 << 192) - 1, 0xFF << 98)
        with self.assertRaises(ptcf.PatchError):
            full.set_param(6, 256)

    def test_add_and_remove_blocks(self):
        p = ptcf.Patch(make(blocks=[COMP]))
        p.blocks += [DELAY]
        p.name = "A very long name"
        back = ptcf.Patch(p.to_bytes())
        self.assertEqual((back.name, [b.effect for b in back.blocks]), ("A very lon", [0x01000010, 0x08000010]))
        p.blocks *= 5
        with self.assertRaises(ptcf.PatchError):
            p.to_bytes()

    def test_bad_data(self):
        good = make(blocks=[COMP])
        for bad in (b"", b"PTCF", good[:60], b"XXXX" + good[4:], good.replace(b"EDTB", b"EDTX")):
            with self.assertRaises(ptcf.PatchError):
                ptcf.Patch(bad)

    def test_catalogue(self):
        cat = json.loads((ROOT / "g6" / "effects.json").read_text(encoding="utf-8"))
        self.assertEqual((cat["01000010"]["name"], cat["01000010"]["load"]), ("Comp", 4))
        for k, e in cat.items():
            self.assertLess(int(k, 16), 1 << 29)
            self.assertLessEqual(len(e["params"]), len(ptcf.WIDTHS))


RESULT = b"\x60\x03" + bytes(5)


class FakeG6:
    name = "ZOOM G6"

    def __init__(self, silent=()):
        self.sent, self.queue, self.left, self.silent = [], [], 0, silent
        self.block, self.file, self.hung = RESULT, None, False
        self.stored = {"FLST_SEQ.ZT2": bytes(range(256)) * 5, "COMP.ZD2": b"ZDLF" + b"\xa5" * 1020}
        self.data = make(blocks=[COMP, AMP, SECOND]).ljust(808, b"\0")

    def send(self, m):
        m = bytes(m)
        self.sent.append(m)
        if m == zoom_usb.identity_request():
            self.queue.append(bytes.fromhex("f07e0006 02526e00 2100322e3030f7"))
            return
        body = m[4:-1]
        if self.hung or body in self.silent:
            return
        reply = b"\x00\x00"
        if body[0] == 0x46:
            reply = b"\x45" + body[1:] + b"\x28\x06" + bytes(zoom_usb.pack7(self.data)) + g6_read.crc5(self.data)
        elif body[:3] == b"\x60\x20\x02":
            if self.file is not None:                         # like the real one: waits for its own lock
                self.hung = True
                return
            self.file = self.stored.get(body[12:-1].decode())
            reply = b"\x60\x03\x7f\x7f\x7f\x7f\x0f" if self.file is None else b"\x60\x04\x20\0\0\4" + bytes(11)
        elif body == g6_read.FILE_CLOSE:
            self.file, reply = None, RESULT
        elif body == g6_read.FILE_NEXT:
            block, self.file = self.file[:512], self.file[512:]
            n = len(block)
            tail = bytearray(g6_read.crc5(block))
            tail[4] &= 0x0F
            self.block = (b"\x60\x04\x22\0\0" + bytes([n & 127, n >> 7]) + bytes(zoom_usb.pack7(block)) + tail
                          if n else b"\x60\x04\x22\0\0\0\0" + tail)
            reply = b"\x60\x04\x22\0\0\4" + bytes(11)
        elif body == g6_read.FILE_STATUS:
            reply = self.block
        elif body == b"\x64\x04":
            self.left = 1
        elif body == b"\x64\x05":
            rec = bytearray(22 + 11 * 3)
            rec[:10], rec[32], rec[44:48] = b"\x64\x06COMP.ZD2", 3, bytes([0x1F, 0x1F, 5, 0])
            reply, self.left = (bytes(rec), 0) if self.left else (b"\x64\x07", 0)
        self.queue.append(m[:4] + reply + b"\xf7")

    def recv(self, timeout):
        return self.queue.pop(0) if self.queue else None


class ReaderTest(unittest.TestCase):
    def test_reads_everything(self):
        with tempfile.TemporaryDirectory() as d:
            port = FakeG6()
            rep = g6_read.save(port, Path(d), log=lambda s: None)
            self.assertEqual(len(list(Path(d).glob("*.zptc"))), 240)
        self.assertTrue(all(p["roundtrip"] and p["crc_ok"] for p in rep["patches"]))
        self.assertEqual(rep["effects"][0]["file"], "COMP.ZD2")
        self.assertEqual(rep["effects"][0]["params"], [{"max": 3999, "default": 5}])
        self.assertEqual(port.sent[-1][4:-1], g6_read.PC_OFF)

    def test_refuses_writes(self):
        port = FakeG6()
        for body in (b"\x56", b"\x57", b"\x45\0\0\0\0\0\0", b"\x64\x20\0\0\0\1\0\0\0\0", b"\x46\0\0\x3c\0\0\0",
                     b"\x60\x24COMP.ZD2\0", b"\x60\x20\x01" + bytes(9) + b"COMP.ZD2\0", b"\x60\x23\x40", b"\x60\x09", b"\x60\x20\x02" + bytes(9) + b"G6.ZUF\0", b""):
            with self.assertRaises(g6_read.G6Error):
                g6_read.Reader(port).send(body)
        self.assertEqual(port.sent, [])

    def test_file_names(self):
        """BRGHTHALL.ZD is really stored on a factory G6."""
        for name in ("BRGHTHALL.ZD", "COMP.ZD2", "7_HEAVEN.ZD2", "FLST_SEQ.ZT2"):
            self.assertTrue(g6_read.is_read(g6_read.file_request(name)))
        for name in ("G6.ZUF", "g6.zuf", "G6.ZU", "BRGHTHALL.ZD2", "../X.ZD2", "COMP", "A.B.ZD2", ""):
            with self.assertRaises(ValueError):
                g6_read.file_request(name)

    def test_reads_files(self):
        with tempfile.TemporaryDirectory() as d:
            port = FakeG6()
            g6_read.save_files(port, Path(d), log=lambda s: None)
            for name, data in port.stored.items():
                self.assertEqual((Path(d) / name).read_bytes(), data)
        sent = [m[4:-1] for m in port.sent]
        self.assertEqual(sent[-2:], [g6_read.FILE_CLOSE, g6_read.PC_OFF])
        self.assertNotIn(b"\x60\x09", sent)

    def test_missing_file_is_not_closed(self):
        port = FakeG6()
        with self.assertRaisesRegex(g6_read.G6Error, "could not open"):
            g6_read.Reader(port).file("NOPE.ZD2")
        self.assertEqual(len(port.sent), 1)

    def test_read_error_is_not_the_end(self):
        port = FakeG6()
        send = port.send

        def failing(m):
            send(m)
            if bytes(m[4:-1]) == g6_read.FILE_NEXT and len(port.sent) > 3:
                port.queue[-1] = m[:4] + RESULT + b"\xf7"
        port.send = failing
        with self.assertRaisesRegex(g6_read.G6Error, "read error at 512"):
            g6_read.Reader(port).file("FLST_SEQ.ZT2")
        self.assertIsNone(port.file)

    def test_closes_after_a_bad_block(self):
        port = FakeG6(silent=(g6_read.FILE_STATUS,))
        r = g6_read.Reader(port)
        r.wait = lambda accept, timeout=0.01, w=r.wait: w(accept, 0.01)
        with self.assertRaisesRegex(g6_read.G6Error, "file data"):
            r.file("COMP.ZD2")
        self.assertIsNone(port.file)

    def test_leaves_pc_mode_after_a_failure(self):
        port = FakeG6(silent=(g6_read.patch_request(0),))
        r = g6_read.Reader(port)
        r.wait = lambda accept, timeout=0.01, w=r.wait: w(accept, 0.01)
        with self.assertRaises(g6_read.G6Error), r:
            r.patch(0)
        self.assertEqual(port.sent[-1][4:-1], g6_read.PC_OFF)


if __name__ == "__main__":
    unittest.main()
