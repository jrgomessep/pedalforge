"""Dragging in the patch list (app/editor.py PatchList), offscreen: the places it gives are among the patches, with or without the
names of the banks in the list (the G6 has them)."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QListWidgetItem  # noqa: E402

from app import editor  # noqa: E402

APP = QApplication.instance() or QApplication([])


class PatchDragTest(unittest.TestCase):
    def make(self, bank):
        """12 patches; bank: with a name before each 4 of them."""
        self.list = editor.PatchList()
        self.list.setItemDelegate(editor.DropDelegate(self.list))
        self.rows = {}
        for n in range(12):
            if bank and n % 4 == 0:
                head = QListWidgetItem("Bank")
                head.setFlags(Qt.NoItemFlags)
                self.list.addItem(head)
            it = QListWidgetItem(f"{n:02d} patch")
            it.setData(Qt.UserRole, n + 1)
            self.list.addItem(it)
            self.rows[n] = self.list.count() - 1
        self.list.drag_enabled = True
        self.list.resize(200, 600)
        self.list.show()
        self.addCleanup(self.list.close)
        self.got = []
        for kind in ("move", "swap", "copy"):
            getattr(self.list, kind + "_requested").connect(lambda a, b, kind=kind: self.got.append((kind, a, b)))

    def drag(self, a, row, where, keys=Qt.NoModifier):
        """Patch a dropped at `where` (0 to 1) of the height of a row."""
        view, self.got = self.list.viewport(), []
        rect = lambda r: self.list.visualItemRect(self.list.item(r))
        start = rect(a).center()
        QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, start)
        QTest.mouseMove(view, start + QPoint(0, 12))
        if self.list.floating is None:                       # the name of a bank does not move
            QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, start)
            return self.got
        r = rect(row)
        y = r.top() + int(where * r.height())
        self.list.last_y = y
        self.list._track(y, keys)
        QTest.mouseRelease(view, Qt.LeftButton, keys, QPoint(20, y))
        QTest.qWait(170)                                     # the space closes
        return self.got

    def test_places(self):
        for bank in (False, True):
            with self.subTest(bank=bank):
                self.make(bank)
                r = self.rows
                self.assertEqual(self.drag(r[1], r[6], 0.5), [("swap", 1, 6)])
                self.assertEqual(self.drag(r[1], r[6], 0.5, Qt.ControlModifier), [("copy", 1, 6)])
                self.assertEqual(self.drag(r[1], r[6], 0.1), [("move", 1, 5)])
                self.assertEqual(self.drag(r[1], r[6], 0.9), [("move", 1, 6)])
                self.assertEqual(self.drag(r[9], r[2], 0.1), [("move", 9, 2)])
                self.assertEqual(self.drag(r[9], r[3], 0.9), [("move", 9, 4)])     # the last of a bank
                self.assertEqual(self.drag(r[0], r[11], 0.9), [("move", 0, 11)])
                self.assertEqual(self.drag(r[5], r[5], 0.5), [])
                self.assertEqual(self.drag(r[5], r[6], 0.1), [])                   # where it already is

    def test_the_name_of_a_bank(self):
        self.make(True)
        head = self.rows[4] - 1
        self.assertEqual(self.drag(self.rows[1], head, 0.5), [("move", 1, 3)])
        self.assertEqual(self.drag(self.rows[3], head, 0.5), [])
        self.assertEqual(self.drag(self.rows[1], head, 0.5, Qt.ControlModifier), [])
        self.assertEqual(self.drag(head, self.rows[8], 0.5), [])


if __name__ == "__main__":
    unittest.main()
