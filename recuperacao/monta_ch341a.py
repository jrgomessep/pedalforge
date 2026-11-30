#!/usr/bin/env python3
"""
monta_ch341a.py - builds a full flash image (for a CH341A) with the ORIGINAL Zoom firmware,
from your own flash dump and the official updater.

    python monta_ch341a.py <your_dump.bin> --updater <official updater.exe> [-o out.bin]

Use it when the dump you have was taken AFTER flashing a modified image (or is otherwise
not the original state) and the pedal no longer recovers through update mode.

What it does:
  - recognizes the pedal from the official updater (SHA-256) and checks the dump size
    (G3: 1 MB, G5: 2 MB);
  - checks the dump's bootloader (0x0..0x25000) against the known one: it is the part
    that only exists in the pedal, and it must be intact;
  - writes the original firmware (the updater's "BIN" resource) at 0x25000 and FF from
    its end up to the factory presets (removes any leftover of a bigger modified image);
  - keeps the bootloader, the factory presets and the patch banks from YOUR dump.

Nothing from Zoom is distributed here: the firmware comes from the updater you download,
the bootloader and the patches from your own pedal.
"""
import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "loader"))
import pedais  # noqa: E402

BOOT = 0x25000                                 # bootloader: 0x0..0x25000 (version text at 0x24FFC)
TAMANHO = {"g3": 0x100000, "g5": 0x200000}     # EN25Q80A 1 MB / FM25Q16A 2 MB
# bootloader SHA-256 of the units dumped for this project (G3 bootloader "1.02", G5 "1.00")
BOOT_SHA = {
    "g3": "4a6c35214bda5cabd022407e49c563bc54dddaed00df1f4f150fa830f9f77f9f",
    "g5": "aa4d35b6c1a2599f81601fca56813883af9deb342e8478a53251086154cb4a69",
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def bin_do_updater(exe):
    import pefile
    pe = pefile.PE(data=exe)
    for entry in pe.DIRECTORY_ENTRY_RESOURCE.entries:
        if entry.name and entry.name.decode() == "BIN":
            r = entry.directory.entries[0].directory.entries[0].data.struct
            off = pe.get_offset_from_rva(r.OffsetToData)
            return exe[off:off + r.Size]
    raise ValueError("o updater nao tem o recurso BIN")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dump", type=Path, help="o dump da SUA flash (CH341A)")
    ap.add_argument("--updater", type=Path, required=True, help="updater oficial da Zoom (G3 2.10 ou G5 1.20)")
    ap.add_argument("-o", "--saida", type=Path, help="imagem gerada (padrao: <dump>_original_ch341a.bin)")
    ap.add_argument("--aceitar-carregador", action="store_true",
                    help="segue mesmo com o carregador diferente do conhecido (outra versao)")
    a = ap.parse_args()

    exe = a.updater.read_bytes()
    pedal = pedais.por_updater(exe)
    if pedal is None:
        sys.exit(f"ERRO: nao e um updater oficial suportado (SHA-256). Suportados:\n{pedais.nomes_updaters()}")
    fw = bin_do_updater(exe)
    if sha(fw) != pedal.bin_sha:
        sys.exit("ERRO: o recurso BIN do updater nao confere")

    d = bytearray(a.dump.read_bytes())
    tam = TAMANHO[pedal.id]
    print(f"pedal: {pedal.titulo}; dump: {len(d):,} B, SHA-256 {sha(d)}")
    if len(d) != tam:
        sys.exit(f"ERRO: um dump da {pedal.nome} tem {tam:,} B. Este dump e de outra pedaleira, "
                 f"ou a leitura saiu com o chip errado.")

    boot = bytes(d[:BOOT])
    if set(boot) <= {0x00} or set(boot) <= {0xFF}:
        sys.exit("ERRO: o carregador do dump esta vazio. Sem ele a pedaleira nao liga, e este script "
                 "nao tem como recria-lo (ele so existe na flash do pedal).")
    versao = boot[-4:].decode("ascii", "replace")
    if sha(boot) == BOOT_SHA[pedal.id]:
        print(f"OK: carregador {versao} igual ao conhecido")
    elif a.aceitar_carregador:
        print(f"AVISO: carregador {versao} diferente do conhecido; seguindo (--aceitar-carregador)")
    else:
        sys.exit(f"ERRO: o carregador do dump (versao '{versao}') e diferente do conhecido.\n"
                 f"Pode ser outra versao de carregador (normal) ou uma leitura com defeito: leia o chip "
                 f"de novo 3 ou 4 vezes e compare. Se as leituras baterem, rode de novo com --aceitar-carregador.")

    ini, fim = pedal.flash_imagem, pedal.flash_imagem + len(fw)
    d[ini:fim] = fw
    d[fim:pedal.flash_presets] = b"\xff" * (pedal.flash_presets - fim)

    out = a.saida or a.dump.with_name(a.dump.stem + "_original_ch341a.bin")
    if out.resolve() == a.dump.resolve():
        sys.exit("ERRO: a saida nao pode sobrescrever o dump")
    out.write_bytes(d)
    print(f"firmware {pedal.firmware} original em {ini:#x}..{fim:#x}; FF ate {pedal.flash_presets:#x}; "
          f"presets e patches do seu dump mantidos")
    print(f"gerado: {out}\n  {len(d):,} B, SHA-256 {sha(d)}")
    print("Grave com Erase -> Write -> Verify no programa do CH341A (veja recuperacao/README).")


if __name__ == "__main__":
    main()
