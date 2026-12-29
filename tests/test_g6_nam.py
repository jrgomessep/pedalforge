"""NAM as a G6 effect (g6/build_nam.py, g6/effects/nam_g6.c): the file, and the same C code run on the PC.

Needs a capture (G6_NAM, or ../NAM/A2/Jcm800.nam) and ZoomMultistompZDL; the first class also needs the TI compiler,
the second one a C compiler: `pip install ziglang`, or G6_CC with a command that builds 32-bit programs."""
import importlib.util
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "g6"))
import build_effect  # noqa: E402
import build_nam  # noqa: E402
import nam_file  # noqa: E402
import zd2  # noqa: E402
import zic  # noqa: E402

CAPTURE = Path(os.environ.get("G6_NAM") or ROOT.parent / "NAM" / "A2" / "Jcm800.nam")
READY = CAPTURE.exists() and build_nam.REPO.exists()
OTHER = CAPTURE.with_name("90sDualRec-FullRig-Red-Modn-Classic.nam")
CC = os.environ.get("G6_CC", "").split() or (
    [sys.executable, "-m", "ziglang", "cc", "-target", "x86-windows-gnu" if os.name == "nt" else "x86-linux-musl"]
    if importlib.util.find_spec("ziglang") else None)
try:
    CGT = build_effect.find_cgt(None)
except SystemExit:
    CGT = None
WARM = 1 + 40 + 512                              # blocks: weights, history, silence through the network


def compile_host(work, exe, *extra):
    (work / "c6x.h").write_text("")
    subprocess.run([*CC, "-O2", "-ffp-contract=off", "-w", f"-I{work}", f"-I{ROOT / 'g6' / 'effects'}",
                    str(ROOT / "tests" / "g6_nam_host.c"), *extra, "-o", str(exe)], check=True)


def file_memory(files, ready=1, marks=(), used=None):
    """What the G6 keeps at 0xC1200000: the table and, one right after the other, the files. files: [(name, bytes)]."""
    rows, data = b"", b""
    for name, body in files:
        rows += name.encode().ljust(16, b"\0") + struct.pack("<3I", len(data), len(body), name in marks)
        data += body
    head = struct.pack("<4I", ready, len(files), len(data) if used is None else used, 0) + rows
    return head.ljust(0x6D70, b"\0") + data


def network(path, x):
    """The capture, straight from its file: whole-signal convolutions, float64."""
    m = json.loads(path.read_text(encoding="utf-8"))
    if m.get("architecture") == "SlimmableContainer":
        m = m["config"]["submodels"][0]["model"]
    layer, w, at = m["config"]["layers"][0], np.asarray(m["weights"], np.float64), 0

    def take(*shape):
        nonlocal at
        at += (n := int(np.prod(shape)))
        return w[at - n:at].reshape(shape)

    def conv(c, v, d):                           # c: out, in, taps (oldest first)
        k = c.shape[2]
        past = np.pad(v, ((0, 0), ((k - 1) * d, 0)))
        return sum(c[:, :, t] @ past[:, t * d:t * d + v.shape[1]] for t in range(k))
    v, total = take(3)[:, None] * x, 0
    for k, d in zip(layer["kernel_sizes"], layer["dilations"]):
        z = conv(take(3, 3, k), v, d) + take(3)[:, None]
        z = z + take(3)[:, None] * x
        z = np.where(z < 0, .01 * z, z)
        total = total + z
        v = v + take(3, 3) @ z + take(3)[:, None]
    y = conv(take(3, 16)[None], total, 1)[0] + take(1)
    return y * take(1)


@unittest.skipUnless(READY and CGT, "no capture, kernel generator or TI compiler here")
class FileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.listing, _, cls.tile = build_nam.build(CGT, CAPTURE, "Jcm-800 x")

    def test_file(self):
        z, _ = zd2.check(self.data)
        self.assertEqual((z.name, z.id, z.load), ("NAM JCM800", 0x07001003, 150.0))
        self.assertLess(z.load, 310)
        self.assertEqual(build_nam.build(CGT, CAPTURE, "JCM800")[0], self.data)      # the same file every time

    def test_reader(self):
        data, listing, _, _ = build_nam.build(CGT, CAPTURE)
        z, _ = zd2.check(data)
        self.assertEqual((z.name, z.id, z.load), ("NAM LOADER", 0x04001004, 150.0))
        self.assertEqual((z.header[0x5F], z.header[0x6F:0x7A].rstrip(b"\0"), z.parts[b"INFO"][4:10]), (4, b"AMP", b"AMPAMP"))
        self.assertEqual(build_nam.build(CGT, OTHER)[0], data)       # the capture given leaves no trace
        self.assertEqual(z.header[0x58], 2)
        self.assertIn("LDNW", listing)                               # files are not aligned

    def test_lite(self):
        data, _, _, tile = build_nam.build(CGT, CAPTURE, fx=build_nam.LITE)
        z, _ = zd2.check(data)
        self.assertEqual((z.name, z.id, z.header[0x58]), ("NAM LITE", 0x04001005, 1))
        self.assertEqual(zic.decode(tile)[:2], (50, 71))

    def test_loads(self):
        for fx in (build_nam.READER, build_nam.LITE):
            full, small = (zd2.check(build_nam.build(CGT, CAPTURE, fx=fx, load=k)[0])[0] for k in ("full", "small"))
            self.assertEqual((full.load, small.load), (150.0, 113.0))
            self.assertEqual((full.id, full.name), (small.id, small.name))
            full.parts[b"INFO"] = full.parts[b"INFO"][:16] + small.parts[b"INFO"][16:]      # nothing else may differ
            self.assertEqual(full.to_bytes(), small.to_bytes())

    def test_interrupt_rules(self):
        code = self.listing.split("DATA Section")[0]
        build_nam.check_interrupts(code)
        for bad in (code.replace(" DINT", " NOP", 1), code.replace("IRP,B15", "ILC,B15", 1)):
            with self.assertRaises(zd2.Zd2Error):
                build_nam.check_interrupts(bad)


@unittest.skipUnless(READY and CC, "no capture, kernel generator or C compiler here")
class SoundTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.work = work = Path(cls.tmp.name)
        build_nam.write_sources(work, CAPTURE)
        cls.exe = work / "host.exe"
        compile_host(work, cls.exe, str(work / "nam_weights_g6.c"))
        t = np.arange(16 * 2600) / 44100         # just under a second
        cls.x = (.25 * np.sin(2 * np.pi * 110 * t) + .1 * np.sin(2 * np.pi * 1870 * t)).astype("<f4")
        cls.x.tofile(work / "in.f32")

    def play(self, knobs=(50, 100, 100, 0), cost=50000, period=165000, memory=705600, toggle=0):
        out = self.work / f"{self.id()}.f32"
        r = subprocess.run([str(self.exe), str(self.work / "in.f32"), str(out),
                            *map(str, (*knobs, cost, period, memory, toggle))], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.need = int(r.stdout)
        return np.fromfile(out, "<f4")

    def network(self, gain=1.0, start=WARM):
        x = self.x.astype(np.float64) * gain
        x[:16 * start] = 0                       # the network hears silence until it is warm
        return np.clip(network(CAPTURE, x), -1, 1)

    def test_plays_the_capture(self):
        y, ref = self.play(), self.network()
        dry = 16 * WARM
        np.testing.assert_array_equal(y[:dry], self.x[:dry])               # dry sound while it starts
        tail = slice(16 * 2000, None)                                      # the fade to wet is over
        self.assertGreater(np.abs(ref[tail]).max(), .05)
        self.assertLess(np.abs(y[tail] - ref[tail]).max(), 1e-3)

    def test_input_and_level(self):
        y, ref = self.play(knobs=(25, 100, 50, 0)), .5 * self.network(.25)
        tail = slice(16 * 2000, None)
        self.assertLess(np.abs(y[tail] - ref[tail]).max(), 1e-3)

    def test_mix_zero_is_the_dry_sound(self):
        np.testing.assert_array_equal(self.play(knobs=(50, 0, 100, 0)), self.x)

    def test_meter(self):                        # 50000 / 165000 = 30.3%
        full, tail = self.play(), slice(16 * 2000, None)
        np.testing.assert_allclose(self.play(knobs=(50, 100, 100, 30))[tail], .5 * full[tail], atol=1e-6)
        np.testing.assert_array_equal(self.play(knobs=(50, 100, 100, 31))[tail], full[tail])

    def test_fuse(self):
        y = self.play(cost=130000)
        np.testing.assert_allclose(y[16 * 700:], .25 * self.x[16 * 700:], atol=1e-7)
        np.testing.assert_array_equal(self.play(cost=120000), self.play())

    def test_little_memory(self):
        self.play()
        for memory in (0, 1000, self.need - 1):
            np.testing.assert_allclose(self.play(memory=memory), .25 * self.x, atol=1e-7)
        self.assertGreater(np.abs(self.play(memory=self.need + 8) - .25 * self.x).max(), .01)

    def test_on_off_starts_again(self):
        y = self.play(toggle=1500)
        np.testing.assert_array_equal(y[16 * 1499:16 * (1499 + WARM)], self.x[16 * 1499:16 * (1499 + WARM)])
        self.assertLess(np.abs(y[-1600:] - self.network(start=1499 + WARM)[-1600:]).max(), .02)


@unittest.skipUnless(READY and CC and OTHER.exists(), "no captures, kernel generator or C compiler here")
class ReaderTest(unittest.TestCase):
    """NAM LOADER against a made-up copy of the pedal's file memory."""
    RETRY = 2048

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.work = work = Path(cls.tmp.name)
        build_nam.write_sources(work, CAPTURE, build_nam.READER)
        cls.exe = work / "host.exe"
        compile_host(work, cls.exe, "-DREADER")
        cls.one, cls.two = build_nam.capture_file(CAPTURE), build_nam.capture_file(OTHER, "Rectifier")
        t = np.arange(16 * 5000) / 44100
        cls.x = (.25 * np.sin(2 * np.pi * 110 * t) + .1 * np.sin(2 * np.pi * 1870 * t)).astype("<f4")
        cls.x.tofile(work / "in.f32")

    def files(self, *captures):
        """The pedal's own files around the captures, of odd sizes."""
        stock = [(f"FX{k}.ZD2", bytes([k % 251]) * (302 + 2 * k - (k > 0))) for k in range(518)]
        return stock[:300] + list(captures) + stock[300:]

    def play(self, memory, *events, model=1, cost=50000):
        out = self.work / "out.f32"
        for k, m in enumerate([memory, *(e[1] for e in events if isinstance(e[1], bytes))]):
            (self.work / f"m{k}").write_bytes(m)
        k, args = 0, []
        for block, what in events:
            if isinstance(what, bytes):
                k += 1
                what = f"t={self.work / f'm{k}'}"
            args.append(f"{block}:{what}")
        r = subprocess.run([str(self.exe), str(self.work / "in.f32"), str(out), *map(str, (
            model, 50, 100, 100, cost, 165000, 705600, 0)), str(self.work / "m0"), *args], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.shown = r.stdout.splitlines()           # the Model knob's text, for 0 to 100
        return np.fromfile(out, "<f4")

    def assertPlays(self, y, capture, blocks=600):
        """The network sees silence before it is warm: at the end, only its last ~140 ms matter."""
        n = 16 * blocks
        ref = np.clip(network(capture, self.x.astype(np.float64)), -1, 1)[-n:]
        self.assertGreater(np.abs(ref).max(), .05)
        self.assertLess(np.abs(y[-n:] - ref).max(), 2e-3)

    def assertDry(self, y):
        np.testing.assert_array_equal(y, self.x[:len(y)])

    def test_plays_the_capture_of_each_number(self):
        memory = file_memory(self.files(("PNAM02.ZD2", self.two), ("PNAM41.ZD2", self.one)))
        at = struct.unpack_from("<I", memory, 0x10 + 28 * 300 + 16)[0]
        self.assertTrue(at % 4)                                      # a position the DSP cannot read the plain way
        self.assertPlays(self.play(memory, model=2), OTHER)
        y = self.play(memory, model=41)
        self.assertPlays(y, CAPTURE)
        self.assertDry(y[:16 * 560])

    def test_no_capture_is_the_dry_sound(self):
        full = self.files(("PNAM01.ZD2", self.one))
        short, tag = self.one[:-4], b"XNAM" + self.one[4:]
        old = self.one[:8] + b"\2" + self.one[9:]
        flipped = bytearray(self.one)
        flipped[3000] ^= 1
        swapped = self.one[:40] + self.one[44:48] + self.one[40:44] + self.one[48:]
        cases = {"no table": bytes(0x7000), "none": file_memory(self.files()), "being rebuilt": file_memory(full, ready=0),
                 "not valid": file_memory(full, marks=("PNAM01.ZD2",)), "past the end": file_memory(full, used=1000),
                 "too much": file_memory(full, used=1 << 30),
                 "other firmware": b"\1\0\0\0" + b"\xff" * 0x7000}
        for name, body in (("short", short), ("tag", tag), ("version", old), ("flipped", bytes(flipped)), ("swapped", swapped)):
            cases[name] = file_memory(self.files(("PNAM01.ZD2", body)))
        for name, memory in cases.items():
            with self.subTest(name):
                self.assertDry(self.play(memory))
        with self.subTest("other number"):
            self.assertDry(self.play(file_memory(full), model=10))
        with self.subTest("0"):
            self.assertDry(self.play(file_memory(full), model=0))

    def test_model_shows_the_name(self):
        def named(name):
            return self.one[:24] + name.ljust(16, b"\0") + self.one[40:]
        names = {1: b"JCM800", 2: b"5150 Red", 3: b"Dual Rectifier", 4: b"Plexi 1 959", 5: b"Sixteen letters!", 41: b"\xff", 99: b"Z"}
        captures = [(f"PNAM{n:02d}.ZD2", named(t)) for n, t in names.items()]
        self.play(file_memory(self.files(*captures)))
        self.assertEqual([self.shown[n] for n in names], ["JCM800", "5150 Red", "Dual Rec", "Plexi 1", "Sixteen", "41 ---", "Z"])
        self.assertEqual([self.shown[n] for n in (0, 7, 10, 100)], ["NONE", "7 ---", "10 ---", "99 ---"])
        for memory in (bytes(0x7000), b"\1\0\0\0" + b"\xff" * 0x7000, file_memory(self.files(*captures), ready=0),
                       file_memory(self.files(*captures), used=1000), file_memory(self.files(("PNAM01.ZD2", self.one[:-4])))):
            self.play(memory)
            self.assertEqual(self.shown[:4], ["NONE", "1 ---", "2 ---", "3 ---"])

    def test_capture_that_arrives_later(self):
        empty, full = file_memory(self.files()), file_memory(self.files(("PNAM01.ZD2", self.one)))
        y = self.play(empty, (1000, file_memory(self.files(), ready=0)), (1100, full))
        self.assertDry(y[:16 * self.RETRY])
        self.assertPlays(y, CAPTURE)

    def test_table_rebuilt_while_loading(self):
        full = file_memory(self.files(("PNAM01.ZD2", self.one)))
        moved = file_memory(self.files(("PNAM02.ZD2", self.two), ("PNAM01.ZD2", self.one)))
        for block in range(18, 30):                                  # it is found at ~20 and copied in 8 blocks
            y = self.play(full, (block, moved))
            self.assertPlays(y, CAPTURE)

    def test_already_loaded_needs_the_files_no_more(self):
        full = file_memory(self.files(("PNAM01.ZD2", self.one)))
        np.testing.assert_array_equal(self.play(full, (100, bytes(0x7000))), self.play(full))

    def test_turning_model(self):
        memory = file_memory(self.files(("PNAM01.ZD2", self.one), ("PNAM02.ZD2", self.two)))
        still = self.play(memory)
        y = self.play(memory, (2000, "2=2"))
        np.testing.assert_array_equal(y[:16 * 1999], still[:16 * 1999])
        self.assertLess(np.abs(np.diff(y)).max(), 1.5 * np.abs(np.diff(still)).max() + .02)      # no click
        self.assertPlays(y, OTHER)
        gone = self.play(memory, (2000, "2=50"))                     # a number without a capture
        self.assertDry(gone[:16]), np.testing.assert_array_equal(gone[-1600:], self.x[-1600:])
        fast = self.play(memory, *[(2000 + 3 * k, f"2={k}") for k in range(2, 60)], (2300, "2=2"))
        self.assertPlays(fast, OTHER)

    def test_fuse(self):
        memory = file_memory(self.files(("PNAM01.ZD2", self.one)))
        y = self.play(memory, cost=130000)
        np.testing.assert_allclose(y[-1600:], .25 * self.x[-1600:], atol=1e-7)
        off = self.play(memory, (3000, "0=0"), cost=130000)          # off is the dry sound at full volume
        np.testing.assert_array_equal(off[16 * 3000:], self.x[16 * 3000:])

    def test_off_is_the_dry_sound(self):
        """The pedal keeps calling the audio code of an effect that is off (seen on a real G6)."""
        memory = file_memory(self.files(("PNAM01.ZD2", self.one)))
        still = self.play(memory)
        self.assertDry(self.play(memory, (0, "0=0")))                # a patch saved with the effect off
        self.assertPlays(self.play(memory, (0, "0=0"), (1000, "0=1")), CAPTURE)
        y = self.play(memory, (2000, "0=0"))
        np.testing.assert_array_equal(y[:16 * 1999], still[:16 * 1999])
        np.testing.assert_array_equal(y[16 * 2400:], self.x[16 * 2400:])
        self.assertLess(np.abs(np.diff(y)).max(), 1.5 * np.abs(np.diff(still)).max() + .02)      # no click
        self.assertPlays(self.play(memory, (2000, "0=0"), (3000, "0=1")), CAPTURE)
        self.assertDry(self.play(memory, (0, "0=0"), (1500, "2=7"), (2000, "7=50")))             # knobs do not turn it on

    def test_tone(self):
        """Each knob against the formula of its filter, on what the network plays."""
        memory = file_memory(self.files(("PNAM01.ZD2", self.one)))
        n, low = 16 * 1024, (0, "8=25")                              # quiet, so that a boost does not reach the limit
        still = self.play(memory, low)
        np.testing.assert_array_equal(self.play(memory, low, (2000, "3=50")), still)
        f = np.fft.rfftfreq(n, 1 / 44100)
        s = 1j * np.tan(np.pi * np.minimum(f, 22000) / 44100)

        def spectrum(y):
            return np.fft.rfft(y[-n:].astype(np.float64) * np.hanning(n))

        def wanted(bass, middle, treble):
            def warp(hz):
                return np.tan(np.pi * hz / 44100)
            gb, gm, gt = (10 ** (12 * (v - 50) / 50 / 20) for v in (bass, middle, treble))
            b, m, t = warp(250), warp(700), warp(2000)
            shelf = (s + b * gb ** .5) / (s + b / gb ** .5)
            bell = (s * s + s * m * gm ** .5 / .7 + m * m) / (s * s + s * m / gm ** .5 / .7 + m * m)
            return shelf * bell * (gt * s + t * gt ** .5) / (s + t * gt ** .5)
        base = spectrum(still)
        size = np.abs(base)                                          # only the top of each peak: its sides hold other frequencies
        top = (size > np.roll(size, 1)) & (size > np.roll(size, -1))
        strong = np.flatnonzero(top & (size > 1e-3 * size.max()) & (f > 60))
        self.assertGreater(len(strong), 10)
        self.assertGreater(np.ptp(f[strong]), 1500)
        for knobs in ((100, 50, 50), (0, 50, 50), (50, 100, 50), (50, 0, 50), (50, 50, 100), (50, 50, 0), (70, 20, 85)):
            with self.subTest(knobs):
                y = self.play(memory, low, *((0, f"{3 + k}={v}") for k, v in enumerate(knobs)))
                got = np.abs(spectrum(y)[strong]) / np.abs(base[strong])
                np.testing.assert_allclose(20 * np.log10(got / np.abs(wanted(*knobs))[strong]), 0, atol=.1)
        flat = self.play(memory, low, (2000, "3=100"), (2000, "4=100"), (2000, "5=0"), (3500, "3=50"), (3500, "4=50"), (3500, "5=50"))
        np.testing.assert_allclose(flat[-1600:], still[-1600:], atol=1e-6)                       # and back
        self.assertLess(np.abs(np.diff(flat, 2)).max(), 6 * np.abs(np.diff(still, 2)).max())     # no click

    def test_turning_the_tone_does_not_click(self):
        """A plain low note, where steps of the filters stand out: heard on a real G6 as a peak above 9 kHz."""
        memory, t = file_memory(self.files(("PNAM01.ZD2", self.one))), np.arange(len(self.x)) / 44100
        note = (.056 * np.sin(2 * np.pi * 220 * t)).astype("<f4")
        spectrum_from = 9000 / 44100

        def high(y):
            y = y[16 * 1900:].astype(np.float64)
            h = np.fft.rfft(y * np.hanning(len(y)))
            h[np.fft.rfftfreq(len(y)) < spectrum_from] = 0
            return np.abs(np.fft.irfft(h, len(y))).max()
        try:
            note.tofile(self.work / "in.f32")
            for row in (3, 4, 5):
                for start, end in ((0, 50), (50, 0), (50, 100), (0, 100)):
                    with self.subTest(row=row, start=start, end=end):
                        y = self.play(memory, (0, "8=25"), (0, f"{row}={start}"), (3400, f"{row}={end}"))
                        peak = high(y) / np.abs(y[-3200:]).max()
                        print(row, start, end, f"{20 * np.log10(peak):.1f} dB") if "-v" in sys.argv else None
                        self.assertLess(peak, 10 ** (-70 / 20))
        finally:
            self.x.tofile(self.work / "in.f32")

    def test_lite(self):
        """The same effect with fewer knobs: Model, Bass, Treble, Level."""
        exe = self.work / "lite.exe"
        compile_host(self.work, exe, "-DREADER", "-DLITE")
        memory = file_memory(self.files(("PNAM01.ZD2", self.one), ("PNAM02.ZD2", self.two)))
        cases = (((), ()), (((0, "2=2"), (0, "3=80"), (0, "4=30"), (0, "5=60")), ((0, "2=2"), (0, "3=80"), (0, "5=30"), (0, "8=60"))))
        full = [self.play(memory, *f) for _, f in cases]
        with mock.patch.object(type(self), "exe", exe):
            for (lite, _), y in zip(cases, full):
                np.testing.assert_array_equal(self.play(memory, *lite), y)
            self.assertEqual(self.shown[:3], ["NONE", self.shown[1], "Rectifie"])
            self.assertDry(self.play(memory, (0, "0=0")))


class NamFileTest(unittest.TestCase):
    def test_file(self):
        w = np.linspace(-1, 1, nam_file.WEIGHTS, dtype="<f4")
        data = nam_file.pack("5150 Red ~ a very long name", w)
        self.assertEqual((len(data), struct.unpack_from("<I", data, 4)[0]), (7524, 7516))    # one block, exactly
        name, back = nam_file.parse(data)
        self.assertEqual(name, "5150 Red ~ a ver")
        np.testing.assert_array_equal(back, w)
        for bad in (data[:-1], data + b"\0", b"ZDLF" + data[4:], data[:4] + b"\xff" + data[5:], data[:-1] + b"\0"):
            with self.assertRaises(nam_file.NamFileError):
                nam_file.parse(bad)
        w[5] = np.nan
        for name, bad in (("x", w), ("x", w[:-1]), ("é", np.zeros(nam_file.WEIGHTS))):
            with self.assertRaises(nam_file.NamFileError):
                nam_file.pack(name, bad)

    def test_numbers(self):
        self.assertEqual(nam_file.file_name(7), "PNAM07.ZD2")
        self.assertEqual([nam_file.slot_of(n) for n in ("PNAM07.ZD2", "PNAM00.ZD2", "PNAM7.ZD2", "COMP.ZD2")], [7, None, None, None])
        for bad in (0, 100):
            with self.assertRaises(nam_file.NamFileError):
                nam_file.file_name(bad)


if __name__ == "__main__":
    unittest.main()
