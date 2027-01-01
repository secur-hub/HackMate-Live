"""Cosa fanno, per nomi, le funzioni di una classe di un kext AMD (per la finta Navi 21, tools/simulatore-amd).

  amd-funzioni.py EXT_AMD KEXT FILTRO [FILTRO...]

Per ogni funzione definita nel kext KEXT il cui simbolo contiene uno dei FILTRI (per esempio AmdGpuWrangler), oppure,
con FILTRO «usa:NOME», che usa la stringa NOME, con «chiama:NOME», che chiama una funzione il cui nome contiene NOME, o
con «testo:PAROLA», che usa un messaggio (stringa anche con spazi) che contiene PAROLA:
  - il nome (leggibile con llvm-cxxfilt, se c'è) e il numero di istruzioni;
  - le funzioni chiamate, per nome, nell'ordine;
  - le chiamate virtuali (call [registro+N]): solo gli spostamenti N nella vtable;
  - le stringhe usate che sembrano nomi di proprietà (lettere, cifre, «_,.-», niente spazi, al massimo 48 caratteri);
  - i numeri confrontati (cmp/test con un valore);
  - i messaggi usati (stringhe con spazi, tagliate a 100 caratteri: sono quelli che il driver scrive nel registro);
  - per le chiamate a funzioni di lettura/scrittura/attesa (nome con Read, Write, Reg, Poll, Wait, Smn, Psp, Msg, Send):
    i valori immediati passati come argomenti 2, 3 e 4, cioè di solito i numeri dei registri.
Con FILTRO «nomi:PAROLA» stampa solo i nomi delle funzioni che contengono PAROLA (al massimo 400), senza descriverle.
Nessun codice disassemblato nel rapporto: solo nomi di simboli, nomi di proprietà e numeri.
Serve capstone (pip install capstone).
"""
import os, plistlib, re, shutil, subprocess, sys

import capstone
from capstone import x86_const as X

def carica_loadplugin():
    """amd-loadplugin.py (lettura del Mach-O): il nome con il trattino non si importa con import."""
    import importlib.util
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "amd-loadplugin.py")
    spec = importlib.util.spec_from_file_location("amd_loadplugin", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def leggibili(nomi):
    f = shutil.which("llvm-cxxfilt") or shutil.which("c++filt")
    if not f or not nomi:
        return {n: n for n in nomi}
    r = subprocess.run([f, "-_"] if "llvm" in f else [f], input="\n".join(nomi), capture_output=True, text=True)
    out = r.stdout.splitlines()
    return dict(zip(nomi, out)) if len(out) == len(nomi) else {n: n for n in nomi}


def main(ext, kext, filtri):
    lp = carica_loadplugin()
    path = None
    for dd, dirs, _ in os.walk(ext):
        dirs.sort()
        if os.path.basename(dd) == kext + ".kext":
            info = plistlib.load(open(os.path.join(dd, "Contents/Info.plist"), "rb"))
            path = os.path.join(dd, "Contents/MacOS", info["CFBundleExecutable"])
            break
    if not path:
        sys.exit("kext %s non trovato" % kext)
    d = lp.leggi(path)
    sez, simboli, esterni = lp.macho(d)
    stringhe = {}
    for seg, sect, addr, size, foff, flags in sez:
        if flags & 0xff == 1 or flags & 0x80000400 or seg.endswith("BSS"):
            continue
        for m in re.finditer(rb"(?<![\x20-\x7e])([A-Za-z@][A-Za-z0-9_,.@-]{2,47})\0", d[foff:foff + size]):
            stringhe[addr + m.start(1)] = m.group(1).decode()
    testi = {}                                          # messaggi: stringhe stampabili anche con spazi
    for seg, sect, addr, size, foff, flags in sez:
        if flags & 0xff == 1 or flags & 0x80000400 or seg.endswith("BSS"):
            continue
        for m in re.finditer(rb"(?<![\x20-\x7e])([\x20-\x7e]{4,})\0", d[foff:foff + size]):
            if b" " in m.group(1):
                testi[addr + m.start(1)] = m.group(1).decode()[:100]
    solo_nomi = [f[5:] for f in filtri if f.startswith("nomi:")]
    if solo_nomi:
        tutti = leggibili([n for _, n in simboli])
        for parola in solo_nomi:
            v = [tutti.get(n, n) for _, n in simboli if parola in n or parola in tutti.get(n, n)]
            print("== %s: %d funzioni con «%s» nel nome" % (kext, len(v), parola))
            for n in v[:400]:
                print("   " + n)
        filtri = [f for f in filtri if not f.startswith("nomi:")]
        if not filtri:
            return
    dopo = [f for f in filtri if f.startswith(("usa:", "chiama:", "testo:"))]
    filtri = [f for f in filtri if f not in dopo]
    scelte = [(a, n) for a, n in simboli if dopo or any(f in n for f in filtri)]
    if dopo and all(f.startswith(("usa:", "testo:")) for f in dopo):
        # scelta veloce: solo le funzioni con un «lea reg, [rip+N]» che punta a una delle stringhe cercate
        cercate = {a for a, t in stringhe.items() if any(f.startswith("usa:") and f[4:] == t for f in dopo)}
        cercate |= {a for a, t in testi.items() if any(f.startswith("testo:") and f[6:] in t for f in dopo)}
        trovate = set()
        for seg, sect, addr, size, foff, flags in sez:
            if not flags & 0x80000400:
                continue
            blocco = d[foff:foff + size]
            for m in re.finditer(rb"[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d]", blocco):
                if m.start() + 7 > len(blocco):
                    continue
                t = addr + m.start() + 7 + int.from_bytes(blocco[m.start() + 3:m.start() + 7], "little", signed=True)
                if t in cercate:
                    trovate.add(lp.funzione(simboli, addr + m.start())[0])
        scelte = [(a, n) for a, n in scelte if a in trovate or any(f in n for f in filtri)]
    nomi = leggibili(sorted(set(esterni.values())) + [n for _, n in simboli])
    print("== %s: %d funzioni con %s" % (kext, len(scelte), " o ".join(filtri)))
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    testo = [s for s in sez if s[5] & 0x80000400]
    for a, n in scelte:
        sc = [s for s in testo if s[2] <= a < s[2] + s[3]]
        if not sc:
            continue
        seg, sect, addr, size, foff, flags = sc[0]
        idx = [i for i, (x, _) in enumerate(simboli) if x == a][-1]
        fine = simboli[idx + 1][0] if idx + 1 < len(simboli) else addr + size
        fine = min(fine, addr + size, a + 0x4000)
        ins = list(md.disasm(d[foff + a - addr:foff + fine - addr], a))
        chiamate, virtuali, props, numeri, msg = [], [], [], [], []
        imm = {}                                        # ultimo valore immediato in esi/edx/ecx (argomenti 2, 3 e 4)
        ARG = {X.X86_REG_ESI: 1, X.X86_REG_RSI: 1, X.X86_REG_EDX: 2, X.X86_REG_RDX: 2, X.X86_REG_ECX: 3, X.X86_REG_RCX: 3}
        for i in ins:
            if i.id == X.X86_INS_MOV and len(i.operands) == 2 and i.operands[1].type == X.X86_OP_IMM and \
                    i.operands[0].type == X.X86_OP_REG and i.operands[0].reg in ARG:
                imm[ARG[i.operands[0].reg]] = i.operands[1].imm & 0xffffffff
            if i.id == X.X86_INS_XOR and len(i.operands) == 2 and i.operands[0].type == X.X86_OP_REG and \
                    i.operands[1].type == X.X86_OP_REG and i.operands[0].reg == i.operands[1].reg and \
                    i.operands[0].reg in ARG:
                imm[ARG[i.operands[0].reg]] = 0
            if i.id == X.X86_INS_CALL:
                c = esterni.get(i.address + 1)
                if c is None and i.operands and i.operands[0].type == X.X86_OP_IMM:
                    c = lp.funzione(simboli, i.operands[0].imm)[1]
                if c is None and i.operands and i.operands[0].type == X.X86_OP_MEM and i.operands[0].mem.base != X.X86_REG_RIP:
                    virtuali.append("%#x" % (i.operands[0].mem.disp & 0xffffffff))
                elif c:
                    nome = nomi.get(c, c)
                    if re.search(r"(?i)read|write|reg|poll|wait|smn|psp|msg|send", nome) and imm:
                        nome += "[%s]" % ",".join("%#x" % imm[k] if k in imm else "?" for k in (1, 2, 3))
                    chiamate.append(nome)
                imm = {}
            for op in i.operands:
                if op.type == X.X86_OP_MEM and op.mem.base == X.X86_REG_RIP:
                    t = i.address + i.size + op.mem.disp
                    if t in stringhe:
                        props.append(stringhe[t])
                    elif t in testi:
                        msg.append(testi[t])
            if i.id in (X.X86_INS_CMP, X.X86_INS_TEST) and any(o.type == X.X86_OP_IMM for o in i.operands):
                v = [o.imm for o in i.operands if o.type == X.X86_OP_IMM][0] & 0xffffffff
                numeri.append("%#x" % v)
        if dopo and not any(f in n for f in filtri) and not any(
                (f.startswith("usa:") and f[4:] in props) or (f.startswith("chiama:") and any(f[7:] in c for c in chiamate))
                or (f.startswith("testo:") and any(f[6:] in t for t in msg))
                for f in dopo):
            continue
        print("-- %s (%d istruzioni)" % (nomi.get(n, n), len(ins)))
        print("   chiamate: %s" % (", ".join(dict.fromkeys(chiamate)) or "nessuna"))
        if virtuali:
            print("   chiamate virtuali (spostamento nella vtable): %s" % " ".join(dict.fromkeys(virtuali)))
        if props:
            print("   nomi di proprietà usati: %s" % ", ".join(dict.fromkeys(props)))
        if msg:
            print("   messaggi: %s" % " | ".join(dict.fromkeys(msg)))
        if numeri:
            print("   numeri confrontati: %s" % " ".join(list(dict.fromkeys(numeri))[:40]))


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
