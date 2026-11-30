# stompsmith

[English](#english) · [Português](#português)

---

## English

**Unofficial** tools to study and modify the firmware of Zoom G-series multi-effects pedals.

| Pedal | Status |
|---|---|
| **G3** (classic, firmware 2.10) | Working: a **CabIR** effect (cabinet IR, 1024-tap FIR, 5 IRs) replaces the Bomber effect. Flashed and tested on a real unit. See [`g3/`](g3/README.md). |
| **G5** (firmware 1.20) | Working: the same **CabIR** in place of Bomber, with up to **14 IRs**, and IRs in place of CABs. Flashed and tested on a real unit. See [`g5/`](g5/README.md). |

**The easy way:** `Loader Zoom.bat` opens a window that builds CabIR with your own IRs and sends it to the pedal. It recognizes the G3 or the G5 from the official updater you point it to. See [`loader/`](loader/README.md).

### What is (and is not) here

- **Included:** analysis scripts, the CabIR source code and the tools that build a modified image **from the official updater you download yourself**.
- **Not included:** Zoom firmware, updaters, flash dumps or prebuilt images, and no third-party IRs. Everyone uses their own files (see `.gitignore`).

### Warning

Modifying firmware can brick your pedal. Use at your own risk. Before flashing anything, back up the flash chip (e.g. with a CH341A programmer) and make sure you know how to return to the original firmware through update mode. Step by step, including CH341A recovery: [`recuperacao/`](recuperacao/README.md).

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

**O jeito fácil:** o `Loader Zoom.bat` abre uma janela que monta o CabIR com os seus IRs e envia para a pedaleira. Ele reconhece a G3 ou a G5 pelo updater oficial que você indica. Ver [`loader/`](loader/README.pt-BR.md).

### O que este repositório tem (e o que não tem)

- **Tem:** scripts de análise, o código do CabIR e as ferramentas que montam uma imagem modificada **a partir do updater oficial que você baixa**.
- **Não tem:** firmware, updaters, dumps ou imagens prontas da Zoom, nem IRs de terceiros. Cada pessoa usa os próprios arquivos (ver `.gitignore`).

### Aviso

Modificar firmware pode deixar o pedal inutilizável. Use por sua conta e risco. Antes de qualquer gravação, faça um backup da flash (por exemplo com um programador CH341A) e saiba como voltar ao firmware original pelo modo de atualização. Passo a passo, incluindo a recuperação com CH341A: [`recuperacao/`](recuperacao/README.pt-BR.md).

"Zoom" é marca da Zoom Corporation. Este projeto não tem relação com a Zoom, nem aprovação ou suporte dela.

### Créditos e licença

A ideia do CabIR e partes das ferramentas vêm do [ZoomMultistompZDL](https://github.com/themanro/ZoomMultistompZDL), de Roman Rusinov (MIT). Detalhes em [`THIRD_PARTY.md`](THIRD_PARTY.md).

Este projeto usa a licença MIT ([`LICENSE`](LICENSE)). Desenvolvido com auxílio do Claude (Anthropic).
