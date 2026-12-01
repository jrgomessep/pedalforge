# PyInstaller recipe for the release .exe ("Build exe.bat" or the release workflow).
#
#   python -m PyInstaller --noconfirm --clean pedalforge.spec   ->   dist\Loader Zoom\Loader Zoom.exe
#
# What goes in (see pedalforge_exe.py for why):
#   - Python and the libraries the project imports (found by analysing the project's modules);
#   - the project's own files as plain files under app\: only what git tracks in loader\, g3\,
#     g5\ and editshare\, without docs. Nothing from Zoom (updaters, firmware, Edit&Share
#     files) and no IRs: those are not in git.
# The project's modules are taken out of the frozen archive, so they run from app\ with
# their normal paths.
import subprocess
import sys
from pathlib import Path

ROOT = Path(SPECPATH)
APP_DIRS = ["loader", "g3", "g5", "editshare"]

tracked = subprocess.run(["git", "ls-files", "--", *APP_DIRS], cwd=ROOT, capture_output=True, text=True,
                         check=True).stdout.splitlines()
files = [f for f in tracked if f and "/docs/" not in f and not f.endswith(".md")]
if not any(f.endswith("loader/loader.py") for f in files):
    raise SystemExit("git ls-files did not list the loader: run this from the git repository")

datas = [(str(ROOT / f), str(Path("app") / Path(f).parent)) for f in files]
app_modules = sorted({Path(f).stem for f in files if f.endswith(".py")})
pathex = sorted({str(ROOT / Path(f).parent) for f in files if f.endswith(".py")})

a = Analysis(
    ["pedalforge_exe.py"],
    pathex=pathex,
    hiddenimports=app_modules,          # analysed only to find the libraries they need
    datas=datas,
    excludes=["matplotlib", "IPython", "pytest"],   # matplotlib: only the analysis scripts plot
)
a.pure = [m for m in a.pure if m[0] not in app_modules]       # they run from app\ instead

pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Loader Zoom", console=False,
          icon=str(ROOT / "loader" / "icon.ico"))          # made by loader/make_icon.py
coll = COLLECT(exe, a.binaries, a.datas, name="Loader Zoom")
