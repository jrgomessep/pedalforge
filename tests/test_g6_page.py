"""The G6's Firmware page (app/g6_page.py) in the real window, with the fake pedal of test_g6_setup. No pedal is touched."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager, nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app import device, editor, g6_live, g6_page, i18n, live, settings, start  # noqa: E402
from test_g6_setup import DRIVE, G6, HALL, LITE, LOADER, capture, g6_read, ns, patch  # noqa: E402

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
                  mock.patch.object(g6_live.G6Live, "start", lambda s, stored: None),       # test_g6_live.py has a pedal for it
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
        ns.install(lambda: nullcontext(self.port), list(keys), option, self.dir / "b")
        self.port.patches = patches or {}
        self.port.sent.clear()

    def test_first_install(self):
        page = self.open()
        self.assertIs(self.win.pages.currentWidget(), self.win.g6_patches)
        self.win._go(1)
        self.assertIs(self.win.pages.currentWidget(), page)
        self.editor_connects.assert_not_called()                   # the editor's messages are not the G6's
        self.assertIn("sem NAM", page.now.text())
        self.assertIn("Zoom G6", self.win.pill.text())
        self.assertIn("NAM LOADER (48%)", page.goes.text())
        self.assertTrue(page.btn_write.isEnabled() and page.warn.isHidden())
        self.assertTrue(page.gear.isHidden() and not page.config.isHidden() and not page.empty.isHidden())
        page.write()
        self.assertTrue(self.win.flashing)
        self.settle()
        self.assertFalse(self.win.flashing)
        self.assertEqual(self.port.stored["PFREAD.ZD2"], ns.effect_file("loader", "full"))
        self.assertIn("desligue e ligue", page.note.text())
        self.assertIn("NAM LOADER", page.now.text())
        self.assertIn("48%", page.now_text.text())
        self.assertTrue(page.config.isHidden() and not page.gear.isHidden())      # from now on, behind the gear
        self.assertFalse(page.btn_write.isEnabled())

    def test_nothing_chosen_and_already_done(self):
        self.installed("small")
        page = self.open()
        self.assertEqual((page.keys, page.option), (["loader"], "small"))      # follows the pedal
        self.assertIn("já está assim", page.note.text())
        page.effects["loader"].click()
        self.assertIn("pelo menos um", page.note.text())
        page.effects["lite"].click()
        self.assertIn("Sai:", page.goes.text())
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
        self.assertFalse(page.btn_write.isEnabled() or page.btn_read.isHidden())
        self.port.patches = {}                                     # taken out of the patch, on the pedal
        page.btn_read.click()
        self.settle()
        self.assertTrue(page.btn_write.isEnabled() and page.btn_read.isHidden())

    def test_unknown_load(self):
        """It matters only when the NAM effect's load changes."""
        page = self.with_captures({12: patch("X", LOADER, 0x01000077)})
        page.add([self.nam("A.nam")])
        self.assertTrue(page.btn_write.isEnabled() and page.warn.isHidden())
        page.gear.click()
        page.options["full"].click()
        self.assertFalse(page.btn_write.isEnabled() or page.warn.isHidden())
        self.assertIn("pode não caber", page.warn_title.text())
        self.assertIn("não conhece", page.warn_text.text())

    def read_again(self):
        self.page.phase = "ready"
        self.page.read()
        self.settle()
        return [(c.n, c.name, c.status) for c in self.page.caps]

    def test_captures_after_a_writing_that_stopped(self):
        page = self.with_captures()
        same = [(1, "JCM800", "same"), (2, "5150 Red", "same")]
        page.add([self.nam("A.nam", .1), self.nam("B.nam", .2), self.nam("C.nam", .3)])
        self.port.stored["PNAM03.ZD2"] = page.caps[2].file()                              # A got there
        self.assertEqual(self.read_again(), same + [(3, "A", "same"), (4, "B", "new"), (5, "C", "new")])
        self.port.stored["PNAM04.ZD2"] = capture("Other")                                 # put there by something else
        self.assertEqual(sorted(self.read_again()),
                         same + [(3, "A", "same"), (4, "Other", "same"), (5, "C", "new"), (6, "B", "new")])
        self.assertEqual(sorted(page._changes()), [5, 6])

    def test_capture_that_lost_its_file(self):
        """The old file goes before the new one is written: the change goes on as a new capture with the same number."""
        page = self.with_captures()
        page.caps[1].name = "Novo"
        page._changed()
        del self.port.stored["PNAM02.ZD2"]
        self.assertEqual(self.read_again(), [(1, "JCM800", "same"), (2, "Novo", "new")])
        self.assertEqual(page._changes(), {2: capture("Novo", .25)})

    def test_closing_while_reading(self):
        self.open()
        self.port.sent.clear()
        self.page.phase = "ready"
        self.page.read()
        while not self.port.sent:
            time.sleep(0.001)
        self.assertTrue(self.win.close())
        self.assertEqual(self.page.tasks, [])
        self.assertEqual((self.port.sent[-1][4:-1], self.port.file), (g6_read.PC_OFF, None))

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

    def nam(self, name, weight=0.5):
        """A file on the computer; _read_nam is replaced, except in the test that reads real ones."""
        path = self.dir / name
        path.write_text(str(weight))
        return str(path)

    def fake_nams(self):
        def read(path):
            if "standard" in str(path):
                raise ValueError("not an A2 Lite capture (3-channel WaveNet, 1871 weights)")
            return [float(Path(path).read_text())] * g6_page.nam_file.WEIGHTS, g6_page.short_name(Path(path).stem)
        p = mock.patch.object(g6_page.G6Page, "_read_nam", lambda s, path: read(path))
        p.start()
        self.addCleanup(p.stop)

    def with_captures(self, patches=None):
        self.port.stored.update({"PNAM01.ZD2": capture("JCM800"), "PNAM02.ZD2": capture("5150 Red", .25)})
        self.installed("small", patches=patches)
        self.fake_nams()
        return self.open()

    def test_gear(self):
        page = self.with_captures()
        self.assertTrue(page.config.isHidden() and not page.gear.isHidden())
        page.gear.click()
        self.assertFalse(page.config.isHidden())
        page.options["full"].click()
        self.assertIn("36% → 48%", page.goes.text())
        page.gear.click()
        self.assertTrue(page.config.isHidden() and page.btn_write.isEnabled())
        page.write()
        self.settle()
        self.assertIn("48%", page.now_text.text())
        self.assertEqual(len(page.rows), 2)

    def test_add_rename_replace_and_remove(self):
        page = self.with_captures()
        self.assertEqual([(r.cap.n, r.name.text(), r.status.text()) for r in page.rows], [(1, "JCM800", "Na G6"), (2, "5150 Red", "Na G6")])
        self.assertFalse(page.btn_write.isEnabled())
        left = page._room()
        page.add([self.nam("Dual Rectifier.nam"), self.nam("standard.nam"), self.nam("Quinze letras é.nam")])
        self.assertIn("standard.nam não entrou. Ela não é A2 Lite", page.refused_text.text())
        self.assertEqual([(c.n, c.name) for c in page.caps[2:]], [(3, "Dual Rectifier"), (4, "Quinze letras e")])
        self.assertIn("Dual Rec<", page.rows[2].screen.text())
        self.assertEqual((page.count.text(), page._room()), ("4 capturas", left - 2))
        page.rows[3].btn_out.click()                                # not on the pedal yet: it just leaves the list
        page.rows[0].name.setText("Crunch")
        page.rows[0].name.textEdited.emit("Crunch")
        self.assertEqual((page.rows[0].status.text(), page.rows[0].detail.text()), ("Nome novo", "Era JCM800"))
        page._files = lambda several: [self.nam("Novo.nam", .75)]
        page.rows[1].btn_swap.click()
        self.assertEqual(page._plan(), [("Entra:", "3 Dual Rectifier"), ("Troca:", "2 Novo"), ("Muda de nome:", "1 Crunch")])
        page.write()
        self.settle()
        self.assertEqual({n: d for n, d in self.port.stored.items() if n.startswith("PNAM")},
                         {"PNAM01.ZD2": capture("Crunch"), "PNAM02.ZD2": capture("Novo", .75), "PNAM03.ZD2": capture("Dual Rectifier")})
        self.assertEqual({r.status.text() for r in page.rows}, {"Na G6"})
        page.rows[0].btn_out.click()
        self.assertEqual((page.rows[0].status.text(), page.rows[0].name.isEnabled()), ("Vai sair", False))
        self.assertTrue(page.in_use.count() == 0 and page.btn_write.isEnabled())
        page.write()
        self.settle()
        self.assertNotIn("PNAM01.ZD2", self.port.stored)

    def test_remove_a_capture_in_use(self):
        page = self.with_captures({12: patch("A<b>", LOADER, model=2), 35: patch("B", LOADER, model=2)})
        page.rows[1].btn_out.click()
        texts = [w.text() for w in page.in_use.itemAt(0).widget().findChildren(type(page.note))]
        self.assertIn("2 patches usam a captura 2", texts)
        self.assertTrue(any("012 (A<b>), 035 (B)" in x for x in texts))
        self.assertTrue(page.btn_write.isEnabled())                 # a warning, not a refusal
        page.keep(page.caps[1])
        self.assertEqual((page.in_use.count(), page.btn_write.isEnabled()), (0, False))

    def test_name_needed_and_no_room(self):
        page = self.with_captures()
        page.rows[0].name.setText("")
        page.rows[0].name.textEdited.emit("  ")
        self.assertIn("Dê um nome", page.note.text())
        self.assertFalse(page.btn_write.isEnabled())
        page.rows[0].name.textEdited.emit("JCM800")
        page.state.free = ns.g6_write.SPARE + ns.g6_write.room(g6_page.nam_file.SIZE)
        page.add([self.nam("a.nam"), self.nam("b.nam")])
        self.assertEqual(len(page.caps), 3)
        self.assertIn("Ficou de fora: b.nam", page.refused_text.text())

    def test_reading_again_keeps_what_was_not_written(self):
        page = self.with_captures()
        page.add([self.nam("New.nam")])
        page.rows[1].btn_out.click()
        self.port.stored["PNAM03.ZD2"] = capture("Elsewhere")
        page.write()                                                # the captures are not as the page showed them
        self.settle()
        self.assertEqual(self.port.writes(), [])
        self.assertEqual([(c.n, c.name, c.status) for c in page.caps],
                         [(1, "JCM800", "same"), (2, "5150 Red", "out"), (3, "Elsewhere", "same"), (4, "New", "new")])

    def test_damaged_capture(self):
        self.port.stored["PNAM05.ZD2"] = b"PNAM" + bytes(100)
        page = self.with_captures()
        self.assertEqual((page.rows[2].status.text(), page.btn_write.isEnabled()), ("Danificada", False))
        page.rows[2].btn_out.click()
        page.write()
        self.settle()
        self.assertNotIn("PNAM05.ZD2", self.port.stored)

    def test_real_file_and_tone3000(self):
        page = self.open()
        bad = self.dir / "x.nam"
        bad.write_text("{}")
        page.add([str(bad)])
        self.assertIn("não conseguiu ler", page.refused_text.text())
        got = []
        self.win.firmware_page._t3k_pick = lambda fmt, then, gears, term: got.append(fmt)
        mode = self.win.firmware_page.mode
        page.btn_t3k.click()
        self.assertEqual((got, self.win.firmware_page.mode), (["nam"], mode))       # the G3's page stays as it was
        self.win.firmware_page.t3k_downloaded = lambda kinds: got.append(kinds) or []
        page.btn_library.click()
        self.assertEqual(got[1], (".nam",))

    def test_short_names(self):
        self.assertEqual([g6_page.short_name(x) for x in ("Ação \n 1", "x" * 30, "日本")], ["Acao  1", "x" * 16, ""])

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
        self.port.lose = {("list", k) for k in range(1, 40)}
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
