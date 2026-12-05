"""G3 2.10 effect catalogue: ID, name, DSP cost and knobs, read from the firmware map
(g3/docs/g3_effects_map_2.10.md), plus category and colour for the editor."""
import re
from dataclasses import dataclass
from pathlib import Path

MAP = Path(__file__).resolve().parent.parent / "g3" / "docs" / "g3_effects_map_2.10.md"
THRU = 107
CABIR_ID = 9                     # Bomber on the original firmware, CabIR on a PedalForge one
DSP_LIMIT = 200.0                # measured on the G3 between 190 and 222 (phase F4)
DSP_SCALE = 222.0
DSP_WARN = 180.0                 # amber from here, red from DSP_BAD (Configurações)
DSP_BAD = 200.0

CATS = {
    "dyn": ("Dinâmica", "#5b6270"), "flt": ("Filtro", "#7d8a2a"), "drv": ("Drive", "#c7781e"),
    "amp": ("Amp", "#a8402f"), "cab": ("IR", "#8a6a2c"), "mod": ("Modulação", "#2f6fa8"),
    "dly": ("Delay", "#1f8a7a"), "rev": ("Reverb", "#6b4fa8"), "thru": ("Vazio", "#3a3c42"),
}
SPECIAL = {0: "flt", 1: "mod", 2: "mod", 3: "mod", 4: "dly", 5: "dly", 6: "dly", 7: "dly", 8: "mod", 9: "mod",
           10: "mod", 11: "mod", 12: "flt", 13: "flt", 14: "mod", 15: "dly", 16: "dly", 17: "rev", 18: "rev",
           19: "mod", 20: "flt", 21: "mod", 22: "drv", 37: "flt", 67: "flt", 68: "flt", 69: "mod", 70: "mod",
           105: "rev", 106: "mod", 107: "thru"}
RANGES = [(23, 29, "dyn"), (30, 36, "flt"), (37, 52, "mod"), (53, 59, "dly"), (60, 66, "rev"), (71, 91, "drv"),
          (92, 104, "amp"), (108, 116, "amp")]


@dataclass
class Effect:
    id: int
    name: str
    cost: float
    params: list                 # [(name, max, default)] in parameter order (MIDI param 2 + k)
    cat: str
    custom: bool = False         # PedalForge's own (CabIR)

    @property
    def cat_label(self):
        return CATS[self.cat][0]

    @property
    def colour(self):
        return CATS[self.cat][1]


def category(i):
    if i in SPECIAL:
        return SPECIAL[i]
    return next((c for a, b, c in RANGES if a <= i <= b), "mod")


def load(path=MAP):
    out = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        m = re.match(r"\| (\d+) \| ([^|]+?) \|(?:[^|]*\|){2} ([\d.]+) \|(?:[^|]*\|){2} ([^|]*)\|", line)
        if not m:
            continue
        i, name, cost, params = int(m[1]), m[2].strip(), float(m[3]), m[4].strip()
        knobs = []
        for p in filter(None, (x.strip() for x in params.split(","))):
            pm = re.match(r"(.+) (\d+)/(\d+)$", p)
            if pm and pm[1] != "OnOff":
                knobs.append((pm[1], int(pm[2]), int(pm[3])))
        out[i] = Effect(i, name, cost, knobs, category(i))
    if len(out) != 117:
        raise ValueError(f"effect map: {len(out)} effects read from {path}, 117 expected")
    out[THRU].name = "Vazio"
    return out


def with_cabir(effects, n_irs=10):
    """The catalogue for a pedal flashed with PedalForge: ID 9 is CabIR (IR, HPF, LPF, Level)."""
    effects = dict(effects)
    bomber = effects[CABIR_ID]
    effects[CABIR_ID] = Effect(CABIR_ID, "CabIR", bomber.cost,
                               [("IR", max(0, n_irs - 1), 0), ("HPF", 10, 0), ("LPF", 10, 10), ("Level", 150, 100)],
                               "cab", custom=True)
    return effects


EQ_GAINS = {"160", "400", "800", "3.2k", "6.4k", "12k", "Gain1", "Gain2"}   # formatter 0xc0023a10, 0..24


def shown(param_name, value):
    """Value as the pedal shows it (PROTOCOL.md section 5: THRSH is stored as shown - 1; the EQ gains,
    GraphicEQ bands and ParaEQ Gain1/2, are stored 0..24 and shown as -12..+12 dB)."""
    if param_name in EQ_GAINS:
        db = value - 12
        return f"{db:+d} dB" if db else "0 dB"
    return value + 1 if param_name == "THRSH" else value
