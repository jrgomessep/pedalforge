# Zoom G3 (classic, firmware 2.10)

**English** · [Português](README.pt-BR.md)

## Status

**CabIR** works and has been flashed to a real pedal:

- It takes the place of **Bomber** (ID 9), the only effect sacrificed. The rest of the firmware stays original.
- Knobs: IR (0–4), HPF, LPF and Level.
- 1024-tap mono FIR with 5 IRs: four of 1024 taps and one of 512 zero-padded.
- Its own display art and a 3-line name for each IR.
- Where it lives:
  - audio code (1,760 B) in Bomber's routine area (`0xC002CB40`);
  - UI, filters, IR bank, names and art in a **new AIS section** at `0xC0108000` (10,576 of 10,952 B).
- The IR bank has a magic number and a checksum. If the check fails, the effect passes the dry signal through.

## Loader (window): the easiest way

`Loader G3.bat` (or `python g3_loader.py`) builds CabIR with **your** IRs, with no compiler and no command line. On first run it creates the project's Python environment (`.venv`) and installs the dependencies. `Loader G3 - debug.bat` opens the same loader with a console that shows the full log and errors, useful for troubleshooting.

The window is available in English and Portuguese: pick it in **Language** at the top right (the first time, it follows the Windows language). The button names below are the English ones.

1. Point it to the official updater **"Zoom G3v2 G3X System v2.10 Updater.exe"** (the loader checks the SHA-256 and remembers the path).
2. Add `.wav` IRs from any folder. For each one you set the order (= position on the IR knob), the 3-line name (up to 9, 5 and 9 characters: a middle line longer than 5 spills into the neighboring element on the display; the suggested name comes from the first 3 words of the file name), the taps (256, 512, 768 or 1024), the channel, whether to match the volume and whether to trim the leading silence. The plot compares the full IR with what goes to the pedal and shows how much of the tail is lost.
3. The meter shows how much each IR takes in the new section (10,952 B; a 1024-tap IR = 2,048 B, 512 = 1,024 B, 256 = 512 B) and how much is left. Up to 10 IRs. If they don't fit, the build button is disabled.
4. **Build .bin** saves `bin_resource_mod.bin`, `relatorio.json` and `projeto_loader.json` to a folder outside the project. The folder is chosen the first time and then reused (it is shown next to the button; **Change folder...** changes it). **Send to the pedal** checks the image and opens the Zoom updater with it.

**IR in place of a CAB** is the second tab: it replaces the response of one of the amps' 22 cabinets (CAB 0–21) with an approximation of an IR. It takes no space in the new section, but a CAB only has 6 filters, so the tab plots the original CAB, the IR and the fit (RMS error) side by side. Fitting takes about 5 to 15 s per IR. The CAB label on the display can stay as it is or use texts that already exist in the firmware. Flashed from the loader together with CabIR and **tested on a real pedal** (2026-11-29).

The project (IR list and options) can be saved and reopened. IRs are not kept in the repository; everyone uses their own.

The version the loader builds uses the precompiled CabIR in `cabir/cabir_modelo.json` (up to 10 IRs, samples at the end of the section) and **has been flashed and tested on a real pedal** (2026-11-29). Even so, back up the flash before your first flash.

For people changing the C code: `python cabir/compilar_modelo.py` recompiles the model (needs TI's CGT). It runs a self-test that checks that the section assembled in Python is identical to the compiled one.

## Requirements

- Python 3.12 and `pip install -r ../requirements.txt`.
- [TI C6000 CGT 8.5.0.LTS](https://www.ti.com/tool/C6000-CGT) (`cl6x`). Set `C6000_CGT` to the install folder; if unset, the scripts look in `~/Downloads/ti-cgt-c6000_8.5.0.LTS`.
- The official updater **"Zoom G3v2 G3X System v2.10 Updater.exe"**. `g3_atualizar.py` checks the SHA-256.

## Environment variables

| Variable | Purpose | Default |
|---|---|---|
| `G3_SECOES` | folder with the sections extracted by `g3_extract.py` | `g3/work/secoes_2.10` |
| `C6000_CGT` | TI compiler install | `~/Downloads/ti-cgt-c6000_8.5.0.LTS` |
| `CABIR_TMP` | folder for build temporaries | system temp |
| `G3_IMAGENS` | starting folder for the `g3_atualizar.py` window | current folder |

In Git Bash, use `MSYS_NO_PATHCONV=1` for commands with `--banco`. Without it, arguments containing "/" and "," get turned into paths.

## Building the image with CabIR

Run from inside `g3/`:

```sh
# 1. extract the sections from the updater (once)
python g3_extract.py "<Zoom G3v2 G3X System v2.10 Updater.exe>" work/secoes_2.10

# 2. convert each IR (.wav) into a C header (512 or 1024 taps)
python cabir/make_ir_header.py "<your IR>.wav" --nome ir_a --n 1024 --saida cabir/ir_a.h
#    ... one per IR, up to 5 (the section size decides: currently 4x1024 + 1x512)

# 3. display art
python cabir/make_art.py

# 4. compile CabIR and build the new section
MSYS_NO_PATHCONV=1 python cabir/build_cabir_secao.py cabir/cabir_f14.c --formato 2 \
  --extra cabir/ui_stubs.asm \
  --banco "cabir/ir_a.h=IR/NAME/LINE3,cabir/ir_b.h=IR/NAME/LINE3,..." \
  --arte cabir/arte_cabir.rle --knobs cabir/f14_knobs.json --codigo-bomber \
  --saida cabir/f14_cabir.json --secao cabir/f14_secao.bin

# 5. apply to the firmware and generate the .bin
python g3_rebuild_image.py "<updater.exe>" saida_f14 \
  --alteracoes cabir/f14_cabir.json --secao-nova C0108000=cabir/f14_secao.bin
```

The IR knob maximum is the `+0x0A` field of the "IR" record in `cabir/f14_knobs.json`, and it must equal the number of IRs minus 1.

With the same 5 IRs as the flashed version, these steps reproduce the image byte for byte (SHA-256 `6b42b946…44c6`).

## Flashing

0. Have a flash backup ([`docs/hardware/backup-flash.md`](docs/hardware/backup-flash.md)).
1. Pedal with POWER OFF. Hold both PATCH SELECT buttons (▼ and ▲) and plug in USB. The display shows "Ready for version update!".
2. Run `Atualizar G3.bat` (or `python g3_atualizar.py saida_f14/bin_resource_mod.bin`). The script validates the image and opens the Zoom updater with it.

The image must end at `0xF3000`, and `g3_rebuild_image.py --secao-nova` already zero-pads up to there. An image ending at `0xF2108` hung the bootloader at "Now Writing".

**Recovery:** an interrupted flash does not affect update mode (tested). Just repeat step 1 and flash a known image or the original updater.

## Scripts

| Script | Purpose |
|---|---|
| `g3_loader.py` / `Loader G3.bat` | Loader window: IRs, memory meter, build and send. `Loader G3 - debug.bat`: the same, with a console. |
| `g3_i18n.py` | Window language (Portuguese/English); `python g3_i18n.py` checks that every text has a translation. |
| `g3_loader_nucleo.py` | Loader core (no window): processes IRs, computes space, builds the section from the model and calls `g3_rebuild_image.py`. |
| `cabir/compilar_modelo.py` | Compiles CabIR once and writes `cabir/cabir_modelo.json` (only for people changing the C code). |
| `g3_extract.py` | Extracts the firmware sections and the effect catalog from the updater. |
| `g3_map_effects.py` | Effect map (descriptors, parameters, code); the `Mem` class used by the other scripts. |
| `ais_parse.py` | Reads an AIS stream (the DSP boot format). |
| `g3_rebuild_image.py` | Applies changes (CABs, labels, patch JSON, new section) and generates the `.bin`. |
| `g3_atualizar.py` / `Atualizar G3.bat` | Validates the `.bin` and opens the official updater with it. |
| `g3_confere_dump.py` | Checks a flash dump (CH341A) after flashing. |
| `g3_cab_response.py` | Frequency response of the original CABs. |
| `g3_cab_fit.py` | Fits an IR to a CAB's biquads (data-only replacement). |
| `g3_ir_survey.py` | Evaluates a folder of IRs: length, tail, fit. |
| `g3_cabir_sim.py` / `g3_comparativo_cabs.py` | Simulate original CAB × IR converted to a CAB × CabIR (FIR). |
| `g3_measure.py` | Measures the pedal's response with a sweep recorded through the USB interface. |
| `cabir/` | CabIR code (C for C674x), build, IR header generators, filters and art. |

## Documentation

- [`docs/hardware/backup-flash.md`](docs/hardware/backup-flash.md): flash backup with a CH341A (board points, wiring, caveats, flash map and recovery). **Read before flashing.**
- [`docs/g3_mapa_efeitos_2.10.md`](docs/g3_mapa_efeitos_2.10.md): map of the 2.10 firmware effects.
- [`docs/g3_efeitos_firmware_2.10.md`](docs/g3_efeitos_firmware_2.10.md): effect catalog.
