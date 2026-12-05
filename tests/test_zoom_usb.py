"""Tests for loader/zoom_usb.py against a fake pedal that follows the updater's protocol.

    python tests/test_zoom_usb.py
"""
import os
import queue
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "loader"))
import pedals      # noqa: E402
import zoom_usb    # noqa: E402

zoom_usb.time.sleep = lambda s: None          # no 10 ms pause between chunks in the tests


class FakePedal:
    """Answers like the bootloader in update mode; keeps what was written in self.flash."""

    def __init__(self, model=0x5A, update_mode=True, fail_chunks=(), silent_after=None):
        self.model, self.update_mode = model, update_mode
        self.fail = set(fail_chunks)              # chunk indexes that get one bad status first
        self.silent_after = silent_after
        self.q = queue.Queue()
        self.flash, self.sent, self.erased, self.ended = {}, [], False, False

    def answer(self, *body):
        self.q.put(bytes([0xF0, 0x52, 0x00, self.model, *body, 0xF7]))

    def send(self, m):
        self.sent.append(m)
        if m == zoom_usb.identity_request():
            self.q.put(bytes([0xF0, 0x7E, 0x00, 0x06, 0x02, 0x52, self.model, 0, 0, 0]) + b"2.10\xF7")
            self.q.put(bytes([0xF0, 0x52, 0x00, self.model, 0x17, 0x45, 0xF7]))     # noise
            return
        assert m[:4] == bytes([0xF0, 0x52, 0x00, self.model]), m[:6]
        cmd = m[4]
        if cmd == 0x01:
            self.erased = self.update_mode
            self.answer(0x00, 0x00 if self.update_mode else 0x0B)
        elif cmd == 0x02:
            address, data = zoom_usb.parse_chunk(m)
            k = (address - 0x25000) // 0x1000
            if self.silent_after is not None and k >= self.silent_after:
                return
            if k in self.fail:
                self.fail.discard(k)
                self.answer(0x00, 0x01)
                return
            self.flash[address] = data
            self.answer(0x00, 0x00)
        elif cmd == 0x04:
            self.ended = True
            self.answer(0x00, 0x00)

    def recv(self, timeout):
        try:
            return self.q.get_nowait()
        except queue.Empty:
            return None


class Test(unittest.TestCase):
    def image(self, n=3 * 4096 + 123):
        return os.urandom(n)

    def test_pack7_roundtrip_and_layout(self):
        data = bytes([0x80, 0x01, 0xFF, 0x7F, 0x00, 0x81, 0x02, 0x83])
        p = zoom_usb.pack7(data)
        self.assertEqual(p[0], 0b1010010)               # bits of bytes 0, 2 and 5 (bit 6 = 1st byte)
        self.assertEqual(p[8], 0b1000000)
        self.assertTrue(all(b < 0x80 for b in p))
        self.assertEqual(zoom_usb.unpack7(p), data)

    def test_crc_without_final_xor(self):
        self.assertEqual(zoom_usb.crc32(b"123456789"), 0xCBF43926 ^ 0xFFFFFFFF)

    def test_chunk_message(self):
        data = bytes(range(256)) * 16
        m = zoom_usb.chunk_message(0x5A, 0x26000, data)
        self.assertEqual(m[:5], bytes([0xF0, 0x52, 0x00, 0x5A, 0x02]))
        self.assertEqual(m[5:12], bytes([0x00, 0x40, 0x09, 0, 0, 0x00, 0x20]))   # 0x26000, 0x1000
        self.assertEqual(len(m), 12 + 4096 // 7 * 8 + 2 + 6)                    # 585 groups + 1 byte tail
        self.assertEqual(zoom_usb.parse_chunk(m), (0x26000, data))

    def test_writes_whole_image(self):
        img, pedal = self.image(), FakePedal()
        done = []
        zoom_usb.Writer(pedal, pedals.G3, progress=lambda d, n: done.append((d, n))).write(img)
        self.assertTrue(pedal.erased and pedal.ended)
        flash = b"".join(pedal.flash[a] for a in sorted(pedal.flash))
        self.assertEqual(sorted(pedal.flash), [0x25000, 0x26000, 0x27000, 0x28000])
        self.assertEqual(flash[:len(img)], img)
        self.assertEqual(flash[len(img):], bytes(len(flash) - len(img)))
        self.assertEqual(done[-1], (4, 4))

    def test_retry_after_bad_status(self):
        img, pedal = self.image(), FakePedal(fail_chunks={1, 3})
        zoom_usb.Writer(pedal, pedals.G3).write(img)
        self.assertEqual(sum(1 for m in pedal.sent if m[4:5] == b"\x02"), 6)
        self.assertEqual(b"".join(pedal.flash[a] for a in sorted(pedal.flash))[:len(img)], img)

    def test_not_in_update_mode(self):
        pedal = FakePedal(update_mode=False)
        with self.assertRaisesRegex(zoom_usb.FlashError, "modo de atualização"):
            zoom_usb.Writer(pedal, pedals.G3).write(self.image())
        self.assertFalse(any(m[4:5] == b"\x02" for m in pedal.sent))

    def test_wrong_pedal_writes_nothing(self):
        pedal = FakePedal(model=0x5B)                     # a G5 on the G3 image
        with self.assertRaisesRegex(zoom_usb.FlashError, "G5"):
            zoom_usb.Writer(pedal, pedals.G3).write(self.image())
        self.assertEqual(pedal.sent, [zoom_usb.identity_request()])

    def test_timeout(self):
        zoom_usb.CHUNK_TIMEOUT, old = 0.05, zoom_usb.CHUNK_TIMEOUT
        try:
            with self.assertRaisesRegex(zoom_usb.FlashError, "não respondeu"):
                zoom_usb.Writer(FakePedal(silent_after=2), pedals.G3).write(self.image())
        finally:
            zoom_usb.CHUNK_TIMEOUT = old

    def test_cancel(self):
        pedal, done = FakePedal(), []
        w = zoom_usb.Writer(pedal, pedals.G3, progress=lambda d, n: done.append(d), cancelled=lambda: len(done) > 2)
        with self.assertRaises(zoom_usb.Cancelled):
            w.write(self.image())
        self.assertFalse(pedal.ended)


if __name__ == "__main__":
    unittest.main()
