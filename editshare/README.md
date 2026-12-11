# CabIR in Zoom Edit&Share

[English](#english) · [Português](#português)

---

## English

Zoom **Edit&Share 5.0** (Windows, 2012) edits the pedal's patches from the PC. CabIR uses Bomber's effect number (9), so Edit&Share showed it as a "Bomber" with 7 knobs. The files here make it show **CabIR** with its 4 knobs (**IR**, **HPF**, **LPF**, **Level**), the bank's IR names on the IR knob, and "CabIR" on the screen and on the foot switch.

| Pedal | Edit&Share folder | Status |
|---|---|---|
| G3 (firmware 2.10) | `resources\G3X` (the same 117 effect numbers as firmware 2.10) | tested on a real G3 (01/12/2026) |
| G5 (firmware 1.20) | `resources\G5` | tested on a real G5 (01/12/2026) |

### How Edit&Share finds an effect

Nothing is inside the `.exe`. In `C:\Program Files (x86)\ZOOM\Edit_Share\resources\<model>\`:

- `Module.xml` maps the effect number in the patch (`EfxNoOnMachine`) to a file name;
- `<name>.zrc` is a ZFX archive (no checksum) with `EfxType.xml` (knobs: `prm`, maximum, default, value texts) and the pictures. The knob names are drawn in `bkgd.png`, and the effect's name on `FootSw00/01.png`.

Edit&Share does not read the IR names from the pedal: they are fixed in the `.zrc`. **Whenever the IR bank flashed to the pedal changes, Edit&Share must be updated too**, or it shows the wrong names.

### Using it

- **From the program:** **Gerar imagem** also writes `Edit&Share\` in the output folder. After flashing that `.bin`, click **Instalar no Edit&Share...** (Windows asks for administrator rights), then close and reopen Edit&Share.
- **From the command line** (PowerShell opened as administrator, in the project folder):

  ```
  .\.venv\Scripts\python.exe editshare\make_cabir_zrc.py --pedal g3|g5 --project <PedalForge project.json> --out <folder> --install
  ```

The original `Module.xml` is kept as `Module.xml.orig`, and Bomber's `.zrc` is never changed. **To undo:** delete `G3X_CabIR.zrc` (G5: `G5\G5_CabIR.zrc`) and rename `Module.xml.orig` back to `Module.xml`.

G3 v2 and G3X use the same folder, so on a PC with both pedals Edit&Share can only have one IR bank at a time.

### Files

- `zfx.py`: reads and writes `.zrc` (ZFX) archives. `py zfx.py list|extract|selftest <file.zrc>`; every `.zrc` installed with Edit&Share 5.0 comes out byte-identical after reading and rebuilding.
- `make_cabir_zrc.py`: builds and installs CabIR's `.zrc` and `Module.xml`, made from the installed Bomber files (the Zoom files are not in this repository; `*.zrc` is in `.gitignore`).

---

## Português

O **Edit&Share 5.0** da Zoom (Windows, 2012) edita os patches do pedal pelo PC. O CabIR usa o número de efeito do Bomber (9), então o Edit&Share mostrava um "Bomber" com 7 knobs. Os arquivos daqui fazem ele mostrar o **CabIR** com os 4 knobs (**IR**, **HPF**, **LPF**, **Level**), os nomes dos IRs do banco no knob IR e "CabIR" na tela e no footswitch.

| Pedal | Pasta do Edit&Share | Situação |
|---|---|---|
| G3 (firmware 2.10) | `resources\G3X` (os mesmos 117 números de efeito do firmware 2.10) | testado numa G3 real (01/12/2026) |
| G5 (firmware 1.20) | `resources\G5` | testado numa G5 real (01/12/2026) |

### Como o Edit&Share acha um efeito

Nada fica dentro do `.exe`. Em `C:\Program Files (x86)\ZOOM\Edit_Share\resources\<modelo>\`:

- o `Module.xml` liga o número do efeito no patch (`EfxNoOnMachine`) a um nome de arquivo;
- o `<nome>.zrc` é um pacote ZFX (sem checksum) com o `EfxType.xml` (knobs: `prm`, máximo, padrão, textos dos valores) e as imagens. Os nomes dos knobs estão desenhados no `bkgd.png`, e o nome do efeito no `FootSw00/01.png`.

O Edit&Share não lê os nomes dos IRs do pedal: eles ficam fixos no `.zrc`. **Sempre que o banco de IRs gravado no pedal mudar, o Edit&Share também precisa ser atualizado**, senão ele mostra os nomes errados.

### Como usar

- **Pelo programa:** **Gerar imagem** também cria `Edit&Share\` na pasta de saída. Depois de gravar esse `.bin`, clique em **Instalar no Edit&Share...** (o Windows pede permissão de administrador), e feche e abra o Edit&Share.
- **Pela linha de comando** (PowerShell aberto como administrador, na pasta do projeto):

  ```
  .\.venv\Scripts\python.exe editshare\make_cabir_zrc.py --pedal g3|g5 --project <projeto do PedalForge.json> --out <pasta> --install
  ```

O `Module.xml` original fica guardado como `Module.xml.orig`, e o `.zrc` do Bomber nunca é alterado. **Para desfazer:** apague o `G3X_CabIR.zrc` (G5: `G5\G5_CabIR.zrc`) e renomeie o `Module.xml.orig` de volta para `Module.xml`.

A G3 v2 e a G3X usam a mesma pasta, então num PC com os dois pedais o Edit&Share só pode ter um banco de IRs por vez.

### Arquivos

- `zfx.py`: lê e grava pacotes `.zrc` (ZFX). `py zfx.py list|extract|selftest <arquivo.zrc>`; todos os `.zrc` instalados com o Edit&Share 5.0 saem idênticos byte a byte depois de lidos e regravados.
- `make_cabir_zrc.py`: gera e instala o `.zrc` e o `Module.xml` do CabIR, feitos a partir dos arquivos do Bomber instalados (os arquivos da Zoom não ficam neste repositório; `*.zrc` está no `.gitignore`).
