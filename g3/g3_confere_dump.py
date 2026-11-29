#!/usr/bin/env python3
"""
g3_confere_dump.py - checks a flash dump (CH341A) after flashing.

    python g3_confere_dump.py <dump.bin> <bin_resource_mod.bin> [<reference_dump.bin>]

Checks:
  - size is 1 MB;
  - flash[0x25000 : 0x25000+len] == the flashed .bin;
  - what lies between the end of the image and 0xF4000 (FF or leftovers);
  - with a reference dump: bootloader (0x0..0x25000) identical, and preset area
    (0xF4000..end) identical or not (presets change if the user saves patches).
"""
import hashlib
import sys
from pathlib import Path

IMG, PRESETS, TAM = 0x25000, 0xF4000, 0x100000


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    d = Path(sys.argv[1]).read_bytes()
    b = Path(sys.argv[2]).read_bytes()
    ok = True
    print(f"dump: {len(d)} B, SHA-256 {hashlib.sha256(d).hexdigest()}")
    if len(d) != TAM:
        print("ERRO: o dump nao tem 1 MB")
        sys.exit(1)
    fim = IMG + len(b)
    if d[IMG:fim] == b:
        print(f"OK: imagem gravada identica em {IMG:#x}..{fim:#x}")
    else:
        dif = [i for i in range(len(b)) if d[IMG + i] != b[i]]
        print(f"ERRO: {len(dif)} bytes diferentes na imagem (primeiro na flash {IMG + dif[0]:#x})")
        ok = False
    resto = d[fim:PRESETS]
    nff = sum(1 for x in resto if x != 0xFF)
    print(f"{fim:#x}..{PRESETS:#x}: {len(resto)} B, {nff} bytes diferentes de FF")
    if len(sys.argv) > 3:
        r = Path(sys.argv[3]).read_bytes()
        print("carregador 0x0..0x25000:", "identico" if d[:IMG] == r[:IMG] else "DIFERENTE (ERRO)")
        ok &= d[:IMG] == r[:IMG]
        print("presets 0xF4000..fim:", "identicos" if d[PRESETS:] == r[PRESETS:]
              else "diferentes (normal se patches foram salvos; conferir no pedal)")
    print("RESULTADO:", "OK" if ok else "FALHOU")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
