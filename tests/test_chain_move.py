"""Dragging pedals in the signal chain (app/board.py, app/editor.py), offscreen and with no pedal: where a drop
lands (swap over the middle, before/after near the edges), the G5's slot 9 that never moves, the board's
animation ending in moved/swapped, and the editor reordering the slots and sending only the ones that changed,
the cheaper ones first."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import ai_tone, editor, i18n, live, patch, settings, start  # noqa: E402
from app.board import final_order, plan_drop  # noqa: E402

SPANS = {k: (k * 100, k * 100 + 80) for k in range(6)}     # slot k shown at 100k..100k+80


class PlanDropTest(unittest.TestCase):
    def test_zones(self):
        order = list(range(6))
        self.assertEqual(plan_drop(340, order, 0, SPANS), ("swap", 3))                  # middle of 3
        self.assertEqual(plan_drop(305, order, 0, SPANS), ("order", [1, 2, 0, 3, 4, 5]))  # left edge of 3
        self.assertEqual(plan_drop(375, order, 0, SPANS), ("order", [1, 2, 3, 0, 4, 5]))  # right edge of 3
        self.assertEqual(plan_drop(390, order, 0, SPANS), ("order", [1, 2, 3, 0, 4, 5]))  # in the gap after 3
        self.assertEqual(plan_drop(40, order, 0, SPANS), ("order", order))              # over its own place
        self.assertIsNone(plan_drop(900, order, 0, SPANS))                              # nowhere
        self.assertEqual(plan_drop(105, order, 4, SPANS), ("order", [0, 4, 1, 2, 3, 5]))  # moving left

    def test_fixed_slot(self):
        order = list(range(6))
        self.assertEqual(plan_drop(505, order, 0, SPANS, fixed=(5,)), ("swap", 5))      # its edges are not a gap
        self.assertEqual(plan_drop(475, order, 0, SPANS, fixed=(5,)), ("order", [1, 2, 3, 4, 0, 5]))
        self.assertEqual(plan_drop(105, order, 5, SPANS, fixed=(5,)), ("swap", 1))      # it only swaps (refused)

    def test_final_order(self):
        self.assertEqual(final_order(4, 1, ("swap", 3)), [0, 3, 2, 1])
        self.assertEqual(final_order(4, 1, ("order", [0, 2, 1, 3])), [0, 2, 1, 3])
        self.assertEqual(final_order(4, 1, None), [0, 1, 2, 3])


class EditorMoveTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = (settings.save, live.Live.connect, start.StartScreen.detect, editor.EditorPage.connect_pedal,
                     live.Live.send_sequence, live.Live.reload)
        settings.save = lambda cfg: None
        live.Live.connect = lambda self: None
        start.StartScreen.detect = lambda self: None
        editor.EditorPage.connect_pedal = lambda self: None
        live.Live.send_sequence = lambda self, seq: cls.sent.append(list(seq))
        live.Live.reload = lambda self: None
        cls.app = QApplication.instance() or QApplication(sys.argv)
        i18n.set_lang("pt")
        from app.window import MainWindow
        cls.win = MainWindow()

    @classmethod
    def tearDownClass(cls):
        (settings.save, live.Live.connect, start.StartScreen.detect, editor.EditorPage.connect_pedal,
         live.Live.send_sequence, live.Live.reload) = cls.saved

    def load(self, spec, names):
        self.ed = self.win.editor_page
        self.win.cfg["pedal"] = spec.pedal
        p = ai_tone.blank_patch(spec)
        by_name = {e.name: eid for eid, e in self.ed.catalogue.items()}
        for k, n in enumerate(names):
            p.slots[k].effect, p.slots[k].on = by_name[n], True
        self.ed.patch, self.ed.program, self.ed.sel = p, 0, 0
        self.ed._refresh_all()
        self.win.cfg["live_edit"] = True
        type(self).sent = []

    def names(self):
        return [self.ed.catalogue[s.effect].name for s in self.ed.patch.slots]

    def test_move_right_and_left(self):
        self.load(patch.G3, ["Comp", "T Scream", "MS 1959"])
        start_names = self.names()
        self.ed._move_slot(0, 2)
        self.assertEqual(self.names()[:3], [start_names[1], start_names[2], start_names[0]])
        self.assertEqual(self.ed.sel, 2)                                   # the selection goes with the pedal
        self.assertEqual(sorted({k for k, _, _ in self.sent[0]}), [0, 1, 2])
        self.ed._move_slot(2, 0)
        self.assertEqual(self.names(), start_names)
        self.assertEqual(self.ed.sel, 0)

    def test_cheaper_first(self):
        self.load(patch.G3, ["MS 1959", "Comp"])
        cost = {k: self.ed.catalogue[s.effect].budget for k, s in enumerate(self.ed.patch.slots)}
        self.ed._move_slot(0, 1)                                           # slot 0 gets Comp (cheaper): first
        first = self.sent[0][0][0]
        self.assertEqual(first, 0 if cost[1] < cost[0] else 1)

    def test_g5_slot9_stays(self):
        self.load(patch.G5, ["Comp", "T Scream"])
        before = self.names()
        self.ed._move_slot(0, 8)
        self.assertEqual(self.names(), before)                             # refused, nothing sent
        self.assertEqual(self.sent, [])
        self.assertEqual(self.ed.board.fixed, (8,))

    def test_board_drag_ends_in_moved(self):
        self.load(patch.G3, ["Comp", "T Scream", "MS 1959"])
        self.win.show()
        board = self.ed.board
        got = []
        board.moved.connect(lambda a, to: got.append((a, to)))
        s0, s2 = board.slots[0], board.slots[2]
        board._drag_start(0, s0.pos() + QPoint(10, 10))
        edge = QPoint(s2.x() + s2.width() - 4, s2.y() + 20)             # right edge of the third pedal
        board._drag_move(edge)
        self.assertEqual(board.order[:3], [1, 2, 0])
        board._drag_end(edge)
        for _ in range(100):
            if board.anim is None:
                break
            QTest.qWait(20)
        self.assertEqual(got, [(0, 2)])
        xs = [s.x() for s in board.slots]
        self.assertEqual(xs, sorted(xs))                                   # back where the layout puts them

    def test_chain_strip_drop(self):
        self.load(patch.G3, ["Comp", "T Scream", "MS 1959"])
        self.win.show()
        QTest.qWait(10)
        chain = self.ed.chain
        moved, swapped = [], []
        chain.move_requested.connect(lambda a, to: moved.append((a, to)))
        chain.swap_requested.connect(lambda a, b: swapped.append((a, b)))
        it0, it2 = chain.items[0], chain.items[2]
        chain.start(it0, QPoint(5, 5))
        chain.move_to(QPoint(it2.x() + it2.width() - 2, it2.y() + 5))    # right edge of the third
        self.assertEqual(chain.order[:3], [1, 2, 0])
        chain.drop()
        self.assertEqual((moved, swapped), ([(0, 2)], []))
        it3 = chain.items[3]
        chain.start(it0, QPoint(5, 5))
        chain.move_to(QPoint(it3.x() + it3.width() // 2, it3.y() + 5))   # middle of the fourth
        chain.drop()
        self.assertEqual(swapped, [(0, 3)])


if __name__ == "__main__":
    unittest.main()
