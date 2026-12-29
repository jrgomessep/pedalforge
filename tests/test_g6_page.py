"""The G6's Firmware page (app/g6_page.py) in the real window, with the fake pedal of test_g6_setup. No pedal is touched."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app import device, editor, g6_page, i18n, live, settings, start  # noqa: E402
from test_g6_setup import DRIVE, G6, HALL, LITE, LOADER, g6_read, ns, patch  # noqa: E402

while str(ROOT / "g6") in sys.path:              # put there by the test modules: its build_nam.py would hide the G3's
    sys.path.remove(str(ROOT / "g6"))


class G6PageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir, self.port = Path(tmp.name), G6()
        real = g6_read.Reader.wait

        def wait(s, accept, timeout=0):
            while s.port.queue:
                if (r := real(s, accept, 0.005)) is not None:
                    return r

        @contextmanager
        def midi(name):
            if self.port is None:
                raise g6_page.zoom_usb.FlashError("no port")
            yield self.port
        cfg = {**settings.DEFAULTS, "pedal": "g6", "remember": True, "backup_dir": str(self.dir / "b"), "check_updates": False,
               "language": "pt", "patch_names": {}, "rig": {}, "rig_manual": {}, "nam": {}, "last_flash": {}, "updater": {}}
        self.editor_connects = mock.Mock()
        for p in (mock.patch.object(settings, "save", lambda c: None), mock.patch.object(settings, "load", lambda: cfg),
                  mock.patch.object(settings, "move_backups", lambda a, b: None), mock.patch.object(settings, "LOGS", self.dir / "logs"),
                  mock.patch.object(live.Live, "connect", lambda s: self.editor_connects()),
                  mock.patch.object(start.StartScreen, "detect", lambda s: None),
                  mock.patch.object(g6_page.zoom_usb, "MidiPort", midi), mock.patch.object(g6_read.Reader, "wait", wait),
                  mock.patch.object(g6_read.time, "sleep", lambda s: None), mock.patch.dict(ns.STOCK, {HALL: 100.0, DRIVE: 70.0})):
            p.start()
            self.addCleanup(p.stop)

    def open(self):
        i18n.set_lang("pt")
        from app.window import MainWindow
        self.win = MainWindow()
        self.page = self.win.g6_page
        self.settle()
        return self.page

    def settle(self):
        end = time.monotonic() + 30
        while self.page.tasks and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.001)
        self.assertEqual(self.page.tasks, [])

    def installed(self, option, keys=("loader",), patches=None):
        ns.install(self.port, list(keys), option, self.dir / "b")
        self.port.patches = patches or {}
        self.port.sent.clear()

    def test_first_install(self):
        page = self.open()
        self.assertIs(self.win.pages.currentWidget(), page)
        self.editor_connects.assert_not_called()                   # the editor's messages are not the G6's
        self.assertIn("sem NAM", page.now.text())
        self.assertIn("Zoom G6", self.win.pill.text())
        self.assertIn("NAM LOADER, em 48%", page.goes.text())
        self.assertTrue(page.btn_write.isEnabled() and page.warn.isHidden())
        page.write()
        self.assertTrue(self.win.flashing)
        self.settle()
        self.assertFalse(self.win.flashing)
        self.assertEqual(self.port.stored["PFREAD.ZD2"], ns.effect_file("loader", "full"))
        self.assertIn("desligue e ligue", page.note.text())
        self.assertIn("NAM LOADER, em 48%.", page.now.text())
        self.assertFalse(page.btn_write.isEnabled())

    def test_nothing_chosen_and_already_done(self):
        self.installed("small")
        page = self.open()
        self.assertEqual((page.keys, page.option), (["loader"], "small"))      # follows the pedal
        self.assertIn("já está assim", page.note.text())
        page.effects["loader"].click()
        self.assertIn("pelo menos um", page.note.text())
        page.effects["lite"].click()
        self.assertIn("Sai da G6", page.goes.text())
        self.assertTrue(page.btn_write.isEnabled())

    def test_patches_that_do_not_fit(self):
        self.installed("small", patches={12: patch("A<b>", LOADER, HALL, DRIVE)})
        page = self.open()
        page.options["full"].click()
        self.assertFalse(page.warn.isHidden() or page.btn_write.isEnabled())
        self.assertIn("1 patch não cabe com o NAM em 48%", page.warn_title.text())
        self.assertEqual([page.table.itemAt(k).widget().text() for k in range(6)],
                         ["Patch", "Com 36%", "Com 48%", "012 (A<b>)", "91%", "104%"])
        page.btn_keep.click()
        self.assertEqual(page.option, "small")
        self.assertTrue(page.warn.isHidden())
        page.options["full"].click()
        self.port.patches = {}                                     # taken out of the patch, on the pedal
        page.btn_again.click()
        self.settle()
        self.assertEqual(page.option, "full")                      # the user's choice stays
        self.assertTrue(page.warn.isHidden() and page.btn_write.isEnabled())

    def test_effect_in_use_cannot_go(self):
        self.installed("small", ("loader", "lite"), {7: patch("Lite", LITE)})
        page = self.open()
        page.effects["lite"].click()
        self.assertIn("007", page.note.text())
        self.assertFalse(page.btn_write.isEnabled())

    def test_patch_changed_after_the_reading(self):
        self.installed("small")
        page = self.open()
        page.options["full"].click()
        self.port.patches = {3: patch("New", LOADER, HALL, DRIVE)}
        page.write()
        self.settle()
        self.assertFalse(page.warn.isHidden())
        self.assertEqual(self.port.writes(), [])

    def test_open_patch_with_nam(self):
        self.installed("small")
        page = self.open()
        self.port.active_patch = patch("Playing", LOADER)
        page.options["full"].click()
        page.write()
        self.settle()
        self.assertIn("Playing", page.note.text())
        self.assertIn("Nada foi gravado", page.note.text())
        self.assertTrue(page.btn_write.isEnabled())

    def test_no_pedal_and_back(self):
        fake, self.port = self.port, None
        page = self.open()
        self.assertIn("Não achei a G6", page.note.text())
        self.assertFalse(page.btn_read.isHidden() or page.btn_write.isEnabled())
        self.assertIn("desconectada", self.win.pill.text())
        self.port = fake
        page.btn_read.click()
        self.settle()
        self.assertTrue(page.btn_read.isHidden() and page.btn_write.isEnabled())

    def test_failure_while_writing(self):
        page = self.open()
        self.port.fail = {("close", 1): -3}
        page.write()
        self.settle()
        self.assertIn("parou no meio", page.note.text())
        self.assertFalse(page.btn_write.isEnabled() or page.btn_read.isHidden() or self.win.flashing)
        self.assertIn("ERRO", (self.dir / "logs" / "ultima_gravacao.txt").read_text(encoding="utf-8"))

    def test_no_answer_after_writing(self):
        page = self.open()
        self.port.lose = {("list", k) for k in range(1, 9)}
        page.write()
        self.settle()
        self.assertIn("gravado e conferido", page.note.text())
        self.assertNotIn("parou no meio", page.note.text())
        self.assertFalse(page.btn_read.isHidden())

    def test_pages_and_pedal_switch(self):
        self.open()
        self.win._go(0)
        self.assertIs(self.win.pages.currentWidget(), self.win.g6_patches)
        self.win._go(2)
        self.assertTrue(self.win.settings_page.cards[1].isHidden())
        self.win.cfg["pedal"] = "g3"
        self.win._go(2)
        self.assertFalse(self.win.settings_page.cards[1].isHidden())
        self.win._go(1)
        self.assertIs(self.win.pages.currentWidget(), self.win.firmware_page)
        self.assertTrue(self.win.adopt_pedal(SimpleNamespace(pedal="g6")))
        self.assertTrue(self.win.is_g6)

    def test_g3_tools_are_still_found(self):
        code = "import app.window, build_nam; assert 'g3' in build_nam.__file__, build_nam.__file__"
        r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_which_pedal(self):
        self.assertEqual((device.pedal_of(0x6E, "ZOOM G6"), device.pedal_of(0x6E, "ZOOM MS-50G+"), device.pedal_of(0x59, "ZOOM G")),
                         ("g6", None, "g3"))


class LiveTest(unittest.TestCase):
    def test_the_editor_sends_nothing_to_a_g6(self):
        sent = []

        class Port:
            name = "ZOOM G6"

            def send(self, m):
                sent.append(bytes(m))

            def recv(self, timeout):
                return bytes.fromhex("f07e0006 02526e00 2100322e3030f7")

            def close(self):
                pass
        app = QApplication.instance() or QApplication(sys.argv)
        found = []
        with mock.patch.object(live, "LivePort", lambda name: Port()):
            one = live.Live()
            one.connected.connect(found.append)
            one._run()
        app.processEvents()
        self.assertEqual((len(sent), found[0].pedal, one.is_connected), (1, "g6", False))
        self.assertTrue(editor.EditorPage)


if __name__ == "__main__":
    unittest.main()
