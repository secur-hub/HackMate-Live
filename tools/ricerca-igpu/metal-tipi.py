#!/usr/bin/env python3
"""Per quale processore sono compilati i pezzi Metal Intel (x86_64 = tutti, x86_64h = da Haswell in poi) e chi li firma.

Solo nomi e numeri:  metal-tipi.py CARTELLA...
"""
import os, struct, sys

NOMI = {3: "x86_64", 8: "x86_64h"}


def parti(d):
    if d[:4] == b"\xca\xfe\xba\xbe" and struct.unpack(">I", d[4:8])[0] < 20:
        for i in range(struct.unpack(">I", d[4:8])[0]):
            t, s, o, n, _ = struct.unpack(">5I", d[8 + 20 * i:28 + 20 * i])
            yield "contenitore " + NOMI.get(s & 0xFFFFFF, str(s)) if t == 0x01000007 else f"cpu {t:#x}", d[o:o + n]
    elif d[:4] == b"\xcf\xfa\xed\xfe":
        yield "singolo", d


for c in sys.argv[1:]:
    for r, _, n in sorted(os.walk(c)):
        for x in sorted(n):
            d = open(os.path.join(r, x), "rb").read()
            for come, p in parti(d):
                if p[:4] != b"\xcf\xfa\xed\xfe":
                    continue
                t, s = struct.unpack_from("<2I", p, 4)
                q, firma = 32, "nessuna"
                for _ in range(struct.unpack_from("<I", p, 16)[0]):
                    a, b = struct.unpack_from("<2I", p, q)
                    if a == 0x1D:
                        o, k = struct.unpack_from("<2I", p, q + 8)
                        firma = "con certificato" if b"\xfa\xde\x0b\x01" in p[o:o + k] and b"Apple" in p[o:o + k] else "ad hoc"
                    q += b
                print(f"  {x}: {NOMI.get(s & 0xFFFFFF, s & 0xFFFFFF)} ({come}; sottotipo {s:#x}; cpu {t:#x}), firma {firma}, {len(p)} byte")
