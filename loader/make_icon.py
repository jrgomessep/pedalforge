"""make_icon.py - draws PedalForge's icon (loader/icon.ico).

An anvil with an orange impulse response rising from it ("forging" the sound) and a
spark, on a dark rounded square with a thin orange border. Two drawings: the full
one for 48 px and up, and a simpler one for 16-32 px (bigger anvil, short thick
wave, no spark), since the full wave vanishes at taskbar sizes. Everything is
drawn 4x larger and scaled down, so the edges are smooth. Run it again after
changing the drawing:

    python loader/make_icon.py
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
SIZE = 1024
SS = 4                                   # supersampling
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
SMALL = 32                               # this size and below use the simple drawing
BG_TOP, BG_BOTTOM = (58, 62, 74), (30, 32, 39)
BORDER = (247, 127, 38)
ORANGE = (255, 138, 44)
STEEL, STEEL_TOP = (204, 210, 219), (240, 242, 246)
SPARK = (255, 214, 150)


def _bg(n, border):
    """Rounded dark square with a vertical gradient and an orange border (n = canvas size)."""
    k = n / SIZE
    grad = Image.new("RGBA", (n, n))
    g = ImageDraw.Draw(grad)
    for y in range(n):
        t = y / (n - 1)
        g.line((0, y, n, y), fill=tuple(int(a + (b - a) * t) for a, b in zip(BG_TOP, BG_BOTTOM)) + (255,))
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    pad, r = 24 * k, 220 * k
    if border:
        ImageDraw.Draw(im).rounded_rectangle((pad, pad, n - pad, n - pad), radius=r, fill=BORDER)
        pad, r = pad + border * k, r - border * k
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).rounded_rectangle((pad, pad, n - pad, n - pad), radius=r, fill=255)
    im.paste(grad, (0, 0), mask)
    return im


def _anvil(d, k, x0, y0, w):
    """Anvil whose top face starts at (x0, y0) and is w wide (in 1024 units, scaled by k)."""
    s = w / 690
    P = lambda pts: [((x0 + (x - 170) * s) * k, (y0 + (y - 470) * s) * k) for x, y in pts]
    d.polygon(P([(170, 520), (330, 470), (840, 470), (860, 540), (720, 560), (690, 640), (600, 640),
                 (600, 700), (760, 780), (760, 850), (270, 850), (270, 780), (430, 700), (430, 640),
                 (380, 640), (360, 580), (170, 560)]), fill=STEEL)
    d.polygon(P([(330, 470), (840, 470), (860, 540), (720, 560), (360, 580), (170, 560), (170, 520)]), fill=STEEL_TOP)


def _wave(d, k, x0, x1, ymid, amp, width, cycles, decay=5.0):
    """Impulse response: a spike, then a decaying oscillation. Stroked by stamping discs along it
    (ImageDraw.line leaves spikes at the joints of a thick curve)."""
    pts = []
    for i in range(6001):
        t = i / 6000
        if t < 0.08:
            y = ymid - amp * (t / 0.08)
        else:
            u = (t - 0.08) / 0.92
            y = ymid - amp * math.exp(-decay * u) * math.cos(2 * math.pi * cycles * u)
        pts.append(((x0 + (x1 - x0) * t) * k, y * k))
    r = width * k / 2
    last = None
    for x, y in pts:
        if last is None or math.hypot(x - last[0], y - last[1]) >= r / 6:
            d.ellipse((x - r, y - r, x + r, y + r), fill=ORANGE)
            last = (x, y)


def _spark(d, k, cx, cy, r):
    pts = []
    for i in range(8):
        a = math.pi / 4 * i - math.pi / 2
        rr = r if i % 2 == 0 else r * 0.3
        pts.append(((cx + rr * math.cos(a)) * k, (cy + rr * math.sin(a)) * k))
    d.polygon(pts, fill=SPARK)


def draw():
    """The full drawing, 1024 px."""
    n = SIZE * SS
    im = _bg(n, border=18)
    d = ImageDraw.Draw(im)
    _anvil(d, SS, 170, 500, 690)
    _wave(d, SS, 200, 820, 345, 185, 40, 6)
    _spark(d, SS, 800, 205, 80)
    return im.resize((SIZE, SIZE), Image.LANCZOS)


def draw_small():
    """The simple drawing for 16-32 px, 1024 px: bigger anvil, short thick wave, no spark."""
    n = SIZE * SS
    im = _bg(n, border=40)
    d = ImageDraw.Draw(im)
    _anvil(d, SS, 120, 520, 790)
    _wave(d, SS, 190, 830, 330, 200, 92, 2.5, decay=3.2)
    return im.resize((SIZE, SIZE), Image.LANCZOS)


def images():
    """{size: image} for every size in the .ico."""
    big, small = draw(), draw_small()
    return {s: (small if s <= SMALL else big).resize((s, s), Image.LANCZOS) for s in SIZES}


def main():
    ims = images()
    first = ims[SIZES[-1]]
    first.save(HERE / "icon.ico", sizes=[(s, s) for s in SIZES],
               append_images=[ims[s] for s in SIZES[:-1]])
    print(HERE / "icon.ico")


if __name__ == "__main__":
    main()
