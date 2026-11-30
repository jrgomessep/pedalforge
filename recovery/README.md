# Recovery (G3 and G5)

**English** · [Português](README.pt-BR.md)

How to bring a pedal back to the original Zoom firmware if a flash goes wrong. Start with update mode: it fixes almost every case. The CH341A is the last resort.

> This folder has **no Zoom files** (no firmware, dumps or images). Zoom's firmware is copyrighted, and the bootloader only exists inside the pedal. The recovery image is built from **your own flash dump** and from the **official updater** you download yourself.

## 1. Update mode (normal path)

The update mode lives in the bootloader (`0x0..0x25000`), and the updater never rewrites that area. So it keeps working even after a bad image or an interrupted flash (tested on the G3).

| Pedal | How to enter |
|---|---|
| G3 | POWER OFF, hold both PATCH SELECT (▼ ▲), plug in USB |
| G5 | POWER OFF, USB connected, hold foot switches **1 and 2**, POWER on |

When "Ready for version update!" appears, run Zoom's **official updater** (G3 2.10 or G5 1.20) and click Execute. The pedal is back to the original firmware. Zoom's updater shows the G5 as "ZOOM G3 Series".

## 2. CH341A (last resort)

Only when update mode no longer shows up, which means the bootloader is damaged. For that you need a dump of **your own** pedal's flash, taken with the CH341A.

| | G3 | G5 |
|---|---|---|
| Chip | IC3, Eon **EN25Q80A** (cFeon Q80A), 1 MB | IC2, Fidelix **FM25Q16A**, 2 MB |
| Pick in the CH341A software | EON → EN25Q80(A) | WINBOND → W25Q16 (Fidelix is not listed) |
| JEDEC ID | `1C 30 14` | `F8 32 15` |
| How to connect | [`g3/docs/hardware/backup-flash.md`](../g3/docs/hardware/backup-flash.md) | same steps; flash map in [`g5/README.md`](../g5/README.md) |

### Which file to write

- **You have a backup taken before any modification:** write that dump as it is.
- **Your only dump was taken after flashing a modified image:** build an image with the original firmware first:

  ```sh
  python recovery/build_ch341a_image.py <your_dump.bin> --updater "<official updater.exe>"
  ```

  The script recognizes the pedal from the updater and checks the dump's size and its bootloader (against the hashes below). It then writes the original firmware at `0x25000` and fills the rest with FF up to the factory presets. Your bootloader, presets and patches are kept. Output: `<dump>_original_ch341a.bin`. It never overwrites the dump.

- **No dump at all and a damaged bootloader:** there is no way out with this project. The bootloader cannot be rebuilt from the updater.

### Writing

1. Pedal with **no power** (power supply and USB disconnected).
2. Same wiring as for the backup, with the same two precautions: **WP# (pin 3) out of the socket** and **VCC (pin 8) of the flash lifted**, so the CH341A doesn't power the whole board.
3. **Read ID** and check the JEDEC ID above.
4. **Erase**, then **Write** with the file, then **Verify**. Only go ahead if Verify passes.
5. **Resolder VCC (pin 8)**, or fit the jumper, before powering the pedal.
6. Power on. If it boots, flash the official updater through update mode once more for good measure.

## Reference hashes (SHA-256)

Taken from the units dumped for this project. They let you check a dump without needing anyone else's file.

| Region | G3 (2.10) | G5 (1.20) |
|---|---|---|
| Bootloader `0x0..0x25000` | version `1.02`: `4a6c35214bda5cabd022407e49c563bc54dddaed00df1f4f150fa830f9f77f9f` | version `1.00`: `aa4d35b6c1a2599f81601fca56813883af9deb342e8478a53251086154cb4a69` |
| Firmware at `0x25000` (= updater's BIN resource) | `0x25000..0xF052C`: `1f6da8f8d7fead8f9f32062b283e3e482e1f6afb278106c8764b9ec2b54839e3` | `0x25000..0x12EA80`: `c5b1b2c77b12bfbe9a8e2ec2ad698d964bcebf26f19fd804fff7fb0318503162` |
| Factory presets | `0xF4000..0xF6000`: `7ccde0dca3f6c70e23839817c54c7adfc386dbef6431cd97cabd80e840cb118c` | `0x1D0000..0x1DC000`: `e658f32e350e197f9c386f7f4cabf5f64fa38c767271954d96ff92c5d516f0bb` |

The bootloader version is the text in the last 4 bytes of its area (`0x24FFC`). A different bootloader hash can just be another bootloader version: read the chip 3 or 4 more times and compare the reads. If they all match, `build_ch341a_image.py --accept-bootloader` goes ahead. The patch banks are not listed, because they are different on every pedal.

## Flash map

| Area | G3 (1 MB) | G5 (2 MB) |
|---|---|---|
| Bootloader (update mode) | `0x000000..0x025000` | `0x000000..0x025000` |
| Firmware (updater's BIN, raw) | `0x025000..` | `0x025000..` |
| Limit for modified images | `0x0F3000` | `0x1CF000` (the loader ends at `0x136000`) |
| Factory presets | `0x0F4000..0x0F6000` | `0x1D0000..0x1DC000` |
| User patch banks | `0x0F6000`, `0x0FB000` | `0x1DC000`, `0x1EE000` |

To check a dump after flashing a modified image: `g3/g3_check_dump.py` and `g5/g5_check_dump.py`.
