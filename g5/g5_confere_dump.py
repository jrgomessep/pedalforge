#!/usr/bin/env python3
"""
g5_confere_dump.py - checks a Zoom G5 flash dump (CH341A, 2 MB) after flashing.

    python g5_confere_dump.py <dump.bin> <bin_resource_mod.bin> [<reference_dump.bin>]

G5 flash map (from the first 2 MB dump, firmware 1.20):
    0x000000..0x025000  bootloader (the updater never writes it)
    0x025000..          firmware image (AIS stream = the updater's BIN resource)
    ..0x1D0000          free (FF); the bootloader writes whole 4 KB sectors, so the rest of
                        the image's last sector may hold leftovers
    0x1D0000..0x1DC000  factory presets
    0x1DC000..0x200000  user patch banks (0x1DC000 and 0x1EE000, 0x12000 B each; table
                        in the firmware .cinit, copied to 0xC010E720)

Checks:
  - size is 2 MB;
  - flash[0x25000 : 0x25000+len] == the flashed .bin;
  - what lies between the end of the image's last sector and 0x1D0000 (should be FF);
  - with a reference dump (e.g. the backup taken before flashing): bootloader identical,
    factory presets identical, patch banks identical or not (they change if patches were
    saved on the pedal).
"""
import hashlib
import sys
from pathlib import Path

IMG, PRESETS, BANCOS, TAM = 0x25000, 0x1D0000, 0x1DC000, 0x200000


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    d = Path(sys.argv[1]).read_bytes()
    b = Path(sys.argv[2]).read_bytes()
    ok = True
    print(f"dump: {len(d)} B, SHA-256 {hashlib.sha256(d).hexdigest()}")
    if len(d) != TAM:
        sys.exit("ERRO: o dump nao tem 2 MB (no programa do CH341A, escolha um chip de 2 MB)")
    fim = IMG + len(b)
    if fim > PRESETS:
        sys.exit(f"ERRO: a imagem ({fim:#x}) passaria do inicio dos presets {PRESETS:#x}")
    if d[IMG:fim] == b:
        print(f"OK: imagem gravada identica em {IMG:#x}..{fim:#x}")
    else:
        dif = [i for i in range(len(b)) if d[IMG + i] != b[i]]
        print(f"ERRO: {len(dif)} bytes diferentes na imagem (primeiro na flash {IMG + dif[0]:#x})")
        ok = False
    setor = (fim + 0xFFF) & ~0xFFF
    resto = d[setor:PRESETS]
    nff = sum(1 for x in resto if x != 0xFF)
    print(f"sobra do ultimo setor {fim:#x}..{setor:#x}: {setor - fim} B (restos sao normais)")
    print(f"{setor:#x}..{PRESETS:#x}: {len(resto)} B, {nff} bytes diferentes de FF")
    if len(sys.argv) > 3:
        r = Path(sys.argv[3]).read_bytes()
        if len(r) != TAM:
            sys.exit("ERRO: o dump de referencia nao tem 2 MB")
        for nome, lo, hi, critico in (("carregador", 0, IMG, True),
                                      ("presets de fabrica", PRESETS, BANCOS, True),
                                      ("bancos de patches", BANCOS, TAM, False)):
            igual = d[lo:hi] == r[lo:hi]
            msg = "identicos" if igual else ("DIFERENTES (ERRO)" if critico else
                                             "diferentes (normal se patches foram salvos; conferir no pedal)")
            print(f"{nome} {lo:#x}..{hi:#x}: {msg}")
            ok &= igual or not critico
    print("RESULTADO:", "OK" if ok else "FALHOU")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
