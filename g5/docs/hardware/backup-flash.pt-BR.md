# G5: backup da flash com CH341A

[English](backup-flash.md) · **Português**

Antes de gravar qualquer firmware modificado, faça uma cópia completa da flash do pedal. O caminho normal de recuperação é o modo de atualização (ver o final). O dump é a garantia caso ele falhe.

> Leitura apenas. **Nunca** use Erase, Write ou Auto no programador enquanto estiver só fazendo o backup.

## O chip

| | |
|---|---|
| Referência na placa | **IC2**, ao lado do DSP ZFX-IV (placa PCB-0270C) |
| Marcação | Fidelix **25Q16A** = **FM25Q16A** |
| Tipo | flash SPI (série 25), 16 Mbit = **2 MB**, SOIC-8, 3,3 V |
| ID JEDEC | `F8 32 15` |
| Pino 1 | canto com a bolinha, junto à serigrafia "1" (lado do R266) |

![IC2 e CN5 ao lado do DSP](g5-placa-ic2-cn5.jpg)

![Close do IC2, com a numeração dos pinos](g5-flash-ic2.jpg)

## Material

- Programador **CH341A** trabalhando em **3,3 V**. A versão "preta" comum sai em 5 V nos sinais e precisa de adaptador ou modificação. Antes de ligar qualquer coisa, meça os pinos do soquete sem chip: todos devem estar em ~3,3 V, nunca 5 V.
- 8 fios finos com terminal (tipo jumper), ferro de solda e multímetro.
- Pedal **sem nenhuma alimentação** (fonte e USB desconectados).

## Ligação: o conector CN5

Logo abaixo do IC2 há o **CN5**, uma fileira de 8 furos que leva aos 8 pinos da flash. É o melhor ponto para soldar os fios, ou uma barra de pinos, sem encostar no chip.

Contando **de cima para baixo**, com o furo mais próximo do IC2 em cima:

| Furo do CN5 | Pino da flash | Sinal |
|---|---|---|
| 1º (perto do IC2) | 8 | VCC (3,3 V) |
| 2º | 7 | HOLD# |
| 3º | 6 | CLK |
| 4º | 5 | DI (MOSI) |
| 5º | 1 | CS# |
| 6º | 2 | DO (MISO) |
| 7º | 3 | WP# |
| 8º | 4 | GND |

![Furos do CN5 com o pino da flash de cada um](g5-cn5-pinos.jpg)

No CH341A, os fios entram no soquete ZIF na área "25xx" como se fosse um chip DIP-8, com o pino 1 de frente para o 8. A montagem é a mesma da G3: ver as fotos do [guia da G3](../../../g3/docs/hardware/backup-flash.pt-BR.md#ligação).

### Teste os pontos antes de qualquer leitura

Antes de ligar o programador, e de novo antes de cada leitura, confira com o multímetro:

- a **continuidade** de cada furo do CN5 com o pino certo do chip;
- que **nenhum fio está em curto** com o vizinho nem com o GND (exceto o pino 4, que é o próprio GND);
- no soquete do CH341A sem chip, que **todos os pinos estão em ~3,3 V**, nunca 5 V.

Um fio trocado ou um curto pode danificar a flash ou o programador, e uma leitura com mau contato gera um dump errado sem avisar.

### Dois cuidados obrigatórios (os mesmos da G3)

Na G5 foi preciso fazer exatamente o que já tinha sido feito na G3:

1. **Pino 3 (WP#): deixe o fio fora do soquete.** Na placa, o WP# está ligado ao GND de fábrica. Em muitos CH341A, os pinos 3 e 7 do soquete vão direto ao VCC, e aí esse fio faria um curto do 3,3 V com o GND. Ele não é necessário para leitura.
2. **Pino 8 (VCC): levante o pino da flash.** Com o pino 8 ligado à placa, o CH341A tenta alimentar a placa inteira pelo 3,3 V e cai da USB. Dessolde e levante o pino 8 do IC2, para o programador alimentar só o chip. **Ressolde o pino antes de ligar o pedal de novo.**

## Software

- Driver: **CH341PAR** da WCH (site oficial wch.cn). O CH341SER, de porta serial, não serve.
- Programa: o software do CH341A (1.34) não tem a Fidelix. Escolha **WINBOND W25Q16**: qualquer chip de 2 MB da série 25 lê igual. Confira se o tamanho mostra 2 MB.
- Faça **Read ID** e depois **Read**. Repita a leitura 3 ou 4 vezes, salvando cada uma em um arquivo, e compare os hashes: todos têm de ser iguais e ter 2.097.152 bytes. Se o ID ou os dados variarem, revise a ligação antes de continuar.

## O que tem no dump

O mapa da flash de 2 MB (carregador, firmware, presets e patches) está no [README da G5](../../README.md#mapa-da-flash-dump-de-2-mb).

Depois de gravar um firmware modificado, um dump novo pode ser conferido com:

```sh
python g5_confere_dump.py <dump.bin> <bin_resource_mod.bin> [<dump_de_referencia.bin>]
```

## Recuperação

1. **Modo de atualização (normal):** com a G5 desligada e o USB conectado, segure os footswitches **1 e 2** e ligue. Aparece "Ready for version update!". Grave uma imagem conhecida ou o updater original.
2. **CH341A (último recurso):** grave o dump de backup inteiro de volta na flash. Só aqui Erase/Write são usados.
