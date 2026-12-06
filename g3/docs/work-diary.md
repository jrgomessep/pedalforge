# Diário de decisões e achados: projeto CabIR na Zoom G3

> **Sobre este arquivo.** É o diário de trabalho do port do CabIR para a Zoom G3, escrito sessão a sessão entre 27 e 29/11/2026, durante a análise com o Claude Code. Fica aqui como registro de como cada coisa foi descoberta: o que foi verificado, o que era hipótese e por que cada decisão foi tomada.
>
> - É histórico: o estado atual do projeto está nos READMEs. Comandos, nomes de arquivo e scripts citados podem ter mudado ou não existir mais.
> - O projeto se chamava **stompsmith** nessa época; hoje é **PedalForge**.
> - Arquivos e opções foram depois renomeados para inglês. Principais: `build_cabir_secao.py` → `build_cabir_section.py`, `cabir_banco2.h` → `cabir_bank2.h`, `filtros.h`/`make_filtros.py` → `filters.h`/`make_filters.py`, `g3_confere_dump.py` → `g3_check_dump.py`, `g3_atualizar.py` + `Atualizar G3.bat` → `loader/update.py` + `Update Zoom.bat`, `g3_mapa_efeitos_2.10.md` → `g3_effects_map_2.10.md`, `g3_efeitos_firmware_2.10.md` → `g3_firmware_effects_2.10.md`. Opções: `--banco` → `--bank`, `--arte` → `--art`, `--saida` → `--output`, `--secao` → `--section`, `--formato` → `--format`, `--codigo-bomber` → `--bomber-code`, `--sem-margem` → `--no-margin`.
> - Caminhos do PC original foram trocados por marcadores: `<pasta de trabalho>`, `<trabalho>` (seções extraídas), `<saidas>` (imagens geradas) e `<dumps>`.
> - Firmware, dumps e imagens citados nunca fizeram parte deste repositório.

Arquivo central do projeto. Cada sessão acrescenta uma seção datada no fim, sem apagar as anteriores.
Complementa `README_PROJETO_G3_CABIR.md` (contexto e plano) e `g3_efeitos_firmware_2.10.md` (catálogo).

Marcas: **[VERIFICADO]** confirmado por análise direta e reproduzível · **[HIPÓTESE]** interpretação ainda sem confirmação · **[DE MEMÓRIA]** conhecimento geral, conferir antes de confiar.

## Regras fixas

- Não gravar nada no pedal nem na flash até haver backup verificado e recuperação testada.
- Saídas temporárias ficam fora do projeto. Firmware da Zoom e dumps nunca são publicados.

## Decisões

| Data | Decisão | Motivo |
|---|---|---|
| 27/11/2026 | Centralizar achados e decisões neste arquivo. | Um registro único por sessão. |
| 27/11/2026 | Instalar o `pefile` num venv isolado, sem alterar o Python global. | Evitar mexer no ambiente do sistema. |
| 27/11/2026 | CGT instalado em `~/Downloads/ti-cgt-c6000_8.5.0.LTS`. Os scripts o procuram lá, em `C:\ti` ou na variável `C6000_CGT`. | Local da instalação. |
| 27/11/2026 | Um ELF por seção; seção 9 como dados (`--data`). O disassembly fica fora do projeto. | Buracos na faixa L2; regra das saídas temporárias. |
| 27/11/2026 | Manter em aberto o IR **dentro do amp**, além do efeito separado. Ver sessão 5. | Não perder um slot de efeito. |

## Pendências

- [x] Instalar o TI C6000 Code Generation Tools (`dis6x`, `cl6x`). (v8.5.0.LTS)
- [x] Recriar `probe_c6xabi_attrs.bin` e `probe_TI_section_flags.bin` a partir de um `.obj` gerado por `cl6x -mv6740`.
- [x] Adaptar o `wrap_for_dis6x.py` (virou `g3_wrap_for_dis6x.py`).
- [x] Disassemblar a seção 8 e procurar instruções de ponto flutuante para confirmar o núcleo. (C674x confirmado)
- [x] Confirmar os papéis de `p20` e `p24` disassemblando um efeito simples. (ZNR: `p20` = init, `p24` = áudio)
- [x] Entender como as 21 distorções que compartilham código (`0xC004EAE8`) escolhem o modelo. (ID − 71 → bloco de 600 bytes)
- [ ] Mapear no `p24` `0xC004EAE8` o uso dos 150 coeficientes.
- [ ] Corrigir o rótulo do array `0xC00D3870` no `g3_extract.py`.
- [x] Ver se o updater confere CRC ou ID no caminho SysEx. (CRC32 de transporte por pedaço, calculado pelo próprio updater; ver sessão 7)
- [x] Ajustador IR → bloco de CAB (`g3_cab_fit.py`) e regerador da imagem (`g3_rebuild_image.py`).
- [x] Testar o ajustador com IRs reais. (Marshall G12: 1,58 dB RMS; sessão 9)
- [x] Procurar referências a `0xC00D3870` (pares MVKL/MVKH). (É a tabela de IDs de efeito; o código usa a cópia `0xC00C5C40`; sessão 4)
- [ ] (futuro) Esconder "Vazio"/"Vazio2" da lista de efeitos: achar a rotina próximo/anterior do seletor de tipo (ver 28/11). (Descartado em 29/11: o CabIR foi para o lugar do Bomber e o Z-Organ voltou ao original.)
- [x] Fazer o dump da flash (seção 5 do README). (Feito em 28/11: 4 leituras idênticas.)
- [x] Analisar o dump (offset 0x25000, carregador, presets). (Feito em 28/11: imagem em 0x25000 = recurso BIN.)
- [x] Renomear o CAB 15 no display ("1959" → nome novo, até 4 caracteres). (Feito em 28/11: rótulo "IR / MS / 1959".)
- [x] Gerar a imagem com o CAB 15 ← Marshall G12 (não gravada).
- [x] Mapear os nomes dos CABs no display (tabela `0xC00D47D8`).

---

## Sessão 27/11/2026

### Ambiente

- **[VERIFICADO]** Windows 11, Python 3.12.10. `pefile` 2024.8.26 instalado num venv no scratchpad da sessão.
- **[VERIFICADO]** O `dis6x` e o `cl6x` não estão instalados.
- **[VERIFICADO]** O repositório do projeto está em `ZoomMultistompZDL` (clone de `themanro/ZoomMultistompZDL`, último commit `e91fd48`). Não fica em `../firmware` nem em `../build` relativo a esta pasta.

### CH341A

- A ligação do CH341A com a flash (EN25Q80A) tem de ser em **3,3 V**. A versão comum do programador sai em 5 V nos sinais. Ver o [guia de backup](hardware/backup-flash.pt-BR.md).

### Tarefa 1: g3_extract.py

- **[VERIFICADO]** Os dois `Zoom G3v2 G3X System v2.10 Updater.exe` (pastas "2.00 or later" e "lower than 2.00") são idênticos: 1.240.576 bytes, SHA-256 `b78706aff25de25ee101c372bd669f288e394816191389d35b555c6defda04eb`, igual ao README.
- **[VERIFICADO]** O `Zoom G3v2 Preset v2.00 Updater.exe` tem 415.232 bytes e SHA-256 `f1a38c075d5d98b7d1740b0d6d723dea47e9ee8dea021aa9534c30b91245d35b`.
- **[VERIFICADO]** A saída do script bate com a seção 7 do README: `BIN 832812 bytes, 18 secoes, entrada 0xc00622e0` e `116 efeitos; array de ordem em 0xc00d3870 com 117 entradas`. O SHA-256 do recurso é `1f6da8f8…39e3`, e as 18 seções batem com a tabela 4.2.
- **[VERIFICADO]** O `effects.json` tem 0 diferenças em relação ao catálogo `.md` (descritor, func, custo, parâmetros). A ordem do array é idêntica e há 54 funções distintas.
- **[VERIFICADO]** 10 efeitos não terminam em `OnOff`: VX JMI, GraphicEQ, RndmFLTR, Z-Organ, FLG+VCho, VintageCE, ExtremeDS, ZNR, Squeak e NoiseGate. O GraphicEQ ficou sem nenhum parâmetro. **[HIPÓTESE]** É limitação da heurística do `read_params`, não da tabela.
- **[HIPÓTESE]** Dez funções ficam entre `0xC0064380` e `0xC00645C0`, a 0x40 bytes uma da outra, no fim da seção 8. Parecem trechos curtos de desvio ("stubs"), não as rotinas de processamento reais.

### Tarefa 2: adaptações para Windows e para as faixas pedidas

**`firmware/wrap_for_dis6x.py`**

O que impede de rodar:
- **[VERIFICADO]** O script lê `probe_c6xabi_attrs.bin` e `probe_TI_section_flags.bin`, que não estão no clone. O `.gitignore` exclui `firmware/*` de propósito, porque são arquivos da TI e da Zoom. Sem eles, o script para com FileNotFoundError.
  - Para recriar: montar um `.asm` mínimo com `cl6x -mv6740 --abi=eabi -c` e copiar do `.obj` as seções `.c6xabi.attributes` e `.TI.section.flags`. Isso precisa de um pequeno parser de ELF.

O que mudar:
- **[VERIFICADO]** Ele só procura `firmware/extracted/chunk_*.bin`. É preciso passar a pasta e o padrão como argumentos. O nome `secNN_<addr>.bin` já funciona com o `split("_")[1]`.
- **[VERIFICADO]** Ele imprime "→". **[HIPÓTESE]** No console cp1252 do Windows isso pode dar UnicodeEncodeError; basta trocar o caractere ou definir `PYTHONIOENCODING=utf-8`.
- **[VERIFICADO]** A faixa `0x1180B000..0x11819B80` tem buracos: `0x11816120..0x11818A68`, `0x118193E4..0x118193E8` e `0x118193F8..0x11819400`. Recomendado: um ELF por seção. Alternativa: preencher os buracos com zeros.
- **[VERIFICADO]** A faixa `0xC0064DC0..0xC009A78C` é a seção 9, que guarda dados: strings do SYS/BIOS, os descritores de efeito em `0xC0089800` e os presets. Disassemblada como código, vira lixo. **[HIPÓTESE]** O melhor é marcar essa seção sem `SHF_EXECINSTR`.
- **[VERIFICADO]** O wrapper declara C674x à força. Disassemblar com ele não prova sozinho qual é o núcleo.
- **[VERIFICADO]** A documentação de firmware do repositório (`docs/3-PARAM-LINKER-BUG.md`: "~99% decodificado", endereço `0xc009dfc0`) se refere ao `Main.bin` das MultiStomp, não à G3.

**`build/disassemble_zdl.py`**
- **[VERIFICADO]** Serve para extrair o ELF de dentro de um ZDL (`zdl.Zdl`), então não se aplica direto ao firmware. Só vale reaproveitar a chamada `dis6x <entrada> <saida>`.
- **[VERIFICADO]** Para usar no Windows, mudar:
  - os caminhos do `dis6x`, que são de macOS (`/Applications/ti/...`). **[HIPÓTESE]** No Windows deve ficar algo como `C:\ti\ti-cgt-c6000_8.5.0.LTS\bin\dis6x.exe`;
  - a pasta de saída padrão `/tmp/zoom-zdl-dis`, trocando por `tempfile.gettempdir()`;
  - o `from zdl import Zdl`, que exige rodar de dentro de `build/`.
- **[VERIFICADO]** O resumo procura `TEXT Section .audio`, que não existe nos ELFs gerados pelo wrapper; sairia vazio.

### Tarefa 3: C64x+ ou C674x

- **[VERIFICADO]** A seção 9 (por volta de `0xC006A56C`) tem os nomes de pacote `xdc.runtime`, `ti.sysbios.family.c64p` (Exception, Hwi, Cache), `family.c62` (TaskSupport, IntrinsicsSupport), `timers.timer64` e **`primus.TimerSupport`**. Também aparecem `Hwi_UART2`, `Hwi_GPIO_Bank4`, `Swi_EDMA` e `Semaphore_EDMA`.
- **[DE MEMÓRIA]** "Primus" é o codinome da TI para a família OMAP-L137 / C6747 / C6745 / C6743, que tem núcleo C674x. O `family.c64p` sozinho não decide, porque os C674x também o usam. O mapa de memória (L2 em `0x11800000`, SDRAM em `0xC0000000`) combina com essa família.
- **[VERIFICADO]** Há um `6744` em `0xC008C1F0`, mas no meio de dados binários. Considerado coincidência e não usado como evidência.
- **Conclusão: [HIPÓTESE forte]** núcleo C674x, provavelmente um chip da família OMAP-L137/C6747. Para virar VERIFICADO: instalar o TI CGT, recriar os blobs, disassemblar a seção 8 e achar instruções SP/DP (`ADDSP`, `MPYSP`, etc.) nas rotinas dos efeitos.

### Achado: a imagem é um stream AIS da TI (o "cabeçalho de 0x48 bytes" não é cabeçalho)

- **[VERIFICADO]** O recurso BIN inteiro se lê como uma sequência de comandos no formato AIS, do primeiro ao último byte (fim em `0xCB52C` = tamanho do arquivo). Nenhum código desconhecido aparece.
  - Script: `ais_parse.py`, ainda só no scratchpad da sessão. Mover para o projeto se for reaproveitado.
  - Contagem de comandos: 1 `SeqReadEnable`, 2 `FunctionExecute`, 1 `Set`, 18 `SectionLoad`, 1 `JumpClose`.
- **[DE MEMÓRIA]** Os nomes dos comandos vêm do formato AIS da TI (doc. SPRAB04 / AISgen). Os valores são: magic `0x41504954` = "TIPA" em little-endian, comando `0x585359xx` = "xYSX". O fato de a leitura fechar exatamente no último byte reforça muito essa interpretação.
- O que os primeiros 0x48 bytes realmente são:
  - `0x0004` `SeqReadEnable`. **[DE MEMÓRIA]** Típico de boot por flash SPI.
  - `0x0008` `FunctionExecute` idx=5, args `0x18010202, 0x000501B9, 0x2`. **[HIPÓTESE]** Função da ROM de boot, talvez de configuração do PLL.
  - `0x001C` `Set` addr `0x01C14188` data `0x5`. **[DE MEMÓRIA]** Endereço do SYSCFG (CFGCHIP3) no OMAP-L137/C6747.
  - `0x0030` `FunctionExecute` idx=2, args `0x1C620, 0x10912A08, 0x38090005, 0x81F`. **[HIPÓTESE]** Configuração da SDRAM (EMIFB).
  - O registro "tipo 06" do README é o comando `JumpClose`, com entrada em `0xC00622E0`.
- **[VERIFICADO]** **Não há comandos de CRC** (`EnableCRC`/`RequestCRC`) no stream. **[HIPÓTESE]** Então a ROM de boot não confere a integridade desta imagem. Ainda falta ver se o updater, ou a própria firmware ao gravar, faz alguma checagem por conta própria ("ID Error", "Verify Error").
- **[HIPÓTESE forte]** AIS + `primus.TimerSupport` + endereços do SYSCFG: tudo aponta para a família OMAP-L137 / C6747 / C6745, ou seja, núcleo C674x.
- **[HIPÓTESE]** A flash SPI deve guardar este stream AIS, provavelmente a partir do offset 0. O dump vai confirmar.

### Próximos passos (para a próxima janela)

1. Instalar o TI C6000 CGT (`dis6x`/`cl6x`).
2. Escrever a versão do `wrap_for_dis6x.py` para Windows (um ELF por seção, seção 9 como dados) e mover o `ais_parse.py` para o projeto.
3. Investigar se o updater confere CRC ou ID no caminho SysEx (análise estática, sem rodar o updater).

---

## Sessão 27/11/2026 (2): CGT instalado e núcleo confirmado

### Ferramentas

- **[VERIFICADO]** TI CGT C6000 v8.5.0.LTS instalado em `~/Downloads/ti-cgt-c6000_8.5.0.LTS`. O `dis6x.exe` e o `cl6x.exe` rodam.
- Arquivos novos no projeto:
  - `make_probe_blobs.py`: monta uma sonda com `cl6x -mv6740 --abi=eabi` e extrai os dois blobs para `probe_blobs/` (60 e 26 bytes). São derivados de uma ferramenta da TI: não publicar.
  - `g3_wrap_for_dis6x.py`: gera um ELF por `secNN_<addr>.bin`. As seções de dados (padrão: 9) ficam sem `SHF_EXECINSTR`; `--dis` roda o `dis6x`.
  - `ais_parse.py`: movido do scratchpad. Testado: fecha em `0xCB52C`.
- **[VERIFICADO]** O `.TI.section.flags` sai todo zerado (`ext_flags 0x0`), mesmo compilando C com `-o2`, que gera instruções compactas. Quem ativa a decodificação compacta é o `.c6xabi.attributes`. O comentário do repositório original sobre esse blob não vale aqui.

Uso:
```
python make_probe_blobs.py probe_blobs
python g3_wrap_for_dis6x.py <pasta_secNN> <pasta_saida_fora_do_projeto> --dis
```

### Resultado do disassembly

| Seção | Linhas | Instr. FP | `.word` | `.fphead` | Leitura |
|---|---|---|---|---|---|
| 0 (`0x1180B000`, L2) | 9115 | 1610 | 0 | 585 | código, muito ponto flutuante |
| 1 (`0x11812E40`) | 4377 | 0 | 0 | 329 | código só com inteiros |
| 8 (`0xC0000000`) | 131481 | 4116 | 0 | 10554 | código principal |
| 11 (`0xC00C93F8`) | 14333 | 175 | 1362 | 0 | **[HIPÓTESE]** dados |
| 17 (`0xC0110000`) | 22820 | 281 | 13013 | 68 | **[HIPÓTESE]** dados |

- **[VERIFICADO]** Há laços `SPLOOP` com ponto flutuante: 38 na seção 0 e 168 na seção 8.
  - Exemplo em `0x1180B1AE`: `LDW`, `NOP 4`, `ADDSP`, `MPYSPDP` por 0,5 (`SET A7,21,29` = `0x3FE00000`), `DPSP`, `ABSSP`.
  - As latências estão corretas: é saída de compilador, não lixo decodificado.
- **[VERIFICADO]** Os 232 ponteiros dos descritores (`p20` e `p24` dos 116 efeitos) caem todos em início de instrução.
  - `p20`: os 116 ficam na seção 8; 34 têm ponto flutuante nas 200 primeiras linhas.
  - `p24`: 87 ficam na seção 8 e 29 na seção 0 (L2); 93 têm ponto flutuante nas 200 primeiras linhas.
  - **[HIPÓTESE]** `p24` é a rotina de processamento de áudio; `p20` é init ou tratamento de parâmetros.
- **Conclusão: [VERIFICADO]** o núcleo é **C674x**. SPLOOP e instruções compactas (do C64x+) aparecem junto com ponto flutuante SP/DP (do C67x) em código coerente, e só o C674x tem os dois.
  - Somando AIS, `primus.TimerSupport` e SYSCFG, a família fica OMAP-L137 / C6747 / C6745 **[HIPÓTESE forte]**. O modelo exato sai da marcação do chip na placa.

### Próximos passos

1. Procurar referências a `0xC00D3870` (pares MVKL/MVKH) e mapear quem lê o array de ordem.
2. Disassemblar um efeito simples (ZNR, NoiseGate) por `p24` e `p20` para confirmar os papéis.
3. Investigar se o updater confere CRC ou ID no caminho SysEx (análise estática).
4. Foto da marcação do DSP e da flash na placa.

---

## Sessão 27/11/2026 (3): anatomia do ZNR

Disassembly gerado com `g3_wrap_for_dis6x.py --dis` (fora do projeto). Endereços do firmware 2.10.

### Descritor do efeito (`0xC0094B10`, 40 bytes)

| Offset | Valor no ZNR | Leitura |
|---|---|---|
| +0x00 | `"ZNR"` | nome (até 10 bytes) |
| +0x14 | `0xC005C644` | `p20` = **init** **[VERIFICADO]** |
| +0x18 | `0xC003BEC0` | `p24` = **processamento de áudio** **[VERIFICADO]** |
| +0x20 | `0x41491EB8` | custo de DSP como float = 12,57 **[VERIFICADO]** |

Os registros de parâmetro (40 bytes cada) vêm logo depois: THRSH `0xC0094B38`, DETCT `0xC0094B60`, Level `0xC0094B88`.

| Offset | THRSH | Leitura |
|---|---|---|
| +0x00 | `"THRSH"` | nome |
| +0x0A / +0x0E | 24 | máximo (u16, aparece duas vezes) |
| +0x0C | 9 | padrão |
| +0x14 | `0xC005C560` | **handler do parâmetro** **[VERIFICADO]** |
| +0x1C | `0xC0023890` | **[HIPÓTESE]** formatação para o display. DETCT tem `0xC0023E90`; Level não tem. |
| +0x24 | `0x10` | desconhecido (Level: `0x14`; DETCT: 0) |

### `p20` = init (`0xC005C644`)

- **[VERIFICADO]** Recebe em A4 o índice da instância (slot) e faz, em ordem:
  1. pega o estado em `0xC00C8808[slot]` e os coeficientes em `0xC00C87F0[slot]`; (endereços corrigidos na sessão 4)
  2. chama `0xC0061580(coef, 0xC00C9060, 60)`;
  3. chama `0xC005F700(estado, 0, 0x1C)` e `0xC005F700(estado+0x1C, 0, 24)`;
  4. chama os três handlers, `0xC005C560`, `0xC005C5F4` e `0xC005C620`, que são exatamente os ponteiros `+0x14` dos três parâmetros.
- **[HIPÓTESE]** `0xC0061580` = memcpy e `0xC005F700` = memset (assinatura A4, B4, A6 da EABI). `0xC0064700` e `0xC00646E0` = salvar e restaurar registradores (helpers da RTS da TI); isso explica parte dos "stubs" em `0xC0064380..0xC00645C0` da sessão 1.
- **[HIPÓTESE]** As duas tabelas por slot distam 0x18 bytes uma da outra, ou seja, 6 entradas de 4 bytes: os **6 slots de efeito** da G3. Ficam em `.bss` (entre as seções 9 e 11, fora de qualquer SectionLoad) e são preenchidas em tempo de execução.

### Handlers de parâmetro

- **[HIPÓTESE]** Os valores atuais ficam em `0xC00C3720 + slot*44`: +0x08 THRSH, +0x0C DETCT, +0x10 Level. O +0x00 é lido por uma rotina vizinha (`0xC005C5B0`) que escolhe entre dois pares de chamadas, talvez liga/desliga.
- **[VERIFICADO]** O handler do THRSH converte o valor (0..24) por tabelas logo depois dos registros de parâmetro:
  - `0xC0094BB0[v]`: par de floats gravado em `coef[4..5]`. `T0` vai de 3162,28 (+70 dB) em v=0 até 10,0 (+20 dB) em v=24, em curva suave, não linear em dB. `T1 = T0 × 3,98` (+12 dB) em todas as entradas.
  - `0xC0097710[v]`: inteiros de 1 a 4 gravados em `coef[6]`.
  - **[HIPÓTESE]** `T0` e `T1` são os ganhos de abrir e fechar o gate (histerese de 12 dB); o inteiro é contagem de hold/release.
- **[VERIFICADO]** O DETCT grava o valor direto em `coef[14]`, e o handler de Level chama `0xC0059BA4` com o valor.

### `p24` = processamento (`0xC003BEC0..0xC003C474`)

- **[VERIFICADO]** É a rotina de áudio:
  - usa as mesmas tabelas por slot (estado e coeficientes);
  - roda 2 iterações (B1=2; **[HIPÓTESE]** dois canais ou duas bandas);
  - calcula envelope com `MPYSP`, compara com `CMPGTSP` e limita em 1,0f (`SET A7,23,29` = `0x3F800000`);
  - tem filtros com várias multiplicações e somas encadeadas (`MPYSP`/`ADDSP`), detector `ABSSP`+`CMPGTSP` e laços `SPLOOPD` por amostra;
  - usa um contador de bloco módulo 4;
  - termina em `BNOP B3` (`0xC003C470`).
- **[VERIFICADO]** Os buffers de áudio ficam em `0x11F00000 + 0x140 / 0x260`. **[DE MEMÓRIA]** `0x11F00000` é a L1D RAM do C674x, o que combina com a conclusão sobre o núcleo.
- **[VERIFICADO]** Há um trecho com `DINT`/`RINT` (interrupções desligadas) em volta da atualização do ganho.

### Consequências para o projeto

- Para entender ou alterar um efeito, as partes são: descritor → `p20` (init: copia padrões de 60 bytes e roda os handlers) → handlers (valor → tabela → coeficiente) → `p24` (áudio).
- O slot de um efeito tem coeficientes e estado próprios, indexados de 0 a 5. Um CabIR futuro precisaria de um descritor, um init, handlers e um `p24` seguindo esse mesmo contrato **[HIPÓTESE]**.
- 21 efeitos de distorção compartilham o mesmo `p20` (`0xC0024E18`) e o mesmo `p24` (`0xC004EAE8`). **[HIPÓTESE]** O modelo é escolhido por dados (tabelas e coeficientes), não por código. Vale investigar, porque é o caso mais parecido com um simulador de gabinete.

### Próximos passos

1. Distorções compartilhadas (`0xC004EAE8`): descobrir como o init diferencia o modelo (índice no descritor? tabela por nome?).
2. Achar quem chama `p20` e `p24` (o despachante da cadeia de slots) e quem lê o array `0xC00D3870`.
3. Updater: checagem de CRC/ID no caminho SysEx.

---

## Sessão 27/11/2026 (4): as 21 distorções que compartilham código

### Correção de método

- **[VERIFICADO]** `MVKH` substitui a metade alta do registrador. Então `MVK 0xffff87f0` + `MVKH 0xc00c0000` dá `0xC00C87F0`, e não `0xC00B87F0`. Os endereços da sessão 3 foram corrigidos no próprio texto. Endereços montados com MVK positivo (`0x4bb0`, `0x7710`, `0x7868`, `0x7b50`) já estavam certos.

### O array `0xC00D3870` é a tabela de IDs de efeito

- **[VERIFICADO]** As entradas apontam para **descritor − 0x28**, e não para o OnOff do efeito anterior, como o `g3_extract.py` (`ui_order.json`) rotulava. O código usa a entrada assim:
  - `+0x28` = descritor;
  - `+0x40` = `p24`;
  - `+0x50 + 40*i` = parâmetro i.
- **[VERIFICADO]** O campo +0x04 do registro de slot (`0xC00C3720 + slot*44`) é o **ID do efeito**. O código faz `0xC00C5C40[ID]` para chegar ao descritor (ex.: `0xC005C7A0`, que copia o `p24` do slot para `0xC00C9328[slot]`).
- **[HIPÓTESE forte]** `0xC00C5C40` (`.bss`) é uma cópia de `0xC00D3870`. Com essa leitura, as 116 entradas válidas cobrem os 116 efeitos sem sobra; a 107 não tem descritor.
- **[VERIFICADO]** O carregamento de preset (por volta de `0xC0008834`) copia 264 bytes (6 × 44) para os registros de slot. O ID vem do preset.
- Pendente: corrigir o rótulo do array no `g3_extract.py` (somar 0x28 ao ponteiro).

### Como o modelo é escolhido

- **[VERIFICADO]** Os 21 efeitos têm descritores e registros de parâmetro idênticos; só mudam o nome e os valores padrão. Os handlers `0xC00245E4` (Gain), `0xC0024400` (Tone), `0xC0024578` (Level) e `0xC00245A0` (OnOff) são os mesmos. Exceções no OnOff: Aco.Sim `0xC00381F4`, OverDrive `0xC0056484`, T Scream `0xC005C5B0`; ExtremeDS e Squeak não têm OnOff na heurística.
- **[VERIFICADO]** O init compartilhado `0xC0024E18` faz:
  1. lê o ID do slot;
  2. calcula `modelo = ID − 71` para IDs de 72 a 91 (tabela de saltos `0xC00D7868`, um `switch` do C), ou 0 para qualquer outro;
  3. grava o modelo em `0xC00B7BA8[slot]`;
  4. copia 600 bytes de `0xC00B7B50[modelo]` para os coeficientes do slot (memcpy `0xC0063A00`);
  5. zera o estado (12 + 0x190 bytes) e roda os handlers de Gain, Tone e Level.
- **[VERIFICADO]** Os IDs 71 a 91 são exatamente as 21 distorções, em bloco contínuo:

| ID | Efeito | Modelo | ID | Efeito | Modelo |
|---|---|---|---|---|---|
| 71 | Booster | 0 | 82 | Z Wild | 11 |
| 72 | OverDrive | 1 | 83 | Lead | 12 |
| 73 | T Scream | 2 | 84 | ExtremeDS | 13 |
| 74 | Governor | 3 | 85 | Aco.Sim | 14 |
| 75 | Dist+ | 4 | 86 | Z Clean | 15 |
| 76 | Dist 1 | 5 | 87 | Z MP1 | 16 |
| 77 | Squeak | 6 | 88 | Z Bottom | 17 |
| 78 | FuzzSmile | 7 | 89 | Z Dream | 18 |
| 79 | GreatMuff | 8 | 90 | Z Scream | 19 |
| 80 | MetalWRLD | 9 | 91 | Z Neos | 20 |
| 81 | HotBox | 10 | | | |

### Seção 11 = `.cinit`

- **[VERIFICADO]** A seção 11 (`0xC00C93F8`) é a tabela de inicialização do C: registros `[tamanho u32][destino u32][dados]`, alinhados a 8. Isso explica os 1362 `.word` no disassembly; não é código. Exemplos:
  - 22 blocos de 0x258 bytes para `0xC00B47C0..0xC00B78F8`;
  - `[0x54][0xC00B7B50]` com os 21 ponteiros de modelo;
  - `[0x18][0xC00B7BA8]` com o modelo por slot;
  - três blocos de 0x1A4 bytes em `0xC00B7BC0`.
- Modelo → bloco: 0 → `0xC00B6188`, 1 → `0xC00B4A18`, 2 → `0xC00B5F30`… (tabela em `0xC00CC840`). O bloco extra `0xC00B47C0` tem só filtros neutros e não é usado por nenhum modelo.

### Conteúdo dos 600 bytes de cada modelo (150 floats)

Exemplo: OverDrive. **[HIPÓTESE forte]** para a leitura de cada faixa.

| Índices | Conteúdo | Varia entre modelos? |
|---|---|---|
| 0..6 | ganhos e flags (ex.: 1,322 no índice 2) | parcialmente |
| 7..61 | cerca de 11 biquads de 5 coeficientes (b0, b1, b2, a1, a2 com sinal de realimentação). No Booster vários são `1 0 0 0 0` (neutros). | sim |
| 30..32 | passa-altas de 1ª ordem: 0,9986 / −0,9986 / 0,9972 no OverDrive e no Booster, 0,9965 no Z Wild. Cerca de 20 Hz **se** a taxa for 48 kHz (taxa ainda não confirmada). | sim |
| 62..66 | seção de 1ª ordem | sim |
| 78..114 | kernels FIR simétricos (ex.: −0,003083 … −0,1141 … −0,003083) | **não**: provável sobreamostragem do waveshaper |
| 115..149 | parâmetros da não linearidade e do tone (42,87; 12,04; 35,39; −17,7…) | sim |

### Consequências para o CabIR

- **[HIPÓTESE forte]** As distorções da G3 são um único motor: EQ de entrada em biquads, waveshaper sobreamostrado e EQ de saída em biquads. Um "modelo" é só um bloco de 600 bytes de coeficientes. Para o CabIR, o caminho mais barato é criar um modelo novo como **dados**, sem código novo: um bloco de 600 bytes cujos biquads aproximem a resposta de um gabinete.
- Limite: cerca de 11 biquads modelam a curva geral de um gabinete, mas não a resposta detalhada de um IR. Um IR de verdade exigiria FIR/convolução, com rotina nova.
- Falta confirmar no `p24` (`0xC004EAE8`) a ordem real em que os coeficientes são usados.

### Próximos passos

1. Disassemblar o `p24` `0xC004EAE8` e mapear os índices 0..149 para os estágios reais.
2. Escrever um script que extraia os 21 blocos e plote a resposta em frequência dos biquads de cada modelo (valida a leitura e a taxa de amostragem).
3. Corrigir o rótulo do `0xC00D3870` no `g3_extract.py`.
4. Updater: checagem de CRC/ID no caminho SysEx.

---

## Sessão 27/11/2026 (5): mapa-mestre e o gabinete dos amps

Contexto: o gabinete hoje é escolhido **dentro** da simulação de amp (parâmetro CAB). O plano é ter o CabIR como efeito depois do amp, com o gabinete embutido desligado.

### Correção: o OnOff vem antes do descritor

- **[VERIFICADO]** Cada efeito é `[OnOff][descritor com nome][parâmetros…]`. A entrada do array de IDs aponta para o OnOff do próprio efeito. O "OnOff" que o catálogo antigo listava no fim de cada efeito é, na verdade, o do efeito seguinte.
  - Prova: o handler `0xC005C5B0` (antes atribuído ao "OnOff do T Scream") fica dentro da faixa dos handlers do ZNR e lê o campo +0x00 (liga/desliga) do slot.
  - Consequência: as "exceções de OnOff" da sessão 4 (Aco.Sim, OverDrive, T Scream) eram dos efeitos seguintes em memória. Os "10 efeitos sem OnOff" da sessão 1 são só os que têm tabelas entre eles e o próximo efeito.
- **[VERIFICADO]** O registro de slot tem 44 bytes = 11 words: `+0x00` liga/desliga, `+0x04` ID, `+0x08..+0x28` parâmetros 0 a 8 (o CAB dos amps fica em +0x24).
- O `g3_efeitos_firmware_2.10.md` e o `effects.json` antigos continuam com o formato antigo. Vale o novo `g3_mapa_efeitos_2.10.md`.

### `g3_map_effects.py` (novo)

- Gera o mapa por ID: init, rotina de áudio, custo, OnOff, parâmetros (máx/padrão/handler) e, se receber o disassembly, as constantes e chamadas do init, cruzadas com os registros `.cinit`.
- Saída salva em `g3_mapa_efeitos_2.10.md`: 116 efeitos + THRU (ID 107, rotina `0xC0062B60`), 55 rotinas de áudio, 638 registros `.cinit`.
- **[VERIFICADO]** Motores compartilhados principais:

| Rotina de áudio | Efeitos | Tabela de modelos (.cinit) |
|---|---|---|
| `0xC004EAE8` | 21 distorções (IDs 71–91) | `0xC00B7B50`, 21 × 600 bytes |
| `0x118124A0` (L2) | 13 amps (IDs 92–104): FD COMBO, VX COMBO, US BLUES, BG CRUNCH, HW STACK, TANGERINE, MS CRUNCH, MS DRIVE, BG DRIVE, DZ DRIVE, TW ROCK, MATCH 30, FD VIBRO | `0xC00BA460`, 13 × 484 bytes |
| `0x11812160` (L2) | 9 amps (IDs 108–116): TONE CITY, B-BREAKER, BGN DRIVE, DELUXE-R, ALIEN, REVO-1, CAR DRIVE, MS 1959, VX JMI | `0xC00BD050`, 9 × 592 bytes |
| `0x11812CE0` (L2) | Hall, Room, TiledRoom, Spring, Arena | |
| `0xC00644C0` | Step, Chorus, StereoCho, Vibrato, ModDelay | blocos de 116 bytes |

### O gabinete (CAB) dos amps

- **[VERIFICADO]** Os dois motores de amp usam **a mesma tabela de 23 gabinetes**: `0xC00BA498[cab]` (ponteiros iniciados pelo `.cinit`), apontando para blocos de **220 bytes (55 floats)** na seção 9, de `0xC006D388` a `0xC006E74C`.
- **[VERIFICADO]** O handler do CAB (FD COMBO `0xC001B84C`; MS 1959 `0xC0019810`):
  1. lê o CAB em slot+0x24;
  2. copia os 220 bytes para coeficientes+0x1F4;
  3. faz uma transição suave (`0xC0058D44` com 705,6f) se o efeito estiver ligado;
  4. separa os gabinetes em grupos com um `switch` (tabela `0xC00D78B8`).
- Leitura do bloco (**[HIPÓTESE forte]**; falta confirmar na rotina de áudio):

| Índices | Conteúdo |
|---|---|
| 0..4 | cabeçalho / flags (ex.: 0,355; 1) |
| 5..8 | 4 inteiros, provavelmente atrasos em amostras (ex.: CAB 0 = 21, 144, 45, 63; máx. 535) |
| 9..12 | ganho de cada atraso |
| 13..42 | **6 biquads** (b0, b1, b2, a1, a2) |
| 43..47 | sétimo biquad, sempre neutro (1 0 0 0 0) |
| 48..49 | mistura: caminho com atrasos / caminho direto (somam 1, ex.: 0,253 / 0,747) |

- **[VERIFICADO]** **CAB 22 é neutro**: ganhos dos atrasos = 0, todos os biquads `1 0 0 0 0`, mistura `(0, 1)`. **[HIPÓTESE]** É o "sem gabinete" (o valor máximo do parâmetro). Confirmar no pedal o que o display mostra no CAB máximo.
- **[HIPÓTESE forte]** O gabinete embutido não é um IR. São cerca de 6 biquads mais 4 reflexões curtas, num bloco de 220 bytes. Isso fecha a pergunta 8 do README.

### Consequências para o CabIR

- O plano "CabIR depois do amp + gabinete embutido desligado" parece viável **sem tocar no amp**: basta usar CAB = 22 (neutro) no preset.
- Para um efeito CabIR novo, há dois caminhos:
  1. **dados**: substituir blocos de gabinete (220 bytes cada) por respostas ajustadas. Só muda a tabela, mas limita a cerca de 6 biquads + 4 reflexões;
  2. **código**: um efeito novo com FIR de verdade. Exige rotina C674x nova, descritor, ID e orçamento de DSP (os amps já custam 73,56/89,43).

### Próximos passos

1. Conferir no pedal o que aparece no CAB máximo (22) e se o som fica "sem gabinete".
2. Confirmar na rotina de áudio dos amps (`0x118124A0`) como os 55 floats do gabinete são usados e descobrir a taxa de amostragem.
3. Script para plotar a resposta em frequência dos 23 gabinetes e dos 21 modelos de distorção.
4. Medir o orçamento de DSP: somar os custos de uma cadeia típica e achar o limite (onde o pedal recusa o efeito).
5. Updater: checagem de CRC/ID no caminho SysEx.

### Decisão (27/11): manter a opção "IR dentro do amp"

Para não gastar um slot de efeito, a opção de colocar o IR **dentro** do amp continua em aberto, ao lado do efeito separado depois do amp. Três caminhos, do menor para o maior risco:

1. **Só dados (sem slot, sem código):** trocar alguns dos 23 blocos de gabinete de 220 bytes por curvas ajustadas a partir de IRs reais (6 biquads + 4 reflexões por gabinete). Não é convolução, mas aproxima a curva tonal de um IR. Também serve como primeira prova do caminho completo de modificar e gravar o firmware, com risco mínimo.
2. **IR dentro do amp (sem slot, com código):** um valor de CAB (ex.: o 22, hoje neutro, ou um 23º) desviaria o estágio de gabinete do motor de amp para um FIR. Pontos a resolver:
   - as rotinas dos amps são compartilhadas por 13 e 9 modelos e rodam na L2;
   - o custo declarado (73,56 / 89,43) teria de subir, o que muda o orçamento da cadeia;
   - falta medir o espaço livre na L2 e nos coeficientes de cada slot.
3. **Efeito separado depois do amp (gasta um slot):** isolado do amp e mais fácil de testar; o custo de DSP é só dele.

Ordem sugerida: o caminho 1 como prova de conceito e, em paralelo, levantar o necessário para decidir entre o 2 e o 3 (orçamento de DSP, L2 livre, como a rotina de áudio dos amps usa os 55 floats).

---

## Sessão 27/11/2026 (6): gabinetes validados e o modo de atualização

Decisão: amp × efeito separado fica para depois. Agora segue o **caminho mais fácil** (trocar dados de gabinete), levantando o que falta para ele.

### Resposta em frequência dos 23 gabinetes

- Novo `g3_cab_response.py` (precisa de numpy/matplotlib; rodado num venv temporário). Saídas em `analises/g3_cabs.png` e `analises/g3_cabs.csv`.
- **[VERIFICADO]** Calculando só a cascata dos biquads (índices 13..47) com `y = b0x + b1x1 + b2x2 + a1y1 + a2y2`:
  - todos os 23 são estáveis (raio máximo dos polos 0,9973);
  - as curvas têm forma típica de gabinete de guitarra: ressonância entre 80 e 160 Hz, realce de presença entre 2 e 5 kHz e queda forte acima de 5 a 8 kHz;
  - o CAB 22 é plano.
- Conclusão: **[HIPÓTESE forte → quase verificado]** índices 13..47 = 7 biquads em cascata (o 7º sempre neutro). Ainda não confirmado na rotina de áudio: a ordem real e o papel dos atrasos e da mistura.
- **[HIPÓTESE forte]** Taxa de amostragem **44,1 kHz**. A constante 705,6 do handler do CAB = 44.100 × 0,016 (transição de 16 ms), e as curvas ficam plausíveis nessa taxa.
- A rotina de áudio dos amps (`0x118124A0`) despacha vários sub-blocos (`0x1180D990`, `0x11810FC0`, …) e copia os coeficientes para a pilha. Mapear índice por índice ali é caro; ficou para depois.

### As mensagens "ID Error / Verify Error" são de outro chip

- **[VERIFICADO]** As mensagens "Complete, Error, Setup Error, ID Error, Erase Error, Write Error, Verify Error, Boot Error" ficam **dentro do firmware do pedal**, não no programa de Windows. Estão numa tabela de 13 bytes por mensagem (`.cinit` → RAM `0x11819268`). A função `0x118130F0(código)` mostra a mensagem e **trava num laço infinito**.
- **[VERIFICADO]** A máquina de estados que a chama (seção 1, por volta de `0x11813260`):
  1. espera dados com limite de 5 s e confere o byte `0xB0` → Setup;
  2. `0x118137E4` → ID;
  3. `0x118135D0` → Erase;
  4. grava 0x800 bytes vindos de `0x11818A68` (**seção 2**) a partir do endereço `0xF800` do outro chip, em blocos de até 255 → Write;
  5. compara o checksum lido de volta com o calculado → Verify;
  6. `0x118138C0` → Boot.
- **[VERIFICADO]** Essas rotinas **enviam** bytes (`0x11814F8C`) e esperam resposta, ou seja, o DSP está programando **outro microcontrolador**:
  - o ID check envia `0xF5`, 3 bytes de endereço, `0x07` e 7 bytes de ID (da **seção 3**, `0x118193E8`/`0x118193F0`), e espera os bits de status `11`;
  - o Verify envia `0xF9`/`0xF8` e lê um checksum de 16 bits.
- **[DE MEMÓRIA]** `0xF5` + 7 bytes de ID e esses bits de status são o modo serial de programação dos microcontroladores **Renesas R8C/M16C**. **[HIPÓTESE]** A G3 tem um microcontrolador Renesas auxiliar (painel ou USB/MIDI), cujo firmware de cerca de 2 KB é a seção 2, e a seção 3 guarda a senha (ID) da flash dele.
- Consequência: **o "ID Error" não é uma checagem de integridade da imagem do DSP.** Isso não depõe contra o caminho fácil, mas também não prova que a imagem do DSP é aceita sem checagem.

### Ainda falta: quem grava a flash SPI do DSP

- **[VERIFICADO]** O endereço do SPI0 (`0x01C41000`, **[DE MEMÓRIA]** periférico SPI0 do OMAP-L137) aparece como ponteiro num registro `.cinit` (`0xC00D7318`), provavelmente a configuração de um driver.
- A busca por comandos de flash SPI como constantes deu só falsos positivos; `0x118148B4` era configuração de GPIO.
- **[HIPÓTESE]** O modo "Version-up" talvez nem esteja nesta imagem (pode morar num bootloader separado no começo da flash). O **dump da flash** responderia isso de vez.

### Próximos passos

1. Achar o gravador da flash do DSP: seguir o driver a partir de `0xC00D7318` (SPI0) e o recebimento de SysEx da Zoom (`F0 52 …`).
2. Ou, mais direto, fazer o **dump da flash** (seção 5 do README) para ver o layout (bootloader? onde começa o stream AIS?).
3. Escrever o ajustador IR → 7 biquads (+ atrasos) e testar offline, comparando a curva ajustada com a do IR.
4. Script que regere o stream AIS com a seção 9 alterada e confira que a única diferença é no bloco do gabinete.

---

## Sessão 28/11/2026 (7): ajustador de IR, regerador da imagem e o protocolo do updater

### Ferramentas novas (testadas)

- **`g3_cab_fit.py`**: IR (WAV) → bloco de 55 floats de um CAB.
  - O alvo é a magnitude do IR suavizada em 1/6 de oitava, numa grade de 40 Hz a 16 kHz.
  - O ajuste usa 6 biquads RBJ (passa-altas, passa-baixas e 4 peaking) por mínimos quadrados em dB; o 7º fica neutro.
  - O resto do bloco é copiado do **CAB 22**: atrasos desligados, mistura 0/1. É a única configuração de efeito conhecido.
  - O nível é igualado à mediana dos CABs 0..21 (+4,32 dB entre 200 Hz e 3 kHz), para o volume não saltar.
  - O script recusa ajuste instável.
  - **[VERIFICADO]** `--self-test` (reajuste dos 22 CABs originais): 19 com erro RMS ≤ 0,4 dB; os CABs 3, 4 e 7 dão 1,1 a 1,4 dB RMS (queda de agudos mais íngreme do que 1 passa-baixas de 2ª ordem cobre).
  - **[VERIFICADO]** De ponta a ponta com WAV a 44,1 e a 48 kHz (IRs sintéticos gerados dos próprios CABs): 0,07 a 0,08 dB RMS. IRs reais, gravados com microfone, devem dar erro maior; ainda não testado.
- **`g3_rebuild_image.py`**: troca blocos de CAB no recurso BIN e gera `bin_resource_mod.bin`, um `…_MODIFICADO.exe` (mesmo tamanho) e `relatorio.json`. **Não grava nada no pedal.**
  - Confere: SHA-256 do updater e do BIN originais; bytes antigos = CAB original; estabilidade dos biquads; stream AIS fecha no fim; **nenhum byte alterado fora dos blocos pedidos**.
  - Recusa o CAB 22 e recusa pasta de saída dentro do projeto.
  - O checksum do cabeçalho PE é recalculado; o original era válido (`0x13AC7D`).
  - **[VERIFICADO]** Teste com o CAB 5 trocado: 126 bytes alterados no BIN, todos dentro do bloco; no exe, os mesmos 126 mais 2 bytes do checksum PE (`0x150`). O `ais_parse.py` lê a imagem nova até o fim.
- `g3_map_effects.Mem.from_ais()`: monta a memória direto do recurso BIN, sem pasta de seções.

### Como o updater envia a imagem

- **[VERIFICADO]** É o **pedal que conduz a transferência**. A mensagem recebida traz um endereço (4 × 7 bits, bytes 6..9) e um tamanho (2 × 7 bits, bytes 10..11). O updater responde (`0x4033F0`) com:
  - `F0 52 00 00 02`, um byte de comando/dispositivo e o endereço/tamanho em 7 bits;
  - os dados convertidos de 8 para 7 bits (`0x401080`);
  - o **CRC32 do pedaço** (`0x401030`: tabela padrão `0xEDB88320`, valor inicial `0xFFFFFFFF`, sem XOR final), em 5 × 7 bits;
  - `F7`.
- **[VERIFICADO]** O CRC é calculado na hora sobre o recurso embutido. Uma imagem modificada sai com CRCs válidos automaticamente; é integridade de **transporte**, não assinatura.
- **[VERIFICADO]** O dado enviado vem de `recurso + endereço − 0x25000`. **[HIPÓTESE forte]** A imagem AIS é gravada a partir do **offset 0x25000 da flash**; os primeiros 0x25000 bytes (148 KB) seriam outra coisa: provavelmente o carregador e o modo de atualização, que o updater não reescreve.
- **[HIPÓTESE forte]** O código do pedal que pede os pedaços, confere o CRC32 e grava a flash **não está na imagem 2.10**; deve morar nesses 148 KB iniciais. Isso explica por que o gravador da flash não apareceu no código do DSP na sessão 6.
  - Se for isso, uma imagem ruim provavelmente não apaga o modo de atualização, então dá para regravar a original. Isso só vira certeza com o **dump**.
  - Também não dá para saber, sem o dump, se esse carregador confere algo da imagem inteira (tamanho, assinatura) depois de gravar.
- O firmware 2.10 também tem uma tabela CRC32 (`0xC0077328`, função `0xC000EC34`), usada em `0xC000EF00` sobre um buffer de 91 bytes em `0xC00AE14C` (erro 8 se não bater). **[HIPÓTESE]** Comunicação de presets/editor, não a atualização.

### O que falta antes de qualquer gravação

1. **Dump da flash** com o CH341A (só leitura): confirma o carregador nos primeiros 0x25000, a imagem AIS a partir de 0x25000 e serve de backup para restaurar.
2. Comparar o dump com o recurso BIN: os bytes a partir de 0x25000 devem bater com o stream AIS.
3. Testar o `g3_cab_fit.py` com IRs reais.

---

## Sessão 28/11/2026 (8): fotos dos CIs da placa

Fotos em `Fotos dos Cis/` (HEIC; convertidas para JPEG só no scratchpad). Leitura das marcações:

| Ref. | Marcação | Leitura | Confiança |
|---|---|---|---|
| IC9 | ZOOM **ZFX-IV**, QFP de 176 pinos | DSP principal com marca da Zoom | **[VERIFICADO]** na foto |
| IC3 | cFeon **Q80A-100HIP**, lote K0B818B / 1102LDA | flash SPI EN25Q80A, 8 Mbit, SOIC-8, ao lado do DSP. Pino 1 no canto da bolinha, junto à serigrafia "1" (perto de R40). | marcação **[VERIFICADO]**; especificações **[DE MEMÓRIA]** |
| IC2 | Etron **EM638165TS-7G** | SDRAM 64 Mbit (4M × 16), TSOP-II 54 = **8 MB** | **[DE MEMÓRIA]** |
| IC6 | **M110AN** 0450 (TSSOP) | Renesas **R8C/M11A** (R5F2M110AN…) | **[DE MEMÓRIA]**, ver abaixo |
| IC10 | Wolfson **WM8524G** | DAC estéreo 24 bits | **[DE MEMÓRIA]** |
| IC8 | Wolfson **8783G** | ADC estéreo (WM8783) | **[DE MEMÓRIA]** |
| IC15 | AKM **8142** 105AK (TSSOP-16, ao lado de um cristal) | não identificado | **[HIPÓTESE]** |
| IC13, IC30 | JRC **4556A** | amp-op duplo de alta corrente (saída/fone) | **[DE MEMÓRIA]** |
| IC12, IC22 | JRC **4558** | amp-op duplo | **[DE MEMÓRIA]** |
| IC21 | "2100…" (foto desfocada) | provável amp-op JRC NJM2100 | **[HIPÓTESE]** |
| IC16 etc. | "25…", "L04" (SOT) | reguladores | **[HIPÓTESE]** |

### O que as fotos confirmam

- **Microcontrolador auxiliar (sessão 6):** o IC6 "M110AN" bate com o Renesas **R8C/M11A**. **[DE MEMÓRIA]** Essa família tem 2 KB de flash de programa terminando em `0xFFFF`, ou seja, começando em `0xF800`. É exatamente o que o firmware grava: 0x800 bytes a partir de `0xF800`, com o protocolo de ID `0xF5` + 7 bytes. **[HIPÓTESE forte]** A seção 2 é o firmware desse R8C, e o "ID Error" é a senha da flash dele.
- **DSP:** ZFX-IV em QFP de 176 pinos. **[DE MEMÓRIA]** Os C674x da família "Primus" sem ARM, C6743 e C6745, existem em encapsulamento de 176 pinos, enquanto o OMAP-L137 e o C6747 são BGA. Junto com o núcleo C674x confirmado, **[HIPÓTESE forte]** o ZFX-IV é um **TMS320C6745 ou C6743** com marca da Zoom. Isso também explica não haver código ARM.
- **Memória:** SDRAM de 8 MB em `0xC0000000`. O firmware usa até cerca de `0xC0126000` (cerca de 1,2 MB), sobrando bastante espaço em SDRAM para buffers de IR.
- **Flash:** a marcação é "Q80A". O "DA" que aparecia na anotação antiga é parte do lote (1102LDA). Isso fecha a dúvida da seção 2 do README.

### Notas para o dump (preparação)

- A flash fica colada ao DSP e compartilha com ele as linhas do SPI. **[DE MEMÓRIA]** Ao ler com pinça e o pedal desligado, o CH341A alimenta a flash e também pode alimentar parte da placa pelo 3,3 V. Pode faltar corrente, ou o DSP pode tentar usar o barramento. Se a leitura der IDs ou dados instáveis, as alternativas são segurar o DSP em reset ou dessoldar a flash. Planejar isso antes de ligar.
- Usar o CH341A **com adaptador de 3,3 V** (ver o [guia de backup](hardware/backup-flash.pt-BR.md)).

---

## Sessão 28/11/2026 (9): primeiro IR real

- IR escolhido: `irs/Marshall G12.wav` (mono, 44,1 kHz, PCM de 32 bits, 3595 amostras = 81,5 ms).
- **[VERIFICADO]** `g3_cab_fit.py`: erro RMS **1,58 dB**, máximo 6,92 dB, raio dos polos 0,99493 (estável). Resultado em `analises/marshall_g12.png` e `.json`.
  - Capturado: ressonância grave (~180 Hz), vale dos médios, realce de presença de 3 a 5 kHz e o corte abrupto acima de ~6 kHz.
  - Perdido: os picos estreitos (3,2 e 4,7 kHz viram uma corcova só) e a ondulação fina dos médios (±2 dB). É o limite esperado de 6 biquads.
- Melhorias possíveis, ainda **não** usadas porque o papel desses campos não foi confirmado na rotina de áudio:
  - usar o 7º biquad (43..47), sempre neutro nos CABs originais;
  - usar o caminho de atrasos (5..12) para as ondulações dos médios.
- **[HIPÓTESE]** O CAB 15 é o padrão do MS 1959, então deve ser o 4x12 "Marshall" da G3. Seria um candidato natural para receber esse IR, mas a escolha de qual CAB substituir fica em aberto.

### Imagem gerada: CAB 15 ← Marshall G12 (28/11)

- Decisão: substituir o **CAB 15** pelo IR `irs/Marshall G12.wav`.
- Saída **fora do projeto**: `<saidas>\cab15_marshall_g12\`
  - `bin_resource_mod.bin`: SHA-256 `35ff3d58502db030c3f72ca8b5de36d68f4d4321902abf59c949224ece451738`
  - `Zoom G3v2 G3X System v2.10 Updater_MODIFICADO.exe`: SHA-256 `92c76f17b00bf149c73fe6c7030952aa6a46b952473f95f49fb61fe21eaa589d`
  - `relatorio.json`
- **[VERIFICADO]** 120 bytes alterados no BIN, todos dentro do bloco do CAB 15 (`0xC006E594`, offset `0x7A880` no BIN, `0xC48D8` no exe). O stream AIS fecha no fim.
- **[VERIFICADO]** Conferência independente: o CAB 15 extraído do exe gerado é idêntico ao bloco ajustado, e os outros 22 CABs são idênticos aos originais.
- **NÃO GRAVADO.** Requisito antes de gravar: dump da flash verificado e recuperação planejada.

---

## Sessão 28/11/2026 (10): medição do CAB no pedal (preparação)

- Novo `g3_measure.py`:
  - `gerar` cria `testes/sweep_44k1.wav`: sweep exponencial de 20 Hz a 20 kHz, 10 s, −12 dBFS, 1 s de silêncio antes e 3 s depois;
  - `analisar` faz a deconvolução de duas gravações (CAB 22 e CAB alvo) e calcula |H_alvo| / |H_22|, que cancela o amp, os conversores e a interface. Compara o resultado com a previsão dos biquads a 44,1 e a 48 kHz.
- **[VERIFICADO]** Simulação (amp fictício + CABs 22 e 15 + ruído): desvio de 0,18 dB a 44,1 kHz contra 0,65 dB a 48 kHz. O método recupera a curva e distingue as taxas, mas a diferença entre elas é pequena; numa medição real o ruído pode borrar isso.
- Objetivos da medição real:
  1. confirmar que os índices 13..47 são o que o pedal aplica;
  2. reforçar os 44,1 kHz;
  3. ter a referência do "antes" para comparar com o CAB 15 depois da troca (`--bloco analises/marshall_g12.json`).

---

## Sessão 28/11/2026 (11): nomes dos gabinetes no display

- **[VERIFICADO]** Tabela de nomes dos CABs em `0xC00D47D8` (dentro da seção 11): 23 entradas × 3 ponteiros (3 linhas do display) para textos curtos em `0xC008C804..0xC008C8B6` (seção 9).
- **[VERIFICADO]** **CAB 15 = "MS / 1959 / 4x12"**, o gabinete do Marshall 1959; confirma a hipótese da sessão 9. **CAB 22 = "OFF"**, confirmando que é o "sem gabinete".
- Lista completa: 0 FD COMBO 2x12 · 1 DELUXE-R 1x12 · 2 FD VIBRO 2x10 · 3 US BLUES 4x10 · 4 VX COMBO 2x12 · 5 VX JMI 2x12 · 6 BG CRUNCH 1x12 · 7 MATCH 30 2x12 · 8 CAR DRIVE 1x12 · 9 TW ROCK 1x12 · 10 TONE CITY 4x12 · 11 HW STACK 4x12 · 12 TANGERINE 4x12 · 13 B-BREAKER 2x12 · 14 MS CRUNCH 4x12 · 15 MS 1959 4x12 · 16 MS DRIVE 4x12 · 17 BGN DRIVE 4x12 · 18 BG DRIVE 4x12 · 19 DZ DRIVE 4x12 · 20 ALIEN 4x12 · 21 REVO-1 4x12 · 22 OFF.
- **[VERIFICADO]** Os textos são compartilhados ("MS" serve aos CABs 14, 15 e 16; "4x12" a 11 CABs). O "1959" (`0xC008C898`, 4 caracteres) é usado **só pelo CAB 15**: 1 referência na tabela, nenhuma em outros dados nem no código. O "OFF" tem 1 referência no código (`0xC000CCA8`).
- Caminho para renomear o CAB 15 sem afetar outros: reescrever o "1959" no lugar (até 4 caracteres + NUL), por exemplo "G12". Ainda não implementado no `g3_rebuild_image.py`.

---

## Sessão 28/11/2026 (12): riscos de regravar pela USB (conversa de hipóteses)

Se o dump confirmar o carregador separado (firmware a partir de `0x25000`), regravar pela USB vira o ciclo normal de desenvolvimento. Riscos levantados:

1. **Onde mora o modo de atualização** (decisivo). Se for o carregador nos primeiros 0x25000 bytes que decide, ao ligar, entre atualizar e carregar o firmware, uma imagem ruim é recuperável pelo updater original. Se o modo de atualização for implementado pelo firmware principal, só o CH341A recupera. **[DE MEMÓRIA]** A ROM da TI lê o AIS a partir do offset 0 da flash SPI, então deve haver um carregador da Zoom ali.
2. **Microcontrolador Renesas (IC6)**: o firmware principal o reprograma com as seções 2 e 3, e ele fica ao lado do conector USB. Se ele cuidar da USB/MIDI e for corrompido, o canal de atualização some. **Regra: nunca alterar as seções 2 e 3 nem o código de programação do R8C.** O `g3_rebuild_image.py` já bloqueia bytes fora dos blocos pedidos.
3. **Queda de energia** durante a gravação: mesma lógica do item 1.
4. **Presets**: não se sabe se o update de sistema os preserva. Salvar os patches antes de cada gravação.
5. **Desgaste da flash**: **[DE MEMÓRIA]** cerca de 100 mil ciclos por setor; irrelevante.
6. **Windows**: o exe modificado perde a assinatura (se houver), e o antivírus/SmartScreen pode reclamar. Checagem de versão no updater não foi vista, mas também não foi procurada a fundo.
7. **Distribuição**: só o script que aplica o patch, nunca o exe ou o BIN modificado.

---

## ESTADO ANTERIOR (fim de 28/11/2026, histórico; ver o ESTADO ATUAL no fim do arquivo)

- **No pedal:** `<saidas>\cabir_f9_arte\` (aprovada). Conteúdo:
  - CAB 15 = IR Marshall G12 ("IR / MS / 1959") e CAB 14 = IR Orange V30 ("IR / OR / 4x12"), aproximados por biquads;
  - **efeito CabIR** (ID 2, ex-Z-Organ): FIR mono de 1024 pontos; knobs IR (Marshall/Orange, desenhado como o seletor de CAB), HPF, LPF e Level; liga/desliga com crossfade de coef[0]/coef[1]; arte própria no display;
  - "Vazio" (ex-Bomber, guarda o IR Orange) e "Vazio2" (ex-M-Filter, guarda o IR Marshall) não processam nada.
- **Ferramenta de gravação nova (28/11):** `g3_atualizar.py` + `Atualizar G3.bat` (escolhe o .bin e abre o updater oficial montado na hora; aceita imagem maior). O `g3_rebuild_image.py` gera só .bin + relatorio.json (exe só com `--exe`).
- **Para gravar:** duplo clique em `Atualizar G3.bat` (ou `py g3_atualizar.py <arquivo.bin>`) e escolher o `bin_resource_mod.bin` da versão.
- **Para regerar:**
  - `cabir/build_cabir.py cabir/cabir_f8.c --extra cabir/ui_stubs.asm --saida cabir/f8_cabir.json --ir mfilter=cabir/ir_marshall.h --ir bomber=cabir/ir_orange.h --tabela-texto 0xC009A700=cabir_nome_ir0,cabir_nome_ir1 --ui-cab`;
  - depois `g3_rebuild_image.py <updater> <saida> --cab 15=analises/marshall_g12.json --rotulo-cab15 --cab 14=analises/orange_v30.json --rotulo 14=IR/OR/4x12 --alteracoes cabir/f8_cabir.json --alteracoes cabir/f7_knobs.json --alteracoes cabir/f9_arte.json`;
  - ambiente: venv com numpy, scipy, matplotlib, pefile, pillow, pillow-heif, soundfile e pymupdf; `C6000_CGT` = CGT em Downloads; `CABIR_TMP` = scratchpad.
- **Backups:** dumps em `Dump\` (original, com os patches de usuário), `Dump Resetado\` e `Dump IR MS 1959\` (também em `<dumps>\`). Os fios do CH341A continuam soldados (pino 8 com jumper). Recomendado manter até terminar as alterações de UI.
- **Ideias pendentes (futuro):**
  - (1) esconder "Vazio"/"Vazio2" da lista (achar a rotina próximo/anterior do seletor de tipo);
  - (2) **PRÓXIMO:** usar os 12 KB livres da flash (seção AIS nova) para devolver Bomber/M-Filter e ter mais IRs. Ver "PLANO DOS 12 KB" e a proposta de margem de segurança (limite `0xF3000`, a confirmar);
  - (3) arte para Vazio/Vazio2;
  - (4) restaurar os patches antigos (área `0xFB000..` do dump original) pelo CH341A, se necessário.

## ESTADO ANTERIOR (início de 28/11/2026, histórico)

### Onde estão as coisas

| O quê | Onde |
|---|---|
| Diário, scripts, análises | `<pasta de trabalho>\` |
| Seções extraídas do 2.10 (`secNN_*.bin`, `manifest.json`, `effects.json`) | `<trabalho>\secoes_2.10\` (permanente, fora do projeto; não publicar) |
| Imagem modificada CAB 15 ← Marshall G12 (**não gravada**) | `<saidas>\cab15_marshall_g12\` |
| IR escolhido | `<pasta de trabalho>\irs\Marshall G12.wav` |
| Bloco ajustado do IR + gráfico | `analises\marshall_g12.json` / `.png` |
| Curvas dos 23 CABs | `analises\g3_cabs.png` / `.csv` |
| Sweep de medição | `testes\sweep_44k1.wav` |
| TI CGT 8.5.0.LTS | `~/Downloads/ti-cgt-c6000_8.5.0.LTS` |
| Dumps (quando houver) | `<dumps>\` (sugerido) |

### Como recriar o ambiente (o scratchpad some entre sessões)

```
python -m venv <scratchpad>\venv
<venv>\Scripts\pip install numpy scipy matplotlib pefile capstone pillow pillow-heif
set SEC=<trabalho>\secoes_2.10
python make_probe_blobs.py probe_blobs                     (já existe no projeto)
python g3_wrap_for_dis6x.py %SEC% <scratchpad>\dis --dis    (disassembly, ~1 min)
python g3_map_effects.py %SEC% <scratchpad>\map.json --dis <scratchpad>\dis --md g3_mapa_efeitos_2.10.md
```

Scripts e para que servem:
- `g3_extract.py`: updater → seções;
- `ais_parse.py`: lê o stream AIS;
- `g3_wrap_for_dis6x.py`: ELF por seção + dis6x;
- `g3_map_effects.py`: mapa de efeitos e `.cinit`; `Mem.from_ais()`;
- `g3_cab_response.py`: curvas dos CABs;
- `g3_cab_fit.py`: IR → bloco de CAB;
- `g3_rebuild_image.py`: imagem modificada, com todas as checagens;
- `g3_measure.py`: medição por sweep.

### Próximos passos (em ordem)

1. ✅ **FEITO em 28/11** (ver acima: 4 dumps idênticos em `Dump\`, imagem em 0x25000 = recurso BIN). **Dump da flash** (instruções dadas em 28/11): CH341A **com 3,3 V**, pinça SOIC-8, pedal sem nenhuma alimentação, pino 1 = canto da bolinha (perto do R40). Só "Read ID" e "Read" (3 leituras: `g3_dump_1/2/3.bin`); **nunca** Erase/Write/Auto. ID esperado **[DE MEMÓRIA]**: 1C 30 14. Série **25** (SPI), não 24 (I²C). No software: SPI FLASH → EON → EN25Q80(A), 1 MB; detalhes dados em 28/11. **[VERIFICADO no pedal, 28/11]** Medido sem chip, na posição 25 do soquete: todos os pinos em ~3,3 V (GND 0 V), nenhum em 5 V. Liberado para o Read ID. Ligação por fios soldados em pontos ao lado do IC3 (fotos em `Pontos na placa/`): 1 laranja, 2 vermelho, 3 marrom, 4 preto, 5 amarelo, 6 verde, 7 azul, 8 roxo (continuidade com o chip conferida). Nas fotos, os conectores ocupam as 4 últimas posições de cada fileira do ZIF, do lado da USB (área "25xx"): roxo-azul-verde-amarelo numa fileira e laranja-vermelho-marrom-preto na outra, com 1 de frente para 8. **[HIPÓTESE pela foto]** É a ordem DIP correta. Confirmar por continuidade com o header lateral do CH341A (GND/3.3V/MOSI/CLK/MISO/CS) antes de ligar. **[VERIFICADO no pedal]** Na placa do pedal, o pino 3 (WP#) está ligado ao pino 4 (GND) de fábrica. **Risco:** em muitos CH341A, os pinos 3 e 7 do soquete vão direto ao VCC, e aí o fio marrom faria curto do 3,3 V com o GND. Decisão: tirar o fio marrom (pino 3) do soquete; ele não é necessário para leitura. WP# em nível baixo só importa para uma gravação futura (bits de proteção do status register).
- **[VERIFICADO, 28/11]** O CH341A aparece no Windows como `USB\VID_1A86&PID_5512` (modo programador), com erro código 28 (sem driver). Só o CH341SER (serial, PID 7523) está instalado. Falta o **CH341PAR** da WCH (oficial, wch.cn), usado pelo NeoProgrammer e pelo AsProgrammer. Para o flashrom, o caminho seria WinUSB via Zadig. Ligada ao pedal, a placa derrubava o CH341A da USB (carga do barramento de 3,3 V). Solução usada: levantar o pino 8 (VCC) da flash.
- **[VERIFICADO, 28/11] DUMP FEITO.** `<pasta de trabalho>\Dump\dump_g3_1..4.Bin`, 4 leituras separadas, todas com 1.048.576 bytes e SHA-256 `43c63e67fa1ab57276f2ca26e1fd3e3072cf0da2c79a03e03b8b2d8e8b3d2fea` (idênticas). Conteúdo:
  - `0x0`: magic AIS `TIPA` (carregador, conteúdo até `0x25000`);
  - `0x25000..0xF052C`: **idêntico byte a byte ao recurso BIN do updater 2.10** (SHA `1f6da8f8…39e3`). Então o updater grava a imagem crua em 0x25000;
  - depois da imagem, blocos de 4 KB com dados em `0xF0000`, `0xF4000..0xF6FFF` e `0xFB000..0xFFFFF`. **[HIPÓTESE]** Presets e configurações. A analisar.
  - Lembrete: o pino 8 da flash está levantado e precisa ser ressoldado antes de ligar o pedal.
- **[VERIFICADO no dump, 28/11] O modo de atualização mora no CARREGADOR (0x0..0x25000), não na imagem principal.** Estão no carregador as tasks `Task_VersionUpdateMIDI` e `Task_BootMain` (~`0x2BE7`), a versão "1.02" (~`0x34E9`) e as mensagens "Ready for version update!", "Now Writing", "Keep Connect To PC", "Complete!", "Please Restart", "Please Retry" e "VERSION UPDATE" (`0x34E9..0x3560`). Como o updater só regrava a partir de 0x25000, **uma imagem principal ruim deve ser recuperável pelo updater oficial** (pedal desligado, segurar ▼+▲ e conectar o USB). Isso responde o item "onde mora o modo de atualização". Além disso, o CH341A é recuperação garantida.
- **[VERIFICADO, 28/11] Dump depois do All Initialize** em `Dump Resetado\dump_g3_1..4.Bin`: 4 leituras idênticas, SHA-256 `9073b9b1d1ff908a2f45ff43d8238f7ed6b63c2c4c7dae2a98ed44d434b376ff`. Comparado com o dump original:
  - carregador (0x0..0x25000) e imagem (0x25000..0xF052C): **iguais**;
  - mudaram só os blocos `0xF6000..0xFFFFF` (33.657 bytes).
  - Mapa da área de dados:
    - `0xF0000..0xF052C`: fim da imagem;
    - `0xF052C..0xF3FFF`: vazio (FF);
    - `0xF4000..0xF5FFF`: **banco de presets de fábrica** (WAH BGN, TREM FD, …; registros a cada 0x5B = 91 bytes). Não muda com o reset. **[HIPÓTESE]** É a fonte do All Initialize, gravada pelo Preset Updater;
    - `0xF6000..0xFFFFF`: **patches de usuário**, em dois bancos que se alternam. Antes do reset o ativo era `0xFB000..`, depois passou a `0xF6000..0xFBFFF`. Cabeçalho `AA`×12 e depois zeros. Os nomes se repetem (ex.: "Tropicana" várias vezes). **[HIPÓTESE]** É um log de gravações (auto save) com troca de banco.
  - **Consequência para o projeto:** uma imagem modificada não pode passar de `0xF4000` sem invadir os presets de fábrica. O espaço máximo é 0xF4000 − 0x25000 = 847.872 bytes; a atual tem 832.812, então sobram **~15.060 bytes** (se o carregador/updater não limitarem antes).
  - Os patches antigos estão no dump original (`Dump\`, `0xFB000..0xFFFFF`) e podem ser restaurados com o CH341A, se necessário.
- **[VERIFICADO, 28/11] Rótulo do CAB 15 = "IR / MS / 1959"**. Implementado no `g3_rebuild_image.py` como `--rotulo-cab15`:
  - o texto em `0xC008C898` passa de "1959" para "IR" (só o CAB 15 usa esse texto);
  - os ponteiros do CAB 15 em `0xC00D488C` (tabela `0xC00D47D8`, seção 11 `.cinit`) mudam para `IR` `0xC008C898` / `MS` `0xC008C895` / `1959` `0xC008ADE3` (o "1959" do nome do amp "MS 1959" em `0xC008ADE0`). O "4x12" sai da 3ª linha.
  - O script confere os bytes antigos antes de escrever e lê o resultado de volta ("IR / MS / 1959").
  - A checagem pegou um endereço errado (`0xC008ADE6` em vez de `0xC008ADE3`): abortou sem gerar nada, e o endereço foi corrigido.
- **Nova imagem (não gravada):** `<saidas>\cab15_marshall_g12_IR\` = CAB 15 ← Marshall G12 + rótulo "IR / MS / 1959". 128 bytes alterados. BIN `9ffa3882…87df`, EXE `a36888ca…3017`. Também gerado ali o `flash_esperada_apos_update.bin` (= dump resetado com a imagem nova em 0x25000; SHA `2d8a4233…1f80`), para conferir por dump depois da gravação (sem contar os patches, que podem mudar).
- **[VERIFICADO no pedal, 28/11] PRIMEIRA GRAVAÇÃO FEITA:** o updater modificado (`cab15_marshall_g12_IR`, EXE `a36888ca…3017`) gravou pela USB sem erro. Ainda falta confirmar: boot normal, rótulo "IR / MS / 1959" no CAB 15, som do CAB 15 e (opcional) um dump para comparar com `flash_esperada_apos_update.bin`. **Conclusão provisória: o updater e o carregador aceitam a imagem modificada sem checagem que a bloqueie.**
- **[VERIFICADO, 28/11] Gravação confirmada por dump.** O display mostrou "IR / MS / 1959". Dump pós-update (2 leituras idênticas, SHA `4795eea4ac12cb3e634e2ada70a0ac4bf220d20c97229b2c56d9c409aade58a0`) em `Zoom G3\Dump IR MS 1959\` e com cópia em `<dumps>\` (junto com `Dump\` e `Dump Resetado\`). Comparação:
  - carregador = original;
  - imagem `0x25000..0xF052C` = **exatamente a esperada** (byte a byte);
  - presets de fábrica sem mudança;
  - só 250 bytes diferentes, em `0xF70A7..0xF7267`, na área de patches de usuário (provavelmente o auto save de um patch editado durante o teste).
  - **Primeira modificação de firmware da G3 gravada e verificada.** Pendente: avaliar o som do CAB 15 (IR Marshall G12).
- **28/11: faz sentido um efeito "CabIR" (FIR de verdade)?** Avaliação: só vale depois de um A/B de ouvido (CAB 15 × IR completo na DAW com CAB OFF). Limites estimados para o CabIR: cerca de 15 KB livres na flash e IR de 256 a 512 pontos (6 a 12 ms); melhor trocar um efeito existente pouco usado do que criar um ID novo. Para o teste, foram separados 29 IRs em `irs\`, entre eles um bem característico.
- **[VERIFICADO, 28/11] Levantamento dos 29 IRs** (novo `g3_ir_survey.py`; resultados em `analises/irs_survey.csv`, `irs_top.png` e `irs_cab_ruim.png`):
  - IRs de microfone próximo (sm57, nt2, 4x12/2x12): o CAB segue bem a curva suavizada. O que se perde é ondulação fina de ~1,5 a 2,5 dB RMS (vales de 4 a 11 dB). A cauda depois de 12 ms fica abaixo de 1,5%, então um FIR de 512 pontos capturaria tudo. **Esse é o ganho real que um CabIR daria.**
  - IRs de sala (JCM900 *-rm) e de mola (Fender Twin Spring): têm muito detalhe (3,7 a 4,7 dB) e **cauda longa (25 a 70% da energia depois de 12 ms)**. Nem o CAB nem um CabIR de 512 pontos reproduzem isso; seria preciso um FIR de milhares de pontos, fora do orçamento.
  - O "erro_cab" alto de alguns (Mesa MarkIIC 6,3 dB, Matchless 4,8 dB) vem do corte extremo acima de 10 kHz (−50 a −100 dB). Na faixa audível o ajuste é bom. É limitação da métrica, não do CAB.
  - Leitura: `soundfile` lê os 4 WAV de 24 bits que o `scipy` recusava. A cauda é medida a partir do início do som (-40 dB do pico).
- **28/11: imagem para o A/B do CabIR (não gravada).** CAB 14 ← `Orange 4x12 V30 shure57 cn.wav` (escolhido por ter o maior detalhe fino entre os IRs curtos; ajuste em `analises/orange_v30.json`/`.png`, erro RMS 1,33 dB) + CAB 15 ← Marshall G12 como antes.
  - Rótulo do CAB 14 = **"IR / OR / 4x12"**. "V30" não existe no firmware e não há espaço livre para criá-lo. "OR" é o fim de "FOR" (`0xC008C8D0`, texto de interface "HOLD FOR HOME"), "IR" é o texto criado para o CAB 15 e "4x12" o original.
  - `g3_rebuild_image.py` ganhou `--rotulo N=L1/L2/L3`: só troca ponteiros para textos que já existem na seção 9 (aceita sufixo), confere os bytes antigos e relê os rótulos de **todos** os CABs (os não pedidos têm de ficar iguais).
  - Saída: `<saidas>\cab15_marshall_cab14_orange\` (BIN `c100f94d…1e7e`, EXE `1630f551…565a`, 275 bytes alterados no total). Em relação à imagem já gravada, mudam só 147 bytes (bloco e ponteiros do CAB 14). `flash_esperada_apos_update.bin` foi montada sobre o dump "IR MS 1959".
  - A/B proposto: A = amp com CAB 14 (IR aproximado no pedal); B = amp com CAB 22 (OFF) e o mesmo `.wav` num convolver da DAW (G3 como interface USB). Se não houver diferença clara, o CabIR não compensa.
- **[Teste no pedal, 28/11] A/B G3 × GP-5** (G3 com CAB × G3 com CAB OFF → GP-5 com o mesmo IR): **Marshall G12 (CAB 15) "semelhante, pouca diferença"**; **Orange (CAB 14) "muita diferença"**. Os dois ajustes têm qualidade parecida no papel (erro RMS 1,58 e 1,33 dB; gráficos `analises/marshall_g12.png` e `orange_v30.png`), então a diferença grande no Orange **não se explica pelo erro do ajuste**. A conferir: se a imagem com o Orange foi gravada (display "IR / OR / 4x12"), se o GP-5 carregou o arquivo certo (há 6 IRs "Orange"), o nível e os cortes do bloco de IR do GP-5, e uma medição objetiva com `g3_measure.py` (CAB 14 × CAB 22).
- **[VERIFICADO, 28/11] Perdas por faixa, IR × CAB** (`analises/perdas_marshall_orange.png`; nível igualado em 200 Hz..3 kHz). Nenhuma faixa é perdida na média: o desvio médio fica entre −0,2 e +0,5 dB de 80 Hz a 10 kHz nos dois. Fica de fora só o **detalhe fino** (RMS contra 1/48 de oitava):
  - Marshall: graves 0,6 · médio-graves 1,5 · médios 1,9 · médio-agudos 2,8 · agudos 4,0 · ar 4,9 dB. O detalhe perdido está sobretudo **acima de 5 kHz**.
  - Orange: graves 0,5 · médio-graves 2,5 · médios 2,5 · médio-agudos 3,3 · agudos 3,2 · ar 3,8 dB. O detalhe perdido é **maior nos médios**: vales estreitos e fundos (~8 a 10 dB) por volta de 550 Hz, 1 kHz e 1,3 a 1,4 kHz, que o CAB alisa. Abaixo de 40 Hz o IR fica plano em ~−16 dB e o CAB continua caindo (pouco relevante).
  - **[HIPÓTESE]** Isso ajuda a explicar o A/B: vales nos médios mudam o caráter de forma bem audível, enquanto detalhe acima de 5 kHz (Marshall) é mascarado pelo amp. Não descarta os problemas de montagem do teste.
- **[VERIFICADO nos docs do repo `ZoomMultistompZDL`, commit `e91fd48`, 28/11] NAM e CabIR na MultiStomp** (caso da MS-50G):
  - O repo tem um **NAM Loader** (beta): captura `.nam` → efeito `.ZDL` instalado pelo Zoom Effect Manager, sem update de firmware. Aceita **só o formato "A2 Lite" (WaveNet de 3 canais, 1.871 pesos)**; redes maiores e LSTM são recusadas. Roda a 44,1 kHz.
  - Custo declarado: NAM 194 (Full), 181 (Eco), 152 (Eco+), num orçamento de ~228. **O NAM ocupa quase o pedal inteiro.** O CabIR deles custa **10**.
  - Compatibilidade (README): MS-70CDR 2.10 é a base; **MS-50G fw 3.10: NAM e CabIR confirmados por um usuário, ainda experimental**; modelos "+" (MS-50G+ etc.) não são suportados (formato ZD2) e para eles existe o `nam2zoom`; **G3 original: mesma família de DSP, mas não suportada nem testada.**
  - **Interessa ao CabIR da G3:** o CabIR deles usa **32 taps de FIR + 6 biquads ajustados** (híbrido), não um FIR longo, e custa só 10. É um modelo de projeto a estudar (o FIR curto pega o começo do IR e os biquads a curva). Os docs ficam em `docs/NAM-IR-DSP-AUDIT-2026-10-06.md`, `SLO-IR-PROTOTYPE.md` e `EXTERNAL-CABINET-IR-NOTES.md`.
- **28/11: decisão: CabIR fica para depois.** Questão nova: substituir um efeito da G3 por um NAM convertido. Avaliação:
  - É possível em tese; o kernel NAM A2 Lite para C674x do repo MultiStomp é MIT e reaproveitável (`src/hardware_probes/namlite`, gerador em `tools/`). Na prática é muito difícil na G3.
  - **Espaço:** o código com os pesos tem ~42 KB e o estado ~110 KB de RAM por instância. A flash tem só ~15 KB livres antes dos presets (`0xF4000`), então seria preciso tirar código de outro efeito do mesmo tamanho ou maior. O estado iria para a SDRAM (tamanho livre ainda não medido).
  - **DSP:** na MS-70CDR o NAM gasta ~102 M ciclos/s (emulado) e 177 a 194 de 228 do orçamento. O orçamento da G3 ainda não foi medido e os amps já custam 73,56/89,43 nas unidades dela. **[HIPÓTESE]** Um patch com NAM teria pouco ou nada além dele.
  - **Interface de efeito da G3 desconhecida:** as mesmas etapas 1 a 3 do CabIR (interface, orçamento, teste "vazio" com passagem direta) são pré-requisito.
  - Um `.nam` por imagem: cada captura exige recompilar e regravar o firmware.
  - Sugestão: se o objetivo é tocar com NAM, a MS-50G original já tem o loader pronto. Na G3, o primeiro passo útil para qualquer caminho de código (NAM ou CabIR) é o **teste vazio**: trocar a rotina de um efeito por uma de passagem direta e medir a folga de DSP.
- **[VERIFICADO por simulação, 28/11] CAB original × IR convertido em CAB × CabIR** (novo `g3_cabir_sim.py`; gráficos `analises/cabir_simulacao.png` e `analises/comparativo_cab_original_cab_ir_cabir.png`). Erro RMS contra o IR completo, 80 Hz–10 kHz:
  - Marshall G12: CAB 15 original 4,8 dB · IR convertido em CAB 2,2 · FIR 128 pontos 1,8 · FIR 256 1,1 · **FIR 1024 0,2 dB**.
  - Orange V30: CAB 14 original 6,7 dB · IR convertido em CAB 2,5 · FIR 128 2,4 · FIR 256 1,3 · **FIR 1024 0,1 dB**.
  - Os CABs originais da Zoom têm muito mais agudo que os dois IRs: +10 a +15 dB entre 5 e 10 kHz (o CAB 14 MS CRUNCH, 15,1 dB RMS nos agudos). **Se o A/B do Orange foi feito sem a imagem nova gravada (CAB 14 ainda MS CRUNCH), isso sozinho explica "muita diferença".** Falta confirmar como o A/B foi feito.
  - O FIR de 256 pontos já reproduz os vales estreitos dos médios do Orange (~550 Hz, 1 kHz, 1,4 kHz); o de 128 ainda não. Abaixo de 256 pontos, o FIR perde graves (abaixo de ~200 Hz).
  - Híbrido (FIR curto de 32 pontos + os 6 biquads já ajustados): testado com corte simples e com mínimos quadrados sobre biquads fixos. **Não melhorou** (Orange piorou: 3,4 a 4,0 dB). Exigiria ajuste conjunto. Retirado da simulação.
- **28/11: PLANO DE TESTE DO CABIR** (IRs Marshall G12 e Orange V30). Cada fase só começa se a anterior passar.
  - **F0 Preparação:** listar candidatos a "cobaia" (efeito pouco usado, depois do amp, custo moderado e código grande o bastante) e escolher um. Base de recuperação: updater original, dumps e CH341A com fios.
  - **F1 Interface (sem pedal):** disassemblar o init (`p20`) e a rotina de áudio (`p24`) da cobaia e do ZNR. Comparar com a ABI documentada da MultiStomp (`docs/STATE-ABI-PROGRESS.md`, `EDIT-HANDLER-ABI.md`, `SAFE-DSP-RULES.md`; ali são blocos de 8 amostras L/R em float). Levantar: argumentos, tamanho do bloco, formato, onde fica o estado, como chegam os parâmetros e o custo declarado (+0x20 do descritor).
  - **F2 Teste vazio (gravação no pedal):** rotina que só passa o som; nome "CabIR" no display. Passa se: dá boot, o efeito aparece, o som passa igual, o bypass funciona e não há ruído. É também o primeiro teste real da recuperação por update mode se travar.
  - **F3 Prova de processamento:** a mesma rotina com um parâmetro de nível (−12 a 0 dB). Prova que o nosso código mexe no áudio e que os parâmetros chegam.
  - **F4 Folga de DSP:** versões com carga sintética crescente (ou direto o FIR 256), patches cada vez mais pesados, anotando onde aparece estalo ou recusa. Define se dá 1024 ou só 256 pontos.
  - **F5 CabIR 256 pontos:** parâmetros IR (1 = Marshall, 2 = Orange) e Level. Coeficientes em float (2 × 1 KB).
  - **F6 CabIR 1024 pontos:** só se a F4 mostrar folga (2 × 4 KB, ou 16 bits).
  - **F7 Validação:** (a) `g3_measure.py` mede CabIR × IR (meta: < 0,5 dB RMS de 80 Hz a 10 kHz; simulação dá 0,1 a 0,2 com 1024 e 1,1 a 1,3 com 256); (b) A/B às cegas contra o GP-5 com o mesmo IR e nível igualado; (c) contra o IR convertido em CAB (CAB 14/15).
  - Pendência antes: confirmar se a imagem com o Orange no CAB 14 estava gravada no primeiro A/B.
- **[VERIFICADO no mapa, 28/11] F0 do CabIR: candidatos a cobaia.**
  - Critérios: rotina de áudio **exclusiva** (não compartilhada) e fora dos stubs `0xC0064380..0xC0064600`. A troca é feita **só nos ponteiros do descritor** (p20/p24) da cobaia, então o código compartilhado nunca é tocado. O espaço da rotina antiga pode ser reaproveitado.
  - Tamanho = distância até a próxima entrada de função conhecida, **[HIPÓTESE]**: é o limite superior, porque pode haver funções sem descritor no meio.
  - Ranking:
    - HD Reverb (ID 105): áudio em **L2** `0x1180F7C0`, ~10,6 KB; custo 36,51; init exclusivo.
    - M-Filter (0): SDRAM, ~9,0 KB; custo 21,96.
    - Z-Organ (2): SDRAM, ~6,6 KB; custo 23,28.
    - FilterDly (5): ~5,7 KB.
    - Cry (36): ~5,1 KB.
    - StereoDly (7): ~5,0 KB.
    - Bomber (9): ~4,2 KB.
    - Dly+Rev (18): ~3,3 KB; custo 36,78.
    - PhaseDly (4): áudio em **L2** `0x1180EDA0`, ~2,6 KB; custo 22,49.
  - Excluídos: as rotinas compartilhadas (drives, amps, reverbs Hall/Room/…, chorus etc.) e os stubs (BitCrush, Comp, Flanger, Phaser, TapeEcho, VintageCE).
  - **[HIPÓTESE]** Na L2 (RAM interna) o FIR roda mais rápido que na SDRAM. Os ~10 KB do HD Reverb comportariam o código e 2 IRs de 1024 pontos em float (8 KB), tudo na L2.
- **28/11: proposta: sacrificar dois efeitos, Bomber (ID 9) e Z-Organ (ID 2)**, para não perder o HD Reverb. Avaliação:
  - Espaço (limite superior): Z-Organ áudio ~6,6 KB (`0xC001DEE0`) + init ~2,3 KB; Bomber áudio ~4,2 KB (`0xC002CB40`) + init ~1,6 KB. Total ~14,7 KB, **em blocos separados**, todos na SDRAM. Cabe o código (~1 a 2 KB) e 2 IRs de 1024 pontos em float (8 KB), ou até 3.
  - Nenhum efeito pode ser "apagado" da lista (IDs, ordem da UI e patches salvos). Os dois continuam existindo, mas **os dois descritores apontam para o código novo**. Desenho proposto: Z-Organ → "CabIR" e Bomber → "CabIR 2", mesmo código, cada um com seu IR (ou parâmetro IR nos dois).
  - Ponto aberto: o código e os IRs ficariam na **SDRAM** (memória externa), não na L2. A velocidade depende do cache (L1D de 32 KB **[DE MEMÓRIA]**; um IR de 4 KB deve caber). Isso é medido na F4. Se não der, o plano B é o HD Reverb (L2).
  - O custo declarado (Bomber 20,51 / Z-Organ 23,28) pode ser reescrito no descritor (+0x20) com o valor medido.
  - Patches (inclusive de fábrica) que usam Bomber ou Z-Organ passariam a soar como CabIR.
- **[VERIFICADO, 28/11] Formato do patch na flash (parcial).** Registro de 91 bytes que **termina** no nome (10 bytes + NUL). Os 6 slots de efeito têm 12 bytes cada e começam em `nome − 0x51`. O byte em `nome − 0x50 + 12·k` vale **ID×2 + liga** (bit 0 = ligado). THRU (107) = `0xD6` nos slots vazios.
  - Conferido em presets de fábrica:
    - WAH BGN = PedalCry(off), BGN DRIVE, ZNR, StereoCho, StereoDly, HD Reverb;
    - TREM FD = Booster(off), Tremolo, FD COMBO, TapeEcho;
    - DZ Bend = NoiseGate, PDL MnPit, DZ DRIVE, EarlyRef.
  - Os 60 registros de fábrica e 143 de usuário decodificam com IDs válidos. Os outros 11 bytes do slot (parâmetros) e os 9 bytes antes do nome ainda não foram decodificados.
  - **Uso nos patches:**
    - **HD Reverb** aparece em 6 patches de usuário (dump original) e em 3 de fábrica;
    - **Bomber e Z-Organ: em nenhum patch**, nem de fábrica nem de usuário.
    - **Isso confirma a escolha: as cobaias são Bomber + Z-Organ.**
- **28/11: FASE 1 DO CABIR (interface de efeito), cobaias Z-Organ (ID 2) + Bomber (ID 9).** Disassembly recriado no scratchpad (`g3_wrap_for_dis6x.py --data 9,11 --dis`, `C6000_CGT` = CGT em Downloads).
  - **[VERIFICADO] Despachante de áudio** `0x11812720` (L2):
    - percorre os slots 0..5 da tabela `0xC00C9328[6]`, que guarda o p24 por slot;
    - pula os que têm o marcador vazio `0x11812C60`;
    - para cada um, grava o slot em `DP+0x2DC` (`*+B14[183]`, palavra) e chama o p24 **sem argumentos**.
    - Antes dele, `0x11812840` copia 8 amostras (`SPLOOP` com ILC=7). **Bloco de 8 amostras por chamada** (igual à MultiStomp).
  - **[VERIFICADO pelo p24 do THRU, `0xC0062B60`] Buffers de áudio:** processamento **no próprio lugar**, em float, `0x11F00140` (L, 8 amostras) e `0x11F00160` (R, 8 amostras), na L1D SRAM. O THRU aplica um ganho `coef[0]+coef[1]` nos dois e copia `0x11F00620` para um registrador apontado por `0x11F00640` (**[HIPÓTESE]** saída ou monitor). O ZNR também usa `0x11F00260`. O Z-Organ lê `0x11F00140`.
  - **[VERIFICADO no .cinit] Memória por slot:**
    - coef `0xC00C87F0[slot]` → `0x11F01C90 + slot·0x5E8` (**840 B**, L1D SRAM);
    - estado `0xC00C8808[slot]` → `0x11F01FD8 + slot·0x5E8` (**672 B**, L1D SRAM);
    - trabalho `0xC00C8820 + slot·12` = {início, fim, tamanho}: `0xC0126100 + slot·0x6BAA8` (**441.000 B ≈ 431 KB por slot, SDRAM**).
    - A tabela de p24 começa toda em `0xC0063740`. A inicialização `0xC005C720` zera coef (0x348) e estado (0x2A0) de cada slot.
  - **[VERIFICADO] Instalação de efeito no slot** `0xC005C7A0(slot)`:
    - ID = `0xC00C3724 + slot·44` (estrutura de 44 B por slot; os valores dos parâmetros vêm depois, como no ZNR);
    - entrada = `0xC00C5C40[ID]` (aponta para o registro OnOff que precede o descritor);
    - p24 = entrada + 0x40 (= descritor + 0x18), gravado em `0xC00C9328[slot]`.
    - Auxiliares: `0xC005C6C0`/`C6F0` põem THRU, `0xC005C708` põe vazio, `0xC005C7EC` zera o estado.
  - **[VERIFICADO] Contrato do init (p20)**, igual nos três (Z-Organ `0xC0048D50`, Bomber `0xC003B848`, ZNR): A4 = slot; `memcpy(coef[slot], padrões, N)` (Z-Organ 0x120 B de `0xC00C6F48`; Bomber 0x84 B de `0xC00C81E4`); `memset` no estado; chama cada handler de parâmetro com A4 = slot. Descritores: Z-Organ `0xC008ED30` (OnOff handler `0xC0048A24`), Bomber `0xC008C9A0` (OnOff `0xC003B368`). O formato é igual ao do ZNR (+0x14 p20, +0x18 p24, +0x20 custo float; +0x10/+0x1C/+0x24 = 0).
  - **[VERIFICADO] Espaço de código realmente livre** (até o primeiro endereço chamado de fora). A estimativa anterior (~14,7 KB) estava errada, porque havia funções de outros efeitos no meio:
    - **Z-Organ áudio `0xC001DEE0..0xC001ECE0` = 3.584 B**; de `0xC001ECE0` em diante há funções usadas pelo init da família Chorus (`0xC001F9xx`);
    - **Bomber áudio `0xC002CB40..0xC002D3B8` = 2.168 B**; `0xC002D3B8` é chamado de `0xC004A544`;
    - inits pequenos (144 e 176 B);
    - handlers de parâmetro do Z-Organ (`0xC00489C0..0xC0048D2C`) e do Bomber (`0xC003B3C4..0xC003B824`) ainda não conferidos quanto a uso externo.
    - **Total seguro ≈ 5,7 KB.**
  - **Consequências para o desenho:**
    - (1) o histórico do FIR vai na memória de trabalho (SDRAM, 431 KB, sobra muito);
    - (2) os IRs **não** cabem em float de 1024 (8 KB). Opções: 2 × 1024 em int16 (4 KB) + código (~1,5 KB) = cabe justo; ou 2 × 256 em float (2 KB); ou uma seção AIS nova (mais trabalho);
    - (3) para velocidade, um IR de 256 em float (1 KB) caberia no coef+estado da L1D (1.512 B por slot) se copiado no init;
    - (4) processar só L e copiar para R reduz o custo pela metade, se L = R depois do amp (verificar na F2).
- **28/11: FASE 2 DO CABIR (teste vazio), imagem gerada, NÃO gravada.** `cabir/f2_vazio.json` + `g3_rebuild_image.py --alteracoes` (opção nova: lista {addr, antes, depois, desc}; confere "antes" byte a byte e recusa sobreposição).
  - p24 do Z-Organ (`0xC001DEE0`) trocado por um **pacote de 32 B inteiro**: `BNOP B3,5` + 7 NOPs, sem cabeçalho compacto. Conferido com o dis6x na imagem gerada: o pacote seguinte (código antigo, agora inalcançável) continua intacto. O áudio passa sem alteração, porque o processamento é feito no lugar.
  - Nome do ID 2: "Z-Organ" → **"CabIR"**.
  - Inalterados: init, handlers e OnOff do Z-Organ (o init continua escrevendo nos coef/estado do slot, sem efeito) e o custo declarado (23,28).
  - A imagem inclui também CAB 15 Marshall e CAB 14 Orange com os rótulos. Saída: `<saidas>\cabir_f2_vazio\` (+ `flash_esperada_apos_update.bin`).
  - **Critérios de aprovação da F2:** boot normal; "CabIR" na lista de efeitos; o som passa igual (comparar CabIR ligado × desligado); sem ruído nem estalo; bypass ok; o pedal sobrevive a desligar e religar com um patch salvo com o CabIR.
- **[VERIFICADO no pedal, 28/11] F2 APROVADA:** imagem `cabir_f2_vazio` gravada; "CabIR" aparece no lugar do Z-Organ e o som passa igual. Faltam as respostas sobre ruído e sobre um patch salvo sobreviver a religar o pedal. **Primeira troca de código no DSP funcionando.**
- **[VERIFICADO, 28/11] Mais contrato:** DP (B14) = `0xC00D7AFC` (setado em `0xC00622FC`), então o slot atual fica em **`0xC00D7DD8`**. Valores crus dos knobs em **`0xC00C3728 + slot·44 + 4·k`** (k = ordem do knob; a estrutura de 44 B começa em `0xC00C3720`: +0 liga, +4 ID). O handler do Level do Z-Organ (`0xC0048D2C`) lê `0xC00C373C + slot·44` e chama a rotina comum `0xC0059BA4(slot, valor)` (suaviza em coef+8).
- **28/11: FASE 3 (imagem gerada, NÃO gravada).** Novo `cabir/build_cabir.py`:
  - compila um `.c` com o cl6x (`-mv6740 --abi=eabi -O2`, dados e const far) e liga a `.text` em `0xC001DEE0` (limite `0xC001ECE0`);
  - **recusa qualquer outra seção** (o código tem de ser autossuficiente) e completa o pacote de 32 B com NOPs;
  - gera o json para `--alteracoes` (código + nome "CabIR"; troca o ponteiro p24 do descritor `0xC008ED48` só se a entrada não for `0xC001DEE0`).
  - `cabir/cabir_f3.c`: **Level** = ganho Level/100, sem suavização; **Upper ≥ 50** = modo de teste que toca (L−R)·4 nos dois lados (silêncio = L e R iguais). Compilado: 448 B; disassembly conferido (endereços, sem chamadas; o compilador inseriu teste de sobreposição de ponteiros e um DINT no laço).
  - Saída: `<saidas>\cabir_f3_level\` (BIN `bc787b95…`, EXE `09ac39e0…`, 711 bytes alterados no total).
- **[VERIFICADO no pedal, 28/11] F3 APROVADA:**
  - Level controla o volume; os outros knobs não fazem nada;
  - **Upper ≥ 50 (L−R) = mudo**, ou seja, **depois do amp L = R** (o teste com efeito estéreo antes não foi feito);
  - reinicia e salva normalmente; sem estalos.
  - Decisão: o CabIR processa **mono** ((L+R)/2 → FIR → L e R) por padrão e deve ficar logo depois do amp, antes de efeitos estéreo.
  - **[VERIFICADO no disassembly]** Os handlers herdados do Z-Organ só escrevem nos coeficientes (`0xC00C87F0`), nunca no estado. O init zera os primeiros 0xCC B do estado a cada carga, então o estado fica livre para o CabIR.
- **28/11: FASE 4 (imagem gerada, NÃO gravada).**
  - `cabir/make_ir_header.py`: IR → tabela int16 (Marshall 1024 pontos, ganho 200 Hz–3 kHz = 0 dB, erro de quantização −78,7 dB) em `cabir/ir_marshall.h`, seção `.cabir_ir`.
  - `cabir/cabir_f4.c`:
    - FIR com histórico circular **duplicado** na memória de trabalho (SDRAM): h[1024] | histL[2048] | histR[2048] = 20 KB;
    - na primeira chamada depois da carga (estado[0] ≠ `0xCAB1F404`), converte o IR para float e zera o histórico;
    - knobs: **Lower = tamanho** (0 = sem FIR; 1–20 = 64; 21–40 = 128; 41–60 = 256; 61–80 = 512, padrão; 81–100 = 1024), **Upper ≥ 50 = mono** (padrão 70) / < 50 = estéreo (custo dobrado), **Level** = ganho.
  - Compilação: laço do FIR com 8 acumuladores, **ii = 6 a cada 8 pontos (~0,75 ciclo/ponto)**; conversão e zeragem com ii = 2. Total 3.360 B (.text 1.312 + IR 2.048) de 3.584; entrada `0xC001E084`, então **o ponteiro p24 do descritor (`0xC008ED48`) foi trocado**.
  - `build_cabir.py` agora aceita `.cabir_ir`, recusa NOBITS, fixa `.text` em `0xC001DEE0` e o temporário pode ir para `CABIR_TMP`.
  - A lógica do anel foi validada num modelo Python idêntico contra `np.convolve`: erro máximo 3,6e-7 em 64, 256 e 1024 pontos.
  - Estimativa (não medida): ~6,6 mil ciclos por bloco em mono com 1024 pontos, sem contar a espera da SDRAM.
  - **O custo declarado continua 23,28**, então o pedal pode aceitar cadeias que o DSP não aguenta: é justamente o que a F4 mede.
  - Saída: `<saidas>\cabir_f4_fir\` (BIN `2a7f62e2…`, EXE `2d4dd7cc…`).
- **[VERIFICADO no pedal, 28/11] F4, primeira rodada** (cadeia ZNR → T Scream → MS 1959 → HD Reverb + CabIR; custos declarados 12,57 + 28,58 + 89,43 + 36,51 + 23,28 = 190,37):
  - **mono: limpo em todos os tamanhos, inclusive 1024**;
  - **estéreo: limpo até 256 e picota em ≥ 512.**
  - **[HIPÓTESE]** O estéreo com 512 (2 × 512 = mesmo número de multiplicações que mono 1024) falha e o mono 1024 não. O custo do estéreo não é só aritmético: provavelmente a espera da SDRAM/cache com dois históricos. O mono 1024 deve estar perto do limite nessa cadeia.
  - Próximo: cadeia mais pesada para achar o limite do mono 1024 e o orçamento de admissão do pedal.
- **[VERIFICADO no pedal, 28/11] F4 CONCLUÍDA: orçamento de admissão e folga.** Quando passa do orçamento, **o pedal não mostra erro: põe o efeito em THRU (bypass)**.
  - Cadeia A: HPS (17,46) → MS 1959 (89,43) → CabIR (23,28) → PitchSHFT (16,93) → HD Reverb (36,51) = **183,61 aceita**; + Cho+Rev (38,63) = 222,24 → Cho+Rev em THRU.
  - Cadeia B: Comp+OD (35,46) → MS 1959 → CabIR → Cho+Rev = **186,80 aceita**; + Dly+Rev = 223,58 → THRU; HD Reverb (seria 223,31) → THRU.
  - Rodada anterior: 190,37 aceita.
  - **Orçamento de admissão entre 190,37 e 222,24** (provavelmente ~200, **[HIPÓTESE]**).
  - **CabIR mono 1024: limpo em todas as cadeias aceitas**, inclusive com dois pitch shifters e HD Reverb. Estéreo: limpo até 256, picota em 512, inaudível em 1024 (igual antes).
  - Conclusão: **o CabIR final é mono com 1024 pontos**; o modo estéreo sai (ou fica limitado a 256). O custo declarado de 23,28 se mostrou suficiente nas cadeias testadas. A F5 (256 pontos) fica dispensada; segue direto para a versão final (F6).
- **28/11: FASE 6, CabIR FINAL (imagem gerada, NÃO gravada).** Decisões:
  - knobs **IR** (Marshall/Orange), **Mode** (mono 1024 / estéreo 256), **HPF**, **LPF** e **Level**; sem Mix;
  - sacrificar também o **M-Filter** (ID 0; usado só nos presets de fábrica B6 Fast Filt, F9 DreamScape e J6 FilterCLN; pesquisa web: filtro de envelope estilo Mu-Tron III, usado em funk/jam: Garcia, Zappa, "Higher Ground").
  - **Posições dos presets [VERIFICADO]:** o banco de fábrica na flash (`0xF4450`, passo 0x5B) vai de A0 a F9. G0..J9 ficam num bloco de 40 registros **dentro da imagem** (flash ~`0xA1968`; G0 FD COMBO … J6 FilterCLN … J9 DreamSeq). Conferido com o print do Edit&Share no guia da Zoom (D4 IndieDrive, G8 CAR DRIVE, H0 TONE CITY).
  - **[VERIFICADO] Correção dos espaços livres.** Agora a verificação inclui leitura de dados (pares MVK/MVKH) e ponteiros de 32 bits em dados, além das chamadas diretas:
    - **Bomber:** `0xC002D380..0xC002D3B8` é uma tabela lida pela função vizinha (`0xC002D3CC..`). **Limite seguro `0xC002D380`** (2.112 B). O IR Orange (até `0xC002D340`) não encosta nela.
    - **M-Filter:** de `0xC0020760` em diante há funções chamadas pela tabela de ponteiros `0xC0098E18` (lida em `0xC00213B8`). **Limite seguro `0xC001FA60..0xC0020760` = 3.328 B** (a estimativa anterior de 6.264 B estava errada).
    - **Z-Organ:** nenhuma referência de dados de fora.
    - As tabelas de salto da seção 14 (`0xC00D7A6C`, `0xC00D7AEC`) são usadas só pelos próprios M-Filter/Bomber.
  - **Distribuição:**
    - Z-Organ: código 1.568 B + filtros 240 B (`.cabir_ir` em `0xC001E500`);
    - M-Filter: IR Marshall 2.048 B (`0xC001FA60`);
    - Bomber: IR Orange 2.048 B (`0xC002CB40`).
    - Os p24 do M-Filter e do Bomber apontam para `cabir_vazio` (`0xC001DEE0`, só `BNOP B3,5`), nomes "Vazio2" e "Vazio".
  - `cabir/cabir_f6.c`:
    - estado em struct (mag `0xCAB1F606`, pos, ir, modo, ganho suave, 8 estados de filtro);
    - IR convertido quando carrega ou muda o knob IR; histórico zerado quando muda o Mode;
    - mono 1024 / estéreo 256;
    - HPF 0 = desligado, 1..10 = 40..315 Hz; LPF 10 = desligado, 0..9 = 3..12 kHz (biquads RBJ Q 0,707 DF2T, tabelas de `cabir/make_filtros.py`);
    - Level suavizado (~11 ms).
  - `cabir/f6_knobs.json`: registros renomeados (Upper→IR, Lower→Mode, máximo 1, padrão 0, `+0x0E` = 0 como nos knobs liga/desliga originais; Dry→"---"; padrões HPF 0 e LPF 10).
  - Validações: filtros contra `scipy.lfilter` (erro < 1e-12; −3 dB no corte; polos < 1); disassembly com as constantes conferidas.
  - `build_cabir.py` agora usa `--ir REGIAO=header` (regiões `bomber` e `mfilter` com limites seguros) e `--vazio`.
  - Saída: `<saidas>\cabir_f6_final\` (BIN `96cf56e4…`, EXE `8ae09196…`, 6.063 bytes alterados, inclui CAB 14/15).
- **28/11: investigação das imagens do display. Resultado: nenhuma imagem por efeito encontrada no firmware do DSP.**
  - **[VERIFICADO]** As únicas tabelas longas de ponteiros são: entradas por ID (`0xC00C5C40`, 117), ordem da UI (`0xC00D3870`, 117, também aponta para os registros OnOff), nomes de CAB (`0xC00D47D8`) e uma tabela de 319 ponteiros de código na seção 14 (`0xC00D7600`). Nenhuma aponta para blocos de imagem.
  - **[VERIFICADO]** O campo +0x0C do descritor **não é ponteiro**: vale `0x00010000` (flag u16 = 1 em +0x0E) em 101 efeitos e 0 em 15 (M-Filter, Cho+Dly, Air, Chorus, Dly+Rev, DynaFLNGR, Step, StereoCho, Vibrato, FLG+VCho, Cho+Rev, Comp+AWah, Comp+OD, Comp+Phsr, PedalVx). **[HIPÓTESE]** Flag de efeito mono (os 15 são em boa parte estéreo ou modulação).
  - Nenhum glifo de fonte comum (5x7/8x8, colunas ou linhas) foi encontrado nas seções. Das strings, só `Semaphore_LCDUpdate` (`0xC006A965`).
  - **[HIPÓTESE]** O DSP manda texto para o display (nome do efeito, dos knobs e valores), e a renderização e as fontes ficam no controlador do display ou noutro chip. Isso combina com a troca de nome ("CabIR") ter aparecido. Pendente: ver o que a tela mostra ao selecionar o CabIR.
- **[Teste no pedal, 28/11] F6 gravada:**
  - "IR 0 não funciona" e depois "**o botão liga/desliga não funciona nesse efeito**". A imagem confere byte a byte (Marshall em `0xC001FA60`), e o caminho IR = 0 no disassembly chama `carrega_ir(h, 0xC001FA60, 7,63e-6)` corretamente. O problema real era o **bypass**.
  - Decisões: **só mono** (sai o Mode) e **remover o knob "---"**.
- **[VERIFICADO, 28/11] Como funciona o liga/desliga na G3** (OnOff handler do Z-Organ `0xC0048A24` → rotinas genéricas):
  - **desligar:** `0xC0059C10` (coef[0] → 0, chama `0xC005EA34` antes), `0xC0059C44` (coef[1] → 1), `0xC0059B70` (coef[3] → 0);
  - **ligar:** `0xC0059C70` (coef[1] → 0), `0xC0059BE8` (coef[0] → 1) e agenda `0xC005E9F8(0xC0059B40, 95, slot)` → coef[3] → 1 com atraso.
  - Todas usam `0xC0058D44(ptr, alvo, 705,6)`: passo = |atual − alvo| / 705,6 (16 ms). Ele chama `0xC0058CC0`, que deixa o pedido numa **caixa de correio na L1D** (ptr `0x11F0064C`, alvo `0x11F00644`, passo `0x11F00648`, flag `0x11F00650`) e espera; o laço de áudio (`0x11812840`) executa a rampa.
  - **O efeito tem de aplicar: saída = efeito·coef[0] + original·coef[1]** (o THRU usa coef[0]+coef[1]). O CabIR F2–F6 ignorava isso, por isso o botão não fazia nada.
  - Padrões do Z-Organ: coef = {0, 0, 1 (Level), 0}. Os handlers herdados escrevem só em coef+88 (Upper/IR), +268 (HPF), +248 (LPF) e +8 (Level).
- **[VERIFICADO, 28/11] Contagem de knobs:** não há tabela de contagens. No registro de cada knob, o campo **+0x24** tem indicadores: **bit 0x04 = último knob** (Z-Organ Level 0x14, ZNR Level 0x14, WarpPhase DRCTN 0x04, Comp ATTCK 0x04). Bit 0x10: **[HIPÓTESE]** knob atribuível. A função `0xC0028310(ID)` percorre os registros de 40 em 40 B a partir do descritor e para no bit 0x10 (retorna) ou no 0x04 (fim). `0xC0028370(ID)` = índice do primeiro registro com 0x10.
  - Imagens: depois dos registros de knob do Z-Organ (`0xC008EE48..0xC008F678`, 2.096 B) há dados com cara de bitmap 1-bit; em colunas de 64 parece haver desenhos (setas, caixas). **[HIPÓTESE]** Gráficos de UI, mas não necessariamente do Z-Organ. Investigação adiada.
- **28/11: FASE 7 (imagem gerada, NÃO gravada): CabIR só mono, com bypass e 4 knobs.**
  - `cabir/cabir_f7.c`: mono 1024; saída = efeito·coef[0] + original·coef[1]; knobs 0 IR, 1 HPF, 2 LPF, 3 Level; mágico `0xCAB1F707`. Código 1.440 B + filtros 240 B; FIR com ii = 6 a cada 8 pontos.
  - `cabir/f7_knobs.json`: registros reordenados no lugar. Slot 0 = IR (Upper renomeado, máximo 1, padrão 0, flags 0x10); slot 1 = cópia do registro HPF (padrão 0); slot 2 = cópia do LPF (padrão 10); slot 3 = cópia do Level (flags **0x14 = último**). Os slots 4 e 5 ficam como estavam e são ignorados.
  - Saída: `<saidas>\cabir_f7_mono\` (BIN `a4f6a8f3…`, EXE `2e07a0ad…`).
  - Patches salvos com CabIR de versões anteriores abrem com os valores fora de ordem; basta reajustar.
- **[VERIFICADO, 28/11] Formatador de texto de knob** (registro +0x1C): as rotinas são `snprintf(buf, tam, "%s", tabela[valor])` (`0xC00616C0` = snprintf, formato `"%s"` em `0xC0077325`). Tabelas de 2 ponteiros na seção 9: DETCT `0xC009A6F0` (GtrIn/EfxIn), Chara `0xC009A6F8` (2Pole/4Pole; formatador `0xC0023F44`, usado por 2 efeitos), **VLCTY `0xC009A700` (" Fast"/" Slow"; formatador `0xC0023F08`, usado só pelo M-Filter)**. Os textos originais têm 5 caracteres. **[HIPÓTESE]** A tela mostra ~5 caracteres no valor.
- **28/11: F7 + nomes no knob IR (imagem regerada, NÃO gravada).** Objetivo: mostrar o nome do IR no knob. `cabir_nome_ir0` = "Marshall" e `cabir_nome_ir1` = "Orange" em `.cabir_ir` (`0xC001E570`/`0xC001E580`). A tabela `0xC009A700` foi reapontada para eles (`build_cabir.py --tabela-texto`, opção nova que confere se a tabela antiga apontava para texto e se os símbolos caem no nosso espaço), e o registro IR +0x1C = `0xC0023F08`. Efeito colateral: o knob VLCTY do "Vazio2" também mostraria Marshall/Orange (sem importância). HPF e LPF já vêm desligados por padrão. Saída: `cabir_f7_mono\` (BIN `43f0a551…`, EXE `34e9ea0d…`).
- **28/11: objetivo: esconder "Vazio"/"Vazio2" da lista de efeitos. Em andamento, sem solução ainda.**
  - **[VERIFICADO] Correção:** `0xC00D3870` (seção 11) não é uma "ordem da UI". É a **fonte .cinit da tabela de efeitos por ID `0xC00C5C40`** (117 × 4 B). O `ui_order.json` antigo estava interpretado errado. Não dá para tirar entradas: tudo usa o ID como índice.
  - **[VERIFICADO]** Não há lista de IDs (u8/u16/u32, ≥ 40 entradas, contendo 0, 2 e 9) nas seções de dados nem no .cinit.
  - **[VERIFICADO]** Usos de 117/107 achados: validação "ID ≥ 117 → THRU (107)" em `0xC0031CA4` (patch) e `0xC00221E0` (troca de tipo do slot, que depois chama `0xC0022060(slot, ID)`); laço de parâmetros (até 11, para no bit 0x04 de +0x24) em `0xC0022380`.
  - THRU (107): registro OnOff com máximo 0 (os outros têm 1) e descritor +0x24 = 0x14.
  - Falta achar a rotina de **próximo/anterior** do seletor de tipo. Falta conferir no pedal: o "THRU" aparece na lista ao girar? Se não aparece, existe um mecanismo de pular efeitos para reaproveitar.
- **28/11: decisão: esconder "Vazio"/"Vazio2" fica como FEATURE FUTURA.**
  - **[VERIFICADO no pedal]** O THRU aparece na lista de efeitos, então a lista mostra todos os IDs e não existe mecanismo de pular entradas.
  - Para esconder, seria preciso localizar e alterar a rotina próximo/anterior do seletor de tipo, que ainda não foi encontrada. O trecho `0xC0046C00..` com 0x75/0x58/0x64 é o parser de formato do printf ('u', 'X', 'd'), não o seletor.
  - Recomendação registrada: fazer isso só depois de aprovar a F7 e **antes** de dessoldar os fios do CH341A (alteração de UI tem risco maior).
  - Os fios do CH341A ficam soldados até a versão final ser aprovada (ou troca por uma barra de pinos para fechar o pedal).
- **[VERIFICADO no pedal, 28/11] F7 APROVADA:** todos os testes ok (liga/desliga, 4 knobs, padrões, filtros, salvar/religar, cadeia pesada, Vazio). Exceção: o nome no knob IR aparece cortado, mostrando os **5 últimos caracteres** ("shall", "range"). Próximo passo: usar o estilo do seletor de CAB dos amps.
- **[VERIFICADO, 28/11] Desenho do seletor de CAB:**
  - o knob CAB dos amps não tem formatador (+0x1C = 0);
  - a página de knobs (por volta de `0xC004F600`) testa `0xC00419CC(ID)` ("é amp?") e índice == 9 (o índice conta registros desde a entrada: 0 OnOff, 1 descritor, 2.. knobs), com o ID em `*+B15[8]` e o índice em `*+B15[9]`;
  - nesse caso chama `0xC000EB58(ctx, y, 32, valor)`, que desenha 3 linhas da tabela de nomes de CAB (RAM `0xC00C1F50`, 23 × 3; só valor < 23) com `0xC000BBA0` (desenho de texto). **O DSP desenha o display.**
- **28/11: FASE 8 (imagem gerada, NÃO gravada): knob IR no estilo do seletor de CAB.**
  - `cabir/cabir_f8.c` = F7 + `cabir_cond_c(id, idx)` (CabIR: idx == 2; senão é amp e idx == 9) + `cabir_desenha_c(ctx, y, x, v, id)` (CabIR: v → 15 se Marshall, 14 se Orange, ou seja, os rótulos "IR / MS / 1959" e "IR / OR / 4x12").
  - `cabir/ui_stubs.asm`: pontes que leem ID/índice do quadro do chamador (`*+B15(32/36)`) e saltam para as funções em C.
  - Patches de UI (`build_cabir.py --ui-cab`): `0xC004F610` CALLP → `cabir_cond`; `0xC004F624` CMPEQ.L2 9,B0,B0 → MVK.L2 1,B0; `0xC004F684` CALLP → `cabir_desenha` (bit p preservado; cst21 relativo ao PCE1). Tudo conferido com o dis6x na imagem gerada.
  - `build_cabir.py`: `--extra` (fontes extras) e `--unused_section_elimination=off` (o linker descartava as pontes).
  - Saída: `<saidas>\cabir_f8_ui\`. **Primeira alteração em código de interface:** risco maior; manter os fios do CH341A.
- **28/11: no pedal, o CabIR "ainda parece a interface do Z-Organ".** **[HIPÓTESE]** O bitmap depois dos registros de knob do Z-Organ (`0xC008EE48..0xC008F678`, 2.096 B) é a arte do efeito no display. Uma foto do display deve mostrar o formato e o tamanho, para desenhar uma arte própria.
- **[VERIFICADO por uma foto do display, 28/11]**: cada efeito tem uma **arte própria no display** (LCD laranja, por volta de 128×64). Ela inclui o nome do efeito e os **rótulos dos knobs desenhados na imagem** ("Z-Organ", teclado, knobs "UPPER LOWER DRY"; no amp, "MS 1959" e "GAIN TUBE LEVEL"). Por isso os nomes novos dos knobs não aparecem na arte.
  - Os dados depois do último registro de knob do Z-Organ (`0xC008EE48..0xC008F678`, 2.096 B) **não formam imagem crua** em nenhuma combinação testada (páginas de 128, linhas de 64/128, deslocamentos 0..16, as duas ordens de bit). **[HIPÓTESE]** É a arte comprimida (RLE ou parecido).
  - Falta achar a rotina que desenha a arte do efeito para descobrir o formato. Candidatos vistos e descartados: `0xC0022C18..` (procura o registro com o bit 0x100 em +0x24), `0xC0012900..` (navegação de parâmetros). Investigação continua depois do teste da F8.
- **[VERIFICADO no pedal, 28/11] F8 APROVADA ("funcionou muito bem"):** o knob IR aparece no estilo do seletor de CAB. **Primeira alteração em código de interface funcionando.** Versão atual no pedal: `cabir_f8_ui`. Próximo: arte própria do CabIR no display (achar o formato da arte comprimida).
- **[VERIFICADO, 28/11] ARTE DOS EFEITOS NO DISPLAY: formato e localização.** A pista veio do ZoomMultistompZDL.
  - **Formato** (do repo MultiStomp, `tools/cover_art.js` e `build/decode_picture.py`, MIT): tela de 128×64, 1 bit, **em colunas** (8 páginas × 128 bytes; bit z = linha 8·página + z), comprimida com o **RLE da Zoom**: dois bytes iguais = `b, b, n` (2 + n repetições), senão literal; zeros até alinhar em 4. Codec em `cabir/zoom_rle.py`.
  - Display: o DSP desenha. Framebuffers em `0x1181E800 + tela·1024` (L2, 3 telas). Primitivas: `0xC0001268(tela, x, y, w, h, origem)` (cópia com recorte), `0xC0001438` (bitmap com recorte, 72 chamadores), `0xC000BBA0`/`0xC0000CF4` (texto).
  - **Achado:** as artes ficam em RLE, **uma atrás da outra, na seção 9**: `0xC0081828` REVO-1 (560 B), `0xC0081A58` Analog DLY (552), **`0xC0081C80` Z-Organ (552)**, `0xC0081EA8` ZNR, `0xC00820D0` Vibrato, `0xC00822F4` FLG+VCho, `0xC0082520` ALIEN, `0xC0082740` Z Wild, `0xC0082960` TONE CITY… Encontradas com uma varredura de "cadeia de fluxos RLE exatos, encostados um no outro".
  - **Os rótulos dos knobs fazem parte da arte** (por isso os nomes novos não apareciam nela).
  - **Estrutura de imagem por efeito** (equivalente ao effectTypeImageInfo da MultiStomp), a do Z-Organ em `0xC0067A40`: `…, 2, 0x40800001, **ponteiro da arte (0xC0067A50)**, 0x111F, **3 caixas**, {id 2, 0x0B1F, 0xC00C8D34}, {3, 0x0B36, …}, {4, 0x0B4D, …}`. id = índice do knob (2 = 1º knob); posição y = 0x0B (11), x = 0x1F/0x36/0x4D (31/54/77); as caixas de valor (20×15) são compostas pelo firmware por cima da arte.
  - Descartados no caminho: os dados depois do último knob do Z-Organ (`0xC008EE48`) são um **ícone de pedal de expressão** de ~75×32 cru e textos (LEVEL/LIGHT/LEFT); a seção 17 é áudio int16 (ritmos); o carregador (0x0–0x25000) é um programa AIS completo (~138 KB, `0xC03AC100…`, JumpClose `0xC03C61E0`; o leitor AIS ganhou o opcode Jump `0x58535905`).
- **28/11: FASE 9 (imagem gerada, NÃO gravada): arte própria do CabIR.** `cabir/make_art.py` parte da arte do Z-Organ: rótulos "IR HPF LPF" (fonte 3x5 do repo MultiStomp) centrados nas caixas (x 41/64/87); painel com "CabIR" (5x7 ×2; C/a/b desenhados à mão) e 2 alto-falantes com a chave de pé; arco antigo removido. **456 B** de RLE (cabe nos 552 da original), gravado **no lugar** (`cabir/f9_arte.json`, o resto preenchido com zeros; ponteiro inalterado). Prévia: `analises/arte_cabir.png`. Conferido decodificando da imagem gerada. Saída: `<saidas>\cabir_f9_arte\` (= F8 + arte; BIN `e8db38b9…`, EXE `753c029b…`).
  - Isso também abre caminho para a arte de "Vazio" e "Vazio2" (M-Filter/Bomber) e para outros efeitos.
- **[VERIFICADO no pedal, 28/11] F9 APROVADA ("o CabIR ficou perfeito"):** a arte própria aparece no display. Versão no pedal: `cabir_f9_arte`.
- 28/11: trocar a flash por uma maior? É viável no hardware (25Q16/32/64, SOIC-8 208 mil), mas o mapa da flash é fixo no firmware e no carregador (presets em 0xF4000/0xF6000/0xFB000). Há risco de checagem do ID `1C 30 14` e dos bits de proteção (WP# no GND). **Não recomendado.** Alternativa: os ~12 KB livres em `0xF1000–0xF3FFF`. **[VERIFICADO nos 3 dumps]** Essa área está toda em FF; `0xF052C–0xF0FFF` (~2,5 KB) tem restos idênticos nos 3 dumps, sem uso. Ela não foi usada ainda porque precisa de uma seção AIS nova + RAM livre conhecida + exe com recurso maior + teste de aceitação pelo carregador.
- **28/11: LANÇADOR ÚNICO DE ATUALIZAÇÃO (para não gerar um .exe a cada versão).** Decisão: caminho A (lançador que usa o updater oficial), não o B (updater MIDI próprio, porque faltam o início e o fim do protocolo).
  - `g3_atualizar.py` (só biblioteca padrão + tkinter) e o atalho `Atualizar G3.bat`. Passos:
    1. escolher o `.bin` em qualquer pasta;
    2. **validar**: magic TIPA, stream AIS fechando exatamente no fim (opcodes 01/05/06/07/09/0D/63) e **0x25000 + tamanho ≤ 0xF4000** (presets); se houver `relatorio.json` ao lado, conferir o SHA;
    3. montar a cópia temporária do updater **original** (SHA conferido; o BIN original também), com o recurso "BIN" no lugar (se couber) ou **acrescentado no fim da `.rsrc`** (última seção do exe; atualiza VirtualSize/SizeOfRawData, SizeOfImage alinhado em SectionAlignment, a DATA_ENTRY e o DataDirectory de recursos), mais o checksum do PE;
    4. reler o recurso para conferir;
    5. abrir o exe em `%TEMP%\G3_updater_<sha8>.exe`.
  - Opção `--so-montar saida.exe` para testes.
  - **[VERIFICADO]** Testes:
    - (1) com o .bin original: exe idêntico ao updater original;
    - (2) com a F9: idêntico ao exe do `g3_rebuild_image.py`, também com o Python 3.14 do `py`;
    - (3) com um .bin de teste **12 KB maior** (SectionLoad extra antes do JumpClose): recurso relido idêntico, checksum válido, SizeOfImage alinhado (um bug lia o alinhamento de +36 em vez de +32; pego e corrigido), demais recursos intactos e o **Windows abre o exe** (janela "Zoom G3v2/G3X System v2.10 Updater"; fechado em 3 s sem Execute). Os arquivos de teste foram apagados.
    - **Não testado:** se o carregador do pedal aceita uma imagem maior. Esse é o primeiro passo dos "12 KB".
  - `g3_rebuild_image.py`: agora gera **só o `.bin` + `relatorio.json`** (o exe passa a ser opcional com `--exe`). O relatório indica `gravar_com`.
- **28/11: margem de segurança antes dos presets. PROPOSTA, falta confirmar.**
  - **[VERIFICADO nos 3 dumps]** O carregador grava em **setores de 4 KB**: a imagem termina em `0xF052C`, há restos até `0xF0FFF` e FF a partir de `0xF1000`, igual nas 3 gravações. Os presets começam em `0xF4000` (início de setor) e continuaram intactos depois de todas as gravações, ou seja, ele **não** apaga blocos de 64 KB.
  - Desconhecidos: limite próprio do carregador, algum arredondamento, erro nosso de cálculo. Errar ali apaga os presets.
  - Proposta: deixar o **último setor `0xF3000–0xF3FFF` (4 KB) sempre livre**. Limite da imagem = **`0xF3000`**. Espaço extra = 0xF3000 − 0xF052C = **10.964 B → 5 IRs** de 1024 pontos int16 (sem margem seriam 15.060 B, 7 IRs).
  - Proposto também: o `g3_atualizar.py` passa a recusar imagem acima de `0xF3000` por padrão, com `--sem-margem` explícito para passar. **Ainda não implementado** (hoje ele limita em `0xF4000`): aplicar na próxima sessão.
- **PLANO DOS 12 KB (próxima sessão), em ordem:**
  1. Confirmar a margem e aplicar o limite `0xF3000` no `g3_atualizar.py` (e no `g3_rebuild_image.py`).
  2. Mapear uma **região de RAM livre de certeza** para a seção AIS nova. Candidatas a investigar: entre o fim da seção 16 (`0xC00D8238`) e a seção 17 (`0xC0110000`; seção 17 = áudio int16 de ~90 KB, até ~`0xC012603C`, colada nos pools de trabalho em `0xC0126100`); fim dos pools (6 × 0x6BAA8 a partir de `0xC0126100` = ~`0xC03A5...`) até o carregador (`0xC03AC100…`, usado só no modo de atualização?). Conferir o .bss (ex.: `0xC00BF9E8`, `0xC00C3720`, `0xC00C5C40`, `0xC00C87F0`…) e quem escreve onde; usar o .cinit, o disassembly e os ponteiros.
  3. Ensinar o `g3_rebuild_image.py` a **acrescentar uma SectionLoad** antes do JumpClose (o lançador já monta exe maior; testado).
  4. **Teste de aceitação:** gravar uma imagem com uma seção extra **inofensiva** (só dados, ninguém lê), pequena, depois maior até o limite. Conferir: boot, som, e **dump** (presets intactos, imagem = esperada).
  5. Mover os IRs para a seção nova: o código do CabIR passa a ler os IRs de lá; **devolver Bomber e M-Filter** (restaurar os bytes originais das áreas e dos descritores: p24, nomes e a tabela de texto do VLCTY `0xC009A700`, que hoje aponta para "Marshall/Orange"; mover esses nomes para a área do CabIR já está feito, só reverter a tabela e usar outra rotina de formatação, ou manter o desenho estilo CAB, que não usa a tabela).
  6. Knob IR com mais opções (até 2 + 5 IRs), escolher quais IRs (pasta `irs\`; levantamento em `analises/irs_survey.csv`). Atualizar o desenho estilo CAB (`cabir_desenha_c` mapeia IR → rótulos de CAB; para mais IRs, será preciso uma tabela de nomes própria: ver `0xC000EB58` (aceita só valor < 23) ou rotular por um CAB reaproveitado).
- 28/11: rodar o updater com o pedal no modo normal dá a mensagem pedindo o modo de atualização. Procedimento correto (guia da Zoom): POWER OFF, segurar os dois PATCH SELECT (▼ e ▲) e conectar o USB.
- Driver: o CH341PAR 2.6.2025.4 (`oem9.inf`) foi instalado e o dispositivo aparece como "USB-EPP/I2C... CH341A", Status OK, código 0.
2. **Analisar o dump**:
   - hashes iguais entre as leituras e tamanho de 1.048.576 bytes;
   - em `0x25000`, o stream AIS idêntico ao recurso BIN (SHA `1f6da8f8…39e3`)?
   - o que há em `0x0..0x25000`: AIS do carregador? onde fica o modo de atualização?
   - áreas de presets e o resto até 1 MB.
3. ✅ **FEITO 28/11** (rótulo "IR / MS / 1959", ver acima). **Renomear o CAB 15** no `g3_rebuild_image.py`: reescrever o "1959" (`0xC008C898`, até 4 caracteres) com o nome escolhido.
4. Decidir a primeira gravação pela USB só depois do item 2 (recuperação garantida) e com os patches salvos.
5. Opcional: medir o CAB 15 no pedal com `g3_measure.py` (CAB 22 × CAB 15, amp com Gain mínimo) antes e depois da troca.
6. Depois: decidir entre IR dentro do amp e efeito separado (orçamento de DSP, L2 livre, rotina do amp `0x118124A0`).

---

## Sessão 29/11/2026: plano dos 12 KB, passos 1 a 3

- **Passo 1, feito:** margem aplicada, como planejado. `g3_atualizar.py` recusa imagem que passe de **`0xF3000`**; `--sem-margem` libera até `0xF4000`. **[VERIFICADO]** Fronteira testada: 0xF3000 aceita, 0xF3004 recusa (com `--sem-margem`: 0xF4000 aceita, 0xF4004 recusa). Com a F9, o exe montado é idêntico (`753c029b…`).
- **Passo 2, feito: RAM livre. [VERIFICADO]** A faixa `0xC00D8238..0xC0110000` (~229 KB) não tem referência nenhuma:
  - pares MVK/MVKH em todo o código: 0 (o scanner acha 571 no .bss e os 6 pools, então funciona);
  - acessos via DP (B14 = `0xC00D7AFC`) na seção 8: só `0xC00D7AFC..0xC00D7E79`. Os "acessos" acima disso vinham das seções 11 e 17, que são dados;
  - palavras de dado: só coincidências de instrução e um float (−2,23) em `0xC009A2D4`;
  - carregador (AIS do dump, `0xC03AC0F0..0xC03EB800`): 0 referências. O uso de `0xC0000000` em `0xC03BF250` é configuração de cache (32 regiões).
  - Pilha em L2 (`B15 = 0x11818A64`). Os pools terminam em `0xC03AC0F0`, colados no carregador: não há espaço ali.
  - **Decisão:** seção nova em **`0xC0108000`** (196 KB acima do fim do .bss, 32 KB abaixo da seção 17).
- **Passo 3, feito:** `g3_rebuild_image.py --secao-nova ENDERECO=arq.bin` (+ `--sem-margem`). Janela `RAM_LIVRE = 0xC00D8240..0xC0110000`, alinhamento em 4, sem sobreposição, limite na flash, prefixo e JumpClose conferidos, seção relida. Com `--secao-nova`, `--exe` é proibido; o exe só é montado com `--exe`. **[VERIFICADO]**
  - Regressão: a F9 regerada dá BIN `e8db38b9…` e EXE `753c029b…` idênticos.
  - Testes: 4 KB ok (fim 0xF1538); máximo de **10.952 B** ok (fim exatamente 0xF3000); +4 B recusado; fora da janela, dentro da seção 16, sobreposição e `--exe` recusados.
- **PRÓXIMO: passo 4 (teste de aceitação no pedal).** Gerar a F9 + seção de teste em `0xC0108000` (padrão "G3-TESTE-SECAO-NOVA", ninguém lê): primeiro 4 KB, depois 10.952 B. Antes, salvar os patches. Conferir boot, som, CabIR e, de preferência, um dump pelo CH341A (imagem em 0x25000 = .bin; presets em 0xF4000 intactos). Ideia: no passo 5, o CabIR confere um mágico/checksum dos IRs em tempo de execução.
- **29/11: imagens do passo 4 geradas (NÃO gravadas):**
  - `<saidas>\teste_secao_nova_4096\`: F9 + 4 KB em `0xC0108000`, fim na flash 0xF1538, BIN `52f0fa7b…55ae`;
  - `...\teste_secao_nova_10952\`: F9 + 10.952 B, fim exatamente em 0xF3000, BIN `c890f717…39ba`.
  - O lançador aceita as duas: o recurso é acrescentado no fim da .rsrc, e é a primeira vez que um recurso maior vai ao pedal.
  - Novo `g3_confere_dump.py <dump> <bin> [dump_ref]`: confere a imagem em 0x25000, os bytes até 0xF4000, o carregador e os presets. Testado com um dump sintético (OK) e com um dump que não corresponde (FALHOU).
  - Ordem: salvar os patches → gravar a de 4 KB → boot, som, CabIR → dump e `g3_confere_dump.py` → repetir com a de 10.952 B.
- **[VERIFICADO no pedal, 29/11] Teste de 4 KB GRAVADO E OK:** o carregador aceita imagem maior que a original (fim 0xF1538). Próximo: gravar a de 10.952 B.
- **[29/11] Os fios do CH341A foram DESSOLDADOS.** Não há mais dump nem recuperação direta da flash. A recuperação agora depende do modo de atualização do carregador (0x0–0x25000, que nunca é regravado) com o updater original. A conferência por `g3_confere_dump.py` fica indisponível até soldar de novo.
- **[VERIFICADO no pedal, 29/11] Teste de 10.952 B GRAVADO E OK** (fim exatamente em 0xF3000): pedal, som, CabIR e patches normais. **Passo 4 concluído.** Se for preciso, dá para soldar os fios de novo e fazer um dump de conferência.
- **29/11: FASE 10 (imagem gerada, NÃO gravada): IRs no banco da seção nova; Bomber e M-Filter devolvidos.** Passo 5 do plano.
  - `cabir/cabir_banco.h`: `cabir_banco` (mágico `0xCAB1BA5E`, n, esc[5], soma[5]) + `cabir_banco_ir[n][1024]` int16, seção `.cabir_banco` em `0xC0108000`.
  - `build_cabir.py --banco a.h,b.h --banco-saida banco.bin`: gera `cabir_banco_gerado.c`, liga `.cabir_banco` na região BANCO (`0xC0108000`, até 10.952 B), confere endereço e tamanho e grava o `.bin`. Até 5 IRs.
  - `cabir/cabir_f10.c` = F8 lendo do banco. Ao carregar um IR, confere o mágico, o índice e a **soma das amostras**. Se não bater, o CabIR **deixa passar o sinal limpo**, com ganho cw+cd como o THRU, sem tocar lixo. Mágico do estado `0xCAB1F70A`. Os nomes `cabir_nome_ir*` e o `cabir_vazio` saíram.
  - `cabir/f10_knobs.json` = F7, mas o +0x1C do knob IR = 0 (sem formatador, como o CAB dos amps). Assim a tabela VLCTY volta a ser só do M-Filter.
  - **[VERIFICADO na imagem gerada]**
    - áreas de código do M-Filter e do Bomber, descritores (nome + p24) e tabela VLCTY **idênticos ao original** (" Fast"/" Slow");
    - banco relido (mágico, n = 2), e as amostras são idênticas às da F8;
    - o código novo referencia só `0xC001E600`/`0xC001E678` (filtros), `0xC00419CC`, `0xC00D7DD8`, `0xC0108000` e `0xC0108030`;
    - lançador ok.
  - Saída: `<saidas>\cabir_f10_banco\` (BIN `90e39aa6…fcc5`, 836.968 B, fim na flash 0xF1568, 2.798 bytes alterados no prefixo + a seção de 4.144 B).
  - Para regerar:
    - `build_cabir.py cabir/cabir_f10.c --extra cabir/ui_stubs.asm --saida cabir/f10_cabir.json --banco cabir/ir_marshall.h,cabir/ir_orange.h --banco-saida cabir/f10_banco.bin --ui-cab`;
    - depois `g3_rebuild_image.py <updater> <saida> --cab 15=analises/marshall_g12.json --rotulo-cab15 --cab 14=analises/orange_v30.json --rotulo 14=IR/OR/4x12 --alteracoes cabir/f10_cabir.json --alteracoes cabir/f10_knobs.json --alteracoes cabir/f9_arte.json --secao-nova C0108000=cabir/f10_banco.bin`.
  - Testes a fazer no pedal:
    - CabIR igual à F9 (Marshall/Orange, HPF, LPF, Level, liga/desliga, rótulo estilo CAB no knob IR);
    - **Bomber** e **M-Filter** de volta na lista, com nome, arte e som originais (VLCTY mostrando Fast/Slow);
    - patches que usavam "Vazio"/"Vazio2" voltam a ser Bomber/M-Filter.
  - Próximo (passo 6): mais IRs (até 5) e nomes próprios no knob.
- **29/11: decisão: o CabIR vai para o lugar do BOMBER (ID 9), e o Z-Organ volta ao original. Pedido junto: os CABs 14 e 15 também voltam aos originais (sem biquads de IR e sem os rótulos "IR / …").** A F10 foi pulada (nunca gravada).
- **29/11: FASE 11 (imagem gerada, NÃO gravada): CabIR no Bomber, tudo na seção nova.**
  - **[VERIFICADO]** Estruturas de imagem: há 116, uma por efeito, no formato {ID, 0x40800001, arte, xy, n caixas, caixas{knob, yx, 0xC00C8D34}}. Z-Organ: campo ID em `0xC0067A48`; Bomber: `0xC0067918` (arte `0xC0088258`, 436 B de RLE, menor que os 456 da nossa arte; caixas em y = 10, contra 11 no Z-Organ).
  - **[VERIFICADO]** `0xC000EB58(ctx, y, x, v)` = 3 chamadas `0xC000BBA0(ctx, texto, y+17, x+8·linha)` com os textos da tabela RAM `0xC00C1F50 + 12·v` (só v < 23). A convenção bate com a de C.
  - `cabir/build_cabir_secao.py` (novo): liga `.text`, `.cabir_ir` e `.cabir_banco` (banco, nomes de 3 linhas e arte) numa região só em `0xC0108000` e gera as alterações da **entrada do alvo**:
    - OnOff = o do Z-Organ;
    - descritor = o do Z-Organ (init `0xC0048D50`, custo 23,28), com nome "CabIR" e p24 → `cabir_p24`;
    - knobs 1–4 = registros da F10 (os knobs 5–7 do Bomber ficam e são ignorados);
    - estrutura de imagem com as caixas do Z-Organ e a arte → `cabir_arte`;
    - mais os 3 desvios de interface.
  - `cabir/cabir_f11.c` = F10 com ID_CABIR = 9 e knob IR com índice limitado a 0..4 (fora de n → sinal limpo). O `cabir_desenha_c` desenha os nomes do banco ("IR / MARSHALL / G12" e "IR / ORANGE / V30") em vez dos rótulos de CAB. Mágico do estado `0xCAB1F70B`. `cabir_banco.h` ganhou `cabir_banco_nome[5][3][12]`.
  - **[VERIFICADO na imagem]**
    - só **88 bytes** alterados no firmware original + a seção de 7.120 B (`0xC0108000..0xC0109BD0`);
    - a entrada do Bomber da F11 é idêntica à entrada do Z-Organ da F9 aprovada, exceto o p24 e o +0x1C do knob IR (= 0, como na F10);
    - Z-Organ (entrada, código, arte, estrutura), CABs 14/15, tabela de nomes de CAB, Bomber (código, knobs 5–7), M-Filter e VLCTY: **originais**;
    - arte relida = a da F9; caixas = as do Z-Organ;
    - o código referencia só `0xC000BBA0`, `0xC000EB58`, `0xC00419CC`, `0xC00D7DD8` e endereços da própria seção;
    - lançador ok.
  - Saída: `<saidas>\cabir_f11_bomber\` (BIN `01e827ff…f0ed`, 839.944 B, fim na flash 0xF2108).
  - Para regerar:
    - `build_cabir_secao.py cabir/cabir_f11.c --extra cabir/ui_stubs.asm --banco "cabir/ir_marshall.h=IR/MARSHALL/G12,cabir/ir_orange.h=IR/ORANGE/V30" --arte cabir/arte_cabir.rle --knobs cabir/f10_knobs.json --saida cabir/f11_cabir.json --secao cabir/f11_secao.bin`;
    - depois `g3_rebuild_image.py <updater> <saida> --alteracoes cabir/f11_cabir.json --secao-nova C0108000=cabir/f11_secao.bin`.
  - Espaço: sobram 3.832 B na seção, ou seja, **mais 1 IR** (3 no total). Para chegar a 4 ou 5 no passo 6: mover o `.text` (2.080 B) para a área de código do Bomber (2.112 B seguros), que não é mais usada.
  - Testes a fazer no pedal:
    - CabIR aparece no lugar do Bomber, com arte e caixas iguais às da F9;
    - knob IR mostra "IR / MARSHALL / G12" e "IR / ORANGE / V30";
    - som, HPF, LPF, Level e liga/desliga;
    - Z-Organ original (nome, arte, som, knobs Upper/Lower/Dry/HPF/LPF/Level);
    - CABs 14/15 com os nomes originais (MS CRUNCH / MS 1959);
    - patches com o CabIR antigo agora abrem como Z-Organ (refazer).
- **[29/11] A gravação da F11 TRAVOU em "now writing"** (ficou parada indefinidamente). Os fios do CH341A estão dessoldados. Recuperação orientada: desligar, entrar no modo de atualização (▼ + ▲ + USB) e gravar uma imagem conhecida (F9 ou o updater original). Causa ainda desconhecida: o tamanho (839.944 B) fica entre os dois testes que gravaram bem (836.920 e 843.776).
- **[VERIFICADO no pedal, 29/11] RECUPERADO:** com o pedal no modo de atualização, a F9 foi regravada pelo lançador e o pedal voltou ao normal. **Confirmado na prática: uma gravação interrompida não afeta o modo de atualização** (o carregador fica intacto). Versão no pedal: F9.
- **29/11: investigação do travamento da F11.**
  - **[VERIFICADO]** No carregador: textos de atualização em `0xC03E35A0..` ("Now Writing..." `0xC03E35BF`, "An Error Occurred." / "Please Retry." também existem), usados pela rotina de tela `0xC03BCCD8..0xC03BCF70`. O carregador detecta erros, e na F11 não mostrou erro: ficou esperando ou preso num laço.
  - Diferença de tamanho/alinhamento. Fim na flash:
    - F11: `0xF2108` (sobra de 8 B após um múltiplo de 0x100);
    - imagens que gravaram bem: F9 `0xF052C`, teste de 4 KB `0xF1538`, teste máximo `0xF3000`.
    - **[HIPÓTESE]** O carregador tem defeito com o último pedaço muito pequeno. Ou foi uma falha aleatória de USB.
  - **F11b** (`<saidas>\cabir_f11b_bomber_pad\`, BIN `c30576cb…9313`) = F11 com a seção completada com zeros até 10.952 B. **[VERIFICADO]** Prefixo, dados e JumpClose iguais aos da F11; muda só o tamanho no cabeçalho da SectionLoad (0x1BD0 → 0x2AC8). Tamanho e fim (`0xF3000`) idênticos aos do teste que gravou bem.
    - Se gravar: a causa era tamanho/alinhamento (ou acaso), e o `g3_rebuild_image.py` passa a completar a imagem até um fim "bom".
    - Se travar: a causa está no conteúdo (código na seção nova ou entrada do Bomber); o próximo teste seria a F10.
- **[VERIFICADO no pedal, 29/11] F11b GRAVOU sem travar.** Mesmo conteúdo da F11, só com o fim da imagem em 0xF3000. **Conclusão provável: o travamento vinha do tamanho/fim da imagem** (fim 0xF2108, sobra de 8 B), não do conteúdo. Regra exata desconhecida. Fins já gravados com sucesso: 0xF052C (tamanho original), 0xF1538 e 0xF3000 (duas vezes). Falha: 0xF2108.
  - **Decisão:** o `g3_rebuild_image.py` agora **completa a última seção nova com zeros até a imagem terminar exatamente em 0xF3000** (padrão; `--sem-completar` desliga). **[VERIFICADO]** A saída padrão com a F11 reproduz o BIN da F11b (`c30576cb…`); `--sem-completar` reproduz a F11 (`01e827ff…`). Imagens sem seção nova continuam do tamanho original.
  - Versão no pedal: **F11b** (testes funcionais pendentes de confirmação).
- **29/11: FASE 12 (imagem gerada, NÃO gravada): código do CabIR na área da rotina de áudio do Bomber** (para caber mais IRs).
  - `build_cabir_secao.py --codigo-bomber`: o `.text` (2.080 B) é ligado em `0xC002CB40` (limite `0xC002D380`; folga de **32 B**) e entra como alteração no lugar. Filtros, banco, nomes e arte continuam na seção nova. **[VERIFICADO]** Sem a opção, o build reproduz a F11 byte a byte.
  - Seção: 5.040 B (antes 7.120). **Livre: 5.912 B = +2 IRs de 1024 pontos (4 no total)**, ou +5 de 512.
  - **[VERIFICADO na imagem]**
    - o código referencia só `0xC000BBA0`, `0xC000EB58`, `0xC00419CC`, `0xC00D7DD8`, banco/nomes (`0xC0108000`, `0xC0108030`, `0xC0109030`) e filtros (`0xC01092C0`, `0xC0109338`);
    - bytes do Bomber depois do código (`0xC002D360..`) originais;
    - a entrada do Bomber difere da F11b só no p24 (`0xC002CE64`);
    - Z-Organ, nomes de CAB e M-Filter originais;
    - imagem completada até 0xF3000; lançador ok.
  - Saída: `<saidas>\cabir_f12_codigo_bomber\` (BIN `094c9c70…1145`).
  - Para regerar:
    - `build_cabir_secao.py cabir/cabir_f11.c --extra cabir/ui_stubs.asm --banco "cabir/ir_marshall.h=IR/MARSHALL/G12,cabir/ir_orange.h=IR/ORANGE/V30" --arte cabir/arte_cabir.rle --knobs cabir/f10_knobs.json --codigo-bomber --saida cabir/f12_cabir.json --secao cabir/f12_secao.bin`;
    - depois `g3_rebuild_image.py <updater> <saida> --alteracoes cabir/f12_cabir.json --secao-nova C0108000=cabir/f12_secao.bin`.
  - Próximo: escolher mais 2 IRs (pasta `irs\`) e os nomes; o knob IR passa a ter máximo 3.
- **[VERIFICADO no pedal, 29/11] F12 GRAVADA E FUNCIONANDO** (código do CabIR na área do Bomber). Versão no pedal: **F12**.
- **29/11: FASE 13 (imagem gerada, NÃO gravada): 4 IRs.** Escolhidos a partir do levantamento em `analises/irs_survey.csv`:
  - Mesa → `Mesa_OS_4x12_57_m160.wav` (SM57 colado, 23 ms, cauda 0,2%, detalhe 1,9 dB);
  - JCM900 → `JCM900 2-nt2.wav` (maior detalhe entre os de microfone próximo, 2,4 dB; 18,6 ms). Os `-rm` foram evitados: são de sala, com cauda de 25–30%.
  - Headers: `cabir/ir_mesa_os.h` (quantização −77,7 dB) e `cabir/ir_jcm900_nt2.h` (−80,3 dB), mesma normalização (200 Hz–3 kHz = 0 dB).
  - Knob IR: 0 "IR / MARSHALL / G12", 1 "IR / ORANGE / V30", 2 "IR / MESA / OS 4x12", 3 "IR / JCM900 / NT2". `cabir/f13_knobs.json` = F10 com máximo 3 (campo +0x0A).
  - Seção: 9.136 B (sobram 1.816 B; completada até 0xF3000).
  - **[VERIFICADO na imagem]**
    - banco com n = 4; amostras, somas e nomes dos 4 IRs conferem com os headers;
    - Marshall/Orange idênticos aos da F12;
    - knob IR com máximo 3 e +0x1C = 0;
    - o código referencia só os mesmos endereços de firmware e os da seção;
    - Z-Organ, nomes de CAB, M-Filter e o Bomber depois do código originais;
    - lançador ok.
  - Saída: `<saidas>\cabir_f13_4irs\` (BIN `9127bb33…fd2a`).
  - Para regerar:
    - `build_cabir_secao.py cabir/cabir_f11.c --extra cabir/ui_stubs.asm --banco "cabir/ir_marshall.h=IR/MARSHALL/G12,cabir/ir_orange.h=IR/ORANGE/V30,cabir/ir_mesa_os.h=IR/MESA/OS 4x12,cabir/ir_jcm900_nt2.h=IR/JCM900/NT2" --arte cabir/arte_cabir.rle --knobs cabir/f13_knobs.json --codigo-bomber --saida cabir/f13_cabir.json --secao cabir/f13_secao.bin`;
    - depois `g3_rebuild_image.py <updater> <saida> --alteracoes cabir/f13_cabir.json --secao-nova C0108000=cabir/f13_secao.bin`.
  - Testes a fazer: girar o knob IR pelas 4 posições (nomes e som), trocar de IR com o efeito ligado e tocando, salvar e religar com o IR 2/3, e cadeia pesada.
- **[VERIFICADO no pedal, 29/11] F13 GRAVADA E FUNCIONANDO** (4 IRs). Versão no pedal: **F13**.

---

## ESTADO ANTERIOR (29/11/2026, F13; histórico, ver o ESTADO ATUAL no fim do arquivo)

- **No pedal:** `<saidas>\cabir_f13_4irs\` (BIN `9127bb33…fd2a`, aprovada). Conteúdo:
  - **CabIR no lugar do Bomber (ID 9).** A entrada (OnOff, descritor, knobs, init, custo 23,28) é a configuração aprovada no Z-Organ. Knobs: IR (0–3), HPF, LPF, Level. FIR mono de 1024 pontos. Arte própria. Nomes desenhados no estilo do seletor de CAB.
  - IRs: 0 Marshall G12, 1 Orange 4x12 V30, 2 Mesa OS 4x12 SM57, 3 JCM900 NT2.
  - Código (2.080 B) na área da rotina de áudio do Bomber (`0xC002CB40`, folga de 32 B). Filtros, banco de IRs (mágico + soma; se falhar, sinal limpo), nomes e arte na **seção AIS nova em `0xC0108000`** (9.136 B; sobram 1.816 B = 1 IR de 512 pontos).
  - **Originais:** Z-Organ, M-Filter, todos os CABs (14/15 incluídos) e o resto do firmware. Único efeito sacrificado: o Bomber.
- **Ferramentas:**
  - `cabir/build_cabir_secao.py` (CabIR inteiro na seção nova; `--codigo-bomber`);
  - `g3_rebuild_image.py --secao-nova` (janela RAM `0xC00D8240..0xC0110000`; **completa a imagem com zeros até o fim 0xF3000**, porque a F11 com fim 0xF2108 travou em "Now Writing");
  - `g3_atualizar.py` (limite 0xF3000; `--sem-margem` até 0xF4000);
  - `g3_confere_dump.py` (confere um dump do CH341A).
- **Recuperação:** gravação interrompida **não** afeta o modo de atualização (provado em 29/11). Basta POWER OFF, ▼+▲ + USB e gravar uma imagem conhecida (F13, F9 ou o updater original). Os fios do CH341A estão **dessoldados**. Dumps em `Dump\`, `Dump Resetado\`, `Dump IR MS 1959\` e `<dumps>\`.
- **Para regerar a F13:** comandos na entrada da Fase 13 (acima). Ambiente: venv no scratchpad (numpy, scipy, matplotlib, pefile, pillow, soundfile); `C6000_CGT` = CGT em Downloads; `CABIR_TMP` = scratchpad.
- **Ideias pendentes:**
  1. +1 IR de 512 pontos nos 1.816 B livres (o código hoje assume 1024; seria preciso guardar 512 e completar com zeros);
  2. esconder "THRU" e afins da lista (rotina próximo/anterior não achada);
  3. investigar a regra exata do travamento no fim da imagem (hoje contornada);
  4. restaurar os patches antigos (área `0xFB000..` do dump original), se necessário.
- **29/11: decisões:** fazer +1 IR de 512 pontos; descartar as ideias pendentes 3 (regra do travamento) e 4 (restaurar patches antigos). A ideia 2 (esconder entradas da lista) perdeu o sentido: "Vazio"/"Vazio2" não existem mais.
- **29/11: suporte a IR de 512 pontos (preparado, sem imagem ainda).**
  - `cabir/cabir_banco2.h` (formato 2, mágico `0xCAB1BA52`): `ini[5]` e `npts[5]` + tabela única `cabir_banco_amostras[]`.
  - `cabir/cabir_f14.c`: `carrega_ir` converte `npts` pontos e zera o resto dos 1024 (custo de DSP igual); recusa npts fora de 8..1024 ou não múltiplo de 8. Mágico do estado `0xCAB1F70E`.
  - `build_cabir_secao.py --formato 2` (aceita headers de 512 ou 1024 pontos) e seção `.cabir_ui`.
  - **[VERIFICADO]** Com o IR de 512, o `.text` passou do limite da área do Bomber (2.144 > 2.112 B). Solução: `cabir_cond_c`/`cabir_desenha_c` via `CODE_SECTION(".cabir_ui")` vão para a seção nova. Resultado: `.text` 1.760 B (folga 352). Seção de teste com 4×1024 + 1×512: 10.576 de 10.952 B.
  - **[VERIFICADO]** A regressão da F13 (formato 1, `cabir_f11.c`) continua idêntica.
  - Armadilha do Git Bash: argumentos com "/" e "," são convertidos como caminhos. Usar `MSYS_NO_PATHCONV=1` nos comandos com `--banco`.
  - Falta: escolher o IR de 512 e o nome; knob IR com máximo 4.
- **29/11: FASE 14 (imagem gerada, NÃO gravada): 5 IRs, o 5º com 512 pontos.**
  - IR 4 = `Matchless 2x12 G12H30 sm57.wav`, 512 pontos (cauda depois de 12 ms ≈ 0,1%), `cabir/ir_matchless_512.h` (quantização −81,9 dB), nome "IR / MATCHLESS / 2x12". `cabir/f14_knobs.json` = F13 com máximo 4.
  - Layout:
    - `.text` 1.760 B em `0xC002CB40` (folga 352);
    - `.cabir_ui` 384 B, `.cabir_ir` 240 B e `.cabir_banco` 9.944 B na seção nova (10.576 de 10.952 B; completada até 0xF3000).
  - **[VERIFICADO na imagem]**
    - banco v2: n = 5, ini = 0/1024/2048/3072/4096, npts = 1024×4 + 512; amostras, somas e nomes conferem;
    - IRs 0–3 idênticos aos da F13;
    - knob máximo 4;
    - a entrada do Bomber difere da F13 só no p24 e no máximo do knob;
    - todos os saltos diretos caem no próprio CabIR; firmware referenciado: `0xC000BBA0`, `0xC000EB58`, `0xC00419CC`, `0xC00D7DD8`;
    - Z-Organ, nomes de CAB, M-Filter e Bomber depois de `0xC002D380` originais;
    - lançador ok.
  - Saída: `<saidas>\cabir_f14_5irs\` (BIN `6b42b946…44c6`).
  - Para regerar (Git Bash com `MSYS_NO_PATHCONV=1`):
    - `build_cabir_secao.py cabir/cabir_f14.c --formato 2 --extra cabir/ui_stubs.asm --banco "cabir/ir_marshall.h=IR/MARSHALL/G12,cabir/ir_orange.h=IR/ORANGE/V30,cabir/ir_mesa_os.h=IR/MESA/OS 4x12,cabir/ir_jcm900_nt2.h=IR/JCM900/NT2,cabir/ir_matchless_512.h=IR/MATCHLESS/2x12" --arte cabir/arte_cabir.rle --knobs cabir/f14_knobs.json --codigo-bomber --saida cabir/f14_cabir.json --secao cabir/f14_secao.bin`;
    - depois `g3_rebuild_image.py <updater> <saida> --alteracoes cabir/f14_cabir.json --secao-nova C0108000=cabir/f14_secao.bin`.
- **[VERIFICADO no pedal, 29/11] F14 GRAVADA E FUNCIONANDO** (5 IRs, o 5º com 512 pontos). Versão no pedal: **F14**.

---

## ESTADO ATUAL (fim de 29/11/2026, F14): LER PRIMEIRO

- **No pedal:** `<saidas>\cabir_f14_5irs\` (BIN `6b42b946…44c6`, aprovada).
  - **CabIR no lugar do Bomber (ID 9):** entrada = configuração aprovada no Z-Organ (custo 23,28). Knobs: IR (0–4), HPF, LPF, Level. FIR mono de 1024 coeficientes. Arte própria. Nomes de 3 linhas desenhados pelo próprio CabIR.
  - IRs: 0 Marshall G12, 1 Orange 4x12 V30, 2 Mesa OS 4x12 SM57, 3 JCM900 NT2 (1024 pontos cada) e 4 Matchless 2x12 G12H30 (512 pontos, completado com zeros).
  - Código de áudio (1.760 B) na área da rotina do Bomber (`0xC002CB40`, folga 352 B).
  - Seção AIS nova em `0xC0108000`: interface (`.cabir_ui`), filtros, banco formato 2 (mágico + soma; se falhar, sinal limpo), nomes e arte. 10.576 de 10.952 B: **cheia** com a margem atual.
  - **Originais:** Z-Organ, M-Filter, todos os CABs e o resto do firmware. Único efeito sacrificado: o Bomber.
- **Para regerar a F14:** comandos na entrada da Fase 14 (acima), com `MSYS_NO_PATHCONV=1` no Git Bash. Ambiente: venv no scratchpad (numpy, scipy, matplotlib, pefile, pillow, soundfile); `C6000_CGT` = CGT em Downloads; `CABIR_TMP` = scratchpad.
- **Ferramentas:**
  - `cabir/build_cabir_secao.py` (`--formato 2`, `--codigo-bomber`);
  - `cabir/make_ir_header.py` (`--n 512|1024`);
  - `g3_rebuild_image.py --secao-nova` (completa a imagem até o fim 0xF3000: **obrigatório**, porque um fim em 0xF2108 travou o carregador);
  - `g3_atualizar.py` (limite 0xF3000);
  - `g3_confere_dump.py`.
- **Recuperação:** POWER OFF, ▼+▲ + USB e gravar uma imagem conhecida (F14, F13, F9 ou o updater original). Provado em 29/11. Fios do CH341A dessoldados; dumps em `Dump\` e `<dumps>\`.
- **Para trocar IRs:** gerar o header (`make_ir_header.py`, 512 ou 1024), ajustar a lista do `--banco` (máximo 5; o espaço disponível manda: hoje 4×1024 + 1×512) e o máximo do knob (campo +0x0A do registro IR, `f14_knobs.json`).
- **Ideias descartadas (29/11):** esconder entradas da lista, regra exata do travamento no fim da imagem, restaurar os patches antigos.
- **29/11: repositório público novo `stompsmith`** (git init, branch `main`, **sem commit ainda**). Decisão: repositório próprio, não fork do ZoomMultistompZDL; vai abranger G3 e G5 (`g3/`, `g5/`).
  - Contém só código e docs: scripts `g3_*.py`, `cabir/` (F14: `cabir_f14.c`, `cabir_banco2.h`, `filtros.h`, `ui_stubs.asm`, `f14_knobs.json`, builds e geradores), os dois mapas de efeitos, READMEs, `THIRD_PARTY.md`, `requirements.txt`. Nada de firmware, dumps, `.bin`, `.wav`, `ir_*.h` nem arte gerada (`.gitignore`).
  - Caminhos pessoais removidos: `G3_SECOES` (padrão `g3/work/secoes_2.10`), `C6000_CGT` (padrão `~/Downloads/...`), `G3_IMAGENS`.
  - **[VERIFICADO]** A cópia limpa reproduz a F14 byte a byte (arte, seção, JSON e BIN `6b42b946…44c6`).
  - **[VERIFICADO]** O LICENSE do ZoomMultistompZDL tem uma seção "SCOPE": o MIT cobre só o trabalho do Roman Rusinov; o upstream `repeat98` não tem licença. `firmware/wrap_for_dis6x.py` é do `repeat98`, então `g3_wrap_for_dis6x.py` (e `make_probe_blobs.py`, que só servia a ele) ficaram **fora** do repositório. RLE (`tools/cover_art.js`) e fonte 3x5 (`tools/cover_editor.html`) são do Roman (MIT), creditados.
- **29/11: commit inicial do stompsmith** (`e5df43f`, 33 arquivos). Licença MIT, README bilíngue, diário fora do repositório, coautor Claude no commit. Ainda não publicado no GitHub.
- **29/11: stompsmith, 2º commit:** `g3/docs/hardware/backup-flash.md` + 3 fotos de `Pontos na placa/` (134212 anotada, 134237, 134240), em JPEG 1050x1400, sem EXIF. As de `Fotos dos Cis/` ficaram fora.
- **PRÓXIMO (combinado em 29/11 para o dia seguinte):** interface gráfica no stompsmith para fazer tudo em um lugar: extrair o updater, escolher os IRs e os nomes, gerar a imagem e gravar. Falta decidir a tecnologia e o escopo.
- **04/12: NAM na G3, fase de viabilidade (imagem gerada, NÃO gravada).** Pedido: "captura NAM v2 line" = capturas **A2 Lite** (WaveNet de 3 canais, 1.871 pesos), começando pela G3, só viabilidade.
  - Base: engine 0.26 do NAM Loader do ZoomMultistompZDL (commit `e91fd48`): `tools/nam_prototype` (`generate_block` + `exact_rings`, interleave + regacc), sem tone stack e gate. Na MS-70CDR: ~15.100 ciclos emulados por callback de 8 amostras, contra ~18.600 disponíveis; custo declarado 194 de ~228.
  - **[VERIFICADO] Tamanhos (cl6x -mv6740):** engine completa = 10.656 B de código + 7.484 B de pesos + ~3,7 KB de tabelas (tone stack 3.060, gate 404); só o núcleo = 7.040 B de código + 7.760 B de constantes. Estado ~88 KB.
  - **[VERIFICADO] Não cabe junto com o CabIR:** a seção nova (10.952 B) está cheia com a F14. A área do HD Reverb na L2 (`0x1180F7C0`) só é exclusiva até `0x11810FC0` (~6 KB): `0x11810FC0` é chamada pelos dois motores de amp (`0x11812218` e `0x11812538`).
  - **Decisão (usuário): imagem de teste sem o CabIR.** `g3/nam/nam_g3.c` + `g3/nam/build_nam.py`:
    - entrada do Bomber (ID 9) = "NAM" com a configuração do CabIR (OnOff/descritor/init do Z-Organ, custo 23,28 de propósito); knobs Input (50 = unitário), Mix, Level (100 = saída da rede);
    - código + tabelas na seção nova (8.156 B no teste com modelo sintético);
    - pesos float32 (bit a bit iguais aos do `.nam`) em 3 pedaços: Z-Organ `0xC001DEE0` (896), M-Filter `0xC001FA60` (832), Bomber `0xC002CB40` (143); copiados para a memória de trabalho do slot no carregamento, com soma; se falhar, sinal limpo;
    - Z-Organ e M-Filter → "Vazio"/"Vazio2", p24 → `nam_empty` (sinal limpo com o ganho do THRU);
    - estado (`NamState`, com os pesos) na memória de trabalho (SDRAM, 441.000 B). **Ponto aberto:** na MS-70CDR o estado cabia no cache L2; aqui a velocidade da SDRAM é o principal risco.
  - **[VERIFICADO]** Com um modelo sintético: build sem chamadas externas (só `knob01` e `nam_copy_weights`, internas), loops do kernel com software pipelining; `g3_rebuild_image.py` aceita as 11 alterações e completa a imagem até 0xF3000.
  - **[NÃO TESTADO]** Execução real: não há compilador C no host nem o emulador (Ziddle) da referência. A única mudança no kernel validado é ler os pesos de `s->wram` em vez de `.const`.
  - **PRÓXIMO:** gerar a imagem com uma captura A2 Lite de verdade e seguir o plano de teste de `g3/nam/README.pt-BR.md` (boot, NAM sozinho, folga somando efeitos de custo conhecido). Se estalar sozinho: kernel Eco (6/8) ou estado na L2.
- **[VERIFICADO no pedal, 06/12] NAM + IR: folga medida e as duas opções.** Riff tocado pela pedaleira (saída de fones da interface → INPUT) e gravado pela USB; detector de estalos validado com falhas inseridas (6/6). Tabelas completas em `Zoom\nam_teste\testes_audio\RESULTADOS.md`.
  - Taxa cheia (NAM + IR ~45% do DSP): limpo com um efeito leve (até ~25: TapeEcho, Spring, Chorus, gates, delays leves); pares de ~30 no limite; drive na frente estala.
  - Meia taxa: limpo até ~65 (drive → NAM + TapeEcho; NoiseGate + T Scream → NAM + Spring = 65,2); HD Reverb estala a 65,1 (pesa mais do que declara). Timbre mais escuro: +5 dB em 0,5–2 kHz, −10 a −20 dB acima de 4 kHz. Eco 6/8 descartado (ainda estala e perde brilho).
  - **Orçamento de admissão = 210:** com o NAM declarado 172, escolhendo efeitos no próprio pedal, 209,97 aceito (Spring + Tremolo/RingMod) e 210,23 recusado (Spring + SlowATTCK); Dly+Rev 208,78 aceito, Cho+Rev 210,63 recusado. O efeito recusado fica em THRU.
  - **A admissão só vale na escolha pelo pedal:** patch mandado por MIDI (modo editor ligado ou não) ou chamado da memória não é conferido; uma cadeia de 229 tocou (Tremolo no slot 6 medido pelo áudio). O editor do app tem que segurar a soma.
  - `build_nam.py --option full|eco`: custo declarado 182 / 148 (= 210 − folga 28 / 62).
