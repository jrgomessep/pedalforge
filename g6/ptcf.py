"""Zoom G6 patch (PTCF, the .zptc format): read, change and write back. No USB code here.

Layout and field widths: emapasq/zoom-g6-control (MIT, see THIRD_PARTY.md), checked there on firmware
2.00. Every byte this module does not know is kept as it came."""
import copy
import struct
from dataclasses import dataclass

ENTRY = 24                        # bytes per block in EDTB
MAX_BLOCKS = 9
NAME_AT, NAME_LEN, IDS_AT = 0x1A, 10, 0x24
EMPTY, SECOND_HALF = 0, 1         # ids: free block; second block of an effect that takes two
WIDTHS = (12,) * 5 + (8,) * 12    # the bits of each parameter, from bit 30
ID_MASK = (1 << 29) - 1
TEXTS = (b"TXJ1", b"TXE1")         # what the patch is for, in Japanese and English: in 101 of the 240 factory patches
TAGS = (b"TXJ1", b"TXE1", b"EDTB", b"PRM2")


class PatchError(ValueError):
    pass


@dataclass
class Block:
    raw: bytes                    # the 24-byte EDTB entry

    @property
    def _n(self):
        return int.from_bytes(self.raw, "little")

    def _set(self, shift, width, value):
        if not 0 <= value < 1 << width:
            raise PatchError(f"value {value} does not fit in {width} bits")
        n = self._n & ~(((1 << width) - 1) << shift) | value << shift
        self.raw = n.to_bytes(ENTRY, "little")

    @property
    def on(self):
        return bool(self._n & 1)

    @on.setter
    def on(self, value):
        self._set(0, 1, int(bool(value)))

    @property
    def effect(self):
        return self._n >> 1 & ID_MASK

    def param(self, i):
        """Raw value of parameter i (0 = the first knob)."""
        return self._n >> 30 + sum(WIDTHS[:i]) & (1 << WIDTHS[i]) - 1

    def set_param(self, i, value):
        self._set(30 + sum(WIDTHS[:i]), WIDTHS[i], value)

    @classmethod
    def new(cls, effect, params=(), on=True):
        b = cls(bytes(ENTRY))
        b._set(0, 1, int(on))
        b._set(1, 29, effect)
        for i, v in enumerate(params):
            b.set_param(i, v)
        return b


class Patch:
    def __init__(self, data):
        """data: a PTCF block; what comes after its declared size (the pedal's padding) is dropped."""
        if data[:4] != b"PTCF" or len(data) < IDS_AT:
            raise PatchError("not a PTCF patch")
        size, = struct.unpack_from("<I", data, 4)
        n, = struct.unpack_from("<I", data, 0x0C)
        if not IDS_AT < size <= len(data) or not 0 <= n <= MAX_BLOCKS:
            raise PatchError(f"bad PTCF header (size {size} of {len(data)}, {n} blocks)")
        data = bytes(data[:size])
        self._head = data[:NAME_AT]
        self._name = data[NAME_AT:IDS_AT]
        ids = struct.unpack_from(f"<{n}I", data, IDS_AT)
        at, self._parts = IDS_AT + 4 * n, {}
        for tag in TAGS:
            if data[at:at + 4] != tag:
                raise PatchError(f"{tag.decode()} not found at {at:#x}")
            length, = struct.unpack_from("<I", data, at + 4)
            if at + 8 + length > size:
                raise PatchError(f"{tag.decode()} goes past the end")
            self._parts[tag] = data[at + 8:at + 8 + length]
            at += 8 + length
        self._tail = data[at:]
        table = self._parts[b"EDTB"]
        if len(table) != ENTRY * n:
            raise PatchError(f"EDTB has {len(table)} bytes for {n} blocks")
        self.blocks = [Block(table[k:k + ENTRY]) for k in range(0, len(table), ENTRY)]
        if [b.effect for b in self.blocks] != [i & ID_MASK for i in ids]:
            raise PatchError("the chain list and EDTB do not have the same effects")

    @classmethod
    def empty(cls):
        """What a new G6 has in a slot never used."""
        p = cls.__new__(cls)
        p._head = b"PTCF" + bytes(4) + b"\2\0\0\0" + bytes(5) + b"\x10" + bytes(8)
        p._name, p._tail = b"Empty".ljust(NAME_LEN), b""
        p._parts = {b"TXJ1": b"", b"TXE1": b"", b"PRM2": bytes(9) + b"\x80\x0c\x42\x86" + bytes(15) + b"\xf0\xff\x0f\0"}
        p.blocks = [Block.new(EMPTY) for _ in range(7)]
        return p

    @property
    def name(self):
        return self._name.decode("ascii", "replace").rstrip(" \0")

    @name.setter
    def name(self, text):
        self._name = text.encode("ascii", "replace")[:NAME_LEN].ljust(NAME_LEN)

    @property
    def texts(self):
        return tuple(self._parts[tag] for tag in TEXTS)

    @texts.setter
    def texts(self, values):
        self._parts = {**self._parts, **dict(zip(TEXTS, values, strict=True))}

    def bare(self):
        """to_bytes() without the texts: the pedal leaves them out of the patch being played (seen on a real G6)."""
        p = copy.copy(self)
        p.texts = b"", b""
        return p.to_bytes()

    def to_bytes(self):
        n = len(self.blocks)
        if n > MAX_BLOCKS:
            raise PatchError(f"{n} blocks: the G6 takes {MAX_BLOCKS}")
        parts = {**self._parts, b"EDTB": b"".join(b.raw for b in self.blocks)}
        body = self._name + struct.pack(f"<{n}I", *(b.effect for b in self.blocks))
        body += b"".join(tag + struct.pack("<I", len(parts[tag])) + parts[tag] for tag in TAGS) + self._tail
        head = bytearray(self._head)
        struct.pack_into("<I", head, 4, len(head) + len(body))
        struct.pack_into("<I", head, 0x0C, n)
        return bytes(head) + body
