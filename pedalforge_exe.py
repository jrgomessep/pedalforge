"""Entry point of the release .exe (PyInstaller, see pedalforge.spec).

The project's own code is not frozen: its .py files go into the package as plain
files, at the same paths as in the repository (<package>/app/loader, g3, g5,
editshare), and run from there. So every `__file__`-based path (HERE, ROOT, the
builders, the CabIR models) works exactly as when running from the source code.
PyInstaller only bundles Python and the libraries those files import.

    Loader Zoom.exe [project.json]          opens the loader window
    Loader Zoom.exe <script.py> [args...]   runs one of the package's scripts

The second form is what the loader uses when it calls `sys.executable script.py`
(the image builders g3_rebuild_image.py / g5_image.py, and the Edit&Share install
started as administrator): in the .exe, sys.executable is this program. Only
scripts inside the package are accepted.
"""
import os
import runpy
import sys
from pathlib import Path

sys.dont_write_bytecode = True                  # the package folder may be read-only
FROZEN = bool(getattr(sys, "frozen", False))
BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
APP = (BASE / "app") if FROZEN else BASE

# a windowed .exe has no console: give print() somewhere to go
for _name in ("stdout", "stderr"):
    if getattr(sys, _name) is None:
        setattr(sys, _name, open(os.devnull, "w", encoding="utf-8"))


def run(script, args):
    script = Path(script).resolve()
    if APP.resolve() not in script.parents:
        sys.exit(f"refused: {script} is not part of PedalForge")
    sys.argv = [str(script)] + list(args)
    sys.path.insert(0, str(script.parent))
    runpy.run_path(str(script), run_name="__main__")


def main():
    args = sys.argv[1:]
    if args and args[0].lower().endswith(".py"):
        run(args[0], args[1:])
    else:
        run(APP / "loader" / "loader.py", args)


if __name__ == "__main__":
    main()
