#!/usr/bin/env python3
"""Metal, fase 2b, analisi a tavolino: perché un metodo del driver Metal Intel ricostruito restituisce «no»?

    metal-analisi.py --dylib FILE [--metodo '-[CLASSE selettore:]' ...] [--profondita 4]

FILE è il driver ricostruito da cache-dylib (metal-taglio.py): Mach-O x86_64 con LC_DYLD_INFO. Il metodo si trova dai
dati Objective-C; poi si segue il suo flusso (capstone) e si scrivono:
  - le funzioni che chiama, per nome, con i selettori Objective-C e i nomi passati (chiavi, preferenze);
  - i «bivi decisivi»: le condizioni in cui un ramo porta solo a restituire 0 e l'altro no, con il valore da cui
    dipendono (il risultato di quale chiamata, quale campo);
  - lo stesso per le funzioni interne chiamate; dal secondo livello, fino a --profondita, solo per quelle il cui
    risultato decide l'esito di chi le chiama.

Il rapporto contiene solo nomi e numeri (posizioni dall'inizio della funzione, costanti confrontate), mai istruzioni
né codice di Apple. Le stringhe che non sono nomi (frasi, messaggi) non si scrivono: solo la lunghezza.
"""
import argparse
import re
import struct
import sys

try:
    import capstone
    from capstone import x86_const as X
except ImportError:
    capstone = X = None

PREDEFINITO = "-[MTLIGAccelDevice initializeDevice:sharedRef:]"
NON_TORNANO = {"___stack_chk_fail", "_abort", "___assert_rtn", "_objc_exception_throw", "__os_crash", "_exit",
               "__Unwind_Resume", "__ZSt9terminatev", "___cxa_throw", "_abort_report_np", "_objc_terminate"}
# restituiscono il loro primo argomento: il risultato è ancora quello di prima
PASSANTI = {"_objc_retain", "_objc_autorelease", "_objc_retainAutorelease", "_objc_autoreleaseReturnValue",
            "_objc_retainAutoreleaseReturnValue", "_objc_retainAutoreleasedReturnValue",
            "_objc_unsafeClaimAutoreleasedReturnValue", "_objc_claimAutoreleasedReturnValue"}
RUMORE = PASSANTI | {"_objc_release", "_objc_storeStrong", "___stack_chk_fail"}
CONSERVATI = ("rbx", "rbp", "r12", "r13", "r14", "r15")
MASSIMO_STATI = 60000
# le chiamate al kernel che riempiono una struttura: (argomento con l'uscita, argomento con la sua lunghezza)
USCITE = {"_IOConnectCallMethod": (8, 9), "_IOConnectCallStructMethod": (4, 5)}
ARGOMENTI = ("rdi", "rsi", "rdx", "rcx", "r8", "r9")


# ---------------------------------------------------------------------------------------------- il file Mach-O
class MachO:
    def __init__(self, dati):
        self.d = dati
        if struct.unpack_from("<I", dati, 0)[0] != 0xFEEDFACF:
            raise ValueError("non è un Mach-O a 64 bit")
        self.segmenti, self.sezioni, self.legami, self.simboli = [], {}, {}, {}
        self.funzioni = []
        info = sym = inizi = None
        off = 32
        for _ in range(struct.unpack_from("<I", dati, 16)[0]):
            cmd, size = struct.unpack_from("<II", dati, off)
            if cmd == 0x19:                                           # LC_SEGMENT_64
                nome = self._nome(off + 8)
                va, vs, fo, fs = struct.unpack_from("<QQQQ", dati, off + 24)
                self.segmenti.append((nome, va, vs, fo, fs))
                for i in range(struct.unpack_from("<I", dati, off + 64)[0]):
                    s = off + 72 + i * 80
                    self.sezioni.setdefault(self._nome(s), []).append(struct.unpack_from("<QQ", dati, s + 32))
            elif cmd in (0x22, 0x80000022):                           # LC_DYLD_INFO(_ONLY)
                info = struct.unpack_from("<10I", dati, off + 8)
            elif cmd == 0x2:                                          # LC_SYMTAB
                sym = struct.unpack_from("<4I", dati, off + 8)
            elif cmd == 0x26:                                         # LC_FUNCTION_STARTS
                inizi = struct.unpack_from("<II", dati, off + 8)
            off += size
        self.base = next(va for nome, va, *_ in self.segmenti if nome == "__TEXT")
        if info:
            for posto, grandezza in (info[2:4], info[4:6], info[6:8]):    # bind, bind deboli, bind pigri
                self._leggi_bind(posto, posto + grandezza)
        if sym:
            self._leggi_simboli(*sym)
        if inizi:
            self._leggi_inizi(*inizi)

    def _nome(self, off):
        return self.d[off:off + 16].split(b"\0")[0].decode("latin1")

    def _uleb(self, i):
        v = sh = 0
        while True:
            b = self.d[i]
            i += 1
            v |= (b & 0x7F) << sh
            sh += 7
            if not b & 0x80:
                return v, i

    def _leggi_bind(self, i, fine):
        nome, ind, passo = "", 0, (1 << 64) - 1
        while i < fine:
            b = self.d[i]
            i += 1
            op, imm = b & 0xF0, b & 0x0F
            if op == 0x20:                                            # ordinale della libreria
                _, i = self._uleb(i)
            elif op == 0x40:
                j = self.d.index(b"\0", i)
                nome, i = self.d[i:j].decode("latin1"), j + 1
            elif op == 0x60:                                          # addendo: qui non serve
                _, i = self._uleb(i)
            elif op == 0x70:
                v, i = self._uleb(i)
                ind = self.segmenti[imm][1] + v
            elif op == 0x80:
                v, i = self._uleb(i)
                ind = (ind + v) & passo
            elif op == 0x90:
                self.legami[ind] = nome
                ind += 8
            elif op == 0xA0:
                self.legami[ind] = nome
                v, i = self._uleb(i)
                ind = (ind + v + 8) & passo
            elif op == 0xB0:
                self.legami[ind] = nome
                ind += imm * 8 + 8
            elif op == 0xC0:
                n, i = self._uleb(i)
                salto, i = self._uleb(i)
                for _ in range(n):
                    self.legami[ind] = nome
                    ind = (ind + salto + 8) & passo

    def _leggi_simboli(self, symoff, nsyms, stroff, strsize):
        for k in range(nsyms):
            strx, tipo, _, _, valore = struct.unpack_from("<IBBHQ", self.d, symoff + k * 16)
            if tipo & 0xE0 or tipo & 0x0E != 0x0E:                    # solo definiti in una sezione, niente stab
                continue
            j = self.d.index(b"\0", stroff + strx)
            nome = self.d[stroff + strx:j].decode("latin1")
            if nome:
                self.simboli.setdefault(valore, nome)

    def _leggi_inizi(self, off, size):
        i, ind = off, self.base
        while i < off + size:
            v, i = self._uleb(i)
            if not v:
                break
            ind += v
            self.funzioni.append(ind)

    def leggi(self, ind, n):
        for _, va, vs, fo, fs in self.segmenti:
            if va <= ind and ind + n <= va + vs:
                pezzo = self.d[fo + ind - va:fo + min(ind - va + n, fs)] if ind - va < fs else b""
                return pezzo + b"\0" * (n - len(pezzo))
        raise LookupError(hex(ind))

    def u64(self, ind):
        return struct.unpack("<Q", self.leggi(ind, 8))[0]

    def stringa(self, ind, massimo=400):
        for _, va, vs, fo, fs in self.segmenti:
            if va <= ind < va + fs:
                p = fo + ind - va
                j = self.d.find(b"\0", p, p + massimo)
                return self.d[p:j].decode("utf-8", "replace") if j >= 0 else None
        return None

    def in_sezione(self, ind, *nomi):
        return any(a <= ind < a + s for n in nomi for a, s in self.sezioni.get(n, ()))


# ---------------------------------------------------------------------------------------------- Objective-C
def metodi_objc(m):
    """({indirizzo: '-[Classe selettore]'}, {posto della posizione: 'Classe.variabile'}) dai dati dell'immagine."""
    out, variabili = {}, {}

    def lista_variabili(ind, classe):
        if not ind:
            return
        passo, n = struct.unpack("<II", m.leggi(ind, 8))
        for i in range(n):
            posto, nome = struct.unpack("<QQ", m.leggi(ind + 8 + i * passo, 16))
            if posto:
                variabili[posto] = f"{classe}.{m.stringa(nome) or '?'}"

    def lista(ind, classe, segno):
        if not ind or ind & 1:
            return
        testa, n = struct.unpack("<II", m.leggi(ind, 8))
        for i in range(n):
            if testa & 0x80000000:                                    # voci relative da 12 byte
                e = ind + 8 + i * 12
                nome, _, imp = struct.unpack("<iii", m.leggi(e, 12))
                sel, imp = m.stringa(m.u64(e + nome)), e + 8 + imp
            else:
                nome, _, imp = struct.unpack("<QQQ", m.leggi(ind + 8 + i * (testa & 0xFFFC), 24))
                sel = m.stringa(nome)
            if sel:
                out.setdefault(imp, f"{segno}[{classe} {sel}]")

    def puntatori(sezione):
        for a, s in m.sezioni.get(sezione, ()):
            for p in range(a, a + s - 7, 8):
                yield m.u64(p)

    for cls in puntatori("__objc_classlist"):
        meta = m.u64(cls)
        for c, segno in ((cls, "-"), (meta, "+")):
            if not c:
                continue
            ro = m.u64(c + 32) & ~7
            classe = m.stringa(m.u64(ro + 24)) or "?"
            lista(m.u64(ro + 32), classe, segno)
            if segno == "-":
                lista_variabili(m.u64(ro + 48), classe)
    for cat in puntatori("__objc_catlist"):
        nome = m.stringa(m.u64(cat)) or "?"
        c = m.u64(cat + 8)
        classe = m.legami.get(cat + 8, "").removeprefix("_OBJC_CLASS_$_") or \
            (m.stringa(m.u64((m.u64(c + 32) & ~7) + 24)) if c else "?")
        for campo, segno in ((16, "-"), (24, "+")):
            lista(m.u64(cat + campo), f"{classe}({nome})", segno)
    return out, variabili


# ---------------------------------------------------------------------------------------------- valori
# Un valore è una tupla: ("k", n) costante; ("arg", nome); ("ret", posizione, nome); ("campo", base, n); ("ivar",
# nome, base); ("ind", indirizzo); ("fn", nome); ("sel", s); ("str", s); ("classe", nome); ("ivoff", nome); ("sp", n)
# indirizzo nella pila; ("bit", v, maschera); ("esito", testo) il risultato di un confronto; ("calc", v) ricavato da
# v; ("ptr", base, n) indirizzo base+n; ("locale", n) variabile della pila di cui non si sa nulla; ("uscita",
# posizione, funzione, dettagli, n, byte) byte +n della struttura riempita dal kernel; ("ignoto", indirizzo) il
# risultato, non capito, dell'istruzione a quell'indirizzo; ("oppure", (v, ...)) uno di questi, secondo la strada
# percorsa. None = non si sa.
NOME = re.compile(r"^[\w.$:+\-/,@%#]{1,120}$")


def pubblica(s):
    return f"«{s}»" if NOME.match(s) else f"(testo di {len(s)} caratteri)"


def descrivi(v, livello=0):
    if v is None or livello > 4:
        return "un valore calcolato"
    t = v[0]
    if t == "k":
        return hex(v[1]) if v[1] > 9 else str(v[1])
    if t == "arg":
        return v[1]
    if t == "ret":
        return f"risultato di {v[2]} (+{v[1]:#x})"
    if t == "campo" and v[1] and v[1][0] == "posto":
        return f"variabile {v[1][1]}+{v[2]:#x}"
    if t == "campo":
        return f"campo +{v[2]:#x} di [{descrivi(v[1], livello + 1)}]"
    if t in ("ivar", "posto"):
        return f"variabile {v[1]}"
    if t in ("sel", "str"):
        return pubblica(v[1])
    if t in ("fn", "classe", "esito"):
        return v[1]
    if t == "uscita":
        return f"byte +{v[4]:#x} (letti {v[5]}) dell'uscita di {v[2]} (+{v[1]:#x}{v[3]})"
    if t == "locale":
        return f"variabile locale {v[1]:+#x}"
    if t == "ptr":
        return f"indirizzo di [{descrivi(v[1], livello + 1)}]+{v[2]:#x}"
    if t == "oppure":
        return " oppure ".join(descrivi(x, livello + 1) for x in v[1])
    if t == "fa":                                                          # formula con un numero (kernel-campo.py)
        return f"({descrivi(v[1])}) {v[2]}"
    if t == "calc":
        return "un valore calcolato da " + " e ".join(descrivi(x, livello + 1) for x in v[1:])
    if t == "bit":
        return f"i bit {v[2]:#x} di {descrivi(v[1], livello + 1)}"
    if t == "sp":
        return "una variabile locale"
    if t == "ind":
        return "un dato del driver"
    return "un valore calcolato"


class Stato:
    __slots__ = ("reg", "pila", "confronto")
    alternative, annidate, misura = 3, False, 900                                    # kernel-campo.py li allarga

    def __init__(self, reg=None, pila=None, confronto=None):
        self.reg, self.pila, self.confronto = dict(reg or {}), dict(pila or {}), confronto

    def copia(self):
        return Stato(self.reg, self.pila, self.confronto)

    def unisci(self, altro):
        """Dopo un incrocio: ciò su cui i due stati concordano, o al massimo tre alternative. Dice se è cambiato."""
        reg, pila = self._insieme(self.reg, altro.reg), self._insieme(self.pila, altro.pila)
        confronto = self.confronto if self.confronto == altro.confronto else None
        cambiato = (reg, pila, confronto) != (self.reg, self.pila, self.confronto)
        self.reg, self.pila, self.confronto = reg, pila, confronto
        return cambiato

    @staticmethod
    def _insieme(uno, due):
        out = {}
        for k in uno.keys() & due.keys():
            a, b = uno[k], due[k]
            if a == b:
                out[k] = a
            elif not isinstance(k, tuple):                            # le aree riempite dal kernel: solo se uguali
                voci = {x for v in (a, b) for x in (v[1] if v[0] == "oppure" else (v,))}
                if len(voci) <= Stato.alternative and (
                        len(repr(voci)) < Stato.misura if Stato.annidate else not any("oppure" in repr(x) for x in voci)):
                    out[k] = ("oppure", tuple(sorted(voci, key=repr)))
        return out

    def area(self, base, disp, byte):
        """Il valore letto a base+disp, se sta in una struttura riempita dal kernel (chiavi ("area", base, inizio))."""
        meglio = None
        for k, v in self.pila.items():
            if isinstance(k, tuple) and k[1] == base and 0 <= disp - k[2] < v[4] \
                    and (meglio is None or k[2] > meglio[0]):
                meglio = (k[2], v)
        return ("uscita", *meglio[1][1:4], disp - meglio[0], byte) if meglio else None

    def costanti(self):
        utili = ("rax", "rsp") + CONSERVATI
        reg = {k: v for k, v in self.reg.items() if k in utili and v[0] in ("k", "sp")}
        return Stato(reg, {k: v for k, v in self.pila.items() if v[0] in ("k", "sp")})

    def chiave_piena(self):
        return self.reg, self.pila, self.confronto

    def chiave(self):
        return (tuple(sorted(self.reg.items())), tuple(sorted(self.pila.items())))   # qui solo costanti


# ---------------------------------------------------------------------------------------------- una funzione
class Analizzatore:
    macho, solo_valori = MachO, False                                   # kernel-campo.py li cambia
    MOSSE = {getattr(X, "X86_INS_" + n) for n in (
        "MOV", "MOVABS", "MOVZX", "MOVSX", "MOVSXD", "MOVUPS", "MOVAPS", "MOVDQU", "MOVDQA", "MOVUPD", "MOVAPD", "MOVQ",
        "MOVD", "MOVSS", "VMOVUPS", "VMOVAPS", "VMOVDQU", "VMOVDQA", "VMOVQ", "VMOVD")} if X else set()

    def __init__(self, dati):
        self.m = self.macho(dati)
        self.metodi, self.variabili = metodi_objc(self.m)
        self.inizi = sorted(set(self.m.funzioni) | set(self.metodi) |
                            {a for a in self.m.simboli if self.m.in_sezione(a, "__text")})
        self.insieme = set(self.inizi)
        self.md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
        self.md.detail = True
        self.famiglia = {}
        for f in ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp"):
            corti = [f + "l"] if f[1] in "ip" else [f[0] + "l", f[0] + "h"]
            for r in ["r" + f, "e" + f, f] + corti:
                self.famiglia[r] = "r" + f
        for n in range(8, 16):
            for s in ("", "d", "w", "b"):
                self.famiglia[f"r{n}{s}"] = f"r{n}"
        for n in range(16):
            self.famiglia[f"xmm{n}"] = self.famiglia[f"ymm{n}"] = f"xmm{n}"

    def nome_di(self, ind):
        if ind in self.metodi:
            return self.metodi[ind]
        if ind in self.m.simboli:
            return self.m.simboli[ind]
        return f"funzione interna {ind - self.m.base:#x}"

    def ponte(self, ind):
        """Il nome importato, se a IND c'è un ponte (salto attraverso un puntatore legato)."""
        try:
            b = self.m.leggi(ind, 12)
        except LookupError:
            return None
        if b[:4] == b"\xf3\x0f\x1e\xfa":                               # endbr64
            ind, b = ind + 4, b[4:]
        if b[:2] == b"\xff\x25":
            return self.m.legami.get(ind + 6 + struct.unpack_from("<i", b, 2)[0])
        return None

    def ponte_objc(self, ind):
        """Il selettore, se a IND c'è un ponte di __objc_stubs (mov rsi, selettore; jmp objc_msgSend)."""
        if self.m.in_sezione(ind, "__objc_stubs"):
            b = self.m.leggi(ind, 7)
            if b[:3] == b"\x48\x8b\x35":
                return self.m.stringa(self.m.u64(ind + 7 + struct.unpack_from("<i", b, 3)[0]))
        return None

    # -- valori ----------------------------------------------------------------------------------
    def _caricato(self, ind):
        """Il valore a 8 byte che sta all'indirizzo fisso IND del driver."""
        m = self.m
        if ind in m.legami:
            n = m.legami[ind]
            for prefisso, tipo in (("_OBJC_CLASS_$_", "classe"), ("_OBJC_IVAR_$_", "ivoff")):
                if n.startswith(prefisso):
                    return (tipo, n.removeprefix(prefisso))
            return ("fn", n)
        if ind in self.variabili:
            return ("ivoff", self.variabili[ind])
        if ind in m.simboli and m.simboli[ind].startswith("_OBJC_IVAR_$_"):
            return ("ivoff", m.simboli[ind].removeprefix("_OBJC_IVAR_$_"))
        try:
            v = m.u64(ind)
        except LookupError:
            return None
        if m.in_sezione(ind, "__objc_selrefs"):
            return ("sel", m.stringa(v) or "?")
        if m.in_sezione(ind, "__objc_classrefs", "__objc_superrefs"):
            try:
                return ("classe", m.stringa(m.u64((m.u64(v + 32) & ~7) + 24)) or "?")
            except LookupError:
                return None
        if m.in_sezione(ind, "__objc_ivar"):
            return ("ivoff", f"+{v & 0xFFFFFFFF:#x}")
        return ("campo", ("ind", ind), 0)

    def _indirizzo(self, ind):
        """Che cosa c'è a un indirizzo fisso preso con lea."""
        m = self.m
        if m.in_sezione(ind, "__cfstring"):
            return ("str", m.stringa(m.u64(ind + 16)) or "?")
        if m.in_sezione(ind, "__cstring", "__objc_methname"):
            s = m.stringa(ind)
            return ("str", s) if s is not None else None
        return ("ind", ind)

    def _base(self, i, op, st):
        """(valore della base, spostamento) di un operando in memoria; base ("ind",) per gli indirizzi fissi."""
        mem = op.mem
        if mem.base == X.X86_REG_RIP and not mem.index:
            return ("ind", i.address + i.size + mem.disp), 0
        if mem.index and mem.base:
            a = st.reg.get(self.famiglia.get(i.reg_name(mem.base)))
            b = st.reg.get(self.famiglia.get(i.reg_name(mem.index)))
            if mem.scale == 1:
                for x, y in ((a, b), (b, a)):                         # oggetto + posizione di una sua variabile
                    if y and y[0] == "ivoff":
                        return ("posto", y[1], x), mem.disp
            return None, 0
        if mem.index or not mem.base:
            return None, 0
        return st.reg.get(self.famiglia.get(i.reg_name(mem.base))), mem.disp

    def _valore(self, i, op, st):
        if op.type == X.X86_OP_IMM:
            return ("k", op.imm & 0xFFFFFFFFFFFFFFFF)
        if op.type == X.X86_OP_REG:
            return st.reg.get(self.famiglia.get(i.reg_name(op.reg)))
        base, disp = self._base(i, op, st)
        if base is None:
            return None
        if base[0] == "ind":
            v = self._caricato(base[1] + disp)
            if op.size == 8 or (v and v[0] == "ivoff"):
                return v
            return ("campo", base, disp)
        if base[0] == "sp":
            n = base[1] + disp
            return st.pila.get(n) or st.area("sp", n, op.size) or ("locale", n)
        if base[0] == "ptr":
            base, disp = base[1], base[2] + disp
        if base[0] == "posto" and disp == 0:
            return st.area(base, 0, op.size) or ("ivar", *base[1:])
        return st.area(base, disp, op.size) or ("campo", base, disp)

    def _scrivi(self, i, op, v, st):
        if op.type == X.X86_OP_REG:
            r = self.famiglia.get(i.reg_name(op.reg))
            if not r:
                return
            if op.size < 4 and not (v and v[0] == "k"):                # scrittura parziale: resta quello che c'è
                v = v if v and v[0] in ("ret", "campo", "ivar", "calc", "bit", "esito", "uscita", "locale") else None
            st.reg[r] = v or ("ignoto", i.address)                    # non si sa che cos'è, ma si riconosce dopo
        elif op.type == X.X86_OP_MEM:
            base, disp = self._base(i, op, st)
            if base and base[0] == "sp" and disp is not None:
                if v is None:
                    st.pila.pop(base[1] + disp, None)
                else:
                    st.pila[base[1] + disp] = v

    def passo(self, i, st, inizio):
        """Applica un'istruzione allo stato."""
        n, ops, reg = i.id, i.operands, st.reg
        confronto = self._confronto(i, st)
        if n in ESITI:
            c = st.confronto
            self._scrivi(i, ops[0], ("esito", spiega(c, ESITI[n][0])) if c and c[0] else None, st)
            return
        self._passo(i, st, inizio, n, ops, reg)
        if n == X.X86_INS_CALL:
            st.confronto = None
        elif X.X86_REG_EFLAGS in i.regs_access()[1]:
            st.confronto = confronto

    def _confronto(self, i, st):
        """(valore a sinistra, valore a destra, registro confrontato con zero) se l'istruzione è un confronto."""
        if i.id not in (X.X86_INS_TEST, X.X86_INS_CMP, X.X86_INS_SUB) or len(i.operands) != 2:
            return None
        a, b = i.operands
        va, vb, zero = self._valore(i, a, st), self._valore(i, b, st), None
        if i.id == X.X86_INS_TEST:
            if a.type == b.type == X.X86_OP_REG and a.reg == b.reg:
                vb, zero = ("k", 0), self.famiglia.get(i.reg_name(a.reg))
            elif vb and vb[0] == "k":
                va, vb = ("bit", va, vb[1]), ("k", 0)
        elif i.id == X.X86_INS_CMP and vb == ("k", 0) and a.type == X.X86_OP_REG:
            zero = self.famiglia.get(i.reg_name(a.reg))
        return va, vb, zero

    def _passo(self, i, st, inizio, n, ops, reg):
        if n in self.MOSSE and len(ops) == 2 and not ops[0].type == ops[1].type == X.X86_OP_MEM:
            self._scrivi(i, ops[0], self._valore(i, ops[1], st), st)
        elif n == X.X86_INS_LEA:
            base, disp = self._base(i, ops[1], st)
            v = None
            if base and disp is not None:
                if base[0] == "ind":
                    v = self._indirizzo(base[1] + disp)
                elif base[0] in ("sp", "k"):
                    v = (base[0], base[1] + disp)
                elif base[0] == "ptr":
                    v = ("ptr", base[1], base[2] + disp)
                else:
                    v = ("ptr", base, disp)
            self._scrivi(i, ops[0], v, st)
        elif n in (X.X86_INS_XOR, X.X86_INS_SUB, X.X86_INS_XORPS, X.X86_INS_PXOR) \
                and ops[0].type == ops[1].type == X.X86_OP_REG \
                and ops[0].reg == ops[1].reg:
            self._scrivi(i, ops[0], ("k", 0), st)
        elif n in (X.X86_INS_ADD, X.X86_INS_SUB):
            a, b = self._valore(i, ops[0], st), self._valore(i, ops[1], st)
            v = None
            if a and b and b[0] == "k" and a[0] in ("sp", "k"):
                k = b[1] - (1 << 64) if b[1] >> 63 else b[1]
                v = (a[0], a[1] + (k if n == X.X86_INS_ADD else -k))
                if a[0] == "k":
                    v = ("k", v[1] & 0xFFFFFFFFFFFFFFFF)
            elif n == X.X86_INS_ADD and a and b and "ivoff" in (a[0], b[0]):
                iv, og = (a, b) if a[0] == "ivoff" else (b, a)
                v = ("ptr", ("posto", iv[1], og), 0)
            elif a and b and b[0] == "k" and ops[0].size == 8 and a[0] not in ("str", "sel", "fn", "calc", "esito"):
                k = (b[1] - (1 << 64) if b[1] >> 63 else b[1]) * (1 if n == X.X86_INS_ADD else -1)
                v = ("ptr", a[1], a[2] + k) if a[0] == "ptr" else ("ptr", a, k)     # indirizzo di un campo
            v = v or self._calcolo(i, st)
            self._scrivi(i, ops[0], v, st)
        elif n == X.X86_INS_PUSH:
            v = self._valore(i, ops[0], st)
            sp = reg.get("rsp")
            if sp and sp[0] == "sp":
                reg["rsp"] = ("sp", sp[1] - 8)
                st.pila.pop(sp[1] - 8, None)
                if v:
                    st.pila[sp[1] - 8] = v
        elif n == X.X86_INS_POP:
            sp = reg.get("rsp")
            v = st.pila.get(sp[1]) if sp and sp[0] == "sp" else None
            self._scrivi(i, ops[0], v, st)
            if sp and sp[0] == "sp":
                reg["rsp"] = ("sp", sp[1] + 8)
        elif n == X.X86_INS_CALL:
            nome, _, _ = self.chiamata(i, st)
            primo = reg.get("rdi")
            self._riempi(i.address - inizio, nome, st)
            for r in ("rax", "rcx", "rdx", "rsi", "rdi", "r8", "r9", "r10", "r11", *(f"xmm{k}" for k in range(16))):
                reg.pop(r, None)
            reg["rax"] = primo if nome in PASSANTI and primo else ("ret", i.address - inizio, nome)
        elif n in (X.X86_INS_CMP, X.X86_INS_TEST, X.X86_INS_NOP):
            pass
        elif n in (X.X86_INS_SHR, X.X86_INS_SAR, X.X86_INS_SHL, X.X86_INS_NOT, X.X86_INS_NEG) and ops:
            v = self._valore(i, ops[0], st)
            self._scrivi(i, ops[0], ("calc", v) if v and v[0] not in ("k", "sp", "calc") else
                         v if v and v[0] == "calc" else None, st)
        elif n == X.X86_INS_AND and ops[1].type == X.X86_OP_IMM:
            v = self._valore(i, ops[0], st)
            if v and v[0] not in ("esito", "calc"):                   # «esito & 1» è ancora l'esito
                v = ("bit", v, ops[1].imm & 0xFFFFFFFF)
            self._scrivi(i, ops[0], v if ops[1].imm else ("k", 0), st)
        else:
            v = self._calcolo(i, st)
            for r in i.regs_access()[1]:
                r = self.famiglia.get(i.reg_name(r))
                if r == "rsp":
                    reg.pop(r, None)
                elif r:
                    reg[r] = v or ("ignoto", i.address)
            if ops and ops[0].type == X.X86_OP_MEM:
                self._scrivi(i, ops[0], None, st)

    def _calcolo(self, i, st):
        """Il risultato di un'istruzione che non si segue in dettaglio: da quali valori dipende."""
        vs = []
        for op in i.operands:
            if op.access & 1:
                v = self._valore(i, op, st)
                if v and v[0] not in ("k", "sp", "ignoto", "locale", "ind", "ptr"):
                    vs += [x for x in (v[1:] if v[0] == "calc" else (v,)) if x not in vs]
        if not vs or len(vs) > 4 or len(repr(vs)) > Stato.misura:
            return None
        return ("calc", *sorted(vs, key=repr))

    @staticmethod
    def argomento(st, n):
        """L'argomento N (da 0) di una chiamata: nei registri, poi nella pila."""
        if n < 6:
            return st.reg.get(ARGOMENTI[n])
        sp = st.reg.get("rsp")
        return st.pila.get(sp[1] + (n - 6) * 8) if sp and sp[0] == "sp" else None

    def _dettagli(self, nome, st):
        """Selettore e lunghezze di una chiamata al kernel, quando sono costanti."""
        if nome not in USCITE:
            return ""
        out = []
        sel, lung = self.argomento(st, 1), self.argomento(st, USCITE[nome][1])
        entra = self.argomento(st, 5 if nome == "_IOConnectCallMethod" else 3)
        for v, parola in ((sel, "selettore"), (entra, "byte in entrata")):
            if v and v[0] == "k":
                out.append(f"{parola} {v[1] & 0xFFFFFFFF:#x}")
        if lung and lung[0] == "sp":
            v = st.pila.get(lung[1])
            if v and v[0] == "k":
                out.append(f"byte in uscita {v[1] & 0xFFFFFFFF:#x}")
        dove = self.argomento(st, USCITE[nome][0])
        if dove and dove != ("k", 0):
            out.append("uscita in " + (f"pila {dove[1]:+#x}" if dove[0] == "sp" else descrivi(dove)))
        return ", " + ", ".join(out) if out else ""

    def _riempi(self, pos, nome, st):
        """Segna la struttura che una chiamata al kernel riempie, e dimentica ciò che c'era prima."""
        if nome not in USCITE:
            return
        dett = self._dettagli(nome, st)
        dove, lung = (self.argomento(st, n) for n in USCITE[nome])
        n = 0x200
        if lung and lung[0] == "sp":
            v = st.pila.pop(lung[1], None)
            if v and v[0] == "k":
                n = v[1] & 0xFFFFFFFF
        if not dove or dove[0] in ("k", "str", "sel", "fn", "classe"):
            return
        base, ini = ("sp", dove[1]) if dove[0] == "sp" else dove[1:] if dove[0] == "ptr" else (dove, 0)
        for k in list(st.pila):
            if (base == "sp" and isinstance(k, int) and ini <= k < ini + n) or \
                    (isinstance(k, tuple) and k[1] == base and k[2] < ini + n and k[2] + st.pila[k][4] > ini):
                del st.pila[k]
        st.pila[("area", base, ini)] = ("area", pos, nome, dett, n)

    def chiamata(self, i, st):
        """(nome, indirizzo se è una funzione del driver, selettore) di una call o di un salto finale."""
        op = i.operands[0]
        reg = st.reg
        if op.type == X.X86_OP_IMM:
            ind = op.imm
            sel = self.ponte_objc(ind)
            if sel:
                return self._messaggio(reg, sel), None, sel
            nome = self.ponte(ind)
            if not nome:
                return self.nome_di(ind), ind, None
        else:
            v = self._valore(i, op, st)
            if v and v[0] == "fn":
                nome = v[1]
            elif v and v[0] == "ind" and v[1] in self.insieme:
                return self.nome_di(v[1]), v[1], None
            elif op.type == X.X86_OP_MEM and op.mem.disp >= 0 and op.mem.base != X.X86_REG_RIP:
                return f"funzione virtuale +{op.mem.disp:#x}", None, None
            else:
                return "funzione per puntatore", None, None
        if nome.startswith("_objc_msgSend"):
            v = reg.get("rdx" if "stret" in nome else "rsi")
            if v and v[0] == "sel":
                return self._messaggio(reg, v[1], "Super" in nome), None, v[1]
            return "messaggio Objective-C con selettore non noto", None, None
        return nome, None, None

    @staticmethod
    def _messaggio(reg, sel, sopra=False):
        ogg = reg.get("rdi")
        chi = "super" if sopra else ogg[1] if ogg and ogg[0] in ("classe", "arg") else "…"
        return f"[{chi} {sel}]"

    # -- flusso ----------------------------------------------------------------------------------
    def funzione(self, inizio, nome):
        """Istruzioni, blocchi e collegamenti, a partire da INIZIO."""
        k = next((x for x in self.inizi if x > inizio), inizio + 0x20000)
        limite = next((va + fs for _, va, _, _, fs in self.m.segmenti if va <= inizio < va + fs), inizio)
        fine = min(k, inizio + 0x20000, limite)
        codice = self.m.leggi(inizio, fine - inizio) if fine > inizio else b""
        istr, da_fare, teste, salti, ignoti = {}, [inizio], {inizio}, {}, 0
        while da_fare:
            a = da_fare.pop()
            while a not in istr and inizio <= a < fine:
                i = next(self.md.disasm(codice[a - inizio:a - inizio + 16], a, 1), None)
                if i is None:
                    break
                istr[a] = i
                seg = a + i.size
                if i.id in (X.X86_INS_RET, X.X86_INS_UD2, X.X86_INS_HLT, X.X86_INS_INT3):
                    salti[a] = []
                    break
                if i.id == X.X86_INS_CALL and i.operands[0].type == X.X86_OP_IMM \
                        and self.ponte(i.operands[0].imm) in NON_TORNANO:
                    salti[a] = []
                    break
                if capstone.CS_GRP_JUMP in i.groups:
                    op = i.operands[0]
                    if op.type == X.X86_OP_IMM:
                        verso = [op.imm] if inizio <= op.imm < fine else []
                    else:
                        verso = self._tabella(istr, a, inizio, fine)
                        ignoti += not verso and not self._salto_finale(i)
                    if i.id != X.X86_INS_JMP:
                        verso = verso + [seg]
                    salti[a] = verso
                    teste.update(verso)
                    da_fare += verso
                    break
                a = seg
        blocchi = {}
        for t in sorted(teste & set(istr)):
            b, a = [], t
            while a in istr:
                b.append(istr[a])
                a2 = a + istr[a].size
                if a in salti or a2 in teste:
                    a = a2
                    break
                a = a2
            u = b[-1].address
            blocchi[t] = (b, salti[u] if u in salti else ([a] if a in istr else []))
        return Funzione(self, inizio, nome, blocchi, ignoti)

    def _salto_finale(self, i):
        op = i.operands[0]
        return op.type == X.X86_OP_MEM and op.mem.base == X.X86_REG_RIP

    def _tabella(self, istr, a, inizio, fine):
        """Le destinazioni di un salto attraverso una tabella di posizioni a 32 bit (switch)."""
        prima = [istr[x] for x in sorted(x for x in istr if a - 80 <= x < a)]
        for i in reversed(prima):
            if i.id == X.X86_INS_LEA and i.operands[1].mem.base == X.X86_REG_RIP:
                t = i.address + i.size + i.operands[1].mem.disp
                verso = []
                for n in range(512):
                    try:
                        d = t + struct.unpack("<i", self.m.leggi(t + 4 * n, 4))[0]
                    except LookupError:
                        break
                    if not inizio <= d < fine:
                        break
                    verso.append(d)
                return sorted(set(verso))
        return []


UGUALE = ("è uguale a", "è diverso da")
CONDIZIONI, ESITI = {}, {}
if X:
    CONDIZIONI = {X.X86_INS_JE: ("è uguale a", "è diverso da"), X.X86_INS_JNE: ("è diverso da", "è uguale a"),
                  X.X86_INS_JB: ("è minore di", "non è minore di"), X.X86_INS_JAE: ("non è minore di", "è minore di"),
                  X.X86_INS_JA: ("è maggiore di", "non è maggiore di"),
                  X.X86_INS_JBE: ("non è maggiore di", "è maggiore di"),
                  X.X86_INS_JL: ("è minore di", "non è minore di"), X.X86_INS_JGE: ("non è minore di", "è minore di"),
                  X.X86_INS_JG: ("è maggiore di", "non è maggiore di"),
                  X.X86_INS_JLE: ("non è maggiore di", "è maggiore di"),
                  X.X86_INS_JS: ("è negativo rispetto a", "non è negativo rispetto a"),
                  X.X86_INS_JNS: ("non è negativo rispetto a", "è negativo rispetto a")}
    ESITI = {getattr(X, "X86_INS_SET" + n): CONDIZIONI[getattr(X, "X86_INS_J" + n)]
             for n in ("E", "NE", "B", "AE", "A", "BE", "L", "GE", "G", "LE", "S", "NS")}


class Funzione:
    def __init__(self, an, inizio, nome, blocchi, ignoti):
        self.an, self.inizio, self.nome, self.blocchi, self.ignoti = an, inizio, nome, blocchi, ignoti
        self.chiamate, self.bivi, self.esiti, self.incompleta = [], [], set(), False
        self.condizioni, self.finali, self.dettagli, self.locali = {}, [], {}, {}
        if blocchi:
            self._valori()
            if not an.solo_valori:
                self._esiti()

    def _iniziale(self):
        st = Stato({"rsp": ("sp", 0)})
        m = re.match(r"^[-+]\[(\S+) (\S+)\]$", self.nome)
        regs = ["rdi", "rsi", "rdx", "rcx", "r8", "r9"]
        if m:
            nomi = ["self", None] + [f"argomento {p}:" for p in m[2].split(":")[:-1]]
        else:
            nomi = [f"argomento {k + 1}" for k in range(6)]
        for r, n in zip(regs, nomi):
            if n:
                st.reg[r] = ("arg", n)
        return st

    def _valori(self):
        """Lo stato all'ingresso di ogni blocco (punto fisso), poi le chiamate con i loro argomenti."""
        self.ingressi = {self.inizio: self._iniziale()}
        coda = [self.inizio]
        if Stato.annidate:
            self._ingressi_in_ordine()
            coda = []
        while coda:
            t = coda.pop()
            st = self.ingressi[t].copia()
            for i in self.blocchi[t][0]:
                self.an.passo(i, st, self.inizio)
            for s in self.blocchi[t][1]:
                if s not in self.blocchi:
                    continue
                if s not in self.ingressi:
                    self.ingressi[s] = st.copia()
                    coda.append(s)
                elif self.ingressi[s].unisci(st):
                    coda.append(s)
        self.riferite = []
        for t in sorted(self.ingressi):
            st = self.ingressi[t].copia()
            for i in self.blocchi[t][0]:
                fuori = i.id == X.X86_INS_JMP and not self.blocchi[t][1] and i is self.blocchi[t][0][-1]
                if i.id == X.X86_INS_CALL or fuori:
                    nome, dentro, _ = self.an.chiamata(i, st)
                    arg = [st.reg.get(r) for r in ("rdi", "rsi", "rdx", "rcx", "r8")]
                    nomi = [pubblica(v[1]) for v in arg if v and v[0] == "str"]
                    self.chiamate.append((i.address - self.inizio, nome, dentro, nomi))
                    d = self.an._dettagli(nome, st)
                    if d:
                        self.dettagli[i.address - self.inizio] = d[2:]
                elif i.id == X.X86_INS_LEA:
                    base, disp = self.an._base(i, i.operands[1], st)
                    if base and base[0] == "ind" and disp == 0:   # blocchi e funzioni passate ad altri
                        a = base[1]
                        if self.an.m.legami.get(a) == "__NSConcreteGlobalBlock":
                            a = self.an.m.u64(a + 16)
                        if a in self.an.insieme:
                            self.riferite.append(a)
                elif i.id == X.X86_INS_MOV and i.operands[0].type == X.X86_OP_MEM:
                    base, disp = self.an._base(i, i.operands[0], st)      # che cosa finisce nelle variabili locali
                    if base and base[0] == "sp":
                        v = self.an._valore(i, i.operands[1], st)
                        testo = f"pila {v[1]:+#x}" if v and v[0] == "sp" else descrivi(v)
                        self.locali.setdefault(base[1] + disp, []).append(f"+{i.address - self.inizio:#x} {testo}")
                self.an.passo(i, st, self.inizio)
            # il valore restituito, visto da ogni blocco che esce o che porta all'uscita comune
            b, seg = self.blocchi[t]
            uscite = [st] if b[-1].id == X.X86_INS_RET else []
            for s in seg:
                if s in self.blocchi and self.blocchi[s][0][-1].id == X.X86_INS_RET \
                        and all(i.id != X.X86_INS_CALL for i in self.blocchi[s][0]):
                    uscite.append(st.copia())
                    for i in self.blocchi[s][0]:
                        self.an.passo(i, uscite[-1], self.inizio)
            for x in uscite:
                v = x.reg.get("rax")
                if v and v[0] not in ("k", "sp", "arg", "locale", "ignoto"):
                    self.finali.append((b[-1].address - self.inizio, descrivi(v)))

    def _ingressi_in_ordine(self, giri=6):
        """Come il punto fisso, ma ogni incrocio si ricalcola da capo dai blocchi che ci arrivano: con molte alternative
        non restano le versioni intermedie. I cicli si fermano dopo GIRI passate (basta per descrivere i valori)."""
        ordine, visti, pila = [], {self.inizio}, [(self.inizio, iter(self.blocchi[self.inizio][1]))]
        while pila:                                                       # visita in profondità, ordine inverso d'uscita
            t, figli = pila[-1]
            s = next((x for x in figli if x in self.blocchi and x not in visti), None)
            if s is None:
                ordine.append(t)
                pila.pop()
            else:
                visti.add(s)
                pila.append((s, iter(self.blocchi[s][1])))
        ordine.reverse()
        prima = {}
        for t in ordine:
            for s in self.blocchi[t][1]:
                prima.setdefault(s, []).append(t)
        uscite = {}
        for _ in range(giri):
            cambiato = False
            for t in ordine:
                arrivi = [uscite[p] for p in prima.get(t, ()) if p in uscite]
                if t == self.inizio:
                    arrivi.insert(0, self._iniziale())
                st = arrivi[0].copia()
                for a in arrivi[1:]:
                    st.unisci(a)
                if t in uscite and st.chiave_piena() == self.ingressi[t].chiave_piena():
                    continue
                self.ingressi[t], cambiato = st, True
                st = st.copia()
                for i in self.blocchi[t][0]:
                    self.an.passo(i, st, self.inizio)
                uscite[t] = st
            if not cambiato:
                break

    def _condizione(self, t):
        """L'ultimo confronto prima del salto che chiude il blocco (vedi Analizzatore._confronto)."""
        if t not in self.condizioni:
            st = self.ingressi[t].copia()
            for i in self.blocchi[t][0]:
                self.an.passo(i, st, self.inizio)
            self.condizioni[t] = st.confronto
        return self.condizioni[t]

    def _esiti(self):
        """Che cosa si può restituire da ogni ramo: si percorrono i blocchi tenendo le sole costanti."""
        partenza = (self.inizio, self._iniziale().costanti())
        grafo, coda = {}, [partenza]
        chiave = lambda x: (x[0], x[1].chiave())  # noqa: E731
        fine = {}
        while coda:
            nodo = coda.pop()
            k = chiave(nodo)
            if k in grafo:
                continue
            if len(grafo) > MASSIMO_STATI:                            # ciò che non si è visto può dare qualunque esito
                self.incompleta = True
                for n in [nodo] + coda:
                    if chiave(n) not in grafo:
                        grafo[chiave(n)], fine[chiave(n)] = [], "altro"
                break
            t, st = nodo
            b, seg = self.blocchi[t]
            st = st.copia()
            for i in b:
                self.an.passo(i, st, self.inizio)
            grafo[k] = []
            u = b[-1]
            if u.id == X.X86_INS_RET:
                v = st.reg.get("rax")
                fine[k] = v[1] if v and v[0] == "k" else "altro"
            elif u.id == X.X86_INS_JMP and not seg:
                fine[k] = "altro"                                     # finisce in un'altra funzione
            cond = self._condizione(t) if len(seg) == 2 and u.id in (X.X86_INS_JE, X.X86_INS_JNE) else None
            for n, s in enumerate(seg):
                if s not in self.blocchi:
                    continue
                st2 = st.costanti()
                if cond and cond[2] and (n == 0) == (u.id == X.X86_INS_JE):
                    if cond[2] in ("rax",) + CONSERVATI and st.reg.get(cond[2], ("",))[0] != "sp":
                        st2.reg[cond[2]] = ("k", 0)                   # su questo ramo il registro vale zero
                nuovo = (s, st2)
                grafo[k].append((n, chiave(nuovo)))
                coda.append(nuovo)
        # all'indietro: gli esiti raggiungibili da ogni stato
        prec = {}
        for k, vicini in grafo.items():
            for _, v in vicini:
                prec.setdefault(v, []).append(k)
        esiti = {k: set() for k in grafo}
        coda = []
        for k, v in fine.items():
            esiti[k].add(v)
            coda.append(k)
        while coda:
            k = coda.pop()
            for p in prec.get(k, ()):
                if not esiti[k] <= esiti[p]:
                    esiti[p] |= esiti[k]
                    coda.append(p)
        self.esiti = esiti.get(chiave(partenza), set())
        rami = {}
        for k, vicini in grafo.items():
            for n, v in vicini:
                rami.setdefault((k[0], n), set()).update(esiti.get(v, ()))
        for t, (b, seg) in sorted(self.blocchi.items()):
            u = b[-1]
            if len(seg) != 2 or u.id == X.X86_INS_JMP or t not in self.ingressi:
                continue
            si, no = rami.get((t, 0), set()), rami.get((t, 1), set())
            if si == no or not si or not no or 0 not in si | no:
                continue
            if si == {0} or no == {0}:
                ramo = 0 if si == {0} else 1
                self.bivi.append((u.address - self.inizio, self._spiega(t, u, ramo), self._causa(t)))

    def _causa(self, t):
        c = self._condizione(t)
        v = c[0] if c else None
        while v and v[0] in ("campo", "ivar", "bit", "calc"):
            v = v[2] if v[0] == "ivar" else v[1]
        return v[1] if v and v[0] == "ret" else None

    def _spiega(self, t, u, ramo):
        c = self._condizione(t)
        parole = CONDIZIONI.get(u.id)
        return spiega(c, parole[ramo]) if c and parole else "una condizione calcolata"


def spiega(c, parola):
    a, b, _ = c
    if a and a[0] == "bit" and b == ("k", 0) and parola in UGUALE:
        return f"{descrivi(a)} {'mancano' if parola == UGUALE[0] else 'ci sono'}"
    return f"{descrivi(a)} {parola} {descrivi(b)}"


# ---------------------------------------------------------------------------------------------- rapporto
def rapporto(dati, metodi, profondita, scrivi=print):
    an = Analizzatore(dati)
    per_nome = {}
    for ind, nome in an.metodi.items():
        per_nome.setdefault(nome, ind)
        per_nome.setdefault(re.sub(r"\([^)]*\)", "", nome), ind)          # anche i metodi delle categorie
    scrivi(f"  metodi Objective-C: {len(an.metodi)}; funzioni: {len(an.inizi)}; "
           f"legami esterni: {len(set(an.m.legami.values()))}")
    trovati = 0
    for nome in metodi:
        scrivi(f"\n== {nome}")
        ind = per_nome.get(nome)
        if ind is None:
            sel = nome.split(" ")[-1].rstrip("]")
            simili = sorted(n for n in per_nome if n.endswith(f" {sel}]"))[:8]
            scrivi("  non trovato" + (f"; con lo stesso selettore: {', '.join(simili)}" if simili else ""))
            continue
        trovati += 1
        coda, visti = [(ind, nome, 0, True)], {ind}
        while coda:
            a, n, livello, decide = coda.pop(0)
            f = an.funzione(a, n)
            _scrivi_funzione(an, f, livello, scrivi)
            if livello >= profondita:
                continue
            cause = {p for _, _, p in f.bivi}
            interne = [(d, nn, p in cause) for p, nn, d, _ in f.chiamate if d is not None]
            interne += [(d, an.nome_di(d) + " (passata come blocco o funzione)", False) for d in f.riferite]
            if livello:                                                   # più in fondo solo quelle che decidono
                interne = [x for x in interne if x[2]]
            for d, nn, dec in sorted(interne, key=lambda x: not x[2]):    # prima quelle che decidono l'esito
                if d not in visti:
                    visti.add(d)
                    coda.append((d, nn, livello + 1, dec))
    return trovati


def _scrivi_funzione(an, f, livello, scrivi):
    r = "    " * livello
    if livello:
        scrivi(f"\n{r}-- livello {livello}: {f.nome}")
    esiti = ", ".join(sorted("altro" if v == "altro" else hex(v) for v in f.esiti)) or "nessuno trovato"
    scrivi(f"{r}  posizione nel driver {f.inizio - an.m.base:#x}; blocchi {len(f.blocchi)}; valori restituiti: {esiti}")
    for p, testo in f.finali:
        scrivi(f"{r}  +{p:#x} restituisce: {testo}")
    if f.ignoti:
        scrivi(f"{r}  salti non seguiti: {f.ignoti} (l'elenco può essere incompleto)")
    if f.incompleta:
        scrivi(f"{r}  troppi percorsi: i bivi qui sotto sono parziali")
    utili = [c for c in f.chiamate if c[1] not in RUMORE]
    scrivi(f"{r}  chiamate ({len(utili)}):")
    for p, nome, _, nomi in utili:
        scrivi(f"{r}    +{p:#x} {nome}" + (f"  [{', '.join(nomi)}]" if nomi else "") +
               (f"  ({f.dettagli[p]})" if p in f.dettagli else ""))
    scrivi(f"{r}  bivi decisivi ({len(f.bivi)}): restituisce solo 0 se")
    for p, testo, _ in f.bivi:
        scrivi(f"{r}    +{p:#x} {testo}")
    ignote = re.findall(r"variabile locale ([-+]0x[0-9a-f]+)", " ".join(testo for _, testo, _ in f.bivi))
    for n in sorted({int(x, 16) for x in ignote}):
        da = "; ".join(f.locali.get(n, ["niente di riconosciuto"]))
        scrivi(f"{r}    dove la variabile locale {n:+#x} riceve: {da}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dylib", required=True)
    ap.add_argument("--metodo", action="append", default=[], help=f"predefinito: {PREDEFINITO}")
    ap.add_argument("--profondita", type=int, default=4)
    a = ap.parse_args()
    if capstone is None:
        sys.exit("serve il pacchetto Python «capstone»")
    sys.stdout.reconfigure(encoding="utf-8")
    print("== Metal, analisi a tavolino (solo nomi e numeri)")
    with open(a.dylib, "rb") as fh:
        dati = fh.read()
    return 0 if rapporto(dati, a.metodo or [PREDEFINITO], a.profondita) else 1


if __name__ == "__main__":
    sys.exit(main())
