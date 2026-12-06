"""Frequency response plot (dB on a log frequency axis), drawn with QPainter in the app's colours."""
import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import theme
from .i18n import t

F_LO, F_HI = 40.0, 16000.0
DB_TOP, DB_BOTTOM = 6.0, -36.0
F_TICKS = [(50, "50"), (100, "100"), (200, "200"), (500, "500"), (1000, "1k"), (2000, "2k"),
           (5000, "5k"), (10000, "10k")]


class ResponsePlot(QWidget):
    """set_curves(grid, [(values_db, colour, width, dashed, label)]); the first curve is the
    reference: everything is shifted so its maximum sits at 0 dB."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.grid = None
        self.curves = []
        self.note = ""
        self.setMinimumHeight(220)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_curves(self, grid, curves, note=""):
        self.grid = None if grid is None else np.asarray(grid, float)
        self.curves = curves
        self.note = note
        self.update()

    def _x(self, r, f):
        return r.left() + r.width() * (math.log(f / F_LO) / math.log(F_HI / F_LO))

    def _y(self, r, db):
        db = min(DB_TOP, max(DB_BOTTOM, db))
        return r.top() + r.height() * (DB_TOP - db) / (DB_TOP - DB_BOTTOM)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#121317"))
        small = QFont(self.font())
        small.setPointSizeF(8)
        p.setFont(small)
        r = QRectF(44, 14, self.width() - 58, self.height() - 44)

        p.setPen(QPen(QColor("#24262c"), 1))
        for f, _ in F_TICKS:
            x = self._x(r, f)
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
        for db in range(0, int(DB_BOTTOM) - 1, -6):
            y = self._y(r, db)
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
        p.setPen(QColor(theme.TEXT3))
        for f, text in F_TICKS:
            p.drawText(QRectF(self._x(r, f) - 20, r.bottom() + 4, 40, 14), Qt.AlignCenter, text)
        for db in range(0, int(DB_BOTTOM) - 1, -12):
            p.drawText(QRectF(0, self._y(r, db) - 7, 38, 14), Qt.AlignRight | Qt.AlignVCenter, f"{db}")
        p.drawText(QRectF(r.right() - 40, r.bottom() + 16, 40, 14), Qt.AlignRight, "Hz")

        if self.grid is None or not self.curves:
            p.drawText(r, Qt.AlignCenter, self.note or t("Escolha um IR para ver a resposta", "Choose an IR to see its response"))
            return
        ref = self.curves[0][0]
        shift = -float(np.nanmax(ref)) if np.isfinite(np.nanmax(ref)) else 0.0
        p.save()
        p.setClipRect(r.adjusted(-1, -1, 1, 1))
        for values, colour, width, dashed, _ in reversed(self.curves):
            path, started = QPainterPath(), False
            for f, v in zip(self.grid, values):
                if not np.isfinite(v) or f < F_LO or f > F_HI:
                    started = False
                    continue
                pt = QPointF(self._x(r, f), self._y(r, v + shift))
                if started:
                    path.lineTo(pt)
                else:
                    path.moveTo(pt)
                    started = True
            pen = QPen(QColor(colour), width)
            if dashed:
                pen.setStyle(Qt.DashLine)
            p.setPen(pen)
            p.drawPath(path)
        p.restore()

        x = r.left() + 10
        for _, colour, width, dashed, text in self.curves:
            pen = QPen(QColor(colour), max(2.0, width))
            if dashed:
                pen.setStyle(Qt.DashLine)
            p.setPen(pen)
            p.drawLine(QPointF(x, r.top() + 10), QPointF(x + 16, r.top() + 10))
            p.setPen(QColor(theme.TEXT2))
            w = p.fontMetrics().horizontalAdvance(text)
            p.drawText(QPointF(x + 22, r.top() + 14), text)
            x += w + 44
        if self.note:
            p.setPen(QColor(theme.TEXT3))
            p.drawText(QRectF(r.left(), r.bottom() - 20, r.width() - 8, 16), Qt.AlignRight, self.note)
