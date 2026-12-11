# Loader (Zoom G3 and G5)

**English** · [Português](README.pt-BR.md)

This folder is the **engine** of the PedalForge program (`app/`): it reads Zoom's official updater, processes the IRs, builds the CabIR image, validates it and writes it to the pedal over USB. The windows that use it are on PedalForge's **Firmware** page; the old 1.x window (**Loader Zoom**) and its `.bat` files no longer exist. Open the program with `PedalForge.bat` (it creates the project's Python environment, `.venv`, and installs the dependencies on first run) or `PedalForge.exe`.

The engine can also be used without the program, from the command line (`core.py`, `update.py`, `zoom_usb.py`, below). The folder keeps the name `loader` (and the release `.zip` its `Loader Zoom` folder) because 1.x installs only update to a `.zip` with that name.

## G3 or G5: recognized from the updater

There is one engine for both pedals. It recognizes the pedal from the official updater you point it to (SHA-256), and everything else follows from that:

| | G3 (G3v2/G3X System 2.10) | G5 (System 1.20) |
|---|---|---|
| Official updater | `Zoom G3v2 G3X System v2.10 Updater.exe` | `Zoom G5 System v1.20 Updater.exe` |
| CabIR | in place of **Bomber**, knobs IR/HPF/LPF/Level | the same |
| New section | 10,952 B (flash limit `0xF3000`) | 30,068 B (the free RAM window; image ends at flash `0x136000`) |
| IRs of 1024 taps | 4 (+1 of 512) | **14** |
| Display | CabIR art (in the new section) | CabIR art with the knobs (over Bomber's art, costs no section space); IR names show on the knob |
| Update mode | POWER OFF, hold both PATCH SELECT (▼ ▲), plug in USB | POWER OFF, USB connected, hold foot switches **1 and 2**, POWER on |

Both have been flashed and **tested on a real pedal** (G3 and G5, 2026-11-29).

**The G5 shows up as "ZOOM G3 Series" on USB**, but in update mode it answers with its own model ID (the G3 answers `0x5A`; the G5 updater accepts `0x55`, `0x56` and `0x5B`). The loader writes over USB by itself (`zoom_usb.py`) and stops before erasing anything if the model is not the one the image was built for. It also refuses an image built for one pedal with the other pedal's updater.

## Using it

In the program, open the **Firmware** page: point **Configurações** to the official updater (the SHA-256 is checked, the pedal is recognized and the path remembered), add `.wav` IRs for **CabIR** (order = position on the IR knob, a 3-line name, taps 256/512/768/1024, channel, volume matching, leading-silence trim) or use **IR in place of a CAB** (replaces one of the amps' 22 cabinets with an approximation of an IR, which takes no space in the new section). The meter shows how much each IR takes in the new section (a 1024-tap IR = 2,048 B, 512 = 1,024 B, 256 = 512 B) and the build is blocked if it does not fit. **Gerar imagem** builds `bin_resource_mod.bin`, `report.json` and the project file; **Gravar** checks the image against the pedal and writes it over USB, with a progress bar (Zoom's updater does not open). **Install in Edit&Share** is described in [`editshare/`](../editshare/README.md). Full steps in the [main README](../README.md#usage).

IRs are not kept in the repository; everyone uses their own. Switching the updater to the other pedal discards the last image: build it again before sending.

Back up the flash before your first flash ([G3](../g3/docs/hardware/backup-flash.md), [G5](../g5/README.md)).

## Sending a .bin without the program

`Update Zoom.bat` (or `python loader/update.py <bin> --updater <official updater>`) validates a `.bin` against the pedal of the updater (AIS stream, flash limit, the `report.json` next to it) and writes it over USB. `--official` opens a copy of Zoom's updater with the image instead (the old way); `--build-only out.exe` only builds that copy.

## Writing over USB (`zoom_usb.py`)

The same SysEx protocol as Zoom's updaters (read from the G3 2.10 and G5 1.20 updaters, which share the code): identity request, start (`01`: the pedal erases the flash; status `0x0B` = not in update mode), the image in 4 KB chunks from flash `0x25000` (`02` + address + size + data packed 8→7 bits + CRC32, each one acknowledged, up to 6 retries) and end (`04`). The bootloader (flash `0x0..0x25000`) is never written, so an interrupted write is fixed by writing again in update mode. `python loader/zoom_usb.py identify` shows what the pedal answers; `tests/test_zoom_usb.py` checks the protocol against a fake pedal.

Tested on a real G3 (2026-12-05): written from the command line and from the old loader window, 206 chunks with no retry. The G5 has not been written this way yet. A message sent right after opening the USB port is lost, so the ports settle for 0.5 s and the identity request is repeated every 2 s until the pedal answers.

## Files

| File | Purpose |
|---|---|
| `core.py` | Core (no window): reads the updater, processes IRs, computes space, fits CABs and calls the pedal's builder (`g3/g3_rebuild_image.py` or `g5/g5_image.py`). `python core.py project.json <updater> <output>` builds from the command line. |
| `pedals.py` | The supported pedals and what differs between them (model, addresses, flash map, update mode). |
| `update.py` | Validates a `.bin` and writes it over USB (or opens the official updater with it, `--official`). |
| `zoom_usb.py` | Writes a firmware image to the pedal over USB MIDI, without Zoom's updater. |
| `i18n.py` | Language of the engine's messages (Portuguese/English); `python i18n.py` checks that every text has a translation. |

Settings (updater, folders, language, last pedal) are kept in `%APPDATA%\pedalforge\loader.json`. If it does not exist yet, the settings from before the rename (`%APPDATA%\stompsmith\loader.json`) or from the old G3 loader (`g3_loader.json`) are read once.
