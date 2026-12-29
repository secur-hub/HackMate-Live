#!/usr/bin/env python3
"""Il driver dello schermo KBL vero, visto per i due monitor: solo nomi e numeri, mai il codice. Serve capstone.

    due-monitor-analisi.py DRIVER [ALTRO ...]

Dice se due-monitor.py riconosce la funzione, chi la chiama e che cosa fa della risposta, che cosa chiama hwSetMode, e quali
funzioni si occupano della memoria dello schermo divisa fra le uscite (DBUF, watermark) e di quando una resta senza dati.
"""
import bisect
import importlib.util
import re
import struct
import sys
from pathlib import Path

import capstone

spec = importlib.util.spec_from_file_location("due_monitor", Path(__file__).with_name("due-monitor.py"))
dm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dm)


def carica(d):
    codice, nomi, tutti, p, dy = [], {}, [], 32, None
    for _ in range(struct.unpack_from("<I", d, 16)[0]):
        cmd, size = struct.unpack_from("<II", d, p)
        if cmd == 0x19:
            for k in range(struct.unpack_from("<I", d, p + 64)[0]):
                s = p + 72 + k * 80
                va, n = struct.unpack_from("<QQ", d, s + 32)
                fo, _, _, _, fl = struct.unpack_from("<5I", d, s + 48)
                if fl & 0x80000400:
                    codice.append((va, n, fo))
        elif cmd == 2:
            so, n, st, stn = struct.unpack_from("<4I", d, p + 8)
            for k in range(n):
                x, t, _, _, v = struct.unpack_from("<IBBHQ", d, so + k * 16)
                nome = d[st + x:d.index(b"\0", st + x)].decode("latin1")
                tutti.append(nome)
                if not t & 0xE0 and t & 0x0E == 0x0E:
                    nomi.setdefault(v, nome)
        elif cmd == 0xB:
            dy = struct.unpack_from("<II", d, p + 64)
        p += size
    esterne = {}
    for k in range(dy[1] if dy else 0):
        r, info = struct.unpack_from("<iI", d, dy[0] + k * 8)
        esterne[r] = tutti[info & 0xFFFFFF]
    return codice, nomi, esterne


def corto(n):
    m = re.match(r"__ZNK?(\d+)", n)
    if not m:
        return n[:90]
    i = m.end()
    classe, resto = n[i:i + int(m[1])], n[i + int(m[1]):]
    m = re.match(r"(\d+)", resto)
    return f"{classe}::{resto[m.end():m.end() + int(m[1])]}" if m else f"{classe}::{resto[:30]}"


def main(p):
    d = Path(p).read_bytes()
    try:
        print("due-monitor.py:", dm.stato(d))
        c = dm.corretto(d)
        print("dopo la correzione:", dm.stato(c), "; byte cambiati:", sum(x != y for x, y in zip(d, c)), "; lungo uguale:", len(c) == len(d))
    except dm.Sconosciuto as e:
        print("due-monitor.py: SCONOSCIUTO:", e)
    codice, nomi, esterne = carica(d)
    va0 = sorted(nomi)
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    print("funzioni con un nome:", len(va0), "; chiamate rilocate:", len(esterne))

    def istruzioni(va):
        a, m, f = next(s for s in codice if s[0] <= va < s[0] + s[1])
        fine = min(va0[bisect.bisect_right(va0, va)] if va0[-1] > va else a + m, a + m)
        return list(md.disasm(d[f + va - a:f + fine - a], va)), fine - va

    def bersaglio(i):
        if i.address + 1 in esterne:
            return esterne[i.address + 1]
        return nomi.get(int(i.op_str, 16)) if i.op_str.startswith("0x") else None

    chiamanti, dentro = {}, {}
    for va in va0:
        if not any(a <= va < a + m for a, m, _ in codice):
            continue
        ist, _ = istruzioni(va)
        for k, i in enumerate(ist):
            if i.mnemonic in ("call", "jmp") and (b := bersaglio(i)):
                dentro.setdefault(nomi[va], []).append(b)
                chiamanti.setdefault(b, []).append((nomi[va], " ; ".join(j.mnemonic for j in ist[k + 1:k + 4])))
    funzioni = {v: n for v, n in nomi.items() if any(a <= v < a + m for a, m, _ in codice)}
    bersagli = [n for n in funzioni.values() if "hwRegsNeedUpdate" in n]
    for n in bersagli:
        va = next(v for v, x in funzioni.items() if x == n)
        ist, lunga = istruzioni(va)
        print(f"\n{n}\n  lunga {lunga} byte, {sum(i.mnemonic == 'ret' for i in ist)} uscite")
        print("  chiama:", ", ".join(dict.fromkeys(corto(b) for b in dentro.get(n, []))) or "nessuno per nome")
        for chi, dopo in chiamanti.get(n, []):
            print("  chiamata da", corto(chi), "| dopo:", dopo)
    for parte in ("hwSetMode", "LightUpTMDS", "hwUpdateDBuf", "AllocateDBuf", "hwSetupMemory"):
        for n in sorted(x for x in funzioni.values() if parte.lower() in x.lower()):
            print(f"\n{corto(n)}\n  chiama:", ", ".join(dict.fromkeys(corto(b) for b in dentro.get(n, []))) or "-")
            print("  chiamata da:", ", ".join(dict.fromkeys(corto(c) for c, _ in chiamanti.get(n, []))) or "-")
    print("\nmemoria dello schermo, watermark, underrun, orologio:")
    for n in sorted({corto(x) for x in nomi.values() if re.search(r"dbuf|watermark|underrun|bandwidth|cdclk|cdclock|latency|sagv", x, re.I)}):
        print("  ", n)


def ytile(p):
    """Le parole dell'eseguibile che parlano di Y-tile, e quali funzioni le leggono."""
    d = Path(p).read_bytes()
    codice, nomi, _ = carica(d)
    va0, md = sorted(nomi), capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    q, sezioni = 32, []
    for _ in range(struct.unpack_from("<I", d, 16)[0]):
        cmd, size = struct.unpack_from("<II", d, q)
        if cmd == 0x19:
            for k in range(struct.unpack_from("<I", d, q + 64)[0]):
                s = q + 72 + k * 80
                sezioni.append((*struct.unpack_from("<QQ", d, s + 32), struct.unpack_from("<I", d, s + 48)[0]))
        q += size
    parole = {}
    for m in re.finditer(rb"[ -~]*YTil[ -~]*", d):
        for va, n, f in sezioni:
            if f and f <= m.start() < f + n:
                parole[va + m.start() - f] = m[0].decode()
    print(f"\n{Path(p).name}: parole con YTile: {sorted(set(parole.values())) or 'nessuna'}")
    for a, n, f in codice:
        for m in re.finditer(rb"[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d]", d[f:f + n]):
            dove = a + m.start()
            v = dove + 7 + struct.unpack_from("<i", d, f + m.start() + 3)[0]
            if v in parole:
                print("  ", parole[v], "letta da", corto(nomi[va0[bisect.bisect_right(va0, dove) - 1]]))
    print("  funzioni con YTile nel nome:", ", ".join(sorted({corto(x) for x in nomi.values() if "ytile" in x.lower()})) or "nessuna")


if __name__ == "__main__":
    main(sys.argv[1])
    for altro in sys.argv[1:]:
        ytile(altro)
