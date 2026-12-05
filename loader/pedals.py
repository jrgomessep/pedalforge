#!/usr/bin/env python3
"""
pedals.py - the pedals the loader supports, recognized by the official updater's SHA-256.

Each profile holds what differs between the pedals: the precompiled CabIR model, the
firmware addresses the loader reads (CAB blocks and labels), where CabIR's display art
comes from and where it goes, the flash map, the script that builds the image and how to enter update mode.

    G3 (G3v2/G3X System 2.10): CabIR up to 5 IRs, its art in the new section; image up to 0xF3000.
    G5 (System 1.20): CabIR up to 14 IRs, its art over Bomber's; image ends at 0x136000.

The G5 shows up as "ZOOM G3 Series" in the updater, so the updater cannot tell the two
pedals apart: the loader always says which pedal the image is for.
"""
import hashlib
from dataclasses import dataclass
from pathlib import Path

from i18n import t

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Pedal:
    id: str                    # "g3" / "g5"
    name: str                  # "G3" / "G5"
    firmware: str              # firmware version inside the updater
    updater: str               # official updater file name
    exe_sha: str               # SHA-256 of the official updater
    bin_sha: str               # SHA-256 of its "BIN" resource (AIS stream)
    model: Path               # precompiled CabIR model
    cab_blocks: int            # .cinit source: 23 pointers to the CAB blocks (55 floats)
    cab_names_addr: int             # .cinit source: 3 text pointers per CAB
    text_section: int          # AIS section with the CAB texts (labels may only use these)
    zorgan_art: int           # Z-Organ's display art (Zoom RLE), the base of CabIR's
    art: bool                 # CabIR's art goes in the new section (G3); on the G5 g5_image.py
                               # writes it over Bomber's art and costs the section nothing
    flash_image: int          # where the bootloader writes the image
    flash_end: int             # a grown image is zero-padded to end exactly here
    flash_limit: int          # an image never goes past this (free sector before the presets)
    flash_presets: int         # start of the factory presets
    builder: Path             # script that builds the image

    @property
    def title_text(self):
        return f"{self.name} ({self.firmware})"

    def update_mode_steps(self):
        """How to put the pedal in update mode (the loader writes it over USB itself)."""
        if self.id == "g5":
            return t("Com a fonte ligada, o POWER em OFF e o USB conectado, segure os pedais 1 e 2 e ligue o POWER. "
                     "O display mostra 'Ready for version update!'.")
        return t("Com o POWER em OFF, segure os dois PATCH SELECT (▼ e ▲) e conecte o USB. "
                 "O display mostra 'Ready for version update!'.")

    def instructions(self):
        """How to put the pedal in update mode (shown before opening the updater)."""
        if self.id == "g5":
            return t("\n\nNa G5: com o POWER em OFF e o USB conectado, segure os pedais 1 e 2 e ligue o POWER até "
                     "aparecer 'Ready for version update!'. O updater mostra 'ZOOM G3 Series' também para a G5: confira "
                     "que a pedaleira conectada é a G5. Depois clique em Execute no updater que vai abrir.")
        return t("\n\nNa G3: POWER em OFF, segure os dois PATCH SELECT (▼ e ▲) e conecte o USB até aparecer "
                 "'Ready for version update!'. Confira que a pedaleira conectada é a G3. Depois clique em Execute "
                 "no updater que vai abrir.")


G3 = Pedal(
    id="g3", name="G3", firmware="2.10", updater="Zoom G3v2 G3X System v2.10 Updater.exe",
    exe_sha="b78706aff25de25ee101c372bd669f288e394816191389d35b555c6defda04eb",
    bin_sha="1f6da8f8d7fead8f9f32062b283e3e482e1f6afb278106c8764b9ec2b54839e3",
    model=ROOT / "g3" / "cabir" / "cabir_model.json",
    cab_blocks=0xC00CF2A8, cab_names_addr=0xC00D47D8, text_section=9, zorgan_art=0xC0081C80, art=True,
    flash_image=0x25000, flash_end=0xF3000, flash_limit=0xF3000, flash_presets=0xF4000,
    builder=ROOT / "g3" / "g3_rebuild_image.py")

G5 = Pedal(
    id="g5", name="G5", firmware="1.20", updater="Zoom G5 System v1.20 Updater.exe",
    exe_sha="bd43552be26a226d3fa4c3a906de5ef102b013538645d258688dd4862e48f791",
    bin_sha="c5b1b2c77b12bfbe9a8e2ec2ad698d964bcebf26f19fd804fff7fb0318503162",
    model=ROOT / "g5" / "cabir_model_g5.json",
    cab_blocks=0xC011B740, cab_names_addr=0xC0121948, text_section=7, zorgan_art=0xC00AFD00, art=False,
    flash_image=0x25000, flash_end=0x136000, flash_limit=0x1CF000, flash_presets=0x1D0000,
    builder=ROOT / "g5" / "g5_image.py")

PEDALS = (G3, G5)


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def by_updater(exe):
    """The pedal whose official updater has these bytes, or None."""
    s = sha256(exe)
    return next((p for p in PEDALS if p.exe_sha == s), None)


def by_bin(blob):
    """The pedal whose original firmware (BIN resource) has these bytes, or None."""
    s = sha256(blob)
    return next((p for p in PEDALS if p.bin_sha == s), None)


def by_id(ident):
    return next((p for p in PEDALS if p.id == ident), None)


def updater_names():
    return "\n".join(f"  {p.name}: {p.updater}" for p in PEDALS)
