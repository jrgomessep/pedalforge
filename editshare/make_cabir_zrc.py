"""Make Zoom Edit&Share show CabIR (in place of Bomber) with the right knobs.

Edit&Share 5.x draws each effect from `resources/<model>/<name>.zrc` (a ZFX
archive, see zfx.py) and finds that file through `resources/<model>/Module.xml`,
which maps the effect number in the patch (EfxNoOnMachine) to the file name.
CabIR keeps Bomber's number (9), so Edit&Share would show Bomber's 7 knobs.
This script writes, into an output folder:

    <model>/<prefix>_CabIR.zrc   4 knobs IR / HPF / LPF / Level, IR names as values,
                                 a background with the new labels
    <model>/Module.xml           Bomber's entries renamed to CabIR, pointing to the file above

Models: G3 with firmware 2.x uses the G3X folder (its Module.xml has the same 117
effect numbers as firmware 2.10); the G5 uses G5.

    py make_cabir_zrc.py --pedal g3 --project project.json --out <folder>
    py make_cabir_zrc.py --pedal g5 --project project.json --out <folder> --install
    py make_cabir_zrc.py --pedal g3 --install-only <folder>       (files made earlier)

--install copies the files into the Edit&Share folder (needs a prompt opened as
administrator) and keeps the original Module.xml as Module.xml.orig. --uninstall FOLDER
puts it back and removes the CabIR .zrc; the original Bomber .zrc is never touched.

The loader (loader/core.py) calls build() after each .bin and install_elevated()
from its "Install in Edit&Share" button (Windows asks for administrator rights).
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "g3" / "cabir"))
import zfx  # noqa: E402
from make_filters import HPF as HPF_HZ, LPF as LPF_HZ  # noqa: E402  (the firmware's filter tables)

DEFAULT_RES = Path(r"C:\Program Files (x86)\ZOOM\Edit_Share\resources")
# pedal -> (folder, file prefix). The G5's Bomber .zrc is identical to the G3X one.
MODELS = {"g3": ("G3X", "G3X"), "g5": ("G5", "G5")}
BOMBER_ID = 9


def resources_in(folder):
    """The resources folder of an Edit&Share the user pointed to: the program's folder
    (Edit_Share), its resources or bin subfolder, or a model folder (G3X, G5) are all
    accepted. None if it is not Edit&Share 5.x (no resources\\G3X\\Module.xml)."""
    if not folder:
        return None
    p = Path(folder)
    for c in (p, p / "resources", p.parent / "resources", p.parent):
        if (c / "G3X" / "Module.xml").is_file() and (c / "G3X" / "G3X_Bomber.zrc").is_file():
            return c.resolve()
    return None


def find_resources(chosen=None):
    """Edit&Share's resources folder: the one the user chose (if still valid), else the one
    in its registry key, else the default install folder. None if it is not found."""
    if resources_in(chosen):
        return resources_in(chosen)
    cands = []
    try:
        import winreg
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\ZOOM\Edit&Share", 0,
                                    winreg.KEY_READ | view) as k:
                    cands.append(Path(winreg.QueryValueEx(k, "Path")[0]) / "resources")
            except OSError:
                pass
    except ImportError:
        pass
    cands.append(DEFAULT_RES)
    return next((c for c in cands if (c / "G3X" / "Module.xml").exists()), None)


def names_from_lines(lines_list):
    """IR names for the IR knob, from the 3 display lines of each IR ("IR" lines dropped)."""
    out = []
    for lines in lines_list:
        words = [w.strip() for w in lines if w.strip() and w.strip().upper() != "IR"]
        out.append(" ".join(words) or f"IR {len(out) + 1}")
    return out

# CabIR knobs (g3/cabir/f14_knobs.json; the G5 uses the same values)
HPF_MAX, HPF_INIT = 10, 0          # 0 = off
LPF_MAX, LPF_INIT = 10, 10         # 10 = off
LVL_MAX, LVL_INIT = 150, 100

# Bomber's background: 4 knobs on the top row, centres at PosX + 13
KNOB_X = (20, 47, 74, 101)
KNOB_Y = 18


def ir_names(project):
    d = json.loads(Path(project).read_text(encoding="utf-8"))
    return names_from_lines([ir.get("lines") or ir.get("linhas") or [] for ir in d["irs"]])


def knob(index, prm, x, name, init, mx, table=None):
    t = ""
    if table:
        t = "      <PrmTable>\n" + "".join(f"        <String>{esc(s)}</String>\n" for s in table) + \
            "      </PrmTable>\n      <UsePrmTable>1</UsePrmTable>\n"
    return f"""    <!--{name}-->
    <Ctrl index="{index}" type="dsp" prm="{prm}">
      <Type>Knob</Type>
      <Img>Common:Knob2_</Img>
      <Delta />
      <Loop />
      <PosX>{x}</PosX>
      <PosY>{KNOB_Y}</PosY>
      <Width>26</Width>
      <Height>26</Height>
      <CenterX>17</CenterX>
      <CenterY>19</CenterY>
      <PrmName>{name}</PrmName>
      <InitDspVal>{init}</InitDspVal>
      <DspMax>{mx}</DspMax>
{t}    </Ctrl>
"""


def hz_text(f):
    """40 -> "40 Hz", 3500 -> "3.5 kHz", 12000 -> "12 kHz"."""
    return f"{f} Hz" if f < 1000 else f"{f / 1000:g} kHz"


def hpf_texts():
    """HPF knob values as Edit&Share shows them: 0 = Off, 1..10 = the firmware's frequencies
    (the pedal itself shows the numbers 0..10)."""
    t = ["Off"] + [hz_text(f) for f in HPF_HZ]
    assert len(t) == HPF_MAX + 1
    return t


def lpf_texts():
    """LPF knob values: 0..9 = the firmware's frequencies, 10 = Off."""
    t = [hz_text(f) for f in LPF_HZ] + ["Off"]
    assert len(t) == LPF_MAX + 1
    return t


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def efx_type_xml(bomber_xml, names):
    """Bomber's EfxType.xml with the knob controls replaced by CabIR's 4."""
    x = bomber_xml.decode("utf-8-sig").replace("\r\n", "\n")
    # CabIR has no trigger to put on a foot switch
    x = re.sub(r"\s*<CanAssignParamToFootSwitch>.*?</CanAssignParamToFootSwitch>", "", x, flags=re.S)
    knobs = (knob(0, 2, KNOB_X[0], "IR", 0, len(names) - 1, names)
             + knob(1, 3, KNOB_X[1], "HPF", HPF_INIT, HPF_MAX, hpf_texts())
             + knob(2, 4, KNOB_X[2], "LPF", LPF_INIT, LPF_MAX, lpf_texts())
             + knob(3, 5, KNOB_X[3], "Level", LVL_INIT, LVL_MAX))
    start = x.index("  <Ctrls>\n") + len("  <Ctrls>\n")
    fsw = x.index("    <!--Footsw-->")
    tail = x[fsw:]
    # renumber the foot switch and the LED after the 4 knobs
    tail = tail.replace('<Ctrl index="7"', '<Ctrl index="4"', 1).replace('<Ctrl index="8"', '<Ctrl index="5"', 1)
    if '<Ctrl index="4"' not in tail or '<Ctrl index="5"' not in tail:
        raise ValueError("Bomber's EfxType.xml is not the expected one (foot switch / LED)")
    x = x[:start] + knobs + tail
    return ("\ufeff" + x.replace("\n", "\r\n")).encode("utf-8")


def background(bomber_png):
    """Bomber's picture with the screen redrawn: IR HPF LPF Level / CabIR
    (the name is also on the foot switch, see footswitch())."""
    import io
    from PIL import Image, ImageDraw, ImageFont

    im = Image.open(io.BytesIO(bomber_png)).convert("RGBA")
    dr = ImageDraw.Draw(im)
    dr.rectangle((17, 9, 125, 68), fill=(0, 0, 0, 255))      # inside of the black screen

    def font(size, bold=False):
        for f in (("arialbd.ttf" if bold else "arial.ttf"), "DejaVuSans.ttf"):
            try:
                return ImageFont.truetype(f, size)
            except OSError:
                pass
        return ImageFont.load_default()

    small = font(9)
    for x, label in zip(KNOB_X, ("IR", "HPF", "LPF", "Level")):
        dr.text((x + 13, 16), label, font=small, fill=(235, 235, 235, 255), anchor="mm")
    dr.text((71, 56), "CabIR", font=font(15, bold=True), fill=(235, 235, 235, 255), anchor="mm")
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def footswitch(png, text="CABIR"):
    """Bomber's foot switch picture (FootSw00/01.png) with its name replaced by `text`:
    the dark letters are covered by a per-column blend of the metal above and below them,
    then `text` is drawn in a bold serif font with the same height, centred in the same place."""
    import io
    from PIL import Image, ImageDraw, ImageFont

    im = Image.open(io.BytesIO(png)).convert("RGBA")
    px = im.load()
    dark = [(x, y) for y in range(4, 26) for x in range(18, 102) if sum(px[x, y][:3]) < 150]
    if not dark:
        raise ValueError("no name found on the foot switch picture")
    x0, x1 = min(p[0] for p in dark), max(p[0] for p in dark)
    y0, y1 = min(p[1] for p in dark), max(p[1] for p in dark)
    ink = min((px[x, y] for x, y in dark), key=lambda c: sum(c[:3]))
    top, bot = y0 - 3, y1 + 3
    for x in range(x0 - 2, x1 + 3):
        a, b = px[x, top], px[x, bot]
        for y in range(top + 1, bot):
            f = (y - top) / (bot - top)
            px[x, y] = tuple(round(a[i] + (b[i] - a[i]) * f) for i in range(3)) + (a[3],)

    font = None
    for name in ("georgiab.ttf", "cambriab.ttf", "arialbd.ttf", "DejaVuSerif-Bold.ttf"):
        try:
            font = ImageFont.truetype(name, 10)
            break
        except OSError:
            pass
    h, w = y1 - y0 + 1, x1 - x0 + 1
    if font is not None:
        for size in range(30, 6, -1):                           # cap height = old letters' height, width <= old
            font = font.font_variant(size=size)
            l, t_, r, b_ = font.getbbox(text)
            if b_ - t_ <= h and r - l <= w:
                break
    else:
        font = ImageFont.load_default()
    l, t_, r, b_ = font.getbbox(text)
    cx, cy = (x0 + x1 + 1) / 2, (y0 + y1 + 1) / 2
    ImageDraw.Draw(im).text((round(cx - (l + r) / 2), round(cy - (t_ + b_) / 2)), text, font=font,
                            fill=ink[:3] + (255,))
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def module_xml(data, prefix):
    old = f'name="Bomber" EfxNoOnMachine="{BOMBER_ID}">{prefix}_Bomber<'.encode()
    new = f'name="CabIR" EfxNoOnMachine="{BOMBER_ID}">{prefix}_CabIR<'.encode()
    n = data.count(old)
    if n == 0:
        if new in data:
            return data, 0          # already done
        raise ValueError("Bomber entry not found in Module.xml")
    return data.replace(old, new), n


def _files(pedal, out):
    folder, prefix = MODELS[pedal]
    d = Path(out) / folder
    return d / f"{prefix}_CabIR.zrc", d / "Module.xml"


def build(pedal, names, out, resources=None):
    """Writes <out>/<model>/<prefix>_CabIR.zrc and Module.xml. Returns (zrc, module) paths."""
    if not names:
        raise ValueError("no IRs")
    resources = resources_in(resources) if resources else find_resources()
    if not resources:
        raise FileNotFoundError("Edit&Share is not installed")
    folder, prefix = MODELS[pedal]
    res = resources / folder
    arc = zfx.read(res / f"{prefix}_Bomber.zrc")
    arc = zfx.put(arc, "EfxType.xml", efx_type_xml(zfx.get(arc, "EfxType.xml"), names))
    arc = zfx.put(arc, "resource/bkgd.png", background(zfx.get(arc, "resource/bkgd.png")))
    for fsw in ("resource/FootSw00.png", "resource/FootSw01.png"):     # pedal up / pressed
        arc = zfx.put(arc, fsw, footswitch(zfx.get(arc, fsw)))
    orig_mod = res / "Module.xml.orig"
    mod, _ = module_xml((orig_mod if orig_mod.exists() else res / "Module.xml").read_bytes(), prefix)
    zrc, module = _files(pedal, out)
    zrc.parent.mkdir(parents=True, exist_ok=True)
    zfx.write(zrc, arc)
    module.write_bytes(mod)
    return zrc, module


def is_installed(pedal, out, resources=None):
    """True if Edit&Share already has exactly the files in <out>."""
    resources = resources_in(resources) if resources else find_resources()
    if not resources:
        return False
    res = resources / MODELS[pedal][0]
    return all((res / f.name).exists() and (res / f.name).read_bytes() == f.read_bytes()
               for f in _files(pedal, out))


def install(pedal, out, resources=None):
    """Copies the files made by build() into Edit&Share (needs administrator rights)."""
    resources = resources_in(resources) if resources else find_resources()
    if not resources:
        raise FileNotFoundError("Edit&Share is not installed")
    res = resources / MODELS[pedal][0]
    zrc, module = _files(pedal, out)
    if not zrc.exists() or not module.exists():
        raise FileNotFoundError(f"missing {zrc} / {module}")
    if not (res / "Module.xml.orig").exists():
        shutil.copy2(res / "Module.xml", res / "Module.xml.orig")
    shutil.copy2(zrc, res / zrc.name)
    shutil.copy2(module, res / "Module.xml")
    return res


def installed_names(pedal, resources=None):
    """IR names of the CabIR installed in Edit&Share, [] if Module.xml still points to Bomber,
    None if Edit&Share is not found."""
    resources = resources_in(resources) if resources else find_resources()
    if not resources:
        return None
    folder, prefix = MODELS[pedal]
    res = resources / folder
    if f">{prefix}_CabIR<".encode() not in (res / "Module.xml").read_bytes():
        return []
    try:
        x = zfx.get(zfx.read(res / f"{prefix}_CabIR.zrc"), "EfxType.xml").decode("utf-8-sig")
    except (OSError, KeyError, ValueError):
        return ["?"]
    m = re.search(r"<PrmName>IR</PrmName>.*?<PrmTable>(.*?)</PrmTable>", x, re.S)
    return [html_unescape(v) for v in re.findall(r"<String>(.*?)</String>", m[1])] if m else ["?"]


def html_unescape(s):
    return s.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


def uninstall(pedal, resources=None):
    """Puts Edit&Share back as it was: Module.xml.orig over Module.xml, the CabIR .zrc removed
    (needs administrator rights)."""
    resources = resources_in(resources) if resources else find_resources()
    if not resources:
        raise FileNotFoundError("Edit&Share is not installed")
    folder, prefix = MODELS[pedal]
    res = resources / folder
    orig = res / "Module.xml.orig"
    if orig.exists():
        shutil.copy2(orig, res / "Module.xml")
        orig.unlink()
    elif f">{prefix}_CabIR<".encode() in (res / "Module.xml").read_bytes():
        data = (res / "Module.xml").read_bytes()
        (res / "Module.xml").write_bytes(data.replace(f'name="CabIR" EfxNoOnMachine="{BOMBER_ID}">{prefix}_CabIR<'.encode(),
                                                      f'name="Bomber" EfxNoOnMachine="{BOMBER_ID}">{prefix}_Bomber<'.encode()))
    (res / f"{prefix}_CabIR.zrc").unlink(missing_ok=True)
    return res


def install_elevated(pedal, out, resources=None, timeout_ms=120000):
    """install() in a new process started with "Run as administrator" (Windows shows the UAC
    prompt) and waits for it. Raises if the user refuses or the copy fails.
    resources: an Edit&Share folder the user chose (else it is looked up as usual)."""
    _elevated(["--pedal", pedal, "--install-only", str(out)], out, resources, timeout_ms)
    if not is_installed(pedal, out, resources):
        raise RuntimeError("the files in Edit&Share are not the new ones")


def uninstall_elevated(pedal, work, resources=None, timeout_ms=120000):
    """uninstall() as administrator. work: a folder the user can write (for the error text)."""
    _elevated(["--pedal", pedal, "--uninstall", str(work)], work, resources, timeout_ms)
    if installed_names(pedal, resources):
        raise RuntimeError("Edit&Share still has CabIR")


def _elevated(args, out, resources, timeout_ms):
    import ctypes
    from ctypes import wintypes

    class SEI(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
                    ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR),
                    ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
                    ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                    ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD),
                    ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]

    Path(out).mkdir(parents=True, exist_ok=True)
    err_file = Path(out) / "install_error.txt"
    err_file.unlink(missing_ok=True)
    args = [str(Path(__file__).resolve()), *args]
    if resources:
        args += ["--resources", str(resources)]
    params = subprocess.list2cmdline(args)
    sei = SEI(cbSize=ctypes.sizeof(SEI), fMask=0x40, lpVerb="runas", lpFile=sys.executable,   # NOCLOSEPROCESS
              lpParameters=params, nShow=0)
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(sei)):
        raise PermissionError("administrator rights refused")
    k32 = ctypes.windll.kernel32
    k32.WaitForSingleObject(sei.hProcess, timeout_ms)
    code = wintypes.DWORD()
    k32.GetExitCodeProcess(sei.hProcess, ctypes.byref(code))
    k32.CloseHandle(sei.hProcess)
    if code.value != 0:
        detail = err_file.read_text(encoding="utf-8") if err_file.exists() else f"exit code {code.value}"
        raise RuntimeError(detail.strip())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pedal", choices=MODELS, required=True)
    ap.add_argument("--project", help="loader project (.json) with the IRs in knob order")
    ap.add_argument("--out", help="output folder")
    ap.add_argument("--resources", help="Edit&Share resources folder (default: from the registry)")
    ap.add_argument("--install", action="store_true", help="also copy into Edit&Share (administrator)")
    ap.add_argument("--install-only", metavar="FOLDER", help="only install files made earlier in FOLDER")
    ap.add_argument("--uninstall", metavar="FOLDER", help="put Edit&Share back as it was (errors go to FOLDER)")
    a = ap.parse_args()

    if a.uninstall:
        try:
            print("restored", uninstall(a.pedal, a.resources))
        except Exception as e:                                   # noqa: BLE001
            Path(a.uninstall, "install_error.txt").write_text(f"{type(e).__name__}: {e}", encoding="utf-8")
            sys.exit(1)
        return
    if a.install_only:
        try:
            print("installed in", install(a.pedal, a.install_only, a.resources))
        except Exception as e:                                   # noqa: BLE001
            # the loader reads this file; exit with an error code instead of raising, so the
            # windowless .exe started as administrator shows no "Unhandled exception" box
            Path(a.install_only, "install_error.txt").write_text(f"{type(e).__name__}: {e}", encoding="utf-8")
            print(f"{type(e).__name__}: {e}", file=sys.stderr)
            sys.exit(1)
        return
    if not a.project or not a.out:
        ap.error("--project and --out are required (or use --install-only)")
    names = ir_names(a.project)
    zrc, module = build(a.pedal, names, a.out, a.resources)
    print(f"{zrc}  (IR knob: {', '.join(f'{i}={s}' for i, s in enumerate(names))})")
    print(module)
    if a.install:
        print("installed in", install(a.pedal, a.out, a.resources), "(original kept as Module.xml.orig)")


if __name__ == "__main__":
    main()
