"""The tone assistant's G6 side (app/g6_tone.py): the request, the checks and the patch. No pedal, no network."""
import json
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent)]
import test_g6_page  # noqa: E402, F401  (sets the other paths up)
from test_g6_setup import make  # noqa: E402

from app import g6_tone as tone  # noqa: E402
from app.ai_tone import Setup, parse_answer  # noqa: E402
from app.g6_page import g6_catalogue as cat, g6_chain, nam_file, nam_setup, ptcf  # noqa: E402

NAMES = {e.name: e.id for e in cat.stock().values()}
PHONES, INPUT = Setup(output="headphones"), Setup(output="amp_input")


def state(captures=(), stored=()):
    s = nam_setup.State("G6", "2.00", stored=list(stored), loads=dict(nam_setup.STOCK), effects=set(cat.stock()))
    if captures:
        s.installed = {"loader": 150.0, "lite": 150.0}
        s.captures = {n: nam_file.pack(name, [0.0] * nam_file.WEIGHTS) for n, name in captures}
    return s


def slot(effect, on=True, foot=False, **knobs):
    return {"effect": effect, "on": on, "foot": foot, "knobs": [{"name": n, "value": v} for n, v in knobs.items()], "why": "x"}


def answer(*slots, name="Test"):
    return {"name": name, "slots": list(slots), "summary": "s", "rig_tip": {"text": "", "nam": "", "ir": "", "use": []}}


class ToneTest(unittest.TestCase):
    def setUp(self):
        self.ctx = tone.Context.of(state())

    def errors(self, *slots, setup=None, ctx=None):
        return " | ".join(tone.check(answer(*slots), ctx or self.ctx, setup).errors)

    def test_request(self):
        text = tone.copy_paste_prompt(self.ctx, PHONES, "AC/DC", "pt")
        for part in ("Zoom G6", "- MS 1959 [Amp; 2 blocks; load", "Marshall 1959 Super Lead", "KRAMPUS 4x12: IR 53 (1 inch), IR 54 (12 inches), IR 55 (room)",
                     "POLLEX 4x12: IR 68 (1 inch), IR 69 (12 inches), IR 70 (room)", "Brazilian Portuguese", "AC/DC", "no NAM capture"):
            self.assertIn(part, text)
        self.assertNotIn("NAM LOADER [", text)
        self.assertNotIn("Dummy", text)
        self.assertEqual(tone.system_prompt(self.ctx), tone.system_prompt(tone.Context.of(state())))
        self.assertEqual(json.loads(tone.ANSWER_SCHEMA_TEXT)["slots"][0]["foot"], False)

    def test_gear_names(self):
        self.assertEqual(set(tone.gear()) - set(NAMES), set())
        self.assertTrue(all(e.name in tone.gear() for e in cat.stock().values() if e.group in ("Amp", "Cabinet")))

    def test_patch(self):
        c = tone.check(answer(slot("TS Drive", False, Gain=20), slot("MS 800", GAIN=70), slot("IR 6", VOL=300), slot("Delay", foot=True),
                              name="M\u00fasica \"longa\" demais"), self.ctx, PHONES)
        self.assertEqual((c.errors, c.name), ([], "M sica  lo"))
        base = ptcf.Patch.empty()
        settings = int.from_bytes(base._parts[b"PRM2"], "little") & ~(0xFF << 77)
        base._parts[b"PRM2"] = (settings | 90 << 77).to_bytes(32, "little")            # the patch's volume
        p = tone.to_patch(c, self.ctx, base)
        self.assertEqual([b.effect for b in p.blocks][:5], [NAMES["TS Drive"], NAMES["MS 800"], 1, cat.IR_FIRST + 5, NAMES["Delay"]])
        self.assertEqual((p.blocks[0].param(0), p.blocks[0].on, p.blocks[1].param(0), p.blocks[3].param(3)), (20, False, 70, 300))
        self.assertEqual(g6_chain.on_foot(p), [0, 4])                      # what starts off has to be turned on somehow
        self.assertEqual((int.from_bytes(p._parts[b"PRM2"], "little") >> 77 & 0xFF, p.name), (90, c.name))
        self.assertTrue(g6_chain.sound(p) and g6_chain.why_not(p, self.ctx.state.load_of) is None)
        again = tone.check(tone.describe_patch(p, self.ctx), self.ctx, PHONES)
        self.assertEqual(tone.to_patch(again, self.ctx, base).to_bytes(), p.to_bytes())

    def test_errors(self):
        self.assertIn("unknown effect 'HW STACK'", self.errors(slot("HW STACK")))
        self.assertIn("no knob 'Drive' (knobs: Gain", self.errors(slot("TS Drive", Drive=3)))
        self.assertIn("needs an integer", self.errors(slot("TS Drive", Gain="loud")))
        self.assertIn("take 10 blocks", self.errors(slot("FD TWNR"), *[slot("Comp")] * 8))
        self.assertIn("must stay below 310", self.errors(slot("KRAMPUS"), slot("IR 55"), slot("ParticleR"), slot("Hall")))
        self.assertIn("only one Pedal effect", self.errors(slot("BlackWah"), slot("PDL Vol")))
        self.assertIn("only one Send", self.errors(slot("FxLoop"), slot("Send")))
        self.assertIn("no effects", self.errors())
        self.assertIn("must be a list", " ".join(tone.check({"slots": "?"}, self.ctx).errors))
        self.assertIn("not an object", " ".join(tone.check({"slots": [3]}, self.ctx).errors))

    def test_cabinets(self):
        self.assertIn("needs a cabinet", self.errors(slot("MS 800"), setup=PHONES))
        self.assertIn("needs MIC = 1", self.errors(slot("MS 800"), slot("MS4x12"), setup=PHONES))
        self.assertEqual(self.errors(slot("MS 800"), slot("MS4x12", MIC=1), setup=PHONES), "")
        self.assertIn("two cabinets", self.errors(slot("MS 800"), slot("MS4x12", MIC=1), slot("IR 1"), setup=PHONES))
        self.assertIn("real speaker", self.errors(slot("TS Drive"), slot("IR 1"), setup=INPUT))
        self.assertEqual(self.errors(slot("TS Drive"), slot("Delay"), setup=INPUT), "")

    def test_values_are_kept_safe(self):
        c = tone.check(answer(slot("MS 800"), slot("IR 1", VOL=510, LO=-4), slot("Delay", Time=4022)), self.ctx)
        self.assertEqual((c.slots[1].value("VOL"), c.slots[1].value("LO"), c.slots[2].value("Time"), len(c.warnings)), (400, 0, 3999, 3))

    def test_what_the_open_patch_has_may_be_kept(self):
        first = tone.check(answer(slot("Delay"), slot("IR 1")), self.ctx)
        base = tone.to_patch(first, self.ctx)
        delay, ir = (next(b for b in base.blocks if b.effect == cat_id) for cat_id in (NAMES["Delay"], cat.IR_FIRST))
        delay.set_param(next(k.index for k in cat.effect(delay.effect).knobs if k.name == "Time"), 4010)
        ir.set_param(next(k.index for k in cat.effect(ir.effect).knobs if k.name == "VOL"), 430)
        ctx = tone.Context.of(state(), base)
        c = tone.check(tone.describe_patch(base, ctx), ctx)
        self.assertEqual((c.slots[0].value("Time"), c.slots[1].value("VOL"), c.warnings), (4010, 430, []))
        c = tone.check(answer(slot("Delay", Time=4011), slot("IR 1", VOL=431)), ctx)
        self.assertEqual((c.slots[0].value("Time"), c.slots[1].value("VOL"), len(c.warnings)), (3999, 400, 2))
        for e in cat.stock().values():                       # the defaults given in the request
            c = tone.check(answer(slot(e.name, **{k.name: k.default for k in e.shown_knobs})), self.ctx)
            self.assertEqual(c.warnings, [], e.name)

    def test_names_of_captures_with_a_cabinet(self):
        for name in ("Twin FullRig", "5150_cab", "JCM800 cab", "AC30+Cab", "full-rig", "Deluxe cabinet"):
            self.assertTrue(tone.full_rig(name), name)
        for name in ("JCM800 no cab", "5150_nocab", "JCM800 NoCab", "sem cab", "without cab", "Cabaret", "JCM800"):
            self.assertFalse(tone.full_rig(name), name)

    def test_four_footswitches(self):
        c = tone.check(answer(*[slot(n, foot=True) for n in ("Comp", "TS Drive", "Chorus", "Delay", "Hall")]), self.ctx)
        self.assertEqual(([x.foot for x in c.slots], len(c.warnings)), ([True] * 4 + [False], 1))

    def test_nam(self):
        ctx = tone.Context.of(state([(3, "JCM800"), (7, "Twin FullRig")]))
        text = tone.system_prompt(ctx)
        self.assertIn("3 = JCM800\n", text)
        self.assertIn("7 = Twin FullRig (has its cabinet)", text)
        self.assertIn("no capture 5", self.errors(slot("NAM LITE", Model=5), ctx=ctx))
        self.assertIn("complete amp", self.errors(slot("NAM LITE", Model=3), slot("FD DLXR"), ctx=ctx))
        self.assertIn("needs a cabinet", self.errors(slot("NAM LITE", Model=3), ctx=ctx, setup=PHONES))
        self.assertEqual(self.errors(slot("NAM LITE", Model=7), ctx=ctx, setup=PHONES), "")
        self.assertIn("two cabinets", self.errors(slot("NAM LITE", Model=7), slot("IR 1"), ctx=ctx, setup=PHONES))
        c = tone.check(answer(slot("NAM LITE"), slot("IR 1")), ctx, PHONES)
        self.assertEqual((c.errors, tone.to_patch(c, ctx).blocks[0].param(0)), ([], 3))         # the first there is

    def test_the_players_irs(self):
        own = make("Own", [ptcf.Block.new(cat.IR_FIRST + 71, (50, 50, 200, 270))])
        ctx = tone.Context.of(state(stored=[own]))
        self.assertIn("contents not known, only if the player asks for them: IR 72", tone.system_prompt(ctx))
        self.assertEqual((self.errors(slot("IR 72"), ctx=ctx), "unknown" in self.errors(slot("IR 73"), ctx=ctx)), ("", True))

    def test_an_answer_with_text_around_it(self):
        text = "Aqui est\u00e1:\n```json\n" + json.dumps(answer(slot("Comp"))) + "\n```\nBom som!"
        self.assertTrue(tone.check(parse_answer(text), self.ctx).ok)


if __name__ == "__main__":
    unittest.main()
