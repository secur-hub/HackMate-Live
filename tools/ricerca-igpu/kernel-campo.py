#!/usr/bin/env python3
"""Chi scrive un campo di una struttura che un driver del kernel restituisce ai programmi, e da dove prende il valore?

    kernel-campo.py --kext FILE [--kext FILE ...] [--misura 0x5c] [--campo 0x14] [--segui 0x1234 ...]

Serve per hwCaps: 92 byte (0x5c), selettore 0xb, campo +0x14 a zero nel simulatore (vedi STATO-DEI-LAVORI.md, § 3.4c).
FILE è l'eseguibile di un kext x86_64 con i suoi simboli (dal KDK). Riusa l'analisi di metal-analisi.py e scrive:
  1. le voci delle tabelle dei comandi che restituiscono una struttura di --misura byte, con la funzione;
  2. le funzioni che riempiono una struttura di quella forma (o ne copiano una intera), e la provenienza di +CAMPO;
  3. se il valore viene da un campo dell'oggetto (anche dato con --segui), chi scrive quel campo, e così via;
  4. le funzioni con un nome che riguarda le capacità della scheda.
Solo nomi e numeri, mai istruzioni né codice di Apple.
"""
import argparse
import importlib.util
import re
import struct
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("metal_analisi", Path(__file__).resolve().parent / "metal-analisi.py")
ma = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ma)
X = ma.X
ma.Stato.alternative, ma.Stato.annidate, ma.Stato.misura = 8, True, 4000

NOMI = re.compile(r"caps|gpuinfo|gtinfo|slice|eucount|numeu|edram|l3bank|l3cache|llc|fuse|sku|accelconfig|hwinfo|"
                  r"topology", re.I)
COPIE = {"_memcpy": (0, 1, 2), "_memmove": (0, 1, 2), "___memcpy_chk": (0, 1, 2), "___memmove_chk": (0, 1, 2),
         "_bcopy": (1, 0, 2)}


def scegli_x86(dati):
    """La parte x86_64 di un file universale, o il file stesso."""
    magico = struct.unpack_from(">I", dati, 0)[0]
    if magico not in (0xCAFEBABE, 0xCAFEBABF):
        return dati
    passo = 20 if magico == 0xCAFEBABE else 32
    for i in range(struct.unpack_from(">I", dati, 4)[0]):
        p = 8 + i * passo
        tipo = struct.unpack_from(">I", dati, p)[0]
        off, n = struct.unpack_from(">II" if passo == 20 else ">QQ", dati, p + 8)
        if tipo == 0x01000007:
            return dati[off:off + n]
    raise ValueError("nessuna parte x86_64")


class Kext(ma.MachO):
    """Un kext: i nomi esterni stanno nelle rilocazioni (LC_DYSYMTAB), non in LC_DYLD_INFO."""

    def __init__(self, dati):
        super().__init__(dati)
        self.esterni = {}
        sym = dys = None
        off = 32
        for _ in range(struct.unpack_from("<I", dati, 16)[0]):
            cmd, size = struct.unpack_from("<II", dati, off)
            if cmd == 0x2:
                sym = struct.unpack_from("<4I", dati, off + 8)
            elif cmd == 0xB:
                dys = struct.unpack_from("<18I", dati, off + 8)
            off += size
        if not sym or not dys:
            return
        primo = self.segmenti[0][1]
        for k in range(dys[15]):
            ind, info = struct.unpack_from("<iI", dati, dys[14] + k * 8)
            if not info >> 27 & 1:                                    # r_extern
                continue
            strx = struct.unpack_from("<I", dati, sym[0] + (info & 0xFFFFFF) * 16)[0]
            fine = dati.index(b"\0", sym[2] + strx)
            nome = dati[sym[2] + strx:fine].decode("latin1")
            ind = (ind & 0xFFFFFFFF) + primo
            if info >> 24 & 1:                                        # relativa: una chiamata o un salto
                self.esterni[ind] = nome
            else:
                self.legami[ind] = nome


class Analisi(ma.Analizzatore):
    macho = Kext
    solo_valori = True

    def __init__(self, dati):
        self.origini = {}                                             # {istruzione: valori da cui dipende il risultato}
        super().__init__(dati)

    def passo(self, i, st, inizio):
        vs = []
        if i.id != X.X86_INS_CALL:
            for n, op in enumerate(i.operands):
                if op.type == X.X86_OP_MEM and (n or len(i.operands) == 1 or op.access & 1):
                    base, disp = self._base(i, op, st)
                    if base is None:                                      # lettura con un indice: tabella o vettore
                        pezzi = [st.reg.get(self.famiglia.get(i.reg_name(r))) for r in (op.mem.base, op.mem.index) if r]
                        vs.append(("indice", op.mem.disp, op.size, op.mem.scale, *pezzi))
                    else:
                        vs.append(self._valore(i, op, st))
                elif n or len(i.operands) == 1 or i.id not in self.MOSSE:
                    vs.append(self._valore(i, op, st))
        self.origini[i.address] = [v for v in vs if v]
        fa = self.formula(i, st)
        super().passo(i, st, inizio)
        if fa:
            self._scrivi(i, i.operands[0], fa, st)

    # i conti con un numero fisso, scritti come formula: dicono quali bit di un registro della scheda contano
    CONTI = {X.X86_INS_SHR: ">>", X.X86_INS_SAR: ">>", X.X86_INS_SHL: "<<", X.X86_INS_AND: "&", X.X86_INS_ADD: "+",
             X.X86_INS_SUB: "-", X.X86_INS_XOR: "^", X.X86_INS_OR: "|", X.X86_INS_IMUL: "*"}

    def formula(self, i, st):
        ops = i.operands
        if not ops or ops[0].type != X.X86_OP_REG:
            return None
        da = ("campo", "bit", "fa")
        if i.id in (X.X86_INS_NOT, X.X86_INS_NEG, X.X86_INS_POPCNT):
            v = self._valore(i, ops[-1], st)
            testo = {X.X86_INS_NOT: "con i bit invertiti", X.X86_INS_NEG: "cambiato di segno"}.get(i.id, "contando i bit a 1")
        elif i.id == X.X86_INS_MOVZX and ops[1].type == X.X86_OP_REG:
            v, nome = self._valore(i, ops[1], st), i.reg_name(ops[1].reg)
            testo = "& 0xffff" if ops[1].size == 2 else ">> 8 & 0xff" if nome in ("ah", "bh", "ch", "dh") else "& 0xff"
        elif i.id in self.CONTI and len(ops) in (1, 2, 3):
            a, b = self._valore(i, ops[-2 if len(ops) > 1 else 0], st), self._valore(i, ops[-1], st)
            if len(ops) == 1:                                             # spostamento di un bit
                b = ("k", 1)
            if a and a[0] == "k" and i.id in (X.X86_INS_AND, X.X86_INS_ADD, X.X86_INS_OR, X.X86_INS_IMUL):
                a, b = b, a
            if not b or b[0] != "k" or \
                    i.id == X.X86_INS_AND and ops[-1].type == X.X86_OP_IMM and a and a[0] == "campo":   # c'è già «bit»
                return None
            if ops[0].size == 8 and i.id in (X.X86_INS_ADD, X.X86_INS_SUB):              # è un indirizzo
                return None
            v, testo = a, f"{self.CONTI[i.id]} {b[1] & 0xFFFFFFFF:#x}"
        else:
            return None
        return ("fa", v, testo) if v and v[0] in da and len(repr(v)) < 1000 else None

    def chiamata(self, i, st):
        op = i.operands[0]
        if op.type == X.X86_OP_IMM and i.size >= 5:
            nome = self.m.esterni.get(i.address + i.size - 4)
            if nome:
                return nome, None, None
        return super().chiamata(i, st)


def corto(nome):
    """Il nome C++ leggibile quanto basta (Classe::metodo), senza parametri."""
    m = re.match(r"^__ZNK?(?:S\w)?((?:\d+\w+?)+)", nome)
    if not m:
        return nome
    parti, i, s = [], m.start(1), nome
    while i < len(s) and s[i].isdigit():
        n = re.match(r"\d+", s[i:])[0]
        i += len(n)
        parti.append(s[i:i + int(n)])
        i += int(n)
    if s[i:i + 1] in ("C", "D"):
        parti.append(("~" if s[i] == "D" else "") + parti[-1])
    return "::".join(parti)


def piatto(base, disp):
    """(base, spostamento) senza indirizzi annidati."""
    while base and base[0] == "ptr":
        base, disp = base[1], base[2] + disp
    if base and base[0] == "ind":
        base, disp = ("dati",), base[1] + disp
    return base, disp


def dalla_pila(st, da, n, byte):
    """Una copia di BYTE byte presa dalla pila: i valori messi lì, a pezzi di 4 byte."""
    out = []
    for k in range(0, byte, 4):
        v = st.pila.get(da + k)
        meta = st.pila.get(da + k - 4) if k >= 4 else None                 # la seconda metà di un valore da 8 byte
        if v is None and meta and meta[0] in ("campo", "k"):
            v = ("campo", meta[1], meta[2] + 4) if meta[0] == "campo" else ("k", meta[1] >> 32)
        out.append((n + k, 4, v))
    return out


def scritture(an, f):
    """[(posizione, base, spostamento, byte, valore)] di ciò che la funzione scrive fuori dalla pila. Per le copie il
    valore è ("copia", base, spostamento)."""
    out = []
    for t in sorted(f.ingressi):
        st = f.ingressi[t].copia()
        for i in f.blocchi[t][0]:
            pos = i.address - f.inizio
            ripeti = i.prefix[0] in (0xF3, 0xF2) and len(i.operands) == 2 and i.operands[0].type == X.X86_OP_MEM \
                and i.operands[0].mem.base == X.X86_REG_RDI
            if ripeti:                                                    # copia o riempimento con «rep»
                d, n = st.reg.get("rdi"), st.reg.get("rcx")
                s = st.reg.get("rsi") if i.operands[1].type == X.X86_OP_MEM else None
                byte = n[1] * i.operands[0].size if n and n[0] == "k" else 0
                if d and d[0] not in ("k", "sp") and 0 < byte <= 0x10000:
                    base, disp = piatto(d, 0)
                    if s and s[0] == "sp":
                        out += [(pos, base, q, g, v or ("ignoto", i.address))
                                for q, g, v in dalla_pila(st, s[1], disp, byte)]
                    else:
                        v = ("copia", *piatto(s, 0)) if s else st.reg.get("rax") or ("ignoto", i.address)
                        out.append((pos, base, disp, byte, v))
            elif i.id == X.X86_INS_CALL:
                nome, _, _ = an.chiamata(i, st)
                if nome in COPIE:
                    d, s, n = (an.argomento(st, k) for k in COPIE[nome])
                    if d and s and n and n[0] == "k" and d[0] not in ("k", "sp"):
                        base, disp = piatto(d, 0)
                        if s[0] == "sp" and n[1] <= 0x400:
                            out += [(pos, base, q, g, v or ("ignoto", i.address))
                                    for q, g, v in dalla_pila(st, s[1], disp, n[1])]
                        else:
                            out.append((pos, base, disp, n[1], ("copia", *piatto(s, 0))))
                    elif d and d[0] not in ("k", "sp") and n and n[0] == "k":
                        out.append((pos, *piatto(d, 0), n[1], ("ignoto", i.address)))
            # capstone non segna come scritture le mov a 16 byte: per le mov il primo operando lo è sempre
            elif i.operands and i.operands[0].type == X.X86_OP_MEM and \
                    (i.operands[0].access & 2 or i.id in an.MOSSE and len(i.operands) == 2):
                op = i.operands[0]
                base, disp = an._base(i, op, st)
                if base and base[0] != "sp" and disp is not None:
                    v = an._valore(i, i.operands[1], st) if len(i.operands) == 2 else None
                    if v and i.id not in an.MOSSE:
                        v = ("calc", v)
                    if op.size >= 16 and v and v[0] == "locale":
                        base, disp = piatto(base, disp)
                        out += [(pos, base, q, g, x or ("ignoto", i.address))
                                for q, g, x in dalla_pila(st, v[1], disp, op.size)]
                    else:
                        out.append((pos, *piatto(base, disp), op.size, v or ("ignoto", i.address)))
            an.passo(i, st, f.inizio)
    return out


class Ricerca:
    def __init__(self, nome, dati, scrivi):
        self.nome, self.scrivi = nome, scrivi
        self.an = Analisi(scegli_x86(dati))
        self.tutte = {}
        errori = 0
        for a in self.an.inizi:
            try:
                f = self.an.funzione(a, self.an.nome_di(a))
                if f.blocchi:
                    self.tutte[a] = (f, scritture(self.an, f))
            except (LookupError, RecursionError, StopIteration):
                errori += 1
        m = self.an.m
        scrivi(f"\n==== {nome}: funzioni {len(self.tutte)}, non lette {errori}, simboli {len(m.simboli)}, "
               f"chiamate esterne {len(m.esterni)}")
        if m.esterni:
            giuste = sum(1 for a in m.esterni if self._e_chiamata(a))
            scrivi(f"  chiamate esterne che cadono su una chiamata: {giuste} su {len(m.esterni)}")

    def _e_chiamata(self, a):
        try:
            return self.an.m.leggi(a - 1, 1)[0] in (0xE8, 0xE9)
        except LookupError:
            return False

    # -- 1. tabelle dei comandi --------------------------------------------------------------------
    def tabelle(self, misura):
        """Voci con --misura byte in uscita: IOExternalMethod (48 byte) o IOExternalMethodDispatch (24 byte)."""
        m, trovate = self.an.m, []
        for sezione in ("__const", "__data"):
            for ini, n in m.sezioni.get(sezione, ()):
                d = m.leggi(ini, n)
                for p in range(0, n - 47, 8):
                    _, funz, _, tipo, c0, c1 = struct.unpack_from("<6Q", d, p)
                    if c1 == misura and funz in self.an.insieme and tipo & 0xFFFFFFFF < 16 and c0 < 0x10000:
                        trovate.append((ini + p, funz, f"tipo {tipo & 0xFFFFFFFF}, in entrata {c0:#x}"))
                for p in range(0, n - 23, 8):
                    funz, si, ti, so, to = struct.unpack_from("<QIIII", d, p)
                    if to == misura and funz in self.an.insieme and si < 32 and so < 32:
                        trovate.append((ini + p, funz, f"numeri in entrata {si}, struttura in entrata {ti:#x}"))
        self.scrivi(f"\n1. comandi che restituiscono {misura:#x} byte ({len(trovate)}):")
        for a, funz, come in trovate:
            simb = max((s for s in m.simboli if s <= a), default=None)
            dove = f"{corto(m.simboli[simb])}+{a - simb:#x}" if simb is not None else hex(a)
            self.scrivi(f"  {dove}: {corto(self.an.nome_di(funz))} ({come})")
        return [f for _, f, _ in trovate]

    # -- 2. chi riempie la struttura ---------------------------------------------------------------
    def riempiono(self, misura, campo):
        """Funzioni che, sulla stessa base, scrivono +CAMPO e la maggior parte degli altri campi, o copiano tutto."""
        passi = range(0, misura, 4)
        righe, segui = [], []
        for f, scr in self.tutte.values():
            per_base = {}
            for w in scr:
                if w[1][0] != "dati" and w[1][0] != "k":
                    per_base.setdefault(w[1], []).append(w)
            for base, ws in per_base.items():
                inizi = {0} | {w[2] for w in ws if w[3] == misura} | {w[2] for w in ws if w[2] > 0x40}
                for s in sorted(inizi):
                    coperti = {p for p in passi for w in ws if w[2] <= s + p < w[2] + w[3]}
                    # la struttura deve finire lì (o quasi): oltre la metà dei campi, compreso quello cercato e i vicini
                    if campo not in coperti or len(coperti) < len(passi) * 0.6 or not {0x8, 0x10} <= coperti:
                        continue
                    if s and any(w[2] < s < w[2] + w[3] for w in ws):
                        continue
                    if s and s - 4 in {w[2] for w in ws} and not any(w[2] == s and w[3] == misura for w in ws):
                        continue
                    righe.append((f, base, s, [w for w in ws if w[2] <= s + campo < w[2] + w[3]], len(coperti)))
        self.scrivi(f"\n2. funzioni che riempiono una struttura di questa forma ({len(righe)}):")
        for f, base, s, ws, n in righe[:40]:
            self.scrivi(f"  {corto(f.nome)}: scrive {n} campi di [{self.dice(base)}]+{s:#x}; il campo +{campo:#x}:")
            segui += self.provenienze(f, ws, s + campo, "    ")
        return segui

    def dice(self, v):
        if v and v[0] == "copia":
            return f"copia da {self.dice(v[1])} +{v[2]:#x}"
        if v and v[0] == "dati":
            return "dati fissi del driver"
        return re.sub(r"__Z\w+", lambda m: corto(m[0]), ma.descrivi(v))

    def provenienze(self, f, ws, dove, rientro):
        """Scrive da dove viene il valore di ogni scrittura; restituisce i campi d'oggetto da seguire."""
        segui = []
        for pos, _, disp, byte, v in ws:
            if v[0] == "copia":
                base, off = v[1], v[2] + dove - disp
                self.scrivi(f"{rientro}+{pos:#x} copia di {byte} byte: viene da [{self.dice(base)}]+{off:#x}")
                if base[0] not in ("dati", "k", "sp"):
                    segui.append(off)
            elif v[0] == "campo":                                         # il campo esatto, anche dentro una copia larga
                v = ("campo", v[1], v[2] + dove - disp)
                self.scrivi(f"{rientro}+{pos:#x} {self.dice(v)} ({byte} byte)")
                segui += self.campi(v)
            else:
                parte = f" (parte +{dove - disp:#x} di {byte} byte)" if disp != dove else f" ({byte} byte)"
                self.scrivi(f"{rientro}+{pos:#x} {self.dice(v)}{parte}")
                segui += self.campi(v, dove - disp)
        return segui

    def campi(self, v, oltre=0):
        """Gli spostamenti dei campi d'oggetto da cui un valore dipende."""
        if not isinstance(v, tuple) or not v:
            return []
        if v[0] == "campo":
            return [v[2] + oltre]
        out = []
        for x in v[1:]:
            if isinstance(x, tuple):
                for y in (x if x and isinstance(x[0], tuple) else (x,)):
                    out += self.campi(y)
        return out

    # -- 3. chi scrive un campo d'oggetto ------------------------------------------------------------
    def segui(self, campi, giri=3):
        fatti, coda = set(), [(c, 0) for c in campi]
        while coda:
            c, giro = coda.pop(0)
            if c in fatti or c < 0x20 or c > 0x100000:                    # i campi bassi sono di troppe classi
                continue
            fatti.add(c)
            trovati = [(f, [w for w in scr if w[1][0] not in ("dati", "k") and w[2] <= c < w[2] + w[3]])
                       for f, scr in self.tutte.values()]
            trovati = [(f, ws) for f, ws in trovati if ws]
            self.scrivi(f"\n3. chi scrive il campo +{c:#x} di un oggetto ({len(trovati)}):")
            for f, ws in trovati[:30]:
                self.scrivi(f"  {corto(f.nome)}")
                nuovi = self.provenienze(f, ws, c, "    ")
                if giro + 1 < giri:
                    coda += [(n, giro + 1) for n in nuovi]

    # -- 4. nomi e dettagli di una funzione --------------------------------------------------------------
    def nomi(self):
        ns = sorted({corto(n) for n in self.an.m.simboli.values() if NOMI.search(n) and not n.startswith("__ZTV")})
        self.scrivi(f"\n4. nomi che riguardano le capacità della scheda ({len(ns)}):")
        for n in ns[:150]:
            self.scrivi(f"  {n}")

    def funzione(self, a, titolo):
        f, scr = self.tutte.get(a, (None, None))
        if not f:
            return
        self.scrivi(f"\n{titolo} {corto(f.nome)}: chiamate")
        for pos, nome, _, nomi in f.chiamate[:60]:
            self.scrivi(f"  +{pos:#x} {corto(nome)}" + (f"  [{', '.join(nomi)}]" if nomi else ""))
        for v in f.bivi:
            self.scrivi(f"  +{v[0]:#x} restituisce solo 0 se {v[1]}")
        for pos, testo in f.finali:
            self.scrivi(f"  +{pos:#x} restituisce: {testo}")
        self.scrivi("  confronti:")
        for t in sorted(f.ingressi):
            st, (b, seg) = f.ingressi[t].copia(), f.blocchi[t]
            for i in b:
                if i.id in (X.X86_INS_CMP, X.X86_INS_TEST):
                    c = self.an._confronto(i, st)
                    salto = " e +".join(f"{s - f.inizio:#x}" for s in seg) if len(seg) == 2 and i in b[-2:] else ""
                    self.scrivi(f"  +{i.address - f.inizio:#x} {self.dice(c[0])} con {self.dice(c[1])}" +
                                (f": da qui si va a +{salto}" if salto else ""))
                self.an.passo(i, st, f.inizio)
        self.scrivi("  letture da registri o campi lontani:")
        for pos, v in self.letture(f):
            self.scrivi(f"  +{pos:#x} {self.dice(v)}")
        self.scrivi("  letture con indice (tutte, anche nei cicli srotolati):")
        for t in sorted(f.ingressi):
            for i in f.blocchi[t][0]:
                for v in self.an.origini.get(i.address, []):
                    if v[0] == "indice":
                        come = {X.X86_INS_POPCNT: ", contando i bit a 1", X.X86_INS_ADD: ", sommata"}.get(i.id, "")
                        self.scrivi(f"  +{i.address - f.inizio:#x} {self.origine(v)}{come}")
        self.scrivi("  scritture nella pila (valori riconosciuti):")
        for dove, righe in sorted(f.locali.items()):
            for riga in righe:
                if "campo" in riga or "risultato" in riga:
                    self.scrivi(f"  pila {dove:+#x}: {re.sub(r'__Z[0-9A-Za-z_]+', lambda m: corto(m[0]), riga)}")
        self.scrivi("  scritture fuori dalla pila:")
        ignoti = []
        for pos, base, disp, byte, v in scr[:120]:
            self.scrivi(f"  +{pos:#x} [{self.dice(base)}]+{disp:#x} ({byte} byte): {self.dice(v)}{self.quali(f, v, ignoti)}")
        self.scrivi("  valori calcolati, da che cosa dipendono:")
        for a in ignoti:                                              # la lista cresce mentre si scorre
            if len(ignoti) > 150:
                break
            da = [self.origine(x) + self.quali(f, x, ignoti) for x in self.an.origini.get(a, [])]
            self.scrivi(f"  #{a - f.inizio:#x}: {'; '.join(da) or 'niente di riconosciuto'}")

    def letture(self, f):
        """Le letture da un campo oltre 0x1000 di un oggetto: di solito registri della scheda."""
        out = []
        for t in sorted(f.ingressi):
            st = f.ingressi[t].copia()
            for i in f.blocchi[t][0]:
                for op in i.operands:
                    if op.type == X.X86_OP_MEM and i.id != X.X86_INS_LEA:
                        v = self.an._valore(i, op, st)
                        if v and v[0] == "campo" and v[2] >= 0x1000 and (op is not i.operands[0] or
                                                                          i.id not in self.an.MOSSE):
                            out.append((i.address - f.inizio, v))
                self.an.passo(i, st, f.inizio)
        return out

    def origine(self, v):
        if v[0] != "indice":
            return self.dice(v)
        pezzi = [f"pila {x[1]:+#x}" if x and x[0] == "sp" else self.dice(x) for x in v[4:]]
        return f"lettura con indice di {v[2]} byte, passo {v[3]}, a {v[1]:+#x} da " + " e ".join(pezzi)

    def quali(self, f, v, ignoti):
        """« #posizione» dei valori calcolati dentro V, e li mette in coda per spiegarli."""
        out = []

        def scendi(x):
            if isinstance(x, tuple) and x:
                if x[0] == "ignoto":
                    if x[1] not in ignoti:
                        ignoti.append(x[1])
                    if x[1] not in out:
                        out.append(x[1])
                else:
                    for y in x:
                        scendi(y)
        scendi(v)
        return "".join(f" #{a - f.inizio:#x}" for a in out)


def rapporto(kext, misura, campo, segui=(), dettagli=(), scrivi=print):
    for nome, dati in kext:
        r = Ricerca(nome, dati, scrivi)
        if not segui and not dettagli:
            for a in dict.fromkeys(r.tabelle(misura)):
                r.funzione(a, "   comando")
            r.segui(r.riempiono(misura, campo))
            r.nomi()
        r.segui(segui)
        for d in dettagli:
            for a, (f, _) in r.tutte.items():
                if d in (f.nome, corto(f.nome)):
                    r.funzione(a, "5. dettaglio di")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kext", action="append", required=True)
    intero = lambda s: int(s, 0)  # noqa: E731
    ap.add_argument("--misura", type=intero, default=0x5C)
    ap.add_argument("--campo", type=intero, default=0x14)
    ap.add_argument("--segui", type=intero, action="append", default=[])
    ap.add_argument("--dettaglio", action="append", default=[], help="Classe::metodo di cui elencare tutto")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    print("== Kernel, chi scrive il campo (solo nomi e numeri)")
    rapporto([(Path(k).name, Path(k).read_bytes()) for k in a.kext], a.misura, a.campo, a.segui, a.dettaglio)


if __name__ == "__main__":
    main()
