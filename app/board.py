"""The pedalboard: each slot drawn as a pedal or an amp (looks from the mockup, no brand names
or logos), on wood, with cables between the jacks. Mouse wheel over a knob turns it, the
footswitch (or the amp's jewel light) turns the effect on and off, a click selects the slot."""
import math

from PySide6.QtCore import (QEasingCurve, QParallelAnimationGroup, QPoint, QPointF, QPropertyAnimation, QRect, QRectF,
                            QSize, Qt, Signal)
from PySide6.QtGui import (QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRegion,
                           QRadialGradient)
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QSizePolicy, QWidget

from . import effects, theme

# ------------------------------------------------------------------ looks
# pedal: ("pedal", shape, (c1, c2), ink, cap, knob indexes); amp: ("amp", layout, tolex, panel, grille, piping, cap, logo ink)
SHAPES = {
    "compact": dict(w=132, h=230, r=10, knob=26, title=15, sub="COMPACT"),
    "ts": dict(w=140, h=236, r=8, knob=30, title=15, sub="OVERDRIVE"),
    "mini": dict(w=112, h=200, r=8, knob=22, title=17, sub=""),
    "wide": dict(w=196, h=210, r=6, knob=34, title=22, sub=""),
    "tape": dict(w=224, h=232, r=8, knob=26, title=17, sub="TAPE ECHO"),
    "std": dict(w=132, h=214, r=10, knob=28, title=14, sub=""),
}
FORGE = ("pedal", "std", ("#26272c", "#17181b"), "#f2b24c", "black", [0, 1, 2, 3])
PEDAL_LOOKS = {
    "ZNR": ("pedal", "std", ("#4b5058", "#30343a"), "#f1f1f1", "black", [0, 1, 2]),
    "NoiseGate": ("pedal", "std", ("#4b5058", "#30343a"), "#f1f1f1", "black", [0, 1]),
    "DirtyGate": ("pedal", "std", ("#4b5058", "#30343a"), "#f1f1f1", "black", [0, 1]),
    "Comp": ("pedal", "compact", ("#3f7fd0", "#2a62ad"), "#101010", "boss", [0, 1, 2]),
    "M Comp": ("pedal", "mini", ("#eceef1", "#c4c7cc"), "#1d1d1d", "black", [0, 1, 2]),
    "CabIR": FORGE, "NAM": FORGE,
    "Booster": ("pedal", "mini", ("#f0f1f3", "#c4c7cc"), "#1d4f8f", "silver", [0, 1, 2]),
    "OverDrive": ("pedal", "compact", ("#f3d230", "#d9b514"), "#141414", "boss", [0, 1, 2]),
    "T Scream": ("pedal", "ts", ("#4aa057", "#2f7a3b"), "#f3f3e6", "black", [0, 1, 2]),
    "Governor": ("pedal", "compact", ("#f08a1d", "#cf6c0a"), "#141414", "boss", [0, 1, 2]),
    "Dist+": ("pedal", "mini", ("#f4cf22", "#d6ad0b"), "#141414", "black", [0, 1, 2]),
    "Dist 1": ("pedal", "compact", ("#f07a1c", "#d35e0a"), "#141414", "boss", [0, 1, 2]),
    "Squeak": ("pedal", "wide", ("#2a2a2c", "#141416"), "#f2f2f2", "black", [0, 1, 2]),
    "FuzzSmile": ("pedal", "wide", ("#5a8fd0", "#3a6fb0"), "#f5f5f5", "silver", [0, 1, 2]),
    "GreatMuff": ("pedal", "wide", ("#e3e5e8", "#a9adb3"), "#c21f1f", "black", [0, 1, 2]),
    "MetalWRLD": ("pedal", "compact", ("#3a3b3f", "#1f2023"), "#ff8a2a", "boss", [0, 1, 2]),
    "HotBox": ("pedal", "mini", ("#c42a2a", "#931a1a"), "#f3f3f3", "black", [0, 1, 2]),
    "Z Wild": ("pedal", "std", ("#fbfbf9", "#e2e2de"), "#111111", "black", [0, 1, 2]),
    "Chorus": ("pedal", "compact", ("#6cb6e0", "#3f8fc0"), "#141414", "boss", [0, 1, 2, 3]),
    "StereoCho": ("pedal", "std", ("#7cc8db", "#58a9be"), "#0f2a33", "cream", [0, 1, 2]),
    "Phaser": ("pedal", "mini", ("#f07428", "#cf5612"), "#2a1205", "black", [0]),
    "Comp+Phsr": ("pedal", "std", ("#f07428", "#cf5612"), "#2a1205", "black", [0, 1, 2]),
    "Flanger": ("pedal", "compact", ("#8d5bc8", "#6d3ea8"), "#f5f5f5", "boss", [0, 1, 2, 3]),
    "Tremolo": ("pedal", "compact", ("#3fae6b", "#2a8a50"), "#101010", "boss", [0, 1, 2]),
    "TheVibe": ("pedal", "wide", ("#2b2e33", "#16181b"), "#e7d6a8", "cream", [0, 1, 2]),
    "Delay": ("pedal", "compact", ("#f2f2f2", "#cfd1d4"), "#1d4f8f", "boss", [0, 1, 2]),
    "AnalogDly": ("pedal", "mini", ("#4f8a4a", "#356a31"), "#f3f3f3", "cream", [0, 1, 2]),
    "TapeEcho": ("pedal", "tape", ("#3c4b40", "#26312a"), "#f1ead2", "cream", [0, 1, 2]),
    "PitchDly": ("pedal", "std", ("#3a72b4", "#25528a"), "#ffffff", "black", [0, 1, 2]),
    "Hall": ("pedal", "std", ("#5d48a0", "#3f2f74"), "#ffffff", "cream", [0, 1, 2]),
    "Room": ("pedal", "std", ("#5d48a0", "#3f2f74"), "#ffffff", "cream", [0, 1, 2]),
    "Spring": ("pedal", "std", ("#5d48a0", "#3f2f74"), "#ffffff", "cream", [0, 1, 2]),
    "HD Reverb": ("pedal", "std", ("#5d48a0", "#3f2f74"), "#ffffff", "cream", [0, 1, 2]),
    "PedalVx": ("pedal", "wide", ("#2a2a2c", "#141416"), "#e8e8e8", "black", [0, 1]),
    "PedalCry": ("pedal", "wide", ("#2a2a2c", "#141416"), "#e8e8e8", "black", [0, 1]),
    "Cry": ("pedal", "wide", ("#2a2a2c", "#141416"), "#e8e8e8", "black", [0, 1, 2]),
}
AMP_LOOKS = {
    "FD COMBO": ("combo", "black", "black", "silver", None, "skirt", "#f4f4f4"),
    "FD VIBRO": ("combo", "black", "black", "silver", None, "skirt", "#f4f4f4"),
    "DELUXE-R": ("combo", "black", "black", "silver", None, "skirt", "#f4f4f4"),
    "US BLUES": ("combo", "tweed", "brown", "basket", None, "brown", "#3a2410"),
    "VX COMBO": ("combo", "black", "copper", "wine", "#d9c8a0", "cream", "#e8d9b0"),
    "VX JMI": ("combo", "black", "copper", "wine", "#d9c8a0", "cream", "#e8d9b0"),
    "BG CRUNCH": ("combo", "black", "black", "black", None, "black", "#d8d8d8"),
    "BG DRIVE": ("combo", "black", "black", "black", None, "black", "#d8d8d8"),
    "MATCH 30": ("combo", "cream", "cream", "basket", None, "cream", "#3a2a1a"),
    "TONE CITY": ("combo", "black", "cream", "wine", "#e9dfc6", "black", "#f0e6cc"),
    "TW ROCK": ("combo", "black", "silver", "silver", None, "black", "#1c1c1c"),
    "B-BREAKER": ("combo", "black", "gold", "basket", "#ececec", "gold", "#1c1c1c"),
    "CAR DRIVE": ("combo", "black", "black", "black", None, "silver", "#d8d8d8"),
    "HW STACK": ("stack", "black", "silver", "silver", None, "black", "#1c1c1c"),
    "MS 1959": ("stack", "black", "gold", "basket", "#ececec", "gold", "#1c1c1c"),
    "MS CRUNCH": ("stack", "black", "gold", "basket", "#ececec", "gold", "#1c1c1c"),
    "MS DRIVE": ("stack", "black", "gold", "basket", "#ececec", "gold", "#1c1c1c"),
    "TANGERINE": ("stack", "orange", "cream", "basket", None, "black", "#f4ead2"),
    "DZ DRIVE": ("stack", "black", "black", "black", None, "black", "#d8d8d8"),
    "BGN DRIVE": ("stack", "black", "cream", "black", None, "black", "#f0e6cc"),
    "ALIEN": ("stack", "black", "black", "black", "#9aa0a7", "silver", "#d8d8d8"),
    "REVO-1": ("stack", "black", "silver", "black", None, "black", "#d8d8d8"),
}
AMP_KNOBS = [0, 3, 4, 5, 6, 2]                     # Gain, Trebl, Middl, Bass, Prese, Level
TOLEX = {"black": ("#232326", "#151517"), "tweed": ("#d6b77a", "#a8854a"), "cream": ("#efe4c8", "#cdbf9c"),
         "orange": ("#e06a22", "#b44e12")}
PANELS = {"black": ("#1a1a1a", "#0e0e0e", "#f2f2f2"), "gold": ("#f4dc90", "#c39a3c", "#2a1d05"),
          "cream": ("#f3ead2", "#d9cdab", "#3a2a1a"), "silver": ("#e6e8eb", "#aeb3b9", "#1a1a1a"),
          "brown": ("#8a5a34", "#5e3a1e", "#f3e6c8"), "copper": ("#c98a4a", "#8e5a28", "#1e1206")}
GRILLES = {"silver": ("#dadde1", "#9aa0a7"), "black": ("#2e2e30", "#121214"), "wine": ("#7e2434", "#4a121c"),
           "basket": ("#d9ccae", "#968a71")}
CAPS = {"black": ("#4a4a4a", "#0d0d0d", "#f2f2f2"), "boss": ("#5c5c5c", "#111111", "#f2f2f2"),
        "cream": ("#fbf6e6", "#cfc6a8", "#222222"), "silver": ("#ffffff", "#9aa0a7", "#222222"),
        "gold": ("#fff1c2", "#b8902e", "#222222"), "brown": ("#9a6a46", "#3a2010", "#f3e6c8"),
        "skirt": ("#dfe2e6", "#151515", "#f2f2f2")}
PEDAL_ZOOM, AMP_ZOOM = 0.8, 0.7
COL_MIN, GAP, STRIP_H, CABLE_TOP = 144, 22, 50, 46


def look_for(effect):
    if effect.cat == "amp":
        return ("amp",) + AMP_LOOKS.get(effect.name, ("combo", "black", "black", "black", None, "black", "#d8d8d8"))
    if effect.name in PEDAL_LOOKS:
        return PEDAL_LOOKS[effect.name]
    c = QColor(effect.colour)
    return ("pedal", "std", (c.lighter(118).name(), c.darker(125).name()), "#f4f4f4", "black", [0, 1, 2])


def size_of(look):
    if look[0] == "pedal":
        s = SHAPES[look[1]]
        return s["w"], s["h"], PEDAL_ZOOM
    return (296, 262, AMP_ZOOM) if look[1] == "stack" else (296, 245, AMP_ZOOM)


def lin(x0, y0, x1, y1, c0, c1):
    g = QLinearGradient(x0, y0, x1, y1)
    g.setColorAt(0, QColor(c0))
    g.setColorAt(1, QColor(c1))
    return QBrush(g)


def weave(p, rect, a, b):
    p.fillRect(rect, QColor(a))
    p.save()
    p.setClipRect(rect)
    pen = QPen(QColor(b), 1.4)
    p.setPen(pen)
    x0, y0, w, h = rect.left(), rect.top(), rect.width(), rect.height()
    for k in range(-int(h), int(w), 4):
        p.drawLine(QPointF(x0 + k, y0), QPointF(x0 + k + h, y0 + h))
        p.drawLine(QPointF(x0 + k + h, y0), QPointF(x0 + k, y0 + h))
    p.restore()


class SlotWidget(QWidget):
    """One slot of the board. Coordinates: the look is drawn unscaled and scaled by its zoom."""
    selected = Signal(int)
    toggled = Signal(int)
    turned = Signal(int, int, int)                  # slot, knob index, +1/-1
    drag_started = Signal(int, QPoint)              # slot, position in the board
    drag_moved = Signal(QPoint)
    drag_ended = Signal(QPoint)
    move_requested = Signal(int, int)               # keyboard: Ctrl+Left/Right swaps with the neighbour

    def __init__(self, slot):
        super().__init__()
        self.slot = slot
        self.effect = None
        self.knobs = []
        self.on = True
        self.chosen = False
        self.active_knob = None
        self.stage_h = 200
        self.hits = []                              # [(QRectF in widget coords, ("knob", k) | ("switch",))]
        self.look = ("pedal", "std", ("#26272c", "#17181b"), "#f4f4f4", "black", [])
        w, h, z = size_of(self.look)
        self.dims = (w, h, z, w * z, h * z, max(COL_MIN, math.ceil(w * z)))
        self.lifted = False                         # being dragged: an outline stays in its place
        self.drop_target = False                    # a dragged pedal would land here
        self.press = None
        self.dragging = False
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)

    def set_state(self, effect, knobs, on, chosen, active_knob=None):
        self.effect, self.knobs, self.on, self.chosen = effect, list(knobs), on, chosen
        self.active_knob = active_knob
        self.look = look_for(effect)
        w, h, z = size_of(self.look)
        self.dims = (w, h, z, w * z, h * z, max(COL_MIN, math.ceil(w * z)))
        self.setAccessibleName(f"Slot {self.slot + 1}: {effect.name}, {'ligado' if on else 'desligado'}")
        self.updateGeometry()
        self.update()

    def col_width(self):
        return self.dims[5]

    def scaled_height(self):
        return self.dims[4]

    def jacks(self):
        """x of the input and output jacks in widget coords, and their y."""
        w, h, z, bw, bh, col = self.dims
        off = (col - bw) / 2
        return off + 21, off + bw - 21

    def sizeHint(self):
        return QSize(self.dims[5], self.stage_h + STRIP_H + 12)

    def minimumSizeHint(self):
        return self.sizeHint()

    # ------------------------------------------------------------ painting
    def paintEvent(self, e):
        if self.effect is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h, z, bw, bh, col = self.dims
        off = (col - bw) / 2
        self.hits = []
        if self.chosen:
            p.setPen(QPen(QColor(theme.ACCENT), 3))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(off - 6, -0 + 1.5, bw + 12, bh + 5), 12, 12)
        if self.lifted:
            p.setPen(QPen(QColor(240, 228, 210, 130), 2, Qt.DashLine))
            p.setBrush(QColor(0, 0, 0, 60))
            p.drawRoundedRect(QRectF(off + 2, 6, bw - 4, bh - 4), 10, 10)
            self._strip(p, col)
            return
        if self.drop_target:
            p.setPen(QPen(QColor(theme.ACCENT), 3, Qt.DashLine))
            p.setBrush(QColor(242, 178, 76, 40))
            p.drawRoundedRect(QRectF(off - 6, 1.5, bw + 12, bh + 5), 12, 12)
        p.save()
        p.translate(off, 4)
        p.scale(z, z)
        if not self.on:
            p.setOpacity(0.62)
        if self.effect.id == effects.THRU:
            self._empty(p, w, h)
        elif self.look[0] == "amp":
            self._amp(p, w, h)
        else:
            self._pedal(p, w, h)
        p.restore()
        self.hits = [(QRectF(off + r.left() * z, 4 + r.top() * z, r.width() * z, r.height() * z), what)
                     for r, what in self.hits]
        self._strip(p, col)

    def _empty(self, p, w, h):
        """Empty slot (THRU): a dashed outline where a pedal can go."""
        pen = QPen(QColor(240, 228, 210, 110), 2, Qt.DashLine)
        p.setPen(pen)
        p.setBrush(QColor(0, 0, 0, 50))
        p.drawRoundedRect(QRectF(4, 4, w - 8, h - 8), 12, 12)
        f = QFont(self.font())
        f.setPixelSize(15)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(240, 228, 210, 170))
        p.drawText(QRectF(0, h / 2 - 34, w, 30), Qt.AlignCenter, "+")
        f.setPixelSize(12)
        p.setFont(f)
        p.drawText(QRectF(0, h / 2 - 6, w, 40), Qt.AlignHCenter | Qt.AlignTop, "slot vazio\nescolha na biblioteca")

    def _knob(self, p, cx, cy, size, k, ink, cap, font_px, label=True):
        if k >= len(self.knobs) or k >= len(self.effect.params):
            return
        name, mx, _ = self.effect.params[k]
        v = self.knobs[k]
        c0, c1, ptr = CAPS[cap]
        r = size / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 120))
        p.drawEllipse(QPointF(cx, cy + 2), r, r)
        g = QRadialGradient(QPointF(cx - r * 0.25, cy - r * 0.3), r * 1.3)
        g.setColorAt(0, QColor(c0))
        g.setColorAt(0.75, QColor(c1))
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(cx, cy), r, r)
        if cap == "skirt":
            p.setBrush(QColor("#9ca1a7"))
            p.drawEllipse(QPointF(cx, cy), r * 0.55, r * 0.55)
        ang = math.radians(-135 + 270 * (v / mx if mx else 0))
        p.setPen(QPen(QColor(ptr), 2.2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(cx + math.sin(ang) * r * 0.2, cy - math.cos(ang) * r * 0.2),
                   QPointF(cx + math.sin(ang) * (r - 2), cy - math.cos(ang) * (r - 2)))
        active = self.active_knob == k
        if active:
            p.setPen(QPen(QColor(242, 178, 76, 230), 2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(cx, cy), r + 2, r + 2)
        if label:
            f = QFont(self.font())
            f.setPixelSize(font_px)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(ink))
            text = str(effects.shown(name, v)) if active else name.upper()
            p.drawText(QRectF(cx - 30, cy + r + 2, 60, font_px + 4), Qt.AlignHCenter | Qt.AlignTop, text)
        self.hits.append((QRectF(cx - r - 3, cy - r - 3, size + 6, size + 6), ("knob", k)))

    def _pedal(self, p, w, h):
        _, shape, (c1, c2), ink, cap, idxs = self.look
        S = SHAPES[shape]
        body = QRectF(0, 0, w, h)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 110))
        p.drawRoundedRect(body.translated(0, 6), S["r"], S["r"])
        p.setBrush(lin(0, 0, 0, h, c1, c2))
        p.drawRoundedRect(body, S["r"], S["r"])
        p.setPen(QPen(QColor(255, 255, 255, 80), 1))
        p.drawLine(QPointF(S["r"], 1), QPointF(w - S["r"], 1))
        idxs = [k for k in idxs if k < len(self.effect.params)]
        many = len(idxs) > 3
        top = 14
        if shape == "tape":
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#141414"))
            p.drawRoundedRect(QRectF(12, 12, w - 24, 76), 4, 4)
            for x in (w * 0.28, w * 0.72):
                p.setBrush(QColor("#7a5530"))
                p.drawEllipse(QPointF(x, 50), 27, 27)
                p.setBrush(QColor("#1a1a1a"))
                p.drawEllipse(QPointF(x, 50), 8, 8)
                p.setBrush(QColor("#d5d8dc"))
                p.drawEllipse(QPointF(x, 50), 4, 4)
            top = 100
        size = S["knob"] - (6 if many else 0)
        n = len(idxs)
        if n:
            per_row = 4 if many and shape in ("wide", "tape") else (2 if many else n)
            rows = [idxs[i:i + per_row] for i in range(0, n, per_row)]
            y = top + size / 2
            for row in rows:
                gap = (w - 16) / len(row)
                for j, k in enumerate(row):
                    small = shape == "ts" and len(row) == 3 and j == 1
                    s = size - (6 if small else 0)
                    self._knob(p, 8 + gap * (j + 0.5), y + (14 if small else 0), s, k, ink, cap, 9)
                y += size + 22
            top = y - size / 2 - 6 + (12 if shape == "ts" else 0)
        # LED
        led_y = top + 6
        p.setPen(Qt.NoPen)
        if self.on:
            g = QRadialGradient(QPointF(w / 2, led_y), 9)
            g.setColorAt(0, QColor(255, 77, 51, 200))
            g.setColorAt(1, QColor(255, 77, 51, 0))
            p.setBrush(QBrush(g))
            p.drawEllipse(QPointF(w / 2, led_y), 9, 9)
        p.setBrush(QColor("#ff4d33" if self.on else "#4a2420"))
        p.drawEllipse(QPointF(w / 2, led_y), 4.5, 4.5)
        # name plate
        title_ink = "#1e3d24" if shape == "ts" else ink
        plate = QRectF(8, led_y + 10, w - 16, S["title"] + (14 if S["sub"] else 6))
        if shape == "ts":
            plate = QRectF(10, led_y + 12, w - 20, S["title"] + 20)
            p.setBrush(lin(0, plate.top(), 0, plate.bottom(), "#ebe6d4", "#cdc6ad"))
            p.drawRoundedRect(plate, 3, 3)
        f = QFont(self.font())
        f.setPixelSize(S["title"])
        f.setWeight(QFont.Black)
        p.setFont(f)
        p.setPen(QColor(title_ink))
        name = self.effect.name.upper() if shape in ("wide", "tape", "std") else self.effect.name
        tr = QRectF(plate.left(), plate.top() + (3 if shape == "ts" else 0), plate.width(), S["title"] + 4)
        p.drawText(tr, Qt.AlignHCenter | Qt.AlignVCenter | Qt.TextSingleLine,
                   p.fontMetrics().elidedText(name, Qt.ElideRight, int(plate.width())))
        if S["sub"]:
            f.setPixelSize(8)
            f.setWeight(QFont.Bold)
            f.setLetterSpacing(QFont.AbsoluteSpacing, 1.5)
            p.setFont(f)
            p.drawText(QRectF(plate.left(), tr.bottom(), plate.width(), 10), Qt.AlignHCenter, S["sub"])
        # footswitch
        if shape == "compact":
            fr = QRectF(0, h * 0.56, w, h * 0.44)
            path = QPainterPath()
            path.addRoundedRect(fr, S["r"], S["r"])
            p.setPen(Qt.NoPen)
            p.setBrush(lin(0, fr.top(), 0, fr.bottom(), c2, c1))
            p.drawPath(path)
            p.setPen(QPen(QColor(0, 0, 0, 60), 2))
            for x in range(6, int(w) - 4, 7):
                p.drawLine(QPointF(x, fr.top() + 6), QPointF(x, fr.bottom() - 6))
            p.setPen(QPen(QColor(0, 0, 0, 100), 3))
            p.drawLine(QPointF(0, fr.top()), QPointF(w, fr.top()))
            self.hits.append((fr, ("switch",)))
        elif shape == "ts":
            fr = QRectF(w / 2 - 35, h - 50, 70, 34)
            p.setPen(QPen(QColor(0, 0, 0, 110), 2))
            p.setBrush(lin(0, fr.top(), 0, fr.bottom(), "#eef0f2", "#9aa0a6"))
            p.drawRoundedRect(fr, 4, 4)
            self.hits.append((fr, ("switch",)))
        else:
            c = QPointF(w / 2, h - 32)
            p.setPen(QPen(QColor(0, 0, 0, 110), 3))
            g = QRadialGradient(QPointF(c.x() - 5, c.y() - 5), 22)
            g.setColorAt(0, QColor("#f4f5f7"))
            g.setColorAt(0.6, QColor("#9ea2a9"))
            g.setColorAt(1, QColor("#6d7178"))
            p.setBrush(QBrush(g))
            p.drawEllipse(c, 18, 18)
            self.hits.append((QRectF(c.x() - 22, c.y() - 22, 44, 44), ("switch",)))

    def _amp(self, p, w, h):
        _, layout, tolex, panel, grille, piping, cap, logo_ink = self.look
        stack = layout == "stack"
        t0, t1 = TOLEX[tolex]
        pa, pb, ink = PANELS[panel]
        ga, gb = GRILLES[grille]
        p.setPen(Qt.NoPen)
        p.setBrush(lin(0, 0, 0, 9, "#2a2a2a", "#0e0e0e"))
        hw = 90 if stack else 80
        p.drawRoundedRect(QRectF((w - hw) / 2, 0, hw, 10), 4, 4)
        head_h = 82 if stack else 236
        head = QRectF(0, 9, w, head_h)

        def box(r):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 120))
            p.drawRoundedRect(r.translated(0, 6), 9, 9)
            p.setBrush(lin(0, r.top(), 0, r.bottom(), t0, t1))
            p.drawRoundedRect(r, 9, 9)
            p.setPen(QPen(QColor(255, 255, 255, 46), 1))
            p.drawLine(QPointF(r.left() + 9, r.top() + 1), QPointF(r.right() - 9, r.top() + 1))
        box(head)
        panel_r = QRectF(9, 18, w - 18, (head_h - 18) if stack else 58)
        p.setPen(QPen(QColor(0, 0, 0, 100), 1))
        p.setBrush(lin(0, panel_r.top(), 0, panel_r.bottom(), pa, pb))
        p.drawRoundedRect(panel_r, 4, 4)
        ks = [k for k in AMP_KNOBS if k < len(self.effect.params)]
        span = panel_r.width() - 36
        for j, k in enumerate(ks):
            cx = panel_r.left() + 12 + span * (j + 0.5) / len(ks)
            self._knob(p, cx, panel_r.top() + (panel_r.height() / 2 - 8 if stack else 17), 19, k, ink, cap, 9)
        jc = QPointF(panel_r.right() - 14, panel_r.center().y() - (0 if stack else 4))
        p.setPen(QPen(QColor("#8a8f96"), 2))
        if self.on:
            g = QRadialGradient(jc, 14)
            g.setColorAt(0, QColor(255, 77, 51, 160))
            g.setColorAt(1, QColor(255, 77, 51, 0))
            p.setBrush(QBrush(g))
            p.drawEllipse(jc, 13, 13)
        p.setBrush(QColor("#ff3b1f" if self.on else "#3a1a16"))
        p.drawEllipse(jc, 7, 7)
        self.hits.append((QRectF(jc.x() - 12, jc.y() - 12, 24, 24), ("switch",)))

        def grille_at(r):
            weave(p, r, ga, gb)
            p.setPen(QPen(QColor(piping), 3) if piping else QPen(QColor(0, 0, 0, 110), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r, 4, 4)
            f = QFont(self.font())
            f.setPixelSize(14)
            f.setWeight(QFont.Black)
            f.setItalic(True)
            p.setFont(f)
            p.setPen(QColor(0, 0, 0, 110))
            p.drawText(QPointF(r.left() + 13, r.top() + 23), self.effect.name)
            p.setPen(QColor(logo_ink))
            p.drawText(QPointF(r.left() + 12, r.top() + 22), self.effect.name)
        if stack:
            cab = QRectF(0, 9 + head_h + 3, w, 168)
            box(cab)
            grille_at(cab.adjusted(9, 9, -9, -9))
        else:
            grille_at(QRectF(9, panel_r.bottom() + 8, w - 18, head.bottom() - panel_r.bottom() - 17))

    def _strip(self, p, col):
        r = QRectF(1, self.stage_h + 12, col - 2, STRIP_H - 6)
        p.setOpacity(1)
        p.setPen(QPen(QColor(theme.ACCENT if self.chosen else "#2a2b30"), 1))
        p.setBrush(QColor("#2a2418" if self.chosen else QColor(12, 12, 14, 220)))
        p.drawRoundedRect(r, 6, 6)
        f = QFont(self.font())
        f.setPixelSize(13)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#f3f4f6"))
        p.drawText(r.adjusted(10, 5, -8, 0), Qt.AlignLeft | Qt.AlignTop,
                   p.fontMetrics().elidedText(self.effect.name, Qt.ElideRight, int(r.width() - 18)))
        f.setPixelSize(11)
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor("#b4b7bf"))
        cost = f"{self.effect.cost:.2f}".replace(".", ",") if self.effect.id != effects.THRU else "0"
        text = f"{self.effect.cat_label} · slot {self.slot + 1} · {cost}"
        p.drawText(r.adjusted(10, 0, -8, -5), Qt.AlignLeft | Qt.AlignBottom,
                   p.fontMetrics().elidedText(text, Qt.ElideMiddle, int(r.width() - 18)))

    # ------------------------------------------------------------ input
    def _hit(self, pos):
        for r, what in self.hits:
            if r.contains(QPointF(pos)):
                return what
        return None

    def pedal_rect(self):
        """Where the pedal itself is drawn (without the label strip), in widget coords."""
        return QRect(0, 0, self.dims[5], int(self.stage_h + 2))

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        what = self._hit(e.position())
        self.press = (e.position().toPoint(), what)
        self.dragging = False
        if what and what[0] == "switch":
            self.toggled.emit(self.slot)
        self.selected.emit(self.slot)

    def mouseReleaseEvent(self, e):
        if self.dragging:
            self.dragging = False
            self.drag_ended.emit(self.mapToParent(e.position().toPoint()))
        self.press = None

    def wheelEvent(self, e):
        what = self._hit(e.position())
        if what and what[0] == "knob" and e.angleDelta().y():
            self.turned.emit(self.slot, what[1], 1 if e.angleDelta().y() > 0 else -1)
            e.accept()
        else:
            e.ignore()

    def mouseMoveEvent(self, e):
        if self.press and e.buttons() & Qt.LeftButton:
            pos = e.position().toPoint()
            start, what = self.press
            if self.dragging:
                self.drag_moved.emit(self.mapToParent(pos))
                return
            if (pos - start).manhattanLength() > 8 and not (what and what[0] == "knob"):
                self.dragging = True
                self.setCursor(Qt.ClosedHandCursor)
                self.drag_started.emit(self.slot, self.mapToParent(start))
                self.drag_moved.emit(self.mapToParent(pos))
            return
        what = self._hit(e.position())
        if what and what[0] == "knob" and what[1] < len(self.effect.params):
            name, mx, _ = self.effect.params[what[1]]
            self.setToolTip(f"{name}: {effects.shown(name, self.knobs[what[1]])} (de {effects.shown(name, mx)}) · "
                            "roda do mouse gira")
            self.setCursor(Qt.SizeVerCursor)
        else:
            self.setToolTip("Clique para editar · arraste para trocar de lugar"
                            + (" · clique no footswitch para ligar/desligar" if what else ""))
            self.setCursor(Qt.PointingHandCursor if what else Qt.OpenHandCursor)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Space, Qt.Key_Return):
            self.toggled.emit(self.slot)
        elif e.modifiers() & Qt.ControlModifier and e.key() in (Qt.Key_Left, Qt.Key_Right):
            self.move_requested.emit(self.slot, self.slot + (1 if e.key() == Qt.Key_Right else -1))
        else:
            super().keyPressEvent(e)


class Board(QWidget):
    """Wood board with the 6 slots in a row and the cables between them. A pedal dragged onto
    another slot swaps places with it (animated); swapped(a, b) is sent when the animation ends."""
    swapped = Signal(int, int)

    def __init__(self, n=6):
        super().__init__()
        self.slots = [SlotWidget(k) for k in range(n)]
        self.floating = None                        # (slot, QLabel, offset) while dragging
        self.target = None
        self.anim = None
        for s in self.slots:
            s.drag_started.connect(self._drag_start)
            s.drag_moved.connect(self._drag_move)
            s.drag_ended.connect(self._drag_end)
            s.move_requested.connect(self._keyboard_move)
        row = QHBoxLayout(self)
        row.setContentsMargins(18, CABLE_TOP, 18, 10)
        row.setSpacing(GAP)
        for s in self.slots:
            row.addWidget(s, 0, Qt.AlignTop)
        row.addStretch(1)
        self.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)

    def relayout(self):
        stage = max(s.scaled_height() for s in self.slots) + 8
        for s in self.slots:
            s.stage_h = stage
            s.setFixedSize(s.sizeHint())
        self.setFixedHeight(int(stage + STRIP_H + 12 + CABLE_TOP + 10))
        self.update()

    # ------------------------------------------------------------ drag and swap
    def _lift(self, slot):
        """A floating copy of the slot's pedal, above everything, with a shadow."""
        s = self.slots[slot]
        lab = QLabel(self)
        r = s.pedal_rect()
        dpr = s.devicePixelRatioF()
        pm = QPixmap(int(r.width() * dpr), int(r.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)                     # grab() would paint a white background
        s.render(pm, QPoint(), QRegion(r), QWidget.RenderFlag.DrawChildren)
        lab.setPixmap(pm)
        lab.setFixedSize(r.size())
        lab.setAttribute(Qt.WA_TranslucentBackground)
        lab.setAttribute(Qt.WA_TransparentForMouseEvents)
        shadow = QGraphicsDropShadowEffect(lab)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 12)
        shadow.setColor(QColor(0, 0, 0, 170))
        lab.setGraphicsEffect(shadow)
        lab.move(s.pos())
        lab.show()
        lab.raise_()
        s.lifted = True
        s.update()
        return lab

    def _drag_start(self, slot, pos):
        if self.anim is not None or self.slots[slot].effect is None:
            return
        lab = self._lift(slot)
        self.floating = (slot, lab, pos - self.slots[slot].pos() + QPoint(0, 8))   # lifted a little
        self.update()

    def _slot_at(self, x):
        for s in self.slots:
            if s.x() - GAP / 2 <= x <= s.x() + s.width() + GAP / 2:
                return s.slot
        return None

    def _drag_move(self, pos):
        if not self.floating:
            return
        slot, lab, off = self.floating
        lab.move(pos - off)
        t = self._slot_at(pos.x())
        t = None if t == slot else t
        if t != self.target:
            if self.target is not None:
                self.slots[self.target].drop_target = False
                self.slots[self.target].update()
            self.target = t
            if t is not None:
                self.slots[t].drop_target = True
                self.slots[t].update()

    def _drag_end(self, pos):
        if not self.floating:
            return
        slot, lab, _ = self.floating
        self.floating = None
        target, self.target = self.target, None
        if target is not None:
            self.slots[target].drop_target = False
            self._animate_swap(slot, target, lab)
        else:                                       # dropped nowhere: back to its place
            self._animate([(lab, self.slots[slot].pos())], 180, lambda: self._finish([slot], [lab]))

    def swap_animated(self, a, b):
        """Swap slots a and b with the same animation as a drag on the board (signal chain)."""
        if a != b and self.anim is None and self.floating is None:
            self._animate_swap(a, b, self._lift(a))

    def _keyboard_move(self, a, b):
        if 0 <= b < len(self.slots) and self.anim is None:
            self._animate_swap(a, b, self._lift(a))

    def _new_x(self, a, b):
        """x of every slot after a and b swap places (the columns' widths swap too)."""
        widths = [s.width() for s in self.slots]
        widths[a], widths[b] = widths[b], widths[a]
        xs, x = [], self.slots[0].x()
        for w in widths:
            xs.append(x)
            x += w + GAP
        return xs

    def _animate_swap(self, a, b, lab_a):
        lab_b = self._lift(b)
        lab_a.raise_()
        xs = self._new_x(a, b)
        y = self.slots[a].y()
        self._animate([(lab_a, QPoint(xs[b], y)), (lab_b, QPoint(xs[a], y))], 300,
                      lambda: self._finish([a, b], [lab_a, lab_b], swap=(a, b)))

    def _animate(self, moves, ms, done):
        group = QParallelAnimationGroup(self)
        for lab, end in moves:
            an = QPropertyAnimation(lab, b"pos", group)
            an.setDuration(ms)
            an.setEndValue(end)
            an.setEasingCurve(QEasingCurve.OutBack if len(moves) == 1 else QEasingCurve.InOutCubic)
            group.addAnimation(an)
        group.finished.connect(done)
        self.anim = group
        group.start()

    def _finish(self, slots, labels, swap=None):
        self.anim = None
        if swap:
            self.swapped.emit(*swap)                # the editor updates the slots (and relayouts) first
        for k in slots:
            self.slots[k].lifted = False
            self.slots[k].update()
        for lab in labels:
            lab.hide()
            lab.deleteLater()
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        g = QLinearGradient(0, 0, r.width(), 0)
        for t, c in ((0, "#4f331f"), (0.28, "#6a4429"), (0.55, "#5a3a23"), (0.8, "#6d462a"), (1, "#523520")):
            g.setColorAt(t, QColor(c))
        p.fillRect(r, QBrush(g))
        p.setPen(QPen(QColor(0, 0, 0, 56), 2))
        for y in range(52, int(r.height()), 52):
            p.drawLine(0, y, int(r.width()), y)
        p.setPen(QPen(QColor(255, 255, 255, 7), 1))
        for x in range(0, int(r.width()), 9):
            p.drawLine(x, 0, x, int(r.height()))
        # cables over the top: from each output jack to the next input jack
        cord = QPen(QColor("#0f0f10"), 5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        jack_pts = []
        for s in self.slots:
            if s.effect is None:
                continue
            a, b = s.jacks()
            ox = s.x()
            amp = s.look[0] == "amp"
            y = s.y() + 4 + (9 * s.dims[2] if amp else 0)
            jack_pts.append((ox + a, ox + b, y))
        p.setPen(cord)
        p.setBrush(Qt.NoBrush)
        top = CABLE_TOP - 34
        for i, (ain, aout, y) in enumerate(jack_pts):
            if i == 0:
                path = QPainterPath(QPointF(0, top + 6))
                path.cubicTo(QPointF(ain - 30, top + 6), QPointF(ain, top), QPointF(ain, y - 2))
                p.drawPath(path)
            nxt = jack_pts[i + 1][0] if i + 1 < len(jack_pts) else r.width()
            ny = jack_pts[i + 1][2] if i + 1 < len(jack_pts) else top + 6
            path = QPainterPath(QPointF(aout, y - 2))
            path.cubicTo(QPointF(aout, top - 4), QPointF(nxt, top - 4), QPointF(nxt, ny - 2))
            p.drawPath(path)
        for ain, aout, y in jack_pts:
            for x in (ain, aout):
                p.setPen(QPen(QColor(0, 0, 0, 140), 1))
                p.setBrush(lin(x - 5, 0, x + 5, 0, "#7c8087", "#e3e5e8"))
                p.drawRoundedRect(QRectF(x - 5, y - 14, 10, 16), 2, 2)
