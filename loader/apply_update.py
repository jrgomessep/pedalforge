"""apply_update.py - replaces the installed loader with a new version (step 2 of updates.py).

Runs with the NEW version's Loader Zoom.exe, from the staging folder made by
updates.download(), started by the OLD program just before it closes (a 1.x loader
or a 2.x PedalForge: both start it the same way):

    <staging>\\new\\Loader Zoom\\Loader Zoom.exe  <...>\\apply_update.py
        --pid <old loader's PID> --target <installed "Loader Zoom" folder>
        --staging <staging folder> --from <old version>

1. waits for the old loader (PID) to close;
2. renames the installed folder to "<folder>.old" (retrying for a while: an Explorer
   window or an antivirus may hold it for a moment);
3. copies the new version into the installed folder's place;
4. opens the new program there: PedalForge.exe (2.0 on), or Loader Zoom.exe if the folder has
   no PedalForge.exe (PEDALFORGE_UPDATED_FROM tells it to clean up and say so).
If 2 fails, nothing was changed: the old loader is opened again. If 3 fails, the
partial copy is removed, "<folder>.old" is renamed back and the old loader is opened.
Errors go to <staging>\\update_error.txt and to a message box.

This command line is the contract between two versions: keep it compatible.
"""
import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

EXE_NAME = "Loader Zoom.exe"             # every release has it (1.x loaders look for it)
APP_EXE = "PedalForge.exe"                # the program opened after the update, from 2.0 on


def wait_pid(pid, timeout_s=120):
    """Waits for process `pid` to end (True) or for the timeout (False)."""
    import ctypes
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x00100000, False, int(pid))          # SYNCHRONIZE
    if not h:
        return True                                           # already gone
    try:
        return k32.WaitForSingleObject(h, int(timeout_s * 1000)) == 0
    finally:
        k32.CloseHandle(h)


def retry(func, tries=40, pause=0.5):
    for i in range(tries):
        try:
            return func()
        except OSError:
            if i == tries - 1:
                raise
            time.sleep(pause)


def launch(folder, env_extra=None):
    env = dict(os.environ)
    env.update(env_extra or {})
    exe = Path(folder) / APP_EXE
    if not exe.is_file():
        exe = Path(folder) / EXE_NAME
    subprocess.Popen([str(exe)], cwd=str(folder), env=env, close_fds=True)


def message(text, error=False):
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "PedalForge", 0x10 if error else 0x40)
    except Exception:                                          # noqa: BLE001
        pass


def apply(target, staging, old_version, pid):
    target, staging = Path(target), Path(staging)
    new = staging / "new" / target.name
    if not (new / EXE_NAME).is_file():
        new = staging / "new" / "Loader Zoom"
    old = target.with_name(target.name + ".old")
    if not wait_pid(pid):
        raise TimeoutError("the loader did not close")
    if old.exists():
        retry(lambda: shutil.rmtree(old))
    try:
        retry(lambda: target.rename(old))
    except OSError as e:
        launch(target)                                         # nothing changed: reopen the old one
        raise RuntimeError(f"could not move {target} aside ({e}); the old version was kept") from e
    try:
        shutil.copytree(new, target)
    except Exception as e:                                     # noqa: BLE001
        shutil.rmtree(target, ignore_errors=True)
        retry(lambda: old.rename(target))
        launch(target)
        raise RuntimeError(f"could not copy the new version ({e}); the old version was put back") from e
    launch(target, {"PEDALFORGE_UPDATED_FROM": old_version, "PEDALFORGE_UPDATE_STAGING": str(staging)})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", required=True, type=int)
    ap.add_argument("--target", required=True)
    ap.add_argument("--staging", required=True)
    ap.add_argument("--from", dest="old_version", required=True)
    a = ap.parse_args()
    try:
        apply(a.target, a.staging, a.old_version, a.pid)
    except Exception as e:                                     # noqa: BLE001
        try:
            Path(a.staging, "update_error.txt").write_text(f"{type(e).__name__}: {e}", encoding="utf-8")
        except OSError:
            pass
        message(f"PedalForge: the update failed / a atualização falhou.\n\n{e}", error=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
