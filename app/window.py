"""Main window: the opening screen, then the header with Patches / Firmware / Configurações."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from . import settings
from .editor import EditorPage
from .firmware import FirmwarePage
from .live import Live
from .start import StartScreen, pedal_name
from .widgets import Detector, Logo

PAGES = ["Patches", "Firmware", "Configurações"]


def label(text, name=None, wrap=False):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def restyle(w, name):
    w.setObjectName(name)
    w.style().unpolish(w)
    w.style().polish(w)


class Placeholder(QWidget):
    def __init__(self, title, text):
        super().__init__()
        self.setObjectName("page")
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 24, 28, 24)
        v.addWidget(label(title, "h1"))
        v.addWidget(label(text, "muted", wrap=True))
        v.addStretch(1)


class SettingsPage(QWidget):
    """Configurações (first part: pedal and connection; the rest of the mockup comes later)."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 24, 28, 24)
        v.setSpacing(16)
        v.addWidget(label("Configurações", "h1"))

        card = QFrame()
        card.setObjectName("card")
        c = QVBoxLayout(card)
        c.setContentsMargins(20, 18, 20, 18)
        c.setSpacing(12)
        c.addWidget(label("Pedaleira e conexão", "h2"))
        row = QHBoxLayout()
        self.pedal = label("", "h2")
        row.addWidget(self.pedal)
        swap = QPushButton("Trocar de pedaleira")
        swap.clicked.connect(win.show_start)
        row.addWidget(swap)
        row.addStretch(1)
        c.addLayout(row)
        self.remember = QCheckBox("Lembrar a escolha e abrir direto no editor")
        self.remember.toggled.connect(self._remember)
        c.addWidget(self.remember)
        test_row = QHBoxLayout()
        self.test_btn = QPushButton("Testar conexão")
        self.test_btn.clicked.connect(self._test)
        test_row.addWidget(self.test_btn)
        self.test_result = label("", "muted")
        test_row.addWidget(self.test_result)
        test_row.addStretch(1)
        c.addLayout(test_row)
        v.addWidget(card)
        v.addWidget(label("Gravação do firmware, Edit&Share, editor, IRs e geral entram nas próximas etapas.",
                          "faint"))
        v.addStretch(1)
        self.detector = Detector(self)
        self.detector.finished.connect(self._tested)

    def refresh(self):
        self.pedal.setText(pedal_name(self.win.cfg["pedal"]))
        self.remember.blockSignals(True)
        self.remember.setChecked(bool(self.win.cfg["remember"]))
        self.remember.blockSignals(False)

    def _remember(self, on):
        self.win.cfg["remember"] = on
        settings.save(self.win.cfg)

    def _test(self):
        self.test_btn.setEnabled(False)
        self.test_result.setText("Perguntando à pedaleira...")
        restyle(self.test_result, "muted")
        live = self.win.live
        if live.thread is not None and live.thread.is_alive():     # the editor holds the port: ask it instead
            self._tested(live.found, "" if live.found else "O editor está conectando; tente de novo em instantes.")
            return
        self.detector.start()

    def _tested(self, found, msg):
        self.test_btn.setEnabled(True)
        self.win.set_found(found)
        if found is None:
            self.test_result.setText(msg)
            restyle(self.test_result, "error")
        elif found.pedal != self.win.cfg["pedal"]:
            self.test_result.setText(f"Respondeu {found.name}, mas a escolhida é a {pedal_name(self.win.cfg['pedal'])}.")
            restyle(self.test_result, "error")
        else:
            mode = " · modo de atualização" if found.update_mode else ""
            self.test_result.setText(f"Respondeu: {found.name} · versão {found.version}{mode}")
            restyle(self.test_result, "ok")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = settings.load()
        self.found = None
        self.live = Live(self)
        self.setWindowTitle("PedalForge")
        self.resize(1280, 820)
        self.root = QStackedWidget()
        self.setCentralWidget(self.root)

        self.start = StartScreen(self.cfg)
        self.start.chosen.connect(self._chosen)
        self.root.addWidget(self.start)

        main = QWidget()
        mv = QVBoxLayout(main)
        mv.setContentsMargins(0, 0, 0, 0)
        mv.setSpacing(0)
        mv.addWidget(self._header())
        self.pages = QStackedWidget()
        self.settings_page = SettingsPage(self)
        self.editor_page = EditorPage(self)
        self.pages.addWidget(self.editor_page)
        self.firmware_page = FirmwarePage(self)
        self.pages.addWidget(self.firmware_page)
        self.pages.addWidget(self.settings_page)
        mv.addWidget(self.pages, 1)
        self.root.addWidget(main)

        if self.cfg.get("remember") and self.cfg.get("pedal"):
            self._enter()
        else:
            self.root.setCurrentWidget(self.start)
            self.start.detect()

    def _header(self):
        h = QWidget()
        h.setObjectName("header")
        row = QHBoxLayout(h)
        row.setContentsMargins(20, 10, 20, 10)
        row.setSpacing(18)
        row.addWidget(Logo())
        row.addWidget(label("PedalForge", "brand"))
        self.nav = QButtonGroup(self)
        nav_row = QHBoxLayout()
        nav_row.setSpacing(4)
        for i, name in enumerate(PAGES):
            b = QPushButton(name)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self.nav.addButton(b, i)
            nav_row.addWidget(b)
        self.nav.idClicked.connect(self._go)
        row.addLayout(nav_row)
        row.addStretch(1)
        self.pill = label("", "pillOff")
        row.addWidget(self.pill)
        return h

    def _go(self, i):
        self.pages.setCurrentIndex(i)
        self.nav.button(i).setChecked(True)
        if i == 1:
            self.firmware_page.refresh()
        if i == 2:
            self.settings_page.refresh()

    def _chosen(self, pid, remember, found):
        self.cfg.update(pedal=pid, remember=remember)
        settings.save(self.cfg)
        self.set_found(found)
        self._enter()

    def _enter(self):
        self.root.setCurrentIndex(1)
        self._go(0)
        self.set_found(self.found)
        self.editor_page.connect_pedal()       # editor mode on; the pill shows what answered

    def show_start(self):
        if self.firmware_page.flashing:
            QMessageBox.warning(self, "PedalForge", "Espere a gravação na pedaleira terminar.")
            return
        self.live.disconnect()
        self.root.setCurrentWidget(self.start)
        self.start.detect()

    def set_busy(self, busy):
        """While writing the firmware the other pages and the pedal choice are locked."""
        for i in (0, 2):
            self.nav.button(i).setEnabled(not busy)

    def closeEvent(self, e):
        if self.firmware_page.flashing:
            QMessageBox.warning(self, "PedalForge", "Espere a gravação na pedaleira terminar. Fechar agora deixa a "
                                "pedaleira no modo de atualização.")
            e.ignore()
            return
        if self.firmware_page.dirty and self.firmware_page.project.irs and QMessageBox.question(
                self, "PedalForge", "O banco de IRs tem alterações que não foram salvas nem gravadas. Sair mesmo "
                "assim?") != QMessageBox.Yes:
            e.ignore()
            return
        self.live.disconnect()
        e.accept()

    def set_found(self, found):
        self.found = found
        pid = self.cfg.get("pedal")
        if found and found.pedal == pid:
            mode = " · modo de atualização" if found.update_mode else ""
            self.pill.setText(f"●  {found.name} · versão {found.version}{mode} · USB MIDI")
            restyle(self.pill, "pill")
        else:
            self.pill.setText(f"○  {pedal_name(pid)} · desconectada")
            restyle(self.pill, "pillOff")
        self.setWindowTitle(f"PedalForge - {pedal_name(pid)}" if pid else "PedalForge")
