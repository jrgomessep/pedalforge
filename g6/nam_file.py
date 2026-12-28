"""A NAM A2 Lite capture as a file for the G6's NAM LOADER effect: PNAM01.ZD2 .. PNAM99.ZD2. No USB code here.

The number in the name is the value of the effect's Model knob, so adding or removing a capture never moves the others.

Why .ZD2: at power on the pedal copies every *.ZD2 to memory, where the effect finds it. Its two effect scanners (firmware 2.00, DSP
0xC390B6D4 and ARM 0xC0AD5A00) read a file as blocks of {tag, size, bytes}, skip the ones they do not know and give up
on a file without ZDLF and INFO. So the file is ONE block, whose size must be exact: the scanners copy the block to a fixed
buffer without looking at its size (40,960 bytes up to the next variable on the DSP).

    0  "PNAM"        4  bytes after this word        8  version        12  number of weights
   16, 20  two sums of the weights                  24  name, 16 bytes, zero filled        40  weights, float32
"""
import math
import re
import struct

MAGIC, VERSION, WEIGHTS, HEAD = b"PNAM", 1, 1871, 40
SIZE = HEAD + 4 * WEIGHTS
MAX_SLOT = 99


class NamFileError(ValueError):
    pass


def file_name(slot):
    if not 1 <= slot <= MAX_SLOT:
        raise NamFileError(f"the number goes from 1 to {MAX_SLOT}")
    return f"PNAM{slot:02d}.ZD2"


def slot_of(name):
    """The capture's number, or None when the name is not of a capture file."""
    m = re.fullmatch(r"PNAM(\d\d)\.ZD2", name)
    return int(m[1]) or None if m else None


def sums(raw):
    """Two running sums of the 32-bit words, so that swapped weights are noticed too. As in effects/nam_g6.c."""
    a = b = 0
    for v, in struct.iter_unpack("<I", raw):
        a = a + v & 0xFFFFFFFF
        b = b + a & 0xFFFFFFFF
    return a, b


def pack(name, weights):
    w = [float(v) for v in weights]
    title = re.sub(r"[^ -~]", "", str(name)).strip()[:16]
    if len(w) != WEIGHTS or not all(map(math.isfinite, w)):
        raise NamFileError("not the weights of an A2 Lite capture")
    if not title:
        raise NamFileError("the capture needs a name")
    raw = struct.pack(f"<{WEIGHTS}f", *w)
    data = struct.pack("<4s5I16s", MAGIC, SIZE - 8, VERSION, WEIGHTS, *sums(raw), title.encode("ascii")) + raw
    parse(data)
    return data


def parse(data):
    """(name, weights). Raises when anything is wrong: g6_write.py sends nothing that does not pass here."""
    if len(data) != SIZE or data[:4] != MAGIC:
        raise NamFileError("not a capture file")
    size, version, count, a, b, title = struct.unpack_from("<5I16s", data, 4)
    w = struct.unpack_from(f"<{WEIGHTS}f", data, HEAD)
    if (size, version, count) != (SIZE - 8, VERSION, WEIGHTS):
        raise NamFileError("bad header")
    if (a, b) != sums(data[HEAD:]) or not all(map(math.isfinite, w)):
        raise NamFileError("damaged weights")
    return title.split(b"\0")[0].decode("ascii", "replace"), w
