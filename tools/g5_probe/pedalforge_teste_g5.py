"""PedalForge - teste de leitura da Zoom G5 (só lê, não grava nada na pedaleira).

Pede à pedaleira: quem ela é, o patch aberto e cada patch da memória; depois escuta
o que ela manda enquanto a pessoa usa a pedaleira. Tudo vai para um arquivo .txt
que deve ser enviado de volta. Só biblioteca padrão do Python (winmm do Windows).
Uso: pedalforge_teste_g5.exe   (ou: python pedalforge_teste_g5.py [segundos de escuta])
"""
import ctypes
import os
import platform
import queue
import sys
import time
from ctypes import wintypes
from pathlib import Path

VERSION = "1"
G3_MODELS = (0x59, 0x5A, 0x51, 0x4E)
LISTEN = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 90


class MIDIHDR(ctypes.Structure):
    _fields_ = [("lpData", ctypes.c_void_p), ("dwBufferLength", wintypes.DWORD),
                ("dwBytesRecorded", wintypes.DWORD), ("dwUser", ctypes.c_size_t),
                ("dwFlags", wintypes.DWORD), ("lpNext", ctypes.c_void_p),
                ("reserved", ctypes.c_size_t), ("dwOffset", wintypes.DWORD),
                ("dwReserved", ctypes.c_size_t * 8)]


class Caps(ctypes.Structure):
    _fields_ = [("wMid", wintypes.WORD), ("wPid", wintypes.WORD), ("vDriverVersion", wintypes.DWORD),
                ("szPname", wintypes.WCHAR * 32), ("rest", ctypes.c_byte * 64)]


CALLBACK = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.UINT, ctypes.c_size_t,
                              ctypes.c_size_t, ctypes.c_size_t)


class Port:
    def __init__(self, log):
        w = self.w = ctypes.WinDLL("winmm")
        self.log = log
        ins = [self._name(w.midiInGetDevCapsW, i) for i in range(w.midiInGetNumDevs())]
        outs = [self._name(w.midiOutGetDevCapsW, i) for i in range(w.midiOutGetNumDevs())]
        log(f"portas MIDI de entrada: {ins}")
        log(f"portas MIDI de saida:   {outs}")
        pi = next((i for i, n in enumerate(ins) if "zoom" in n.lower()), None)
        po = next((i for i, n in enumerate(outs) if "zoom" in n.lower()), None)
        if pi is None or po is None:
            raise RuntimeError("Nenhuma pedaleira Zoom encontrada. Ligue a G5 pela USB e tente de novo.")
        self.q = queue.Queue()
        self.cb = CALLBACK(self._on_in)
        self.hin, self.hout = wintypes.HANDLE(), wintypes.HANDLE()
        self.bufs = []
        if w.midiInOpen(ctypes.byref(self.hin), pi, self.cb, 0, 0x30000) or \
           w.midiOutOpen(ctypes.byref(self.hout), po, 0, 0, 0):
            raise RuntimeError("A porta da pedaleira está ocupada. Feche o Edit&Share, o Guitar Lab, "
                               "o PedalForge e outros programas de música e tente de novo.")
        for _ in range(16):
            b = ctypes.create_string_buffer(65536)
            h = MIDIHDR(ctypes.cast(b, ctypes.c_void_p), 65536)
            self.bufs.append((b, h))
            self._add(h)
        w.midiInStart(self.hin)

    @staticmethod
    def _name(fn, i):
        c = Caps()
        fn(i, ctypes.byref(c), ctypes.sizeof(c))
        return c.szPname

    def _add(self, h):
        h.dwBytesRecorded = 0
        h.dwFlags = 0
        self.w.midiInPrepareHeader(self.hin, ctypes.byref(h), ctypes.sizeof(h))
        self.w.midiInAddBuffer(self.hin, ctypes.byref(h), ctypes.sizeof(h))

    def _on_in(self, h, msg, inst, p1, p2):
        if msg == 0x3C4:                                   # MIM_LONGDATA
            self.q.put(p1)
        elif msg == 0x3C3:                                 # MIM_DATA
            st = p1 & 0xFF
            n = 2 if st & 0xF0 in (0xC0, 0xD0) else 1 if st >= 0xF8 else 3
            self.q.put(bytes((p1 >> (8 * i)) & 0xFF for i in range(n)))

    def recv(self, timeout):
        end = time.monotonic() + timeout
        while True:
            try:
                item = self.q.get(timeout=max(0.0, end - time.monotonic()))
            except queue.Empty:
                return None
            if isinstance(item, bytes):
                data = item
            else:
                data = b""
                for b, h in self.bufs:
                    if ctypes.addressof(h) == item:
                        data = b.raw[:h.dwBytesRecorded]
                        self.w.midiInUnprepareHeader(self.hin, ctypes.byref(h), ctypes.sizeof(h))
                        if self.hin:
                            self._add(h)
            if data:
                if data[:1] != b"\xfe":                     # active sensing
                    self.log("<- " + data.hex(" "))
                    return data

    def send(self, data):
        self.log("-> " + data.hex(" "))
        if data[0] == 0xF0:
            b = ctypes.create_string_buffer(bytes(data), len(data))
            h = MIDIHDR(ctypes.cast(b, ctypes.c_void_p), len(data))
            self.w.midiOutPrepareHeader(self.hout, ctypes.byref(h), ctypes.sizeof(h))
            self.w.midiOutLongMsg(self.hout, ctypes.byref(h), ctypes.sizeof(h))
            end = time.monotonic() + 2
            while not h.dwFlags & 1 and time.monotonic() < end:      # MHDR_DONE
                time.sleep(0.002)
            self.w.midiOutUnprepareHeader(self.hout, ctypes.byref(h), ctypes.sizeof(h))
        else:
            self.w.midiOutShortMsg(self.hout, sum(b << (8 * i) for i, b in enumerate(data)))

    def drain(self, sec):
        end = time.monotonic() + sec
        while self.recv(max(0.0, end - time.monotonic())) is not None:
            pass

    def ask(self, data, want, timeout=1.5):
        """Sends data, returns the first SysEx answer whose 5th byte is in want (others are logged too)."""
        self.send(data)
        end = time.monotonic() + timeout
        while True:
            r = self.recv(max(0.0, end - time.monotonic()))
            if r is None:
                return None
            if len(r) > 4 and r[0] == 0xF0 and (r[1] == 0x7E or r[4] in want):
                return r

    def close(self):
        w = self.w
        w.midiInStop(self.hin)
        w.midiInReset(self.hin)
        for b, h in self.bufs:
            w.midiInUnprepareHeader(self.hin, ctypes.byref(h), ctypes.sizeof(h))
        w.midiInClose(self.hin)
        w.midiOutReset(self.hout)
        w.midiOutClose(self.hout)


def out_file():
    base = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    name = time.strftime("pedalforge_teste_g5_%Y%m%d_%H%M%S.txt")
    for d in (base, Path.home() / "Desktop", Path.home()):
        try:
            p = d / name
            p.write_text("", encoding="utf-8")
            return p
        except OSError:
            continue
    raise RuntimeError("não consegui criar o arquivo de resultado")


def main():
    path = out_file()
    f = path.open("w", encoding="utf-8")
    t0 = time.monotonic()

    def log(s):
        f.write(f"{time.monotonic() - t0:8.3f}  {s}\n")
        f.flush()

    def say(s):
        print(s, flush=True)
        log("# " + s)

    say(f"PedalForge - teste de leitura da G5 (v{VERSION}). Este programa SÓ LÊ: não grava nada na pedaleira.")
    log(f"windows {platform.platform()}  python {platform.python_version()}")
    port = Port(log)
    editor = False
    try:
        port.drain(0.5)
        r = port.ask(bytes([0xF0, 0x7E, 0x00, 0x06, 0x01, 0xF7]), (), 2.0)
        if not r or len(r) < 10 or r[1] != 0x7E:
            raise RuntimeError("A pedaleira não respondeu. Confira o cabo USB e se ela está ligada normalmente "
                               "(não no modo de atualização).")
        model = r[6]
        ver = bytes(r[10:14]).decode("ascii", "replace") if len(r) >= 14 else "?"
        say(f"Pedaleira: modelo 0x{model:02X}, firmware {ver}")
        if model in G3_MODELS:
            say("Isto é uma G3 (o teste é para a G5, mas segue assim mesmo).")

        def z(*body):
            return bytes([0xF0, 0x52, 0x00, model, *body, 0xF7])

        say("1/4 Patch aberto, antes do modo editor...")
        port.ask(z(0x29), (0x28,), 2.0)
        port.drain(0.5)
        say("2/4 Modo editor e patch aberto...")
        port.send(z(0x50))
        editor = True
        port.drain(1.0)
        port.ask(z(0x29), (0x28,), 2.0)
        port.drain(0.5)

        say("3/4 Lendo os patches da memória (leva uns minutos)...")
        got, misses, n = 0, 0, 0
        while n < (100 if model in G3_MODELS else 297) and misses < 3:
            msg = z(0x09, 0x00, 0x00, n) if model in G3_MODELS else z(0x09, (n // 3) >> 7, (n // 3) & 0x7F, n % 3)
            r = port.ask(msg, (0x08, 0x00), 2.0)
            if r is not None and r[4] == 0x08:
                got += 1
                misses = 0
            else:
                misses += 1
            n += 1
            if n % 10 == 0:
                print(f"   {n} pedidos, {got} patches lidos", flush=True)
        say(f"   {got} patches lidos ({n} pedidos)")

        say("")
        say(f"4/4 Agora use a pedaleira por {LISTEN} segundos, nesta ordem (o programa só escuta):")
        say("   a) aperte o footswitch de um efeito duas vezes (desliga e liga de volta);")
        say("   b) gire um knob um pouco e VOLTE ele exatamente para onde estava;")
        say("   c) troque para o patch seguinte e volte para este;")
        say("   d) troque de efeito num pedal e volte para o efeito que estava, se souber fazer.")
        end = time.monotonic() + LISTEN
        last = -1
        while time.monotonic() < end:
            left = int(end - time.monotonic())
            if left // 10 != last:
                last = left // 10
                print(f"   faltam {left} s", flush=True)
            port.recv(min(1.0, max(0.0, end - time.monotonic())))
        say("   fim da escuta")
        port.ask(z(0x29), (0x28,), 2.0)
        port.drain(0.5)
    finally:
        if editor:
            port.send(z(0x51))
            port.drain(0.5)
        port.close()
        f.close()
    print(f"\nPronto! Envie este arquivo para quem pediu o teste:\n   {path}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:                                  # noqa: BLE001
        print(f"\nERRO: {e}")
    if getattr(sys, "frozen", False) or os.environ.get("PROBE_PAUSE"):
        input("\nAperte Enter para fechar.")
