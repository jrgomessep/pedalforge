#!/usr/bin/env python3
"""
cabir_g5.py - compiles CabIR (g3/cabir/cabir_f14.c + ui_stubs.asm) for the Zoom G5 1.20
and writes the precompiled model g5/cabir_modelo_g5.json, in the same format as the G3's
g3/cabir/cabir_modelo.json.

It reuses g3/cabir/compilar_modelo.py unchanged: the G5 addresses go in as -D through
C6X_C_OPTION (read by the TI compiler), and the region constants are swapped on the module.
The self-test runs as on the G3 (Python-assembled section == compiled section).

PROVISIONAL: the new-section size limit depends on the G5 flash map (unknown until the
first dump); 10,952 B is the G3 value. Nothing built from this model has been flashed.

Usage: python g5/cabir_g5.py [--saida g5/cabir_modelo_g5.json]
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "g3" / "cabir"))
import compilar_modelo as cm                   # noqa: E402

# G5 1.20 addresses (see g5/README.md)
DEFS = dict(FW_SLOT_ATUAL=0xC012593C, FW_KNOBS=0xC010BC50, FW_COEF=0xC0113998, FW_ESTADO=0xC01139C0,
            FW_TRABALHO=0xC01139E8, FW_BUF_L=0x11F00140,
            FW_EH_AMP=0xC005C014, FW_DESENHA_CAB=0xC000E560, FW_TEXTO=0xC000BA00)
SEC_LO, SEC_TAM = 0xC0190000, 10952            # RAM window 0xC0190000..0xC0198000; size PROVISIONAL
COD = (0xC0037380, 0xC0037C20)                 # Bomber audio routine area on the G5


def main():
    saida = HERE / "cabir_modelo_g5.json"
    if "--saida" in sys.argv:
        saida = Path(sys.argv[sys.argv.index("--saida") + 1])
    os.environ["C6X_C_OPTION"] = " ".join(f"-D{k}=0x{v:08X}u" for k, v in DEFS.items())
    cm.SEC_LO, cm.SEC_TAM, cm.COD = SEC_LO, SEC_TAM, COD
    sys.argv = [sys.argv[0], "--saida", str(saida)]
    cm.main()
    m = json.loads(saida.read_text(encoding="utf-8"))
    m["descricao"] = "CabIR pre-compilado para a Zoom G5 1.20 (gerado por g5/cabir_g5.py; PROVISORIO)"
    m["firmware"] = "G5 1.20"
    m["defs"] = {k: hex(v) for k, v in DEFS.items()}
    m["testado_no_pedal"] = False
    saida.write_text(json.dumps(m, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
