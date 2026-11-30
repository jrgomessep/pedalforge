# G5: flash backup with a CH341A

**English** · [Português](backup-flash.pt-BR.md)

Before flashing any modified firmware, make a full copy of the pedal's flash. The normal recovery path is update mode (see the end). The dump is the safety net in case that fails.

> Read only. **Never** use Erase, Write or Auto on the programmer while you are only backing up.

## The chip

| | |
|---|---|
| Board reference | **IC2**, next to the ZFX-IV DSP (board PCB-0270C) |
| Marking | Fidelix **25Q16A** = **FM25Q16A** |
| Type | SPI flash (25 series), 16 Mbit = **2 MB**, SOIC-8, 3.3 V |
| JEDEC ID | `F8 32 15` |
| Pin 1 | the corner with the dot, next to the "1" silkscreen (R266 side) |

![IC2 and CN5 next to the DSP](g5-placa-ic2-cn5.jpg)

![IC2 close-up, with the pin numbers](g5-flash-ic2.jpg)

## What you need

- A **CH341A** programmer working at **3.3 V**. The common "black" version drives its signals at 5 V and needs an adapter or a mod. Before connecting anything, measure the socket pins with no chip in it: all of them should read ~3.3 V, never 5 V.
- 8 thin wires with jumper-style terminals, a soldering iron and a multimeter.
- The pedal **with no power at all** (adapter and USB unplugged).

## Wiring: the CN5 connector

Right below IC2 there is **CN5**, a row of 8 holes that leads to the flash's 8 pins. It is the best place to solder the wires (or a pin header) without touching the chip.

Counting **from top to bottom**, with the hole closest to IC2 at the top:

| CN5 hole | Flash pin | Signal |
|---|---|---|
| 1st (next to IC2) | 8 | VCC (3.3 V) |
| 2nd | 7 | HOLD# |
| 3rd | 6 | CLK |
| 4th | 5 | DI (MOSI) |
| 5th | 1 | CS# |
| 6th | 2 | DO (MISO) |
| 7th | 3 | WP# |
| 8th | 4 | GND |

![CN5 holes with the flash pin of each one](g5-cn5-pinos.jpg)

On the CH341A, the wires go into the ZIF socket's "25xx" area as if it were a DIP-8 chip, with pin 1 facing pin 8. The setup is the same as on the G3: see the photos in the [G3 guide](../../../g3/docs/hardware/backup-flash.md#wiring).

### Test the points before any read

Before connecting the programmer, and again before each read, check with the multimeter:

- the **continuity** of each CN5 hole with the right chip pin;
- that **no wire is shorted** to its neighbour or to GND (except pin 4, which is GND itself);
- on the CH341A socket with no chip, that **every pin reads ~3.3 V**, never 5 V.

A swapped wire or a short can damage the flash or the programmer, and a read with a bad contact produces a wrong dump without any warning.

### Two required steps (the same as on the G3)

The G5 needed exactly what had already been done on the G3:

1. **Pin 3 (WP#): leave its wire out of the socket.** On the board, WP# is tied to GND at the factory. On many CH341A boards, socket pins 3 and 7 go straight to VCC, so that wire would short 3.3 V to GND. It is not needed for reading.
2. **Pin 8 (VCC): lift the flash pin.** With pin 8 connected to the board, the CH341A tries to power the whole board through 3.3 V and drops off USB. Desolder and lift IC2's pin 8 so the programmer powers only the chip. **Resolder the pin before powering the pedal again.**

## Software

- Driver: WCH's **CH341PAR** (official site wch.cn). CH341SER, the serial-port one, does not work.
- Program: the CH341A software (1.34) has no Fidelix entry. Pick **WINBOND W25Q16**: any 2 MB 25-series chip reads the same. Check that the size shows 2 MB.
- Do **Read ID** and then **Read**. Repeat the read 3 or 4 times, saving each one to a file, and compare the hashes: they must all match and be 2,097,152 bytes. If the ID or the data varies, check the wiring before going on.

## What is in the dump

The 2 MB flash map (bootloader, firmware, presets and patches) is in the [G5 README](../../README.md#flash-map-2-mb-dump).

After flashing a modified firmware, a new dump can be checked with:

```sh
python g5_confere_dump.py <dump.bin> <bin_resource_mod.bin> [<reference_dump.bin>]
```

## Recovery

1. **Update mode (normal):** with the G5 off and USB connected, hold foot switches **1 and 2** and turn it on. "Ready for version update!" appears. Flash a known image or the original updater.
2. **CH341A (last resort):** write the whole backup dump back to the flash. Only here are Erase/Write used.
