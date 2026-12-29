"""Finds the Zoom pedal on USB and asks who it is (no window code here)."""
import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "loader"))
import zoom_usb                                               # noqa: E402
from .i18n import t

# model IDs by pedal, from the official updaters (zoom_usb.MODELS)
PEDAL_OF_MODEL = {m: p for p, ids in zoom_usb.MODELS.items() for m in ids}
NAMES = {"g3": "Zoom G3", "g5": "Zoom G5", "g6": "Zoom G6"}
G6_MODEL = 0x6E                    # shared with the MS "+" pedals: only the port's name tells the G6


def pedal_of(model, port_name):
    if model == G6_MODEL:
        return "g6" if "g6" in port_name.lower() else None
    return PEDAL_OF_MODEL.get(model)


@dataclass
class Found:
    """What the pedal answered. pedal is "g3", "g5", "g6" or None for a Zoom we do not support."""
    port: str
    model: int
    version: str
    pedal: str | None

    @property
    def name(self):
        return NAMES.get(self.pedal, f"Zoom (modelo 0x{self.model:02X})")

    @property
    def update_mode(self):
        """The bootloader answers with its own version (1.xx on the G3); the firmware with 2.xx."""
        return self.pedal == "g3" and self.version.startswith("1.")


class NotFound(Exception):
    pass


def zoom_ports():
    ins, outs = zoom_usb.ports()
    return [n for n in outs if "zoom" in n.lower() and n in ins]


def identify(port_name="ZOOM", timeout=4.0):
    """Found for the pedal on the first MIDI port named like `port_name`.
    Raises NotFound with a message for the user when there is no port or no answer."""
    if not zoom_ports():
        raise NotFound(t("Nenhuma pedaleira Zoom na USB.", "No Zoom pedal on USB."))
    try:
        port = zoom_usb.MidiPort(port_name)
    except zoom_usb.FlashError as e:
        raise NotFound(str(e)) from None
    with port:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            port.send(bytes([0xF0, 0x7E, 0x7F, 0x06, 0x01, 0xF7]))
            stop = min(end, time.monotonic() + 1.0)
            while (left := stop - time.monotonic()) > 0:
                m = port.recv(left)
                if m and len(m) >= 7 and m[1] == 0x7E and m[3:6] == b"\x06\x02\x52":
                    version = bytes(m[10:14]).decode("ascii", "replace") if len(m) >= 15 else "?"
                    return Found(port.name, m[6], version, pedal_of(m[6], port.name))
    raise NotFound(t("A pedaleira está na USB mas não respondeu. Feche o Edit&Share e tente de novo.", "The pedal is on USB but did not answer. Close Edit&Share and try again."))
