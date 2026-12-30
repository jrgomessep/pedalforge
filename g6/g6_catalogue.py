"""What the app knows about each effect of the Zoom G6: name, kind, blocks and knobs, by the id a patch keeps.

effects.json says what the pedal shows, knobs.json what a patch stores (name, highest value and default of each knob, from the
.ZD2 files of firmware 2.00). The IRs have no file: their 120 ids and their knobs are in the firmware (ARM 0xC0A61638,
DSP 0xC397CC00)."""
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
IR_FIRST, IRS = 0x1B000010, 120
LISTS = {"(−12…12, 24)": [*map(str, range(-12, 13)), "24"], "−10–−1, 1–10": [str(n) for n in range(-10, 11) if n],
         "(C … B)": "C C# D D# E F F# G G# A A# B".split()}
IR_VOL = "dB"                                        # -60 to -30 in steps of 0.2, then to 6 in steps of 0.1 (DSP 0xC397A920)
HIDDEN = ("Dummy", "Onf_2")                          # stored in the patch, not shown by the pedal
NOTE = "♪"                                           # a time set as a note of the tempo
OURS = {0x04001004: ("NAM LOADER", 2, [("Model", 99, 1), ("Bass", 100, 50), ("Middle", 100, 50), ("Treble", 100, 50),
                                       ("Input", 100, 50), ("Mix", 100, 100), ("Level", 150, 100)]),
        0x04001005: ("NAM LITE", 1, [("Model", 99, 1), ("Bass", 100, 50), ("Treble", 100, 50), ("Level", 150, 100)])}


@dataclass(frozen=True)
class Knob:
    index: int                                       # which parameter of the block
    name: str
    max: int
    default: int
    shown: str | None                                # the values the pedal shows, as effects.json writes them

    def text(self, value):
        """The value as the pedal shows it, or None when that is not known."""
        s = self.shown
        if s is None or not 0 <= value <= self.max:
            return None
        if (m := re.fullmatch(r"\((.+)\)", s)) and s not in LISTS:
            names = [x.strip() for x in m[1].split(",")]
            return names[value] if len(names) == self.max + 1 else None
        if s == IR_VOL:
            return f"{(value - 300) / 5 if value < 150 else (value - 450) / 10:.1f}"
        if s in LISTS:
            return LISTS[s][value]
        if s == "OFF–100":
            return "OFF" if value == 0 else str(value)
        if not (m := re.fullmatch(r"([−-]?\d+)–([−-]?\d+)(?: then note values)?", s)):
            return None
        lo, hi = (int(x.replace("−", "-")) for x in m.groups())
        extra = self.max - (hi - lo)
        if extra == 0 or extra > 0 and lo >= 0 and value <= hi - lo:
            return str(lo + value)
        if extra >= 13 and lo >= 0:                  # after the numbers come the notes
            return NOTE
        if self.max == 2 * (hi - lo):                # half steps
            return f"{lo + value / 2:g}"
        return None


@dataclass(frozen=True)
class Effect:
    id: int
    name: str
    group: str                                       # as in effects.json; "IR" or "" (not known)
    blocks: int
    knobs: tuple                                     # every one, the hidden ones too: the order is the patch's

    @property
    def is_ir(self):
        return self.group == "IR"

    @property
    def known(self):
        return bool(self.group)

    @property
    def shown_knobs(self):
        return [k for k in self.knobs if k.name not in HIDDEN]


@lru_cache(maxsize=None)
def stock():
    shown = json.loads((HERE / "effects.json").read_text(encoding="utf-8"))
    knobs = json.loads((HERE / "knobs.json").read_text(encoding="utf-8"))
    out = {}
    for key, e in shown.items():
        ranges = list(e["params"])

        def range_of(name):
            for r in ranges:
                if r.startswith(name + " "):
                    ranges.remove(r)
                    return r[len(name) + 1:].strip()
            return None
        out[int(key, 16)] = Effect(int(key, 16), e["name"], e["category"], e["blocks"], tuple(
            Knob(i, name, top, default, range_of(name)) for i, (name, top, default) in enumerate(knobs[key])))
    return out


@lru_cache(maxsize=None)
def effect(i):
    """The Effect with this id; one that is not known has no group and no knobs."""
    if i in OURS:
        name, blocks, knobs = OURS[i]
        return Effect(i, name, "Amp", blocks, tuple(Knob(k, n, top, d, f"0–{top}") for k, (n, top, d) in enumerate(knobs)))
    if IR_FIRST <= i < IR_FIRST + IRS:
        return Effect(i, f"IR {i - IR_FIRST + 1}", "IR", 1, tuple(
            Knob(k, *knob) for k, knob in enumerate((("LO", 100, 50, "0–100"), ("HI", 100, 50, "0–100"),
                                                     ("BAL", 200, 200, "−100–100"), ("VOL", 510, 270, IR_VOL)))))
    return stock().get(i) or Effect(i, f"{i:08X}", "", 1, ())
