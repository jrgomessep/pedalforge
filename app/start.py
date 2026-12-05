"""Opening screen: which pedal to program (detected on USB, or picked by hand)."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
                               QWidget)

from . import device
from .widgets import Detector, Logo

CARDS = [("g3", "Zoom G3", "G3v2 e G3X · firmware 2.10", True),
         ("g5", "Zoom G5", "firmware 1.20", True),
         (None, "Outras pedaleiras", "em breve", False)]


class StartScreen(QWidget):
    chosen = Signal(str, bool, object)          # pedal id, remember, Found or None

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.found = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(48, 40, 48, 40)
        outer.addStretch(1)

        col = QVBoxLayout()
        col.setSpacing(18)
        brand = QHBoxLayout()
        brand.addWidget(Logo(30))
        name = QLabel("PedalForge")
        name.setObjectName("brand")
        brand.addWidget(name)
        brand.addStretch(1)
        col.addLayout(brand)
        title = QLabel("Qual pedaleira vamos programar?")
        title.setObjectName("h1")
        col.addWidget(title)

        status_row = QHBoxLayout()
        self.status = QLabel("Procurando pela USB...")
        self.status.setObjectName("muted")
        status_row.addWidget(self.status)
        self.retry = QPushButton("Procurar de novo")
        self.retry.clicked.connect(self.detect)
        status_row.addWidget(self.retry)
        status_row.addStretch(1)
        col.addLayout(status_row)

        cards = QHBoxLayout()
        cards.setSpacing(16)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.cards = {}
        for pid, title_text, sub, enabled in CARDS:
            b = QPushButton()
            b.setObjectName("pedalCard")
            b.setAccessibleName(f"{title_text}, {sub}")
            inner = QVBoxLayout(b)
            inner.setContentsMargins(18, 16, 18, 16)
            inner.setSpacing(4)
            for text, name in ((title_text, "cardTitle"), (sub, "muted")):
                lab = QLabel(text)
                lab.setObjectName(name)
                lab.setAttribute(Qt.WA_TransparentForMouseEvents)
                lab.setEnabled(enabled)
                inner.addWidget(lab)
            inner.addStretch(1)
            b.setCheckable(True)
            b.setEnabled(enabled)
            b.setMinimumSize(220, 110)
            b.setCursor(Qt.PointingHandCursor)
            cards.addWidget(b)
            if pid:
                self.group.addButton(b)
                self.cards[pid] = b
                b.toggled.connect(self._update)
        cards.addStretch(1)
        col.addLayout(cards)

        self.remember = QCheckBox("Lembrar a escolha e abrir direto da próxima vez")
        self.remember.setChecked(bool(cfg.get("remember")))
        col.addWidget(self.remember)
        self.go = QPushButton("Continuar")
        self.go.setObjectName("primary")
        self.go.setMinimumWidth(180)
        self.go.clicked.connect(self._continue)
        row = QHBoxLayout()
        row.addWidget(self.go)
        row.addStretch(1)
        col.addLayout(row)
        hint = QLabel("A escolha muda o que o programa sabe da pedaleira (efeitos, firmware, gravação). "
                      "Dá para trocar depois em Configurações.")
        hint.setObjectName("faint")
        hint.setWordWrap(True)
        col.addWidget(hint)

        outer.addLayout(col)
        outer.addStretch(2)
        if cfg.get("pedal") in self.cards:
            self.cards[cfg["pedal"]].setChecked(True)
        self.detector = Detector(self)
        self.detector.finished.connect(self._detected)
        self._update()
        self.detect()

    def detect(self):
        self.status.setText("Procurando pela USB...")
        self.status.setObjectName("muted")
        self.status.style().polish(self.status)
        self.retry.setEnabled(False)
        self.detector.start()

    def _detected(self, found, msg):
        self.found = found
        self.retry.setEnabled(True)
        if found is None:
            self.status.setText(f"{msg} Escolha a pedaleira abaixo.")
            self.status.setObjectName("muted")
        elif found.pedal:
            mode = " · modo de atualização" if found.update_mode else ""
            self.status.setText(f"✓ {found.name} encontrada · versão {found.version}{mode}")
            self.status.setObjectName("ok")
            self.cards[found.pedal].setChecked(True)
        else:
            self.status.setText(f"Encontrei uma {found.name}, que o PedalForge ainda não suporta.")
            self.status.setObjectName("error")
        self.status.style().polish(self.status)

    def _update(self):
        self.go.setEnabled(self.group.checkedButton() is not None)

    def _continue(self):
        pid = next((p for p, b in self.cards.items() if b.isChecked()), None)
        if pid:
            found = self.found if self.found and self.found.pedal == pid else None
            self.chosen.emit(pid, self.remember.isChecked(), found)


def pedal_name(pid):
    return device.NAMES.get(pid, pid)
