# G3: backup da flash com CH341A

[English](backup-flash.md) · **Português**

Antes de gravar qualquer firmware modificado, faça uma cópia completa da flash do pedal. O caminho normal de recuperação é o modo de atualização (ver o final). O dump é a garantia caso ele falhe.

> Leitura apenas. **Nunca** use Erase, Write ou Auto no programador enquanto estiver só fazendo o backup.

## O chip

| | |
|---|---|
| Referência na placa | **IC3**, ao lado do DSP ZFX-IV |
| Marcação | cFeon **Q80A-100HIP** = Eon **EN25Q80A** |
| Tipo | flash SPI (série 25), 8 Mbit = **1 MB**, SOIC-8, 3,3 V |
| Pino 1 | canto com a bolinha, junto à serigrafia "1" (perto do R40) |

![Pontos de solda ao lado do IC3](g3-flash-pontos-solda.jpg)

## Material

- Programador **CH341A** trabalhando em **3,3 V**. A versão "preta" comum sai em 5 V nos sinais e precisa de adaptador ou modificação. Antes de ligar qualquer coisa, meça os pinos do soquete sem chip: todos devem estar em ~3,3 V, nunca 5 V.
- 8 fios finos com terminal (tipo jumper), ferro de solda e multímetro.
- Pedal **sem nenhuma alimentação** (fonte e USB desconectados).

## Ligação

A pinça SOIC-8 não é prática aqui: a flash fica colada ao DSP. Por isso os fios foram soldados nos pontos ao lado do IC3 (foto acima). A continuidade de cada ponto com o pino do chip foi conferida com o multímetro.

| Pino da flash | Sinal | Cor usada |
|---|---|---|
| 1 | CS# | laranja |
| 2 | DO (MISO) | vermelho |
| 3 | WP# | marrom |
| 4 | GND | preto |
| 5 | DI (MOSI) | amarelo |
| 6 | CLK | verde |
| 7 | HOLD# | azul |
| 8 | VCC (3,3 V) | roxo |

No CH341A, os fios entram no soquete ZIF na área "25xx", nas **4 últimas posições de cada fileira, do lado da USB**, como se fosse um chip DIP-8: roxo, azul, verde e amarelo numa fileira; laranja, vermelho, marrom e preto na outra, com o pino 1 de frente para o 8. Confira por continuidade com o header lateral do CH341A (GND/3V3/MOSI/CLK/MISO/CS) antes de ligar.

![Fios no soquete do CH341A](g3-ch341a-soquete.jpg)

![Ordem das cores no soquete](g3-ch341a-ordem-fios.jpg)

### Teste os pontos antes de qualquer leitura

Antes de ligar o programador, e de novo antes de cada leitura, confira com o multímetro:

- a **continuidade** de cada ponto de solda com o pino certo do chip;
- que **nenhum fio está em curto** com o vizinho nem com o GND (exceto o pino 4, que é o próprio GND);
- no soquete do CH341A sem chip, que **todos os pinos estão em ~3,3 V**, nunca 5 V.

Um fio trocado ou um curto pode danificar a flash ou o programador, e uma leitura com mau contato gera um dump errado sem avisar.

### Dois cuidados que fizeram diferença

1. **Pino 3 (WP#): tire o fio marrom do soquete.** Na placa do pedal, o WP# está ligado ao GND de fábrica. Em muitos CH341A, os pinos 3 e 7 do soquete vão direto ao VCC, e aí esse fio faria um curto do 3,3 V com o GND. Ele não é necessário para leitura.
2. **Pino 8 (VCC): levante o pino da flash.** Com tudo ligado, o CH341A alimentava a placa inteira pelo 3,3 V e caía da USB. A solução foi dessoldar e levantar o pino 8 da flash, para o programador alimentar só o chip. **Ressolde o pino, ou ligue um jumper, antes de ligar o pedal de novo.**

## Software

- Driver: **CH341PAR** da WCH (site oficial wch.cn). O CH341SER, de porta serial, não serve. Com o driver certo, o Windows mostra "USB-EPP/I2C... CH341A" sem erro.
- Programa: NeoProgrammer ou AsProgrammer. Escolha **SPI FLASH → EON → EN25Q80(A)**, 1 MB. ID esperado: `1C 30 14`.
- Faça **Read ID** e depois **Read**. Repita a leitura 3 ou 4 vezes, salvando cada uma em um arquivo, e compare os hashes: todos têm de ser iguais e ter 1.048.576 bytes. Se o ID ou os dados variarem, revise a ligação antes de continuar.

## O que tem no dump

| Faixa | Conteúdo |
|---|---|
| `0x00000–0x24FFF` | Carregador da Zoom (stream AIS próprio), com o **modo de atualização**. O updater nunca regrava essa área. |
| `0x25000–…` | Firmware principal: o recurso "BIN" do updater, gravado cru, byte a byte. |
| até `0xF2FFF` | Limite usado pelas imagens modificadas (deixa o setor `0xF3000` livre). |
| `0xF4000–0xF5FFF` | Presets de fábrica (fonte do All Initialize). |
| `0xF6000–0xFFFFF` | Patches do usuário, em dois bancos que se alternam. |

Depois de gravar um firmware modificado, um dump novo pode ser conferido com:

```sh
python g3_confere_dump.py <dump.bin> <bin_resource_mod.bin> [<dump_de_referencia.bin>]
```

## Recuperação

1. **Modo de atualização (normal):** POWER OFF, segure os dois PATCH SELECT (▼ e ▲) e conecte o USB. Aparece "Ready for version update!". Grave uma imagem conhecida ou o updater original. Como o modo de atualização fica no carregador, ele continua funcionando mesmo depois de uma gravação interrompida (testado).
2. **CH341A (último recurso):** grave o dump de backup inteiro de volta na flash. Só aqui Erase/Write são usados.
