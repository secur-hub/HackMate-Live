#!/usr/bin/env python3
"""Che cosa c'è nel punto di un kext dove il kernel si è fermato: solo nomi e scostamenti, mai istruzioni. Serve capstone.

    kext-punto.py KEXT UUID SCOSTAMENTO CAMPO [ALTRO_KEXT ...]

KEXT è l'eseguibile dal KDK. Se il suo UUID non è quello scritto nel panic ci si ferma: lo scostamento non varrebbe. Poi:
la funzione, il campo letto, da dove arriva il puntatore vuoto, se prima si controlla, chi chiama la funzione, le funzioni
vicine per nome che prendono lucchetti, e chi scrive il campo da cui il puntatore arriva (anche negli altri kext).
La provenienza si segue all'indietro in ordine di indirizzo: con più strade può sbagliare, e si dice.
"""
import bisect
import importlib.util
import re
import struct
import sys
import uuid
from pathlib import Path

import capstone
from capstone import x86 as X

spec = importlib.util.spec_from_file_location("analisi", Path(__file__).with_name("due-monitor-analisi.py"))
an = importlib.util.module_from_spec(spec)
sys.argv, argomenti = [sys.argv[0]], sys.argv[1:]
spec.loader.exec_module(an)
ARG = {"rdi": "argomento 0 (l'oggetto, se è un metodo)", "rsi": "argomento 1", "rdx": "argomento 2", "rcx": "argomento 3",
       "r8": "argomento 4", "r9": "argomento 5"}
LARGHI = {}
for base, nomi in {**{f"r{c}": (f"r{c}", f"e{c}", c, f"{c[0]}l") for c in ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp")},
                   **{f"r{i}": (f"r{i}", f"r{i}d", f"r{i}w", f"r{i}b") for i in range(8, 16)}}.items():
    LARGHI.update(dict.fromkeys(nomi, base))


class Kext:
    def __init__(self, p):
        self.d = Path(p).read_bytes()
        self.nome = Path(p).name
        self.codice, self.nomi, self.esterne = an.carica(self.d)
        self.va0 = sorted(v for v in self.nomi if any(a <= v < a + m for a, m, _ in self.codice))
        self.md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
        self.md.detail = True
        self.uuid, self.base, self.segmenti, q = None, None, [], 32
        for _ in range(struct.unpack_from("<I", self.d, 16)[0]):
            cmd, size = struct.unpack_from("<II", self.d, q)
            if cmd == 0x1B:
                self.uuid = str(uuid.UUID(bytes=self.d[q + 8:q + 24])).upper()
            elif cmd == 0x19:
                nome = self.d[q + 8:q + 24].rstrip(b"\0").decode()
                va, vs, fo, fs = struct.unpack_from("<4Q", self.d, q + 24)
                self.segmenti.append((nome, va, vs, fo, fs))
                if fs and self.base is None:
                    self.base = va
            q += size

    def funzione(self, va):
        i = bisect.bisect_right(self.va0, va) - 1
        if i < 0:
            return None
        a, m, f = next(s for s in self.codice if s[0] <= self.va0[i] < s[0] + s[1])
        fine = min(self.va0[i + 1] if i + 1 < len(self.va0) else a + m, a + m)
        inizio = self.va0[i]
        return inizio, list(self.md.disasm(self.d[f + inizio - a:f + fine - a], inizio))

    def chiama(self, i):
        if i.id != X.X86_INS_CALL:
            return None
        if i.address + 1 in self.esterne:
            return self.esterne[i.address + 1]
        o = i.operands[0]
        if o.type == X.X86_OP_IMM:
            return self.nomi.get(o.imm, "funzione senza nome")
        if o.type == X.X86_OP_MEM:
            return f"metodo virtuale, tabella +{o.mem.disp:#x}"
        return "indirizzo in un registro"


def reg(i, r):
    return LARGHI.get(i.reg_name(r), i.reg_name(r)) if r else None


def risali(k, ist, n, r, giri=8):
    """Da dove viene il registro r prima dell'istruzione n: elenco di passi a parole e campi attraversati."""
    campi = []
    for _ in range(giri):
        for j in range(n - 1, -1, -1):
            i = ist[j]
            if i.id == X.X86_INS_CALL and r == "rax":
                print(f"    <- risposta di {an.corto(k.chiama(i) or '?')}  (+{i.address - ist[0].address:#x})")
                return campi
            if i.id == X.X86_INS_CALL and r in ("rcx", "rdx", "rsi", "rdi", "r8", "r9", "r10", "r11"):
                print(f"    <- perso dopo la chiamata a {an.corto(k.chiama(i) or '?')}: strada diversa")
                return campi
            if r not in {reg(i, x) for x in i.regs_access()[1]}:
                continue
            if i.id in (X.X86_INS_TEST, X.X86_INS_CMP):
                continue
            o = i.operands
            dove = f"(+{i.address - ist[0].address:#x})"
            if i.id == X.X86_INS_MOV and o[1].type == X.X86_OP_MEM:
                b = reg(i, o[1].mem.base)
                if b in ("rbp", "rsp"):
                    print(f"    <- variabile sulla pila {o[1].mem.disp:+#x} {dove}")
                    return campi
                print(f"    <- campo +{o[1].mem.disp:#x} di quello che sta in {b} {dove}")
                campi.append(o[1].mem.disp)
                r, n = b, j
                break
            if i.id == X.X86_INS_MOV and o[1].type == X.X86_OP_REG:
                r, n = reg(i, o[1].reg), j
                break
            if i.id == X.X86_INS_XOR and o[0].type == o[1].type == X.X86_OP_REG and o[0].reg == o[1].reg:
                print(f"    <- messo a zero dalla funzione stessa {dove}")
                return campi
            print(f"    <- calcolato ({dove})")
            return campi
        else:
            print(f"    <- {ARG.get(r, r + ' all’ingresso')}")
            return campi
    return campi


def main(kext, atteso, scosta, campo, *altri):
    k, scosta, campo = Kext(kext), int(scosta, 0), int(campo, 0)
    print(f"{k.nome}: UUID {k.uuid}, nel panic {atteso.upper()}")
    if k.uuid != atteso.upper():
        print("DIVERSO: lo scostamento non vale, mi fermo")
        return 4
    print("uguale. Segmenti:", ", ".join(f"{n} {va - k.base:#x}+{vs:#x}" for n, va, vs, _, _ in k.segmenti))
    va = k.base + scosta
    inizio, ist = k.funzione(va)
    nome = k.nomi[inizio]
    n = next((j for j, i in enumerate(ist) if i.address == va), None)
    print(f"\npunto +{scosta} = {nome}\n  {an.corto(nome)} +{va - inizio:#x}, lunga {ist[-1].address + ist[-1].size - inizio:#x}")
    if n is None:
        print("  NON è l'inizio di un'istruzione: il conto degli indirizzi non torna, mi fermo")
        return 4
    mem = [o.mem for o in ist[n].operands if o.type == X.X86_OP_MEM]
    if not mem or mem[0].disp != campo:
        print(f"  il campo usato lì non è {campo:#x} ({[hex(m.disp) for m in mem]}): non torna con il panic")
    if not mem:
        return 4
    r = reg(ist[n], mem[0].base)
    scrive = ist[n].operands[0].type == X.X86_OP_MEM and ist[n].id not in (X.X86_INS_CMP, X.X86_INS_TEST, X.X86_INS_CALL)
    print(f"  {'scrive' if scrive else 'legge'} il campo +{mem[0].disp:#x} con il puntatore in {r}; il puntatore viene da:")
    campi = risali(k, ist, n, r)
    controlli = [f"+{i.address - inizio:#x}" for i in ist[:n] if i.id == X.X86_INS_TEST and len(i.operands) == 2
                 and i.operands[0].type == i.operands[1].type == X.X86_OP_REG and reg(i, i.operands[0].reg) == r]
    print("  controlli «è vuoto?» su quel registro prima del punto:", ", ".join(controlli) or "NESSUNO")
    print("  la funzione chiama, in ordine:")
    for j, i in enumerate(ist):
        if c := k.chiama(i):
            print(f"    {'prima' if j < n else 'dopo '} +{i.address - inizio:#x} {an.corto(c)}")
    print("  chiamata per nome da:", ", ".join(sorted({an.corto(k.nomi[v]) for v in k.va0 for i in k.funzione(v)[1]
                                                    if i.id == X.X86_INS_CALL and k.chiama(i) == nome})) or "nessuno")
    tabelle = sorted((v, x) for v, x in k.nomi.items() if x.startswith("__ZTV") or "ethod" in x or "ispatch" in x)
    for q in (m.start() for m in re.finditer(re.escape(struct.pack("<Q", inizio)), k.d)):
        for sn, sva, _, sfo, sfs in k.segmenti:
            if sfo <= q < sfo + sfs:
                w = sva + q - sfo
                t = [x for x in tabelle if x[0] <= w]
                print(f"  il suo indirizzo sta in {sn}, dopo {t[-1][1] if t else '?'} +{w - t[-1][0] if t else 0:#x}")
    if campi:
        for c in dict.fromkeys(x for x in campi if x):
            print(f"\nchi scrive un campo +{c:#x} (di qualunque oggetto con quel posto: i nomi dicono quale):")
            for kk in [k] + [Kext(a) for a in altri]:
                chi = {}
                for v in kk.va0:
                    for i in kk.funzione(v)[1]:
                        if i.id == X.X86_INS_MOV and i.operands[0].type == X.X86_OP_MEM and i.operands[0].size == 8 \
                                and i.operands[0].mem.disp == c and reg(i, i.operands[0].mem.base) not in ("rbp", "rsp", "rip"):
                            chi.setdefault(an.corto(kk.nomi[v]), set()).add("zero" if i.operands[1].type == X.X86_OP_IMM
                                                                              and i.operands[1].imm == 0 else "valore")
                print(f"  {kk.nome}:", "; ".join(f"{a} ({'/'.join(sorted(b))})" for a, b in sorted(chi.items())) or "nessuno")
    return 0


sys.exit(main(*argomenti))
