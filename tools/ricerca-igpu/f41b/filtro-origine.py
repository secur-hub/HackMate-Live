"""F41b: da dove viene il puntatore che una chiamata indiretta trova a zero, letto nella cache di dyld (solo testo).

    filtro-origine.py DSC_PY CARTELLA_CACHE ARCH IMMAGINE OFFSET [OFFSET...]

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
    for o in argv[5:]:
        try:
            analizza(cache, sim, md, img, int(o, 16))
        except Exception as e:  # noqa: BLE001
            print(f"\n==== {o}: errore {type(e).__name__}: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
