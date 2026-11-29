"""zoom_rle.py - imagem de tela da Zoom: 128x64, 1 bit, colunas (8 paginas x 128),
comprimida com o RLE da Zoom (mesmo formato do ZoomMultistompZDL tools/cover_art.js):
dois bytes iguais seguidos = b, b, n (n repeticoes extras, ate 255); senao literal."""
import numpy as np


def decode(buf, raw_len=1024):
    out, i = bytearray(), 0
    while len(out) < raw_len and i < len(buf):
        b = buf[i]
        if i + 1 < len(buf) and buf[i + 1] == b:
            n = buf[i + 2] if i + 2 < len(buf) else 0
            out += bytes([b]) * (2 + n)
            i += 3
        else:
            out.append(b)
            i += 1
    return bytes(out[:raw_len]), i


def encode(raw):
    out, i = bytearray(), 0
    while i < len(raw):
        if i + 1 < len(raw) and raw[i] == raw[i + 1]:
            j = i + 2
            while j < len(raw) and raw[j] == raw[i]:
                j += 1
            j = min(j, i + 257)
            out += bytes([raw[i], raw[i], j - i - 2])
            i = j
        else:
            out.append(raw[i])
            i += 1
    while len(out) % 4:
        out.append(0)
    return bytes(out)


def raw_to_pixels(raw):
    a = np.frombuffer(raw, np.uint8).reshape(8, 128)
    p = np.zeros((64, 128), np.uint8)
    for b in range(8):
        p[np.arange(8) * 8 + b] = (a >> b) & 1
    return p                                    # 1 = tinta


def pixels_to_raw(p):
    a = np.zeros((8, 128), np.uint8)
    for b in range(8):
        a |= (p[np.arange(8) * 8 + b].astype(np.uint8) & 1) << b
    return a.tobytes()
