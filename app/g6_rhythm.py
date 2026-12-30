"""The G6's rhythm and looper settings, in place of the effect library while open, as in the approved mockup. They belong to the whole
pedal, not to the patch. The G6 does not tell whether the rhythm is playing: Tocar and Parar are two buttons, and the lights show what
was asked from here. Recording and playing a
loop stay on the pedal: from here an empty looper would start recording."""
import time

from PySide6.QtCore import QPointF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QComboBox, QFrame, QGridLayout, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from . import theme
from .editor import WheelSlider
from .firmware import label, restyle
from .g6_page import g6_control
from .i18n import t
from .widgets import Toggle


class Choice(QComboBox):
    """The wheel scrolls the page unless the list was clicked first."""

    def __init__(self, name):
        super().__init__()
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(name)

    def wheelEvent(self, e):
        if self.hasFocus():
            super().wheelEvent(e)
        else:
            e.ignore()


class Beats(QWidget):
    """A light for each beat of the bar, lit in turn at the tempo while the rhythm plays."""
    STEP = 18

    def __init__(self):
        super().__init__()
        self.count, self.bpm, self.on, self.at, self.last = 4, 120, False, 0.0, 0.0        # at: beats since the start
        self.timer = QTimer(self, interval=30)
        self.timer.timeout.connect(self._tick)
        self.setFixedHeight(16)

    def sizeHint(self):
        return QSize(self.count * self.STEP, 16)

    def set_count(self, count):
        self.count = count
        self.updateGeometry()
        self.update()

    def run(self, on):
        self.on, self.at, self.last = on, 0.0, time.monotonic()
        self.timer.start() if on else self.timer.stop()
        self.update()

    def _tick(self):
        now = time.monotonic()
        self.at += (now - self.last) * self.bpm / 60
        self.last = now
        self.update()

    def lit(self):
        """The light that is on, or None."""
        return int(self.at) % self.count if self.on else None

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        for k in range(self.count):
            p.setBrush(QColor("#3a3d45"))
            c = QPointF(8 + k * self.STEP, 8)
            p.drawEllipse(c, 4, 4)
            if k == self.lit():
                colour = QColor("#ff5a4a" if k == 0 and self.count > 1 else theme.ACCENT)
                colour.setAlphaF(1 - .8 * (self.at % 1))          # it fades until the next one
                p.setBrush(colour)
                p.drawEllipse(c, 6, 6)


class RhythmPanel(QFrame):
    closed = Signal()
    play = Signal(bool)
    changed = Signal(str, int)                       # a name of g6_control.RHYTHM and its value

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(10)
        row = QHBoxLayout()
        row.addWidget(label(t("Ritmo e looper", "Rhythm and looper"), "h2"))
        row.addStretch(1)
        b = QPushButton(t("Fechar", "Close"))
        b.setToolTip(t("Volta para a biblioteca de efeitos. O ritmo continua tocando.", "Back to the effect library. The rhythm goes on playing."))
        b.clicked.connect(self.closed)
        row.addWidget(b)
        v.addLayout(row)
        row = QHBoxLayout()
        self.btn_play, self.btn_stop = QPushButton(t("▶  Tocar", "▶  Play")), QPushButton(t("■  Parar", "■  Stop"))
        self.btn_play.setObjectName("primary")
        self.btn_play.clicked.connect(lambda: self.play.emit(True))
        self.btn_stop.clicked.connect(lambda: self.play.emit(False))
        self.tempo = label("", "muted")
        self.tempo.setToolTip(t("O andamento da G6, no canto esquerdo da tela", "The G6's tempo, at the left of the screen"))
        row.addWidget(self.btn_play)
        row.addWidget(self.btn_stop)
        row.addStretch(1)
        row.addWidget(self.tempo)
        v.addLayout(row)
        row = QHBoxLayout()
        row.setSpacing(10)
        self.beats, self.status = Beats(), label("", "muted")
        row.addWidget(self.beats)
        row.addWidget(self.status)
        row.addStretch(1)
        v.addLayout(row)
        self.controls, self.numbers = {}, {}
        grid = self._grid(v)
        self._choice(grid, 0, "pattern", t("Ritmo", "Rhythm"), [" · ".join(x for x in (str(n), name, g6_control.METERS.get(n, "4/4")) if x)
                                                              for n, name in enumerate(g6_control.PATTERNS, 1)])
        self.controls["pattern"].setMaxVisibleItems(20)
        self.controls["pattern"].currentIndexChanged.connect(self._meter)
        self._volume(grid, 1, "volume", t("Volume do ritmo", "Rhythm volume"))
        count = self.controls["count"] = Toggle(t("Contagem antes de gravar o loop", "Count-in before recording a loop"))
        count.toggled.connect(lambda on: self.changed.emit("count", int(on)))
        v.addWidget(count)
        v.addWidget(label("Looper", "h3"))
        grid = self._grid(v)
        self._volume(grid, 0, "loop", t("Volume do looper", "Looper volume"))
        self._choice(grid, 1, "ending", t("Ao parar", "When stopped"),
                     [t("Na hora", "At once"), t("Toca o loop até o fim", "Plays the loop to its end"), t("Some aos poucos", "Fades out")])
        v.addWidget(label(t("Gravar e tocar o loop continua no pé, na própria G6.", "Recording and playing a loop is done on the G6 itself."), "faint", wrap=True))
        v.addStretch(1)
        self.show_playing(None)

    def show_playing(self, on):
        """What was last asked from here, once it went to the pedal. None: nothing yet, it may be playing or not."""
        self.beats.run(bool(on))
        self.btn_play.setText(t("▶  Tocando", "▶  Playing") if on else t("▶  Tocar", "▶  Play"))
        self.status.setText(t("Ritmo tocando", "Rhythm playing") if on else "" if on is None else t("Ritmo parado", "Rhythm stopped"))
        for b, main in ((self.btn_play, not on), (self.btn_stop, on)):
            restyle(b, "primary" if main else "")

    def _meter(self, k):
        self.beats.set_count({"3/4": 3, "5/4": 5, "": 1}.get(g6_control.METERS.get(k + 1), 4))        # 12/8: four beats of three

    @staticmethod
    def _grid(v):
        grid = QGridLayout()
        grid.setVerticalSpacing(10)
        grid.setHorizontalSpacing(14)
        grid.setColumnStretch(1, 1)
        grid.setColumnMinimumWidth(0, 64)
        v.addLayout(grid)
        return grid

    def _choice(self, grid, row, key, name, texts):
        box = self.controls[key] = Choice(name)
        box.addItems(texts)
        box.currentIndexChanged.connect(lambda k: self.changed.emit(key, k))
        grid.addWidget(label(name, "muted"), row, 0)
        grid.addWidget(box, row, 1, 1, 2)

    def _volume(self, grid, row, key, name):
        s, number = WheelSlider(), label("0")
        self.controls[key], self.numbers[key] = s, number
        s.setRange(0, 100)
        s.setAccessibleName(name)
        number.setMinimumWidth(26)
        number.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        def moved(value):
            number.setText(str(value))
            self.changed.emit(key, value)
        s.valueChanged.connect(moved)
        grid.addWidget(label("Volume", "muted"), row, 0)
        grid.addWidget(s, row, 1)
        grid.addWidget(number, row, 2)

    def show_state(self, state):
        """What the pedal has: shown, not sent back."""
        for key, value in state.items():
            w = self.controls[key]
            w.blockSignals(True)
            if isinstance(w, QComboBox):
                w.setCurrentIndex(value)
                if key == "pattern":
                    self._meter(value)
            elif isinstance(w, Toggle):
                if w.isChecked() != bool(value):
                    w.setChecked(bool(value))
            else:
                w.setValue(value)
                self.numbers[key].setText(str(value))
            w.blockSignals(False)

    def show_tempo(self, bpm):
        self.beats.bpm = bpm or self.beats.bpm
        self.tempo.setText("" if bpm is None else t(f"Andamento: {bpm} BPM", f"Tempo: {bpm} BPM"))
