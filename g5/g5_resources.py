"""List PE resources of a Zoom updater and check whether each looks like an AIS stream.
Usage: g5_resources.py <updater.exe> [<bin_resource.bin>]
With the second argument, the BIN resource (the firmware image) is saved there."""
import collections
import hashlib
import math
import struct
import sys

import pefile

exe = open(sys.argv[1], "rb").read()
pe = pefile.PE(data=exe)
print("machine", hex(pe.FILE_HEADER.Machine), "sections", [s.Name.rstrip(b"\0").decode() for s in pe.sections])


def entropy(b):
    c = collections.Counter(b)
    return -sum(v / len(b) * math.log2(v / len(b)) for v in c.values()) if b else 0


def walk(d, path):
    for e in d.entries:
        name = e.name.decode() if e.name else str(e.id)
        if hasattr(e, "directory"):
            walk(e.directory, path + [name])
        else:
            r = e.data.struct
            off = pe.get_offset_from_rva(r.OffsetToData)
            blob = exe[off:off + r.Size]
            magic = struct.unpack_from("<I", blob)[0] if len(blob) >= 4 else 0
            print(f"{'/'.join(path):28s} {r.Size:9d} B  magic {magic:#010x} {blob[:8].hex()}  "
                  f"entropy {entropy(blob[:65536]):.2f}  sha {hashlib.sha256(blob).hexdigest()[:16]}")
            if path and path[0] == "BIN":
                open(sys.argv[2], "wb").write(blob) if len(sys.argv) > 2 else None


walk(pe.DIRECTORY_ENTRY_RESOURCE, [])
