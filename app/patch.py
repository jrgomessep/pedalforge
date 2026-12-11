"""G3/G5 patch dump and the editor's SysEx messages (midi/PROTOCOL.md; G5: g5/docs/g5_midi_1.20.md)."""
from dataclasses import dataclass, field

DUMP_CMD = 0x28


@dataclass(frozen=True)
class Spec:
    """What changes between the pedals. G3: checked on the pedal. G5: read from firmware 1.20 and its
    factory patches (06/12/2026), NOT checked on a G5 yet."""
    pedal: str
    slots: int                    # effect slots in a patch
    knobs: int                    # knobs per slot (MIDI params 2..knobs+1)
    size: int                     # unpacked patch bytes
    level_at: int
    level_mask: int               # the level's bits in its byte (the G5 uses bit 7 for something else)
    name_at: int
    patches: int
    bank: int                     # patches per bank: Bank Select = n // bank, Program Change = n % bank


G3 = Spec("g3", slots=6, knobs=8, size=91, level_at=72, level_mask=0xFF, name_at=80, patches=100, bank=100)
G5 = Spec("g5", slots=9, knobs=9, size=138, level_at=108, level_mask=0x7F, name_at=127, patches=297, bank=3)
G5_MODELS = (0x55, 0x56, 0x5B)    # the G5 updater's model IDs (loader/zoom_usb.MODELS)
SPECS = {"g3": G3, "g5": G5}


def spec_of(model):
    return G5 if model in G5_MODELS else G3


DUMP_SIZE = G3.size               # the G3's, for older callers
SLOTS = G3.slots
MAX_SLOTS = max(s.slots for s in SPECS.values())


def unpack7(data):
    out = bytearray()
    for i in range(0, len(data), 8):
        hi, grp = data[i], data[i + 1:i + 8]
        out += bytes(b | (0x80 if hi >> (6 - j) & 1 else 0) for j, b in enumerate(grp))
    return bytes(out)


def pack7(data):
    """Inverse of unpack7: groups of 7 bytes, each after a byte with their high bits (bit 6 = 1st)."""
    out = bytearray()
    for i in range(0, len(data), 7):
        grp = data[i:i + 7]
        out.append(sum(1 << (6 - j) for j, b in enumerate(grp) if b & 0x80))
        out += bytes(b & 0x7F for b in grp)
    return bytes(out)


NAME_LEN = 10
LEVEL_MAX = 120                   # patch level 0..120 (G3 firmware table, PROTOCOL.md 2.11; taken as the same on the G5)
LEVEL_PARAM = 2                   # 31 <slot> 02: the patch level, in the slot after the effects


def level_slot(spec):
    """The 31 message's slot for the patch settings: 6 on the G3, 9 on the G5 (right after the effects)."""
    return spec.slots


def label(n, pedal="g3"):
    """Patch number as the pedal's display shows it (from the firmware): G3 A0..J9 (bank letter =
    n // 10, digit = n % 10; G3 2.10 0xC000E814); G5 01-1, 01-2, 01-3, 02-1... (banks of 3; the screen
    says BANK01-1; G5 1.20 0xC000E7B4). -1 or None: "--"."""
    if n is None or n < 0:
        return "--"
    if pedal == "g5":
        return f"{n // 3 + 1:02d}-{n % 3 + 1}"
    return f"{'ABCDEFGHIJ'[n // 10]}{n % 10}" if n < 100 else str(n)
NAME_CHARS = " !#$%&'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[]^_`abcdefghijklmnopqrstuvwxyz{|}~"


@dataclass
class Slot:
    on: bool
    effect: int
    knobs: list                       # 8 raw values (MIDI params 2..9)


@dataclass
class Patch:
    slots: list = field(default_factory=list)
    level: int = 100
    name: str = ""
    raw: bytes = b""                  # the unpacked dump, for the bytes we do not know yet
    spec: Spec = G3

    @classmethod
    def from_dump(cls, msg):
        """Patch from the pedal's answer F0 52 00 <model> 28 <packed> F7 (the model gives the layout)."""
        sp = spec_of(msg[3])
        data = unpack7(msg[5:-1])
        if len(data) < sp.size:
            raise ValueError(f"patch dump too short ({len(data)} bytes)")
        data = data[:sp.size]
        slots = []
        for k in range(sp.slots):
            blk = data[12 * k:12 * k + 12]
            b = int.from_bytes(blk, "little")
            knobs = [(b >> 9) & 0x1FFF, (b >> 22) & 0x1FFF, (b >> 35) & 0x1FFF, *blk[6:3 + sp.knobs]]
            slots.append(Slot(bool(b & 1), (b >> 1) & 0xFF, knobs))
        name = data[sp.name_at:sp.name_at + NAME_LEN].decode("ascii", "replace").rstrip(" \x00")   # never-used G5 patches: zeros
        return cls(slots, data[sp.level_at] & sp.level_mask, name, bytes(data), sp)

    def to_bytes(self):
        """The unpacked dump with this patch's slots, level and name (unknown bytes kept)."""
        data = bytearray(self.raw)
        for k, s in enumerate(self.slots):
            blk = bytearray(data[12 * k:12 * k + 12])
            b = int.from_bytes(blk, "little")
            b &= ~((1 << 48) - 1)                                     # bits 0..47: on, effect, knobs 1-3
            b |= int(s.on) | (s.effect & 0xFF) << 1
            for j, shift in enumerate((9, 22, 35)):
                b |= (s.knobs[j] & 0x1FFF) << shift
            blk = bytearray(b.to_bytes(12, "little"))
            blk[6:3 + self.spec.knobs] = bytes(v & 0xFF for v in s.knobs[3:self.spec.knobs])
            data[12 * k:12 * k + 12] = blk
        sp = self.spec
        data[sp.level_at] = (data[sp.level_at] & ~sp.level_mask & 0xFF) | (self.level & sp.level_mask)
        data[sp.name_at:sp.name_at + NAME_LEN] = self.name.encode("ascii", "replace")[:NAME_LEN].ljust(NAME_LEN)
        return bytes(data)

    def same_content(self, other):
        """Same slots, level and name. Bytes 73..79 are left out: the pedal rewrites some of them
        when a patch is stored (78-79 stay with the patch number, seen on a G3 on 05/12/2026)."""
        a, b = self.to_bytes(), other.to_bytes()
        if self.spec is G5:               # bytes 109..126 not known yet: compared whole, but for slot 9's
            on = 12 * 8                   # on/off: a never-used patch has it on in memory, off once loaded
            return a[:on] + bytes([a[on] | 1]) + a[on + 1:] == b[:on] + bytes([b[on] | 1]) + b[on + 1:]
        return a[:73] == b[:73] and a[80:90] == b[80:90]

    def to_message(self, model):
        """F0 52 00 <model> 28 ... F7: sent to the pedal it replaces the patch being edited
        (slots and name; checked on a G3, 05/12/2026). Nothing is stored until store()."""
        return bytes([0xF0, 0x52, 0x00, model, DUMP_CMD]) + pack7(self.to_bytes()) + bytes([0xF7])


MEMORY_REQ, MEMORY_DATA = 0x09, 0x08


def memory_address(model, n):
    """The 3 bytes that name patch n in 08/09: bank (2x7 bits, high first) and position. G3: 00 00 n;
    G5: bank n // 3, position n % 3 (1.20 0xC00137B8)."""
    bank, pos = divmod(n, spec_of(model).bank)
    return bank >> 7 & 0x7F, bank & 0x7F, pos & 0x7F


def memory_number(model, a, b, c):
    return ((a << 7) | b) * spec_of(model).bank + c


def memory_request(model, n):
    """Asks for patch n as stored in memory (does not change the patch on the pedal)."""
    return zoom(model, MEMORY_REQ, *memory_address(model, n))


def select(model, n):
    """The short messages that select patch n: Bank Select MSB/LSB and Program Change.
    G3: bank 0, program n. G5: bank n // 3, program n % 3 (1.20 0xC00139E4)."""
    bank, prog = divmod(n, spec_of(model).bank)
    return [(0xB0, 0x00, bank >> 7 & 0x7F), (0xB0, 0x20, bank & 0x7F), (0xC0, prog & 0x7F)]


def memory_write(model, n, p):
    """Writes p straight to patch n in memory (the pedal answers status 00 00; it does not change the
    patch being edited). Checked on a G3, 05/12/2026: written, read back and restored byte for byte."""
    import zlib
    data = p.to_bytes()
    check = zlib.crc32(data) ^ 0xFFFFFFFF
    return (bytes([0xF0, 0x52, 0x00, model, MEMORY_DATA, *memory_address(model, n), len(data) & 0x7F, len(data) >> 7])
            + pack7(data) + bytes((check >> (7 * i)) & 0x7F for i in range(5)) + bytes([0xF7]))


def parse_memory(msg, model):
    """(n, Patch) from F0 52 00 <model> 08 <address, 3 bytes> <size, 2x7 bits> <packed data> <~crc32,
    5x7 bits> F7, or None if it is not one or the checksum is wrong (format checked on a G3, 05/12/2026)."""
    import zlib
    if len(msg) < 20 or msg[:4] != bytes([0xF0, 0x52, 0x00, model]) or msg[4] != MEMORY_DATA:
        return None
    size = msg[8] | msg[9] << 7
    npacked = size + (size + 6) // 7
    data = unpack7(msg[10:10 + npacked])[:size]
    tail = msg[10 + npacked:-1]
    check = sum(b << (7 * i) for i, b in enumerate(tail))
    if len(data) < spec_of(model).size or check != zlib.crc32(data) ^ 0xFFFFFFFF:
        return None
    dump = bytes([0xF0, 0x52, 0x00, model, DUMP_CMD]) + pack7(data) + bytes([0xF7])
    return memory_number(model, *msg[5:8]), Patch.from_dump(dump)


def read_syx(data, model):
    """Patches in a .syx file: [(n, Patch)], n = the patch number for 08 messages (a backup of
    the memory) or None for 28 dumps (one patch, no number). Messages for other pedals or that
    fail the checksum are counted in the second value."""
    out, other = [], 0
    i = 0
    while (i := data.find(0xF0, i)) >= 0:
        j = data.find(0xF7, i)
        if j < 0:
            break
        msg = bytes(data[i:j + 1])
        i = j + 1
        if len(msg) < 20 or msg[1:3] != b"\x52\x00":
            continue
        if msg[3] != model:
            other += 1
            continue
        if msg[4] == MEMORY_DATA:
            got = parse_memory(msg, model)
            if got is None:
                other += 1
            else:
                out.append(got)
        elif msg[4] == DUMP_CMD:
            try:
                out.append((None, Patch.from_dump(msg)))
            except ValueError:
                other += 1
    return out, other


def is_dump(msg, model):
    return len(msg) > 6 and msg[:4] == bytes([0xF0, 0x52, 0x00, model]) and msg[4] == DUMP_CMD


def zoom(model, *body):
    return bytes([0xF0, 0x52, 0x00, model, *body, 0xF7])


def editor_mode(model, on):
    return zoom(model, 0x50 if on else 0x51)


def request_dump(model):
    return zoom(model, 0x29)


# 31 messages that freeze a G5 (firmware 1.20): the pedal stops answering and has to be turned off
# and on again (each one tried with value 1 on 07/12/2026, g5/docs/g5_midi_1.20.md).
G5_FORBIDDEN_PARAMS = {(9, 11), (10, 11)}


def param_allowed(model, slot, p):
    return not (spec_of(model) is G5 and (slot, p) in G5_FORBIDDEN_PARAMS)


def param(model, slot, p, value):
    if not param_allowed(model, slot, p):
        raise ValueError(f"31 slot {slot} param {p} freezes the G5: not sent")
    value = max(0, int(value))
    return zoom(model, 0x31, slot, p, value & 0x7F, (value >> 7) & 0x7F)


def store(model, n):
    """G3 only. The G5 takes 32 01 <bank >> 7> <bank & 7F> <pos> 00 00 00 00 00 (checked on 07/12/2026), but
    answers only after ~2.6 s of flash writing, so the app writes G5 patches with 08 instead."""
    return zoom(model, 0x32, 0x01, 0x00, 0x00, n & 0x7F, 0x00, 0x00, 0x00, 0x00, 0x00)


def parse_param(msg, model):
    """(slot, param, value) of a 31 message from the pedal, or None."""
    if len(msg) == 10 and msg[:4] == bytes([0xF0, 0x52, 0x00, model]) and msg[4] == 0x31:
        return msg[5], msg[6], msg[7] | (msg[8] << 7)
    return None
