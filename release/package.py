"""package.py - makes the release .zip from the PyInstaller output (dist\\Loader Zoom).

    python release/package.py          ->  dist/PedalForge-<version>-win64.zip
                                           dist/PedalForge-<version>-win64.zip.sha256

The .zip has, at its root, LEIA-ME.txt (release/LEIA-ME.txt with BOM and CRLF, for
Notepad) and the "Loader Zoom" folder (PedalForge.exe, Loader Zoom.exe and _internal). The .sha256 file is "<hash>  <name>\\n" with LF,
which both PowerShell (Get-FileHash) users and `sha256sum -c` accept; the loader's
updater (loader/updates.py) reads it too. Used by "Build exe.bat" and the release
workflow, so both make the same files.
"""
import hashlib
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "loader"))
from version import VERSION  # noqa: E402

DIST = ROOT / "dist"
APP = DIST / "Loader Zoom"


def main():
    if not all((APP / f).is_file() for f in ("PedalForge.exe", "Loader Zoom.exe")) or not (APP / "_internal").is_dir():
        sys.exit(f"{APP} is incomplete: run PyInstaller first")
    readme = (ROOT / "release" / "LEIA-ME.txt").read_text(encoding="utf-8")
    zpath = DIST / f"PedalForge-{VERSION}-win64.zip"
    zpath.unlink(missing_ok=True)
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr("LEIA-ME.txt", "﻿" + readme.replace("\r\n", "\n").replace("\n", "\r\n"))
        for f in sorted(APP.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(DIST).as_posix())
    h = hashlib.sha256(zpath.read_bytes()).hexdigest()
    Path(f"{zpath}.sha256").write_bytes(f"{h}  {zpath.name}\n".encode("ascii"))
    print(zpath)
    print(f"{zpath}.sha256  {h}")


if __name__ == "__main__":
    main()
