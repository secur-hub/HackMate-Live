#!/usr/bin/env python3
"""Chi tocca il campo di un oggetto, e con quali lucchetti: secondo passo dopo kext-punto.py. Solo nomi e scostamenti.

    kext-oggetto.py UUID CAMPO CLASSE KEXT [ALTRO_KEXT ...]

Per ogni funzione che nel nome ha CLASSE e tocca CAMPO, e per externalMethod: campi letti e scritti e chiamate, in ordine.
Poi le voci delle tabelle dei metodi virtuali, le misure delle classi, e se il driver chiede al kernel di mettere in fila le
richieste (IOUserClientDefaultLocking).
"""
import importlib.util
import re
import struct
import sys
from pathlib import Path

argomenti, sys.argv = sys.argv[1:], [sys.argv[0], "", "", "", ""]
testo = Path(__file__).with_name("kext-punto.py").read_text(encoding="utf-8").replace("sys.exit(main(*argomenti))", "")
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("punto", None))
m.__file__ = str(Path(__file__).with_name("kext-punto.py"))
exec(compile(testo, "kext-punto.py", "exec"), m.__dict__)
X, an = m.X, m.an


def fatti(k, v, solo=None):
    """Campi (non pila) e chiamate di una funzione, in ordine: [(posto, testo, campo)]."""
    fuori = []
    for i in k.funzione(v)[1]:
        p = i.address - v
        if c := k.chiama(i):
            fuori.append((p, f"chiama {an.corto(c)}", None))
            continue
        for n, o in enumerate(i.operands):
            if o.type != X.X86_OP_MEM or m.reg(i, o.mem.base) in ("rbp", "rsp", "rip", None):
                continue
            modo = "indirizzo di" if i.id == X.X86_INS_LEA else "scrive" if n == 0 and i.id not in (
                X.X86_INS_CMP, X.X86_INS_TEST) else "legge"
            if i.id == X.X86_INS_MOV and len(i.operands) == 2 and i.operands[1].type == X.X86_OP_IMM and modo == "scrive":
                modo = "azzera" if i.operands[1].imm == 0 else modo
            uno = " (in un colpo solo)" if i.prefix[0] == X.X86_PREFIX_LOCK or i.id == X.X86_INS_XCHG else ""
            fuori.append((p, f"{modo} +{o.mem.disp:#x}{uno}", o.mem.disp))
    return fuori


def voce(kk, classe, posto):
    """Chi sta in un posto della tabella dei metodi virtuali di una classe."""
    for k in kk:
        for v, x in k.nomi.items():
            if x == f"__ZTV{len(classe)}{classe}":
                w = v + 16 + posto
                if w in k.esterne:
                    return an.corto(k.esterne[w])
                for _, va, _, fo, fs in k.segmenti:
                    if va <= w < va + fs:
                        return an.corto(k.nomi.get(struct.unpack_from("<Q", k.d, fo + w - va)[0], "senza nome"))
    return "?"


def main(atteso, campo, classe, *kext):
    kk, campo = [m.Kext(p) for p in kext], int(campo, 0)
    if kk[0].uuid != atteso.upper():
        print("impronta diversa: mi fermo")
        return 4
    for k in kk:
        print(f"== {k.nome} {k.uuid}")
        for parola in (b"IOUserClientDefaultLocking", b"IOUserClientDefaultLockingSetProperties",
                       b"IOUserClientDefaultLockingSingleThreadExternalMethod", b"IOUserClientEntitlements"):
            print(f"  «{parola.decode()}» nel driver: {'SI' if parola + bytes(1) in k.d else 'no'}")
        for v in k.va0:
            n = an.corto(k.nomi[v])
            f = None
            if re.search(classe, n) and "MetaClass" in n:
                for i in k.funzione(v)[1]:
                    if i.id == X.X86_INS_MOV and i.operands[0].type == X.X86_OP_REG and i.reg_name(i.operands[0].reg) == "ecx" \
                            and i.operands[1].type == X.X86_OP_IMM:
                        f = i.operands[1].imm
                if f:
                    print(f"  misura scritta in {n}: {f:#x}")
    for k in kk:
        print(f"\n== {k.nome}: funzioni «{classe}» che toccano +{campo:#x}, ed externalMethod")
        for v in k.va0:
            n = an.corto(k.nomi[v])
            if not re.search(classe, n):
                continue
            f = fatti(k, v)
            if any(c == campo for _, _, c in f) or n.endswith("::externalMethod"):
                print(f"  {n}")
                for p, t, c in f[:90]:
                    print(f"    +{p:#x} {t}{'   <<<' if c == campo else ''}")
        print(f"  funzioni «{classe}»:", ", ".join(sorted({an.corto(k.nomi[v]) for v in k.va0 if re.search(classe, k.nomi[v])
                                                        and "MetaClass" not in k.nomi[v]})))
    print("\nIOAccelResource2::releaseKernelData")
    for k in kk:
        for v in k.va0:
            if an.corto(k.nomi[v]) == "IOAccelResource2::releaseKernelData":
                print("\n".join(f"    +{p:#x} {t}" for p, t, _ in fatti(k, v)[:60]))
        chi = sorted({an.corto(k.nomi[v]) for v in k.va0 for i in k.funzione(v)[1] if "releaseKernelData" in (k.chiama(i) or "")})
        print(f"  la chiamano in {k.nome}:", ", ".join(chi) or "nessuno")
    print()
    for c in ("IOAccelResource2", "IGAccelResource", "IOAccelCommandQueue", "IGAccelCommandQueue"):
        print(f"tabella di {c}: +0x20 {voce(kk, c, 0x20)}; +0x28 {voce(kk, c, 0x28)}; +0x178 {voce(kk, c, 0x178)}; "
              f"+0x850 {voce(kk, c, 0x850)}; +0x860 {voce(kk, c, 0x860)}")
    return 0


sys.exit(main(*argomenti))
