#!/usr/bin/env python3
"""
g3_loader_nucleo.py - headless core of the Zoom G3 (2.10) IR loader.

Used by the window (g3_loader.py) and usable from the command line:
  - reads the official 2.10 updater the user downloaded (checks the SHA-256);
  - processes each IR (.wav from any folder): channel, sound onset, number of
    taps (256/512/768/1024), normalization, int16 quantization;
  - computes the space: the new section has 10,952 B (flash limit at 0xF3000);
  - builds the CabIR section from the precompiled model (cabir/cabir_modelo.json),
    without needing TI's compiler;
  - optionally fits IRs to the amps' CABs (g3_cab_fit, biquads only, 0 B in the section);
  - generates the .bin with g3_rebuild_image.py (the usual checks).

Command-line usage (project saved by the window):
    python g3_loader_nucleo.py projeto.json <updater.exe> <output_dir>
"""
import json
import os
import struct
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "cabir"))
from g3_i18n import t                                           # noqa: E402

MODELO_PADRAO = HERE / "cabir" / "cabir_modelo.json"
KNOBS_PADRAO = HERE / "cabir" / "f14_knobs.json"
PONTOS = (256, 512, 768, 1024)
CANAIS = ("esquerdo", "direito", "media")
FS = 44100
ARTE_ESTIMADA = 456                    # size of the art generated from 2.10 (checked when generating)
LINHA_MAX = 9                          # characters per name line on the display (bank maximum)
LIMITES = (9, 5, 9)                    # per line: the 2nd one past 5-6 spills into the neighboring element (pedal, 29/11)
EXE_SHA = "b78706aff25de25ee101c372bd669f288e394816191389d35b555c6defda04eb"
BIN_SHA = "1f6da8f8d7fead8f9f32062b283e3e482e1f6afb278106c8764b9ec2b54839e3"
CAB_NAMES = 0xC00D47D8                 # 3 text pointers per CAB (g3_rebuild_image.py)
N_CABS = 22                            # CABs 0..21 (22 is the neutral one)
GRADE = np.geomspace(40, 16000, 200)   # curve grid for the window


# ---------------------------------------------------------------- precompiled model
class Modelo:
    def __init__(self, d):
        self.d = d
        self.nir_max = d["nir_max"]
        self.magico = int(d["magico"], 16)
        self.sec_lo = int(d["secao_lo"], 16)
        self.sec_tam = d["secao_tam"]
        self.codigo = bytes.fromhex(d["codigo_hex"])
        self.codigo_addr = int(d["codigo_addr"], 16)
        self.codigo_limite = int(d["codigo_limite"], 16)
        self.prefixo = bytes.fromhex(d["prefixo_hex"])
        self.sym = {k: int(v, 16) for k, v in d["simbolos"].items()}
        self.testado = bool(d.get("testado_no_pedal"))
        if self.sec_lo + len(self.prefixo) != self.sym["cabir_banco_amostras"]:
            raise ValueError("modelo inconsistente: o prefixo nao termina nas amostras")

    @classmethod
    def carregar(cls, caminho=MODELO_PADRAO):
        return cls(json.loads(Path(caminho).read_text(encoding="utf-8")))

    def montar_secao(self, irs, arte):
        """irs: list of (q int16, scale, (L1, L2, L3)). Returns the new section's bytes
        (without the art if arte == b""). The art goes right after the samples, 4-aligned."""
        n = len(irs)
        if n > self.nir_max:
            raise ValueError(t("no maximo {n} IRs", n=self.nir_max))
        N = self.nir_max
        sec = bytearray(self.prefixo)
        tams = [len(q) for q, _, _ in irs]
        inis = [sum(tams[:k]) for k in range(n)]
        pad = [0] * (N - n)
        cab = struct.pack(f"<II{N}f{N}i{N}I{N}I", self.magico, n,
                          *([float(e) for _, e, _ in irs] + pad),
                          *([int(np.sum(q, dtype=np.int64)) for q, _, _ in irs] + pad),
                          *(inis + pad), *(tams + pad))
        o = self.sym["cabir_banco"] - self.sec_lo
        sec[o:o + len(cab)] = cab
        nomes = bytearray(N * 3 * 12)
        for k, (_, _, lin) in enumerate(irs):
            for j, texto in enumerate(lin):
                b = texto.encode("ascii")
                nomes[(k * 3 + j) * 12:(k * 3 + j) * 12 + len(b)] = b
        o = self.sym["cabir_banco_nome"] - self.sec_lo
        sec[o:o + len(nomes)] = nomes
        for q, _, _ in irs:
            sec += np.asarray(q, dtype="<i2").tobytes()
        if arte:
            sec += bytes(-len(sec) % 4) + arte + bytes(-len(arte) % 4)
        return bytes(sec)

    def endereco_arte(self, total_pontos):
        o = len(self.prefixo) + 2 * total_pontos
        return self.sec_lo + o + (-o % 4)

    def espaco(self, pontos, arte=ARTE_ESTIMADA):
        """New section usage for a list of tap counts."""
        fixo = len(self.prefixo)
        amostras = 2 * sum(pontos)
        alinh = -(fixo + amostras) % 4
        arte_t = arte + (-arte % 4)
        total = fixo + amostras + alinh + arte_t
        return dict(limite=self.sec_tam, fixo=fixo, amostras=amostras, arte=arte_t + alinh,
                    por_ir=[2 * p for p in pontos], total=total, livre=self.sec_tam - total,
                    codigo=len(self.codigo), codigo_limite=self.codigo_limite - self.codigo_addr)


# ---------------------------------------------------------------- IRs
@dataclass
class IR:
    caminho: str
    linhas: list = field(default_factory=lambda: ["IR", "", ""])
    pontos: int = 1024
    canal: str = "esquerdo"
    normalizar: bool = True
    cortar_inicio: bool = True

    def valida(self):
        if self.pontos not in PONTOS:
            raise ValueError(t("{arquivo}: pontos tem de ser um de {pontos}", arquivo=self.nome_arquivo(), pontos=PONTOS))
        if self.canal not in CANAIS:
            raise ValueError(t("{arquivo}: canal invalido", arquivo=self.nome_arquivo()))
        erro = valida_linhas(self.linhas)
        if erro:
            raise ValueError(f"{self.nome_arquivo()}: {erro}")

    def nome_arquivo(self):
        return Path(self.caminho).name


def valida_linhas(linhas):
    if len(linhas) != 3:
        return t("o nome precisa de 3 linhas")
    for j, lin in enumerate(linhas):
        if len(lin) > LIMITES[j]:
            return t("linha {n} ('{texto}') passa de {lim} caracteres", n=j + 1, texto=lin, lim=LIMITES[j])
        if not all(32 <= ord(c) < 127 for c in lin) or '"' in lin or "\\" in lin:
            return t("'{texto}': use so letras, numeros e simbolos simples (sem acentos, aspas ou \\)", texto=lin)
    if not any(lin.strip() for lin in linhas):
        return t("o nome nao pode ficar vazio")
    return None


def nome_sugerido(caminho):
    """3 lines from the first 3 words of the file name, truncated to LIMITES.
    E.g. 'Orange 4x12 V30 shure57 cn.wav' -> ORANGE / 4x12 / V30."""
    import re
    pal = [p for p in Path(caminho).stem.replace("_", " ").replace("-", " ").split() if p]
    lin = []
    for j, p in enumerate(pal[:3]):
        p = "".join(c for c in p if 32 <= ord(c) < 127 and c not in '"\\')
        p = re.sub(r"(\d)X(\d)", r"\1x\2", p.upper())            # 4X12 -> 4x12
        lin.append(p[:LIMITES[j]])
    return (lin + ["", "", ""])[:3]


def ler_wav(caminho):
    """(fs, channels, float matrix [samples, channels])."""
    try:
        import soundfile as sf
        x, fs = sf.read(str(caminho), dtype="float64", always_2d=True)
    except Exception:                                          # noqa: BLE001
        from scipy.io import wavfile
        fs, x = wavfile.read(caminho)
        if np.issubdtype(x.dtype, np.integer):
            x = x.astype(np.float64) / np.iinfo(x.dtype).max
        x = np.atleast_2d(x.astype(np.float64).T).T
    if x.size == 0:
        raise ValueError(t("{arquivo}: arquivo sem amostras", arquivo=Path(caminho).name))
    return fs, x.shape[1], x


def _sinal(ir):
    """IR signal at 44.1 kHz, with channel and onset applied."""
    from math import gcd
    fs, ch, x = ler_wav(ir.caminho)
    if ir.canal == "direito" and ch > 1:
        s = x[:, 1]
    elif ir.canal == "media" and ch > 1:
        s = x.mean(axis=1)
    else:
        s = x[:, 0]
    if ir.cortar_inicio:                                        # same criterion as g3_ir_survey.load
        pk = np.max(np.abs(s)) or 1
        on = int(np.argmax(np.abs(s) > pk * 0.01))
        s = s[max(0, on - 8):]
    if fs != FS:
        from scipy.signal import resample_poly
        g = gcd(FS, fs)
        s = resample_poly(s, FS // g, fs // g)
    return fs, ch, s


def _curva(h):
    n = 1 << 15
    f = np.fft.rfftfreq(n, 1 / FS)
    p = np.abs(np.fft.rfft(h, n)) ** 2
    out = np.empty(len(GRADE))
    for i, g in enumerate(GRADE):                               # 1/6 octave
        m = (f[1:] >= g * 2 ** (-1 / 12)) & (f[1:] <= g * 2 ** (1 / 12))
        out[i] = 10 * np.log10(np.mean(p[1:][m]) + 1e-20) if m.any() else np.nan
    return out


def processa(ir):
    """Converts an IR. Returns a dict with q (int16), esc, erro_q_db, cauda_pct, duracao_ms, fs,
    canais and the curves (dB on GRADE) of the full IR and the truncated IR."""
    from make_ir_header import converte
    ir.valida()
    fs, ch, s = _sinal(ir)
    q, esc, err = converte(s, FS, ir.pontos, normalizar=ir.normalizar)
    e = s ** 2
    tot = float(np.sum(e)) or 1.0
    cauda = 100.0 * float(np.sum(e[ir.pontos:])) / tot
    h = q.astype(np.float64) * esc
    # the full IR on the same scale as the truncated one (same normalization gain)
    m = min(len(s), ir.pontos)
    k = float(np.dot(h[:m], s[:m]) / (np.dot(s[:m], s[:m]) or 1))
    return dict(q=q, esc=float(np.float32(esc)), erro_q_db=float(err), cauda_pct=cauda,
                duracao_ms=1000.0 * len(s) / FS, fs=fs, canais=ch,
                curva_inteiro=_curva(s * k), curva_cortado=_curva(h))


# ---------------------------------------------------------------- firmware
class Firmware:
    """Official 2.10 updater, read and checked."""

    def __init__(self, caminho):
        import hashlib
        import pefile
        from g3_map_effects import Mem
        self.caminho = Path(caminho)
        exe = self.caminho.read_bytes()
        if hashlib.sha256(exe).hexdigest() != EXE_SHA:
            raise ValueError(t("este arquivo nao e o updater oficial 'Zoom G3v2 G3X System v2.10 Updater.exe' "
                               "(SHA-256 diferente)"))
        pe = pefile.PE(data=exe)
        for entry in pe.DIRECTORY_ENTRY_RESOURCE.entries:
            if entry.name and entry.name.decode() == "BIN":
                r = entry.directory.entries[0].directory.entries[0].data.struct
                off = pe.get_offset_from_rva(r.OffsetToData)
                self.blob = exe[off:off + r.Size]
                break
        else:
            raise ValueError(t("recurso BIN nao encontrado no updater"))
        if hashlib.sha256(self.blob).hexdigest() != BIN_SHA:
            raise ValueError(t("o firmware dentro do updater nao e o 2.10 esperado"))
        self.mem = Mem.from_ais(self.blob)
        self._arte = None
        self._cabs = None

    def arte(self):
        if self._arte is None:
            from make_art import gera_arte
            self._arte = gera_arte(self.mem)[0]
        return self._arte

    def _cstr(self, addr):
        r = self.mem.raw(addr, 16)
        return r[:r.index(0)].decode("ascii", "replace")

    def nomes_cabs(self):
        """[(L1, L2, L3)] of CABs 0..21 as they appear on the display."""
        return [tuple(self._cstr(self.mem.u32(CAB_NAMES + k * 12 + 4 * j)) for j in range(3))
                for k in range(N_CABS)]

    def cabs(self):
        if self._cabs is None:
            from g3_cab_response import load_cabs
            self._cabs = load_cabs(self.mem)
        return self._cabs

    def textos_secao9(self):
        """(Whole) texts that already exist in section 9: the only ones accepted in CAB labels."""
        s9 = next(d for i, _, d in self.mem.secs if i == 9)
        out, ini = set(), 0
        for k, b in enumerate(s9):
            if b == 0:
                t = s9[ini:k]
                if 1 <= len(t) <= LINHA_MAX and all(32 <= c < 127 for c in t):
                    out.add(t.decode())
                ini = k + 1
        return sorted(out, key=lambda t: (t.upper(), t))

    def texto_existe(self, t):
        s9 = next(d for i, _, d in self.mem.secs if i == 9)
        return (t.encode("ascii", "replace") + b"\0") in s9


# ---------------------------------------------------------------- IR in place of a CAB
@dataclass
class TrocaCab:
    caminho: str
    canal: str = "esquerdo"
    rotulo: list = None                # None = keep the CAB's original label


RESTARTS_CAB = 48                      # g3_cab_fit.fit tries; 12 can land in a worse local minimum


def ajuste_vale(aj, troca):
    """True if a cached ajusta_cab() result still matches the swap (same IR file and channel)."""
    return bool(aj) and aj.get("ir") == troca.caminho and aj.get("canal") == troca.canal


def ajusta_cab(fw, troca, n_cab):
    """Fits the IR to a CAB's biquads (g3_cab_fit). Returns the block and the curves."""
    import g3_cab_fit as cf
    from g3_cab_response import response
    caminho, canal = troca.caminho, troca.canal                 # read once: the window may edit troca meanwhile
    ir = IR(caminho, pontos=1024, canal=canal, cortar_inicio=True)
    _, _, s = _sinal(ir)
    n = 1 << int(np.ceil(np.log2(max(len(s), 4096) * 2)))
    H = np.fft.rfft(s, n)
    f = np.fft.rfftfreq(n, 1 / FS)
    db = 20 * np.log10(np.abs(H) + 1e-12)
    keep = (f >= 20) & (f <= 20000)
    alvo = np.interp(np.log(cf.GRID), np.log(f[keep]), cf.smooth_oct(f[keep], db[keep]))
    ptrs, cabs = fw.cabs()
    ref = cf.reference_level(cabs)
    alvo = alvo - np.mean(alvo[cf.BAND]) + ref
    secs, rms, mx = cf.fit(alvo, restarts=RESTARTS_CAB)
    blk = cf.build_block(cabs[22], secs)
    raio = cf.check_stable(blk)
    if raio >= 0.9999:
        raise ValueError(t("ajuste instavel (raio {raio:.5f}); tente outro IR", raio=raio))
    return dict(cab=n_cab, ir=caminho, canal=canal, erro_rms_db=round(rms, 2), erro_max_db=round(mx, 2),
                raio_polo_max=round(raio, 5), bloco_hex=struct.pack("<55f", *blk).hex(),
                grade=cf.GRID.tolist(), curva_alvo=alvo.tolist(),
                curva_ajuste=response(blk, cf.GRID, FS)[0].tolist(),
                curva_original=response(cabs[n_cab], cf.GRID, FS)[0].tolist())


# ---------------------------------------------------------------- project
@dataclass
class Projeto:
    irs: list = field(default_factory=list)                     # [IR]
    cabs: dict = field(default_factory=dict)                    # {n_cab: TrocaCab}

    def para_json(self):
        return dict(formato="stompsmith-g3-loader-1",
                    irs=[asdict(i) for i in self.irs],
                    cabs={str(k): asdict(v) for k, v in sorted(self.cabs.items())})

    @classmethod
    def de_json(cls, d):
        if d.get("formato") != "stompsmith-g3-loader-1":
            raise ValueError(t("arquivo de projeto desconhecido"))
        return cls(irs=[IR(**i) for i in d.get("irs", [])],
                   cabs={int(k): TrocaCab(**v) for k, v in d.get("cabs", {}).items()})

    def salvar(self, caminho):
        Path(caminho).write_text(json.dumps(self.para_json(), indent=1, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def abrir(cls, caminho):
        return cls.de_json(json.loads(Path(caminho).read_text(encoding="utf-8")))


def knobs_para(n_irs, caminho=KNOBS_PADRAO):
    """CabIR knob records with the IR knob maximum = n_irs - 1 (field +0x0A)."""
    kn = json.loads(Path(caminho).read_text(encoding="utf-8"))
    r = bytearray(bytes.fromhex(kn[0]["depois"]))
    if r[:3] != b"IR\0":
        raise ValueError("o 1o registro de knobs nao e o IR")
    struct.pack_into("<H", r, 0x0A, n_irs - 1)
    struct.pack_into("<H", r, 0x0C, 0)                          # default = IR 0
    kn[0]["depois"] = r.hex()
    return kn


def gerar(fw, projeto, saida, modelo=None, ajustes=None, log=print):
    """Generates <saida>/bin_resource_mod.bin. ajustes: {n_cab: ajusta_cab result} already computed
    (missing ones are computed here). Returns the path of the .bin."""
    from build_cabir_secao import alteracoes_entrada
    modelo = modelo or Modelo.carregar()
    saida = Path(saida).resolve()
    if HERE.parent == saida or HERE.parent in saida.parents:
        raise ValueError(t("escolha uma pasta de saida fora da pasta do projeto stompsmith"))
    if not projeto.irs and not projeto.cabs:
        raise ValueError(t("nada a fazer: adicione IRs ao CabIR ou troque algum CAB"))
    if len(projeto.irs) > modelo.nir_max:
        raise ValueError(t("no maximo {n} IRs no CabIR", n=modelo.nir_max))
    args = []
    tmp = Path(tempfile.mkdtemp(prefix="g3_loader_"))
    if projeto.irs:
        arte = fw.arte()
        proc = []
        for k, ir in enumerate(projeto.irs):
            r = processa(ir)
            proc.append((r["q"], r["esc"], tuple(ir.linhas)))
            log(t("IR {k}: {arquivo} -> {pontos} pontos, '{nome}', cauda cortada {cauda:.2f}%", k=k,
                  arquivo=ir.nome_arquivo(), pontos=ir.pontos, nome=" / ".join(ir.linhas), cauda=r["cauda_pct"]))
        esp = modelo.espaco([len(q) for q, _, _ in proc], len(arte))
        if esp["livre"] < 0:
            raise ValueError(t("nao cabe: faltam {n} B na secao nova", n=-esp["livre"]))
        sec = modelo.montar_secao(proc, arte)
        if len(sec) != esp["total"]:
            raise ValueError("tamanho da secao diferente do calculado")
        sym = dict(modelo.sym)
        sym["cabir_arte"] = modelo.endereco_arte(sum(len(q) for q, _, _ in proc))
        if sec[sym["cabir_arte"] - modelo.sec_lo:][:len(arte)] != arte:
            raise ValueError("arte fora do lugar")
        alts = alteracoes_entrada(fw.mem, sym, modelo.codigo, knobs_para(len(proc)))
        (tmp / "cabir.json").write_text(json.dumps(alts, indent=1), encoding="utf-8")
        (tmp / "secao.bin").write_bytes(sec)
        args += ["--alteracoes", str(tmp / "cabir.json"),
                 "--secao-nova", f"{modelo.sec_lo:X}={tmp / 'secao.bin'}"]
        log(t("secao nova: {n} de {tam} B ({livre} B livres)", n=len(sec), tam=modelo.sec_tam, livre=esp["livre"]))
    ajustes = dict(ajustes or {})
    for n, troca in sorted(projeto.cabs.items()):
        aj = ajustes.get(n)
        if not ajuste_vale(aj, troca):
            log(t("CAB {n}: ajustando {arquivo} ...", n=n, arquivo=Path(troca.caminho).name))
            aj = ajusta_cab(fw, troca, n)
        (tmp / f"cab{n}.json").write_text(json.dumps(aj), encoding="utf-8")
        args += ["--cab", f"{n}={tmp / f'cab{n}.json'}"]
        log(t("CAB {n}: {arquivo}, erro RMS {rms} dB", n=n, arquivo=Path(troca.caminho).name, rms=aj["erro_rms_db"]))
        if troca.rotulo:
            erro = valida_linhas(troca.rotulo)
            faltam = [t for t in troca.rotulo if not fw.texto_existe(t)]
            if erro or faltam:
                raise ValueError(t("rotulo do CAB {n}: {erro}", n=n, erro=erro or t(
                    "textos que nao existem no firmware: {textos}", textos=", ".join(faltam))))
            args += ["--rotulo", f"{n}={'/'.join(troca.rotulo)}"]
    cmd = [sys.executable, str(HERE / "g3_rebuild_image.py"), str(fw.caminho), str(saida)] + args
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(HERE),
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    for linha in (r.stdout + r.stderr).splitlines():
        if linha.strip() and not linha.startswith((" ", "{", "}", "\"")):
            log(linha)
    if r.returncode != 0:
        raise RuntimeError(t("g3_rebuild_image.py recusou a imagem (veja o registro)"))
    projeto.salvar(saida / "projeto_loader.json")
    return saida / "bin_resource_mod.bin"


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    projeto = Projeto.abrir(sys.argv[1])
    fw = Firmware(sys.argv[2])
    print("->", gerar(fw, projeto, sys.argv[3]))


if __name__ == "__main__":
    main()
