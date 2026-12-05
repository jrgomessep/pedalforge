#!/usr/bin/env python3
"""
loader.py - windowed IR loader for the Zoom G3 (firmware 2.10) and G5 (firmware 1.20).

  - pick the official updater (downloaded from Zoom's website); the pedal is recognized
    from it (pedals.py) and everything else follows: CabIR model and IR limit (G3: 5 IRs
    of 1024 points; G5: 14), CAB names,
    flash map and the update-mode instructions;
  - CabIR: add IRs (.wav from any folder), set order, 3-line name,
    taps (256/512/768/1024), channel, normalization and leading-silence trim;
    the meter shows how much of the new section each IR takes and how much is left;
  - IR in place of a CAB (optional): fits the IR to the biquads of one of the amps'
    22 CABs; takes no space, but it is an approximation (the curve is shown on screen);
  - build the .bin and send it to the pedal (opens the Zoom updater with it).

Nothing is flashed without confirmation. Before the first flash, back up the flash chip
(g3/docs/hardware/backup-flash.md; G5: g5/README.md).

Usage: python loader.py [project.json]
"""
import json
import os
import queue
import sys
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import i18n                                                      # noqa: E402
from i18n import t                                               # noqa: E402
from version import VERSION                                      # noqa: E402


DEBUG = "1" in (os.environ.get("PEDALFORGE_DEBUG"), os.environ.get("STOMPSMITH_DEBUG"), os.environ.get("G3_DEBUG"))   # "Loader Zoom - debug.bat"
ERROR_TXT = Path(tempfile.gettempdir()) / "pedalforge_loader_erro.txt"


def fatal_error(title_text, exc):
    """Without a console (pythonw), shows the error in a window and writes it to ERROR_TXT."""
    import traceback
    txt = "".join(traceback.format_exception(exc))
    if DEBUG:
        print(txt, file=sys.stderr, flush=True)
    try:
        ERROR_TXT.write_text(txt, encoding="utf-8")
    except OSError:
        pass
    try:
        r = tk.Tk()
        r.withdraw()
        messagebox.showerror(title_text, t("{error}\n\nDetalhes em {filename}", error=exc,
                                       filename=ERROR_TXT))
        r.destroy()
    except Exception:                                            # noqa: BLE001
        print(txt, file=sys.stderr)


try:
    import core                                                # noqa: E402
    import pedals                                                # noqa: E402
except Exception as _e:                                          # noqa: BLE001
    fatal_error("Loader Zoom - faltam dependências / missing dependencies",
               Exception(f"{_e}\n\nRode 'Loader Zoom.bat' (ele instala o que falta) ou "
                         f"'pip install -r requirements.txt'.\n"
                         f"Run 'Loader Zoom.bat' (it installs what is missing) or "
                         f"'pip install -r requirements.txt'."))
    sys.exit(1)

_APPDATA = Path(os.environ.get("APPDATA", Path.home()))
CONFIG = _APPDATA / "pedalforge" / "loader.json"
OLD_CONFIGS = (_APPDATA / "stompsmith" / "loader.json",       # before the rename to pedalforge
                   _APPDATA / "stompsmith" / "g3_loader.json")    # before the G3/G5 loader; read once
IR_COLORS = ["#2a78d6", "#e8743b", "#19a979", "#d64e8f", "#8f6bd6",
            "#c9a227", "#1fa3b8", "#b5523b", "#5c8f2e", "#6b7a99"]
FIXED_COLOR, ART_COLOR, OVERFLOW_COLOR = "#9aa0a6", "#6b6f75", "#d93025"
# interface colors per theme; COR holds the active one (chosen in Loader.__init__)
THEMES = {
    "light": dict(bg_color=None, panel="#ffffff", text="#202124", legend="#333333", text2="#555555",
                  text3="#444444", hint="#666666", empty="#777777", border="#c8c8c8", tap_grid="#eeeeee",
                  axis="#bbbbbb", log="#fafafa", warning_bg="#fff4ce", warning_fg="#5c4400", ok="#137333",
                  error="#c5221f", mark="#555555"),
    "dark": dict(bg_color="#202124", panel="#2b2c30", text="#e8eaed", legend="#dadce0", text2="#a8abb0",
                   text3="#bdc1c6", hint="#9aa0a6", empty="#8a8d91", border="#4a4c50", tap_grid="#3a3c40",
                   axis="#5f6368", log="#1b1c1f", warning_bg="#3d3420", warning_fg="#f6d78b", ok="#81c995",
                   error="#f28b82", mark="#bdc1c6", button="#3a3c40", active_button="#4a4c52",
                   disabled="#6f7378", selection="#2f5f9e"),
}
THEME_NAMES = ("system", "light", "dark")
THEME_TEXT = {"system": "Sistema", "light": "Claro", "dark": "Escuro"}   # UI text key (i18n) per theme
COLOR = dict(THEMES["light"])


def system_theme():
    """'escuro' if Windows apps use the dark theme, otherwise 'claro'."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return "light" if winreg.QueryValueEx(k, "AppsUseLightTheme")[0] else "dark"
    except OSError:
        return "light"
TITLE_TEXT = "PedalForge - loader de IRs Zoom G3/G5"


# keys and theme values of configs saved before the English rename
LEGACY_CONFIG = {"idioma": "language", "tema": "theme", "pasta_irs": "ir_folder",
                 "pasta_projetos": "project_folder", "saida": "output"}
LEGACY_THEMES = {"sistema": "system", "claro": "light", "escuro": "dark"}


def load_config():
    for fname in (CONFIG, *OLD_CONFIGS):
        try:
            cfg = json.loads(fname.read_text(encoding="utf-8"))
        except Exception:                                        # noqa: BLE001
            continue
        cfg = {LEGACY_CONFIG.get(k, k): v for k, v in cfg.items()}
        cfg["theme"] = LEGACY_THEMES.get(cfg.get("theme"), cfg.get("theme"))
        return cfg
    return {}


def save_config(cfg):
    try:
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        CONFIG.write_text(json.dumps(cfg, indent=1, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def fmt_b(n):
    return (f"{n:,}" if i18n.LANG == "en" else f"{n:,}".replace(",", ".")) + " B"


# ---------------------------------------------------------------- simple plot (Canvas)
class Chart(tk.Canvas):
    def __init__(self, master, **kw):
        super().__init__(master, background=COLOR["panel"], highlightthickness=1,
                         highlightbackground=COLOR["border"], **kw)
        self.series = []
        self.bind("<Configure>", lambda e: self.redraw())

    def show(self, tap_grid, series, warning=""):
        """series: [(dB values, color, label)]"""
        self.tap_grid, self.series, self.warning = list(tap_grid), series, warning
        self.redraw()

    def redraw(self):
        import math
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 50 or h < 50:
            return
        if not self.series:
            self.create_text(w / 2, h / 2, text=getattr(self, "warning", "") or t("selecione um item"),
                             fill=COLOR["empty"])
            return
        x0, x1, y0, y1 = 42, w - 10, 10, h - 24
        vals = [v for s, _, _ in self.series for v in s if v == v]
        top = math.ceil((max(vals) + 3) / 6) * 6
        bottom = top - 48
        f0, f1 = math.log(self.tap_grid[0]), math.log(self.tap_grid[-1])

        def X(f):
            return x0 + (math.log(f) - f0) / (f1 - f0) * (x1 - x0)

        def Y(d):
            return y0 + (top - max(bottom, min(top, d))) / (top - bottom) * (y1 - y0)

        for f in (50, 100, 200, 500, 1000, 2000, 5000, 10000):
            if self.tap_grid[0] <= f <= self.tap_grid[-1]:
                self.create_line(X(f), y0, X(f), y1, fill=COLOR["tap_grid"])
                self.create_text(X(f), y1 + 10, text=f"{f // 1000}k" if f >= 1000 else str(f),
                                 fill=COLOR["hint"], font=("Segoe UI", 8))
        for d in range(int(bottom), int(top) + 1, 12):
            self.create_line(x0, Y(d), x1, Y(d), fill=COLOR["tap_grid"])
            self.create_text(x0 - 4, Y(d), text=f"{d}", anchor="e", fill=COLOR["hint"], font=("Segoe UI", 8))
        self.create_rectangle(x0, y0, x1, y1, outline=COLOR["axis"])
        ly = y0 + 8
        for s, color, lbl_text in self.series:
            pts = []
            for f, v in zip(self.tap_grid, s):
                if v == v:
                    pts += [X(f), Y(v)]
            if len(pts) >= 4:
                self.create_line(*pts, fill=color, width=2)
            self.create_line(x1 - 150, ly, x1 - 132, ly, fill=color, width=2)
            self.create_text(x1 - 128, ly, text=lbl_text, anchor="w", fill=COLOR["legend"], font=("Segoe UI", 8))
            ly += 14
        self.create_text(x0 + 4, y0 + 2, text="dB", anchor="nw", fill=COLOR["hint"], font=("Segoe UI", 8))


# ---------------------------------------------------------------- window
class Loader(tk.Tk):
    def __init__(self, initial_project=None, state=None):
        """state: dict kept by _switch_language, to rebuild the window in another language."""
        global TITLE_TEXT
        super().__init__()
        self.cfg = load_config()
        i18n.define(self.cfg.get("language") or i18n.system_language())
        self.theme = self.cfg.get("theme") if self.cfg.get("theme") in THEME_NAMES else "system"
        COLOR.clear()
        COLOR.update(THEMES[system_theme() if self.theme == "system" else self.theme])
        TITLE_TEXT = t("PedalForge - loader de IRs Zoom G3/G5")
        self.title(f"{TITLE_TEXT} {VERSION}")
        self._set_icon()
        self.geometry(state["win_geometry"] if state else "1180x800")
        self.minsize(1000, 700)
        self.pedal = pedals.by_id(self.cfg.get("pedal")) or pedals.G3     # until an updater is read
        self.model = core.Model.load(self.pedal.model)
        self.fw = None
        self.project = core.Project()
        self.cache = {}                     # IR key -> process() result
        self.fits = {}                   # n_cab -> fit_cab() result
        self.msg_queue = queue.Queue()
        self.occupied = False
        self.flashing = False               # FlashDialog is writing to the pedal
        self.dirty = False
        self.last_bin = None
        self.sel_ir = None
        self.sel_cab = None
        self.reopen = None
        self._editing = False
        self._build()
        self.after(100, self._pump_queue)
        if state:
            for k in ("project", "cache", "fits", "dirty", "last_bin"):
                setattr(self, k, state[k])
            if state["fw"]:
                self._use_fw(state["fw"])
            for line in state["log"]:
                self.log_write(line)
        else:
            up = self.cfg.get("updater")
            if up and Path(up).exists():
                self._load_updater(up, quiet=True)
            elif up:                                 # moved or deleted: say so, or the buttons stay off with no reason
                self.lbl_updater.configure(text=t("✗ arquivo não encontrado"), style="Error.TLabel")
                self.log_write(t("O updater salvo não existe mais: {p}\nUse \"Procurar...\" para indicar onde ele está agora.",
                                 p=up))
            if initial_project:
                self._open_project(initial_project)
        self._refresh_all()
        if not state:
            import updates
            updated_from = updates.cleanup_after_update()
            if updated_from:
                self.log_write(t("atualizado da versão {old} para a {new}", old=updated_from, new=VERSION))
                self.after(300, lambda: messagebox.showinfo(TITLE_TEXT, t(
                    "PedalForge atualizado para a versão {new}.", new=VERSION)))
        if state and state.get("update"):
            self._show_update(state["update"])
        elif not state and self.cfg.get("check_updates", True):
            self._check_updates()
        if state and state["sel_ir"] is not None and self.project.irs:
            self._select_index(state["sel_ir"])
        if state:
            self.nb.select(state["tab"])
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _switch_language(self):
        new = next(k for k, v in i18n.LANGUAGES.items() if v == self.var_language.get())
        if new == i18n.LANG:
            return
        if self.occupied:
            messagebox.showinfo(TITLE_TEXT, t("Espere a tarefa atual terminar."))
            self.var_language.set(i18n.LANGUAGES[i18n.LANG])
            return
        self.cfg["language"] = new
        self._reopen()

    def _switch_theme(self):
        new = THEME_NAMES[[t(THEME_TEXT[n]) for n in THEME_NAMES].index(self.var_theme.get())]
        if new == self.theme:
            return
        if self.occupied:
            messagebox.showinfo(TITLE_TEXT, t("Espere a tarefa atual terminar."))
            self.var_theme.set(t(THEME_TEXT[self.theme]))
            return
        self.cfg["theme"] = new
        self._reopen()

    def _reopen(self):
        """Rebuilds the window (new language or theme), keeping the project and the log."""
        save_config(self.cfg)
        self.reopen = dict(project=self.project, cache=self.cache, fits=self.fits, dirty=self.dirty,
                            last_bin=self.last_bin, fw=self.fw, sel_ir=self.sel_ir,
                            tab=self.nb.index("current"), win_geometry=self.geometry(),
                            log=self.log.get("1.0", "end-1c").splitlines(), update=self.update_info)
        self.destroy()

    def _set_icon(self):
        """PedalForge's icon (loader/icon.ico) on this window and its dialogs, and on the taskbar
        also when running from the source code (otherwise Windows groups it under Python's icon)."""
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PedalForge.Loader")
        except Exception:                                        # noqa: BLE001
            pass
        ico = HERE / "icon.ico"
        if ico.exists():
            try:
                self.iconbitmap(default=str(ico))
            except tk.TclError:
                pass

    # ------------------------------------------------------------ new version
    def _check_updates(self):
        """Asks GitHub in the background; a newer release shows the bar above the tabs."""
        import updates

        def run():
            info = updates.newer()
            if info:
                self.msg_queue.put(("end", lambda: self._show_update(info)))
        threading.Thread(target=run, daemon=True).start()

    def _show_update(self, info):
        import updates
        if self.cfg.get("skip_version") == info["version"]:
            return
        self.update_info = info
        bar = self.update_bar
        for w in bar.winfo_children():
            w.destroy()
        if updates.packaged():
            txt = t("Nova versão {new} disponível (você está com a {current}).", new=info["version"], current=VERSION)
        else:
            txt = t("Nova versão {new} disponível (você está com a {current}). Atualize o código (git pull) "
                    "ou baixe a versão nova.", new=info["version"], current=VERSION)
        ttk.Label(bar, text=txt, style="Aviso.TLabel").pack(side="left", fill="x", expand=True)
        if updates.can_self_update(info) is None:
            ttk.Button(bar, text=t("Atualizar"), command=lambda: self._self_update(info)).pack(side="left",
                                                                                         padx=(6, 0))
            ttk.Button(bar, text=t("Ver novidades..."), command=lambda: self._open_release(info)).pack(side="left",
                                                                                                padx=(6, 0))
        else:
            ttk.Button(bar, text=t("Baixar..."), command=lambda: self._open_release(info)).pack(side="left",
                                                                                         padx=(6, 0))
        ttk.Button(bar, text=t("Agora não"), command=self._hide_update).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text=t("Pular esta versão"), command=lambda: self._skip_update(info)).pack(side="left",
                                                                                                 padx=(6, 0))
        bar.pack(fill="x", before=self.nb)
        self.log_write(t("nova versão disponível: {new} ({url})", new=info["version"], url=info["url"]))

    def _self_update(self, info):
        """Downloads, checks and installs the new version; the loader closes and the new one opens."""
        import updates
        if self.occupied:
            messagebox.showinfo(TITLE_TEXT, t("Espere a tarefa atual terminar."))
            return
        if not messagebox.askokcancel(TITLE_TEXT, t(
                "Atualizar para a versão {new}?\n\nO loader baixa a versão nova do GitHub, confere o arquivo "
                "(SHA-256), fecha e abre de novo já atualizado. A versão atual fica guardada até a nova abrir.",
                new=info["version"])):
            return
        if self.dirty and (self.project.irs or self.project.cabs) and not messagebox.askyesno(
                TITLE_TEXT, t("Há alterações que não foram salvas nem geradas. Atualizar mesmo assim?")):
            return

        def end(staging, e):
            if e:
                self.log_write(t("atualização: erro: {error}", error=e))
                messagebox.showerror(TITLE_TEXT, t("A atualização não foi feita (nada mudou):\n{error}", error=e))
                return
            try:
                updates.start_apply(staging)
            except Exception as ex:                              # noqa: BLE001
                messagebox.showerror(TITLE_TEXT, t("A atualização não foi feita (nada mudou):\n{error}", error=ex))
                return
            self.destroy()                                       # apply_update.py waits for this
        self._task(lambda: updates.download(info, log=lambda p: self._log_thread(t("baixando: {p}", p=p))), end,
                   t("baixando a versão {new}...", new=info["version"]))

    def _open_release(self, info):
        import webbrowser
        webbrowser.open(info["url"])

    def _hide_update(self):
        self.update_bar.pack_forget()
        self.update_info = None

    def _skip_update(self, info):
        self.cfg["skip_version"] = info["version"]
        save_config(self.cfg)
        self._hide_update()

    def _dark_style(self, st):
        """Dark theme: 'clam' recolored (the Windows 'vista' theme ignores colors)."""
        c = COLOR
        st.theme_use("clam")
        self.configure(background=c["bg_color"])
        st.configure(".", background=c["bg_color"], foreground=c["text"], fieldbackground=c["panel"],
                     bordercolor=c["border"], darkcolor=c["bg_color"], lightcolor=c["bg_color"], troughcolor=c["panel"],
                     selectbackground=c["selection"], selectforeground="#ffffff", insertcolor=c["text"],
                     focuscolor=c["border"], arrowcolor=c["text"])
        st.map(".", foreground=[("disabled", c["disabled"])])
        st.configure("TButton", background=c["button"], lightcolor=c["button"], darkcolor=c["button"], padding=(6, 1))
        st.map("TButton", background=[("disabled", c["bg_color"]), ("pressed", c["selection"]),
                                      ("active", c["active_button"])],
               lightcolor=[("active", c["active_button"])], darkcolor=[("active", c["active_button"])])
        for w in ("TEntry", "TCombobox"):
            st.configure(w, fieldbackground=c["panel"], foreground=c["text"], background=c["button"],
                         lightcolor=c["panel"], darkcolor=c["panel"])
            st.map(w, fieldbackground=[("readonly", c["panel"]), ("disabled", c["bg_color"])],
                   foreground=[("disabled", c["disabled"])], selectbackground=[("readonly", c["panel"])],
                   selectforeground=[("readonly", c["text"])], background=[("active", c["active_button"])])
        self.option_add("*TCombobox*Listbox.background", c["panel"])
        self.option_add("*TCombobox*Listbox.foreground", c["text"])
        self.option_add("*TCombobox*Listbox.selectBackground", c["selection"])
        self.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
        st.configure("Treeview", background=c["panel"], fieldbackground=c["panel"], foreground=c["text"],
                     lightcolor=c["border"], darkcolor=c["border"])
        st.map("Treeview", background=[("selected", c["selection"])], foreground=[("selected", "#ffffff")])
        st.configure("Treeview.Heading", background=c["button"], foreground=c["text"], lightcolor=c["button"],
                     darkcolor=c["button"], bordercolor=c["border"])
        st.map("Treeview.Heading", background=[("active", c["active_button"])])
        st.configure("TNotebook", background=c["bg_color"], bordercolor=c["border"], lightcolor=c["bg_color"],
                     darkcolor=c["bg_color"])
        st.configure("TNotebook.Tab", background=c["button"], foreground=c["text2"], lightcolor=c["button"],
                     bordercolor=c["border"], padding=(10, 2))
        st.map("TNotebook.Tab", background=[("selected", c["bg_color"]), ("active", c["active_button"])],
               foreground=[("selected", c["text"])], lightcolor=[("selected", c["bg_color"])])
        st.configure("TLabelframe", background=c["bg_color"], bordercolor=c["border"], lightcolor=c["bg_color"],
                     darkcolor=c["bg_color"])
        st.configure("TLabelframe.Label", background=c["bg_color"], foreground=c["text"])
        st.configure("TCheckbutton", indicatorbackground=c["panel"], indicatorforeground=c["text"])
        st.map("TCheckbutton", background=[("active", c["bg_color"])],
               indicatorbackground=[("selected", c["selection"]), ("active", c["active_button"])])
        st.configure("TProgressbar", background=c["selection"], troughcolor=c["panel"], lightcolor=c["selection"],
                     darkcolor=c["selection"], bordercolor=c["border"])
        st.configure("Vertical.TScrollbar", background=c["button"], troughcolor=c["bg_color"], arrowcolor=c["text"])
        self._dark_title_bar()

    def _dark_title_bar(self):
        """Dark Windows title bar (Windows 10 2004+ / 11); ignored elsewhere."""
        try:
            import ctypes
            self.update_idletasks()                              # creates the window before it is shown
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            v = ctypes.c_int(1)
            for attr in (20, 19):                                # DWMWA_USE_IMMERSIVE_DARK_MODE (new, old)
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v)) == 0:
                    break
        except Exception:                                        # noqa: BLE001
            pass

    # ------------------------------------------------------------ layout
    def _build(self):
        st = ttk.Style(self)
        if COLOR["bg_color"]:
            self._dark_style(st)
        elif "vista" in st.theme_names():
            st.theme_use("vista")
        st.configure("Aviso.TLabel", background=COLOR["warning_bg"], foreground=COLOR["warning_fg"], padding=6)
        st.configure("Ok.TLabel", foreground=COLOR["ok"])
        st.configure("Error.TLabel", foreground=COLOR["error"])
        st.configure("Titulo.TLabel", font=("Segoe UI", 10, "bold"))

        top_frame = ttk.Frame(self, padding=(10, 8, 10, 0))
        top_frame.pack(fill="x")
        ttk.Label(top_frame, text=t("Updater oficial (G3 2.10 ou G5 1.20):")).pack(side="left")
        self.var_updater = tk.StringVar(value=self.cfg.get("updater", ""))
        ttk.Entry(top_frame, textvariable=self.var_updater, state="readonly").pack(side="left", fill="x",
                                                                               expand=True, padx=6)
        ttk.Button(top_frame, text=t("Procurar..."), command=self._pick_updater).pack(side="left")
        self.lbl_updater = ttk.Label(top_frame, text="", width=30)
        self.lbl_updater.pack(side="left", padx=(8, 0))
        self.var_language = tk.StringVar(value=i18n.LANGUAGES[i18n.LANG])
        cb = ttk.Combobox(top_frame, textvariable=self.var_language, values=list(i18n.LANGUAGES.values()),
                          state="readonly", width=10)
        cb.pack(side="right")
        cb.bind("<<ComboboxSelected>>", lambda e: self._switch_language())
        ttk.Label(top_frame, text=t("Idioma:")).pack(side="right", padx=(12, 4))
        self.var_theme = tk.StringVar(value=t(THEME_TEXT[self.theme]))
        cb = ttk.Combobox(top_frame, textvariable=self.var_theme, values=[t(THEME_TEXT[n]) for n in THEME_NAMES],
                          state="readonly", width=9)
        cb.pack(side="right")
        cb.bind("<<ComboboxSelected>>", lambda e: self._switch_theme())
        ttk.Label(top_frame, text=t("Tema:")).pack(side="right", padx=(12, 4))

        self.update_bar = ttk.Frame(self, padding=(10, 6, 10, 0))      # shown by _show_update
        self.update_info = None
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=10, pady=8)
        self.lbl_aviso = ttk.Label(self, style="Aviso.TLabel", wraplength=1100)
        self._show_notice()
        self.nb.add(self._irs_tab(self.nb), text=t("  CabIR: IRs  "))
        self.nb.add(self._cabs_tab(self.nb), text=t("  IR no lugar de um CAB  "))

        mem = ttk.LabelFrame(self, text=t("Memória"), padding=(8, 4))
        mem.pack(fill="x", padx=10)
        self.bar = tk.Canvas(mem, height=30, background=COLOR["panel"], highlightthickness=1,
                               highlightbackground=COLOR["border"])
        self.bar.pack(fill="x")
        self.bar.bind("<Configure>", lambda e: self._draw_bar())
        self.lbl_mem = ttk.Label(mem, text="")
        self.lbl_mem.pack(anchor="w", pady=(4, 0))
        self.lbl_mem2 = ttk.Label(mem, text="", foreground=COLOR["text2"])
        self.lbl_mem2.pack(anchor="w")

        base = ttk.Frame(self, padding=(10, 6))
        base.pack(fill="x")
        ttk.Button(base, text=t("Abrir projeto..."), command=self._open_project).pack(side="left")
        ttk.Button(base, text=t("Salvar projeto..."), command=self._save_project).pack(side="left", padx=6)
        self.btn_send = ttk.Button(base, text=t("Enviar para a pedaleira..."), command=self._send)
        self.btn_send.pack(side="right")
        self.btn_generate = ttk.Button(base, text=t("Gerar .bin"), command=self._generate)
        self.btn_generate.pack(side="right", padx=6)
        self.btn_editshare = ttk.Button(base, text=t("Instalar no Edit&Share..."), command=self._install_editshare)
        self.btn_editshare.pack(side="right", padx=(0, 6))
        ttk.Button(base, text=t("Trocar pasta..."), command=self._change_output).pack(side="right")
        self.lbl_output = ttk.Label(base, text="", foreground=COLOR["text2"])
        self.lbl_output.pack(side="right", padx=(10, 6))
        self._show_output()
        self.progress = ttk.Progressbar(base, mode="indeterminate", length=160)
        self.progress.pack(side="right", padx=10)

        logf = ttk.Frame(self, padding=(10, 0, 10, 10))
        logf.pack(fill="x")
        self.log = tk.Text(logf, height=6, wrap="word", font=("Consolas", 9), state="disabled",
                           background=COLOR["log"], foreground=COLOR["text"], insertbackground=COLOR["text"])
        if COLOR["bg_color"]:
            self.log.configure(relief="flat", highlightthickness=1, highlightbackground=COLOR["border"],
                               highlightcolor=COLOR["border"])
        self.log.pack(fill="x")

    def _irs_tab(self, nb):
        f = ttk.Frame(nb, padding=8)
        left = ttk.Frame(f)
        left.pack(side="left", fill="both", expand=True)
        cols = ("n", "filename", "name", "taps", "channel", "bytes")
        self.tv_irs = ttk.Treeview(left, columns=cols, show="headings", selectmode="browse", height=12)
        for c, heading, w, a in (("n", t("Knob"), 50, "center"), ("filename", t("Arquivo"), 260, "w"),
                             ("name", t("Nome no display"), 200, "w"), ("taps", t("Pontos"), 70, "center"),
                             ("channel", t("Canal"), 80, "center"), ("bytes", t("Ocupa"), 80, "e")):
            self.tv_irs.heading(c, text=heading)
            self.tv_irs.column(c, width=w, anchor=a, stretch=c in ("filename", "name"))
        self.tv_irs.pack(fill="both", expand=True)
        self.tv_irs.bind("<<TreeviewSelect>>", lambda e: self._select_ir())
        self.tv_irs.bind("<Delete>", lambda e: self._remove_ir())
        bt = ttk.Frame(left)
        bt.pack(fill="x", pady=(6, 0))
        ttk.Button(bt, text=t("Adicionar IRs..."), command=self._add_irs).pack(side="left")
        ttk.Button(bt, text=t("Remover"), command=self._remove_ir).pack(side="left", padx=6)
        ttk.Button(bt, text=t("▲ Subir"), command=lambda: self._move_ir(-1)).pack(side="left")
        ttk.Button(bt, text=t("▼ Descer"), command=lambda: self._move_ir(1)).pack(side="left", padx=6)
        ttk.Label(bt, text=t("Todos com:")).pack(side="left", padx=(16, 4))
        for p in core.TAPS:
            ttk.Button(bt, text=str(p), width=5, command=lambda p=p: self._all_taps(p)).pack(side="left")

        right_pane = ttk.LabelFrame(f, text=t("IR selecionado"), padding=8)
        right_pane.pack(side="left", fill="both", padx=(10, 0))
        self.ed_irs = right_pane
        self.var_lines = [tk.StringVar() for _ in range(3)]
        for j in range(3):
            lim = core.LIMITS[j]
            vcmd = (self.register(lambda s, lim=lim: len(s) <= lim), "%P")
            ttk.Label(right_pane, text=t("Linha {n}:", n=j + 1)).grid(row=j, column=0, sticky="w", pady=2)
            e = ttk.Entry(right_pane, textvariable=self.var_lines[j], width=lim + 2, validate="key", validatecommand=vcmd,
                          font=("Consolas", 10))
            e.grid(row=j, column=1, sticky="w", pady=2)
            ttk.Label(right_pane, text=t("até {n}", n=lim), foreground=COLOR["hint"]).grid(row=j, column=2, sticky="w", padx=4)
            self.var_lines[j].trace_add("write", lambda *a: self._edit_ir())
        ttk.Label(right_pane, text=t("(sem acentos; a linha 2 é curta para não invadir o display)"),
                  foreground=COLOR["hint"]).grid(row=3, column=0, columnspan=3, sticky="w")
        ttk.Label(right_pane, text=t("Pontos:")).grid(row=4, column=0, sticky="w", pady=(8, 2))
        self.var_taps = tk.StringVar()
        cb = ttk.Combobox(right_pane, textvariable=self.var_taps, values=[str(p) for p in core.TAPS],
                          state="readonly", width=8)
        cb.grid(row=4, column=1, sticky="w", pady=(8, 2))
        cb.bind("<<ComboboxSelected>>", lambda e: self._edit_ir())
        ttk.Label(right_pane, text=t("Canal:")).grid(row=5, column=0, sticky="w", pady=2)
        self.var_channel = tk.StringVar()
        cb = ttk.Combobox(right_pane, textvariable=self.var_channel, values=[t(core.CHANNEL_TEXT[c]) for c in core.CHANNELS], state="readonly",
                          width=10)
        cb.grid(row=5, column=1, sticky="w", pady=2)
        cb.bind("<<ComboboxSelected>>", lambda e: self._edit_ir())
        self.var_norm = tk.BooleanVar()
        self.var_trim = tk.BooleanVar()
        ttk.Checkbutton(right_pane, text=t("Igualar volume (200 Hz-3 kHz em 0 dB)"), variable=self.var_norm,
                        command=self._edit_ir).grid(row=6, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Checkbutton(right_pane, text=t("Cortar silêncio do início"), variable=self.var_trim,
                        command=self._edit_ir).grid(row=7, column=0, columnspan=3, sticky="w")
        self.lbl_info_ir = ttk.Label(right_pane, text="", foreground=COLOR["legend"], justify="left", wraplength=360)
        self.lbl_info_ir.grid(row=8, column=0, columnspan=3, sticky="w", pady=(8, 4))
        self.ir_chart = Chart(right_pane, width=380, height=230)
        self.ir_chart.grid(row=9, column=0, columnspan=3, sticky="nsew")
        right_pane.rowconfigure(9, weight=1)
        return f

    def _cabs_tab(self, nb):
        f = ttk.Frame(nb, padding=8)
        left = ttk.Frame(f)
        left.pack(side="left", fill="both", expand=True)
        ttk.Label(left, wraplength=640, foreground=COLOR["text3"], text=t(
            "Troca a resposta de um dos 22 gabinetes (CAB) dos amps por uma aproximação do IR. Não ocupa espaço "
            "na memória, mas o CAB só tem 6 filtros: compare a curva do ajuste com a do IR antes de usar.")
        ).pack(anchor="w", pady=(0, 6))
        cols = ("n", "original", "ir", "error", "label")
        self.tv_cabs = ttk.Treeview(left, columns=cols, show="headings", selectmode="browse", height=14)
        for c, heading, w, a in (("n", "CAB", 45, "center"), ("original", t("No display (original)"), 170, "w"),
                             ("ir", t("IR no lugar"), 230, "w"), ("error", t("Erro RMS"), 75, "center"),
                             ("label", t("Rótulo novo"), 150, "w")):
            self.tv_cabs.heading(c, text=heading)
            self.tv_cabs.column(c, width=w, anchor=a, stretch=c in ("ir", "original"))
        self.tv_cabs.pack(fill="both", expand=True)
        self.tv_cabs.bind("<<TreeviewSelect>>", lambda e: self._select_cab())
        bt = ttk.Frame(left)
        bt.pack(fill="x", pady=(6, 0))
        ttk.Button(bt, text=t("Escolher IR..."), command=self._pick_cab_ir).pack(side="left")
        ttk.Button(bt, text=t("Desfazer troca"), command=self._clear_cab).pack(side="left", padx=6)
        ttk.Button(bt, text=t("Ajustar agora"), command=self._fit_selected_cab).pack(side="left")

        right_pane = ttk.LabelFrame(f, text=t("CAB selecionado"), padding=8)
        right_pane.pack(side="left", fill="both", padx=(10, 0))
        ttk.Label(right_pane, text=t("Canal do IR:")).grid(row=0, column=0, sticky="w")
        self.var_cab_channel = tk.StringVar(value=t(core.CHANNEL_TEXT["left"]))
        cb = ttk.Combobox(right_pane, textvariable=self.var_cab_channel, values=[t(core.CHANNEL_TEXT[c]) for c in core.CHANNELS],
                          state="readonly", width=10)
        cb.grid(row=0, column=1, sticky="w", pady=2)
        cb.bind("<<ComboboxSelected>>", lambda e: self._edit_cab())
        self.var_keep = tk.BooleanVar(value=True)
        ttk.Checkbutton(right_pane, text=t("Manter o rótulo original no display"), variable=self.var_keep,
                        command=self._edit_cab).grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 2))
        ttk.Label(right_pane, foreground=COLOR["hint"], wraplength=360, justify="left", text=t(
            "O rótulo do CAB só pode usar textos que já existem no firmware (nomes de efeitos, CABs, etc.).")
        ).grid(row=2, column=0, columnspan=3, sticky="w")
        self.var_label = [tk.StringVar() for _ in range(3)]
        self.cb_label = []
        for j in range(3):
            ttk.Label(right_pane, text=t("Linha {n}:", n=j + 1)).grid(row=3 + j, column=0, sticky="w", pady=2)
            cb = ttk.Combobox(right_pane, textvariable=self.var_label[j], width=14)
            cb.grid(row=3 + j, column=1, sticky="w", pady=2)
            cb.bind("<<ComboboxSelected>>", lambda e: self._edit_cab())
            cb.bind("<FocusOut>", lambda e: self._edit_cab())
            cb.bind("<Return>", lambda e: self._edit_cab())
            self.cb_label.append(cb)
        self.lbl_info_cab = ttk.Label(right_pane, text="", wraplength=360, justify="left")
        self.lbl_info_cab.grid(row=6, column=0, columnspan=3, sticky="w", pady=(8, 4))
        self.cab_chart = Chart(right_pane, width=380, height=260)
        self.cab_chart.grid(row=7, column=0, columnspan=3, sticky="nsew")
        right_pane.rowconfigure(7, weight=1)
        return f

    def _show_notice(self):
        """Yellow banner while the pedal's CabIR model has not been tested on a real pedal."""
        if self.model.tested:
            self.lbl_aviso.pack_forget()
            return
        self.lbl_aviso.configure(text=t(
            "Atenção: esta versão do CabIR para a {pedal} (montada pelo loader, até {n} IRs) ainda não foi gravada "
            "num pedal real. Antes de gravar, faça o backup da flash e tenha à mão uma imagem que já funcionou ou o "
            "updater original para voltar.", pedal=self.pedal.name, n=self.model.nir_max))
        self.lbl_aviso.pack(fill="x", padx=10, pady=(8, 0), before=self.nb)

    # ------------------------------------------------------------ log / tasks
    def log_write(self, txt):
        if DEBUG:
            print(txt, flush=True)
        self.log.configure(state="normal")
        self.log.insert("end", txt + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _pump_queue(self):
        try:
            while True:
                kind, item = self.msg_queue.get_nowait()
                if kind == "log":
                    self.log_write(item)
                elif kind == "end":
                    item()
        except queue.Empty:
            pass
        self.after(100, self._pump_queue)

    def _task(self, func, on_done, description):
        """Runs func() in a thread; on_done(result, error) comes back on the window thread."""
        if self.occupied:
            messagebox.showinfo(TITLE_TEXT, t("Espere a tarefa atual terminar."))
            return
        self.occupied = True
        self.progress.start(12)
        self.log_write(description)

        def run():
            try:
                r, e = func(), None
            except Exception as ex:                              # noqa: BLE001
                r, e = None, ex

            def end():
                self.occupied = False
                self.progress.stop()
                on_done(r, e)
                self._update_buttons()
            self.msg_queue.put(("end", end))
        threading.Thread(target=run, daemon=True).start()

    def _log_thread(self, txt):
        self.msg_queue.put(("log", txt))

    # ------------------------------------------------------------ updater
    def _pick_updater(self):
        p = filedialog.askopenfilename(
            title=t("Escolha o updater oficial da pedaleira (G3: Zoom G3v2 G3X System v2.10 Updater.exe; "
                    "G5: Zoom G5 System v1.20 Updater.exe)"),
            filetypes=[(t("Updater da Zoom"), "*.exe"), (t("Todos"), "*.*")],
            initialdir=str(Path(self.var_updater.get()).parent) if self.var_updater.get() else None)
        if p:
            self._load_updater(p)

    def _load_updater(self, p, quiet=False):
        try:
            fw = core.Firmware(p)
            fw.art()
        except Exception as e:                                   # noqa: BLE001
            self.lbl_updater.configure(text=t("✗ não confere"), style="Error.TLabel")
            if not quiet:
                messagebox.showerror(TITLE_TEXT, str(e))
            return
        self.var_updater.set(str(p))
        self.cfg["updater"] = str(p)
        save_config(self.cfg)
        self._use_fw(fw)

    def _use_fw(self, fw):
        swap = self.fw is not None and fw.pedal is not self.pedal
        self.fw, self.pedal = fw, fw.pedal
        self.model = fw.model()
        if swap:                                    # the last .bin and the CAB fits were for the other pedal
            self.last_bin, self.fits = None, {}
            self.log_write(t("Pedaleira trocada: agora {pedal}. Gere o .bin de novo antes de enviar.",
                           pedal=self.pedal.title_text))
        self.cfg["pedal"] = self.pedal.id
        save_config(self.cfg)
        self.title(f"{TITLE_TEXT} {VERSION} - {self.pedal.title_text}")
        self._show_notice()
        self.var_updater.set(str(fw.path))
        self.lbl_updater.configure(text=t("✓ {pedal} original conferido", pedal=self.pedal.title_text), style="Ok.TLabel")
        texts = fw.firmware_texts()
        for cb in self.cb_label:
            cb.configure(values=texts)
        self._refresh_all()

    # ------------------------------------------------------------ IRs
    def _key(self, ir):
        return (ir.path, ir.taps, ir.channel, ir.normalize, ir.trim_start)

    def _processed(self, ir):
        k = self._key(ir)
        if k not in self.cache:
            self.cache[k] = core.process(ir)
        return self.cache[k]

    def _add_irs(self):
        free_bytes = self.model.nir_max - len(self.project.irs)
        if free_bytes <= 0:
            messagebox.showinfo(TITLE_TEXT, t("O CabIR aceita no máximo {n} IRs.", n=self.model.nir_max))
            return
        ps = filedialog.askopenfilenames(title=t("Escolha os IRs (.wav)"), filetypes=[("IR (.wav)", "*.wav"),
                                                                                       (t("Todos"), "*.*")],
                                         initialdir=self.cfg.get("ir_folder"))
        if not ps:
            return
        self.cfg["ir_folder"] = str(Path(ps[0]).parent)
        save_config(self.cfg)
        if len(ps) > free_bytes:
            messagebox.showwarning(TITLE_TEXT, t("Só cabem mais {n} IR(s); os outros foram ignorados.", n=free_bytes))
            ps = ps[:free_bytes]
        space = self._space()
        for p in ps:
            taps = 1024 if space["free"] >= 2048 else 512 if space["free"] >= 1024 else 256
            ir = core.IR(p, lines=core.suggested_name(p), taps=taps)
            try:
                self._processed(ir)
            except Exception as e:                               # noqa: BLE001
                messagebox.showerror(TITLE_TEXT, f"{Path(p).name}:\n{e}")
                continue
            self.project.irs.append(ir)
            space = self._space()
            self.log_write(t("+ {filename} ({taps} pontos)", filename=Path(p).name, taps=taps))
        self._changed()
        if self.project.irs:
            self._select_index(len(self.project.irs) - 1)

    def _remove_ir(self):
        if self.sel_ir is None:
            return
        i = self.sel_ir
        del self.project.irs[i]
        self.sel_ir = None
        self._changed()
        if self.project.irs:
            self._select_index(min(i, len(self.project.irs) - 1))
        else:
            self._select_ir()

    def _move_ir(self, d):
        i = self.sel_ir
        if i is None or not 0 <= i + d < len(self.project.irs):
            return
        irs = self.project.irs
        irs[i], irs[i + d] = irs[i + d], irs[i]
        self._changed()
        self._select_index(i + d)

    def _all_taps(self, p):
        for ir in self.project.irs:
            ir.taps = p
        self._changed()
        if self.sel_ir is not None:
            self._select_index(self.sel_ir)

    def _select_index(self, i):
        iid = str(i)
        if self.tv_irs.exists(iid):
            self.tv_irs.selection_set(iid)
            self.tv_irs.see(iid)
        self._select_ir()

    def _select_ir(self):
        s = self.tv_irs.selection()
        self.sel_ir = int(s[0]) if s else None
        self._editing = True
        if self.sel_ir is None:
            for v in self.var_lines:
                v.set("")
            self.lbl_info_ir.configure(text="")
            self.ir_chart.show([], [], t("adicione IRs e selecione um"))
        else:
            ir = self.project.irs[self.sel_ir]
            for v, lin in zip(self.var_lines, ir.lines):
                v.set(lin)
            self.var_taps.set(str(ir.taps))
            self.var_channel.set(t(core.CHANNEL_TEXT[ir.channel]))
            self.var_norm.set(ir.normalize)
            self.var_trim.set(ir.trim_start)
            self._show_ir(ir)
        self._editing = False

    def _edit_ir(self):
        if self._editing or self.sel_ir is None:
            return
        ir = self.project.irs[self.sel_ir]
        ir.lines = [v.get() for v in self.var_lines]
        try:
            ir.taps = int(self.var_taps.get())
        except ValueError:
            pass
        ir.channel = self._channel(self.var_channel.get()) or ir.channel
        ir.normalize = self.var_norm.get()
        ir.trim_start = self.var_trim.get()
        self._changed(keep_selection=True)
        self._show_ir(ir)

    def _show_ir(self, ir):
        try:
            r = self._processed(ir)
        except Exception as e:                                   # noqa: BLE001
            self.lbl_info_ir.configure(text=t("Erro: {error}", error=e))
            self.ir_chart.show([], [], t("erro ao ler o IR"))
            return
        error = core.validate_lines(ir.lines)
        tail_cut = r["tail_pct"]
        warning = t("  (perde pouco)" if tail_cut < 1 else "  (perde parte do som: considere mais pontos)"
                  if tail_cut < 5 else "  (perde bastante: use mais pontos)")
        txt = "\n".join((
            ir.file_name(),
            t("Original: {ms:.0f} ms, {fs} Hz, {channels} canal(is)", ms=r["duration_ms"], fs=r["fs"], channels=r["channels"]),
            t("Usando {taps} pontos = {ms:.1f} ms, ocupa {size}", taps=ir.taps, ms=1000 * ir.taps / core.FS,
              size=fmt_b(2 * ir.taps)),
            t("Energia cortada no fim: {tail_cut:.2f}%{warning}", tail_cut=tail_cut, warning=warning),
            t("Erro de quantização (int16): {error:.0f} dB", error=r["q_error_db"])))
        if error:
            txt += "\n" + t("Nome: {error}", error=error)
        self.lbl_info_ir.configure(text=txt, foreground=COLOR["error"] if error else COLOR["legend"])
        self.ir_chart.show(core.TAP_GRID, [(r["full_curve"], "#9aa0a6", t("IR inteiro")),
                                           (r["cut_curve"], IR_COLORS[self.sel_ir % len(IR_COLORS)],
                                            t("{taps} pontos (no pedal)", taps=ir.taps))])

    def _channel(self, shown):
        """Channel value stored in the project ('left'...) from the text shown in the combobox."""
        return next((c for c in core.CHANNELS if t(core.CHANNEL_TEXT[c]) == shown), None)

    # ------------------------------------------------------------ CABs
    def _select_cab(self):
        s = self.tv_cabs.selection()
        self.sel_cab = int(s[0]) if s else None
        self._editing = True
        swap = self.project.cabs.get(self.sel_cab) if self.sel_cab is not None else None
        self.var_cab_channel.set(t(core.CHANNEL_TEXT[swap.channel if swap else "left"]))
        self.var_keep.set(not (swap and swap.label))
        orig = self.fw.cab_names()[self.sel_cab] if (self.fw and self.sel_cab is not None) else ("", "", "")
        lbl_text = swap.label if (swap and swap.label) else list(orig)
        for v, lin in zip(self.var_label, lbl_text):
            v.set(lin)
        for cb in self.cb_label:
            cb.configure(state="disabled" if self.var_keep.get() else "normal")
        self._editing = False
        self._show_cab()

    def _pick_cab_ir(self):
        if not self.fw:
            messagebox.showinfo(TITLE_TEXT, t("Escolha o updater oficial primeiro (lá em cima)."))
            return
        if self.sel_cab is None:
            messagebox.showinfo(TITLE_TEXT, t("Selecione um CAB na lista."))
            return
        p = filedialog.askopenfilename(title=t("IR para o CAB {n}", n=self.sel_cab),
                                       filetypes=[("IR (.wav)", "*.wav"), (t("Todos"), "*.*")],
                                       initialdir=self.cfg.get("ir_folder"))
        if not p:
            return
        self.cfg["ir_folder"] = str(Path(p).parent)
        save_config(self.cfg)
        self.project.cabs[self.sel_cab] = core.CabSwap(p, channel=self._channel(self.var_cab_channel.get()) or "left")
        self.fits.pop(self.sel_cab, None)
        self._changed()
        self._fit_selected_cab()

    def _clear_cab(self):
        if self.sel_cab is not None and self.sel_cab in self.project.cabs:
            del self.project.cabs[self.sel_cab]
            self.fits.pop(self.sel_cab, None)
            self._changed()
            self._select_cab()

    def _edit_cab(self):
        if self._editing or self.sel_cab is None:
            return
        for cb in self.cb_label:
            cb.configure(state="disabled" if self.var_keep.get() else "normal")
        swap = self.project.cabs.get(self.sel_cab)
        if not swap:
            return
        channel = self._channel(self.var_cab_channel.get()) or swap.channel
        if channel != swap.channel:
            swap.channel = channel
            self.fits.pop(self.sel_cab, None)
        swap.label = None if self.var_keep.get() else [v.get() for v in self.var_label]
        self._changed()
        self._show_cab()

    def _fit_selected_cab(self):
        n = self.sel_cab
        if n is None or n not in self.project.cabs or not self.fw:
            return
        swap = self.project.cabs[n]
        fw = self.fw

        def end(r, e):
            if e:
                messagebox.showerror(TITLE_TEXT, f"CAB {n}: {e}")
                self.log_write(t("CAB {n}: erro: {error}", n=n, error=e))
                return
            if self.project.cabs.get(n) is not swap or not core.fit_still_valid(r, swap):
                self.log_write(t("CAB {n}: o IR ou o canal mudou durante o ajuste; resultado descartado", n=n))
                self._show_cab()
                return
            self.fits[n] = r
            self.log_write(t("CAB {n}: ajuste pronto, erro RMS {rms} dB (máx. {mx} dB)", n=n, rms=r["rms_error_db"],
                           mx=r["max_error_db"]))
            self._refresh_all()
        self._task(lambda: core.fit_cab(fw, swap, n), end,
                     t("CAB {n}: ajustando {filename} (alguns segundos)...", n=n, filename=Path(swap.path).name))

    def _show_cab(self):
        n = self.sel_cab
        if n is None or not self.fw:
            self.lbl_info_cab.configure(text="" if self.fw else t("Escolha o updater oficial primeiro."))
            self.cab_chart.show([], [], t("selecione um CAB"))
            return
        swap = self.project.cabs.get(n)
        adj = self.fits.get(n) if swap and core.fit_still_valid(self.fits.get(n), swap) else None
        txt = f"CAB {n}: " + " / ".join(t for t in self.fw.cab_names()[n] if t)
        color = COLOR["legend"]
        if swap:
            txt += f"\nIR: {Path(swap.path).name}"
            if swap.label:
                missing = [t for t in swap.label if not self.fw.text_exists(t)]
                error = core.validate_lines(swap.label, core.LABEL_LIMITS)
                if error or missing:
                    txt += "\n" + t("Rótulo: {error}", error=error or t("não existe no firmware: {texts}",
                                                                        texts=", ".join(missing)))
                    color = COLOR["error"]
        self.lbl_info_cab.configure(text=txt, foreground=color)
        if adj:
            self.cab_chart.show(adj["tap_grid"], [(adj["original_curve"], "#9aa0a6", t("CAB original")),
                                               (adj["target_curve"], "#2a78d6", "IR"),
                                               (adj["fit_curve"], "#e8743b",
                                                t("ajuste ({rms} dB RMS)", rms=adj["rms_error_db"]))])
        else:
            self.cab_chart.show([], [], t("sem troca neste CAB") if not swap else t("clique em 'Ajustar agora'"))

    # ------------------------------------------------------------ refresh
    def _changed(self, keep_selection=False):
        self.dirty = True
        self._refresh_all(keep_selection)

    def _space(self):
        art = len(self.fw.art()) if self.fw else core.estimated_art(self.pedal)
        return self.model.space([ir.taps for ir in self.project.irs], art)

    def _refresh_all(self, keep_selection=False):
        room = self._space()
        existing = set(self.tv_irs.get_children())
        for k, ir in enumerate(self.project.irs):
            vals = (k, ir.file_name(), " / ".join(ir.lines), ir.taps, t(ir.channel), fmt_b(2 * ir.taps))
            if str(k) in existing:
                self.tv_irs.item(str(k), values=vals)
                existing.discard(str(k))
            else:
                self.tv_irs.insert("", "end", iid=str(k), values=vals,
                                   tags=(f"c{k % len(IR_COLORS)}",))
            self.tv_irs.item(str(k), tags=(f"c{k % len(IR_COLORS)}",))
        for iid in existing:
            self.tv_irs.delete(iid)
        for k, c in enumerate(IR_COLORS):
            self.tv_irs.tag_configure(f"c{k}", foreground=c)
        names = self.fw.cab_names() if self.fw else [("?", "", "")] * core.N_CABS
        existing = set(self.tv_cabs.get_children())
        for n in range(core.N_CABS):
            swap = self.project.cabs.get(n)
            adj = self.fits.get(n) if swap and core.fit_still_valid(self.fits.get(n), swap) else None
            vals = (n, " / ".join(t for t in names[n] if t),
                    Path(swap.path).name if swap else "",
                    (f"{adj['rms_error_db']} dB" if adj else t("a ajustar")) if swap else "",
                    " / ".join(swap.label) if (swap and swap.label) else "")
            if str(n) in existing:
                self.tv_cabs.item(str(n), values=vals)
            else:
                self.tv_cabs.insert("", "end", iid=str(n), values=vals)
        self.room = room
        self._draw_bar()
        n = len(self.project.irs)
        if n > self.model.nir_max:
            self.lbl_mem.configure(text=t(
                "A {pedal} aceita no máximo {nmax} IRs no CabIR: remova {k}.", pedal=self.pedal.name,
                nmax=self.model.nir_max, k=n - self.model.nir_max), foreground=COLOR["error"])
        elif room["free"] >= 0:
            self.lbl_mem.configure(text=t(
                "Seção nova: {total} de {limit} usados, {free} livres  |  IRs: {n} de {nmax}  |  cabe mais: "
                "{a} de 1024, {b} de 512 ou {c} de 256 pontos", total=fmt_b(room["total"]), limit=fmt_b(room["limit"]),
                free=fmt_b(room["free"]), n=n, nmax=self.model.nir_max, a=room["free"] // 2048,
                b=room["free"] // 1024, c=room["free"] // 512), foreground=COLOR["text"])
        else:
            self.lbl_mem.configure(text=t(
                "NÃO CABE: faltam {short}. Diminua os pontos de algum IR ou remova um IR.",
                short=fmt_b(-room["free"])), foreground=COLOR["error"])
        self.lbl_mem2.configure(text=t(
            "Fixo do CabIR (interface, filtros, banco e nomes): {fixed}  |  arte do display: {art}  |  código de "
            "áudio na área do Bomber: {code} de {limit}  |  trocas de CAB: {cabs} (0 B)", fixed=fmt_b(room["fixed"]),
            art=fmt_b(room["art"]), code=fmt_b(room["code"]), limit=fmt_b(room["code_limit"]),
            cabs=len(self.project.cabs)))
        if self.sel_cab is not None:
            self._show_cab()
        self._update_buttons()

    def _draw_bar(self):
        c = self.bar
        c.delete("all")
        room = getattr(self, "room", None)
        w, h = c.winfo_width(), c.winfo_height()
        if not room or w < 20:
            return
        scale = max(room["limit"], room["total"])
        x = 1.0

        def seg(n, color, lbl_text=""):
            nonlocal x
            dx = (w - 2) * n / scale
            c.create_rectangle(x, 2, x + dx, h - 2, fill=color, outline=COLOR["panel"])
            if lbl_text and dx > 34:
                c.create_text(x + dx / 2, h / 2, text=lbl_text, fill="white", font=("Segoe UI", 8, "bold"))
            x += dx

        seg(room["fixed"], FIXED_COLOR, "CabIR")
        for k, b in enumerate(room["per_ir"]):
            seg(b, IR_COLORS[k % len(IR_COLORS)], f"IR {k}")
        seg(room["art"], ART_COLOR, t("arte"))
        if room["free"] >= 0:
            seg(room["free"], COLOR["panel"])
        lim = 1 + (w - 2) * room["limit"] / scale
        c.create_line(lim, 0, lim, h, fill=OVERFLOW_COLOR if room["free"] < 0 else COLOR["mark"], width=2)

    def _update_buttons(self):
        can = bool(self.fw) and not self.occupied and (self.project.irs or self.project.cabs) \
            and self.room["free"] >= 0 and len(self.project.irs) <= self.model.nir_max
        self.btn_generate.configure(state="normal" if can else "disabled")
        self.btn_send.configure(state="normal" if (can or (self.last_bin and not self.dirty))
                                  and not self.occupied else "disabled")
        self.btn_editshare.configure(state="normal" if self._editshare_dir() and not self.occupied
                                     else "disabled")

    def _editshare_dir(self):
        """Where the Edit&Share files of the last .bin go, if that .bin is current, has CabIR IRs
        and its pedal is supported (the files are (re)made by _install_editshare)."""
        import make_cabir_zrc as es
        if not self.last_bin or self.dirty or not self.project.irs or not self.fw                 or self.fw.pedal.id not in es.MODELS:
            return None
        return Path(self.last_bin).parent / core.EDITSHARE_DIR

    def _editshare_resources(self):
        """Edit&Share's resources folder: found by itself, or chosen by the user (asked here when it
        is not found). None if it is not found and the user gives up."""
        import make_cabir_zrc as es
        res = es.find_resources(self.cfg.get("editshare_path"))
        if res:
            return res
        if not messagebox.askokcancel(TITLE_TEXT, t(
                "Não encontrei o Zoom Edit&Share neste PC.\n\nSe ele estiver instalado, indique a pasta "
                "dele (a que tem as pastas bin e resources, por exemplo ZOOM\\Edit_Share).")):
            return None
        while True:
            folder = filedialog.askdirectory(title=t("Pasta do Zoom Edit&Share"), mustexist=True)
            if not folder:
                return None
            res = es.resources_in(folder)
            if res:
                self.cfg["editshare_path"] = str(res)
                save_config(self.cfg)
                self.log_write(t("Edit&Share: pasta {p}", p=res))
                return res
            if not messagebox.askretrycancel(TITLE_TEXT, t(
                    "Esta pasta não é do Edit&Share 5 (falta resources\\G3X\\Module.xml):\n{p}", p=folder)):
                return None

    def _install_editshare(self):
        d = self._editshare_dir()
        if not d:
            return
        import make_cabir_zrc as es
        pedal = self.fw.pedal
        res = self._editshare_resources()
        if not res:
            return
        try:                                                     # the files of this bank, for this Edit&Share
            es.build(pedal.id, es.names_from_lines([ir.lines for ir in self.project.irs]), d, res)
        except Exception as e:                                   # noqa: BLE001
            messagebox.showerror(TITLE_TEXT, t("Não instalei no Edit&Share:\n{error}", error=e))
            return
        if es.is_installed(pedal.id, d, res):
            messagebox.showinfo(TITLE_TEXT, t("O Edit&Share já está com este banco de IRs."))
            return
        if not messagebox.askokcancel(TITLE_TEXT, t(
                "Instalar o CabIR no Zoom Edit&Share ({pedal}), com os nomes dos IRs deste .bin?\n\n"
                "O Windows vai pedir permissão de administrador. O Module.xml original fica guardado "
                "como Module.xml.orig.\n\nUse isto depois de gravar este .bin no pedal: o Edit&Share "
                "deve mostrar os mesmos IRs que estão no pedal.", pedal=pedal.name)):
            return

        def end(r, e):
            if e:
                self.log_write(t("Edit&Share: erro: {error}", error=e))
                messagebox.showerror(TITLE_TEXT, t("Não instalei no Edit&Share:\n{error}", error=e))
                return
            self.log_write(t("Edit&Share: CabIR instalado"))
            messagebox.showinfo(TITLE_TEXT, t("Instalado. Se o Edit&Share estiver aberto, feche e abra de novo."))
        self._task(lambda: es.install_elevated(pedal.id, d, res), end, t("instalando no Edit&Share..."))

    # ------------------------------------------------------------ project
    def _save_project(self):
        p = filedialog.asksaveasfilename(title=t("Salvar projeto"), defaultextension=".json",
                                         filetypes=[(t("Projeto do loader"), "*.json")],
                                         initialdir=self.cfg.get("project_folder"))
        if p:
            self.project.save(p)
            self.cfg["project_folder"] = str(Path(p).parent)
            save_config(self.cfg)
            self.log_write(t("projeto salvo: {p}", p=p))

    def _open_project(self, p=None):
        p = p or filedialog.askopenfilename(title=t("Abrir projeto"), filetypes=[(t("Projeto do loader"), "*.json")],
                                            initialdir=self.cfg.get("project_folder"))
        if not p:
            return
        try:
            pr = core.Project.load(p)
            missing = [ir.path for ir in pr.irs if not Path(ir.path).exists()] + \
                     [t.path for t in pr.cabs.values() if not Path(t.path).exists()]
            if missing:
                raise ValueError(t("arquivos de IR não encontrados:\n{entries}", entries="\n".join(missing)))
            for ir in pr.irs:
                self._processed(ir)
        except Exception as e:                                   # noqa: BLE001
            messagebox.showerror(TITLE_TEXT, t("Não abri o projeto:\n{error}", error=e))
            return
        self.project, self.fits, self.sel_ir = pr, {}, None
        self.cfg["project_folder"] = str(Path(p).parent)
        save_config(self.cfg)
        self.log_write(t("projeto aberto: {p}", p=p))
        for filename, before, after in pr.fits:
            self.log_write(t("nome ajustado ({filename}): {before} -> {after}", filename=filename,
                           before=" / ".join(before), after=" / ".join(after)))
        self._changed()
        if pr.fits:
            messagebox.showinfo(TITLE_TEXT, t("{n} nome(s) de IR passavam do limite de caracteres e foram encurtados. "
                                          "Confira e salve o projeto para manter os novos nomes.", n=len(pr.fits)))
        if pr.irs:
            self._select_index(0)

    # ------------------------------------------------------------ build / send
    def _check_before(self):
        for k, ir in enumerate(self.project.irs):
            error = core.validate_lines(ir.lines)
            if error:
                self.nb.select(0)
                self._select_index(k)
                messagebox.showerror(TITLE_TEXT, f"IR {k} ({ir.file_name()}): {error}")
                return False
        return True

    def _valid_output(self, folder):
        """None if the folder can be used for the output, otherwise the reason."""
        if not folder:
            return t("nenhuma pasta escolhida")
        p = Path(folder).resolve()
        if core.inside_app(p):
            return t("a pasta fica dentro do projeto PedalForge")
        if p.exists() and not p.is_dir():
            return t("o caminho não é uma pasta")
        return None

    def _show_output(self):
        folder = self.cfg.get("output")
        if folder and not self._valid_output(folder):
            txt = folder if len(folder) <= 45 else "…" + folder[-44:]
            self.lbl_output.configure(text=t("Salvar em: {folder}", folder=txt))
        else:
            self.lbl_output.configure(text=t("Salvar em: (escolha ao gerar)"))

    def _change_output(self):
        """Asks for the output folder; returns it (and saves it) or None if cancelled/invalid."""
        seg_start = self.cfg.get("output") or str(Path.home() / "Documents")
        folder = filedialog.askdirectory(title=t("Pasta onde salvar o .bin (fora da pasta do PedalForge)"),
                                        initialdir=seg_start, mustexist=False)
        if not folder:
            return None
        error = self._valid_output(folder)
        if error:
            messagebox.showerror(TITLE_TEXT, t("Escolha outra pasta: {error}.", error=error))
            return None
        self.cfg["output"] = folder
        save_config(self.cfg)
        self._show_output()
        return folder

    def _generate(self, after=None):
        if not self._check_before():
            return
        folder = self.cfg.get("output")
        if self._valid_output(folder):
            folder = self._change_output()
            if not folder:
                return
        fw, project, model, fits = self.fw, self.project, self.model, dict(self.fits)

        def end(r, e):
            if e:
                self.log_write(t("ERRO: {error}", error=e))
                messagebox.showerror(TITLE_TEXT, t("A imagem não foi gerada:\n{error}", error=e))
                return
            self.last_bin = r
            self.dirty = False
            self.log_write(t("pronto: {p}", p=r))
            if after:
                after()
            else:
                messagebox.showinfo(TITLE_TEXT, t("Imagem gerada:\n{p}\n\nUse 'Enviar para a pedaleira' para gravar.", p=r))
        self._task(lambda: core.generate(fw, project, folder, model, fits, log=self._log_thread,
                                           editshare=self.cfg.get("editshare_path")), end,
                     t("gerando a imagem..."))

    def _send(self):
        if self.dirty or not self.last_bin:
            if not messagebox.askokcancel(TITLE_TEXT, t("Primeiro é preciso gerar o .bin com as escolhas atuais. "
                                                    "Gerar agora?")):
                return
            self._generate(after=self._send)
            return
        if self.occupied:
            messagebox.showinfo(TITLE_TEXT, t("Espere a tarefa atual terminar."))
            return
        import update as upd
        try:
            firmware, secs, _exe, _mode, pedal = upd.prepare(self.last_bin, self.fw.path)
        except Exception as e:                                   # noqa: BLE001
            messagebox.showerror(TITLE_TEXT, t("Firmware recusado:\n{error}", error=e))
            return
        text = upd.summary(Path(self.last_bin), firmware, secs, pedal)
        warning = "" if self.model.tested else t(
            "ATENÇÃO: esta versão do CabIR ainda não foi testada num pedal real. "
            "Tenha o backup da flash antes de continuar.")
        FlashDialog(self, firmware, pedal, text, warning)

    def _close(self):
        if self.flashing:
            messagebox.showwarning(TITLE_TEXT, t("Espere a gravação na pedaleira terminar."))
            return
        if self.dirty and (self.project.irs or self.project.cabs) and not messagebox.askyesno(
                TITLE_TEXT, t("Há alterações que não foram salvas nem geradas. Sair mesmo assim?")):
            return
        self.destroy()


class FlashDialog(tk.Toplevel):
    """Writes the image to the pedal over USB (zoom_usb.py): instructions, then a progress bar."""

    def __init__(self, app, firmware, pedal, summary, warning):
        super().__init__(app)
        self.app, self.firmware, self.pedal = app, firmware, pedal
        self.cancel_flag = threading.Event()
        self.running = False
        self.title(t("Gravar na {pedal}", pedal=pedal.name))
        self.transient(app)
        self.resizable(False, False)
        if COLOR["bg_color"]:
            self.configure(background=COLOR["bg_color"])
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        f = ttk.Frame(self, padding=16)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=t("1. Coloque a pedaleira no modo de atualização"), style="Titulo.TLabel").pack(anchor="w")
        ttk.Label(f, text=pedal.update_mode_steps(), wraplength=520, justify="left").pack(anchor="w", pady=(2, 10))
        ttk.Label(f, text=t("2. Clique em Gravar"), style="Titulo.TLabel").pack(anchor="w")
        ttk.Label(f, text=t("Não desconecte o USB durante a gravação. Se algo der errado, a pedaleira continua "
                            "entrando no modo de atualização e é só gravar de novo."),
                  wraplength=520, justify="left").pack(anchor="w", pady=(2, 10))
        if warning:
            ttk.Label(f, text=warning, style="Aviso.TLabel", wraplength=500).pack(fill="x", pady=(0, 10))
        details = ttk.Label(f, text=summary, foreground=COLOR["text2"], wraplength=520, justify="left",
                            font=("Segoe UI", 8))
        details.pack(anchor="w", pady=(0, 10))
        self.bar = ttk.Progressbar(f, mode="determinate", length=520, maximum=1)
        self.bar.pack(fill="x")
        self.lbl = ttk.Label(f, text=t("Pronto para gravar."))
        self.lbl.pack(anchor="w", pady=(4, 10))
        row = ttk.Frame(f)
        row.pack(fill="x")
        self.btn_cancel = ttk.Button(row, text=t("Cancelar"), command=self._cancel)
        self.btn_cancel.pack(side="right")
        self.btn_go = ttk.Button(row, text=t("Gravar"), command=self._start)
        self.btn_go.pack(side="right", padx=6)
        self.grab_set()
        self.btn_go.focus_set()

    def _post(self, fn):
        self.app.msg_queue.put(("end", fn))

    def _start(self):
        import zoom_usb
        self.running = True
        self.app.occupied = self.app.flashing = True
        self.btn_go.configure(state="disabled")
        self.bar.configure(value=0)
        self.lbl.configure(text=t("procurando a pedaleira..."))
        self.app.log_write(t("gravando na {pedal} pela USB...", pedal=self.pedal.name))

        def progress(done, total):
            self._post(lambda: (self.bar.configure(maximum=total, value=done),
                                self.lbl.configure(text=t("gravando: {done} de {total} blocos ({pct}%)", done=done,
                                                          total=total, pct=100 * done // total))))

        def log(text):
            self.app._log_thread(text)
            self._post(lambda: self.lbl.configure(text=text))

        def run():
            try:
                zoom_usb.write(self.firmware, self.pedal, progress=progress, log=log,
                               cancelled=self.cancel_flag.is_set)
                e = None
            except Exception as ex:                              # noqa: BLE001
                e = ex
            self._post(lambda: self._end(e))
        threading.Thread(target=run, daemon=True).start()

    def _end(self, e):
        import zoom_usb
        self.running = False
        self.app.occupied = self.app.flashing = False
        self.app._update_buttons()
        if e is None:
            self.app.log_write(t("gravado na {pedal}.", pedal=self.pedal.name))
            self.lbl.configure(text=t("Gravação concluída!"))
            messagebox.showinfo(TITLE_TEXT, t("Gravação concluída! Quando o display mostrar \"Complete!\", "
                                              "desligue a pedaleira e ligue de novo."), parent=self)
            self.destroy()
            return
        nothing = isinstance(e, zoom_usb.FlashError) and t("Nada foi gravado") in str(e)
        self.app.log_write(t("ERRO: {error}", error=e))
        self.lbl.configure(text=str(e))
        self.btn_go.configure(state="normal", text=t("Tentar de novo"))
        if isinstance(e, zoom_usb.Cancelled):
            return
        messagebox.showerror(TITLE_TEXT, str(e) if nothing else t(
            "{error}\n\nA pedaleira continua no modo de atualização: confira o cabo USB e clique em "
            "'Tentar de novo'.", error=e), parent=self)

    def _cancel(self):
        if not self.running:
            self.destroy()
            return
        if self.cancel_flag.is_set():
            return
        if messagebox.askyesno(TITLE_TEXT, t("Parar a gravação no meio? A pedaleira fica no modo de atualização "
                                             "até ser gravada de novo."), icon="warning", parent=self):
            self.cancel_flag.set()
            self.lbl.configure(text=t("cancelando..."))

    def destroy(self):
        if self.running:
            return
        self.cancel_flag.clear()
        super().destroy()


def main():
    state = None
    while True:
        try:
            app = Loader(sys.argv[1] if len(sys.argv) > 1 else None, state=state)
        except Exception as e:                                   # noqa: BLE001
            fatal_error(t("Loader Zoom - erro ao abrir"), e)
            sys.exit(1)
        app.report_callback_exception = lambda kind, e, tb: fatal_error(t("Loader Zoom - erro"), e)
        app.mainloop()
        state = app.reopen                                     # set by _switch_language
        if not state:
            break


if __name__ == "__main__":
    main()
