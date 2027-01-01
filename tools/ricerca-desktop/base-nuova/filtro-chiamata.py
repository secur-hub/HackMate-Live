"""F41: che cosa chiama un indirizzo di ritorno di un rapporto d'arresto, letto nella cache di dyld della copia (solo testo).

    filtro-chiamata.py DSC_PY CARTELLA_CACHE ARCH IMMAGINE OFFSET [OFFSET...]
    filtro-chiamata.py DSC_PY CARTELLA_CACHE ARCH cache OFFSET [OFFSET...]

(F45e) Con «cache» al posto dell'immagine gli OFFSET sono dall'inizio della cache (i «c+...» delle righe m27aot-crash): si
scrive prima a quale immagine appartengono. IMMAGINE può essere anche solo il nome del file (la prima immagine con quel nome).

DSC_PY è dsc.py di cache-dylib (hao, commit e impronta fissati da metal-pezzi.sh). OFFSET è l'imageOffset di una
cornice del rapporto (esadecimale), cioè l'indirizzo di ritorno meno l'inizio dell'immagine. Per ognuno scrive la
funzione che lo contiene (dai simboli locali del file .symbols), le istruzioni prima del ritorno con capstone, e per
ogni indirizzo che si legge (chiamate, memoria relativa a rip) a chi appartiene e che puntatore c'è scritto nella cache.
Un puntatore 0 è un simbolo debole che nessuna libreria dà. Nessun byte di Apple esce da qui: solo nomi e istruzioni.
"""
import bisect
import mmap
import importlib.util
import struct
import sys
from pathlib import Path

import capstone


def carica_dsc(percorso):
    spec = importlib.util.spec_from_file_location("dsc", percorso)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Simboli:
    """Simboli locali (file .symbols) ed esportati, per immagine."""

    def __init__(self, cache, cartella, arch):
        self.cache, self.per_immagine = cache, {}
        self.locali = {}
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
        # senza il file .symbols: gli inizi delle funzioni (LC_FUNCTION_STARTS), chiamati «funzione_+0x...»
        fs = img.command(0x26)
        if fs is not None:
            o, n = struct.unpack_from("<II", fs, 8)
            dati, at, a = img.linkedit(o, n), 0, base
            while at < len(dati) and dati[at]:
                v, at = uleb(dati, at)
                a += v
                tab.append((a, f"funzione_{img.path.rsplit('/', 1)[-1]}+{a - base:#x}"))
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
        tab.sort()
        # a parità di indirizzo vince il nome vero (esportato o locale) sull'inizio di funzione
        tab = [t for i, t in enumerate(tab) if not (t[1].startswith('funzione_') and ((i + 1 < len(tab) and tab[i + 1][0] == t[0]) or (i and tab[i - 1][0] == t[0])))]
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

    def inizio(self, ind):
        img = self.cache.image_at(ind)
        tab, chiavi = self.di(img)
        i = bisect.bisect_right(chiavi, ind) - 1
        return tab[i] if i >= 0 else (ind - 256, "?")


def uleb(d, at):
    v = sh = 0
    while True:
        b = d[at]
        at += 1
        v |= (b & 0x7F) << sh
        sh += 7
        if b < 0x80:
            return v, at


def leggi_puntatore(cache, ind):
    try:
        return cache.pointer(ind)
    except Exception as e:  # noqa: BLE001
        return f"non letto ({e})"


def main(argv):
    dsc = carica_dsc(argv[1])
    cache = dsc.Cache(argv[2], argv[3])
    sim = Simboli(cache, argv[2], argv[3])
    if argv[4] == "cache":
        inizi = []
        for o in argv[5:]:
            a = cache.base + int(o, 16)
            im = cache.image_at(a)
            if im is None:
                print(f"c+{int(o, 16):#x}: fuori dalle immagini della cache")
                continue
            t = next(s for s in im.segments if s.name == "__TEXT")
            print(f"c+{int(o, 16):#x} = {im.path} +{a - t.vmaddr:#x}: {sim.nome(a)}")
            inizi.append((im.path, a - t.vmaddr))
        for path, off in inizi:
            main(argv[:4] + [path, f"{off:x}"])
        return 0
    if argv[4] not in [p for _a, p in cache.image_list]:
        argv[4] = next((p for _a, p in cache.image_list if p.rsplit("/", 1)[-1] == argv[4].rsplit("/", 1)[-1]), argv[4])
    img = cache.image(argv[4])
    text = next(s for s in img.segments if s.name == "__TEXT")
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    md.skipdata = True
    print(f"immagine {img.path.rsplit('/', 1)[-1]}, inizio {text.vmaddr:#x}, simboli locali {'sì' if sim.locali else 'no'}")
    for o in argv[5:]:
        rit = text.vmaddr + int(o, 16)
        f0, fn = sim.inizio(rit)
        print(f"\n== ritorno +{int(o, 16):#x}: {fn}+{rit - f0}")
        da = max(f0, rit - 200)
        codice = cache.read(f0, rit + 24 - f0)
        righe = []
        for ins in md.disasm(codice, f0):
            if ins.address > rit + 16:
                break
            note = []
            if ins.group(capstone.x86.X86_GRP_CALL) or ins.group(capstone.x86.X86_GRP_JUMP):
                for op in ins.operands:
                    if op.type == capstone.x86.X86_OP_IMM:
                        note.append(f"-> {sim.nome(op.imm) or hex(op.imm)}")
            for op in ins.operands:
                if op.type == capstone.x86.X86_OP_MEM and op.mem.base == capstone.x86.X86_REG_RIP:
                    a = ins.address + ins.size + op.mem.disp
                    p = leggi_puntatore(cache, a) if cache.mapped(a, 8) else "fuori dalla cache"
                    pn = sim.nome(p) if isinstance(p, int) and p else None
                    note.append(f"[{a:#x} {sim.nome(a) or ''}] = {p if not isinstance(p, int) else hex(p)} {pn or ''}".rstrip())
            segno = "   <== ritorno" if ins.address + ins.size == rit else ("   <== qui (se è il punto della caduta)" if ins.address == rit else "")
            righe.append((ins.address, ins.mnemonic, ins.op_str, f"  +{ins.address - f0:5d}  {ins.mnemonic} {ins.op_str}  {'; '.join(note)}{segno}"))
        for a, m, ops, r in righe:
            if a >= da:
                print(r[:300])
        chiamate = [(m, ops, r) for a, m, ops, r in righe if m == "call"]
        print(f"   ({len(chiamate)} chiamate nella funzione fino al ritorno; quelle per registro o memoria:)")
        for m, ops, r in chiamate:
            if not ops.startswith("0x"):
                print("   " + r.strip()[:240])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
