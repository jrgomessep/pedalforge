# Disassembly do firmware (G3 e G5)

[English](disassembly.md)

Como transformar o firmware da Zoom em listagens de assembly do DSP (arquivos `.dis`). Foi assim que se acharam a rotina de áudio do Bomber, o funcionamento dos knobs e os endereços da G5 a partir dos da G3. As ferramentas de análise da G5 ([`g5/`](../../g5/README.md#ferramentas-de-análise)) leem essas listagens.

O script que fazia o passo 3 não está neste repositório. Ele deriva do `firmware/wrap_for_dis6x.py` do [`repeat98/ZoomMultistompZDL`](https://github.com/repeat98/ZoomMultistompZDL), que não publica licença (ver [`THIRD_PARTY.md`](../../THIRD_PARTY.md)). Por isso este guia descreve o que precisa ser feito, a partir das especificações públicas do ELF e da ABI C6000 da TI, e cada pessoa escreve o próprio script.

## 1. Ferramentas

- **TI C6000 Code Generation Tools** (testado com a v8.5.0.LTS), gratuitas no site da Texas Instruments. Elas trazem o `dis6x` (disassembler) e o `cl6x` (compilador/montador). O DSP das duas pedaleiras tem núcleo **C674x**.
- Python com as dependências do projeto (`requirements.txt`).

## 2. Extrair as seções do firmware

Cada seção carregável do stream AIS vira um arquivo `secNN_<endereço>.bin`, com o endereço de carga em hexadecimal no nome.

```sh
# G3 (firmware 2.10)
python g3/g3_extract.py "<Zoom G3v2 G3X System v2.10 Updater.exe>" g3/work/sections_2.10

# G5 (firmware 1.20)
python g5/g5_resources.py "<Zoom G5 System v1.20 Updater.exe>" g5/work/bin_resource.bin
python g5/g5_sections.py g5/work/bin_resource.bin g5/work/sections_1.20
```

As pastas `work/` ficam fora do git, porque o conteúdo é firmware da Zoom.

## 3. Colocar cada seção num ELF

O `dis6x` não lê bytes soltos, só arquivos ELF. Para cada `secNN_<endereço>.bin`, monte um ELF mínimo com:

- **Cabeçalho:** ELF de 32 bits, little-endian, máquina `EM_TI_C6000` (140).
- **Um program header `PT_LOAD`** com o endereço do nome do arquivo e o tamanho da seção.
- **Uma seção com os bytes**, carregada nesse mesmo endereço:
  - seção de **código**: `SHF_ALLOC | SHF_EXECINSTR`;
  - seção de **dados**: `SHF_ALLOC | SHF_WRITE`, sem `SHF_EXECINSTR`, para o `dis6x` não tentar decodificá-la como instruções.
- **As seções de atributos da TI**, `.c6xabi.attributes` (tipo `SHT_C6000_ATTRIBUTES`, `0x70000003`) e `.TI.section.flags` (tipo `0x7F000005`). Elas dizem ao `dis6x` que o código é C674x com instruções compactas de 16 bits. Sem elas, metade do firmware aparece como `.word`.

O jeito mais simples de obter essas duas seções de atributos é deixar o compilador da TI gerá-las e copiá-las:

```sh
# probe.asm: qualquer função mínima, por exemplo
#         .sect ".text"
#         .global probe
# probe:  B .S2 B3
#         NOP 5
cl6x -mv6740 --abi=eabi -c probe.asm     # gera probe.obj
```

Leia as seções `.c6xabi.attributes` e `.TI.section.flags` do `probe.obj` (qualquer leitor de ELF serve, até um script curto com `struct`) e copie os bytes delas para cada ELF que você montar.

Use **um ELF por seção**: a faixa de memória interna (`0x1180xxxx`) tem buracos entre as seções.

**Seções de dados conhecidas:**

| Firmware | Seções de dados |
|---|---|
| G3 2.10 | `sec09_c0064dc0`, `sec11_c00c93f8` |
| G5 1.20 | `sec07_c0084a60`, `sec09_c0115880` |

## 4. Rodar o `dis6x`

```sh
dis6x secNN_<endereço>.out secNN_<endereço>.dis
```

Rode só nas seções de código. Guarde as listagens em `g3/work/dis_2.10` e `g5/work/dis_1.20`, que são as pastas que o `g5/g3_g5_match.py` usa por padrão.

## 5. Conferir

- As instruções de ponto flutuante (`ADDSP`, `MPYSP`…) aparecem nas rotinas dos efeitos. Isso confirma o núcleo C674x.
- Quase não sobra `.word` no meio do código. Se sobrar muito, faltam as seções de atributos do passo 3.
- Os endereços das linhas começam no endereço do nome do arquivo.
