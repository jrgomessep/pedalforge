# Protocol: Zoom G3 over USB MIDI

[Português](README.pt-BR.md) (summary)

How to control a Zoom **G3 (firmware 2.10, model ID `0x5A`)** from a computer over USB MIDI: switch effects on and off, change effects and knobs, select and save patches, set the tempo. [`zoom_midi.py`](zoom_midi.py) does all of this from the command line.

Everything in sections 1 to 4 was found from what the pedal sends and receives over USB, and checked on a real G3. Section 5 adds what PedalForge knows from the firmware (the effect map). Status words:

- **confirmed**: seen in a capture and checked on the pedal (display or a later dump).
- **observed**: seen in captures, but the reason behind it is not known.
- **open**: not known yet.

Other models (G5 and others) are not covered yet. Their model ID will differ, and the commands may too.

## 1. Transport

- The pedal is a standard USB audio + MIDI class device (VID `1686`, PID `015F` for the
  G3); no vendor driver is needed. The controller acts as **USB host** and must supply
  VBUS.
- One MIDI port each way. All Zoom-specific messages are SysEx with manufacturer ID
  `0x52`:

  ```
  F0 52 00 <model> <command> <data...> F7
  ```

  `<model>` is `0x5A` for the G3 and is read from the identity answer (section 2.1), never
  hard-coded. All bytes between `F0` and `F7` are 7-bit (MIDI data bytes).

## 2. Messages

### 2.1 Identity (MIDI standard) - confirmed

```
-> F0 7E 7F 06 01 F7
<- F0 7E 00 06 02 52 5A 00 00 00 32 2E 31 30 F7
```

Universal SysEx Identity Request/Reply. `52` = Zoom, `5A` = model (G3), last four bytes
= firmware version in ASCII (`"2.10"`). Use it at start-up to find the model and to refuse
models and firmware versions the controller does not know.

### 2.2 Editor mode - confirmed

```
-> F0 52 00 5A 50 F7      on
-> F0 52 00 5A 51 F7      off
```

While editor mode is **on**, the pedal reports changes made on it (section 3) and accepts
parameter changes (2.3). When it is turned **off**, every patch change sent from the
controller in editor mode is **discarded**, even with the pedal's auto-save on, unless the
patch was saved first (2.8). The tempo (2.6) is the exception: it is kept.

### 2.3 Parameter change - confirmed

```
<-> F0 52 00 5A 31 <slot> <param> <lo> <hi> F7
value = lo | (hi << 7)          (14 bits)
```

Sent by the controller to change something, and sent by the pedal when something is
changed on it (in editor mode).

| `slot` | `param` | Meaning |
|---|---|---|
| 0..5 | 0 | effect off (0) / on (1). Slot 0 = leftmost effect. Works in patch mode and pedal mode, for slots on or off the display. |
| 0..5 | 1 | effect type (ID, see section 5); the new effect starts with its own default knob values |
| 0..5 | 2..9 | 1st to 8th knob of the effect in the slot; the meaning depends on the effect |
| 6 | 8 | tempo in BPM (see 2.6) |

Values are clamped by the pedal: sending 8 to a two-position knob stored 1.

### 2.4 Patch select - confirmed

```
<-> B0 00 00        Bank Select MSB 0
<-> B0 20 00        Bank Select LSB 0
<-> C0 <n>          Program Change, n = 0..99 (patch number)
```

Standard MIDI, channel 1. The pedal sends this when the patch is changed on it, and
follows it when the controller sends it. The pedal does **not** echo a patch change that
came from the controller.

Timing (observed): a patch dump asked 0.6 s after a Program Change still held the previous
patch; after 2 s it was right. Wait for the new patch to load (or retry the dump until the
name changes) before reading it.

### 2.5 Patch dump - confirmed

```
-> F0 52 00 5A 29 F7
<- F0 52 00 5A 28 <packed data, 104 bytes> F7          (110 bytes in all)
```

Returns the patch currently loaded, including unsaved changes. The pedal also sends this
message on its own sometimes (observed when the tuner was turned on). The data layout is in
section 4.

**Sending a patch - confirmed (2026-12-05).** The same message sent *to* the pedal replaces
the patch being edited with its contents, name included:

```
-> F0 52 00 5A 28 <packed data, 104 bytes> F7
```

Tested on a G3 in editor mode: a dump with only the name changed was sent, and the next dump
had the new name and the same slots; sending the original back gave a dump identical byte for
byte. Like any other edit, it is not kept unless the patch is stored (2.8). With store to the
current patch this is enough to rename a patch, or to copy a patch's contents into another
patch number (select the target, send the contents, store), which is how PedalForge swaps two
patches.

### 2.6 Tempo - confirmed

```
<-> F0 52 00 5A 31 06 08 <lo> <hi> F7      BPM = lo | (hi << 7)
```

The pedal sends one message per tap when tap tempo is used on it (the last one is the
final value). The controller can set the tempo with the same message (tested: 40, 120,
200). The tempo is **global**: it is not in the patch dump and stays after editor mode is
turned off.

### 2.7 Tuner - open

Nothing is sent while the tuner is on, while tuning, or when it is turned off; no command
to turn it on is known (CC 74, which turns the tuner on in another Zoom model, does
nothing on the G3). When the user turned it on (holding the middle footswitch for
about 2 s) the pedal sent, twice, Program Change 99, Program Change 0 and a patch dump.
Likely reason: the press first acts as a patch step (0 -> 99), and once it counts as a hold
the pedal goes back (99 -> 0) and opens the tuner. A controller should not treat that pair
of Program Changes as a real patch change. A controller cannot show the tuner state from the G3 for now.

**No MIDI command turns it on (firmware 2.10).** The tuner is the screen mode 5 (BYPASS) or 6
(MUTE) of a variable at `B14[121]`. It is set only by: holding the footswitch; an external
footswitch on CONTROL IN when the patch's SW DST is 8 (`0xC0040A14`); and the menu. Over MIDI
the pedal takes only CC 0 and CC 32 (bank select) and Program Change; the SysEx commands it
accepts (2.11) leave tuner mode (`28` goes back to the previous screen) but never enter it.
Program Change 127, with editor mode on, goes to a separate routine (`0xC00083F8`, a flag at
`B14[125]` that the next Program Change clears); sent to a G3 it changed nothing that could be
seen over MIDI. What a controller can do: set SW DST to 8 with `31 06 06 08 00` (2.11), so an
FS01 on CONTROL IN switches the tuner (from the firmware, not tested).

### 2.8 Store patch - confirmed (one target tested)

```
<-> F0 52 00 5A 32 01 00 00 <n> 00 00 00 00 00 F7
```

Saves the patch currently loaded, with its unsaved changes, as patch `n`. The pedal sends
the same message when the user saves with its STORE button. Tested with `n` = the current
patch (1): after it, the change was still there with editor mode turned off and on again.
This **writes to the pedal's memory**. Not known yet: storing to another patch number, and
what the other bytes mean.

### 2.9 Read a stored patch by number - confirmed (2026-12-05)

```
-> F0 52 00 5A 09 00 00 <n> F7
<- F0 52 00 5A 08 00 00 <n> 5B 00 <packed data, 104 bytes> <check, 5 bytes> F7     (120 bytes)
```

Returns patch `n` (0..99) as stored in memory, without changing the patch on the pedal (the
patch being edited and its unsaved changes are not touched). `5B 00` is the data size, 91,
as two 7-bit bytes (low first). The data is packed and laid out like the patch dump (section 4).
`check` is the CRC-32 of the 91 unpacked bytes, inverted (`crc32(data) ^ 0xFFFFFFFF`), as five
7-bit bytes, low first. The answer comes in about 5 ms: all 100 patches read in about 0.5 s on a
G3 in editor mode. Bytes 73..79 may differ between two patches with the same contents: after a
store, bytes 78-79 stayed with the patch number (open question).

### 2.10 Write a stored patch by number - confirmed (2026-12-05)

```
-> F0 52 00 5A 08 00 00 <n> 5B 00 <packed data, 104 bytes> <check, 5 bytes> F7     (same format as 2.9)
<- F0 52 00 5A 00 00 F7                                                             (status: 00 = ok)
```

Writes patch `n` straight to memory. The patch on the pedal and its unsaved changes are not
touched. Checked on a G3: patch 97 written with another name, read back with `09`, then restored
with the original `08` answer and read back identical byte for byte. Swapping two patches this
way (read both, write each to the other's number, read back) takes about 0.1 s.

### 2.11 Slot 6: patch settings, tempo, signal path - from the firmware (2.10); tempo and auto save checked on a G3 (2026-12-05)

`31 06 <param> <lo> <hi>` (2.3) writes through a table of 11 entries in the firmware
(`0xC00BD110`, filled by `.cinit`); each entry is a setting with its own min/max, and the value
is clamped to them. An empty entry ignores the message.

| `param` | Setting | Range |
|---|---|---|
| 0, 1 | (none) | |
| 2 | patch LEVEL | 0..120 |
| 3 | expression pedal destination (PDL DST) | 0..144 |
| 4 | pedal MIN | |
| 5 | pedal MAX | |
| 6 | footswitch destination (SW DST) | 0..8 |
| 7 | footswitch function (Func) | 0..3 |
| 8 | TEMPO (global, 2.6) | 40..250 |
| 9 | SIGNAL PATH (global) | 0..1 |
| 10 | (none) | |

**Checked on a G3 (2026-12-11), listening in editor mode:** changing the patch level on the pedal sends
`31 06 02 <lo> <hi>` at every step (98..105 seen), so the editor follows it. The global master level (on
the pedal's global settings screen) sends nothing, and it is not in the table above either: it cannot be
read or set over MIDI.

**Auto save cannot be set over MIDI.** The pedal *reports* a change of its global AUTO SAVE
setting made on the pedal as `31 06 0A <0|1> 00` (the same notifier sends `31 06 08` for the
tempo and `31 06 09` for the signal path), but entry 10 of the table is empty, so sending it
does nothing: checked on a G3, `31 06 0A 00` sent, a knob changed and another patch selected,
and the edit was still stored. No other SysEx command touches the setting (commands the 2.10
firmware accepts: `01`, `04`-`07`, `08`, `09`, `0E`, `16`, `28`, `29`, `2B`, `31`, `32`, `33`,
`50`, `51`; `16` answers a status bit field, `33` the current patch). There is no way to read it
either, except by catching that report when the user changes it.

What auto save does (seen in the Program Change handler, `0xC000FE54`, and checked on a G3):
when a Program Change arrives (from the controller or a footswitch) and the patch being edited
was changed, the pedal stores it before loading the next one if AUTO SAVE is on. This also
applies to a patch sent with `28` (2.5) or edited with `31`. A controller that wants to leave a
patch without keeping its edits, with auto save on, has to put the stored contents back first
(read with `09`, 2.9, send with `28`) and only then send the Program Change (not tested yet).

## 3. What the pedal sends by itself

| Message | When | Status |
|---|---|---|
| `31 <slot> <param> ...` | an effect is turned on/off, a knob turned, an effect changed, tap tempo, on the pedal, in editor mode | confirmed |
| `B0 00 00`, `B0 20 00`, `C0 <n>` | patch changed on the pedal | confirmed |
| `28 ...` (patch dump) | sometimes without a request (seen when the tuner was turned on) | observed |
| `2A ...` | sent together with a patch | open |
| `17 45 00 00 00 00` | seen often on 2026-12-01, not seen in later sessions | open |
| `32 01 00 00 <n> ...` | the patch was saved with STORE on the pedal (2.8) | confirmed |

A controller must ignore messages it does not know.

## 4. Patch dump layout

### 4.1 Unpacking

The data between `28` and `F7` is 7-bit packed in groups of 8 bytes: the 1st byte of each
group holds the high bit (bit 7) of the next 7 bytes, **bit 6 for the 1st byte, bit 0 for
the 7th**. The last group may be shorter. 104 packed bytes give 91 bytes.

```python
def unpack7(data):
    out = bytearray()
    for i in range(0, len(data), 8):
        hi, grp = data[i], data[i + 1:i + 8]
        out += bytes(b | (0x80 if hi >> (6 - j) & 1 else 0) for j, b in enumerate(grp))
    return bytes(out)
```

### 4.2 Unpacked data (91 bytes)

| Offset | Size | Field | Status |
|---|---|---|---|
| 0 | 12 | slot 0 block (4.3) | confirmed |
| 12 | 12 | slot 1 block | confirmed |
| 24 | 12 | slot 2 block | confirmed |
| 36 | 12 | slot 3 block | confirmed |
| 48 | 12 | slot 4 block | confirmed |
| 60 | 12 | slot 5 block | confirmed |
| 72 | 1 | patch level, as shown (e.g. 100) | confirmed |
| 73 | 7 | unknown (not the tempo) | open |
| 80 | 10 | patch name, ASCII, padded with spaces | confirmed |
| 90 | 1 | `00` | open |

### 4.3 Slot block (12 bytes)

Read the 12 bytes as one **little-endian** number `B` (byte 0 = bits 0..7), then:

| Bits of `B` | Field | Parameter (2.3) | Status |
|---|---|---|---|
| 0 | on/off | param 0 | confirmed |
| 1..8 | effect ID | param 1 | confirmed (0..116, so bit 8 is never set) |
| 9..21 | knob 1 (13 bits) | param 2 | confirmed |
| 22..34 | knob 2 (13 bits) | param 3 | confirmed |
| 35..47 | knob 3 (13 bits) | param 4 | confirmed |
| 48..55 | knob 4 (byte 6) | param 5 | confirmed |
| 56..63 | knob 5 (byte 7) | param 6 | confirmed |
| 64..71 | knob 6 (byte 8) | param 7 | confirmed |
| 72..79 | knob 7 (byte 9) | param 8 | confirmed |
| 80..87 | knob 8 (byte 10) | param 9 | confirmed |
| 88..95 | byte 11, always `00` so far | - | open |

```python
B = int.from_bytes(block, "little")
on      = B & 1
effect  = (B >> 1) & 0xFF
knob1   = (B >> 9) & 0x1FFF
knob2   = (B >> 22) & 0x1FFF
knob3   = (B >> 35) & 0x1FFF
knob4_8 = block[6:11]
```

Fields an effect does not use may briefly keep values of the previous effect after the
effect is changed on the pedal (observed once). Use only the knobs the effect has.

## 5. Effect IDs and knobs

The effect ID (parameter 1, dump bits 1..8) is the ID in [`g3/docs/g3_effects_map_2.10.md`](../g3/docs/g3_effects_map_2.10.md), from the firmware. IDs 0..116 are valid; sending 117 or more gave 107 (THRU, empty slot) in the dump. The names on the display are close to the map's, but some are written differently (e.g. ID 84 is "ExtremeDS" in the map, "Extreme Distortion" on the display).

**Knobs:** parameter `2 + k` is the effect's `k`-th parameter in the map's *parametros* column, in that order, with the maximum and default given there. Checked against patch dumps for ZNR (27), NoiseGate (28), PitchDly (6), StereoCho (44), Hall (60), Comp+Phsr (19), T Scream (73) and FD COMBO (92).

Stored value vs. display (confirmed for ZNR, NoiseGate, T Scream and FD COMBO):

- most knobs (GAIN, LEVEL, TONE, tone controls): stored as shown;
- THRSH (ZNR, NoiseGate): stored = shown - 1;
- selectors are list indexes from 0: DETECT GtrIn = 0; CAB "FD COMBO 2x12" = 0.

**ID 9:** Bomber on the original firmware. On a pedal flashed with PedalForge it is **CabIR** (parameter 2 = the IR knob, tested over MIDI), or **NAM** in the NAM test image ([`g3/nam/`](../g3/nam/README.md)).

With several amp models loaded together the pedal may show "DSP Full!" and bypass one of them (seen with 3 amps in slots 3..5).

## 6. Recipes

Built only from the confirmed items above.

**Start-up**

1. Identity request; check model `5A` and firmware `2.10`.
2. Editor mode on (`50`).
3. Patch dump (`29`), unpack, keep the 6 slots' on/off and effect IDs.

**Patch up/down or direct patch footswitch**

1. Send `B0 00 00`, `B0 20 00`, `C0 <n>`.
2. Wait, then ask for the dump until it is the new patch; update the display (name, slots).

**Effect on/off footswitch (slot N)**

1. Send `31 <N> 00 <0|1> 00` with the opposite of the current state.
2. Keep the state up to date from what the pedal sends (`31 <N> 00 ...` when the user
   presses the pedal's own switch) and after every patch change (dump).
3. This change is temporary: it is gone if editor mode is turned off.

**Scene (several effects at once)**

Send one `31 <slot> 00 <0|1> 00` per slot that must change, back to back. Tested with three
slots in one go (amp, delay, reverb) in patch mode: all changed and were heard together.
No patch change is involved, so there is no load delay.

**Tap tempo footswitch**

Measure the interval between taps on the controller, BPM = 60 / interval in seconds, and
send `31 06 08 <lo> <hi>`. Also follow the `31 06 08` messages the pedal sends when its
own tap is used.

**Keep a change** (optional)

Send store (`32 ...`, section 2.8) with the current patch number before leaving editor
mode. Use it only on purpose: it overwrites the saved patch.

**Shut-down**

Editor mode off (`51`). Changes the controller made to the patch and did not store are
dropped (section 2.2).

## 7. Open questions

- Store to a patch other than the current one; the other bytes of the store message.
- Bytes 73..79 and 90 of the dump; byte 11 of each slot block.
- Messages `2A` and `17`.
- Tuner on/off from the controller (only the pedal's own footswitch is known to do it).
- Which knobs are stored as shown - 1 besides THRSH.
- Other models (G5 first) and other firmware versions.
