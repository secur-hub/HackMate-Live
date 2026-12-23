#!/usr/bin/env python3
"""Metal, crash di WindowServer in QuartzCore (metal=si): dove legge il puntatore nullo la funzione
CA::OGL::prepare_layers_roi, dalla cache delle librerie x86_64 di macOS 27 della copia (quella che usano i programmi
tradotti da m27aot, WindowServer compreso).

    metal-roi.py --hao DIR --cache DIR [--pc-c 0x1122bfaf] [--nella 0x125] [--fino 0x1100]

  --hao    cartella release/host-tools/cache-dylib di hao (dsc.py)
  --cache  cartella con dyld_shared_cache_x86_64 (e le sue parti) di macOS 27
  --pc-c   indirizzo del crash come lo scrive m27aot («pc c+...»: distanza dall'inizio della cache)
  --nella  distanza del crash dall'inizio della funzione («prepare_layers_roi+0x125»)
  --fino   quanti byte della funzione leggere

Rapporto solo testo, a parole: nomi di funzioni esportate, registri, distanze e numeri. Nessun byte e nessuna riga di
codice di Apple. Serve capstone (pip).
"""
import argparse
import importlib.util
import sys
from pathlib import Path

import capstone
from capstone import x86 as X

ARGOMENTI = {"rdi": "1° argomento (Renderer&)", "rsi": "2° argomento (Layer*)", "rdx": "3° argomento (Gstate const&)",
             "rcx": "4° argomento (Layer*)", "r8": "5° argomento", "r9": "6° argomento"}
# registri a 32/16/8 bit -> a 64
GRANDE = {}
for r64, altri in {"rax": "eax ax al ah", "rbx": "ebx bx bl bh", "rcx": "ecx cx cl ch", "rdx": "edx dx dl dh",
                   "rsi": "esi si sil", "rdi": "edi di dil", "rbp": "ebp bp bpl", "rsp": "esp sp spl"}.items():
    for a in altri.split():
        GRANDE[a] = r64
for i in range(8, 16):
    for suf in ("d", "w", "b"):
        GRANDE[f"r{i}{suf}"] = f"r{i}"


def g(nome):
    return GRANDE.get(nome, nome)


def carica_dsc(hao):
    spec = importlib.util.spec_from_file_location("dsc", Path(hao) / "dsc.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hao", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--pc-c", default="0x1122bfaf")
    ap.add_argument("--nella", default="0x125")
    ap.add_argument("--fino", default="0x1100")
    A = ap.parse_args()
    dsc = carica_dsc(A.hao)
    c = dsc.Cache(A.cache, "x86_64")
    principale = min(m[0] for m in c.mappings if m[2] == "dyld_shared_cache_x86_64")
    print(f"== cache x86_64 di macOS 27: {len(c.mappings)} zone, {len(c.image_list)} immagini; inizio "
          f"{principale:#x}, sharedRegionStart {c.base:#x}")
    nella = int(A.nella, 16)
    for base in (principale, c.base):
        pc = principale + int(A.pc_c, 16) if base == principale else c.base + int(A.pc_c, 16)
        img = c.image_at(pc)
        if img is not None and "QuartzCore" in img.path:
            break
    inizio = pc - nella
    if img is None:
        sys.exit(f"  c+{int(A.pc_c, 16):#x} non è in nessuna immagine")
    print(f"  c+{int(A.pc_c, 16):#x} = {pc:#x}, immagine {img.path}")
    # nomi esportati: della stessa immagine (per la funzione) e di tutte quelle chiamate
    nomi = {}

    def esportati(im):
        try:
            for n, (fl, v) in im.exports().items():
                if isinstance(v, int) and not (fl & 0x18):
                    nomi.setdefault(im.address + v, n)
        except Exception as e:  # noqa: BLE001
            print(f"  esportati di {im.path}: {e}")
    esportati(img)
    print(f"  all'inizio della funzione ({inizio:#x}): {nomi.get(inizio, 'nessun nome esportato')}")
    dopo = sorted(a for a in nomi if a > inizio)
    if dopo:
        print(f"  prossimo nome esportato dopo l'inizio: +{dopo[0] - inizio:#x} {nomi[dopo[0]]}")
    fino = int(A.fino, 16)
    if dopo and dopo[0] - inizio < fino:
        fino = dopo[0] - inizio
    codice = c.read(inizio, fino)
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    ins = list(md.disasm(codice, inizio))
    print(f"  istruzioni lette: {len(ins)} ({fino:#x} byte)")
    per_ind = {i.address: k for k, i in enumerate(ins)}
    if pc not in per_ind:
        sys.exit(f"  +{nella:#x} non è l'inizio di un'istruzione: l'indirizzo del crash non corrisponde")

    def nome_di(a):
        if a in nomi:
            return nomi[a]
        im = c.image_at(a)
        if im is None:
            return f"{a:#x} (fuori dalle immagini)"
        if im is not img:
            esportati(im)
            if a in nomi:
                return nomi[a]
        if inizio <= a < inizio + fino:
            return f"+{a - inizio:#x} (stessa funzione)"
        return f"{Path(im.path).name}+{a - im.address:#x}"

    def bersaglio(i):
        op = i.operands[0] if i.operands else None
        if op is not None and op.type == X.X86_OP_IMM:
            return nome_di(op.imm)
        if op is not None and op.type == X.X86_OP_MEM:
            if op.mem.base == X.X86_REG_RIP:
                cella = i.address + i.size + op.mem.disp
                try:
                    dest = c.pointer(cella) if hasattr(c, "pointer") else c.u64(cella)
                    return f"indiretta da [rip] -> {nome_di(dest)}"
                except Exception:  # noqa: BLE001
                    return "indiretta da [rip]"
            return f"indiretta da [{i.reg_name(op.mem.base) if op.mem.base else '-'}+{op.mem.disp:#x}]"
        if op is not None and op.type == X.X86_OP_REG:
            return f"indiretta dal registro {i.reg_name(op.reg)}"
        return "?"

    def mem(i, op):
        b = i.reg_name(op.mem.base) if op.mem.base else ""
        x = i.reg_name(op.mem.index) if op.mem.index else ""
        t = b + (f" + {x}*{op.mem.scale}" if x else "")
        return f"[{t} + {op.mem.disp:#x}]" if op.mem.disp >= 0 else f"[{t} - {-op.mem.disp:#x}]"

    def descrivi(i):
        """a parole: che cosa fa l'istruzione con la memoria e i registri"""
        if i.group(X.X86_GRP_CALL):
            return f"chiamata a {bersaglio(i)}"
        if i.group(X.X86_GRP_JUMP):
            return f"salto ({i.mnemonic}) a {bersaglio(i)}"
        ops = i.operands
        if len(ops) == 2 and ops[1].type == X.X86_OP_MEM and ops[0].type == X.X86_OP_REG:
            if i.mnemonic.startswith("lea"):
                return f"{g(i.reg_name(ops[0].reg))} = indirizzo {mem(i, ops[1])}"
            return f"{g(i.reg_name(ops[0].reg))} = lettura di {ops[1].size} byte da {mem(i, ops[1])}"
        if len(ops) == 2 and ops[0].type == X.X86_OP_MEM:
            return f"scrittura di {ops[0].size} byte in {mem(i, ops[0])}"
        if len(ops) == 2 and ops[0].type == X.X86_OP_REG and ops[1].type == X.X86_OP_REG:
            a, b = g(i.reg_name(ops[0].reg)), g(i.reg_name(ops[1].reg))
            if i.mnemonic.startswith("xor") and a == b:
                return f"{a} = 0"
            if i.mnemonic.startswith("mov"):
                return f"{a} = copia di {b}"
            return f"{a} = {a} ({i.mnemonic}) {b}"
        if len(ops) == 2 and ops[0].type == X.X86_OP_REG and ops[1].type == X.X86_OP_IMM:
            return f"{g(i.reg_name(ops[0].reg))} = numero {ops[1].imm:#x} ({i.mnemonic})"
        return f"altra istruzione ({i.mnemonic})"

    k = per_ind[pc]
    f = ins[k]
    print(f"== l'istruzione del crash (+{nella:#x}): {descrivi(f)}")
    base = None
    for op in f.operands:
        if op.type == X.X86_OP_MEM:
            base = g(f.reg_name(op.mem.base)) if op.mem.base else None
    # salti che arrivano nella funzione: per dire se il pezzo prima del crash è lineare
    arrivi = {}
    for i in ins:
        if i.group(X.X86_GRP_JUMP) and i.operands and i.operands[0].type == X.X86_OP_IMM:
            arrivi.setdefault(i.operands[0].imm, []).append(i.address - inizio)
    # all'indietro: chi ha scritto il registro di base, e poi chi ha scritto quello da cui viene
    da_seguire, passi, j = base, 0, k - 1
    print(f"== da dove viene {base or '?'} (all'indietro, in linea retta)")
    while da_seguire and j >= 0 and passi < 8:
        i = ins[j]
        _, scritti = i.regs_access()
        scritti = {g(i.reg_name(r)) for r in scritti}
        if i.group(X.X86_GRP_CALL):
            scritti |= {"rax", "rcx", "rdx", "rsi", "rdi", "r8", "r9", "r10", "r11"}
        entrate = [o for a in range(i.address + 1, ins[j + 1].address + 1) for o in arrivi.get(a, [])] \
            if j + 1 < len(ins) else []
        if da_seguire in scritti:
            d = descrivi(i)
            print(f"  +{i.address - inizio:#x}: {d}" + (f" [poi salti da {', '.join(f'+{x:#x}' for x in entrate)}]"
                                                      if entrate else ""))
            passi += 1
            nuovo = None
            if " = lettura" in d or " = indirizzo" in d:
                for op in i.operands:
                    if op.type == X.X86_OP_MEM and op.mem.base and op.mem.base != X.X86_REG_RIP:
                        nuovo = g(i.reg_name(op.mem.base))
            elif " = copia di " in d:
                nuovo = d.rsplit(" ", 1)[-1]
            elif d.startswith("chiamata"):
                print(f"    ({da_seguire} è il risultato di questa chiamata)" if da_seguire == "rax" else
                      f"    ({da_seguire} è cambiato dalla chiamata)")
                break
            if not nuovo:
                break
            da_seguire = nuovo
        elif entrate:
            print(f"  +{i.address - inizio + i.size:#x}: arrivano salti da {', '.join(f'+{x:#x}' for x in entrate)} "
                  f"(il valore di {da_seguire} può venire anche da lì)")
        j -= 1
    if j < 0 and da_seguire in ARGOMENTI:
        print(f"  {da_seguire} non cambia dall'ingresso (in linea retta): {ARGOMENTI[da_seguire]}")
    # il contesto: chiamate e confronti con zero nei 0x60 byte prima del crash
    print("== chiamate, confronti e salti condizionati nei 0x80 byte prima del crash")
    for i in ins:
        if pc - 0x80 <= i.address < pc and (i.group(X.X86_GRP_CALL) or i.mnemonic in ("test", "cmp") or
                                            (i.group(X.X86_GRP_JUMP) and i.mnemonic != "jmp")):
            if i.mnemonic in ("test", "cmp"):
                ops = i.operands
                parti = []
                for o in ops:
                    if o.type == X.X86_OP_REG:
                        parti.append(g(i.reg_name(o.reg)))
                    elif o.type == X.X86_OP_IMM:
                        parti.append(f"{o.imm:#x}")
                    elif o.type == X.X86_OP_MEM:
                        parti.append(mem(i, o))
                print(f"  +{i.address - inizio:#x}: confronto ({i.mnemonic}) {', '.join(parti)}")
            else:
                print(f"  +{i.address - inizio:#x}: {descrivi(i)}")
    print("== tutte le chiamate della funzione (destinazione per nome)")
    viste = {}
    for i in ins:
        if i.group(X.X86_GRP_CALL):
            viste.setdefault(bersaglio(i), []).append(i.address - inizio)
    for n, dove in viste.items():
        print(f"  {n}: a " + ", ".join(f"+{x:#x}" for x in dove[:12]) + (" ..." if len(dove) > 12 else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
