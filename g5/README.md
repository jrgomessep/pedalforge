# Zoom G5

[English](#english) · [Português](#português)

## English

**Status:** static analysis of firmware 1.20 done (no pedal yet). Nothing has been flashed to a G5.

The G5 is very close to the G3: the same updater program, the same firmware format (an AIS stream in the updater's "BIN" resource, 1,088,128 B) and the same DSP memory map. The code was recompiled, so the addresses change.

### What is known (firmware 1.20)

| | G3 (2.10) | G5 (1.20) |
|---|---|---|
| Effect records | 40 B | 48 B (name[12]; descriptor: init @28, audio @32, cost @40; knob: max @12, default @16, handler @28, flags @44) |
| ID array | `0xC00D3870`, 117 IDs | `0xC011F830`, 166 IDs; IDs 0–106 have the same names and order as the G3 (Z-Organ = 2, Bomber = 9) |
| CABs | 23 blocks of 55 floats | the same 23 blocks, byte for byte; pointers (`.cinit` source) at `0xC011B740`, labels at `0xC0121948` |
| B14 / current slot | `0xC00D7AFC` / `B14[183]` | `0xC0125600` / `B14[207]` = `0xC012593C` |
| Per-slot pointers | COEF `0xC00C87F0`, STATE `0xC00C8808`, WORK `0xC00C8820` (6 slots) | COEF `0xC0113998`, STATE `0xC01139C0`, WORK `0xC01139E8` (10 slots) |
| Raw knobs | `0xC00C3728` + slot·44 | `0xC010BC50` + slot·44 |
| New-section RAM window | `0xC0108000` (used) | candidate `0xC0190000..0xC0198000` (no references found) |
| Bomber audio area (CabIR code) | `0xC002CB40..0xC002D380` (2,112 B) | `0xC0037380..0xC0037C20` (2,208 B; no jumps into it from outside) |
| Effect entries (OnOff) | Z-Organ `0xC008ED08`, Bomber `0xC008C978` | Z-Organ `0xC00C42C0`, Bomber `0xC00C06F0` |
| UI: "is amp?" / draw CAB name / draw text | `0xC00419CC` / `0xC000EB58` / `0xC000BBA0` | `0xC005C014` / `0xC000E560` / `0xC000BA00` |
| UI: knob page patch points (CALLP, CMPEQ 9, CALLP) | `0xC004F610` / `0xC004F624` / `0xC004F684` | `0xC006AC90` / `0xC006ACA4` / `0xC006AD04` (same stack frame: ID at `B15[8]`, index at `B15[9]`, so `ui_stubs.asm` works unchanged) |

The Z-Organ audio routine and its knob handlers are instruction-for-instruction identical to the G3's apart from these addresses.

The CabIR knob records follow the same recipe as on the G3 (IR = Z-Organ's "Upper" renamed, HPF, LPF with default 10, Level last); in the 48-byte records the fields move from `+0x0A/+0x0C/+0x0E/+0x14/+0x24` to `+12/+16/+20/+28/+44`.

The display art and the knob-box layout are different on the G5: the G3 image structs (117, with `0x40800001`) do not exist there. The first G5 CabIR can keep Bomber's picture; finding the G5 equivalent is left for later.

### CabIR for the G5 (compiled, not flashed)

`cabir_g5.py` compiles the G3's CabIR source (`g3/cabir/cabir_f14.c`, whose addresses are `FW_*` macros) with the G5 addresses and writes `cabir_modelo_g5.json`, in the same format as the G3 model. The audio code (1,792 B) fits in Bomber's area with 416 B to spare, and the self-test passes. Compared with the G3 build, the only differences are the address constants (checked in the disassembly). The new-section size limit (10,952 B, the G3 value) is provisional until the G5 flash map is known.

`g5_imagem.py --cabir projeto.json` puts CabIR in place of Bomber with the IRs of a G3 loader project: the audio code in Bomber's area, Bomber's entry set up like Z-Organ (OnOff, descriptor, the 4 knobs IR/HPF/LPF/Level) and the 3 UI patches, the same as on the G3 minus the display art. The image grows (new AIS section at `0xC0190000`), so a flashable updater is only written with `--inicio-flash` and `--fim-flash` (the image is zero-padded to end exactly there, as the G3 needed); without them only the `.bin` and the report are written. Those two values come from the first flash dump.

Still unknown: the G5 flash chip and its map (where the image goes, the limit before the presets). The image is bigger than the G3's, so the flash is probably bigger than 1 MB.

### First test: IR in place of a CAB (data only)

`g5_imagem.py` builds an image with replaced CAB blocks and, optionally, labels made of texts that already exist in the firmware. The image keeps the original size and no code changes, so it does not depend on the flash layout. Blocks fitted for the G3 (`g3/g3_cab_fit.py` or the loader) work unchanged.

```sh
python g5_imagem.py "<Zoom G5 System v1.20 Updater.exe>" <output_dir> --cab 15=cab.json [--rotulo 15=L1/L2/L3]
```

Back up the flash before the first flash.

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

**Estado:** análise estática do firmware 1.20 feita (ainda sem o pedal). Nada foi gravado numa G5.

A G5 é muito parecida com a G3: o mesmo programa de atualização, o mesmo formato de firmware (stream AIS no recurso "BIN" do updater, 1.088.128 B) e o mesmo mapa de memória do DSP. O código foi recompilado, então os endereços mudam.

### O que já se sabe (firmware 1.20)

| | G3 (2.10) | G5 (1.20) |
|---|---|---|
| Registros de efeito | 40 B | 48 B (nome[12]; descritor: init @28, áudio @32, custo @40; knob: máx. @12, padrão @16, handler @28, flags @44) |
| Array de IDs | `0xC00D3870`, 117 IDs | `0xC011F830`, 166 IDs; os IDs 0–106 têm os mesmos nomes e a mesma ordem da G3 (Z-Organ = 2, Bomber = 9) |
| CABs | 23 blocos de 55 floats | os mesmos 23 blocos, byte a byte; ponteiros (origem do `.cinit`) em `0xC011B740`, rótulos em `0xC0121948` |
| B14 / slot atual | `0xC00D7AFC` / `B14[183]` | `0xC0125600` / `B14[207]` = `0xC012593C` |
| Ponteiros por slot | COEF `0xC00C87F0`, ESTADO `0xC00C8808`, TRABALHO `0xC00C8820` (6 slots) | COEF `0xC0113998`, ESTADO `0xC01139C0`, TRABALHO `0xC01139E8` (10 slots) |
| Knobs crus | `0xC00C3728` + slot·44 | `0xC010BC50` + slot·44 |
| Janela de RAM da seção nova | `0xC0108000` (em uso) | candidata `0xC0190000..0xC0198000` (nenhuma referência encontrada) |
| Área de áudio do Bomber (código do CabIR) | `0xC002CB40..0xC002D380` (2.112 B) | `0xC0037380..0xC0037C20` (2.208 B; nenhum salto de fora para dentro) |
| Entradas dos efeitos (OnOff) | Z-Organ `0xC008ED08`, Bomber `0xC008C978` | Z-Organ `0xC00C42C0`, Bomber `0xC00C06F0` |
| Interface: "é amp?" / desenha nome de CAB / desenha texto | `0xC00419CC` / `0xC000EB58` / `0xC000BBA0` | `0xC005C014` / `0xC000E560` / `0xC000BA00` |
| Interface: pontos de desvio da página de knobs (CALLP, CMPEQ 9, CALLP) | `0xC004F610` / `0xC004F624` / `0xC004F684` | `0xC006AC90` / `0xC006ACA4` / `0xC006AD04` (mesmo quadro de pilha: ID em `B15[8]`, índice em `B15[9]`, então o `ui_stubs.asm` serve sem mudança) |

A rotina de áudio do Z-Organ e os handlers dos knobs dele são idênticos aos da G3, instrução por instrução, tirando esses endereços.

Os registros de knob do CabIR seguem a mesma receita da G3 (IR = "Upper" do Z-Organ renomeado, HPF, LPF com padrão 10, Level por último); nos registros de 48 bytes os campos passam de `+0x0A/+0x0C/+0x0E/+0x14/+0x24` para `+12/+16/+20/+28/+44`.

A arte do display e a posição das caixas dos knobs são diferentes na G5: as estruturas de imagem da G3 (117, com `0x40800001`) não existem lá. O primeiro CabIR da G5 pode manter o desenho do Bomber; achar o equivalente da G5 fica para depois.

### CabIR para a G5 (compilado, não gravado)

O `cabir_g5.py` compila o código do CabIR da G3 (`g3/cabir/cabir_f14.c`, cujos endereços são macros `FW_*`) com os endereços da G5 e grava o `cabir_modelo_g5.json`, no mesmo formato do modelo da G3. O código de áudio (1.792 B) cabe na área do Bomber com 416 B de folga, e o autoteste passa. Comparado com a compilação da G3, as únicas diferenças são as constantes de endereço (conferidas no disassembly). O limite de tamanho da seção nova (10.952 B, o valor da G3) é provisório até conhecermos o mapa da flash da G5.

O `g5_imagem.py --cabir projeto.json` coloca o CabIR no lugar do Bomber com os IRs de um projeto do loader da G3: o código de áudio na área do Bomber, a entrada do Bomber configurada como a do Z-Organ (OnOff, descritor, os 4 knobs IR/HPF/LPF/Level) e os 3 desvios de interface, como na G3, menos a arte do display. A imagem cresce (seção AIS nova em `0xC0190000`), então o updater pronto para gravar só é gerado com `--inicio-flash` e `--fim-flash` (a imagem é completada com zeros para terminar exatamente ali, como a G3 exigia); sem eles, saem só o `.bin` e o relatório. Esses dois valores vêm do primeiro dump da flash.

Ainda não se sabe: o chip de flash da G5 e o mapa dela (onde a imagem é gravada, o limite antes dos presets). A imagem é maior que a da G3, então a flash provavelmente tem mais de 1 MB.

### Primeiro teste: IR no lugar de um CAB (só dados)

O `g5_imagem.py` monta uma imagem com blocos de CAB trocados e, se quiser, rótulos feitos de textos que já existem no firmware. A imagem fica do mesmo tamanho da original e nenhum código muda, então ela não depende do mapa da flash. Blocos ajustados para a G3 (`g3/g3_cab_fit.py` ou o loader) servem sem mudança.

```sh
python g5_imagem.py "<Zoom G5 System v1.20 Updater.exe>" <pasta_saida> --cab 15=cab.json [--rotulo 15=L1/L2/L3]
```

Faça o backup da flash antes da primeira gravação.

### Gravar (modo de atualização da Zoom, pelo guia oficial da G5)

1. Feche o Edit&Share (a atualização falha se ele estiver aberto).
2. G5 com a fonte ligada, POWER em OFF, USB conectado ao PC.
3. Segure os **pedais 1 e 2** e ligue o POWER: o display mostra "Ready for version update!". (É diferente da G3, em que se seguram os dois PATCH SELECT e se conecta o USB.)
4. Abra o updater (o `.exe` modificado). MIDI IN e MIDI OUT devem mostrar **"ZOOM G3 Series"**. Clique em Execute e não desconecte o USB.
5. Quando o display mostrar "Complete!", desligue o POWER. Se falhar, tente de novo numa porta USB 2.0.

- A G5 se identifica como "ZOOM G3 Series", então o updater talvez não diferencie as duas pedaleiras: **nunca abra um updater ou imagem da G3 com uma G5 conectada, nem o contrário.**
- Confira antes a versão SYSTEM (manual da G5, página 23). Esta imagem é o SYSTEM 1.20 e supõe o pedal no SYSTEM 1.10 ou mais; abaixo de 1.10, a Zoom exige também a atualização de PRESET, que substitui os presets.
- A Zoom distribui os presets num updater separado, então a atualização de SYSTEM não deve regravá-los (como na G3). Mesmo assim, faça o backup dos patches e da flash.
