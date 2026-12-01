"""make_icon.py - draws PedalForge's icon (loader/icon.ico).

An orange stompbox with two knobs, a screen showing an impulse response (the "IR")
and a footswitch, on a dark rounded square. Drawn at 1024 px and scaled down to
every size Windows uses (16 to 256 px). Run it again after changing the drawing:

    python loader/make_icon.py
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
SIZE = 1024
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
BG = (30, 32, 38, 255)
ORANGE = (240, 122, 40, 255)
STEEL = (196, 202, 210, 255)
STEEL_DARK = (150, 156, 165, 255)
WHITE = (245, 245, 245, 255)


def impulse(d, x0, x1, ymid, amp, color, width, decay=5.5, cycles=7.0):
    """A spike followed by a decaying oscillation."""
    pts = []
    for i in range(401):
        t = i / 400
        if t < 0.06:
            y = ymid - amp * (t / 0.06)
        else:
            u = (t - 0.06) / 0.94
            y = ymid - amp * math.exp(-decay * u) * math.cos(2 * math.pi * cycles * u)
        pts.append((x0 + (x1 - x0) * t, y))
    d.line(pts, fill=color, width=width, joint="curve")


def draw():
    im = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((24, 24, SIZE - 24, SIZE - 24), radius=200, fill=BG)
    d.rounded_rectangle((232, 150, 792, 900), radius=70, fill=ORANGE)        # pedal body
    for cx in (372, 652):                                                     # knobs
        d.ellipse((cx - 70, 210, cx + 70, 350), fill=BG)
        d.line((cx, 280, cx + 35, 225), fill=WHITE, width=18)
    d.rounded_rectangle((292, 410, 732, 640), radius=30, fill=BG)             # screen
    impulse(d, 320, 705, 540, 95, ORANGE, 22)
    d.ellipse((432, 700, 592, 860), fill=STEEL)                               # footswitch
    d.ellipse((462, 730, 562, 830), fill=STEEL_DARK)
    return im


def main():
    big = draw()
    big.save(HERE / "icon.ico", sizes=[(s, s) for s in SIZES])
    print(HERE / "icon.ico")


if __name__ == "__main__":
    main()
