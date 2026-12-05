r"""App settings in %APPDATA%\pedalforge\app.json. The first time, the loader's paths
(loader.json: updater, IR folder, output folder) are taken as a start."""
import json
import os
from pathlib import Path

DIR = Path(os.environ.get("APPDATA", Path.home())) / "pedalforge"
FILE = DIR / "app.json"
DEFAULTS = {"pedal": None, "remember": False, "updater": {}, "ir_folder": "", "output": "", "project": ""}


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
    return {**DEFAULTS, **{k: v for k, v in data.items() if k in DEFAULTS}}


def save(cfg):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(cfg, indent=1, ensure_ascii=False), encoding="utf-8")
