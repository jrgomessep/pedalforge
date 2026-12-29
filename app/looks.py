"""Looks of the pedals and amps, copied from the mockup (Pedais.dc.html for the gallery, Main.dc.html
for the board): same shapes, sizes, colours, gradients, knob caps and layout. No brand names or logos.

The mockup lays a pedal out as a CSS flex column (padding, knob row that wraps, LED, name plate,
footswitch pushed to the bottom with margin-top:auto); paint_pedal() follows the same steps, so
sizes and positions match. Everything is drawn unscaled (the gallery size); the board scales it
(PEDAL_ZOOM / AMP_ZOOM), as the mockup does with transform: scale()."""
import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QFontDatabase, QFontMetricsF, QGradient, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QRadialGradient)

FONTS = Path(__file__).parent / "assets" / "fonts"
_family = None


def family():
    """Inter, as in the mockup (bundled in assets/fonts, SIL Open Font License); loaded once."""
    global _family
    if _family is None:
        names = []
        for f in sorted(FONTS.glob("Inter-*.ttf")):
            fid = QFontDatabase.addApplicationFont(str(f))
            names += QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
        _family = "Inter" if "Inter" in names else (names[0] if names else "")
    return _family

# ------------------------------------------------------------------ tables (from the mockup)
# knob caps: radial gradient stops (fraction of the CSS farthest-corner radius, colour), centre, pointer colour
CAPS = {
    "black": ((0.4, 0.35), [(0, "#4a4a4a"), (0.70, "#0d0d0d")], "#f2f2f2"),
    "boss": ((0.5, 0.5), [(0, "#5c5c5c"), (0.28, "#5c5c5c"), (0.34, "#111111")], "#f2f2f2"),
    "cream": ((0.4, 0.35), [(0, "#fbf6e6"), (0.70, "#cfc6a8")], "#222222"),
    "silver": ((0.4, 0.35), [(0, "#ffffff"), (0.55, "#b9bdc3"), (1, "#7d828a")], "#222222"),
    "gold": ((0.4, 0.35), [(0, "#fff1c2"), (0.55, "#d4ad52"), (1, "#8a6a22")], "#222222"),
    "brown": ((0.4, 0.35), [(0, "#9a6a46"), (0.70, "#3a2010")], "#f3e6c8"),
    "skirt": ((0.5, 0.5), [(0, "#dfe2e6"), (0.24, "#dfe2e6"), (0.30, "#9ca1a7"), (0.36, "#151515")], "#f2f2f2"),
}
# w, h, corner radii (tl, tr, br, bl) or "ellipse", padding (t, r, b, l), knob size, title px, subtitle
SHAPES = {
    "compact": dict(w=132, h=230, r=(10, 10, 8, 8), pad=(12, 0, 0, 0), knob=26, title=15, sub="COMPACT"),
    "ts": dict(w=140, h=236, r=(8,) * 4, pad=(14, 10, 14, 10), knob=30, title=15, sub="OVERDRIVE"),
    "mini": dict(w=112, h=200, r=(8,) * 4, pad=(14, 8, 16, 8), knob=22, title=18, sub=""),
    "wide": dict(w=196, h=210, r=(6,) * 4, pad=(14, 12, 16, 12), knob=34, title=24, sub=""),
    "round": dict(w=200, h=200, r="ellipse", pad=(30, 22, 20, 22), knob=26, title=18, sub=""),
    "target": dict(w=140, h=232, r=(8,) * 4, pad=(14, 10, 16, 10), knob=28, title=14, sub="OVERDRIVE"),
    "vibe": dict(w=220, h=196, r=(12,) * 4, pad=(18, 14, 14, 14), knob=32, title=22, sub=""),
    "wood": dict(w=216, h=196, r=(6,) * 4, pad=(18, 26, 14, 26), knob=28, title=18, sub=""),
    "tape": dict(w=224, h=232, r=(8,) * 4, pad=(100, 14, 14, 14), knob=26, title=18, sub="TAPE ECHO"),
    "wah": dict(w=124, h=240, r=(18, 18, 10, 10), pad=(10, 10, 12, 10), knob=0, title=13, sub=""),
    "std": dict(w=132, h=214, r=(10,) * 4, pad=(14, 8, 14, 8), knob=28, title=15, sub=""),
    "rack": dict(w=236, h=172, r=(4,) * 4, pad=(16, 34, 12, 34), knob=24, title=15, sub=""),
    "keys": dict(w=224, h=210, r=(8,) * 4, pad=(14, 14, 0, 14), knob=26, title=18, sub=""),
    "eq": dict(w=200, h=222, r=(6,) * 4, pad=(14, 10, 14, 10), knob=0, title=16, sub=""),
}
# GraphicEQ faders (label, default, max), as in the firmware (names end in the display's Hz glyph, 0x1F,
# which g3_map_effects drops); only used, at these values and without hit areas, if the catalogue has none
EQ_FADERS = (("160", 12, 24), ("400", 12, 24), ("800", 12, 24), ("3.2k", 12, 24), ("6.4k", 12, 24), ("12k", 12, 24),
             ("Level", 100, 150))
GTL = ("Gain", "Tone", "Level")
# pedal: ("pedal", shape, (c1, c2), ink, cap, knobs): knobs are parameter names (gallery) or indexes (board)
PEDALS = {
    # Pedais.dc.html: drives
    "T Scream": ("pedal", "ts", ("#4aa057", "#2f7a3b"), "#f3f3e6", "black", GTL),
    "Z Wild": ("pedal", "target", ("#fbfbf9", "#e2e2de"), "#111111", "black", GTL),
    "OverDrive": ("pedal", "compact", ("#f4c430", "#d9a514"), "#141414", "boss", GTL),
    "Dist 1": ("pedal", "compact", ("#f27a22", "#d35f0e"), "#141414", "boss", GTL),
    "MetalWRLD": ("pedal", "compact", ("#3a3c42", "#1c1d21"), "#f27a22", "boss", GTL),
    "Dist+": ("pedal", "mini", ("#f5d63c", "#dcb81c"), "#141414", "black", GTL),
    "Squeak": ("pedal", "wide", ("#1c1c1c", "#0b0b0b"), "#f5f5f5", "black", GTL),
    "GreatMuff": ("pedal", "wide", ("#e3e5e8", "#a9adb3"), "#c21f1f", "black", GTL),
    "FuzzSmile": ("pedal", "round", ("#d0352d", "#9e2019"), "#ffffff", "cream", GTL),
    "HotBox": ("pedal", "wide", ("#ebe1c8", "#cbbd99"), "#5a3b22", "black", GTL),
    "Governor": ("pedal", "wide", ("#202020", "#0d0d0d"), "#d8b55a", "gold", GTL),
    "Booster": ("pedal", "mini", ("#f0f1f3", "#c4c7cc"), "#1d4f8f", "silver", GTL),
    # Pedais.dc.html: other effects
    "Comp": ("pedal", "mini", ("#d8322a", "#a8211a"), "#ffffff", "black", ("Sense", "Tone", "Level")),
    "Phaser": ("pedal", "mini", ("#f3802a", "#d8620f"), "#141414", "black", ("Rate", "Color", "Level")),
    "VinFLNGR": ("pedal", "wide", ("#45484e", "#2a2c30"), "#f0f0f0", "black", ("Depth", "Rate", "Reso", "Mix")),
    "Flanger": ("pedal", "compact", ("#7d55b0", "#5e3a8e"), "#ffffff", "boss", ("Depth", "Rate", "Reso", "Mix")),
    "Chorus": ("pedal", "compact", ("#6cb6e0", "#3f8fc0"), "#141414", "boss", ("Depth", "Rate", "Mix", "Tone")),
    "VintageCE": ("pedal", "wide", ("#d4d7db", "#9da2a8"), "#1d3f73", "black", ("Comp", "Rate", "Mix")),
    "TheVibe": ("pedal", "vibe", ("#3a3631", "#1d1b18"), "#e8d9b0", "cream", ("Speed", "Depth", "Level")),
    "PedalCry": ("pedal", "wah", ("#2a2a2a", "#111111"), "#e8e8e8", "rubber", ()),
    "PedalVx": ("pedal", "wah", ("#2f2f2f", "#151515"), "#e8e8e8", "chrome", ()),
    "PDL Pitch": ("pedal", "wah", ("#d0302a", "#951a14"), "#ffffff", "rubber", ()),
    "AnalogDly": ("pedal", "compact", ("#c4417f", "#9a2a60"), "#ffffff", "boss", ("Time", "F.B", "Mix")),
    "TapeEcho": ("pedal", "tape", ("#3c4b40", "#26312a"), "#f1ead2", "cream", ("Time", "F.B", "Mix")),
    "Spring": ("pedal", "wide", ("#61402a", "#452c1b"), "#f0e2c2", "cream", ("Decay", "Tone", "Mix")),
    "M-Filter": ("pedal", "wood", ("#181818", "#0e0e0e"), "#f0f0f0", "black", ("Freq", "Sense", "Reso", "Level")),
    "RingMod": ("pedal", "wood", ("#181818", "#0e0e0e"), "#f0f0f0", "black", ("Freq", "Tone", "Bal", "Level")),
    # Main.dc.html: board looks the gallery doesn't have
    "ZNR": ("pedal", "std", ("#4b5058", "#30343a"), "#f1f1f1", "black", (0, 1, 2)),
    "NoiseGate": ("pedal", "std", ("#4b5058", "#30343a"), "#f1f1f1", "black", (0, 1)),
    "CabIR": ("pedal", "std", ("#26272c", "#17181b"), "#f2b24c", "black", (0, 1, 2, 3)),
    "NAM": ("pedal", "std", ("#26272c", "#17181b"), "#f2b24c", "black", (0, 1, 2)),
    "StereoCho": ("pedal", "std", ("#7cc8db", "#58a9be"), "#0f2a33", "cream", (0, 1, 2)),
    "Comp+Phsr": ("pedal", "std", ("#f07428", "#cf5612"), "#2a1205", "black", (0, 1, 2)),
    "PitchDly": ("pedal", "std", ("#3a72b4", "#25528a"), "#ffffff", "black", (0, 1, 2)),
    "Delay": ("pedal", "std", ("#f2f2f2", "#cfd1d4"), "#1d4f8f", "black", (0, 1, 2)),
    "Hall": ("pedal", "std", ("#5d48a0", "#3f2f74"), "#ffffff", "cream", (0, 1, 2)),
    "Room": ("pedal", "std", ("#5d48a0", "#3f2f74"), "#ffffff", "cream", (0, 1, 2)),
    "HD Reverb": ("pedal", "std", ("#5d48a0", "#3f2f74"), "#ffffff", "cream", (0, 1, 2)),
    # Pedais.dc.html: Zoom's own effects. Dynamics and filter
    "RackComp": ("pedal", "rack", ("#2b2d31", "#1a1b1e"), "#e8e8e8", "silver", ("THRSH", "Ratio", "ATTCK", "Level")),
    "M Comp": ("pedal", "mini", ("#2f6fb8", "#1f4f8a"), "#ffffff", "black", ("THRSH", "Ratio", "Level")),
    "SlowATTCK": ("pedal", "compact", ("#9ad0c2", "#6aa999"), "#141414", "boss", ("Time", "Curve", "Level")),
    "DirtyGate": ("pedal", "std", ("#3b3f45", "#22252a"), "#9be15d", "black", ("THRSH", "Level")),
    "GraphicEQ": ("pedal", "eq", ("#e9eaec", "#b9bcc1"), "#1a1a1a", "black", tuple(f[0] for f in EQ_FADERS)),
    "ParaEQ": ("pedal", "rack", ("#d4d7db", "#a3a7ad"), "#1a1a1a", "black", ("Freq1", "Gain1", "Freq2", "Gain2")),
    "CombFLTR": ("pedal", "wide", ("#2e4a3a", "#1d3326"), "#d9f2c8", "cream", ("Freq", "Reso", "Mix", "HiDMP")),
    "AutoWah": ("pedal", "compact", ("#a4c83f", "#7d9f22"), "#141414", "boss", ("Sense", "Reso", "Level")),
    "Resonance": ("pedal", "mini", ("#ece4cc", "#cbbf9e"), "#7a2a1a", "brown", ("Sense", "Reso", "Level")),
    "Step": ("pedal", "std", ("#e04a7a", "#b52d59"), "#ffffff", "black", ("Depth", "Rate", "Reso")),
    "Cry": ("pedal", "wide", ("#5a2d82", "#3c1a5c"), "#f3d36b", "gold", ("Range", "Reso", "Sense", "Bal")),
    "Octave": ("pedal", "mini", ("#232323", "#0d0d0d"), "#9fd3ff", "silver", ("Oct1", "Oct2", "Dry")),
    "SeqFLTR": ("pedal", "std", ("#1b2a3a", "#0f1824"), "#5ad1ff", "silver", ("Step", "PTTRN", "Speed", "Reso")),
    "RndmFLTR": ("pedal", "std", ("#2a2140", "#18122a"), "#ff9be1", "cream", ("Speed", "Range", "Reso")),
    "Comp+AWah": ("pedal", "wide", ("#e2c33b", "#b99a17"), "#141414", "black", ("Comp", "Sense", "Reso", "Level")),
    # modulation and synths
    "Z-Organ": ("pedal", "keys", ("#8a1e1e", "#5e1111"), "#f3e6c8", "cream", ("Upper", "Lower", "Dry", "Level")),
    "MonoSynth": ("pedal", "keys", ("#2a2c30", "#16171a"), "#ff8a4c", "black", ("Synth", "Wave", "Tone", "Speed")),
    "Slicer": ("pedal", "std", ("#1a1a1c", "#050505"), "#ff3b5c", "black", ("PTTRN", "Speed", "Bal")),
    "BitCrush": ("pedal", "std", ("#7a7f87", "#555a61"), "#c4ff4a", "black", ("Bit", "SMPL", "Bal")),
    "Bomber": ("pedal", "round", ("#2b2b2b", "#111111"), "#ffcf3a", "cream", ("PTTRN", "Decay", "Power")),
    "DuoPhase": ("pedal", "wide", ("#f08a24", "#c9690c"), "#141414", "black", ("RateA", "RateB", "ResoA", "ResoB")),
    "WarpPhase": ("pedal", "mini", ("#4a5ad8", "#3240a8"), "#ffffff", "black", ("Speed", "Reso", "Level")),
    "FLG+VCho": ("pedal", "wide", ("#5e6b78", "#3d4752"), "#e9f1ff", "black", ("FlgDp", "FlgRt", "ChoMx", "ChoRt")),
    "Tremolo": ("pedal", "compact", ("#2f9e8f", "#1f7a6d"), "#ffffff", "boss", ("Depth", "Rate", "Wave", "Level")),
    "Detune": ("pedal", "mini", ("#bcdcf2", "#8fb8d8"), "#0f2a40", "black", ("Cent", "PreD", "Mix")),
    "Ensemble": ("pedal", "wide", ("#2a3f73", "#1a2a52"), "#cfe0ff", "silver", ("Depth", "Rate", "Mix", "Tone")),
    "DynaFLNGR": ("pedal", "std", ("#6a3a8e", "#4a2468"), "#ffffff", "black", ("Depth", "Rate", "Sense", "Reso")),
    "Vibrato": ("pedal", "compact", ("#9a8ad8", "#7564b8"), "#141414", "boss", ("Depth", "Rate", "Bal")),
    "PitchSHFT": ("pedal", "compact", ("#eceded", "#c3c5c8"), "#c2272d", "boss", ("Shift", "Tone", "Bal", "Fine")),
    "BendCho": ("pedal", "mini", ("#f2a0b8", "#d47895"), "#2a0f18", "black", ("Depth", "Time", "Bal")),
    "MonoPitch": ("pedal", "compact", ("#3c7fd0", "#2a60a8"), "#ffffff", "boss", ("Shift", "Tone", "Bal")),
    "HPS": ("pedal", "compact", ("#4b3a8f", "#33276b"), "#ffffff", "boss", ("Scale", "Key", "Mix")),
    "PDL MnPit": ("pedal", "wah", ("#3a6fc0", "#244c8c"), "#ffffff", "rubber", ()),
    # delay
    "PhaseDly": ("pedal", "std", ("#d96a1e", "#ab4f10"), "#ffffff", "black", ("Time", "F.B", "Mix")),
    "FilterDly": ("pedal", "std", ("#2f7a6a", "#1f574b"), "#d8fff2", "cream", ("Time", "F.B", "Mix")),
    "StereoDly": ("pedal", "rack", ("#1c1d20", "#0d0e10"), "#6fd6ff", "silver", ("TimeL", "TimeR", "LchFB", "RchFB")),
    "TrgHldDly": ("pedal", "mini", ("#c3c7cc", "#8f949a"), "#141414", "black", ("Time", "Duty", "THRSH")),
    "Cho+Dly": ("pedal", "wide", ("#3fa7c9", "#2a7f9e"), "#ffffff", "black", ("ChoRt", "ChoMx", "DlyTm", "DlyFB")),
    "ModDelay": ("pedal", "mini", ("#37a0d8", "#2179ad"), "#ffffff", "black", ("Time", "F.B", "Mix")),
    "ReverseDL": ("pedal", "compact", ("#ececed", "#c1c3c6"), "#6a1fc0", "boss", ("Time", "F.B", "Bal")),
    "MultiTapD": ("pedal", "wide", ("#4a4f57", "#2f333a"), "#ffcf5a", "black", ("Time", "PTTRN", "Mix", "Tone")),
    "DynaDelay": ("pedal", "std", ("#1f8a7a", "#146457"), "#ffffff", "black", ("Time", "Sense", "Mix")),
    # reverb
    "Cho+Rev": ("pedal", "wide", ("#4d6fb0", "#33508a"), "#ffffff", "cream", ("ChoRt", "ChoMx", "RevMx")),
    "Dly+Rev": ("pedal", "wide", ("#3a3060", "#251e42"), "#d9ccff", "silver", ("DlyTm", "DlyMx", "RevMx", "DlyFB")),
    "TiledRoom": ("pedal", "std", ("#e4e8eb", "#bcc3c9"), "#24508a", "black", ("Decay", "Tone", "Mix")),
    "Arena": ("pedal", "wide", ("#1c2340", "#10152a"), "#9bc0ff", "silver", ("Decay", "Mix", "PreD")),
    "EarlyRef": ("pedal", "mini", ("#7a5ab8", "#5a3f92"), "#ffffff", "black", ("Decay", "Shape", "Mix")),
    "Air": ("pedal", "round", ("#cfe8f5", "#9cc8e0"), "#1d4f8f", "silver", ("Size", "Mix", "Ref")),
    # drive
    "Comp+OD": ("pedal", "wide", ("#2b5d8c", "#1a3f63"), "#f5f5f5", "black", ("Comp", "Gain", "Tone", "Level")),
    "Lead": ("pedal", "wide", ("#b31e1e", "#7f1212"), "#f5f5f5", "black", GTL),
    "ExtremeDS": ("pedal", "compact", ("#1f1f1f", "#0a0a0a"), "#ff3b30", "boss", GTL),
    "Aco.Sim": ("pedal", "mini", ("#c99a5a", "#a4733a"), "#2a1a0a", "cream", ("Top", "Body", "Level")),
    "Z Clean": ("pedal", "mini", ("#f5f6f7", "#d0d3d7"), "#2f78c0", "silver", GTL),
    "Z MP1": ("pedal", "rack", ("#242424", "#0f0f0f"), "#e8e8e8", "skirt", GTL),
    "Z Bottom": ("pedal", "wide", ("#3b4a2a", "#232d17"), "#d6eaa8", "black", GTL),
    "Z Dream": ("pedal", "round", ("#2a6fd1", "#1a4f9e"), "#ffffff", "cream", GTL),
    "Z Scream": ("pedal", "compact", ("#7a1f2b", "#561320"), "#ffd7d7", "boss", GTL),
    "Z Neos": ("pedal", "mini", ("#2a6b4f", "#1b4d38"), "#f2e6c8", "gold", GTL),
}
# the mockup's default for everything else: the PedalForge look
DEFAULT = ("pedal", "std", ("#26272c", "#17181b"), "#f2b24c", "black", (0, 1, 2))

# amp: ("amp", layout, tolex, panel, grille, piping, cap, logo ink, pilot light)
AMPS = {
    "FD COMBO": ("amp", "combo", "black", "black", "silver", None, "skirt", "#f4f4f4", "red"),
    "VX COMBO": ("amp", "combo", "black", "copper", "diamond", "#d9c9a3", "cream", "#f0e2c0", "red"),
    "US BLUES": ("amp", "combo", "tweed", "chrome", "oxblood", None, "brown", "#f3e6c4", "red"),
    "BG CRUNCH": ("amp", "small", "black", "black", "black", None, "black", "#d8d8d8", "red"),
    "HW STACK": ("amp", "stack", "black", "grey", "grey", None, "black", "#f2f2f2", "red"),
    "TANGERINE": ("amp", "stack", "orange", "white", "basket", None, "black", "#1c1c1c", "red"),
    "MS CRUNCH": ("amp", "stack", "black", "gold", "basket", "#ececec", "gold", "#1c1c1c", "red"),
    "MS DRIVE": ("amp", "stack", "black", "gold", "black", None, "gold", "#e3c46a", "red"),
    "BG DRIVE": ("amp", "stack", "black", "plate", "black", None, "black", "#e8e8e8", "red"),
    "DZ DRIVE": ("amp", "stack", "black", "blue", "black", None, "silver", "#7fb6ff", "blue"),
    "TW ROCK": ("amp", "combo", "navy", "chrome", "wheat", None, "black", "#2a2a2a", "red"),
    "MATCH 30": ("amp", "combo", "black", "cream", "silver", "#f2f2f2", "cream", "#1c1c1c", "red"),
    "FD VIBRO": ("amp", "combo", "brown", "brown", "wheat", None, "brown", "#5a3a26", "red"),
    "TONE CITY": ("amp", "combo", "black", "cream", "wine", "#e9dfc6", "black", "#f0e6cc", "red"),
    "B-BREAKER": ("amp", "combo", "black", "gold", "basket", "#ececec", "gold", "#1c1c1c", "red"),
    "BGN DRIVE": ("amp", "stack", "black", "black", "black", None, "silver", "#d8d8d8", "red"),
    "DELUXE-R": ("amp", "small", "black", "black", "silver", None, "skirt", "#f4f4f4", "red"),
    "ALIEN": ("amp", "stack", "black", "red", "black", None, "black", "#ff6a5a", "red"),
    "REVO-1": ("amp", "stack", "black", "chrome", "black", None, "black", "#e8e8e8", "red"),
    "CAR DRIVE": ("amp", "small", "red", "cream", "wheat", None, "cream", "#5a2a1a", "red"),
    "MS 1959": ("amp", "stack", "black", "gold", "basket", "#ececec", "gold", "#1c1c1c", "red"),
    "VX JMI": ("amp", "combo", "fawn", "copper", "diamond", None, "cream", "#f0e2c0", "red"),
}
AMP_DEFAULT = ("amp", "combo", "black", "black", "black", None, "black", "#d8d8d8", "red")
AMP_KNOBS = ("Gain", "Trebl", "Middl", "Bass", "Prese", "Level")
# tolex: base gradient (top, bottom), dot overlay alpha (None = tweed weave)
TOLEX = {"black": ("#232326", "#151517", (255, 255, 255, 0.06)), "orange": ("#ee7d33", "#cf5f1b", (255, 255, 255, 0.08)),
         "brown": ("#61402a", "#472d1c", (255, 255, 255, 0.06)), "fawn": ("#ddc9a0", "#bea67a", (0, 0, 0, 0.06)),
         "red": ("#86252b", "#621820", (255, 255, 255, 0.06)), "navy": ("#2a3650", "#1a2336", (255, 255, 255, 0.06)),
         "tweed": None}
PANELS = {"black": ("#1a1a1a", "#0e0e0e", "#f2f2f2"), "chrome": ("#f2f4f6", "#a9aeb4", "#1f1f1f"),
          "gold": ("#f4dc90", "#c39a3c", "#2a1d05"), "copper": ("#e3ad78", "#a5653a", "#2a1708"),
          "plate": ("#dfe2e6", "#9ca1a7", "#1f1f1f"), "cream": ("#f3ead2", "#d9cdab", "#3a2a1a"),
          "brown": ("#5a3a26", "#3f281a", "#f0e2c2"), "white": ("#f6f4ee", "#d9d5ca", "#1c1c1c"),
          "grey": ("#4a4c50", "#2e3034", "#f2f2f2"), "blue": ("#16191e", "#0c0e11", "#7fb6ff"),
          "red": ("#1a1a1a", "#0e0e0e", "#ff6a5a")}
WEAVES = {"silver": ("#dadde1", "#9aa0a7"), "black": ("#2e2e30", "#121214"), "oxblood": ("#74302a", "#431a15"),
          "wheat": ("#e6d3a2", "#b49c64"), "wine": ("#7e2434", "#4a121c"), "grey": ("#85888d", "#4a4d52"),
          "diamond": ("#9a744a", "#5a3d22")}
LIGHTS = {"red": ("#ffd2c4", "#ff3b1f", "#ff4d33", "#3a1a16"), "blue": ("#d6e8ff", "#2f86ff", "#4d9dff", "#16223a")}
PEDAL_ZOOM, AMP_ZOOM = 0.8, 0.7


def look_for(effect):
    if effect.cat == "amp":
        return AMPS.get(effect.name, AMP_DEFAULT)
    return PEDALS.get(effect.name, DEFAULT)


def size_of(look):
    """Unscaled width, height and the zoom the board uses."""
    if look[0] == "pedal":
        s = SHAPES[look[1]]
        return s["w"], s["h"], PEDAL_ZOOM
    layout = look[1]
    if layout == "stack":
        return 296, 261, AMP_ZOOM
    return (250, 218, AMP_ZOOM) if layout == "small" else (296, 244, AMP_ZOOM)


def knob_indexes(look, effect):
    """Which parameters get a knob on the pedal: by name (gallery) or index (board), as the mockup."""
    names = [n for n, _, _ in effect.params]
    if look[0] == "amp":
        return [names.index(n) for n in getattr(effect, "amp_knobs", AMP_KNOBS) if n in names]
    out = []
    for k in look[5]:
        if isinstance(k, int):
            if k < len(names):
                out.append(k)
        elif k in names:
            out.append(names.index(k))
    return out


# ------------------------------------------------------------------ CSS helpers
def lin(x0, y0, x1, y1, stops):
    g = QLinearGradient(x0, y0, x1, y1)
    for t, c in stops:
        g.setColorAt(t, QColor(c) if isinstance(c, str) else c)
    return QBrush(g)


def vgrad(r, c1, c2):
    return lin(0, r.top(), 0, r.bottom(), [(0, c1), (1, c2)])


def rgba(r, g, b, a):
    return QColor(r, g, b, round(255 * a))


def repeating(angle, stops, period, origin=QPointF(0, 0)):
    """CSS repeating-linear-gradient(angle, ...) with stops in px along the gradient line."""
    a = math.radians(angle)
    dx, dy = math.sin(a), -math.cos(a)
    g = QLinearGradient(origin, QPointF(origin.x() + dx * period, origin.y() + dy * period))
    g.setSpread(QGradient.RepeatSpread)
    for px, c in stops:
        g.setColorAt(min(1.0, max(0.0, px / period)), QColor(c) if isinstance(c, str) else c)
    return QBrush(g)


def rounded(r, radii):
    """Path of a rectangle with corner radii (tl, tr, br, bl), or an ellipse."""
    path = QPainterPath()
    if radii == "ellipse":
        path.addEllipse(r)
        return path
    tl, tr, br, bl = radii
    x, y, w, h = r.left(), r.top(), r.width(), r.height()
    path.moveTo(x + tl, y)
    path.lineTo(x + w - tr, y)
    path.arcTo(x + w - 2 * tr, y, 2 * tr, 2 * tr, 90, -90)
    path.lineTo(x + w, y + h - br)
    path.arcTo(x + w - 2 * br, y + h - 2 * br, 2 * br, 2 * br, 0, -90)
    path.lineTo(x + bl, y + h)
    path.arcTo(x, y + h - 2 * bl, 2 * bl, 2 * bl, 270, -90)
    path.lineTo(x, y + tl)
    path.arcTo(x, y, 2 * tl, 2 * tl, 180, -90)
    path.closeSubpath()
    return path


_SHADOWS = {}


def drop_shadow(p, path, dy, blur, alpha):
    """box-shadow: 0 dy blur rgba(0,0,0,alpha): the shape blurred with a Gaussian of sigma blur/2,
    as browsers do; rendered once per shape and size, then reused."""
    import numpy as np
    from PySide6.QtGui import QImage
    r = path.boundingRect()
    key = (round(r.width(), 1), round(r.height(), 1), path.elementCount(), blur, alpha,
           tuple(round(path.elementAt(i).x - r.left(), 1) for i in range(min(path.elementCount(), 12))))
    if key not in _SHADOWS:
        m = int(blur * 1.5) + 2
        w, h = int(math.ceil(r.width())) + 2 * m, int(math.ceil(r.height())) + 2 * m
        img = QImage(w, h, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        q = QPainter(img)
        q.setRenderHint(QPainter.Antialiasing)
        q.translate(m - r.left(), m - r.top())
        q.fillPath(path, QColor(0, 0, 0))
        q.end()
        a = np.frombuffer(img.constBits(), np.uint8).reshape(h, img.bytesPerLine() // 4, 4)[:, :w, 3].astype(np.float32)
        sigma = blur / 2
        rad = int(sigma * 3)
        k = np.exp(-0.5 * (np.arange(-rad, rad + 1) / sigma) ** 2)
        k /= k.sum()
        a = np.apply_along_axis(lambda v: np.convolve(v, k, "same"), 0, a)
        a = np.apply_along_axis(lambda v: np.convolve(v, k, "same"), 1, a)
        out = np.zeros((h, w, 4), np.uint8)
        out[..., 3] = np.clip(a * alpha, 0, 255).astype(np.uint8)
        res = QImage(out.data, w, h, 4 * w, QImage.Format_ARGB32).copy()
        _SHADOWS[key] = (res, m)
    img, m = _SHADOWS[key]
    p.drawImage(QPointF(r.left() - m, r.top() - m + dy), img)


def insets(p, path, rect, top_white=0.35, bottom_dark=0.25, bottom_px=3):
    """inset 0 1px 0 rgba(255,255,255,.35), inset 0 -3px 0 rgba(0,0,0,.25)."""
    p.save()
    p.setClipPath(path)
    p.setPen(Qt.NoPen)
    if top_white:
        p.fillPath(_band(rect, True, 1), rgba(255, 255, 255, top_white))
    if bottom_dark:
        p.fillPath(_band(rect, False, bottom_px), rgba(0, 0, 0, bottom_dark))
    p.restore()


def _band(rect, top, px):
    path = QPainterPath()
    if top:
        path.addRect(QRectF(rect.left(), rect.top(), rect.width(), px))
    else:
        path.addRect(QRectF(rect.left(), rect.bottom() - px, rect.width(), px))
    return path


def inner_glow(p, path, px, alpha):
    """inset 0 0 px rgba(0,0,0,alpha): a dark edge fading inwards."""
    p.save()
    p.setClipPath(path)
    p.setBrush(Qt.NoBrush)
    steps = max(4, int(px / 2))
    for i in range(steps):
        w = 2 * px * (1 - i / steps)
        p.setPen(QPen(rgba(0, 0, 0, alpha / steps * 0.75), w))
        p.drawPath(path)
    p.restore()


def font(base, px, weight=QFont.Bold, spacing=0.0, italic=False):
    f = QFont(base)
    if family():
        f.setFamily(family())
    f.setPixelSize(max(1, round(px)))
    f.setWeight(weight)
    f.setItalic(italic)
    f.setHintingPreference(QFont.PreferNoHinting)
    if spacing:
        f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    return f


_TILES = {}


def dots(rgba_):
    """radial-gradient(<colour> 0.8px, transparent 1.4px) 0 0 / 4px 4px: a soft dot every 4 px."""
    key = ("dots",) + tuple(rgba_)
    if key not in _TILES:
        pm = QPixmap(4, 4)
        pm.fill(Qt.transparent)
        q = QPainter(pm)
        q.setRenderHint(QPainter.Antialiasing)
        g = QRadialGradient(QPointF(2, 2), 1.4)
        c = rgba(*rgba_)
        g.setColorAt(0, c)
        g.setColorAt(0.8 / 1.4, c)
        g.setColorAt(1, QColor(c.red(), c.green(), c.blue(), 0))
        q.setPen(Qt.NoPen)
        q.setBrush(QBrush(g))
        q.drawRect(0, 0, 4, 4)
        q.end()
        _TILES[key] = pm
    return QBrush(_TILES[key])


# ------------------------------------------------------------------ textures
def fill_tolex(p, path, r, kind):
    if kind == "tweed":
        p.fillPath(path, repeating(45, [(0, "#e0c992"), (3, "#b8995a"), (6, "#e0c992")], 6))
        p.fillPath(path, lin(0, r.top(), 0, r.bottom(), [(0, rgba(120, 70, 20, 0.18)), (1, rgba(60, 30, 5, 0.3))]))
        return
    c1, c2, dot = TOLEX.get(kind) or TOLEX["black"]
    p.fillPath(path, vgrad(r, c1, c2))
    p.fillPath(path, dots(dot))


def weave(p, path, a, b):
    p.fillPath(path, repeating(45, [(0, a), (2, b), (4, a)], 4))
    p.fillPath(path, repeating(-45, [(0, rgba(0, 0, 0, 0.16)), (2, rgba(0, 0, 0, 0)), (4, rgba(0, 0, 0, 0.16))], 4))


def fill_grille(p, path, kind):
    if kind == "basket":
        p.fillPath(path, repeating(90, [(0, "#d9ccae"), (2, "#968a71"), (4, "#d9ccae")], 4))
        p.fillPath(path, repeating(0, [(0, rgba(0, 0, 0, 0.22)), (2, rgba(0, 0, 0, 0)), (4, rgba(0, 0, 0, 0.22))], 4))
        return
    a, b = WEAVES.get(kind, WEAVES["black"])
    weave(p, path, a, b)
    if kind == "diamond":
        line = rgba(255, 236, 190, 0.28)
        clear = rgba(255, 236, 190, 0)
        for ang in (45, -45):
            p.fillPath(path, repeating(ang, [(0, line), (1.5, clear), (16, clear), (17.5, line)], 17.5))


def fill_panel(p, path, r, kind):
    c1, c2, _ = PANELS[kind]
    p.fillPath(path, vgrad(r, c1, c2))
    if kind == "plate":                                       # checker plate: two diagonal ridges
        clear_w, clear_b = rgba(255, 255, 255, 0), rgba(0, 0, 0, 0)
        p.fillPath(path, repeating(-45, [(0, clear_b), (2, rgba(0, 0, 0, 0.22)), (4, clear_b), (9, clear_b)], 9))
        p.fillPath(path, repeating(45, [(0, clear_w), (2, rgba(255, 255, 255, 0.6)), (4, clear_w), (9, clear_w)], 9))


# ------------------------------------------------------------------ knob
def lh(px):
    """CSS line-height: normal for the UI font."""
    return px * 1.21


def knob_label_width(base, px, text):
    return QFontMetricsF(font(base, px, QFont.Bold, 0.4)).horizontalAdvance(text.upper())


def draw_knob(p, cx, cy, size, value, mx, cap, active):
    """A knob cap as in the mockup's CSS: radial gradient, 2 px pointer from -135° to +135°."""
    (fx, fy), stops, ptr = CAPS[cap]
    r = size / 2
    x0, y0 = cx - r, cy - r
    p.setPen(Qt.NoPen)
    p.setBrush(rgba(0, 0, 0, 0.35))                           # box-shadow 0 2px 3px rgba(0,0,0,.6)
    p.drawEllipse(QPointF(cx, cy + 2), r + 0.8, r + 0.8)
    p.setBrush(rgba(0, 0, 0, 0.3))
    p.drawEllipse(QPointF(cx, cy + 2), r, r)
    centre = QPointF(x0 + fx * size, y0 + fy * size)
    far = math.hypot(max(fx, 1 - fx), max(fy, 1 - fy)) * size   # farthest corner
    g = QRadialGradient(centre, far)
    for t, c in stops:
        g.setColorAt(t, QColor(c))
    p.setBrush(QBrush(g))
    p.drawEllipse(QPointF(cx, cy), r, r)
    ang = math.radians(-135 + 270 * (value / mx if mx else 0))
    length = r - 2
    p.setPen(QPen(QColor(ptr), 2, Qt.SolidLine, Qt.FlatCap))
    p.drawLine(QPointF(cx, cy), QPointF(cx + math.sin(ang) * length, cy - math.cos(ang) * length))
    if active:
        p.setPen(QPen(rgba(242, 178, 76, 0.9), 2))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(cx, cy), r + 1, r + 1)


def draw_knob_item(p, base, x, y, w, k, size, extra, label, value, mx, ink, cap, px, active, hits):
    """One knob column (cap + 3 px + label), its box at x..x+w from y; returns nothing."""
    cx, cy = x + w / 2, y + extra + size / 2
    draw_knob(p, cx, cy, size, value, mx, cap, active)
    p.setFont(font(base, px, QFont.Bold, 0.4))
    p.setPen(QColor(ink))
    p.drawText(QRectF(cx - 40, cy + size / 2 + 3, 80, lh(px)), Qt.AlignHCenter | Qt.AlignTop, label)
    hits.append((QRectF(cx - size / 2 - 3, cy - size / 2 - 3, size + 6, size + 6), ("knob", k)))


def paint_faders(p, base, effect, knobs, idxs, ink, active_knob, shown, cx, y, hits):
    """GraphicEQ: a row of faders (slot 8x84, cap 20x12, label below), gap 3, padding-top 6, as in the
    mockup. Real parameters when the effect has them, else EQ_FADERS at their defaults (no hit areas).
    Returns the y below the row."""
    if idxs:
        items = []
        for k in idxs:
            name, mx, _ = effect.params[k]
            active = active_knob == k
            label = str(shown(name, knobs[k])).replace(" dB", "") if active else name.upper()
            items.append((k, label, knobs[k] if k < len(knobs) else 0, mx, active))
    else:
        items = [(None, n.upper(), d, mx, False) for n, d, mx in EQ_FADERS]
    iw, gap, slot = 20, 3, 84
    total = iw * len(items) + gap * (len(items) - 1)
    x = cx - total / 2
    top = y + 6
    lf = font(base, 8, QFont.Bold, 0.2)
    for k, label, v, mx, active in items:
        sx = x + iw / 2
        sr = QRectF(sx - 4, top, 8, slot)
        p.setPen(Qt.NoPen)
        p.setBrush(rgba(255, 255, 255, 0.5))                  # 0 1px 0 light edge below the slot
        p.drawRoundedRect(sr.translated(0, 1), 4, 4)
        p.setBrush(lin(sr.left(), 0, sr.right(), 0, [(0, "#0c0c0c"), (0.5, "#3a3a3a"), (1, "#0c0c0c")]))
        p.drawRoundedRect(sr, 4, 4)
        cy = top + round((1 - (v / mx if mx else 0)) * (slot - 12))
        cr = QRectF(sx - 10, cy, 20, 12)
        p.setBrush(rgba(0, 0, 0, 0.45))
        p.drawRoundedRect(cr.translated(0, 1), 2, 2)
        p.setBrush(vgrad(cr, "#f4f5f7", "#9ea2a9"))
        p.drawRoundedRect(cr, 2, 2)
        p.fillRect(QRectF(cr.left() + 1, cr.top() + 5.5, 18, 1), QColor("#222222"))
        if active:
            p.setPen(QPen(rgba(242, 178, 76, 0.9), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(cr.adjusted(-1, -1, 1, 1), 3, 3)
        p.setFont(lf)
        p.setPen(QColor(ink))
        p.drawText(QRectF(sx - 20, top + slot + 4, 40, lh(8)), Qt.AlignHCenter | Qt.AlignTop, label)
        if k is not None:
            hits.append((QRectF(sx - 11, top - 2, 22, slot + 4), ("knob", k)))
        x += iw + gap
    return top + slot + 4 + lh(8)


# ------------------------------------------------------------------ pedal
def paint_pedal(p, base, look, effect, knobs, on, active_knob, shown):
    """Draws a pedal at (0, 0), unscaled. Returns the hit areas [(QRectF, ("knob", k) | ("switch",))].
    shown(name, value) gives the text of a knob while it is being turned."""
    _, shape, (c1, c2), ink, cap, _ = look
    S = SHAPES[shape]
    w, h = S["w"], S["h"]
    pt, pr, pb, pl = S["pad"]
    hits = []
    body = QRectF(0, 0, w, h)
    path = rounded(body, S["r"])
    drop_shadow(p, path, 10, 18, 0.6)
    # background layers, bottom first
    if shape == "wood":
        p.fillPath(path, lin(0, 0, w, 0, [(0, "#8a5a32"), (10 / w, "#b07a46"), (17 / w, "#6e4425"), (18 / w, "#161616"),
                                          (1 - 18 / w, "#161616"), (1 - 17 / w, "#6e4425"), (1 - 10 / w, "#b07a46"),
                                          (1, "#8a5a32")]))
    else:
        p.fillPath(path, vgrad(body, c1, c2))
    if shape == "target":                                     # rings with soft (~1.5 px) edges
        c = QPointF(w / 2, h * 0.64)
        g = QRadialGradient(c, 48.5)
        dark, white = QColor("#111111"), QColor("#fbfbf9")
        for px_, col in ((0, dark), (9, dark), (10.5, white), (18, white), (19.5, dark), (28, dark), (29.5, white),
                         (37, white), (38.5, dark), (47, dark)):
            g.setColorAt(px_ / 48.5, col)
        g.setColorAt(1, QColor(17, 17, 17, 0))
        p.fillPath(path, QBrush(g))
    if shape == "tape":
        p.fillRect(QRectF(12, 12, w - 24, 76), QColor("#141414"))
        for x in (w * 0.28, w * 0.72):
            g = QRadialGradient(QPointF(x, 50), 31.5)
            for px_, col in ((0, "#d5d8dc"), (4, "#d5d8dc"), (5.5, "#1a1a1a"), (8, "#1a1a1a"), (9.5, "#7a5530"),
                             (27, "#7a5530"), (28.5, "#1a1a1a"), (30, "#1a1a1a")):
                g.setColorAt(px_ / 31.5, QColor(col))
            g.setColorAt(1, QColor(26, 26, 26, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(g))
            p.drawEllipse(QPointF(x, 50), 31.5, 31.5)
    if shape == "rack":                                       # metal ears (22 px) with a 4 px shadow, 2 screws each
        p.save()
        p.setClipPath(path)
        clear = QColor(0, 0, 0, 0)
        for x0, sgn in ((0, 1), (w, -1)):
            ear = QRectF(min(x0, x0 + sgn * 22), 0, 22, h)
            p.fillRect(ear, lin(x0, 0, x0 + sgn * 22, 0, [(0, "#9aa0a6"), (10 / 22, "#eceef0"), (1, "#a4a9af")]))
            sh = QRectF(min(x0 + sgn * 22, x0 + sgn * 26), 0, 4, h)
            p.fillRect(sh, lin(x0 + sgn * 22, 0, x0 + sgn * 26, 0, [(0, rgba(0, 0, 0, 0.55)), (1, clear)]))
            for sy in (26, h - 26):
                c = QPointF(x0 + sgn * 11, sy)
                g = QRadialGradient(c, 6)
                for px_, col in ((0, "#2c2f33"), (2.5, "#2c2f33"), (3.5, "#8a8f96"), (4.5, "#8a8f96")):
                    g.setColorAt(px_ / 6, QColor(col))
                g.setColorAt(1, QColor(138, 143, 150, 0))
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(g))
                p.drawEllipse(c, 6, 6)
        p.restore()
    insets(p, path, body)

    # ---- flex column: knob row, LED, plate, footswitch
    left, right = pl, w - pr
    cw = right - left
    cx = (left + right) / 2
    y = pt
    idxs = knob_indexes(look, effect)
    if shape == "eq":
        y = paint_faders(p, base, effect, knobs, idxs, ink, active_knob, shown, cx, y, hits)
        idxs = []
    if idxs:
        many = len(idxs) > 3 and shape != "rack"
        gap = 14 if shape in ("wide", "vibe", "rack", "keys") else 8
        items = []
        for j, k in enumerate(idxs):
            name, mx, _ = effect.params[k]
            small = shape == "ts" and j == 1
            size = S["knob"] - (6 if small else 0) - (6 if many else 0)
            active = active_knob == k
            label = str(shown(name, knobs[k])) if active else name.upper()
            iw = max(size, knob_label_width(base, 9, label))
            ih = (14 if small else 0) + size + 3 + lh(9)
            items.append((k, size, 14 if small else 0, label, knobs[k] if k < len(knobs) else 0, mx, active, iw, ih))
        avail = cw - 16                                       # knob row padding: 0 8px
        lines, cur, used = [], [], 0
        for it in items:
            need = it[7] + (gap if cur else 0)
            if cur and used + need > avail:
                lines.append(cur)
                cur, used = [], 0
                need = it[7]
            cur.append(it)
            used += need
        lines.append(cur)
        for n, line in enumerate(lines):
            total = sum(it[7] for it in line) + gap * (len(line) - 1)
            x = cx - total / 2
            for k, size, extra, label, v, mx, active, iw, ih in line:
                draw_knob_item(p, base, x, y, iw, k, size, extra, label, v, mx, ink, cap, 9, active, hits)
                x += iw + gap
            y += max(it[8] for it in line) + (gap if n < len(lines) - 1 else 0)
    # LED
    y += 8 if shape == "compact" else 10
    led = QPointF(cx, y + 4.5)
    p.setPen(Qt.NoPen)
    if on:
        g = QRadialGradient(led, 13.5)
        g.setColorAt(0, rgba(255, 77, 51, 0.6))
        g.setColorAt(0.33, rgba(255, 77, 51, 0.42))
        g.setColorAt(0.6, rgba(255, 77, 51, 0.14))
        g.setColorAt(1, rgba(255, 77, 51, 0))
        p.setBrush(QBrush(g))
        p.drawEllipse(led, 13.5, 13.5)
    p.setBrush(QColor("#ff4d33" if on else "#4a2420"))
    p.drawEllipse(led, 4.5, 4.5)
    y += 9
    # name plate
    title_ink = "#1e3d24" if shape == "ts" else ink
    upper = shape in ("wide", "vibe", "wood", "tape", "std", "rack", "keys", "eq")
    name = effect.name.upper() if upper else effect.name
    tf = font(base, S["title"], QFont.Black, 0.5, italic=shape == "round")
    fm = QFontMetricsF(tf)
    title_h = S["title"] * 1.05
    sub_h = lh(8) if S["sub"] else 0
    if shape == "ts":
        y += 12
        plate = QRectF(left, y, cw, 6 + title_h + 1 + sub_h + 6)
        p.setPen(Qt.NoPen)
        p.setBrush(vgrad(plate, "#ebe6d4", "#cdc6ad"))
        p.drawRoundedRect(plate, 3, 3)
        p.setPen(QPen(rgba(0, 0, 0, 0.25), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(plate.adjusted(0.5, 0.5, -0.5, -0.5), 3, 3)
        ty = y + 6
        y = plate.bottom()
    else:
        y += 6
        ty = y
        y += title_h + (1 + sub_h if S["sub"] else 0)
    while fm.horizontalAdvance(name) > cw and tf.pixelSize() > 8:   # CSS would wrap; keep one line instead
        tf.setPixelSize(tf.pixelSize() - 1)
        fm = QFontMetricsF(tf)
    p.setFont(tf)
    p.setPen(QColor(title_ink))
    p.drawText(QRectF(left - 20, ty, cw + 40, title_h), Qt.AlignHCenter | Qt.AlignVCenter | Qt.TextSingleLine, name)
    if S["sub"]:
        p.setFont(font(base, 8, QFont.Bold, 1.5))
        c = QColor(title_ink)
        c.setAlphaF(0.8)
        p.setPen(c)
        p.drawText(QRectF(left - 20, ty + title_h + 1, cw + 40, sub_h), Qt.AlignHCenter | Qt.AlignVCenter, S["sub"])
    # footswitch (margin-top: auto: at the bottom, or right after the plate when there is no room)
    bottom = h - pb
    if shape == "compact":
        fh = (h - pt - pb) * 0.44
        fr = QRectF(left, max(y, bottom - fh), cw, fh)
        fp = rounded(fr, (0, 0, 8, 8))
        p.fillPath(fp, vgrad(fr, c2, c1))
        p.fillPath(fp, repeating(90, [(0, rgba(0, 0, 0, 0.22)), (2, rgba(0, 0, 0, 0.22)), (2.01, rgba(0, 0, 0, 0)),
                                      (7, rgba(0, 0, 0, 0))], 7, QPointF(fr.left(), 0)))
        p.fillRect(QRectF(fr.left(), fr.top(), fr.width(), 3), rgba(0, 0, 0, 0.4))
        hits.append((fr, ("switch",)))
    elif shape == "wah":
        fr = QRectF(left, y + 8, cw, max(20, bottom - y - 8))
        fp = rounded(fr, (12, 12, 6, 6))
        drop_shadow(p, fp, 4, 6, 0.55)
        if cap == "chrome":
            p.fillPath(fp, lin(fr.left(), 0, fr.right(), 0, [(0, "#8c9198"), (0.5, "#f2f4f6"), (1, "#8c9198")]))
            clear = QColor(28, 28, 28, 0)
            p.fillPath(fp, lin(fr.left(), 0, fr.right(), 0, [(0.15, clear), (0.17, "#1c1c1c"), (0.83, "#1c1c1c"),
                                                              (0.85, clear)]))
        else:
            p.fillPath(fp, repeating(0, [(0, "#141414"), (3, "#303030"), (6, "#141414")], 6, QPointF(0, fr.bottom())))
        insets(p, fp, fr, 0.25, 0)
        hits.append((fr, ("switch",)))
    elif shape == "keys":                                     # keyboard strip across the whole width
        fr = QRectF(0, max(y, h - 52), w, 52)
        fp = rounded(fr, (0, 0, 8, 8))
        p.save()
        p.setClipPath(fp)
        p.fillPath(fp, repeating(90, [(0, "#f7f4ea"), (13, "#e6e1d2"), (13.01, "#8d897f"), (14, "#8d897f")], 14,
                                 QPointF(0, 0)))
        bh = fr.height() * 0.58
        for octave in range(0, int(w) + 98, 98):
            for kx in (14, 28, 56, 70, 84):
                kr = QRectF(octave + kx - 4, fr.top(), 8, bh)
                p.fillRect(kr, lin(kr.left(), 0, kr.right(), 0, [(0, "#151515"), (1, "#2a2a2a")]))
        p.fillRect(QRectF(0, fr.top() + 4, w, 4), lin(0, fr.top() + 4, 0, fr.top() + 8,
                                                     [(0, rgba(0, 0, 0, 0.35)), (1, rgba(0, 0, 0, 0))]))
        p.fillRect(QRectF(0, fr.top(), w, 4), rgba(0, 0, 0, 0.55))
        p.restore()
        hits.append((fr, ("switch",)))
    elif shape == "rack":                                     # small power switch
        fr = QRectF(cx - 15, max(y, bottom - 18), 30, 18)
        p.setPen(Qt.NoPen)
        p.setBrush(rgba(0, 0, 0, 0.4))
        p.drawRoundedRect(fr.translated(0, 2), 3, 3)
        p.setBrush(vgrad(fr, "#eef0f2", "#9aa0a6"))
        p.setPen(QPen(rgba(0, 0, 0, 0.5), 2))
        p.drawRoundedRect(fr.adjusted(1, 1, -1, -1), 3, 3)
        hits.append((fr.adjusted(-4, -4, 4, 4), ("switch",)))
    elif shape == "ts":
        fr = QRectF(cx - 35, max(y, bottom - 34), 70, 34)
        p.setPen(Qt.NoPen)
        p.setBrush(rgba(0, 0, 0, 0.4))
        p.drawRoundedRect(fr.translated(0, 3), 4, 4)
        p.setBrush(vgrad(fr, "#eef0f2", "#9aa0a6"))
        p.setPen(QPen(rgba(0, 0, 0, 0.45), 2))
        p.drawRoundedRect(fr.adjusted(1, 1, -1, -1), 4, 4)
        hits.append((fr, ("switch",)))
    else:
        d = 30 if shape == "round" else 36
        top = max(y, bottom - d)
        c = QPointF(cx, top + d / 2)
        p.setPen(Qt.NoPen)
        p.setBrush(rgba(0, 0, 0, 0.4))
        p.drawEllipse(QPointF(c.x(), c.y() + 3), d / 2, d / 2)
        inner = d - 6                                         # CSS background-origin: padding-box
        g = QRadialGradient(QPointF(cx - d / 2 + 3 + 0.35 * inner, top + 3 + 0.35 * inner), inner * 0.919)
        g.setColorAt(0, QColor("#f4f5f7"))
        g.setColorAt(0.6, QColor("#9ea2a9"))
        g.setColorAt(1, QColor("#6d7178"))
        p.setBrush(QBrush(g))
        p.drawEllipse(c, d / 2, d / 2)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(rgba(0, 0, 0, 0.45), 3))
        p.drawEllipse(c, d / 2 - 1.5, d / 2 - 1.5)
        hits.append((QRectF(c.x() - d / 2 - 4, c.y() - d / 2 - 4, d + 8, d + 8), ("switch",)))
    return hits


# ------------------------------------------------------------------ amp
def paint_amp(p, base, look, effect, knobs, on, active_knob, shown):
    """Draws an amp (combo, small combo or head + cabinet) at (0, 0), unscaled. Returns the hit areas."""
    _, layout, tolex, panel, grille, piping, cap, logo_ink, light = look
    stack, small = layout == "stack", layout == "small"
    w = 250 if small else 296
    head_h = 82 if stack else (210 if small else 236)
    hits = []
    # handle
    hw = 90 if stack else 80
    hp = rounded(QRectF((w - hw) / 2, 0, hw, 9), (5, 5, 0, 0))
    p.fillPath(hp, vgrad(QRectF(0, 0, 1, 9), "#2a2a2a", "#0e0e0e"))

    def box(r):
        path = rounded(r, (9,) * 4)
        drop_shadow(p, path, 10, 18, 0.6)
        fill_tolex(p, path, r, tolex)
        p.save()
        p.setClipPath(path)
        p.fillRect(QRectF(r.left(), r.top(), r.width(), 1), rgba(255, 255, 255, 0.18))
        p.fillRect(QRectF(r.left(), r.bottom() - 2, r.width(), 2), rgba(0, 0, 0, 0.35))
        p.restore()

    head = QRectF(0, 8, w, head_h)
    box(head)
    inner = head.adjusted(9, 9, -9, -9)
    # panel: knobs + pilot light, centred, gap 10 (7 on the small combo)
    ksize = 17 if small else 19
    gap = 7 if small else 10
    idxs = knob_indexes(look, effect)
    items = []
    for k in idxs:
        name, mx, _ = effect.params[k]
        active = active_knob == k
        label = str(shown(name, knobs[k])) if active else name.upper()
        items.append((k, label, knobs[k] if k < len(knobs) else 0, mx, active,
                      max(ksize, knob_label_width(base, 7, label))))
    item_h = ksize + 3 + lh(7)
    panel_h = inner.height() if stack else 8 + item_h + 6
    pr_ = QRectF(inner.left(), inner.top(), inner.width(), panel_h)
    pp = rounded(pr_, (4,) * 4)
    fill_panel(p, pp, pr_, panel)
    p.save()
    p.setClipPath(pp)
    p.fillRect(QRectF(pr_.left(), pr_.top(), pr_.width(), 1), rgba(255, 255, 255, 0.25))
    p.restore()
    p.setPen(QPen(rgba(0, 0, 0, 0.4), 1))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(pr_.adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)
    ink = PANELS[panel][2]
    total = sum(it[5] for it in items) + gap * len(items) + 15
    x = pr_.center().x() - total / 2
    content_top = pr_.top() + 8
    content_h = pr_.height() - 14
    ky = content_top + (content_h - item_h) / 2 if stack else content_top
    for k, label, v, mx, active, iw in items:
        draw_knob_item(p, base, x, ky, iw, k, ksize, 0, label, v, mx, ink, cap, 7, active, hits)
        x += iw + gap
    # pilot light (align-self: center in the panel's content box)
    lit, core, glow, dark = LIGHTS[light]
    jc = QPointF(x + 7.5, content_top + (content_h if stack else item_h) / 2)
    p.setPen(Qt.NoPen)
    if on:
        g = QRadialGradient(jc, 17.5)
        for t, a in ((0, 0.55), (0.43, 0.5), (0.7, 0.16), (1, 0)):
            gc = QColor(glow)
            gc.setAlphaF(a)
            g.setColorAt(t, gc)
        p.setBrush(QBrush(g))
        p.drawEllipse(jc, 17.5, 17.5)
        g = QRadialGradient(QPointF(jc.x() - 1.5, jc.y() - 2), 7)
        g.setColorAt(0, QColor(lit))
        g.setColorAt(0.6, QColor(core))
        g.setColorAt(1, QColor(core))
        p.setBrush(QBrush(g))
    else:
        p.setBrush(QColor(dark))
    p.setPen(QPen(QColor("#8a8f96"), 2))
    p.drawEllipse(jc, 6.5, 6.5)
    hits.append((QRectF(jc.x() - 12, jc.y() - 12, 24, 24), ("switch",)))

    def grille_at(r):
        gp = rounded(r, (4,) * 4)
        fill_grille(p, gp, grille)
        inner_glow(p, gp, 18, 0.45)
        p.setBrush(Qt.NoBrush)
        if piping:
            p.save()
            p.setClipPath(gp)
            p.setPen(QPen(QColor(piping), 6))
            p.drawPath(gp)
            p.restore()
        else:
            p.setPen(QPen(rgba(0, 0, 0, 0.45), 1))
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)
        lf = font(base, 14, QFont.Black, 0.5, italic=True)
        p.setFont(lf)
        base_y = r.top() + 9 + QFontMetricsF(lf).ascent() + (lh(14) - QFontMetricsF(lf).height()) / 2
        p.setPen(rgba(0, 0, 0, 0.3))
        p.drawText(QPointF(r.left() + 12, base_y + 1), effect.name)
        p.setPen(QColor(logo_ink))
        p.drawText(QPointF(r.left() + 12, base_y), effect.name)

    if stack:
        cab = QRectF(0, head.bottom() + 3, w, 168)
        box(cab)
        grille_at(cab.adjusted(9, 9, -9, -9))
    else:
        grille_at(QRectF(inner.left(), pr_.bottom() + 8, inner.width(), inner.bottom() - pr_.bottom() - 8))
    return hits
