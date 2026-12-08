"""Tone assistant core (app/ai_tone.py): catalogue per image, answer schema, checks, patch building, paste parsing."""
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import ai_tone as A  # noqa: E402
from app import effects as E  # noqa: E402
from app import patch as P  # noqa: E402

IRS = ["Greenback", "V30", "Celest", "Jensen", "Mesa"]


def g3(slot9="cabir", irs=None, limit=210.0, nam_name=""):
    hosts = {} if slot9 == "bomber" else {9: (slot9, irs)}
    return A.Context(P.G3, E.catalogue_for(E.load(pedal="g3"), slot9, irs), limit, hosts, nam_name)


def g5(hosts=None):
    hosts = hosts if hosts is not None else {9: ("cabir", None)}
    return A.Context(P.G5, E.catalogue_for_hosts(E.load(pedal="g5"), hosts, 14, g5=True), E.G5_DSP_TESTED, hosts)


def slot(effect, knobs=(), on=True):
    return {"effect": effect, "on": on, "knobs": [{"name": n, "value": v} for n, v in knobs], "why": "because"}


class CatalogueTest(unittest.TestCase):
    def test_g3_images(self):
        orig = g3("bomber").usable()
        self.assertIn("Bomber", orig)
        self.assertNotIn("CabIR", orig)
        self.assertIn("CabIR", g3("cabir", IRS).usable())
        nam = g3("nam_full", IRS).usable()
        self.assertIn("NAM", nam)
        for gone in (E.EMPTIED[2], E.EMPTIED[0], "Z-Organ", "M-Filter", E.load(pedal="g3")[E.THRU].name):
            self.assertNotIn(gone, nam)

    def test_g5_chain_and_pedal_apart(self):
        c = g5({9: ("nam_full", ["A"]), 2: ("cabir", ["X", "Y"])})
        chain, pedal = c.usable(), c.usable(zpedal=True)
        self.assertIn("NAM", chain)
        self.assertIn("CabIR", chain)
        self.assertTrue(all(not e.zpedal for e in chain.values()))
        self.assertTrue(pedal and all(e.zpedal for e in pedal.values()))
        self.assertFalse(any(e.hidden for e in list(chain.values()) + list(pedal.values())))
        self.assertEqual(c.chain_slots, 8)

    def test_schema_enums(self):
        s = A.answer_schema(g3("cabir", IRS))
        self.assertNotIn("zpedal", s["properties"])
        enum = s["properties"]["slots"]["items"]["properties"]["effect"]["enum"]
        self.assertEqual(sorted(enum), enum)
        self.assertIn("CabIR", enum)
        s5 = A.answer_schema(g5())
        self.assertIn("zpedal", s5["required"])
        zp = s5["properties"]["zpedal"]["anyOf"][0]["properties"]["effect"]["enum"]
        self.assertIn("FuzzyBack", zp)
        self.assertNotIn("FuzzyBack", s5["properties"]["slots"]["items"]["properties"]["effect"]["enum"])

    def test_prompt_stable_and_informative(self):
        c = g3("nam_full", IRS, nam_name="JCM800")
        a, b = A.system_prompt(c), A.system_prompt(c)
        self.assertEqual(a, b)                                   # same bytes every time: the cache works
        self.assertIn("'JCM800'", a)
        self.assertIn("2 = V30", a)
        self.assertIn("Marshall 1959 Super Lead", a)
        self.assertIn("15 MS 1959 4x12", a)
        self.assertNotIn("DSP limit", a)                         # the limit is in the variable part
        self.assertIn("Z-PEDAL EFFECTS", A.system_prompt(g5()))

    def test_user_message(self):
        c = g3(limit=260.0)
        msg = A.user_message(c, A.Setup(guitar="Strato", pickups="single", output="amp_input", amp="Fender"),
                             "Gilmour solo", "en")
        self.assertIn("DSP limit for the slots: 260", msg)
        self.assertIn("Amp: Fender", msg)
        self.assertIn("English", msg)


class CheckTest(unittest.TestCase):
    def test_good_patch(self):
        c = g3("cabir", IRS)
        r = A.check({"name": "Blues", "slots": [slot("T Scream", [("Gain", 30)]), slot("US BLUES"),
                                                slot("Spring", on=False)], "summary": "s"}, c)
        self.assertTrue(r.ok, r.errors)
        self.assertEqual(r.dsp, round(c.cat[73].cost + c.cat[94].cost + c.usable()["Spring"].cost, 2))

    def test_errors(self):
        c = g3("cabir", IRS)
        r = A.check({"name": "x", "slots": [slot("Nope"), slot("Delay", [("Foo", 1)]), slot("Delay", [("Mix", "a")])]},
                    c)
        self.assertEqual(len(r.errors), 3)
        r = A.check({"name": "x", "slots": [slot("Comp")] * 7}, c)
        self.assertTrue(any("7 slots" in e for e in r.errors))
        heavy = [slot("MS 1959"), slot("BG DRIVE"), slot("DZ DRIVE")]
        r = A.check({"name": "x", "slots": heavy}, c)
        self.assertTrue(any("over the limit" in e for e in r.errors))
        self.assertTrue(A.check({"name": "x", "slots": heavy[:2]}, g3("cabir", IRS, limit=260.0)).ok)

    def test_clamps(self):
        c = g3("cabir", IRS)
        r = A.check({"name": "x", "slots": [slot("Delay", [("Time", 2400), ("Level", 150), ("Mix", -5)])]}, c)
        self.assertTrue(r.ok)
        self.assertEqual(r.slots[0][2], {"Time": A.TIME_MAX_MS, "Level": A.LEVEL_MAX, "Mix": 0})
        self.assertEqual(len(r.warnings), 3)

    def test_g5_pedal_unit(self):
        c = g5()
        r = A.check({"name": "x", "slots": [slot("FuzzyBack")], "zpedal": slot("Comp")}, c)
        self.assertEqual(len(r.errors), 2)
        r = A.check({"name": "x", "slots": [slot("Comp")], "zpedal": slot("FuzzyBack")}, c)
        self.assertTrue(r.ok, r.errors)
        self.assertEqual(r.zpedal[0].name, "FuzzyBack")

    def test_amp_into_amp_warning(self):
        c = g3()
        setup = A.Setup(output="amp_input")
        self.assertTrue(A.check({"name": "x", "slots": [slot("MS 1959")]}, c, setup).warnings)
        self.assertFalse(A.check({"name": "x", "slots": [slot("MS 1959", [("CAB", 22)])]}, c, setup).warnings)

    def test_name(self):
        r = A.check({"name": "Ça va? Comfortably", "slots": []}, g3())
        self.assertEqual(r.name, "a va? Comf")
        self.assertEqual(A.check({"name": "", "slots": []}, g3()).name, "AI TONE")


class PatchTest(unittest.TestCase):
    def test_build_and_back(self):
        c = g3("nam_eco", IRS)
        r = A.check({"name": "Numb", "slots": [slot("Comp", [("Sense", 4)]), slot("NAM", [("IR", 2)]),
                                               slot("Delay", [("Time", 479)], on=False)]}, c)
        self.assertTrue(r.ok, r.errors)
        p = A.to_patch(r, c, A.blank_patch(P.G3))
        self.assertEqual([s.effect for s in p.slots], [23, 9, 53, E.THRU, E.THRU, E.THRU])
        self.assertEqual(p.slots[0].knobs[:4], [4, 6, 100, 0])          # untouched knobs at default
        self.assertEqual(p.slots[1].knobs[3], 2)
        self.assertFalse(p.slots[2].on)
        back = P.Patch.from_dump(p.to_message(0x5A))
        self.assertEqual([(s.effect, s.on, s.knobs) for s in back.slots], [(s.effect, s.on, s.knobs) for s in p.slots])
        self.assertEqual(back.name, "Numb")
        d = A.describe_patch(back, c)
        self.assertEqual([s["effect"] for s in d["slots"]], ["Comp", "NAM", "Delay"])
        self.assertTrue(A.check(d, c).ok)

    def test_g5_build(self):
        c = g5()
        r = A.check({"name": "x", "slots": [slot("Comp")], "zpedal": slot("FuzzyBack")}, c)
        p = A.to_patch(r, c, A.blank_patch(P.G5))
        self.assertEqual(len(p.slots), 9)
        self.assertEqual(p.slots[8].effect, c.usable(zpedal=True)["FuzzyBack"].id)
        self.assertEqual(p.slots[1].effect, E.THRU)
        r = A.check({"name": "x", "slots": [], "zpedal": None}, c)
        self.assertEqual(A.to_patch(r, c, A.blank_patch(P.G5)).slots[8].effect, E.G5_EMPTY)
        self.assertIn("zpedal", A.describe_patch(p, c))

    def test_base_kept(self):
        base = A.blank_patch(P.G3)
        base.level = 87
        r = A.check({"name": "x", "slots": [slot("Comp")]}, g3())
        p = A.to_patch(r, g3(), base)
        self.assertEqual(p.level, 87)
        self.assertEqual(base.slots[0].effect, E.THRU)          # base untouched


class PasteTest(unittest.TestCase):
    ANS = {"name": "a", "slots": [slot("Comp")], "summary": "s {x}"}

    def test_forms(self):
        js = json.dumps(self.ANS)
        for text in (js, f"```json\n{js}\n```", f"Claro! Aqui está:\n```\n{js}\n```\nBom som!", f"Segue {js} pronto."):
            self.assertEqual(A.parse_answer(text), self.ANS)

    def test_braces_in_strings(self):
        self.assertEqual(A.parse_answer('x {"a": "}{\\"", "b": {"c": 1}} y'), {"a": '}{"', "b": {"c": 1}})

    def test_broken(self):
        for text in ("nada aqui", '{"a": 1', "```json\n{oops}\n```"):
            with self.assertRaises(A.AnswerError):
                A.parse_answer(text)

    def test_copy_paste_prompt(self):
        c = g5()
        text = A.copy_paste_prompt(c, A.Setup(), "metal", "pt", history=[('{"name": "v1"}', A.adjust_message("menos grave"))])
        self.assertIn('"zpedal"', text)
        self.assertIn("```json", text)
        self.assertTrue(text.rstrip().endswith("same format."))
        self.assertIn("v1", text)


class SetupTest(unittest.TestCase):
    def test_cfg(self):
        s = A.Setup.from_cfg({"guitar": "LP", "pickups": "zzz", "output": "frfr", "junk": 1})
        self.assertEqual((s.guitar, s.pickups, s.output), ("LP", "humbucker", "frfr"))
        self.assertEqual(A.Setup.from_cfg(s.to_cfg()), s)
        self.assertEqual(A.Setup.from_cfg(None), A.Setup())
        self.assertEqual(A.Setup.from_cfg({"pickups": "mixed"}).pickups, "hss")      # saved by earlier versions

    def test_pickups_described(self):
        for k in A.PICKUPS:
            self.assertIn(A.PICKUP_DESC[k], A.Setup(pickups=k).text())
        self.assertIn("HSH", A.Setup(pickups="hsh").text())


class RigTest(unittest.TestCase):
    """NAM and CabIR: each pedal's names, the preference rules and the tip."""

    def test_names_per_pedal(self):
        from app import settings as S
        cfg = dict(S.DEFAULTS, rig={}, slot9="nam_full", slot9_g5="nam_full", nam={"capture": "C:/x/Plexi.nam"})
        self.assertEqual(S.rig(cfg, "g3"), {})                    # both have a NAM: old name is not trusted
        cfg["slot9_g5"] = "cabir"
        self.assertEqual(S.rig(cfg, "g3"), {"nam": "Plexi"})      # only the G3 has one: it is its capture
        S.set_rig(cfg, "g5", {"ir_files": {"9": ["V30.wav"]}})
        S.set_rig(cfg, "g3", {"nam": "JCM800", "ir_files": {"9": ["G12M.wav"]}})
        self.assertEqual(S.rig(cfg, "g3")["nam"], "JCM800")
        self.assertEqual(S.rig(cfg, "g5")["ir_files"]["9"], ["V30.wav"])
        S.set_slot9(cfg, "g3", "cabir", None)                     # chosen by hand: names forgotten
        self.assertNotIn("g3", cfg["rig"])
        self.assertIn("g5", cfg["rig"])

    def test_prompt_prefers_nam_and_ir(self):
        c = A.Context(P.G3, E.catalogue_for(E.load(pedal="g3"), "nam_full", IRS), 210.0, {9: ("nam_full", IRS)},
                      nam_name="JCM800 crunch", ir_files={9: ["Mesa V30 SM57.wav"]})
        a = A.system_prompt(c)
        self.assertIn("'JCM800 crunch'", a)
        self.assertIn("(file Mesa V30 SM57.wav)", a)
        self.assertIn("a Zoom amp modelled on the amp the request names", a)        # natives first
        self.assertIn("the pedal's NAM capture when its amp is", a)
        self.assertIn("'rig_tip'", a)
        cab = g3("cabir", IRS)
        self.assertIn("put CabIR right after it", A.system_prompt(cab))
        none = g3("bomber")
        self.assertNotIn("This pedal has a NAM capture", A.system_prompt(none))
        self.assertIn("rig_tip", A.answer_schema(none)["required"])
        self.assertIn('"rig_tip"', A.copy_paste_prompt(none, A.Setup(), "metal"))

    def test_rig_tip_and_pickup_model(self):
        none = g3("bomber")
        c = A.check({"name": "X", "slots": [{"effect": "Comp"}], "summary": "", "rig_tip": "IR 4x12 V30"}, none)
        self.assertEqual(c.rig_tip, "IR 4x12 V30")
        self.assertEqual(A.check({"name": "X", "slots": []}, none).rig_tip, "")     # other AIs may leave it out
        self.assertIn("model: Seymour Duncan JB", A.Setup(pickup_model="Seymour Duncan JB").text())
        self.assertEqual(A.Setup.from_cfg({"pickup_model": "EMG 81"}).pickup_model, "EMG 81")


class TipFallbackTest(unittest.TestCase):
    """ai_panel.rig_tip: when the AI gives no tip and the tone does not use the pedal's NAM or CabIR."""

    def tip(self, ctx, output, fx, rig_tip=""):
        from app import ai_panel, i18n
        i18n.set_lang("pt")
        c = A.check({"name": "X", "slots": [{"effect": f} for f in fx], "summary": "", "rig_tip": rig_tip}, ctx)
        return ai_panel.rig_tip(c, ctx, A.Setup(output=output))

    def test_fx_return_with_cabir_suggests_a_preamp_capture(self):
        cab = g3("cabir", IRS)                                    # the pedal has CabIR, the return cannot use it
        tip = self.tip(cab, "fx_return", ["Comp", "GreatMuff", "HW STACK", "Hall"])
        self.assertIn("pré-amp", tip)
        self.assertIn("HW STACK", tip)
        self.assertIn("um IR não entra", tip)

    def test_outputs(self):
        cab = g3("cabir", IRS)
        self.assertIn("NAM de um pedal parecido com o T Scream", self.tip(cab, "amp_input", ["T Scream", "Hall"]))
        self.assertIn("CabIR", self.tip(g3("bomber"), "headphones", ["MS 1959"]))
        self.assertEqual(self.tip(cab, "headphones", ["MS 1959", "CabIR"]), "")          # it uses the CabIR
        self.assertEqual(self.tip(cab, "fx_return", ["Hall"]), "")                        # nothing to model
        self.assertIn("Hiwatt", self.tip(cab, "fx_return", ["HW STACK"], "NAM de um Hiwatt"))

    def test_prompt_asks_for_the_tip_even_with_cabir(self):
        a = A.system_prompt(g3("cabir", IRS))
        self.assertIn("'ir': what to search for a cabinet IR", a)
        self.assertIn("Never into an amp's input or return", a)
        self.assertIn("a CabIR image, which takes the NAM's place", a)          # G3: one place (option a)
        g5 = A.Context(P.G5, E.catalogue_for(E.load(pedal="g5"), "cabir", IRS), 260.0, {9: ("cabir", IRS)})
        self.assertNotIn("takes the NAM's place", A.system_prompt(g5))


DOWNLOADS = [{"file": "Hiwatt DR103 pre.nam", "kind": "nam", "title": "Hiwatt DR103 Preamp", "gear": "amp",
              "path": "C:/t/Hiwatt DR103 pre.nam"},
             {"file": "Hiwatt 4x12 Fane.wav", "kind": "ir", "title": "Hiwatt SE4123 Fane", "gear": "cab",
              "path": "C:/t/Hiwatt 4x12 Fane.wav"}]


class StructuredTipTest(unittest.TestCase):
    """'rig_tip' as text + what to search (nam, ir) + downloads to use; the player's downloads in the request."""

    def ans(self, tip, fx=("GreatMuff", "HW STACK", "Hall")):
        return {"name": "NUMB", "slots": [{"effect": f} for f in fx], "summary": "", "rig_tip": tip}

    NUMB_TIP = {"text": "Para se aproximar do Gilmour, busque no TONE3000 uma captura NAM de preamp de um Hiwatt "
                        "DR103 e um IR de gabinete WEM 4x12 com Fane.",
                "nam": "Hiwatt DR103 clean preamp", "ir": "WEM SE4120 4x12 Fane speakers SM57", "use": []}

    def test_no_nam_search_for_the_amp_the_patch_already_models(self):
        """08/12, Comfortably Numb on the G3: HW STACK (Hiwatt) in the patch and a Hiwatt capture suggested."""
        from app import ai_panel, i18n
        i18n.set_lang("pt")
        c = A.Context(P.G3, E.catalogue_for(E.load(pedal="g3"), "nam_full", IRS), 260.0, {9: ("nam_full", IRS)})
        k = A.check(self.ans(self.NUMB_TIP), c)
        self.assertEqual(k.tip_nam, "")
        self.assertEqual(k.rig_tip, "")                           # it spoke of the dropped capture
        self.assertEqual(k.tip_ir, "WEM SE4120 4x12 Fane speakers SM57")
        tip = ai_panel.rig_tip(k, c, A.Setup(output="frfr"))
        self.assertIn("um IR de caixa: WEM", tip)
        self.assertIn("ocupa o lugar do NAM", tip)
        self.assertNotIn("Hiwatt DR103", tip)

    def test_nam_search_kept_for_another_maker(self):
        c = g3("bomber")
        tip = dict(self.NUMB_TIP, nam="Marshall JTM45 preamp")      # not the Hiwatt the patch plays
        k = A.check(self.ans(tip), c)
        self.assertEqual(k.tip_nam, "Marshall JTM45 preamp")
        self.assertTrue(k.rig_tip)

    def test_nam_search_kept_when_no_zoom_amp(self):
        k = A.check(self.ans(self.NUMB_TIP, fx=("GreatMuff", "Hall")), g3("bomber"))
        self.assertEqual(k.tip_nam, "Hiwatt DR103 clean preamp")

    def test_cabir_note_added_to_the_text(self):
        from app import i18n
        i18n.set_lang("pt")
        c = A.Context(P.G3, E.catalogue_for(E.load(pedal="g3"), "nam_full", IRS), 260.0, {9: ("nam_full", IRS)})
        tip = {"text": "Um IR de Hiwatt 4x12 com Fane deixa o HW STACK mais real.", "nam": "",
               "ir": "Hiwatt 4x12 Fane", "use": []}
        k = A.check(self.ans(tip), c)
        self.assertTrue(k.rig_tip.endswith("ocupa o lugar do NAM na G3."))
        said = dict(tip, text="Grave o IR numa imagem CabIR (no lugar do NAM).")
        self.assertEqual(A.check(self.ans(said), c).rig_tip, said["text"])   # already said: not twice

    def test_no_cabir_note_when_the_pedal_has_cabir_or_is_a_g5(self):
        tip = {"text": "Um IR de Hiwatt.", "nam": "", "ir": "Hiwatt 4x12", "use": []}
        self.assertEqual(A.check(self.ans(tip), g3("cabir", IRS)).rig_tip, "Um IR de Hiwatt.")
        self.assertEqual(A.check(self.ans(tip), g5()).rig_tip, "Um IR de Hiwatt.")

    def test_downloads_in_the_request(self):
        c = g3("bomber")
        c.downloads = DOWNLOADS
        m = A.user_message(c, A.Setup(), "Comfortably Numb")
        self.assertIn("PLAYER'S DOWNLOADS", m)
        self.assertIn("- Hiwatt DR103 pre.nam (NAM capture; tone: Hiwatt DR103 Preamp, gear: amp)", m)
        self.assertLess(m.index("PLAYER'S DOWNLOADS"), m.index("REQUEST"))
        self.assertNotIn("PLAYER'S DOWNLOADS", A.user_message(g3("bomber"), A.Setup(), "x"))
        self.assertIn('"use": []', A.copy_paste_prompt(c, A.Setup(), "x"))
        self.assertEqual(A.answer_schema(c)["properties"]["rig_tip"]["required"], ["text", "nam", "ir", "use"])

    def test_tip_fields(self):
        from app import i18n
        i18n.set_lang("pt")
        c = g3("bomber")
        c.downloads = DOWNLOADS
        tip = {"text": "IR Hiwatt 4x12", "nam": "", "ir": "Hiwatt 4x12 Fane SM57",
               "use": ["Hiwatt 4x12 Fane.wav", "nao existe.wav"]}
        k = A.check(self.ans(tip), c, A.Setup(output="frfr"))
        self.assertEqual((k.rig_tip, k.tip_ir, k.tip_nam),
                         ("IR Hiwatt 4x12 O IR entra numa imagem CabIR (aba Firmware).", "Hiwatt 4x12 Fane SM57", ""))
        self.assertEqual([d["file"] for d in k.tip_use], ["Hiwatt 4x12 Fane.wav"])     # only real downloads
        into = A.check(self.ans(dict(tip, use=["Hiwatt 4x12 Fane.wav", "Hiwatt DR103 pre.nam"])), c,
                       A.Setup(output="fx_return"))
        self.assertEqual(into.tip_ir, "")                                              # no IR into an amp
        self.assertEqual([d["file"] for d in into.tip_use], ["Hiwatt DR103 pre.nam"])
        self.assertEqual(A.check(self.ans("NAM de um Hiwatt"), c).rig_tip, "NAM de um Hiwatt")  # plain text too

    def test_panel_text(self):
        from app import ai_panel, i18n
        i18n.set_lang("pt")
        c = g3("bomber")
        c.downloads = DOWNLOADS
        k = A.check(self.ans({"text": "", "nam": "Hiwatt DR103 preamp", "ir": "",
                              "use": ["Hiwatt DR103 pre.nam"]}, fx=("GreatMuff", "Hall")), c, A.Setup(output="frfr"))
        tip = ai_panel.rig_tip(k, c, A.Setup(output="frfr"))
        self.assertIn("uma captura NAM: Hiwatt DR103 preamp", tip)
        self.assertIn("Você já baixou: Hiwatt DR103 Preamp", tip)


class CabinetCheckTest(unittest.TestCase):
    """Amps and cabinets that do not add up go back for correction; the capture's metadata is sent."""

    def nam(self, **kw):
        return A.Context(P.G3, E.catalogue_for(E.load(pedal="g3"), "nam_full", IRS), 260.0, {9: ("nam_full", IRS)}, **kw)

    def test_nam_with_zoom_amp(self):
        c = A.check({"name": "X", "slots": [{"effect": "NAM", "knobs": [{"name": "IR", "value": 2}]},
                                            {"effect": "MS 1959"}]}, self.nam())
        self.assertTrue(any("complete amp" in e for e in c.errors))

    def test_double_cabinet(self):
        cab = g3("cabir", IRS)
        c = A.check({"name": "X", "slots": [{"effect": "MS 1959"}, {"effect": "CabIR"}]}, cab)
        self.assertTrue(any("two cabinets" in e for e in c.errors))
        ok = A.check({"name": "X", "slots": [{"effect": "MS 1959", "knobs": [{"name": "CAB", "value": 22}]},
                                             {"effect": "CabIR"}]}, cab)
        self.assertTrue(ok.ok, ok.errors)

    def test_no_cabinet_into_headphones(self):
        ans = {"name": "X", "slots": [{"effect": "NAM", "knobs": [{"name": "IR", "value": 0}]}]}
        phones = A.Setup(output="headphones")
        self.assertFalse(A.check(ans, self.nam(), phones).ok)
        self.assertTrue(A.check(ans, self.nam(nam_name="90sDualRec-FullRig-Red"), phones).ok)
        self.assertTrue(A.check(ans, self.nam(nam_meta={"gear_type": "amp_cab"}), phones).ok)
        self.assertTrue(A.check(ans, self.nam(), A.Setup(output="fx_return")).ok)

    def test_into_an_amp(self):
        """Into an amp's input or return the real speaker is the cabinet: the NAM's IR on, or a full-rig capture,
        goes back for correction."""
        ret = A.Setup(output="fx_return")
        ir_on = {"name": "X", "slots": [{"effect": "NAM", "knobs": [{"name": "IR", "value": 1}]}]}
        self.assertTrue(any("IR knob to 0" in e for e in A.check(ir_on, self.nam(), ret).errors))
        ir_off = {"name": "X", "slots": [{"effect": "NAM", "knobs": [{"name": "IR", "value": 0}]}]}
        full = self.nam(nam_meta={"gear_type": "amp_cab"})
        self.assertTrue(any("two cabinets" in e for e in A.check(ir_off, full, ret).errors))
        self.assertTrue(A.check(ir_off, full, A.Setup(output="frfr")).ok)               # FRFR: right choice
        zoom = {"name": "X", "slots": [{"effect": "HW STACK", "knobs": [{"name": "CAB", "value": 22}]}]}
        self.assertTrue(A.check(zoom, full, ret).ok)

    def test_metadata_in_prompt(self):
        a = A.system_prompt(self.nam(nam_name="cap1", nam_meta={"gear_make": "Mesa Boogie", "gear_model": "Dual Rectifier",
                                                                "gear_type": "amp_cab", "tone_type": "hi_gain"}))
        self.assertIn("captured gear: Mesa Boogie Dual Rectifier", a)
        self.assertIn("tone: hi_gain", a)
        self.assertIn("already includes the cabinet", a)


if __name__ == "__main__":
    unittest.main()
