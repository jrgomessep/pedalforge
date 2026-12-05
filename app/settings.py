r"""App settings in %APPDATA%\pedalforge\app.json. The first time, the loader's paths
(loader.json: updater, IR folder, output folder) are taken as a start."""
import json
import os
from pathlib import Path

DIR = Path(os.environ.get("APPDATA", Path.home())) / "pedalforge"
FILE = DIR / "app.json"
DEFAULTS = {
    "pedal": None, "remember": False, "updater": {}, "ir_folder": "", "output": "", "project": "",
    "patch_names": {},
    "midi_port": "",                     # "" = find the ZOOM port by itself
    "flash_method": "usb",               # usb | official (Zoom's updater, with a copy carrying the image)
    "keep_images": True,                 # every image written stays in "output"
    "editshare_path": "",                # Edit&Share resources folder, when not found by itself
    "dsp_limit": 200.0, "dsp_warn": 180.0, "dsp_bad": 200.0,
    "wheel_step": "normal",              # normal (1, or ~1% on delay times) | fine (always 1)
    "wheel_invert": False,
    "live_edit": True,                   # changes play on the pedal at once
    "confirm_store": True,
    "ir_taps": 1024, "ir_normalize": True, "ir_trim": True,
    "check_updates": True,
    "syx_folder": "",
}


def _from_loader():
    try:
        d = json.loads((DIR / "loader.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    out = {"ir_folder": d.get("ir_folder", ""), "output": d.get("output", "")}
    if d.get("updater") and d.get("pedal"):
        out["updater"] = {d["pedal"]: d["updater"]}
    return out


def load():
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = _from_loader()
    import copy
    return {**copy.deepcopy(DEFAULTS), **{k: v for k, v in data.items() if k in DEFAULTS}}


LOGS = DIR / "logs"


def save(cfg):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(cfg, indent=1, ensure_ascii=False), encoding="utf-8")
