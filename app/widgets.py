"""Small shared pieces: background detection, the PedalForge logo and a toggle switch."""
import threading

from PySide6.QtCore import QObject, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from . import device, theme
from .i18n import t


class Detector(QObject):
    """Runs device.identify() off the window thread; finished(Found or None, message)."""
    finished = Signal(object, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.busy = False

    def start(self):
        if self.busy:
            return
        self.busy = True

        def run():
            try:
                found, msg = device.identify(), ""
            except device.NotFound as e:
                found, msg = None, str(e)
            except Exception as e:                                  # noqa: BLE001 (shown to the user)
                found, msg = None, t(f"Erro ao falar com a USB: {e}", f"Error talking to USB: {e}")
            self.busy = False
            self.finished.emit(found, msg)
        threading.Thread(target=run, daemon=True).start()


class Task(QObject):
    """Runs fn() in a thread; done(result) or failed(exception) arrive on the window thread.
    Keep a reference to the Task until it finishes."""
    done = Signal(object)
    failed = Signal(object)
    message = Signal(str)                      # for fn's log callbacks: task.message.emit(text)
    progress = Signal(int, int)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn

    def start(self):
        def run():
            try:
                r = self.fn()
            except BaseException as e:                                # noqa: BLE001 (shown to the user)
                self.failed.emit(e)
            else:
                self.done.emit(r)
        threading.Thread(target=run, daemon=True).start()
        return self


class Logo(QWidget):
    """The pedal outline with the waveform, as in the mockup."""

    def __init__(self, size=26, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.width() / 26, self.height() / 26)
        amber = QColor(theme.ACCENT)
        p.setPen(QPen(amber, 2))
        p.drawRoundedRect(QRectF(3, 2, 20, 22), 4, 4)
        p.setPen(Qt.NoPen)
        p.setBrush(amber)
        p.drawEllipse(QPointF(13, 17), 3, 3)
        path = QPainterPath(QPointF(7, 8))
        for x, y in ((10, 8), (11.5, 5.5), (14, 11), (15.5, 8), (19, 8)):
            path.lineTo(x, y)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(amber, 1.6))
        p.drawPath(path)


class Toggle(QAbstractButton):
    """On/off switch with its text on the right (checkable: setChecked, toggled)."""
    TW, TH = 34, 18

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self.setText(text)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self._pos = 0.0
        self._anim = QVariantAnimation(self, duration=120)
        self._anim.valueChanged.connect(self._moved)
        self.toggled.connect(self._slide)

    def _moved(self, v):
        self._pos = float(v)
        self.update()

    def _slide(self, on):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def setChecked(self, on):
        super().setChecked(on)
        self._anim.stop()
        self._pos = 1.0 if on else 0.0
        self.update()

    def sizeHint(self):
        fm = self.fontMetrics()
        return QSize(self.TW + 10 + fm.horizontalAdvance(self.text()), max(self.TH, fm.height()) + 4)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        y = (self.height() - self.TH) / 2
        track = QRectF(0.5, y + 0.5, self.TW - 1, self.TH - 1)
        off, on = QColor(theme.PANEL2), QColor(theme.ACCENT)
        t = self._pos
        mix = QColor(int(off.red() + (on.red() - off.red()) * t), int(off.green() + (on.green() - off.green()) * t),
                     int(off.blue() + (on.blue() - off.blue()) * t))
        if not self.isEnabled():
            mix.setAlpha(110)
        p.setPen(QPen(QColor(theme.ACCENT if t > 0.5 else "#5b5f6a"), 1))
        p.setBrush(mix)
        p.drawRoundedRect(track, self.TH / 2, self.TH / 2)
        d = self.TH - 6
        x = 3 + (self.TW - 6 - d) * t
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.BG) if t > 0.5 else QColor(theme.TEXT2))
        p.drawEllipse(QRectF(x, y + 3, d, d))
        p.setPen(QColor(theme.TEXT if self.isEnabled() else theme.TEXT3))
        p.drawText(QRectF(self.TW + 10, 0, self.width() - self.TW - 10, self.height()),
                   Qt.AlignVCenter | Qt.AlignLeft, self.text())
