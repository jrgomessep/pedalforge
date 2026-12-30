"""The effect library of the Zoom G6's Patches page: every effect the pedal has, and why one does not fit the open patch."""
from dataclasses import dataclass, field

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QStyledItemDelegate, QVBoxLayout

from . import theme
from .editor import label, matches
from .g6_board import GROUPS, Slot, art
from .g6_page import g6_catalogue, g6_chain
from .i18n import t
from .widgets import Toggle

ENTRY, WHY, SUB = Qt.UserRole, Qt.UserRole + 1, Qt.UserRole + 2
CATS = {"Dynamics": "dyn", "Filter": "flt", "Drive": "drv", "Amp": "amp", "Cabinet": "cab", "IR": "cab", "Modulation": "mod",
        "Delay": "dly", "Reverb": "rev"}             # whose search words of the G3 and G5 (effects.CAT_WORDS) an effect takes


@dataclass(frozen=True)
class Entry:
    """An effect as the search of the G3 and G5 wants it, and its share of the DSP."""
    effect: g6_catalogue.Effect
    percent: int
    name: str = field(init=False)
    cat: str = field(init=False)
    cat_label: str = field(init=False)

    def __post_init__(self):
        for key, value in (("name", self.effect.name), ("cat", CATS.get(self.effect.group, "")),
                           ("cat_label", GROUPS[self.effect.group][0])):
            object.__setattr__(self, key, value)


class EffectDelegate(QStyledItemDelegate):
    """Picture, name, what it is (or why it cannot go in the patch) and its share of the DSP."""
    HEIGHT = 48

    def __init__(self, parent):
        super().__init__(parent)
        self.pictures = {}

    def _picture(self, e, ratio):
        key = (e.id, ratio)
        if key not in self.pictures:
            self.pictures[key] = art(Slot(1, g6_chain.new(e.id).blocks[0], e, e.blocks), 40, 42, ratio)
        return self.pictures[key]

    def sizeHint(self, option, index):
        return QSize(100, self.HEIGHT)

    def paint(self, p, option, index):
        super().paint(p, option, index)              # the row itself: chosen, under the mouse
        entry, why = index.data(ENTRY), index.data(WHY)
        ratio = p.device().devicePixelRatioF()
        r, pix = QRectF(option.rect), self._picture(entry.effect, ratio)
        w, h = pix.width() / ratio, pix.height() / ratio
        p.save()
        p.setOpacity(0.35 if why else 1)
        p.drawPixmap(QRectF(r.left() + 8 + (40 - w) / 2, r.top() + (r.height() - h) / 2, w, h), pix, QRectF(pix.rect()))
        p.setOpacity(1)
        mono = QFont(theme.MONO_FAMILY)
        mono.setPointSizeF(9.5)
        p.setFont(mono)
        p.setPen(QColor(theme.TEXT2))
        p.drawText(r.adjusted(0, 0, -10, 0), Qt.AlignRight | Qt.AlignVCenter, f"{entry.percent}%")
        room = r.adjusted(58, 4, -54, -4)
        f = QFont(option.font)
        for text, size, colour, side in ((entry.name, 10, theme.TEXT2 if why else theme.TEXT, Qt.AlignTop),
                                         (index.data(SUB), 8.5, theme.TEXT2, Qt.AlignBottom)):
            f.setPointSizeF(size)
            p.setFont(f)
            p.setPen(QColor(colour))
            p.drawText(room, Qt.AlignLeft | side, p.fontMetrics().elidedText(text, Qt.ElideRight, int(room.width())))
        p.restore()


class Library(QFrame):
    chosen = Signal(int)                             # effect id: one that fits
    refused = Signal(str)                            # one that does not was clicked: why
    fit_only_set = Signal(bool)

    def __init__(self, fit_only):
        super().__init__()
        self.setObjectName("card")
        self.entries, self.current, self.why = [], None, lambda entry: ""
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(10)
        v.addWidget(label(t("Biblioteca de efeitos", "Effect library"), "h2"))
        row = QHBoxLayout()
        row.setSpacing(8)
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText(t("Buscar efeito", "Search effect"))
        self.search.setClearButtonEnabled(True)
        self.search.setToolTip(t("Nome, tipo ou equipamento · Enter usa o primeiro resultado · ↓ vai para a lista · Esc limpa",
                                 "Name, type or gear · Enter uses the first result · ↓ goes to the list · Esc clears"))
        self.search.textChanged.connect(self.refresh)
        self.search.returnPressed.connect(self._use_first)
        self.search.installEventFilter(self)
        row.addWidget(self.search, 3)
        self.kind = QComboBox()
        self.kind.setAccessibleName(t("Tipo de efeito", "Kind of effect"))
        self.kind.addItem(t("Todos os tipos", "All kinds"), "")
        for group, (name, _) in GROUPS.items():
            if group:
                self.kind.addItem(name, group)
        self.kind.currentIndexChanged.connect(self.refresh)
        row.addWidget(self.kind, 2)
        v.addLayout(row)
        self.fit_only = Toggle(t("Só os que cabem no patch", "Only the ones that fit the patch"))
        self.fit_only.setChecked(fit_only)
        self.fit_only.toggled.connect(self.fit_only_set)
        self.fit_only.toggled.connect(self.refresh)
        v.addWidget(self.fit_only)
        self.list = QListWidget()
        self.list.setObjectName("library")
        self.list.setItemDelegate(EffectDelegate(self.list))
        self.list.setMinimumHeight(330)
        self.list.itemClicked.connect(self._use)
        self.list.itemActivated.connect(self._use)
        v.addWidget(self.list, 1)
        self.none = label("", "faint", wrap=True)
        self.none.hide()
        v.addWidget(self.none)

    def show_for(self, entries, current, why):
        """entries: every effect the pedal has. current: the id in the chosen place, or None. why(entry): "" when it fits there."""
        self.entries, self.current, self.why = entries, current, why
        self.refresh()

    def refresh(self, *_):
        query, kind, at = self.search.text().strip(), self.kind.currentData(), self.list.verticalScrollBar().value()
        found = [(e, "" if e.effect.id == self.current else self.why(e)) for e in self.entries
                 if (not kind or e.effect.group == kind) and matches(query, e)]
        shown = [(e, why) for e, why in found if not (why and self.fit_only.isChecked())]
        self.list.clear()
        for e, why in shown:
            here = e.effect.id == self.current
            it = QListWidgetItem()
            it.setData(ENTRY, e)
            it.setData(WHY, why)
            it.setData(SUB, why or (t("Neste espaço", "In this block") if here else
                                    e.cat_label + (t(" · 2 espaços", " · 2 blocks") if e.effect.blocks == 2 else "")))
            it.setData(Qt.AccessibleTextRole, f"{e.name}, {it.data(SUB)}, {e.percent}%")
            it.setToolTip(why)
            if here:
                it.setBackground(QColor(theme.ACCENT_BG))
            self.list.addItem(it)
        self.list.verticalScrollBar().setValue(at)
        hidden = len(found) - len(shown)
        self.none.setText(t(f"{hidden} efeito(s) não cabem neste patch. Desligue \"Só os que cabem no patch\" para ver.",
                            f"{hidden} effect(s) do not fit this patch. Turn off \"Only the ones that fit the patch\" to see them.")
                          if hidden else t("Nenhum efeito encontrado.", "No effect found."))
        self.none.setVisible(not shown)

    def _use(self, item):
        if item.data(WHY):
            self.refused.emit(f"{item.data(ENTRY).name}: {item.data(WHY)}.")
        elif item.data(ENTRY).effect.id != self.current:
            self.chosen.emit(item.data(ENTRY).effect.id)

    def _use_first(self):
        if self.list.count():
            self._use(self.list.item(0))

    def eventFilter(self, obj, e):
        if obj is self.search and e.type() == e.Type.KeyPress:
            if e.key() == Qt.Key_Escape and obj.text():
                obj.clear()
                return True
            if e.key() == Qt.Key_Down and self.list.count():
                self.list.setFocus()
                self.list.setCurrentRow(0)
                return True
        return super().eventFilter(obj, e)
