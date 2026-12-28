"""Zoom G6 effect file (.ZD2): read, build and check. No USB code here.

The container and the DSP interface were checked on the 184 stock effects of the G6 (firmware 2.00); the
format notes of zoom-zt2 and stomphacks (MIT, see THIRD_PARTY.md) were the starting point."""
import struct
import zlib
from dataclasses import dataclass, field

HEADER, TRAILER = 0x80, 16
G6 = 0x04                          # target bit the G6 loader asks for (ARM code at 0xC0AD6224)
MAX_LOAD = 400                     # the unit is not percent: 13.9 is 4% on the pedal (Comp), stock goes up to 118
MAX_FILE = 0x28000                 # bigger files are refused by the same routine
SECTIONS = (b"ICON", b"TXJ1", b"TXE1", b"INFO", b"DATA", b"PRMJ", b"PRME")
ICON_W, ICON_H = 24, 30
TEXT_AT, CONST_AT = 0, 0x80000000  # link addresses of the stock code and tables
RELOCS = {1: "ABS32", 9: "ABS_L16", 10: "ABS_H16"}     # the only types in stock effects
ENTRY = 0x38                       # one row of the parameter table


class Zd2Error(ValueError):
    pass


def crc(data):
    """Checksum kept at 8: everything after it, without the 16-byte trailer.

    6 of the 184 stock files carry another value, so the pedal probably does not check it."""
    return zlib.crc32(data[12:-TRAILER]) ^ 0xFFFFFFFF


@dataclass
class Zd2:
    header: bytes                  # the first 0x80 bytes
    parts: dict = field(default_factory=dict)
    trailer: bytes = bytes(TRAILER)

    @classmethod
    def parse(cls, data):
        data = bytes(data)
        if data[:4] != b"ZDLF" or len(data) < HEADER + TRAILER:
            raise Zd2Error("not a ZD2 file")
        if struct.unpack_from("<I", data, 8)[0] != crc(data):
            raise Zd2Error("the checksum does not match")
        at, end, parts = HEADER, len(data) - TRAILER, {}
        while at < end:
            tag, size = data[at:at + 4], int.from_bytes(data[at + 4:at + 8], "little")
            if tag not in SECTIONS or tag in parts or at + 8 + size > end:
                raise Zd2Error(f"bad section {tag!r} at {at:#x}")
            parts[tag] = data[at + 8:at + 8 + size]
            at += 8 + size
        return cls(data[:HEADER], parts, data[end:])

    def to_bytes(self):
        out = bytearray(self.header)
        for tag, body in self.parts.items():
            out += tag + struct.pack("<I", len(body)) + body
        out += self.trailer
        struct.pack_into("<I", out, 8, crc(bytes(out)))
        return bytes(out)

    @property
    def target(self):
        return struct.unpack_from("<I", self.header, 0x0C)[0]

    @property
    def id(self):
        return struct.unpack_from("<I", self.header, 0x60)[0]

    @property
    def name(self):
        return self.header[0x64:0x6F].split(b"\0")[0].decode("ascii", "replace")

    @property
    def load(self):
        return struct.unpack_from("<f", self.parts[b"INFO"], 16)[0]


def new(*, elf, effect_id, name, group, icon, text, load, params, colour=bytes(3), version="1.00",
        blocks=1):
    """A G6 effect. group is the name shown for the id's top byte ("SFX"); params is the PRME/PRMJ text."""
    if len(name) > 10 or len(group) > 10 or len(version) != 4:
        raise Zd2Error("name, group or version too long")
    h = bytearray(HEADER)
    struct.pack_into("<4sIII", h, 0, b"ZDLF", 0x78, 0, G6)
    h[0x10], h[0x18], h[0x58] = 1, 0x80, blocks          # blocks of the chain: 1, or 2 with more than 4 knobs
    h[0x59:0x5D] = version.encode("ascii")
    h[0x5F] = effect_id >> 24
    struct.pack_into("<I11s11s3s", h, 0x60, effect_id, name.encode("ascii"), group.encode("ascii"), colour)
    info = struct.pack("<I3s9sf", 0, group[:3].encode("ascii"), group.encode("ascii")[:8], load)
    return Zd2(bytes(h), dict(zip(SECTIONS, (icon, b" ", text.encode("ascii"), info, elf, params, params))))


def bitmap(rows):
    """1-bit BMP of the ICON section. rows: strings, '#' = lit pixel (white, as in the stock icons)."""
    if len(rows) != ICON_H or any(len(r) != ICON_W for r in rows):
        raise Zd2Error("the icon is 24 x 30")
    body = b"".join(int(r.replace("#", "0").replace(".", "1"), 2).to_bytes(3, "big") + b"\0" for r in reversed(rows))
    return (struct.pack("<2sIII", b"BM", 62 + len(body), 0, 62)
            + struct.pack("<IiiHHIIiiII", 40, ICON_W, ICON_H, 1, 1, 0, len(body), 2835, 2835, 0, 0)
            + bytes.fromhex("00000000ffffff00") + body)


def pages(rows):
    """The same picture as the DSP tables want it: 8-pixel-high rows of columns, top pixel = bit 0."""
    return bytes(sum((y + k < len(rows) and rows[y + k][x] == "#") << k for k in range(8))
                 for y in range(0, len(rows), 8) for x in range(len(rows[0])))


# ---- checks on the DSP code ----------------------------------------------------------------------------

@dataclass
class Elf:
    entry: int
    segments: list                 # (address, bytes, size in memory, flags)
    relocs: list                   # (address, type, value)
    undefined: list

    def read(self, address, size):
        for at, data, _, _ in self.segments:
            if at <= address and address + size <= at + len(data):
                return data[address - at:address - at + size]
        raise Zd2Error(f"{address:#x} is outside the effect")

    def holds(self, address):      # memory counts even when the file has no bytes for it (zeroed data)
        return any(at <= address < at + mem for at, _, mem, _ in self.segments)

    def word(self, address):
        return int.from_bytes(self.read(address, 4), "little")


def read_elf(e):
    if e[:7] != b"\x7fELF\1\1\1" or struct.unpack_from("<HH", e, 16) != (3, 0x8C):
        raise Zd2Error("DATA is not a C6000 shared object")
    entry, phoff, shoff = struct.unpack_from("<III", e, 24)
    phn, _, shn = struct.unpack_from("<HHH", e, 44)
    segs = []
    for k in range(phn):
        kind, off, va, _, size, mem, flags, _ = struct.unpack_from("<8I", e, phoff + 32 * k)
        if kind == 1:
            segs.append((va, e[off:off + size], mem, flags))
    sh = [struct.unpack_from("<10I", e, shoff + 40 * k) for k in range(shn)]
    dyn = next(s for s in sh if s[1] == 11)
    syms = [struct.unpack_from("<IIIBBH", e, dyn[4] + k) for k in range(0, dyn[5], 16)]
    text = sh[dyn[6]][4]

    def title(s):
        return e[text + s[0]:e.index(b"\0", text + s[0])].decode()
    relocs = []
    for s in sh:
        if s[1] == 4 and s[5]:
            for k in range(0, s[5], 12):
                at, info, add = struct.unpack_from("<IIi", e, s[4] + k)
                relocs.append((at, info & 0xFF, syms[info >> 8][1] + add & 0xFFFFFFFF))
    return Elf(entry, segs, relocs, [title(s) for s in syms if title(s) and s[5] == 0])


def check(data):
    """Raises if a file breaks a rule every stock G6 effect follows; returns the parsed (Zd2, Elf)."""
    z = Zd2.parse(data)
    if len(data) > MAX_FILE:
        raise Zd2Error(f"{len(data)} bytes: the G6 takes {MAX_FILE}")
    if not z.target & G6:
        raise Zd2Error(f"target {z.target:#x} is not for the G6")
    if z.header[0x58] > 4 or z.header[0x5F] != z.id >> 24:
        raise Zd2Error("bad header")
    if tuple(z.parts) != SECTIONS or len(z.parts[b"INFO"]) != 20 or not 0 <= z.load <= MAX_LOAD:
        raise Zd2Error("bad sections")
    e = read_elf(z.parts[b"DATA"])
    if e.undefined:
        raise Zd2Error(f"undefined symbols: {e.undefined}")
    if bad := {t for _, t, _ in e.relocs} - set(RELOCS):
        raise Zd2Error(f"relocation types {bad}")
    if [s[0] for s in e.segments[:2]] not in ([TEXT_AT, CONST_AT], [TEXT_AT, 0x7800], [TEXT_AT]):
        raise Zd2Error("unexpected memory map")
    e.read(e.entry, 4)
    for at, _, value in e.relocs:                 # everything the loader moves must stay inside the effect
        e.read(at & ~3, 4)
        if not e.holds(value):
            raise Zd2Error(f"{value:#x} is outside the effect")
    return z, e


def table(e, at, rows):
    """Rows of the parameter table: (name, max, default, handler, audio)."""
    out = []
    for k in range(rows):
        r = e.read(at + ENTRY * k, ENTRY)
        w = struct.unpack("<14I", r)
        out.append((r[:12].split(b"\0")[0].decode("ascii", "replace"), w[3], w[4], w[7], w[8]))
    return out
