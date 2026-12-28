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
Tre filtri in più (C5, per capire che cosa fa fallire un passo):
  - «flusso:PAROLA»: per le funzioni che contengono PAROLA, gli eventi in ordine: chiamate (con il campo dell'oggetto e,
    se l'oggetto è «this», il metodo della vtable), confronti seguiti da un salto, costanti scritte in un campo, messaggi,
    valore restituito quando è una costante;
  - «vtable:CLASSE» o «vtable:CLASSE:0xN:0xM»: i metodi della classe per posizione nella vtable (tutti o solo quelli);
  - «numero:0xN»: le funzioni che contengono N come valore a 32 bit (ricerca sui byte, può dare falsi positivi).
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


def metodo(d, sez, simboli, esterni, classe, spost):
    """Nome del metodo nella posizione SPOST della vtable di CLASSE (dopo offset e RTTI), None se non si trova."""
    base = [a for a, n in simboli if n == "__ZTV%d%s" % (len(classe), classe)]
    if not base:
        return None
    a = base[0] + 0x10 + spost
    if a in esterni:
        return esterni[a]
    for seg, sect, addr, size, foff, flags in sez:
        if addr <= a and a + 8 <= addr + size and flags & 0xff != 1:
            v = int.from_bytes(d[foff + a - addr:foff + a - addr + 8], "little")
            n = [n for x, n in simboli if x == v] if v else []
            return n[0] if n else None
    return None


def classe_di(simbolo):
    """Classe di un metodo C++ (nome alterato): l'ultima prima del nome del metodo."""
    m = re.match(r"_+ZN[VK]*(\d+)", simbolo)
    if not m:
        return None
    i, n = m.end(), int(m.group(1))
    return simbolo[i:i + n]


def flusso(d, sez, simboli, esterni, nomi, stringhe, testi, lp, ins, simbolo):
    """Eventi di una funzione, in ordine (vedi l'intestazione)."""
    REG = {}
    for g in ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp"):
        for v in ("r" + g, "e" + g, g):
            REG[v] = "r" + g
    for g in "abcd":
        REG[g + "l"] = "r" + g + "x"
    REG["sil"], REG["dil"] = "rsi", "rdi"
    for k in range(8, 16):
        for v in ("", "d", "w", "b"):
            REG["r%d%s" % (k, v)] = "r%d" % k
    a0, vale, attesa, righe = ins[0].address, {"rdi": "this"}, None, []
    cl = classe_di(simbolo)
    def dico(op, i):
        if op.type == X.X86_OP_REG:
            r = REG.get(i.reg_name(op.reg), i.reg_name(op.reg))
            return vale.get(r, "?")
        if op.type == X.X86_OP_IMM:
            return "%#x" % (op.imm & 0xffffffffffffffff)
        if op.mem.base == X.X86_REG_RIP:
            t = i.address + i.size + op.mem.disp
            return repr(stringhe.get(t) or testi.get(t) or "") if t in stringhe or t in testi else "globale"
        b = REG.get(i.reg_name(op.mem.base), "?") if op.mem.base else "?"
        if b in ("rbp", "rsp"):
            return "locale%+#x" % op.mem.disp
        return "(%s%+#x)" % (vale.get(b, "?"), op.mem.disp)
    for i in ins:
        o, ops, off = i.mnemonic, i.operands, i.address - a0
        if i.id == X.X86_INS_CALL:
            c = esterni.get(i.address + 1)
            if c is None and ops[0].type == X.X86_OP_IMM:
                c = lp.funzione(simboli, ops[0].imm)[1]
            if c is None:
                q = dico(ops[0], i)
                c = "virtuale %s" % q
                m = re.fullmatch(r"\(\(this\+0x0\)([+-]0x[0-9a-f]+)\)", q)
                if m and cl:
                    n = metodo(d, sez, simboli, esterni, cl, int(m.group(1), 16))
                    c += " = " + nomi.get(n, n) if n else ""
            else:
                c = nomi.get(c, c)
            arg = " ".join("%s=%s" % (k, vale[r]) for k, r in (("a1", "rdi"), ("a2", "rsi"), ("a3", "rdx"), ("a4", "rcx"))
                           if vale.get(r, "?") != "?")
            righe.append((off, "chiama %s   [%s]" % (c, arg)))
            for r in ("rax", "rcx", "rdx", "rsi", "rdi", "r8", "r9", "r10", "r11"):
                vale.pop(r, None)
            vale["rax"] = "esito+%#x" % off
            attesa = None
            continue
        if i.id in (X.X86_INS_CMP, X.X86_INS_TEST):
            attesa = "%s %s, %s" % (o, dico(ops[0], i), dico(ops[1], i))
            continue
        if o.startswith("j") and ops and ops[0].type == X.X86_OP_IMM:
            if o == "jmp":
                righe.append((off, "va a %+#x" % (ops[0].imm - a0)))
            elif attesa:
                righe.append((off, "se %s (%s) va a %+#x" % (attesa, o, ops[0].imm - a0)))
            else:
                righe.append((off, "se (%s) va a %+#x" % (o, ops[0].imm - a0)))
            continue
        if i.id == X.X86_INS_RET:
            righe.append((off, "fine, restituisce %s" % vale.get("rax", "?")))
            continue
        if len(ops) == 2 and ops[0].type == X.X86_OP_MEM and o.startswith(("mov", "or", "and", "bts")) \
                and ops[0].mem.base not in (X.X86_REG_RBP, X.X86_REG_RSP):
            v = dico(ops[1], i)
            if v != "?":
                righe.append((off, "%s %s in %s" % ("scrive" if o.startswith("mov") else o, v, dico(ops[0], i))))
            continue
        if len(ops) == 2 and ops[0].type == X.X86_OP_REG:
            r = REG.get(i.reg_name(ops[0].reg))
            if r is None:
                continue
            if o == "xor" and ops[1].type == X.X86_OP_REG and ops[0].reg == ops[1].reg:
                vale[r] = "0x0"
            elif o.startswith("mov") or o == "lea":
                v = dico(ops[1], i)
                if o == "lea" and v.startswith("("):
                    v = "&" + v
                vale[r] = v if len(v) < 90 else "?"
                if o == "lea" and v[:1] in "'\"" and len(v) > 2:
                    righe.append((off, "testo %s" % v[:110]))
            elif o in ("shl", "shr", "and", "or", "add") and ops[1].type == X.X86_OP_IMM and len(vale.get(r, "?")) < 60:
                vale[r] = "(%s %s %#x)" % (vale.get(r, "?"), o, ops[1].imm & 0xffffffff)
            else:
                vale.pop(r, None)
    for off, t in righe:
        print("   %+#06x %s" % (off, t))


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
    for f in [f for f in filtri if f.startswith("vtable:")]:
        classe, *sp = f[7:].split(":")
        sp = [int(x, 16) for x in sp] or range(0, 0x2000, 8)
        print("== %s: vtable di %s" % (kext, classe))
        v = [(x, metodo(d, sez, simboli, esterni, classe, x)) for x in sp]
        while v and v[-1][1] is None:
            v.pop()
        if isinstance(sp, range):                       # ci si ferma dove comincia il simbolo successivo
            t = "__ZTV%d%s" % (len(classe), classe)
            b = [a for a, n in simboli if n == t]
            dopo = min([a for a, n in simboli if b and a > b[0]] or [0])
            v = [(x, n) for x, n in v if b and b[0] + 0x10 + x < dopo]
        ll = leggibili([n for _, n in v if n])
        for x, n in v:
            print("   %#x %s" % (x, ll.get(n, n) if n else "-"))
    for f in [f for f in filtri if f.startswith("numero:")]:
        n = int(f[7:], 16).to_bytes(4, "little")
        conta = {}
        for seg, sect, addr, size, foff, flags in sez:
            if flags & 0x80000400 and flags & 0xff != 1:
                for m in re.finditer(re.escape(n), d[foff:foff + size]):
                    x = lp.funzione(simboli, addr + m.start())[1]
                    conta[x] = conta.get(x, 0) + 1
        ll = leggibili(list(conta))
        print("== %s: %d funzioni con il numero %s" % (kext, len(conta), f[7:]))
        for x in list(conta)[:60]:
            print("   %s (%d)" % (ll[x], conta[x]))
    filtri = [f for f in filtri if not f.startswith(("vtable:", "numero:"))]
    if not filtri:
        return
    flussi = [f[7:] for f in filtri if f.startswith("flusso:")]
    filtri = [f[7:] if f.startswith("flusso:") else f for f in filtri]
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
        if ins and any(f in n for f in flussi):
            print("   flusso:")
            flusso(d, sez, simboli, esterni, nomi, stringhe, testi, lp, ins, n)


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
