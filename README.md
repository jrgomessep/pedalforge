# PedalForge

[English](#english) · [Português](#português)

---

## English

**Unofficial** tools to study and modify the firmware of Zoom G-series multi-effects pedals.

| Pedal | Status |
|---|---|
| **G3** (classic, firmware 2.10) | Working: a **CabIR** effect (cabinet IR, 1024-tap FIR, 5 IRs) replaces the Bomber effect. Flashed and tested on a real unit. See [`g3/`](g3/README.md). |
| **G5** (firmware 1.20) | Working: the same **CabIR** in place of Bomber, with up to **14 IRs**, and IRs in place of CABs. Flashed and tested on a real unit. See [`g5/`](g5/README.md). |

**MIDI control:** [`midi/`](midi/README.md) switches effects, knobs and patches of a G3 from the PC over USB.

**The easy way:** the **Loader Zoom** window builds CabIR with your own IRs and sends it to the pedal. It recognizes the G3 or the G5 from the official updater you point it to. See [`loader/`](loader/README.md).

### Installation

You need a Windows PC, a USB cable for the pedal, and some cabinet IRs in `.wav` format.

1. **The loader**, in one of two ways:
   - **Ready to use (recommended):** download `PedalForge-<version>-win64.zip` from [Releases](https://github.com/jrgomessep/pedalforge/releases/latest) and extract it to a folder of yours (for example `Documents\PedalForge`; avoid folders that need administrator rights, like `C:\Program Files`). Nothing else to install. The `.zip` contains no Zoom files. The `.exe` is not digitally signed, so the first time Windows may show "Windows protected your PC": click **More info → Run anyway**. The `.sha256` file next to the `.zip` lets you check the download.
   - **From the source code:** install **Python 3.12 or newer** from [python.org](https://www.python.org/downloads/windows/) with the default options (they include the `py` launcher and Tkinter), then download this project as a ZIP (Code → Download ZIP) or clone it with `git clone`, again outside folders that need administrator rights. The first time you open `Loader Zoom.bat`, it creates the project's Python environment (`.venv`) and installs the dependencies (`requirements.txt`): this needs internet and takes a minute or two.
2. **Zoom's official updater:** download it from Zoom's website and keep the `.exe` anywhere on the PC:
   - G3: `Zoom G3v2 G3X System v2.10 Updater.exe`
   - G5: `Zoom G5 System v1.20 Updater.exe`
3. **Back up the flash** before your first flash ([G3](g3/docs/hardware/backup-flash.md), [G5](g5/docs/hardware/backup-flash.md)).

**New versions:** when the loader opens, it asks GitHub whether there is a newer release (nothing about you is sent) and, if there is, shows a bar with **Update**, **What's new...**, **Not now** and **Skip this version**. **Update** downloads the new version, checks its SHA-256, closes the loader and opens it again already updated (the old version is kept until the new one opens, and is put back if anything fails). It needs the program in a folder you can write to; otherwise (e.g. `C:\Program Files`) the bar offers **Download...** instead: extract the new `.zip` over the old folder. Your settings are kept in `%APPDATA%\pedalforge`. To turn the check off, add `"check_updates": false` to `%APPDATA%\pedalforge\loader.json`.

### Usage

1. Open **`Loader Zoom.exe`** (or, from the source code, **`Loader Zoom.bat`**; if that window doesn't open, `Loader Zoom - debug.bat` opens it with a console that shows the error).
2. Pick the language at the top right (**Language**), if you want.
3. Point it to the official updater. The loader checks it, recognizes whether it's the G3 or the G5 and remembers the path.
4. **Add IRs...** and choose your `.wav` files. For each IR, adjust:
   - the order (= position on the CabIR **IR** knob), with **▲ Up** / **▼ Down**;
   - the 3-line name shown on the display (up to 6, 5 and 6 characters, no accents);
   - the taps (1024 sounds most like the original IR; 512 or 256 take less space), the channel, volume matching and trimming of the leading silence.
   The meter shows how much space is left: the G3 takes 4 IRs of 1024 taps (+1 of 512), the G5 takes 14.
5. Optional, **IR in place of a CAB** tab: replaces one of the amps' 22 cabinets with an approximation of an IR.
6. **Build .bin**: the first time, choose a folder outside the project for the output files.
7. **Send to the pedal**: put the pedal in update mode and click **Write**. The loader writes over USB by itself (Zoom's updater does not open) and shows the progress:
   - G3: with the power off, hold both PATCH SELECT (▼ ▲) and plug in the USB cable;
   - G5: with the power off and USB connected, hold foot switches **1 and 2** and turn the power on.

   The loader asks the pedal which model it is and writes nothing if it is not the pedal the image was built for.
8. On the pedal, the **CabIR** effect takes Bomber's place. The **IR** knob picks the IR, and the other knobs are HPF, LPF and Level.

To go back to the original firmware, run Zoom's official updater with the pedal in update mode (if that fails, see [`recovery/`](recovery/README.md)). **Save project** keeps the IR list for next time. More details in [`loader/`](loader/README.md).

### Possible future features

Ideas we plan to try. None of them is promised: each one depends on what the firmware and the DSP of each pedal allow.

- **CabIR on the G1 FOUR / G1X FOUR, G3n and G5n:** bring the CabIR effect to Zoom's newer pedals. They use a different firmware, so the study starts from scratch (updater format, effect structure, space in the flash).
- **NAM captures:** try to load [Neural Amp Modeler](https://www.neuralampmodeler.com/) captures (amps and pedals) on the pedal. The first step is finding out whether the pedal's DSP has enough processing power and memory to run a model, even a reduced one. **In progress on the G3:** a test image with one A2 Lite capture, not flashed yet ([`g3/nam/`](g3/nam/README.md)).

### What is (and is not) here

- **Included:** analysis scripts, the CabIR source code and the tools that build a modified image **from the official updater you download yourself**.
- **Not included:** Zoom firmware, updaters, flash dumps or prebuilt images, and no third-party IRs. Everyone uses their own files (see `.gitignore`). The release `.zip` follows the same rule.
- **Making a release:** see [`RELEASING.md`](RELEASING.md).

### Warning

Modifying firmware can brick your pedal. Use at your own risk. Before flashing anything, back up the flash chip (e.g. with a CH341A programmer) and make sure you know how to return to the original firmware through update mode. Step by step, including CH341A recovery: [`recovery/`](recovery/README.md).

"Zoom" is a trademark of Zoom Corporation. This project is not affiliated with, endorsed by or supported by Zoom Corporation.

### Credits and licence

The CabIR idea and parts of the tooling come from [ZoomMultistompZDL](https://github.com/themanro/ZoomMultistompZDL) by Roman Rusinov (MIT). Details in [`THIRD_PARTY.md`](THIRD_PARTY.md).

This project is released under the MIT licence ([`LICENSE`](LICENSE)). Developed with the help of Claude (Anthropic).

---

## Português

Ferramentas **não oficiais** para estudar e modificar o firmware de pedaleiras Zoom da série G.

| Pedal | Estado |
|---|---|
| **G3** (clássica, firmware 2.10) | Funcionando: efeito **CabIR** (IR de gabinete, FIR de 1024 pontos, 5 IRs) no lugar do Bomber. Gravado e testado num pedal real. Ver [`g3/`](g3/README.pt-BR.md). |
| **G5** (firmware 1.20) | Funcionando: o mesmo **CabIR** no lugar do Bomber, com até **14 IRs**, e IRs no lugar de CABs. Gravado e testado num pedal real. Ver [`g5/`](g5/README.md#português). |

**Controle por MIDI:** [`midi/`](midi/README.pt-BR.md) liga e desliga efeitos, mexe em knobs e troca patches da G3 pelo PC, via USB.

**O jeito fácil:** a janela do **Loader Zoom** monta o CabIR com os seus IRs e envia para a pedaleira. Ela reconhece a G3 ou a G5 pelo updater oficial que você indica. Ver [`loader/`](loader/README.pt-BR.md).

### Instalação

Você precisa de um PC com Windows, um cabo USB para a pedaleira e alguns IRs de gabinete em `.wav`.

1. **O loader**, de um destes dois jeitos:
   - **Pronto para usar (recomendado):** baixe o `PedalForge-<versão>-win64.zip` em [Releases](https://github.com/jrgomessep/pedalforge/releases/latest) e extraia numa pasta sua (por exemplo `Documentos\PedalForge`; evite pastas que pedem administrador, como `C:\Program Files`). Não há mais nada para instalar. O `.zip` não tem nenhum arquivo da Zoom. O `.exe` não tem assinatura digital, então na primeira vez o Windows pode mostrar "O Windows protegeu o computador": clique em **Mais informações → Executar assim mesmo**. O arquivo `.sha256` ao lado do `.zip` serve para conferir o download.
   - **Pelo código-fonte:** instale o **Python 3.12 ou mais novo** pelo [python.org](https://www.python.org/downloads/windows/) com as opções padrão (elas incluem o `py` e o Tkinter) e baixe este projeto como ZIP (Code → Download ZIP) ou clone com `git clone`, também fora de pastas que pedem administrador. Na primeira vez que você abre o `Loader Zoom.bat`, ele cria o ambiente Python do projeto (`.venv`) e instala as dependências (`requirements.txt`): isso precisa de internet e leva um ou dois minutos.
2. **Updater oficial da Zoom:** baixe no site da Zoom e guarde o `.exe` em qualquer lugar do PC:
   - G3: `Zoom G3v2 G3X System v2.10 Updater.exe`
   - G5: `Zoom G5 System v1.20 Updater.exe`
3. **Faça o backup da flash** antes da primeira gravação ([G3](g3/docs/hardware/backup-flash.pt-BR.md), [G5](g5/docs/hardware/backup-flash.pt-BR.md)).

**Versões novas:** ao abrir, o loader pergunta ao GitHub se existe uma release mais nova (nada sobre você é enviado) e, se existir, mostra uma faixa com **Atualizar**, **Ver novidades...**, **Agora não** e **Pular esta versão**. **Atualizar** baixa a versão nova, confere o SHA-256, fecha o loader e abre de novo já atualizado (a versão antiga fica guardada até a nova abrir e volta se algo falhar). Isso precisa do programa numa pasta em que você pode gravar; se não (por exemplo `C:\Program Files`), a faixa oferece **Baixar...**: extraia o `.zip` novo por cima da pasta antiga. As suas configurações ficam em `%APPDATA%\pedalforge`. Para desligar a verificação, acrescente `"check_updates": false` em `%APPDATA%\pedalforge\loader.json`.

### Uso

1. Abra o **`Loader Zoom.exe`** (ou, pelo código-fonte, o **`Loader Zoom.bat`**; se essa janela não abrir, o `Loader Zoom - debug.bat` abre ela com um console que mostra o erro).
2. Se quiser, escolha o idioma no canto superior direito (**Idioma**).
3. Indique o updater oficial. O loader confere o arquivo, reconhece se é a G3 ou a G5 e lembra o caminho.
4. Clique em **Adicionar IRs...** e escolha os seus `.wav`. Para cada IR, ajuste:
   - a ordem (= posição no knob **IR** do CabIR), com **▲ Subir** / **▼ Descer**;
   - o nome de 3 linhas que aparece no display (até 6, 5 e 6 caracteres, sem acentos);
   - os pontos (1024 fica mais parecido com o IR original; 512 ou 256 ocupam menos), o canal, a igualação de volume e o corte do silêncio inicial.
   O medidor mostra quanto espaço sobra: a G3 cabe 4 IRs de 1024 pontos (+1 de 512) e a G5 cabe 14.
5. Opcional, aba **IR no lugar de um CAB**: troca um dos 22 gabinetes dos amps por uma aproximação de um IR.
6. **Gerar .bin**: na primeira vez, escolha uma pasta fora do projeto para os arquivos gerados.
7. **Enviar para a pedaleira**: coloque a pedaleira em modo de atualização e clique em **Gravar**. O próprio loader grava pela USB (o updater da Zoom não abre) e mostra o progresso:
   - G3: com ela desligada, segure os dois PATCH SELECT (▼ ▲) e ligue o cabo USB;
   - G5: com ela desligada e o USB conectado, segure os footswitches **1 e 2** e ligue.

   O loader pergunta à pedaleira qual é o modelo e não grava nada se não for a pedaleira para a qual a imagem foi feita.
8. Na pedaleira, o efeito **CabIR** fica no lugar do Bomber. O knob **IR** escolhe o IR, e os outros knobs são HPF, LPF e Level.

Para voltar ao firmware original, rode o updater oficial da Zoom com a pedaleira em modo de atualização (se não der certo, veja [`recovery/`](recovery/README.pt-BR.md)). **Salvar projeto** guarda a lista de IRs para a próxima vez. Mais detalhes em [`loader/`](loader/README.pt-BR.md).

### Possíveis recursos futuros

Ideias que pretendemos tentar. Nenhuma delas é garantida: cada uma depende do que o firmware e o DSP de cada pedaleira permitem.

- **CabIR na G1 FOUR / G1X FOUR, G3n e G5n:** levar o efeito CabIR para as pedaleiras mais novas da Zoom. Elas usam outro firmware, então o estudo começa do zero (formato do updater, estrutura dos efeitos, espaço na flash).
- **Capturas NAM:** tentar carregar capturas do [Neural Amp Modeler](https://www.neuralampmodeler.com/) (amps e pedais) na pedaleira. O primeiro passo é descobrir se o DSP da pedaleira tem processamento e memória para rodar um modelo, mesmo que reduzido. **Em andamento na G3:** uma imagem de teste com uma captura A2 Lite, ainda não gravada ([`g3/nam/`](g3/nam/README.pt-BR.md)).

### O que este repositório tem (e o que não tem)

- **Tem:** scripts de análise, o código do CabIR e as ferramentas que montam uma imagem modificada **a partir do updater oficial que você baixa**.
- **Não tem:** firmware, updaters, dumps ou imagens prontas da Zoom, nem IRs de terceiros. Cada pessoa usa os próprios arquivos (ver `.gitignore`). O `.zip` da release segue a mesma regra.
- **Gerar uma release:** ver [`RELEASING.md`](RELEASING.md#português).

### Aviso

Modificar firmware pode deixar o pedal inutilizável. Use por sua conta e risco. Antes de qualquer gravação, faça um backup da flash (por exemplo com um programador CH341A) e saiba como voltar ao firmware original pelo modo de atualização. Passo a passo, incluindo a recuperação com CH341A: [`recovery/`](recovery/README.pt-BR.md).

"Zoom" é marca da Zoom Corporation. Este projeto não tem relação com a Zoom, nem aprovação ou suporte dela.

### Créditos e licença

A ideia do CabIR e partes das ferramentas vêm do [ZoomMultistompZDL](https://github.com/themanro/ZoomMultistompZDL), de Roman Rusinov (MIT). Detalhes em [`THIRD_PARTY.md`](THIRD_PARTY.md).

Este projeto usa a licença MIT ([`LICENSE`](LICENSE)). Desenvolvido com auxílio do Claude (Anthropic).
