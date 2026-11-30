"""Save each loadable section of a G5 firmware image (AIS stream) as secNN_<addr>.bin,
the same layout g3/g3_extract.py writes for the G3.
Usage: g5_sections.py <bin_resource.bin> <output_dir>
The BIN resource comes from g5_resources.py <updater.exe> <bin_resource.bin>."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "g3"))
from g3_map_effects import Mem             # noqa: E402

if len(sys.argv) != 3:
    sys.exit(__doc__)
m = Mem.from_ais(Path(sys.argv[1]).read_bytes())
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
for i, (_, addr, data) in enumerate(m.secs):
    f = out / f"sec{i:02d}_{addr:08x}.bin"
    f.write_bytes(data)
    print(f"{f.name}  {len(data):8d} B")
