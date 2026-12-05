# Loader (Zoom G3 e G5)

[English](README.md) · **Português**

`Loader Zoom.bat` (na raiz do projeto, ou `python loader/loader.py`) monta o **CabIR** com os **seus** IRs, sem compilador e sem linha de comando. Na primeira vez ele cria o ambiente Python do projeto (`.venv`) e instala as dependências. `Loader Zoom - debug.bat` abre o mesmo loader com um console que mostra o registro e os erros completos, útil para diagnosticar problemas.

A janela está em português e em inglês: escolha em **Idioma**, no canto de cima à direita (na primeira vez ela segue o idioma do Windows). Ao lado, **Tema** alterna entre Sistema (segue o Windows), Claro e Escuro.

## G3 ou G5: reconhecida pelo updater

É um loader só para as duas pedaleiras. Ele reconhece a pedaleira pelo updater oficial que você indica (SHA-256), e todo o resto segue daí:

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

1. Aponte o updater oficial (o loader confere o SHA-256, reconhece a pedaleira e lembra o caminho).
2. Adicione IRs `.wav` de qualquer pasta. Para cada um você define a ordem (= posição no knob IR), o nome de 3 linhas (até 6, 5 e 6 caracteres: na G3, a linha do meio com mais de 5 invade o elemento vizinho no display; o nome sugerido vem das 3 primeiras palavras do arquivo), os pontos (256, 512, 768 ou 1024), o canal, se iguala o volume e se corta o silêncio do início. O gráfico compara o IR inteiro com o que vai para o pedal e mostra quanto da cauda se perde.
3. O medidor mostra quanto cada IR ocupa na seção nova (IR de 1024 pontos = 2.048 B, de 512 = 1.024 B, de 256 = 512 B) e quanto sobra. Se não couber, ou se houver mais IRs do que a pedaleira aceita, o botão de gerar fica bloqueado.
4. **Gerar .bin** salva `bin_resource_mod.bin`, `report.json` e `loader_project.json` numa pasta fora do projeto. A pasta é escolhida na primeira vez e depois reaproveitada (ela aparece ao lado do botão; **Trocar pasta...** muda). **Enviar para a pedaleira** confere a imagem com a pedaleira e grava pela USB, com barra de progresso (o updater da Zoom não abre; o updater oficial continua necessário como fonte do firmware original).
5. **Instalar no Edit&Share...** (G3 e G5, se o Zoom Edit&Share estiver instalado): depois de gravar, faz o Edit&Share mostrar o CabIR com os nomes dos IRs deste banco. O Windows pede permissão de administrador. Detalhes em [`editshare/`](../editshare/README.md#português).

**IR no lugar de um CAB** é a segunda aba: troca a resposta de um dos 22 gabinetes dos amps (CAB 0–21) por uma aproximação de um IR. A G3 e a G5 têm os mesmos 22 CABs. Não ocupa espaço na seção nova, mas o CAB só tem 6 filtros, então a aba mostra no gráfico o CAB original, o IR e o ajuste (com o erro RMS). O ajuste leva de 5 a 15 s por IR. O rótulo do CAB no display pode ficar como está ou usar textos que já existem no firmware.

O projeto (lista de IRs e opções) pode ser salvo e reaberto, e o mesmo projeto serve para as duas pedaleiras (na G3, só até onde couber). Os IRs não ficam no repositório; cada pessoa usa os seus. Trocar o updater para o da outra pedaleira descarta o último `.bin`: gere de novo antes de enviar.

Faça o backup da flash antes da primeira gravação ([G3](../g3/docs/hardware/backup-flash.pt-BR.md), [G5](../g5/README.md#português)).

## Enviar um .bin sem a janela

`Update Zoom.bat` (ou `python loader/update.py <bin> --updater <updater oficial>`) valida um `.bin` contra a pedaleira do updater (stream AIS, limite da flash, o `report.json` ao lado) e grava pela USB. `--official` abre uma cópia do updater da Zoom com a imagem (o jeito antigo); `--build-only saida.exe` só monta essa cópia.

## Gravação pela USB (`zoom_usb.py`)

O mesmo protocolo SysEx dos updaters da Zoom (lido dos updaters da G3 2.10 e da G5 1.20, que têm o mesmo código): pedido de identidade, início (`01`: a pedaleira apaga a flash; status `0x0B` = fora do modo de atualização), a imagem em blocos de 4 KB a partir de `0x25000` na flash (`02` + endereço + tamanho + dados empacotados de 8 para 7 bits + CRC32, cada um confirmado, até 6 repetições) e fim (`04`). O carregador (flash `0x0..0x25000`) nunca é gravado, então uma gravação interrompida se resolve gravando de novo no modo de atualização. `python loader/zoom_usb.py identify` mostra o que a pedaleira responde; `tests/test_zoom_usb.py` confere o protocolo contra uma pedaleira simulada.

Testado numa G3 real (05/12/2026): gravada pela linha de comando e pela janela do loader, 206 blocos sem nenhuma repetição. A G5 ainda não foi gravada por esse caminho. Uma mensagem enviada logo depois de abrir a porta USB se perde, então as portas esperam 0,5 s e o pedido de identidade se repete a cada 2 s até a pedaleira responder.

## Arquivos

| Arquivo | Função |
|---|---|
| `loader.py` | A janela: IRs, medidor de memória, trocas de CAB, gerar e enviar. |
| `core.py` | Núcleo (sem janela): lê o updater, processa IRs, calcula espaço, ajusta CABs e chama o montador da pedaleira (`g3/g3_rebuild_image.py` ou `g5/g5_image.py`). `python core.py projeto.json <updater> <saida>` gera pela linha de comando. |
| `pedals.py` | As pedaleiras suportadas e o que muda entre elas (modelo, endereços, mapa da flash, modo de atualização). |
| `update.py` | Valida um `.bin` e grava pela USB (ou abre o updater oficial com ele, `--official`). |
| `zoom_usb.py` | Grava uma imagem de firmware na pedaleira pela USB MIDI, sem o updater da Zoom. |
| `i18n.py` | Idioma da janela (português/inglês); `python i18n.py` confere se todo texto tem tradução. |

As configurações (updater, pastas, idioma, última pedaleira) ficam em `%APPDATA%\pedalforge\loader.json`. Se ele ainda não existir, as configurações de antes da troca de nome (`%APPDATA%\stompsmith\loader.json`) ou do loader antigo da G3 (`g3_loader.json`) são lidas uma vez.
