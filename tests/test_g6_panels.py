"""The G6's panels in place of the effect library: the tone assistant and the rhythm. No pedal, no network."""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parent)]
import test_g6_live as live  # noqa: E402
from test_g6_live import solo  # noqa: E402
from test_g6_tone import answer, slot  # noqa: E402

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from app import ai_panel, extensions, g6_live  # noqa: E402
from app.g6_page import g6_catalogue as cat, g6_chain  # noqa: E402


class PanelsTest(live.LiveEditorTest):
    def names(self, p):
        return [cat.effect(b.effect).name for b in p.blocks if b.effect > 1]

    def assistant(self, *replies):
        ed = self.editor()
        ed.state.effects = set(cat.stock())
        ed.btn_ai.click()
        ed.ai.output.setCurrentIndex(ed.ai.output.findData("headphones"))
        ed.ai.request.setPlainText("AC/DC")
        self.replies, self.dialogs = list(replies), []

        def run(dlg):
            self.dialogs.append(dlg.clip)
            dlg.answer = json.dumps(self.replies.pop(0))
            return True
        ed.ai.run_dialog = run
        ed.ai.run_alert = lambda box: self.fail(box.text() + box.detailedText())       # not waited for
        self.addCleanup(lambda: (ed.ai.let_go(), ed._open_panel(None, asked=True)))
        return ed

    def tone(self, name="Rock", gain=70):
        return answer(slot("RC Boost", False, True), slot("MS 1959", GAIN=gain), slot("IR 4"), name=name)

    def make(self, ed):
        ed.ai.btn_go.click()
        self.until(lambda: self.names(self.pedal.now)[:3] == ["RC Boost", "MS 1959", "IR 4"])

    def test_a_tone_plays_without_being_stored(self):
        ed = self.assistant(self.tone())
        self.assertEqual((ed.library.isHidden(), ed.ai.isHidden(), ed.rhythm.isHidden()), (True, False, True))
        before = self.pedal.now.to_bytes()
        self.make(ed)
        self.assertIn("Zoom G6", self.dialogs[0])
        self.assertEqual(QApplication.clipboard().text(), self.dialogs[0])
        self.assertEqual((ed.name.text(), ed.changed, self.pedal.writes), ("Rock", True, 0))
        self.assertEqual(g6_chain.on_foot(ed.patch), [0])
        self.assertIn("Rock · DSP 61%", ed.ai.title.text())
        ed.ai.btn_drop.click()
        self.until(lambda: self.pedal.now.to_bytes() == before)
        self.quiet()
        self.assertEqual((ed.changed, ed.name.text(), ed.ai.result.isHidden(), self.pedal.writes), (False, "Solo", True, 0))

    def test_changes_from_before_come_back(self):
        ed = self.assistant(self.tone())
        ed.name.setText("Mine")
        ed.name.setModified(True)
        ed.name.editingFinished.emit()
        k = next(k for k, s in enumerate(ed.slots) if s.effect)
        ed.cards[k].power.click()
        on = ed.slots[k].on
        self.make(ed)
        ed.ai.btn_drop.click()
        self.until(lambda: self.names(self.pedal.now) == self.names(solo_patch()))
        self.quiet()
        self.assertEqual((ed.name.text(), ed.slots[k].on, ed.changed), ("Mine", on, True))

    def test_use_and_save(self):
        ed = self.assistant(self.tone())
        self.make(ed)
        ed.ai.btn_use.click()
        self.assertIsNone(ed.ai.original)
        ed.btn_store.click()
        self.until(lambda: not ed.storing and ed.live == "on")
        self.assertEqual((self.pedal.stored[57].name, self.names(self.pedal.stored[57]), ed.changed), ("Rock", ["RC Boost", "MS 1959", "IR 4"], False))

    def test_saving_the_preview_is_using_it(self):
        ed = self.assistant(self.tone())
        self.make(ed)
        ed.btn_store.click()
        self.until(lambda: not ed.storing and ed.live == "on")
        self.assertEqual((ed.ai.original, ed.ai.result.isHidden()), (None, True))

    def test_the_panel_is_scrolled_to(self):
        ed = self.assistant(self.tone())
        ed._open_panel(None)
        self.win.resize(1280, 820)
        self.win.show()
        self.addCleanup(self.win.hide)
        self.quiet(0.1)

        def in_sight(w):
            y = w.mapTo(ed.page_scroll.viewport(), w.rect().topLeft()).y()
            return 0 <= y < ed.page_scroll.viewport().height() - 60
        self.assertFalse(in_sight(ed.btn_feet) and in_sight(ed.fx_card))
        ed.btn_rhythm.click()
        self.quiet(0.1)
        self.assertTrue(in_sight(ed.rhythm.btn_play) and in_sight(ed.rhythm.controls["ending"]))
        ed.btn_ai.click()
        self.quiet(0.1)
        self.assertTrue(in_sight(ed.ai.request))
        self.make(ed)
        self.quiet(0.1)
        self.assertTrue(in_sight(ed.ai.title))

    def test_versions(self):
        ed = self.assistant(self.tone(), self.tone("Rock 2", 40))
        self.make(ed)
        ed.ai.adjust.setText("less gain")
        ed.ai.btn_adjust.click()
        self.until(lambda: self.pedal.now.blocks[1].param(0) == 40)
        self.assertIn("less gain", self.dialogs[1])
        ed.ai.vgroup.button(0).click()
        self.until(lambda: self.pedal.now.blocks[1].param(0) == 70)
        ed.discard()                                                # the header's button: as stored, no preview left
        self.until(lambda: self.names(self.pedal.now) == self.names(solo_patch()))
        self.assertIsNone(ed.ai.original)

    def test_a_wrong_answer_asks_for_a_correction(self):
        ed = self.assistant(answer(slot("MS 1959")), self.tone())
        ed.ai.run_alert = lambda box: next(b for b in box.buttons() if box.buttonRole(b) == QMessageBox.AcceptRole)
        self.make(ed)
        self.assertIn("needs a cabinet", self.dialogs[1])

    def test_closing_asks(self):
        ed = self.assistant(self.tone())
        self.make(ed)
        asked = []

        def choose(role):
            def run(box):
                asked.append(box.text())
                return next(b for b in box.buttons() if box.buttonRole(b) == role)
            ed.ai.run_alert = run
        choose(QMessageBox.RejectRole)
        ed.btn_rhythm.click()                                       # Cancelar: the assistant stays
        self.assertEqual((ed.ai.isHidden(), ed.btn_ai.isChecked(), ed.btn_rhythm.isChecked()), (False, True, False))
        choose(QMessageBox.DestructiveRole)
        ed.btn_ai.click()
        self.until(lambda: self.names(self.pedal.now) == self.names(solo_patch()))
        self.assertEqual((ed.ai.isHidden(), ed.library.isHidden(), len(asked)), (True, False, 2))

    def test_another_patch_on_the_pedal(self):
        ed = self.assistant(self.tone())
        self.make(ed)
        self.pedal.step_on(58)
        self.until(lambda: ed.number == 58 and ed.live == "on")
        self.assertEqual((ed.ai.original, ed.ai.result.isHidden()), (None, True))
        self.assertEqual(self.names(self.pedal.now), self.names(self.pedal.stored[58]))

    def test_the_pedal_goes_away_meanwhile(self):
        ed = self.assistant()
        ed._lost(OSError("gone"))
        ed.ai.handle_answer(json.dumps(self.tone()))
        self.assertIn("não está conectada", ed.ai.status.text())
        self.assertEqual(self.pedal.plays, 0)

    def test_discard_with_an_effect_whose_file_is_gone(self):
        ed = self.assistant(self.tone())
        before, real = self.pedal.now.to_bytes(), type(ed.state).load_of
        amp = ed.patch.blocks[0].effect
        self.make(ed)
        with mock.patch.object(type(ed.state), "load_of", lambda s, e: None if e == amp else real(s, e)):
            ed.ai.btn_drop.click()
            self.until(lambda: self.pedal.now.to_bytes() == before)

    def test_senders_that_do_not_know_the_g6(self):
        ed = self.assistant(self.tone())
        with mock.patch.object(extensions, "tone_sender", mock.Mock(spec=["available", "button"])):
            self.assertIs(ed.ai.sender(), ai_panel.PASTE)

    # ------------------------------------------------------------ the rhythm
    def rhythm(self):
        ed = self.editor()
        self.pedal.drums.update(pattern=7, volume=55, ending=2)
        with mock.patch.object(g6_live, "ALIVE", 0.05):
            ed.btn_rhythm.click()
            self.until(lambda: ed.rhythm.controls["pattern"].currentIndex() == 7)
        self.addCleanup(lambda: ed._open_panel(None, asked=True))
        return ed

    def test_rhythm(self):
        ed = self.rhythm()
        c = ed.rhythm.controls
        self.assertEqual((c["pattern"].currentText(), c["volume"].value(), c["count"].isChecked(), c["ending"].currentIndex(), c["loop"].value()),
                         ("8 · Rock1 · 4/4", 55, True, 2, 78))
        self.assertEqual((c["pattern"].count(), c["pattern"].itemText(67), c["pattern"].itemText(57)), (68, "68 · Metro", "58 · 12/8 Grv · 12/8"))
        self.assertIn("214 BPM", ed.rhythm.tempo.text())
        r = ed.rhythm
        self.assertEqual((r.status.text(), r.beats.lit(), r.btn_play.objectName()), ("", None, "primary"))
        r.btn_play.click()
        self.until(lambda: r.beats.on)
        self.assertEqual((self.pedal.beat, r.status.text(), r.btn_play.text(), r.btn_stop.objectName()), (True, "Ritmo tocando", "▶  Tocando", "primary"))
        seen = set()
        self.until(lambda: seen.add(r.beats.lit()) or seen == {0, 1, 2, 3})
        c["pattern"].setCurrentIndex(58)                            # a waltz
        self.assertEqual(r.beats.count, 3)
        c["pattern"].setCurrentIndex(32)
        for v in range(60, 91):
            c["volume"].setValue(v)
        c["count"].click()
        c["ending"].setCurrentIndex(1)
        c["loop"].setValue(20)
        self.until(lambda: self.pedal.drums == dict(pattern=32, volume=90, count=0, ending=1, loop=20))
        self.quiet()
        self.assertEqual((c["volume"].value(), ed.rhythm.numbers["volume"].text(), ed.changed), (90, "90", False))
        ed.rhythm.btn_stop.click()
        self.until(lambda: not r.beats.on)
        self.assertEqual((self.pedal.beat, r.status.text(), r.btn_play.text()), (False, "Ritmo parado", "▶  Tocar"))
        r.btn_play.click()
        self.until(lambda: r.beats.on)
        ed._lost(OSError("gone"))                                   # nothing is known of it any more
        self.assertFalse(r.beats.on or ed.beating)

    def test_what_is_changed_on_the_pedal_shows(self):
        with mock.patch.object(g6_live, "ALIVE", 0.05):
            ed = self.rhythm()
            self.pedal.drums["pattern"] = 12
            self.until(lambda: ed.rhythm.controls["pattern"].currentIndex() == 12)

    def test_the_rhythm_goes_on_but_not_without_the_app(self):
        ed = self.rhythm()
        ed.rhythm.btn_play.click()
        self.until(lambda: self.pedal.beat)
        ed.btn_rhythm.click()
        self.pick(ed, 58)
        self.until(lambda: ed.number == 58 and ed.live == "on")
        self.assertEqual((ed.library.isHidden(), self.pedal.beat), (False, True))
        ed.hush()
        self.win.g6_live.stop()
        self.assertFalse(self.pedal.beat)

    def test_the_rhythm_stops_while_a_patch_opens(self):
        ed = self.rhythm()
        ed.rhythm.btn_play.click()
        self.until(lambda: self.pedal.beat)
        ed.live = "opening"                                         # as right after a patch was stored
        ed.hush()
        self.win.g6_live.stop()
        self.assertFalse(self.pedal.beat)


def solo_patch():
    from app.g6_page import ptcf
    return ptcf.Patch(solo())


for name in [n for n in dir(live.LiveEditorTest) if n.startswith("test_")]:            # those run in their own file
    setattr(PanelsTest, name, None)

if __name__ == "__main__":
    unittest.main()
