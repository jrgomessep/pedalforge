#!/usr/bin/env python3
"""
g3_extract.py - extrai a imagem de firmware do updater da Zoom G3 (System v2.10)
e o catalogo de efeitos (descritores de 40 bytes).

Uso:
    pip install pefile
    python3 g3_extract.py Zoom_G3v2_G3X_System_v2_10_Updater.exe saida/

Gera em saida/:
    bin_resource.bin          recurso BIN bruto (tabela de boot TIPA)
    secNN_<addr>.bin          cada secao carregavel (endereco de destino no nome)
    manifest.json             secoes, ponto de entrada, hashes
    effects.json              116 descritores de efeito com parametros
    ui_order.json             ordem dos efeitos (array de ponteiros OnOff)

Tudo aqui e ANALISE ESTATICA. Os significados dos campos marcados como
"hipotese" na documentacao do projeto ainda nao foram confirmados.
"""
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

import pefile


# ---------------------------------------------------------------- 1) recurso BIN
def extract_bin(exe_path: Path) -> bytes:
    pe = pefile.PE(str(exe_path))
    for entry in pe.DIRECTORY_ENTRY_RESOURCE.entries:
        if entry.name and entry.name.decode() == "BIN":
            r = entry.directory.entries[0].directory.entries[0].data.struct
            return pe.get_data(r.OffsetToData, r.Size)
    raise SystemExit("recurso BIN nao encontrado")


# ------------------------------------------------------------ 2) tabela de boot
def parse_tipa(blob: bytes):
    """Cabecalho 'TIPA' (0x48 bytes) + registros: [tipo]['YSX'] ...
       tipo 1: [addr u32][size u32][payload]   (secao carregavel)
       tipo 6: [entry u32]                     (ponto de entrada)"""
    assert blob[:4] == b"TIPA", "cabecalho TIPA ausente"
    pos, sections, entry = 0x48, [], None
    while pos < len(blob):
        if blob[pos + 1:pos + 4] != b"YSX":
            raise SystemExit(f"registro invalido em {pos:#x}")
        tipo = blob[pos]
        if tipo == 1:
            addr, size = struct.unpack_from("<II", blob, pos + 4)
            sections.append(dict(file_off=pos + 12, addr=addr, size=size))
            pos += 12 + size
        elif tipo == 6:
            entry = struct.unpack_from("<I", blob, pos + 4)[0]
            pos += 8
        else:
            raise SystemExit(f"tipo desconhecido {tipo:#x} em {pos:#x}")
    assert pos == len(blob), "parse nao consumiu o arquivo inteiro"
    return sections, entry


# ------------------------------------------------------- 3) catalogo de efeitos
def ptr_ok(p):
    return 0xC0000000 <= p < 0xC0130000 or 0x11800000 <= p < 0x11820000


def valid_name(r):
    n = r[:10]
    z = n.find(b"\0")
    if z <= 0 or any(n[z:]):
        return None
    nm = n[:z]
    return nm.decode() if re.fullmatch(rb"[ -~]+", nm) else None


def build_memory(blob, sections):
    return [(s["addr"], blob[s["file_off"]:s["file_off"] + s["size"]]) for s in sections]


def mem(secs, addr, n):
    for a, d in secs:
        if a <= addr < a + len(d):
            return d[addr - a:addr - a + n]
    return None


def find_headers(secs):
    """Cabecalho de efeito (HIPOTESE de layout, registro de 40 bytes):
       @0  nome ASCII (ate 10 bytes, resto zero)
       @10 u16 (=116 em todos)   @14 u16 (0/1)
       @20 ptr (tabela de parametros/UI?)   @24 ptr (codigo de processamento?)
       @32 float (custo de DSP?)"""
    hdrs = []
    for a, d in secs:
        for off in range(0, len(d) - 40, 8):
            r = d[off:off + 40]
            nm = valid_name(r)
            if not nm:
                continue
            p20, p24 = struct.unpack_from("<II", r, 20)[0], struct.unpack_from("<I", r, 24)[0]
            cost = struct.unpack_from("<f", r, 32)[0]
            if ptr_ok(p20) and ptr_ok(p24) and 0 < cost < 400:
                hdrs.append(dict(addr=a + off, name=nm, p20=p20, p24=p24, cost=cost,
                                 u10=struct.unpack_from("<H", r, 10)[0],
                                 u14=struct.unpack_from("<H", r, 14)[0]))
    hdrs.sort(key=lambda h: h["addr"])
    # descarta falsos positivos isolados (cluster de 116 em 0xC0089800..)
    main = [h for h in hdrs if h["u10"] == 116]
    return main


def read_params(secs, hdr):
    """Parametros: registros de 40 bytes seguintes ate 'OnOff'.
       @10 u16 maximo, @12 u16 padrao (HIPOTESE)."""
    out, k = [], 1
    while k <= 20:
        r = mem(secs, hdr["addr"] + 40 * k, 40)
        if r is None:
            break
        n = r[:10].split(b"\0")[0]
        if not n or not re.fullmatch(rb"[ -~]+", n):
            break
        if struct.unpack_from("<I", r, 24)[0] != 0 and struct.unpack_from("<f", r, 32)[0] > 0:
            break  # proximo cabecalho
        out.append(dict(name=n.decode(), max=struct.unpack_from("<H", r, 10)[0],
                        default=struct.unpack_from("<H", r, 12)[0],
                        addr=hdr["addr"] + 40 * k))
        if n == b"OnOff":
            break
        k += 1
    return out


def find_ui_order(secs, hdrs):
    """Array de ponteiros para o registro 'OnOff' de cada efeito (ordem do menu?)."""
    onoff = set()
    lo, hi = hdrs[0]["addr"] - 40, hdrs[-1]["addr"] + 0x3000
    for a in range(lo, hi, 8):
        r = mem(secs, a, 40)
        if r and r[:6] == b"OnOff\x00":
            onoff.add(a)

    def u32(a):
        return struct.unpack("<I", mem(secs, a, 4))[0]

    # ponto de partida: um ponteiro conhecido (acha o primeiro u32 que aponta p/ OnOff)
    seed = None
    for a, d in secs:
        for off in range(0, len(d) - 4, 4):
            if struct.unpack_from("<I", d, off)[0] in onoff:
                seed = a + off
                break
        if seed:
            break
    s = seed
    # varredura simples: acha a maior sequencia contigua de ponteiros OnOff
    best = (0, 0)
    for a, d in secs:
        run_start, run = None, 0
        for off in range(0, len(d) - 4, 4):
            if struct.unpack_from("<I", d, off)[0] in onoff:
                if run == 0:
                    run_start = a + off
                run += 1
                if run > best[1]:
                    best = (run_start, run)
            else:
                run = 0
    start, n = best
    H = sorted(h["addr"] for h in hdrs)
    names = {h["addr"]: h["name"] for h in hdrs}

    def eff_of(p):
        prev = [x for x in H if x <= p]
        return names[prev[-1]] if prev else "(OnOff isolado, sem cabecalho)"

    order = [eff_of(u32(start + 4 * i)) for i in range(n)]
    return start, order


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    exe, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)

    blob = extract_bin(exe)
    (out / "bin_resource.bin").write_bytes(blob)
    sections, entry = parse_tipa(blob)

    for i, s in enumerate(sections):
        (out / f"sec{i:02d}_{s['addr']:08x}.bin").write_bytes(
            blob[s["file_off"]:s["file_off"] + s["size"]])

    manifest = dict(
        exe=exe.name,
        exe_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),
        bin_size=len(blob),
        bin_sha256=hashlib.sha256(blob).hexdigest(),
        entry=f"{entry:#010x}" if entry is not None else None,
        sections=[dict(index=i, file_off=hex(s["file_off"]), addr=f"{s['addr']:#010x}",
                       size=s["size"], end=f"{s['addr'] + s['size']:#010x}")
                  for i, s in enumerate(sections)],
    )
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))

    secs = build_memory(blob, sections)
    hdrs = find_headers(secs)
    effects = []
    for h in hdrs:
        effects.append(dict(name=h["name"], addr=f"{h['addr']:#010x}", p20=f"{h['p20']:#010x}",
                            p24=f"{h['p24']:#010x}", cost=round(h["cost"], 2),
                            params=read_params(secs, h)))
    (out / "effects.json").write_text(json.dumps(effects, indent=1))

    start, order = find_ui_order(secs, hdrs)
    (out / "ui_order.json").write_text(json.dumps(dict(array_addr=f"{start:#010x}", order=order), indent=1))

    print(f"BIN {len(blob)} bytes, {len(sections)} secoes, entrada {entry:#010x}")
    print(f"{len(effects)} efeitos; array de ordem em {start:#010x} com {len(order)} entradas")


if __name__ == "__main__":
    main()
