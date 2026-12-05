"""Firmware page. What goes in the image (left): CabIR's IR bank (list, names, taps, response
plot, space), IRs in place of the amps' CABs, or the original firmware; and the build + write
(right), over USB or with Zoom's updater. The work is done by loader/core.py, update.py and
zoom_usb.py."""
import shutil
import time
from pathlib import Path

from PySide6.QtCore import QRegularExpression, Qt
from PySide6.QtGui import QColor, QRegularExpressionValidator
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QProgressBar, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from . import device, settings, theme  # noqa: F401  (device puts loader/ on sys.path)
from .plot import ResponsePlot
from .widgets import Task

import core                                                   # noqa: E402
import pedals                                                 # noqa: E402
import zoom_usb                                               # noqa: E402

PEDALS = {p.id: p for p in pedals.PEDALS}
CHANNELS = [("left", "Esquerdo"), ("right", "Direito"), ("average", "Média dos dois")]
OTHER_COLOURS = {256: "#6f8fd8", 512: "#5fb3a1", 768: "#b07fd0", 1024: "#d88f6f"}
NAME_CHARS = QRegularExpression(r'[ !#-\[\]-~]*')             # printable ASCII without " and \
MODES = [("cabir", "CabIR", "IRs no lugar do Bomber"), ("cab", "IR no lugar de um CAB", "aproxima o IR num gabinete"),
         ("original", "Firmware original", "a pedaleira como saiu da Zoom")]


def card(title=None):
    f = QFrame()
    f.setObjectName("card")
    v = QVBoxLayout(f)
    v.setContentsMargins(16, 14, 16, 14)
    v.setSpacing(10)
    if title:
        lab = QLabel(title)
        lab.setObjectName("h2")
        v.addWidget(lab)
    return f, v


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


def br(text):
    """Decimal comma, as in Portuguese."""
    import re
    return re.sub(r"(\d)\.(\d)", r"\1,\2", text)


def short_path(p, n=46):
    p = str(p)
    return p if len(p) <= n else "…" + p[-(n - 1):]


class TapsSelector(QWidget):
    """256 / 512 / 768 / 1024 as one segmented control; the mouse wheel steps through them."""

    def __init__(self, on_change):
        super().__init__()
        self.on_change = on_change
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.group = QButtonGroup(self)
        for i, n in enumerate(core.TAPS):
            b = QPushButton(str(n))
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setProperty("pos", "first" if i == 0 else "last" if i == len(core.TAPS) - 1 else "mid")
            self.group.addButton(b, n)
            row.addWidget(b)
        self.group.idClicked.connect(self.on_change)
        self.setToolTip("Pontos do IR na pedaleira (a roda do mouse também troca)")

    def value(self):
        return self.group.checkedId()

    def set_value(self, n):
        b = self.group.button(n)
        if b:
            b.setChecked(True)

    def wheelEvent(self, e):
        if not self.isEnabled():
            return
        i = core.TAPS.index(self.value()) if self.value() in core.TAPS else 3
        i = max(0, min(len(core.TAPS) - 1, i + (1 if e.angleDelta().y() > 0 else -1)))
        if core.TAPS[i] != self.value():
            self.set_value(core.TAPS[i])
            self.on_change(core.TAPS[i])
        e.accept()


class FirmwarePage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        self.project = core.Project()
        self.fw = None                       # core.Firmware of the updater, once read
        self.fw_task = None
        self.cache = {}                      # (path, taps, channel, normalize, trim) -> core.process result or Exception
        self.pending = set()
        self.tasks = []
        self.last_bin = None
        self.dirty = False
        self.flashing = False
        self.cancel_flag = False
        self.loading = False                 # filling the detail widgets: no change events
        self.mode = "cabir"
        self.fits = {}                       # n_cab -> core.fit_cab() result
        self.fitting = set()
        self.sel_cab = None

        page = QHBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(0)
        page.addWidget(self._mode_column())
        body = QWidget()
        outer = QVBoxLayout(body)
        outer.setContentsMargins(24, 18, 24, 18)
        outer.setSpacing(12)
        top = QHBoxLayout()
        self.title = label("CabIR", "h1")
        top.addWidget(self.title)
        top.addSpacing(12)
        self.subtitle = label("", "muted")
        top.addWidget(self.subtitle)
        top.addStretch(1)
        self.project_btns = []
        for text, fn in (("Abrir projeto...", self._open_project), ("Salvar projeto...", self._save_project)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            top.addWidget(b)
            self.project_btns.append(b)
        outer.addLayout(top)

        cols = QHBoxLayout()
        cols.setSpacing(14)
        self.stack = QStackedWidget()
        irs = QWidget()
        ir_cols = QHBoxLayout(irs)
        ir_cols.setContentsMargins(0, 0, 0, 0)
        ir_cols.setSpacing(14)
        ir_cols.addWidget(self._list_column(), 3)
        ir_cols.addWidget(self._detail_column(), 5)
        self.stack.addWidget(irs)
        self.stack.addWidget(self._cab_page())
        self.stack.addWidget(self._original_page())
        cols.addWidget(self.stack, 8)
        cols.addWidget(self._flash_column(), 3)
        outer.addLayout(cols, 1)
        page.addWidget(body, 1)

    # ------------------------------------------------------------ layout
    def _mode_column(self):
        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(250)
        v = QVBoxLayout(side)
        v.setContentsMargins(14, 20, 14, 20)
        v.setSpacing(8)
        v.addWidget(label("O QUE VAI NA IMAGEM", "sideTitle"))
        self.modes = QButtonGroup(self)
        self.mode_btns = {}
        for i, (key, title, sub) in enumerate(MODES):
            b = QPushButton()
            b.setObjectName("modeCard")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.key = key
            b.title, b.sub = title, sub
            self.modes.addButton(b, i)
            self.mode_btns[key] = b
            v.addWidget(b)
        self.modes.idClicked.connect(lambda i: self._set_mode(MODES[i][0]))
        self.mode_btns["cabir"].setChecked(True)
        v.addWidget(label("CabIR e CABs trocados vão juntos na mesma imagem.", "faint", wrap=True))
        v.addSpacing(10)
        base = QFrame()
        base.setObjectName("subcard")
        bv = QVBoxLayout(base)
        bv.setContentsMargins(12, 10, 12, 10)
        bv.setSpacing(6)
        bv.addWidget(label("Base da imagem", "faint"))
        self.updater_lbl = label("", "faint", wrap=True)
        bv.addWidget(self.updater_lbl)
        go = label(f'<a href="#" style="color:{theme.ACCENT}; text-decoration:none">Updater, gravação e Edit&amp;Share '
                   'ficam em Configurações</a>', wrap=True)
        go.linkActivated.connect(lambda _: self.win._go(2))
        bv.addWidget(go)
        v.addWidget(base)
        v.addStretch(1)
        return side

    def _cab_page(self):
        w = QWidget()
        cols = QHBoxLayout(w)
        cols.setContentsMargins(0, 0, 0, 0)
        cols.setSpacing(14)
        f, v = card("Gabinetes dos amps")
        v.addWidget(label("Troca a resposta de um dos 22 gabinetes (CAB) por uma aproximação do seu IR. Não ocupa "
                          "espaço nem DSP, mas o CAB só tem 6 filtros: compare as curvas antes de usar.", "faint",
                          wrap=True))
        self.cab_list = QListWidget()
        self.cab_list.setObjectName("irList")
        self.cab_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.cab_list.setTextElideMode(Qt.ElideRight)
        self.cab_list.currentRowChanged.connect(self._select_cab)
        v.addWidget(self.cab_list, 1)
        cols.addWidget(f, 3)

        f, v = card()
        head = QHBoxLayout()
        self.c_title = label("Escolha um CAB", "h2")
        head.addWidget(self.c_title)
        head.addStretch(1)
        v.addLayout(head)
        g = QGridLayout()
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(8)
        g.addWidget(label("IR", "muted"), 0, 0)
        r = QHBoxLayout()
        self.c_file = label("nenhum (CAB original)", "faint")
        r.addWidget(self.c_file, 1)
        self.c_pick = QPushButton("Escolher IR...")
        self.c_pick.setObjectName("primary")
        self.c_pick.clicked.connect(self._pick_cab_ir)
        r.addWidget(self.c_pick)
        self.c_clear = QPushButton("Desfazer troca")
        self.c_clear.clicked.connect(self._clear_cab)
        r.addWidget(self.c_clear)
        g.addLayout(r, 0, 1)
        g.addWidget(label("Canal", "muted"), 1, 0)
        r = QHBoxLayout()
        self.c_channel = QComboBox()
        for key, text in CHANNELS:
            self.c_channel.addItem(text, key)
        self.c_channel.currentIndexChanged.connect(self._edit_cab)
        r.addWidget(self.c_channel)
        r.addStretch(1)
        g.addLayout(r, 1, 1)
        g.addWidget(label("Rótulo", "muted"), 2, 0)
        r = QHBoxLayout()
        self.c_relabel = QCheckBox("Trocar o nome no display:")
        self.c_relabel.toggled.connect(self._edit_cab)
        r.addWidget(self.c_relabel)
        self.c_label = []
        for _ in range(3):
            cb = QComboBox()
            cb.setEditable(True)
            cb.setMinimumWidth(110)
            cb.currentTextChanged.connect(self._edit_cab)
            r.addWidget(cb)
            self.c_label.append(cb)
        r.addStretch(1)
        g.addLayout(r, 2, 1)
        g.setColumnStretch(1, 1)
        v.addLayout(g)
        v.addWidget(label("O rótulo só pode usar textos que já existem no firmware (nomes de efeitos, CABs etc.).",
                          "faint"))
        self.c_plot = ResponsePlot()
        v.addWidget(self.c_plot, 1)
        self.c_stats = label("", "faint", wrap=True)
        v.addWidget(self.c_stats)
        self.cab_widgets = [self.c_pick, self.c_clear, self.c_channel, self.c_relabel, *self.c_label]
        cols.addWidget(f, 5)
        return w

    def _original_page(self):
        f, v = card("Firmware original")
        self.orig_text = label("", "muted", wrap=True)
        v.addWidget(self.orig_text)
        v.addWidget(label("Use para tirar o CabIR e as trocas de CAB, ou se quiser devolver a pedaleira como ela era. "
                          "Os patches não são apagados: ficam em outra parte da memória. Patches que usam o CabIR "
                          "passam a mostrar o Bomber nesse slot.", "faint", wrap=True))
        v.addStretch(1)
        return f

    def _list_column(self):
        f, v = card("IRs no knob")
        v.addWidget(label("A ordem é a posição no knob IR. Arraste para reordenar.", "faint", wrap=True))
        self.list = QListWidget()
        self.list.setObjectName("irList")
        self.list.setDragDropMode(QListWidget.InternalMove)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.ElideRight)
        self.list.setUniformItemSizes(True)
        self.list.model().rowsMoved.connect(self._rows_moved)
        self.list.currentRowChanged.connect(self._select)
        v.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.btn_add = QPushButton("Adicionar IRs...")
        self.btn_add.setObjectName("primary")
        self.btn_add.clicked.connect(self._add)
        row.addWidget(self.btn_add)
        self.btn_remove = QPushButton("Remover")
        self.btn_remove.clicked.connect(self._remove)
        row.addWidget(self.btn_remove)
        v.addLayout(row)

        v.addWidget(label("Espaço na seção nova", "muted"))
        self.meter = QProgressBar()
        self.meter.setObjectName("meter")
        self.meter.setTextVisible(False)
        self.meter.setFixedHeight(10)
        v.addWidget(self.meter)
        self.meter_text = label("", "faint", wrap=True)
        v.addWidget(self.meter_text)
        return f

    def _detail_column(self):
        f, v = card()
        head = QHBoxLayout()
        self.d_title = label("Nenhum IR", "h2")
        head.addWidget(self.d_title)
        head.addStretch(1)
        self.d_info = label("", "faint")
        head.addWidget(self.d_info)
        v.addLayout(head)

        g = QGridLayout()
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(8)
        g.addWidget(label("Nome no display", "muted"), 0, 0)
        names = QHBoxLayout()
        self.d_lines = []
        for lim in core.LIMITS:
            e = QLineEdit()
            e.setMaxLength(lim)
            e.setValidator(QRegularExpressionValidator(NAME_CHARS, e))
            e.setFixedWidth(28 + 11 * lim)
            e.setPlaceholderText(f"até {lim}")
            e.textEdited.connect(self._edit)
            names.addWidget(e)
            self.d_lines.append(e)
        names.addStretch(1)
        g.addLayout(names, 0, 1)
        g.addWidget(label("Resolução", "muted"), 1, 0)
        self.d_taps = TapsSelector(lambda n: self._edit())
        taps_row = QHBoxLayout()
        taps_row.addWidget(self.d_taps)
        taps_row.addStretch(1)
        g.addLayout(taps_row, 1, 1)
        g.addWidget(label("Canal", "muted"), 2, 0)
        opts = QHBoxLayout()
        self.d_channel = QComboBox()
        for key, text in CHANNELS:
            self.d_channel.addItem(text, key)
        self.d_channel.currentIndexChanged.connect(self._edit)
        opts.addWidget(self.d_channel)
        self.d_norm = QCheckBox("Igualar volume")
        self.d_norm.toggled.connect(self._edit)
        opts.addWidget(self.d_norm)
        self.d_trim = QCheckBox("Cortar silêncio do início")
        self.d_trim.toggled.connect(self._edit)
        opts.addWidget(self.d_trim)
        opts.addStretch(1)
        g.addLayout(opts, 2, 1)
        g.setColumnStretch(1, 1)
        v.addLayout(g)

        self.plot = ResponsePlot()
        v.addWidget(self.plot, 1)
        self.d_stats = label("", "faint", wrap=True)
        v.addWidget(self.d_stats)
        self.detail_widgets = [*self.d_lines, self.d_taps, self.d_channel, self.d_norm, self.d_trim]
        return f

    def _flash_column(self):
        f, v = card("Gravar na pedaleira")
        self.summary = label("", "muted", wrap=True)
        v.addWidget(self.summary)
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setObjectName("sep")
        v.addWidget(line)
        self.step1 = label("1  Gerar a imagem", "step")
        v.addWidget(self.step1)
        self.btn_build = QPushButton("Gerar imagem")
        self.btn_build.clicked.connect(self._build)
        v.addWidget(self.btn_build)
        self.step2 = label("2  Gravar pela USB", "step")
        self.step2.setWordWrap(True)
        v.addWidget(self.step2)
        self.mode_hint = label("", "faint", wrap=True)
        v.addWidget(self.mode_hint)
        self.btn_flash = QPushButton("Gravar na pedaleira")
        self.btn_flash.setObjectName("primary")
        self.btn_flash.clicked.connect(self._flash)
        v.addWidget(self.btn_flash)
        self.progress = QProgressBar()
        self.progress.setObjectName("flashBar")
        self.progress.setFormat("%v de %m blocos")
        self.progress.hide()
        v.addWidget(self.progress)
        self.flash_status = label("", "muted", wrap=True)
        v.addWidget(self.flash_status)
        self.btn_cancel = QPushButton("Cancelar gravação")
        self.btn_cancel.clicked.connect(self._cancel)
        self.btn_cancel.hide()
        v.addWidget(self.btn_cancel)
        v.addWidget(label("Registro", "muted"))
        self.log = QPlainTextEdit()
        self.log.setObjectName("log")
        self.log.setReadOnly(True)
        v.addWidget(self.log, 1)
        return f

    # ------------------------------------------------------------ pedal / updater
    @property
    def pedal(self):
        return PEDALS.get(self.win.cfg.get("pedal"), pedals.G3)

    def model(self):
        if self.fw is not None:
            return self.fw.model()
        if getattr(self, "_model_for", None) is not self.pedal:
            self._model, self._model_for = core.Model.load(self.pedal.model), self.pedal
        return self._model

    def refresh(self):
        """Called when the page is shown or the pedal changes."""
        p = self.pedal
        if self.fw is not None and self.fw.pedal is not p:
            self.fw = None
        self._subtitle()
        self.mode_hint.setText("Antes de gravar, coloque a pedaleira no modo de atualização. " + p.update_mode_steps())
        self.orig_text.setText(f"Grava de novo o firmware {p.firmware} da {p.name}, exatamente o que vem dentro do "
                               "updater oficial da Zoom (conferido pelo SHA-256).")
        path = self.win.cfg.get("updater", {}).get(p.id, "")
        if self.fw is None and path and not self.fw_task:
            self._load_updater(path)
        elif not path:
            self.updater_lbl.setText(f"Nenhum. Indique o updater da {p.name} {p.firmware}.")
            restyle(self.updater_lbl, "error")
        self._update_all()

    def _load_updater(self, path):
        if not Path(path).exists():
            self.updater_lbl.setText(f"✗ arquivo não encontrado: {short_path(path)}")
            restyle(self.updater_lbl, "error")
            return
        self.updater_lbl.setText("lendo o updater...")
        restyle(self.updater_lbl, "faint")
        task = Task(lambda: core.Firmware(path), self)
        self.fw_task = task

        def ok(fw):
            self.fw_task = None
            if fw.pedal is not self.pedal:
                self.updater_lbl.setText(f"✗ este updater é da {fw.pedal.name}, e a pedaleira escolhida é a "
                                         f"{self.pedal.name}")
                restyle(self.updater_lbl, "error")
                return
            self.fw = fw
            self._fill_cabs()
            self.updater_lbl.setText(f"✓ {fw.pedal.name} {fw.pedal.firmware} original")
            self.updater_lbl.setToolTip(path)
            restyle(self.updater_lbl, "ok")
            self._update_all()

        def bad(e):
            self.fw_task = None
            self.updater_lbl.setText(f"✗ {e}")
            restyle(self.updater_lbl, "error")
        task.done.connect(ok)
        task.failed.connect(bad)
        task.start()

    def _pick_updater(self):
        start = self.win.cfg.get("updater", {}).get(self.pedal.id, "")
        path, _ = QFileDialog.getOpenFileName(self, f"Updater oficial da {self.pedal.name}",
                                              str(Path(start).parent) if start else "", "Programas (*.exe)")
        if path:
            self.win.cfg.setdefault("updater", {})[self.pedal.id] = path
            settings.save(self.win.cfg)
            self.fw = None
            self._load_updater(path)

    def _pick_output(self):
        path = QFileDialog.getExistingDirectory(self, "Pasta das imagens geradas", self.win.cfg.get("output", ""))
        if not path:
            return False
        if core.inside_app(path):
            QMessageBox.warning(self, "PedalForge", "Escolha uma pasta fora da pasta do PedalForge: "
                                "uma versão nova do programa substitui essa pasta.")
            return False
        self.win.cfg["output"] = path
        settings.save(self.win.cfg)
        return True

    # ------------------------------------------------------------ IR list
    def _list_text(self, k, ir):
        name = " / ".join(x for x in ir.lines if x) or "(sem nome)"
        return f"{k + 1}   {name}\n     {ir.taps} pts · {ir.file_name()}"

    def _fill_list(self, select=None):
        self.list.blockSignals(True)
        self.list.clear()
        for k, ir in enumerate(self.project.irs):
            it = QListWidgetItem(self._list_text(k, ir))
            it.setToolTip(ir.path)
            self.list.addItem(it)
        self.list.blockSignals(False)
        if self.project.irs:
            self.list.setCurrentRow(min(select if select is not None else 0, len(self.project.irs) - 1))
        else:
            self._select(-1)
        self._update_all()

    def _add(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Adicionar IRs", self.win.cfg.get("ir_folder", ""),
                                                "IRs (*.wav)")
        if not files:
            return
        self.win.cfg["ir_folder"] = str(Path(files[0]).parent)
        settings.save(self.win.cfg)
        room = self.model().nir_max - len(self.project.irs)
        if len(files) > room:
            QMessageBox.information(self, "PedalForge", f"A {self.pedal.name} aceita {self.model().nir_max} IRs no "
                                    f"CabIR. Só os primeiros {max(room, 0)} foram adicionados.")
            files = files[:max(room, 0)]
        first = len(self.project.irs)
        for path in files:
            c = self.win.cfg
            self.project.irs.append(core.IR(path=path, lines=core.fit_lines(core.suggested_name(path)),
                                            taps=int(c["ir_taps"]), normalize=bool(c["ir_normalize"]),
                                            trim_start=bool(c["ir_trim"])))
        self._changed()
        self._fill_list(first)

    def _remove(self):
        k = self.list.currentRow()
        if 0 <= k < len(self.project.irs):
            del self.project.irs[k]
            self._changed()
            self._fill_list(k)

    def _rows_moved(self, _parent, start, _end, _dest, row):
        ir = self.project.irs.pop(start)
        self.project.irs.insert(row - 1 if row > start else row, ir)
        self._changed()
        self._fill_list(row - 1 if row > start else row)

    def current(self):
        k = self.list.currentRow()
        return self.project.irs[k] if 0 <= k < len(self.project.irs) else None

    def _select(self, _row):
        ir = self.current()
        self.loading = True
        for w in self.detail_widgets:
            w.setEnabled(ir is not None)
        if ir is None:
            self.d_title.setText("Nenhum IR")
            self.d_info.setText("")
            for e in self.d_lines:
                e.setText("")
            self.plot.set_curves(None, [], "Adicione IRs (.wav) para montar o banco do CabIR")
            self.d_stats.setText("")
        else:
            self.d_title.setText(ir.file_name())
            self.d_title.setToolTip(ir.path)
            for e, text in zip(self.d_lines, ir.lines):
                e.setText(text)
            self.d_taps.set_value(ir.taps)
            self.d_channel.setCurrentIndex([k for k, _ in CHANNELS].index(ir.channel))
            self.d_norm.setChecked(ir.normalize)
            self.d_trim.setChecked(ir.trim_start)
            self._show_curves()
        self.loading = False

    def _edit(self, *_):
        ir = self.current()
        if ir is None or self.loading:
            return
        lines = [e.text() for e in self.d_lines]
        ir.lines = lines
        ir.taps = self.d_taps.value()
        ir.channel = self.d_channel.currentData()
        ir.normalize = self.d_norm.isChecked()
        ir.trim_start = self.d_trim.isChecked()
        k = self.list.currentRow()
        self.list.item(k).setText(self._list_text(k, ir))
        self._changed()
        self._show_curves()
        self._update_all()

    def _changed(self):
        self.dirty = True
        self.last_bin = None

    # ------------------------------------------------------------ curves (core.process in the background)
    @staticmethod
    def _key(ir, taps=None):
        return (ir.path, taps or ir.taps, ir.channel, ir.normalize, ir.trim_start)

    def _compute(self, ir, taps):
        key = self._key(ir, taps)
        if key in self.cache or key in self.pending:
            return
        self.pending.add(key)
        probe = core.IR(path=ir.path, lines=["X", "", ""], taps=taps, channel=ir.channel,
                        normalize=ir.normalize, trim_start=ir.trim_start)
        task = Task(lambda: core.process(probe), self)
        self.tasks.append(task)

        def finish(result):
            self.pending.discard(key)
            self.cache[key] = result
            self.tasks.remove(task)
            cur = self.current()
            if cur is not None and cur.path == key[0] and self._key(cur)[2:] == key[2:]:
                self._show_curves()
        task.done.connect(finish)
        task.failed.connect(finish)
        task.start()

    def _show_curves(self):
        ir = self.current()
        if ir is None:
            return
        for n in [ir.taps] + [n for n in core.TAPS if n != ir.taps]:
            self._compute(ir, n)
        main = self.cache.get(self._key(ir))
        if main is None:
            self.plot.set_curves(None, [], "calculando...")
            return
        if isinstance(main, Exception):
            self.plot.set_curves(None, [], "")
            self.d_stats.setText(f"✗ {main}")
            restyle(self.d_stats, "error")
            return
        curves = [(main["full_curve"], "#c9ccd4", 1.4, True, "IR inteiro"),
                  (main["cut_curve"], theme.ACCENT, 2.4, False, f"{ir.taps} pontos")]
        for n in core.TAPS:
            r = self.cache.get(self._key(ir, n))
            if n != ir.taps and isinstance(r, dict):
                curves.append((r["cut_curve"], OTHER_COLOURS[n], 1.0, False, str(n)))
        ms = 1000.0 * ir.taps / core.FS
        self.plot.set_curves(core.TAP_GRID, curves, br(f"{ir.taps} pontos = {ms:.1f} ms"))
        ch = "estéreo" if main["channels"] > 1 else "mono"
        self.d_info.setText(f"{main['fs']} Hz · {ch} · {main['duration_ms']:.0f} ms")
        self.d_stats.setText(br(f"Cauda cortada: {main['tail_pct']:.2f}% da energia · grave mínimo que a resolução "
                                f"resolve ≈ {core.FS / ir.taps:.0f} Hz · erro de quantização {main['q_error_db']:.1f} dB"))
        restyle(self.d_stats, "faint")

    # ------------------------------------------------------------ space and buttons
    def _space(self):
        art = len(self.fw.art()) if self.fw is not None and self.fw._art is not None else core.estimated_art(self.pedal)
        return self.model().space([ir.taps for ir in self.project.irs], art)

    def _update_all(self):
        m = self.model()
        room = self._space()
        used = room["total"]
        self.meter.setMaximum(room["limit"])
        self.meter.setValue(min(used, room["limit"]))
        full = room["free"] < 0
        restyle(self.meter, "meterFull" if full else "meter")
        n = len(self.project.irs)
        per = " + ".join(f"{b} B" for b in room["per_ir"]) or "nenhum IR"
        text = (f"{used:,} de {room['limit']:,} B · " + (f"faltam {-room['free']:,} B" if full else
                f"{room['free']:,} B livres") + f"\n{n} de {m.nir_max} IRs · {per}").replace(",", ".")
        self.meter_text.setText(text)
        restyle(self.meter_text, "error" if full else "faint")
        self.btn_add.setEnabled(n < m.nir_max and not self.flashing)
        self.btn_remove.setEnabled(self.current() is not None and not self.flashing)
        bad = next((e for ir in self.project.irs if (e := core.validate_lines(ir.lines))), None)
        bad = bad or self._label_error()
        original = self.mode == "original"
        has = n > 0 or bool(self.project.cabs)
        ready = self.fw is not None and not self.flashing and (original or (has and not full and not bad))
        self.btn_build.setEnabled(ready and not original and not self.tasks_running())
        self.btn_build.setToolTip(bad or ("" if self.fw else "Indique o updater oficial em Configurações"))
        self.btn_flash.setEnabled(ready and not self.tasks_running())
        restyle(self.step1, "stepDone" if self.last_bin and not original else "step")
        self.step1.setVisible(not original)
        self.btn_build.setVisible(not original)
        official = self.win.cfg["flash_method"] == "official"
        self.step2.setText(("2  " if not original else "") + ("Abrir o updater da Zoom" if official else
                                                              "Gravar pela USB"))
        if not self.flashing and self.btn_flash.text() != "Tentar de novo":
            self.btn_flash.setText(("Gravar firmware original" if original else "Gravar na pedaleira")
                                   if not official else "Abrir o updater da Zoom")
        self.summary.setText(self._summary_text())
        for key, b in self.mode_btns.items():
            sub = b.sub
            if key == "cabir":
                sub = f"{n} de {m.nir_max} IRs" if n else b.sub
            elif key == "cab" and self.project.cabs:
                sub = f"{len(self.project.cabs)} CAB(s) trocado(s)"
            b.setText(f"{b.title}\n{sub}")
        for b in self.project_btns:
            b.setVisible(not original)

    # ------------------------------------------------------------ mode and summary
    def _set_mode(self, key):
        self.mode = key
        self.mode_btns[key].setChecked(True)
        self.stack.setCurrentIndex([k for k, _, _ in MODES].index(key))
        self.title.setText(dict((k, t) for k, t, _ in MODES)[key])
        if self.btn_flash.text() == "Tentar de novo":
            self.btn_flash.setText("")
        self._subtitle()
        self._update_all()

    def _subtitle(self):
        p = self.pedal
        extra = {"cabir": f"até {self.model().nir_max} IRs", "cab": "22 gabinetes", "original": "sem modificações"}
        self.subtitle.setText(f"{p.name} · firmware {p.firmware} · {extra[self.mode]}")

    def _summary_text(self):
        if self.mode == "original":
            return f"Vai gravar: firmware {self.pedal.firmware} original da Zoom."
        parts = []
        if self.project.irs:
            parts.append(f"CabIR com {len(self.project.irs)} IR(s)")
        if self.project.cabs:
            parts.append("CAB " + ", ".join(str(n) for n in sorted(self.project.cabs)) + " trocado(s)")
        return "Vai gravar: " + (" + ".join(parts) if parts else "nada ainda (adicione IRs ou troque um CAB)")

    def _label_error(self):
        if self.fw is None:
            return None
        for n, swap in self.project.cabs.items():
            if swap.label:
                error = core.validate_lines(swap.label, core.LABEL_LIMITS)
                missing = [x for x in swap.label if x and not self.fw.text_exists(x)]
                if error or missing:
                    return f"Rótulo do CAB {n}: " + (error or "textos que não existem no firmware: " + ", ".join(missing))
        return None

    # ------------------------------------------------------------ IR in place of a CAB
    def _fill_cabs(self):
        row = self.cab_list.currentRow()
        self.cab_list.blockSignals(True)
        self.cab_list.clear()
        names = self.fw.cab_names() if self.fw is not None else [("", "", "")] * core.N_CABS
        for k in range(core.N_CABS):
            orig = " ".join(x for x in names[k] if x) or "—"
            swap = self.project.cabs.get(k)
            text = f"CAB {k:<3} {orig}"
            if swap:
                adj = self.fits.get(k)
                err = f" · erro {adj['rms_error_db']:.1f} dB" if core.fit_still_valid(adj, swap) else ""
                text += f"\n          ← {Path(swap.path).name}{err}"
            it = QListWidgetItem(text)
            it.setForeground(QColor(theme.ACCENT if swap else theme.TEXT))
            self.cab_list.addItem(it)
        self.cab_list.blockSignals(False)
        self.cab_list.setCurrentRow(row if row >= 0 else 0)
        if self.fw is not None:
            texts = self.fw.firmware_texts()
            for cb in self.c_label:
                cur = cb.currentText()
                cb.blockSignals(True)
                cb.clear()
                cb.addItem("")
                cb.addItems(texts)
                cb.setCurrentText(cur)
                cb.blockSignals(False)
        self._select_cab(self.cab_list.currentRow())

    def _select_cab(self, row):
        self.sel_cab = row if 0 <= row < core.N_CABS else None
        has_fw = self.fw is not None
        swap = self.project.cabs.get(self.sel_cab) if self.sel_cab is not None else None
        self.loading = True
        for w in self.cab_widgets:
            w.setEnabled(has_fw and self.sel_cab is not None and not self.flashing)
        self.c_clear.setEnabled(swap is not None and not self.flashing)
        for w in (self.c_channel, self.c_relabel, *self.c_label):
            w.setEnabled(swap is not None and not self.flashing)
        if self.sel_cab is None or not has_fw:
            self.c_title.setText("Indique o updater oficial em Configurações" if not has_fw else "Escolha um CAB")
            self.c_plot.set_curves(None, [], "")
            self.loading = False
            return
        orig = self.fw.cab_names()[self.sel_cab]
        self.c_title.setText(f"CAB {self.sel_cab} · " + (" ".join(x for x in orig if x) or "—"))
        self.c_file.setText(Path(swap.path).name if swap else "nenhum (CAB original)")
        self.c_file.setToolTip(swap.path if swap else "")
        self.c_channel.setCurrentIndex([k for k, _ in CHANNELS].index(swap.channel if swap else "left"))
        self.c_relabel.setChecked(bool(swap and swap.label))
        lines = (swap.label if swap and swap.label else list(orig))
        for cb, text in zip(self.c_label, lines):
            cb.setCurrentText(text)
            cb.setEnabled(bool(swap and swap.label) and not self.flashing)
        self.loading = False
        self._show_cab()

    def _pick_cab_ir(self):
        if self.sel_cab is None:
            return
        path, _ = QFileDialog.getOpenFileName(self, f"IR para o CAB {self.sel_cab}", self.win.cfg.get("ir_folder", ""),
                                              "IRs (*.wav)")
        if not path:
            return
        self.win.cfg["ir_folder"] = str(Path(path).parent)
        settings.save(self.win.cfg)
        self.project.cabs[self.sel_cab] = core.CabSwap(path, channel=self.c_channel.currentData() or "left")
        self.fits.pop(self.sel_cab, None)
        self._changed()
        self._fill_cabs()
        self._update_all()

    def _clear_cab(self):
        if self.sel_cab in self.project.cabs:
            del self.project.cabs[self.sel_cab]
            self.fits.pop(self.sel_cab, None)
            self._changed()
            self._fill_cabs()
            self._update_all()

    def _edit_cab(self, *_):
        swap = self.project.cabs.get(self.sel_cab)
        if swap is None or self.loading:
            return
        channel = self.c_channel.currentData()
        if channel != swap.channel:
            swap.channel = channel
            self.fits.pop(self.sel_cab, None)
        for cb in self.c_label:
            cb.setEnabled(self.c_relabel.isChecked())
        swap.label = [cb.currentText().strip() for cb in self.c_label] if self.c_relabel.isChecked() else None
        self._changed()
        self._show_cab()
        self._update_all()

    def _show_cab(self):
        n = self.sel_cab
        swap = self.project.cabs.get(n)
        if swap is None:
            self.c_plot.set_curves(None, [], "Escolha um IR para aproximar neste CAB")
            self.c_stats.setText("")
            return
        adj = self.fits.get(n)
        if not core.fit_still_valid(adj, swap):
            self._fit(n, swap)
            self.c_plot.set_curves(None, [], "ajustando o CAB ao IR (uns segundos)...")
            self.c_stats.setText("")
            return
        self.c_plot.set_curves(adj["tap_grid"], [(adj["target_curve"], "#c9ccd4", 1.4, True, "IR"),
                                                 (adj["fit_curve"], theme.ACCENT, 2.4, False, "CAB ajustado"),
                                                 (adj["original_curve"], "#6f8fd8", 1.0, False, "CAB original")])
        err = self._label_error()
        self.c_stats.setText(br(f"Erro da aproximação: {adj['rms_error_db']:.2f} dB RMS, {adj['max_error_db']:.1f} dB "
                                f"no pior ponto · estabilidade {adj['max_pole_radius']:.4f}") + (f"\n✗ {err}" if err else ""))
        restyle(self.c_stats, "error" if err else "faint")

    def _fit(self, n, swap):
        key = (n, swap.path, swap.channel)
        if key in self.fitting:
            return
        self.fitting.add(key)
        fw, probe = self.fw, core.CabSwap(swap.path, swap.channel)
        task = Task(lambda: core.fit_cab(fw, probe, n), self)
        self.tasks.append(task)

        def end(result):
            self.fitting.discard(key)
            self.tasks.remove(task)
            if isinstance(result, Exception):
                self.log_write(f"CAB {n}: {result}")
                if self.sel_cab == n:
                    self.c_plot.set_curves(None, [], "")
                    self.c_stats.setText(f"✗ {result}")
                    restyle(self.c_stats, "error")
                return
            cur = self.project.cabs.get(n)
            if cur is not None and core.fit_still_valid(result, cur):
                self.fits[n] = result
                self._fill_cabs() if self.sel_cab != n else self._refresh_cab_row(n)
                if self.sel_cab == n:
                    self._show_cab()
        task.done.connect(end)
        task.failed.connect(end)
        task.start()

    def _refresh_cab_row(self, n):
        swap, adj = self.project.cabs.get(n), self.fits.get(n)
        it = self.cab_list.item(n)
        if it is None or swap is None:
            return
        orig = " ".join(x for x in self.fw.cab_names()[n] if x) or "—"
        err = f" · erro {adj['rms_error_db']:.1f} dB" if core.fit_still_valid(adj, swap) else ""
        it.setText(f"CAB {n:<3} {orig}\n          ← {Path(swap.path).name}{err}")

    def tasks_running(self):
        return getattr(self, "_building", False)

    # ------------------------------------------------------------ project
    def _open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Abrir projeto", self.win.cfg.get("project", ""),
                                              "Projetos do loader (*.json)")
        if not path:
            return
        try:
            pr = core.Project.load(path)
        except Exception as e:                                       # noqa: BLE001
            QMessageBox.critical(self, "PedalForge", f"Não consegui abrir o projeto:\n{e}")
            return
        missing = [ir.file_name() for ir in pr.irs if not Path(ir.path).exists()]
        self.project = core.Project(irs=pr.irs[:self.model().nir_max], cabs=pr.cabs)
        self.fits = {}
        missing += [Path(s.path).name for s in pr.cabs.values() if not Path(s.path).exists()]
        self.win.cfg["project"] = path
        settings.save(self.win.cfg)
        self._changed()
        self._fill_list(0)
        self._fill_cabs()
        self.log_write(f"projeto aberto: {path}" + (f" ({len(pr.cabs)} CAB(s) trocado(s))" if pr.cabs else ""))
        if missing:
            QMessageBox.warning(self, "PedalForge", "Estes IRs não foram encontrados:\n" + "\n".join(missing))

    def _save_project(self):
        path, _ = QFileDialog.getSaveFileName(self, "Salvar projeto", self.win.cfg.get("project", "") or
                                              "projeto_loader.json", "Projetos do loader (*.json)")
        if path:
            self.project.save(path)
            self.win.cfg["project"] = path
            settings.save(self.win.cfg)
            self.log_write(f"projeto salvo: {path}")

    # ------------------------------------------------------------ build and write
    def log_write(self, text):
        self.log.appendPlainText(text)

    def _build(self, then=None):
        out = self.win.cfg.get("output", "")
        if not out or not Path(out).is_dir():
            if not self._pick_output():
                return
            out = self.win.cfg["output"]
        self._building = True
        self._update_all()
        self.log_write("gerando a imagem...")
        fw, project = self.fw, core.Project(irs=list(self.project.irs), cabs=dict(self.project.cabs))
        task = Task(None, self)
        fits = dict(self.fits)
        task.fn = lambda: core.generate(fw, project, out, fits=fits, log=task.message.emit)
        task.message.connect(self.log_write)

        def ok(path):
            self._building = False
            self.last_bin = Path(path)
            self.dirty = False
            self.log_write(f"imagem gerada: {path}")
            self._update_all()
            if then:
                then()

        def bad(e):
            self._building = False
            self.log_write(f"ERRO: {e}")
            self._update_all()
            QMessageBox.critical(self, "PedalForge", f"A imagem não foi gerada:\n{e}")
        task.done.connect(ok)
        task.failed.connect(bad)
        self.tasks.append(task)
        task.start()

    def _original_bin(self):
        """The original firmware from the updater, written next to the other images."""
        out = Path(self.win.cfg.get("output") or settings.DIR / "imagens") / "original"
        out.mkdir(parents=True, exist_ok=True)
        path = out / f"{self.pedal.id}_{self.pedal.firmware}_original.bin"
        if not path.exists() or path.read_bytes() != self.fw.blob:
            path.write_bytes(self.fw.blob)
        return path

    def _flash(self):
        original = self.mode == "original"
        if original:
            image = self._original_bin()
        elif not self.last_bin or not self.last_bin.exists():
            self._build(then=self._flash)
            return
        else:
            image = self.last_bin
        import update as upd
        try:
            firmware, secs, exe, _mode, pedal = upd.prepare(image, self.fw.path)
        except Exception as e:                                       # noqa: BLE001
            QMessageBox.critical(self, "PedalForge", f"Imagem recusada:\n{e}")
            return
        if self.win.cfg["flash_method"] == "official":
            self._open_official(upd, firmware, exe, pedal, image)
            return
        self.flashed_image = image
        warn = "" if original or self.model().tested else ("\n\nATENÇÃO: esta versão do CabIR ainda não foi testada num pedal "
                                               "real. Tenha o backup da flash antes de continuar.")
        box = QMessageBox(QMessageBox.Question, f"Gravar na {pedal.name}",
                          f"1. Coloque a pedaleira no modo de atualização.\n{pedal.update_mode_steps()}\n\n"
                          f"2. Clique em Gravar. Não desconecte o USB durante a gravação. Se algo der errado, a "
                          f"pedaleira continua no modo de atualização e basta gravar de novo.{warn}", parent=self)
        box.setDetailedText(upd.summary(image, firmware, secs, pedal))
        go = box.addButton("Gravar", QMessageBox.AcceptRole)
        box.addButton("Cancelar", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is not go:
            return
        self.win.live.disconnect()             # the editor holds the MIDI port: free it for the write
        self.flashing = True
        self.cancel_flag = False
        self.win.set_busy(True)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.progress.show()
        self.btn_cancel.show()
        self.btn_cancel.setEnabled(True)
        self.flash_status.setText("procurando a pedaleira...")
        restyle(self.flash_status, "muted")
        self._update_all()
        self.log_write(f"gravando na {pedal.name} pela USB...")
        self.flash_lines = [time.strftime("%d/%m/%Y %H:%M:%S"), f"imagem: {image}",
                            upd.summary(image, firmware, secs, pedal), ""]
        port = self.win.cfg.get("midi_port") or "ZOOM"
        task = Task(None, self)
        task.fn = lambda: zoom_usb.write(firmware, pedal, progress=task.progress.emit, log=task.message.emit,
                                         cancelled=lambda: self.cancel_flag, port_name=port)
        task.message.connect(self._flash_log)
        task.progress.connect(self._flash_progress)
        task.done.connect(lambda _: self._flash_end(None, pedal))
        task.failed.connect(lambda e: self._flash_end(e, pedal))
        self.tasks.append(task)
        task.start()

    def _open_official(self, upd, firmware, exe, pedal, image):
        box = QMessageBox(QMessageBox.Question, "Updater da Zoom",
                          f"O PedalForge vai abrir uma cópia do updater oficial com a sua imagem.\n\n"
                          f"1. Coloque a pedaleira no modo de atualização.\n{pedal.update_mode_steps()}\n\n"
                          f"2. No updater, clique em Execute e espere terminar.", parent=self)
        go = box.addButton("Abrir o updater", QMessageBox.AcceptRole)
        box.addButton("Cancelar", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is not go:
            return
        self.win.live.disconnect()             # the updater needs the MIDI port
        dest = upd.open_updater(firmware, exe, pedal)
        self.log_write(f"updater aberto: {dest}")
        self._keep_image(image)
        self.flash_status.setText("Updater da Zoom aberto. Clique em Execute nele.")
        restyle(self.flash_status, "muted")

    def _keep_image(self, image):
        """Configurações > "Guardar cada imagem gravada": a dated copy in <output>/gravadas."""
        if not self.win.cfg["keep_images"] or not self.win.cfg.get("output"):
            return
        dest = Path(self.win.cfg["output"]) / "gravadas"
        dest.mkdir(parents=True, exist_ok=True)
        what = "original" if self.mode == "original" else f"{len(self.project.irs)}irs_{len(self.project.cabs)}cabs"
        shutil.copy2(image, dest / f"{time.strftime('%Y%m%d-%H%M%S')}_{self.pedal.id}_{what}.bin")

    def _save_flash_log(self, result):
        try:
            settings.LOGS.mkdir(parents=True, exist_ok=True)
            (settings.LOGS / "ultima_gravacao.txt").write_text(
                "\n".join(getattr(self, "flash_lines", []) + ["", result]), encoding="utf-8")
        except OSError:
            pass

    def _flash_log(self, text):
        self.log_write(text)
        getattr(self, "flash_lines", []).append(text)
        if not self.progress.maximum() > 1:
            self.flash_status.setText(text)

    def _flash_progress(self, done, total):
        self.progress.setRange(0, total)
        self.progress.setValue(done)
        if done:
            self.flash_status.setText(f"gravando: {round(100 * done / total)}%")

    def _flash_end(self, error, pedal):
        self.flashing = False
        self.win.set_busy(False)
        self.btn_cancel.hide()
        self._save_flash_log("resultado: ok" if error is None else f"resultado: ERRO {error}")
        if error is None:
            self._keep_image(self.flashed_image)
            self.log_write(f"gravado na {pedal.name}.")
            self.flash_status.setText("✓ Gravação concluída!")
            restyle(self.flash_status, "ok")
            restyle(self.step2, "stepDone")
            after = ("A pedaleira volta a ter o Bomber." if self.mode == "original" else
                     "O CabIR fica no lugar do Bomber." if self.project.irs else "Os CABs trocados já valem.")
            QMessageBox.information(self, "PedalForge", "Gravação concluída! Quando o display mostrar \"Complete!\", "
                                    f"desligue e ligue a pedaleira. {after}")
        else:
            self.progress.hide()
            nothing = isinstance(error, zoom_usb.FlashError) and "Nada foi gravado" in str(error)
            cancelled = isinstance(error, zoom_usb.Cancelled)
            self.log_write(f"ERRO: {error}")
            msg = str(error) if nothing else (f"{error}\n\nA pedaleira continua no modo de atualização: "
                                               "grave de novo antes de desligar.")
            self.flash_status.setText(("Cancelada. " if cancelled else "✗ ") + msg)
            restyle(self.flash_status, "error")
            self.btn_flash.setText("Tentar de novo")
        self._update_all()

    def _cancel(self):
        if QMessageBox.question(self, "PedalForge", "Parar a gravação no meio? A pedaleira fica no modo de "
                                "atualização e precisa ser gravada de novo (aqui ou com o updater oficial) antes "
                                "de voltar a funcionar.") == QMessageBox.Yes:
            self.cancel_flag = True
            self.btn_cancel.setEnabled(False)
            self.flash_status.setText("cancelando...")
