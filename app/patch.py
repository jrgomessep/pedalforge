"""G3 patch dump and the editor's SysEx messages (midi/PROTOCOL.md)."""
from dataclasses import dataclass, field

DUMP_CMD = 0x28
DUMP_SIZE = 91
SLOTS = 6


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

    @classmethod
    def from_dump(cls, msg):
        """Patch from the pedal's answer F0 52 00 <model> 28 <packed> F7."""
        data = unpack7(msg[5:-1])
        if len(data) < DUMP_SIZE:
            raise ValueError(f"patch dump too short ({len(data)} bytes)")
        slots = []
        for k in range(SLOTS):
            blk = data[12 * k:12 * k + 12]
            b = int.from_bytes(blk, "little")
            knobs = [(b >> 9) & 0x1FFF, (b >> 22) & 0x1FFF, (b >> 35) & 0x1FFF, *blk[6:11]]
            slots.append(Slot(bool(b & 1), (b >> 1) & 0xFF, knobs))
        name = data[80:90].decode("ascii", "replace").rstrip()
        return cls(slots, data[72], name, bytes(data))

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
            blk[6:11] = bytes(v & 0xFF for v in s.knobs[3:8])
            data[12 * k:12 * k + 12] = blk
        data[72] = self.level & 0xFF
        data[80:90] = self.name.encode("ascii", "replace")[:NAME_LEN].ljust(NAME_LEN)
        return bytes(data)

    def same_content(self, other):
        """Same slots, level and name. Bytes 73..79 are left out: the pedal rewrites some of them
        when a patch is stored (78-79 stay with the patch number, seen on a G3 on 05/12/2026)."""
        a, b = self.to_bytes(), other.to_bytes()
        return a[:73] == b[:73] and a[80:90] == b[80:90]

    def to_message(self, model):
        """F0 52 00 <model> 28 ... F7: sent to the pedal it replaces the patch being edited
        (slots and name; checked on a G3, 05/12/2026). Nothing is stored until store()."""
        return bytes([0xF0, 0x52, 0x00, model, DUMP_CMD]) + pack7(self.to_bytes()) + bytes([0xF7])


MEMORY_REQ, MEMORY_DATA = 0x09, 0x08


def memory_request(model, n):
    """Asks for patch n as stored in memory (does not change the patch on the pedal)."""
    return zoom(model, MEMORY_REQ, 0x00, 0x00, n & 0x7F)


def memory_write(model, n, p):
    """Writes p straight to patch n in memory (the pedal answers status 00 00; it does not change the
    patch being edited). Checked on a G3, 05/12/2026: written, read back and restored byte for byte."""
    import zlib
    data = p.to_bytes()
    check = zlib.crc32(data) ^ 0xFFFFFFFF
    return (bytes([0xF0, 0x52, 0x00, model, MEMORY_DATA, 0x00, 0x00, n & 0x7F, len(data) & 0x7F, len(data) >> 7])
            + pack7(data) + bytes((check >> (7 * i)) & 0x7F for i in range(5)) + bytes([0xF7]))


def parse_memory(msg, model):
    """(n, Patch) from F0 52 00 <model> 08 00 00 <n> 5B 00 <packed 91 bytes> <~crc32, 5x7 bits> F7,
    or None if it is not one or the checksum is wrong (format checked on a G3, 05/12/2026)."""
    import zlib
    if len(msg) < 20 or msg[:4] != bytes([0xF0, 0x52, 0x00, model]) or msg[4] != MEMORY_DATA:
        return None
    size = msg[8] | msg[9] << 7
    npacked = size + (size + 6) // 7
    data = unpack7(msg[10:10 + npacked])[:size]
    tail = msg[10 + npacked:-1]
    check = sum(b << (7 * i) for i, b in enumerate(tail))
    if len(data) < DUMP_SIZE or check != zlib.crc32(data) ^ 0xFFFFFFFF:
        return None
    dump = bytes([0xF0, 0x52, 0x00, model, DUMP_CMD]) + pack7(data) + bytes([0xF7])
    return msg[7], Patch.from_dump(dump)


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


def param(model, slot, p, value):
    value = max(0, int(value))
    return zoom(model, 0x31, slot, p, value & 0x7F, (value >> 7) & 0x7F)


def store(model, n):
    return zoom(model, 0x32, 0x01, 0x00, 0x00, n & 0x7F, 0x00, 0x00, 0x00, 0x00, 0x00)


def parse_param(msg, model):
    """(slot, param, value) of a 31 message from the pedal, or None."""
    if len(msg) == 10 and msg[:4] == bytes([0xF0, 0x52, 0x00, model]) and msg[4] == 0x31:
        return msg[5], msg[6], msg[7] | (msg[8] << 7)
    return None
