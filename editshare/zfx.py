"""Read and write ZOOM ZFX archives (the .zrc files of Zoom Edit&Share 5.x).

Layout (all integers little-endian u32):

    0x00  "ZOOM ZFX       ARCHIVE DATA VER1000         " (44 B) + 4 zero bytes
    0x30  "10008" padded to 8 B
    0x38  root directory record name ("ROOT", 0x200 B)
    0x238 directory block of the root

    directory block:  count, 0x208, then `count` records of 0x210 B
    record:           type (0 = file, 1 = directory), name (0x200 B, NUL padded),
                      offset (from the start of this record), size, 0x210
    the data of each record follows the records, in order; a directory's data
    is its name (0x200 B) followed by its directory block, like the root.
"""
import struct
import sys

MAGIC = b"ZOOM ZFX       ARCHIVE DATA VER1000         "
REC = 0x210
NAME = 0x200


def _parse_dir(d, pos):
    count, hdr = struct.unpack_from("<II", d, pos)
    if hdr != 0x208:
        raise ValueError(f"unexpected directory header {hdr:#x} at {pos:#x}")
    out = []
    for i in range(count):
        r = pos + 8 + i * REC
        typ = struct.unpack_from("<I", d, r)[0]
        name = d[r + 4:r + 4 + NAME].split(b"\0", 1)[0].decode("latin1")
        off, size, rs = struct.unpack_from("<III", d, r + 4 + NAME)
        if rs != REC:
            raise ValueError(f"unexpected record size {rs:#x} at {r:#x}")
        blob = d[r + off:r + off + size]
        out.append((name, _parse_dir(blob, NAME) if typ == 1 else blob))
    return out


def read(path):
    """Return the archive as a nested list of (name, bytes | list)."""
    d = open(path, "rb").read()
    if not d.startswith(MAGIC):
        raise ValueError(f"{path}: not a ZFX archive")
    return _parse_dir(d, 0x238)


def _build_dir(entries):
    blobs = [(n.encode("latin1").ljust(NAME, b"\0") + _build_dir(v) if isinstance(v, list) else v)
             for n, v in entries]
    head = struct.pack("<II", len(entries), 0x208)
    recs = b""
    data_pos = 8 + len(entries) * REC          # where the data starts, from the block start
    for i, ((name, v), blob) in enumerate(zip(entries, blobs)):
        rec_pos = 8 + i * REC
        nm = name.encode("latin1")
        if len(nm) >= NAME:
            raise ValueError(f"name too long: {name}")
        recs += struct.pack("<I", 1 if isinstance(v, list) else 0) + nm.ljust(NAME, b"\0")
        recs += struct.pack("<III", data_pos - rec_pos, len(blob), REC)
        data_pos += len(blob)
    return head + recs + b"".join(blobs)


def build(entries):
    hdr = MAGIC + b"\0" * 4 + b"10008".ljust(8, b"\0") + b"ROOT".ljust(NAME, b"\0")
    return hdr + _build_dir(entries)


def write(path, entries):
    open(path, "wb").write(build(entries))


def get(entries, path):
    """get(entries, "resource/bkgd.png")"""
    for part in path.split("/"):
        entries = dict(entries)[part]
    return entries


def put(entries, path, data):
    """Replace or add a file; returns a new tree."""
    head, _, rest = path.partition("/")
    out, found = [], False
    for name, v in entries:
        if name == head:
            found = True
            v = put(v, rest, data) if rest else data
        out.append((name, v))
    if not found:
        out.append((head, put([], rest, data) if rest else data))
    return out


def walk(entries, prefix=""):
    for name, v in entries:
        if isinstance(v, list):
            yield from walk(v, prefix + name + "/")
        else:
            yield prefix + name, v


if __name__ == "__main__":
    # py zfx.py list <file.zrc> | py zfx.py extract <file.zrc> <dir> | py zfx.py selftest <file.zrc>...
    cmd, *args = sys.argv[1:]
    if cmd == "list":
        for p, v in walk(read(args[0])):
            print(f"{len(v):8d}  {p}")
    elif cmd == "extract":
        import os
        for p, v in walk(read(args[0])):
            dst = os.path.join(args[1], *p.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            open(dst, "wb").write(v)
    elif cmd == "selftest":
        bad = 0
        for f in args:
            ok = build(read(f)) == open(f, "rb").read()
            bad += not ok
            if not ok:
                print("DIFFERS:", f)
        print(f"{len(args) - bad}/{len(args)} identical after read+build")
