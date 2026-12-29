# Código e referências de terceiros

## ZoomMultistompZDL (fork de Roman Rusinov)

- Repositório: https://github.com/themanro/ZoomMultistompZDL
- Licença: MIT. Pela seção "SCOPE" do LICENSE deles, a licença cobre só o trabalho original do fork (`src/custom/`, `tools/`, `docs/`, `graphics/`). O material herdado do upstream `repeat98/ZoomMultistompZDL` não tem licença, e **nada dele é usado aqui**.

Partes deste projeto que vêm do trabalho coberto pelo MIT:

| Arquivo | O que veio de lá |
|---|---|
| `g3/cabir/zoom_rle.py` | Formato RLE das telas da Zoom, conforme `tools/cover_art.js`. |
| `g3/cabir/make_art.py` | Fonte 3x5 (a mesma de `tools/cover_editor.html`). |

O NAM da G3 (`g3/nam/`) não copia código de lá, mas usa os geradores de `tools/nam_prototype` (`generate.py`, `generate_compact.py`, `generate_block.py`, `exact_rings.py`) a partir de um clone que cada pessoa baixa: eles escrevem o kernel A2 Lite que o `g3/nam/build_nam.py` compila. O kernel segue o layout da rede do [NeuralAmpModelerCore](https://github.com/sdatkinson/NeuralAmpModelerCore) (Steven Atkinson, MIT). O `g3/nam/nam_g3.c` foi escrito para a G3; a lei do knob Input e o aquecimento imitam o comportamento do NAMLite descrito em `docs/NAM-LOADER.md`.

A ideia de um CabIR (carregador de IR de gabinete) para pedais Zoom e a abordagem híbrida FIR curto + biquads (testada em `g3/g3_cabir_sim.py`) também vêm desse projeto, a partir dos documentos em `docs/`.

Texto da licença (a parte MIT; a seção "SCOPE" completa está no repositório original):

```
MIT License

Copyright (c) 2026 Roman Rusinov
Copyright (c) 2024 Jannik Assfalg (the upstream toolchain, repeat98/ZoomMultistompZDL)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## TONE3000

- Site: https://www.tone3000.com · API: https://www.tone3000.com/api (plano para desenvolvedores independentes, com "Powered by TONE3000" e link, conforme os termos da API).
- `app/assets/tone3000/tone3000_logo.png` e `t3k_logo.png`: logos oficiais do pacote de marca do TONE3000 (https://www.tone3000.com/TONE3000%20Logos.zip), sem alteração. Marca do TONE3000; não indica parceria nem endosso.
- `app/tone3000.py` usa só a chave publicável do PedalForge (OAuth 2.0 com PKCE); cada pessoa entra com a própria conta. As capturas e IRs baixados pertencem aos criadores, sob a licença de cada tom, guardada em `tone3000.json` ao lado dos arquivos.

## Ferramentas externas (não incluídas)

- **TI C6000 Code Generation Tools 8.5.0.LTS** (`cl6x`, `dis6x`): compilador e disassembler da Texas Instruments. Cada pessoa baixa e instala por conta própria.
- **Updater oficial da Zoom**: firmware e ferramenta de gravação são da Zoom Corporation. Não são distribuídos aqui; os scripts trabalham a partir do arquivo que cada pessoa baixa.

## zoom-g6-control (Zoom G6)

- Repositório: https://github.com/emapasq/zoom-g6-control
- Licença: MIT, Copyright (c) 2026 emapasq (texto em `LICENSE` lá).

| Arquivo | O que veio de lá |
|---|---|
| `g6/effects.json` | Tabela de efeitos da G6 2.00 (nome, carga, blocos e parâmetros), convertida de `patch_format.md`. Os IDs vêm do [zoom-zt2](https://github.com/mungewell/zoom-zt2) (MIT, Copyright (c) 2019 mungewell). |
| `g6/ptcf.py`, `g6/g6_read.py`, `g6/g6_patch.py`, `g6/g6_control.py` | Escritos para o PedalForge a partir da documentação do formato de patch e dos comandos de leitura, de gravação de patch e de edição ao vivo (`patch_format.md`, `COMMANDS.md`). |

## stomphacks (efeitos .ZD2)

- Repositório: https://github.com/thammer/stomphacks
- Licença: MIT (texto em `LICENSE` lá).
- `g6/zd2.py`, `g6/build_effect.py` e `g6/effects/`: escritos para o PedalForge com base na documentação do formato e da interface de áudio (`docs/zd2-format.md`, `docs/zd2-abi.md`) e nas opções do linker; conferidos nos efeitos originais da G6. Nenhum código ou desenho da Zoom foi copiado.
- `g6/nam/`: os efeitos NAM LOADER e NAM LITE já compilados por `g6/build_nam.py` a partir de `g6/effects/nam_g6.c` e do kernel gerado pelo ZoomMultistompZDL (MIT, acima). Não levam nenhuma captura.
- `g6/knobs.json`: nome, valor máximo e valor padrão dos botões de cada efeito original da G6 2.00 (só os nomes e os números).
- `g6/loads.json`: a carga de DSP que cada efeito original da G6 2.00 declara (só os números).
