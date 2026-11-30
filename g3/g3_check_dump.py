#!/usr/bin/env python3
"""
g3_check_dump.py - checks a flash dump (CH341A) after flashing.

    python g3_check_dump.py <dump.bin> <bin_resource_mod.bin> [<reference_dump.bin>]

Checks:
  - size is 1 MB;
  - flash[0x25000 : 0x25000+len] == the flashed .bin;
  - what lies between the end of the image and 0xF4000 (FF or leftovers);
  - with a reference dump: bootloader (0x0..0x25000) identical, and preset area
    (0xF4000..end) identical or not (presets change if the user saves patches).
"""
import hashlib
import sys
from pathlib import Path

IMG, PRESETS, SIZE = 0x25000, 0xF4000, 0x100000


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    d = Path(sys.argv[1]).read_bytes()
    b = Path(sys.argv[2]).read_bytes()
    ok = True
    print(f"dump: {len(d)} B, SHA-256 {hashlib.sha256(d).hexdigest()}")
    if len(d) != SIZE:
        print("ERROR: the dump is not 1 MB")
        sys.exit(1)
    end = IMG + len(b)
    if d[IMG:end] == b:
        print(f"OK: flashed image identical at {IMG:#x}..{end:#x}")
    else:
        dif = [i for i in range(len(b)) if d[IMG + i] != b[i]]
        print(f"ERROR: {len(dif)} bytes differ in the image (first one at flash {IMG + dif[0]:#x})")
        ok = False
    rest = d[end:PRESETS]
    nff = sum(1 for x in rest if x != 0xFF)
    print(f"{end:#x}..{PRESETS:#x}: {len(rest)} B, {nff} bytes other than FF")
    if len(sys.argv) > 3:
        r = Path(sys.argv[3]).read_bytes()
        print("bootloader 0x0..0x25000:", "identical" if d[:IMG] == r[:IMG] else "DIFFERENT (ERROR)")
        ok &= d[:IMG] == r[:IMG]
        print("presets 0xF4000..end:", "identical" if d[PRESETS:] == r[PRESETS:]
              else "different (normal if patches were saved; check on the pedal)")
    print("RESULT:", "OK" if ok else "FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
