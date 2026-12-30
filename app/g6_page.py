"""Firmware page of the Zoom G6, as in the approved mockup: NAM LOADER and NAM LITE, and the captures they play. Once an effect is
on the pedal, the choice of effect and of the DSP use they declare stays behind the gear.

Nothing is flashed as on the G3 and the G5: the effects are files put on the pedal over USB (g6/nam_setup.py does the work).
The pedal is read when the page opens, to say what is on it and which stored patches would not fit with the other option."""
import html
import math
import sys
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEventLoop, QPointF, QRectF, QRegularExpression, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QRegularExpressionValidator
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton, QRadioButton, QScrollArea, QVBoxLayout, QWidget)

from . import device, settings, theme                         # device puts loader/ on sys.path
from .firmware import FirmwarePage, frame, label, powered_by_t3k, repolish, restyle, set_t3k_credit, t3k_button, t3k_credit_label
from .i18n import t
from .widgets import Task

G6_DIR = str(Path(__file__).resolve().parent.parent / "g6")
sys.path.insert(0, G6_DIR)
import nam_file                                               # noqa: E402
import nam_setup                                              # noqa: E402
import g6_write                                               # noqa: E402
import g6_catalogue                                           # noqa: E402, F401  (these four and ptcf: for g6_editor.py, g6_live.py)
import g6_chain                                               # noqa: E402, F401
import g6_control                                             # noqa: E402, F401
import g6_patch                                               # noqa: E402, F401
import ptcf                                                   # noqa: E402, F401
import zoom_usb                                               # noqa: E402
while G6_DIR in sys.path:                                     # its build_nam.py must not hide the G3's (loader/core.py)
    sys.path.remove(G6_DIR)

NAMES = {key: name for key, (_, _, name) in nam_setup.EFFECTS.items()}
SHOWN = {key: nam_setup.percent(load) for key, load in nam_setup.LOADS.items()}        # {"full": 48, "small": 36}
ROOM = {key: int(100 * (nam_setup.LIMIT - load) / nam_setup.LIMIT) for key, load in nam_setup.LOADS.items()}
STAGES = {"check": 0, "backup": 0, "write": 1}
NAME_LEN, ON_SCREEN = 16, 8                                   # letters of a capture's name: in the file, on the pedal's screen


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


def gear_icon(colour):
    pix = QPixmap(44, 44)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(22, 22)
    p.setPen(QPen(QColor(colour), 3.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    path = QPainterPath()
    for k in range(8):
        for at, r in ((-0.36, 13), (-0.2, 18), (0.2, 18), (0.36, 13)):
            a = (k + at) * math.pi / 4
            point = QPointF(r * math.cos(a), r * math.sin(a))
            path.lineTo(point) if path.elementCount() else path.moveTo(point)
    path.closeSubpath()
    p.drawPath(path)
    p.drawEllipse(QPointF(0, 0), 5.5, 5.5)
    p.end()
    return QIcon(pix)


def short_name(text):
    """A name the capture's file takes: plain letters, without accents."""
    plain = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    return "".join(c for c in plain if c.isprintable()).strip()[:NAME_LEN].strip()


def patch_list(patches, most=6):
    names = [f"{p.n:03d} ({p.name})" for p in patches]
    more = len(names) - most
    return ", ".join(names[:most]) + (t(f" e mais {more}", f" and {more} more") if more > 0 else "")


@dataclass
class Capture:
    """A capture on the page: one on the pedal (old: its file), one to put there, or both."""
    n: int
    name: str
    old: bytes | None = None
    old_name: str | None = None                                # None: not on the pedal, or damaged there
    weights: object = None                                     # of the file chosen on the computer
    path: str = ""
    out: bool = False

    @property
    def status(self):
        """"new", "out", "swap", "name", "bad" (damaged on the pedal) or "same"."""
        if self.old is None:
            return "new"
        if self.out:
            return "out"
        if self.weights is not None:
            return "swap"
        if self.old_name is None:
            return "bad"
        return "same" if self.name.strip() == self.old_name else "name"

    @property
    def changes(self):
        return self.status not in ("same", "bad")

    def file(self):
        """What goes on the pedal; None: nothing, it comes off."""
        if self.out:
            return None
        return nam_file.pack(self.name, self.weights if self.weights is not None else nam_file.parse(self.old)[1])


class CaptureRow(QFrame):
    """A row of the table: Model number, name, what will happen and the buttons."""
    WIDTHS = (40, 0, 104, 156)

    def __init__(self, page, cap):
        super().__init__()
        self.page, self.cap = page, cap
        self.setObjectName("capRow")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 10, 0, 10)
        row.setSpacing(12)
        n = label(str(cap.n), "irPos")
        n.setFixedWidth(self.WIDTHS[0])
        row.addWidget(n)
        col = QVBoxLayout()
        col.setSpacing(4)
        self.name = QLineEdit(cap.name)
        self.name.setObjectName("capName")
        self.name.setMinimumSize(100, 36)
        self.name.setMaxLength(NAME_LEN)
        self.name.setValidator(QRegularExpressionValidator(QRegularExpression("[ -~]*"), self.name))
        self.name.setAccessibleName(t(f"Nome da captura {cap.n}", f"Name of capture {cap.n}"))
        self.name.textEdited.connect(self._typed)
        col.addWidget(self.name)
        self.screen = label("", "tiny", wrap=True)
        self.screen.setTextFormat(Qt.RichText)
        col.addWidget(self.screen)
        self.credit = t3k_credit_label()
        set_t3k_credit(self.credit, cap.path)
        col.addWidget(self.credit)
        row.addLayout(col, 1)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addStretch(1)
        self.status = label("", "h3")
        self.detail = label("", "tiny", wrap=True)
        self.detail.setTextFormat(Qt.PlainText)
        self.status.setFixedWidth(self.WIDTHS[2])
        self.detail.setFixedWidth(self.WIDTHS[2])
        col.addWidget(self.status)
        col.addWidget(self.detail)
        col.addStretch(1)
        row.addLayout(col)
        buttons = QWidget()
        buttons.setFixedWidth(self.WIDTHS[3])
        h = QHBoxLayout(buttons)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        h.addStretch(1)
        self.btn_swap = QPushButton(t("Trocar", "Replace"))
        self.btn_swap.setAccessibleName(t(f"Trocar a captura {cap.n}", f"Replace capture {cap.n}"))
        self.btn_swap.clicked.connect(lambda: page.swap(cap))
        self.btn_out = QPushButton(t("Tirar", "Remove"))
        self.btn_out.setObjectName("danger")
        self.btn_out.setAccessibleName(t(f"Tirar a captura {cap.n}", f"Remove capture {cap.n}"))
        self.btn_out.clicked.connect(lambda: page.take_out(cap))
        self.btn_keep = QPushButton(t("Manter", "Keep"))
        self.btn_keep.setAccessibleName(t(f"Manter a captura {cap.n}", f"Keep capture {cap.n}"))
        self.btn_keep.clicked.connect(lambda: page.keep(cap))
        for b in (self.btn_swap, self.btn_out, self.btn_keep):
            h.addWidget(b)
        row.addWidget(buttons)
        self.fill(True)

    def _typed(self, text):
        self.cap.name = text
        self.page._changed()

    def fill(self, enabled):
        c, status = self.cap, self.cap.status
        shown = html.escape(c.name.strip()[:ON_SCREEN].rstrip()) or "---"
        self.screen.setText(t("Na tela da G6: ", "On the G6's screen: ")
                            + f'<span style="color:#7ff0b0; font-family:Consolas,monospace">{shown}</span>')
        text, colour = {"new": (t("Vai entrar", "Goes in"), theme.ACCENT), "out": (t("Vai sair", "Comes off"), "#ff9a8c"),
                        "swap": (t("Vai trocar", "Is replaced"), theme.ACCENT), "name": (t("Nome novo", "New name"), theme.ACCENT),
                        "bad": (t("Danificada", "Damaged"), "#ff9a8c"), "same": (t("Na G6", "On the G6"), "#7fe0a3")}[status]
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {colour};")
        detail = Path(c.path).name if c.path and not c.out else t(f"Era {c.old_name}", f"Was {c.old_name}") if status == "name" else ""
        self.detail.setText(detail if len(detail) <= 44 else detail[:28] + "..." + detail[-13:])
        self.detail.setToolTip(detail)
        self.detail.setVisible(bool(detail))
        self.name.setEnabled(enabled and status not in ("out", "bad"))
        self.btn_swap.setVisible(not c.out)
        self.btn_out.setVisible(not c.out)
        self.btn_keep.setVisible(c.out)
        for b in (self.btn_swap, self.btn_out, self.btn_keep):
            b.setEnabled(enabled)


class G6Page(QWidget):
    stage_changed = Signal(str)
    changed = Signal()                       # the state, the phase or the progress: the Patches page shows them too

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        self.state = None                    # nam_setup.State, once read
        self.phase = "unread"                # unread | reading | lost | ready | writing | done | error
        self.flashing = False                # as in FirmwarePage: the window does not close or change page meanwhile
        self.stage = None                    # key of STAGES, while writing
        self.cancel_flag = False
        self.closing = False
        self.chosen = False                  # the user changed something: a new reading does not change it back
        self.answers = False                 # the last error: the pedal answers, but could not be written as it was
        self.problem = ""                    # why the last reading or writing did not work
        self.tasks = []
        self.caps, self.rows, self.refused = [], [], ""
        self.folder = ""                     # where the last capture was picked
        self.setAcceptDrops(True)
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
        b = QPushButton(t("NAM\nO efeito e as capturas", "NAM\nThe effect and the captures"))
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
                            t("O NAM entra na lista de amps da G6. Cada captura é um som, e você escolhe pelo número no botão Model.",
                              "NAM goes into the G6's list of amps. Each capture is a sound, and you choose it by its number on the "
                              "Model knob."),
                            badge="Beta")

        card, cv = frame("card", (16, 14, 16, 14), 14)
        row = QHBoxLayout()
        row.setSpacing(12)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.now, self.now_text = label("", "h3", wrap=True), label("", "muted", wrap=True)
        col.addWidget(self.now)
        col.addWidget(self.now_text)
        row.addLayout(col, 1)
        self.btn_read = QPushButton(t("Tentar de novo", "Try again"))
        self.btn_read.clicked.connect(self.read_again)
        row.addWidget(self.btn_read, 0, Qt.AlignVCenter)
        self.gear = QPushButton()
        self.gear.setObjectName("gear")
        self.gear.setCheckable(True)
        self.gear.setFixedSize(44, 44)
        self.gear.setIconSize(QSize(22, 22))
        self.gear.setToolTip(t("Configurar o NAM", "Set up NAM"))
        self.gear.setAccessibleName(t("Configurar o NAM", "Set up NAM"))
        self.gear.clicked.connect(self._update)
        row.addWidget(self.gear, 0, Qt.AlignVCenter)
        cv.addLayout(row)
        self.config = QFrame()
        self.config.setObjectName("capRow")                   # a line on top
        cv.addWidget(self.config)
        v.addWidget(card)

        cv = QVBoxLayout(self.config)
        cv.setContentsMargins(0, 14, 0, 0)
        cv.setSpacing(10)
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
        cv.addWidget(label(t("O som do NAM é o mesmo nas duas.", "NAM sounds the same with both."),
                           "muted", wrap=True))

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
        self.btn_again.clicked.connect(self.read_again)
        row.addWidget(self.btn_keep)
        row.addWidget(self.btn_again)
        row.addStretch(1)
        wv.addLayout(row)
        v.addWidget(self.warn)
        self._captures(v)
        v.addStretch(1)
        return scroll

    def _captures(self, v):
        card, cv = frame("card", (16, 14, 16, 14), 10)
        cv.addWidget(label(t("Adicionar captura", "Add a capture"), "h3"))
        self.btn_pick = QPushButton(t("Escolher arquivos .nam...", "Choose .nam files..."))
        self.btn_pick.setObjectName("primary")
        self.btn_pick.clicked.connect(self._pick)
        self.btn_t3k = t3k_button(t("Procurar no TONE3000", "Browse TONE3000"),
                                  t("Escolha uma captura NAM no TONE3000 (abre no navegador, com a sua conta de lá); o PedalForge "
                                    "baixa a versão A2 Lite, a que a pedaleira roda",
                                    "Pick a NAM capture on TONE3000 (opens in the browser, with your account there); PedalForge "
                                    "downloads the A2 Lite version, the one the pedal runs"))
        self.btn_t3k.clicked.connect(lambda: self.win.firmware_page.t3k_nam(then=lambda path: self.add([path])))
        self.btn_library = QPushButton(t("Baixados", "Downloaded"))
        self.btn_library.setToolTip(t("As capturas que você já baixou do TONE3000", "The captures you already downloaded from TONE3000"))
        self.btn_library.clicked.connect(lambda: self.add(self.win.firmware_page.t3k_downloaded((".nam",))))
        row = QHBoxLayout()
        row.setSpacing(8)
        for b in (self.btn_pick, self.btn_t3k, self.btn_library):
            row.addWidget(b)
        row.addStretch(1)
        cv.addLayout(row)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(label(t("Só capturas A2 Lite. Você também pode arrastar os arquivos para esta página.",
                             "Only A2 Lite captures. You can also drop the files on this page."), "muted", wrap=True), 1)
        row.addWidget(powered_by_t3k())
        cv.addLayout(row)
        v.addWidget(card)

        self.refused_box, rv = frame("dangerBox", (16, 12, 16, 12), 14, horizontal=True)
        self.refused_text = label("", "dangerText", wrap=True)
        self.refused_text.setTextFormat(Qt.PlainText)
        rv.addWidget(self.refused_text, 1)
        close = QPushButton(t("Fechar", "Close"))
        close.clicked.connect(lambda: self._refuse(""))
        rv.addWidget(close, 0, Qt.AlignVCenter)
        v.addWidget(self.refused_box)

        self.caps_card, cv = frame("card", (16, 14, 16, 14), 6)
        row = QHBoxLayout()
        self.count, self.room = label("", "h3"), label("", "muted")
        row.addWidget(self.count, 1)
        row.addWidget(self.room)
        cv.addLayout(row)
        self.empty = label(t("Nenhuma ainda. Sem captura, o NAM fica com o som seco.",
                             "None yet. Without a capture, NAM leaves the sound dry."), "muted", wrap=True)
        cv.addWidget(self.empty)
        self.head = QWidget()
        row = QHBoxLayout(self.head)
        row.setContentsMargins(0, 6, 0, 0)
        row.setSpacing(12)
        for text, width in zip(("Model", t("Nome", "Name"), t("Situação", "Status"), t("Mudar", "Change")), CaptureRow.WIDTHS):
            w = label(text, "tiny")
            if width:
                w.setFixedWidth(width)
            row.addWidget(w, 0 if width else 1)
        w.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        cv.addWidget(self.head)
        self.table_caps = QVBoxLayout()
        self.table_caps.setSpacing(0)
        cv.addLayout(self.table_caps)
        self.caps_note = label(t("O patch guarda o número, não o nome. Para mudar o som sem mexer nos patches, use Trocar: a captura nova "
                                 "fica com o mesmo número.",
                                 "The patch keeps the number, not the name. To change the sound without touching the patches, use "
                                 "Replace: the new capture keeps the same number."), "muted", wrap=True)
        cv.addWidget(self.caps_note)
        v.addWidget(self.caps_card)
        self.in_use = QVBoxLayout()
        self.in_use.setSpacing(14)
        v.addLayout(self.in_use)

    def _write_column(self):
        side, v = frame("sideRight", (20, 20, 20, 20), 14)
        side.setFixedWidth(310)
        v.addWidget(label(t("Gravar na G6", "Write to the G6"), "h2"))
        self.goes = label("", "muted", wrap=True)
        v.addWidget(self.goes)
        self.steps = []
        for title, text in ((t("Conferir a G6", "Check the G6"),
                             t("O PedalForge vê se tudo cabe e guarda uma cópia de segurança.",
                               "PedalForge sees whether everything fits and keeps a backup.")),
                            (t("Gravar pela USB", "Write over USB"),
                             t("Grava só o que mudou e lê de volta para conferir.",
                               "Writes only what changed and reads it back to check it.")),
                            (t("Desligar e ligar a G6", "Turn the G6 off and on"),
                             t("As mudanças só valem depois disso.", "The changes only count after that."))):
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

    # ------------------------------------------------------------ the captures
    def _sync(self):
        """The rows show the pedal's captures, with what the user changed and is not on the pedal yet. A writing that stopped half
        way may have put some of it there, or have taken off a file without putting the new one."""
        pending, self.caps, moved = [c for c in self.caps if c.changes], [], []
        for n, data in sorted(self.state.captures.items()):
            try:
                name = nam_file.parse(data)[0].strip()
            except nam_file.NamFileError:
                name = None
            self.caps.append(Capture(n, name or "", data, name))
        there = {c.n: c for c in self.caps}
        for c in pending:
            if c.n in there:
                if not c.out and c.name.strip() and self.state.captures[c.n] == c.file():
                    continue                                  # it got there
                if c.old is None:
                    moved.append(c)
                    continue
                now = there[c.n]
                now.name, now.weights, now.path, now.out = c.name, c.weights, c.path, c.out
            elif not c.out:
                if c.old is not None:                         # its old file is gone: it goes in as a new one, same number
                    c.weights = c.weights if c.weights is not None else nam_file.parse(c.old)[1]
                    c.old = c.old_name = None
                self.caps.append(c)
        lost = []
        for c in moved:                                       # only now are all the numbers in use known
            c.n = self._free_number()
            (self.caps if c.n else lost).append(c)
        if lost:
            self.refused = self._no_room([c.name for c in lost])
        self._fill_rows()

    def _free_number(self):
        used = {c.n for c in self.caps}
        return next((n for n in range(1, nam_file.MAX_SLOT + 1) if n not in used), None)

    def _fill_rows(self):
        self.caps.sort(key=lambda c: c.n)
        for row in self.rows:
            self.table_caps.removeWidget(row)
            row.hide()
            row.deleteLater()
        self.rows = [CaptureRow(self, c) for c in self.caps]
        for row in self.rows:
            self.table_caps.addWidget(row)

    def _read_nam(self, path):
        """(weights, name). ValueError when it is not an A2 Lite capture."""
        import build_nam                                      # the G3's
        weights, meta = build_nam.read_capture(path)
        name = short_name(meta.get("name") or "") or short_name(Path(path).stem) or "NAM"
        nam_file.pack(name, weights)
        return weights, name

    def _why_not(self, path, e):
        name = Path(path).name
        if "not an A2 Lite capture" in str(e):
            return t(f"{name} não entrou. Ela não é A2 Lite, e as outras são grandes demais para a G6.",
                     f"{name} did not go in. It is not A2 Lite, and the others are too big for the G6.")
        return t(f"{name} não entrou. O PedalForge não conseguiu ler esse arquivo como captura NAM.",
                 f"{name} did not go in. PedalForge could not read that file as a NAM capture.")

    def _no_room(self, names):
        return t(f"Não cabem mais capturas na G6. Ficou de fora: {', '.join(names)}.",
                 f"No more captures fit on the G6. Left out: {', '.join(names)}.")

    def _refuse(self, text):
        self.refused = text
        self._update()

    @property
    def can_edit(self):
        return self.state is not None and self.phase not in ("reading", "writing")

    def add(self, paths):
        if not self.can_edit or not paths:
            return
        wrong, full = [], []
        for path in paths:
            try:
                weights, name = self._read_nam(path)
            except (ValueError, OSError) as e:
                wrong.append(self._why_not(path, e))
                continue
            n = self._free_number()
            if n is None or self._room() < 1:
                full.append(Path(path).name)
                continue
            self.caps.append(Capture(n, name, weights=weights, path=str(path)))
        if full:
            wrong.append(self._no_room(full))
        self.refused = "\n".join(wrong)
        self._fill_rows()
        self._changed()

    def _files(self, several):
        """The files the user picks. Tests replace this."""
        title, kinds = t("Escolher captura NAM", "Choose NAM capture"), t("Capturas NAM (*.nam)", "NAM captures (*.nam)")
        if several:
            paths = QFileDialog.getOpenFileNames(self, title, self.folder, kinds)[0]
        else:
            paths = [p for p in [QFileDialog.getOpenFileName(self, title, self.folder, kinds)[0]] if p]
        if paths:
            self.folder = str(Path(paths[0]).parent)
        return paths

    def _pick(self):
        self.add(self._files(True))

    def swap(self, cap):
        """Another capture with the same number: the patches go on pointing to it."""
        paths = self._files(False)
        if not paths:
            return
        try:
            weights, name = self._read_nam(paths[0])
        except (ValueError, OSError) as e:
            self._refuse(self._why_not(paths[0], e))
            return
        cap.weights, cap.name, cap.path, cap.out = weights, name, paths[0], False
        self.refused = ""
        self._fill_rows()
        self._changed()

    def take_out(self, cap):
        if cap.old is None:
            self.caps.remove(cap)
        else:
            cap.out, cap.name, cap.weights, cap.path = True, cap.old_name or "", None, ""
        self._fill_rows()
        self._changed()

    def keep(self, cap):
        cap.out = False
        self._changed()

    def _changes(self):
        """{number: file, or None to remove it}"""
        return {c.n: c.file() for c in self.caps if c.changes}

    def _room(self):
        """How many more captures fit with what is chosen."""
        plan = {c.n: None if c.out else b"" for c in self.caps if c.changes}
        return nam_setup.room_left(self.state, self.keys, self.option, plan)

    def dragEnterEvent(self, e):
        if self.can_edit and any(u.toLocalFile().lower().endswith(".nam") for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.add([f for f in (u.toLocalFile() for u in e.mimeData().urls()) if f.lower().endswith(".nam")])
        e.acceptProposedAction()

    # ------------------------------------------------------------ reading the pedal
    @property
    def port_free(self):
        """The Patches page may connect. After an error only if the pedal was refused, not when it stopped answering."""
        return self.phase == "ready" or self.phase == "error" and self.state is not None and self.answers

    def refresh(self):
        """Called when the page is shown."""
        if self.phase in ("unread", "lost"):
            self.read()

    def _run(self, fn, done, failed):
        """fn(task, connect) in a thread. connect() opens the pedal's port, for a "with"."""
        def connect():
            if not self.win.g6_live.stop():                  # the Patches page's live connection
                raise nam_setup.Blocked("busy", "USB")
            return zoom_usb.MidiPort("G6")
        task = Task(None, self)
        task.fn = lambda: fn(task, connect)
        task.message.connect(self._log)
        task.progress.connect(self._progress)
        task.done.connect(lambda r: (self.tasks.remove(task), done(r)))
        task.failed.connect(lambda e: (self.tasks.remove(task), failed(e)))
        self.tasks.append(task)
        task.start()

    def read_again(self):
        """Asked by the user. Reading goes through PC Mode, and the pedal may then load the stored patch again."""
        if self.win.g6_patches.leave(t("Ao ler a G6 de novo", "When the G6 is read again")):
            self.read()

    def read(self):
        if self.phase in ("reading", "writing"):
            return
        self.phase, self.problem = "reading", ""
        self.progress.setRange(0, 0)
        self._update()

        def fn(task, connect):
            def progress(done, total):
                if self.closing:
                    raise nam_setup.Cancelled("closing")
                task.progress.emit(done, total)
            with connect() as port:
                return nam_setup.read_state(port, progress)
        self._run(fn, self._was_read, self._not_read)

    def patches_stored(self, patches):
        """The Patches page stored these ({number: bytes})."""
        for n, data in patches.items():
            self.state.put(n, data)
        self._update()

    def stop_reading(self, limit=10):
        """Before the window closes: a reading cut in the middle leaves the pedal in PC Mode, maybe with a file open, and the next
        program to open one hangs it."""
        self.closing = True
        end = time.monotonic() + limit
        while self.tasks and time.monotonic() < end:
            QCoreApplication.processEvents(QEventLoop.ExcludeUserInputEvents, 50)
            time.sleep(0.005)

    def _was_read(self, state):
        self.state, self.phase = state, "ready"
        self._follow_pedal()
        self._sync()
        self._found(state)
        self._update()

    def _not_read(self, error):
        self.state, self.phase = None, "lost"
        self.problem = self._explain(error)
        self._log(f"{type(error).__name__}: {error}")
        self._found(None)
        self._update()

    def gone(self, error):
        """The Patches page's connection dropped."""
        self._not_read(error)
        self.problem = t("A conexão com a G6 caiu. Confira se ela está ligada e com o cabo USB e clique em Tentar de novo.",
                         "The connection to the G6 dropped. Check that it is on and its USB cable is in, and click Try again.")
        self._update()

    def _found(self, state):
        if self.win.cfg.get("pedal") == "g6":
            self.win.set_found(state and device.Found(state.port, device.G6_MODEL, state.version, "g6"))

    # ------------------------------------------------------------ writing
    def _ask_write(self):
        text = t("Gravar na G6?", "Write to the G6?") + "\n\n" + "\n".join(f"{what} {names}" for what, names in self._plan())
        text += t("\n\nNão desconecte nem desligue a G6 durante a gravação. Antes de gravar, o PedalForge guarda uma cópia de segurança "
                  "da G6 no computador; a primeira leva uns 2 minutos.",
                  "\n\nDo not unplug the G6 or turn it off while writing. Before writing, PedalForge keeps a backup of the G6 on the "
                  "computer; the first one takes about 2 minutes.")
        box = QMessageBox(QMessageBox.Question, t("Gravar na G6", "Write to the G6"), text, parent=self)
        go = box.addButton(t("Gravar", "Write"), QMessageBox.AcceptRole)
        box.addButton(t("Cancelar", "Cancel"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is go and self.win.g6_patches.leave(t("Ao gravar o NAM", "When NAM is written")):
            self.write()

    def write(self):
        keys, option, backups = self.keys, self.option, settings.backups(self.win.cfg)
        changes, seen = self._changes(), self.state
        self.flashing, self.cancel_flag, self.phase, self.problem, self.stage = True, False, "writing", "", "check"
        self.win.set_busy(True)
        self.lines = [time.strftime("%d/%m/%Y %H:%M:%S"), f"G6: {self._choice()}", *(f"{what} {names}" for what, names in self._plan())]
        self.progress.setRange(0, 0)
        self._update()
        self._run(lambda task, connect: nam_setup.install(connect, keys, option, backups, self.stage_changed.emit,
                                                          task.progress.emit, task.message.emit, lambda: self.cancel_flag, changes, seen),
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
        self.state, self.phase, self.chosen, self.caps = state, "done", False, []
        self.gear.setChecked(False)
        self._sync()
        self._end("ok")
        self._update()

    def _not_written(self, error):
        self._log(f"{type(error).__name__}: {error}")
        self._end(f"ERRO {error}")
        if isinstance(error, nam_setup.Cancelled):
            self.phase = "ready"
        elif isinstance(error, nam_setup.Blocked) and error.why in ("fit", "used", "room", "captures"):
            self.phase = "ready"                     # the pedal changed since the page read it
            self.read()
            return
        else:
            self.phase, self.problem, self.answers = "error", self._explain(error), isinstance(error, nam_setup.Blocked)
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
                return t("Foi gravado e conferido, mas a G6 não respondeu depois. Espere um minuto, desligue e ligue a G6 e "
                         f"clique em Tentar de novo. Detalhe: {e}",
                         "It was written and checked, but the G6 did not answer afterwards. Wait a minute, turn the G6 off and "
                         f"on and click Try again. Detail: {e}")
            if isinstance(e, g6_write.Unresolved) or not isinstance(e, g6_write.G6Error):
                return t("A gravação parou no meio. Espere um minuto, desligue e ligue a G6 e clique em Tentar de novo. "
                         f"Detalhe: {e}", f"Writing stopped half way. Wait a minute, turn the G6 off and on and click Try again. "
                         f"Detail: {e}")
            return t(f"A gravação não terminou. Detalhe: {e}", f"Writing did not finish. Detail: {e}")
        if isinstance(e, g6_write.Unresolved):
            return t(f"A G6 parou de responder durante a leitura. Espere um minuto, desligue e ligue a G6 e clique em Tentar de novo. "
                     f"Nada foi gravado. Detalhe: {e}", f"The G6 stopped answering while it was being read. Wait a minute, turn the G6 "
                     f"off and on and click Try again. Nothing was written. Detail: {e}")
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
        self.changed.emit()

    def _choice(self):
        return t(f"{both([NAMES[k] for k in self.keys])}, em {SHOWN[self.option]}%",
                 f"{both([NAMES[k] for k in self.keys])}, at {SHOWN[self.option]}%")

    def _dsp_text(self):
        s = self.state
        if s.option:
            return f"{SHOWN[s.option]}%"
        return ", ".join(f"{NAMES[k]} {nam_setup.percent(v)}%" for k, v in s.installed.items())

    def _plan(self):
        """[(what happens, to what)] of all that would be written."""
        s, keys, option = self.state, self.keys, self.option
        if s is None:
            return []
        def caps(status):
            return ", ".join(f"{c.n} {c.name.strip()}" for c in self.caps if c.status == status)
        there = [k for k in s.installed if k in keys]
        load = nam_setup.LOADS[option]
        new = both([NAMES[k] for k in keys if k not in s.installed])
        lines = [(t("Entra:", "Goes in:"), new and t(f"{new} ({SHOWN[option]}%)", f"{new} ({SHOWN[option]}%)")),
                 (t("Uso de DSP:", "DSP use:"), f"{self._dsp_text()} → {SHOWN[option]}%" if any(s.installed[k] != load for k in there) else ""),
                 (t("Atualiza:", "Updates:"), both([NAMES[k] for k in there if s.installed[k] == load and not s.has(k, option)])),
                 (t("Sai:", "Comes off:"), both([NAMES[k] for k in s.installed if k not in keys])),
                 (t("Entra:", "Goes in:"), caps("new")), (t("Troca:", "Replaces:"), caps("swap")),
                 (t("Muda de nome:", "Renames:"), caps("name")), (t("Sai:", "Comes off:"), caps("out"))]
        return [(what, names) for what, names in lines if names]

    def _update(self, *_):
        keys, option, s = self.keys, self.option, self.state
        busy = self.phase in ("reading", "writing")
        installed = bool(s and s.installed)
        names = both([NAMES[k] for k in s.installed]) if installed else t("sem NAM", "no NAM") if s else \
            t("lendo...", "reading...") if self.phase in ("reading", "unread") else t("não sei ainda", "not known yet")
        self.now.setText(t(f"Na sua G6 agora: {names}", f"On your G6 now: {names}"))
        self.now_text.setText(t(f"Uso de DSP: {self._dsp_text()}", f"DSP use: {self._dsp_text()}") if installed else
                              t("Escolha como instalar. Depois, isto fica na engrenagem.",
                                "Choose how to install it. Afterwards, this stays behind the gear."))
        self.now_text.setVisible(s is not None)
        self.gear.setVisible(installed)
        self.gear.setIcon(gear_icon(theme.ACCENT if self.gear.isChecked() else theme.TEXT))
        self.config.setVisible(s is not None and (not installed or self.gear.isChecked()))
        plan = self._plan()
        strong = f'<span style="color:{theme.TEXT}; font-weight:600">'
        self.goes.setText("<br>".join(f"{what} {strong}{html.escape(n)}</span>" for what, n in plan)
                          or t(f"Vai na G6: {strong}nada ainda</span>", f"Goes on the G6: {strong}nothing yet</span>"))

        bad = nam_setup.misfits(s, option, keys) if s and keys and self.phase != "done" else []
        used = nam_setup.left_out(s, keys) if s and keys else {}
        self.btn_read.setText(t("Conferir de novo", "Check again") if s else t("Tentar de novo", "Try again"))
        self.btn_read.setVisible(not busy and (s is None or bool(used)))
        left = self._room() if s else 0
        over = left < 0 and left < nam_setup.room_left(s, (), option)
        nameless = any(not c.out and c.status != "bad" and not c.name.strip() for c in self.caps)
        self._fill_warning(bad)
        self._fill_captures(left)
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
            why = t("Primeiro resolva os patches da lista.", "First sort out the patches in the list.") if any(
                m.after is None for m in bad) else \
                t("Primeiro resolva o patch que não cabe.", "First sort out the patch that does not fit.") if len(bad) == 1 else \
                t(f"Primeiro resolva os {len(bad)} patches que não cabem.", f"First sort out the {len(bad)} patches that do not fit.")
        elif used:
            why = " ".join(t(f"O {NAMES[k]} está em uso nos patches: {patch_numbers(ns)}. Marque de novo ou tire desses patches.",
                             f"{NAMES[k]} is used by patches: {patch_numbers(ns)}. Tick it again or take it out of them.")
                           for k, ns in used.items())
        elif nameless:
            why = t("Dê um nome a cada captura.", "Give each capture a name.")
        elif over:
            why = t(f"Não cabe tudo na G6. Capturas a mais: {-left}.", f"It does not all fit on the G6. Captures too many: {-left}.")
        elif s and not plan:
            why = t("A sua G6 já está assim.", "Your G6 is already like this.")
        self.note.setText(why)
        restyle(self.note, "error" if self.problem and not busy else "ok" if self.phase == "done" else "muted")
        self.note.setVisible(bool(why))
        can = self.can_edit and self.phase != "done" and keys and not bad and not used and not nameless and not over and plan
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
        self.changed.emit()

    def _fill_captures(self, left):
        for b in (self.btn_pick, self.btn_t3k, self.btn_library):
            b.setEnabled(self.can_edit)
        self.refused_text.setText(self.refused)
        self.refused_box.setVisible(bool(self.refused))
        self.caps_card.setVisible(self.state is not None)
        n = sum(not c.out for c in self.caps)
        self.count.setText(t(f"{n} captura", f"{n} capture") if n == 1 else t(f"{n} capturas", f"{n} captures"))
        self.room.setText(t(f"Cabem mais {max(left, 0)}", f"Room for {max(left, 0)} more"))
        for w, on in ((self.empty, not self.caps), (self.head, self.caps), (self.caps_note, self.caps)):
            w.setVisible(bool(on))
        for row in self.rows:
            row.fill(self.can_edit)
        while self.in_use.count():
            w = self.in_use.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        for c in self.caps:
            if c.out and self.state and (patches := self.state.plays(c.n)):
                self.in_use.addWidget(self._in_use_box(c, patches))

    def _in_use_box(self, cap, patches):
        box, v = frame("warnBox", (16, 14, 16, 14), 10)
        k, n = len(patches), cap.n
        v.addWidget(label(t(f"1 patch usa a captura {n}", f"1 patch uses capture {n}") if k == 1 else
                          t(f"{k} patches usam a captura {n}", f"{k} patches use capture {n}"), "h3"))
        text = label(t(f"Sem ela, o NAM fica com o som seco {'neste patch' if k == 1 else 'nestes patches'}: {patch_list(patches)}.",
                       f"Without it, NAM leaves the sound dry in {'this patch' if k == 1 else 'these patches'}: {patch_list(patches)}."),
                     "warnText", wrap=True)
        text.setTextFormat(Qt.PlainText)
        v.addWidget(text)
        row = QHBoxLayout()
        row.setSpacing(8)
        stay = QPushButton(t(f"Manter a captura {n}", f"Keep capture {n}"))
        stay.clicked.connect(lambda: self.keep(cap))
        other = QPushButton(t("Trocar por outra...", "Replace with another..."))
        other.clicked.connect(lambda: self.swap(cap))
        for b in (stay, other):
            b.setEnabled(self.can_edit)
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        return box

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
        unknown = sum(m.after is None for m in bad)
        if unknown:
            self.warn_title.setText(
                t(f"1 patch pode não caber com o NAM em {option}%", f"1 patch may not fit with NAM at {option}%") if n == 1 else
                t(f"{n} patches podem não caber com o NAM em {option}%", f"{n} patches may not fit with NAM at {option}%"))
        back = was is not None and was != self.option and not nam_setup.misfits(self.state, was, self.keys)
        text = t("Ele passaria do limite de DSP da G6. Tire um efeito desse patch", "It would go past the G6's DSP limit. Take an effect out of it") \
            if n == 1 else t("Eles passariam do limite de DSP da G6. Tire um efeito desses patches",
                             "They would go past the G6's DSP limit. Take an effect out of them")
        if unknown:
            text = t("Onde aparece \"não sei\", o patch tem um efeito que o PedalForge não conhece. Tire esse efeito do patch",
                     "Where it says \"not known\", the patch has an effect PedalForge does not know. Take that effect out of the patch")
            if unknown < n:
                text += t(", tire um efeito dos que passam do limite", ", take an effect out of the ones past the limit")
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
