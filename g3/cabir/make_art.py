#!/usr/bin/env python3
"""
make_art.py - CabIR display art (128x64, 1 bit), made from the Z-Organ art
(Zoom RLE; G3 2.10 at 0xC0081C80, G5 1.20 at 0xC00AFD00, whose art also draws the
knobs; image struct with the knob boxes at x=31/54/77, y=11; work diary 28/11).

- labels on the black strip: "IR  HPF  LPF" (3x5 font from ZoomMultistompZDL, MIT)
- white panel: "CabIR" (5x7 scaled 2x), nothing below it

Outputs: cabir/cabir_art.rle (Zoom RLE), analysis/cabir_art.png (6x preview)
Usage: python cabir/make_art.py
"""
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
from zoom_rle import decode, encode, raw_to_pixels, pixels_to_raw   # noqa: E402
from g3_map_effects import Mem                                         # noqa: E402

SECTIONS = Path(os.environ.get("G3_SECTIONS") or os.environ.get("G3_SECOES",
                           Path(__file__).resolve().parent.parent / "work" / "sections_2.10"))
ZORGAN_ART = 0xC0081C80                      # G3 2.10 (the G5 1.20 has it at 0xC00AFD00)

F35 = {  # 3x5 (same as ZoomMultistompZDL's Canvas)
    "I": ["111", "010", "010", "010", "111"], "R": ["110", "101", "110", "101", "101"],
    "H": ["101", "101", "111", "101", "101"], "P": ["110", "101", "110", "100", "100"],
    "F": ["111", "100", "110", "100", "100"], "L": ["100", "100", "100", "100", "111"],
    "N": ["1001", "1101", "1011", "1001", "1001"], "M": ["10001", "11011", "10101", "10001", "10001"],
    "X": ["101", "101", "010", "101", "101"], "V": ["101", "101", "101", "101", "010"],
}
F57 = {
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "a": ["00000", "00000", "01110", "00001", "01111", "10001", "01111"],
    "b": ["10000", "10000", "11110", "10001", "10001", "10001", "11110"],
    "I": ["111", "010", "010", "010", "010", "010", "111"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "z": ["00000", "00000", "11111", "00010", "00100", "01000", "11111"],
    "i": ["1", "0", "1", "1", "1", "1", "1"],
    "o": ["00000", "00000", "01110", "10001", "10001", "10001", "01110"],
}


def text(p, s, x, y, source, color, scl=1, room=1):
    for ch in s:
        g = source[ch]
        for yy, row in enumerate(g):
            for xx, b in enumerate(row):
                if b == "1":
                    p[y + yy * scl:y + (yy + 1) * scl, x + xx * scl:x + (xx + 1) * scl] = color
        x += len(g[0]) * scl + room * scl
    return x


def width(s, source, scl=1, room=1):
    return sum(len(source[c][0]) * scl for c in s) + room * scl * (len(s) - 1)


def build_art(m, origin=ZORGAN_ART):
    """CabIR art from the Z-Organ art at origin in firmware m (Mem). Returns (rle, pixels)."""
    return custom_art(m, "CabIR", ("IR", "HPF", "LPF"), origin)


def custom_art(m, title, labels, origin=ZORGAN_ART):
    """Z-Organ art with `title` on the white panel (5x7 font, 2x) and up to 3 `labels` on the
    black strip, centred on the knob boxes (empty labels leave the strip blank)."""
    raw, _ = decode(m.raw(origin, 1200))
    p = raw_to_pixels(raw).copy()                 # 1 = ink (black)

    # black strip: erase "UPPER LOWER DRY" and write the labels centered in the boxes
    p[4:11, 26:104] = 1
    for cx, lab in zip((41, 64, 87), labels):
        w = width(lab, F35)
        text(p, lab, cx - w // 2, 5, F35, 0)

    # white panel: erase logo + keyboard
    p[30:57, 30:98] = 0
    for x in range(50, 79):                       # old switch arc below the panel: copy the border
        p[54:62, x] = p[54:62, 46]
    w = width(title, F57, scl=2)
    if w > 66:
        raise ValueError(f"title {title!r} too wide for the panel ({w} px)")
    text(p, title, 64 - w // 2, 31, F57, 1, scl=2)

    rle = encode(pixels_to_raw(p))
    raw2, _ = decode(rle)
    assert raw2 == pixels_to_raw(p), "RLE does not match"
    return rle, p


def main():
    rle, p = build_art(Mem(SECTIONS))
    (HERE.parent / "analysis").mkdir(exist_ok=True)
    (HERE / "cabir_art.rle").write_bytes(rle)
    s = 6
    Image.fromarray(((1 - p) * 255).astype(np.uint8)).resize((128 * s, 64 * s), Image.NEAREST) \
        .save(HERE.parent / "analysis" / "cabir_art.png")
    print(f"cabir_art.rle: {len(rle)} B (original Z-Organ art: 552 B)")


if __name__ == "__main__":
    main()
