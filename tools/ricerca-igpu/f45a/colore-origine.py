"""F45a: quando QuartzCore prepara un filtro colore (tipo 0x7b), letto nella cache di dyld (solo testo).

    colore-origine.py DSC_PY CARTELLA_CACHE ARCH IMMAGINE COMANDO [COMANDO...]

È filtro-origine.py di F41b (ramo prova/f41b) con alcuni comandi in più:
  pezzo:DA:A          le istruzioni tra due offset dell'immagine, con i nomi (al massimo 900 righe)
  costante:N          dove l'immagine confronta o scrive la costante N (cmp/mov/test), con funzione e chiamate vicine
  atomi:N:NOME,...    la tabella dei nomi degli atomi di Core Animation (trovata dai NOMI), e i nomi intorno all'indice N
  testi:P1,P2,...     le stringhe dell'immagine che contengono una delle parole (senza distinguere maiuscole)
  riferimenti:TESTO   chi usa una stringa, un selettore o una CFString uguale a TESTO (funzioni f_OFFSET); ~TESTO: che contiene
                      TESTO; riferimenti+:... scrive anche le istruzioni della prima funzione trovata (al massimo 500)
  atomi3:N/N/..:NOME,..  la tabella degli atomi di CA come offset (16 o 32 bit) nel blocco di nomi attaccati che contiene i NOMI
  nomi:N/N/..:NOME,.. i blocchi di nomi attaccati (stringhe separate da zero, come la tabella degli atomi di CA) che
                      contengono i NOMI: indice di ciascun nome e il nome all'indice N (contando da 0)
  salti:TABELLA:QUANTI:PRIMO  una tabella di salti (int32 relativi alla tabella): per ogni valore da PRIMO, dove salta
  ovunque:TESTO       le immagini della cache che hanno la stringa TESTO (esatta)
  esporta:P1,P2,..    i simboli esportati dell'immagine che contengono una delle parole, con l'offset
  metodi:CLASSE,P1,.. i metodi Objective-C della classe (anche della metaclasse) che contengono una delle parole
  IMMAGINE@COMANDO    lo stesso comando su un'altra immagine della cache (per esempio SkyLight o CoreDisplay)
Prima, per i comandi di F41b:

Va oltre filtro-chiamata.py di F41 (ramo prova/f41). Per ogni OFFSET (indirizzo di ritorno meno l'inizio dell'immagine,
in esadecimale) prende la chiamata che sta subito prima e scrive, solo come testo breve:
  - la chiamata e le istruzioni che hanno dato il valore al registro o alla memoria usati (fetta all'indietro, poche righe);
  - le condizioni che portano al blocco della chiamata (salti condizionati e il confronto subito prima), fino a tre livelli;
  - se la chiamata passa per una tabella [registro+spostamento]: le tabelle virtuali (__ZTV) dell'immagine che a quello
    spostamento hanno 0, una funzione astratta o una funzione di CA::OGL;
  - i nomi usati nella funzione: funzioni chiamate, selettori, classi, stringhe, confronti con costanti.
Nessun byte di Apple esce da qui: solo nomi, offset e poche istruzioni.
"""
import bisect
import collections
import importlib.util
import mmap
import re
import struct
import sys
from pathlib import Path

import capstone
from capstone import x86

RIGHE_FETTA = 28
LIVELLI = 3


def carica_dsc(percorso):
    spec = importlib.util.spec_from_file_location("dsc", percorso)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Simboli:
    """Simboli locali (file .symbols) ed esportati, per immagine."""

    def __init__(self, cache, cartella, arch):
        self.cache, self.per_immagine, self.locali = cache, {}, {}
        f = Path(cartella) / f"dyld_shared_cache_{arch}.symbols"
        if not f.is_file():
            print(f"(manca {f.name}: solo i simboli esportati)")
            return
        fh = f.open('rb')
        d = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
        off, size = struct.unpack_from("<QQ", d, 0x48)
        if not off:
            print(f"({f.name} senza simboli locali)")
            return
        info = memoryview(d)[off:off + size]
        nl_off, nl_n, st_off, st_size, en_off, en_n = struct.unpack_from("<6I", info, 0)
        for i in range(en_n):
            dyoff, start, n = struct.unpack_from("<QII", info, en_off + i * 16)
            self.locali[cache.base + dyoff] = (start, n)
            self.locali.setdefault(dyoff, (start, n))
        self.d, self.info, self.nl_off, self.st_off = d, info, nl_off, st_off

    def di(self, img):
        if img.path in self.per_immagine:
            return self.per_immagine[img.path]
        tab = []
        text = next((s for s in img.segments if s.name == "__TEXT"), None)
        base = text.vmaddr if text else img.address
        for nome, (flags, val) in img.exports().items():
            if isinstance(val, int) and not (flags & 0x18):
                tab.append((base + val, nome))
        r = self.locali.get(img.address) or self.locali.get(img.address - self.cache.base)
        if r:
            start, n = r
            for k in range(start, start + n):
                strx, typ, sect, desc, val = struct.unpack_from("<IBBHQ", self.info, self.nl_off + k * 16)
                if typ & 0xE0 or (typ & 0x0E) != 0x0E or not val:
                    continue
                a = self.st_off + strx
                s = bytes(self.info[a:a + 512]).split(b"\0", 1)[0].decode("utf-8", "replace")
                tab.append((val, s))
        if not r:
            tab += inizi_funzioni(self.cache, img, base)
            tab += tabelle_virtuali(self.cache, img)
        tab.sort()
        self.per_immagine[img.path] = (tab, [t[0] for t in tab])
        return self.per_immagine[img.path]

    def nome(self, ind):
        img = self.cache.image_at(ind)
        if img is None:
            return None
        tab, chiavi = self.di(img)
        i = bisect.bisect_right(chiavi, ind) - 1
        corto = img.path.rsplit("/", 1)[-1]
        if i < 0:
            return f"{corto}+{ind - img.address:#x}"
        return f"{corto} {tab[i][1]}+{ind - tab[i][0]}"

    def limiti(self, ind):
        """Inizio, nome e fine (simbolo successivo) della funzione che contiene IND."""
        img = self.cache.image_at(ind)
        tab, chiavi = self.di(img)
        i = bisect.bisect_right(chiavi, ind) - 1
        j = i + 1
        while j < len(tab) and tab[j][0] == tab[i][0]:
            j += 1
        fine = tab[j][0] if j < len(tab) else ind + 64
        return (tab[i][0], tab[i][1], fine) if i >= 0 else (ind - 256, "?", ind + 64)


def uleb(data, at):
    v = sh = 0
    while True:
        b = data[at]
        at += 1
        v |= (b & 0x7F) << sh
        sh += 7
        if b < 0x80:
            return v, at


def inizi_funzioni(cache, img, base):
    """Senza il file .symbols: gli inizi delle funzioni da LC_FUNCTION_STARTS, con nome f_OFFSET (offset nell'immagine)."""
    body = img.command(0x26)
    if body is None:
        return []
    off, size = struct.unpack_from("<II", body, 8)
    data, at, ind, out = img.linkedit(off, size), 0, base, []
    while at < len(data):
        d, at = uleb(data, at)
        if not d:
            break
        ind += d
        out.append((ind, f"f_{ind - base:x}"))
    return out


NOME_TIPO = re.compile(rb"^(N[0-9A-Za-z_]+E|[0-9]+[A-Za-z_][0-9A-Za-z_]*)$")


def tabelle_virtuali(cache, img):
    """Senza il file .symbols: le tabelle virtuali C++ riconosciute dal typeinfo (offset_to_top, typeinfo, funzioni).
    Il nome è quello del typeinfo, scritto come simbolo __ZTV così c++filt lo legge."""
    out = []
    for seg in img.segments:
        if seg.name in ("__TEXT", "__LINKEDIT"):
            continue
        try:
            r = cache.rebases(seg.vmaddr, seg.end)
        except Exception:  # noqa: BLE001
            continue
        for a in sorted(r):
            ti = r[a]
            if not ti or (a - 8) in r or not cache.mapped(a - 8, 8) or not cache.mapped(ti + 8, 8):
                continue
            top = struct.unpack("<q", cache.read(a - 8, 8))[0]
            if top > 0 or top < -0x10000:
                continue
            try:
                np_ = cache.pointer(ti + 8) & 0x00007FFFFFFFFFFF
                nome = cache.cstring(np_, 300)
            except Exception:  # noqa: BLE001
                continue
            if NOME_TIPO.match(nome) and (a + 8) in r:
                out.append((a - 8, "__ZTV" + nome.decode() + (f"_secondaria{top}" if top else "")))
    return out


def sezione_di(img, ind):
    sez = img.sections() if callable(img.sections) else img.sections
    for s in sez:
        if s.addr <= ind < s.addr + s.size:
            return s.name
    return None


def descrivi(cache, sim, ind):
    """Nome di un indirizzo letto con rip: selettore, classe, stringa, puntatore."""
    img = cache.image_at(ind)
    sez = sezione_di(img, ind) if img else None
    base = sim.nome(ind) or hex(ind)
    try:
        if sez in ("__objc_selrefs",):
            p = cache.pointer(ind)
            return f"selettore «{cache.cstring(p).decode(errors='replace')}»"
        if sez in ("__objc_classrefs", "__objc_superrefs"):
            p = cache.pointer(ind)
            return f"classe {sim.nome(p) or hex(p)}"
        if sez in ("__cstring", "__objc_methname", "__objc_classname"):
            return f"stringa «{cache.cstring(ind)[:80].decode(errors='replace')}»"
        if sez in ("__got", "__auth_got", "__la_symbol_ptr", "__const", "__data", "__auth_ptr", "__objc_data",
                   "__objc_const", "__bss", "__common") or (sez and "got" in sez):
            if sez in ("__bss", "__common"):
                return f"[{base}] ({sez}, variabile che si riempie a programma avviato)"
            p = cache.pointer(ind)
            return f"[{base}] ({sez}) = {hex(p)} {sim.nome(p) or ''}".rstrip()
    except Exception as e:  # noqa: BLE001
        return f"[{base}] ({sez}) non letto ({e})"
    return f"[{base}] ({sez})"


def nomi_registro(md, r):
    return md.reg_name(r) if r else ""


# registro a 64 bit da quello più piccolo, per seguire i valori
FAMIGLIE = {}
for grande, piccoli in {
    "rax": "eax ax al ah", "rbx": "ebx bx bl bh", "rcx": "ecx cx cl ch", "rdx": "edx dx dl dh",
    "rsi": "esi si sil", "rdi": "edi di dil", "rbp": "ebp bp bpl", "rsp": "esp sp spl",
    **{f"r{n}": f"r{n}d r{n}w r{n}b" for n in range(8, 16)}}.items():
    FAMIGLIE[grande] = grande
    for p in piccoli.split():
        FAMIGLIE[p] = grande


def fam(nome):
    return FAMIGLIE.get(nome, nome)


def chiave_mem(md, op):
    m = op.mem
    return f"mem[{fam(nomi_registro(md, m.base))}+{nomi_registro(md, m.index)}*{m.scale}{m.disp:+#x}]"


def scritti_letti(md, ins):
    """Cosa scrive e cosa legge l'istruzione (registri a 64 bit e celle di memoria come chiavi)."""
    scr, let = set(), set()
    try:
        r, w = ins.regs_access()
    except capstone.CsError:
        r, w = [], []
    for x in w:
        n = fam(md.reg_name(x))
        if n not in ("rflags", "rip"):
            scr.add(n)
    for x in r:
        n = fam(md.reg_name(x))
        if n not in ("rflags", "rip"):
            let.add(n)
    for i, op in enumerate(ins.operands):
        if op.type == x86.X86_OP_MEM:
            k = chiave_mem(md, op)
            if op.access & capstone.CS_AC_WRITE:
                scr.add(k)
            if op.access & capstone.CS_AC_READ or ins.mnemonic.startswith("call") or ins.mnemonic.startswith("jmp"):
                let.add(k)
            if ins.mnemonic == "lea":
                let.discard(k)
    if ins.mnemonic in ("xor", "sub") and len(ins.operands) == 2 and ins.op_str.split(", ")[0] == ins.op_str.split(", ")[-1]:
        let.clear()
    if ins.mnemonic.startswith("call"):
        scr |= {"rax", "rdx", "rcx", "rsi", "rdi", "r8", "r9", "r10", "r11"}
    return scr, let


def annota(cache, sim, md, ins):
    note = []
    if ins.group(x86.X86_GRP_CALL) or ins.group(x86.X86_GRP_JUMP):
        for op in ins.operands:
            if op.type == x86.X86_OP_IMM:
                note.append(f"-> {sim.nome(op.imm) or hex(op.imm)}")
    for op in ins.operands:
        if op.type == x86.X86_OP_MEM and op.mem.base == x86.X86_REG_RIP:
            a = ins.address + ins.size + op.mem.disp
            note.append(descrivi(cache, sim, a) if cache.mapped(a, 1) else "fuori dalla cache")
    return "; ".join(note)


def riga(cache, sim, md, ins, f0, segno=""):
    n = annota(cache, sim, md, ins)
    return f"  +{ins.address - f0:5d} {ins.address - sim_img_text[0]:#8x}  {ins.mnemonic} {ins.op_str}  {n}{segno}"[:320]


sim_img_text = [0]


def analizza(cache, sim, md, img, off):
    text = next(s for s in img.segments if s.name == "__TEXT")
    rit = text.vmaddr + off
    f0, fn, fine = sim.limiti(rit)
    print(f"\n==== ritorno {off:#x}: {fn}+{rit - f0} (funzione da {f0 - text.vmaddr:#x} a {fine - text.vmaddr:#x}, {fine - f0} byte)")
    lista = list(md.disasm(cache.read(f0, fine - f0), f0))
    pos = {ins.address: i for i, ins in enumerate(lista)}
    k = next((i for i, ins in enumerate(lista) if ins.address + ins.size == rit), None)
    if k is None:
        print("   (nessuna istruzione finisce al ritorno: disassemblaggio non allineato)")
        return
    chiamata = lista[k]
    print("-- la chiamata:")
    print(riga(cache, sim, md, chiamata, f0, "   <== ritorno dopo questa"))

    # blocchi: dove si salta dentro la funzione
    entrate = collections.defaultdict(list)
    for ins in lista:
        if ins.group(x86.X86_GRP_JUMP):
            for op in ins.operands:
                if op.type == x86.X86_OP_IMM and f0 <= op.imm < fine:
                    entrate[op.imm].append(ins)
    tabelle = [ins for ins in lista if ins.mnemonic == "jmp" and ins.operands and ins.operands[0].type != x86.X86_OP_IMM]

    # fetta all'indietro (in ordine lineare, fermandosi all'inizio della funzione)
    print("-- da dove vengono i valori usati dalla chiamata (fetta all'indietro, ordine del codice):")
    _, voglio = scritti_letti(md, chiamata)
    voglio = {v for v in voglio if v not in ("rsp",)}
    if chiamata.operands and chiamata.operands[0].type == x86.X86_OP_REG:
        voglio = {fam(md.reg_name(chiamata.operands[0].reg))}
    elif chiamata.operands and chiamata.operands[0].type == x86.X86_OP_MEM:
        m = chiamata.operands[0].mem
        voglio = {chiave_mem(md, chiamata.operands[0])} | {fam(md.reg_name(r)) for r in (m.base, m.index) if r and r != x86.X86_REG_RIP}
    fetta, i, salti_visti = [], k - 1, []
    while i >= 0 and voglio and len(fetta) < RIGHE_FETTA:
        ins = lista[i]
        if ins.address in entrate:
            salti_visti.append(ins.address)
        scr, let = scritti_letti(md, ins)
        presi = voglio & scr
        # una cella di memoria [R+x] cercata non si segue più prima del punto in cui R prende valore
        voglio -= {v for v in voglio if v.startswith("mem[") and v[4:].split("+", 1)[0] in scr}
        if presi and not ins.mnemonic.startswith("call"):
            fetta.append(ins)
            voglio -= presi
            voglio |= {v for v in let if v not in ("rsp",)}
        elif presi:
            fetta.append(ins)
            voglio -= presi
        i -= 1
    for ins in reversed(fetta):
        print(riga(cache, sim, md, ins, f0))
    if voglio:
        print(f"   (ancora da seguire a {i + 1}: {', '.join(sorted(voglio))}; ci sono salti in mezzo a {', '.join(hex(a - text.vmaddr) for a in salti_visti[:6])})")
    # anche gli argomenti di chiamata (rdi, rsi, rdx) nelle 12 istruzioni prima
    print("-- le 14 istruzioni prima della chiamata:")
    for ins in lista[max(0, k - 14):k + 1]:
        print(riga(cache, sim, md, ins, f0))

    # condizioni che portano al blocco della chiamata
    print("-- condizioni che portano alla chiamata (salti verso il blocco e confronto prima):")

    def inizio_blocco(j):
        while j > 0:
            a = lista[j].address
            if a in entrate:
                return j
            p = lista[j - 1]
            if p.group(x86.X86_GRP_JUMP) or p.group(x86.X86_GRP_RET):
                return j
            j -= 1
        return 0

    def confronto_prima(ins):
        j = pos[ins.address] - 1
        while j >= 0 and pos[ins.address] - j <= 4:
            if lista[j].mnemonic in ("cmp", "test", "bt", "and", "sub", "dec", "inc", "or", "ucomiss", "ucomisd", "comiss"):
                return lista[j]
            j -= 1
        return None

    visti = set()
    coda = [(inizio_blocco(k), 0)]
    while coda:
        j, livello = coda.pop(0)
        if (j, livello) in visti or livello >= LIVELLI:
            continue
        visti.add((j, livello))
        a = lista[j].address
        pre = "  " * livello
        print(f"{pre} blocco {a - text.vmaddr:#x} (+{a - f0}):")
        caduta = j > 0 and not (lista[j - 1].mnemonic == "jmp" or lista[j - 1].group(x86.X86_GRP_RET))
        provenienze = list(entrate.get(a, []))
        if caduta:
            prev = lista[j - 1]
            print(f"{pre}   ci si arriva anche cadendo dall'istruzione prima:")
            if prev.group(x86.X86_GRP_JUMP):
                c = confronto_prima(prev)
                if c:
                    print(f"{pre}   " + riga(cache, sim, md, c, f0).strip())
                print(f"{pre}   " + riga(cache, sim, md, prev, f0).strip() + "   (non preso)")
            else:
                print(f"{pre}   " + riga(cache, sim, md, prev, f0).strip())
            coda.append((inizio_blocco(j - 1), livello + 1))
        for s in provenienze[:6]:
            c = confronto_prima(s)
            if c:
                print(f"{pre}   " + riga(cache, sim, md, c, f0).strip())
            print(f"{pre}   " + riga(cache, sim, md, s, f0).strip() + "   (preso)")
            coda.append((inizio_blocco(pos[s.address]), livello + 1))
    if tabelle:
        print(f"-- salti a tabella (switch) nella funzione: {', '.join(hex(t.address - text.vmaddr) for t in tabelle)}")

    # tabelle virtuali con quello spostamento
    op = chiamata.operands[0] if chiamata.operands else None
    if op is not None and op.type == x86.X86_OP_MEM and op.mem.base != x86.X86_REG_RIP and op.mem.index == 0:
        disp = op.mem.disp
        print(f"-- tabelle virtuali di {img.path.rsplit('/', 1)[-1]} con la casella +{disp:#x} (casella {disp // 8} della tabella, che comincia 16 byte dopo il simbolo __ZTV):")
        tab, chiavi = sim.di(img)
        n_tot, n_zero, righe_vt = 0, 0, []
        for idx, (a, nome) in enumerate(tab):
            if not nome.startswith("__ZTV"):
                continue
            fine_vt = chiavi[idx + 1] if idx + 1 < len(chiavi) else a + 0x1000
            # la tabella comincia 16 byte dopo il simbolo (offset_to_top e typeinfo)
            casella = a + 16 + disp
            if casella + 8 > fine_vt or not cache.mapped(casella, 8):
                continue
            n_tot += 1
            try:
                p = cache.pointer(casella)
            except Exception:  # noqa: BLE001
                continue
            pn = sim.nome(p) if p else None
            if not p:
                n_zero += 1
            if not p or (pn and ("pure_virtual" in pn or "Metal" in pn)) or "OGL" in nome or "Metal" in nome:
                righe_vt.append(f"   {nome[:110]}: {hex(p) if p else '0  <== ZERO'} {pn or ''}"[:300])
        for r in righe_vt[:120]:
            print(r)
        print(f"   ({n_tot} tabelle abbastanza lunghe, {n_zero} con 0 in quella casella; mostrate {min(len(righe_vt), 120)})")
        # lo stesso con la base +0 (se il registro è già la tabella e non l'oggetto)

    # nomi usati nella funzione
    chiamate, selettori, classi, stringhe, costanti = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    for ins in lista:
        if ins.mnemonic == "call":
            for o in ins.operands:
                if o.type == x86.X86_OP_IMM:
                    chiamate[(sim.nome(o.imm) or hex(o.imm)).rsplit("+", 1)[0]] += 1
        for o in ins.operands:
            if o.type == x86.X86_OP_MEM and o.mem.base == x86.X86_REG_RIP:
                d = descrivi(cache, sim, ins.address + ins.size + o.mem.disp)
                if d.startswith("selettore"):
                    selettori[d] += 1
                elif d.startswith("classe"):
                    classi[d] += 1
                elif d.startswith("stringa"):
                    stringhe[d] += 1
            if o.type == x86.X86_OP_IMM and ins.mnemonic in ("cmp", "test") and abs(o.imm) < 0x10000:
                costanti[f"{ins.mnemonic} {o.imm:#x}"] += 1
    chiamate_ind = [ins for ins in lista if ins.mnemonic == "call" and ins.operands and ins.operands[0].type != x86.X86_OP_IMM]
    print(f"-- nella funzione: {len(lista)} istruzioni, {sum(chiamate.values())} chiamate dirette, {len(chiamate_ind)} indirette")
    for nome, n in sorted(chiamate.items()):
        print(f"   chiama {nome}" + (f" ({n} volte)" if n > 1 else ""))
    for ins in chiamate_ind:
        print(f"   indiretta {ins.address - text.vmaddr:#x} (+{ins.address - f0}): {ins.mnemonic} {ins.op_str}")
    for c in (selettori, classi, stringhe):
        for nome, n in sorted(c.items()):
            print(f"   {nome}")
    print("   confronti: " + ", ".join(f"{k} x{n}" for k, n in sorted(costanti.items())))


def main(argv):
    dsc = carica_dsc(argv[1])
    cache = dsc.Cache(argv[2], argv[3])
    img = cache.image(argv[4])
    text = next(s for s in img.segments if s.name == "__TEXT")
    sim_img_text[0] = text.vmaddr
    sim = Simboli(cache, argv[2], argv[3])
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    u = img.command(0x1B)
    print(f"cache UUID {cache.uuid.hex()}; immagine {img.path.rsplit('/', 1)[-1]} UUID {u[8:24].hex() if u else '?'}, inizio {text.vmaddr:#x}, simboli locali {'sì' if sim.locali else 'no'}")
    for cmd, body in img.commands:
        if cmd == 0x0D:      # LC_ID_DYLIB: versione corrente
            cv = struct.unpack_from('<I', body, 16)[0]
            print(f"versione di {img.path.rsplit('/', 1)[-1]}: {cv >> 16}.{(cv >> 8) & 0xff}.{cv & 0xff}")
    tab, _ = sim.di(img)
    for a, nome in tab:
        if "prepare_one_filter" in nome or "prepare_filters" in nome:
            print(f"   simbolo {nome[:120]} a {a - text.vmaddr:#x}")
    print("(colonne: +byte dall'inizio della funzione, offset nell'immagine come nei rapporti d'arresto, istruzione, nomi)")
    img0 = img
    for o in argv[5:]:
        img = img0
        if "@" in o and not o.startswith("vtabelle:"):
            altra, o = o.split("@", 1)
            img = cache.image(altra)
            sim_img_text[0] = next(s for s in img.segments if s.name == "__TEXT").vmaddr
        else:
            sim_img_text[0] = next(s for s in img0.segments if s.name == "__TEXT").vmaddr
        try:
            if o.startswith("scrive:"):
                chi_scrive(cache, sim, md, img, int(o.split(":")[1], 16))
            elif o.startswith("casella:"):
                _, d, imm = o.split(":", 2)
                if imm == "*":      # tutta la cache: solo le tabelle con 0
                    caselle(cache, sim, int(d, 16), [q for _, q in cache.image_list if q != img.path], solo_zero=True)
                else:
                    caselle(cache, sim, int(d, 16), [img.path] + [x for x in imm.split(",") if x])
            elif o.startswith("simile:"):
                _, a, b = o.split(":")
                for r in simili(cache, sim, img, int(a, 16), int(b, 16)):
                    analizza(cache, sim, md, img, r)
            elif o.startswith("vtabelle:"):
                corpo, _, altra = o.partition("@")
                dove = cache.image(altra) if altra else img
                vtabelle(cache, sim, dove, [int(x, 16) for x in corpo.split(":")[1:]], corte=bool(altra))
            elif o.startswith("vtdi:"):
                vt_di(cache, sim, img, int(o.split(":")[1], 16))
            elif o.startswith("chiamanti:"):
                chiamanti(cache, sim, md, img, int(o.split(":")[1], 16))
            elif o.startswith("pezzo:"):
                _, a, b = o.split(":")
                pezzo(cache, sim, md, img, int(a, 16), int(b, 16))
            elif o.startswith("costante:"):
                costante(cache, sim, md, img, int(o.split(":")[1], 16))
            elif o.startswith("atomi:"):
                _, n, nomi = o.split(":", 2)
                atomi(cache, sim, img, int(n, 16), nomi.split(","))
            elif o.startswith("testi:"):
                testi(cache, img, o.split(":", 1)[1].split(","))
            elif o.startswith("riferimenti:") or o.startswith("riferimenti+:"):
                riferimenti(cache, sim, md, img, o.split(":", 1)[1], mostra=o.startswith("riferimenti+"))
            elif o.startswith("atomi3:"):
                _, ns, nomi = o.split(":", 2)
                atomi3(cache, img, [int(x, 16) for x in ns.split("/") if x], nomi.split(","))
            elif o.startswith("nomi:"):
                _, ns, nomi = o.split(":", 2)
                blocchi_nomi(cache, img, [int(x, 16) for x in ns.split("/") if x], nomi.split(","))
            elif o.startswith("salti:"):
                _, t, q, pr = o.split(":")
                salti(cache, sim, img, int(t, 16), int(q, 16), int(pr, 16))
            elif o.startswith("ovunque:"):
                ovunque(cache, o.split(":", 1)[1])
            elif o.startswith("esporta:"):
                esporta(img, o.split(":", 1)[1].split(","))
            elif o.startswith("metodi:"):
                c, *parole = o.split(":", 1)[1].split(",")
                metodi(cache, sim, img, c, parole)
            elif o.startswith("funzione:"):
                mostra_funzione(cache, sim, md, img, int(o.split(":")[1], 16))
            else:
                analizza(cache, sim, md, img, int(o, 16))
        except Exception as e:  # noqa: BLE001
            print(f"\n==== {o}: errore {type(e).__name__}: {e}")
    return 0


def funzioni(sim, img, text):
    tab, _ = sim.di(img)
    inizi = sorted(a for a, n in tab if text.vmaddr <= a < text.end)
    return [(a, inizi[i + 1] if i + 1 < len(inizi) else min(a + 4096, text.end)) for i, a in enumerate(inizi)]


def simili(cache, sim, img, campo, casella):
    """I punti dell'immagine con una chiamata [registro+CASELLA] preceduta (entro 12 istruzioni) da una lettura di [registro+CAMPO]:
    per ritrovare la stessa chiamata in un'altra copia dove gli offset cambiano. Restituisce gli offset di ritorno."""
    text = next(s for s in img.segments if s.name == "__TEXT")
    veloce = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    c1, c2, out = f" + {campo:#x}]", f"qword ptr [r", []
    for f0, f1 in funzioni(sim, img, text):
        if f1 - f0 > 200000:
            continue
        ultime = collections.deque(maxlen=12)
        for a, n, m, o in veloce.disasm_lite(cache.read(f0, f1 - f0), f0):
            if m == "call" and o.startswith(c2) and o.endswith(f" + {casella:#x}]") and any(c1 in x for x in ultime):
                out.append(a + n - text.vmaddr)
            ultime.append(o)
    print(f"\n==== chiamate [registro+{casella:#x}] dopo una lettura di [registro+{campo:#x}]: " + ", ".join(f"ritorno {x:#x} (f_{sim.limiti(text.vmaddr + x)[0] - text.vmaddr:x})" for x in out))
    return out[:4]


def punti_vtabelle(cache, sim, img):
    """Senza RTTI e senza simboli: gli indirizzi che i costruttori scrivono nel primo campo di un oggetto
    (lea REG, [rip+T] e poco dopo mov qword ptr [R], REG), con T fuori da __TEXT. {T: [funzioni]}"""
    text = next(s for s in img.segments if s.name == "__TEXT")
    veloce = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    punti = collections.defaultdict(set)
    for f0, f1 in funzioni(sim, img, text):
        if f1 - f0 > 200000:
            continue
        lea = {}
        for a, n, m, o in veloce.disasm_lite(cache.read(f0, f1 - f0), f0):
            if m == "lea" and "[rip " in o:
                reg, resto = o.split(", ", 1)
                try:
                    d = int(resto.split("rip ")[1].strip("]").replace(" ", ""), 16)
                except ValueError:
                    continue
                t = a + n + d
                if not (text.vmaddr <= t < text.end):
                    lea[reg] = (t, 4)
                continue
            if m == "mov" and o.startswith("qword ptr [") and "+" not in o.split("]")[0]:
                reg = o.rsplit(", ", 1)[-1]
                if reg in lea:
                    punti[lea[reg][0]].add(f0 - text.vmaddr)
            for r in list(lea):
                t, k = lea[r]
                if k <= 1 or o.startswith(r + ","):
                    del lea[r]
                else:
                    lea[r] = (t, k - 1)
    return punti


def vtabelle(cache, sim, img, caselle_, corte=False):
    """Le tabelle virtuali trovate dai costruttori, con il valore alle caselle chieste (0 in evidenza)."""
    text = next(s for s in img.segments if s.name == "__TEXT")
    punti = punti_vtabelle(cache, sim, img)
    ordinati = sorted(punti)
    print(f"\n==== tabelle virtuali di {img.path.rsplit('/', 1)[-1]} trovate dai costruttori: {len(ordinati)}; caselle " + ", ".join(hex(c) for c in caselle_))
    massimo = max(caselle_)
    n_lunghe = 0
    for i, t in enumerate(ordinati):
        limite = ordinati[i + 1] if i + 1 < len(ordinati) else t + 0x2000
        # lunghezza: parole che sono puntatori al codice (o 0, fino a 2 di fila) prima del limite
        lung, zeri = 0, 0
        while t + lung * 8 + 8 <= limite and cache.mapped(t + lung * 8, 8):
            v = cache.pointer(t + lung * 8)
            if v == 0:
                zeri += 1
                if zeri > 2:
                    break
            elif not (cache.image_at(v) is not None and any(sg.name == "__TEXT" and sg.vmaddr <= v < sg.end for sg in cache.image_at(v).segments)):
                break
            else:
                zeri = 0
            lung += 1
        lung -= zeri
        if lung * 8 <= massimo and not (corte and lung >= 8 and t + massimo + 8 <= limite):
            continue
        n_lunghe += 1
        valori = []
        for c in caselle_:
            v = cache.pointer(t + c)
            valori.append(f"+{c:#x}=" + ((sim.nome(v) or hex(v)) if v else "0 <== ZERO") + (" (oltre la fine)" if c >= lung * 8 else ""))
        cos = ", ".join(f"f_{x:x}" for x in sorted(punti[t])[:4])
        print(f"  vt {t - text.vmaddr:#x} ({lung} caselle; costruttori {cos}): " + "; ".join(valori))
    print(f"  ({n_lunghe} tabelle con più di {massimo // 8} caselle)")


def vt_di(cache, sim, img, off):
    """Le tabelle virtuali che la funzione a OFF scrive in un oggetto, con lunghezza e prime caselle."""
    text = next(s for s in img.segments if s.name == "__TEXT")
    if not hasattr(sim, "_punti"):
        sim._punti = punti_vtabelle(cache, sim, img)
    ordinati = sorted(sim._punti)
    print(f"\n==== tabelle virtuali scritte da f_{off:x}")
    for i, t in enumerate(ordinati):
        if off not in sim._punti[t]:
            continue
        limite = ordinati[i + 1] if i + 1 < len(ordinati) else t + 0x2000
        cas = []
        for k in range(0, min((limite - t) // 8, 130)):
            v = cache.pointer(t + k * 8)
            img_v = cache.image_at(v) if v else None
            if v and not (img_v and any(sg.name == "__TEXT" and sg.vmaddr <= v < sg.end for sg in img_v.segments)):
                break
            cas.append(v)
        print(f"  vt {t - text.vmaddr:#x}: {len(cas)} caselle prima di qualcosa che non è codice; " + ", ".join(f"+{k * 8:#x}=" + ((sim.nome(v) or hex(v)) if v else "0") for k, v in enumerate(cas[:6])))
        if len(cas) > 6:
            print(f"     ultime: " + ", ".join(f"+{k * 8:#x}=" + ((sim.nome(v) or hex(v)) if v else "0") for k, v in list(enumerate(cas))[-3:]))


def chiamanti(cache, sim, md, img, off):
    """Chi chiama direttamente la funzione a OFF, con le 6 istruzioni prima (gli argomenti)."""
    text = next(s for s in img.segments if s.name == "__TEXT")
    bersaglio = text.vmaddr + off
    veloce = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    print(f"\n==== chi chiama f_{off:x}")
    n = 0
    for f0, f1 in funzioni(sim, img, text):
        if f1 - f0 > 200000:
            continue
        codice = cache.read(f0, f1 - f0)
        colpi = [a for a, s_, m, o in veloce.disasm_lite(codice, f0) if m in ("call", "jmp") and o == hex(bersaglio)]
        if not colpi:
            continue
        lista = list(md.disasm(codice, f0))
        for c in colpi:
            n += 1
            if n > 12:
                continue
            k = next(i for i, ins in enumerate(lista) if ins.address == c)
            print(f"  -- in f_{f0 - text.vmaddr:x} (+{c - f0}):")
            for ins in lista[max(0, k - 6):k + 1]:
                print(riga(cache, sim, md, ins, f0))
    print(f"  ({n} chiamate)")


def chi_scrive(cache, sim, md, img, disp):
    """Chi scrive un puntatore a [registro+DISP] nell'immagine, con le istruzioni prima (per vedere quale oggetto ci va)."""
    text = next(s for s in img.segments if s.name == "__TEXT")
    print(f"\n==== chi scrive [registro+{disp:#x}] in {img.path.rsplit('/', 1)[-1]} (mov a 64 bit, da registro o costante)")
    veloce = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    cerca = f" + {disp:#x}], "
    trovati = 0
    for f0, f1 in funzioni(sim, img, text):
        if f1 - f0 > 200000:
            continue
        codice = cache.read(f0, f1 - f0)
        colpi = [a for a, n, m, o in veloce.disasm_lite(codice, f0) if m == "mov" and o.startswith("qword ptr [") and cerca in o and "rip" not in o]
        if not colpi:
            continue
        lista = list(md.disasm(codice, f0))
        for c in colpi:
            trovati += 1
            if trovati > 25:
                continue
            k = next(i for i, ins in enumerate(lista) if ins.address == c)
            print(f"  -- in f_{f0 - text.vmaddr:x} (+{c - f0}):")
            for ins in lista[max(0, k - 9):k + 1]:
                print(riga(cache, sim, md, ins, f0))
    print(f"  ({trovati} scritture trovate, mostrate al massimo 25)")


def mostra_funzione(cache, sim, md, img, off):
    """Le prime istruzioni di una funzione piccola (per esempio un metodo virtuale che restituisce un campo)."""
    text = next(s for s in img.segments if s.name == "__TEXT")
    a = text.vmaddr + off if off < 0x10000000 else off
    f0, fn, fine = sim.limiti(a)
    print(f"\n==== funzione {sim.nome(a)} ({fine - f0} byte), prime istruzioni:")
    for ins in list(md.disasm(cache.read(f0, min(fine - f0, 420)), f0))[:60]:
        print(riga(cache, sim, md, ins, f0))


def caselle(cache, sim, disp, percorsi, solo_zero=False):
    """Le tabelle virtuali di alcune immagini alla casella +DISP: tutte quelle abbastanza lunghe, con 0 in evidenza."""
    print(f"\n==== tabelle virtuali con la casella +{disp:#x} (posto {disp // 8})")
    for p in percorsi:
        try:
            img = cache.image(p)
        except Exception as e:  # noqa: BLE001
            print(f"  {p}: {e}")
            continue
        tab, chiavi = sim.di(img)
        corto = p.rsplit("/", 1)[-1]
        n = z = 0
        for idx, (a, nome) in enumerate(tab):
            if not nome.startswith("__ZTV"):
                continue
            fine_vt = chiavi[idx + 1] if idx + 1 < len(chiavi) else a + 0x2000
            casella = a + 16 + disp
            if casella + 8 > fine_vt or not cache.mapped(casella, 8):
                continue
            n += 1
            pv = cache.pointer(casella)
            if not pv:
                z += 1
            if (n <= 60 and not solo_zero) or not pv:
                print(f"  {corto} {nome[:100]}: {hex(pv) if pv else '0  <== ZERO'} {sim.nome(pv) if pv else ''}"[:260])
        if n and (z or not solo_zero):
            print(f"  {corto}: {n} tabelle con quella casella, {z} con 0")
        sim.per_immagine.pop(p, None)


def testo_di(img):
    """(indirizzo, testo) di tutte le stringhe C dell'immagine (cstring, nomi di metodi e di classi)."""
    out = []
    for sez in img.sections():
        if sez.name not in ("__cstring", "__objc_methname", "__objc_classname", "__oslogstring"):
            continue
        dati = img.cache.read(sez.addr, sez.size)
        at = 0
        while at < len(dati):
            fine = dati.find(b"\0", at)
            if fine < 0:
                break
            if fine > at:
                out.append((sez.addr + at, dati[at:fine]))
            at = fine + 1
    return out


def puntatori(cache, img):
    """{bersaglio: [dove]} di tutti i puntatori riscritti all'avvio nei segmenti dati dell'immagine."""
    if getattr(img, "_punt", None) is None:
        d = collections.defaultdict(list)
        for seg in img.segments:
            if seg.name in ("__TEXT", "__LINKEDIT"):
                continue
            for a, t in cache.rebases(seg.vmaddr, seg.end).items():
                d[t].append(a)
        img._punt = d
        img._inv = {a: t for t, ds in d.items() for a in ds}
    return img._punt


def pezzo(cache, sim, md, img, da, a):
    text = next(s for s in img.segments if s.name == "__TEXT")
    f0, fn, _ = sim.limiti(text.vmaddr + da)
    print(f"\n==== istruzioni da {da:#x} a {a:#x} (dentro {fn}, colonna + dall'inizio della funzione)")
    # dall'inizio della funzione, per restare allineati alle istruzioni; si scrive solo da DA ad A
    k = 0
    for ins in md.disasm(cache.read(f0, text.vmaddr + a - f0), f0):
        if ins.address < text.vmaddr + da:
            continue
        k += 1
        if k > 900:
            print("   (troncato)")
            break
        print(riga(cache, sim, md, ins, f0))


def costante(cache, sim, md, img, n):
    text = next(s for s in img.segments if s.name == "__TEXT")
    veloce = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    fine_op = (f", {n:#x}", f", {n}")
    print(f"\n==== dove {img.path.rsplit('/', 1)[-1]} usa la costante {n:#x} (cmp, mov, test, sub con valore immediato)")
    per_funz = collections.defaultdict(list)
    for f0, f1 in funzioni(sim, img, text):
        if f1 - f0 > 200000:
            continue
        for a, sz, m, o in veloce.disasm_lite(cache.read(f0, f1 - f0), f0):
            if m in ("cmp", "mov", "test", "sub") and o.endswith(fine_op) and "rsp" not in o and "rbp" not in o:
                per_funz[(f0, f1)].append(a)
    print(f"  {sum(len(v) for v in per_funz.values())} istruzioni in {len(per_funz)} funzioni")
    for (f0, f1), colpi in sorted(per_funz.items())[:80]:
        lista = list(md.disasm(cache.read(f0, f1 - f0), f0))
        pos = {ins.address: i for i, ins in enumerate(lista)}
        chiamate = []
        for ins in lista:
            if ins.mnemonic.startswith("call"):
                x = annota(cache, sim, md, ins)
                if x and x not in chiamate:
                    chiamate.append(x)
        print(f"  -- f_{f0 - text.vmaddr:x} ({f1 - f0} byte), chiama tra l'altro: " + " | ".join(c[:70] for c in chiamate[:6]))
        for c in colpi[:4]:
            k = pos.get(c)
            if k is None:
                continue
            for ins in lista[max(0, k - 2):k + 3]:
                print(riga(cache, sim, md, ins, f0, "   <==" if ins.address == c else ""))


def atomi(cache, sim, img, n, nomi):
    """Le tabelle di puntatori a stringhe che contengono i NOMI: indice di ciascun nome e i nomi intorno a N."""
    text = next(s for s in img.segments if s.name == "__TEXT")
    tutti = testo_di(img)
    dove = {t: a for a, t in tutti}
    punt = puntatori(cache, img)
    inv = img._inv
    stringhe = {a for a, _ in tutti}
    print(f"\n==== tabelle di nomi (atomi) con {', '.join(nomi)}; nomi intorno all'indice {n:#x}")
    viste = set()
    for nome in nomi:
        a = dove.get(nome.encode())
        if a is None:
            print(f"  «{nome}»: stringa non trovata")
            continue
        for p in punt.get(a, []):
            for passo in (8, 16):
                inizio = p
                while inv.get(inizio - passo) in stringhe:
                    inizio -= passo
                fine = p
                while inv.get(fine + passo) in stringhe:
                    fine += passo
                lung = (fine - inizio) // passo + 1
                if lung < 50 or (inizio, passo) in viste:
                    continue
                viste.add((inizio, passo))
                nomi_t = [cache.cstring(inv[inizio + k * passo]).decode(errors="replace") for k in range(lung)]
                print(f"  tabella a {inizio - text.vmaddr:#x} (passo {passo}, {lung} nomi); «{nome}» all'indice {(p - inizio) // passo:#x}; primi: {', '.join(nomi_t[:3])}")
                for k in range(max(0, n - 6), min(lung, n + 7)):
                    print(f"     {k:#5x} {nomi_t[k]}" + ("   <== indice cercato" if k == n else ""))
                for q in nomi:
                    if q in nomi_t:
                        print(f"     «{q}» = {nomi_t.index(q):#x}")
    if not viste:
        print("  nessuna tabella di puntatori trovata (i nomi forse sono in una tabella di offset)")


def testi(cache, img, parole):
    parole = [x.lower().encode() for x in parole if x]
    righe = sorted({t for _, t in testo_di(img) if any(w in t.lower() for w in parole)})
    print(f"\n==== stringhe di {img.path.rsplit('/', 1)[-1]} con {', '.join(x.decode() for x in parole)}: {len(righe)}")
    for t in righe[:300]:
        print("  " + t[:160].decode(errors="replace"))


def riferimenti(cache, sim, md, img, testo, mostra=False):
    text = next(s for s in img.segments if s.name == "__TEXT")
    if testo.startswith("~"):
        testo = testo[1:]
        bers = {a for a, t in testo_di(img) if testo.encode() in t}
    else:
        bers = {a for a, t in testo_di(img) if t == testo.encode()}
    punt = puntatori(cache, img)
    for a in list(bers):
        for p in punt.get(a, []):
            bers.add(p - 16 if sezione_di(img, p) == "__cfstring" else p)
    sr = img.section("__objc_selrefs")
    if sr:
        for k in range(0, sr.size, 8):
            try:
                if cache.cstring(cache.pointer(sr.addr + k), 300) == testo.encode():
                    bers.add(sr.addr + k)
            except Exception:  # noqa: BLE001
                pass
    print(f"\n==== chi usa «{testo}» in {img.path.rsplit('/', 1)[-1]} ({len(bers)} indirizzi tra stringa, selettore, CFString)")
    veloce = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    n = 0
    for f0, f1 in funzioni(sim, img, text):
        if f1 - f0 > 200000:
            continue
        for a, sz, m, o in veloce.disasm_lite(cache.read(f0, f1 - f0), f0):
            if "[rip " not in o:
                continue
            try:
                d = int(o.split("[rip ")[1].split("]")[0].replace(" ", ""), 16)
            except ValueError:
                continue
            if a + sz + d in bers:
                n += 1
                if n <= 40:
                    print(f"  f_{f0 - text.vmaddr:x} (+{a - f0}) {m} {o}")
                if n == 1 and mostra:
                    prima = (f0, f1)
    print(f"  ({n} usi)")
    if mostra and n:
        f0, f1 = prima
        print(f"  -- istruzioni di f_{f0 - text.vmaddr:x}:")
        for k, ins in enumerate(md.disasm(cache.read(f0, f1 - f0), f0)):
            if k >= 500:
                print("   (troncato)")
                break
            print(riga(cache, sim, md, ins, f0))


def blocchi_nomi(cache, img, indici, nomi):
    text = next(s for s in img.segments if s.name == "__TEXT")
    print(f"\n==== blocchi di nomi attaccati con {', '.join(nomi)}; indici cercati {', '.join(hex(i) for i in indici)}")
    visti = set()
    for sez in img.sections():
        if sez.segment != "__TEXT" or sez.name == "__text" or sez.size > 64 << 20:
            continue
        dati = cache.read(sez.addr, sez.size)
        for nome in nomi:
            chiave = b"\0" + nome.encode() + b"\0"
            at = dati.find(chiave)
            while at >= 0:
                # il blocco: all'indietro e in avanti finché le stringhe sono nomi stampabili
                def buono(x):
                    return 0 < len(x) < 80 and all(32 < c < 127 for c in x)
                ini = at + 1
                while True:
                    j = dati.rfind(b"\0", 0, ini - 1)
                    if j < 0 or not buono(dati[j + 1:ini - 1]):
                        break
                    ini = j + 1
                lista, k = [], ini
                while True:
                    j = dati.find(b"\0", k)
                    if j < 0 or not buono(dati[k:j]):
                        break
                    lista.append(dati[k:j].decode())
                    k = j + 1
                if len(lista) >= 100 and (sez.name, ini) not in visti:
                    visti.add((sez.name, ini))
                    print(f"  blocco in {sez.name} a {sez.addr + ini - text.vmaddr:#x}: {len(lista)} nomi, primi {', '.join(lista[:4])}")
                    for q in nomi:
                        if q in lista:
                            print(f"     «{q}» = {lista.index(q):#x}")
                    for i in indici:
                        for dd in (0, 1):
                            if 0 <= i - dd < len(lista):
                                print(f"     indice {i:#x}" + (" contando da 1" if dd else "") + f": {lista[i - dd]}")
                at = dati.find(chiave, at + 1)
    if not visti:
        print("  nessun blocco trovato")


def atomi3(cache, img, indici, nomi):
    """Il blocco di nomi attaccati (come blocchi_nomi), poi un vettore di offset a 16 o 32 bit che puntano agli inizi dei nomi."""
    text = next(s for s in img.segments if s.name == "__TEXT")
    print(f"\n==== atomi di CA come offset in un blocco di nomi; indici {', '.join(hex(i) for i in indici)}")
    for sez in img.sections():
        if sez.segment != "__TEXT" or sez.name == "__text" or sez.size > 64 << 20:
            continue
        dati = cache.read(sez.addr, sez.size)
        at = dati.find(b"\0" + nomi[0].encode() + b"\0")
        if at < 0:
            continue
        def buono(x):
            return 0 < len(x) < 80 and all(32 < c < 127 for c in x)
        ini = at + 1
        while True:
            j = dati.rfind(b"\0", 0, ini - 1)
            if j < 0 or not buono(dati[j + 1:ini - 1]):
                break
            ini = j + 1
        inizi, k = {}, ini
        while True:
            j = dati.find(b"\0", k)
            if j < 0 or not buono(dati[k:j]):
                break
            inizi[k - ini] = dati[k:j].decode()
            k = j + 1
        if len(inizi) < 100:
            continue
        blocco = sez.addr + ini
        print(f"  blocco in {sez.name} a {blocco - text.vmaddr:#x}, {len(inizi)} nomi")
        # anche con un piccolo spostamento (il primo offset può non essere 0: blocco preceduto da un nome vuoto)
        for cerca in img.sections():
            if cerca.size > 64 << 20 or cerca.name == "__text" or cerca.segment == "__LINKEDIT":
                continue
            try:
                d2 = cache.read(cerca.addr, cerca.size)
            except Exception:  # noqa: BLE001
                continue
            for largo, fmt in ((2, "<H"), (4, "<I")):
                for sp in (0, -1, 1):
                    n = len(d2) // largo
                    vals = struct.unpack(f"<{n}{fmt[1]}", d2[:n * largo])
                    corsa, inizio = 0, None
                    for i, v in enumerate(vals):
                        if (v + sp) in inizi:
                            if corsa == 0:
                                inizio = i
                            corsa += 1
                            if corsa >= 300:
                                break
                        else:
                            corsa = 0
                    if corsa < 300:
                        continue
                    fine = inizio
                    while fine < len(vals) and (vals[fine] + sp) in inizi:
                        fine += 1
                    tab = [inizi[vals[i] + sp] for i in range(inizio, fine)]
                    print(f"  tabella in {cerca.segment},{cerca.name} a {cerca.addr + inizio * largo - text.vmaddr:#x}: {len(tab)} voci da {largo} byte (spostamento {sp}); prime {', '.join(tab[:4])}")
                    for q in nomi:
                        if q in tab:
                            print(f"     «{q}» = {tab.index(q):#x} (o {tab.index(q) + 1:#x} contando da 1)")
                    for i in indici:
                        r = [f"{tab[i - dd]}" + (" (da 1)" if dd else "") for dd in (0, 1) if 0 <= i - dd < len(tab)]
                        print(f"     indice {i:#x}: " + " | ".join(r))
        return
    print("  blocco non trovato")


def salti(cache, sim, img, tabella, quanti, primo):
    text = next(s for s in img.segments if s.name == "__TEXT")
    t = text.vmaddr + tabella
    print(f"\n==== tabella di salti a {tabella:#x}, {quanti} voci dal valore {primo:#x}")
    dest = collections.defaultdict(list)
    for i in range(quanti):
        rel = struct.unpack("<i", cache.read(t + 4 * i, 4))[0]
        dest[t + rel].append(primo + i)
    for a, vs in sorted(dest.items()):
        print(f"  -> {sim.nome(a)} ({a - text.vmaddr:#x}): valori {', '.join(hex(v) for v in vs)}")


def ovunque(cache, testo):
    chiave = b"\0" + testo.encode() + b"\0"
    trovate = []
    for _, percorso in cache.image_list:
        try:
            im = cache.image(percorso)
            for sez in im.sections():
                if sez.name in ("__cstring", "__objc_methname", "__const") and sez.segment == "__TEXT" and sez.size < 32 << 20:
                    if chiave in cache.read(sez.addr - 1, sez.size + 1):
                        trovate.append(f"{percorso.rsplit('/', 1)[-1]} ({sez.name})")
                        break
        except Exception:  # noqa: BLE001
            continue
    print(f"\n==== immagini con la stringa «{testo}»: {len(trovate)}")
    for t in trovate[:80]:
        print("  " + t)


def esporta(img, parole):
    parole = [w.lower() for w in parole if w]
    print(f"\n==== simboli esportati di {img.path.rsplit('/', 1)[-1]} con {', '.join(parole)}")
    n = 0
    for nome, (flags, val) in sorted(img.exports().items()):
        if any(w in nome.lower() for w in parole):
            n += 1
            if n <= 120:
                print(f"  {nome} = {val:#x}" if isinstance(val, int) else f"  {nome} = {val}")
    print(f"  ({n})")


def metodi(cache, sim, img, classe, parole):
    text = next(s for s in img.segments if s.name == "__TEXT")
    cl = img.section("__objc_classlist")
    parole = [w.lower() for w in parole if w]
    print(f"\n==== metodi di {classe} in {img.path.rsplit('/', 1)[-1]}" + (f" con {', '.join(parole)}" if parole else ""))
    if cl is None:
        print("  nessuna __objc_classlist")
        return

    def ro_di(c):
        return cache.pointer(c + 32) & 0x00007FFFFFFFFFF8

    trovata = False
    for k in range(0, cl.size, 8):
        c = cache.pointer(cl.addr + k)
        try:
            ro = ro_di(c)
            nome = cache.cstring(cache.pointer(ro + 24), 200).decode(errors="replace")
        except Exception:  # noqa: BLE001
            continue
        if nome != classe:
            continue
        trovata = True
        try:
            print(f"  classe madre: {cache.cstring(cache.pointer(ro_di(cache.pointer(c + 8)) + 24), 200).decode(errors='replace')}")
        except Exception:  # noqa: BLE001
            pass
        for tipo, obj in (("-", c), ("+", cache.pointer(c))):
            try:
                ml = cache.pointer(ro_di(obj) + 32)
            except Exception:  # noqa: BLE001
                continue
            if not ml:
                continue
            flags, cnt = struct.unpack("<II", cache.read(ml, 8))
            ent = flags & 0xFFFC
            for i in range(cnt):
                e = ml + 8 + i * ent
                try:
                    if flags & 0x80000000:
                        so, to, io = struct.unpack("<iii", cache.read(e, 12))
                        if flags & 0x40000000 and cache.selector_base:
                            sel = cache.cstring(cache.selector_base + so, 300)
                        else:
                            sel = cache.cstring(cache.pointer(e + so), 300)
                        imp = e + 8 + io
                    else:
                        sel = cache.cstring(cache.pointer(e), 300)
                        imp = cache.pointer(e + 16)
                except Exception as x:  # noqa: BLE001
                    print(f"  metodo {i} non letto: {x}")
                    continue
                s = sel.decode(errors="replace")
                if not parole or any(w in s.lower() for w in parole):
                    print(f"  {tipo}[{classe} {s}] = f_{imp - text.vmaddr:x}")
    if not trovata:
        print("  classe non trovata")


if __name__ == "__main__":
    sys.exit(main(sys.argv))
