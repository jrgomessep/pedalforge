"""The picture of an effect in the G6's chain view: <effect file>.ZIC, 50 x 71 (102 x 71 for two blocks). No USB code.

Without this file the pedal shows the picture of the block before it. Worked out from the 189 pictures stored on a real
G6: "ZBMP", kind (4 raw, 8 run length), width, height; then 16-bit pixels, 1-5-5-5 (the top bit is set in the ones we make). Kind 8
has one more word (1) and then {pixel, repetitions - 1} in 3 bytes; runs go on across lines."""
import struct

WIDTH, WIDE, HEIGHT = 50, 102, 71
RAW, RUNS = 4, 8
GLYPHS = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-+ ", (
    "0e11111f111111 1e11111e11111e 0e11101010110e 1e11111111111e 1f10101e10101f 1f10101e101010 0e11101711110f "
    "1111111f111111 0e04040404040e 0702020202120c 11121418141211 1010101010101f 111b1515111111 11191513111111 "
    "0e11111111110e 1e11111e101010 0e11111115120d 1e11111e141211 0f10100e01011e 1f040404040404 1111111111110e "
    "11111111110a04 11111115151b11 11110a040a1111 11110a04040404 1f01020408101f 0e11131519110e 040c040404040e "
    "0e11010204081f 1f02040201110e 02060a121f0202 1f101e0101110e 0608101e11110e 1f010204080808 0e11110e11110e "
    "0e11110f01020c 0000001f000000 0004041f040400 00000000000000").split()))       # 5 x 7, one byte per line


class ZicError(ValueError):
    pass


def encode(pixels, width=WIDTH, height=HEIGHT):
    """pixels: (r, g, b), 0..255, line by line."""
    if len(pixels) != width * height:
        raise ZicError("wrong picture size")
    p = [0x8000 | r >> 3 << 10 | g >> 3 << 5 | b >> 3 for r, g, b in pixels]
    out, i = bytearray(struct.pack("<4sIHHI", b"ZBMP", RUNS, width, height, 1)), 0
    while i < len(p):
        n = 1
        while n < 256 and i + n < len(p) and p[i + n] == p[i]:
            n += 1
        out += struct.pack("<HB", p[i], n - 1)
        i += n
    return bytes(out)


def decode(data):
    """(width, height, 16-bit pixels)"""
    if data[:4] != b"ZBMP" or len(data) < 16:
        raise ZicError("not a G6 picture")
    kind, width, height = struct.unpack_from("<IHH", data, 4)
    if kind == RAW and len(data) == 12 + 2 * width * height:
        pixels = list(struct.unpack_from(f"<{width * height}H", data, 12))
    elif kind == RUNS and (len(data) - 16) % 3 == 0:
        pixels = [v for v, n in struct.iter_unpack("<HB", data[16:]) for _ in range(n + 1)]
    else:
        raise ZicError("not a G6 picture")
    if len(pixels) != width * height:
        raise ZicError("damaged picture")
    return width, height, pixels


def _pedal(width, knobs, lines):
    """A small pedal. knobs: their x; lines: (text, y, size, colour)."""
    body, edge, metal = (38, 40, 48), (16, 16, 20), (150, 152, 160)
    g = [[body] * width for _ in range(HEIGHT)]
    middle = (width - 1) / 2

    def disc(cx, cy, r, colour):
        for y in range(HEIGHT):
            for x in range(width):
                if (x - cx) ** 2 + (y - cy) ** 2 <= r * r + r:
                    g[y][x] = colour

    def text(s, y0, size, colour):
        x0 = (width - (6 * len(s) - 1) * size) // 2
        for k, c in enumerate(s):
            for y, line in enumerate(bytes.fromhex(GLYPHS[c])):
                for x in range(5):
                    if line >> 4 - x & 1:
                        for j in range(size):
                            for i in range(size):
                                g[y0 + y * size + j][x0 + (6 * k + x) * size + i] = colour
    disc(middle, 5.5, 1, (255, 48, 32))
    for cx in knobs:
        disc(cx, 16, 5, edge)
        disc(cx, 16, 4, metal)
        for y in range(12, 16):
            g[y][round(cx)] = edge
    for line in lines:
        text(*line)
    disc(middle, 60, 6, metal)
    disc(middle, 60, 4, (70, 72, 78))
    for x, y in ((0, 0), (1, 0), (0, 1)):
        for xx in (x, width - 1 - x):
            for yy in (y, HEIGHT - 1 - y):
                g[yy][xx] = (0, 0, 0)
    return encode([p for line in g for p in line], width)


WHITE, ORANGE = (240, 240, 240), (255, 136, 0)


def nam_tile(name):
    """NAM and the capture's name (up to 8 letters), for one block."""
    if not 0 < len(name) <= 8 or set(name) - set(GLYPHS):
        raise ZicError(f"cannot draw {name!r}")
    return _pedal(WIDTH, (6, 18.5, 31, 43.5), (("NAM", 25, 2, ORANGE), (name, 43, 1, WHITE)))


def loader_tile():
    """NAM LOADER, for two blocks."""
    return _pedal(WIDE, [11.5 + 13 * k for k in range(7)], (("NAM", 24, 2, ORANGE), ("LOADER", 40, 1, WHITE)))
