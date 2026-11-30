# Recuperação (G3 e G5)

[English](README.md) · **Português**

Como voltar a pedaleira ao firmware original da Zoom se uma gravação der errado. Comece pelo modo de atualização: ele resolve quase todos os casos. O CH341A é o último recurso.

> Esta pasta **não tem arquivos da Zoom** (nem firmware, nem dumps, nem imagens). O firmware é protegido por direitos autorais da Zoom, e o carregador só existe dentro do pedal. A imagem de recuperação é montada a partir do **dump da sua própria flash** e do **updater oficial** que você mesmo baixa.

## 1. Modo de atualização (caminho normal)

O modo de atualização fica no carregador (`0x0..0x25000`), e o updater nunca regrava essa área. Por isso ele continua funcionando mesmo depois de uma imagem ruim ou de uma gravação interrompida (testado na G3).

| Pedaleira | Como entrar |
|---|---|
| G3 | POWER em OFF, segure os dois PATCH SELECT (▼ ▲) e conecte o USB |
| G5 | POWER em OFF e USB conectado, segure os footswitches **1 e 2** e ligue o POWER |

Quando aparecer "Ready for version update!", rode o **updater oficial** da Zoom (G3 2.10 ou G5 1.20) e clique em Execute. A pedaleira volta ao firmware original. O updater da Zoom mostra a G5 como "ZOOM G3 Series".

## 2. CH341A (último recurso)

Só quando o modo de atualização não aparece mais, o que significa que o carregador está danificado. Para isso você precisa de um dump da flash da **sua própria** pedaleira, feito com o CH341A.

| | G3 | G5 |
|---|---|---|
| Chip | IC3, Eon **EN25Q80A** (cFeon Q80A), 1 MB | IC2, Fidelix **FM25Q16A**, 2 MB |
| No programa do CH341A | EON → EN25Q80(A) | WINBOND → W25Q16 (a Fidelix não está na lista) |
| ID JEDEC | `1C 30 14` | `F8 32 15` |
| Como ligar | [`g3/docs/hardware/backup-flash.pt-BR.md`](../g3/docs/hardware/backup-flash.pt-BR.md) | mesmos passos; mapa da flash em [`g5/README.md`](../g5/README.md#português) |

### Qual arquivo gravar

- **Você tem um backup feito antes de qualquer modificação:** grave esse dump como está.
- **Seu único dump foi feito depois de gravar uma imagem modificada:** monte antes uma imagem com o firmware original:

  ```sh
  python recovery/build_ch341a_image.py <seu_dump.bin> --updater "<updater oficial.exe>"
  ```

  O script reconhece a pedaleira pelo updater e confere o tamanho do dump e o carregador (contra os hashes abaixo). Depois grava o firmware original em `0x25000` e preenche o resto com FF até os presets de fábrica. O seu carregador, os presets e os patches são mantidos. Saída: `<dump>_original_ch341a.bin`. Ele nunca sobrescreve o dump.

- **Sem dump nenhum e com o carregador danificado:** não há saída com este projeto. O carregador não pode ser recriado a partir do updater.

### Gravação

1. Pedaleira **sem nenhuma alimentação** (fonte e USB desconectados).
2. A mesma ligação do backup, com os mesmos dois cuidados: **WP# (pino 3) fora do soquete** e **VCC (pino 8) da flash levantado**, para o CH341A não alimentar a placa inteira.
3. **Read ID** e confira o ID JEDEC acima.
4. **Erase**, depois **Write** com o arquivo, depois **Verify**. Só siga se o Verify passar.
5. **Ressolde o VCC (pino 8)**, ou coloque o jumper, antes de ligar a pedaleira.
6. Ligue. Se ela iniciar, grave mais uma vez o updater oficial pelo modo de atualização, por garantia.

## Hashes de referência (SHA-256)

Tirados das unidades lidas neste projeto. Eles servem para conferir um dump sem precisar do arquivo de outra pessoa.

| Região | G3 (2.10) | G5 (1.20) |
|---|---|---|
| Carregador `0x0..0x25000` | versão `1.02`: `4a6c35214bda5cabd022407e49c563bc54dddaed00df1f4f150fa830f9f77f9f` | versão `1.00`: `aa4d35b6c1a2599f81601fca56813883af9deb342e8478a53251086154cb4a69` |
| Firmware em `0x25000` (= recurso BIN do updater) | `0x25000..0xF052C`: `1f6da8f8d7fead8f9f32062b283e3e482e1f6afb278106c8764b9ec2b54839e3` | `0x25000..0x12EA80`: `c5b1b2c77b12bfbe9a8e2ec2ad698d964bcebf26f19fd804fff7fb0318503162` |
| Presets de fábrica | `0xF4000..0xF6000`: `7ccde0dca3f6c70e23839817c54c7adfc386dbef6431cd97cabd80e840cb118c` | `0x1D0000..0x1DC000`: `e658f32e350e197f9c386f7f4cabf5f64fa38c767271954d96ff92c5d516f0bb` |

A versão do carregador é o texto nos últimos 4 bytes da área dele (`0x24FFC`). Um hash de carregador diferente pode ser só outra versão de carregador: leia o chip mais 3 ou 4 vezes e compare as leituras. Se todas baterem, o `build_ch341a_image.py --accept-bootloader` segue. Os bancos de patches não estão na tabela, porque são diferentes em cada pedaleira.

## Mapa da flash

| Área | G3 (1 MB) | G5 (2 MB) |
|---|---|---|
| Carregador (modo de atualização) | `0x000000..0x025000` | `0x000000..0x025000` |
| Firmware (BIN do updater, cru) | `0x025000..` | `0x025000..` |
| Limite das imagens modificadas | `0x0F3000` | `0x1CF000` (o loader termina em `0x136000`) |
| Presets de fábrica | `0x0F4000..0x0F6000` | `0x1D0000..0x1DC000` |
| Bancos de patches do usuário | `0x0F6000`, `0x0FB000` | `0x1DC000`, `0x1EE000` |

Para conferir um dump depois de gravar uma imagem modificada: `g3/g3_check_dump.py` e `g5/g5_check_dump.py`.
