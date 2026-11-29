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

The Z-Organ audio routine and its knob handlers are instruction-for-instruction identical to the G3's apart from these addresses.

Still unknown: the G5 flash chip and its map (where the image goes, the limit before the presets). The image is bigger than the G3's, so the flash is probably bigger than 1 MB.

### First test: IR in place of a CAB (data only)

`g5_cab_image.py` builds an image with replaced CAB blocks and, optionally, labels made of texts that already exist in the firmware. The image keeps the original size and no code changes, so it does not depend on the flash layout. Blocks fitted for the G3 (`g3/g3_cab_fit.py` or the loader) work unchanged.

```sh
python g5_cab_image.py "<Zoom G5 System v1.20 Updater.exe>" <output_dir> --cab 15=cab.json [--rotulo 15=L1/L2/L3]
```

Back up the flash before the first flash.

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

A rotina de áudio do Z-Organ e os handlers dos knobs dele são idênticos aos da G3, instrução por instrução, tirando esses endereços.

Ainda não se sabe: o chip de flash da G5 e o mapa dela (onde a imagem é gravada, o limite antes dos presets). A imagem é maior que a da G3, então a flash provavelmente tem mais de 1 MB.

### Primeiro teste: IR no lugar de um CAB (só dados)

O `g5_cab_image.py` monta uma imagem com blocos de CAB trocados e, se quiser, rótulos feitos de textos que já existem no firmware. A imagem fica do mesmo tamanho da original e nenhum código muda, então ela não depende do mapa da flash. Blocos ajustados para a G3 (`g3/g3_cab_fit.py` ou o loader) servem sem mudança.

```sh
python g5_cab_image.py "<Zoom G5 System v1.20 Updater.exe>" <pasta_saida> --cab 15=cab.json [--rotulo 15=L1/L2/L3]
```

Faça o backup da flash antes da primeira gravação.
