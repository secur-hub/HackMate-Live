#!/usr/bin/env python3
"""L'attesa di IOAcceleratorFamily2, letta nella collezione vera (attesa_grafica.py ne cambia il limite).

    attesa-analisi.py XKC XKERNEL        servono capstone, unicorn e llvm-nm (solo nelle prove)

Dice: quante volte c'è quella forma e in quali driver, quale funzione del kernel si chiama con il limite, chi chiama la
funzione che aspetta, e che cosa succede quando il servizio non si trova: il codice vero si esegue dall'istruzione dopo la
chiamata con risposta zero, fino al ritorno, senza eseguire le funzioni esterne. Scrive nomi, numeri e risposte, mai il codice.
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
from unicorn import UC_ARCH_X86, UC_HOOK_MEM_UNMAPPED, UC_MODE_64, Uc  # noqa: E402
from unicorn import x86_const as x  # noqa: E402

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


def esegui(da, fino, rax):
    """Da un punto della funzione al suo ritorno: (rax, chiamate saltate)."""
    passo = []
    uc, chiamate, passi = Uc(UC_ARCH_X86, UC_MODE_64), [], [0]
    mappa = (len(xkc) + 0x4000) & ~0xFFF
    uc.mem_map(base, mappa)
    uc.mem_write(base, xkc[64:])
    pila = 0x7000000000
    uc.mem_map(pila, 0x100000)
    ritorno = 0x6000000000
    uc.mem_map(ritorno, 0x1000)
    rbp = pila + 0x80000
    uc.mem_write(rbp, struct.pack("<QQ", 0, ritorno))
    # i registri salvati e i locali sono zeri; rsp quanto basta sotto rbp, come dopo l'ingresso nella funzione
    spazio = salvati = 0
    for ins in cs.disasm(xkc[64 + funzione - base:64 + da - base], funzione):
        if ins.mnemonic == "push" and ins.address > funzione:
            salvati += 8
        elif ins.mnemonic == "sub" and ins.op_str.startswith("rsp,"):
            spazio = int(ins.op_str.split(",")[1], 0)
    uc.reg_write(x.UC_X86_REG_RBP, rbp)
    uc.reg_write(x.UC_X86_REG_RSP, rbp - salvati - spazio)
    uc.reg_write(x.UC_X86_REG_RAX, rax)
    for r in (x.UC_X86_REG_RBX, x.UC_X86_REG_R12, x.UC_X86_REG_R13, x.UC_X86_REG_R14, x.UC_X86_REG_R15):
        uc.reg_write(r, pila + 0x1000)

    def vuota(uc, _, va, *__):
        uc.mem_map(va & ~0xFFF, 0x2000)
        return True
    uc.hook_add(UC_HOOK_MEM_UNMAPPED, vuota)
    # un'istruzione per volta: una chiamata non si esegue, torna zero e si passa oltre
    va, perche = da, ""
    while va != ritorno and passi[0] < 5000:
        ins = next(cs.disasm(bytes(uc.mem_read(va, 15)), va), None)
        if ins is None:
            perche = f"istruzione non letta a {va - funzione:+#x} dall'inizio della funzione"
            break
        passi[0] += 1
        dopo_di_lei = va + ins.size
        if ins.mnemonic == "call":
            passo.append("chiamata")
            chiamate.append(nome(int(ins.op_str, 0)) if ins.op_str.startswith("0x") else "metodo di un oggetto")
            uc.reg_write(x.UC_X86_REG_RAX, 0)
            va = dopo_di_lei
            continue
        uc.emu_start(va, 0, count=1)
        va = uc.reg_read(x.UC_X86_REG_RIP)
        conosciuti = ins.op_str if ins.mnemonic in ("test", "xor", "cmp") else ""
        passo.append(ins.mnemonic + (f" ({conosciuti})" if conosciuti else "") + ((" (salta)" if va != dopo_di_lei else " (non salta)") if ins.mnemonic.startswith("j") else ""))
    return uc.reg_read(x.UC_X86_REG_RAX), chiamate, passi[0], va == ritorno, passo + ([perche] if perche else [])


risposta, chiamate, passi, tornata, passo = esegui(dopo, fine, 0)
print("  i passi dopo la chiamata, solo i nomi: " + ", ".join(passo[:60]))
intera = list(cs.disasm(xkc[64 + funzione - base:64 + fine - base], funzione))
print("  la funzione, solo i nomi: " + ", ".join(("[qui torna l'attesa] " if q.address == dopo else "") + q.mnemonic for q in intera[:70]))
print(f"  servizio non trovato: torna {'SI' if tornata else 'NO'} dopo {passi} istruzioni, risposta {risposta:#x}, funzioni chiamate {chiamate}")
print("ESITO senza servizio la risposta è zero " + ("SI" if tornata and risposta == 0 else "NO"))
for _, da in chiamanti:     # che cosa fa con la risposta chi ha chiamato
    poi = list(cs.disasm(xkc[64 + da + 5 - base:64 + da + 45 - base], da + 5))[:8]
    print("  chi chiama, subito dopo: " + ", ".join(q.mnemonic + (f" ({q.op_str})" if q.mnemonic in ("test", "xor", "cmp") else "") for q in poi))
nuova = ag.corretta(xkc)
diversi = [i for i, (p, q) in enumerate(zip(ag.originale(xkc), nuova)) if p != q]
print(f"ESITO cambia solo il limite {'SI' if posto + 2 <= min(diversi) and max(diversi) < posto + 10 and len(nuova) == len(xkc) else 'NO'} ({len(diversi)} byte)")
print(f"ESITO reversibile {'SI' if ag.originale(nuova) == ag.originale(xkc) else 'NO'}")
