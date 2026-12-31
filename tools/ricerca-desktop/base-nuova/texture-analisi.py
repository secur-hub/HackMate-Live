"""F41d: che cosa controllano, prima di fermarsi, le funzioni delle texture dei rapporti d'arresto (solo testo).

    texture-analisi.py DSC_PY CARTELLA_CACHE ARCH [--immagine PERCORSO | --file FILE_MACHO] FUNZIONE... [...]

Una FUNZIONE è un pezzo del nome (come lo scrivono i simboli, anche C++ storpiato: basta un pezzo, per esempio
GetMTLTexture), con dopo, se serve, «@OFFSET» (decimale, come nei rapporti: «GetMTLTexture@1605») per vedere le
istruzioni attorno a quel punto, oppure «=nomi» per avere solo i testi, i selettori e le chiamate (funzioni grandi).
--immagine sceglie un'immagine della cache di dyld della copia; --file un Mach-O a sé (il driver Metal ricostruito che
sta nel disco). DSC_PY è dsc.py di cache-dylib (hao, commit e impronta fissati da metal-pezzi.sh).

Per ogni funzione trovata scrive una riga per ogni cosa che conta per capire i controlli: le chiamate (con il nome; per
objc_msgSend e i suoi stub il selettore), i testi e i selettori letti (cstring, CFString, selref), i confronti con un
numero (cmp/test: i valori dei formati, degli usi e dei modi), i salti condizionati con la loro destinazione. Attorno a
un OFFSET al massimo 48 istruzioni. Nessun byte di Apple esce da qui: solo nomi, testi, numeri e poche istruzioni.
"""
import bisect
import importlib.util
import mmap
import re
import struct
import sys
from pathlib import Path

import capstone
from capstone import x86

MAX_RIGHE = 700


def carica_dsc(percorso):
    spec = importlib.util.spec_from_file_location("dsc", percorso)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def stampabile(b):
    try:
        s = b.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if not s or any(ord(c) < 32 and c not in "\n\t" for c in s):
        return None
    return s.replace("\n", "\\n")[:220]


class Spazio:
    """Interfaccia comune: read, puntatore, mappato, testo C, sezioni, simboli."""

    def sezione_di(self, ind):
        for s in self.sezioni:
            if s[1] <= ind < s[2]:
                return s[0]
        return None

    def testo_c(self, ind):
        try:
            b = self.read(ind, 240)
        except Exception:  # noqa: BLE001
            return None
        e = b.find(b"\0")
        return stampabile(b[:e]) if e > 0 else None

    def cfstring(self, ind):
        # struttura CFString costante: isa, flag, puntatore ai caratteri, lunghezza
        try:
            fl = struct.unpack("<Q", self.read(ind + 8, 8))[0]
            p = self.puntatore(ind + 16)
            n = struct.unpack("<Q", self.read(ind + 24, 8))[0]
        except Exception:  # noqa: BLE001
            return None
        if not isinstance(p, int) or not 0 < n < 4096:
            return None
        try:
            utf16 = (fl & 0xFFFF) == 0x07D0
            b = self.read(p, min(n * (2 if utf16 else 1), 240))
        except Exception:  # noqa: BLE001
            return None
        if utf16:
            return b.decode("utf-16le", "replace").replace("\n", "\\n")[:220]
        return stampabile(b) if b else None

    def significato(self, ind):
        """Che cosa c'è a IND letto come dato: selettore, CFString, testo, puntatore a qualcosa di nominato."""
        sez = self.sezione_di(ind) or ""
        if "selref" in sez:
            p = self.puntatore(ind)
            t = self.testo_c(p) if isinstance(p, int) else None
            return f"@selector({t})" if t else None
        if "cfstring" in sez:
            t = self.cfstring(ind)
            return f'@"{t}"' if t is not None else None
        if any(k in sez for k in ("cstring", "methname", "classname", "const", "oslogstring", "objc_methtype")):
            t = self.testo_c(ind)
            if t:
                return f'"{t}"'
        if "classref" in sez or "superref" in sez or "got" in sez or "la_symbol" in sez:
            p = self.puntatore(ind)
            if isinstance(p, int) and p:
                n = self.nome(p)
                return f"-> {n}" if n else f"-> {p:#x}"
            n = self.legame(ind)
            return f"-> {n}" if n else None
        n = self.nome(ind)
        if n:
            return n
        t = self.testo_c(ind)
        return f'"{t}"' if t and len(t) > 3 else None


class SpazioCache(Spazio):
    def __init__(self, dsc, cartella, arch, percorso):
        self.cache = dsc.Cache(cartella, arch)
        self.img = self.cache.image(percorso)
        self.sezioni = []
        for seg in self.img.segments:
            for s in seg.sections:
                self.sezioni.append((f"{s.segment},{s.name}", s.addr, s.end))
        self._simboli_locali(cartella, arch)

    def _simboli_locali(self, cartella, arch):
        tab = []
        text = next((s for s in self.img.segments if s.name == "__TEXT"), None)
        base = text.vmaddr if text else self.img.address
        for nome, (flags, val) in self.img.exports().items():
            if isinstance(val, int) and not (flags & 0x18):
                tab.append((base + val, nome))
        f = Path(cartella) / f"dyld_shared_cache_{arch}.symbols"
        if f.is_file():
            fh = f.open("rb")
            d = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
            off, size = struct.unpack_from("<QQ", d, 0x48)
            if off:
                info = memoryview(d)[off:off + size]
                nl_off, nl_n, st_off, st_size, en_off, en_n = struct.unpack_from("<6I", info, 0)
                for i in range(en_n):
                    dyoff, start, n = struct.unpack_from("<QII", info, en_off + i * 16)
                    if dyoff in (self.img.address, self.img.address - self.cache.base):
                        for k in range(start, start + n):
                            strx, typ, sect, desc, val = struct.unpack_from("<IBBHQ", info, nl_off + k * 16)
                            if typ & 0xE0 or (typ & 0x0E) != 0x0E or not val:
                                continue
                            a = st_off + strx
                            s = bytes(info[a:a + 512]).split(b"\0", 1)[0].decode("utf-8", "replace")
                            tab.append((val, s))
                        break
        else:
            print(f"(manca {f.name}: solo i simboli esportati)")
        tab.sort()
        self.tab, self.chiavi = tab, [t[0] for t in tab]
        self._altre = {}

    def read(self, ind, n):
        return self.cache.read(ind, n)

    def mappato(self, ind, n=1):
        return self.cache.mapped(ind, n)

    def puntatore(self, ind):
        try:
            return self.cache.pointer(ind)
        except Exception:  # noqa: BLE001
            return None

    def legame(self, ind):
        return None

    def nome(self, ind):
        if not isinstance(ind, int):
            return None
        if self.img.contains(ind):
            i = bisect.bisect_right(self.chiavi, ind) - 1
            if i < 0:
                return None
            d = ind - self.tab[i][0]
            return self.tab[i][1] + (f"+{d}" if d else "")
        img = self.cache.image_at(ind)
        if img is None:
            return None
        if img.path not in self._altre:
            text = next((s for s in img.segments if s.name == "__TEXT"), None)
            base = text.vmaddr if text else img.address
            t = sorted((base + v, n) for n, (fl, v) in img.exports().items() if isinstance(v, int) and not fl & 0x18)
            self._altre[img.path] = (t, [x[0] for x in t])
        t, k = self._altre[img.path]
        i = bisect.bisect_right(k, ind) - 1
        corto = img.path.rsplit("/", 1)[-1]
        if i < 0:
            return f"{corto}+{ind - img.address:#x}"
        d = ind - t[i][0]
        return f"{corto} {t[i][1]}" + (f"+{d}" if d else "")

    def funzioni(self):
        return self.tab


class SpazioFile(Spazio):
    """Un Mach-O x86_64 a sé (anche dentro un fat), con i suoi simboli e i legami (bind) per nome."""

    def __init__(self, percorso):
        d = Path(percorso).read_bytes()
        if struct.unpack_from(">I", d, 0)[0] == 0xCAFEBABE:
            n = struct.unpack_from(">I", d, 4)[0]
            for i in range(n):
                ct, cs, off, size, al = struct.unpack_from(">IIIII", d, 8 + i * 20)
                if ct == 0x01000007:
                    d = d[off:off + size]
                    break
        assert struct.unpack_from("<I", d, 0)[0] == 0xFEEDFACF, "non è un Mach-O a 64 bit"
        ncmds, = struct.unpack_from("<I", d, 16)
        self.d, self.segmenti, self.sezioni, self.tab, self.legami = d, [], [], [], {}
        at, symtab, chained = 32, None, None
        for _ in range(ncmds):
            cmd, size = struct.unpack_from("<II", d, at)
            if cmd == 0x19:
                nome = d[at + 8:at + 24].rstrip(b"\0").decode()
                vm, vs, fo, fs, mp, ip, ns, fl = struct.unpack_from("<QQQQiiII", d, at + 24)
                self.segmenti.append((nome, vm, vs, fo, fs))
                for i in range(ns):
                    r = at + 72 + i * 80
                    sn = d[r:r + 16].rstrip(b"\0").decode()
                    sg = d[r + 16:r + 32].rstrip(b"\0").decode()
                    a, s = struct.unpack_from("<QQ", d, r + 32)
                    self.sezioni.append((f"{sg},{sn}", a, a + s))
            elif cmd == 0x2:
                symtab = struct.unpack_from("<IIII", d, at + 8)
            elif cmd == 0x80000034:
                chained = struct.unpack_from("<II", d, at + 8)
            elif cmd in (0x22, 0x80000022):
                ro, rs, bo, bs, wo, ws, lo, ls = struct.unpack_from("<8I", d, at + 8)
                self._info = [(bo, bs), (lo, ls)]
            at += size
        self.base = next((s[1] for s in self.segmenti if s[0] == "__TEXT"), 0)
        self.importati = []
        if chained:
            self._fixup(*chained)
        for o, n in getattr(self, "_info", []):
            if n:
                self._bind(o, n)
        if symtab:
            so, sn, stro, strs = symtab
            for k in range(sn):
                strx, typ, sect, desc, val = struct.unpack_from("<IBBHQ", d, so + k * 16)
                if typ & 0xE0 or (typ & 0x0E) != 0x0E or not val:
                    continue
                s = d[stro + strx:stro + strx + 512].split(b"\0", 1)[0].decode("utf-8", "replace")
                self.tab.append((val, s))
        self.tab.sort()
        self.chiavi = [t[0] for t in self.tab]

    def _fixup(self, off, size):
        """Le catene di LC_DYLD_CHAINED_FIXUPS: per ogni puntatore il bersaglio o il nome importato."""
        d = self.d
        ver, starts_off, imports_off, symbols_off, n_imp, fmt, symfmt = struct.unpack_from("<IIIIIII", d, off)
        nomi = []
        for i in range(n_imp):
            if fmt == 1:
                v, = struct.unpack_from("<I", d, off + imports_off + i * 4)
                no = v >> 9
            elif fmt == 2:
                v, = struct.unpack_from("<I", d, off + imports_off + i * 8)
                no = v >> 9
            else:
                v, a = struct.unpack_from("<QQ", d, off + imports_off + i * 16)
                no = v >> 32
            s = d[off + symbols_off + no:off + symbols_off + no + 256].split(b"\0", 1)[0].decode("utf-8", "replace")
            nomi.append(s)
        self.importati = nomi
        so = off + starts_off
        nseg, = struct.unpack_from("<I", d, so)
        self.rebase = {}
        for i in range(nseg):
            o, = struct.unpack_from("<I", d, so + 4 + i * 4)
            if not o:
                continue
            ss = so + o
            size_, page_size, pfmt, seg_off, seg_vm, max_valid, page_count = struct.unpack_from("<IHHQIIH", d, ss)
            for p in range(page_count):
                ps, = struct.unpack_from("<H", d, ss + 22 + p * 2)
                if ps == 0xFFFF:
                    continue
                at = seg_off + p * page_size + ps
                while True:
                    raw, = struct.unpack_from("<Q", d, at)
                    vm = self._vm_da_file(at)
                    if pfmt in (2, 6):  # DYLD_CHAINED_PTR_64 / 64_OFFSET
                        nxt = raw >> 51 & 0xFFF
                        if raw >> 63:
                            self.legami[vm] = nomi[raw & 0xFFFFFF] if (raw & 0xFFFFFF) < len(nomi) else "?"
                        else:
                            t = raw & 0xFFFFFFFFF
                            self.rebase[vm] = t + (self.base if pfmt == 6 else 0)
                        stride = 4
                    else:
                        break
                    if not nxt:
                        break
                    at += nxt * stride

    def _bind(self, off, size):
        """Gli opcode di bind di LC_DYLD_INFO (normali e pigri): indirizzo -> nome importato."""
        d, i, fine = self.d, off, off + size
        seg, ind, nome = 0, 0, "?"

        def uleb():
            nonlocal i
            v = sh = 0
            while True:
                b = d[i]
                i += 1
                v |= (b & 0x7F) << sh
                sh += 7
                if b < 0x80:
                    return v

        def fai():
            if seg < len(self.segmenti):
                self.legami[self.segmenti[seg][1] + ind] = nome
        while i < fine:
            b = d[i]
            i += 1
            op, imm = b & 0xF0, b & 0x0F
            if op in (0x00, 0x10, 0x30, 0x50):
                pass
            elif op == 0x20:
                uleb()
            elif op == 0x40:
                e = d.index(b"\0", i)
                nome = d[i:e].decode("utf-8", "replace")
                i = e + 1
            elif op == 0x60:
                uleb()
            elif op == 0x70:
                seg, ind = imm, uleb()
            elif op == 0x80:
                ind = (ind + uleb()) & 0xFFFFFFFFFFFFFFFF
            elif op == 0x90:
                fai()
                ind += 8
            elif op == 0xA0:
                fai()
                ind += 8 + uleb()
            elif op == 0xB0:
                fai()
                ind += 8 + imm * 8
            elif op == 0xC0:
                n, salto = uleb(), uleb()
                for _ in range(n):
                    fai()
                    ind += 8 + salto
            else:
                break

    def _vm_da_file(self, fo):
        for n, vm, vs, so, fs in self.segmenti:
            if so <= fo < so + fs:
                return vm + fo - so
        return None

    def _fo(self, ind):
        for n, vm, vs, fo, fs in self.segmenti:
            if vm <= ind < vm + min(vs, fs) and n != "__PAGEZERO":
                return fo + ind - vm
        return None

    def read(self, ind, n):
        fo = self._fo(ind)
        if fo is None:
            raise LookupError(f"{ind:#x} fuori dal file")
        return self.d[fo:fo + n]

    def mappato(self, ind, n=1):
        return self._fo(ind) is not None

    def puntatore(self, ind):
        if hasattr(self, "rebase") and ind in self.rebase:
            return self.rebase[ind]
        if ind in self.legami:
            return None
        try:
            raw, = struct.unpack("<Q", self.read(ind, 8))
        except Exception:  # noqa: BLE001
            return None
        if not raw or self.mappato(raw):
            return raw
        for t in (raw & 0xFFFFFFFFF, (raw & 0xFFFFFFFFF) + self.base, raw & 0xFFFFFFFFFFFF):
            if self.mappato(t):
                return t
        return raw

    def legame(self, ind):
        return self.legami.get(ind)

    def nome(self, ind):
        if not isinstance(ind, int) or not self.tab:
            return None
        if ind in self.legami:
            return self.legami[ind]
        if not self.mappato(ind):
            return None
        i = bisect.bisect_right(self.chiavi, ind) - 1
        if i < 0:
            return None
        d = ind - self.tab[i][0]
        if d > 0x40000:
            return None
        return self.tab[i][1] + (f"+{d}" if d else "")

    def funzioni(self):
        return self.tab


def selettore_di_stub(sp, ind, md):
    """objc_msgSend$sel e simili: mov rsi, [rip+selref]; jmp ... Il selettore, se c'è."""
    try:
        b = sp.read(ind, 32)
    except Exception:  # noqa: BLE001
        return None
    for ins in md.disasm(b, ind):
        if ins.mnemonic == "mov" and len(ins.operands) == 2 and ins.operands[0].type == x86.X86_OP_REG \
                and ins.operands[0].reg == x86.X86_REG_RSI and ins.operands[1].type == x86.X86_OP_MEM \
                and ins.operands[1].mem.base == x86.X86_REG_RIP:
            a = ins.address + ins.size + ins.operands[1].mem.disp
            p = sp.puntatore(a)
            t = sp.testo_c(p) if isinstance(p, int) else None
            return t
        break
    return None


def nota_chiamata(sp, ind, md):
    n = sp.nome(ind)
    sez = sp.sezione_di(ind) or ""
    if n and ("objc_msgSend$" in n or n.startswith("_objc_msgSend$")):
        return n
    if "stubs" in sez or n is None:
        s = selettore_di_stub(sp, ind, md)
        if s:
            return f"objc_msgSend [{s}]" + (f" ({n})" if n else "")
        # stub di libreria: jmp [rip+got]
        try:
            ins = next(md.disasm(sp.read(ind, 16), ind))
            if ins.mnemonic == "jmp" and ins.operands and ins.operands[0].type == x86.X86_OP_MEM \
                    and ins.operands[0].mem.base == x86.X86_REG_RIP:
                a = ins.address + ins.size + ins.operands[0].mem.disp
                pp = sp.puntatore(a)
                g = sp.legame(a) or (sp.nome(pp) if isinstance(pp, int) and pp else None)
                if g:
                    return f"{g} (stub)"
        except Exception:  # noqa: BLE001
            pass
    return n or hex(ind)


def analizza(sp, md, nome_f, inizio, fine, centro, solo_nomi):
    try:
        codice = sp.read(inizio, fine - inizio)
    except Exception as e:  # noqa: BLE001
        print(f"   non letta: {e}")
        return
    righe, finestra = [], []
    ultimo_sel = None
    for ins in md.disasm(codice, inizio):
        off = ins.address - inizio
        note = []
        if ins.group(x86.X86_GRP_CALL) or ins.group(x86.X86_GRP_JUMP):
            for op in ins.operands:
                if op.type == x86.X86_OP_IMM:
                    if ins.mnemonic.startswith("j") and inizio <= op.imm < fine:
                        note.append(f"-> +{op.imm - inizio}")
                    else:
                        c = nota_chiamata(sp, op.imm, md)
                        if c.startswith("objc_msgSend") and ultimo_sel and "[" not in c:
                            c += f" [{ultimo_sel}]"
                        note.append(f"-> {c}")
                elif op.type == x86.X86_OP_MEM and op.mem.base == x86.X86_REG_RIP:
                    a = ins.address + ins.size + op.mem.disp
                    pp = sp.puntatore(a)
                    g = sp.legame(a) or (sp.nome(pp) if isinstance(pp, int) and pp else None) or sp.significato(a)
                    c = str(g)
                    if "objc_msgSend" in c and ultimo_sel:
                        c += f" [{ultimo_sel}]"
                    note.append(f"-> [{c}]")
        for op in ins.operands:
            if op.type == x86.X86_OP_MEM and op.mem.base == x86.X86_REG_RIP and not (
                    ins.group(x86.X86_GRP_CALL) or ins.group(x86.X86_GRP_JUMP)):
                a = ins.address + ins.size + op.mem.disp
                s = sp.significato(a) if ins.mnemonic != "lea" else (sp.significato(a) or sp.testo_c(a))
                if s:
                    note.append(str(s))
                    if s.startswith("@selector("):
                        ultimo_sel = s[10:-1]
        interessante = bool(note)
        if ins.mnemonic in ("cmp", "test") and any(op.type == x86.X86_OP_IMM for op in ins.operands):
            interessante = True
        if ins.mnemonic.startswith("j") and ins.mnemonic != "jmp" and not solo_nomi:
            interessante = True
        if ins.mnemonic in ("ud2", "int3", "hlt"):
            interessante = True
        riga = f"   +{off:5d}  {ins.mnemonic} {ins.op_str}" + (f"   ; {'; '.join(note)}" if note else "")
        if centro is not None and abs(off - centro) <= 160:
            finestra.append((off, riga + ("   <== ritorno" if off + ins.size == centro else "")))
        if interessante and (not solo_nomi or note):
            righe.append(riga[:300])
        if ins.mnemonic == "ret" and centro is None and off + ins.size >= len(codice) - 1:
            break
    print(f"   {len(righe)} righe utili")
    for r in righe[:MAX_RIGHE]:
        print(r)
    if len(righe) > MAX_RIGHE:
        print(f"   ... altre {len(righe) - MAX_RIGHE} righe")
    if finestra:
        print(f"   -- attorno a +{centro} (istruzioni, al massimo 48) --")
        prima = [f for f in finestra if f[0] < centro][-36:]
        dopo = [f for f in finestra if f[0] >= centro][:12]
        for _, r in prima + dopo:
            print(r[:300])


def main(argv):
    dsc = carica_dsc(argv[1])
    cartella, arch = argv[2], argv[3]
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    sp = None
    i = 4
    while i < len(argv):
        a = argv[i]
        if a in ("--immagine", "--file"):
            try:
                sp = SpazioCache(dsc, cartella, arch, argv[i + 1]) if a == "--immagine" else SpazioFile(argv[i + 1])
                print(f"\n######## {argv[i + 1].rsplit('/', 1)[-1]}: {len(sp.funzioni())} simboli")
            except Exception as e:  # noqa: BLE001
                print(f"\n######## {argv[i + 1]}: non letto ({e})")
                sp = None
            i += 2
            continue
        i += 1
        if sp is None:
            continue
        if a.startswith("+0x"):  # un indirizzo di ritorno come scostamento nell'immagine (rapporti d'arresto): la funzione e le istruzioni attorno
            base = next((seg[1] for seg in getattr(sp, "segmenti", []) if seg[0] == "__TEXT"), None)
            if base is None:
                base = next((sg.vmaddr for sg in sp.img.segments if sg.name == "__TEXT"), 0)
            rit = base + int(a[1:], 16)
            print(f"\n== ritorno {a}: {sp.nome(rit) or '?'} (senza simboli locali: il nome è quello esportato prima)")
            # un punto di partenza da cui le istruzioni arrivano esatte all'indirizzo di ritorno
            ini = None
            for st in range(rit - 420, rit - 60):
                try:
                    fine = [i.address + i.size for i in md.disasm(sp.read(st, rit - st + 16), st)]
                except Exception:  # noqa: BLE001
                    break
                if rit in fine:
                    ini = st
                    break
            if ini is None:
                print("   istruzioni non allineate")
                continue
            vecchio = MAX_RIGHE
            globals()["MAX_RIGHE"] = 0
            analizza(sp, md, a, ini, rit + 96, rit - ini, False)
            globals()["MAX_RIGHE"] = vecchio
            continue
        m = re.fullmatch(r"(.+?)(?:@(\d+))?(=nomi|=elenco)?", a)
        pat, centro, modo = m.group(1), m.group(2), m.group(3)
        tab = sp.funzioni()
        if modo == "=elenco":  # solo i nomi dei simboli che contengono il pezzo
            trovati = sorted({n for _, n in tab if pat in n})
            print(f"\n== simboli con «{pat}»: {len(trovati)}")
            for n in trovati[:150]:
                print("   " + n[:200])
            continue
        trovati = [(k, a2, n) for k, (a2, n) in enumerate(tab) if pat in n]
        # gli stessi indirizzi con più nomi: uno solo
        visti = set()
        trovati = [t for t in trovati if not (t[1] in visti or visti.add(t[1]))]
        print(f"\n== {pat}: {len(trovati)} funzioni")
        for k, ind, n in trovati[:6]:
            succ = next((tab[j][0] for j in range(k + 1, len(tab)) if tab[j][0] > ind), ind + 0x4000)
            fine = min(succ, ind + 0x8000)
            print(f"\n-- {n} ({fine - ind} byte)")
            analizza(sp, md, n, ind, fine, int(centro) if centro else None, modo == "=nomi")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
