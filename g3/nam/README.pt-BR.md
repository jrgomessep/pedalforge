# NAM na G3 (teste de viabilidade)

[English](README.md)

**Experimental.** Monta uma imagem da G3 2.10 com uma captura do [Neural Amp Modeler](https://www.neuralampmodeler.com/) como efeito, para descobrir se o DSP da G3 consegue rodar um modelo NAM em tempo real. Ainda não é um loader: uma captura por imagem, e a imagem **não tem o CabIR**.

## O que faz

- **Formato da captura:** só A2 Lite (WaveNet, 3 canais, 1.871 pesos), o mesmo formato do NAM Loader do [ZoomMultistompZDL](https://github.com/themanro/ZoomMultistompZDL). Um `.nam` do tipo `SlimmableContainer` é aceito se o primeiro submodelo for o Lite. Redes maiores e LSTM são recusadas.
- **Kernel:** gerado a partir da captura pelo `tools/nam_prototype` do ZoomMultistompZDL (kernel em blocos com anéis exatos, engine 0.26, sem o tone stack e o gate). Ele tocou em taxa cheia numa MS-70CDR, usando 194 das ~228 unidades do DSP daquela pedaleira. Se ele cabe na G3 é o que este teste descobre.
- **Efeito:** "NAM" no lugar do **Bomber** (ID 9), com a configuração que o CabIR usa. Knobs:

  | Knob | Faixa | |
  |---|---|---|
  | Input | 0–100 | 50 = ganho unitário. Abaixo de 50 o ganho cai rápido (25 ≈ −12 dB, 10 ≈ −28 dB), para capturas de muito ganho. Até 2× em 100. |
  | Mix | 0–100 | 0 = só o sinal limpo (a rede para), 100 = só a captura. |
  | Level | 0–150 | 100 = saída da captura sem mudança. |

  Mono: (L+R)/2 → rede → as duas saídas. Uma captura de 48 kHz roda nos 44,1 kHz da G3 sem conversão de taxa, como na MultiStomp, então o timbre muda um pouco. Depois de ligado, o efeito fica limpo por uns 0,2 s enquanto a rede aquece.
- **Onde fica cada coisa:**
  - código e tabelas pequenas: a seção AIS nova em `0xC0108000` (cerca de 8 KB de 10.952 B);
  - pesos (float32, bit a bit iguais aos do `.nam`): divididos nas antigas rotinas de áudio do **Z-Organ**, do **M-Filter** e do **Bomber**, e copiados para a memória de trabalho do slot (SDRAM) quando o efeito carrega, com checksum. Se o checksum falhar, o efeito deixa passar o sinal limpo;
  - estado da rede (~88 KB): a memória de trabalho do slot (441.000 B).
- **O que se perde nesta imagem:** CabIR, Bomber, Z-Organ e M-Filter. Z-Organ e M-Filter aparecem como **"Vazio"** e **"Vazio2"** e só deixam o sinal passar. Patches que usavam esses efeitos passam a tocar os substitutos.
- **Duas opções (`--option`), medidas numa G3 2.10 em 06/12/2026** com um riff tocado pela pedaleira e gravado pela USB:
  - `full` (padrão, "Completa"): a captura a 44,1 kHz. NAM + IR usa cerca de 45% do DSP; um efeito leve (até ~25, ex.: TapeEcho, Spring, Chorus, um gate) toca limpo, dois de ~30 ficam no limite, um drive na frente estala. Custo declarado **182**.
  - `eco` ("Econômica"): a rede em meia taxa. Mais escura (o EQ da captura desce perto de uma oitava: +5 dB em 0,5–2 kHz, −10 a −20 dB acima de 4 kHz), mas um drive na frente e mais dois ou três efeitos tocam limpos até ~65 (o HD Reverb estala a 65). Custo declarado **148**.
  - Custo = orçamento de admissão (210: 209,97 aceito, 210,23 recusado) − a folga para os outros efeitos (28 / 62). A pedaleira só confere isso quando o efeito é escolhido nela mesma: patch carregado por MIDI ou da memória não é conferido (uma cadeia de 229 tocou), então o editor também precisa segurar a soma. `--cost` substitui o valor.

## Como montar

O jeito simples é o app: **Firmware → NAM** escolhe a captura, a opção e os IRs, gera e grava a imagem.

Pela linha de comando, você precisa do ambiente Python do projeto, das seções 2.10 extraídas (`g3/work/sections_2.10`) e de um `.nam` A2 Lite (por exemplo do [TONE3000](https://www.tone3000.com/)). **Não precisa de compilador:** o código compilado é o mesmo para qualquer captura A2 Lite, então ele vem pronto em `templates/` (um molde por opção, com e sem IRs). A montagem só preenche os pesos, a soma de conferência, as tabelas dos gabinetes, os knobs e o custo.

```sh
cd g3
python nam/build_nam.py <captura.nam> --option full \
  --output <saida>/nam_changes.json --section <saida>/nam_section.bin
python g3_rebuild_image.py "<updater.exe>" <saida>/imagem \
  --changes <saida>/nam_changes.json --new-section C0108000=<saida>/nam_section.bin
```

O `build_nam.py` também grava o `nam_changes.report.json` (captura, checksum dos pesos, tamanhos).

Quando o `nam_g3.c` muda, os moldes precisam ser compilados de novo, e aí sim entram o compilador TI C6000 (`C6000_CGT` ou `--cgt`) e um clone do [ZoomMultistompZDL](https://github.com/themanro/ZoomMultistompZDL) (`--zdl-repo` ou `ZOOM_ZDL_REPO`), que gera o kernel:

```sh
python nam/build_nam.py <qualquer A2 Lite.nam> --zdl-repo <ZoomMultistompZDL> --option full \
  --make-template nam/templates/nam_full.json            # e nam_eco, e os dois com --ir <um .wav>
```

`--compile` monta compilando na hora em vez de usar o molde. As imagens de teste (`--probe`, `--steps`) sempre compilam. Conferido em 06/12/2026: a mesma captura montada pelo molde e compilada do zero dá a imagem idêntica byte a byte. Grave o `bin_resource_mod.bin` como descrito no [README da G3](../README.pt-BR.md). Para voltar, grave o CabIR de novo (pelo loader) ou o updater oficial.

## Plano de teste

Antes, faça backup dos patches. Em cada passo, anote o que ouviu.

1. **Boot e aparência:** a pedaleira liga, o "NAM" aparece no lugar do Bomber, e "Vazio"/"Vazio2" deixam passar o sinal limpo.
2. **NAM sozinho** num patch, Input 50, Mix 100, Level 100: o som da captura, sem estalos nem falhas. Compare com Mix 0. Desligue e ligue o efeito.
3. **Tempo real:** se estalar sozinho, a G3 não dá conta da rede em taxa cheia (o próximo passo seria o kernel "Eco", que roda 6 de cada 8 amostras).
4. **Folga:** se ficar limpo sozinho, acrescente efeitos de custo conhecido, um de cada vez (coluna de custo em [`g3_effects_map_2.10.md`](../docs/g3_effects_map_2.10.md)), e anote o total em que os estalos começam. Custo real do NAM ≈ esse total − 23,28.
5. **Salvar:** salve um patch com o NAM, desligue e ligue a pedaleira.

## NAM + IR (`--ir`)

Com `--ir <arquivo.wav>` (até 7), o efeito vira **NAM + IR**: depois da rede e do Level, uma cascata de biquads faz o gabinete. Cada IR é aproximado por 6 biquads (o mesmo ajuste do `g3_cab_fit.py`: passa-altas, passa-baixas e 4 picos, só a magnitude, 0 dB entre 200 Hz e 3 kHz), seguidos pelo HPF e pelo LPF do CabIR. As tabelas ficam na sobra da área do Bomber, depois dos pesos (1.240 B, sempre com lugar para 7). Knobs a mais:

| Knob | Faixa | |
|---|---|---|
| IR | 0–N | 0 = sem gabinete, 1..N = os `--ir` na ordem dada. O display mostra o nome do IR em 3 linhas (como o CabIR: as duas chamadas da página de knobs que desenham o CAB dos amps são desviadas para `nam_cond`/`nam_draw`, em `nam_ui_stubs.asm`); 0 aparece como NO CAB. Pela linha de comando o nome sai das 3 primeiras palavras do arquivo; no app, dá para editar. |
| HPF | 0–10 | 0 desligado; 1..10 = 40..315 Hz (12 dB/oit.), como no CabIR. |
| LPF | 0–10 | 10 desligado; 0..9 = 3..12 kHz (12 dB/oit.), como no CabIR. |

O ajuste é uma aproximação. O relatório (`nam_changes.report.json`) traz o erro de cada IR: para os 5 do CabIR, o erro RMS fica entre 1,3 e 2,9 dB, e o maior erro está acima de 10 kHz. Um IR com pico forte (o JCM900 2-nt2 tem +13,5 dB) pode pedir o Level mais baixo.

Para testes: `--steps 6` (Eco 6/8, descartado: ainda estala e perde brilho) e `--steps 4` (meia taxa, a que `--option eco` usa); `--probe` mede o tempo de DSP (leia com `nam_probe_read.py`). Uma imagem `--probe` com `--ir` fica com 3 knobs, porque a sonda usa os knobs 4..8, e toca o IR/HPF/LPF fixo de `--probe-cab` (padrão `1,0,10`). Eco 6/8 com `--probe` e `--ir` não cabe na seção nova.

## Arquivos

| Arquivo | Para quê |
|---|---|
| `nam_g3.c` | O efeito da G3: knobs, aquecimento, cópia dos pesos, mix e a rampa de liga/desliga. Inclui o kernel gerado. |
| `build_nam.py` | Lê o `.nam`, ajusta os IRs e monta as alterações a partir do molde (`assemble`, usado pelo app); `--make-template` compila o molde. |
| `templates/` | Os moldes compilados: `nam_full`, `nam_eco` e os dois com IRs (`_ir`, até 7). |
| `nam_probe_read.py` | Lê a sonda (`--probe`) pelos dumps de patch; `--setup` monta um patch de teste por MIDI e restaura o original. |
