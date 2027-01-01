#!/usr/bin/env python3
"""F45b: come il driver dello schermo CFL di Tahoe (KDK 25G342, con i simboli) tratta gli impulsi HPD corti e lunghi, la
perdita del collegamento (link status, link training, link integrity) e il SINK_COUNT dell'LSPCON. Solo testo: nomi delle
funzioni, chi chiama chi (chiamate dirette), testi del driver. Il driver si legge solo nella macchina della prova.

  hpd-driver.py KEXT
"""
import bisect
import re
import struct
import sys
from pathlib import Path

CERCA = re.compile(r"HPD|Hpd|[Hh]ot[Pp]lug|ShortPulse|[Ss]hort|IRQ_HPD|[Ii]rqHpd|LinkTraining|[Ll]inkIntegrity|LinkStatus|"
                   r"LinkLoss|[Rr]etrain|SinkCount|SINK_COUNT|[Cc]onnectChange|ConnectionChange|processConnect|[Ll]ossOfSync|"
                   r"DisplayStatus|[Ii]nterrupt|[Dd]ongle|LSPCON|Lspcon|CheckLink|checkLink|LinkCheck|ServiceIRQ|DPCDIrq")
TESTI = re.compile(rb"[Ll]ink|HPD|[Hh]ot ?[Pp]lug|[Ss]hort|[Ss]ink ?[Cc]ount|[Ii]ntegrity|[Rr]etrain|[Dd]ongle|IRQ|LSPCON|"
                   rb"[Cc]onnect")
# funzioni da cui partire per seguire le chiamate (due livelli)
RADICI = re.compile(r"hpd|hotplug|shortpulse|irq|interrupt|linkintegrity|connectchange|linktraining|processconnect", re.I)


def leggi(k: bytes):
    segs, sez, simboli = {}, [], []
    p = 32
    for _ in range(struct.unpack_from("<I", k, 16)[0]):
        cmd, size = struct.unpack_from("<II", k, p)
        if cmd == 0x19:
            nome = k[p + 8:p + 24].rstrip(b"\0").decode()
            va, vs, fo, fs = struct.unpack_from("<4Q", k, p + 24)
            segs[nome] = (va, vs, fo)
            ns = struct.unpack_from("<I", k, p + 64)[0]
            for i in range(ns):
                q = p + 72 + i * 80
                sn = k[q:q + 16].rstrip(b"\0").decode()
                a, sz, off = struct.unpack_from("<QQI", k, q + 32)
                sez.append((nome, sn, a, sz, off))
        elif cmd == 0x2:
            so, nn, st, _ = struct.unpack_from("<4I", k, p + 8)
            for i in range(nn):
                sx, t, sect, _, v = struct.unpack_from("<IBBHQ", k, so + i * 16)
                if t & 0xE0 or t & 0x0E != 0x0E or not sect:
                    continue
                e = k.index(b"\0", st + sx)
                simboli.append((v, k[st + sx:e].decode(errors="replace")))
        p += size
    simboli.sort()
    return segs, sez, simboli


def smangla(n: str) -> str:
    """nome leggibile senza c++filt: Classe::metodo"""
    m = re.match(r"__ZN(\d+)(\w+)", n)
    if not m:
        return n
    try:
        parti, s = [], n[3:]
        while s and s[0].isdigit():
            j = re.match(r"\d+", s).group()
            parti.append(s[len(j):len(j) + int(j)])
            s = s[len(j) + int(j):]
        return "::".join(parti) if parti else n
    except Exception:
        return n


def main(kext: str) -> int:
    k = Path(kext).read_bytes()
    segs, sez, simboli = leggi(k)
    inizi = [v for v, _ in simboli]
    testo = next(s for s in sez if s[1] == "__text")
    tva, tsz, toff = testo[2], testo[3], testo[4]
    code = k[toff:toff + tsz]
    # chiamate dirette: da quale funzione a quale
    def fun(v):
        j = bisect.bisect_right(inizi, v) - 1
        return j
    chiama, chiamato = {}, {}
    for m in re.finditer(rb"\xe8", code):
        i = m.start()
        if i + 5 > len(code):
            continue
        t = tva + i + 5 + struct.unpack_from("<i", code, i + 1)[0]
        if not (tva <= t < tva + tsz):
            continue
        a, b = fun(tva + i), fun(t)
        if a < 0 or b < 0 or simboli[b][0] != t:
            continue
        chiama.setdefault(a, set()).add(b)
        chiamato.setdefault(b, set()).add(a)
    print(f"simboli {len(simboli)}, testo {tsz} byte")
    sel = [j for j, (v, n) in enumerate(simboli) if CERCA.search(n) and tva <= v < tva + tsz]
    print(f"\n== funzioni che parlano di HPD, impulsi corti, collegamento, SINK_COUNT, interruzioni ({len(sel)})")
    for j in sel:
        lung = (simboli[j + 1][0] if j + 1 < len(simboli) else simboli[j][0] + 64) - simboli[j][0]
        print(f"  {smangla(simboli[j][1])}  ({lung} byte; chiamata da {len(chiamato.get(j, ()))})")
    print("\n== chi chiama chi (due livelli) partendo dalle funzioni di HPD/interruzioni/collegamento")
    for j in sel:
        if not RADICI.search(simboli[j][1]):
            continue
        su = sorted({smangla(simboli[x][1]) for x in chiamato.get(j, ())})[:10]
        giu = sorted({smangla(simboli[x][1]) for x in chiama.get(j, ())})
        giu = [g for g in giu if not g.startswith("_") or "IOLog" in g][:40]
        print(f"\n-- {smangla(simboli[j][1])}\n   chiamata da: {su}\n   chiama: {giu}")
        for x in sorted(chiama.get(j, ()), key=lambda x: simboli[x][1])[:60]:
            if CERCA.search(simboli[x][1]) or re.search(r"Display|Connect|Train|DPCD|Sink|Link|Online|Status|Notify|message|Event",
                                                       simboli[x][1]):
                g2 = sorted({smangla(simboli[y][1]) for y in chiama.get(x, ())
                             if re.search(r"Display|Connect|Train|DPCD|Sink|Link|Online|Status|Notify|message|Event|HPD|Hot",
                                          simboli[y][1])})[:25]
                print(f"     {smangla(simboli[x][1])} -> {g2}")
    print("\n== testi del driver su collegamento, HPD, impulsi corti, SINK_COUNT, convertitore")
    visti = set()
    for s in sez:
        if s[1] not in ("__cstring", "__const"):
            continue
        b = k[s[4]:s[4] + s[3]]
        for t in b.split(b"\0"):
            if 8 <= len(t) <= 200 and TESTI.search(t) and t not in visti and all(32 <= c < 127 for c in t):
                visti.add(t)
                print("  " + t.decode())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]) if len(sys.argv) == 2 else 1)
