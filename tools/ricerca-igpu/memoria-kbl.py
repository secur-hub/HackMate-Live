#!/usr/bin/env python3
"""Meno memoria riservata per la piattaforma 0x59160000 nel driver dello schermo KBL di Tahoe.

    memoria-kbl.py DRIVER [--stolen 19] [--fbmem 9] [--guarda]

DRIVER è l'eseguibile di AppleIntelKBLGraphicsFramebuffer (x86_64). La piattaforma 0x59160000 vuole 34 MB di «stolen»
più 1 per il cursore, ma molti Dell ne riservano 32 e non lo lasciano cambiare: il driver andrebbe oltre. I valori
predefiniti sono quelli di WhateverGreen e di Dortania per questi PC (stolenmem 19 MB, fbmem 9 MB): 29 in tutto.

La tabella delle piattaforme non è già pronta nel file: la riempie il codice quando il driver si carica. Qui quel
codice si segue senza eseguirlo, tenendo per ogni byte della tabella il posto del file da cui viene. Poi:
  - la voce si riconosce da tutti i suoi numeri; se manca, è doppia o è diversa ci si ferma senza scrivere;
  - un numero usato anche da altre voci della tabella si cambia lo stesso (di piattaforme se ne usa una sola) e lo si
    dice; se serve anche ad altro no;
  - se «fbmem» non si può cambiare resta 0, e lo si dice; se non si può cambiare «stolen» ci si ferma;
  - alla fine si rifà il conto sul file corretto: deve essere cambiato solo quello che si voleva.
Scrive solo nomi e numeri. --guarda: fa tutto tranne scrivere il file.
"""
import argparse
import struct
import sys

import capstone
from capstone import x86 as X

MiB = 1 << 20
PIATTAFORMA = 0x59160000
VECCHIA = {"stolen": 34 * MiB, "fbmem": 0}
CAMPI = {"stolen": 0x14, "fbmem": 0x18}
CURSORE = 1                                  # MB, oltre a stolen e fbmem
# le altre piattaforme dei driver KBL (parte alta): servono solo a riconoscere le voci vicine
FAMIGLIE = {0x5902, 0x5906, 0x590B, 0x5912, 0x5913, 0x5915, 0x5916, 0x5917, 0x5918, 0x591B, 0x591C, 0x591D, 0x591E,
            0x5921, 0x5923, 0x5926, 0x5927, 0x87C0}


class Errore(Exception):
    pass


def uleb(d, p):
    v = s = 0
    while True:
        b = d[p]
        p += 1
        v |= (b & 0x7F) << s
        s += 7
        if not b & 0x80:
            return v, p


class Driver:
    """Il minimo di un Mach-O x86_64 a 64 bit: sezioni e inizio delle funzioni."""

    def __init__(self, d):
        self.d = d
        if len(d) < 32 or struct.unpack_from("<II", d) != (0xFEEDFACF, 0x01000007):
            raise Errore("non è un eseguibile Mach-O x86_64")
        self.sezioni, inizi, base = [], set(), None            # sezioni: (indirizzo, misura, posto nel file, codice?)
        p = 32
        for _ in range(struct.unpack_from("<I", d, 16)[0]):
            cmd, size = struct.unpack_from("<II", d, p)
            if cmd == 0x19:
                nome = d[p + 8:p + 24].rstrip(b"\0")
                va, _, fo, fs = struct.unpack_from("<4Q", d, p + 24)
                if base is None and (nome == b"__TEXT" or fo == 0 and fs):
                    base = va
                for k in range(struct.unpack_from("<I", d, p + 64)[0]):
                    s = p + 72 + k * 80
                    a, n = struct.unpack_from("<QQ", d, s + 32)
                    f, _, _, _, fl = struct.unpack_from("<5I", d, s + 48)
                    vuota = fl & 0xFF in (1, 0xC, 0x12)          # zerofill
                    self.sezioni.append((a, n, None if vuota else f, bool(fl & 0x80000400)))
            elif cmd == 0x26:                                    # LC_FUNCTION_STARTS
                q, n = struct.unpack_from("<II", d, p + 8)
                fine, a = q + n, 0
                while q < fine:
                    v, q = uleb(d, q)
                    if not v:
                        break
                    a += v
                    inizi.add(("rel", a))
            elif cmd == 0x2:
                so, n, _, _ = struct.unpack_from("<4I", d, p + 8)
                for k in range(n):
                    _, t, _, _, v = struct.unpack_from("<IBBHQ", d, so + k * 16)
                    if not t & 0xE0 and t & 0x0E == 0x0E:
                        inizi.add(("ass", v))
            p += size
        self.codice = [s for s in self.sezioni if s[3] and s[2] is not None]
        if not self.codice:
            raise Errore("nessuna sezione di codice")
        self.inizi = sorted({v + (base or 0) if t == "rel" else v for t, v in inizi} | {s[0] for s in self.codice})

    def posto(self, a):
        """(posto nel file, c'è?) di un indirizzo; posto None = memoria a zero"""
        for va, n, f, _ in self.sezioni:
            if va <= a < va + n:
                return (None if f is None else f + a - va), True
        return None, False

    def byte(self, a):
        f, c = self.posto(a)
        return (None if not c else (0, None) if f is None else (self.d[f], f))


NIENTE = (None, None)                                            # byte sconosciuto
MOSSE = {getattr(X, "X86_INS_" + n) for n in (
    "MOV MOVABS MOVAPS MOVUPS MOVAPD MOVUPD MOVDQA MOVDQU MOVQ MOVD MOVSS MOVSD VMOVAPS VMOVUPS VMOVAPD VMOVUPD "
    "VMOVDQA VMOVDQU VMOVQ VMOVD VMOVSS VMOVSD").split()}
AZZERA = {getattr(X, "X86_INS_" + n) for n in "XOR SUB XORPS XORPD PXOR VXORPS VXORPD VPXOR".split()}
SALVATI = {"rbx", "rbp", "r12", "r13", "r14", "r15", "rsp"}


def famiglia(nome):
    """(registro intero, primo byte, misura)"""
    if nome[1:].startswith("mm") or nome.startswith(("xmm", "ymm")):
        return "v" + nome[3:], 0, 16 if nome[0] == "x" else 32
    if nome.startswith("r") and nome[1:2].isdigit():
        n = nome.rstrip("dwb")
        return n, 0, {"": 8, "d": 4, "w": 2, "b": 1}[nome[len(n):]]
    for r in ("ax", "bx", "cx", "dx"):
        if nome in ("r" + r, "e" + r, r):
            return "r" + r, 0, {"r": 8, "e": 4}.get(nome[0] if len(nome) == 3 else "", 2)
        if nome in (r[0] + "l", r[0] + "h"):
            return "r" + r, int(nome[1] == "h"), 1
    for r in ("si", "di", "bp", "sp"):
        if nome in ("r" + r, "e" + r, r, r + "l"):
            return "r" + r, 0, 8 if nome[0] == "r" else 4 if nome[0] == "e" else 1 if nome.endswith("l") else 2
    return None


class Funzione:
    """Segue una funzione dall'inizio alla fine: che cosa scrive in memoria a indirizzi fissi, e da dove viene."""

    def __init__(self, drv, inizio, fine):
        self.drv, self.inizio = drv, inizio
        self.reg, self.mem, self.usi, self.altri, self.letture = {}, {}, {}, set(), set()
        self.salti = 0
        f, _ = drv.posto(inizio)
        md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
        md.detail = True
        ins = list(md.disasm(drv.d[f:f + fine - inizio], inizio))
        arrivi = {i.operands[0].imm for i in ins if (i.group(X.X86_GRP_JUMP) and i.operands
                                                     and i.operands[0].type == X.X86_OP_IMM)}
        for i in ins:
            if i.address in arrivi:
                self.reg.clear()
            self.passo(i, f + i.address - inizio)

    # -- registri e memoria, byte per byte: (valore, posto nel file) --
    def leggi_reg(self, nome):
        t = famiglia(nome)
        if not t:
            return None
        r, p, n = t
        return self.reg.get(r, [NIENTE] * 32)[p:p + n]

    def scrivi_reg(self, nome, bs, zero=False):
        t = famiglia(nome)
        if not t:
            return
        r, p, n = t
        v = list(self.reg.get(r, [NIENTE] * 32))
        v[p:p + n] = (list(bs) + [(0, None)] * n)[:n]
        if zero or n == 4 and r[0] == "r":                       # a 32 bit la parte alta va a zero
            v[p + n:] = [(0, None)] * (32 - p - n)
        self.reg[r] = v

    def indirizzo(self, i, op):
        m = op.mem
        if m.segment or m.index:
            return None
        if m.base == X.X86_REG_RIP:
            return i.address + i.size + m.disp
        if not m.base:
            return m.disp & 0xFFFFFFFFFFFFFFFF
        b = self.leggi_reg(i.reg_name(m.base))
        if not b or len(b) != 8 or any(x[0] is None for x in b):
            return None
        return (int.from_bytes(bytes(x[0] for x in b), "little") + m.disp) & 0xFFFFFFFFFFFFFFFF

    def leggi_mem(self, a, n, i=None, dove=None):
        bs = []
        for k in range(n):
            if a + k in self.mem:
                bs.append(self.mem[a + k])
            else:
                bs.append(self.drv.byte(a + k) or NIENTE)
        if i is not None and i.disp_size == 4:
            self.letture.add(dove + i.disp_offset)
        return bs

    def scrivi_mem(self, a, bs):
        for k, b in enumerate(bs):
            self.mem[a + k] = b
            if b[1] is not None:
                self.usi.setdefault(b[1], set()).add(a + k)

    def valore(self, i, op, n, dove):
        if op.type == X.X86_OP_IMM:
            q, m = dove + i.imm_offset, i.imm_size
            v = (op.imm & ((1 << 8 * n) - 1)).to_bytes(n, "little")
            return [(v[k], q + k if k < m else None) for k in range(n)]
        if op.type == X.X86_OP_REG:
            return self.leggi_reg(i.reg_name(op.reg)) or [NIENTE] * n
        a = self.indirizzo(i, op)
        return [NIENTE] * n if a is None else self.leggi_mem(a, op.size, i, dove)

    def passo(self, i, dove):
        ops = i.operands
        if i.group(X.X86_GRP_CALL):
            for r in list(self.reg):
                if r not in SALVATI:
                    del self.reg[r]
            return
        if i.group(X.X86_GRP_JUMP) or i.group(X.X86_GRP_RET):
            self.salti += i.group(X.X86_GRP_JUMP)
            self.reg.clear()
            return
        if i.id in MOSSE and len(ops) == 2:
            a, b = ops
            if a.type == X.X86_OP_REG:
                n = a.size
                vettore = (famiglia(i.reg_name(a.reg)) or "?")[0][0] == "v"
                self.scrivi_reg(i.reg_name(a.reg), self.valore(i, b, n, dove), zero=vettore)
                return
            if a.type == X.X86_OP_MEM:
                bs = self.valore(i, b, a.size, dove)[:a.size]
                p = self.indirizzo(i, a)
                if p is not None:
                    self.scrivi_mem(p, bs)
                return
        if i.id == X.X86_INS_LEA:
            p = self.indirizzo(i, ops[1])
            bs = [NIENTE] * 8 if p is None else [(x, None) for x in p.to_bytes(8, "little")]
            self.scrivi_reg(i.reg_name(ops[0].reg), bs)
            return
        if i.id in AZZERA and len(ops) >= 2 and all(o.type == X.X86_OP_REG for o in ops) and ops[-1].reg == ops[-2].reg:
            self.scrivi_reg(i.reg_name(ops[0].reg), [(0, None)] * 32, zero=True)
            return
        # qualunque altra istruzione: quello che legge «serve anche ad altro», quello che scrive non si sa più
        letti, scritti = i.regs_access()
        for r in letti:
            for b in self.leggi_reg(i.reg_name(r)) or []:
                self.altri.add(b[1])
        for o in ops:
            if o.type != X.X86_OP_MEM:
                continue
            p = self.indirizzo(i, o)
            if p is None or i.id == X.X86_INS_NOP:
                continue
            if o.access & capstone.CS_AC_READ:
                self.altri.update(b[1] for b in self.leggi_mem(p, o.size))
            if o.access & capstone.CS_AC_WRITE:
                self.scrivi_mem(p, [NIENTE] * o.size)
        for r in scritti:
            t = famiglia(i.reg_name(r))
            if t:
                self.reg.pop(t[0], None)

    # -- la tabella --
    def numero(self, a, n=4):
        bs = self.leggi_mem(a, n)
        return None if any(b[0] is None for b in bs) else int.from_bytes(bytes(b[0] for b in bs), "little")

    def e_voce(self, a, stolen=None, fbmem=None):
        """Tutti i numeri della voce 0x59160000: portatile, 3 pipe, 3 uscite, 3 immagini, memoria, 1536 MB di VRAM."""
        s = {VECCHIA["stolen"]} | ({stolen} if stolen is not None else set())
        f = {VECCHIA["fbmem"]} | ({fbmem} if fbmem is not None else set())
        return (self.numero(a, 8) == PIATTAFORMA and self.numero(a + 0x10) == 0x03030301 and self.numero(a + 0x14) in s
                and self.numero(a + 0x18) in f and self.numero(a + 0x1C) == 1536 * MiB)


def cerca(drv, stolen=None, fbmem=None):
    """[(funzione, indirizzo della voce)]"""
    d, segno, trovate = drv.d, struct.pack("<I", PIATTAFORMA), {}
    punti = set()                                                # dove il codice nomina la piattaforma, anche da una costante
    for va, n, f, codice in drv.sezioni:
        p = -1 if f is None else d.find(segno, f, f + n)
        while p >= 0:
            punti |= {p} if codice else riferimenti(drv, p)
            p = d.find(segno, p + 1, f + n)
    funzioni = set()
    for va, n, f, _ in drv.codice:
        for a in (va + p - f for p in punti if f <= p < f + n):
            funzioni.add((max(x for x in drv.inizi if x <= a), min([x for x in drv.inizi if x > a] + [va + n])))
    for k, fine in sorted(funzioni):
        fu = Funzione(drv, k, fine)
        for m, b in fu.mem.items():
            if b[0] == 0 and fu.numero(m) == PIATTAFORMA and fu.e_voce(m, stolen, fbmem):
                if m in trovate:
                    raise Errore("la voce è scritta da due funzioni")
                trovate[m] = fu
    vuota = Funzione.__new__(Funzione)                           # una tabella già pronta nel file
    vuota.drv, vuota.mem, vuota.usi, vuota.altri, vuota.letture, vuota.salti = drv, {}, {}, set(), set(), 0
    vuota.inizio = None
    for va, n, f, codice in drv.sezioni:
        if f is None or codice:
            continue
        p = d.find(segno, f, f + n)
        while p >= 0:
            m = va + p - f
            if m not in trovate and vuota.e_voce(m, stolen, fbmem):
                trovate[m] = vuota
            p = d.find(segno, p + 1, f + n)
    return [(fu, m) for m, fu in trovate.items()]


def riferimenti(drv, posto):
    """Dove, nel codice, si nomina il gruppo di 16 byte che contiene questo posto del file (costanti in comune)."""
    for va, n, f, codice in drv.sezioni:
        if f is not None and f <= posto < f + n:
            a = va + posto - f
            break
    else:
        return set()
    if codice:
        return set()
    a &= ~15
    r = set()
    for va, n, f, _ in drv.codice:
        for p in range(f, f + n - 3):
            t = va + p - f + 4 + struct.unpack_from("<i", drv.d, p)[0]
            if a <= t < a + 16:
                r.add(p)
    return r


def prepara(drv, fu, voce, campo, nuovo):
    """({posto nel file: byte nuovo}, piattaforme che cambiano insieme); Errore se non si può."""
    off = voce + CAMPI[campo]
    prima, dopo = fu.leggi_mem(off, 4), nuovo.to_bytes(4, "little")
    cambi, insieme = {}, set()
    for k in range(4):
        v, q = prima[k]
        if v == dopo[k]:
            continue
        if q is None:
            raise Errore("il numero non è scritto nel file (viene da un registro azzerato o da un conto)")
        if q in fu.altri:
            raise Errore("il numero serve anche a un'altra istruzione")
        if cambi.get(q, dopo[k]) != dopo[k]:
            raise Errore("lo stesso byte del file dovrebbe avere due valori")
        for a in fu.usi.get(q, ()):
            if a == off + k:
                continue
            altra = a - k - CAMPI[campo]
            ident = fu.numero(altra, 8)
            if ident is None or ident >> 16 not in FAMIGLIE or fu.numero(altra + CAMPI[campo]) != VECCHIA[campo]:
                raise Errore("il numero serve anche fuori dalla tabella delle piattaforme")
            insieme.add(ident)
        if fu.inizio is not None and riferimenti(drv, q) - fu.letture:
            raise Errore("la costante è usata anche da altro codice")
        cambi[q] = dopo[k]
    return cambi, insieme


def correggi(dati, stolen, fbmem, scrivi=print):
    """I byte del driver corretto. stolen e fbmem in MB."""
    if not (0 < stolen <= 34 and 0 <= fbmem <= 34):
        raise Errore(f"valori non accettati: stolen {stolen}, fbmem {fbmem}")
    nuovi = {"stolen": stolen * MiB, "fbmem": fbmem * MiB}
    drv = Driver(dati)
    voci = cerca(drv, nuovi["stolen"], nuovi["fbmem"])
    if len(voci) != 1:
        raise Errore(f"voce {PIATTAFORMA:#010x} con i numeri attesi trovata {len(voci)} volte invece di una "
                     "(driver diverso da Tahoe 25G342?)")
    fu, voce = voci[0]
    scrivi(f"{PIATTAFORMA:#010x}: voce trovata, scritta " + ("dal codice al caricamento" if fu.inizio is not None
                                                             else "già pronta nel file"))
    if fu.salti:
        scrivi(f"  nota: la funzione che la scrive ha {fu.salti} salti")
    if fu.numero(voce + 0x14) == nuovi["stolen"]:
        raise Errore("«stolen» ha già il valore chiesto: driver già corretto?")
    cambi, fatto = {}, {}
    for campo in ("stolen", "fbmem"):
        prima = fu.numero(voce + CAMPI[campo]) // MiB
        try:
            c, insieme = prepara(drv, fu, voce, campo, nuovi[campo])
            if any(cambi.get(q, v) != v for q, v in c.items()):
                raise Errore("contrasta con l'altra correzione")
        except Errore as e:
            if campo == "stolen":
                raise Errore(f"«stolen» non si può cambiare: {e}") from None
            scrivi(f"  fbmem: RESTA {prima} MB: {e}")
            fatto[campo] = prima
            continue
        cambi.update(c)
        fatto[campo] = nuovi[campo] // MiB
        scrivi(f"  {campo}: da {prima} a {fatto[campo]} MB" + (
            ", insieme a " + ", ".join(f"{x:#010x}" for x in sorted(insieme)) + " (non usate qui)" if insieme else ""))
    out = bytearray(dati)
    for q, v in cambi.items():
        out[q] = v
    out = bytes(out)
    # controprova: rifatto il conto, la voce ha i numeri nuovi e nel resto della tabella cambiano solo gli stessi campi
    d2 = Driver(out)
    voci2 = [(f2, v2) for f2, v2 in cerca(d2, nuovi["stolen"], nuovi["fbmem"]) if v2 == voce]
    if len(voci2) != 1:
        raise Errore("controprova fallita: voce non ritrovata")
    f2 = voci2[0][0]
    if any(f2.numero(voce + CAMPI[c]) != fatto[c] * MiB for c in CAMPI):
        raise Errore("controprova fallita: valori diversi da quelli voluti")
    ammessi = {a for q in cambi for a in fu.usi.get(q, ())}
    diversi = {a for a in fu.mem.keys() | f2.mem.keys() if fu.mem.get(a, NIENTE)[0] != f2.mem.get(a, NIENTE)[0]}
    if diversi - ammessi or len(dati) != len(out):
        raise Errore("controprova fallita: è cambiato anche altro")
    totale = fatto["stolen"] + fatto["fbmem"] + CURSORE
    scrivi(f"  byte cambiati nel file: {len(cambi)}; memoria chiesta in tutto: {totale} MB (prima 35)")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("driver")
    ap.add_argument("--stolen", type=int, default=19, help="MB")
    ap.add_argument("--fbmem", type=int, default=9, help="MB")
    ap.add_argument("--guarda", action="store_true", help="non scrive il file")
    a = ap.parse_args()
    with open(a.driver, "rb") as f:
        dati = f.read()
    try:
        nuovo = correggi(dati, a.stolen, a.fbmem)
    except Errore as e:
        sys.exit(f"memoria-kbl: {e}")
    if not a.guarda:
        with open(a.driver, "wb") as f:
            f.write(nuovo)


if __name__ == "__main__":
    main()
