#!/usr/bin/env python3
"""
make_art.py - arte do CabIR para o display da G3 (128x64, 1 bit), feita a
partir da arte do ex-Z-Organ (RLE da Zoom em 0xC0081C80; ponteiro em 0xC0067A50,
estrutura de imagem com as caixas dos knobs em x=31/54/77, y=11; DIARIO 28/11).

- rotulos da faixa preta: "IR  HPF  LPF" (fonte 3x5 do ZoomMultistompZDL, MIT)
- painel branco: "CabIR" (5x7 ampliada 2x) + 2 alto-falantes e a chave de pe

Saidas: cabir/arte_cabir.rle (RLE da Zoom), analises/arte_cabir.png (previa 6x)
Uso: python cabir/make_art.py
"""
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
from zoom_rle import decode, encode, raw_to_pixels, pixels_to_raw   # noqa: E402
from g3_map_effects import Mem                                         # noqa: E402

SECOES = Path(os.environ.get("G3_SECOES",
                           Path(__file__).resolve().parent.parent / "work" / "secoes_2.10"))
ARTE_ZORGAN = 0xC0081C80

F35 = {  # 3x5 (mesma do Canvas do ZoomMultistompZDL)
    "I": ["111", "010", "010", "010", "111"], "R": ["110", "101", "110", "101", "101"],
    "H": ["101", "101", "111", "101", "101"], "P": ["110", "101", "110", "100", "100"],
    "F": ["111", "100", "110", "100", "100"], "L": ["100", "100", "100", "100", "111"],
}
F57 = {
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "a": ["00000", "00000", "01110", "00001", "01111", "10001", "01111"],
    "b": ["10000", "10000", "11110", "10001", "10001", "10001", "11110"],
    "I": ["111", "010", "010", "010", "010", "010", "111"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
}


def texto(p, s, x, y, fonte, cor, esc=1, esp=1):
    for ch in s:
        g = fonte[ch]
        for yy, row in enumerate(g):
            for xx, b in enumerate(row):
                if b == "1":
                    p[y + yy * esc:y + (yy + 1) * esc, x + xx * esc:x + (xx + 1) * esc] = cor
        x += len(g[0]) * esc + esp * esc
    return x


def largura(s, fonte, esc=1, esp=1):
    return sum(len(fonte[c][0]) * esc for c in s) + esp * esc * (len(s) - 1)


def circulo(p, cx, cy, r, cor, cheio=False):
    for y in range(cy - r - 1, cy + r + 2):
        for x in range(cx - r - 1, cx + r + 2):
            d = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5
            if (d <= r + 0.5) if cheio else (abs(d - r) < 0.6):
                p[y, x] = cor


def gera_arte(m):
    """Arte do CabIR a partir da do Z-Organ no firmware m (Mem). Devolve (rle, pixels)."""
    raw, _ = decode(m.raw(ARTE_ZORGAN, 800))
    p = raw_to_pixels(raw).copy()                 # 1 = tinta (preto)

    # faixa preta: apaga "UPPER LOWER DRY" e escreve os rotulos centrados nas caixas
    p[4:11, 26:104] = 1
    for cx, lab in ((41, "IR"), (64, "HPF"), (87, "LPF")):
        w = largura(lab, F35)
        texto(p, lab, cx - w // 2, 5, F35, 0)

    # painel branco: apaga logo + teclado
    p[30:57, 30:98] = 0
    for x in range(50, 79):                       # arco da chave antiga abaixo do painel: copia a borda
        p[54:62, x] = p[54:62, 46]
    w = largura("CabIR", F57, esc=2)
    texto(p, "CabIR", 64 - w // 2, 31, F57, 1, esc=2)
    for cx in (42, 86):                           # alto-falantes
        circulo(p, cx, 51, 5, 1)
        circulo(p, cx, 51, 2, 1, cheio=True)
    circulo(p, 64, 51, 5, 1)                      # chave de pe
    circulo(p, 64, 51, 3, 1, cheio=True)

    rle = encode(pixels_to_raw(p))
    raw2, _ = decode(rle)
    assert raw2 == pixels_to_raw(p), "RLE nao confere"
    return rle, p


def main():
    rle, p = gera_arte(Mem(SECOES))
    (HERE.parent / "analises").mkdir(exist_ok=True)
    (HERE / "arte_cabir.rle").write_bytes(rle)
    s = 6
    Image.fromarray(((1 - p) * 255).astype(np.uint8)).resize((128 * s, 64 * s), Image.NEAREST) \
        .save(HERE.parent / "analises" / "arte_cabir.png")
    print(f"arte_cabir.rle: {len(rle)} B (arte original do Z-Organ: 552 B)")


if __name__ == "__main__":
    main()
