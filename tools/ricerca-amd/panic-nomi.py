#!/usr/bin/env python3
"""Nomi delle funzioni nella pila di un panic: le righe «com.apple.kext.NOME + SPOSTAMENTO» con i simboli dei kext AMD.

  panic-nomi.py simboli EXT KEXT[,KEXT...] > FILE     (prima di cancellare il KDK: FILE resta sul runner)
  panic-nomi.py leggi FILE REGISTRO                   (serial.log o un testo con le stesse righe)

Stampa solo nomi di simboli e numeri. Lo spostamento è contato dall'inizio del kext nella collezione, che kcbuild copia
con la stessa disposizione del file: se i nomi non formano una catena sensata, quest'ipotesi è sbagliata.
"""
import bisect
import os
import re
import struct
import sys


def simboli(percorso):
    d = open(percorso, "rb").read()
    base = 0
    if d[:4] == b"\xca\xfe\xba\xbe":                                # fat: la parte x86_64
        for i in range(struct.unpack_from(">I", d, 4)[0]):
            cpu, _, off, size, _ = struct.unpack_from(">5I", d, 8 + 20 * i)
            if cpu == 0x01000007:
                base = off
    if d[base:base + 4] != b"\xcf\xfa\xed\xfe":
        raise SystemExit("non è un Mach-O x86_64: " + percorso)
    p, primo, tab = base + 32, None, None
    for _ in range(struct.unpack_from("<I", d, base + 16)[0]):
        cmd, size = struct.unpack_from("<II", d, p)
        if cmd == 0x19 and struct.unpack_from("<Q", d, p + 32)[0]:  # LC_SEGMENT_64
            va = struct.unpack_from("<Q", d, p + 24)[0]
            primo = va if primo is None else min(primo, va)
        elif cmd == 2:                                              # LC_SYMTAB
            tab = struct.unpack_from("<4I", d, p + 8)
        p += size
    symoff, n, stroff, _ = tab
    for i in range(n):
        strx, tipo, sect, _, val = struct.unpack_from("<IBBHQ", d, base + symoff + 16 * i)
        if tipo & 0xE0 == 0 and tipo & 0x0E == 0x0E:                # definito in una sezione, non di debug
            a = base + stroff + strx
            yield val - primo, d[a:d.index(b"\0", a)].decode("ascii", "replace")


if sys.argv[1] == "simboli":
    for k in sys.argv[3].split(","):
        for a, n in sorted(simboli(os.path.join(sys.argv[2], k + ".kext", "Contents", "MacOS", k))):
            print("com.apple.kext.%s %d %s" % (k, a, n))
else:
    per = {}
    for r in open(sys.argv[2], encoding="ascii", errors="replace"):
        k, a, n = r.split(None, 2)
        per.setdefault(k, []).append((int(a), n.strip()))
    visti = set()
    for r in open(sys.argv[3], encoding="utf-8", errors="replace"):
        m = re.search(r"(com\.apple\.kext\.\w+) \+ (\d+)", r)
        if not m or m.group(0) in visti:
            continue
        visti.add(m.group(0))
        k, a = m.group(1), int(m.group(2))
        t = per.get(k, [])
        i = bisect.bisect_right(t, (a, "\x7f")) - 1
        print("   %s + %d: %s" % (k, a, "%s + %d" % (t[i][1], a - t[i][0]) if i >= 0 else "?"))
