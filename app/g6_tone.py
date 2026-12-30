"""Tone assistant for the Zoom G6 (no Qt, no network, no USB): what is sent to the AI and what comes back.

The same conversation as ai_tone.py (the player's gear, the answer's shape, the pasted text) with the G6's rules: nine blocks,
effects of one or two, the declared loads, one Pedal effect, the four footswitches, amps without a cabinet of their own, the
cabinet IRs and PedalForge's NAM. A checked answer becomes a ptcf.Patch that the pedal can play without storing it."""
import copy
import json
import re
from dataclasses import dataclass, field
from functools import lru_cache

from .ai_tone import EMPTY_TIP, Checked
from .g6_page import g6_catalogue, g6_chain, nam_file, nam_setup, ptcf

GEAR = g6_catalogue.HERE / "gear.json"
# Zoom's G6 IR chart (2021): three microphone positions of each cabinet, and one mix. They are IR 1 to 70 of the pedal, in this order
# (the factory patches agree: KRAMPUS plays IR 55, MUDDY IR 64). From 71 on they are the player's.
CABS = ("Marshall 1960A 4x12, Celestion", "Marshall 1960B 4x12, Celestion Greenback", "Marshall JTM45 Offset 4x12, Celestion Alnico",
        "Fender '65 Twin Reverb 2x12, Jensen", "Fender '59 Bassman 4x10, Jensen", "Fender '65 Deluxe Reverb 1x12, Jensen",
        "Fender Tone Master 2x12, Celestion G12-80", "early British combo 2x12, Celestion Alnico (for UK 30A)",
        "Mesa Boogie Mark I 1x12, Altec", "Mesa Boogie Mark III 1x12, Celestion Black Shadow", "Bogner Ecstasy 4x12, Celestion",
        "Hiwatt SE-4123 4x12, Fane", "Mesa Boogie Recto 4x12, Celestion Vintage 30", "Orange PPC412 4x12, Celestion Vintage 30",
        "Diezel 412F 4x12, Celestion Vintage 30", "Matchless DC-30 2x12, Celestion", "Marshall 1960B 4x12, Celestion Vintage 30",
        "KRAMPUS 4x12", "REDLOOM 4x10", "VELVET 4x12", "MUDDY 1x12", "7 HEAVEN 4x12", "POLLEX 4x12")
MIXED = 16                                           # the cabinet with a fourth IR
FACTORY_IRS = 3 * len(CABS) + 1
IR_ZERO, IR_MOST = 450, 400                          # raw VOL: 0 dB, and the most the assistant may ask for (-5 dB)
NAM_MOST = 130                                       # Level of our effects: 100 = as captured
FEET = len(g6_chain.SWITCHES)
LOUD = {"VOL", "Vol", "VOLUME", "Level"}


@dataclass
class Context:
    """What the assistant may use: this pedal's effects, loads, captures and IRs."""
    state: nam_setup.State
    own_irs: frozenset = frozenset()                 # the numbers of the player's IRs that the stored patches use
    base: ptcf.Patch | None = None                   # the open patch, whose values may always be kept

    @classmethod
    def of(cls, state, base=None):
        """From the reading of the pedal. Which of the player's IRs are there is only known by the patches that play them."""
        used = {b.effect - g6_catalogue.IR_FIRST + 1 for data in state.stored for b in ptcf.Patch(data).blocks
                if g6_catalogue.effect(b.effect).is_ir}
        return cls(state, frozenset(n for n in used if n > FACTORY_IRS), base)

    def keeps(self, effect, knob, value):
        """Whether this is the knob's default, or what it has in the open patch: a note of the tempo, for one."""
        return value == knob.default or self.base is not None and any(
            b.effect == effect.id and b.param(knob.index) == value for b in self.base.blocks)

    def usable(self):
        """{name: Effect} the assistant may choose, but for the IRs."""
        ids = [*g6_catalogue.stock(), *nam_setup.IDS]
        found = [g6_catalogue.effect(i) for i in ids if self.state.has_effect(i) and self.state.load_of(i) is not None]
        return {e.name: e for e in found if e.id not in nam_setup.IDS or self.captures}

    def use_text(self, checked):
        return f"DSP {nam_setup.percent(checked.dsp)}%"

    @property
    def captures(self):
        """{number: name} of the NAM captures on the pedal."""
        out = {}
        for n, data in sorted(self.state.captures.items()):
            try:
                out[n] = nam_file.parse(data)[0].strip()
            except nam_file.NamFileError:
                continue
        return out

    def find(self, name):
        """The Effect with this name, "IR 12" included; None when the pedal does not have it."""
        if m := re.fullmatch(r"IR\s*0*(\d+)", name.strip(), re.I):
            n = int(m[1])
            return g6_catalogue.effect(g6_catalogue.IR_FIRST + n - 1) if 1 <= n <= FACTORY_IRS or n in self.own_irs else None
        return self.usable().get(name)


@lru_cache(maxsize=None)
def gear():
    d = json.loads(GEAR.read_text(encoding="utf-8"))
    d.pop("_about")
    return d


def full_rig(name):
    """The capture already has the cabinet in it: its name says so ("no cab" says that it does not)."""
    name = re.sub(r"[\W_]+", " ", name.lower())
    if re.search(r"\b(no|non|without|w o|sem|minus) ?cab|\bcabless\b", name):
        return False
    return bool(re.search(r"full ?rig|\bcab(s|inet|inets)?\b", name))


# ---------------------------------------------------------------- what is sent
def _hint(effect, knob):
    """What the raw values of a knob mean, when they are not what the pedal shows."""
    if effect.id in nam_setup.IDS and knob.name == "Model":
        return "number of the capture"
    if effect.id in nam_setup.IDS and knob.name == "Level":
        return f"100 = as captured, at most {NAM_MOST}"
    first, last = knob.text(0), knob.text(knob.max)
    if first is None:
        return "scale not known: leave the default"
    if knob.max <= 12 and not (first or "").lstrip("-").replace(".", "").isdigit():
        return ", ".join(f"{v} = {knob.text(v)}" for v in range(knob.max + 1))
    if last == g6_catalogue.NOTE:                    # the notes come after the times
        top = next(v for v in range(knob.max, -1, -1) if knob.text(v) != g6_catalogue.NOTE)
        return f"0..{top} = {first}..{knob.text(top)}; do not go above {top}"
    if first in ("0", "OFF") and last == str(knob.max):
        return ""
    if knob.shown in g6_catalogue.LISTS and last == "24":
        return f"shown as {first}..{knob.text(knob.max - 1)}, then {last}"
    return f"shown as {first}..{last}"


def _top(effect, knob):
    """The highest raw value the assistant may use."""
    if effect.is_ir and knob.name == "VOL":
        return IR_MOST
    if effect.id in nam_setup.IDS and knob.name == "Level":
        return NAM_MOST
    if knob.text(knob.max) == g6_catalogue.NOTE:
        return next(v for v in range(knob.max, -1, -1) if knob.text(v) != g6_catalogue.NOTE)
    return knob.max


def catalogue_text(ctx):
    """One line per effect: kind, blocks, load, what it is modelled on and its knobs."""
    lines = []
    for e in ctx.usable().values():
        knobs = "; ".join(f"{k.name} 0..{k.max} default {k.default}" + (f" ({h})" if (h := _hint(e, k)) else "") for k in e.shown_knobs)
        about = "a neural capture of a real amp: see NAM" if e.id in nam_setup.IDS else gear().get(e.name, "")
        lines.append(f"- {e.name} [{e.group}; {e.blocks} block{'s' * (e.blocks > 1)}; load {ctx.state.load_of(e.id):g}]"
                     + (f" {about}." if about else "") + (f" Knobs: {knobs}" if knobs else " No knobs."))
    return "\n".join(lines)


def ir_text(ctx):
    lines, n = [], 1
    for k, cab in enumerate(CABS):
        lines.append(f"- {cab}: IR {n} (1 inch), IR {n + 1} (12 inches), IR {n + 2} (room)" + (f", IR {n + 3} (mix)" if k == MIXED else ""))
        n += 4 if k == MIXED else 3
    if ctx.own_irs:
        lines.append(f"- The player's own IRs, contents not known, only if the player asks for them: "
                     f"{', '.join(f'IR {n}' for n in sorted(ctx.own_irs))}")
    return "\n".join(lines)


def nam_text(ctx):
    if not ctx.captures or not nam_setup.IDS.keys() & {e.id for e in ctx.usable().values()}:
        return "There is no NAM capture on this pedal."
    names = "\n".join(f"  {n} = {name}" + (" (has its cabinet)" if full_rig(name) else "") for n, name in ctx.captures.items())
    return ("NAM LOADER and NAM LITE (PedalForge's) play neural captures of real amps; the captures on this pedal (knob Model):\n"
            f"{names}\n- Use one when its amp is the one the request names or is clearly closer than any Zoom amp; no Zoom amp with it. "
            "A drive or boost goes before it. It needs a cabinet after it like any amp, unless the capture has its own.")


def system_prompt(ctx):
    """The fixed part of the request (the same for every request with this pedal as it is)."""
    return f"""You design guitar tones for a Zoom G6 (firmware 2.00) multi-effects pedal, through PedalForge (an open-source editor).
Answer with one patch that fits the request and the player's gear. Explain choices briefly and in the language given in the request.

PEDAL RULES
- The patch is a chain of effects in series, the first in the list first in the signal path. It has {ptcf.MAX_BLOCKS} blocks; each effect takes the
  blocks given for it (amps take 2), so count blocks, not effects.
- Use only the effects listed below, by their exact name, and only the knobs listed for each, by exact name.
  Knob values are raw integers from 0 to the given maximum; a knob you leave out keeps its default.
- Each effect has a load; the sum of all of them, those that are off too, must stay below {nam_setup.LIMIT}.
- At most one effect of the Pedal kind (the expression pedal controls it), one Send or FxLoop and one Return or FxLoop. Use a Pedal effect
  only when the request asks for something under the foot (wah, volume, pitch).
- 'foot': true gives the effect one of the {FEET} footswitches, which turn it on and off: at most {FEET}, for what the player would switch while
  playing (drive, solo boost, modulation, delay). Effects that start off ('on': false) need one.
- Zoom amps have NO cabinet in them. Into monitors, a flat speaker, PA, desk, headphones or interface, put ONE cabinet right after the
  amp: an IR (the most real; load {nam_setup.IR_LOAD:g}) or, when the load does not fit, a Cabinet effect with MIC = 1.
  Into a guitar amp's input or effects return the real speaker is the cabinet: no IR and no Cabinet effect with MIC = 1.
- Into the input of a guitar amp: normally no amp either, only drives and effects.
- Order as on a real pedalboard unless there is a reason not to: dynamics/wah, drive, amp, cabinet, EQ, modulation, delay, reverb.
  A noise reduction (ZNR) helps high gain.
- Keep levels safe. In the factory patches an amp's VOLUME is around 60, a drive's VOL around 65 and an IR's VOL between 250 and 315
  (raw; {IR_ZERO} = 0 dB); stay near that.
- Single coils have less output than humbuckers: a bit more gain for them; humbuckers into high gain need less.
  With HSS or HSH, say in 'summary' which pickup position the tone is meant for.
- Name: up to {ptcf.NAME_LEN} characters (letters, digits, space and simple punctuation).

NAM
{nam_text(ctx)}
- 'rig_tip' says what would get closer than what the pedal has (all fields empty when the patch already suits the tone):
  'nam': what to search on TONE3000 for a capture (make, model, channel), only when neither a Zoom amp nor a capture on the pedal is of the
  request's amp; 'ir': always ""; 'use': always []; 'text': one or two short sentences for the player, in the request's language.

CABINET IRS (each is an effect of 1 block, load {nam_setup.IR_LOAD:g}, named "IR <number>")
{ir_text(ctx)}
Knobs of every IR: LO 0..100 default 50; HI 0..100 default 50; BAL 0..200 default 200 (200 = only the cabinet; leave it); VOL 0..510 default 270 (at most {IR_MOST})

EFFECTS
{catalogue_text(ctx)}
"""


ANSWER_SCHEMA_TEXT = """{"name": "...", "slots": [{"effect": "...", "on": true, "foot": false, "knobs": [{"name": "...", "value": 0}], "why": "..."}], "summary": "...", "rig_tip": {"text": "", "nam": "", "ir": "", "use": []}}"""


def describe_patch(p, ctx):
    """A patch in the answer's format. What the assistant may not choose is left out."""
    out, at, feet = [], 0, g6_chain.on_foot(p)
    for u in g6_chain.units(p):
        e, b = g6_catalogue.effect(u.effect), u.blocks[0]
        if not u.empty and ctx.find(e.name) is not None:
            out.append({"effect": e.name, "on": b.on, "foot": at in feet,
                        "knobs": [{"name": k.name, "value": b.param(k.index)} for k in e.shown_knobs], "why": ""})
        at += u.span
    return {"name": p.name, "slots": out, "summary": "", "rig_tip": dict(EMPTY_TIP)}


def user_message(ctx, setup, request, lang="pt", current=None):
    """The request's variable part: gear, what the player wants (and the patch to start from)."""
    parts = [f"Language for 'why' and 'summary': {'Brazilian Portuguese' if lang == 'pt' else 'English'}.",
             "PLAYER'S GEAR", setup.text(), "", "REQUEST", request.strip()]
    if current is not None:
        parts += ["", "Start from this current patch (change what the request needs, keep the rest):",
                  json.dumps(describe_patch(current, ctx), ensure_ascii=False)]
    return "\n".join(parts)


def copy_paste_prompt(ctx, setup, request, lang="pt", current=None, history=()):
    """The whole request as one text to paste into an AI chat (history: [(answer JSON text, follow-up message)])."""
    out = [system_prompt(ctx), "ANSWER FORMAT: only one JSON object, in a ```json block, exactly like this:", ANSWER_SCHEMA_TEXT, "",
           user_message(ctx, setup, request, lang, current)]
    for answer, follow in history:
        out += ["", "Your previous answer:", answer, "", follow]
    return "\n".join(out)


# ---------------------------------------------------------------- what comes back
@dataclass
class Choice:
    """An effect of the answer. It unpacks as in ai_tone.Checked.slots: effect, on, {knob: value}."""
    effect: g6_catalogue.Effect
    on: bool
    values: dict = field(default_factory=dict)       # {knob index: raw value}
    foot: bool = False

    def __iter__(self):
        return iter((self.effect, self.on, self.values))

    def value(self, name):
        k = next(k for k in self.effect.knobs if k.name == name)
        return self.values.get(k.index, k.default)


def _name(text):
    text = "".join(c if " " <= c <= "~" and c not in '"\\' else " " for c in str(text)).strip()
    return text[:ptcf.NAME_LEN].rstrip() or "AI TONE"


def _slot(s, where, ctx, out):
    from .i18n import t
    if not isinstance(s, dict):
        out.errors.append(f"{where}: not an object")
        return None
    name = str(s.get("effect", ""))
    e = ctx.find(name)
    if e is None:
        out.errors.append(f"{where}: unknown effect '{name}'")
        return None
    c, knobs = Choice(e, bool(s.get("on", True)), foot=bool(s.get("foot"))), {k.name: k for k in e.shown_knobs}
    for kv in s.get("knobs") if isinstance(s.get("knobs"), list) else ():
        if not isinstance(kv, dict):
            continue
        k = knobs.get(str(kv.get("name", "")))
        if k is None:
            out.errors.append(f"{where} ({name}): no knob '{kv.get('name', '')}' (knobs: {', '.join(knobs) or 'none'})")
            continue
        try:
            v = int(kv.get("value"))
        except (TypeError, ValueError, OverflowError):
            out.errors.append(f"{where} ({name}): knob '{k.name}' needs an integer")
            continue
        if e.id in nam_setup.IDS and k.name == "Model" and v not in ctx.captures:
            out.errors.append(f"{where} ({name}): no capture {v} on the pedal")
            continue
        fit = v if 0 <= v <= k.max and ctx.keeps(e, k, v) else max(0, min(v, _top(e, k)))
        if fit != v:
            out.warnings.append(t(f"{name}: {k.name} {v} fora da faixa, ficou {fit}", f"{name}: {k.name} {v} out of range, set to {fit}"))
        c.values[k.index] = fit
    if e.id in nam_setup.IDS:
        c.values.setdefault(0, min(ctx.captures))
    out.why.append(f"{name}: {s.get('why', '')}".strip().rstrip(":"))
    return c


def check(answer, ctx, setup=None):
    """Checks an answer (dict) against the pedal's rules. Errors go back to the AI; warnings are shown."""
    from .i18n import t
    out = Checked(name=_name(answer.get("name", "")), summary=str(answer.get("summary", "")))
    tip = answer.get("rig_tip")
    out.rig_tip = str((tip.get("text") if isinstance(tip, dict) else tip) or "").strip()
    out.tip_nam = str(tip.get("nam") or "").strip() if isinstance(tip, dict) else ""
    slots = answer.get("slots")
    if not isinstance(slots, list):
        out.errors.append("'slots' must be a list")
        slots = []
    out.slots = [c for k, s in enumerate(slots) if (c := _slot(s, f"slot {k + 1}", ctx, out))]
    if slots == [] and not out.errors:
        out.errors.append("the patch has no effects")
    blocks = sum(c.effect.blocks for c in out.slots)
    if blocks > ptcf.MAX_BLOCKS:
        out.errors.append(f"the effects take {blocks} blocks, the pedal has {ptcf.MAX_BLOCKS}")
    out.dsp = round(sum(ctx.state.load_of(c.effect.id) for c in out.slots), 2)
    if out.dsp >= nam_setup.LIMIT:
        out.errors.append(f"the loads add up to {out.dsp:g}, they must stay below {nam_setup.LIMIT}: use lighter effects or fewer")
    for mask, what in ((g6_chain.PEDAL, "Pedal effect"), (g6_chain.SEND, "Send or FxLoop"), (g6_chain.RETURN, "Return or FxLoop")):
        names = [c.effect.name for c in out.slots if mask in g6_chain.masks_of(c.effect.id)]
        if len(names) > 1:
            out.errors.append(f"only one {what} fits in a patch, there are {len(names)}: {', '.join(names)}")
    _check_amp(out, ctx, setup)
    for c in out.slots:                              # what starts off can only be heard with a footswitch
        if not c.on and not c.foot and sum(x.foot for x in out.slots) < FEET:
            c.foot = True
    for c in [c for c in out.slots if c.foot][FEET:]:
        c.foot = False
        out.warnings.append(t(f"{c.effect.name}: sem footswitch, os {FEET} já estão em uso",
                              f"{c.effect.name}: no footswitch, the {FEET} are taken"))
    return out


def _check_amp(out, ctx, setup):
    """One amp, and one cabinet only where there is no real speaker."""
    on = [c for c in out.slots if c.on]
    nam = [c for c in on if c.effect.id in nam_setup.IDS]
    amps = [c for c in on if c.effect.group == "Amp"]
    if nam and len(amps) > 1:
        out.errors.append(f"the NAM capture is already a complete amp: use only one of {', '.join(c.effect.name for c in amps)}")
    own = [c.effect.name for c in nam if full_rig(ctx.captures.get(c.value("Model"), ""))]
    cabs = [c for c in on if c.effect.is_ir or c.effect.group == "Cabinet"]
    if len(cabs) + len(own) > 1:
        out.errors.append(f"two cabinets in a row: {', '.join([*own, *(c.effect.name for c in cabs)])}; use one")
    if setup is None:
        return
    miked = [c.effect.name for c in cabs if c.effect.is_ir or c.value("MIC") == 1]
    if setup.output in ("amp_input", "fx_return"):
        if miked or own:
            out.errors.append(f"into a guitar amp the real speaker is the cabinet: take out {', '.join([*own, *miked])}")
    elif amps and not own:
        if not cabs:
            out.errors.append("into monitors or headphones the amp needs a cabinet after it: an IR, or a Cabinet effect with MIC = 1")
        elif not miked:
            out.errors.append(f"into monitors or headphones {cabs[0].effect.name} needs MIC = 1")


def to_patch(c, _ctx, base=None):
    """The checked answer as a patch the pedal can play; base: the open one, whose settings (its level, for one) are kept."""
    order = []
    for x in c.slots:
        order.append(g6_chain.new(x.effect.id, [x.values.get(k.index, k.default) for k in x.effect.knobs], x.on))
    free = ptcf.MAX_BLOCKS - sum(u.span for u in order)
    p = g6_chain.arranged(copy.deepcopy(base) if base is not None else ptcf.Patch.empty(), order + [g6_chain.empty() for _ in range(free)], [])
    for k, x in enumerate(c.slots):
        if x.foot:
            p = g6_chain.switch(p, k)
    p.name, p.texts = c.name, (b"", b"")
    return p


