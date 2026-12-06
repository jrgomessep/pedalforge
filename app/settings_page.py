"""Configurações, as in the mockup: pedal and connection, firmware writing, Edit&Share, patch
editor, IRs and general. Everything is saved at once in app.json (settings.py)."""
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from PySide6 import __version__ as PYSIDE_VERSION
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFrame,
                               QHBoxLayout, QLabel, QMessageBox, QPushButton, QRadioButton, QScrollArea, QVBoxLayout,
                               QWidget)

from . import i18n
from . import device, effects, settings  # noqa: F401  (device puts loader/ on sys.path)
from .start import pedal_name
from .widgets import Detector, Task

import core                                                   # noqa: E402
import make_cabir_zrc as es                                   # noqa: E402  (on sys.path through core)
import updates                                                # noqa: E402
import zoom_usb                                               # noqa: E402
from version import VERSION                                   # noqa: E402

SECTIONS = [("conexao", "Pedaleira e conexão"), ("gravacao", "Gravação do firmware"), ("editshare", "Edit&Share"),
            ("editor", "Editor de patches"), ("irs", "IRs"), ("geral", "Geral"), ("dados", "Dados locais")]
AUTO_PORT = "Detectar sozinho (ZOOM)"
# Dados locais: (key, title, note, checked by default). Backups and settings start unchecked.
LOCAL_DATA = [
    ("cab_fits", "Cache dos ajustes de IR no lugar de um CAB",
     "Deixa a troca de CAB instantânea para IRs já usados. Se apagar, o próximo uso de cada IR leva uns segundos.", True),
    ("patch_names", "Nomes dos patches lembrados", "A lista de patches mostra os nomes de novo depois de ler a pedaleira.", True),
    ("logs", "Registros das gravações", "Usados no diagnóstico.", True),
    ("editshare", "Arquivos de trabalho do Edit&Share",
     "O que já está instalado no Edit&Share não muda e ainda pode ser removido.", True),
    ("backups", "Backups de patches (.syx)", "Os .syx da pasta de backups (Editor de patches, acima). Não dá para desfazer.", False),
    ("settings", "Configurações",
     "Pedaleira, porta MIDI, caminhos do updater e das pastas, preferências (também as do Loader antigo).", False),
]
LOCAL_DIRS = {"cab_fits": "cab_fits", "logs": "logs", "editshare": "editshare", "backups": "backups"}


def human_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}".replace(".", ",")
        n /= 1024


def label(text="", name=None, wrap=False):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def restyle(w, name):
    w.setObjectName(name)
    w.style().unpolish(w)
    w.style().polish(w)


def apply(cfg):
    """Settings that other modules read as module values (called at start and on each change)."""
    effects.DSP_LIMIT = float(cfg["dsp_limit"])
    effects.DSP_WARN = float(cfg["dsp_warn"])
    effects.DSP_BAD = float(cfg["dsp_bad"])
    from .editor import WheelSlider
    WheelSlider.invert = bool(cfg["wheel_invert"])


class SettingsPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.cfg = win.cfg
        self.setObjectName("page")
        self.filling = False
        self.tasks = []
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(230)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(14, 20, 14, 20)
        sv.setSpacing(4)
        sv.addWidget(label("CONFIGURAÇÕES", "sideTitle"))
        self.nav = QButtonGroup(self)
        for i, (_, title) in enumerate(SECTIONS):
            b = QPushButton(title.replace("&", "&&"))
            b.setObjectName("sideItem")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self.nav.addButton(b, i)
            sv.addWidget(b)
        self.nav.idClicked.connect(self._jump)
        sv.addStretch(1)
        row.addWidget(side)

        self.scroll = QScrollArea()
        self.scroll.setObjectName("pageScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        body.setObjectName("page")
        outer = QHBoxLayout(body)
        outer.setContentsMargins(28, 24, 28, 40)
        col = QVBoxLayout()
        col.setSpacing(18)
        col.addWidget(label("Configurações", "h1"))
        col.addWidget(label("O que se ajusta uma vez. Tudo é salvo na hora, neste computador.", "muted"))
        self.cards = [self._connection(), self._flashing(), self._editshare(), self._editor(), self._irs(),
                      self._general(), self._local_data()]
        for c in self.cards:
            col.addWidget(c)
        col.addStretch(1)
        wrap = QWidget()
        wrap.setLayout(col)
        wrap.setMaximumWidth(880)
        outer.addWidget(wrap, 1)
        outer.addStretch(0)
        self.scroll.setWidget(body)
        self.scroll.verticalScrollBar().valueChanged.connect(self._scrolled)
        row.addWidget(self.scroll, 1)
        self.nav.button(0).setChecked(True)

        self.detector = Detector(self)
        self.detector.finished.connect(self._tested)

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _card(title, text=None):
        f = QFrame()
        f.setObjectName("card")
        v = QVBoxLayout(f)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(12)
        v.addWidget(label(title, "h2"))
        if text:
            v.addWidget(label(text, "muted", wrap=True))
        return f, v

    def _check(self, text, key, then=None):
        c = QCheckBox(text)
        c.toggled.connect(lambda on: self._set(key, on, then))
        c.key = key
        self.checks = getattr(self, "checks", []) + [c]
        return c

    def _set(self, key, value, then=None):
        if self.filling:
            return
        self.cfg[key] = value
        settings.save(self.cfg)
        apply(self.cfg)
        if then:
            then()

    def _top(self, card):
        return card.mapTo(self.scroll.widget(), QPoint(0, 0)).y()

    def _jump(self, i):
        self.jumping = True
        self.scroll.verticalScrollBar().setValue(self._top(self.cards[i]) - 16)
        self.jumping = False
        self.nav.button(i).setChecked(True)

    def _scrolled(self, y):
        if getattr(self, "jumping", False):
            return
        i = max((k for k, c in enumerate(self.cards) if self._top(c) - 40 <= y), default=0)
        if self.scroll.verticalScrollBar().value() >= self.scroll.verticalScrollBar().maximum() - 4:
            i = len(self.cards) - 1
        self.nav.button(i).setChecked(True)

    # ------------------------------------------------------------ sections
    def _connection(self):
        f, v = self._card("Pedaleira e conexão")
        row = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(label("Pedaleira escolhida", "faint"))
        self.pedal = label("", "h2")
        col.addWidget(self.pedal)
        row.addLayout(col)
        row.addSpacing(16)
        swap = QPushButton("Trocar de pedaleira")
        swap.clicked.connect(self.win.show_start)
        row.addWidget(swap, 0, Qt.AlignBottom)
        row.addStretch(1)
        v.addLayout(row)
        v.addWidget(self._check("Lembrar a escolha e abrir direto no editor", "remember"))
        row = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(4)
        col.addWidget(label("Porta MIDI", "faint"))
        self.port = QComboBox()
        self.port.setMinimumWidth(280)
        self.port.activated.connect(self._port_chosen)
        col.addWidget(self.port)
        row.addLayout(col)
        row.addSpacing(12)
        self.test_btn = QPushButton("Testar conexão")
        self.test_btn.clicked.connect(self._test)
        row.addWidget(self.test_btn, 0, Qt.AlignBottom)
        self.test_result = label("", "muted")
        row.addWidget(self.test_result, 1, Qt.AlignBottom)
        v.addLayout(row)
        return f

    def _flashing(self):
        f, v = self._card("Gravação do firmware")
        self.method = QButtonGroup(self)
        for key, title, sub in (
                ("usb", "Gravar pela USB (recomendado)",
                 "O PedalForge grava direto na pedaleira e mostra o progresso. Não abre nenhum programa da Zoom."),
                ("official", "Usar o updater da Zoom",
                 "Alternativa: abre o programa oficial com a sua imagem, e você clica em Execute.")):
            b = QRadioButton(f"{title}\n{sub}")
            b.setObjectName("option")
            b.key = key
            self.method.addButton(b)
            v.addWidget(b)
        self.method.buttonToggled.connect(lambda b, on: on and self._set("flash_method", b.key, self._updater_note))

        box = QFrame()
        box.setObjectName("subcard")
        bv = QVBoxLayout(box)
        bv.setContentsMargins(14, 12, 14, 12)
        bv.setSpacing(6)
        bv.addWidget(label("Updater original da Zoom (base do firmware e reconhecimento da pedaleira)", "faint"))
        r = QHBoxLayout()
        self.updater_state = label("", "muted")
        r.addWidget(self.updater_state)
        self.updater_file = label("", "faint")
        self.updater_file.setTextInteractionFlags(Qt.TextSelectableByMouse)
        r.addWidget(self.updater_file, 1)
        b = QPushButton("Trocar arquivo...")
        b.clicked.connect(self._pick_updater)
        r.addWidget(b)
        bv.addLayout(r)
        self.updater_note = label("", "faint", wrap=True)
        bv.addWidget(self.updater_note)
        v.addWidget(box)

        v.addWidget(self._check("Guardar cada imagem gravada", "keep_images"))
        r = QHBoxLayout()
        r.setContentsMargins(28, 0, 0, 0)
        self.output = label("", "path")
        r.addWidget(self.output)
        b = QPushButton("Escolher pasta...")
        b.clicked.connect(self._pick_output)
        r.addWidget(b)
        r.addStretch(1)
        v.addLayout(r)
        note = QFrame()
        note.setObjectName("okBox")
        nv = QVBoxLayout(note)
        nv.setContentsMargins(14, 12, 14, 12)
        nv.addWidget(label("Firmware original guardado", "h3"))
        self.original_note = label("", "okText", wrap=True)
        nv.addWidget(self.original_note)
        nv.addWidget(label("O carregador da pedaleira nunca é regravado: se uma gravação falhar, é só entrar no modo "
                           "de atualização e gravar outra vez.", "okText", wrap=True))
        v.addWidget(note)
        return f

    def _editshare(self):
        f, v = self._card("Edit&Share", "Faz o Zoom Edit&Share mostrar o CabIR e os nomes dos seus IRs. O Windows pede "
                          "permissão de administrador para instalar ou remover.")
        r = QHBoxLayout()
        self.es_state = label("", "muted")
        self.es_state.setWordWrap(True)
        r.addWidget(self.es_state, 1)
        self.es_install = QPushButton("Instalar")
        self.es_install.clicked.connect(self._es_install)
        r.addWidget(self.es_install)
        self.es_remove = QPushButton("Remover")
        self.es_remove.setObjectName("danger")
        self.es_remove.clicked.connect(self._es_remove)
        r.addWidget(self.es_remove)
        self.es_locate = QPushButton("Localizar...")
        self.es_locate.clicked.connect(self._es_locate)
        r.addWidget(self.es_locate)
        v.addLayout(r)
        self.es_names = label("", "faint", wrap=True)
        v.addWidget(self.es_names)
        return f

    def _editor(self):
        f, v = self._card("Editor de patches")
        v.addWidget(label("Efeito no lugar do Bomber (ID 9)", "h3"))
        self.slot9 = QComboBox()
        for code, text in (("cabir", "CabIR"), ("nam_full", "NAM + IR · Completa (custo 182)"),
                           ("nam_eco", "NAM + IR · Econômica (custo 148)"), ("bomber", "Bomber (firmware original)")):
            self.slot9.addItem(text, code)
        self.slot9.setFixedWidth(320)
        self.slot9.currentIndexChanged.connect(
            lambda i: self._set("slot9", self.slot9.itemData(i), then=self._slot9_changed))
        v.addWidget(self.slot9)
        v.addWidget(label("O que está gravado na pedaleira. O NAM ocupa quase todo o DSP: com ele, o medidor mostra "
                          "quanto sobra para os outros efeitos. Patch mandado pelo app não passa pela conferência da "
                          "pedaleira, então é o medidor que avisa quando passa.", "faint", wrap=True))
        v.addWidget(label("Medidor de DSP", "h3"))
        r = QHBoxLayout()
        self.spins = {}
        for key, text in (("dsp_limit", "Limite"), ("dsp_warn", "Âmbar a partir de"),
                          ("dsp_bad", "Vermelho a partir de")):
            col = QVBoxLayout()
            col.setSpacing(4)
            col.addWidget(label(text, "faint"))
            s = QDoubleSpinBox()
            s.setRange(100, 222)
            s.setDecimals(0)
            s.setFixedWidth(100)
            s.setButtonSymbols(QDoubleSpinBox.NoButtons)
            s.valueChanged.connect(lambda val, key=key: self._set(key, val))
            col.addWidget(s)
            self.spins[key] = s
            r.addLayout(col)
        r.addStretch(1)
        v.addLayout(r)
        v.addWidget(label("Na G3 o pedal aceita efeitos até a soma 210 (medido: 209,97 aceito, 210,23 recusado).", "faint"))
        v.addWidget(label("Roda do mouse nos knobs", "h3"))
        r = QHBoxLayout()
        self.step = QButtonGroup(self)
        for key, title, sub in (("normal", "Normal", "passo 1, ou 1% da faixa nos tempos"),
                                ("fine", "Fino", "sempre de 1 em 1")):
            b = QRadioButton(f"{title}\n{sub}")
            b.setObjectName("option")
            b.key = key
            self.step.addButton(b)
            r.addWidget(b)
        r.addStretch(1)
        self.step.buttonToggled.connect(lambda b, on: on and self._set("wheel_step", b.key))
        v.addLayout(r)
        v.addWidget(self._check("Inverter a direção (rolar para baixo aumenta)", "wheel_invert"))
        v.addWidget(self._check("Mudanças tocam na hora na pedaleira (modo editor)", "live_edit"))
        v.addWidget(label("Desligado, o que você muda fica só na tela até \"Salvar no pedal\".", "faint"))
        v.addWidget(self._check("Pedir confirmação antes de \"Salvar no pedal\"", "confirm_store"))
        v.addWidget(label("Pasta dos backups de patches", "h3"))
        r = QHBoxLayout()
        self.backup_dir = label("", "path")
        self.backup_dir.setTextInteractionFlags(Qt.TextSelectableByMouse)
        r.addWidget(self.backup_dir)
        b = QPushButton("Escolher pasta...")
        b.clicked.connect(self._pick_backups)
        r.addWidget(b)
        b = QPushButton("Abrir a pasta")
        b.clicked.connect(lambda: self._open_folder(settings.backups(self.cfg)))
        r.addWidget(b)
        r.addStretch(1)
        v.addLayout(r)
        v.addWidget(label("O backup manual pergunta onde salvar, começando por aqui. Os automáticos (antes de importar, "
                          "restaurar ou trocar patches) vão direto para esta pasta. Para voltar a um backup: "
                          "Patches → \"Restaurar backup...\".", "faint", wrap=True))
        return f

    def _pick_backups(self):
        old = settings.backups(self.cfg)
        folder = QFileDialog.getExistingDirectory(self, "Pasta dos backups de patches", str(old))
        if not folder or Path(folder).resolve() == old.resolve():
            return
        n = len(list(old.glob("*.syx"))) if old.is_dir() else 0
        if n and QMessageBox.question(self, "PedalForge", f"Mover os {n} backup(s) que já existem para a pasta nova?"
                                      ) == QMessageBox.Yes:
            try:
                settings.move_backups(old, folder)
            except OSError as e:
                QMessageBox.warning(self, "PedalForge", f"Nem todos os backups foram movidos:\n\n{e}")
        self._set("backup_dir", folder)
        self.backup_dir.setText(folder)
        self._refresh_local_data()

    def _irs(self):
        f, v = self._card("IRs", "Como cada IR novo entra no CabIR. Dá para mudar depois, IR por IR.")
        v.addWidget(label("Resolução inicial", "faint"))
        r = QHBoxLayout()
        r.setSpacing(0)
        self.taps = QButtonGroup(self)
        for i, n in enumerate(core.TAPS[::-1]):
            b = QPushButton(str(n))
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setProperty("pos", "first" if i == 0 else "last" if i == len(core.TAPS) - 1 else "mid")
            self.taps.addButton(b, n)
            r.addWidget(b)
        r.addStretch(1)
        self.taps.idClicked.connect(lambda n: self._set("ir_taps", n))
        v.addLayout(r)
        v.addWidget(self._check("Igualar volume", "ir_normalize"))
        v.addWidget(self._check("Cortar silêncio inicial", "ir_trim"))
        return f

    def _general(self):
        f, v = self._card("Geral")
        col = QVBoxLayout()
        col.setSpacing(4)
        col.addWidget(label("Idioma", "faint"))
        lr = QHBoxLayout()
        lr.setSpacing(10)
        self.lang = QComboBox()
        for code, text in (("", "Automático (idioma do Windows)"), ("pt", "Português (Brasil)"), ("en", "English")):
            self.lang.addItem(text, code)
        self.lang.setFixedWidth(240)
        self.lang.setToolTip("Por enquanto só o tutorial muda de idioma; o resto do app ganha o inglês aos poucos.")
        self.lang.currentIndexChanged.connect(
            lambda i: self._set("language", self.lang.itemData(i), then=lambda: i18n.set_lang(self.cfg["language"])))
        lr.addWidget(self.lang)
        self.t_tour = QPushButton("Ver o tutorial")
        self.t_tour.setToolTip("Mostra de novo o tour pelas partes do app")
        self.t_tour.clicked.connect(lambda: self.win.show_tour())
        lr.addWidget(self.t_tour)
        lr.addStretch(1)
        col.addLayout(lr)
        v.addLayout(col)
        r = QHBoxLayout()
        r.addWidget(self._check("Procurar atualizações ao abrir", "check_updates"))
        self.update_state = label(f"PedalForge {VERSION}", "muted")
        r.addWidget(self.update_state)
        self.update_info = None
        self.btn_update = QPushButton("Atualizar")
        self.btn_update.setObjectName("primary")
        self.btn_update.clicked.connect(self._update)
        self.btn_update.hide()
        r.addWidget(self.btn_update)
        b = QPushButton("Procurar agora")
        b.clicked.connect(self.check_updates)
        r.addWidget(b)
        r.addStretch(1)
        v.addLayout(r)
        v.addWidget(label("Diagnóstico", "h3"))
        v.addWidget(label("Se uma gravação ou a conexão der problema, mande o diagnóstico junto com a dúvida. Ele traz "
                          "versões, porta MIDI e o registro da última gravação; não traz seus patches nem arquivos.",
                          "muted", wrap=True))
        r = QHBoxLayout()
        self.copy_btn = QPushButton("Copiar diagnóstico")
        self.copy_btn.clicked.connect(self._copy_diagnostics)
        r.addWidget(self.copy_btn)
        b = QPushButton("Abrir pasta de registros")
        b.clicked.connect(self._open_logs)
        r.addWidget(b)
        r.addStretch(1)
        v.addLayout(r)
        return f

    def _local_data(self):
        f, v = self._card("Dados locais", "O que o PedalForge guarda neste computador, em %APPDATA%\\pedalforge (os "
                          "backups de patches ficam na pasta escolhida em Editor de patches). Imagens geradas, projetos "
                          "e IRs nas suas pastas nunca são apagados por aqui.")
        self.data_checks = {}
        for key, title, note, on in LOCAL_DATA:
            box = QVBoxLayout()
            box.setSpacing(1)
            c = QCheckBox(title.replace("&", "&&"))
            c.setChecked(on)
            c.toggled.connect(self._data_selection)
            box.addWidget(c)
            n = label(note, "warnText" if key in ("backups", "settings") else "faint", wrap=True)
            n.setContentsMargins(26, 0, 0, 0)
            box.addWidget(n)
            v.addLayout(box)
            self.data_checks[key] = c
        r = QHBoxLayout()
        self.clear_btn = QPushButton("Limpar selecionados...")
        self.clear_btn.setObjectName("danger")
        self.clear_btn.clicked.connect(self._clear_data)
        r.addWidget(self.clear_btn)
        b = QPushButton("Abrir a pasta")
        b.clicked.connect(lambda: self._open_folder(settings.DIR))
        r.addWidget(b)
        self.data_total = label("", "muted")
        r.addWidget(self.data_total)
        r.addStretch(1)
        v.addLayout(r)
        return f

    def _data_dir(self, key):
        return settings.backups(self.cfg) if key == "backups" else settings.DIR / LOCAL_DIRS[key]

    def _data_size(self, key):
        """Bytes the item takes now (the patch names and settings are counted as their share of app.json)."""
        if key == "patch_names":
            return len(json.dumps(self.cfg.get("patch_names", {}), ensure_ascii=False).encode())
        if key == "settings":
            return sum(p.stat().st_size for p in (settings.FILE, settings.DIR / "loader.json") if p.exists())
        folder = self._data_dir(key)
        files = folder.glob("*.syx") if key == "backups" else folder.rglob("*")
        return sum(p.stat().st_size for p in files if p.is_file()) if folder.exists() else 0

    def _refresh_local_data(self):
        for key, title, _note, _on in LOCAL_DATA:
            self.data_checks[key].setText(f"{title} · {human_size(self._data_size(key))}".replace("&", "&&"))
        self._data_selection()

    def _data_selection(self, *_):
        keys = [k for k, c in self.data_checks.items() if c.isChecked()]
        self.clear_btn.setEnabled(bool(keys))
        self.data_total.setText(f"{human_size(sum(self._data_size(k) for k in keys))} selecionados" if keys else "")

    def _clear_data(self):
        keys = [k for k, c in self.data_checks.items() if c.isChecked()]
        if not keys:
            return
        if self.win.firmware_page.flashing:
            QMessageBox.warning(self, "PedalForge", "Espere a gravação na pedaleira terminar.")
            return
        titles = {k: t for k, t, _n, _o in LOCAL_DATA}
        text = "Apagar do computador:\n\n" + "\n".join(f"•  {titles[k]}" for k in keys)
        if "backups" in keys:
            text += "\n\nOs backups de patches não podem ser recuperados depois."
        if "settings" in keys:
            text += "\n\nAs configurações voltam ao padrão e o PedalForge volta à tela de escolher a pedaleira."
        box = QMessageBox(QMessageBox.Warning, "PedalForge", text, QMessageBox.Cancel, self)
        go = box.addButton("Apagar", QMessageBox.DestructiveRole)
        box.setDefaultButton(QMessageBox.Cancel)
        box.exec()
        if box.clickedButton() is not go:
            return
        freed = sum(self._data_size(k) for k in keys)
        errors = []
        for k in keys:
            try:
                if k in LOCAL_DIRS:
                    if k == "backups":                       # the user's folder: only the .syx files
                        for f in self._data_dir(k).glob("*.syx"):
                            f.unlink()
                    else:
                        shutil.rmtree(self._data_dir(k))
                elif k == "patch_names":
                    self.cfg["patch_names"] = {}
            except FileNotFoundError:
                pass
            except OSError as e:
                errors.append(f"{titles[k]}: {e}")
        if "cab_fits" in keys:
            self.win.firmware_page.fits.clear()
        if "settings" in keys:
            (settings.DIR / "loader.json").unlink(missing_ok=True)
            settings.FILE.unlink(missing_ok=True)
            self.cfg.clear()
            self.cfg.update(settings.load())             # no app.json/loader.json left: the defaults
        settings.save(self.cfg)
        apply(self.cfg)
        if "patch_names" in keys or "settings" in keys:
            self.win.editor_page._fill_patches()
        self._refresh_local_data()
        if errors:
            QMessageBox.warning(self, "PedalForge", "Algumas coisas não puderam ser apagadas (arquivo aberto em outro "
                                "programa?):\n\n" + "\n".join(errors))
        else:
            QMessageBox.information(self, "PedalForge", f"Pronto: {human_size(freed)} liberados.")
        if "settings" in keys:
            self.win.show_start()
        else:
            self.refresh()

    def _open_folder(self, folder):
        folder.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(folder)                            # noqa: S606
        else:
            subprocess.Popen(["xdg-open", str(folder)])

    # ------------------------------------------------------------ refresh
    def _slot9_changed(self):
        self.cfg["slot9_irs"] = None                  # chosen by hand: the flashed IRs' names are not known
        settings.save(self.cfg)
        ed = self.win.editor_page
        if ed.patch is not None:
            ed._refresh_all()

    def refresh(self):
        self.filling = True
        c = self.cfg
        self.slot9.setCurrentIndex(max(0, self.slot9.findData(c["slot9"])))
        self.pedal.setText(pedal_name(c["pedal"]))
        self.lang.setCurrentIndex(max(0, self.lang.findData(c["language"])))
        for ch in self.checks:
            ch.setChecked(bool(c[ch.key]))
        self._fill_ports()
        for b in self.method.buttons():
            b.setChecked(b.key == c["flash_method"])
        for b in self.step.buttons():
            b.setChecked(b.key == c["wheel_step"])
        for key, s in self.spins.items():
            s.setValue(float(c[key]))
        b = self.taps.button(int(c["ir_taps"]))
        if b:
            b.setChecked(True)
        self.output.setText(c["output"] or "escolhida na primeira vez que gerar")
        self.backup_dir.setText(str(settings.backups(c)))
        self.filling = False
        self._updater_note()
        self._refresh_updater()
        self._refresh_editshare()
        self._refresh_local_data()

    def _fill_ports(self):
        self.port.clear()
        self.port.addItem(AUTO_PORT, "")
        try:
            ins, outs = zoom_usb.ports()
        except Exception:                                    # noqa: BLE001
            ins, outs = [], []
        for name in sorted(set(ins) & set(outs)):
            self.port.addItem(name, name)
        cur = self.cfg["midi_port"]
        if cur and self.port.findData(cur) < 0:
            self.port.addItem(f"{cur} (não encontrada)", cur)
        self.port.setCurrentIndex(max(0, self.port.findData(cur)))

    def _port_chosen(self, _i):
        self._set("midi_port", self.port.currentData() or "")
        self.win.live.port_name = self.cfg["midi_port"] or "ZOOM"

    def _updater_note(self):
        usb = self.cfg["flash_method"] == "usb"
        self.updater_note.setText("Só é lido, nunca aberto: a imagem original e a identificação vêm dele." if usb else
                                  "O PedalForge monta uma cópia dele com a sua imagem e abre essa cópia.")

    def _refresh_updater(self):
        fwp = self.win.firmware_page
        p = fwp.pedal
        path = self.cfg.get("updater", {}).get(p.id, "")
        self.updater_file.setText(Path(path).name if path else "")
        self.updater_file.setToolTip(path)
        if fwp.fw is None and path and not fwp.fw_task:
            fwp._load_updater(path)
            if fwp.fw_task:
                fwp.fw_task.done.connect(lambda _: self._refresh_updater())
                fwp.fw_task.failed.connect(lambda _: self._refresh_updater())
        if fwp.fw is not None:
            self.updater_state.setText(f"● {p.name} {p.firmware} reconhecido")
            restyle(self.updater_state, "ok")
        elif path:
            self.updater_state.setText("lendo..." if fwp.fw_task else "✗ não reconhecido")
            restyle(self.updater_state, "muted" if fwp.fw_task else "error")
        else:
            self.updater_state.setText(f"Nenhum. Indique o updater da {p.name} {p.firmware}.")
            restyle(self.updater_state, "error")
        self.original_note.setText(f"A imagem original da {p.name} {p.firmware} sai do próprio updater. Em Firmware, "
                                   "\"Firmware original\" grava ela de novo pela USB.")

    def _pick_updater(self):
        self.win.firmware_page._pick_updater()
        self._refresh_updater()
        if self.win.firmware_page.fw_task:
            self.win.firmware_page.fw_task.done.connect(lambda _: self._refresh_updater())

    def _pick_output(self):
        if self.win.firmware_page._pick_output():
            self.output.setText(self.cfg["output"])

    # ------------------------------------------------------------ connection test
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
        elif found.pedal != self.cfg["pedal"]:
            self.test_result.setText(f"Respondeu {found.name}, mas a escolhida é a {pedal_name(self.cfg['pedal'])}.")
            restyle(self.test_result, "error")
        else:
            mode = " · modo de atualização" if found.update_mode else " · pronta"
            self.test_result.setText(f"Respondeu: {found.name} · versão {found.version}{mode}")
            restyle(self.test_result, "ok")

    # ------------------------------------------------------------ Edit&Share
    def _es_resources(self):
        return es.find_resources(self.cfg.get("editshare_path") or None)

    def _refresh_editshare(self):
        pid = self.cfg["pedal"]
        res = self._es_resources()
        supported = pid in es.MODELS
        irs = self.win.firmware_page.project.irs
        self.es_locate.setVisible(res is None)
        self.es_names.setText("")
        if not supported:
            self.es_state.setText(f"Ainda não disponível para a {pedal_name(pid)}.")
            restyle(self.es_state, "muted")
            self.es_install.hide()
            self.es_remove.hide()
            return
        if res is None:
            self.es_state.setText("Edit&Share não encontrado neste PC. Se ele estiver instalado, localize a pasta.")
            restyle(self.es_state, "error")
            self.es_install.hide()
            self.es_remove.hide()
            return
        names = es.installed_names(pid, res)
        mine = es.names_from_lines([ir.lines for ir in irs]) if irs else []
        if names:
            same = names == mine
            self.es_state.setText("● CabIR instalado" + (" · mesmos IRs do banco aberto em Firmware" if same else ""))
            restyle(self.es_state, "ok")
            self.es_names.setText("IRs no Edit&Share: " + " · ".join(f"{i} {n}" for i, n in enumerate(names)))
            self.es_install.setText("Atualizar nomes dos IRs")
            self.es_install.setVisible(bool(mine) and not same)
            self.es_remove.show()
        else:
            self.es_state.setText("○ O Edit&Share mostra o Bomber original.")
            restyle(self.es_state, "muted")
            self.es_install.setText("Instalar")
            self.es_install.show()
            self.es_remove.hide()
        self.es_install.setEnabled(bool(mine))
        self.es_install.setToolTip("" if mine else "Abra ou monte o banco de IRs em Firmware primeiro: o Edit&Share "
                                   "mostra os nomes dos IRs que estão na pedaleira.")

    def _es_locate(self):
        folder = QFileDialog.getExistingDirectory(self, "Pasta do Zoom Edit&Share (a que tem bin e resources)")
        if not folder:
            return
        res = es.resources_in(folder)
        if res is None:
            QMessageBox.warning(self, "PedalForge", "Esta pasta não é do Edit&Share 5 (falta resources\\G3X\\Module.xml).")
            return
        self._set("editshare_path", str(res))
        self._refresh_editshare()

    def _es_run(self, fn, done_text):
        self.es_install.setEnabled(False)
        self.es_remove.setEnabled(False)
        self.es_state.setText("Esperando a permissão do Windows...")
        restyle(self.es_state, "muted")
        task = Task(fn, self)
        self.tasks.append(task)

        def end(err=None):
            self.tasks.remove(task)
            self.es_remove.setEnabled(True)
            self._refresh_editshare()
            if err is None:
                QMessageBox.information(self, "PedalForge", done_text)
            else:
                QMessageBox.warning(self, "PedalForge", f"Não deu certo:\n{err}")
        task.done.connect(lambda _: end())
        task.failed.connect(end)
        task.start()

    def _es_install(self):
        pid, res = self.cfg["pedal"], self._es_resources()
        names = es.names_from_lines([ir.lines for ir in self.win.firmware_page.project.irs])
        out = settings.DIR / "editshare"
        if QMessageBox.question(self, "PedalForge", "Instalar o CabIR no Edit&Share com estes IRs?\n\n"
                                + "\n".join(f"{i}  {n}" for i, n in enumerate(names))
                                + "\n\nUse depois de gravar este banco na pedaleira: o Edit&Share deve mostrar os "
                                "mesmos IRs que estão nela. O Module.xml original fica guardado.") != QMessageBox.Yes:
            return

        def run():
            es.build(pid, names, out, res)
            if not es.is_installed(pid, out, res):
                es.install_elevated(pid, out, res)
        self._es_run(run, "Instalado. Se o Edit&Share estiver aberto, feche e abra de novo.")

    def _es_remove(self):
        if QMessageBox.question(self, "PedalForge", "Voltar o Edit&Share ao original (Bomber no lugar do CabIR)?") \
                != QMessageBox.Yes:
            return
        pid, res = self.cfg["pedal"], self._es_resources()
        self._es_run(lambda: es.uninstall_elevated(pid, settings.DIR / "editshare", res),
                     "O Edit&Share voltou ao original. Se ele estiver aberto, feche e abra de novo.")

    # ------------------------------------------------------------ general
    def _update(self):
        """Downloads and checks the new version, then closes: apply_update.py swaps the folders and
        opens the new one (the same updater as the 1.x loader, loader/updates.py)."""
        info = self.update_info
        if info is None:
            return
        if updates.can_self_update(info) is not None:          # from the source code, or a read-only folder
            import webbrowser
            webbrowser.open(info["url"])
            return
        fw = self.win.firmware_page
        if fw.flashing:
            QMessageBox.warning(self, "PedalForge", "Espere a gravação na pedaleira terminar.")
            return
        if QMessageBox.question(self, "PedalForge", f"Atualizar para a versão {info['version']}?\n\nO PedalForge "
                                "baixa a versão nova do GitHub, confere o arquivo (SHA-256), fecha e abre de novo já "
                                "atualizado. A versão atual fica guardada até a nova abrir.") != QMessageBox.Yes:
            return
        if fw.dirty and fw.project.irs and QMessageBox.question(
                self, "PedalForge", "O banco de IRs tem alterações que não foram salvas nem gravadas. Atualizar "
                "mesmo assim?") != QMessageBox.Yes:
            return
        self.btn_update.setEnabled(False)
        self.update_state.setText(f"PedalForge {VERSION} · baixando a versão {info['version']}...")
        task = Task(lambda: updates.download(info, log=lambda p: None), self)
        self.tasks.append(task)

        def ok(staging):
            self.tasks.remove(task)
            try:
                updates.start_apply(staging)
            except Exception as e:                              # noqa: BLE001
                bad(e)
                return
            self.win.updating = True                            # close without asking again
            self.win.close()

        def bad(e):
            if task in self.tasks:
                self.tasks.remove(task)
            self.btn_update.setEnabled(True)
            self.update_state.setText(f"PedalForge {VERSION} · versão {info['version']} disponível")
            QMessageBox.critical(self, "PedalForge", f"A atualização não foi feita (nada mudou):\n{e}")
        task.done.connect(ok)
        task.failed.connect(bad)
        task.start()

    def check_updates(self, quiet=False):
        self.update_state.setText(f"PedalForge {VERSION} · procurando...")
        def fn():
            info = updates.latest()
            a, b = updates.parse(info["version"]), updates.parse(VERSION)
            return info if a and b and a > b else None
        task = Task(fn, self)
        self.tasks.append(task)

        def ok(info):
            self.tasks.remove(task)
            if info:
                ver = info["version"]
                self.update_info = info
                self.update_state.setText(f"PedalForge {VERSION} · versão {ver} disponível")
                restyle(self.update_state, "warn")
                self.btn_update.setText(f"Atualizar para {ver}" if updates.can_self_update(info) is None
                                        else "Baixar...")
                self.btn_update.show()
                if quiet:
                    self.win.statusBar().showMessage(f"PedalForge {ver} disponível (Configurações > Geral)", 15000)
            else:
                self.update_state.setText(f"PedalForge {VERSION} · você está na mais nova")
                restyle(self.update_state, "muted")

        def bad(e):
            self.tasks.remove(task)
            self.update_state.setText(f"PedalForge {VERSION} · não consegui procurar ({e})")
            restyle(self.update_state, "muted")
        task.done.connect(ok)
        task.failed.connect(bad)
        task.start()

    def diagnostics(self):
        live = self.win.live
        found = live.found or self.win.found
        lines = [f"PedalForge {VERSION} (app novo)", f"Windows {platform.version()} · Python {sys.version.split()[0]} · "
                 f"PySide6 {PYSIDE_VERSION}", f"Pedaleira escolhida: {pedal_name(self.cfg['pedal'])}",
                 f"Respondeu: {found.name} versão {found.version}" + (" (modo de atualização)" if found.update_mode
                                                                       else "") if found else "Respondeu: nada",
                 f"Porta MIDI: {self.cfg['midi_port'] or 'automática'}", f"Gravação: {self.cfg['flash_method']}"]
        try:
            ins, outs = zoom_usb.ports()
            lines.append(f"Portas MIDI: entradas {ins} · saídas {outs}")
        except Exception as e:                               # noqa: BLE001
            lines.append(f"Portas MIDI: erro {e}")
        fwp = self.win.firmware_page
        lines.append(f"Updater reconhecido: {'sim' if fwp.fw is not None else 'não'} · IRs no banco: {len(fwp.project.irs)}")
        try:
            lines.append(f"Edit&Share: {es.installed_names(self.cfg['pedal'], self._es_resources())}")
        except Exception as e:                               # noqa: BLE001
            lines.append(f"Edit&Share: erro {e}")
        last = settings.LOGS / "ultima_gravacao.txt"
        lines.append("")
        lines.append("Registro da última gravação:")
        lines.append(last.read_text(encoding="utf-8")[-6000:] if last.exists() else "(nenhuma gravação ainda)")
        return "\n".join(lines)

    def _copy_diagnostics(self):
        QApplication.clipboard().setText(self.diagnostics())
        self.copy_btn.setText("Diagnóstico copiado")

    def _open_logs(self):
        settings.LOGS.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(settings.LOGS)                     # noqa: S606
        else:
            subprocess.Popen(["xdg-open", str(settings.LOGS)])
