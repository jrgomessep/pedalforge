# Zoom G5

[English](#english) · [Português](#português)

## English

**Status:** static analysis of firmware 1.20 done and a 2 MB flash backup taken. Phase 1 (CAB 15 = Marshall G12 fit, same-size image) flashed and working on the pedal (29/11/2026). Phase 2 (image grown to flash `0x136000`, zeros only) flashed and working. Phase 3 (CabIR with 2 IRs in place of Bomber) flashed and working. Phase 4 (CabIR with a full bank of 14 IRs of 1024 points) flashed and working; the IR names show correctly on the G5 display. CabIR's own display art (over Bomber's) flashed and showing correctly.

The G5 is very close to the G3: the same updater program, the same firmware format (an AIS stream in the updater's "BIN" resource, 1,088,128 B) and the same DSP memory map. The code was recompiled, so the addresses change.

### PedalForge program

The PedalForge program (**Firmware** page; engine in [`../loader/README.md`](../loader/README.md)) recognizes the G5 from its official updater and builds CabIR (up to 14 IRs of 1024 points) and CAB swaps for it, calling `g5_image.py`. Built from the program, the phase 4 image comes out byte for byte the same as the one flashed and tested.

### What is known (firmware 1.20)

| | G3 (2.10) | G5 (1.20) |
|---|---|---|
| Effect records | 40 B | 48 B (name[12]; descriptor: init @28, audio @32, cost @40; knob: max @12, default @16, handler @28, flags @44) |
| ID array | `0xC00D3870`, 117 IDs | `0xC011F830`, 166 IDs; IDs 0–106 have the same names and order as the G3 (Z-Organ = 2, Bomber = 9) |
| CABs | 23 blocks of 55 floats | the same 23 blocks, byte for byte; pointers (`.cinit` source) at `0xC011B740`, labels at `0xC0121948` |
| B14 / current slot | `0xC00D7AFC` / `B14[183]` | `0xC0125600` / `B14[207]` = `0xC012593C` |
| Per-slot pointers | COEF `0xC00C87F0`, STATE `0xC00C8808`, WORK `0xC00C8820` (6 slots) | COEF `0xC0113998`, STATE `0xC01139C0`, WORK `0xC01139E8` (10 slots) |
| Raw knobs | `0xC00C3728` + slot·44 | `0xC010BC50` + slot·44 |
| New-section RAM window | `0xC0108000` (used) | `0xC0190000..0xC0198000` (no references found) |
| Bomber audio area (CabIR code) | `0xC002CB40..0xC002D380` (2,112 B) | `0xC0037380..0xC0037C20` (2,208 B; no jumps into it from outside) |
| Effect entries (OnOff) | Z-Organ `0xC008ED08`, Bomber `0xC008C978` | Z-Organ `0xC00C42C0`, Bomber `0xC00C06F0` |
| UI: "is amp?" / draw CAB name / draw text | `0xC00419CC` / `0xC000EB58` / `0xC000BBA0` | `0xC005C014` / `0xC000E560` / `0xC000BA00` |
| UI: knob page patch points (CALLP, CMPEQ 9, CALLP) | `0xC004F610` / `0xC004F624` / `0xC004F684` | `0xC006AC90` / `0xC006ACA4` / `0xC006AD04` (same stack frame: ID at `B15[8]`, index at `B15[9]`, so `ui_stubs.asm` works unchanged) |

The Z-Organ audio routine and its knob handlers are instruction-for-instruction identical to the G3's apart from these addresses.

The CabIR knob records follow the same recipe as on the G3 (IR = Z-Organ's "Upper" renamed, HPF, LPF with default 10, Level last); in the 48-byte records the fields move from `+0x0A/+0x0C/+0x0E/+0x14/+0x24` to `+12/+16/+20/+28/+44`.

The display art works as on the G3, with the image struct's fields widened to 32 bits: 151 structs of 212 B (`ID, 1, 0, 128, 64, art, x, y, number of boxes, (knob, x, y, font)…`; the G3 packs `1, 128, 64` into `0x40800001`). Z-Organ's struct is at `0xC008887C` and its art at `0xC00AFD00` (the G5 art also draws the knobs); Bomber's struct is at `0xC00886D4` and its art at `0xC00B91E8` (536 B slot, a single reference). CabIR's art is made from Z-Organ's by `g3/cabir/make_art.py` (532 B) and written over Bomber's, so it costs the new section nothing; Bomber's struct gets Z-Organ's knob boxes, as on the G3.

### Flash map (2 MB dump)

The flash is **IC2, a Fidelix FM25Q16A** (16 Mbit = 2 MB, SPI, SOIC-8, 3.3 V; JEDEC ID `F8 32 15`). The G3 has a 1 MB EN25Q80A. The CH341A software (1.34) has no Fidelix entry: pick **WINBOND W25Q16** (any 2 MB 25-series chip reads the same) and check that the size shows 2 MB. Four reads came out identical.

| Range | G3 | G5 |
|---|---|---|
| Bootloader | `0x000000..0x025000` | `0x000000..0x025000` (its own, not the G3 one) |
| Firmware image | `0x025000..0x0F052C` | `0x025000..0x12EA80` (identical to the updater's BIN) |
| Free (FF) | `..0x0F4000` | `0x12F000..0x1D0000` (644 KB) |
| Factory presets | `0x0F4000..0x0F6000` | `0x1D0000..0x1DC000` |
| User patch banks | `0x0F6000`, `0x0FB000` (`0x5000` each) | `0x1DC000`, `0x1EE000` (`0x12000` each) |

The patch bank table is in the firmware `.cinit` (G3 `{0xF6000, 0x5000, 0xFB000, 0x5000}`, G5 `{0x1DC000, 0x12000, 0x1EE000, 0x12000}`). As on the G3, the bootloader writes whole 4 KB sectors, so the rest of the image's last sector holds leftovers.

A grown image is zero-padded to end at **`0x136000`**, a 4 KB sector start (on the G3 an image ending at `0xF2108` hung the bootloader at "Now Writing"; ends at sector starts flashed fine). That fills the free RAM window almost to the end (30,068 B), so on the G5 the RAM window is the limit, not the flash. `g5_image.py` never accepts an end past `0x1CF000` (4 KB free before the presets).

`g5_check_dump.py <dump> <bin_resource_mod.bin> [<backup>]` checks a dump taken after flashing: the image, the free area, and (against the backup) the bootloader, the factory presets and the patch banks.

### CabIR for the G5

`cabir_g5.py` compiles the G3's CabIR source (`g3/cabir/cabir_f14.c`, whose addresses are `FW_*` macros) with the G5 addresses and writes `cabir_model_g5.json`, in the same format as the G3 model. The audio code (1,792 B) fits in Bomber's area with 416 B to spare, and the self-test passes. Compared with the G3 build, the only differences are the address constants (checked in the disassembly). The new section is 30,068 B: room for **14 IRs of 1024 points** (the G3 fits 5).

`g5_image.py --cabir project.json` puts CabIR in place of Bomber with the IRs of a G3 loader project: the audio code in Bomber's area, Bomber's entry set up like Z-Organ (OnOff, descriptor, the 4 knobs IR/HPF/LPF/Level) and the 3 UI patches, the same as on the G3; the display art goes over Bomber's (`--no-art` keeps Bomber's picture). The image grows (new AIS section at `0xC0190000`) and ends at flash `0x136000` (`--flash-end` changes it).

`g5_image.py --zero-section` builds the growth test: the same new section, all zeros, with no CabIR. It proves that a bigger image flashes on the G5 before any new code runs.

### NAM and CabIR in chosen effects (flashed and tested, 07/12/2026)

`g5_image.py --nam <nam.json> --nam-host <ID>` puts the NAM in place of Bomber (9), Z-Organ (2) or MonoSynth (11); `--cabir <project> --cabir-host <ID>` does the same for CabIR, and both can go in the same image (different hosts). Both live in the proven free RAM window `0xC0190000..0xC0198000` (32 KB): the NAM at `0xC0190000..0xC0194FE0`, then three art words and four shared words, then CabIR at `0xC0195000` (`cabir_model_g5_dual.json`, **at most 4 IRs** beside the NAM). Higher SDRAM (`0xC0F00000`) froze the G5 on any knob page redraw and is not used.

- The knob page hooks go to the NAM's dispatcher (`nam_ui_cfg`: NAM ID, CabIR ID, CabIR's cond/draw), which calls CabIR with its own ID.
- CabIR's audio code always sits in Bomber's area: if Bomber hosts neither, it becomes **"Vazio"** (dry signal).
- **NAM has priority:** while a NAM runs in the chain (a beat counter in the shared words), CabIR passes dry, its IR knob shows `NAM / ON / BLOCK` and its art changes to "CabIR / NAM ON". This removed the crackles of running both at once.
- The NAM art carries the capture's name (`--nam-label`, up to 11 characters).
- CabIR alone (14 IRs) now runs in all **9 slots** (slots 7 and 8 used to pass dry). Its knob page reads the host's ID from the last word of Bomber's area (`host_id_addr` in the model), so `--cabir-host` also works without the NAM; the app keeps CabIR alone on Bomber, because another host would also leave Bomber "Vazio".

### First test: IR in place of a CAB (data only)

`g5_image.py` builds an image with replaced CAB blocks and, optionally, labels made of texts that already exist in the firmware. The image keeps the original size and no code changes. Blocks fitted for the G3 (`g3/g3_cab_fit.py` or the loader) work unchanged.

```sh
python g5_image.py "<Zoom G5 System v1.20 Updater.exe>" <output_dir> --cab 15=cab.json [--label 15=L1/L2/L3]
```

Back up the flash before the first flash: [`docs/hardware/backup-flash.md`](docs/hardware/backup-flash.md) (CN5 wiring, with photos).

### Analysis tools

Scripts used to find the G5 addresses from the G3 ones. They are a starting point for studying other pedals.

| Script | Purpose |
|---|---|
| `g5_resources.py <updater.exe> [<out.bin>]` | Lists the updater's PE resources, flags which ones look like an AIS stream and saves the `BIN` resource (the firmware). |
| `g5_sections.py <bin_resource.bin> <dir>` | Saves each firmware section as `secNN_<address>.bin`, the same layout `g3/g3_extract.py` writes for the G3. |
| `g5_survey.py <bin_resource.bin>` | Finds the effect descriptors (48-byte records), their parameters, the effect ID array and the amps with a CAB knob. |
| `g5_consts.py <dir_dis> <start_hex> <length>` | Lists the address constants (MVK/MVKH pairs) and the B14-relative accesses in a code range of a `dis6x` listing. |
| `g3_g5_match.py <g3_addr_hex> [window]` | Finds the G5 counterpart of a G3 code address by comparing instruction sequences with addresses and constants masked. |

The `.dis` listings are the output of TI's `dis6x` for the firmware sections. How to produce them: [`g3/docs/disassembly.md`](../g3/docs/disassembly.md). By default `g3_g5_match.py` reads them from `g3/work/dis_2.10` and `g5/work/dis_1.20` (`--g3` / `--g5` change that).

### Flashing (Zoom's update mode, from the official G5 guide)

1. Close Edit&Share (the update fails if it is open).
2. G5 with the AC adapter, POWER OFF, USB connected to the PC.
3. Hold **foot switches 1 and 2** and turn the POWER on: the display shows "Ready for version update!". (This differs from the G3, where you hold both PATCH SELECT buttons and plug in USB.)
4. Open the updater (the modified `.exe`). MIDI IN and MIDI OUT must show **"ZOOM G3 Series"**. Click Execute and don't unplug USB.
5. When the display shows "Complete!", turn the POWER off. If it fails, try again on a USB 2.0 port.

- The G5 identifies itself as "ZOOM G3 Series", so the updater may not tell the two pedals apart: **never open a G3 updater or image with a G5 connected, or the reverse.**
- Check the SYSTEM version first (G5 manual, page 23). This image is SYSTEM 1.20 and assumes the pedal is on SYSTEM 1.10 or later; below 1.10, Zoom requires the PRESET update too, which replaces the presets.
- Zoom ships presets in a separate updater, so the SYSTEM update should not rewrite them (as on the G3). Back up the patches and the flash anyway.

## Português

**Estado:** análise estática do firmware 1.20 feita e backup de 2 MB da flash tirado. Fase 1 (CAB 15 = ajuste do Marshall G12, imagem do mesmo tamanho) gravada e funcionando no pedal (29/11/2026). Fase 2 (imagem aumentada até `0x136000` na flash, só zeros) gravada e funcionando. Fase 3 (CabIR com 2 IRs no lugar do Bomber) gravada e funcionando. Fase 4 (CabIR com o banco cheio, 14 IRs de 1024 pontos) gravada e funcionando; os nomes dos IRs aparecem certos no display da G5. A arte própria do CabIR (por cima da do Bomber) foi gravada e aparece certa.

A G5 é muito parecida com a G3: o mesmo programa de atualização, o mesmo formato de firmware (stream AIS no recurso "BIN" do updater, 1.088.128 B) e o mesmo mapa de memória do DSP. O código foi recompilado, então os endereços mudam.

### Programa PedalForge

O programa PedalForge (página **Firmware**; motor em [`../loader/README.pt-BR.md`](../loader/README.pt-BR.md)) reconhece a G5 pelo updater oficial e monta para ela o CabIR (até 14 IRs de 1024 pontos) e as trocas de CAB, chamando o `g5_image.py`. Gerada pelo programa, a imagem da fase 4 sai idêntica, byte a byte, à que foi gravada e testada.

### O que já se sabe (firmware 1.20)

| | G3 (2.10) | G5 (1.20) |
|---|---|---|
| Registros de efeito | 40 B | 48 B (nome[12]; descritor: init @28, áudio @32, custo @40; knob: máx. @12, padrão @16, handler @28, flags @44) |
| Array de IDs | `0xC00D3870`, 117 IDs | `0xC011F830`, 166 IDs; os IDs 0–106 têm os mesmos nomes e a mesma ordem da G3 (Z-Organ = 2, Bomber = 9) |
| CABs | 23 blocos de 55 floats | os mesmos 23 blocos, byte a byte; ponteiros (origem do `.cinit`) em `0xC011B740`, rótulos em `0xC0121948` |
| B14 / slot atual | `0xC00D7AFC` / `B14[183]` | `0xC0125600` / `B14[207]` = `0xC012593C` |
| Ponteiros por slot | COEF `0xC00C87F0`, ESTADO `0xC00C8808`, TRABALHO `0xC00C8820` (6 slots) | COEF `0xC0113998`, ESTADO `0xC01139C0`, TRABALHO `0xC01139E8` (10 slots) |
| Knobs crus | `0xC00C3728` + slot·44 | `0xC010BC50` + slot·44 |
| Janela de RAM da seção nova | `0xC0108000` (em uso) | `0xC0190000..0xC0198000` (nenhuma referência encontrada) |
| Área de áudio do Bomber (código do CabIR) | `0xC002CB40..0xC002D380` (2.112 B) | `0xC0037380..0xC0037C20` (2.208 B; nenhum salto de fora para dentro) |
| Entradas dos efeitos (OnOff) | Z-Organ `0xC008ED08`, Bomber `0xC008C978` | Z-Organ `0xC00C42C0`, Bomber `0xC00C06F0` |
| Interface: "é amp?" / desenha nome de CAB / desenha texto | `0xC00419CC` / `0xC000EB58` / `0xC000BBA0` | `0xC005C014` / `0xC000E560` / `0xC000BA00` |
| Interface: pontos de desvio da página de knobs (CALLP, CMPEQ 9, CALLP) | `0xC004F610` / `0xC004F624` / `0xC004F684` | `0xC006AC90` / `0xC006ACA4` / `0xC006AD04` (mesmo quadro de pilha: ID em `B15[8]`, índice em `B15[9]`, então o `ui_stubs.asm` serve sem mudança) |

A rotina de áudio do Z-Organ e os handlers dos knobs dele são idênticos aos da G3, instrução por instrução, tirando esses endereços.

Os registros de knob do CabIR seguem a mesma receita da G3 (IR = "Upper" do Z-Organ renomeado, HPF, LPF com padrão 10, Level por último); nos registros de 48 bytes os campos passam de `+0x0A/+0x0C/+0x0E/+0x14/+0x24` para `+12/+16/+20/+28/+44`.

A arte do display funciona como na G3, com os campos da estrutura de imagem alargados para 32 bits: 151 estruturas de 212 B (`ID, 1, 0, 128, 64, arte, x, y, número de caixas, (knob, x, y, fonte)…`; a G3 junta `1, 128, 64` em `0x40800001`). A estrutura do Z-Organ fica em `0xC008887C` e a arte em `0xC00AFD00` (na G5 a arte também desenha os knobs); a do Bomber fica em `0xC00886D4` e a arte em `0xC00B91E8` (espaço de 536 B, uma única referência). A arte do CabIR é feita a partir da do Z-Organ pelo `g3/cabir/make_art.py` (532 B) e gravada por cima da do Bomber, então não ocupa a seção nova; a estrutura do Bomber recebe as caixas dos knobs do Z-Organ, como na G3.

### Mapa da flash (dump de 2 MB)

A flash é o **IC2, uma Fidelix FM25Q16A** (16 Mbit = 2 MB, SPI, SOIC-8, 3,3 V; ID JEDEC `F8 32 15`). A G3 tem uma EN25Q80A de 1 MB. O programa do CH341A (1.34) não tem a Fidelix: escolha **WINBOND W25Q16** (qualquer chip de 2 MB da série 25 lê igual) e confira se o tamanho mostra 2 MB. Quatro leituras saíram idênticas.

| Faixa | G3 | G5 |
|---|---|---|
| Carregador | `0x000000..0x025000` | `0x000000..0x025000` (próprio, diferente do da G3) |
| Imagem do firmware | `0x025000..0x0F052C` | `0x025000..0x12EA80` (idêntica ao BIN do updater) |
| Livre (FF) | `..0x0F4000` | `0x12F000..0x1D0000` (644 KB) |
| Presets de fábrica | `0x0F4000..0x0F6000` | `0x1D0000..0x1DC000` |
| Bancos de patches do usuário | `0x0F6000`, `0x0FB000` (`0x5000` cada) | `0x1DC000`, `0x1EE000` (`0x12000` cada) |

A tabela dos bancos de patches fica no `.cinit` do firmware (G3 `{0xF6000, 0x5000, 0xFB000, 0x5000}`, G5 `{0x1DC000, 0x12000, 0x1EE000, 0x12000}`). Como na G3, o carregador grava setores inteiros de 4 KB, então o resto do último setor da imagem tem sobras.

Uma imagem que cresce é completada com zeros até terminar em **`0x136000`**, início de um setor de 4 KB (na G3, uma imagem terminando em `0xF2108` travou o carregador em "Now Writing"; fins em início de setor gravaram bem). Isso enche a janela de RAM livre quase até o fim (30.068 B), então na G5 o limite é a janela de RAM, não a flash. O `g5_image.py` nunca aceita fim depois de `0x1CF000` (4 KB livres antes dos presets).

O `g5_check_dump.py <dump> <bin_resource_mod.bin> [<backup>]` confere um dump tirado depois de gravar: a imagem, a área livre e (contra o backup) o carregador, os presets de fábrica e os bancos de patches.

### CabIR para a G5

O `cabir_g5.py` compila o código do CabIR da G3 (`g3/cabir/cabir_f14.c`, cujos endereços são macros `FW_*`) com os endereços da G5 e grava o `cabir_model_g5.json`, no mesmo formato do modelo da G3. O código de áudio (1.792 B) cabe na área do Bomber com 416 B de folga, e o autoteste passa. Comparado com a compilação da G3, as únicas diferenças são as constantes de endereço (conferidas no disassembly). A seção nova tem 30.068 B: cabem **14 IRs de 1024 pontos** (na G3 cabem 5).

O `g5_image.py --cabir projeto.json` coloca o CabIR no lugar do Bomber com os IRs de um projeto do PedalForge da G3: o código de áudio na área do Bomber, a entrada do Bomber configurada como a do Z-Organ (OnOff, descritor, os 4 knobs IR/HPF/LPF/Level) e os 3 desvios de interface, como na G3; a arte do display vai por cima da do Bomber (`--no-art` mantém o desenho do Bomber). A imagem cresce (seção AIS nova em `0xC0190000`) e termina na flash em `0x136000` (o `--flash-end` muda isso).

O `g5_image.py --zero-section` monta o teste de crescimento: a mesma seção nova, só com zeros, sem CabIR. Ele prova que uma imagem maior grava na G5 antes de rodar qualquer código novo.

### NAM e CabIR em efeitos escolhidos (gravado e testado, 07/12/2026)

O `g5_image.py --nam <nam.json> --nam-host <ID>` coloca o NAM no lugar do Bomber (9), do Z-Organ (2) ou do MonoSynth (11); o `--cabir <projeto> --cabir-host <ID>` faz o mesmo com o CabIR, e os dois podem ir na mesma imagem (em hospedeiros diferentes). Os dois ficam na janela de RAM livre já comprovada `0xC0190000..0xC0198000` (32 KB): o NAM em `0xC0190000..0xC0194FE0`, depois três palavras de arte e quatro palavras compartilhadas, depois o CabIR em `0xC0195000` (`cabir_model_g5_dual.json`, **no máximo 4 IRs** junto com o NAM). A SDRAM mais alta (`0xC0F00000`) travou a G5 ao redesenhar qualquer página de knobs e não é usada.

- Os desvios da página de knobs vão para o despachante do NAM (`nam_ui_cfg`: ID do NAM, ID do CabIR, cond/draw do CabIR), que chama o CabIR com o ID dele.
- O código de áudio do CabIR fica sempre na área do Bomber: se o Bomber não hospeda nenhum dos dois, ele vira **"Vazio"** (sinal seco).
- **O NAM tem prioridade:** enquanto um NAM roda na cadeia (um contador de batidas nas palavras compartilhadas), o CabIR passa seco, o knob IR mostra `NAM / ON / BLOCK` e a arte muda para "CabIR / NAM ON". Isso acabou com os estalos de rodar os dois juntos.
- A arte do NAM leva o nome da captura (`--nam-label`, até 11 caracteres).
- O CabIR sozinho (14 IRs) agora roda nos **9 slots** (os slots 7 e 8 passavam seco). A página de knobs lê o ID do hospedeiro na última palavra da área do Bomber (`host_id_addr` no modelo), então o `--cabir-host` funciona também sem o NAM; o app mantém o CabIR sozinho no Bomber, porque outro hospedeiro deixaria o Bomber "Vazio" também.

### Primeiro teste: IR no lugar de um CAB (só dados)

O `g5_image.py` monta uma imagem com blocos de CAB trocados e, se quiser, rótulos feitos de textos que já existem no firmware. A imagem fica do mesmo tamanho da original e nenhum código muda. Blocos ajustados para a G3 (`g3/g3_cab_fit.py` ou o loader) servem sem mudança.

```sh
python g5_image.py "<Zoom G5 System v1.20 Updater.exe>" <pasta_saida> --cab 15=cab.json [--label 15=L1/L2/L3]
```

Faça o backup da flash antes da primeira gravação: [`docs/hardware/backup-flash.pt-BR.md`](docs/hardware/backup-flash.pt-BR.md) (ligação pelo CN5, com fotos).

### Ferramentas de análise

Scripts usados para achar os endereços da G5 a partir dos da G3. Servem de ponto de partida para estudar outras pedaleiras.

| Script | Para que serve |
|---|---|
| `g5_resources.py <updater.exe> [<saida.bin>]` | Lista os recursos PE do updater, aponta quais parecem um stream AIS e salva o recurso `BIN` (o firmware). |
| `g5_sections.py <bin_resource.bin> <pasta>` | Salva cada seção do firmware como `secNN_<endereço>.bin`, no mesmo formato que o `g3/g3_extract.py` usa para a G3. |
| `g5_survey.py <bin_resource.bin>` | Acha os descritores de efeito (registros de 48 bytes), os parâmetros, o array de IDs dos efeitos e os amps com knob de CAB. |
| `g5_consts.py <pasta_dis> <inicio_hex> <tamanho>` | Lista as constantes de endereço (pares MVK/MVKH) e os acessos relativos ao B14 num trecho de código de uma listagem do `dis6x`. |
| `g3_g5_match.py <endereco_g3_hex> [janela]` | Acha na G5 o código equivalente a um endereço da G3, comparando sequências de instruções com endereços e constantes mascarados. |

As listagens `.dis` são a saída do `dis6x` da TI para as seções do firmware. Como gerá-las: [`g3/docs/disassembly.pt-BR.md`](../g3/docs/disassembly.pt-BR.md). Por padrão, o `g3_g5_match.py` as lê de `g3/work/dis_2.10` e `g5/work/dis_1.20` (o `--g3` / `--g5` mudam isso).

### Gravar (modo de atualização da Zoom, pelo guia oficial da G5)

1. Feche o Edit&Share (a atualização falha se ele estiver aberto).
2. G5 com a fonte ligada, POWER em OFF, USB conectado ao PC.
3. Segure os **pedais 1 e 2** e ligue o POWER: o display mostra "Ready for version update!". (É diferente da G3, em que se seguram os dois PATCH SELECT e se conecta o USB.)
4. Abra o updater (o `.exe` modificado). MIDI IN e MIDI OUT devem mostrar **"ZOOM G3 Series"**. Clique em Execute e não desconecte o USB.
5. Quando o display mostrar "Complete!", desligue o POWER. Se falhar, tente de novo numa porta USB 2.0.

- A G5 se identifica como "ZOOM G3 Series", então o updater talvez não diferencie as duas pedaleiras: **nunca abra um updater ou imagem da G3 com uma G5 conectada, nem o contrário.**
- Confira antes a versão SYSTEM (manual da G5, página 23). Esta imagem é o SYSTEM 1.20 e supõe o pedal no SYSTEM 1.10 ou mais; abaixo de 1.10, a Zoom exige também a atualização de PRESET, que substitui os presets.
- A Zoom distribui os presets num updater separado, então a atualização de SYSTEM não deve regravá-los (como na G3). Mesmo assim, faça o backup dos patches e da flash.
