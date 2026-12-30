"""How each effect of the Zoom G6 looks in the app, drawn by app/looks.py (the G3's and the G5's), plus the cabinets.

The looks only suggest the gear by its colours, shape and cloth: no logos. A look is one of looks.py's tuples or
("cab", rows of speakers, columns, covering, grille, piping, ink of the name)."""
from types import SimpleNamespace

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPen, QRadialGradient

from . import looks as L

A4 = (0, 1, 2, 3)


def pd(shape, c1, c2, ink, cap="black", k=A4):
    return ("pedal", shape, (c1, c2), ink, cap, k)


def like(name, k=A4):
    """The look of an effect of the G3 or the G5, with these knobs."""
    return L.PEDALS[name][:5] + (k,)


def amp(layout, tolex, panel, grille, piping, cap, ink, light="red"):
    return ("amp", layout, tolex, panel, grille, piping, cap, ink, light)


def cab(rows, cols, tolex, grille, piping, ink):
    return ("cab", rows, cols, tolex, grille, piping, ink)


AMP = {
    "7 HEAVEN": amp("stack", "black", "red", "black", None, "silver", "#ff6a5a"),
    "BG MK1": amp("small", "tweed", "black", "wheat", None, "black", "#3a2410"),
    "BG MK3": amp("small", "black", "black", "black", None, "black", "#d8d8d8"),
    "DZ DRV": amp("stack", "black", "blue", "black", None, "silver", "#7fb6ff", "blue"),
    "FD TWNR": amp("combo", "black", "black", "silver", None, "skirt", "#26282c"),
    "FD B-MAN": amp("combo", "tweed", "chrome", "oxblood", None, "brown", "#f3e6c4"),
    "FD DLXR": amp("small", "black", "black", "silver", None, "skirt", "#26282c"),
    "FD MASTER": amp("stack", "fawn", "cream", "oxblood", None, "cream", "#f3e6c4"),
    "HW 100": amp("stack", "black", "grey", "grey", "#e8e8e8", "black", "#f2f2f2"),
    "KRAMPUS": amp("stack", "red", "black", "black", None, "silver", "#ff8a7a"),
    "MATCH30": amp("combo", "black", "cream", "silver", "#f2f2f2", "cream", "#1c1c1c"),
    "MS 1959": amp("stack", "black", "gold", "basket", "#ececec", "gold", "#1c1c1c"),
    "MS 45os": amp("stack", "black", "white", "grey", "#e9dfc6", "gold", "#ffffff"),
    "MS 800": amp("stack", "black", "gold", "black", "#ececec", "gold", "#f4f4f4"),
    "MUDDY": amp("combo", "brown", "brown", "wheat", None, "brown", "#5a3a26"),
    "ORG120": amp("stack", "orange", "white", "basket", None, "black", "#1c1c1c"),
    "NAM LITE": like("NAM"),
    "NAM LOADER": amp("stack", "black", "black", "black", "#f2b24c", "black", "#f2b24c"),
    "POLLEX": amp("stack", "navy", "chrome", "black", None, "black", "#9bc0ff", "blue"),
    "Recti ORG": amp("stack", "black", "plate", "black", None, "black", "#e8e8e8"),
    "REDLOOM": amp("combo", "red", "cream", "wheat", None, "cream", "#5a2a1a"),
    "UK 30A": amp("combo", "black", "copper", "diamond", "#d9c9a3", "cream", "#f0e2c0"),
    "VELVET": amp("combo", "navy", "cream", "wine", "#e9dfc6", "black", "#f0e6cc"),
    "XtasyBlue": amp("stack", "black", "black", "grey", None, "silver", "#a9d0ff", "blue"),
}
CABINET = {
    "7H4x12": cab(2, 2, "black", "black", None, "#ff6a5a"),
    "BGN4x12": cab(2, 2, "black", "grey", None, "#ffffff"),
    "DZ4x12F": cab(2, 2, "black", "black", None, "#7fb6ff"),
    "FD2x12": cab(1, 2, "black", "silver", None, "#26282c"),
    "FD-B4x10": cab(2, 2, "tweed", "oxblood", None, "#f3e6c4"),
    "FD-DX1x12": cab(1, 1, "black", "silver", None, "#26282c"),
    "FD MA2x12": cab(1, 2, "fawn", "oxblood", None, "#f3e6c4"),
    "HW4x12": cab(2, 2, "black", "grey", "#e8e8e8", "#ffffff"),
    "KP4x12": cab(2, 2, "red", "black", None, "#ff8a7a"),
    "MA2x12": cab(1, 2, "black", "silver", "#f2f2f2", "#1c1c1c"),
    "MD1x12": cab(1, 1, "brown", "wheat", None, "#5a3a26"),
    "MK1 1x12": cab(1, 1, "tweed", "wheat", None, "#3a2410"),
    "MK3 1x12": cab(1, 1, "black", "black", None, "#d8d8d8"),
    "MS4x12": cab(2, 2, "black", "black", "#ececec", "#f4f4f4"),
    "MS4x12AL": cab(2, 2, "black", "grey", "#e9dfc6", "#ffffff"),
    "MS4x12GB": cab(2, 2, "black", "basket", "#ececec", "#1c1c1c"),
    "ORG4x12": cab(2, 2, "orange", "basket", None, "#1c1c1c"),
    "PL4x12": cab(2, 2, "navy", "black", None, "#9bc0ff"),
    "RCT4x12": cab(2, 2, "black", "black", "#9ca1a7", "#e8e8e8"),
    "RED4x10": cab(2, 2, "red", "wheat", None, "#5a2a1a"),
    "UK2x12": cab(1, 2, "black", "diamond", "#d9c9a3", "#f0e2c0"),
    "VT4x12": cab(2, 2, "navy", "wine", "#e9dfc6", "#f0e6cc"),
}
DRIVE = {
    "Aco.Sim": like("Aco.Sim"),
    "BG GRID": pd("std", "#e9eaec", "#b4b8be", "#1a1a1a"),
    "HG THRTTL": pd("std", "#2a2b2f", "#121316", "#ff4a3a", "silver"),
    "DIST 1": like("Dist 1"),
    "DIST Plus": like("Dist+"),
    "DYN Drive": pd("mini", "#b8492a", "#86301a", "#ffe9cf", "cream"),
    "EP Stomp": pd("mini", "#4c5a4c", "#2f3b30", "#f1ead2", "cream"),
    "GoldDrive": pd("wide", "#d9b04a", "#a67d1e", "#2a1d05", "brown"),
    "MetalWRLD": like("MetalWRLD"),
    "NYC Muff": like("GreatMuff"),
    "OctFuzz": pd("wide", "#2a55a8", "#183872", "#ffffff"),
    "OutputBST": like("Booster"),
    "OverDrive": like("OverDrive"),
    "Razor DRV": pd("std", "#c9ced4", "#7f868e", "#a3121c"),
    "RC Boost": pd("std", "#fafafa", "#dcdee1", "#1c1c1c"),
    "RedCR+BST": pd("wide", "#b31e1e", "#7f1212", "#ffffff", "cream", (0, 1, 2, 3, 6)),
    "RedCrunch": pd("compact", "#c42a24", "#8e1713", "#ffffff", "boss"),
    "SpotBoost": pd("round", "#f0d04a", "#c79f1c", "#241a05", k=(0, 1, 2)),
    "Squeak": like("Squeak"),
    "SweetDrv": pd("std", "#3f9fd8", "#2673a6", "#ffffff", "cream"),
    "TB MK1.5": pd("wide", "#8d9299", "#5c6168", "#111111"),
    "TS+Boost": pd("wide", "#4aa057", "#2f7a3b", "#f3f3e6", "black", (0, 1, 2, 4)),
    "TS Drive": pd("ts", "#4aa057", "#2f7a3b", "#f3f3e6", k=(0, 2, 3)),
    "UpOctBSTR": pd("std", "#f08fb4", "#c65f88", "#2a0f18"),
    "VioletDST": pd("std", "#7a3fb0", "#53267f", "#ffffff", "silver"),
    "WaveSHPR": pd("std", "#14323a", "#091c22", "#4fe3d0", "silver"),
    "Zen O.DRV": pd("mini", "#26262b", "#101013", "#e9c46a", "cream"),
}
DYNAMICS = {
    "BlackOpt": pd("mini", "#26272b", "#0f1012", "#f2f2f2", "cream"),
    "Comp": like("Comp"),
    "GrayComp": pd("mini", "#a5a9af", "#767b82", "#141414"),
    "LMT-76": pd("rack", "#26272a", "#121315", "#e8e8e8", "silver"),
    "MuteSW": pd("std", "#3a2a2c", "#1e1416", "#ff6a5a", k=(0, 1)),
    "NoiseGate": pd("std", "#5c4a3a", "#3b2e22", "#ffe0b0", "cream"),
    "OptComp": pd("wide", "#e4dcc4", "#b9ae8c", "#3a2a1a", "brown"),
    "RackComp": like("RackComp"),
    "SlowATTCK": like("SlowATTCK"),
    "ZNR": like("ZNR"),
}
FILTER = {
    "AutoWah": like("AutoWah"),
    "Cry": like("Cry"),
    "EG FLTR": pd("wood", "#181818", "#0e0e0e", "#ffcf5a"),
    "Exciter": pd("std", "#f3c9a0", "#d79c66", "#3a1d08", k=(0, 1, 2)),
    "Gt GEQ": pd("eq", "#e9eaec", "#b9bcc1", "#1a1a1a", k=("160", "400", "800", "3.2k", "6.4k", "12k", "VOL")),
    "Gt GEQ 7": pd("eq", "#3b4048", "#23262b", "#f2f2f2", k=("100", "200", "400", "800", "1.6k", "3.2k", "6.4k", "VOL")),
    "LFO FLTR": pd("wide", "#5a3a8a", "#38215c", "#d9ff8a", "silver"),
    "LowPassFL": pd("std", "#31506e", "#1b3148", "#ffd58a", "cream"),
    "ParaEQ": like("ParaEQ"),
    "Resonance": like("Resonance"),
    "RndmFLTR": like("RndmFLTR"),
    "SeqFLTR": like("SeqFLTR"),
    "Step": like("Step"),
    "St Gt GEQ": pd("eq", "#3c74b4", "#25508a", "#ffffff", k=("160", "400", "800", "3.2k", "6.4k", "12k", "VOL")),
}
MODULATION = {
    "AnalogCho": pd("compact", "#8fb6c9", "#5f8aa0", "#141414", "boss"),
    "BendCho": like("BendCho"),
    "Chorus": like("Chorus"),
    "CloneCho": pd("wide", "#e4e6e9", "#aeb2b8", "#1d4f8f"),
    "CoronaTri": pd("std", "#2f78c0", "#1c5490", "#ffffff"),
    "Detune": like("Detune"),
    "Duo Phase": like("DuoPhase", (0, 1, 4, 5)),
    "GEMINOS": pd("wide", "#2b2342", "#171126", "#ffd166", "silver"),
    "HPS": like("HPS"),
    "Kick FLNG": pd("wide", "#d8b52c", "#a88710", "#141414"),
    "MonoPitch": like("MonoPitch"),
    "Octave": like("Octave"),
    "Phaser": like("Phaser"),
    "PitchSHFT": like("PitchSHFT"),
    "PolyShift": pd("std", "#e8472f", "#b02a18", "#ffffff", "cream"),
    "RingMod": like("RingMod"),
    "Slicer": like("Slicer"),
    "StereoCho": like("StereoCho"),
    "StonePha": pd("wide", "#e7e3d8", "#b6b0a0", "#d8601a"),
    "SuperCho": pd("compact", "#4fb3e6", "#2585b8", "#ffffff", "boss"),
    "SwellVibe": pd("std", "#1f6f7a", "#124a52", "#ffe0a8", "cream"),
    "TheVibe": like("TheVibe"),
    "Tremolo": like("Tremolo"),
    "Vibrato": like("Vibrato"),
    "VinFLNGR": like("VinFLNGR"),
    "WarpPhase": like("WarpPhase"),
}
SFX = {
    "AutoPan": pd("wide", "#23343a", "#121e22", "#7fe0ff", "silver"),
    "BitCrush": like("BitCrush"),
    "Bomber": like("Bomber", (0, 1, 2)),
    "HotSpice": pd("wood", "#181818", "#0e0e0e", "#ffb35a", "gold"),
    "LoopRoll": pd("round", "#28a58a", "#167160", "#ffffff", "cream", (0, 1, 2)),
}
DELAY = {
    "AnalogDly": like("AnalogDly"),
    "A-Pan DLY": pd("wide", "#2c4a7a", "#18305a", "#bfe0ff", "silver"),
    "Delay": like("Delay"),
    "Dual DLY": pd("wide", "#34373d", "#1b1d21", "#6fd6ff", "silver", (0, 1, 2, 3)),
    "DynaDelay": like("DynaDelay"),
    "FilterDly": like("FilterDly"),
    "Hold DLY": pd("rack", "#2b2430", "#16111a", "#ffb0e0", "silver", (0, 1, 3, 4)),
    "ICE Delay": pd("std", "#d8f1fb", "#9fcfe4", "#12506e", "silver"),
    "ModDelay": like("ModDelay"),
    "P-P Delay": pd("std", "#f08a3c", "#c0601a", "#1c0e04"),
    "PhaseDly": like("PhaseDly"),
    "Pitch DLY": like("PitchDly"),
    "ReverseDL": like("ReverseDL"),
    "SlapBackD": pd("mini", "#ead9ae", "#c4ac74", "#7a2a1a", "brown"),
    "SlwAtkDly": pd("std", "#7fb8a4", "#4f8a76", "#10261e", "cream"),
    "SoftEcho": pd("mini", "#a99ad0", "#7a69a8", "#1c1430", "cream"),
    "TapeEcho": like("TapeEcho"),
    "TapeEcho3": pd("tape", "#5a5f58", "#383c37", "#f1ead2", "black", (4, 5, 6, 0)),
}
REVERB = {
    "Air": like("Air", (0, 1, 2)),
    "Ambience": pd("std", "#dce9e4", "#aac4ba", "#1e4a3c", "cream"),
    "BrghtHall": pd("std", "#8f78dc", "#6550ac", "#ffffff", "silver"),
    "BrghtRoom": pd("std", "#6aa0e0", "#4274b4", "#ffffff", "silver"),
    "Chamber": pd("std", "#7a4a3a", "#523026", "#ffe4cf", "cream"),
    "Church": pd("std", "#3a2a5e", "#21163a", "#ffd166", "gold"),
    "EarlyRef": like("EarlyRef"),
    "FD Spring": pd("wide", "#232326", "#121214", "#f4f4f4", "skirt"),
    "GateRev": pd("rack", "#3a2740", "#201425", "#ff9be1", "silver"),
    "Hall": like("Hall"),
    "HD Hall": like("Arena", A4),
    "HoldVerb": pd("wide", "#2f5e6e", "#1a3b47", "#c8f4ff", "silver"),
    "ParticleR": pd("round", "#2a2f6a", "#14183f", "#a9f0ff", "silver", (0, 1, 2)),
    "Plate": pd("rack", "#c8ccd1", "#8d939a", "#1a1a1a"),
    "Room": pd("std", "#4a7d6a", "#2f584a", "#ffffff", "cream"),
    "SpaceHole": pd("wide", "#141428", "#05050f", "#c7a6ff", "silver"),
    "Spring": like("Spring"),
}
PEDAL = {
    "BlackWah": like("PedalCry", ()),
    "ChromeWah": like("PedalVx", ()),
    "OSC Echo": pd("wah", "#3c4b40", "#26312a", "#f1ead2", "rubber", ()),
    "Output VP": pd("wah", "#c9ccd1", "#8f949a", "#1a1a1a", "rubber", ()),
    "P-BitCRSH": pd("wah", "#7a7f87", "#555a61", "#c4ff4a", "rubber", ()),
    "PDL Delay": pd("wah", "#f2f2f2", "#cfd1d4", "#1d4f8f", "rubber", ()),
    "PDL Drive": pd("wah", "#e8862c", "#b55f10", "#1c0e04", "rubber", ()),
    "PDL FLNGR": pd("wah", "#7d55b0", "#5e3a8e", "#ffffff", "rubber", ()),
    "PDL MnPit": like("PDL MnPit", ()),
    "PDL PHSR": pd("wah", "#f3a02a", "#c4700f", "#141414", "chrome", ()),
    "PDL Pitch": like("PDL Pitch", ()),
    "PDL Reso": pd("wah", "#a4c83f", "#7d9f22", "#141414", "rubber", ()),
    "PDL Rev": pd("wah", "#5d48a0", "#3f2f74", "#ffffff", "rubber", ()),
    "PDL Roto": pd("wah", "#8a5a32", "#5a371b", "#f3e6c8", "rubber", ()),
    "PDL Vibe": pd("wah", "#3a3631", "#1d1b18", "#e8d9b0", "chrome", ()),
    "PDL Vol": pd("wah", "#4b5058", "#30343a", "#f1f1f1", "rubber", ()),
    "VoiceWah": pd("wah", "#e04a7a", "#b52d59", "#ffffff", "rubber", ()),
    "WAH100": pd("wah", "#26262a", "#101013", "#7fe0a3", "rubber", ()),
}
ROUTING = {
    "FxLoop": pd("std", "#3f434a", "#24272c", "#7fe0a3", "silver"),
    "Send": pd("std", "#3f434a", "#24272c", "#f2b24c", "silver"),
    "Return": pd("std", "#3f434a", "#24272c", "#7fb6ff", "silver"),
}
IR = cab(2, 2, "black", "black", "#f2b24c", "#f2b24c")
LOOKS = {**AMP, **CABINET, **DRIVE, **DYNAMICS, **FILTER, **MODULATION, **SFX, **DELAY, **REVERB, **PEDAL, **ROUTING}
# the names looks.py gives the knobs it draws on an amp
AMP_NAMES = {"GAIN": "Gain", "GAIN1": "Gain", "TREBLE": "Trebl", "MIDDLE": "Middl", "BASS": "Bass", "PRESENCE": "Prese",
             "VOLUME": "Level"}
CABS = {(2, 2): (220, 220), (1, 2): (250, 166), (1, 1): (190, 186)}


def look_for(effect):
    """effect: a g6_catalogue.Effect."""
    return IR if effect.is_ir else LOOKS.get(effect.name, L.DEFAULT)


def size_of(look):
    return CABS[look[1:3]] if look[0] == "cab" else L.size_of(look)[:2]


COVERINGS = {"red": "#b3262c", "orange": "#e8772a", "navy": "#3f66b8", "tweed": "#d0a35c", "fawn": "#c9ab7e", "brown": "#a06a44"}


def light_of(effect):
    """The colour of the effect's footswitch: the one its picture is known by, bright enough to be a light. Black gear lends the
    colour of its piping or its name."""
    look = look_for(effect)
    if look[0] == "pedal":
        body, ink = QColor(look[2][0]), look[3]
        if body.hslSaturationF() < .15 and .28 < body.lightnessF() < .5:
            return QColor("#a3aab5")                     # grey, not the white of its name
        colours = [body, ink]
    else:
        covering, piping, ink = (look[2], look[5], look[7]) if look[0] == "amp" else (look[3], look[5], look[6])
        colours = [COVERINGS.get(covering, "#000000"), piping or "#000000", ink]
    colours = [QColor(c) for c in colours]
    colour = next((c for c in colours if c.lightnessF() > .7 or c.lightnessF() > .32 and c.hslSaturationF() > .25), colours[0])
    h, s, light, _ = colour.getHslF()
    return QColor.fromHslF(max(h, 0), s, min(max(light, .58), .93))


def paint_cab(p, base, look, name):
    """A cabinet: covering, grille cloth with the speakers showing through it, corners and the name."""
    _, rows, cols, tolex, grille, piping, ink = look
    w, h = size_of(look)
    r = QRectF(0, 0, w, h)
    path = L.rounded(r, (9,) * 4)
    L.fill_tolex(p, path, r, tolex)
    L.insets(p, path, r)
    g = r.adjusted(12, 12, -12, -12)
    gp = L.rounded(g, (4,) * 4)
    L.fill_grille(p, gp, grille)
    p.save()
    p.setClipPath(gp)
    cw, ch = g.width() / cols, g.height() / rows
    d = min(cw, ch) - 8
    for i in range(rows):
        for j in range(cols):
            c = QPointF(g.left() + cw * (j + .5), g.top() + ch * (i + .5))
            q = QRadialGradient(c, d / 2)
            for t, a in ((0, .30), (.27, .34), (.30, .12), (.80, .34), (.86, .08), (.93, .42), (1, 0)):
                q.setColorAt(t, L.rgba(0, 0, 0, a))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(q))
            p.drawEllipse(c, d / 2, d / 2)
    p.restore()
    L.inner_glow(p, gp, 16, .4)
    p.setBrush(Qt.NoBrush)
    if piping:
        p.save()
        p.setClipPath(gp)
        p.setPen(QPen(QColor(piping), 6))
        p.drawPath(gp)
        p.restore()
    for x, y in ((0, 0), (w - 20, 0), (0, h - 20), (w - 20, h - 20)):      # corners
        p.save()
        p.setClipPath(path)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#0c0c0d"))
        cx, cy = (0 if x == 0 else w), (0 if y == 0 else h)
        p.drawEllipse(QPointF(cx, cy), 17, 17)
        p.setBrush(QColor("#8a8f96"))
        p.drawEllipse(QPointF(cx + (6.5 if x == 0 else -6.5), cy + (6.5 if y == 0 else -6.5)), 1.8, 1.8)
        p.restore()
    f = L.font(base, 15, QFont.Black, .5, italic=True)
    p.setFont(f)
    p.setPen(L.rgba(255, 255, 255, .45) if QColor(ink).lightness() < 90 else L.rgba(0, 0, 0, .45))
    p.drawText(QPointF(g.left() + 11, g.top() + 23), name)
    p.setPen(QColor(ink))
    p.drawText(QPointF(g.left() + 10, g.top() + 22), name)



def paint(p, base, effect, values, on):
    """Draws the effect at (0, 0), as big as size_of() says, with its knobs at these values."""
    look = look_for(effect)
    if look[0] == "cab":
        paint_cab(p, base, look, effect.name)
        return
    is_amp = look[0] == "amp"
    params = [(AMP_NAMES.get(k.name, k.name) if is_amp else k.name, k.max, k.default) for k in effect.knobs]
    e = SimpleNamespace(name=effect.name, cat="amp" if is_amp else "fx", params=params, empty=False)
    if effect.name == "NAM LOADER":
        e.amp_knobs = ("Model", "Bass", "Middle", "Treble", "Input", "Level")
    draw = L.paint_amp if is_amp else L.paint_pedal
    draw(p, base, look, e, values, on, None, lambda name, value: str(value))
