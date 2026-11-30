#!/usr/bin/env python3
"""
g5_check_dump.py - checks a Zoom G5 flash dump (CH341A, 2 MB) after flashing.

    python g5_check_dump.py <dump.bin> <bin_resource_mod.bin> [<reference_dump.bin>]

G5 flash map (from the first 2 MB dump, firmware 1.20):
    0x000000..0x025000  bootloader (the updater never writes it)
    0x025000..          firmware image (AIS stream = the updater's BIN resource)
    ..0x1D0000          free (FF); the bootloader writes whole 4 KB sectors, so the rest of
                        the image's last sector may hold leftovers
    0x1D0000..0x1DC000  factory presets
    0x1DC000..0x200000  user patch banks (0x1DC000 and 0x1EE000, 0x12000 B each; table
                        in the firmware .cinit, copied to 0xC010E720)

Checks:
  - size is 2 MB;
  - flash[0x25000 : 0x25000+len] == the flashed .bin;
  - what lies between the end of the image's last sector and 0x1D0000 (should be FF);
  - with a reference dump (e.g. the backup taken before flashing): bootloader identical,
    factory presets identical, patch banks identical or not (they change if patches were
    saved on the pedal).
"""
import hashlib
import sys
from pathlib import Path

IMG, PRESETS, BANKS, SIZE = 0x25000, 0x1D0000, 0x1DC000, 0x200000


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    d = Path(sys.argv[1]).read_bytes()
    b = Path(sys.argv[2]).read_bytes()
    ok = True
    print(f"dump: {len(d)} B, SHA-256 {hashlib.sha256(d).hexdigest()}")
    if len(d) != SIZE:
        sys.exit("ERROR: the dump is not 2 MB (in the CH341A program, pick a 2 MB chip)")
    end = IMG + len(b)
    if end > PRESETS:
        sys.exit(f"ERROR: the image ({end:#x}) would go past the start of the presets {PRESETS:#x}")
    if d[IMG:end] == b:
        print(f"OK: flashed image identical at {IMG:#x}..{end:#x}")
    else:
        dif = [i for i in range(len(b)) if d[IMG + i] != b[i]]
        print(f"ERROR: {len(dif)} bytes differ in the image (first one at flash {IMG + dif[0]:#x})")
        ok = False
    sector = (end + 0xFFF) & ~0xFFF
    rest = d[sector:PRESETS]
    nff = sum(1 for x in rest if x != 0xFF)
    print(f"rest of the last sector {end:#x}..{sector:#x}: {sector - end} B (leftovers are normal)")
    print(f"{sector:#x}..{PRESETS:#x}: {len(rest)} B, {nff} bytes other than FF")
    if len(sys.argv) > 3:
        r = Path(sys.argv[3]).read_bytes()
        if len(r) != SIZE:
            sys.exit("ERROR: the reference dump is not 2 MB")
        for name, lo, hi, critical in (("bootloader", 0, IMG, True),
                                      ("factory presets", PRESETS, BANKS, True),
                                      ("patch banks", BANKS, SIZE, False)):
            same = d[lo:hi] == r[lo:hi]
            msg = "identical" if same else ("DIFFERENT (ERROR)" if critical else
                                             "different (normal if patches were saved; check on the pedal)")
            print(f"{name} {lo:#x}..{hi:#x}: {msg}")
            ok &= same or not critical
    print("RESULT:", "OK" if ok else "FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
