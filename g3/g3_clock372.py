"""
g3_clock372.py - the G3's "unlocked processing": its DSP at 372 MHz (the G5's clock) instead of 300.

The G3's DSP is a TMS320C6745BPTP3, speed grade 3 = 375 MHz in TI's datasheet (SPRS377F), the
same part the G5 runs at ~372 MHz. Zoom's firmware 2.10 sets 300 MHz. An image with this mode:

  * the boot hook clock372/pll372.bin (source pll372.asm): PREDIV /2, PLLM x31 = 372 MHz, SDRAM
    at 124 MHz from SYSCLK5 with the G5's refresh; called from c_int00 instead of 0xC0063900;
  * the peripherals clocked by SYSCLK2 (CPU / 2, now 186 MHz): UART2 (the link with the subsystem,
    125,000 baud; without this the G3 shows "Subsystem is writing" at every boot) and SPI0;
  * the firmware's 300,000,000 constant (cinit) -> 372,000,000;
  * the DSP admission limit (sum of the 6 slots' costs) 210 -> 260 (210 x 372 / 300 = 260.4).

Checked on a G3 (07/12/2026): NAM 90sDualRec + 5 IRs at 372 MHz, budget 8,435 cycles/sample
(= the G5), boot, buttons, display, sound and IRs fine; chains of 236.55, 248.85, 259.57 and NAM +
HW STACK (255.56) played clean, a third 89.43 amp (268.29) was refused.

Where the hook goes (it is position independent, any 32-byte aligned address):
  * a new AIS section at HOOK_SECTION when the image has room for it in flash (SECTION_COST B);
  * in a NAM image whose section fills the flash (5 IRs), after the cabinets at the end of the
    Bomber code area (the NAM's own; the Bomber's original code there is dead).
"""
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOOK = (HERE / "clock372" / "pll372.bin").read_bytes()
HOOK_SECTION = 0xC0100000                 # FREE_RAM (g3_rebuild_image.py); room below 0xC0108000 for the padding
SECTION_COST = 12 + len(HOOK)             # SectionLoad header + the hook, in flash
BOMBER_AREA = (0xC002CB40, 0xC002D380)    # build_nam.WEIGHT_AREAS[-1]: weights, then cabinets, then free
LIMIT = 260.0
MHZ = 372
SYSCLK2 = 186_000_000

C_INT00_CALL = ((0xC006233C, 0x019C8028), (0xC0062340, 0x01E00368))   # MVK/MVKH of 0xC0063900


def _field(word, value):
    """A MVK/MVKH word with its 16-bit constant (bits 22:7) set to value."""
    return (word & ~(0xFFFF << 7)) | ((value & 0xFFFF) << 7)


def _word(addr, before, after, desc):
    return dict(addr=hex(addr), before=struct.pack("<I", before).hex(), after=struct.pack("<I", after).hex(), desc=desc)


def changes(mem, hook_addr, limit=LIMIT):
    """Patches for g3_rebuild_image.py --changes: c_int00 -> hook, SYSCLK2 peripherals, cinit, DSP limit.
    mem: the original 2.10 firmware (every 'before' is checked here and again by the builder)."""
    if hook_addr % 32:
        raise ValueError("the hook must be 32-byte aligned")
    fhi = struct.unpack("<I", struct.pack("<f", limit))[0]
    if fhi & 0xFFFF:
        raise ValueError("the limit must fit a MVKH (e.g. 252, 256, 260)")
    want = [  # (addr, original word, new 16-bit constant or None for a data word, new data, desc)
        (C_INT00_CALL[0][0], C_INT00_CALL[0][1], hook_addr & 0xFFFF, None, "c_int00: MVK 0x3900 -> the 372 MHz hook"),
        (C_INT00_CALL[1][0], C_INT00_CALL[1][1], hook_addr >> 16, None, "c_int00: MVKH 0xC006 -> the 372 MHz hook"),
        (0xC00590D8, 0x0268C028, SYSCLK2 & 0xFFFF, None, "UART2 (subsystem): clock 150 M -> 186 M (MVK)"),
        (0xC00590E0, 0x02047868, SYSCLK2 >> 16, None, "UART2 (subsystem): clock 150 M -> 186 M (MVKH)"),
        (0xC005E038, 0x004A842A, 0xB908, None, "SPI0: SPIFMT0 prescale 149 -> 185 (1 MHz)"),
        (0xC005E050, 0x0001042A, 0x0308, None, "SPI0: SPIFMT1 prescale 2 -> 3 (46.5 MHz; max. 50)"),
        (0xC00D0A44, 300_000_000, None, MHZ * 1_000_000, "cinit: CPU clock 300,000,000 -> 372,000,000"),
        (0xC0022B28, 0x0221A96A, fhi >> 16, None, f"DSP admission limit 210 -> {limit:g}"),
    ]
    out = []
    for addr, old, const, data, desc in want:
        cur = struct.unpack("<I", mem.raw(addr, 4))[0]
        if cur != old:
            raise ValueError(f"{addr:#x}: {cur:#010x}, expected {old:#010x} (not firmware 2.10?)")
        out.append(_word(addr, old, data if const is None else _field(old, const), desc))
    return out


def hook_change(mem, addr):
    """The hook written in place at addr (for the Bomber area of a NAM image)."""
    return dict(addr=hex(addr), before=mem.raw(addr, len(HOOK)).hex(), after=HOOK.hex(),
                desc=f"372 MHz boot hook ({len(HOOK)} B) at the end of the Bomber code area")


def bomber_tail(alts):
    """32-byte aligned address after the last patch in the Bomber code area where the hook fits,
    or None. alts: the NAM image's patches (build_nam.assemble)."""
    lo, hi = BOMBER_AREA
    ends = [int(a["addr"], 16) + len(bytes.fromhex(a["after"])) for a in alts
            if lo <= int(a["addr"], 16) < hi]
    if not ends:
        return None
    at = (max(ends) + 31) // 32 * 32
    return at if at + len(HOOK) <= hi else None


def plan(mem, flash_free, nam_alts=None, limit=LIMIT):
    """(extra patches, extra new sections [(addr, bytes)]) for an image with flash_free bytes left
    before its flash limit. nam_alts: the patches of a NAM image (lets the hook go in the Bomber
    area when the flash is full). Raises ValueError when there is no room."""
    if flash_free >= SECTION_COST:
        return changes(mem, HOOK_SECTION, limit), [(HOOK_SECTION, HOOK)]
    at = bomber_tail(nam_alts) if nam_alts else None
    if at is None:
        raise ValueError(f"no room for the 372 MHz hook ({SECTION_COST} B): use one IR less")
    return changes(mem, at, limit) + [hook_change(mem, at)], []
