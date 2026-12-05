"""Patches page: the patch loaded on the pedal, live. Every change goes to the pedal at once
(editor mode); it is kept only with "Salvar no pedal" (store)."""
import copy
import re
import time
import unicodedata
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QRegularExpression, QPoint, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap, QRegularExpressionValidator
from PySide6.QtWidgets import (QButtonGroup, QFileDialog, QFrame, QGraphicsDropShadowEffect, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QSlider, QStyledItemDelegate,
                               QVBoxLayout, QWidget)

from . import effects, patch, settings, theme
from .board import Board
from .widgets import Toggle
from .patch import NAME_LEN, SLOTS

N_PATCHES = 100
CHIPS = [("all", "Todos"), ("amp", "Amp"), ("cab", "IR"), ("drv", "Drive"), ("dyn", "Dinâmica"), ("flt", "Filtro"),
         ("mod", "Modulação"), ("dly", "Delay"), ("rev", "Reverb")]


def fold(text):
    """Lower case, no accents: "Modulação" and "modulacao" match."""
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")


def matches(query, e):
    """True if every word of the query is in the effect's name or category; also without spaces
    and dashes, so "tscream" finds "TS Scream" and "z wild" finds "ZWild"."""
    q = fold(query).split()
    if not q:
        return True
    hay = fold(f"{e.name} {e.cat_label}")
    flat = re.sub(r"[\s\-_.]", "", hay)
    return all(w in hay or re.sub(r"[\-_.]", "", w) in flat for w in q) or "".join(q) in flat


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


def fmt(x):
    return f"{x:.2f}".replace(".", ",")


COST_ROLE = Qt.UserRole + 1


def swatch(colour, on=True):
    """8 px rounded square in a category colour (dimmed when the effect is off)."""
    pm = QPixmap(10, 10)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    c = QColor(colour)
    if not on:
        c.setAlpha(100)
    p.setBrush(c)
    p.drawRoundedRect(QRectF(1, 1, 8, 8), 2, 2)
    p.end()
    return pm


class CostDelegate(QStyledItemDelegate):
    """Library row: the normal item, plus the DSP cost right-aligned in a monospaced font."""

    def paint(self, p, option, index):
        super().paint(p, option, index)
        cost = index.data(COST_ROLE)
        if cost:
            p.save()
            f = QFont("Consolas")
            f.setPointSizeF(9.5)
            p.setFont(f)
            p.setPen(index.data(Qt.ForegroundRole).color() if index.data(Qt.ForegroundRole) else QColor(theme.TEXT2))
            p.drawText(option.rect.adjusted(0, 0, -10, 0), Qt.AlignRight | Qt.AlignVCenter, cost)
            p.restore()


def step_of(mx):
    """1, or about 1% of the range for long ones (delay times)."""
    return 1 if mx <= 150 else max(1, round(mx / 100))


class PatchList(QListWidget):
    """Patch list where a patch dragged onto another swaps places with it (swap_requested)."""
    swap_requested = Signal(int, int)

    def __init__(self):
        super().__init__()
        self.press = None
        self.floating = None
        self.target = None
        self.drag_enabled = False
        self.setMouseTracking(True)

    def mousePressEvent(self, e):
        super().mousePressEvent(e)
        it = self.itemAt(e.position().toPoint())
        self.press = (e.position().toPoint(), it) if e.button() == Qt.LeftButton and it else None

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint()
        if self.press and e.buttons() & Qt.LeftButton and self.drag_enabled:
            start, it = self.press
            if self.floating is None and (pos - start).manhattanLength() > 8:
                lab = QLabel(it.text(), self.viewport())
                lab.setObjectName("patchFloat")
                lab.setFixedSize(self.viewport().width() - 12, self.visualItemRect(it).height())
                shadow = QGraphicsDropShadowEffect(lab)
                shadow.setBlurRadius(18)
                shadow.setOffset(0, 6)
                shadow.setColor(QColor(0, 0, 0, 180))
                lab.setGraphicsEffect(shadow)
                lab.show()
                self.floating = (lab, it, start.y() - self.visualItemRect(it).top())
                self.setCursor(Qt.ClosedHandCursor)
            if self.floating:
                lab, it, dy = self.floating
                lab.move(6, pos.y() - dy)
                t = self.itemAt(QPoint(20, pos.y()))
                t = None if t is it else t
                if t is not self.target:
                    if self.target is not None:
                        self.target.setData(Qt.UserRole + 2, False)
                    self.target = t
                    if t is not None:
                        t.setData(Qt.UserRole + 2, True)
                    self.viewport().update()
                self._autoscroll(pos.y())
                return
        super().mouseMoveEvent(e)

    def _autoscroll(self, y):
        bar = self.verticalScrollBar()
        if y < 24:
            bar.setValue(bar.value() - 1)
        elif y > self.viewport().height() - 24:
            bar.setValue(bar.value() + 1)

    def mouseReleaseEvent(self, e):
        if self.floating:
            lab, it, _ = self.floating
            self.floating = None
            lab.deleteLater()
            self.unsetCursor()
            t, self.target = self.target, None
            if t is not None:
                t.setData(Qt.UserRole + 2, False)
                self.swap_requested.emit(it.data(Qt.UserRole), t.data(Qt.UserRole))
            self.press = None
            self.viewport().update()
            return
        self.press = None
        super().mouseReleaseEvent(e)

    def flash(self, rows):
        """Briefly highlights rows (the two patches that changed places)."""
        anim = QVariantAnimation(self)
        anim.setDuration(1400)
        anim.setStartValue(QColor(242, 178, 76, 150))
        anim.setEndValue(QColor(242, 178, 76, 0))
        anim.setEasingCurve(QEasingCurve.InQuad)

        def paint(c):
            for r in rows:
                it = self.item(r)
                if it is not None:
                    it.setBackground(c)
        anim.valueChanged.connect(paint)
        anim.finished.connect(lambda: paint(QColor(0, 0, 0, 0)))
        anim.start()


class DropDelegate(QStyledItemDelegate):
    """Draws the drop target of PatchList (an amber dashed outline)."""

    def paint(self, p, option, index):
        super().paint(p, option, index)
        if index.data(Qt.UserRole + 2):
            p.save()
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor(theme.ACCENT), 2, Qt.DashLine))
            p.setBrush(QColor(242, 178, 76, 40))
            p.drawRoundedRect(QRectF(option.rect).adjusted(1, 1, -1, -1), 7, 7)
            p.restore()


class ChainItem(QPushButton):
    """A slot in the signal chain under the board: click selects it, drag swaps it with another."""

    def __init__(self, k, strip):
        super().__init__()
        self.k, self.strip = k, strip
        self.press = None
        self.dragging = False
        self.setObjectName("chainItem")
        self.setCursor(Qt.OpenHandCursor)

    def mousePressEvent(self, e):
        self.press = e.position().toPoint() if e.button() == Qt.LeftButton else None
        self.dragging = False
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.press is not None and e.buttons() & Qt.LeftButton and self.strip.drag_enabled:
            pos = e.position().toPoint()
            if not self.dragging and (pos - self.press).manhattanLength() > 6:
                self.dragging = True
                self.setDown(False)
                self.strip.start(self, self.press)
            if self.dragging:
                self.strip.move_to(self.mapTo(self.strip, pos))
                return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self.dragging:
            self.dragging = False
            self.press = None
            self.strip.drop()
            return
        self.press = None
        super().mouseReleaseEvent(e)


class ChainStrip(QFrame):
    """ENTRADA -> slots -> SAÍDA. swap_requested(a, b) when an item is dropped on another."""
    swap_requested = Signal(int, int)

    def __init__(self, n, on_select):
        super().__init__()
        self.setObjectName("chain")
        self.drag_enabled = False
        self.floating = None
        self.target = None
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 8, 14, 8)
        row.setSpacing(0)
        end = QLabel("ENTRADA")
        end.setObjectName("chainEnd")
        row.addWidget(end)
        self.items = []
        for k in range(n):
            row.addWidget(self._wire(), 1)
            b = ChainItem(k, self)
            b.clicked.connect(lambda _=False, k=k: on_select(k))
            row.addWidget(b)
            self.items.append(b)
        row.addWidget(self._wire(), 1)
        end = QLabel("SAÍDA")
        end.setObjectName("chainEnd")
        row.addWidget(end)

    @staticmethod
    def _wire():
        w = QFrame()
        w.setObjectName("wire")
        w.setFixedHeight(2)
        w.setMinimumWidth(14)
        w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        return w

    def start(self, item, press):
        lab = QLabel(self)
        lab.setPixmap(item.grab())
        lab.setFixedSize(item.size())
        lab.setAttribute(Qt.WA_TransparentForMouseEvents)
        shadow = QGraphicsDropShadowEffect(lab)
        shadow.setBlurRadius(16)
        shadow.setOffset(0, 5)
        shadow.setColor(QColor(0, 0, 0, 200))
        lab.setGraphicsEffect(shadow)
        lab.move(item.pos() - QPoint(0, 3))
        lab.show()
        item.setProperty("lifted", True)
        self._polish(item)
        self.floating = (item, lab, press.x())

    def move_to(self, pos):
        item, lab, dx = self.floating
        x = max(0, min(self.width() - lab.width(), pos.x() - dx))
        lab.move(x, item.y() - 3)
        cx = x + lab.width() / 2
        t = min(self.items, key=lambda b: abs(b.x() + b.width() / 2 - cx))
        t = None if t is item or abs(t.x() + t.width() / 2 - cx) > t.width() / 2 + 14 else t
        if t is not self.target:
            if self.target is not None:
                self.target.setProperty("drop", False)
                self._polish(self.target)
            self.target = t
            if t is not None:
                t.setProperty("drop", True)
                self._polish(t)

    def drop(self):
        if not self.floating:
            return
        item, lab, _ = self.floating
        self.floating = None
        lab.hide()
        lab.deleteLater()
        item.setProperty("lifted", False)
        self._polish(item)
        t, self.target = self.target, None
        if t is not None:
            t.setProperty("drop", False)
            self._polish(t)
            self.swap_requested.emit(item.k, t.k)

    @staticmethod
    def _polish(w):
        w.style().unpolish(w)
        w.style().polish(w)


class WheelSlider(QSlider):
    """One step per wheel notch (Qt's default is 3), the same step as the knobs on the board."""
    invert = False                                   # Configurações: scrolling down raises

    def __init__(self):
        super().__init__(Qt.Horizontal)

    def wheelEvent(self, e):
        if e.angleDelta().y():
            d = 1 if e.angleDelta().y() > 0 else -1
            self.setValue(self.value() + (-d if WheelSlider.invert else d) * self.singleStep())
        e.accept()


class DspMeter(QWidget):
    def __init__(self):
        super().__init__()
        self.parts = []                     # [(cost, colour, label)]
        self.setFixedHeight(18)

    def set_parts(self, parts):
        self.parts = parts
        self.setToolTip("\n".join(f"{t}: {fmt(c)}" for c, _, t in parts))
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#23252b"))
        p.drawRoundedRect(r, 6, 6)
        p.save()
        x = 0.0
        for cost, colour, _ in self.parts:
            w = r.width() * cost / effects.DSP_SCALE
            p.fillRect(QRectF(x, 0, max(0.0, w - 2), r.height()), QColor(colour))
            x += w
        p.restore()
        lim = r.width() * effects.DSP_LIMIT / effects.DSP_SCALE
        p.fillRect(QRectF(lim - 1, 0, 2, r.height()), QColor("#ffffff"))


class EditorPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.live = win.live
        self.setObjectName("page")
        self.patch = None
        self.program = -1
        self.sel = 0
        self.active = None                  # (slot, knob) last turned: its value shows on the board
        self.filter = "all"
        self.fx = effects.load()
        self.fx_cabir = effects.with_cabir(self.fx)
        self.filling = False

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._patch_list())
        main = QWidget()
        main.setObjectName("page")
        mv = QVBoxLayout(main)
        mv.setContentsMargins(22, 16, 22, 12)
        mv.setSpacing(14)
        mv.addWidget(self._banner())
        mv.addLayout(self._header())
        mv.addWidget(self._dsp())
        mv.addWidget(self._board())
        bottom = QHBoxLayout()
        bottom.setSpacing(16)
        bottom.addWidget(self._knobs_card(), 3)
        bottom.addWidget(self._library_card(), 2)
        mv.addLayout(bottom, 1)
        self.foot = label("", "faint")
        mv.addWidget(self.foot)
        self._refresh_foot()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(main)
        outer.addWidget(scroll, 1)

        self.live.connected.connect(self._connected)
        self.live.disconnected.connect(self._disconnected)
        self.live.patch_loaded.connect(self._patch_loaded)
        self.live.param_changed.connect(self._pedal_param)
        self.live.program_changed.connect(self._pedal_program)
        self.live.stored.connect(self._stored)
        self.live.busy.connect(self._busy)
        self.live.patches_swapped.connect(self._patches_swapped)
        self.live.patch_named.connect(self._named)
        self.live.read_all_done.connect(self._read_all_done)
        self.live.written.connect(self._written)
        self.live.failed.connect(lambda msg: QMessageBox.critical(self, "PedalForge", msg))
        self._set_enabled(False)
        self._fill_patches()

    # ------------------------------------------------------------ layout
    def _patch_list(self):
        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(240)
        v = QVBoxLayout(side)
        v.setContentsMargins(14, 16, 14, 14)
        v.setSpacing(10)
        v.addWidget(label("PATCHES", "caps"))
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("Buscar patch")
        self.search.textChanged.connect(self._filter_patches)
        v.addWidget(self.search)
        self.patches = PatchList()
        self.patches.setItemDelegate(DropDelegate(self.patches))
        self.patches.swap_requested.connect(self._swap_patches)
        self.patches.setObjectName("patchList")
        self.patches.itemClicked.connect(self._pick_patch)
        v.addWidget(self.patches, 1)
        self.btn_read_all = QPushButton("Backup de todos os patches...")
        self.btn_read_all.setToolTip("Lê os 100 patches da memória da pedaleira (cerca de 1 segundo, sem trocar de "
                                     "patch) e guarda todos num arquivo .syx, onde você escolher.")
        self.btn_read_all.clicked.connect(self._read_all)
        v.addWidget(self.btn_read_all)
        self.btn_restore = QPushButton("Restaurar backup...")
        self.btn_restore.setToolTip("Abre um backup .syx e grava de volta na pedaleira os patches que ele tem "
                                    "(antes, guarda um backup de como está agora)")
        self.btn_restore.clicked.connect(self._restore)
        v.addWidget(self.btn_restore)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.btn_export = QPushButton("Exportar...")
        self.btn_export.setToolTip("Salva o patch aberto (como está na tela) num arquivo .syx")
        self.btn_export.clicked.connect(self._export)
        row.addWidget(self.btn_export)
        self.btn_import = QPushButton("Importar...")
        self.btn_import.setToolTip("Abre um .syx: um patch vai para o patch aberto; um backup restaura os patches "
                                   "que ele tem")
        self.btn_import.clicked.connect(self._import)
        row.addWidget(self.btn_import)
        v.addLayout(row)
        v.addWidget(label("Arraste um patch sobre outro para trocá-los de lugar.", "faint", wrap=True))
        return side

    def _banner(self):
        self.banner = QFrame()
        self.banner.setObjectName("banner")
        row = QHBoxLayout(self.banner)
        row.setContentsMargins(14, 10, 14, 10)
        self.banner_text = label("Conectando à pedaleira...", "muted", wrap=True)
        row.addWidget(self.banner_text, 1)
        self.btn_connect = QPushButton("Conectar")
        self.btn_connect.setObjectName("primary")
        self.btn_connect.clicked.connect(self.connect_pedal)
        row.addWidget(self.btn_connect)
        self.btn_cancel_read = QPushButton("Parar")
        self.btn_cancel_read.clicked.connect(lambda: setattr(self.live, "cancel_read", True))
        self.btn_cancel_read.hide()
        row.addWidget(self.btn_cancel_read)
        return self.banner

    def _header(self):
        row = QHBoxLayout()
        row.setSpacing(18)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.patch_no = label("Patch --", "muted")
        col.addWidget(self.patch_no)
        self.patch_name = QLineEdit()
        self.patch_name.setObjectName("patchName")
        self.patch_name.setMaxLength(NAME_LEN)
        self.patch_name.setValidator(QRegularExpressionValidator(QRegularExpression(r'[ !#-\[\]-~]*'), self))
        self.patch_name.setToolTip("Nome do patch (até 10 caracteres). Enter manda para a pedaleira; "
                                   "fica gravado com Salvar no pedal.")
        self.patch_name.editingFinished.connect(self._rename)
        col.addWidget(self.patch_name)
        row.addLayout(col)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(label("Nível do patch", "muted"))
        self.patch_level = label("—", "mono")
        col.addWidget(self.patch_level)
        row.addLayout(col)
        row.addStretch(1)
        self.auto_save = Toggle("Salvar automaticamente")
        self.auto_save.setChecked(bool(self.win.cfg["auto_save"]))
        self.auto_save.setToolTip(
            "Ligado: ao trocar de patch (no app ou na chave da pedaleira) as mudanças do patch que você deixou "
            "ficam gravadas.\nDesligado: ao trocar pelo app ele pergunta se grava; trocando pela chave, as "
            "mudanças são descartadas.\nVale com o AUTO SAVE da pedaleira ligado ou desligado.")
        self.auto_save.toggled.connect(self._set_auto_save)
        row.addWidget(self.auto_save)
        self.btn_reload = QPushButton("Ler de novo")
        self.btn_reload.setToolTip("Lê o patch atual da pedaleira")
        self.btn_reload.clicked.connect(self.live.reload)
        row.addWidget(self.btn_reload)
        self.btn_discard = QPushButton("Descartar mudanças")
        self.btn_discard.setToolTip("Recarrega o patch como está salvo na pedaleira")
        self.btn_discard.clicked.connect(self._discard)
        row.addWidget(self.btn_discard)
        self.btn_store = QPushButton("Salvar no pedal")
        self.btn_store.setObjectName("primary")
        self.btn_store.clicked.connect(self._store)
        row.addWidget(self.btn_store)
        return row

    def _dsp(self):
        f = QFrame()
        f.setObjectName("card")
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(8)
        row = QHBoxLayout()
        row.addWidget(label("DSP do patch", "strong"))
        self.dsp_total = label("—", "dspNum")
        row.addWidget(self.dsp_total)
        self.dsp_free = label("", "muted")
        row.addWidget(self.dsp_free)
        row.addStretch(1)
        row.addWidget(label("Limite medido na G3 entre 190 e 222 (fase F4)", "faint"))
        v.addLayout(row)
        self.dsp_meter = DspMeter()
        v.addWidget(self.dsp_meter)
        return f

    def _board(self):
        wrap = QFrame()
        wrap.setObjectName("boardWrap")
        v = QVBoxLayout(wrap)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(16, 10, 16, 0)
        t = label("PEDALEIRA", "boardTitle")
        head.addWidget(t)
        head.addStretch(1)
        head.addWidget(label("Clique num pedal para editar · arraste para trocar de lugar · roda do mouse gira os "
                             "knobs · footswitch liga/desliga",
                             "boardHint"))
        v.addLayout(head)
        self.board = Board(SLOTS)
        self.board.swapped.connect(self._swap)
        for s in self.board.slots:
            s.selected.connect(self._select)
            s.toggled.connect(self._toggle)
            s.turned.connect(self._turn)
        self.board_scroll = QScrollArea()
        self.board_scroll.setObjectName("boardScroll")
        self.board_scroll.setWidget(self.board)
        self.board_scroll.setWidgetResizable(True)
        self.board_scroll.setFrameShape(QFrame.NoFrame)
        self.board_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.board_scroll.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        v.addWidget(self.board_scroll)
        v.addWidget(self._chain())
        return wrap

    def _chain(self):
        """Signal chain under the board: a click selects the slot, dragging swaps like the board."""
        outer = QWidget()
        ov = QVBoxLayout(outer)
        ov.setContentsMargins(16, 0, 16, 14)
        self.chain = ChainStrip(SLOTS, self._select)
        self.chain.swap_requested.connect(self.board.swap_animated)
        self.chain_btns = self.chain.items
        ov.addWidget(self.chain)
        return outer

    def _refresh_chain(self):
        for k, b in enumerate(self.chain_btns):
            s = self.patch.slots[k]
            e = self.catalogue[s.effect]
            b.setText(e.name)
            b.setIcon(QIcon(swatch(e.colour, s.on)))
            b.setProperty("sel", k == self.sel)
            b.setProperty("off", not s.on or e.id == effects.THRU)
            f = b.font()
            f.setStrikeOut(not s.on and e.id != effects.THRU)
            b.setFont(f)
            b.setToolTip(f"Slot {k + 1}: {e.name}" + ("" if s.on else " (desligado)")
                         + " · clique seleciona, arraste para trocar de lugar")
            b.style().unpolish(b)
            b.style().polish(b)

    def _knobs_card(self):
        f = QFrame()
        f.setObjectName("card")
        v = QVBoxLayout(f)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(12)
        head = QHBoxLayout()
        self.k_title = label("—", "h2")
        head.addWidget(self.k_title)
        self.k_sub = label("", "muted")
        head.addWidget(self.k_sub)
        head.addStretch(1)
        self.k_toggle = QPushButton("Desligar")
        self.k_toggle.clicked.connect(lambda: self._toggle(self.sel))
        head.addWidget(self.k_toggle)
        v.addLayout(head)
        g = QGridLayout()
        g.setHorizontalSpacing(28)
        g.setVerticalSpacing(10)
        self.k_rows = []
        for k in range(8):
            cell = QWidget()
            cv = QVBoxLayout(cell)
            cv.setContentsMargins(0, 0, 0, 0)
            cv.setSpacing(3)
            top = QHBoxLayout()
            name = label("", "knobName")
            val = label("", "mono")
            top.addWidget(name)
            top.addStretch(1)
            top.addWidget(val)
            cv.addLayout(top)
            s = WheelSlider()
            s.valueChanged.connect(lambda value, k=k: self._slider(k, value))
            cv.addWidget(s)
            g.addWidget(cell, k // 2, k % 2)
            self.k_rows.append((cell, name, val, s))
        v.addLayout(g)
        v.addStretch(1)
        return f

    def _library_card(self):
        f = QFrame()
        f.setObjectName("card")
        v = QVBoxLayout(f)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(10)
        v.addWidget(label("Biblioteca de efeitos", "h2"))
        self.fx_search = QLineEdit()
        self.fx_search.setObjectName("search")
        self.fx_search.setPlaceholderText("Buscar efeito (nome ou tipo)")
        self.fx_search.setClearButtonEnabled(True)
        self.fx_search.setToolTip("Enter coloca o primeiro resultado no slot selecionado · ↓ vai para a lista · Esc limpa")
        self.fx_search.textChanged.connect(lambda _t: self._refresh_library())
        self.fx_search.returnPressed.connect(self._use_first_effect)
        self.fx_search.installEventFilter(self)
        v.addWidget(self.fx_search)
        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.chip_group = QButtonGroup(self)
        for i, (cid, text) in enumerate(CHIPS):
            b = QPushButton(text)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setChecked(cid == "all")
            self.chip_group.addButton(b, i)
            chips.addWidget(b)
        chips.addStretch(1)
        self.chip_group.idClicked.connect(lambda i: self._set_filter(CHIPS[i][0]))
        v.addLayout(chips)
        self.library = QListWidget()
        self.library.setObjectName("library")
        self.library.setItemDelegate(CostDelegate(self.library))
        self.library.setIconSize(QSize(10, 10))
        self.library.itemActivated.connect(self._use_effect)
        self.library.itemClicked.connect(self._use_effect)
        v.addWidget(self.library, 1)
        self.fx_none = label("", "faint", wrap=True)
        self.fx_none.hide()
        v.addWidget(self.fx_none)
        v.addWidget(label("Clique num efeito para colocá-lo no slot selecionado. O custo fica vermelho quando o "
                          "efeito passaria do limite de DSP.", "faint", wrap=True))
        return f

    # ------------------------------------------------------------ connection
    @property
    def catalogue(self):
        return self.fx_cabir if self.win.cfg.get("cabir", True) else self.fx

    def connect_pedal(self):
        self.banner_text.setText("Conectando à pedaleira...")
        restyle(self.banner_text, "muted")
        self.btn_connect.setEnabled(False)
        self.banner.show()
        self.live.connect()

    def _connected(self, found):
        self.win.set_found(found)
        if found.update_mode:
            return
        if found.pedal != "g3":
            self.banner_text.setText(f"{found.name} conectada. O editor por enquanto só conhece o protocolo da G3.")
            restyle(self.banner_text, "error")
            return
        self.banner.hide()

    def _disconnected(self, reason):
        self.win.set_found(None)
        self._set_enabled(False)
        self.banner.show()
        self.btn_connect.setEnabled(True)
        self.banner_text.setText(reason or "Pedaleira desconectada.")
        restyle(self.banner_text, "error" if reason else "muted")

    def _set_enabled(self, on):
        for w in (self.btn_reload, self.btn_discard, self.board_scroll, self.library):
            w.setEnabled(on)
        self.btn_store.setEnabled(on and self.program >= 0)
        self.patches.drag_enabled = on
        self.chain.drag_enabled = on
        self.btn_read_all.setEnabled(on)
        self.btn_restore.setEnabled(on)
        self.btn_export.setEnabled(on)
        self.btn_import.setEnabled(on)
        self.patch_name.setEnabled(on)
        for cell, *_ in self.k_rows:
            cell.setEnabled(on)
        self.k_toggle.setEnabled(on)

    # ------------------------------------------------------------ patch list
    def _names(self):
        return self.win.cfg.setdefault("patch_names", {}).setdefault(self.win.cfg.get("pedal") or "g3", {})

    def _fill_patches(self):
        names = self._names()
        self.patches.clear()
        for n in range(N_PATCHES):
            name = names.get(str(n), "")
            it = QListWidgetItem(f"{n:02d}   {name or '—'}")
            it.setData(Qt.UserRole, n)
            if not name:
                it.setForeground(QColor(theme.TEXT3))
            self.patches.addItem(it)
        self._mark_current()
        self._filter_patches(self.search.text())

    def _filter_patches(self, text):
        text = text.strip().lower()
        for i in range(self.patches.count()):
            it = self.patches.item(i)
            it.setHidden(bool(text) and text not in it.text().lower())

    def _mark_current(self):
        if 0 <= self.program < self.patches.count():
            self.patches.setCurrentRow(self.program)
            self.patches.scrollToItem(self.patches.item(self.program))
        else:
            self.patches.clearSelection()

    def _pick_patch(self, item):
        n = item.data(Qt.UserRole)
        if not self.live.is_connected or n == self.program:
            return
        old, keep = self.program, None
        if self.edited:
            keep = self._leave(ask=True)
            if keep is None:                                    # cancelled: stay on this patch
                self._mark_current()
                return
        self.patch_no.setText(f"Patch {n:02d} · carregando...")
        self.live.select_patch(n)
        if keep is not None:
            self.live.put_memory(old, keep)

    # ------------------------------------------------------------ leaving an edited patch
    @property
    def stored_copy(self):
        """The open patch as it is stored in the pedal's memory (read on connection), or None."""
        mem = getattr(self.live, "memory", None) or {}
        return mem.get(self.program) if self.program >= 0 else None

    @property
    def edited(self):
        orig = self.stored_copy
        return self.patch is not None and orig is not None and not self.patch.same_content(orig)

    def _leave(self, ask):
        """What patch self.program must stay as in memory once left: the screen (save) or the stored
        copy (discard), or None if the user cancelled. The pedal's own AUTO SAVE may store the changes
        when the patch changes, or not; writing the answer afterwards (08) gives the same result either way."""
        save = bool(self.win.cfg["auto_save"])
        if not save and ask:
            box = QMessageBox(QMessageBox.Question, "PedalForge",
                              f"O patch {self.program:02d} ({self.patch.name}) tem mudanças que não foram salvas.",
                              parent=self)
            b_save = box.addButton("Salvar", QMessageBox.AcceptRole)
            b_drop = box.addButton("Descartar", QMessageBox.DestructiveRole)
            box.addButton("Cancelar", QMessageBox.RejectRole)
            box.setDefaultButton(b_save)
            box.exec()
            if box.clickedButton() not in (b_save, b_drop):
                return None
            save = box.clickedButton() is b_save
        self.held = False
        return copy.deepcopy(self.patch if save else self.stored_copy)

    def before_disconnect(self):
        """Closing the app or changing pedal with changes not saved: with auto save they are stored,
        otherwise the pedal gets the stored patch back (or its AUTO SAVE would keep the changes later)."""
        if not self.live.is_connected or not self.edited:
            return
        if self.win.cfg["auto_save"]:
            self.live.put_memory(self.program, copy.deepcopy(self.patch))
        else:
            self.live.send_patch(copy.deepcopy(self.stored_copy))

    def _set_auto_save(self, on):
        self.win.cfg["auto_save"] = bool(on)
        settings.save(self.win.cfg)
        self._refresh_foot()

    def _refresh_foot(self):
        if self.win.cfg["auto_save"]:
            text = "Salvar automaticamente: ao trocar de patch as mudanças ficam gravadas"
        else:
            text = "Sem salvar automaticamente: só fica gravado com Salvar no pedal (ao trocar, o app pergunta)"
        live = "as mudanças tocam na hora" if self.playing else "as mudanças ficam só na tela até salvar"
        self.foot.setText(f"Modo editor ligado: {live} · {text} · custos: mapa de efeitos do firmware 2.10")

    # ------------------------------------------------------------ messages from the pedal
    def _patch_loaded(self, n, p):
        self.patch = p
        self.held = False
        names = self._names()
        if n < 0:                                               # number unknown: guess it from the names seen
            match = [int(k) for k, v in names.items() if v == p.name]
            n = match[0] if len(match) == 1 else -1
        self.program = n
        if n >= 0 and p.name and names.get(str(n)) != p.name:
            names[str(n)] = p.name
            settings.save(self.win.cfg)
            it = self.patches.item(n)
            it.setText(f"{n:02d}   {p.name}")
            it.setForeground(QColor(theme.TEXT))
        self._mark_current()
        self.active = None
        self._set_enabled(True)
        self._refresh_all()

    def _pedal_program(self, n):
        """Patch changed on the pedal (footswitch): the patch left gets its changes kept or dropped."""
        if self.program >= 0 and n != self.program and self.edited:
            old, keep = self.program, self._leave(ask=False)
            self.live.put_memory(old, keep)
            what = "gravadas" if self.win.cfg["auto_save"] else "descartadas"
            self.win.statusBar().showMessage(f"Mudanças do patch {old:02d} {what}.", 6000)
        self.patch_no.setText(f"Patch {n:02d} · carregando...")

    def _pedal_param(self, slot, prm, value):
        if self.patch is None or not 0 <= slot < SLOTS:
            return
        s = self.patch.slots[slot]
        if prm == 0:
            s.on = bool(value)
        elif prm == 1:
            s.effect = value
            self.live.reload()                                  # the pedal set the new effect's defaults
        elif 2 <= prm <= 9:
            s.knobs[prm - 2] = value
            self.active = (slot, prm - 2)
        self._refresh_slot(slot)
        if slot == self.sel:
            self._refresh_knobs()
        self._refresh_dsp()

    def _stored(self, n):
        self.win.statusBar().showMessage(f"Patch {n:02d} salvo na pedaleira.", 5000)
        if self.patch is not None and n == self.program:
            self._set_name(n, self.patch.name)

    def _set_name(self, n, name, save=True):
        names = self._names()
        names[str(n)] = name
        if save:
            settings.save(self.win.cfg)
        it = self.patches.item(n)
        it.setText(f"{n:02d}   {name or '—'}")
        it.setForeground(QColor(theme.TEXT if name else theme.TEXT3))

    def _rename(self):
        if self.patch is None or not self.live.is_connected:
            return
        name = self.patch_name.text().rstrip()
        if name == self.patch.name:
            return
        self.patch.name = name
        if not self.playing:
            self.held = True
            return
        self.live.send_patch(self.patch)
        self.win.statusBar().showMessage("Nome trocado na pedaleira. Use Salvar no pedal para gravar.", 6000)

    def _swap_patches(self, a, b):
        if not self.live.is_connected or a == b:
            return
        names = self._names()
        na, nb = names.get(str(a), "") or "sem nome lido", names.get(str(b), "") or "sem nome lido"
        if QMessageBox.question(self, "PedalForge",
                                f"Trocar de lugar os patches {a:02d} ({na}) e {b:02d} ({nb})?\n\n"
                                "Isso grava os dois na memória da pedaleira. Antes, o PedalForge guarda uma cópia "
                                f"dos dois em {settings.backups(self.win.cfg)}.") != QMessageBox.Yes:
            return
        self.live.swap_patches(a, b, settings.backups(self.win.cfg))

    def _read_all(self):
        if not self.live.is_connected:
            return
        folder = settings.backups(self.win.cfg)
        name = f"{time.strftime('%Y-%m-%d %H%M')} {self.live.found.name} todos os patches.syx"
        path, _ = QFileDialog.getSaveFileName(self, "Salvar backup de todos os patches", str(folder / name),
                                              "SysEx (*.syx)")
        if not path:
            return
        path = Path(path)
        if path.suffix.lower() != ".syx":
            path = path.with_name(path.name + ".syx")
        self.reading_all = True
        self.live.read_all(path)

    def _restore(self):
        if not self.live.is_connected:
            return
        folder = settings.backups(self.win.cfg)
        path, _ = QFileDialog.getOpenFileName(self, "Restaurar backup", str(folder if folder.exists() else Path.home()),
                                              "SysEx (*.syx);;Todos os arquivos (*)")
        if path:
            self._import(path, restore=True)

    def _named(self, n, name):
        self._set_name(n, name, save=False)

    def _export(self):
        if self.patch is None or not self.live.is_connected:
            return
        n = f"{self.program:02d} " if self.program >= 0 else ""
        safe = "".join(c if c.isalnum() or c in " -_.+" else "_" for c in self.patch.name).strip() or "patch"
        start = Path(self.win.cfg.get("syx_folder") or Path.home()) / f"{n}{safe}.syx"
        path, _ = QFileDialog.getSaveFileName(self, "Exportar patch", str(start), "SysEx (*.syx)")
        if not path:
            return
        Path(path).write_bytes(self.patch.to_message(self.live.model))
        self.win.cfg["syx_folder"] = str(Path(path).parent)
        settings.save(self.win.cfg)
        self.win.statusBar().showMessage(f"Patch exportado: {path}", 8000)

    def _import(self, path=None, restore=False):
        if not self.live.is_connected:
            return
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "Importar .syx", self.win.cfg.get("syx_folder", ""),
                                                  "SysEx (*.syx);;Todos os arquivos (*)")
            if not path:
                return
            self.win.cfg["syx_folder"] = str(Path(path).parent)
            settings.save(self.win.cfg)
        items, other = patch.read_syx(Path(path).read_bytes(), self.live.model)
        if not items:
            QMessageBox.warning(self, "PedalForge", f"Nenhum patch da {self.live.found.name} neste arquivo"
                                + (f" ({other} mensagem(ns) de outra pedaleira ou com erro)." if other else "."))
            return
        if restore and (len(items) == 1 or any(n is None for n, _ in items)):
            QMessageBox.warning(self, "PedalForge", "Este arquivo não é um backup de patches (tem um patch avulso ou "
                                "patches sem número). Para carregar um patch avulso, use \"Importar...\".")
            return
        if len(items) == 1:
            p = items[0][1]
            where = f"patch {self.program:02d}" if self.program >= 0 else "patch aberto"
            if QMessageBox.question(self, "PedalForge", f"Carregar \"{p.name}\" no {where}?\n\nEle toca na hora, mas "
                                    "só fica gravado na pedaleira quando você clicar em \"Salvar no pedal\".") \
                    != QMessageBox.Yes:
                return
            self.live.send_patch(p)
            return
        if any(n is None for n, _ in items):
            QMessageBox.warning(self, "PedalForge", "Este arquivo tem vários patches sem número; não sei onde gravar "
                                "cada um.")
            return
        nums = sorted(n for n, _ in items)
        names = ", ".join(f"{n:02d} {p.name}" for n, p in items[:6]) + (" ..." if len(items) > 6 else "")
        if QMessageBox.question(self, "PedalForge", f"Restaurar {len(items)} patches ({nums[0]:02d} a {nums[-1]:02d}) "
                                f"deste arquivo na pedaleira?\n\n{names}\n\nOs patches com esses números são "
                                f"substituídos. Antes, o PedalForge guarda um backup de todos em "
                                f"{settings.backups(self.win.cfg)}.") != QMessageBox.Yes:
            return
        self.live.write_patches(items, settings.backups(self.win.cfg))

    def _written(self, count, path):
        settings.save(self.win.cfg)
        QMessageBox.information(self, "PedalForge", f"{count} patch(es) gravado(s) na pedaleira.\n\nBackup de antes: "
                                f"{path}")

    def _read_all_done(self, path, cancelled):
        self.reading_all = False
        settings.save(self.win.cfg)
        if path is not None:
            self.win.statusBar().showMessage(("Leitura incompleta. " if cancelled else "Todos os patches lidos. ")
                                             + f"Backup: {path}", 10000)
            QMessageBox.information(self, "PedalForge", f"Backup dos patches salvo em:\n{path}")

    def _busy(self, text):
        self.patches.drag_enabled = not text and self.live.is_connected
        if text:
            self.banner_text.setText(text)
            restyle(self.banner_text, "muted")
            self.btn_connect.hide()
            self.btn_cancel_read.setVisible(getattr(self, "reading_all", False))
            self.banner.show()
        else:
            self.btn_connect.show()
            self.btn_cancel_read.hide()
            if self.live.is_connected:
                self.banner.hide()
        for w in (self.board_scroll, self.library, self.btn_store, self.btn_discard, self.btn_reload, self.patches,
                  self.btn_read_all, self.btn_restore, self.chain, self.patch_name, self.btn_export,
                  self.btn_import):
            w.setEnabled(not text)

    def _patches_swapped(self, a, b, name_a, name_b):
        self._set_name(a, name_a)
        self._set_name(b, name_b)
        self.patches.flash([a, b])
        self.win.statusBar().showMessage(f"Patches {a:02d} e {b:02d} trocados de lugar.", 6000)

    # ------------------------------------------------------------ edits
    def _select(self, slot):
        if self.sel != slot:
            self.sel = slot
            self._refresh_board()
            self._refresh_knobs()
            self._refresh_library()

    # ------------------------------------------------------------ settings
    @property
    def playing(self):
        """Configurações > "Mudanças tocam na hora": off, changes stay on screen until stored."""
        return bool(self.win.cfg["live_edit"])

    def _step(self, mx):
        return 1 if self.win.cfg["wheel_step"] == "fine" else step_of(mx)

    def _param(self, slot, p, value):
        if self.playing:
            self.live.set_param(slot, p, value)
        else:
            self.held = True

    def _toggle(self, slot):
        if self.patch is None:
            return
        s = self.patch.slots[slot]
        s.on = not s.on
        self._param(slot, 0, int(s.on))
        self._refresh_slot(slot)
        if slot == self.sel:
            self._refresh_knobs()

    def _set_knob(self, slot, k, value):
        s = self.patch.slots[slot]
        e = self.catalogue[s.effect]
        if k >= len(e.params):
            return
        value = max(0, min(e.params[k][1], value))
        if value == s.knobs[k]:
            return
        s.knobs[k] = value
        self._param(slot, 2 + k, value)
        self.active = (slot, k)
        self._refresh_slot(slot)

    def _turn(self, slot, k, direction):
        if self.patch is None:
            return
        e = self.catalogue[self.patch.slots[slot].effect]
        if self.win.cfg["wheel_invert"]:
            direction = -direction
        if k < len(e.params):
            self._set_knob(slot, k, self.patch.slots[slot].knobs[k] + direction * self._step(e.params[k][1]))
            if slot != self.sel:
                self._select(slot)
            else:
                self._refresh_knobs()

    def _slider(self, k, value):
        if self.filling or self.patch is None:
            return
        self._set_knob(self.sel, k, value)
        name = self.catalogue[self.patch.slots[self.sel].effect].params[k][0]
        self.k_rows[k][2].setText(str(effects.shown(name, value)))

    def _use_effect(self, item):
        if self.patch is None:
            return
        eid = item.data(Qt.UserRole)
        s = self.patch.slots[self.sel]
        if s.effect == eid:
            return
        e = self.catalogue[eid]
        s.effect = eid
        s.knobs = [d for _, _, d in e.params] + [0] * (8 - len(e.params))
        self._param(self.sel, 1, eid)
        self.active = None
        self._refresh_all()

    def _swap(self, a, b):
        """Pedal a and pedal b change places. The pedal has no move command: each slot gets the
        other's effect, knobs and on/off. The slot that gets cheaper goes first, so the DSP
        never goes past the patch's total in between (no "DSP Full!")."""
        if self.patch is None or a == b:
            return
        sa, sb = self.patch.slots[a], self.patch.slots[b]
        self.patch.slots[a], self.patch.slots[b] = sb, sa
        cost = lambda s: 0 if s.effect == effects.THRU else self.catalogue[s.effect].cost    # noqa: E731
        order = [(a, sb, cost(sb) - cost(sa)), (b, sa, cost(sa) - cost(sb))]
        order.sort(key=lambda x: x[2])
        seq = []
        for k, s, _ in order:
            e = self.catalogue[s.effect]
            seq.append((k, 1, s.effect))
            seq += [(k, 2 + i, s.knobs[i]) for i in range(len(e.params))]
            seq.append((k, 0, int(s.on)))
        if self.playing:
            self.live.send_sequence(seq)
            self.live.reload()                                  # read back what the pedal really has
        else:
            self.held = True
        if self.sel in (a, b):
            self.sel = b if self.sel == a else a
        self.active = None
        self._refresh_all()

    def _discard(self):
        orig = self.stored_copy
        if orig is not None:                                    # selecting the patch again would let the
            self.held = False                                   # pedal's AUTO SAVE store the changes
            self.live.send_patch(copy.deepcopy(orig))
        elif self.program >= 0:
            self.live.select_patch(self.program)
            self.live.program = self.program
        else:
            QMessageBox.information(self, "PedalForge", "Não sei qual é o número do patch atual. Escolha o patch "
                                    "na lista para recarregá-lo.")

    def _store(self):
        if self.program < 0 or self.patch is None:
            return
        if self.win.cfg["confirm_store"] and QMessageBox.question(
                self, "PedalForge", f"Salvar as mudanças no patch {self.program:02d} ({self.patch.name}) da "
                "pedaleira? O patch salvo antes é substituído.") != QMessageBox.Yes:
            return
        if getattr(self, "held", False):                        # changes kept on screen: send them first
            self.live.send_patch(self.patch)
            self.held = False
        self.live.store(self.program)

    def eventFilter(self, obj, e):
        if obj is getattr(self, "fx_search", None) and e.type() == e.Type.KeyPress:
            if e.key() == Qt.Key_Escape and obj.text():
                obj.clear()
                return True
            if e.key() == Qt.Key_Down and self.library.count():
                self.library.setFocus()
                self.library.setCurrentRow(0)
                return True
        return super().eventFilter(obj, e)

    def _use_first_effect(self):
        if self.library.count() and self.library.isEnabled():
            self._use_effect(self.library.item(0))

    def _set_filter(self, cid):
        self.filter = cid
        self._refresh_library()

    # ------------------------------------------------------------ views
    def _refresh_all(self):
        p = self.patch
        self.patch_no.setText(f"Patch {self.program:02d}" if self.program >= 0 else "Patch (número desconhecido)")
        if not self.patch_name.hasFocus():
            self.patch_name.setText(p.name)
        self.patch_level.setText(str(p.level))
        self.btn_store.setEnabled(self.live.is_connected and self.program >= 0)
        self.btn_store.setToolTip("" if self.program >= 0 else "Escolha o patch na lista para saber o número dele")
        self._refresh_board()
        self._refresh_knobs()
        self._refresh_library()
        self._refresh_dsp()
        self._refresh_foot()

    def _refresh_slot(self, k):
        s = self.patch.slots[k]
        act = self.active[1] if self.active and self.active[0] == k else None
        self.board.slots[k].set_state(self.catalogue[s.effect], s.knobs, s.on, k == self.sel, act)

    def _refresh_board(self):
        if self.patch is None:
            return
        for k in range(SLOTS):
            self._refresh_slot(k)
        self.board.relayout()
        self._refresh_chain()

    def _refresh_dsp(self):
        parts = [(self.catalogue[s.effect].cost, self.catalogue[s.effect].colour, self.catalogue[s.effect].name)
                 for s in self.patch.slots if s.effect != effects.THRU]
        total = sum(c for c, _, _ in parts)
        self.dsp_total.setText(fmt(total))
        name = "dspBad" if total >= effects.DSP_BAD else "dspWarn" if total >= effects.DSP_WARN else "dspNum"
        restyle(self.dsp_total, name)
        self.dsp_free.setText(f"de ~{effects.DSP_LIMIT:.0f} · " + (f"passa {fmt(total - effects.DSP_LIMIT)}"
                              if total > effects.DSP_LIMIT else f"sobram {fmt(effects.DSP_LIMIT - total)}"))
        self.dsp_meter.set_parts(parts)
        self._dsp_total = total

    def _refresh_knobs(self):
        if self.patch is None:
            return
        s = self.patch.slots[self.sel]
        e = self.catalogue[s.effect]
        self.k_title.setText(e.name)
        cost = fmt(e.cost) if e.id != effects.THRU else "0"
        self.k_sub.setText(f"{e.cat_label} · slot {self.sel + 1} · custo {cost}" + ("" if s.on else " · desligado"))
        self.k_toggle.setText("Desligar" if s.on else "Ligar")
        self.k_toggle.setVisible(e.id != effects.THRU)
        self.filling = True
        for k, (cell, name, val, slider) in enumerate(self.k_rows):
            if k < len(e.params):
                pn, mx, _ = e.params[k]
                name.setText(pn)
                slider.setRange(0, mx)
                slider.setSingleStep(self._step(mx))
                slider.setPageStep(max(step_of(mx), mx // 10))
                slider.setValue(min(s.knobs[k], mx))
                slider.setAccessibleName(pn)
                val.setText(str(effects.shown(pn, s.knobs[k])))
                cell.show()
            else:
                cell.hide()
        self.filling = False

    def _refresh_library(self):
        if self.patch is None:
            return
        cur = self.patch.slots[self.sel]
        base = getattr(self, "_dsp_total", 0) - (self.catalogue[cur.effect].cost if cur.effect != effects.THRU else 0)
        self.library.clear()
        query = self.fx_search.text().strip()
        items = sorted((e for e in self.catalogue.values()
                        if e.id != effects.THRU and (self.filter == "all" or e.cat == self.filter) and matches(query, e)),
                       key=lambda e: (list(effects.CATS).index(e.cat), e.name.lower()))
        empty = self.catalogue[effects.THRU]
        show_empty = self.filter == "all" and (not query or matches(query, empty))
        if query and not items and not show_empty:
            chip = next(t for c, t in CHIPS if c == self.filter)
            self.fx_none.setText(f"Nenhum efeito com “{query}”" + (f" em {chip}." if self.filter != "all" else "."))
        self.fx_none.setVisible(bool(query) and not items and not show_empty)
        for e in [empty] + items if show_empty else items:
            over = e.id != effects.THRU and base + e.cost > effects.DSP_LIMIT
            cost = "" if e.id == effects.THRU else fmt(e.cost)
            tag = "  · PedalForge" if e.custom else ""
            it = QListWidgetItem(f"{e.name}{tag}")
            it.setData(Qt.DecorationRole, QColor(e.colour))
            it.setData(COST_ROLE, cost)
            it.setData(Qt.UserRole, e.id)
            it.setForeground(QColor(theme.ERROR) if over else QColor(theme.TEXT))
            it.setToolTip(f"{e.cat_label} · custo {cost or '0'}" + (" · passaria do limite de DSP" if over else ""))
            if e.id == cur.effect:
                it.setBackground(QColor(theme.ACCENT_BG))
            self.library.addItem(it)

