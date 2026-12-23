"""Cosa fanno, per nomi, le funzioni di una classe di un kext AMD (per la finta Navi 21, tools/simulatore-amd).

  amd-funzioni.py EXT_AMD KEXT FILTRO [FILTRO...]

Per ogni funzione definita nel kext KEXT il cui simbolo contiene uno dei FILTRI (per esempio AmdGpuWrangler), oppure,
con FILTRO «usa:NOME», che usa la stringa NOME, o con «chiama:NOME», che chiama una funzione il cui nome contiene NOME:
  - il nome (leggibile con llvm-cxxfilt, se c'è) e il numero di istruzioni;
  - le funzioni chiamate, per nome, nell'ordine;
  - le chiamate virtuali (call [registro+N]): solo gli spostamenti N nella vtable;
  - le stringhe usate che sembrano nomi di proprietà (lettere, cifre, «_,.-», niente spazi, al massimo 48 caratteri);
  - i numeri confrontati (cmp/test con un valore).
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
    dopo = [f for f in filtri if f.startswith(("usa:", "chiama:"))]
    filtri = [f for f in filtri if f not in dopo]
    scelte = [(a, n) for a, n in simboli if dopo or any(f in n for f in filtri)]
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
        chiamate, virtuali, props, numeri = [], [], [], []
        imm = {}                                        # ultimo valore immediato messo in esi/edx (argomenti 2 e 3)
        for i in ins:
            if i.id == X.X86_INS_MOV and len(i.operands) == 2 and i.operands[1].type == X.X86_OP_IMM and \
                    i.operands[0].type == X.X86_OP_REG and i.operands[0].reg in (X.X86_REG_ESI, X.X86_REG_RSI,
                                                                                 X.X86_REG_EDX, X.X86_REG_RDX):
                imm[i.operands[0].reg in (X.X86_REG_EDX, X.X86_REG_RDX)] = i.operands[1].imm & 0xffffffff
            if i.id == X.X86_INS_XOR and len(i.operands) == 2 and i.operands[0].type == X.X86_OP_REG and \
                    i.operands[1].type == X.X86_OP_REG and i.operands[0].reg == i.operands[1].reg and \
                    i.operands[0].reg in (X.X86_REG_ESI, X.X86_REG_EDX):
                imm[i.operands[0].reg == X.X86_REG_EDX] = 0
            if i.id == X.X86_INS_CALL:
                c = esterni.get(i.address + 1)
                if c is None and i.operands and i.operands[0].type == X.X86_OP_IMM:
                    c = lp.funzione(simboli, i.operands[0].imm)[1]
                if c is None and i.operands and i.operands[0].type == X.X86_OP_MEM and i.operands[0].mem.base != X.X86_REG_RIP:
                    virtuali.append("%#x" % (i.operands[0].mem.disp & 0xffffffff))
                elif c:
                    nome = nomi.get(c, c)
                    if "ConfigRead" in nome or "ConfigWrite" in nome or "Register" in nome:
                        nome += "[%s]" % ",".join("%#x" % imm[k] if k in imm else "?" for k in (False, True))
                    chiamate.append(nome)
                imm = {}
            for op in i.operands:
                if op.type == X.X86_OP_MEM and op.mem.base == X.X86_REG_RIP:
                    t = i.address + i.size + op.mem.disp
                    if t in stringhe:
                        props.append(stringhe[t])
            if i.id in (X.X86_INS_CMP, X.X86_INS_TEST) and any(o.type == X.X86_OP_IMM for o in i.operands):
                v = [o.imm for o in i.operands if o.type == X.X86_OP_IMM][0] & 0xffffffff
                numeri.append("%#x" % v)
        if dopo and not any(f in n for f in filtri) and not any(
                (f.startswith("usa:") and f[4:] in props) or (f.startswith("chiama:") and any(f[7:] in c for c in chiamate))
                for f in dopo):
            continue
        print("-- %s (%d istruzioni)" % (nomi.get(n, n), len(ins)))
        print("   chiamate: %s" % (", ".join(dict.fromkeys(chiamate)) or "nessuna"))
        if virtuali:
            print("   chiamate virtuali (spostamento nella vtable): %s" % " ".join(dict.fromkeys(virtuali)))
        if props:
            print("   nomi di proprietà usati: %s" % ", ".join(dict.fromkeys(props)))
        if numeri:
            print("   numeri confrontati: %s" % " ".join(list(dict.fromkeys(numeri))[:40]))


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
