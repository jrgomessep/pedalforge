# Loader (Zoom G3 e G5)

[English](README.md) · **Português**

Esta pasta é o **motor** do programa PedalForge (`app/`): lê o updater oficial da Zoom, processa os IRs, monta a imagem do CabIR, valida e grava na pedaleira pela USB. As telas que o usam estão na página **Firmware** do PedalForge; a janela antiga da 1.x (**Loader Zoom**) e os `.bat` dela não existem mais. Abra o programa com o `PedalForge.bat` (na primeira vez ele cria o ambiente Python do projeto, `.venv`, e instala as dependências) ou com o `PedalForge.exe`.

O motor também funciona sem o programa, pela linha de comando (`core.py`, `update.py`, `zoom_usb.py`, abaixo). A pasta continua se chamando `loader` (e a pasta `Loader Zoom` no `.zip` da release) porque as instalações 1.x só se atualizam para um `.zip` com esse nome.

## G3 ou G5: reconhecida pelo updater

É um motor só para as duas pedaleiras. Ele reconhece a pedaleira pelo updater oficial que você indica (SHA-256), e todo o resto segue daí:

| | G3 (G3v2/G3X System 2.10) | G5 (System 1.20) |
|---|---|---|
| Updater oficial | `Zoom G3v2 G3X System v2.10 Updater.exe` | `Zoom G5 System v1.20 Updater.exe` |
| CabIR | no lugar do **Bomber**, knobs IR/HPF/LPF/Level | igual |
| Seção nova | 10.952 B (limite da flash `0xF3000`) | 30.068 B (a janela de RAM livre; a imagem termina na flash em `0x136000`) |
| IRs de 1024 pontos | 4 (+1 de 512) | **14** |
| Display | arte do CabIR (na seção nova) | arte do CabIR com os knobs (por cima da arte do Bomber, sem ocupar a seção); os nomes dos IRs aparecem no knob |
| Modo de atualização | POWER em OFF, segurar os dois PATCH SELECT (▼ ▲), conectar o USB | POWER em OFF, USB conectado, segurar os pedais **1 e 2**, ligar o POWER |

As duas foram gravadas e **testadas num pedal real** (G3 e G5, 29/11/2026).

**A G5 aparece como "ZOOM G3 Series" na USB**, mas no modo de atualização ela responde com o próprio ID de modelo (a G3 responde `0x5A`; o updater da G5 aceita `0x55`, `0x56` e `0x5B`). O loader grava pela USB sozinho (`zoom_usb.py`) e para antes de apagar qualquer coisa se o modelo não for aquele para o qual a imagem foi feita. Ele também recusa uma imagem feita para uma pedaleira com o updater da outra.

## Como usar

No programa, abra a página **Firmware**: aponte **Configurações** para o updater oficial (o SHA-256 é conferido, a pedaleira é reconhecida e o caminho lembrado), adicione IRs `.wav` para o **CabIR** (ordem = posição no knob IR, nome de 3 linhas, pontos 256/512/768/1024, canal, igualar volume, cortar o silêncio do início) ou use **IR no lugar de um CAB** (troca um dos 22 gabinetes dos amps por uma aproximação de um IR, sem ocupar espaço na seção nova). O medidor mostra quanto cada IR ocupa na seção nova (um IR de 1024 pontos = 2.048 B, 512 = 1.024 B, 256 = 512 B) e a geração fica bloqueada se não couber. **Gerar imagem** cria o `bin_resource_mod.bin`, o `report.json` e o arquivo do projeto; **Gravar** confere a imagem com a pedaleira e grava pela USB, com barra de progresso (o updater da Zoom não abre). **Instalar no Edit&Share** está em [`editshare/`](../editshare/README.md). Passo a passo completo no [README principal](../README.md#português).

Os IRs não ficam no repositório; cada um usa os seus. Trocar o updater para a outra pedaleira descarta a última imagem: gere de novo antes de enviar.

Faça o backup da flash antes da primeira gravação ([G3](../g3/docs/hardware/backup-flash.md), [G5](../g5/README.md)).

## Enviar um .bin sem o programa

`Update Zoom.bat` (ou `python loader/update.py <bin> --updater <updater oficial>`) valida um `.bin` contra a pedaleira do updater (stream AIS, limite da flash, o `report.json` ao lado) e grava pela USB. `--official` abre uma cópia do updater da Zoom com a imagem (o jeito antigo); `--build-only saida.exe` só monta essa cópia.

## Gravação pela USB (`zoom_usb.py`)

O mesmo protocolo SysEx dos updaters da Zoom (lido dos updaters da G3 2.10 e da G5 1.20, que têm o mesmo código): pedido de identidade, início (`01`: a pedaleira apaga a flash; status `0x0B` = fora do modo de atualização), a imagem em blocos de 4 KB a partir de `0x25000` na flash (`02` + endereço + tamanho + dados empacotados de 8 para 7 bits + CRC32, cada um confirmado, até 6 repetições) e fim (`04`). O carregador (flash `0x0..0x25000`) nunca é gravado, então uma gravação interrompida se resolve gravando de novo no modo de atualização. `python loader/zoom_usb.py identify` mostra o que a pedaleira responde; `tests/test_zoom_usb.py` confere o protocolo contra uma pedaleira simulada.

Testado numa G3 real (05/12/2026): gravada pela linha de comando e pela janela do loader antigo, 206 blocos sem nenhuma repetição. A G5 ainda não foi gravada por esse caminho. Uma mensagem enviada logo depois de abrir a porta USB se perde, então as portas esperam 0,5 s e o pedido de identidade se repete a cada 2 s até a pedaleira responder.

## Arquivos

| Arquivo | Função |
|---|---|
| `core.py` | Núcleo (sem janela): lê o updater, processa IRs, calcula espaço, ajusta CABs e chama o montador da pedaleira (`g3/g3_rebuild_image.py` ou `g5/g5_image.py`). `python core.py projeto.json <updater> <saida>` gera pela linha de comando. |
| `pedals.py` | As pedaleiras suportadas e o que muda entre elas (modelo, endereços, mapa da flash, modo de atualização). |
| `update.py` | Valida um `.bin` e grava pela USB (ou abre o updater oficial com ele, `--official`). |
| `zoom_usb.py` | Grava uma imagem de firmware na pedaleira pela USB MIDI, sem o updater da Zoom. |
| `i18n.py` | Idioma das mensagens do motor (português/inglês); `python i18n.py` confere se todo texto tem tradução. |

As configurações (updater, pastas, idioma, última pedaleira) ficam em `%APPDATA%\pedalforge\loader.json`. Se ele ainda não existir, as configurações de antes da troca de nome (`%APPDATA%\stompsmith\loader.json`) ou do loader antigo da G3 (`g3_loader.json`) são lidas uma vez.
