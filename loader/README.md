# Loader (Zoom G3 and G5)

**English** · [Português](README.pt-BR.md)

`Loader Zoom.bat` (in the project root, or `python loader/loader.py`) builds **CabIR** with **your** IRs, with no compiler and no command line. On first run it creates the project's Python environment (`.venv`) and installs the dependencies. `Loader Zoom - debug.bat` opens the same loader with a console that shows the full log and errors, useful for troubleshooting.

The window is available in English and Portuguese: pick it in **Language** at the top right (the first time, it follows the Windows language). The button names below are the English ones. Next to it, **Theme** switches between System (follows Windows), Light and Dark.

## G3 or G5: recognized from the updater

There is one loader for both pedals. It recognizes the pedal from the official updater you point it to (SHA-256), and everything else follows from that:

| | G3 (G3v2/G3X System 2.10) | G5 (System 1.20) |
|---|---|---|
| Official updater | `Zoom G3v2 G3X System v2.10 Updater.exe` | `Zoom G5 System v1.20 Updater.exe` |
| CabIR | in place of **Bomber**, knobs IR/HPF/LPF/Level | the same |
| New section | 10,952 B (flash limit `0xF3000`) | 30,068 B (the free RAM window; image ends at flash `0x136000`) |
| IRs of 1024 taps | 4 (+1 of 512) | **14** |
| Display | CabIR art (in the new section) | CabIR art with the knobs (over Bomber's art, costs no section space); IR names show on the knob |
| Update mode | POWER OFF, hold both PATCH SELECT (▼ ▲), plug in USB | POWER OFF, USB connected, hold foot switches **1 and 2**, POWER on |

Both have been flashed and **tested on a real pedal** (G3 and G5, 2026-11-29).

**The G5 shows up as "ZOOM G3 Series" in Zoom's updater**, so the updater cannot tell the two pedals apart. The loader refuses an image built for one pedal with the other pedal's updater, and the send dialog says which pedal the image is for. Still, check which pedal is connected before clicking Execute.

## Using it

1. Point it to the official updater (the loader checks the SHA-256, recognizes the pedal and remembers the path).
2. Add `.wav` IRs from any folder. For each one you set the order (= position on the IR knob), the 3-line name (up to 6, 5 and 6 characters: a middle line longer than 5 spills into the neighboring element on the G3 display; the suggested name comes from the first 3 words of the file name), the taps (256, 512, 768 or 1024), the channel, whether to match the volume and whether to trim the leading silence. The plot compares the full IR with what goes to the pedal and shows how much of the tail is lost.
3. The meter shows how much each IR takes in the new section (a 1024-tap IR = 2,048 B, 512 = 1,024 B, 256 = 512 B) and how much is left. If they don't fit, or there are more IRs than the pedal takes, the build button is disabled.
4. **Build .bin** saves `bin_resource_mod.bin`, `report.json` and `loader_project.json` to a folder outside the project. The folder is chosen the first time and then reused (it is shown next to the button; **Change folder...** changes it). **Send to the pedal** checks the image against the pedal and opens the Zoom updater with it.
5. **Install in Edit&Share...** (G3 and G5, if Zoom Edit&Share is installed): after flashing, makes Edit&Share show CabIR with this bank's IR names. Windows asks for administrator rights. Details in [`editshare/`](../editshare/README.md).

**IR in place of a CAB** is the second tab: it replaces the response of one of the amps' 22 cabinets (CAB 0–21) with an approximation of an IR. The G3 and the G5 have the same 22 CABs. It takes no space in the new section, but a CAB only has 6 filters, so the tab plots the original CAB, the IR and the fit (RMS error) side by side. Fitting takes about 5 to 15 s per IR. The CAB label on the display can stay as it is or use texts that already exist in the firmware.

The project (IR list and options) can be saved and reopened, and the same project works on both pedals (on the G3 only up to what fits). IRs are not kept in the repository; everyone uses their own. Switching the updater to the other pedal discards the last `.bin`: build it again before sending.

Back up the flash before your first flash ([G3](../g3/docs/hardware/backup-flash.md), [G5](../g5/README.md)).

## Sending a .bin without the window

`Update Zoom.bat` (or `python loader/update.py <bin> --updater <official updater>`) validates a `.bin` against the pedal of the updater (AIS stream, flash limit, the `report.json` next to it) and opens Zoom's updater with it. `--build-only out.exe` only builds the updater copy.

## Files

| File | Purpose |
|---|---|
| `loader.py` | The window: IRs, memory meter, CAB swaps, build and send. |
| `core.py` | Core (no window): reads the updater, processes IRs, computes space, fits CABs and calls the pedal's builder (`g3/g3_rebuild_image.py` or `g5/g5_image.py`). `python core.py project.json <updater> <output>` builds from the command line. |
| `pedals.py` | The supported pedals and what differs between them (model, addresses, flash map, update mode). |
| `update.py` | Validates a `.bin` and opens the official updater with it. |
| `i18n.py` | Window language (Portuguese/English); `python i18n.py` checks that every text has a translation. |

Settings (updater, folders, language, last pedal) are kept in `%APPDATA%\pedalforge\loader.json`. If it does not exist yet, the settings from before the rename (`%APPDATA%\stompsmith\loader.json`) or from the old G3 loader (`g3_loader.json`) are read once.
