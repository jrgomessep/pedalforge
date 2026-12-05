"""Firmware page: CabIR's IR bank (list, names, taps, response plot, space) and the
build + USB write. The work is done by loader/core.py and loader/zoom_usb.py."""
from pathlib import Path

from PySide6.QtCore import QRegularExpression, Qt
from PySide6.QtGui import QRegularExpressionValidator
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QProgressBar, QPushButton, QSizePolicy, QVBoxLayout, QWidget)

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

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 18, 24, 18)
        outer.setSpacing(12)
        top = QHBoxLayout()
        top.addWidget(label("Firmware · CabIR", "h1"))
        top.addSpacing(12)
        self.subtitle = label("", "muted")
        top.addWidget(self.subtitle)
        top.addStretch(1)
        for text, fn in (("Abrir projeto...", self._open_project), ("Salvar projeto...", self._save_project)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            top.addWidget(b)
        outer.addLayout(top)

        cols = QHBoxLayout()
        cols.setSpacing(14)
        cols.addWidget(self._list_column(), 3)
        cols.addWidget(self._detail_column(), 5)
        cols.addWidget(self._flash_column(), 3)
        outer.addLayout(cols, 1)

    # ------------------------------------------------------------ layout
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
        v.addWidget(label("Updater oficial (fonte do firmware original)", "muted"))
        up = QHBoxLayout()
        self.updater_lbl = label("", "faint", wrap=True)
        self.updater_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        up.addWidget(self.updater_lbl, 1)
        b = QPushButton("Procurar...")
        b.clicked.connect(self._pick_updater)
        up.addWidget(b)
        v.addLayout(up)
        v.addWidget(label("Pasta das imagens geradas", "muted"))
        out = QHBoxLayout()
        self.output_lbl = label("", "faint", wrap=True)
        self.output_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        out.addWidget(self.output_lbl, 1)
        b = QPushButton("Trocar...")
        b.clicked.connect(self._pick_output)
        out.addWidget(b)
        v.addLayout(out)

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
        self.subtitle.setText(f"{p.name} · firmware {p.firmware} · até {self.model().nir_max} IRs")
        self.mode_hint.setText("Antes de gravar, coloque a pedaleira no modo de atualização. " + p.update_mode_steps())
        path = self.win.cfg.get("updater", {}).get(p.id, "")
        if self.fw is None and path and not self.fw_task:
            self._load_updater(path)
        elif not path:
            self.updater_lbl.setText(f"Nenhum. Indique o updater da {p.name} {p.firmware}.")
            restyle(self.updater_lbl, "error")
        out = self.win.cfg.get("output", "")
        self.output_lbl.setText(short_path(out) if out else "Escolhida na primeira vez que gerar")
        self.output_lbl.setToolTip(out)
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
            self.updater_lbl.setText(f"✓ {fw.pedal.name} {fw.pedal.firmware} · {Path(path).name}")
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
        self.output_lbl.setText(short_path(path))
        self.output_lbl.setToolTip(path)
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
            self.project.irs.append(core.IR(path=path, lines=core.fit_lines(core.suggested_name(path))))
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
        ready = self.fw is not None and n > 0 and not full and not bad and not self.flashing
        self.btn_build.setEnabled(ready and not self.tasks_running())
        self.btn_build.setToolTip(bad or ("" if self.fw else "Indique o updater oficial primeiro"))
        self.btn_flash.setEnabled(ready and not self.tasks_running())
        restyle(self.step1, "stepDone" if self.last_bin else "step")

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
        self.win.cfg["project"] = path
        settings.save(self.win.cfg)
        self._changed()
        self._fill_list(0)
        self.log_write(f"projeto aberto: {path}")
        if pr.cabs:
            self.log_write(f"(o projeto troca {len(pr.cabs)} CAB(s); a aba de CABs ainda não está no app, "
                           "mas a troca vai junto na imagem)")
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
        task.fn = lambda: core.generate(fw, project, out, log=task.message.emit)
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

    def _flash(self):
        if not self.last_bin or not self.last_bin.exists():
            self._build(then=self._flash)
            return
        import update as upd
        try:
            firmware, secs, _exe, _mode, pedal = upd.prepare(self.last_bin, self.fw.path)
        except Exception as e:                                       # noqa: BLE001
            QMessageBox.critical(self, "PedalForge", f"Imagem recusada:\n{e}")
            return
        warn = "" if self.model().tested else ("\n\nATENÇÃO: esta versão do CabIR ainda não foi testada num pedal "
                                               "real. Tenha o backup da flash antes de continuar.")
        box = QMessageBox(QMessageBox.Question, f"Gravar na {pedal.name}",
                          f"1. Coloque a pedaleira no modo de atualização.\n{pedal.update_mode_steps()}\n\n"
                          f"2. Clique em Gravar. Não desconecte o USB durante a gravação. Se algo der errado, a "
                          f"pedaleira continua no modo de atualização e basta gravar de novo.{warn}", parent=self)
        box.setDetailedText(upd.summary(self.last_bin, firmware, secs, pedal))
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
        task = Task(None, self)
        task.fn = lambda: zoom_usb.write(firmware, pedal, progress=task.progress.emit, log=task.message.emit,
                                         cancelled=lambda: self.cancel_flag)
        task.message.connect(self._flash_log)
        task.progress.connect(self._flash_progress)
        task.done.connect(lambda _: self._flash_end(None, pedal))
        task.failed.connect(lambda e: self._flash_end(e, pedal))
        self.tasks.append(task)
        task.start()

    def _flash_log(self, text):
        self.log_write(text)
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
        if error is None:
            self.log_write(f"gravado na {pedal.name}.")
            self.flash_status.setText("✓ Gravação concluída!")
            restyle(self.flash_status, "ok")
            restyle(self.step2, "stepDone")
            QMessageBox.information(self, "PedalForge", "Gravação concluída! Quando o display mostrar \"Complete!\", "
                                    "desligue e ligue a pedaleira. O CabIR fica no lugar do Bomber.")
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
