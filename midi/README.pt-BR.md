# Controle por MIDI (G3)

[English](README.md)

Controla uma Zoom G3 (firmware 2.10) pelo PC com Windows, pelo cabo USB: liga e desliga efeitos (inclusive os slots que não aparecem na tela), troca efeitos e knobs, seleciona e salva patches, ajusta o tempo e lê o patch atual. O protocolo está em [`PROTOCOL.md`](PROTOCOL.md) (em inglês).

Feche o Zoom Edit&Share antes: só um programa pode usar a porta MIDI da pedaleira. Não precisa de pacotes extras (usa o `winmm` do Windows via `ctypes`).

```sh
python midi/zoom_midi.py identify          # modelo e firmware
python midi/zoom_midi.py listen            # mostra o que a pedaleira envia enquanto você mexe nela
python midi/zoom_midi.py off 4             # desliga o slot 4 (0 = o da esquerda); "on 4" liga
python midi/zoom_midi.py set 4 2 5         # slot 4, parâmetro 2 (1º knob), valor 5
python midi/zoom_midi.py patch             # patch atual: nome, nível e os 6 slots
python midi/zoom_midi.py program 5         # seleciona o patch 5
python midi/zoom_midi.py store 5           # salva o patch atual como 5 (GRAVA NA PEDALEIRA)
python midi/zoom_midi.py patch --save A    # salva o dump em midi/patches/A.syx
python midi/zoom_midi.py diff A B          # compara dois dumps salvos
```

O que muda por MIDI funciona como girar um knob na pedaleira: some quando a ferramenta sai do modo editor, a não ser que o patch seja salvo com `store`. A G5 ainda não é suportada.

Resumo do protocolo: mensagens SysEx `F0 52 00 5A <comando> ... F7`. `31 <slot> <param> <lo> <hi>` muda um parâmetro (0 = liga/desliga, 1 = efeito, 2.. = knobs na ordem do [mapa de efeitos](../g3/docs/g3_effects_map_2.10.md)); `29` pede o patch atual; `32` salva; Program Change seleciona o patch; `50`/`51` ligam e desligam o modo editor.
