"""The chain of a Zoom G6 patch on screen: its places as cards, which can be dragged."""
from PySide6.QtCore import (QEasingCurve, QParallelAnimationGroup, QPoint, QPointF, QPropertyAnimation, QRectF, QSize, Qt, Signal)
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QGraphicsDropShadowEffect, QGridLayout, QLabel, QSizePolicy, QWidget

from . import g6_looks, looks, theme
from .board import plan_drop
from .g6_page import g6_catalogue, ptcf
from .i18n import t

SLOTS = ptcf.MAX_BLOCKS
GROUPS = {"Dynamics": (t("Dinâmica", "Dynamics"), "#8f7be8"), "Filter": (t("Filtro", "Filter"), "#c07be0"),
          "Drive": ("Drive", "#ff5c8a"), "Amp": ("Amp", "#ff4d6d"), "Cabinet": (t("Caixa", "Cabinet"), "#ff8a5c"),
          "Modulation": (t("Modulação", "Modulation"), "#ff9f2e"), "SFX": ("SFX", "#ffe14d"), "Delay": ("Delay", "#b2db11"),
          "Reverb": ("Reverb", "#3fc97f"), "Pedal": (t("Pedal", "Pedal"), "#3dbdb1"), "IR": (t("Caixa (IR)", "Cabinet (IR)"), "#ff8a5c"),
          "Send / return": (t("Envio e retorno", "Send / return"), "#a9acb5"), "": (t("Desconhecido", "Unknown"), "#a9acb5")}


class Slot:
    """One effect of the chain, or an empty place."""

    def __init__(self, at, block=None, effect=None, span=1):
        self.at, self.block, self.effect, self.span = at, block, effect, span
        self.on = block is not None and block.on     # what is heard: the pedal's own switch can differ from the patch

    @property
    def place(self):
        return str(self.at) if self.span == 1 else t(f"{self.at} e {self.at + 1}", f"{self.at} and {self.at + 1}")

    @property
    def values(self):
        return [self.block.param(k.index) for k in self.effect.knobs]


def chain(patch, shown=None):
    """The nine places of a patch, as Slots: an effect that takes two blocks is one Slot. shown: {block: on} on the pedal."""
    out, k = [], 0
    blocks = patch.blocks
    while k < SLOTS:
        b = blocks[k] if k < len(blocks) else None
        if b is None or b.effect == ptcf.EMPTY:
            out.append(Slot(k + 1))
            k += 1
            continue
        e = g6_catalogue.effect(b.effect)
        span = 2 if k + 1 < len(blocks) and blocks[k + 1].effect == ptcf.SECOND_HALF else 1
        out.append(Slot(k + 1, b, e, span))
        out[-1].on = (shown or {}).get(k, b.on)
        k += span
    return out


def art(slot, width, height, ratio):
    """The effect's picture, with its knobs where the patch has them, to fit in width x height."""
    w, h = g6_looks.size_of(g6_looks.look_for(slot.effect))
    scale = min(width / w, height / h)
    pix = QPixmap(round(w * scale * ratio), round(h * scale * ratio))
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
    p.scale(scale * ratio, scale * ratio)
    g6_looks.paint(p, looks.family(), slot.effect, slot.values, slot.on)
    p.end()
    pix.setDevicePixelRatio(ratio)
    return pix


class PowerButton(QAbstractButton):
    """The foot of a card: the light and Ligado / Desligado. It only takes clicks while the pedal is live."""

    def __init__(self, card):
        super().__init__(card)
        self.slot = card.slot
        self.live = False

    def set_live(self, live):
        self.live = live
        self.setAttribute(Qt.WA_TransparentForMouseEvents, not live)
        self.setFocusPolicy(Qt.StrongFocus if live else Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.describe()

    def describe(self):
        on, name = self.slot.on, self.slot.effect.name
        self.setAccessibleName(t(f"Desligar {name}", f"Turn {name} off") if on else t(f"Ligar {name}", f"Turn {name} on"))
        self.setToolTip(self.accessibleName() if self.live else "")
        self.update()

    def sizeHint(self):
        return QSize(98, SlotCard.FOOT)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.slot.on
        if self.live and (self.underMouse() or self.hasFocus()):
            p.setPen(QPen(QColor(theme.ACCENT), 1) if self.hasFocus() else Qt.NoPen)
            p.setBrush(QColor("#22242a"))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 7, 7)
        f = QFont(self.font())
        f.setPointSizeF(9)
        p.setFont(f)
        state = t("Ligado", "On") if on else t("Desligado", "Off")
        tw = p.fontMetrics().horizontalAdvance(state)
        x = (self.width() - tw - 16) / 2
        p.setPen(QPen(QColor("#ff5a4a" if on else theme.TEXT3), 1))
        p.setBrush(QColor("#ff5a4a") if on else Qt.NoBrush)
        p.drawEllipse(QPointF(x + 4.5, self.height() / 2), 4, 4)
        p.setPen(QColor(theme.TEXT))
        p.drawText(QRectF(x + 16, 0, tw + 4, self.height()), Qt.AlignVCenter | Qt.AlignLeft, state)


class SlotCard(QAbstractButton):
    """A place of the chain: number, picture, name, kind and whether it is on. A click chooses it, dragging moves it (ChainRow)."""
    HEIGHT, ART, FOOT = 252, 124, 44
    menu_requested = Signal(QPoint)                  # right click: global position
    clip_action = Signal(str)                        # keyboard: "copy" | "paste" | "delete" | "left" | "right"

    def __init__(self, slot):
        super().__init__()
        self.slot, self._art = slot, None
        self.row = self.press = None
        self.dragging = self.lifted = self.target = False
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(98 * slot.span + 8 * (slot.span - 1))
        self.setFixedHeight(self.HEIGHT)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.power = PowerButton(self) if slot.effect else None
        self.refresh()

    def mousePressEvent(self, e):
        self.press = e.position().toPoint() if e.button() == Qt.LeftButton else None
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.press is not None and self.row and (self.dragging or self.row.drag_enabled):
            pos = e.position().toPoint()
            if not self.dragging and (pos - self.press).manhattanLength() > 6:
                self.dragging = True
                self.setDown(False)
                self.row.start(self, self.press)
            if self.dragging and self.row.floating:
                self.row.move_to(self.mapTo(self.row, pos).x())
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self.press = None
        if self.dragging:
            self.dragging = False
            self.row.drop()
            return
        super().mouseReleaseEvent(e)

    def contextMenuEvent(self, e):
        self.menu_requested.emit(e.globalPos())

    def keyPressEvent(self, e):
        keys = {Qt.Key_C: "copy", Qt.Key_V: "paste", Qt.Key_Left: "left", Qt.Key_Right: "right"}
        if e.modifiers() & Qt.ControlModifier and e.key() in keys:
            self.clip_action.emit(keys[e.key()])
        elif e.key() == Qt.Key_Delete:
            self.clip_action.emit("delete")
        else:
            super().keyPressEvent(e)

    def set_lifted(self, lifted):
        """While it is dragged only its place is shown."""
        self.lifted = lifted
        if self.power:
            self.power.setVisible(not lifted)
        self.update()

    def refresh(self):
        """After a knob or the switch changed."""
        slot, self._art = self.slot, None
        self.setAccessibleName(t(f"Espaço {slot.place}: vazio", f"Block {slot.place}: empty") if slot.effect is None else
                               f"{slot.place}: {slot.effect.name}, {self.state}")
        if self.power:
            self.power.describe()
        self.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.power:
            self.power.setGeometry(2, self.HEIGHT - self.FOOT + 1, self.width() - 4, self.FOOT - 3)

    @property
    def state(self):
        return t("Ligado", "On") if self.slot.on else t("Desligado", "Off")

    def sizeHint(self):
        return QSize(self.minimumWidth(), self.HEIGHT)

    def _picture(self):
        key = (self.width(), self.devicePixelRatioF())
        if self._art is None or self._art[0] != key:
            self._art = key, art(self.slot, self.width() - 14, self.ART, key[1])
        return self._art[1]

    def _text(self, p, y, h, text, colour, points, weight=QFont.Normal):
        f = QFont(self.font())
        f.setPointSizeF(points)
        f.setWeight(weight)
        p.setFont(f)
        p.setPen(QColor(colour))
        r = QRectF(5, y, self.width() - 10, h)
        p.drawText(r, Qt.AlignCenter, p.fontMetrics().elidedText(text, Qt.ElideRight, int(r.width())))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s, empty = self.slot, self.slot.effect is None
        if self.lifted:
            p.setPen(QPen(QColor(theme.ACCENT), 2, Qt.DashLine))
            p.setBrush(QColor(242, 178, 76, 30))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 10, 10)
            return
        lit = self.isChecked() or self.hasFocus() or self.target
        p.setPen(QPen(QColor(theme.ACCENT if lit else "#a98f78" if empty else theme.BORDER2), 2, Qt.DashLine if empty else Qt.SolidLine))
        p.setBrush(QColor(16, 17, 20, 184) if empty else QColor(theme.PANEL))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 10, 10)
        self._text(p, 9, 18, s.place, "#c5c8cf", 9)
        if empty:
            self._text(p, 38, 20, t("Vazio", "Empty"), "#c5c8cf", 9)
            if self.row and self.row.drag_enabled:   # an effect can be put here
                self._text(p, 96, 60, "+", "#c5c8cf", 24)
            return
        pix, ratio = self._picture(), self.devicePixelRatioF()
        w, h = pix.width() / ratio, pix.height() / ratio
        p.setOpacity(1 if s.on else 0.35)
        p.drawPixmap(QPointF((self.width() - w) / 2, 33 + (self.ART - h) / 2), pix)
        p.setOpacity(1)
        self._text(p, 162, 22, s.effect.name, "#ffffff", 10, QFont.Bold)
        self._text(p, 184, 18, GROUPS[s.effect.group][0], "#c5c8cf", 9)
        top = self.HEIGHT - self.FOOT
        p.setPen(QPen(QColor(theme.BORDER2), 1))
        p.drawLine(QPointF(2, top), QPointF(self.width() - 2, top))


class ChainRow(QWidget):
    """The cards in a row. While one is dragged the others slide to show the new order: dropped on the middle of another,
    swapped(a, b); between two, moved(a, the place it gets)."""
    GAP = 8
    swapped = Signal(int, int)
    moved = Signal(int, int)
    dragged_to = Signal(int)                         # x, to keep it in sight

    def __init__(self):
        super().__init__()
        self.setObjectName("chainRow")
        self.setStyleSheet("QWidget#chainRow { background: transparent; }")
        self.cards, self.drag_enabled = [], False
        self.floating = self.plan = self.slide = self.target = None
        self.order = []
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(self.GAP)
        for k in range(SLOTS):
            self.grid.setColumnStretch(k, 1)
            self.grid.setColumnMinimumWidth(k, 98)

    def set_cards(self, cards):
        self.cancel()
        for c in self.cards:
            self.grid.removeWidget(c)
            c.hide()
            c.deleteLater()
        self.cards = cards
        for c in cards:
            c.row = self
            self.grid.addWidget(c, 0, c.slot.at - 1, 1, c.slot.span)

    def start(self, card, press):
        lab = QLabel(self)
        lab.setPixmap(card.grab())
        lab.setFixedSize(card.size())
        lab.setAttribute(Qt.WA_TransparentForMouseEvents)
        shadow = QGraphicsDropShadowEffect(lab)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 200))
        lab.setGraphicsEffect(shadow)
        lab.move(card.pos())
        lab.show()
        self.floating = (self.cards.index(card), lab, press.x())
        self.order, self.plan = list(range(len(self.cards))), None
        self.left = min(c.x() for c in self.cards)
        card.set_lifted(True)

    def _xs(self, order):
        out, x = {}, self.left
        for k in order:
            out[k] = x
            x += self.cards[k].width() + self.GAP
        return out

    def move_to(self, x):
        a, lab, dx = self.floating
        lab.move(max(0, min(self.width() - lab.width(), x - dx)), lab.y())
        lab.raise_()
        self.dragged_to.emit(x)
        spans = {k: (left, left + self.cards[k].width()) for k, left in self._xs(self.order).items()}
        plan = plan_drop(x, self.order, a, spans, (), self.GAP / 2)
        if plan is None or plan == self.plan:
            return
        self.plan = plan
        self._mark(self.cards[plan[1]] if plan[0] == "swap" else None)
        if plan[0] == "order" and plan[1] != self.order:
            self.order = plan[1]
            if self.slide:
                self.slide.stop()
            self.slide = QParallelAnimationGroup(self)
            for k, left in self._xs(self.order).items():
                an = QPropertyAnimation(self.cards[k], b"pos", self.slide)
                an.setDuration(160)
                an.setEndValue(QPoint(left, self.cards[k].y()))
                an.setEasingCurve(QEasingCurve.OutCubic)
                self.slide.addAnimation(an)
            self.slide.start()

    def _mark(self, card):
        for c, on in ((self.target, False), (card, True)):
            if c is not None:
                c.target = on
                c.update()
        self.target = card

    def cancel(self):
        """Puts everything back; (the card, the plan) of the drag that was going on, or None."""
        if self.floating is None:
            return None
        (a, lab, _), plan = self.floating, self.plan
        self.floating = self.plan = None
        if self.slide:
            self.slide.stop()
            self.slide = None
        lab.hide()
        lab.deleteLater()
        self._mark(None)
        self.cards[a].set_lifted(False)
        self.grid.invalidate()
        self.grid.activate()
        return a, plan

    def drop(self):
        a, plan = self.cancel() or (None, None)
        if plan is None:
            return
        if plan[0] == "swap":
            self.swapped.emit(a, plan[1])
        elif plan[1].index(a) != a:
            self.moved.emit(a, plan[1].index(a))
