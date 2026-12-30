#!/usr/bin/env python3
"""Metal, F41c: quali metodi Objective-C chiama macOS 27 sugli oggetti del driver Metal Intel di Tahoe che né il driver
né le sue classi madri di macOS 27 hanno (o hanno solo come risposta vuota).

    metal-mancanti.py --hao DIR --cache DIR --driver FILE [--json FILE]

  --hao     cartella release/host-tools/cache-dylib di hao (dsc.py)
  --cache   cartella con dyld_shared_cache_x86_64 (e le sue parti) di macOS 27
  --driver  il driver Metal Intel ricostruito (AppleIntelKBLGraphicsMTLDriver.dylib, cache-dylib di Tahoe)
  --json    (facoltativo) l'elenco dei mancanti anche in JSON

Come si conta:
  1. le classi del driver (MTLIGAccel...), i loro metodi, le classi madri esterne (per nome) e i protocolli adottati;
  2. le classi madri di macOS 27 (IOGPU, Metal, libobjc) prese nella cache, con le liste dei metodi (anche quelle
     unite dalla cache, liste di liste) e i protocolli adottati;
  3. i protocolli nella versione di macOS 27 (MTLDevice, MTLTexture, ...), con l'eredità tra protocolli: metodi
     obbligatori e facoltativi;
  4. per ogni classe del driver, i metodi dei suoi protocolli che nessuno nella catena implementa (più i 12 metodi
     che HMLMetalAdattatore rimette);
  5. per ogni selettore mancante, dove lo usano QuartzCore, CoreDisplay, SkyLight, CoreImage e Metal (riferimenti nel
     codice alle selref, alle stringhe dei selettori o ai ponti objc_msgSend$...), e se prima c'è un respondsToSelector:
     vicino (uso «controllato»);
  6. i metodi dei protocolli che la classe madre di macOS 27 implementa solo con una risposta vuota (restituisce 0
     senza chiamare nulla) o con un rifiuto (MTLReportFailure, eccezione, abort): se il chiamante usa il risultato
     come puntatore a funzione, uno 0 diventa un salto all'indirizzo 0.

Rapporto solo testo: nomi di classi, selettori, firme dei tipi, contatori e distanze. Nessun byte di Apple.
Serve capstone (pip).
"""
import argparse
import bisect
import collections
import importlib.util
import json
import re
import struct
import sys
from pathlib import Path

import capstone

CHIAMANTI = {
    "QuartzCore": "/System/Library/Frameworks/QuartzCore.framework/Versions/A/QuartzCore",
    "CoreDisplay": "/System/Library/Frameworks/CoreDisplay.framework/Versions/A/CoreDisplay",
    "SkyLight": "/System/Library/PrivateFrameworks/SkyLight.framework/Versions/A/SkyLight",
    "CoreImage": "/System/Library/Frameworks/CoreImage.framework/Versions/A/CoreImage",
    "Metal": "/System/Library/Frameworks/Metal.framework/Versions/A/Metal",
}
# immagini in cui cercare classi madri e protocolli per nome (prima queste; se manca un nome, tutte)
BASI = re.compile(r"/(Metal|IOGPU|IOAccelerator|MetalTools|GPUCompiler|MTLCompiler)\.framework/|/libobjc\.A\.dylib$|"
                  r"/Foundation\.framework/Versions/C/Foundation$|/CoreFoundation\.framework/Versions/A/CoreFoundation$")
# i 12 metodi rimessi dall'adattatore (classe -> selettori)
ADATTATORE = {
    "_MTLRenderPipelineState": [f"set{s}GlobalConstants{b}:" for s in ("Vertex", "Fragment", "Tile", "Object", "Mesh")
                                for b in ("Base", "Size")],
    "_MTLComputePipelineState": ["setGlobalConstantsBase:", "setGlobalConstantsSize:"],
}
RIFIUTI = re.compile(r"MTLReportFailure|objc_exception_throw|__cxa_throw|_abort$|abort_report|doesNotRecognizeSelector|"
                     r"NSException|__assert_rtn|os_crash|MTLReleaseAssertionFailure|MTLFailure")
CONTROLLI = ("respondsToSelector:", "instancesRespondToSelector:", "conformsToProtocol:")
SEL_OK = re.compile(r"^[A-Za-z_][A-Za-z0-9_:]*$")
RIP = re.compile(r"\[rip ([+-]) (0x[0-9a-f]+|\d+)\]")


def carica_modulo(nome, percorso):
    spec = importlib.util.spec_from_file_location(nome, percorso)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def s32(v):
    return v - (1 << 32) if v & 0x80000000 else v


# ================================================================================================ cache di macOS 27
class Objc27:
    def __init__(self, c):
        self.c = c
        self.classi = {}      # indirizzo -> (nome, super indirizzo, {sel: (imp, tipi)}, [protocolli], meta indirizzo)
        self.per_nome = {}    # nome -> indirizzo della classe
        self.protocolli = {}  # nome -> (figli [nomi], {sel: (obbligatorio, tipi)})
        self.immagini_lette = set()
        self.esportati = {}   # indirizzo -> nome (per i rifiuti)

    def p(self, a):
        return self.c.pointer(a)

    def stringa(self, a, n=400):
        try:
            return self.c.cstring(a, n).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            return None

    def liste(self, ind):
        """le liste dei metodi (o dei protocolli) dietro un puntatore: semplice o lista di liste (bit 0)"""
        if not ind:
            return []
        if not ind & 1:
            return [ind]
        base = ind & ~1
        try:
            passo, n = struct.unpack("<II", self.c.read(base, 8))
            out = []
            for i in range(min(n, 4096)):
                e = base + 8 + i * (passo or 8)
                raw = struct.unpack("<Q", self.c.read(e, 8))[0]
                off = raw >> 16
                if off & (1 << 47):
                    off -= 1 << 48
                out.append(e + off)
            return out
        except Exception:  # noqa: BLE001
            return []

    def metodi(self, ind):
        """{sel: (imp, tipi)} di una lista dei metodi della cache"""
        out = {}
        for lst in self.liste(ind):
            try:
                testa, n = struct.unpack("<II", self.c.read(lst, 8))
            except Exception:  # noqa: BLE001
                continue
            if n > 20000:
                continue
            if testa & 0x80000000:
                for i in range(n):
                    e = lst + 8 + i * 12
                    nome, tipi, imp = struct.unpack("<iii", self.c.read(e, 12))
                    sel = None
                    if self.c.selector_base is not None:
                        sel = self.stringa(self.c.selector_base + nome, 300)
                    if not sel or not SEL_OK.match(sel):
                        try:
                            sel = self.stringa(self.p(e + nome), 300)
                        except Exception:  # noqa: BLE001
                            sel = None
                    t = self.stringa(e + 4 + tipi, 300) if tipi else None
                    if sel and SEL_OK.match(sel):
                        out.setdefault(sel, (e + 8 + imp if imp else 0, t))
            else:
                passo = testa & 0xFFFC or 24
                for i in range(n):
                    e = lst + 8 + i * passo
                    try:
                        sel = self.stringa(self.p(e), 300)
                        t = self.stringa(self.p(e + 8), 300)
                        imp = self.p(e + 16)
                    except Exception:  # noqa: BLE001
                        continue
                    if sel and SEL_OK.match(sel):
                        out.setdefault(sel, (imp, t))
        return out

    def nomi_protocolli(self, ind):
        out = []
        for lst in self.liste(ind):
            try:
                n = self.c.u64(lst)
                for i in range(min(n, 512)):
                    pr = self.p(lst + 8 + 8 * i)
                    self.leggi_protocollo(pr)
                    nome = self.stringa(self.p(pr + 8), 200)
                    if nome:
                        out.append(nome)
            except Exception:  # noqa: BLE001
                continue
        return out

    def leggi_protocollo(self, pr):
        try:
            nome = self.stringa(self.p(pr + 8), 200)
        except Exception:  # noqa: BLE001
            return None
        if not nome or nome in self.protocolli:
            return nome
        self.protocolli[nome] = ([], {})        # prima, contro i cicli
        figli = self.nomi_protocolli(self.p(pr + 16))
        sel = {}
        tipi_estesi = None
        try:
            size, flags = struct.unpack("<II", self.c.read(pr + 64, 8))
        except Exception:  # noqa: BLE001
            size = 0
        for campo, obbl in ((24, True), (40, False)):
            for s, (_, t) in self.metodi(self.p(pr + campo)).items():
                sel.setdefault(s, (obbl, t))
        self.protocolli[nome] = (figli, sel)
        return nome

    def leggi_classe(self, a, nome_immagine=None):
        if not a or a in self.classi:
            return
        try:
            sup = self.p(a + 8)
            ro = self.p(a + 32) & 0x00007FFFFFFFFFF8
            nome = self.stringa(self.p(ro + 24), 300) or "?"
            met = self.metodi(self.p(ro + 32))
            prot = self.nomi_protocolli(self.p(ro + 40))
            meta = self.p(a)
        except Exception:  # noqa: BLE001
            return
        self.classi[a] = (nome, sup, met, prot, meta)
        self.per_nome.setdefault(nome, a)
        if sup and sup not in self.classi:
            self.leggi_classe(sup)

    def leggi_immagine(self, percorso):
        if percorso in self.immagini_lette:
            return
        self.immagini_lette.add(percorso)
        try:
            img = self.c.image(percorso)
        except Exception:  # noqa: BLE001
            return
        for sez in ("__objc_classlist",):
            s = img.section(sez)
            if s:
                for q in range(s.addr, s.addr + s.size - 7, 8):
                    try:
                        self.leggi_classe(self.p(q))
                    except Exception:  # noqa: BLE001
                        pass
        s = img.section("__objc_protolist")
        if s:
            for q in range(s.addr, s.addr + s.size - 7, 8):
                try:
                    self.leggi_protocollo(self.p(q))
                except Exception:  # noqa: BLE001
                    pass
        for sez in ("__objc_catlist", "__objc_catlist2"):
            s = img.section(sez)
            if not s:
                continue
            for q in range(s.addr, s.addr + s.size - 7, 8):
                try:
                    cat = self.p(q)
                    cl = self.p(cat + 8)
                    if not cl:
                        continue
                    self.leggi_classe(cl)
                    if cl in self.classi:
                        nome, sup, met, prot, meta = self.classi[cl]
                        for sel, v in self.metodi(self.p(cat + 16)).items():
                            met.setdefault(sel, v)
                        prot.extend(self.nomi_protocolli(self.p(cat + 32)))
                except Exception:  # noqa: BLE001
                    pass

    def trova_classe(self, nome):
        if nome in self.per_nome:
            return self.per_nome[nome]
        for _, p in self.c.image_list:
            if BASI.search(p):
                self.leggi_immagine(p)
        if nome in self.per_nome or getattr(self, "tutte", False):
            return self.per_nome.get(nome)
        self.tutte = True              # una volta sola: tutte le immagini
        for _, p in self.c.image_list:
            self.leggi_immagine(p)
            if nome in self.per_nome:
                return self.per_nome[nome]
        return None

    def trova_protocollo(self, nome):
        return self.protocolli.get(nome)

    def nome_esportato(self, a):
        if not self.esportati:
            for _, p in self.c.image_list:
                if re.search(r"/(Metal|libobjc\.A|libsystem_c|libc\+\+abi|CoreFoundation|Foundation|libsystem_kernel|"
                             r"libsystem_trace|IOGPU)[./]", p):
                    try:
                        img = self.c.image(p)
                        for n, (fl, v) in img.exports().items():
                            if isinstance(v, int) and not (fl & 0x18):
                                self.esportati[img.address + v] = n
                    except Exception:  # noqa: BLE001
                        pass
        return self.esportati.get(a)


# ================================================================================================ driver di Tahoe
def leggi_driver(percorso, an):
    m = an.MachO(open(percorso, "rb").read())
    classi = {}       # nome -> (super nome, interno?, {sel: tipi}, [protocolli], meta)
    categorie = collections.defaultdict(dict)   # classe esterna -> {sel: tipi}

    def metodi(ind):
        out = {}
        if not ind or ind & 1:
            return out
        try:
            testa, n = struct.unpack("<II", m.leggi(ind, 8))
        except LookupError:
            return out
        for i in range(n):
            try:
                if testa & 0x80000000:
                    e = ind + 8 + i * 12
                    nome, tipi, imp = struct.unpack("<iii", m.leggi(e, 12))
                    sel, t, imp = m.stringa(m.u64(e + nome)), m.stringa(e + 4 + tipi), e + 8 + imp
                else:
                    nome, tipi, imp = struct.unpack("<QQQ", m.leggi(ind + 8 + i * (testa & 0xFFFC), 24))
                    sel, t = m.stringa(nome), m.stringa(tipi)
            except LookupError:
                continue
            if sel:
                out[sel] = (imp, t)
        return out

    def protocolli(ind):
        out = []
        if not ind:
            return out
        try:
            n = m.u64(ind)
            for i in range(min(n, 256)):
                q = ind + 8 + 8 * i
                if q in m.legami:
                    out.append(m.legami[q].removeprefix("__OBJC_PROTOCOL_$_").removeprefix("_OBJC_PROTOCOL_$_"))
                    continue
                pr = m.u64(q)
                nome = m.stringa(m.u64(pr + 8))
                if nome:
                    out.append(nome)
                    out.extend(protocolli(m.u64(pr + 16)))
        except LookupError:
            pass
        return out

    def nome_classe(cl):
        try:
            ro = m.u64(cl + 32) & ~7
            return m.stringa(m.u64(ro + 24)) or "?"
        except LookupError:
            return "?"

    for a, s in m.sezioni.get("__objc_classlist", ()):
        for q in range(a, a + s - 7, 8):
            cl = m.u64(q)
            try:
                ro = m.u64(cl + 32) & ~7
                nome = m.stringa(m.u64(ro + 24)) or "?"
                if cl + 8 in m.legami:
                    sup, interno = m.legami[cl + 8].removeprefix("_OBJC_CLASS_$_"), False
                else:
                    sp = m.u64(cl + 8)
                    sup, interno = (nome_classe(sp), True) if sp else (None, False)
                classi[nome] = (sup, interno, metodi(m.u64(ro + 32)), protocolli(m.u64(ro + 40)), None)
            except LookupError:
                continue
    for a, s in m.sezioni.get("__objc_catlist", ()):
        for q in range(a, a + s - 7, 8):
            cat = m.u64(q)
            try:
                if cat + 8 in m.legami:
                    cl = m.legami[cat + 8].removeprefix("_OBJC_CLASS_$_")
                else:
                    cl = nome_classe(m.u64(cat + 8))
                categorie[cl].update({k: v[1] for k, v in metodi(m.u64(cat + 16)).items()})
            except LookupError:
                continue
    return m, classi, categorie


# ================================================================================================ chiamanti
class Usi:
    """dove il codice di un'immagine usa un selettore (selref, stringa del selettore o ponte objc_msgSend$)"""

    def __init__(self, o, nome, percorso):
        self.o, self.c, self.nome = o, o.c, nome
        self.img = self.c.image(percorso)
        self.per_sel = collections.defaultdict(list)   # sel -> [indirizzi d'uso]
        self.sel_di = {}                                # indirizzo (selref o stringa) -> sel
        self.ponti = {}                                 # inizio del ponte -> sel
        self.funzioni = []
        self.nomi = {}
        self.cs = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)

    def prepara(self):
        img = self.img
        s = img.section("__objc_selrefs")
        n = 0
        if s:
            for q in range(s.addr, s.addr + s.size - 7, 8):
                try:
                    v = self.c.pointer(q)
                    sel = self.o.stringa(v, 300)
                except Exception:  # noqa: BLE001
                    continue
                if sel and SEL_OK.match(sel):
                    self.sel_di[q] = sel
                    self.sel_di[v] = sel
                    n += 1
        st = img.section("__objc_stubs", "__TEXT")
        if st:
            dati = self.c.read(st.addr, st.size)
            for ia, isz, mn, op in self.cs.disasm_lite(dati, st.addr):
                if mn in ("mov", "lea") and op.startswith("rsi,"):
                    t = self.destinazione(ia, isz, op)
                    if t in self.sel_di:
                        self.ponti[ia] = self.sel_di[t]
        try:
            for nm, (fl, v) in img.exports().items():
                if isinstance(v, int) and not (fl & 0x18):
                    self.nomi[img.address + v] = nm
        except Exception:  # noqa: BLE001
            pass
        self.ordinati = sorted(self.nomi)
        return n

    @staticmethod
    def destinazione(ia, isz, op):
        m = RIP.search(op)
        if not m:
            return None
        d = int(m.group(2), 0)
        return ia + isz + (d if m.group(1) == "+" else -d)

    def scorri(self):
        for sez in self.img.sections():
            if sez.segment != "__TEXT" or sez.name not in ("__text", "__textcoal_nt", "__text_cold"):
                continue
            pos, fine = sez.addr, sez.addr + sez.size
            while pos < fine:
                pezzo = min(0x100000, fine - pos)
                dati = self.c.read(pos, pezzo)
                ultimo = pos
                for ia, isz, mn, op in self.cs.disasm_lite(dati, pos):
                    ultimo = ia + isz
                    if "rip" in op:
                        t = self.destinazione(ia, isz, op)
                        if t in self.sel_di:
                            self.per_sel[self.sel_di[t]].append(ia)
                    elif mn in ("call", "jmp") and op.startswith("0x"):
                        t = int(op, 16)
                        if t in self.ponti:
                            self.per_sel[self.ponti[t]].append(ia)
                if ultimo <= pos:          # istruzione non valida: avanti di un byte
                    ultimo = pos + 1
                elif ultimo < pos + pezzo - 16 and ultimo < fine:
                    ultimo += 1            # capstone si è fermato su byte non validi
                pos = ultimo if ultimo > pos else pos + pezzo

    def funzione(self, a):
        i = bisect.bisect_right(self.ordinati, a) - 1
        if i < 0:
            return f"{self.nome}+{a - self.img.address:#x}"
        ini = self.ordinati[i]
        d = a - ini
        n = self.nomi[ini]
        if d > 0x4000:
            return f"{self.nome}+{a - self.img.address:#x}"
        return f"{n}+{d:#x}"

    def controllato(self, sel, a):
        """un respondsToSelector: (o simili) e un altro uso dello stesso selettore nei 400 byte prima"""
        prima = [x for x in self.per_sel.get(sel, ()) if a - 400 <= x < a]
        if not prima:
            return False
        for c in CONTROLLI:
            if any(a - 400 <= x < a for x in self.per_sel.get(c, ())):
                return True
        return False


# ================================================================================================ risposte vuote
def esame_implementazione(o, imp, cs):
    """('zero'|'rifiuto'|'chiama'|'?', dettaglio) per le prime istruzioni di un'implementazione di macOS 27"""
    if not imp:
        return "?", "senza implementazione"
    try:
        dati = o.c.read(imp, 160)
    except Exception:  # noqa: BLE001
        return "?", "non leggibile"
    zero = False
    chiamate = []
    n = 0
    for ia, isz, mn, op in cs.disasm_lite(dati, imp):
        n += 1
        if mn in ("xor",) and op in ("eax, eax", "rax, rax"):
            zero = True
        elif mn == "mov" and op in ("eax, 0", "rax, 0"):
            zero = True
        elif mn == "ret":
            if not chiamate and zero:
                return "zero", f"restituisce 0 ({n} istruzioni)"
            if not chiamate:
                return "corto", f"{n} istruzioni senza chiamate"
            break
        elif mn in ("call", "jmp"):
            t = None
            if op.startswith("0x"):
                t = int(op, 16)
            else:
                d = Usi.destinazione(ia, isz, op)
                if d is not None:
                    try:
                        t = o.c.pointer(d)
                    except Exception:  # noqa: BLE001
                        t = None
            nome = o.nome_esportato(t) if t else None
            if mn == "jmp" and t and imp <= t < imp + 160:
                continue
            chiamate.append(nome or (f"{t:#x}" if t else op))
            if nome and RIFIUTI.search(nome):
                return "rifiuto", nome
            if mn == "jmp":
                break
        if n > 40:
            break
    return ("chiama", ", ".join(chiamate[:3])) if chiamate else ("?", f"{n} istruzioni lette")


def costante_driver(dm, imp, cs):
    """il valore che un metodo del driver restituisce sempre, se è una costante senza chiamate; altrimenti None"""
    if not imp:
        return None
    try:
        dati = dm.leggi(imp, 64)
    except LookupError:
        return None
    val = None
    for n, (ia, isz, mn, op) in enumerate(cs.disasm_lite(dati, imp)):
        if n > 12:
            return None
        if mn == "xor" and op in ("eax, eax", "rax, rax"):
            val = 0
        elif mn == "mov" and re.fullmatch(r"(eax|rax|al), (0x[0-9a-f]+|\d+)", op):
            val = int(op.split(", ")[1], 0)
        elif mn in ("push", "pop") or (mn == "mov" and op == "rbp, rsp"):
            continue
        elif mn == "ret":
            return val
        else:
            return None
    return None


LINEARI = re.compile(r"Linear|TextureBuffer|bytesPerRow|newTextureWithDescriptor:offset|sizeAndAlign|SizeAndAlign")
DOMANDE = re.compile(r"^(supports|is[A-Z]|has[A-Z]|max|min[A-Z]|recommended|readWrite|argumentBuffers|location|"
                     r"registryID|name$|family|sparse|currentAllocated|are[A-Z]|should|peerGroup|lowPower|removable|"
                     r"headless|maxThreads|counterSets|architecture|queryTimestamp|sizeOf|heapBufferSizeAndAlign|"
                     r"heapTextureSizeAndAlign|minimumLinear|minimumTexture|gpu|vendor|device[A-Z]|feature|"
                     r"programmableSample|accelerator|acceleratorPort|hasUnifiedMemory|requiresIOSurface)")


def pulito(t):
    return t if t and re.fullmatch(r"[\x21-\x7e]{1,200}", t) else None


def tipo_ritorno(t):
    t = pulito(t)
    if not t:
        return "?"
    c = t.lstrip("rnNoORV")[:2]
    if c.startswith("^") or c.startswith("*"):
        return "puntatore"
    if c.startswith("@?"):
        return "blocco"
    if c.startswith("@"):
        return "oggetto"
    if c.startswith("{"):
        return "struttura"
    if c.startswith("v"):
        return "niente"
    if c.startswith(":"):
        return "selettore"
    return "numero"


def inizi_funzioni(u):
    if getattr(u, "inizi", None) is None:
        u.inizi = []
        body = u.img.command(0x26)
        if body:
            off, size = struct.unpack_from("<II", body, 8)
            data = u.img.linkedit(off, size)
            ind = next(sg.vmaddr for sg in u.img.segments if sg.name == "__TEXT")
            at = 0
            while at < len(data):
                v = sh = 0
                while True:
                    b = data[at]
                    at += 1
                    v |= (b & 0x7f) << sh
                    sh += 7
                    if b < 0x80:
                        break
                if not v:
                    break
                ind += v
                u.inizi.append(ind)
    return u.inizi


def testo_breve(u, t):
    """«nome» se T è una stringa C o una CFString con un testo breve fatto di lettere e cifre; altrimenti None"""
    for cand in (t, None):
        try:
            if cand is None:
                cand = u.c.pointer(t + 16)       # CFString: il puntatore al testo a +16
            b = u.c.cstring(cand, 64)
        except Exception:  # noqa: BLE001
            continue
        try:
            x = b.decode("ascii")
        except UnicodeDecodeError:
            continue
        if 2 <= len(x) <= 40 and re.fullmatch(r"[A-Za-z0-9 ._-]+", x):
            return f"«{x}»"
    return None


def racconta(u, ind):
    """la funzione che contiene IND: selettori usati e funzioni esportate chiamate, con le distanze (solo nomi)"""
    ini = inizi_funzioni(u)
    i = bisect.bisect_right(ini, ind) - 1
    if i < 0:
        return
    a, b = ini[i], ini[i + 1] if i + 1 < len(ini) else ini[i] + 0x2000
    b = min(b, a + 0x6000)
    print(f"\n== {u.nome}+{ind - u.img.address:#x}: funzione {u.nome}+{a - u.img.address:#x} ({u.funzione(a)}), {b - a} byte")
    eventi = []
    for ia, isz, mn, op in u.cs.disasm_lite(u.c.read(a, b - a), a):
        segno = "  <==" if ia <= ind < ia + isz else ""
        if "rip" in op:
            t = Usi.destinazione(ia, isz, op)
            if t in u.sel_di:
                eventi.append(f"+{ia - a:#x} sel {u.sel_di[t]}{segno}")
                continue
            if mn == "lea" and t:
                testo = testo_breve(u, t)
                if testo:
                    eventi.append(f"+{ia - a:#x} testo {testo}{segno}")
                    continue
        if mn == "cmp" and re.search(r", (0x[0-9a-f]+|\d+)$", op) and not segno:
            eventi.append(f"+{ia - a:#x} confronto con {op.split(', ')[-1]}")
            continue
        if mn in ("call", "jmp") and op.startswith("0x"):
            t = int(op, 16)
            n = u.o.nome_esportato(t) or u.nomi.get(t)
            if t in u.ponti:
                n = f"msgSend[{u.ponti[t]}]"
            if n or segno:
                eventi.append(f"+{ia - a:#x} {mn} {n or 'interna'}{segno}")
            continue
        if mn in ("call", "jmp") and "[" in op:
            eventi.append(f"+{ia - a:#x} {mn} indiretta {re.sub(r'0x[0-9a-f]{5,}', '?', op)}{segno}")
            continue
        if segno:
            eventi.append(f"+{ia - a:#x} {mn}{segno}")
        if mn == "ret":
            eventi.append(f"+{ia - a:#x} ret")
    for e in eventi[:220]:
        print("  " + e)


# ================================================================================================ main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hao", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--driver", required=True)
    ap.add_argument("--json")
    ap.add_argument("--sel", default="", help="selettori,... : le funzioni di QuartzCore e CoreDisplay che li usano, raccontate")
    ap.add_argument("--metodo27", default="", help="CLASSE:selettore,... metodi di macOS 27 da raccontare")
    ap.add_argument("--intorno", default="", help="IMMAGINE:0xDISTANZA,... funzioni da raccontare (selettori e chiamate)")
    a = ap.parse_args()
    qui = Path(__file__).resolve().parent
    dsc = carica_modulo("dsc", Path(a.hao) / "dsc.py")
    an = carica_modulo("metal_analisi", qui / "metal-analisi.py")
    c = dsc.Cache(a.cache, "x86_64")
    o = Objc27(c)
    cs = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    print(f"== Cache di macOS 27: {len(c.image_list)} immagini, intestazione ObjC v{c.objc_version}, "
          f"base dei selettori {'sì' if c.selector_base else 'no'}")

    dm, dclassi, dcat = leggi_driver(a.driver, an)
    print(f"== Driver: {len(dclassi)} classi, categorie su {len(dcat)} classi esterne")
    for p in sorted(o.c.image_list, key=lambda x: x[1]):
        if BASI.search(p[1]):
            o.leggi_immagine(p[1])
    for nome, p in CHIAMANTI.items():
        o.leggi_immagine(p)
    print(f"   classi di macOS 27 lette: {len(o.classi)}, protocolli: {len(o.protocolli)}")

    # ---- catena di ogni classe del driver
    def catena(nome):
        """[(classe, origine, {sel: (imp|None, tipi)}, [protocolli])] dalla classe del driver fino alla radice"""
        out, visti = [], set()
        while nome and nome not in visti:
            visti.add(nome)
            if nome in dclassi:
                sup, interno, met, prot, _ = dclassi[nome]
                out.append((nome, "driver", dict(met), prot))
                nome = sup
                continue
            ind = o.trova_classe(nome)
            if ind is None:
                out.append((nome, "assente", {}, []))
                break
            while ind:
                n2, sup, met, prot, _ = o.classi.get(ind, ("?", 0, {}, [], 0))
                extra = {s: (None, t) for s, t in dcat.get(n2, {}).items()}
                extra.update({s: (None, None) for s in ADATTATORE.get(n2, ())})
                out.append((n2, "27", dict(met, **{k: v for k, v in extra.items() if k not in met}), prot))
                ind = sup if sup in o.classi else 0
            break
        return out

    def espandi(prots):
        tutti, coda = [], list(prots)
        while coda:
            p = coda.pop(0)
            if p in tutti:
                continue
            tutti.append(p)
            d = o.trova_protocollo(p)
            if d:
                coda.extend(d[0])
        return tutti

    mancanti = collections.defaultdict(lambda: {"classi": [], "obbligatorio": False, "tipi": None, "protocolli": set()})
    vuoti = collections.defaultdict(lambda: {"classi": [], "esito": None, "dettaglio": None, "tipi": None,
                                             "protocolli": set(), "madre": None})
    print("\n== Classi del driver: catena e protocolli")
    for nome in sorted(dclassi):
        ch = catena(nome)
        prots = espandi([p for _, _, _, pr in ch for p in pr])
        print(f"  {nome}: " + " -> ".join(f"{n}({or_[0]})" for n, or_, _, _ in ch) +
              f"; protocolli {len(prots)} ({', '.join(p for p in prots if p.startswith('MTL'))[:300]})")
        imp_da = {}
        for n, or_, met, _ in ch:
            for s, (imp, t) in met.items():
                imp_da.setdefault(s, (n, or_, imp, t))
        for p in prots:
            d = o.trova_protocollo(p)
            if not d:
                continue
            for s, (obbl, t) in d[1].items():
                if s not in imp_da:
                    m = mancanti[s]
                    m["classi"].append(nome)
                    m["obbligatorio"] |= obbl
                    m["tipi"] = m["tipi"] or t
                    m["protocolli"].add(p)
                else:
                    n, or_, imp, _ = imp_da[s]
                    if or_ == "27" and not n.startswith("NSObject"):
                        v = vuoti[s]
                        v["classi"].append(nome)
                        v["tipi"] = v["tipi"] or t
                        v["protocolli"].add(p)
                        if v["esito"] is None:
                            v["madre"] = n
                            v["esito"], v["dettaglio"] = esame_implementazione(o, imp, cs)

    # ---- usi nei chiamanti
    sel_interessanti = set(mancanti) | {s for s, v in vuoti.items() if v["esito"] in ("zero", "rifiuto", "corto")}
    usi = {}
    for nome, p in CHIAMANTI.items():
        try:
            u = Usi(o, nome, p)
            n = u.prepara()
            u.scorri()
            usi[nome] = u
            print(f"== {nome}: {n} selref, {len(u.ponti)} ponti objc_msgSend$, selettori usati nel codice {len(u.per_sel)}")
        except Exception as e:  # noqa: BLE001
            print(f"== {nome}: non letto ({type(e).__name__}: {str(e)[:120]})")

    def riassunto_usi(s):
        tot, contr, dove = 0, 0, []
        per = {}
        for nome, u in usi.items():
            l = u.per_sel.get(s, [])
            if not l:
                continue
            k = sum(1 for x in l if u.controllato(s, x))
            per[nome] = (len(l), k)
            tot += len(l)
            contr += k
            for x in l[:3]:
                dove.append(f"{u.funzione(x)}{' (controllato)' if u.controllato(s, x) else ''}")
        return tot, contr, per, dove

    def peso(s, info):
        tot, contr, per, _ = riassunto_usi(s)
        p = 0
        for nome, w in (("QuartzCore", 100), ("CoreDisplay", 80), ("SkyLight", 60), ("CoreImage", 30), ("Metal", 10)):
            if nome in per:
                n, k = per[nome]
                p += w * (n - k) + w // 10 * k
        if info.get("obbligatorio"):
            p *= 2
        return p

    righe = []
    print("\n== Domande di capacità che QuartzCore, CoreDisplay, SkyLight e CoreImage fanno al dispositivo (MTLIGAccelDevice):"
          " chi risponde e che cosa (a tavolino)")
    dev = "MTLIGAccelDevice" if "MTLIGAccelDevice" in dclassi else next((n for n in dclassi if n.endswith("Device")), None)
    if dev:
        ch = catena(dev)
        imp_da = {}
        for n, or_, met, _ in ch:
            for sel, (imp, t) in met.items():
                imp_da.setdefault(sel, (n, or_, imp, t))
        prots = espandi([p for _, _, _, pr in ch for p in pr])
        nel_protocollo = {}
        for p in prots:
            d = o.trova_protocollo(p)
            if d:
                for sel, (obbl, t) in d[1].items():
                    nel_protocollo.setdefault(sel, (p, t))
        domande = []
        for sel in set(nel_protocollo) | {x for x in imp_da if DOMANDE.match(x)}:
            if not DOMANDE.match(sel):
                continue
            per = {}
            for nome in ("QuartzCore", "CoreDisplay", "SkyLight", "CoreImage"):
                u = usi.get(nome)
                if u and u.per_sel.get(sel):
                    l = u.per_sel[sel]
                    per[nome] = (len(l), sum(1 for x in l if u.controllato(sel, x)))
            if not per:
                continue
            domande.append((-(100 * per.get("QuartzCore", (0, 0))[0] + 50 * per.get("CoreDisplay", (0, 0))[0] +
                              sum(v[0] for v in per.values())), sel, per))
        # prima le texture lineari e da buffer (il crash di Meteo: validateTextureDescriptor con un MTLBuffer)
        for _, sel, per in sorted(domande, key=lambda d: (not LINEARI.search(d[1]), d[0])):
            usi_t = "; ".join(f"{k} {n}" + (f" (controllati {kk})" if kk else "") for k, (n, kk) in per.items())
            if sel not in imp_da:
                risposta = "NESSUNO la implementa"
            else:
                n, or_, imp, t = imp_da[sel]
                if or_ == "driver":
                    v = costante_driver(dm, imp, cs)
                    risposta = f"driver {n}: " + (f"sempre {v}" if v is not None else "calcolata")
                else:
                    e, dt = esame_implementazione(o, imp, cs)
                    risposta = f"macOS 27 {n}: {e} ({dt})"
            t = (nel_protocollo.get(sel) or (None, None))[1] or (imp_da.get(sel) or (0, 0, 0, None))[3]
            print(f"  {sel} [{tipo_ritorno(t)}] -> {risposta} | {usi_t}")
            righe.append({"selettore": sel, "tipo": "domanda", "risposta": risposta, "usi": {k: list(v) for k, v in per.items()}})

    print("\n== Texture lineari e da buffer: chi le chiede e chi le fa (classi del driver)")
    for sel in sorted({x for u in usi.values() for x in u.per_sel if LINEARI.search(x)}):
        per = "; ".join(f"{k} {len(u.per_sel[sel])}" for k, u in usi.items() if u.per_sel.get(sel))
        chi = []
        for nome in sorted(dclassi):
            for n, or_, met, _ in catena(nome):
                if sel in met:
                    imp, t = met[sel]
                    v = costante_driver(dm, imp, cs) if or_ == "driver" else None
                    if or_ == "driver":
                        chi.append(f"{nome}<-{n}" + (f" (sempre {v})" if v is not None else ""))
                    else:
                        e, dt = esame_implementazione(o, imp, cs)
                        chi.append(f"{nome}<-{n} macOS 27 ({e})")
                    break
        print(f"  {sel}: {per} | {', '.join(chi)[:400] or 'nessuna classe del driver'}")

    print("\n== Selettori dei protocolli che nessuno implementa (driver di Tahoe + classi madri di macOS 27 + adattatore),"
          " in ordine di probabilità")
    for s, info in sorted(mancanti.items(), key=lambda kv: -peso(kv[0], kv[1])):
        tot, contr, per, dove = riassunto_usi(s)
        rit = tipo_ritorno(info["tipi"])
        classi = sorted(set(info["classi"]))
        r = {"selettore": s, "tipo": "mancante", "obbligatorio": info["obbligatorio"], "tipi": info["tipi"],
             "ritorno": rit, "protocolli": sorted(info["protocolli"]), "classi": classi,
             "usi": {k: list(v) for k, v in per.items()}, "dove": dove, "peso": peso(s, info)}
        righe.append(r)
        print(f"  {s}  [{'obbligatorio' if info['obbligatorio'] else 'facoltativo'}; ritorno {rit} {pulito(info['tipi']) or ''}]"
              f" protocolli {','.join(sorted(info['protocolli']))[:120]}; classi {','.join(classi)[:160]}")
        if per:
            print("      usi: " + "; ".join(f"{k} {n} (controllati {kk})" for k, (n, kk) in per.items()) +
                  " | " + " | ".join(dove[:4]))
    print(f"  totale mancanti: {len(mancanti)}; usati da qualcuno dei chiamanti: "
          f"{sum(1 for s in mancanti if riassunto_usi(s)[0])}")

    print("\n== Metodi dei protocolli forniti solo dalla classe madre di macOS 27 con risposta vuota o rifiuto, usati dai"
          " chiamanti")
    for s, v in sorted(vuoti.items(), key=lambda kv: -peso(kv[0], {})):
        if v["esito"] not in ("zero", "rifiuto", "corto"):
            continue
        tot, contr, per, dove = riassunto_usi(s)
        if not tot:
            continue
        rit = tipo_ritorno(v["tipi"])
        r = {"selettore": s, "tipo": v["esito"], "dettaglio": v["dettaglio"], "madre": v["madre"], "tipi": v["tipi"],
             "ritorno": rit, "protocolli": sorted(v["protocolli"]), "classi": sorted(set(v["classi"])),
             "usi": {k: list(x) for k, x in per.items()}, "dove": dove, "peso": peso(s, {})}
        righe.append(r)
        print(f"  {s}  [{v['esito']}: {v['dettaglio']}; da {v['madre']}; ritorno {rit} {pulito(v['tipi']) or ''}]"
              f" classi {','.join(sorted(set(v['classi'])))[:120]}")
        print("      usi: " + "; ".join(f"{k} {n} (controllati {kk})" for k, (n, kk) in per.items()) +
              " | " + " | ".join(dove[:4]))

    print("\n== Altri selettori «MTL» dei chiamanti che nessuna classe del driver (né madre) risponde, fuori dai protocolli")
    tutti_imp = set()
    for nome in dclassi:
        for _, _, met, _ in catena(nome):
            tutti_imp.update(met)
    noti = set()
    for d in o.protocolli.values():
        noti.update(d[1])
    for p in ("QuartzCore", "CoreDisplay"):
        u = usi.get(p)
        if not u:
            continue
        sospetti = []
        for s, l in u.per_sel.items():
            if s in tutti_imp or s in mancanti:
                continue
            # selettori che compaiono nei protocolli Metal (MTL...) di macOS 27
            if any(s in d[1] for n, d in o.protocolli.items() if n.startswith("MTL")):
                sospetti.append((s, len(l)))
        print(f"  {p}: {len(sospetti)} selettori di protocolli MTL che le classi del driver non hanno "
              f"(oggetti non del driver, per esempio descrittori): {', '.join(f'{s}({n})' for s, n in sorted(sospetti)[:80])}")

    for voce in filter(None, a.intorno.split(",")):
        nome, _, dist = voce.partition(":")
        u = usi.get(nome)
        if not u:
            continue
        racconta(u, u.img.address + int(dist, 16))

    for sel in filter(None, a.sel.split(",")):
        for nome in ("QuartzCore", "CoreDisplay", "SkyLight"):
            u = usi.get(nome)
            if not u:
                continue
            l = sorted(u.per_sel.get(sel, []))
            print(f"\n== {sel} in {nome}: {len(l)} usi: " + ", ".join(f"{nome}+{x - u.img.address:#x}" for x in l[:12]))
            fatte = set()
            for x in l[:6]:
                ini = inizi_funzioni(u)
                i = bisect.bisect_right(ini, x) - 1
                if i >= 0 and ini[i] not in fatte:
                    fatte.add(ini[i])
                    racconta(u, x)

    for voce in filter(None, a.metodo27.split(",")):
        cl, _, sel = voce.partition(":")
        ind = o.trova_classe(cl)
        imp = None
        while ind and imp is None:
            n2, sup, met, _, _ = o.classi.get(ind, ("?", 0, {}, [], 0))
            if sel in met:
                imp = met[sel][0]
                cl = n2
            ind = sup if sup in o.classi else 0
        img = c.image_at(imp) if imp else None
        if not img:
            print(f"\n== -[{voce}]: non trovato")
            continue
        nome = Path(img.path).name
        u = usi.get(nome)
        if u is None or u.img.path != img.path:
            u = Usi(o, nome, img.path)
            u.prepara()
            usi["_" + nome] = u
        print(f"\n== -[{cl} {sel}] in {nome}+{imp - img.address:#x}")
        racconta(u, imp)

    if a.json:
        Path(a.json).write_text(json.dumps(righe, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
