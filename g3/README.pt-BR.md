# Zoom G3 (clássica, firmware 2.10)

[English](README.md) · **Português**

## Estado

**CabIR** funcionando e gravado num pedal real:

- Ocupa o lugar do **Bomber** (ID 9), que é o único efeito sacrificado. O resto do firmware fica original.
- Knobs: IR (0–4), HPF, LPF e Level.
- FIR mono de 1024 pontos, com 5 IRs: quatro de 1024 pontos e um de 512 completado com zeros.
- Arte própria no display e nome de cada IR em 3 linhas.
- Onde fica:
  - código de áudio (1.760 B) na área da rotina do Bomber (`0xC002CB40`);
  - interface, filtros, banco de IRs, nomes e arte numa **seção AIS nova** em `0xC0108000` (10.576 de 10.952 B).
- O banco de IRs tem número mágico e soma de verificação. Se a conferência falhar, o efeito deixa passar o sinal limpo.

## Loader (janela): o jeito mais fácil

`Loader G3.bat` (ou `python g3_loader.py`) monta o CabIR com os **seus** IRs, sem compilador e sem linha de comando. Na primeira vez ele cria o ambiente Python do projeto (`.venv`) e instala as dependências. `Loader G3 - debug.bat` abre o mesmo loader com um console que mostra o registro e os erros completos, útil para diagnosticar problemas. A janela está em português e em inglês: escolha em **Idioma**, no canto de cima à direita (na primeira vez ela segue o idioma do Windows).

1. Aponte o updater oficial **"Zoom G3v2 G3X System v2.10 Updater.exe"** (o loader confere o SHA-256 e lembra o caminho).
2. Adicione IRs `.wav` de qualquer pasta. Para cada um você define a ordem (= posição no knob IR), o nome de 3 linhas (até 9, 5 e 9 caracteres: a linha do meio com mais de 5 invade o elemento vizinho no display; o nome sugerido vem das 3 primeiras palavras do arquivo), os pontos (256, 512, 768 ou 1024), o canal, se iguala o volume e se corta o silêncio do início. O gráfico compara o IR inteiro com o que vai para o pedal e mostra quanto da cauda se perde.
3. O medidor mostra quanto cada IR ocupa na seção nova (10.952 B; IR de 1024 pontos = 2.048 B, de 512 = 1.024 B, de 256 = 512 B) e quanto sobra. São até 10 IRs. Se não couber, o botão de gerar fica bloqueado.
4. **Gerar .bin** salva `bin_resource_mod.bin`, `relatorio.json` e `projeto_loader.json` numa pasta fora do projeto. A pasta é escolhida na primeira vez e depois reaproveitada (ela aparece ao lado do botão; **Trocar pasta...** muda). **Enviar para a pedaleira** confere a imagem e abre o updater da Zoom já com ela.

**IR no lugar de um CAB** é a segunda aba: troca a resposta de um dos 22 gabinetes dos amps (CAB 0–21) por uma aproximação de um IR. Não ocupa espaço na seção nova, mas o CAB só tem 6 filtros, então a aba mostra no gráfico o CAB original, o IR e o ajuste (com o erro RMS). O ajuste leva de 5 a 15 s por IR. O rótulo do CAB no display pode ficar como está ou usar textos que já existem no firmware. Gravado pelo loader junto com o CabIR e **testado num pedal real** (29/11/2026).

O projeto (lista de IRs e opções) pode ser salvo e reaberto. Os IRs não ficam no repositório; cada pessoa usa os seus.

A versão montada pelo loader usa o CabIR pré-compilado em `cabir/cabir_modelo.json` (até 10 IRs, amostras no fim da seção) e **foi gravada e testada num pedal real** (29/11/2026). Mesmo assim, faça o backup da flash antes da primeira gravação.

Para quem mexe no código C: `python cabir/compilar_modelo.py` recompila o modelo (precisa do CGT da TI). Ele roda um autoteste que confere que a seção montada em Python é idêntica à compilada.

## Pré-requisitos

- Python 3.12 e `pip install -r ../requirements.txt`.
- [TI C6000 CGT 8.5.0.LTS](https://www.ti.com/tool/C6000-CGT) (`cl6x`). Defina `C6000_CGT` com a pasta da instalação; se não definir, os scripts procuram em `~/Downloads/ti-cgt-c6000_8.5.0.LTS`.
- O updater oficial **"Zoom G3v2 G3X System v2.10 Updater.exe"**. O `g3_atualizar.py` confere o SHA-256.

## Variáveis de ambiente

| Variável | Para quê | Padrão |
|---|---|---|
| `G3_SECOES` | pasta com as seções extraídas pelo `g3_extract.py` | `g3/work/secoes_2.10` |
| `C6000_CGT` | instalação do compilador da TI | `~/Downloads/ti-cgt-c6000_8.5.0.LTS` |
| `CABIR_TMP` | pasta para os temporários do build | temporário do sistema |
| `G3_IMAGENS` | pasta inicial da janela do `g3_atualizar.py` | pasta atual |

No Git Bash, use `MSYS_NO_PATHCONV=1` nos comandos com `--banco`. Sem isso, os argumentos com "/" e "," viram caminhos.

## Gerar a imagem com o CabIR

Rodar de dentro de `g3/`:

```sh
# 1. extrair as seções do updater (uma vez)
python g3_extract.py "<Zoom G3v2 G3X System v2.10 Updater.exe>" work/secoes_2.10

# 2. converter cada IR (.wav) num header C (512 ou 1024 pontos)
python cabir/make_ir_header.py "<seu IR>.wav" --nome ir_a --n 1024 --saida cabir/ir_a.h
#    ... um por IR, até 5 (o espaço da seção manda: hoje 4x1024 + 1x512)

# 3. arte do display
python cabir/make_art.py

# 4. compilar o CabIR e montar a seção nova
MSYS_NO_PATHCONV=1 python cabir/build_cabir_secao.py cabir/cabir_f14.c --formato 2 \
  --extra cabir/ui_stubs.asm \
  --banco "cabir/ir_a.h=IR/NOME/LINHA3,cabir/ir_b.h=IR/NOME/LINHA3,..." \
  --arte cabir/arte_cabir.rle --knobs cabir/f14_knobs.json --codigo-bomber \
  --saida cabir/f14_cabir.json --secao cabir/f14_secao.bin

# 5. aplicar no firmware e gerar o .bin
python g3_rebuild_image.py "<updater.exe>" saida_f14 \
  --alteracoes cabir/f14_cabir.json --secao-nova C0108000=cabir/f14_secao.bin
```

O máximo do knob IR é o campo `+0x0A` do registro "IR" em `cabir/f14_knobs.json`, e tem de ser igual ao número de IRs menos 1.

Com os mesmos 5 IRs da versão gravada, esses passos reproduzem a imagem byte a byte (SHA-256 `6b42b946…44c6`).

## Gravar

0. Tenha um backup da flash ([`docs/hardware/backup-flash.md`](docs/hardware/backup-flash.pt-BR.md)).
1. Pedal com POWER em OFF. Segure os dois PATCH SELECT (▼ e ▲) e conecte o USB. O display mostra "Ready for version update!".
2. Rode `Atualizar G3.bat` (ou `python g3_atualizar.py saida_f14/bin_resource_mod.bin`). O script valida a imagem e abre o updater da Zoom com ela.

A imagem tem de terminar em `0xF3000`, e o `g3_rebuild_image.py --secao-nova` já completa com zeros até lá. Um fim em `0xF2108` travou o carregador em "Now Writing".

**Recuperação:** uma gravação interrompida não afeta o modo de atualização (testado). Basta repetir o passo 1 e gravar uma imagem conhecida ou o updater original.

## Scripts

| Script | Função |
|---|---|
| `g3_loader.py` / `Loader G3.bat` | Janela do loader: IRs, medidor de memória, gerar e enviar. `Loader G3 - debug.bat`: o mesmo, com console. |
| `g3_i18n.py` | Idioma da janela (português/inglês); `python g3_i18n.py` confere se todo texto tem tradução. |
| `g3_loader_nucleo.py` | Núcleo do loader (sem janela): processa IRs, calcula espaço, monta a seção a partir do modelo e chama o `g3_rebuild_image.py`. |
| `cabir/compilar_modelo.py` | Compila o CabIR uma vez e grava `cabir/cabir_modelo.json` (só para quem altera o C). |
| `g3_extract.py` | Extrai do updater as seções do firmware e o catálogo de efeitos. |
| `g3_map_effects.py` | Mapa dos efeitos (descritores, parâmetros, código); classe `Mem` usada pelos outros scripts. |
| `ais_parse.py` | Lê um stream AIS (formato de boot do DSP). |
| `g3_rebuild_image.py` | Aplica alterações (CABs, rótulos, JSON de patches, seção nova) e gera o `.bin`. |
| `g3_atualizar.py` / `Atualizar G3.bat` | Valida o `.bin` e abre o updater oficial com ele. |
| `g3_confere_dump.py` | Confere um dump da flash (CH341A) depois de uma gravação. |
| `g3_cab_response.py` | Resposta em frequência dos CABs originais. |
| `g3_cab_fit.py` | Ajusta um IR aos biquads de um CAB (substituição só de dados). |
| `g3_ir_survey.py` | Avalia uma pasta de IRs: comprimento, cauda, ajuste. |
| `g3_cabir_sim.py` / `g3_comparativo_cabs.py` | Simulam CAB original × IR convertido em CAB × CabIR (FIR). |
| `g3_measure.py` | Mede a resposta do pedal com um sweep gravado pela interface USB. |
| `cabir/` | Código do CabIR (C para C674x), build, geradores de header de IR, filtros e arte. |

## Documentação

- [`docs/hardware/backup-flash.md`](docs/hardware/backup-flash.pt-BR.md): backup da flash com CH341A (pontos na placa, ligação, cuidados, mapa da flash e recuperação). **Leia antes de gravar.**
- [`docs/g3_mapa_efeitos_2.10.md`](docs/g3_mapa_efeitos_2.10.md): mapa dos efeitos do firmware 2.10.
- [`docs/g3_efeitos_firmware_2.10.md`](docs/g3_efeitos_firmware_2.10.md): catálogo dos efeitos.
