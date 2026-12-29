"""Firmware page of the Zoom G6, as in the approved mockup: NAM LOADER and NAM LITE, with the DSP use they declare.

Nothing is flashed as on the G3 and the G5: the effects are files put on the pedal over USB (g6/nam_setup.py does the work).
The pedal is read when the page opens, to say what is on it and which stored patches would not fit with the other option."""
import sys
import time
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QFrame, QGridLayout, QHBoxLayout, QMessageBox, QPlainTextEdit,
                               QProgressBar, QPushButton, QRadioButton, QScrollArea, QVBoxLayout, QWidget)

from . import device, settings, theme                         # device puts loader/ on sys.path
from .firmware import FirmwarePage, frame, label, repolish, restyle
from .i18n import t
from .widgets import Task

G6_DIR = str(Path(__file__).resolve().parent.parent / "g6")
sys.path.insert(0, G6_DIR)
import nam_setup                                              # noqa: E402
import g6_write                                               # noqa: E402
import zoom_usb                                               # noqa: E402
while G6_DIR in sys.path:                                     # its build_nam.py must not hide the G3's (loader/core.py)
    sys.path.remove(G6_DIR)

NAMES = {key: name for key, (_, _, name) in nam_setup.EFFECTS.items()}
SHOWN = {key: nam_setup.percent(load) for key, load in nam_setup.LOADS.items()}        # {"full": 48, "small": 36}
ROOM = {key: int(100 * (nam_setup.LIMIT - load) / nam_setup.LIMIT) for key, load in nam_setup.LOADS.items()}
STAGES = {"check": 0, "backup": 0, "write": 1}


def both(items):
    return t(" e ", " and ").join(items)


def patch_numbers(ns):
    return ", ".join(f"{n:03d}" for n in ns)


class DspBar(QWidget):
    """The share of the DSP that NAM takes and what is left for the other effects."""

    def __init__(self, share, text):
        super().__init__()
        self.share, self.text = share, text
        self.setFixedHeight(22)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 5, 5)
        p.setClipPath(clip)
        p.fillRect(self.rect(), QColor(theme.BORDER2))
        w = round(self.width() * self.share)
        p.fillRect(0, 0, w, self.height(), QColor(theme.ACCENT))
        font = QFont(self.font())
        font.setPointSizeF(9)
        p.setFont(font)
        p.setPen(QColor(theme.TEXT))
        p.drawText(QRectF(w + 8, 0, self.width() - w - 12, self.height()), Qt.AlignVCenter | Qt.AlignLeft,
                   p.fontMetrics().elidedText(self.text, Qt.ElideRight, self.width() - w - 12))
        font.setWeight(QFont.DemiBold)
        p.setFont(font)
        p.setPen(QColor("#1a1305"))
        p.drawText(QRectF(8, 0, w - 8, self.height()), Qt.AlignVCenter | Qt.AlignLeft, "NAM")


class Choice(QFrame):
    """A card with a check box or a radio button; a click anywhere on it counts."""

    def __init__(self, button, lights_up):
        super().__init__()
        self.setObjectName("choice")
        self.button = button
        button.setObjectName("bare")
        self.setCursor(Qt.PointingHandCursor)
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 12, 14, 12)
        row.setSpacing(12)
        row.addWidget(button, 0, Qt.AlignTop)
        self.col = QVBoxLayout()
        self.col.setSpacing(7)
        row.addLayout(self.col, 1)
        if lights_up:
            button.toggled.connect(self._light)

    def _light(self, on):
        self.setProperty("on", on)
        repolish(self)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()) and self.button.isEnabled():
            self.button.click()
            self.button.setFocus()


class G6Page(QWidget):
    stage_changed = Signal(str)

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        self.state = None                    # nam_setup.State, once read
        self.phase = "unread"                # unread | reading | lost | ready | writing | done | error
        self.flashing = False                # as in FirmwarePage: the window does not close or change page meanwhile
        self.stage = None                    # key of STAGES, while writing
        self.cancel_flag = False
        self.chosen = False                  # the user changed something: a new reading does not change it back
        self.problem = ""                    # why the last reading or writing did not work
        self.tasks = []
        self.stage_changed.connect(self._stage)
        page = QHBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(0)
        page.addWidget(self._side())
        page.addWidget(self._centre(), 1)
        page.addWidget(self._write_column())
        self._update()

    # ------------------------------------------------------------ layout
    def _side(self):
        side, v = frame("side", (16, 18, 16, 16), 16)
        side.setFixedWidth(228)
        v.addWidget(label(t("O QUE VAI NA G6", "WHAT GOES ON THE G6"), "sideTitle"))
        b = QPushButton(t("NAM\nCapturas como efeito", "NAM\nCaptures as an effect"))
        b.setObjectName("modeCard")
        b.setCheckable(True)
        b.setChecked(True)
        b.clicked.connect(lambda: b.setChecked(True))         # the only one, for now
        v.addWidget(b)
        v.addStretch(1)
        return side

    def _centre(self):
        scroll = QScrollArea()
        scroll.setObjectName("pageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("page")
        v = QVBoxLayout(body)
        v.setContentsMargins(24, 22, 24, 28)
        v.setSpacing(14)
        scroll.setWidget(body)
        FirmwarePage._title(v, t("NAM na G6", "NAM on the G6"),
                            t("O NAM entra na lista de amps da G6 como um efeito novo. O firmware e os outros efeitos ficam como estão.",
                              "NAM goes into the G6's list of amps as a new effect. The firmware and the other effects stay as they are."),
                            badge="Beta")

        card, cv = frame("card", (16, 14, 16, 14), 10, horizontal=True)
        self.now = label("", "muted", wrap=True)
        cv.addWidget(self.now, 1)
        self.btn_read = QPushButton(t("Tentar de novo", "Try again"))
        self.btn_read.clicked.connect(self.read)
        cv.addWidget(self.btn_read, 0, Qt.AlignVCenter)
        v.addWidget(card)

        card, cv = frame("card", (16, 14, 16, 14), 10)
        cv.addWidget(label(t("Efeito", "Effect"), "h3"))
        row = QHBoxLayout()
        row.setSpacing(8)
        self.effects = {}
        for key, text in (("loader", t("Ocupa 2 espaços do patch. Tem Bass, Middle, Treble, Input, Mix e Level.",
                                       "Takes 2 blocks of the patch. Has Bass, Middle, Treble, Input, Mix and Level.")),
                          ("lite", t("Ocupa 1 espaço do patch. Tem Bass, Treble e Level.",
                                     "Takes 1 block of the patch. Has Bass, Treble and Level."))):
            box = QCheckBox()
            box.setAccessibleName(f"{NAMES[key]}. {text}")
            box.setChecked(key == "loader")
            box.clicked.connect(self._changed)
            c = Choice(box, lights_up=False)
            c.col.setSpacing(2)
            c.col.addWidget(label(NAMES[key], "h3"))
            c.col.addWidget(label(text, "muted", wrap=True))
            c.col.addStretch(1)
            row.addWidget(c, 1)
            self.effects[key] = box
        cv.addLayout(row)
        v.addWidget(card)

        card, cv = frame("card", (16, 14, 16, 14), 10)
        cv.addWidget(label(t("Uso de DSP do NAM", "NAM's DSP use"), "h3"))
        self.group = QButtonGroup(self)
        self.options = {}
        warn = f'<span style="color:{theme.ACCENT}; font-weight:600">'
        for key, title, text in (
                ("full", t("Para gravar pelo USB", "For recording over USB"),
                 t("Cabem menos efeitos junto com o NAM. O áudio pelo USB tem folga, mesmo com o patch cheio.",
                   "Fewer effects fit next to NAM. USB audio has room to spare, even with a full patch.")),
                ("small", t("Para usar mais efeitos", "For using more effects"),
                 t(f"Cabem mais efeitos junto com o NAM. {warn}Com o patch muito cheio, o áudio pelo USB pode estalar.</span> "
                   "Isso não afeta a saída da pedaleira.",
                   f"More effects fit next to NAM. {warn}With a very full patch, USB audio may crackle.</span> "
                   "This does not affect the pedal's output."))):
            radio = QRadioButton()
            radio.setAccessibleName(f"{SHOWN[key]}%. {title}")
            c = Choice(radio, lights_up=True)
            head = QHBoxLayout()
            head.setSpacing(10)
            head.addWidget(label(f"{SHOWN[key]}%", "cardTitle"), 0, Qt.AlignBottom)
            head.addWidget(label(title, "h3"), 0, Qt.AlignBottom)
            if key == "full":
                head.addWidget(label(t("Recomendada", "Recommended"), "warn"), 0, Qt.AlignBottom)
            head.addStretch(1)
            c.col.addLayout(head)
            c.col.addWidget(DspBar(nam_setup.LOADS[key] / nam_setup.LIMIT,
                                   t(f"até {ROOM[key]}% para outros efeitos", f"up to {ROOM[key]}% for other effects")))
            c.col.addWidget(label(text, "optionText", wrap=True))
            self.group.addButton(radio)
            self.options[key] = radio
            cv.addWidget(c)
        self.options["full"].setChecked(True)
        self.group.buttonClicked.connect(self._changed)
        cv.addWidget(label(t("O som do NAM é o mesmo nas duas. A escolha vale para o NAM LOADER e o NAM LITE, e você pode trocar depois.",
                             "NAM sounds the same with both. The choice is for NAM LOADER and NAM LITE, and you can change it later."),
                           "muted", wrap=True))
        v.addWidget(card)

        self.warn, wv = frame("warnBox", (16, 14, 16, 14), 10)
        self.warn_title = label("", "h3", wrap=True)
        self.warn_text = label("", "warnText", wrap=True)
        wv.addWidget(self.warn_title)
        wv.addWidget(self.warn_text)
        self.table = QGridLayout()
        self.table.setVerticalSpacing(0)
        self.table.setHorizontalSpacing(0)
        self.table.setColumnStretch(0, 1)
        wv.addLayout(self.table)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.btn_keep = QPushButton()
        self.btn_keep.clicked.connect(self._keep)
        self.btn_again = QPushButton(t("Conferir de novo", "Check again"))
        self.btn_again.clicked.connect(self.read)
        row.addWidget(self.btn_keep)
        row.addWidget(self.btn_again)
        row.addStretch(1)
        wv.addLayout(row)
        v.addWidget(self.warn)
        v.addStretch(1)
        return scroll

    def _write_column(self):
        side, v = frame("sideRight", (20, 20, 20, 20), 14)
        side.setFixedWidth(310)
        v.addWidget(label(t("Gravar na G6", "Write to the G6"), "h2"))
        self.goes = label("", "muted", wrap=True)
        v.addWidget(self.goes)
        self.steps = []
        for title, text in ((t("Conferir os patches", "Check the patches"),
                             t("O PedalForge lê a G6 e vê se todos cabem com a opção escolhida.",
                               "PedalForge reads the G6 and sees whether they all fit with the chosen option.")),
                            (t("Gravar pela USB", "Write over USB"),
                             t("Grava o efeito e lê de volta para conferir.", "Writes the effect and reads it back to check it.")),
                            (t("Desligar e ligar a G6", "Turn the G6 off and on"),
                             t("A opção nova só vale depois disso.", "The new option only counts after that."))):
            row = QHBoxLayout()
            row.setSpacing(12)
            badge = label("", "stepBadge")
            badge.setFixedSize(28, 28)
            badge.setAlignment(Qt.AlignCenter)
            row.addWidget(badge, 0, Qt.AlignTop)
            col = QVBoxLayout()
            col.setSpacing(2)
            col.addWidget(label(title, "h3"))
            col.addWidget(label(text, "stepText", wrap=True))
            row.addLayout(col, 1)
            v.addLayout(row)
            self.steps.append(badge)
        self.btn_write = QPushButton(t("Gravar na G6", "Write to the G6"))
        self.btn_write.setObjectName("primary")
        self.btn_write.setMinimumHeight(44)
        self.btn_write.clicked.connect(self._ask_write)
        v.addWidget(self.btn_write)
        self.progress = QProgressBar()
        self.progress.setObjectName("flashBar")
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        v.addWidget(self.progress)
        self.note = label("", "muted", wrap=True)
        v.addWidget(self.note)
        self.btn_cancel = QPushButton(t("Cancelar", "Cancel"))
        self.btn_cancel.clicked.connect(self._cancel)
        v.addWidget(self.btn_cancel)
        v.addStretch(1)
        link = label(f'<a href="#" style="color:{theme.TEXT3}; text-decoration:none">{t("Ver registro", "View log")}</a>')
        link.linkActivated.connect(lambda _: self.log.setVisible(not self.log.isVisible()))
        v.addWidget(link)
        self.log = QPlainTextEdit()
        self.log.setObjectName("log")
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(180)
        self.log.hide()
        v.addWidget(self.log)
        return side

    # ------------------------------------------------------------ what is chosen
    @property
    def keys(self):
        return [k for k, b in self.effects.items() if b.isChecked()]

    @property
    def option(self):
        return next(k for k, b in self.options.items() if b.isChecked())

    def _changed(self, *_):
        self.chosen = True
        if self.phase in ("done", "error"):
            self.phase = "ready" if self.state else "lost"
        if self.state:
            self.problem = ""
        self._update()

    def _keep(self):
        self.options[self.state.option].setChecked(True)
        self._changed()

    def _follow_pedal(self):
        """The choices show what is on the pedal, until the user picks something else."""
        if self.chosen or not self.state.installed:
            return
        for k, b in self.effects.items():
            b.setChecked(k in self.state.installed)
        if self.state.option:
            self.options[self.state.option].setChecked(True)

    # ------------------------------------------------------------ reading the pedal
    def refresh(self):
        """Called when the page is shown."""
        if self.phase in ("unread", "lost"):
            self.read()

    def _run(self, fn, done, failed):
        """fn(task, port) in a thread, with the pedal's port open."""
        task = Task(None, self)

        def run():
            with zoom_usb.MidiPort("G6") as port:
                return fn(task, port)
        task.fn = run
        task.message.connect(self._log)
        task.progress.connect(self._progress)
        task.done.connect(lambda r: (self.tasks.remove(task), done(r)))
        task.failed.connect(lambda e: (self.tasks.remove(task), failed(e)))
        self.tasks.append(task)
        task.start()

    def read(self):
        if self.phase in ("reading", "writing"):
            return
        self.phase, self.problem = "reading", ""
        self.progress.setRange(0, 0)
        self._update()
        self._run(lambda task, port: nam_setup.read_state(port, task.progress.emit), self._was_read, self._not_read)

    def _was_read(self, state):
        self.state, self.phase = state, "ready"
        self._follow_pedal()
        self._found(state)
        self._update()

    def _not_read(self, error):
        self.state, self.phase = None, "lost"
        self.problem = self._explain(error)
        self._log(f"{type(error).__name__}: {error}")
        self._found(None)
        self._update()

    def _found(self, state):
        if self.win.cfg.get("pedal") == "g6":
            self.win.set_found(state and device.Found(state.port, device.G6_MODEL, state.version, "g6"))

    # ------------------------------------------------------------ writing
    def _ask_write(self):
        out = [NAMES[k] for k in self.state.installed if k not in self.keys]
        text = t(f"Gravar na G6: {self._choice()}?", f"Write to the G6: {self._choice()}?")
        if out:
            text += t(f"\n\nSai da G6: {both(out)}.", f"\n\nComes off the G6: {both(out)}.")
        text += t("\n\nNão desconecte nem desligue a G6 durante a gravação. Antes de gravar, o PedalForge guarda uma cópia de segurança "
                  "da G6 no computador; a primeira leva uns 2 minutos.",
                  "\n\nDo not unplug the G6 or turn it off while writing. Before writing, PedalForge keeps a backup of the G6 on the "
                  "computer; the first one takes about 2 minutes.")
        box = QMessageBox(QMessageBox.Question, t("Gravar na G6", "Write to the G6"), text, parent=self)
        go = box.addButton(t("Gravar", "Write"), QMessageBox.AcceptRole)
        box.addButton(t("Cancelar", "Cancel"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is go:
            self.write()

    def write(self):
        keys, option, backups = self.keys, self.option, settings.backups(self.win.cfg)
        self.flashing, self.cancel_flag, self.phase, self.problem, self.stage = True, False, "writing", "", "check"
        self.win.set_busy(True)
        self.lines = [time.strftime("%d/%m/%Y %H:%M:%S"), f"G6: {self._choice()}"]
        self.progress.setRange(0, 0)
        self._update()
        self._run(lambda task, port: nam_setup.install(port, keys, option, backups, self.stage_changed.emit, task.progress.emit,
                                                       task.message.emit, lambda: self.cancel_flag),
                  self._written, self._not_written)

    def _stage(self, name):
        self.stage = name
        self.progress.setRange(0, 0)
        self._update()

    def _cancel(self):
        self.cancel_flag = True
        self.btn_cancel.setEnabled(False)

    def _end(self, result):
        self.flashing = False
        self.win.set_busy(False)
        try:
            settings.LOGS.mkdir(parents=True, exist_ok=True)
            (settings.LOGS / "ultima_gravacao.txt").write_text("\n".join([*self.lines, "", result]), encoding="utf-8")
        except OSError:
            pass

    def _written(self, state):
        self.state, self.phase, self.chosen = state, "done", False
        self._end("ok")
        self._update()

    def _not_written(self, error):
        self._log(f"{type(error).__name__}: {error}")
        self._end(f"ERRO {error}")
        if isinstance(error, nam_setup.Cancelled):
            self.phase = "ready"
        elif isinstance(error, nam_setup.Blocked) and error.why in ("fit", "used"):
            self.phase = "ready"                     # the patches changed since the page read them
            self.read()
            return
        else:
            self.phase, self.problem = "error", self._explain(error)
            if self.stage == "write":                # what is on the pedal now is not known
                self.state = None
        self._update()

    def _explain(self, e):
        if isinstance(e, nam_setup.Blocked) and e.why == "firmware":
            return t(f"A G6 está com o firmware {e.detail}. O NAM só foi feito para o {g6_write.FIRMWARE}.",
                     f"The G6 has firmware {e.detail}. NAM was made only for {g6_write.FIRMWARE}.")
        if isinstance(e, nam_setup.Blocked) and e.why == "active":
            return t(f"O patch aberto na G6 ({e.detail}) usa o NAM. Escolha nela um patch sem NAM e grave de novo. Nada foi gravado.",
                     f"The patch open on the G6 ({e.detail}) uses NAM. Choose a patch without NAM on it and write again. Nothing was "
                     "written.")
        if self.phase == "writing" and self.stage == "write":
            if isinstance(e, g6_write.Unchecked):
                return t("O efeito foi gravado e conferido, mas a G6 não respondeu depois. Espere um minuto, desligue e ligue a G6 e "
                         f"clique em Tentar de novo. Detalhe: {e}",
                         "The effect was written and checked, but the G6 did not answer afterwards. Wait a minute, turn the G6 off and "
                         f"on and click Try again. Detail: {e}")
            if isinstance(e, g6_write.Unresolved) or not isinstance(e, g6_write.G6Error):
                return t("A gravação parou no meio. Espere um minuto, desligue e ligue a G6 e clique em Tentar de novo. "
                         f"Detalhe: {e}", f"Writing stopped half way. Wait a minute, turn the G6 off and on and click Try again. "
                         f"Detail: {e}")
            return t(f"A gravação não terminou. Detalhe: {e}", f"Writing did not finish. Detail: {e}")
        nothing = t(" Nada foi gravado.", " Nothing was written.") if self.phase == "writing" else ""
        if isinstance(e, zoom_usb.FlashError):
            return t("Não achei a G6 na USB. Confira o cabo e feche o Guitar Lab.",
                     "The G6 was not found on USB. Check the cable and close Guitar Lab.") + nothing
        return t(f"Não consegui ler a G6. Detalhe: {e}.", f"The G6 could not be read. Detail: {e}.") + nothing

    # ------------------------------------------------------------ showing it
    def _log(self, text):
        if text:
            self.log.appendPlainText(text)
            if self.flashing:
                self.lines.append(text)

    def _progress(self, done, total):
        self.progress.setRange(0, total)
        self.progress.setValue(done)

    def _choice(self):
        return t(f"{both([NAMES[k] for k in self.keys])}, em {SHOWN[self.option]}%",
                 f"{both([NAMES[k] for k in self.keys])}, at {SHOWN[self.option]}%")

    def _installed_text(self):
        s = self.state
        if s is None:
            return t("lendo...", "reading...") if self.phase in ("reading", "unread") else t("não sei ainda.", "not known yet.")
        if not s.installed:
            return t("sem NAM.", "no NAM.")
        if s.option:
            names = both([NAMES[k] for k in s.installed])
            return t(f"{names}, em {SHOWN[s.option]}%.", f"{names}, at {SHOWN[s.option]}%.")
        return both([t(f"{NAMES[k]} em {nam_setup.percent(v)}%", f"{NAMES[k]} at {nam_setup.percent(v)}%")
                     for k, v in s.installed.items()]) + "."

    def _update(self):
        keys, option, s = self.keys, self.option, self.state
        busy = self.phase in ("reading", "writing")
        strong = f'<span style="color:{theme.TEXT}; font-weight:600">'
        now = t(f"Na sua G6 agora: {strong}{self._installed_text()}</span>", f"On your G6 now: {strong}{self._installed_text()}</span>")
        self.now.setText(now)
        self.btn_read.setVisible(s is None and not busy)
        goes = self._choice() if keys else t("nada ainda", "nothing yet")
        text = t(f"Vai na G6: {strong}{goes}</span>", f"Goes on the G6: {strong}{goes}</span>")
        out = [NAMES[k] for k in (s.installed if s else ()) if k not in keys]
        if keys and out:
            text += t(f"<br>Sai da G6: {strong}{both(out)}</span>", f"<br>Comes off the G6: {strong}{both(out)}</span>")
        self.goes.setText(text)

        bad = nam_setup.misfits(s, option, keys) if s and keys and self.phase != "done" else []
        used = nam_setup.left_out(s, keys) if s and keys else {}
        self._fill_warning(bad)
        why = ""
        if self.phase == "reading":
            why = t("Lendo a G6...", "Reading the G6...")
        elif self.phase == "writing":
            why = {"check": t("Conferindo os patches...", "Checking the patches..."),
                   "backup": t("Fazendo a cópia de segurança da G6. A primeira leva uns 2 minutos.",
                               "Backing up the G6. The first one takes about 2 minutes."),
                   "write": t("Gravando. Não desconecte nem desligue a G6.", "Writing. Do not unplug the G6 or turn it off.")}[self.stage]
        elif self.phase == "done":
            why = t("Gravado e conferido. Agora desligue e ligue a G6.", "Written and checked. Now turn the G6 off and on.")
        elif self.problem:
            why = self.problem
        elif not keys:
            why = t("Escolha pelo menos um efeito.", "Choose at least one effect.")
        elif bad:
            why = t("Primeiro resolva o patch que não cabe.", "First sort out the patch that does not fit.") if len(bad) == 1 else \
                t(f"Primeiro resolva os {len(bad)} patches que não cabem.", f"First sort out the {len(bad)} patches that do not fit.")
        elif used:
            why = " ".join(t(f"O {NAMES[k]} está em uso nos patches: {patch_numbers(ns)}. Marque de novo ou tire desses patches.",
                             f"{NAMES[k]} is used by patches: {patch_numbers(ns)}. Tick it again or take it out of them.")
                           for k, ns in used.items())
        elif s and s.is_done(keys, option):
            why = t("A sua G6 já está assim.", "Your G6 is already like this.")
        self.note.setText(why)
        restyle(self.note, "error" if self.problem and not busy else "ok" if self.phase == "done" else "muted")
        self.note.setVisible(bool(why))
        can = s is not None and not busy and self.phase != "done" and keys and not bad and not used and not s.is_done(keys, option)
        self.btn_write.setEnabled(bool(can))
        self.progress.setVisible(busy)
        self.btn_cancel.setVisible(self.phase == "writing" and self.stage != "write")
        self.btn_cancel.setEnabled(not self.cancel_flag)
        for b in (*self.effects.values(), *self.options.values()):
            b.setEnabled(self.phase != "writing")
        self.btn_again.setEnabled(not busy)
        step = 2 if self.phase == "done" else STAGES[self.stage] if self.phase == "writing" else 0
        for i, badge in enumerate(self.steps):
            badge.setText("✓" if i < step else str(i + 1))
            restyle(badge, "stepBadgeOn" if i == step else "stepBadge")

    def _fill_warning(self, bad):
        self.warn.setVisible(bool(bad))
        while self.table.count():
            self.table.takeAt(0).widget().deleteLater()
        if not bad:
            return
        option, was = SHOWN[self.option], self.state.option
        n = len(bad)
        self.warn_title.setText(
            t(f"1 patch não cabe com o NAM em {option}%", f"1 patch does not fit with NAM at {option}%") if n == 1 else
            t(f"{n} patches não cabem com o NAM em {option}%", f"{n} patches do not fit with NAM at {option}%"))
        back = was is not None and was != self.option and not nam_setup.misfits(self.state, was, self.keys)
        text = t("Ele passaria do limite de DSP da G6. Tire um efeito desse patch", "It would go past the G6's DSP limit. Take an effect out of it") \
            if n == 1 else t("Eles passariam do limite de DSP da G6. Tire um efeito desses patches",
                             "They would go past the G6's DSP limit. Take an effect out of them")
        self.warn_text.setText(text + (t(f" ou continue com {SHOWN[was]}%.", f" or stay with {SHOWN[was]}%.") if back else "."))
        self.btn_keep.setVisible(back)
        if back:
            self.btn_keep.setText(t(f"Continuar com {SHOWN[was]}%", f"Stay with {SHOWN[was]}%"))

        def cell(row, col, text, name):
            w = label(text, name)
            w.setProperty("line", row > 0)
            w.setTextFormat(Qt.PlainText)            # a patch name is not HTML
            if col:
                w.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table.addWidget(w, row, col)
        head = t(f"Com {SHOWN[was]}%", f"At {SHOWN[was]}%") if was else t("Agora", "Now")
        for col, text in enumerate((t("Patch", "Patch"), head, t(f"Com {option}%", f"At {option}%"))):
            cell(0, col, text, "warnHead")
        for row, m in enumerate(bad, 1):
            cell(row, 0, f"{m.n:03d} ({m.name})", "warnCell")
            cell(row, 1, "?" if m.before is None else f"{m.before}%", "warnCell")
            cell(row, 2, t("não sei", "not known") if m.after is None else f"{m.after}%", "warnBad")
