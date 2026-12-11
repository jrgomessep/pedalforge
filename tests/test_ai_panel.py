"""Tone assistant panel in the editor (app/ai_panel.py), offscreen and with no pedal or network: copy and paste
with the correction request, versions, adjusting an older version, Descartar, the NAM/IR alert and the
modal."""
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QMessageBox  # noqa: E402

from app import ai_panel, ai_tone, editor, i18n, live, settings, start  # noqa: E402


def ans(name, fx):
    return {"name": name, "slots": [{"effect": f, "on": True, "knobs": [], "why": "w"} for f in fx], "summary": "s"}


class PanelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = (settings.save, live.Live.connect, start.StartScreen.detect, editor.EditorPage.connect_pedal)
        settings.save = lambda cfg: None                         # the user's settings stay as they are
        live.Live.connect = lambda self: None                    # and no pedal is touched
        start.StartScreen.detect = lambda self: None
        editor.EditorPage.connect_pedal = lambda self: None
        cls.app = QApplication.instance() or QApplication(sys.argv)
        i18n.set_lang("pt")
        from app.window import MainWindow
        cls.win = MainWindow()
        cls.win.cfg["pedal"] = "g3"

    @classmethod
    def tearDownClass(cls):
        (settings.save, live.Live.connect, start.StartScreen.detect, editor.EditorPage.connect_pedal) = cls.saved

    def setUp(self):
        self.ed = self.win.editor_page
        p = ai_tone.blank_patch(self.ed.spec)
        p.name = "ORIGINAL"
        self.ed.patch, self.ed.program = p, 3
        self.ed._refresh_all()
        self.ed.btn_ai.setChecked(True)
        self.ai = self.ed.ai
        self.ai.request.setPlainText("blues")
        self.win.cfg["ai_tip_alert"] = False                     # the NAM/IR alert has its own test

    def tearDown(self):
        self.ai._drop()                                          # no preview left: closing asks nothing
        self.ed.btn_ai.setChecked(False)

    def clip(self):
        return QApplication.clipboard().text()

    def answer_with(self, *replies):
        """Each time the modal opens, the next reply: ("paste", text) or None (cancel). Whether each was the
        first request of a tone (a new chat) is kept in self.opened."""
        replies, self.opened = list(replies), []

        def run(dlg):
            self.opened.append("first" if dlg.first else "same chat")
            r = replies.pop(0)
            if r is None:
                return False
            dlg.outcome, dlg.answer = r[0], (r[1] if len(r) > 1 else "")
            return True
        self.ai.run_dialog = run
        self.alerts = []

        def alert(box):                                   # kept, and its main button clicked
            self.alerts.append(box.text())
            return [b for b in box.buttons() if box.buttonRole(b) == QMessageBox.AcceptRole][0]
        self.ai.run_alert = alert

    def test_addon_sender(self):
        """An add-on's sender (app/extensions.py) gets the first request, the adjustment and the correction in
        place of copy and paste, and its answers go through the same checks."""
        from app import extensions
        calls = []

        class Fake:
            def available(self, panel):
                return True

            def button(self):
                return "Pela API", "tip"

            def first(self, panel):
                calls.append(("first", panel.first_text()))
                panel.handle_answer(json.dumps(ans("A1", ["Nope"])))

            def follow_up(self, panel, text, intro):
                calls.append(("follow_up", text))
                panel.handle_answer(json.dumps(ans("A2", ["T Scream", "MS 1959"])))

            def correct(self, panel, title, why, errors):
                calls.append(("correct", errors))
                panel.handle_answer(json.dumps(ans("A1", ["T Scream", "US BLUES"])))
        try:
            extensions.set_tone_sender(Fake())
            self.ai.refresh_mode()
            self.assertEqual(self.ai.btn_go.text(), "Pela API")
            self.ai._go()
            self.assertEqual([c[0] for c in calls], ["first", "correct"])
            self.assertIn("blues", calls[0][1])
            self.assertTrue(any("unknown effect" in e for e in calls[1][1]))
            self.assertEqual(self.ed.patch.name, "A1")
            self.ai.adjust.setText("menos grave")
            self.ai._adjust()
            self.assertIn("menos grave", calls[-1][1])
            self.assertEqual((self.ed.patch.name, len(self.ai.versions)), ("A2", 2))
            Fake.available = lambda self, panel: False                  # no license, say: copy and paste again
            self.assertIs(self.ai.sender(), ai_panel.PASTE)
        finally:
            extensions.reset()
            self.ai.refresh_mode()

    def test_paste_flow(self):
        self.answer_with(("paste", "Claro:\n```json\n" + json.dumps(ans("V1", ["Nope"])) + "\n```"),
                         ("paste", json.dumps(ans("V1", ["T Scream", "US BLUES"]))))
        self.ai._go()
        self.assertEqual(self.opened, ["first", "same chat"])           # the error reopened it for the same chat
        self.assertEqual(len(self.alerts), 1)                            # after a clear alert
        self.assertIn("unknown effect", self.clip())                      # correction request copied
        self.assertEqual((self.ed.patch.name, self.ai.original.name), ("V1", "ORIGINAL"))
        self.answer_with(("paste", json.dumps(ans("V2", ["T Scream", "MS 1959"]))))
        self.ai.adjust.setText("menos grave")
        self.ai._adjust()
        self.assertIn("menos grave", self.clip())
        self.assertEqual((self.ed.patch.name, len(self.ai.versions)), ("V2", 2))
        self.ai._pick_version(0)
        self.assertEqual(self.ed.patch.name, "V1")
        self.answer_with(None)
        self.ai.adjust.setText("mais ganho")
        self.ai._adjust()
        self.assertIn("Start from version 1", self.clip())
        self.ai._drop()
        self.assertEqual(self.ed.patch.name, "ORIGINAL")
        self.assertIsNone(self.ai.original)

    def test_tip_alert_once_per_tone(self):
        self.win.cfg.update(ai_tip_alert=True)
        self.ai.output.setCurrentIndex(self.ai.output.findData("fx_return"))
        tone = dict(ans("NUMB", ["GreatMuff", "HW STACK", "Hall"]), rig_tip="NAM de um Hiwatt DR103, só o pré")
        self.answer_with(("paste", json.dumps(tone)))
        self.ai.run_alert = lambda box: (self.alerts.append(box.informativeText()), None)[1]
        self.ai._go()
        self.assertEqual(len(self.alerts), 1)
        self.assertIn("Hiwatt DR103", self.alerts[0])
        self.assertTrue(self.ai.tip.isVisibleTo(self.ai))                # it also stays under the tone
        self.answer_with(("paste", json.dumps(tone)))
        self.ai.run_alert = lambda box: (self.alerts.append(box.informativeText()), None)[1]
        self.ai.adjust.setText("mais eco")
        self.ai._adjust()
        self.assertEqual(self.alerts, [])                               # not again for an adjustment
        self.ai._drop()
        self.win.cfg["ai_tip_alert"] = False                              # Configurações: off
        self.answer_with(("paste", json.dumps(tone)))
        self.ai.run_alert = lambda box: (self.alerts.append(box.informativeText()), None)[1]
        self.ai._go()
        self.assertEqual(self.alerts, [])
        self.ai._drop()
        self.win.cfg["ai_tip_alert"] = True

    def test_tip_buttons(self):
        """The structured tip: "Usar: <download>" hands the file to the Firmware page; "Procurar IR" opens the
        CabIR picker with the search term."""
        from PySide6.QtWidgets import QMessageBox
        dl = {"file": "Hiwatt 4x12 Fane.wav", "kind": "ir", "title": "Hiwatt SE4123 Fane", "gear": "cab",
              "path": "C:/t/Hiwatt 4x12 Fane.wav"}
        self.ed.ai_downloads = lambda rig, files: [dl]
        calls = []
        fp = self.win.firmware_page
        fp.t3k_use, fp.t3k_ir_for_tone = (lambda p: calls.append(("use", p))), (lambda q: calls.append(("ir", q)))
        self.win.cfg.update(ai_tip_alert=True)
        self.ai.output.setCurrentIndex(self.ai.output.findData("frfr"))
        tone = dict(ans("NUMB", ["GreatMuff", "HW STACK", "Hall"]),
                    rig_tip={"text": "IR de Hiwatt 4x12", "nam": "", "ir": "Hiwatt 4x12 Fane", "use": [dl["file"]]})
        seen = []
        for label, want in (("Usar: ", ("use", dl["path"])), ("Procurar IR", ("ir", "Hiwatt 4x12 Fane"))):
            def click(box, label=label):
                seen.append([b.text() for b in box.buttons()])
                return next(b for b in box.buttons() if b.text().startswith(label))
            self.answer_with(("paste", json.dumps(tone)))
            self.ai.run_alert = click
            self.ai.tip_shown = False
            self.ai._go()
            self.assertEqual(calls[-1], want)
            self.ai._drop()
        self.assertIn("Usar: Hiwatt SE4123 Fane", seen[0])
        self.assertNotIn("Procurar NAM no TONE3000", seen[0])
        del self.ed.ai_downloads, fp.t3k_use, fp.t3k_ir_for_tone

    def test_no_json_asks_again(self):
        self.answer_with(("paste", "desculpe, não consigo"), ("paste", json.dumps(ans("OK", ["Comp"]))))
        self.ai._go()
        self.assertEqual(self.ed.patch.name, "OK")
        self.ai._drop()

    def test_other_patch_releases_preview(self):
        self.answer_with(("paste", json.dumps(ans("V1", ["Comp"]))))
        self.ai._go()
        self.ed.program = 7                                           # another patch opened on the pedal
        self.ai.patch_left()
        self.assertIsNone(self.ai.original)

    def close_with(self, label, via_button=False):
        """A preview playing, then Fechar (or the AI button unchecked) answered with the button named label."""
        self.answer_with(("paste", json.dumps(ans("V1", ["Comp"]))))
        self.ai._go()
        self.assertEqual(self.ed.patch.name, "V1")
        asked = []

        def click(box):
            asked.append(sorted(b.text() for b in box.buttons()))
            return next(b for b in box.buttons() if b.text() == label)
        self.ai.run_alert = click
        if via_button:
            self.ed.btn_ai.setChecked(False)
        else:
            self.ai.close_panel()
        self.assertEqual(asked, [["Cancelar", "Descartar", "Manter"]])
        return self.ai.isHidden()

    def test_close_keep(self):
        self.assertTrue(self.close_with("Manter"))
        self.assertEqual(self.ed.patch.name, "V1")
        self.assertIsNone(self.ai.original)

    def test_close_discard(self):
        self.assertTrue(self.close_with("Descartar", via_button=True))
        self.assertEqual(self.ed.patch.name, "ORIGINAL")
        self.assertFalse(self.ed.btn_ai.isChecked())

    def test_close_cancel(self):
        for via in (False, True):
            self.assertFalse(self.close_with("Cancelar", via_button=via))
            self.assertEqual(self.ed.patch.name, "V1")
            self.assertTrue(self.ed.btn_ai.isChecked())
            self.assertIsNotNone(self.ai.original)
            self.ai._drop()

    def test_close_without_preview_asks_nothing(self):
        self.ai.run_alert = lambda box: self.fail("asked")
        self.ai.close_panel()
        self.assertTrue(self.ai.isHidden())


class DialogTest(unittest.TestCase):
    """The modal itself: the request on the clipboard, nothing pasted, the answer."""
    @classmethod
    def setUpClass(cls):
        PanelTest.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls):
        PanelTest.tearDownClass.__func__(cls)

    def test_paste(self):
        from app.ai_dialog import SendDialog
        ed = self.win.editor_page
        p = ai_tone.blank_patch(ed.spec)
        ed.patch, ed.program = p, 1
        ed.ai.request.setPlainText("jazz")
        ed.ai._new_tone()
        text = ed.ai.paste_request()
        self.assertIn("REQUEST\njazz", text)
        d = SendDialog(ed.ai, clip=text)
        self.assertIn("ChatGPT", "".join(w.text() for w in d.findChildren(QLabel)))
        d._use()                                                      # nothing pasted: stays open
        self.assertIsNone(d.outcome)
        d.ans.setPlainText("{}")
        d._use()
        self.assertEqual((d.outcome, d.answer), ("paste", "{}"))


if __name__ == "__main__":
    unittest.main()
