# NAM on the G3 (feasibility test)

[Português](README.pt-BR.md)

**Experimental.** This builds a G3 2.10 image with one [Neural Amp Modeler](https://www.neuralampmodeler.com/) capture as an effect, to find out whether the G3's DSP can run a NAM model in real time. It is not a loader yet: one capture per image, and the image has **no CabIR**.

## What it does

- **Capture format:** A2 Lite only (WaveNet, 3 channels, 1,871 weights), the same format as the [ZoomMultistompZDL](https://github.com/themanro/ZoomMultistompZDL) NAM Loader. A `SlimmableContainer` `.nam` is accepted if its first submodel is the Lite one. Larger networks and LSTM are refused.
- **Kernel:** generated from the capture by ZoomMultistompZDL's `tools/nam_prototype` (block kernel with exact rings, engine 0.26, without its tone stack and gate). It played at full rate on an MS-70CDR, using 194 of the ~228 units of that pedal's DSP. Whether it fits on the G3 is what this test finds out.
- **Effect:** "NAM" in place of **Bomber** (ID 9), with the setup CabIR uses. Knobs:

  | Knob | Range | |
  |---|---|---|
  | Input | 0–100 | 50 = unity. Below 50 the gain falls fast (25 ≈ −12 dB, 10 ≈ −28 dB), for high-gain captures. Up to 2× at 100. |
  | Mix | 0–100 | 0 = dry only (the network stops), 100 = capture only. |
  | Level | 0–150 | 100 = capture output unchanged. |

  Mono: (L+R)/2 → network → both outputs. A 48 kHz capture runs at the G3's 44.1 kHz without rate conversion, as on the MultiStomp, so the tone shifts slightly. After it is turned on, the effect stays dry for about 0.2 s while the network warms up.
- **Where it goes:**
  - code and small tables: the new AIS section at `0xC0108000` (about 8 KB of 10,952 B);
  - weights (float32, bit for bit as in the `.nam`): split over the old audio routines of **Z-Organ**, **M-Filter** and **Bomber**, then copied to the slot's work memory (SDRAM) when the effect loads, with a checksum. If the checksum fails, the effect passes the dry signal;
  - network state (~88 KB): the slot's work memory (441,000 B).
- **What you lose in this image:** CabIR, Bomber, Z-Organ and M-Filter. Z-Organ and M-Filter show up as **"Vazio"** and **"Vazio2"** and only pass the signal. Patches that used them play those instead.
- **Two options (`--option`), measured on a G3 2.10 on 06/12/2026** with a riff played through the pedal and recorded over USB:
  - `full` (default): the capture at 44.1 kHz. NAM + IR uses about 45% of the DSP; one light effect (up to ~25, e.g. TapeEcho, Spring, Chorus, a gate) plays clean, two of ~30 are at the limit, a drive in front crackles. Declared cost **182**.
  - `eco`: the network at half rate. Darker (the capture's EQ moves down about an octave: +5 dB at 0.5–2 kHz, −10 to −20 dB above 4 kHz), but a drive in front and two or three more effects play clean up to ~65 (HD Reverb crackles at 65). Declared cost **148**.
  - Cost = admission budget (210: 209.97 accepted, 210.23 refused) − the room left for other effects (28 / 62). The pedal checks it only when an effect is chosen on the pedal itself: a patch loaded over MIDI or from memory is not checked (a chain of 229 played), so the editor must keep the sum too. `--cost` overrides it.

## Building

The easy way is the app: **Firmware → NAM** picks the capture, the option and the IRs, builds the image and flashes it.

From the command line you need the project's Python environment, the extracted 2.10 sections (`g3/work/sections_2.10`) and an A2 Lite `.nam` (for example from [TONE3000](https://www.tone3000.com/)). **No compiler needed:** the compiled code is the same for every A2 Lite capture, so it ships ready in `templates/` (one template per option, with and without IRs). Assembling only fills in the weights, the checksum, the cabinet tables, the knobs and the cost.

```sh
cd g3
python nam/build_nam.py <capture.nam> --option full \
  --output <out>/nam_changes.json --section <out>/nam_section.bin
python g3_rebuild_image.py "<updater.exe>" <out>/image \
  --changes <out>/nam_changes.json --new-section C0108000=<out>/nam_section.bin
```

`build_nam.py` also writes `nam_changes.report.json` (capture, weight checksum, sizes).

When `nam_g3.c` changes, the templates must be compiled again, and that needs the TI C6000 compiler (`C6000_CGT` or `--cgt`) and a clone of [ZoomMultistompZDL](https://github.com/themanro/ZoomMultistompZDL) (`--zdl-repo` or `ZOOM_ZDL_REPO`), which generates the kernel:

```sh
python nam/build_nam.py <any A2 Lite.nam> --zdl-repo <ZoomMultistompZDL> --option full \
  --make-template nam/templates/nam_full.json            # and nam_eco, and both with --ir <a .wav>
```

`--compile` assembles by compiling on the spot instead of using the template. Test images (`--probe`, `--steps`) always compile. Checked on 06/12/2026: the same capture assembled from the template and compiled from scratch gives a byte-identical image. Flash `bin_resource_mod.bin` as described in the [G3 README](../README.md#flashing). To go back, flash CabIR again (from the loader) or the official updater.

## Test plan

Back up your patches first. In each step, note what you hear.

1. **Boot and look:** the pedal starts, "NAM" is in Bomber's place, and "Vazio"/"Vazio2" pass the dry signal.
2. **NAM alone** in a patch, Input 50, Mix 100, Level 100: the capture's sound, with no crackles or dropouts. Compare with Mix 0. Turn it off and on.
3. **Real-time check:** if it crackles alone, the G3 cannot run the full-rate network (the next step would be the "Eco" kernel, which runs 6 of every 8 samples).
4. **Headroom:** if it is clean alone, add effects with known costs one at a time (the cost column in [`g3_effects_map_2.10.md`](../docs/g3_effects_map_2.10.md)) and note the total where the crackling starts. NAM's real cost ≈ that total − 23.28.
5. **Saving:** save a patch with NAM, power off and on.

## NAM + IR (`--ir`)

With `--ir <file.wav>` (up to 7) the effect becomes **NAM + IR**: after the network and Level, a biquad cascade plays the cabinet. Each IR is approximated by 6 biquads (the `g3_cab_fit.py` fit: high-pass, low-pass and 4 peaking, magnitude only, 0 dB from 200 Hz to 3 kHz), followed by CabIR's HPF and LPF. The tables go in what is left of the Bomber area after the weights (1,240 B, always with room for 7). Extra knobs:

| Knob | Range | |
|---|---|---|
| IR | 0–N | 0 = no cabinet, 1..N = the `--ir` files in the order given. The display shows the IR's name on 3 lines (as CabIR: the knob page's two calls that draw the amps' CAB are redirected to `nam_cond`/`nam_draw`, in `nam_ui_stubs.asm`); 0 shows NO CAB. From the command line the name comes from the file's first 3 words; in the app it can be edited. |
| HPF | 0–10 | 0 off; 1..10 = 40..315 Hz (12 dB/oct.), as in CabIR. |
| LPF | 0–10 | 10 off; 0..9 = 3..12 kHz (12 dB/oct.), as in CabIR. |

The fit is an approximation. The report (`nam_changes.report.json`) has each IR's error: for CabIR's 5 IRs the RMS error is 1.3 to 2.9 dB, the largest errors above 10 kHz. An IR with a strong peak (JCM900 2-nt2 has +13.5 dB) may need a lower Level.

For tests: `--steps 6` (Eco 6/8, discarded: still crackles and loses brightness) and `--steps 4` (half rate, what `--option eco` uses); `--probe` measures the DSP time (read it with `nam_probe_read.py`). A `--probe` image with `--ir` keeps 3 knobs, because the probe uses knobs 4..8, and plays the fixed IR/HPF/LPF of `--probe-cab` (default `1,0,10`). Eco 6/8 with `--probe` and `--ir` does not fit the new section.

## Files

| File | Purpose |
|---|---|
| `nam_g3.c` | The G3 effect: knobs, warm-up, weight copy, mix and the on/off ramp. Includes the generated kernel. |
| `build_nam.py` | Reads the `.nam`, fits the IRs and assembles the patches from the template (`assemble`, used by the app); `--make-template` compiles the template. |
| `templates/` | The compiled templates: `nam_full`, `nam_eco` and both with IRs (`_ir`, up to 7). |
| `nam_probe_read.py` | Reads the probe (`--probe`) from patch dumps; `--setup` builds a test patch over MIDI and restores the original. |
