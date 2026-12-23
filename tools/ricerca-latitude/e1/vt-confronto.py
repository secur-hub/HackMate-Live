#!/usr/bin/env python3
"""Confronto delle vtable di un kext di terze parti (itlwm, AirportItlwm: compilati nel 2024 con le intestazioni di
allora) con quelle delle classi di Apple da cui derivano, prese dal kernel e dai kext di macOS 27 (KDK 26C60).
kcbuild collega i simboli per nome e riempie solo le caselle «_RESERVED» che nel frattempo hanno un metodo vero: se
Apple ha aggiunto, tolto o spostato metodi virtuali, le caselle del kext puntano al metodo sbagliato (panic o peggio).
Solo nomi e numeri nel risultato: nessun codice di Apple.
   vt-confronto.py KCBUILD_PY KEXT_BIN BIN_APPLE...    (BIN_APPLE: il kernel e gli eseguibili dei kext della catena)
Esce con 1 se una vtable ha caselle diverse da quelle di macOS 27."""
import re, struct, sys

# kcbuild.py di Anathema per leggere i Mach-O (macho_slice, Macho); la sua ultima riga lancia main(): si toglie
_src = open(sys.argv[1]).read()
if not _src.rstrip().endswith("\nmain()"):
    sys.exit("kcbuild.py diverso dal previsto")
kc = type(sys)("kcbuild")
exec(compile(_src.rstrip()[:-len("main()")], sys.argv[1], "exec"), kc.__dict__)


def carica(path):
    m = kc.Macho(kc.macho_slice(open(path, "rb").read()))
    so, ns, sto, sts = m.sym
    per_ind = {}
    for i in range(ns):
        nm, t, de, v = m.sym_at(i)
        if (t & 0x0e) == 0x0e and not (t & 0xe0):
            per_ind.setdefault(v, []).append(nm)
    est = {}
    if m.dy and m.dy[15]:
        for i in range(m.dy[15]):
            ra, w = struct.unpack_from("<iI", m.d, m.dy[14] + 8 * i)
            est[ra] = m.sym_at(w & 0xffffff)[0]
    # file offset di un indirizzo
    def leggi(va):
        for sg in m.segs:
            if sg["vm"] <= va < sg["vm"] + sg["fs"]:
                return struct.unpack_from("<Q", m.d, sg["fo"] + va - sg["vm"])[0]
        return None
    base = min((sg["vm"] for sg in m.segs if sg["name"] != "__PAGEZERO" and sg["vs"]), default=0)
    indirizzi = sorted(per_ind)
    import bisect
    vt = {}
    for v, nomi in per_ind.items():
        for nm in nomi:
            if not nm.startswith("__ZTV"):
                continue
            j = bisect.bisect_right(indirizzi, v)
            fine = indirizzi[j] if j < len(indirizzi) else v + 8 * 2000
            fine = min(fine, v + 8 * 2000)
            slot = []
            a = v + 16
            while a < fine:
                # kext: casella esterna (relocation per nome) oppure valore locale (offset nel kext, prima del
                # collegamento); kernel: indirizzo assoluto
                if (a - 0) in est:
                    slot.append(est[a]); a += 8; continue
                x = leggi(a)
                if x is None:
                    break
                if x == 0:
                    if not slot or a + 8 >= fine:
                        break
                    slot.append("0"); a += 8; continue
                s = per_ind.get(x)
                slot.append(s[0] if s else "?%#x" % x)
                a += 8
            while slot and slot[-1] == "0":
                slot.pop()
            vt[nm] = slot
    return vt


def classe(sym):
    m = re.match(r"__ZNK?(\d+)", sym)
    if not m:
        return None, None
    n = int(m.group(1))
    return sym[m.end():m.end() + n], sym[m.end() + n:]


def coda(sym):
    """la parte del nome dopo la classe (metodo e argomenti); i distruttori diventano «~». «S_» (nella codifica del
    nome è la prima sostituzione: la classe stessa) si riscrive per intero, così Figlio::probe(IOService*) e
    IOService::probe(IOService*) hanno la stessa coda"""
    c, r = classe(sym)
    if r is None:
        return sym
    if r.startswith("9MetaClass"):      # Classe::MetaClass::metodo come OSMetaClass::metodo
        r = r[len("9MetaClass"):]
    if r.startswith(("D0", "D1", "D2")):
        return "~"
    return r.replace("S_", "%d%s" % (len(c), c))


nostro = carica(sys.argv[2])
apple = {}
for p in sys.argv[3:]:
    try:
        for k, v in carica(p).items():
            apple.setdefault(k, v)
    except Exception as e:  # un eseguibile illeggibile non ferma il resto
        print("   (non letto %s: %s)" % (p, e))
print("vtable nel kext: %d; vtable di Apple lette: %d" % (len(nostro), len(apple)))
gravi = vecchie_tot = 0
for nome in sorted(nostro):
    mio = nostro[nome]
    mm = re.match(r"__ZTVN?(\d+)", nome)
    cl = nome[mm.end():mm.end() + int(mm.group(1))]     # la classe (per Classe::MetaClass, la classe esterna)
    # la classe di Apple più vicina: quella (tra le classi nominate dalle caselle esterne) con più caselle uguali
    cand = set()
    for s in mio:
        c, _ = classe(s)
        if c and c != cl:
            cand.add(c)
    best, bs = None, -1
    for c in cand:
        tv = "__ZTV%d%s" % (len(c), c)
        if tv in apple:
            a = apple[tv]
            sc = sum(1 for i in range(min(len(a), len(mio))) if a[i] == mio[i])
            if sc > bs or (sc == bs and len(a) > len(apple.get("__ZTV%d%s" % (len(best), best), []))):
                best, bs = c, sc
    if not best:
        continue
    a = apple["__ZTV%d%s" % (len(best), best)]
    diff, vecchie, riempite, proprie, ignote = [], [], 0, 0, 0
    for i in range(len(a)):
        m = mio[i] if i < len(mio) else None
        s = a[i]
        if s.startswith("?"):  # casella di 27 che non si sa leggere: non si giudica
            ignote += 1; continue
        if m is None:
            diff.append("casella %d: manca nel kext (in 27: %s)" % (i, s)); continue
        mc, _ = classe(m)
        if m == s:
            continue
        if mc == cl:          # metodo del kext: deve sostituire lo stesso metodo
            proprie += 1
            if s == "___cxa_pure_virtual" or coda(m) == coda(s):
                continue
            diff.append("casella %d: il kext mette %s, in 27 c'è %s" % (i, m, s)); continue
        if "_RESERVED" in m and "_RESERVED" not in s:
            riempite += 1; continue
        if mc and m.startswith("__Z") and s.startswith("__Z") and coda(m) == coda(s):
            # stesso metodo, ma in 27 lo definisce un'altra classe della catena: kcbuild collega per nome, quindi
            # il kext chiama la versione vecchia (quella della classe che lo definiva quando fu compilato)
            vecchie.append("casella %d: il kext chiama %s, in 27 la classe base usa %s" % (i, m, s)); continue
        diff.append("casella %d: il kext mette %s, in 27 c'è %s" % (i, m, s))
    extra = max(0, len(mio) - len(a))
    st = "uguale" if not diff else "DIVERSA (%d caselle)" % len(diff)
    if vecchie:
        st += ", %d ereditate vecchie" % len(vecchie)
    if ignote:
        st += ", %d caselle di 27 non lette (per esempio %s)" % (ignote, " ".join(x for x in a if x.startswith("?"))[:40])
    print("%-55s base %-28s caselle %3d/%3d, proprie %3d, riserve riempite %2d, nuove del kext %3d: %s" % (
        nome, best, len(mio), len(a), proprie, riempite, extra, st))
    for d in (diff + vecchie)[:16]:
        print("      " + d)
    if len(diff) + len(vecchie) > 16:
        print("      ... e altre %d" % (len(diff) + len(vecchie) - 16))
    gravi += bool(diff)
    vecchie_tot += len(vecchie)
print("vtable con caselle diverse da macOS 27: %d; caselle ereditate vecchie: %d" % (gravi, vecchie_tot))
sys.exit(1 if gravi else 0)
