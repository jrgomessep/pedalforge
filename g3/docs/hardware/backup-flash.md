# G3: flash backup with a CH341A

**English** · [Português](backup-flash.pt-BR.md)

Before flashing any modified firmware, make a full copy of the pedal's flash. The normal recovery path is update mode (see the end). The dump is your safety net in case that fails.

> Read only. **Never** use Erase, Write or Auto in the programmer while you are only making the backup.

## The chip

| | |
|---|---|
| Board reference | **IC3**, next to the ZFX-IV DSP |
| Marking | cFeon **Q80A-100HIP** = Eon **EN25Q80A** |
| Type | SPI flash (25 series), 8 Mbit = **1 MB**, SOIC-8, 3.3 V |
| Pin 1 | corner with the dot, next to the "1" silkscreen (near R40) |

![Solder points next to IC3](g3-flash-pontos-solda.jpg)

## What you need

- A **CH341A** programmer working at **3.3 V**. The common "black" version drives the signals at 5 V and needs an adapter or a mod. Before connecting anything, measure the socket pins with no chip: they should all be at ~3.3 V, never 5 V.
- 8 thin wires with terminals (jumper type), a soldering iron and a multimeter.
- The pedal with **no power at all** (power supply and USB disconnected).

## Wiring

A SOIC-8 clip isn't practical here: the flash sits right against the DSP. So the wires were soldered to the points next to IC3 (photo above). Continuity from each point to the chip pin was checked with the multimeter.

| Flash pin | Signal | Color used |
|---|---|---|
| 1 | CS# | orange |
| 2 | DO (MISO) | red |
| 3 | WP# | brown |
| 4 | GND | black |
| 5 | DI (MOSI) | yellow |
| 6 | CLK | green |
| 7 | HOLD# | blue |
| 8 | VCC (3.3 V) | purple |

On the CH341A, the wires go into the ZIF socket in the "25xx" area, in the **last 4 positions of each row, on the USB side**, as if it were a DIP-8 chip: purple, blue, green and yellow on one row; orange, red, brown and black on the other, with pin 1 facing pin 8. Check by continuity against the CH341A side header (GND/3V3/MOSI/CLK/MISO/CS) before connecting.

![Wires in the CH341A socket](g3-ch341a-soquete.jpg)

![Color order in the socket](g3-ch341a-ordem-fios.jpg)

### Test the points before any read

Before connecting the programmer, and again before each read, check with the multimeter:

- the **continuity** of each solder point with the right chip pin;
- that **no wire is shorted** to its neighbour or to GND (except pin 4, which is GND itself);
- on the CH341A socket with no chip, that **every pin reads ~3.3 V**, never 5 V.

A swapped wire or a short can damage the flash or the programmer, and a read with a bad contact produces a wrong dump without any warning.

### Two precautions that made the difference

1. **Pin 3 (WP#): take the brown wire out of the socket.** On the pedal board, WP# is tied to GND from the factory. On many CH341As, socket pins 3 and 7 go straight to VCC, so that wire would short 3.3 V to GND. It isn't needed for reading.
2. **Pin 8 (VCC): lift the flash pin.** With everything connected, the CH341A was powering the whole board through 3.3 V and dropped off USB. The fix was to desolder and lift pin 8 of the flash, so the programmer powers only the chip. **Resolder the pin, or fit a jumper, before powering the pedal again.**

## Software

- Driver: **CH341PAR** from WCH (official site wch.cn). CH341SER, the serial-port one, won't work. With the right driver, Windows shows "USB-EPP/I2C... CH341A" with no error.
- Program: NeoProgrammer or AsProgrammer. Pick **SPI FLASH → EON → EN25Q80(A)**, 1 MB. Expected ID: `1C 30 14`.
- Do **Read ID** and then **Read**. Repeat the read 3 or 4 times, saving each one to a file, and compare the hashes: they must all match and be 1,048,576 bytes. If the ID or the data vary, check the wiring before going on.

## What's in the dump

| Range | Contents |
|---|---|
| `0x00000–0x24FFF` | Zoom bootloader (its own AIS stream), with **update mode**. The updater never rewrites this area. |
| `0x25000–…` | Main firmware: the updater's "BIN" resource, written raw, byte for byte. |
| up to `0xF2FFF` | Limit used by the modified images (keeps the `0xF3000` sector free). |
| `0xF4000–0xF5FFF` | Factory presets (source for All Initialize). |
| `0xF6000–0xFFFFF` | User patches, in two alternating banks. |

After flashing a modified firmware, a new dump can be checked with:

```sh
python g3_confere_dump.py <dump.bin> <bin_resource_mod.bin> [<reference_dump.bin>]
```

## Recovery

1. **Update mode (normal):** POWER OFF, hold both PATCH SELECT buttons (▼ and ▲) and plug in USB. "Ready for version update!" appears. Flash a known image or the original updater. Since update mode lives in the bootloader, it keeps working even after an interrupted flash (tested).
2. **CH341A (last resort):** write the whole backup dump back to the flash. This is the only time Erase/Write are used.
