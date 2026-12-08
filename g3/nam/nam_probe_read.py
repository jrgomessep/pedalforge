#!/usr/bin/env python3
"""
nam_probe_read.py - reads the DSP time measured by a NAM image built with --probe.

The effect writes its numbers into knobs 4..8 of its own slot in the patch being
edited (see NAM_PROBE in nam_g3.c); this asks for a patch dump every second and
shows them. Close PedalForge/Edit&Share first (they hold the MIDI port).

  python nam/nam_probe_read.py [seconds] [--mhz 300]
  python nam/nam_probe_read.py 40 --setup 9,72,53   # silent test patch, restored at the end

--setup puts the given effect IDs in slots 1.. of the patch being edited (9 = NAM,
on, Input 50 / Mix 100 / Level 100; the others on with their own defaults, all
other slots THRU) and sends the original patch back at the end. Nothing is
stored. Works with the volume at zero: the cycle count does not depend on sound.
"""
import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "loader")]
from app import effects, live, patch                         # noqa: E402

NAM_ID = 9
PAGES = {1: "L2CFG", 2: "L1DCFG", 3: "L1PCFG", 4: "memória de trabalho: início",
         5: "memória de trabalho: tamanho", 6: "MAR da memória (bit 0 = cache)",
         7: "sizeof(NamState)", 8: "pior chamada desde a carga (ciclos/amostra)",
         9: "chamadas > 3/4 do orçamento (de 2048)", 10: "passos por 8 amostras",
         11: "gabinete (NAM + IR), ciclos/amostra",
         12: "SYSCFG REVID", 13: "DEVIDR0 (JTAG ID: peça e revisão)", 14: "DIEIDR0", 15: "DIEIDR1",
         16: "DIEIDR2", 17: "DIEIDR3", 18: "BOOTCFG", 19: "PLLC0 PLLCTL", 20: "PLLC0 PLLM",
         21: "PLLC0 POSTDIV", 22: "PLLC0 PLLDIV1"}


def ask_dump(port, model, tries=5):
    for _ in range(tries):
        port.send(patch.request_dump(model))
        t = time.monotonic() + 1.0
        while time.monotonic() < t:
            r = port.recv(0.2)
            if r and patch.is_dump(r, model):
                return patch.Patch.from_dump(r)
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("seconds", nargs="?", type=float, default=30)
    ap.add_argument("--mhz", type=float, help="DSP clock, to show it; otherwise taken from the budget")
    ap.add_argument("--model", type=lambda v: int(v, 0), default=0x5A, help="0x5A = G3 (default), 0x5B = G5")
    ap.add_argument("--setup", help="effect IDs for slots 1.. (e.g. 9,72,53); the original patch is sent back")
    a = ap.parse_args()
    port = live.LivePort("ZOOM")
    model = a.model
    pages, shown, samples = {}, {}, []
    original = None
    try:
        port.send(patch.editor_mode(model, True))
        time.sleep(0.3)
        if a.setup:
            original = ask_dump(port, model)
            if original is None:
                sys.exit("a pedaleira não respondeu ao pedido de patch")
            ids = [int(x) for x in a.setup.split(",")]
            cat = effects.load()
            test = patch.Patch.from_dump(original.to_message(model))
            for k, s in enumerate(test.slots):
                e = ids[k] if k < len(ids) else 107
                s.on, s.effect = e != 107, e
                if e == NAM_ID:
                    s.knobs = [50, 100, 100, 0, 0, 0, 0, 0]
                else:                                # the effect's own defaults (effects map)
                    d = [pd for _, _, pd in cat[e].params] if e in cat else []
                    s.knobs = (d + [0] * 8)[:8]
            test.name = "NAM test"
            port.send(test.to_message(model))
            time.sleep(1.0)
            print(f"patch de teste: {ids} (original: {original.name!r}, será restaurado)", flush=True)
        end = time.monotonic() + a.seconds
        while time.monotonic() < end:
            port.send(patch.request_dump(model))
            t = time.monotonic() + 1.0
            dump = None
            while time.monotonic() < t:
                r = port.recv(0.2)
                if r and patch.is_dump(r, model):
                    dump = patch.Patch.from_dump(r)
                    break
            if dump is None:
                print("sem resposta")
                continue
            got = False
            for k, s in enumerate(dump.slots):
                if s.effect != NAM_ID:
                    continue
                got = True
                if s.knobs[7] >= 128:                     # a page: knobs 4..7 = 32-bit value
                    pg = s.knobs[7] - 128
                    v = s.knobs[3] | s.knobs[4] << 8 | s.knobs[5] << 16 | s.knobs[6] << 24
                    pages[pg] = v
                    if pg not in shown or shown[pg] != v:
                        shown[pg] = v
                        print(f"  página {pg:2d} {PAGES.get(pg, '?'):38s} = {v:#010x} ({v})", flush=True)
                    continue
                c = s.knobs[3] | s.knobs[4] << 8
                p = s.knobs[5] | s.knobs[6] << 8
                w = s.knobs[7] * 64
                samples.append((c, p, w))
                if not p:
                    print(f"pedal {k + 1}: NAM {'ligado' if s.on else 'desligado'}, sem medição ainda")
                    continue
                clock = p * 44100 / 1e6
                print(f"pedal {k + 1}: NAM {'ligado ' if s.on else 'deslig.'} "
                      f"in {s.knobs[0]:3d} mix {s.knobs[1]:3d} | {c:5d} ciclos/amostra = {100 * c / p:5.1f}% "
                      f"(pico ~{100 * w / p:5.1f}%) de {p} ciclos/amostra (clock ~{clock:.0f} MHz)", flush=True)
            if not got:
                print("nenhum NAM no patch aberto")
            time.sleep(max(0.0, t - time.monotonic()))
    finally:
        if original is not None:
            port.send(original.to_message(model))
            time.sleep(0.5)
            back = ask_dump(port, model)
            if back:                             # a NAM slot's knobs 4..8 are the probe's, rewritten all the time
                for so, sb in zip(original.slots, back.slots):
                    if so.effect == NAM_ID and sb.effect == NAM_ID:
                        sb.knobs[3:] = so.knobs[3:]
            print("patch original restaurado" if back and back.same_content(original)
                  else "ATENÇÃO: o patch original não voltou igual; confira na pedaleira")
        port.send(patch.editor_mode(model, False))
        port.close()
    if samples:
        cs = [c for c, p, w in samples]
        p = samples[-1][1]
        print(f"resumo: {len(samples)} janelas, média {sum(cs) / len(cs):.0f} ciclos/amostra "
              f"({100 * sum(cs) / len(cs) / p:.1f}%), pior janela {max(w for _, _, w in samples)} "
              f"({100 * max(w for _, _, w in samples) / p:.1f}%), orçamento {p}")
    if pages:
        print("páginas:", {k: hex(v) for k, v in sorted(pages.items())})
    if 13 in pages:                              # JTAG ID: variant[31:28] part[27:12] manufacturer[11:1]
        v = pages[13]
        print(f"chip: JTAG ID {v:#010x} = peça {(v >> 12) & 0xFFFF:#06x}, revisão {v >> 28}, "
              f"fabricante {(v >> 1) & 0x7FF:#05x} (0x017 = Texas Instruments)")
    if all(k in pages for k in (20, 21, 22)):    # PLLC0: DSP = 24 MHz / PREDIV * (PLLM+1) / (POSTDIV+1) / (PLLDIV1+1)
        m, post, d1 = pages[20] & 0x1F, pages[21] & 0x1F, pages[22] & 0x1F
        # the probe does not read PREDIV (0x01C11114): the G5 and a G3 at 372 MHz divide by 2 there.
        # Taken from the measured budget when there is one, else from the VCO rule (PLLOUT 300..600 MHz)
        clock = samples[-1][1] * 44100 / 1e6 if samples and samples[-1][1] else None
        mhz = lambda pre: 24 / pre * (m + 1) / (post + 1) / (d1 + 1)
        if clock:
            pre = min((1, 2, 3, 4), key=lambda q: abs(mhz(q) - clock))
            why = f"deduzido do orçamento medido, ~{clock:.0f} MHz"
        else:
            pre = next((q for q in (1, 2, 3, 4) if 24 / q * (m + 1) <= 600), 1)
            why = "deduzido da regra do VCO (PLLOUT até 600 MHz)"
        print(f"PLL: PLLM {m}, POSTDIV {post}, PLLDIV1 {d1}, PREDIV /{pre} ({why}; a sonda não lê o PREDIV) -> "
              f"DSP = 24 / {pre} * {m + 1} / {post + 1} / {d1 + 1} = {mhz(pre):.0f} MHz (cristal de 24 MHz)")


if __name__ == "__main__":
    main()
