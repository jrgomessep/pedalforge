#!/usr/bin/env python3
"""
loader.py - windowed IR loader for the Zoom G3 (firmware 2.10) and G5 (firmware 1.20).

  - pick the official updater (downloaded from Zoom's website); the pedal is recognized
    from it (pedais.py) and everything else follows: CabIR model and IR limit (G3: 5 IRs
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

Usage: python loader.py [projeto.json]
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


DEBUG = "1" in (os.environ.get("PEDALFORGE_DEBUG"), os.environ.get("STOMPSMITH_DEBUG"), os.environ.get("G3_DEBUG"))   # "Loader Zoom - debug.bat"
ERRO_TXT = Path(tempfile.gettempdir()) / "pedalforge_loader_erro.txt"


def erro_fatal(titulo, exc):
    """Without a console (pythonw), shows the error in a window and writes it to ERRO_TXT."""
    import traceback
    txt = "".join(traceback.format_exception(exc))
    if DEBUG:
        print(txt, file=sys.stderr, flush=True)
    try:
        ERRO_TXT.write_text(txt, encoding="utf-8")
    except OSError:
        pass
    try:
        r = tk.Tk()
        r.withdraw()
        messagebox.showerror(titulo, t("{erro}\n\nDetalhes em {arquivo}", erro=exc,
                                       arquivo=ERRO_TXT))
        r.destroy()
    except Exception:                                            # noqa: BLE001
        print(txt, file=sys.stderr)


try:
    import nucleo                                                # noqa: E402
    import pedais                                                # noqa: E402
except Exception as _e:                                          # noqa: BLE001
    erro_fatal("Loader Zoom - faltam dependências / missing dependencies",
               Exception(f"{_e}\n\nRode 'Loader Zoom.bat' (ele instala o que falta) ou "
                         f"'pip install -r requirements.txt'.\n"
                         f"Run 'Loader Zoom.bat' (it installs what is missing) or "
                         f"'pip install -r requirements.txt'."))
    sys.exit(1)

_APPDATA = Path(os.environ.get("APPDATA", Path.home()))
CONFIG = _APPDATA / "pedalforge" / "loader.json"
CONFIGS_ANTIGAS = (_APPDATA / "stompsmith" / "loader.json",       # before the rename to pedalforge
                   _APPDATA / "stompsmith" / "g3_loader.json")    # before the G3/G5 loader; read once
CORES_IR = ["#2a78d6", "#e8743b", "#19a979", "#d64e8f", "#8f6bd6",
            "#c9a227", "#1fa3b8", "#b5523b", "#5c8f2e", "#6b7a99"]
COR_FIXO, COR_ARTE, COR_ESTOURO = "#9aa0a6", "#6b6f75", "#d93025"
# interface colors per theme; COR holds the active one (chosen in Loader.__init__)
TEMAS = {
    "claro": dict(fundo=None, painel="#ffffff", texto="#202124", legenda="#333333", texto2="#555555",
                  texto3="#444444", dica="#666666", vazio="#777777", borda="#c8c8c8", grade="#eeeeee",
                  eixo="#bbbbbb", log="#fafafa", aviso_bg="#fff4ce", aviso_fg="#5c4400", ok="#137333",
                  erro="#c5221f", marca="#555555"),
    "escuro": dict(fundo="#202124", painel="#2b2c30", texto="#e8eaed", legenda="#dadce0", texto2="#a8abb0",
                   texto3="#bdc1c6", dica="#9aa0a6", vazio="#8a8d91", borda="#4a4c50", grade="#3a3c40",
                   eixo="#5f6368", log="#1b1c1f", aviso_bg="#3d3420", aviso_fg="#f6d78b", ok="#81c995",
                   erro="#f28b82", marca="#bdc1c6", botao="#3a3c40", botao_ativo="#4a4c52",
                   desab="#6f7378", selecao="#2f5f9e"),
}
TEMA_NOMES = ("sistema", "claro", "escuro")
COR = dict(TEMAS["claro"])


def tema_sistema():
    """'escuro' if Windows apps use the dark theme, otherwise 'claro'."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return "claro" if winreg.QueryValueEx(k, "AppsUseLightTheme")[0] else "escuro"
    except OSError:
        return "claro"
TITULO = "pedalforge - loader de IRs Zoom G3/G5"


def carrega_config():
    for arq in (CONFIG, *CONFIGS_ANTIGAS):
        try:
            return json.loads(arq.read_text(encoding="utf-8"))
        except Exception:                                        # noqa: BLE001
            pass
    return {}


def salva_config(cfg):
    try:
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        CONFIG.write_text(json.dumps(cfg, indent=1, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def fmt_b(n):
    return (f"{n:,}" if i18n.LANG == "en" else f"{n:,}".replace(",", ".")) + " B"


# ---------------------------------------------------------------- simple plot (Canvas)
class Grafico(tk.Canvas):
    def __init__(self, master, **kw):
        super().__init__(master, background=COR["painel"], highlightthickness=1,
                         highlightbackground=COR["borda"], **kw)
        self.series = []
        self.bind("<Configure>", lambda e: self.redesenha())

    def mostra(self, grade, series, aviso=""):
        """series: [(dB values, color, label)]"""
        self.grade, self.series, self.aviso = list(grade), series, aviso
        self.redesenha()

    def redesenha(self):
        import math
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 50 or h < 50:
            return
        if not self.series:
            self.create_text(w / 2, h / 2, text=getattr(self, "aviso", "") or t("selecione um item"),
                             fill=COR["vazio"])
            return
        x0, x1, y0, y1 = 42, w - 10, 10, h - 24
        vals = [v for s, _, _ in self.series for v in s if v == v]
        top = math.ceil((max(vals) + 3) / 6) * 6
        bot = top - 48
        f0, f1 = math.log(self.grade[0]), math.log(self.grade[-1])

        def X(f):
            return x0 + (math.log(f) - f0) / (f1 - f0) * (x1 - x0)

        def Y(d):
            return y0 + (top - max(bot, min(top, d))) / (top - bot) * (y1 - y0)

        for f in (50, 100, 200, 500, 1000, 2000, 5000, 10000):
            if self.grade[0] <= f <= self.grade[-1]:
                self.create_line(X(f), y0, X(f), y1, fill=COR["grade"])
                self.create_text(X(f), y1 + 10, text=f"{f // 1000}k" if f >= 1000 else str(f),
                                 fill=COR["dica"], font=("Segoe UI", 8))
        for d in range(int(bot), int(top) + 1, 12):
            self.create_line(x0, Y(d), x1, Y(d), fill=COR["grade"])
            self.create_text(x0 - 4, Y(d), text=f"{d}", anchor="e", fill=COR["dica"], font=("Segoe UI", 8))
        self.create_rectangle(x0, y0, x1, y1, outline=COR["eixo"])
        ly = y0 + 8
        for s, cor, rot in self.series:
            pts = []
            for f, v in zip(self.grade, s):
                if v == v:
                    pts += [X(f), Y(v)]
            if len(pts) >= 4:
                self.create_line(*pts, fill=cor, width=2)
            self.create_line(x1 - 150, ly, x1 - 132, ly, fill=cor, width=2)
            self.create_text(x1 - 128, ly, text=rot, anchor="w", fill=COR["legenda"], font=("Segoe UI", 8))
            ly += 14
        self.create_text(x0 + 4, y0 + 2, text="dB", anchor="nw", fill=COR["dica"], font=("Segoe UI", 8))


# ---------------------------------------------------------------- window
class Loader(tk.Tk):
    def __init__(self, projeto_inicial=None, estado=None):
        """estado: dict kept by _troca_idioma, to rebuild the window in another language."""
        global TITULO
        super().__init__()
        self.cfg = carrega_config()
        i18n.define(self.cfg.get("idioma") or i18n.idioma_sistema())
        self.tema = self.cfg.get("tema") if self.cfg.get("tema") in TEMA_NOMES else "sistema"
        COR.clear()
        COR.update(TEMAS[tema_sistema() if self.tema == "sistema" else self.tema])
        TITULO = t("pedalforge - loader de IRs Zoom G3/G5")
        self.title(TITULO)
        self.geometry(estado["geometria"] if estado else "1180x800")
        self.minsize(1000, 700)
        self.pedal = pedais.por_id(self.cfg.get("pedal")) or pedais.G3     # until an updater is read
        self.modelo = nucleo.Modelo.carregar(self.pedal.modelo)
        self.fw = None
        self.projeto = nucleo.Projeto()
        self.cache = {}                     # IR key -> processa() result
        self.ajustes = {}                   # n_cab -> ajusta_cab() result
        self.fila = queue.Queue()
        self.ocupado = False
        self.sujo = False
        self.ultimo_bin = None
        self.sel_ir = None
        self.sel_cab = None
        self.reabrir = None
        self._editando = False
        self._monta()
        self.after(100, self._bombeia_fila)
        if estado:
            for k in ("projeto", "cache", "ajustes", "sujo", "ultimo_bin"):
                setattr(self, k, estado[k])
            if estado["fw"]:
                self._usa_fw(estado["fw"])
            for linha in estado["log"]:
                self.escreve(linha)
        else:
            up = self.cfg.get("updater")
            if up and Path(up).exists():
                self._carrega_updater(up, silencioso=True)
            if projeto_inicial:
                self._abre_projeto(projeto_inicial)
        self._atualiza_tudo()
        if estado and estado["sel_ir"] is not None and self.projeto.irs:
            self._seleciona_indice(estado["sel_ir"])
        if estado:
            self.nb.select(estado["aba"])
        self.protocol("WM_DELETE_WINDOW", self._fechar)

    def _troca_idioma(self):
        novo = next(k for k, v in i18n.IDIOMAS.items() if v == self.var_idioma.get())
        if novo == i18n.LANG:
            return
        if self.ocupado:
            messagebox.showinfo(TITULO, t("Espere a tarefa atual terminar."))
            self.var_idioma.set(i18n.IDIOMAS[i18n.LANG])
            return
        self.cfg["idioma"] = novo
        self._reabre()

    def _troca_tema(self):
        novo = TEMA_NOMES[[t(n.capitalize()) for n in TEMA_NOMES].index(self.var_tema.get())]
        if novo == self.tema:
            return
        if self.ocupado:
            messagebox.showinfo(TITULO, t("Espere a tarefa atual terminar."))
            self.var_tema.set(t(self.tema.capitalize()))
            return
        self.cfg["tema"] = novo
        self._reabre()

    def _reabre(self):
        """Rebuilds the window (new language or theme), keeping the project and the log."""
        salva_config(self.cfg)
        self.reabrir = dict(projeto=self.projeto, cache=self.cache, ajustes=self.ajustes, sujo=self.sujo,
                            ultimo_bin=self.ultimo_bin, fw=self.fw, sel_ir=self.sel_ir,
                            aba=self.nb.index("current"), geometria=self.geometry(),
                            log=self.log.get("1.0", "end-1c").splitlines())
        self.destroy()

    def _estilo_escuro(self, st):
        """Dark theme: 'clam' recolored (the Windows 'vista' theme ignores colors)."""
        c = COR
        st.theme_use("clam")
        self.configure(background=c["fundo"])
        st.configure(".", background=c["fundo"], foreground=c["texto"], fieldbackground=c["painel"],
                     bordercolor=c["borda"], darkcolor=c["fundo"], lightcolor=c["fundo"], troughcolor=c["painel"],
                     selectbackground=c["selecao"], selectforeground="#ffffff", insertcolor=c["texto"],
                     focuscolor=c["borda"], arrowcolor=c["texto"])
        st.map(".", foreground=[("disabled", c["desab"])])
        st.configure("TButton", background=c["botao"], lightcolor=c["botao"], darkcolor=c["botao"], padding=(6, 1))
        st.map("TButton", background=[("disabled", c["fundo"]), ("pressed", c["selecao"]),
                                      ("active", c["botao_ativo"])],
               lightcolor=[("active", c["botao_ativo"])], darkcolor=[("active", c["botao_ativo"])])
        for w in ("TEntry", "TCombobox"):
            st.configure(w, fieldbackground=c["painel"], foreground=c["texto"], background=c["botao"],
                         lightcolor=c["painel"], darkcolor=c["painel"])
            st.map(w, fieldbackground=[("readonly", c["painel"]), ("disabled", c["fundo"])],
                   foreground=[("disabled", c["desab"])], selectbackground=[("readonly", c["painel"])],
                   selectforeground=[("readonly", c["texto"])], background=[("active", c["botao_ativo"])])
        self.option_add("*TCombobox*Listbox.background", c["painel"])
        self.option_add("*TCombobox*Listbox.foreground", c["texto"])
        self.option_add("*TCombobox*Listbox.selectBackground", c["selecao"])
        self.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
        st.configure("Treeview", background=c["painel"], fieldbackground=c["painel"], foreground=c["texto"],
                     lightcolor=c["borda"], darkcolor=c["borda"])
        st.map("Treeview", background=[("selected", c["selecao"])], foreground=[("selected", "#ffffff")])
        st.configure("Treeview.Heading", background=c["botao"], foreground=c["texto"], lightcolor=c["botao"],
                     darkcolor=c["botao"], bordercolor=c["borda"])
        st.map("Treeview.Heading", background=[("active", c["botao_ativo"])])
        st.configure("TNotebook", background=c["fundo"], bordercolor=c["borda"], lightcolor=c["fundo"],
                     darkcolor=c["fundo"])
        st.configure("TNotebook.Tab", background=c["botao"], foreground=c["texto2"], lightcolor=c["botao"],
                     bordercolor=c["borda"], padding=(10, 2))
        st.map("TNotebook.Tab", background=[("selected", c["fundo"]), ("active", c["botao_ativo"])],
               foreground=[("selected", c["texto"])], lightcolor=[("selected", c["fundo"])])
        st.configure("TLabelframe", background=c["fundo"], bordercolor=c["borda"], lightcolor=c["fundo"],
                     darkcolor=c["fundo"])
        st.configure("TLabelframe.Label", background=c["fundo"], foreground=c["texto"])
        st.configure("TCheckbutton", indicatorbackground=c["painel"], indicatorforeground=c["texto"])
        st.map("TCheckbutton", background=[("active", c["fundo"])],
               indicatorbackground=[("selected", c["selecao"]), ("active", c["botao_ativo"])])
        st.configure("TProgressbar", background=c["selecao"], troughcolor=c["painel"], lightcolor=c["selecao"],
                     darkcolor=c["selecao"], bordercolor=c["borda"])
        st.configure("Vertical.TScrollbar", background=c["botao"], troughcolor=c["fundo"], arrowcolor=c["texto"])
        self._barra_titulo_escura()

    def _barra_titulo_escura(self):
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
    def _monta(self):
        st = ttk.Style(self)
        if COR["fundo"]:
            self._estilo_escuro(st)
        elif "vista" in st.theme_names():
            st.theme_use("vista")
        st.configure("Aviso.TLabel", background=COR["aviso_bg"], foreground=COR["aviso_fg"], padding=6)
        st.configure("Ok.TLabel", foreground=COR["ok"])
        st.configure("Erro.TLabel", foreground=COR["erro"])
        st.configure("Titulo.TLabel", font=("Segoe UI", 10, "bold"))

        topo = ttk.Frame(self, padding=(10, 8, 10, 0))
        topo.pack(fill="x")
        ttk.Label(topo, text=t("Updater oficial (G3 2.10 ou G5 1.20):")).pack(side="left")
        self.var_updater = tk.StringVar(value=self.cfg.get("updater", ""))
        ttk.Entry(topo, textvariable=self.var_updater, state="readonly").pack(side="left", fill="x",
                                                                               expand=True, padx=6)
        ttk.Button(topo, text=t("Procurar..."), command=self._escolhe_updater).pack(side="left")
        self.lbl_updater = ttk.Label(topo, text="", width=30)
        self.lbl_updater.pack(side="left", padx=(8, 0))
        self.var_idioma = tk.StringVar(value=i18n.IDIOMAS[i18n.LANG])
        cb = ttk.Combobox(topo, textvariable=self.var_idioma, values=list(i18n.IDIOMAS.values()),
                          state="readonly", width=10)
        cb.pack(side="right")
        cb.bind("<<ComboboxSelected>>", lambda e: self._troca_idioma())
        ttk.Label(topo, text=t("Idioma:")).pack(side="right", padx=(12, 4))
        self.var_tema = tk.StringVar(value=t(self.tema.capitalize()))
        cb = ttk.Combobox(topo, textvariable=self.var_tema, values=[t(n.capitalize()) for n in TEMA_NOMES],
                          state="readonly", width=9)
        cb.pack(side="right")
        cb.bind("<<ComboboxSelected>>", lambda e: self._troca_tema())
        ttk.Label(topo, text=t("Tema:")).pack(side="right", padx=(12, 4))

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=10, pady=8)
        self.lbl_aviso = ttk.Label(self, style="Aviso.TLabel", wraplength=1100)
        self._mostra_aviso()
        self.nb.add(self._aba_irs(self.nb), text=t("  CabIR: IRs  "))
        self.nb.add(self._aba_cabs(self.nb), text=t("  IR no lugar de um CAB  "))

        mem = ttk.LabelFrame(self, text=t("Memória"), padding=(8, 4))
        mem.pack(fill="x", padx=10)
        self.barra = tk.Canvas(mem, height=30, background=COR["painel"], highlightthickness=1,
                               highlightbackground=COR["borda"])
        self.barra.pack(fill="x")
        self.barra.bind("<Configure>", lambda e: self._desenha_barra())
        self.lbl_mem = ttk.Label(mem, text="")
        self.lbl_mem.pack(anchor="w", pady=(4, 0))
        self.lbl_mem2 = ttk.Label(mem, text="", foreground=COR["texto2"])
        self.lbl_mem2.pack(anchor="w")

        base = ttk.Frame(self, padding=(10, 6))
        base.pack(fill="x")
        ttk.Button(base, text=t("Abrir projeto..."), command=self._abre_projeto).pack(side="left")
        ttk.Button(base, text=t("Salvar projeto..."), command=self._salva_projeto).pack(side="left", padx=6)
        self.btn_enviar = ttk.Button(base, text=t("Enviar para a pedaleira..."), command=self._enviar)
        self.btn_enviar.pack(side="right")
        self.btn_gerar = ttk.Button(base, text=t("Gerar .bin"), command=self._gerar)
        self.btn_gerar.pack(side="right", padx=6)
        ttk.Button(base, text=t("Trocar pasta..."), command=self._troca_saida).pack(side="right")
        self.lbl_saida = ttk.Label(base, text="", foreground=COR["texto2"])
        self.lbl_saida.pack(side="right", padx=(10, 6))
        self._mostra_saida()
        self.progresso = ttk.Progressbar(base, mode="indeterminate", length=160)
        self.progresso.pack(side="right", padx=10)

        logf = ttk.Frame(self, padding=(10, 0, 10, 10))
        logf.pack(fill="x")
        self.log = tk.Text(logf, height=6, wrap="word", font=("Consolas", 9), state="disabled",
                           background=COR["log"], foreground=COR["texto"], insertbackground=COR["texto"])
        if COR["fundo"]:
            self.log.configure(relief="flat", highlightthickness=1, highlightbackground=COR["borda"],
                               highlightcolor=COR["borda"])
        self.log.pack(fill="x")

    def _aba_irs(self, nb):
        f = ttk.Frame(nb, padding=8)
        esq = ttk.Frame(f)
        esq.pack(side="left", fill="both", expand=True)
        cols = ("n", "arquivo", "nome", "pontos", "canal", "bytes")
        self.tv_irs = ttk.Treeview(esq, columns=cols, show="headings", selectmode="browse", height=12)
        for c, tit, w, a in (("n", t("Knob"), 50, "center"), ("arquivo", t("Arquivo"), 260, "w"),
                             ("nome", t("Nome no display"), 200, "w"), ("pontos", t("Pontos"), 70, "center"),
                             ("canal", t("Canal"), 80, "center"), ("bytes", t("Ocupa"), 80, "e")):
            self.tv_irs.heading(c, text=tit)
            self.tv_irs.column(c, width=w, anchor=a, stretch=c in ("arquivo", "nome"))
        self.tv_irs.pack(fill="both", expand=True)
        self.tv_irs.bind("<<TreeviewSelect>>", lambda e: self._seleciona_ir())
        self.tv_irs.bind("<Delete>", lambda e: self._remove_ir())
        bt = ttk.Frame(esq)
        bt.pack(fill="x", pady=(6, 0))
        ttk.Button(bt, text=t("Adicionar IRs..."), command=self._adiciona_irs).pack(side="left")
        ttk.Button(bt, text=t("Remover"), command=self._remove_ir).pack(side="left", padx=6)
        ttk.Button(bt, text=t("▲ Subir"), command=lambda: self._move_ir(-1)).pack(side="left")
        ttk.Button(bt, text=t("▼ Descer"), command=lambda: self._move_ir(1)).pack(side="left", padx=6)
        ttk.Label(bt, text=t("Todos com:")).pack(side="left", padx=(16, 4))
        for p in nucleo.PONTOS:
            ttk.Button(bt, text=str(p), width=5, command=lambda p=p: self._todos_pontos(p)).pack(side="left")

        dir_ = ttk.LabelFrame(f, text=t("IR selecionado"), padding=8)
        dir_.pack(side="left", fill="both", padx=(10, 0))
        self.ed_irs = dir_
        self.var_lin = [tk.StringVar() for _ in range(3)]
        for j in range(3):
            lim = nucleo.LIMITES[j]
            vcmd = (self.register(lambda s, lim=lim: len(s) <= lim), "%P")
            ttk.Label(dir_, text=t("Linha {n}:", n=j + 1)).grid(row=j, column=0, sticky="w", pady=2)
            e = ttk.Entry(dir_, textvariable=self.var_lin[j], width=lim + 2, validate="key", validatecommand=vcmd,
                          font=("Consolas", 10))
            e.grid(row=j, column=1, sticky="w", pady=2)
            ttk.Label(dir_, text=t("até {n}", n=lim), foreground=COR["dica"]).grid(row=j, column=2, sticky="w", padx=4)
            self.var_lin[j].trace_add("write", lambda *a: self._edita_ir())
        ttk.Label(dir_, text=t("(sem acentos; a linha 2 é curta para não invadir o display)"),
                  foreground=COR["dica"]).grid(row=3, column=0, columnspan=3, sticky="w")
        ttk.Label(dir_, text=t("Pontos:")).grid(row=4, column=0, sticky="w", pady=(8, 2))
        self.var_pontos = tk.StringVar()
        cb = ttk.Combobox(dir_, textvariable=self.var_pontos, values=[str(p) for p in nucleo.PONTOS],
                          state="readonly", width=8)
        cb.grid(row=4, column=1, sticky="w", pady=(8, 2))
        cb.bind("<<ComboboxSelected>>", lambda e: self._edita_ir())
        ttk.Label(dir_, text=t("Canal:")).grid(row=5, column=0, sticky="w", pady=2)
        self.var_canal = tk.StringVar()
        cb = ttk.Combobox(dir_, textvariable=self.var_canal, values=[t(c) for c in nucleo.CANAIS], state="readonly",
                          width=10)
        cb.grid(row=5, column=1, sticky="w", pady=2)
        cb.bind("<<ComboboxSelected>>", lambda e: self._edita_ir())
        self.var_norm = tk.BooleanVar()
        self.var_corta = tk.BooleanVar()
        ttk.Checkbutton(dir_, text=t("Igualar volume (200 Hz-3 kHz em 0 dB)"), variable=self.var_norm,
                        command=self._edita_ir).grid(row=6, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Checkbutton(dir_, text=t("Cortar silêncio do início"), variable=self.var_corta,
                        command=self._edita_ir).grid(row=7, column=0, columnspan=3, sticky="w")
        self.lbl_info_ir = ttk.Label(dir_, text="", foreground=COR["legenda"], justify="left", wraplength=360)
        self.lbl_info_ir.grid(row=8, column=0, columnspan=3, sticky="w", pady=(8, 4))
        self.graf_ir = Grafico(dir_, width=380, height=230)
        self.graf_ir.grid(row=9, column=0, columnspan=3, sticky="nsew")
        dir_.rowconfigure(9, weight=1)
        return f

    def _aba_cabs(self, nb):
        f = ttk.Frame(nb, padding=8)
        esq = ttk.Frame(f)
        esq.pack(side="left", fill="both", expand=True)
        ttk.Label(esq, wraplength=640, foreground=COR["texto3"], text=t(
            "Troca a resposta de um dos 22 gabinetes (CAB) dos amps por uma aproximação do IR. Não ocupa espaço "
            "na memória, mas o CAB só tem 6 filtros: compare a curva do ajuste com a do IR antes de usar.")
        ).pack(anchor="w", pady=(0, 6))
        cols = ("n", "original", "ir", "erro", "rotulo")
        self.tv_cabs = ttk.Treeview(esq, columns=cols, show="headings", selectmode="browse", height=14)
        for c, tit, w, a in (("n", "CAB", 45, "center"), ("original", t("No display (original)"), 170, "w"),
                             ("ir", t("IR no lugar"), 230, "w"), ("erro", t("Erro RMS"), 75, "center"),
                             ("rotulo", t("Rótulo novo"), 150, "w")):
            self.tv_cabs.heading(c, text=tit)
            self.tv_cabs.column(c, width=w, anchor=a, stretch=c in ("ir", "original"))
        self.tv_cabs.pack(fill="both", expand=True)
        self.tv_cabs.bind("<<TreeviewSelect>>", lambda e: self._seleciona_cab())
        bt = ttk.Frame(esq)
        bt.pack(fill="x", pady=(6, 0))
        ttk.Button(bt, text=t("Escolher IR..."), command=self._escolhe_ir_cab).pack(side="left")
        ttk.Button(bt, text=t("Desfazer troca"), command=self._limpa_cab).pack(side="left", padx=6)
        ttk.Button(bt, text=t("Ajustar agora"), command=self._ajusta_cab_sel).pack(side="left")

        dir_ = ttk.LabelFrame(f, text=t("CAB selecionado"), padding=8)
        dir_.pack(side="left", fill="both", padx=(10, 0))
        ttk.Label(dir_, text=t("Canal do IR:")).grid(row=0, column=0, sticky="w")
        self.var_canal_cab = tk.StringVar(value=t("esquerdo"))
        cb = ttk.Combobox(dir_, textvariable=self.var_canal_cab, values=[t(c) for c in nucleo.CANAIS],
                          state="readonly", width=10)
        cb.grid(row=0, column=1, sticky="w", pady=2)
        cb.bind("<<ComboboxSelected>>", lambda e: self._edita_cab())
        self.var_manter = tk.BooleanVar(value=True)
        ttk.Checkbutton(dir_, text=t("Manter o rótulo original no display"), variable=self.var_manter,
                        command=self._edita_cab).grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 2))
        ttk.Label(dir_, foreground=COR["dica"], wraplength=360, justify="left", text=t(
            "O rótulo do CAB só pode usar textos que já existem no firmware (nomes de efeitos, CABs, etc.).")
        ).grid(row=2, column=0, columnspan=3, sticky="w")
        self.var_rot = [tk.StringVar() for _ in range(3)]
        self.cb_rot = []
        for j in range(3):
            ttk.Label(dir_, text=t("Linha {n}:", n=j + 1)).grid(row=3 + j, column=0, sticky="w", pady=2)
            cb = ttk.Combobox(dir_, textvariable=self.var_rot[j], width=14)
            cb.grid(row=3 + j, column=1, sticky="w", pady=2)
            cb.bind("<<ComboboxSelected>>", lambda e: self._edita_cab())
            cb.bind("<FocusOut>", lambda e: self._edita_cab())
            cb.bind("<Return>", lambda e: self._edita_cab())
            self.cb_rot.append(cb)
        self.lbl_info_cab = ttk.Label(dir_, text="", wraplength=360, justify="left")
        self.lbl_info_cab.grid(row=6, column=0, columnspan=3, sticky="w", pady=(8, 4))
        self.graf_cab = Grafico(dir_, width=380, height=260)
        self.graf_cab.grid(row=7, column=0, columnspan=3, sticky="nsew")
        dir_.rowconfigure(7, weight=1)
        return f

    def _mostra_aviso(self):
        """Yellow banner while the pedal's CabIR model has not been tested on a real pedal."""
        if self.modelo.testado:
            self.lbl_aviso.pack_forget()
            return
        self.lbl_aviso.configure(text=t(
            "Atenção: esta versão do CabIR para a {pedal} (montada pelo loader, até {n} IRs) ainda não foi gravada "
            "num pedal real. Antes de gravar, faça o backup da flash e tenha à mão uma imagem que já funcionou ou o "
            "updater original para voltar.", pedal=self.pedal.nome, n=self.modelo.nir_max))
        self.lbl_aviso.pack(fill="x", padx=10, pady=(8, 0), before=self.nb)

    # ------------------------------------------------------------ log / tasks
    def escreve(self, txt):
        if DEBUG:
            print(txt, flush=True)
        self.log.configure(state="normal")
        self.log.insert("end", txt + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _bombeia_fila(self):
        try:
            while True:
                tipo, dado = self.fila.get_nowait()
                if tipo == "log":
                    self.escreve(dado)
                elif tipo == "fim":
                    dado()
        except queue.Empty:
            pass
        self.after(100, self._bombeia_fila)

    def _tarefa(self, func, ao_terminar, descricao):
        """Runs func() in a thread; ao_terminar(result, error) comes back on the window thread."""
        if self.ocupado:
            messagebox.showinfo(TITULO, t("Espere a tarefa atual terminar."))
            return
        self.ocupado = True
        self.progresso.start(12)
        self.escreve(descricao)

        def corre():
            try:
                r, e = func(), None
            except Exception as ex:                              # noqa: BLE001
                r, e = None, ex

            def fim():
                self.ocupado = False
                self.progresso.stop()
                ao_terminar(r, e)
                self._atualiza_botoes()
            self.fila.put(("fim", fim))
        threading.Thread(target=corre, daemon=True).start()

    def _log_thread(self, txt):
        self.fila.put(("log", txt))

    # ------------------------------------------------------------ updater
    def _escolhe_updater(self):
        p = filedialog.askopenfilename(
            title=t("Escolha o updater oficial da pedaleira (G3: Zoom G3v2 G3X System v2.10 Updater.exe; "
                    "G5: Zoom G5 System v1.20 Updater.exe)"),
            filetypes=[(t("Updater da Zoom"), "*.exe"), (t("Todos"), "*.*")],
            initialdir=str(Path(self.var_updater.get()).parent) if self.var_updater.get() else None)
        if p:
            self._carrega_updater(p)

    def _carrega_updater(self, p, silencioso=False):
        try:
            fw = nucleo.Firmware(p)
            fw.arte()
        except Exception as e:                                   # noqa: BLE001
            self.lbl_updater.configure(text=t("✗ não confere"), style="Erro.TLabel")
            if not silencioso:
                messagebox.showerror(TITULO, str(e))
            return
        self.var_updater.set(str(p))
        self.cfg["updater"] = str(p)
        salva_config(self.cfg)
        self._usa_fw(fw)

    def _usa_fw(self, fw):
        troca = self.fw is not None and fw.pedal is not self.pedal
        self.fw, self.pedal = fw, fw.pedal
        self.modelo = fw.modelo()
        if troca:                                    # the last .bin and the CAB fits were for the other pedal
            self.ultimo_bin, self.ajustes = None, {}
            self.escreve(t("Pedaleira trocada: agora {pedal}. Gere o .bin de novo antes de enviar.",
                           pedal=self.pedal.titulo))
        self.cfg["pedal"] = self.pedal.id
        salva_config(self.cfg)
        self.title(f"{TITULO} - {self.pedal.titulo}")
        self._mostra_aviso()
        self.var_updater.set(str(fw.caminho))
        self.lbl_updater.configure(text=t("✓ {pedal} original conferido", pedal=self.pedal.titulo), style="Ok.TLabel")
        textos = fw.textos_firmware()
        for cb in self.cb_rot:
            cb.configure(values=textos)
        self._atualiza_tudo()

    # ------------------------------------------------------------ IRs
    def _chave(self, ir):
        return (ir.caminho, ir.pontos, ir.canal, ir.normalizar, ir.cortar_inicio)

    def _processado(self, ir):
        k = self._chave(ir)
        if k not in self.cache:
            self.cache[k] = nucleo.processa(ir)
        return self.cache[k]

    def _adiciona_irs(self):
        livres = self.modelo.nir_max - len(self.projeto.irs)
        if livres <= 0:
            messagebox.showinfo(TITULO, t("O CabIR aceita no máximo {n} IRs.", n=self.modelo.nir_max))
            return
        ps = filedialog.askopenfilenames(title=t("Escolha os IRs (.wav)"), filetypes=[("IR (.wav)", "*.wav"),
                                                                                       (t("Todos"), "*.*")],
                                         initialdir=self.cfg.get("pasta_irs"))
        if not ps:
            return
        self.cfg["pasta_irs"] = str(Path(ps[0]).parent)
        salva_config(self.cfg)
        if len(ps) > livres:
            messagebox.showwarning(TITULO, t("Só cabem mais {n} IR(s); os outros foram ignorados.", n=livres))
            ps = ps[:livres]
        espaco = self._espaco()
        for p in ps:
            pontos = 1024 if espaco["livre"] >= 2048 else 512 if espaco["livre"] >= 1024 else 256
            ir = nucleo.IR(p, linhas=nucleo.nome_sugerido(p), pontos=pontos)
            try:
                self._processado(ir)
            except Exception as e:                               # noqa: BLE001
                messagebox.showerror(TITULO, f"{Path(p).name}:\n{e}")
                continue
            self.projeto.irs.append(ir)
            espaco = self._espaco()
            self.escreve(t("+ {arquivo} ({pontos} pontos)", arquivo=Path(p).name, pontos=pontos))
        self._mudou()
        if self.projeto.irs:
            self._seleciona_indice(len(self.projeto.irs) - 1)

    def _remove_ir(self):
        if self.sel_ir is None:
            return
        i = self.sel_ir
        del self.projeto.irs[i]
        self.sel_ir = None
        self._mudou()
        if self.projeto.irs:
            self._seleciona_indice(min(i, len(self.projeto.irs) - 1))
        else:
            self._seleciona_ir()

    def _move_ir(self, d):
        i = self.sel_ir
        if i is None or not 0 <= i + d < len(self.projeto.irs):
            return
        irs = self.projeto.irs
        irs[i], irs[i + d] = irs[i + d], irs[i]
        self._mudou()
        self._seleciona_indice(i + d)

    def _todos_pontos(self, p):
        for ir in self.projeto.irs:
            ir.pontos = p
        self._mudou()
        if self.sel_ir is not None:
            self._seleciona_indice(self.sel_ir)

    def _seleciona_indice(self, i):
        iid = str(i)
        if self.tv_irs.exists(iid):
            self.tv_irs.selection_set(iid)
            self.tv_irs.see(iid)
        self._seleciona_ir()

    def _seleciona_ir(self):
        s = self.tv_irs.selection()
        self.sel_ir = int(s[0]) if s else None
        self._editando = True
        if self.sel_ir is None:
            for v in self.var_lin:
                v.set("")
            self.lbl_info_ir.configure(text="")
            self.graf_ir.mostra([], [], t("adicione IRs e selecione um"))
        else:
            ir = self.projeto.irs[self.sel_ir]
            for v, lin in zip(self.var_lin, ir.linhas):
                v.set(lin)
            self.var_pontos.set(str(ir.pontos))
            self.var_canal.set(t(ir.canal))
            self.var_norm.set(ir.normalizar)
            self.var_corta.set(ir.cortar_inicio)
            self._mostra_ir(ir)
        self._editando = False

    def _edita_ir(self):
        if self._editando or self.sel_ir is None:
            return
        ir = self.projeto.irs[self.sel_ir]
        ir.linhas = [v.get() for v in self.var_lin]
        try:
            ir.pontos = int(self.var_pontos.get())
        except ValueError:
            pass
        ir.canal = self._canal(self.var_canal.get()) or ir.canal
        ir.normalizar = self.var_norm.get()
        ir.cortar_inicio = self.var_corta.get()
        self._mudou(manter_selecao=True)
        self._mostra_ir(ir)

    def _mostra_ir(self, ir):
        try:
            r = self._processado(ir)
        except Exception as e:                                   # noqa: BLE001
            self.lbl_info_ir.configure(text=t("Erro: {erro}", erro=e))
            self.graf_ir.mostra([], [], t("erro ao ler o IR"))
            return
        erro = nucleo.valida_linhas(ir.linhas)
        cauda = r["cauda_pct"]
        aviso = t("  (perde pouco)" if cauda < 1 else "  (perde parte do som: considere mais pontos)"
                  if cauda < 5 else "  (perde bastante: use mais pontos)")
        txt = "\n".join((
            ir.nome_arquivo(),
            t("Original: {ms:.0f} ms, {fs} Hz, {canais} canal(is)", ms=r["duracao_ms"], fs=r["fs"], canais=r["canais"]),
            t("Usando {pontos} pontos = {ms:.1f} ms, ocupa {tam}", pontos=ir.pontos, ms=1000 * ir.pontos / nucleo.FS,
              tam=fmt_b(2 * ir.pontos)),
            t("Energia cortada no fim: {cauda:.2f}%{aviso}", cauda=cauda, aviso=aviso),
            t("Erro de quantização (int16): {erro:.0f} dB", erro=r["erro_q_db"])))
        if erro:
            txt += "\n" + t("Nome: {erro}", erro=erro)
        self.lbl_info_ir.configure(text=txt, foreground=COR["erro"] if erro else COR["legenda"])
        self.graf_ir.mostra(nucleo.GRADE, [(r["curva_inteiro"], "#9aa0a6", t("IR inteiro")),
                                           (r["curva_cortado"], CORES_IR[self.sel_ir % len(CORES_IR)],
                                            t("{pontos} pontos (no pedal)", pontos=ir.pontos))])

    def _canal(self, mostrado):
        """Channel value stored in the project ('esquerdo'...) from the text shown in the combobox."""
        return next((c for c in nucleo.CANAIS if t(c) == mostrado), None)

    # ------------------------------------------------------------ CABs
    def _seleciona_cab(self):
        s = self.tv_cabs.selection()
        self.sel_cab = int(s[0]) if s else None
        self._editando = True
        troca = self.projeto.cabs.get(self.sel_cab) if self.sel_cab is not None else None
        self.var_canal_cab.set(t(troca.canal if troca else "esquerdo"))
        self.var_manter.set(not (troca and troca.rotulo))
        orig = self.fw.nomes_cabs()[self.sel_cab] if (self.fw and self.sel_cab is not None) else ("", "", "")
        rot = troca.rotulo if (troca and troca.rotulo) else list(orig)
        for v, lin in zip(self.var_rot, rot):
            v.set(lin)
        for cb in self.cb_rot:
            cb.configure(state="disabled" if self.var_manter.get() else "normal")
        self._editando = False
        self._mostra_cab()

    def _escolhe_ir_cab(self):
        if not self.fw:
            messagebox.showinfo(TITULO, t("Escolha o updater oficial primeiro (lá em cima)."))
            return
        if self.sel_cab is None:
            messagebox.showinfo(TITULO, t("Selecione um CAB na lista."))
            return
        p = filedialog.askopenfilename(title=t("IR para o CAB {n}", n=self.sel_cab),
                                       filetypes=[("IR (.wav)", "*.wav"), (t("Todos"), "*.*")],
                                       initialdir=self.cfg.get("pasta_irs"))
        if not p:
            return
        self.cfg["pasta_irs"] = str(Path(p).parent)
        salva_config(self.cfg)
        self.projeto.cabs[self.sel_cab] = nucleo.TrocaCab(p, canal=self._canal(self.var_canal_cab.get()) or "esquerdo")
        self.ajustes.pop(self.sel_cab, None)
        self._mudou()
        self._ajusta_cab_sel()

    def _limpa_cab(self):
        if self.sel_cab is not None and self.sel_cab in self.projeto.cabs:
            del self.projeto.cabs[self.sel_cab]
            self.ajustes.pop(self.sel_cab, None)
            self._mudou()
            self._seleciona_cab()

    def _edita_cab(self):
        if self._editando or self.sel_cab is None:
            return
        for cb in self.cb_rot:
            cb.configure(state="disabled" if self.var_manter.get() else "normal")
        troca = self.projeto.cabs.get(self.sel_cab)
        if not troca:
            return
        canal = self._canal(self.var_canal_cab.get()) or troca.canal
        if canal != troca.canal:
            troca.canal = canal
            self.ajustes.pop(self.sel_cab, None)
        troca.rotulo = None if self.var_manter.get() else [v.get() for v in self.var_rot]
        self._mudou()
        self._mostra_cab()

    def _ajusta_cab_sel(self):
        n = self.sel_cab
        if n is None or n not in self.projeto.cabs or not self.fw:
            return
        troca = self.projeto.cabs[n]
        fw = self.fw

        def fim(r, e):
            if e:
                messagebox.showerror(TITULO, f"CAB {n}: {e}")
                self.escreve(t("CAB {n}: erro: {erro}", n=n, erro=e))
                return
            if self.projeto.cabs.get(n) is not troca or not nucleo.ajuste_vale(r, troca):
                self.escreve(t("CAB {n}: o IR ou o canal mudou durante o ajuste; resultado descartado", n=n))
                self._mostra_cab()
                return
            self.ajustes[n] = r
            self.escreve(t("CAB {n}: ajuste pronto, erro RMS {rms} dB (máx. {mx} dB)", n=n, rms=r["erro_rms_db"],
                           mx=r["erro_max_db"]))
            self._atualiza_tudo()
        self._tarefa(lambda: nucleo.ajusta_cab(fw, troca, n), fim,
                     t("CAB {n}: ajustando {arquivo} (alguns segundos)...", n=n, arquivo=Path(troca.caminho).name))

    def _mostra_cab(self):
        n = self.sel_cab
        if n is None or not self.fw:
            self.lbl_info_cab.configure(text="" if self.fw else t("Escolha o updater oficial primeiro."))
            self.graf_cab.mostra([], [], t("selecione um CAB"))
            return
        troca = self.projeto.cabs.get(n)
        aj = self.ajustes.get(n) if troca and nucleo.ajuste_vale(self.ajustes.get(n), troca) else None
        txt = f"CAB {n}: " + " / ".join(t for t in self.fw.nomes_cabs()[n] if t)
        cor = COR["legenda"]
        if troca:
            txt += f"\nIR: {Path(troca.caminho).name}"
            if troca.rotulo:
                faltam = [t for t in troca.rotulo if not self.fw.texto_existe(t)]
                erro = nucleo.valida_linhas(troca.rotulo, nucleo.LIMITES_ROTULO)
                if erro or faltam:
                    txt += "\n" + t("Rótulo: {erro}", erro=erro or t("não existe no firmware: {textos}",
                                                                        textos=", ".join(faltam)))
                    cor = COR["erro"]
        self.lbl_info_cab.configure(text=txt, foreground=cor)
        if aj:
            self.graf_cab.mostra(aj["grade"], [(aj["curva_original"], "#9aa0a6", t("CAB original")),
                                               (aj["curva_alvo"], "#2a78d6", "IR"),
                                               (aj["curva_ajuste"], "#e8743b",
                                                t("ajuste ({rms} dB RMS)", rms=aj["erro_rms_db"]))])
        else:
            self.graf_cab.mostra([], [], t("sem troca neste CAB") if not troca else t("clique em 'Ajustar agora'"))

    # ------------------------------------------------------------ refresh
    def _mudou(self, manter_selecao=False):
        self.sujo = True
        self._atualiza_tudo(manter_selecao)

    def _espaco(self):
        arte = len(self.fw.arte()) if self.fw else nucleo.arte_estimada(self.pedal)
        return self.modelo.espaco([ir.pontos for ir in self.projeto.irs], arte)

    def _atualiza_tudo(self, manter_selecao=False):
        esp = self._espaco()
        existentes = set(self.tv_irs.get_children())
        for k, ir in enumerate(self.projeto.irs):
            vals = (k, ir.nome_arquivo(), " / ".join(ir.linhas), ir.pontos, t(ir.canal), fmt_b(2 * ir.pontos))
            if str(k) in existentes:
                self.tv_irs.item(str(k), values=vals)
                existentes.discard(str(k))
            else:
                self.tv_irs.insert("", "end", iid=str(k), values=vals,
                                   tags=(f"c{k % len(CORES_IR)}",))
            self.tv_irs.item(str(k), tags=(f"c{k % len(CORES_IR)}",))
        for iid in existentes:
            self.tv_irs.delete(iid)
        for k, c in enumerate(CORES_IR):
            self.tv_irs.tag_configure(f"c{k}", foreground=c)
        nomes = self.fw.nomes_cabs() if self.fw else [("?", "", "")] * nucleo.N_CABS
        existentes = set(self.tv_cabs.get_children())
        for n in range(nucleo.N_CABS):
            troca = self.projeto.cabs.get(n)
            aj = self.ajustes.get(n) if troca and nucleo.ajuste_vale(self.ajustes.get(n), troca) else None
            vals = (n, " / ".join(t for t in nomes[n] if t),
                    Path(troca.caminho).name if troca else "",
                    (f"{aj['erro_rms_db']} dB" if aj else t("a ajustar")) if troca else "",
                    " / ".join(troca.rotulo) if (troca and troca.rotulo) else "")
            if str(n) in existentes:
                self.tv_cabs.item(str(n), values=vals)
            else:
                self.tv_cabs.insert("", "end", iid=str(n), values=vals)
        self.esp = esp
        self._desenha_barra()
        n = len(self.projeto.irs)
        if n > self.modelo.nir_max:
            self.lbl_mem.configure(text=t(
                "A {pedal} aceita no máximo {nmax} IRs no CabIR: remova {k}.", pedal=self.pedal.nome,
                nmax=self.modelo.nir_max, k=n - self.modelo.nir_max), foreground=COR["erro"])
        elif esp["livre"] >= 0:
            self.lbl_mem.configure(text=t(
                "Seção nova: {total} de {limite} usados, {livre} livres  |  IRs: {n} de {nmax}  |  cabe mais: "
                "{a} de 1024, {b} de 512 ou {c} de 256 pontos", total=fmt_b(esp["total"]), limite=fmt_b(esp["limite"]),
                livre=fmt_b(esp["livre"]), n=n, nmax=self.modelo.nir_max, a=esp["livre"] // 2048,
                b=esp["livre"] // 1024, c=esp["livre"] // 512), foreground=COR["texto"])
        else:
            self.lbl_mem.configure(text=t(
                "NÃO CABE: faltam {falta}. Diminua os pontos de algum IR ou remova um IR.",
                falta=fmt_b(-esp["livre"])), foreground=COR["erro"])
        self.lbl_mem2.configure(text=t(
            "Fixo do CabIR (interface, filtros, banco e nomes): {fixo}  |  arte do display: {arte}  |  código de "
            "áudio na área do Bomber: {codigo} de {limite}  |  trocas de CAB: {cabs} (0 B)", fixo=fmt_b(esp["fixo"]),
            arte=fmt_b(esp["arte"]), codigo=fmt_b(esp["codigo"]), limite=fmt_b(esp["codigo_limite"]),
            cabs=len(self.projeto.cabs)))
        if self.sel_cab is not None:
            self._mostra_cab()
        self._atualiza_botoes()

    def _desenha_barra(self):
        c = self.barra
        c.delete("all")
        esp = getattr(self, "esp", None)
        w, h = c.winfo_width(), c.winfo_height()
        if not esp or w < 20:
            return
        escala = max(esp["limite"], esp["total"])
        x = 1.0

        def seg(n, cor, rot=""):
            nonlocal x
            dx = (w - 2) * n / escala
            c.create_rectangle(x, 2, x + dx, h - 2, fill=cor, outline=COR["painel"])
            if rot and dx > 34:
                c.create_text(x + dx / 2, h / 2, text=rot, fill="white", font=("Segoe UI", 8, "bold"))
            x += dx

        seg(esp["fixo"], COR_FIXO, "CabIR")
        for k, b in enumerate(esp["por_ir"]):
            seg(b, CORES_IR[k % len(CORES_IR)], f"IR {k}")
        seg(esp["arte"], COR_ARTE, t("arte"))
        if esp["livre"] >= 0:
            seg(esp["livre"], COR["painel"])
        lim = 1 + (w - 2) * esp["limite"] / escala
        c.create_line(lim, 0, lim, h, fill=COR_ESTOURO if esp["livre"] < 0 else COR["marca"], width=2)

    def _atualiza_botoes(self):
        pode = bool(self.fw) and not self.ocupado and (self.projeto.irs or self.projeto.cabs) \
            and self.esp["livre"] >= 0 and len(self.projeto.irs) <= self.modelo.nir_max
        self.btn_gerar.configure(state="normal" if pode else "disabled")
        self.btn_enviar.configure(state="normal" if (pode or (self.ultimo_bin and not self.sujo))
                                  and not self.ocupado else "disabled")

    # ------------------------------------------------------------ project
    def _salva_projeto(self):
        p = filedialog.asksaveasfilename(title=t("Salvar projeto"), defaultextension=".json",
                                         filetypes=[(t("Projeto do loader"), "*.json")],
                                         initialdir=self.cfg.get("pasta_projetos"))
        if p:
            self.projeto.salvar(p)
            self.cfg["pasta_projetos"] = str(Path(p).parent)
            salva_config(self.cfg)
            self.escreve(t("projeto salvo: {p}", p=p))

    def _abre_projeto(self, p=None):
        p = p or filedialog.askopenfilename(title=t("Abrir projeto"), filetypes=[(t("Projeto do loader"), "*.json")],
                                            initialdir=self.cfg.get("pasta_projetos"))
        if not p:
            return
        try:
            pr = nucleo.Projeto.abrir(p)
            faltam = [ir.caminho for ir in pr.irs if not Path(ir.caminho).exists()] + \
                     [t.caminho for t in pr.cabs.values() if not Path(t.caminho).exists()]
            if faltam:
                raise ValueError(t("arquivos de IR não encontrados:\n{lista}", lista="\n".join(faltam)))
            for ir in pr.irs:
                self._processado(ir)
        except Exception as e:                                   # noqa: BLE001
            messagebox.showerror(TITULO, t("Não abri o projeto:\n{erro}", erro=e))
            return
        self.projeto, self.ajustes, self.sel_ir = pr, {}, None
        self.cfg["pasta_projetos"] = str(Path(p).parent)
        salva_config(self.cfg)
        self.escreve(t("projeto aberto: {p}", p=p))
        for arquivo, antes, depois in pr.ajustes:
            self.escreve(t("nome ajustado ({arquivo}): {antes} -> {depois}", arquivo=arquivo,
                           antes=" / ".join(antes), depois=" / ".join(depois)))
        self._mudou()
        if pr.ajustes:
            messagebox.showinfo(TITULO, t("{n} nome(s) de IR passavam do limite de caracteres e foram encurtados. "
                                          "Confira e salve o projeto para manter os novos nomes.", n=len(pr.ajustes)))
        if pr.irs:
            self._seleciona_indice(0)

    # ------------------------------------------------------------ build / send
    def _confere_antes(self):
        for k, ir in enumerate(self.projeto.irs):
            erro = nucleo.valida_linhas(ir.linhas)
            if erro:
                self.nb.select(0)
                self._seleciona_indice(k)
                messagebox.showerror(TITULO, f"IR {k} ({ir.nome_arquivo()}): {erro}")
                return False
        return True

    def _saida_valida(self, pasta):
        """None if the folder can be used for the output, otherwise the reason."""
        if not pasta:
            return t("nenhuma pasta escolhida")
        p = Path(pasta).resolve()
        if p == nucleo.HERE.parent or nucleo.HERE.parent in p.parents:
            return t("a pasta fica dentro do projeto pedalforge")
        if p.exists() and not p.is_dir():
            return t("o caminho não é uma pasta")
        return None

    def _mostra_saida(self):
        pasta = self.cfg.get("saida")
        if pasta and not self._saida_valida(pasta):
            txt = pasta if len(pasta) <= 45 else "…" + pasta[-44:]
            self.lbl_saida.configure(text=t("Salvar em: {pasta}", pasta=txt))
        else:
            self.lbl_saida.configure(text=t("Salvar em: (escolha ao gerar)"))

    def _troca_saida(self):
        """Asks for the output folder; returns it (and saves it) or None if cancelled/invalid."""
        ini = self.cfg.get("saida") or str(Path.home() / "Documents")
        pasta = filedialog.askdirectory(title=t("Pasta onde salvar o .bin (fora da pasta do pedalforge)"),
                                        initialdir=ini, mustexist=False)
        if not pasta:
            return None
        erro = self._saida_valida(pasta)
        if erro:
            messagebox.showerror(TITULO, t("Escolha outra pasta: {erro}.", erro=erro))
            return None
        self.cfg["saida"] = pasta
        salva_config(self.cfg)
        self._mostra_saida()
        return pasta

    def _gerar(self, depois=None):
        if not self._confere_antes():
            return
        pasta = self.cfg.get("saida")
        if self._saida_valida(pasta):
            pasta = self._troca_saida()
            if not pasta:
                return
        fw, projeto, modelo, ajustes = self.fw, self.projeto, self.modelo, dict(self.ajustes)

        def fim(r, e):
            if e:
                self.escreve(t("ERRO: {erro}", erro=e))
                messagebox.showerror(TITULO, t("A imagem não foi gerada:\n{erro}", erro=e))
                return
            self.ultimo_bin = r
            self.sujo = False
            self.escreve(t("pronto: {p}", p=r))
            if depois:
                depois()
            else:
                messagebox.showinfo(TITULO, t("Imagem gerada:\n{p}\n\nUse 'Enviar para a pedaleira' para gravar.", p=r))
        self._tarefa(lambda: nucleo.gerar(fw, projeto, pasta, modelo, ajustes, log=self._log_thread), fim,
                     t("gerando a imagem..."))

    def _enviar(self):
        if self.sujo or not self.ultimo_bin:
            if not messagebox.askokcancel(TITULO, t("Primeiro é preciso gerar o .bin com as escolhas atuais. "
                                                    "Gerar agora?")):
                return
            self._gerar(depois=self._enviar)
            return
        import atualizar as atu
        try:
            firmware, secs, exe, modo, pedal = atu.prepara(self.ultimo_bin, self.fw.caminho)
        except Exception as e:                                   # noqa: BLE001
            messagebox.showerror(TITULO, t("Firmware recusado:\n{erro}", erro=e))
            return
        texto = atu.resumo(Path(self.ultimo_bin), firmware, secs, pedal)
        aviso = "" if self.modelo.testado else t(
            "\n\nATENÇÃO: esta versão do CabIR ainda não foi testada num pedal real. "
            "Tenha o backup da flash antes de continuar.")
        if not messagebox.askokcancel(TITULO + t(" - enviar"),
                                      texto + aviso + pedal.instrucoes() + t("\n\nAbrir o updater agora?"),
                                      icon="warning"):
            return
        destino = atu.abre_updater(firmware, exe, pedal)
        self.escreve(t("updater aberto: {p}", p=destino))

    def _fechar(self):
        if self.sujo and (self.projeto.irs or self.projeto.cabs) and not messagebox.askyesno(
                TITULO, t("Há alterações que não foram salvas nem geradas. Sair mesmo assim?")):
            return
        self.destroy()


def main():
    estado = None
    while True:
        try:
            app = Loader(sys.argv[1] if len(sys.argv) > 1 else None, estado=estado)
        except Exception as e:                                   # noqa: BLE001
            erro_fatal(t("Loader Zoom - erro ao abrir"), e)
            sys.exit(1)
        app.report_callback_exception = lambda tipo, e, tb: erro_fatal(t("Loader Zoom - erro"), e)
        app.mainloop()
        estado = app.reabrir                                     # set by _troca_idioma
        if not estado:
            break


if __name__ == "__main__":
    main()
