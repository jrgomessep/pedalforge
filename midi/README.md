# MIDI control (G3)

[Português](README.pt-BR.md)

Controls a Zoom G3 (firmware 2.10) from a Windows PC over the USB cable: switch effects on and off (also the slots that are not on the display), change effects and knobs, select and save patches, set the tempo, read the current patch. The protocol is in [`PROTOCOL.md`](PROTOCOL.md).

Close Zoom Edit&Share first: only one program can use the pedal's MIDI port. No extra packages are needed (Windows `winmm` through `ctypes`).

```sh
python midi/zoom_midi.py identify          # model and firmware
python midi/zoom_midi.py listen            # prints what the pedal sends while you use it
python midi/zoom_midi.py off 4             # slot 4 (0 = leftmost) off; "on 4" turns it on
python midi/zoom_midi.py set 4 2 5         # slot 4, parameter 2 (1st knob), value 5
python midi/zoom_midi.py patch             # current patch: name, level, the 6 slots
python midi/zoom_midi.py program 5         # select patch 5
python midi/zoom_midi.py store 5           # save the current patch as 5 (WRITES TO THE PEDAL)
python midi/zoom_midi.py patch --save A    # save the dump to midi/patches/A.syx
python midi/zoom_midi.py diff A B          # compare two saved dumps
```

Changes made over MIDI work like turning a knob on the pedal: they are lost when the tool leaves editor mode, unless the patch is saved with `store`. The G5 is not supported yet.
