"""Small shared pieces: background detection and the PedalForge logo."""
import threading

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from . import device, theme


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
                found, msg = None, f"Erro ao falar com a USB: {e}"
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
