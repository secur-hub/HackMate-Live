"""F45c: chi libera il display di Core Animation (CA::WindowServer::Display), letto nella cache di dyld (solo testo).

    display-chi.py DSC_PY CARTELLA_CACHE ARCH IMMAGINE COMANDO [COMANDO...]

Usa filtro-origine.py di F41b (stessa cartella degli strumenti, ramo prova/f41b) e aggiunge:
  - i nomi dei metodi Objective-C (-[Classe selettore]) presi dai metadati della cache, così le funzioni senza simbolo
    hanno un nome quando sono metodi;
  - comandi nuovi: esporta:REGEX, objc:REGEX, stringa:TESTO, intera:OFF[:N], dati:OFF, rif:OFF, vtlunga:OFF.
Ogni comando può finire con @/System/.../Immagine per lavorare su un'altra immagine della cache.
Nessun byte di Apple esce da qui: solo nomi, offset e istruzioni come testo.
"""
import collections
import importlib.util
import re
import struct
import sys
from pathlib import Path

import capstone
from capstone import x86

QUI = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("fo", QUI.parent / "f41b" / "filtro-origine.py")
fo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fo)

PTR = 0x00007FFFFFFFFFFF


def leggi_ptr(cache, a):
    return cache.pointer(a) & PTR


def metodi_lista(cache, lista):
    """[(selettore, imp)] di un method_list_t (anche relativo e con base dei selettori)."""
    out = []
    if not lista:
        return out
    if lista & 1:     # relative_list_list_t: liste di liste (categorie già attaccate nella cache)
        base = lista & ~1
        entsize, n = struct.unpack("<II", cache.read(base, 8))
        for i in range(n):
            e = base + 8 + i * entsize
            raw = struct.unpack("<Q", cache.read(e, 8))[0]
            off = raw >> 16
            if off & (1 << 47):
                off -= 1 << 48
            out += metodi_lista(cache, e + off)
        return out
    es, n = struct.unpack("<II", cache.read(lista, 8))
    rel = es & 0x80000000
    usa_base = es & 0x40000000
    size = es & 0xFFFC
    for i in range(min(n, 4000)):
        e = lista + 8 + i * size
        try:
            if rel:
                no, to, io = struct.unpack("<iii", cache.read(e, 12))
                if usa_base:
                    sel = cache.cstring(cache.selector_base + no, 300)
                else:
                    sel = cache.cstring(leggi_ptr(cache, e + no), 300)
                imp = e + 8 + io
            else:
                sel = cache.cstring(leggi_ptr(cache, e), 300)
                imp = leggi_ptr(cache, e + 16)
            out.append((sel.decode(errors="replace"), imp))
        except Exception:  # noqa: BLE001
            continue
    return out


def ivar_lista(cache, lista):
    out = []
    if not lista:
        return out
    es, n = struct.unpack("<II", cache.read(lista, 8))
    for i in range(min(n, 500)):
        e = lista + 8 + i * es
        try:
            po = leggi_ptr(cache, e)
            off = struct.unpack("<I", cache.read(po, 4))[0] if po else None
            nome = cache.cstring(leggi_ptr(cache, e + 8), 200).decode(errors="replace")
            tipo = cache.cstring(leggi_ptr(cache, e + 16), 200).decode(errors="replace")
            out.append((off, nome, tipo))
        except Exception:  # noqa: BLE001
            continue
    return out


def classe_ro(cache, cls):
    data = leggi_ptr(cache, cls + 32) & ~7
    flags = cache.u32(data)
    nome = cache.cstring(leggi_ptr(cache, data + 24), 300).decode(errors="replace")
    return data, flags, nome


def objc_immagine(cache, img):
    """{imp: nome} e [(classe, superclasse, [ivar], [(segno, sel, imp)])] per le classi e le categorie dell'immagine."""
    nomi, classi = {}, []
    sez = img.section("__objc_classlist")
    if sez:
        for k in range(sez.size // 8):
            try:
                cls = leggi_ptr(cache, sez.addr + k * 8)
                data, flags, nome = classe_ro(cache, cls)
                sup = leggi_ptr(cache, cls + 8)
                try:
                    supn = classe_ro(cache, sup)[2] if sup else "-"
                except Exception:  # noqa: BLE001
                    supn = hex(sup)
                meta = leggi_ptr(cache, cls)
                mdata = leggi_ptr(cache, meta + 32) & ~7
                met = [("-", s, i) for s, i in metodi_lista(cache, leggi_ptr(cache, data + 32) | (cache.pointer(data + 32) & 1))]
                met += [("+", s, i) for s, i in metodi_lista(cache, leggi_ptr(cache, mdata + 32) | (cache.pointer(mdata + 32) & 1))]
                iv = ivar_lista(cache, leggi_ptr(cache, data + 48))
                classi.append((nome, supn, iv, met))
                for segno, s, i in met:
                    nomi.setdefault(i, f"{segno}[{nome} {s}]")
            except Exception as e:  # noqa: BLE001
                print(f"  (classe {k} non letta: {e})")
    sez = img.section("__objc_catlist")
    if sez:
        for k in range(sez.size // 8):
            try:
                cat = leggi_ptr(cache, sez.addr + k * 8)
                cn = cache.cstring(leggi_ptr(cache, cat), 200).decode(errors="replace")
                cls = leggi_ptr(cache, cat + 8)
                try:
                    kn = classe_ro(cache, cls)[2] if cls else "?"
                except Exception:  # noqa: BLE001
                    kn = "?"
                met = [("-", s, i) for s, i in metodi_lista(cache, leggi_ptr(cache, cat + 16))]
                met += [("+", s, i) for s, i in metodi_lista(cache, leggi_ptr(cache, cat + 24))]
                classi.append((f"{kn}({cn})", "categoria", [], met))
                for segno, s, i in met:
                    nomi.setdefault(i, f"{segno}[{kn}({cn}) {s}]")
            except Exception:  # noqa: BLE001
                continue
    return nomi, classi


_di_orig = fo.Simboli.di
_objc_cache = {}


def objc_di(cache, img):
    if img.path not in _objc_cache:
        try:
            _objc_cache[img.path] = objc_immagine(cache, img)
        except Exception as e:  # noqa: BLE001
            print(f"(objc di {img.path} non letto: {e})")
            _objc_cache[img.path] = ({}, [])
    return _objc_cache[img.path]


def di_con_objc(self, img):
    if img.path in self.per_immagine:
        return self.per_immagine[img.path]
    tab, _ = _di_orig(self, img)
    nomi, _ = objc_di(self.cache, img)
    gia = {a for a, _n in tab}
    # il nome objc sostituisce f_OFFSET allo stesso indirizzo
    tab = [(a, nomi.get(a, n) if n.startswith("f_") else n) for a, n in tab]
    tab += [(a, n) for a, n in nomi.items() if a not in gia]
    tab.sort()
    self.per_immagine[img.path] = (tab, [t[0] for t in tab])
    return self.per_immagine[img.path]


fo.Simboli.di = di_con_objc


def testo(img):
    return next(s for s in img.segments if s.name == "__TEXT")


def esporta(cache, sim, img, rx):
    r = re.compile(rx)
    t = testo(img)
    n = 0
    print(f"\n==== simboli esportati di {img.path.rsplit('/', 1)[-1]} che corrispondono a /{rx}/")
    for nome, (flags, val) in sorted(img.exports().items()):
        if r.search(nome):
            n += 1
            if n <= 300:
                print(f"  {val:#x} {nome}" if isinstance(val, int) else f"  {val} {nome}")
    print(f"  ({n} trovati)")


def objc(cache, sim, img, rx):
    r = re.compile(rx)
    _, classi = objc_di(cache, img)
    t = testo(img)
    print(f"\n==== classi Objective-C di {img.path.rsplit('/', 1)[-1]} ({len(classi)}) con classe o selettore che corrisponde a /{rx}/")
    for nome, sup, iv, met in classi:
        if r.search(nome):
            print(f"  classe {nome} : {sup}")
            for off, n, ty in iv:
                print(f"     ivar {n} {ty[:60]} a +{off:#x}" if off is not None else f"     ivar {n} {ty[:60]}")
            for s, sel, i in met:
                print(f"     {s}{sel}  f_{i - t.vmaddr:x}")
        else:
            for s, sel, i in met:
                if r.search(sel):
                    print(f"  {s}[{nome} {sel}]  f_{i - t.vmaddr:x}")


def funzioni_immagine(sim, img):
    return fo.funzioni(sim, img, testo(img))


def riferimenti(cache, sim, img, bersagli, titolo, massimo=40):
    """Le istruzioni con indirizzo rip-relativo (lea/mov/call/jmp) che puntano a uno degli indirizzi BERSAGLI."""
    t = testo(img)
    veloce = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    print(f"\n==== {titolo}")
    n = 0
    bs = set(bersagli)
    for f0, f1 in funzioni_immagine(sim, img):
        if f1 - f0 > 200000:
            continue
        codice = cache.read(f0, f1 - f0)
        colpi = []
        for a, s_, m, o in veloce.disasm_lite(codice, f0):
            if "rip" in o:
                mm = re.search(r"\[rip ([+-]) (0x[0-9a-f]+)\]", o)
                if mm:
                    d = int(mm.group(2), 16) * (1 if mm.group(1) == "+" else -1)
                    if a + s_ + d in bs:
                        colpi.append(a)
            elif m in ("call", "jmp") and o.startswith("0x") and int(o, 16) in bs:
                colpi.append(a)
        if not colpi:
            continue
        lista = list(md.disasm(codice, f0))
        for c in colpi:
            n += 1
            if n > massimo:
                continue
            k = next(i for i, ins in enumerate(lista) if ins.address == c)
            print(f"  -- in {sim.nome(f0)} (+{c - f0}):")
            for ins in lista[max(0, k - 5):k + 3]:
                print(fo.riga(cache, sim, md, ins, f0))
    print(f"  ({n} riferimenti, mostrati al massimo {massimo})")


def stringa(cache, sim, img, txt):
    """Le stringhe C dell'immagine che contengono TXT e le funzioni che le usano."""
    bisogno = txt.encode()
    trovate = []
    for s in img.sections():
        if s.name not in ("__cstring", "__objc_methname", "__oslogstring", "__const") or s.segment != "__TEXT":
            continue
        dati = cache.read(s.addr, s.size)
        i = dati.find(bisogno)
        while i >= 0 and len(trovate) < 60:
            a = dati.rfind(b"\0", 0, i) + 1
            b = dati.find(b"\0", i)
            trovate.append((s.addr + a, dati[a:b][:160].decode(errors="replace"), s.name))
            i = dati.find(bisogno, b)
    print(f"\n==== stringhe con «{txt}» in {img.path.rsplit('/', 1)[-1]}: {len(trovate)}")
    for a, s_, sn in trovate:
        print(f"  {a - testo(img).vmaddr:#x} ({sn}) «{s_}»")
    # selettori: anche i selref che puntano alla stringa
    bers = {a for a, _, _ in trovate}
    for s in img.sections():
        if s.name == "__objc_selrefs":
            for k in range(s.size // 8):
                p = leggi_ptr(cache, s.addr + k * 8)
                if p in bers:
                    bers.add(s.addr + k * 8)
    riferimenti(cache, sim, img, bers, f"chi usa quelle stringhe (o i loro selref)", massimo=30)


def intera(cache, sim, md, img, off, n=1500):
    t = testo(img)
    a = t.vmaddr + off
    f0, fn, fine = sim.limiti(a)
    print(f"\n==== funzione intera {sim.nome(a)} (da {f0 - t.vmaddr:#x}, {fine - f0} byte)")
    k = 0
    for ins in md.disasm(cache.read(f0, fine - f0), f0):
        k += 1
        if k > n:
            print("  (tagliata)")
            break
        print(fo.riga(cache, sim, md, ins, f0))


def dati(cache, sim, img, bersagli, tutte=False):
    """I puntatori nei dati (rebase) uguali a un indirizzo: per esempio le vtable che contengono una funzione."""
    t = testo(img)
    bs = {t.vmaddr + b for b in bersagli}
    dove = [img] if not tutte else [cache.image(p) for _, p in cache.image_list]
    print(f"\n==== puntatori nei dati verso " + ", ".join(f"f_{b:x}" for b in bersagli))
    n = 0
    for im in dove:
        for seg in im.segments:
            if seg.name in ("__TEXT", "__LINKEDIT"):
                continue
            try:
                r = cache.rebases(seg.vmaddr, seg.end)
            except Exception:  # noqa: BLE001
                continue
            for a, v in sorted(r.items()):
                if (v & PTR) in bs:
                    n += 1
                    if n <= 80:
                        print(f"  {im.path.rsplit('/', 1)[-1]} {seg.name} {a - t.vmaddr:#x} -> {sim.nome(v & PTR)}")
    print(f"  ({n})")


def usi(cache, sim, img, bersagli):
    bs = set(bersagli)
    slot = set()
    for seg in img.segments:
        if seg.name in ("__TEXT", "__LINKEDIT"):
            continue
        try:
            r = cache.rebases(seg.vmaddr, seg.end)
        except Exception:  # noqa: BLE001
            continue
        for a, v in r.items():
            if (v & PTR) in bs:
                slot.add(a)
    t = testo(img)
    print(f"\n==== {img.path.rsplit('/', 1)[-1]}: {len(slot)} puntatori nei dati verso " + ", ".join(sim.nome(b) or hex(b) for b in bersagli) + ": " + ", ".join(hex(a - t.vmaddr) for a in sorted(slot)[:20]))
    riferimenti(cache, sim, img, bs | slot, "codice che li usa", massimo=60)


def stringa_a(cache, img, nome):
    b = nome.encode() + b"\0"
    out = []
    for s in img.sections():
        if s.segment != "__TEXT" or s.name not in ("__cstring", "__const", "__objc_methname"):
            continue
        d = cache.read(s.addr, s.size)
        i = d.find(b)
        while i >= 0:
            if i == 0 or d[i - 1] == 0:
                out.append(s.addr + i)
            i = d.find(b, i + 1)
    return out


def atomi(cache, sim, img, nomi, numeri):
    """Tabella degli atomi: una lista di puntatori a stringhe nei dati; indice = atomo."""
    t = testo(img)
    tutte = {}
    for seg in img.segments:
        if seg.name in ("__TEXT", "__LINKEDIT"):
            continue
        try:
            tutte.update(cache.rebases(seg.vmaddr, seg.end))
        except Exception:  # noqa: BLE001
            pass

    def e_stringa(v):
        v &= PTR
        if not (t.vmaddr <= v < t.end):
            return False
        try:
            c = cache.cstring(v, 80)
            return 0 < len(c) < 80 and all(32 <= x < 127 for x in c)
        except Exception:  # noqa: BLE001
            return False
    print(f"\n==== atomi: {', '.join(nomi)}")
    inizi = set()
    for n in nomi:
        ind = set(stringa_a(cache, img, n))
        slot = sorted(a for a, v in tutte.items() if (v & PTR) in ind)
        for sl in slot:
            for passo in (8, 16):
                a = sl
                while (a - passo) in tutte and e_stringa(tutte[a - passo]):
                    a -= passo
                b = sl
                while (b + passo) in tutte and e_stringa(tutte[b + passo]):
                    b += passo
                lung = (b - a) // passo + 1
                if lung >= 50:
                    print(f"  «{n}»: casella {sl - t.vmaddr:#x}, tabella da {a - t.vmaddr:#x} passo {passo}, {lung} voci: indice {(sl - a) // passo:#x}")
                    inizi.add((a, passo, lung))
        if not slot:
            print(f"  «{n}»: nessun puntatore nei dati ({len(ind)} stringhe)")
    for a, passo, lung in sorted(inizi):
        for k in numeri:
            if k < lung:
                print(f"  tabella {a - t.vmaddr:#x}: atomo {k:#x} = «{cache.cstring(tutte[a + k * passo] & PTR, 80).decode()}»")


def vtlunga(cache, sim, img, vt, n=330):
    """Tutte le caselle di una vtable (vt = offset come lo scrive F41b, cioè rispetto all'inizio di __TEXT)."""
    t = testo(img)
    a = t.vmaddr + vt
    print(f"\n==== vtable vt {vt:#x}: caselle")
    for k in range(n):
        try:
            v = cache.pointer(a + k * 8) & PTR
        except Exception:  # noqa: BLE001
            break
        im = cache.image_at(v) if v else None
        if v and not (im and any(sg.name == "__TEXT" and sg.vmaddr <= v < sg.end for sg in im.segments)):
            print(f"  posto {k}: {hex(v)} (non è codice: fine)")
            break
        print(f"  posto {k} (+{k * 8:#x}): " + ((sim.nome(v) or hex(v)) if v else "0  <== ZERO"))


def main(argv):
    dsc = fo.carica_dsc(argv[1])
    cache = dsc.Cache(argv[2], argv[3])
    img0 = cache.image(argv[4])
    sim = fo.Simboli(cache, argv[2], argv[3])
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    print(f"cache UUID {cache.uuid.hex()}, versione objc {cache.objc_version}")
    for o in argv[5:]:
        corpo, _, altra = o.partition("@")
        img = cache.image(altra) if altra else img0
        t = testo(img)
        fo.sim_img_text[0] = t.vmaddr
        cmd, _, arg = corpo.partition(":")
        try:
            if cmd == "esporta":
                esporta(cache, sim, img, arg)
            elif cmd == "objc":
                objc(cache, sim, img, arg)
            elif cmd == "stringa":
                stringa(cache, sim, img, arg.replace("_", " ") if arg.startswith("_") else arg)
            elif cmd == "intera":
                p = arg.split(":")
                intera(cache, sim, md, img, int(p[0], 16), int(p[1]) if len(p) > 1 else 1500)
            elif cmd == "dati":
                dati(cache, sim, img, [int(x, 16) for x in arg.split(",")])
            elif cmd == "datitutti":
                dati(cache, sim, img, [int(x, 16) for x in arg.split(",")], tutte=True)
            elif cmd == "rif":
                riferimenti(cache, sim, img, [t.vmaddr + int(x, 16) for x in arg.split(",")], f"riferimenti a {arg}")
            elif cmd == "rif0":      # offset nell'immagine principale, cercati nel codice di IMG
                t0 = testo(img0)
                riferimenti(cache, sim, img, [t0.vmaddr + int(x, 16) for x in arg.split(",")], f"riferimenti in {img.path.rsplit('/', 1)[-1]} a {arg} di {img0.path.rsplit('/', 1)[-1]}")
            elif cmd == "usi":       # puntatori nei dati di IMG verso img0+OFF, e il codice di IMG che li usa
                t0 = testo(img0)
                usi(cache, sim, img, [t0.vmaddr + int(x, 16) for x in arg.split(",")])
            elif cmd == "atomi":      # atomi:nome1,nome2/7b,1b5
                nomi, _, numeri = arg.partition("/")
                atomi(cache, sim, img, [x for x in nomi.split(",") if x], [int(x, 16) for x in numeri.split(",") if x])
            elif cmd == "tabella":    # tabella:OFF_TABELLA:PRIMO:QUANTI (switch con offset a 32 bit dalla tabella)
                a, primo, n = arg.split(":")
                tab = t.vmaddr + int(a, 16)
                print(f"\n==== tabella di salti a {a}")
                for k in range(int(n)):
                    d = struct.unpack("<i", cache.read(tab + 4 * k, 4))[0]
                    print(f"  valore {int(primo, 16) + k:#x} -> {sim.nome(tab + d)}")
            elif cmd == "vtlunga":
                vtlunga(cache, sim, img, int(arg, 16))
            elif cmd == "vtdi":
                fo.vt_di(cache, sim, img, int(arg, 16))
            elif cmd == "chiamanti":
                fo.chiamanti(cache, sim, md, img, int(arg, 16))
            elif cmd == "scrive":
                fo.chi_scrive(cache, sim, md, img, int(arg, 16))
            elif cmd == "vtabelle":
                fo.vtabelle(cache, sim, img, [int(x, 16) for x in arg.split(":")])
            else:
                print(f"\n==== {o}: comando sconosciuto")
        except Exception as e:  # noqa: BLE001
            import traceback
            print(f"\n==== {o}: errore {type(e).__name__}: {e}")
            traceback.print_exc(limit=3, file=sys.stdout)
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
