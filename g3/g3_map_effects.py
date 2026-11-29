#!/usr/bin/env python3
"""
g3_map_effects.py - mapa-mestre dos efeitos da Zoom G3 (firmware 2.10).

Entrada: a pasta gerada pelo g3_extract.py (secNN_<addr>.bin + manifest.json)
e, opcionalmente, a pasta de disassembly do g3_wrap_for_dis6x.py --dis.

Estrutura usada (ver DIARIO_DECISOES.md, sessoes 3 e 4):
  array de IDs em 0xC00D3870 (117 entradas); entrada = registro OnOff do efeito
  entrada + 0x28 = descritor (nome, +0x14 init, +0x18 audio, +0x20 custo float)
  entrada + 0x50 + 40*i = parametro i (nome, +0x0A max, +0x0C padrao,
                           +0x14 handler, +0x1C formatador?, +0x24 flag)
  Os parametros terminam no OnOff do proximo efeito ou num registro que nao
  tem cara de parametro.
  Secao 11 = .cinit: registros [tamanho][destino][dados], alinhados a 8.

Uso:
    python g3_map_effects.py <pasta_secoes> <saida.json> [--dis <pasta_dis>] [--md <saida.md>]
"""
import argparse
import json
import re
import struct
from collections import defaultdict
from pathlib import Path

ID_ARRAY = 0xC00D3870
N_IDS = 117
EPILOGUE = 0xC00646E0          # helper que restaura registradores e retorna
SLOT_ID_FIELD = 0xC00C3724      # registro de slot + 4 (ID do efeito)


class Mem:
    def __init__(self, folder):
        man = json.loads((folder / "manifest.json").read_text())
        self.secs = []
        for s in man["sections"]:
            a = int(s["addr"], 16)
            data = (folder / f"sec{s['index']:02d}_{a:08x}.bin").read_bytes()
            self.secs.append((s["index"], a, data))

    @classmethod
    def from_ais(cls, blob):
        """Monta a memoria direto do recurso BIN (stream AIS), sem pasta de secoes.
        Cada secao guarda tambem 'file_off' (offset do payload dentro do blob)."""
        self = cls.__new__(cls)
        self.secs, self.file_off = [], {}
        p, idx = 4, 0
        while p < len(blob):
            op = struct.unpack_from("<I", blob, p)[0]
            if op == 0x58535901:                         # SectionLoad
                addr, size = struct.unpack_from("<II", blob, p + 4)
                self.secs.append((idx, addr, blob[p + 12:p + 12 + size]))
                self.file_off[idx] = p + 12
                idx += 1
                p += 12 + ((size + 3) & ~3)
            elif op == 0x5853590D:                       # FunctionExecute
                p += 8 + 4 * (struct.unpack_from("<I", blob, p + 4)[0] >> 16)
            elif op == 0x58535907:                       # Set
                p += 20
            elif op == 0x58535906:                       # JumpClose
                p += 8
            elif op == 0x58535963:                       # SeqReadEnable
                p += 4
            else:
                raise ValueError(f"opcode AIS desconhecido {op:#x} em {p:#x}")
        if p != len(blob):
            raise ValueError("stream AIS nao fecha no fim do arquivo")
        return self

    def find(self, addr):
        for i, a, d in self.secs:
            if a <= addr < a + len(d):
                return i, d, addr - a
        return None

    def u32(self, addr):
        f = self.find(addr)
        return struct.unpack_from("<I", f[1], f[2])[0] if f else None

    def u16(self, addr):
        f = self.find(addr)
        return struct.unpack_from("<H", f[1], f[2])[0] if f else None

    def f32(self, addr):
        f = self.find(addr)
        return struct.unpack_from("<f", f[1], f[2])[0] if f else None

    def raw(self, addr, n):
        f = self.find(addr)
        return f[1][f[2]:f[2] + n] if f else b""

    def section_of(self, addr):
        f = self.find(addr)
        return f[0] if f else None

    def cinit(self, sec_index=11):
        _, base, d = next(s for s in self.secs if s[0] == sec_index)
        out, o = [], 0
        while o + 8 <= len(d):
            n, dest = struct.unpack_from("<II", d, o)
            if n == 0 or n > len(d) or not (0xC0000000 <= dest < 0xC0200000 or 0x11800000 <= dest < 0x11F10000):
                o += 4          # padding / fim; avanca devagar
                continue
            out.append(dict(src=base + o + 8, dest=dest, size=n))
            o += (8 + n + 7) & ~7
        return out


def is_code(mem, p):
    s = mem.section_of(p) if p else None
    return s in (0, 1, 2, 4, 5, 6, 7, 8)


def name_of(raw):
    z = raw.find(b"\0")
    nm = raw[: z if z >= 0 else len(raw)]
    if 0 < len(nm) <= 10 and re.fullmatch(rb"[ -~]+", nm):
        return nm.decode()
    return None


def parse_param(mem, a):
    raw = mem.raw(a, 0x28)
    if len(raw) < 0x28:
        return None
    nm = name_of(raw[:10])
    w = struct.unpack("<10I", raw)
    if not nm:
        return None
    return dict(addr=a, name=nm, max=struct.unpack_from("<H", raw, 0x0A)[0],
                default=struct.unpack_from("<H", raw, 0x0C)[0],
                handler=w[5], fmt=w[7], flag=w[9])


def parse_effects(mem):
    entries = [mem.u32(ID_ARRAY + 4 * i) for i in range(N_IDS)]
    starts = sorted(e for e in entries if e)
    effects = []
    for eid, ent in enumerate(entries):
        d = ent + 0x28
        nm = name_of(mem.raw(d, 10))
        p20, p24 = mem.u32(d + 0x14), mem.u32(d + 0x18)
        if not nm or not (is_code(mem, p20) and is_code(mem, p24)):
            effects.append(dict(id=eid, entry=ent, name=None))
            continue
        onoff = parse_param(mem, ent)
        nxt = min([s for s in starts if s > ent] or [ent + 0x28 * 40])
        params, a = [], d + 0x28
        while a < nxt:
            p = parse_param(mem, a)
            if not p or not (p["handler"] == 0 or is_code(mem, p["handler"])):
                break
            params.append(p)
            a += 0x28
        effects.append(dict(id=eid, entry=ent, desc=d, name=nm, init=p20, audio=p24,
                            cost=round(mem.f32(d + 0x20), 2), onoff=onoff,
                            params=params, tail_gap=nxt - a))
    return effects


# ------------------------------------------------------------ disassembly
LINE = re.compile(r"^([0-9a-f]{8})\s+[0-9a-f]+\s+(?:\|\|\s*)?(?:\[[ !]?[AB]\d+\]\s*)?(\S+)\s*(.*)$")


def load_dis(folder):
    lines = []
    for f in sorted(folder.glob("*.dis")):
        for l in f.read_text(errors="replace").splitlines():
            m = LINE.match(l.strip())
            if m:
                lines.append((int(m.group(1), 16), m.group(2), m.group(3)))
    lines.sort()
    index = {a: i for i, (a, _, _) in reversed(list(enumerate(lines)))}
    return lines, index


def scan_function(lines, index, start, limit=700):
    """Constantes MVK/MVKH, chamadas e uso do ID do slot ate o retorno."""
    i = index.get(start)
    if i is None:
        return None
    lo, consts, calls, end = {}, set(), [], None
    for a, op, args in lines[i:i + limit]:
        m = re.match(r"(0x[0-9a-f]+|-?\d+),(\w+)$", args.replace(" ", ""))
        if op.startswith("MVK") and not op.startswith("MVKH") and m:
            v = int(m.group(1), 0) & 0xFFFFFFFF
            lo[m.group(2)] = v
        elif op.startswith("MVKH") and m:
            r = m.group(2)
            v = (int(m.group(1), 0) & 0xFFFF0000) | (lo.get(r, 0) & 0xFFFF)
            consts.add(v)
        elif op.startswith("CALLP"):
            t = int(args.split(",")[0], 16)
            if t == EPILOGUE:
                end = a
                break
            calls.append(t)
        if ("B3" in args and (op.startswith("BNOP") or op.startswith("B."))) or op == "RET":
            end = a
            break
    return dict(end=end, consts=sorted(consts), calls=calls,
                reads_slot_id=SLOT_ID_FIELD in consts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("secoes", type=Path)
    ap.add_argument("saida", type=Path)
    ap.add_argument("--dis", type=Path)
    ap.add_argument("--md", type=Path)
    a = ap.parse_args()

    mem = Mem(a.secoes)
    effects = parse_effects(mem)
    cinit = mem.cinit()
    by_dest = {c["dest"]: c for c in cinit}

    dis = load_dis(a.dis) if a.dis else None
    if dis:
        for e in effects:
            if not e.get("name"):
                continue
            info = scan_function(*dis, e["init"])
            if info:
                info["cinit_refs"] = [dict(dest=hex(c), size=by_dest[c]["size"])
                                      for c in info["consts"] if c in by_dest]
                info["consts"] = [hex(c) for c in info["consts"]]
                info["calls"] = [hex(c) for c in info["calls"]]
                info["end"] = hex(info["end"]) if info["end"] else None
            e["init_scan"] = info

    engines = defaultdict(list)
    for e in effects:
        if e.get("name"):
            engines[hex(e["audio"])].append(e["name"])

    def hx(e):
        out = dict(e)
        for k in ("entry", "desc", "init", "audio"):
            if k in out and out[k] is not None:
                out[k] = hex(out[k])
        for p in ([out["onoff"]] if out.get("onoff") else []) + out.get("params", []):
            for k in ("addr", "handler", "fmt"):
                p[k] = hex(p[k])
        return out

    result = dict(effects=[hx(e) for e in effects],
                  engines={k: v for k, v in sorted(engines.items(), key=lambda kv: -len(kv[1]))},
                  cinit=[dict(src=hex(c["src"]), dest=hex(c["dest"]), size=c["size"]) for c in cinit])
    a.saida.write_text(json.dumps(result, indent=1, ensure_ascii=False))
    print(f"{sum(1 for e in effects if e.get('name'))} efeitos, {len(engines)} rotinas de audio, "
          f"{len(cinit)} registros .cinit -> {a.saida}")

    if a.md:
        L = ["# Mapa-mestre dos efeitos (gerado por g3_map_effects.py)", "",
             "| ID | Efeito | init | audio | custo | init le ID? | .cinit no init | parametros |",
             "|---|---|---|---|---|---|---|---|"]
        for e in effects:
            if not e.get("name"):
                L.append(f"| {e['id']} | (sem descritor; entrada {e['entry']:#x}) | | | | | | |")
                continue
            sc = e.get("init_scan") or {}
            ci = ", ".join(f"{c['dest']}({c['size']})" for c in sc.get("cinit_refs", [])) or ""
            ps = ", ".join(f"{p['name']} {p['max']}/{p['default']}" for p in e["params"])
            L.append(f"| {e['id']} | {e['name']} | {e['init']:#x} | {e['audio']:#x} | {e['cost']} | "
                     f"{'sim' if sc.get('reads_slot_id') else ''} | {ci} | {ps} |")
        L += ["", "## Rotinas de audio compartilhadas", ""]
        for k, v in result["engines"].items():
            L.append(f"- `{k}` ({len(v)}): {', '.join(v)}")
        a.md.write_text("\n".join(L) + "\n", encoding="utf-8")
        print("markdown ->", a.md)


if __name__ == "__main__":
    main()
