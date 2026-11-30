#!/usr/bin/env python3
"""
build_ch341a_image.py - builds a full flash image (for a CH341A) with the ORIGINAL Zoom firmware,
from your own flash dump and the official updater.

    python build_ch341a_image.py <your_dump.bin> --updater <official updater.exe> [-o out.bin]

Use it when the dump you have was taken AFTER flashing a modified image (or is otherwise
not the original state) and the pedal no longer recovers through update mode.

What it does:
  - recognizes the pedal from the official updater (SHA-256) and checks the dump size
    (G3: 1 MB, G5: 2 MB);
  - checks the dump's bootloader (0x0..0x25000) against the known one: it is the part
    that only exists in the pedal, and it must be intact;
  - writes the original firmware (the updater's "BIN" resource) at 0x25000 and FF from
    its end up to the factory presets (removes any leftover of a bigger modified image);
  - keeps the bootloader, the factory presets and the patch banks from YOUR dump.

Nothing from Zoom is distributed here: the firmware comes from the updater you download,
the bootloader and the patches from your own pedal.
"""
import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "loader"))
import pedals  # noqa: E402

BOOT = 0x25000                                 # bootloader: 0x0..0x25000 (version text at 0x24FFC)
SIZE = {"g3": 0x100000, "g5": 0x200000}     # EN25Q80A 1 MB / FM25Q16A 2 MB
# bootloader SHA-256 of the units dumped for this project (G3 bootloader "1.02", G5 "1.00")
BOOT_SHA = {
    "g3": "4a6c35214bda5cabd022407e49c563bc54dddaed00df1f4f150fa830f9f77f9f",
    "g5": "aa4d35b6c1a2599f81601fca56813883af9deb342e8478a53251086154cb4a69",
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def updater_bin(exe):
    import pefile
    pe = pefile.PE(data=exe)
    for entry in pe.DIRECTORY_ENTRY_RESOURCE.entries:
        if entry.name and entry.name.decode() == "BIN":
            r = entry.directory.entries[0].directory.entries[0].data.struct
            off = pe.get_offset_from_rva(r.OffsetToData)
            return exe[off:off + r.Size]
    raise ValueError("the updater has no BIN resource")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dump", type=Path, help="the dump of YOUR flash (CH341A)")
    ap.add_argument("--updater", type=Path, required=True, help="official Zoom updater (G3 2.10 or G5 1.20)")
    ap.add_argument("-o", "--output", type=Path, help="generated image (default: <dump>_original_ch341a.bin)")
    ap.add_argument("--accept-bootloader", action="store_true",
                    help="goes on even with a bootloader different from the known one (another version)")
    a = ap.parse_args()

    exe = a.updater.read_bytes()
    pedal = pedals.by_updater(exe)
    if pedal is None:
        sys.exit(f"ERROR: not a supported official updater (SHA-256). Supported:\n{pedals.updater_names()}")
    fw = updater_bin(exe)
    if sha(fw) != pedal.bin_sha:
        sys.exit("ERROR: the updater's BIN resource does not match")

    d = bytearray(a.dump.read_bytes())
    size = SIZE[pedal.id]
    print(f"pedal: {pedal.title_text}; dump: {len(d):,} B, SHA-256 {sha(d)}")
    if len(d) != size:
        sys.exit(f"ERROR: a {pedal.name} dump has {size:,} B. This dump is from another pedal, "
                 f"or it was read with the wrong chip.")

    boot = bytes(d[:BOOT])
    if set(boot) <= {0x00} or set(boot) <= {0xFF}:
        sys.exit("ERROR: the dump's bootloader is empty. Without it the pedal does not boot, and this script "
                 "cannot rebuild it (it only exists in the pedal's flash).")
    version = boot[-4:].decode("ascii", "replace")
    if sha(boot) == BOOT_SHA[pedal.id]:
        print(f"OK: bootloader {version} same as the known one")
    elif a.accept_bootloader:
        print(f"WARNING: bootloader {version} differs from the known one; going on (--accept-bootloader)")
    else:
        sys.exit(f"ERROR: the dump's bootloader (version '{version}') differs from the known one.\n"
                 f"It may be another bootloader version (normal) or a bad read: read the chip "
                 f"again 3 or 4 times and compare. If the reads match, run again with --accept-bootloader.")

    seg_start, end = pedal.flash_image, pedal.flash_image + len(fw)
    d[seg_start:end] = fw
    d[end:pedal.flash_presets] = b"\xff" * (pedal.flash_presets - end)

    out = a.output or a.dump.with_name(a.dump.stem + "_original_ch341a.bin")
    if out.resolve() == a.dump.resolve():
        sys.exit("ERROR: the output cannot overwrite the dump")
    out.write_bytes(d)
    print(f"original firmware {pedal.firmware} at {seg_start:#x}..{end:#x}; FF up to {pedal.flash_presets:#x}; "
          f"presets and patches of your dump kept")
    print(f"built: {out}\n  {len(d):,} B, SHA-256 {sha(d)}")
    print("Write it with Erase -> Write -> Verify in the CH341A program (see recovery/README).")


if __name__ == "__main__":
    main()
