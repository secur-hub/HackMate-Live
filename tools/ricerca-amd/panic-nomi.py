#!/usr/bin/env python3
"""Nomi delle funzioni nella pila di un panic: le righe «com.apple.kext.NOME + SPOSTAMENTO» con i simboli dei kext AMD.

  panic-nomi.py simboli EXT KEXT[,KEXT...] > FILE     (prima di cancellare il KDK: FILE resta sul runner)
  panic-nomi.py leggi FILE REGISTRO                   (serial.log o un testo con le stesse righe)
  panic-nomi.py intorno EXT KEXT SPOSTAMENTO          (serve capstone: da dove vengono i valori usati in quel punto)

Stampa solo nomi di simboli e numeri. Lo spostamento è contato dall'inizio del kext nella collezione, che kcbuild copia
con la stessa disposizione del file: se i nomi non formano una catena sensata, quest'ipotesi è sbagliata.
"""
import bisect
import os
import re
import struct
import sys


def trova(ext, kext):
    """L'eseguibile di KEXT.kext, anche se sta in Contents/PlugIns di un altro (le HWLibs)."""
    for dd, dirs, _ in os.walk(ext):
        dirs.sort()
        if os.path.basename(dd) == kext + ".kext":
            m = os.path.join(dd, "Contents", "MacOS")
            return os.path.join(m, sorted(os.listdir(m))[0])
    raise SystemExit("kext %s non trovato" % kext)


def apri(percorso):
    """(dati, inizio della parte x86_64, segmenti (indirizzo, posizione, grandezza), LC_SYMTAB)"""
    d = open(percorso, "rb").read()
    base = 0
    if d[:4] == b"\xca\xfe\xba\xbe":                                # fat: la parte x86_64
        for i in range(struct.unpack_from(">I", d, 4)[0]):
            cpu, _, off, size, _ = struct.unpack_from(">5I", d, 8 + 20 * i)
            if cpu == 0x01000007:
                base = off
    if d[base:base + 4] != b"\xcf\xfa\xed\xfe":
        raise SystemExit("non è un Mach-O x86_64: " + percorso)
    p, segmenti, tab = base + 32, [], None
    for _ in range(struct.unpack_from("<I", d, base + 16)[0]):
        cmd, size = struct.unpack_from("<II", d, p)
        if cmd == 0x19 and struct.unpack_from("<Q", d, p + 32)[0]:  # LC_SEGMENT_64
            va, _, foff, fsize = struct.unpack_from("<4Q", d, p + 24)
            segmenti.append((va, foff, fsize))
        elif cmd == 2:                                              # LC_SYMTAB
            tab = struct.unpack_from("<4I", d, p + 8)
        p += size
    return d, base, segmenti, tab


def simboli(percorso):
    d, base, segmenti, tab = apri(percorso)
    primo = min(segmenti)[0]
    symoff, n, stroff, _ = tab
    for i in range(n):
        strx, tipo, sect, _, val = struct.unpack_from("<IBBHQ", d, base + symoff + 16 * i)
        if tipo & 0xE0 == 0 and tipo & 0x0E == 0x0E:                # definito in una sezione, non di debug
            a = base + stroff + strx
            yield val - primo, d[a:d.index(b"\0", a)].decode("ascii", "replace")


def intorno(percorso, dove):
    """La funzione che contiene DOVE e, per i registri usati lì, gli ultimi valori caricati prima (campo o costante)."""
    import capstone
    d, base, segmenti, _ = apri(percorso)
    primo = min(segmenti)[0]
    t = sorted(simboli(percorso))
    i = bisect.bisect_right(t, (dove, "\x7f")) - 1
    ini, nome = t[i]
    va, foff, _ = next(s for s in segmenti if s[0] <= primo + ini < s[0] + s[2])
    a = base + foff + primo + ini - va
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    ins = list(md.disasm(d[a:a + dove - ini + 16], ini))
    qui = next((k for k, x in enumerate(ins) if x.address == dove), None)
    print("   %s + %#x" % (nome, dove - ini))
    if qui is None:
        print("   il punto non cade su un'istruzione: lo spostamento non è quello del file")
        return

    def descrivi(x, o):
        if o.type == capstone.x86.X86_OP_MEM:
            return "campo %s%+#x (%d byte)" % (x.reg_name(o.mem.base) or "?", o.mem.disp, o.size)
        return "%#x" % (o.imm & 0xFFFFFFFF) if o.type == capstone.x86.X86_OP_IMM else x.reg_name(o.reg)

    print("   usa: " + ", ".join(descrivi(ins[qui], o) for o in ins[qui].operands))
    for x in ins[max(0, qui - 45):qui]:                             # solo da dove vengono i valori, non il codice
        if x.group(capstone.CS_GRP_CALL):
            o = x.operands[0]
            n = dict((b, m) for b, m in t).get(o.imm) if o.type == capstone.x86.X86_OP_IMM else None
            print("     +%#05x chiama %s" % (x.address - ini, n or "?"))
        elif len(x.operands) >= 2 and x.operands[0].type == capstone.x86.X86_OP_REG and not x.group(capstone.CS_GRP_JUMP):
            print("     +%#05x %s da %s" % (x.address - ini, x.reg_name(x.operands[0].reg),
                                            ", ".join(descrivi(x, o) for o in x.operands[1:])))


if sys.argv[1] == "intorno":
    intorno(trova(sys.argv[2], sys.argv[3]), int(sys.argv[4], 0))
elif sys.argv[1] == "simboli":
    for k in sys.argv[3].split(","):
        for a, n in sorted(simboli(trova(sys.argv[2], k))):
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
