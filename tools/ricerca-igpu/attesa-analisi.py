#!/usr/bin/env python3
"""L'attesa di IOAcceleratorFamily2, letta nella collezione vera (attesa_grafica.py ne cambia il limite).

    attesa-analisi.py XKC XKERNEL        servono capstone e llvm-nm (solo nelle prove)

Dice: quante volte c'è quella forma e in quali driver, quale funzione del kernel si chiama con il limite, chi chiama la
funzione che aspetta, e che cosa succede quando il servizio non si trova: si segue il codice vero dall'istruzione dopo la
chiamata con risposta zero, fino al ritorno. Scrive nomi, numeri e risposte, mai il codice.
"""
import bisect
import plistlib
import struct
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "rootfs-overlay/usr/local/lib/hackmate-live/anathema"))
import attesa_grafica as ag  # noqa: E402
from capstone import CS_ARCH_X86, CS_MODE_64, Cs  # noqa: E402

FAMIGLIE = {n: r for r, nomi in {**{f"r{c}": (f"r{c}", f"e{c}", c, f"{c[0]}l") for c in ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp")},
                                 **{f"r{i}": (f"r{i}", f"r{i}d", f"r{i}w", f"r{i}b") for i in range(8, 16)}}.items() for n in nomi}


def segui(istruzioni, da):
    """Dal punto in cui l'attesa torna con zero (rax = 0) fino al ritorno, seguendo solo i registri di cui si sa il valore.
    Dopo una chiamata rax non si sa: se una scelta dipende da lì ci si ferma. (risposta o None, passi a parole, com'è finita)"""
    noti, uguale, passi, va = {"rax": 0}, None, [], da
    for _ in range(200):
        q = istruzioni.get(va)
        if q is None:
            return None, passi, "si esce dalla funzione senza un ritorno"
        op, dove = q.mnemonic, [o.strip() for o in q.op_str.split(",")]
        va += q.size
        for o in dove:      # leggere o chiamare attraverso il puntatore vuoto fermerebbe il sistema
            if "[" in o and op != "lea" and any(noti.get(FAMIGLIE.get(r)) == 0 for r in o[o.index("[") + 1:o.index("]")].replace("*", " ").split()):
                return None, [*passi, "usa il servizio vuoto come se ci fosse"], "legge dall'indirizzo zero"
        if op == "ret":
            return noti.get("rax"), [*passi, "ritorno"], f"torna con risposta {noti.get('rax')}"
        if op == "call":
            passi.append("chiama una funzione")
            for r in ("rax", "rcx", "rdx", "rsi", "rdi", "r8", "r9", "r10", "r11"):
                noti.pop(r, None)
        elif op == "test" and dove[0] == dove[1]:
            v = noti.get(FAMIGLIE.get(dove[0]))
            uguale = None if v is None else v == 0
            passi.append("controlla " + ("un valore che non si sa" if v is None else f"un valore che è {v}"))
        elif op in ("je", "jne", "jmp"):
            if op != "jmp" and uguale is None:
                return None, passi, "la strada dipende da un valore che non si sa"
            salta = op == "jmp" or uguale == (op == "je")
            passi.append("salta" if salta else "prosegue")
            va = int(dove[0], 0) if salta else va
        elif op == "xor" and dove[0] == dove[1]:
            noti[FAMIGLIE[dove[0]]] = 0
            passi.append("mette zero " + ("nella risposta" if FAMIGLIE[dove[0]] == "rax" else "in un registro"))
        elif dove[0] in FAMIGLIE:       # scrive un registro: si sa il valore solo se è la copia intera di uno noto
            v = noti.get(FAMIGLIE.get(dove[1])) if op == "mov" and len(dove) == 2 and dove[1] in FAMIGLIE and dove[0][0] in "re" else None
            noti.pop(FAMIGLIE[dove[0]], None)
            if v is not None:
                noti[FAMIGLIE[dove[0]]] = v
                passi.append("copia il valore " + str(v) + (" nella risposta" if FAMIGLIE[dove[0]] == "rax" else ""))
    return None, passi, "troppi passi"


xkc = Path(sys.argv[1]).read_bytes()
_, base, blocco, dove, lungo = struct.unpack_from("<5Q", xkc, 0)
elenco = plistlib.loads(xkc[64 + dove:64 + dove + lungo].rstrip(b"\0"))["_PrelinkInfoDictionary"]
driver = sorted((k["_PrelinkExecutableLoadAddr"], k["_PrelinkExecutableSize"], k["CFBundleIdentifier"], k.get("CFBundleVersion", "?"))
                for k in elenco if "_PrelinkExecutableLoadAddr" in k)
simboli = {}
for riga in subprocess.run(["llvm-nm", "--defined-only", sys.argv[2]], capture_output=True, text=True).stdout.splitlines():
    parti = riga.split()
    if len(parti) == 3:
        simboli.setdefault(int(parti[0], 16), parti[2])
print(f"simboli del kernel: {len(simboli)}")


def di(va):
    for a, n, nome, _ in driver:
        if a <= va < a + n:
            return nome
    return "kernel" if va in simboli else "altro"


def nome(va):
    return simboli.get(va, di(va))


a, n, kext, versione = next(d for d in driver if d[2] == ag.KEXT)
print(f"{kext} {versione}: {ag.stato(xkc)}")
for che, ns in (("10 s", ag.APPLE), ("1 ms", ag.NOSTRO)):
    i = xkc.find(ag._istruzioni(ns))
    while i >= 0:
        va = i - 64 + base
        verso = va + 18 + struct.unpack_from("<i", xkc, i + 14)[0]
        print(f"  forma con {che} in {di(va)}: chiama {nome(verso)}")
        i = xkc.find(ag._istruzioni(ns), i + 1)
posto = (ag._posti(xkc)[0] + ag._posti(xkc)[1])[0]
dopo = posto - 64 + base + 18
testo = xkc[64 + a - base:64 + a - base + n]
# le funzioni cominciano con push rbp; mov rbp, rsp
inizi = [a + i for i in range(n - 4) if testo[i:i + 4] == b"\x55\x48\x89\xe5"]
funzione = inizi[bisect.bisect_right(inizi, dopo) - 1]
fine = inizi[bisect.bisect_right(inizi, dopo)]
chiamanti = []
for da, quanto, chi, _ in driver:
    pezzo = xkc[64 + da - base:64 + da - base + quanto]
    i = pezzo.find(b"\xe8")
    while 0 <= i < len(pezzo) - 5:
        if da + i + 5 + struct.unpack_from("<i", pezzo, i + 1)[0] == funzione:
            chiamanti.append((chi, da + i))
        i = pezzo.find(b"\xe8", i + 1)
print(f"  funzione che aspetta: lunga {fine - funzione} byte, chiamata da {len(chiamanti)} posti: {sorted({c for c, _ in chiamanti})}")
cs = Cs(CS_ARCH_X86, CS_MODE_64)


def stringhe(da, quanto):
    """Le parole che una funzione carica: dicono quale permesso o servizio chiede."""
    out = []
    for ins in cs.disasm(xkc[64 + da - base:64 + da - base + quanto], da):
        if ins.mnemonic == "lea" and "rip + " in ins.op_str:
            t = ins.address + ins.size + int(ins.op_str.split("rip + ")[1].rstrip("]"), 0)
            if a <= t < a + n:
                s = xkc[64 + t - base:64 + t - base + 90].split(b"\0")[0]
                if len(s) > 5 and s.isascii() and s.decode().isprintable():
                    out.append(s.decode())
    return out


print(f"  nella funzione che aspetta: {[s for s in stringhe(funzione, fine - funzione) if '.' in s or 'Mobile' in s]}")
for _, da in chiamanti:
    capo = inizi[bisect.bisect_right(inizi, da) - 1]
    print(f"  un chiamante chiede: {[s for s in stringhe(da - min(80, da - capo), 80) if s.startswith('com.apple')]}")


risposta, passo, perche = segui({q.address: q for q in cs.disasm(testo[funzione - a:fine - a], funzione)}, dopo)
print("  i passi con il servizio non trovato: " + "; ".join(passo))
print(f"  servizio non trovato: {perche}")
print("ESITO senza servizio la risposta è zero " + ("SI" if risposta == 0 else "NO"))
for _, da in chiamanti:     # che cosa fa con la risposta chi ha chiamato
    poi = list(cs.disasm(xkc[64 + da + 5 - base:64 + da + 45 - base], da + 5))[:8]
    print("  chi chiama, subito dopo: " + ", ".join(q.mnemonic + (f" ({q.op_str})" if q.mnemonic in ("test", "xor", "cmp") else "") for q in poi))
nuova = ag.corretta(xkc)
diversi = [i for i, (p, q) in enumerate(zip(ag.originale(xkc), nuova)) if p != q]
print(f"ESITO cambia solo il limite {'SI' if posto + 2 <= min(diversi) and max(diversi) < posto + 10 and len(nuova) == len(xkc) else 'NO'} ({len(diversi)} byte)")
print(f"ESITO reversibile {'SI' if ag.originale(nuova) == ag.originale(xkc) else 'NO'}")
