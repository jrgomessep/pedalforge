"""What goes in the image is decided in one place (FirmwarePage._image): building from any page of the Firmware
screen gives everything that is set up, and a built image that no longer matches is not offered for flashing."""
import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app import firmware, settings  # noqa: E402
import core  # noqa: E402

PAGES = ("cabir", "nam", "cab")


class Signal:
    def __init__(self):
        self.to = []

    def connect(self, fn):
        self.to.append(fn)

    def emit(self, *a):
        for fn in self.to:
            fn(*a)


class HeldTask:
    """widgets.Task without a thread: runs when the test says so."""
    last = None

    def __init__(self, fn, parent=None):
        self.fn, HeldTask.last = fn, self
        self.done, self.failed, self.message, self.progress = Signal(), Signal(), Signal(), Signal()

    def start(self):
        pass

    def finish(self):
        self.done.emit(self.fn())


class ImageContentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def patch(self, obj, name, value):
        old = getattr(obj, name)
        setattr(obj, name, value)
        self.addCleanup(setattr, obj, name, old)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.built = []
        self.patch(settings, "save", lambda cfg: None)
        self.patch(firmware, "Task", HeldTask)
        self.patch(core, "generate", lambda fw, project, out, **kw: self.done("cabir", project=project, **kw))
        self.patch(core, "generate_nam", lambda fw, nam, out, **kw: (self.done("nam", nam=nam, **kw), {}))
        self.patch(core, "nam_art_fits", lambda *a: True)

    def done(self, what, **kw):
        self.built.append((what, kw))
        out = self.tmp / "bin_resource_mod.bin"
        out.write_bytes(b"x")
        return out

    def file(self, name):
        p = self.tmp / name
        p.write_bytes(b"")
        return str(p)

    def page(self, pedal, irs=0, capture=False, cabs=False, with_cabir=False, host=9):
        nam = core.NamProject(capture=self.file("jcm.nam") if capture else "", with_cabir=with_cabir, host=host)
        cfg = {**copy.deepcopy(settings.DEFAULTS), "pedal": pedal, "output": str(self.tmp),
               "nam": {k: v for k, v in nam.to_json().items() if k != "format"}}
        win = NS(cfg=cfg, settings_page=NS(refresh=lambda: None), set_busy=lambda b: None)
        p = firmware.FirmwarePage(win)
        p.fw = NS(pedal=p.pedal, _art=None, model=lambda m=p.model(): m, text_exists=lambda s: True)
        p._fill_cabs = lambda: None                          # the CABs' page reads the firmware
        p._nam_check = lambda: ({}, None)
        p.project = core.Project(irs=[self.ir(k) for k in range(irs)],
                                 cabs={3: core.CabSwap(self.file("cab.wav"))} if cabs else {})
        p.refresh()
        return p

    def ir(self, k):
        return core.IR(path=self.file(f"ir{k}.wav"), lines=[f"IR{k}", "", ""], taps=512)

    def content(self, p):
        i = p._image()
        return i.nam, i.cabir, i.cabs

    def test_g5_any_page_builds_everything(self):
        for page in PAGES:
            p = self.page("g5", irs=2, capture=True, cabs=True, with_cabir=True, host=11)
            p._set_mode(page)
            self.assertIsNone(p.problem(), page)
            for part in ("NAM", "MonoSynth", "CabIR", "CAB 3"):
                self.assertIn(part, p._summary_text(), page)
            p._main_action()
            HeldTask.last.finish()
            what, kw = self.built[-1]
            self.assertEqual(what, "nam", page)
            self.assertEqual((len(kw["cabir_irs"]), list(kw["cabs"])), (2, [3]), page)
            self.assertEqual({e: k for e, (k, _) in p.built_hosts.items()}, {11: "nam_full", 9: "cabir"}, page)
            self.assertEqual(p.phase, "built")
            for other in PAGES:                              # the same content everywhere: the image stays good
                p._set_mode(other)
                self.assertEqual(p.phase, "built", (page, other))

    def test_g5_both_set_up_go_together(self):
        p = self.page("g5", irs=2)
        p._nam_set_capture(self.file("new.nam"))
        self.assertEqual((self.content(p), p.nam.host), ((True, True, False), 2))
        p = self.page("g5", capture=True)
        p._add([self.file("a.wav")])
        self.assertEqual((self.content(p), p.nam.host), ((True, True, False), 2))
        p._nam_g5_set("with_cabir", False)                   # taken out on purpose
        self.assertEqual(self.content(p), (True, False, False))
        p._nam_set_capture(self.file("other.nam"))           # changing the capture keeps that choice
        self.assertFalse(p.nam.with_cabir)

    def test_g5_cabir_left_out_is_said_on_its_page(self):
        p = self.page("g5", irs=2, capture=True)
        self.assertFalse(p.cabir_warn.isHidden())
        self.assertIn("Incluir o CabIR", p.problem())
        p._cabir_warn_action()
        self.assertEqual((self.content(p), p.problem()), ((True, True, False), None))
        self.assertTrue(p.cabir_warn.isHidden())
        p._nam_g5_set("with_cabir", False)
        p._set_mode("nam")                                   # the tick box is on this page
        self.assertIsNone(p.problem())

    def test_g3_takes_one_and_says_so(self):
        p = self.page("g3", irs=2, capture=True, cabs=True)
        self.assertEqual(self.content(p), (False, True, True))
        self.assertFalse(p.cabir_warn.isHidden())
        p._cabir_warn_action()                               # "Ir para o NAM"
        self.assertEqual((p.mode, self.content(p)), ("nam", (True, False, True)))
        p._set_mode("cab")                                   # the CABs' page keeps the choice
        self.assertEqual(self.content(p), (True, False, True))
        p = self.page("g3", capture=True)                    # nothing else set up: the NAM goes from any page
        for page in PAGES:
            p._set_mode(page)
            self.assertEqual(self.content(p), (True, False, False), page)

    def test_built_image_that_no_longer_matches_is_dropped(self):
        p = self.page("g3", irs=2, capture=True)
        p._main_action()
        HeldTask.last.finish()
        self.assertEqual((p.phase, p.built_kind), ("built", "cabir"))
        p._set_mode("nam")
        self.assertEqual((p.phase, p.last_bin), ("idle", None))
        p._main_action()
        HeldTask.last.finish()
        self.assertEqual((p.phase, p.built_kind), ("built", "nam_full"))
        p.win.cfg["g3_boost"] = not p.win.cfg["g3_boost"]    # Configurações
        p.refresh()
        self.assertEqual(p.phase, "idle")

    def test_changed_while_building(self):
        p = self.page("g3", irs=2, capture=True)
        flashed = []
        p._build(then=lambda: flashed.append(1))
        p._set_mode("nam")
        HeldTask.last.finish()
        self.assertEqual((p.phase, flashed), ("idle", []))

    def test_prepared_original_stays_when_changing_page(self):
        p = self.page("g5", irs=2, capture=True)
        p._flash_original()
        p._set_mode("nam")
        self.assertTrue(p._original_pending())

    def test_remove_a_part(self):
        def flashed():
            p = self.page("g5", irs=2, capture=True, cabs=True, with_cabir=True, host=2)
            settings.set_last_flash(p.win.cfg, "g5", {"date": "x", "original": False, "mode": "nam_cabs",
                                                      "project": p.project.to_json(), "nam": p.nam.to_json()})
            settings.set_hosts(p.win.cfg, "g5", {2: ("nam_full", []), 9: ("cabir", ["A", "B"])})
            self.assertEqual(p._pedal_parts(), ["nam", "cabir", "cabs"])
            return p
        for key, want in (("nam", (False, True, True)), ("cabir", (True, False, True)), ("cabs", (True, True, False))):
            p = flashed()
            p._remove_part(key)
            self.assertEqual(self.content(p), want, key)


if __name__ == "__main__":
    unittest.main()
