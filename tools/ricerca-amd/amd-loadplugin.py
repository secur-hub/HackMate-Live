"""Chi sceglie la HWLibs: dove i kext AMD usano le stringhe «LoadPlugIn» e «LoadXXXX» (solo nomi e numeri).

  amd-loadplugin.py EXT_AMD [NOME_KEXT...]     (predefiniti: gli HWServices, gli acceleratori e il framebuffer Navi)

Ogni HWLibs ha una personalità con IOPropertyMatch {LoadPlugIn: LoadXXXX} sul servizio
AMDRadeonX*_AMDRadeonHWServicesInterface: quindi è il kext che pubblica la proprietà «LoadPlugIn» a decidere quale HWLibs
si carica. Per ogni kext indicato:
  - le stringhe che cominciano con «Load» (LoadPlugIn, Load6800, Load%u, ...) e i loro indirizzi;
  - i riferimenti a quelle stringhe nel codice (lea rip-relativo) e nelle tabelle dei dati (puntatori);
  - per ogni riferimento nel codice: la funzione (nome del simbolo), le funzioni chiamate lì vicino (nomi) e i numeri
    confrontati nella funzione (cmp/sub/test con un valore), per capire su che cosa decide (numero PCI, famiglia del
    chip, revisione);
  - per ogni tabella: i numeri a 32 bit intorno al puntatore.
Nessun codice disassemblato nel rapporto: solo nomi di simboli, stringhe «Load*» e numeri.
Serve capstone (pip install capstone).
"""
import os, plistlib, re, struct, sys
from collections import defaultdict

import capstone
from capstone import x86_const as X


def leggi(path):
    d = open(path, "rb").read()
    if d[:4] == b"\xca\xfe\xba\xbe":
        for i in range(struct.unpack(">I", d[4:8])[0]):
            ct, _, off, sz, _ = struct.unpack(">iiIII", d[8 + 20 * i:28 + 20 * i])
            if ct == 0x01000007:
                return d[off:off + sz]
    return d


def macho(d):
    ncmds = struct.unpack_from("<I", d, 16)[0]
    off, sez, sym, dy = 32, [], None, None
    for _ in range(ncmds):
        c, sz = struct.unpack_from("<II", d, off)
        if c == 0x19:                                   # LC_SEGMENT_64
            nsect = struct.unpack_from("<I", d, off + 64)[0]
            for j in range(nsect):
                s = off + 72 + 80 * j
                sect, seg = d[s:s + 16].rstrip(b"\0").decode(), d[s + 16:s + 32].rstrip(b"\0").decode()
                addr, size, foff = struct.unpack_from("<QQI", d, s + 32)
                flags = struct.unpack_from("<I", d, s + 64)[0]
                sez.append((seg, sect, addr, size, foff, flags))
        elif c == 2:
            sym = struct.unpack_from("<IIII", d, off + 8)
        elif c == 0xb:
            dy = struct.unpack_from("<18I", d, off + 8)
        off += sz
    simboli, esterni = [], {}
    if sym:
        so, ns, sto, _ = sym
        nomi = []
        for i in range(ns):
            strx, ty, sect, _, val = struct.unpack_from("<IBBHQ", d, so + 16 * i)
            n = d[sto + strx:d.index(b"\0", sto + strx)].decode(errors="replace")
            nomi.append(n)
            if (ty & 0x0e) == 0x0e and sect and not ty & 0xe0:
                simboli.append((val, n))
        if dy:                                          # rilocazioni esterne: chiamate e puntatori ai simboli importati
            for i in range(dy[15]):
                ra, w = struct.unpack_from("<iI", d, dy[14] + 8 * i)
                if (w >> 27) & 1:
                    esterni[ra] = nomi[w & 0xffffff]
    simboli.sort()
    return sez, simboli, esterni


def funzione(simboli, a):
    lo, hi = 0, len(simboli)
    while lo < hi:
        m = (lo + hi) // 2
        if simboli[m][0] <= a:
            lo = m + 1
        else:
            hi = m
    return simboli[lo - 1] if lo else (0, "?")


def analizza(path, nome):
    d = leggi(path)
    sez, simboli, esterni = macho(d)
    print("== %s (%d sezioni, %d simboli, %d riferimenti esterni)" % (nome, len(sez), len(simboli), len(esterni)))
    stringhe = {}
    for seg, sect, addr, size, foff, flags in sez:
        if flags & 0xff == 1 or flags & 0x80000400 or seg.endswith("BSS"):   # zerofill, codice
            continue
        dati = d[foff:foff + size]
        for m in re.finditer(rb"(?<![\x20-\x7e])Load[\x21-\x7e]{0,24}\0", dati):
            stringhe[addr + m.start()] = m.group()[:-1].decode()
    print("   stringhe «Load*»: %s" % (", ".join("%s@%#x" % (s, a) for a, s in sorted(stringhe.items())) or "nessuna"))
    if not stringhe:
        return
    # riferimenti nei dati (tabelle di puntatori)
    for seg, sect, addr, size, foff, flags in sez:
        if flags & 0x80000400 or flags & 0xff == 1 or not seg.startswith(("__DATA", "__CONST")):
            continue
        dati = d[foff:foff + size]
        for o in range(0, len(dati) - 7, 8):
            v = struct.unpack_from("<Q", dati, o)[0]
            if v in stringhe:
                a = addr + o
                vicini = struct.unpack_from("<%dI" % 16, dati.ljust(o + 64, b"\0")[max(o - 32, 0):max(o - 32, 0) + 64])
                print("   tabella in %s,%s+%#x -> %s; numeri a 32 bit intorno (da -0x20): %s" % (
                    seg, sect, o, stringhe[v], " ".join("%x" % x for x in vicini)))
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    for seg, sect, addr, size, foff, flags in sez:
        if not flags & 0x80000400:
            continue
        ins = list(md.disasm(d[foff:foff + size], addr))
        rif = []
        for k, i in enumerate(ins):
            for op in i.operands:
                if op.type == X.X86_OP_MEM and op.mem.base == X.X86_REG_RIP:
                    t = i.address + i.size + op.mem.disp
                    if t in stringhe:
                        rif.append((k, t))
        for k, t in rif:
            fa, fn = funzione(simboli, ins[k].address)
            # inizio della funzione: primo indice con indirizzo >= fa
            k0 = k
            while k0 > 0 and ins[k0 - 1].address >= fa:
                k0 -= 1
            k1 = k
            while k1 + 1 < len(ins) and funzione(simboli, ins[k1 + 1].address)[0] == fa and k1 - k < 400:
                k1 += 1
            numeri, chiamate = [], []
            for i in ins[k0:k1 + 1]:
                if i.id in (X.X86_INS_CMP, X.X86_INS_SUB, X.X86_INS_TEST, X.X86_INS_AND) and \
                        any(o.type == X.X86_OP_IMM for o in i.operands):
                    v = [o.imm for o in i.operands if o.type == X.X86_OP_IMM][0] & 0xffffffff
                    numeri.append(("%s+%#x" % ("prima" if i.address < ins[k].address else "dopo", abs(i.address - ins[k].address)), v))
                if i.id == X.X86_INS_CALL:
                    n = esterni.get(i.address + 1 - 0)                    # call rel32: rilocazione sul byte dopo l'opcode
                    if n is None and i.operands and i.operands[0].type == X.X86_OP_IMM:
                        n = funzione(simboli, i.operands[0].imm)[1]
                    chiamate.append(n or "?")
            print("   %s usata in %s+%#x (funzione di %d istruzioni)" % (stringhe[t], fn, ins[k].address - fa, k1 - k0 + 1))
            print("      chiamate nella funzione: %s" % ", ".join(dict.fromkeys(chiamate)) if chiamate else "      nessuna chiamata")
            vicini = [n for n in numeri if abs(int(n[0].split("+")[1], 16)) < 0x400]
            print("      numeri confrontati (cmp/sub/test/and), entro 1 KB: %s" % (" ".join("%s:%#x" % x for x in vicini[:60]) or "nessuno"))


def main(ext, nomi):
    nomi = nomi or ["AMDRadeonX6000HWServices", "AMDRadeonX4000HWServices", "AMDRadeonX5000HWServices",
                    "AMDRadeonX6000", "AMDRadeonX6000Framebuffer"]
    for nome in nomi:
        for dd, dirs, _ in os.walk(ext):
            dirs.sort()
            if os.path.basename(dd) == nome + ".kext":
                info = plistlib.load(open(os.path.join(dd, "Contents/Info.plist"), "rb"))
                analizza(os.path.join(dd, "Contents/MacOS", info["CFBundleExecutable"]), nome)
                break


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
