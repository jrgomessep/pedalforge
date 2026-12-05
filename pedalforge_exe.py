"""Entry point of the release .exe (PyInstaller, see pedalforge.spec).

The project's own code is not frozen: its .py files go into the package as plain
files, at the same paths as in the repository (<package>/app/app, loader, g3, g5,
editshare), and run from there. So every `__file__`-based path (HERE, ROOT, the
builders, the CabIR models) works exactly as when running from the source code.
PyInstaller only bundles Python and the libraries those files import.

    PedalForge.exe                          opens the app (app/, PySide6)
    PedalForge.exe <script.py> [args...]    runs one of the package's scripts

"Loader Zoom.exe" is the same program (kept so 1.x loaders can update themselves).

The second form is what the code uses when it calls `sys.executable script.py`
(the Edit&Share install started as administrator, updates.start_apply): in the
.exe, sys.executable is this program. Only scripts inside the package are accepted.
The CAB fit's worker processes (app/fitpool.py) also start this program; they are
caught by multiprocessing.freeze_support() before anything else.
"""
import multiprocessing
import os
import runpy
import sys
from pathlib import Path

sys.dont_write_bytecode = True                  # the package folder may be read-only
FROZEN = bool(getattr(sys, "frozen", False))
BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
APP = (BASE / "app") if FROZEN else BASE

# the project's folders, as when running from the source (also for the worker processes,
# which unpickle functions from g3_cab_fit and app.fitpool)
for _d in ("editshare", "g5", "g3", "loader", ""):
    sys.path.insert(0, str(APP / _d) if _d else str(APP))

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
    multiprocessing.freeze_support()            # a worker process: runs its task and exits here
    args = sys.argv[1:]
    if args and args[0].lower().endswith(".py"):
        run(args[0], args[1:])
    else:
        sys.argv = [sys.argv[0]] + args
        runpy.run_module("app", run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()
