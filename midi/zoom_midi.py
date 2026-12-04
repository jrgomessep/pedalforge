"""zoom_midi.py - talks to a Zoom G3/G5 over USB MIDI (SysEx) from the PC.

Experimental. Windows only (winmm through ctypes, no extra packages). Close any other
program using the pedal's MIDI port first (e.g. the manufacturer's editor).
The protocol is in PROTOCOL.md, next to this file.

    python midi/zoom_midi.py ports              list MIDI ports
    python midi/zoom_midi.py identify           asks the pedal who it is (model, firmware)
    python midi/zoom_midi.py listen             editor mode on; prints what the pedal sends
                                                 (press/turn things on the pedal); Ctrl+C ends
    python midi/zoom_midi.py off 4              turns effect slot 4 off (slots 0..5)
    python midi/zoom_midi.py on 4               turns it on
    python midi/zoom_midi.py set 4 2 5          slot 4, parameter 2, value 5
    python midi/zoom_midi.py patch              asks for the current patch and prints it (slots, name)
    python midi/zoom_midi.py program 5          selects patch 5 (Bank Select 0 + Program Change)
    python midi/zoom_midi.py store 5            saves the current patch, edits included, as patch 5
                                                 (WRITES TO THE PEDAL'S MEMORY)
    python midi/zoom_midi.py patch --save NAME  ...and saves it to midi/patches/NAME.syx
    python midi/zoom_midi.py diff A B           compares two saved patches (raw and unpacked)

Changes are like turning a knob on the pedal: they are lost when editor mode is turned off,
unless the patch is saved (store) first.

Zoom SysEx (G3 family; see PROTOCOL.md for what is confirmed):
    F0 52 00 <model> 50 F7                      editor mode on   (51 = off)
    F0 52 00 <model> 31 <slot> <param> <lo> <hi> F7
                                                parameter change; param 0 = on/off,
                                                1 = effect type, 2.. = knobs
    F0 52 00 <model> 29 F7                      request current patch (answer: ... 28 ...)
<model> comes from the identity answer (F0 7E .. 06 02 52 <model> ...).
"""
import argparse
import ctypes
import queue
import sys
import time
from pathlib import Path
from ctypes import wintypes

winmm = ctypes.WinDLL("winmm")
MHDR_DONE = 0x1
CALLBACK_FUNCTION = 0x30000
MIM_DATA, MIM_LONGDATA = 0x3C3, 0x3C4


class MIDIHDR(ctypes.Structure):
    _fields_ = [("lpData", ctypes.c_void_p), ("dwBufferLength", wintypes.DWORD),
                ("dwBytesRecorded", wintypes.DWORD), ("dwUser", ctypes.c_size_t),
                ("dwFlags", wintypes.DWORD), ("lpNext", ctypes.c_void_p),
                ("reserved", ctypes.c_size_t), ("dwOffset", wintypes.DWORD),
                ("dwReserved", ctypes.c_size_t * 8)]


class MIDIINCAPSW(ctypes.Structure):
    _fields_ = [("wMid", wintypes.WORD), ("wPid", wintypes.WORD), ("vDriverVersion", wintypes.UINT),
                ("szPname", wintypes.WCHAR * 32), ("dwSupport", wintypes.DWORD)]


class MIDIOUTCAPSW(ctypes.Structure):
    _fields_ = [("wMid", wintypes.WORD), ("wPid", wintypes.WORD), ("vDriverVersion", wintypes.UINT),
                ("szPname", wintypes.WCHAR * 32), ("wTechnology", wintypes.WORD),
                ("wVoices", wintypes.WORD), ("wNotes", wintypes.WORD),
                ("wChannelMask", wintypes.WORD), ("dwSupport", wintypes.DWORD)]


MidiInProc = ctypes.WINFUNCTYPE(None, ctypes.c_void_p, wintypes.UINT, ctypes.c_size_t,
                                ctypes.c_size_t, ctypes.c_size_t)


def check(rc, what):
    if rc:
        buf = ctypes.create_unicode_buffer(256)
        winmm.midiOutGetErrorTextW(rc, buf, 256)
        raise OSError(f"{what}: {buf.value or rc}")


def ports():
    ins, outs = [], []
    for i in range(winmm.midiInGetNumDevs()):
        c = MIDIINCAPSW()
        if not winmm.midiInGetDevCapsW(i, ctypes.byref(c), ctypes.sizeof(c)):
            ins.append(c.szPname)
    for i in range(winmm.midiOutGetNumDevs()):
        c = MIDIOUTCAPSW()
        if not winmm.midiOutGetDevCapsW(i, ctypes.byref(c), ctypes.sizeof(c)):
            outs.append(c.szPname)
    return ins, outs


def hexs(data):
    return " ".join(f"{b:02X}" for b in data)


class Pedal:
    def __init__(self, name="ZOOM"):
        ins, outs = ports()
        try:
            iin = next(i for i, n in enumerate(ins) if name.lower() in n.lower())
            iout = next(i for i, n in enumerate(outs) if name.lower() in n.lower())
        except StopIteration:
            raise SystemExit(f"no MIDI port named like '{name}'. Ports: in={ins} out={outs}")
        self.port = outs[iout]
        self.q = queue.Queue()
        self.hout = ctypes.c_void_p()
        check(winmm.midiOutOpen(ctypes.byref(self.hout), iout, None, None, 0), "midiOutOpen")
        self._cb = MidiInProc(self._on_in)
        self.hin = ctypes.c_void_p()
        check(winmm.midiInOpen(ctypes.byref(self.hin), iin, self._cb, None, CALLBACK_FUNCTION),
              "midiInOpen (is Edit&Share open?)")
        self.bufs = []
        for _ in range(8):
            b = ctypes.create_string_buffer(4096)
            h = MIDIHDR(lpData=ctypes.cast(b, ctypes.c_void_p), dwBufferLength=4096)
            self.bufs.append((b, h))
            self._add(h)
        winmm.midiInStart(self.hin)
        self.model = None

    def _add(self, h):
        h.dwFlags = 0
        h.dwBytesRecorded = 0
        winmm.midiInPrepareHeader(self.hin, ctypes.byref(h), ctypes.sizeof(h))
        winmm.midiInAddBuffer(self.hin, ctypes.byref(h), ctypes.sizeof(h))

    def _on_in(self, h, msg, inst, p1, p2):     # only queues: winmm calls are not allowed here
        if msg == MIM_DATA:
            st = p1 & 0xFF
            n = 1 if st in (0xF6, 0xF8, 0xFA, 0xFB, 0xFC, 0xFE, 0xFF) else 2 if st & 0xF0 in (0xC0, 0xD0) else 3
            self.q.put(bytes([(p1 >> (8 * i)) & 0xFF for i in range(n)]))
        elif msg == MIM_LONGDATA:
            self.q.put(("long", p1))

    def recv(self, timeout):
        """Next message (bytes) or None."""
        end = time.time() + timeout
        while True:
            try:
                m = self.q.get(timeout=max(0.0, end - time.time()))
            except queue.Empty:
                return None
            if isinstance(m, bytes):
                return m
            for b, h in self.bufs:                       # a SysEx buffer came back
                if ctypes.addressof(h) == m[1]:
                    data = b.raw[:h.dwBytesRecorded]
                    winmm.midiInUnprepareHeader(self.hin, ctypes.byref(h), ctypes.sizeof(h))
                    if self.hin:
                        self._add(h)
                    if data:
                        return data

    def drain(self, seconds=0.3):
        """Everything received during `seconds` (the G3 sends status messages all the time,
        so this waits a fixed time, not for silence)."""
        out, end = [], time.time() + seconds
        while (left := end - time.time()) > 0:
            m = self.recv(left)
            if m is not None:
                out.append(m)
        return out

    def send(self, data):
        data = bytes(data)
        b = ctypes.create_string_buffer(data, len(data))
        h = MIDIHDR(lpData=ctypes.cast(b, ctypes.c_void_p), dwBufferLength=len(data))
        check(winmm.midiOutPrepareHeader(self.hout, ctypes.byref(h), ctypes.sizeof(h)), "prepare")
        check(winmm.midiOutLongMsg(self.hout, ctypes.byref(h), ctypes.sizeof(h)), "midiOutLongMsg")
        while not h.dwFlags & MHDR_DONE:
            time.sleep(0.001)
        winmm.midiOutUnprepareHeader(self.hout, ctypes.byref(h), ctypes.sizeof(h))
        print(">>", hexs(data))

    def short(self, *data):
        """Short MIDI message (1-3 bytes), e.g. Program Change C0 nn."""
        check(winmm.midiOutShortMsg(self.hout, sum(b << (8 * i) for i, b in enumerate(data))),
              "midiOutShortMsg")
        print(">>", hexs(data))

    def program(self, n):
        """Selects patch n the way the pedal reports it: Bank Select MSB/LSB 0, Program Change."""
        self.short(0xB0, 0x00, 0x00)
        self.short(0xB0, 0x20, 0x00)
        self.short(0xC0, n & 0x7F)

    def store(self, n):
        """Saves the current patch (with unsaved edits) as patch n: the message the pedal
        sends when STORE is used on it (PROTOCOL.md, 2.8). Writes to the pedal's memory."""
        self.zoom(0x32, 0x01, 0x00, 0x00, n & 0x7F, 0x00, 0x00, 0x00, 0x00, 0x00)

    def identify(self):
        self.send([0xF0, 0x7E, 0x7F, 0x06, 0x01, 0xF7])
        end = time.time() + 2
        while time.time() < end:
            m = self.recv(end - time.time())
            if m and len(m) > 7 and m[:2] == b"\xF0\x7E" and m[3:6] == b"\x06\x02\x52":
                print("<<", hexs(m))
                self.model = m[6]
                fw = bytes(m[10:14]).decode("ascii", "replace")
                print(f"Zoom model 0x{self.model:02X}, firmware {fw}")
                return self.model
        raise SystemExit("the pedal did not answer the identity request")

    def zoom(self, *body):
        self.send([0xF0, 0x52, 0x00, self.model, *body, 0xF7])

    def editor(self, on):
        self.zoom(0x50 if on else 0x51)

    def param(self, slot, param, value):
        self.zoom(0x31, slot, param, value & 0x7F, (value >> 7) & 0x7F)

    def close(self):
        if self.hin:
            winmm.midiInStop(self.hin)
            winmm.midiInReset(self.hin)
            h, self.hin = self.hin, None
            for b, hd in self.bufs:
                winmm.midiInUnprepareHeader(h, ctypes.byref(hd), ctypes.sizeof(hd))
            winmm.midiInClose(h)
        if self.hout:
            winmm.midiOutClose(self.hout)
            self.hout = None


PATCH_DIR = Path(__file__).resolve().parent / "patches"


def patch_file(name):
    f = Path(name)
    return f if f.suffix == ".syx" and f.exists() else PATCH_DIR / f"{name}.syx"


def unpack7(data):
    """MIDI 7-bit unpacking: in each group of 8 bytes, the 1st holds the high bit of the
    next 7, bit 6 -> 1st byte, bit 0 -> 7th (PROTOCOL.md, 4.1)."""
    out = bytearray()
    for i in range(0, len(data), 8):
        hi, grp = data[i], data[i + 1:i + 8]
        out += bytes(b | (0x80 if hi >> (6 - j) & 1 else 0) for j, b in enumerate(grp))
    return bytes(out)


def decode(msg):
    """Slots, level and name of a patch dump (answer 28), as in PROTOCOL.md section 4."""
    u = unpack7(msg[5:-1])
    if len(u) < 90:
        return None
    lines = [f"name '{u[80:90].decode('ascii', 'replace').rstrip()}', patch level {u[72]}"]
    for s in range(6):
        blk = u[12 * s:12 * s + 12]
        b = int.from_bytes(blk, "little")
        knobs = [(b >> 9) & 0x1FFF, (b >> 22) & 0x1FFF, (b >> 35) & 0x1FFF, *blk[6:11]]
        lines.append(f"  slot {s}: {'on ' if b & 1 else 'off'} effect {(b >> 1) & 0xFF:3d}  "
                     f"knobs {' '.join(map(str, knobs))}")
    return "\n".join(lines)


def show_diff(a, b, label):
    print(f"{label}: {len(a)} / {len(b)} bytes")
    n = 0
    for i in range(max(len(a), len(b))):
        x = a[i] if i < len(a) else None
        y = b[i] if i < len(b) else None
        if x != y:
            n += 1
            fx = "--" if x is None else f"{x:02X}"
            fy = "--" if y is None else f"{y:02X}"
            print(f"  [{i:3d}] {fx} -> {fy}")
    if not n:
        print("  identical")


def diff(na, nb):
    a, b = patch_file(na).read_bytes(), patch_file(nb).read_bytes()
    show_diff(a, b, "raw (whole message)")
    body = slice(5, -1)                                  # after F0 52 00 <model> 28, before F7
    ua, ub = unpack7(a[body]), unpack7(b[body])
    show_diff(ua, ub, "unpacked body")
    print("unpacked A:", hexs(ua))
    print("text A:", "".join(chr(c) if 32 <= c < 127 else "." for c in ua))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["ports", "identify", "listen", "on", "off", "set", "patch", "program", "store", "diff"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--save", metavar="NAME", help="patch: save the answer to midi/patches/NAME.syx")
    ap.add_argument("--port", default="ZOOM", help="part of the MIDI port name (default ZOOM)")
    ap.add_argument("--seconds", type=float, default=0, help="listen: stop after this many seconds")
    a = ap.parse_args()

    if a.cmd == "ports":
        ins, outs = ports()
        print("in: ", ins)
        print("out:", outs)
        return
    if a.cmd == "diff":
        diff(*a.args)
        return
    a.args = [int(x) for x in a.args]
    p = Pedal(a.port)
    print("port:", p.port)
    try:
        p.identify()
        if a.cmd == "identify":
            return
        p.editor(True)
        for m in p.drain():
            print("<<", hexs(m))
        if a.cmd == "listen":
            print("listening: press/turn things on the pedal (Ctrl+C ends)")
            end = time.time() + a.seconds if a.seconds else None
            last17 = None
            try:
                while end is None or time.time() < end:
                    m = p.recv(0.5)
                    if not m:
                        continue
                    if m[4:5] == b"\x17":                 # periodic status: shown only when it changes
                        if m == last17:
                            continue
                        last17 = m
                    print(time.strftime("%H:%M:%S"), "<<", hexs(m), flush=True)
            except KeyboardInterrupt:
                pass
        elif a.cmd in ("on", "off"):
            (slot,) = a.args
            p.param(slot, 0, 1 if a.cmd == "on" else 0)
        elif a.cmd == "set":
            slot, param, value = a.args
            p.param(slot, param, value)
        elif a.cmd == "patch":
            p.zoom(0x29)
        elif a.cmd == "program":
            (n,) = a.args
            p.program(n)
        elif a.cmd == "store":
            (n,) = a.args
            p.store(n)
        for m in p.drain(0.5):
            print("<<", hexs(m))
            if a.cmd == "patch" and m[:5] == bytes([0xF0, 0x52, 0x00, p.model, 0x28]):
                print(decode(m) or "(short patch dump)")
            if a.cmd == "patch" and a.save and m[:5] == bytes([0xF0, 0x52, 0x00, p.model, 0x28]):
                PATCH_DIR.mkdir(parents=True, exist_ok=True)
                f = PATCH_DIR / f"{a.save}.syx"
                f.write_bytes(m)
                print("saved", f)
        p.editor(False)
        p.drain(0.2)
    finally:
        p.close()


if __name__ == "__main__":
    main()
