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
  --campi  (facoltativo) chi scrive e chi legge i campi del contesto di disegno vicini al puntatore nullo: simboli
           dell'immagine (LC_SYMTAB o simboli locali della cache), scritture che coprono +0x248 e +0x56b in tutta
           QuartzCore, le condizioni e le chiamate (selettori Objective-C per nome) prima di ogni scrittura, i
           selettori usati dalle funzioni di CA::OGL::MetalContext
  --chiamanti (facoltativo) chi chiama finalize/add_backdrop_invalidations, invalidate_backdrop_shapes,
           added_all_contexts e prepare_layers_roi (con le condizioni prima di ogni chiamata, fino alle funzioni
           esportate), le funzioni esportate sui backdrop, chi usa le stringhe dell'occlusione, e quali funzioni
           esportate di QuartzCore chiamano SkyLight e CoreDisplay (con le condizioni per quelle dei backdrop)

Rapporto solo testo, a parole: nomi di funzioni esportate, registri, distanze e numeri. Nessun byte e nessuna riga di
codice di Apple. Serve capstone (pip).
"""
import argparse
import importlib.util
import re
import struct
import subprocess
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


# ---- --campi: chi scrive i campi del contesto di disegno vicini al puntatore nullo ------------------------------------
LC_SYMTAB = 0x2
LC_FUNCTION_STARTS = 0x26
TAGLIE = {"byte": 1, "word": 2, "dword": 4, "qword": 8, "tbyte": 10, "xmmword": 16, "ymmword": 32, "zmmword": 64}
MEMORIA = re.compile(r"(?:(\w+) ptr )?\[([a-z0-9]+)(?: \+ ([a-z0-9]+)\*(\d))?(?: ([+-]) (0x[0-9a-f]+|\d+))?\]")
NON_SCRIVONO = ("test", "cmp", "bt", "ucomis", "comis", "prefetch", "push", "call", "jmp", "nop")
CAMPI = {0x248: "vettore letto al crash", 0x218: "conteggio letto al crash (4 byte)", 0x240: "campo prima",
         0x250: "campo dopo", 0x258: "campo dopo ancora"}
# funzioni raccontate per intero (chiamate e condizioni), se il nome contiene una di queste parti
RACCONTA = ("Update::finalize_backdrop_invalidations", "Update::add_backdrop_invalidations", "prepare_layers_roi(")
BIT = 0x56b
# funzioni esterne con cui un framework può scegliere per modello, scheda o preferenza
IDENTITA = re.compile(r"sysctl|IORegistryEntry|IOServiceMatching|IOServiceGetMatching|IOServiceNameMatching|MGCopyAnswer|"
                      r"MGGet|CFPreferencesCopy|CFPreferencesGet|os_variant|getenv|IOPlatform|board|MTLCreateSystemDefault|"
                      r"MTLCopyAllDevices")
OBIETTIVO = 0x248
ARG_REG = ("rdi", "rsi", "rdx", "rcx", "r8", "r9")
# --chiamanti: funzioni esportate raccontate per intero con gli argomenti (nome esatto)
RACCONTA_CH = ("_CARenderUpdateClipBackdropInvalidations", "_CARenderUpdateClipBackdropInvalidations2",
               "_CARenderUpdateSetWillClipBackdrops", "_CARenderUpdateAddedAllContexts", "_CARenderUpdateAddedAllContexts2",
               "_CARenderUpdateAddedAllContextsWithOptions", "_CARenderUpdateFinish", "_CARenderUpdateSetSkipsBackdropCollect",
               "_CARenderUpdateInvalidateBackdrops", "_CARenderBackdropCollect", "_CARenderUpdateSetFlattenBackdrops",
               "_CARenderUpdateSetRegionAndInvalidateBackdrops", "_CARenderUpdateGetBackdropLayerCount",
               "_CARenderUpdateGetWindowServerAwareBackdropCount")
# --chiamanti: le funzioni di cui si cercano i chiamanti, e le altre immagini che chiamano QuartzCore
OBIETTIVI_CH = ("Update::finalize_backdrop_invalidations", "Update::add_backdrop_invalidations()",
                "Update::invalidate_backdrop_shapes(", "OGL::prepare_layers_roi(", "Update::added_all_contexts")
ALTRE_IMMAGINI = ("/System/Library/PrivateFrameworks/SkyLight.framework/Versions/A/SkyLight",
                  "/System/Library/Frameworks/CoreDisplay.framework/Versions/A/CoreDisplay")
STRINGHE_CH = (b"OCCLUSION", b"Occlusion", b"occlusion", b"BACKDROP", b"DIRTY_REGIONS")


def uleb(data, at):
    v = sh = 0
    while True:
        b = data[at]
        at += 1
        v |= (b & 0x7f) << sh
        sh += 7
        if b < 0x80:
            return v, at


class Campi:
    def __init__(self, c, img, inizio, pc, ins, descrivi, mem):
        self.c, self.img, self.inizio_crash, self.pc, self.ins_crash = c, img, inizio, pc, ins
        self.descrivi, self.mem = descrivi, mem
        self.testo = img.section("__text", "__TEXT")
        self.stub_objc = img.section("__objc_stubs", "__TEXT")
        self.stub_c = [x for x in (img.section("__stubs", "__TEXT"), img.section("__auth_stubs", "__TEXT")) if x]
        self.chiamate = {}    # destinazione nel testo -> [(funzione, indirizzo della chiamata)] (--chiamanti)
        self.stringhe = {}    # indirizzo di una stringa cercata -> testo (--chiamanti)
        self.usi_stringhe = {}  # testo -> {funzione: n}
        self.da_nominare = []   # --nomi: distanze dall'inizio di QuartzCore da chiamare per nome
        self.nomi = {}        # indirizzo -> nome grezzo (simboli dell'immagine)
        self.altri = {}       # indirizzo -> nome esportato (altre immagini)
        self.esportati_visti = set()
        self.leggibili = {}   # nome grezzo -> nome leggibile (c++filt)
        self.md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)

    # -- simboli --
    def carica_simboli(self):
        img, c, t = self.img, self.c, self.testo
        body = img.command(LC_SYMTAB)
        nsyms = 0
        if body:
            symoff, nsyms, stroff, _ = struct.unpack_from("<IIII", body, 8)
            seg = next(s for s in img.segments if s.name == "__LINKEDIT")
            base = seg.vmaddr + stroff - seg.fileoff
            try:
                tab = img.linkedit(symoff, nsyms * 16)
            except Exception as e:  # noqa: BLE001
                print(f"  LC_SYMTAB non leggibile: {e}")
                tab = b""
            for i in range(len(tab) // 16):
                strx, tipo, _, _, val = struct.unpack_from("<IBBHQ", tab, i * 16)
                if tipo & 0xe0 or (tipo & 0x0e) != 0x0e or not (t.addr <= val < t.end):
                    continue
                try:
                    n = c.cstring(base + strx, 600).decode("utf-8", "replace")
                except Exception:  # noqa: BLE001
                    continue
                if n and (val not in self.nomi or self.nomi[val].startswith("ltmp")):
                    self.nomi[val] = n
        print(f"  LC_SYMTAB di {Path(img.path).name}: {nsyms} voci, {len(self.nomi)} nel testo")
        if len(self.nomi) < 2000:
            self.simboli_locali()
        try:
            for n, (fl, v) in img.exports().items():
                if isinstance(v, int) and not (fl & 0x18):
                    self.nomi.setdefault(img.address + v, n)
        except Exception:  # noqa: BLE001
            pass
        # inizi delle funzioni senza nome (LC_FUNCTION_STARTS): solo per i confini
        self.inizi = set(self.nomi)
        body = img.command(LC_FUNCTION_STARTS)
        if body:
            off, size = struct.unpack_from("<II", body, 8)
            try:
                data = img.linkedit(off, size)
                testo_seg = next(s for s in img.segments if s.name == "__TEXT")
                a, at = testo_seg.vmaddr, 0
                while at < len(data):
                    d, at = uleb(data, at)
                    if not d:
                        break
                    a += d
                    self.inizi.add(a)
            except Exception as e:  # noqa: BLE001
                print(f"  LC_FUNCTION_STARTS non leggibile: {e}")
        self.ordinati = sorted(a for a in self.inizi if t.addr <= a < t.end)
        print(f"  funzioni: {len(self.ordinati)} (con nome {len(self.nomi)})")
        self.demangla(list(self.nomi.values()))

    def simboli_locali(self):
        """il blocco dei simboli locali della cache (dyld_cache_local_symbols_info), se c'è nel file principale"""
        c = self.c
        try:
            principale = next(iter(c.files))
            testa = c._file(principale, 0, 0x60)
            off, size = struct.unpack_from("<QQ", testa, 0x48)
            if not off or not size:
                print("  simboli locali della cache: assenti nel file principale")
                return
            info = c._file(principale, off, 24)
            nl_off, nl_n, st_off, st_size, en_off, en_n = struct.unpack("<6I", info)
            voci = c._file(principale, off + en_off, en_n * 16)
            dist = self.img.address - c.base
            trovato = None
            for i in range(en_n):
                d, ini, n = struct.unpack_from("<QII", voci, i * 16)
                if d == dist:
                    trovato = (ini, n)
                    break
            if trovato is None:
                voci = c._file(principale, off + en_off, en_n * 12)
                for i in range(en_n):
                    d, ini, n = struct.unpack_from("<III", voci, i * 12)
                    if d == dist:
                        trovato = (ini, n)
                        break
            if trovato is None:
                print(f"  simboli locali della cache: {en_n} immagini, questa non c'è")
                return
            ini, n = trovato
            tab = c._file(principale, off + nl_off + ini * 16, n * 16)
            stringhe = c._file(principale, off + st_off, st_size)
            prima = len(self.nomi)
            for i in range(n):
                strx, tipo, _, _, val = struct.unpack_from("<IBBHQ", tab, i * 16)
                if tipo & 0xe0 or not (self.testo.addr <= val < self.testo.end):
                    continue
                e = stringhe.find(b"\0", strx)
                self.nomi.setdefault(val, stringhe[strx:e].decode("utf-8", "replace"))
            print(f"  simboli locali della cache: {n} voci per questa immagine, {len(self.nomi) - prima} nuovi")
        except Exception as e:  # noqa: BLE001
            print(f"  simboli locali della cache non leggibili: {e}")

    def demangla(self, nomi):
        grezzi = [n[1:] if n.startswith("__Z") else n for n in nomi]
        try:
            r = subprocess.run(["c++filt"], input="\n".join(grezzi), capture_output=True, text=True, timeout=120)
            fuori = r.stdout.split("\n")
            for n, f in zip(nomi, fuori):
                self.leggibili[n] = f
        except Exception:  # noqa: BLE001
            pass

    def leggibile(self, n, lungo=150):
        f = self.leggibili.get(n, n)
        f = re.sub(r"std::__1::", "std::", f)
        return f if len(f) <= lungo else f[:lungo] + "..."

    def funzione_di(self, a):
        import bisect
        i = bisect.bisect_right(self.ordinati, a) - 1
        if i < 0:
            return None, None
        ini = self.ordinati[i]
        fine = self.ordinati[i + 1] if i + 1 < len(self.ordinati) else self.testo.end
        return ini, fine

    def nome_funzione(self, ini):
        n = self.nomi.get(ini)
        return self.leggibile(n) if n else f"QuartzCore+{ini - self.img.address:#x} (senza nome)"

    def nome_di(self, a):
        if a in self.nomi:
            return self.leggibile(self.nomi[a], 110)
        if self.stub_objc and self.stub_objc.addr <= a < self.stub_objc.end:
            s = self.selettore_stub(a)
            return f"objc_msgSend [{s}]" if s else "objc_msgSend (stub)"
        if a in self.altri:
            return self.leggibile(self.altri[a], 110)
        for st in self.stub_c:
            if st.addr <= a < st.end:
                dest = self.dest_stub(a)
                return f"{self.nome_di(dest)} (stub)" if dest is not None and dest != a else "stub"
        im = self.c.image_at(a)
        if im is None:
            return f"{a:#x}"
        if im.path not in self.esportati_visti:
            self.esportati_visti.add(im.path)
            try:
                for n, (fl, v) in im.exports().items():
                    if isinstance(v, int) and not (fl & 0x18):
                        self.altri.setdefault(im.address + v, n)
            except Exception:  # noqa: BLE001
                pass
            if a in self.altri:
                self.demangla([self.altri[a]])
                return self.leggibile(self.altri[a], 110)
        if im is self.img:
            ini, _ = self.funzione_di(a)
            if ini is not None and ini != a:
                return f"{self.nome_funzione(ini)}+{a - ini:#x}"
            return self.nome_funzione(a)
        return f"{Path(im.path).name}+{a - im.address:#x}"

    def selettore_a(self, cella, lea):
        """il nome del selettore da una selref (mov) o da una stringa (lea)"""
        try:
            dest = cella if lea else self.c.pointer(cella)
            s = self.c.cstring(dest, 200).decode("ascii")
        except Exception:  # noqa: BLE001
            return None
        return s if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_:]*", s) else None

    def selettore_stub(self, a):
        try:
            for (ia, isz, mn, op) in self.md.disasm_lite(self.c.read(a, 16), a):
                m = re.match(r"rsi, (qword ptr )?\[rip ([+-]) (0x[0-9a-f]+)\]", op)
                if m and mn in ("mov", "lea"):
                    d = int(m.group(3), 16) * (1 if m.group(2) == "+" else -1)
                    return self.selettore_a(ia + isz + d, mn == "lea")
                break
        except Exception:  # noqa: BLE001
            pass
        return None

    def dest_stub(self, a):
        """la destinazione di uno stub C (jmp [rip+x] o jmp diretto, come lo lascia la cache)"""
        try:
            for (ia, isz, mn, op) in self.md.disasm_lite(self.c.read(a, 16), a):
                if mn == "jmp":
                    return self.dest_chiamata(ia, isz, op)
                break
        except Exception:  # noqa: BLE001
            pass
        return None

    def dest_chiamata(self, ia, isz, op):
        if re.fullmatch(r"0x[0-9a-f]+", op):
            return int(op, 16)
        m = re.fullmatch(r"qword ptr \[rip ([+-]) (0x[0-9a-f]+)\]", op)
        if m:
            cella = ia + isz + int(m.group(2), 16) * (1 if m.group(1) == "+" else -1)
            try:
                return self.c.pointer(cella)
            except Exception:  # noqa: BLE001
                return None
        return None

    # -- passata su tutto il testo --
    def passa(self):
        t = self.testo
        print(f"  testo {t.size:#x} byte: lettura")
        dati = self.c.read(t.addr, t.size)
        self.scritte = []   # (funzione, indirizzo, mnemonico, op, campo, taglia, base)
        self.lette = {}     # campo -> {funzione: n}
        self.indirizzi = [] # lea [x+0x248]
        self.bit = []       # scritture che coprono 0x56b
        self.bit_letto = {} # funzione -> n (test [x+0x56b], 4)
        self.selettori = {} # funzione -> {selettore: n}
        self.esterne = {}   # funzione esterna di identità o preferenze -> funzioni di QuartzCore che la chiamano
        n_ins = 0
        for k, ini in enumerate(self.ordinati):
            fine = self.ordinati[k + 1] if k + 1 < len(self.ordinati) else t.end
            ultimo_sel = None
            for (ia, isz, mn, op) in self.md.disasm_lite(dati[ini - t.addr:fine - t.addr], ini):
                n_ins += 1
                if mn in ("call", "jmp") and op.startswith("0x"):
                    dest = int(op, 16)
                    if t.addr <= dest < t.end and (mn == "call" or (dest in self.inizi and not ini <= dest < fine)):
                        self.chiamate.setdefault(dest, []).append((ini, ia))
                if self.stringhe and mn == "lea" and "[rip" in op:
                    m = re.search(r"\[rip ([+-]) (0x[0-9a-f]+)\]", op)
                    if m:
                        dest = ia + isz + int(m.group(2), 16) * (1 if m.group(1) == "+" else -1)
                        if dest in self.stringhe:
                            d = self.usi_stringhe.setdefault(self.stringhe[dest], {})
                            d[ini] = d.get(ini, 0) + 1
                if op.startswith("rsi, ") and "rip" in op and mn in ("mov", "lea"):
                    m = re.match(r"rsi, (qword ptr )?\[rip ([+-]) (0x[0-9a-f]+)\]", op)
                    if m:
                        d = int(m.group(3), 16) * (1 if m.group(2) == "+" else -1)
                        ultimo_sel = self.selettore_a(ia + isz + d, mn == "lea")
                elif mn == "call" or (mn == "jmp" and "rip" in op):
                    dest = self.dest_chiamata(ia, isz, op)
                    if dest is not None and not (t.addr <= dest < t.end) and not (
                            self.stub_objc and self.stub_objc.addr <= dest < self.stub_objc.end):
                        nd = self.nome_di(dest)
                        if IDENTITA.search(nd):
                            self.esterne.setdefault(nd, set()).add(ini)
                    sel = None
                    if dest is not None and self.stub_objc and self.stub_objc.addr <= dest < self.stub_objc.end:
                        sel = self.selettore_stub(dest)
                    elif ultimo_sel and dest is not None:
                        sel = ultimo_sel if "objc_msgSend" in (self.altri.get(dest) or self.nome_di(dest)) else None
                    if sel:
                        d = self.selettori.setdefault(ini, {})
                        d[sel] = d.get(sel, 0) + 1
                    ultimo_sel = None
                if "0x2" not in op and "0x5" not in op:
                    continue
                for j, m in enumerate(MEMORIA.finditer(op)):
                    if not m.group(6) or m.group(5) != "+" or m.group(2) == "rip":
                        continue
                    disp = int(m.group(6), 0)
                    taglia = TAGLIE.get(m.group(1) or "", 8)
                    primo = op.startswith(m.group(0))
                    if mn.startswith("lea"):
                        if disp in (0x240, 0x248):
                            self.indirizzi.append((ini, ia, disp, m.group(2)))
                        continue
                    scrive = primo and not mn.startswith(NON_SCRIVONO)
                    for campo in CAMPI:
                        if disp <= campo < disp + taglia:
                            if scrive:
                                self.scritte.append((ini, ia, mn, op, campo, taglia, m.group(2), disp))
                            else:
                                d = self.lette.setdefault(campo, {})
                                d[ini] = d.get(ini, 0) + 1
                    if disp <= BIT < disp + taglia:
                        if scrive:
                            self.bit.append((ini, ia, mn, op))
                        elif mn == "test":
                            self.bit_letto[ini] = self.bit_letto.get(ini, 0) + 1
        print(f"  istruzioni: {n_ins}")
        self.dati = dati

    def parole(self, ia, isz, mn, op):
        """un'istruzione a parole (solo chiamate, confronti, salti condizionati, scritture del campo)"""
        if mn == "call":
            dest = self.dest_chiamata(ia, isz, op)
            return f"chiamata a {self.nome_di(dest)}" if dest is not None else f"chiamata indiretta ({op.split(',')[0]})"
        if mn in ("test", "cmp"):
            return f"confronto ({mn}) {op}"
        if mn.startswith("j") and mn != "jmp":
            dest = int(op, 16) if re.fullmatch(r"0x[0-9a-f]+", op) else None
            return f"salto condizionato ({mn})" + (f" a +{dest - self.ini_cor:#x}" if dest else "")
        if getattr(self, "dettaglio", False):
            # gli argomenti preparati prima delle chiamate, le uscite, i salti e le scritture a +0x56b/+0x218/+0x248
            parti = [x.strip() for x in op.split(",", 1)]
            if mn == "jmp":
                dest = int(op, 16) if re.fullmatch(r"0x[0-9a-f]+", op) else None
                if dest is not None and self.testo.addr <= dest < self.testo.end and \
                        self.ini_cor <= dest < self.ini_cor + 0x20000 and dest not in self.inizi:
                    return f"salto a +{dest - self.ini_cor:#x}"
                return "salto (fine) a " + (self.nome_di(dest) if dest is not None else op.split(",")[0])
            if mn == "ret":
                return "ritorno"
            if len(parti) == 2 and g(parti[0]) in ARG_REG and mn in ("mov", "xor", "lea", "movzx", "movsx", "movsxd", "or"):
                if mn == "xor" and parti[0] == parti[1]:
                    return f"argomento {g(parti[0])} = 0"
                if mn == "lea":
                    return f"argomento {g(parti[0])} = indirizzo {parti[1]}"
                return f"argomento {g(parti[0])} = {parti[1]}" + (f" ({mn})" if mn not in ("mov",) else "")
            if len(parti) == 2 and re.search(r"\+ 0x(56[89ab]|21[89ab]|24[89a-f])\]", parti[0]) and mn not in NON_SCRIVONO:
                return f"scrittura ({mn}) {parti[0]} <- {parti[1]}"
            if mn in ("setne", "sete", "cmove", "cmovne") or (mn in ("and", "or") and "0x56" in op):
                return f"{mn} {op}"
        return None

    def racconta(self, ini, dove, fine_f, finestra=0x120, dopo=0x30):
        """le chiamate (con i selettori) e le condizioni prima e subito dopo un punto della funzione"""
        self.ini_cor = ini
        da = max(ini, dove - finestra)
        dati = self.dati[ini - self.testo.addr:fine_f - self.testo.addr]
        righe = []
        ultimo_sel = None
        for (ia, isz, mn, op) in self.md.disasm_lite(dati, ini):
            if ia > dove + dopo:
                break
            if op.startswith("rsi, ") and "rip" in op and mn in ("mov", "lea"):
                m = re.match(r"rsi, (qword ptr )?\[rip ([+-]) (0x[0-9a-f]+)\]", op)
                if m:
                    d = int(m.group(3), 16) * (1 if m.group(2) == "+" else -1)
                    ultimo_sel = self.selettore_a(ia + isz + d, mn == "lea")
            if ia < da:
                if mn == "call":
                    ultimo_sel = None
                continue
            p = self.parole(ia, isz, mn, op)
            if mn == "call" and ultimo_sel and p and "objc_msgSend" in p and "[" not in p:
                p += f" [{ultimo_sel}]"
            if mn == "call":
                ultimo_sel = None
            if ia == dove:
                p = "QUI " + self.descrivi_lite(ia, isz, mn, op)
            if p:
                righe.append(f"      +{ia - ini:#x}: {p}")
        return righe

    def descrivi_lite(self, ia, isz, mn, op):
        if mn.startswith("lea"):
            return f"prende l'indirizzo ({op})"
        if "," in op:
            return f"scrittura ({mn}) {op}"
        return f"{mn} {op}"

    def da_dove(self, ini, dove, reg):
        """chi ha scritto per ultimo il registro (in linea retta, nella funzione), prima di DOVE"""
        dati = self.dati[ini - self.testo.addr:dove - self.testo.addr]
        ult, sel = None, None
        famiglia = {reg, reg.replace("r", "e", 1) if reg[1:] in ("ax", "bx", "cx", "dx", "si", "di", "bp") else reg + "d"}
        for (ia, isz, mn, op) in self.md.disasm_lite(dati, ini):
            primo = op.split(",")[0].strip()
            if op.startswith("rsi, ") and "rip" in op and mn in ("mov", "lea"):
                m = re.match(r"rsi, (qword ptr )?\[rip ([+-]) (0x[0-9a-f]+)\]", op)
                if m:
                    sel = self.selettore_a(ia + isz + int(m.group(3), 16) * (1 if m.group(2) == "+" else -1), mn == "lea")
            if mn == "call":
                if reg == "rax":
                    dest = self.dest_chiamata(ia, isz, op)
                    n = self.nome_di(dest) if dest is not None else "chiamata indiretta"
                    ult = f"+{ia - ini:#x}: risultato di {n}" + (f" [{sel}]" if sel and "objc_msgSend" in n and "[" not in n else "")
                sel = None
            elif primo in famiglia and mn not in NON_SCRIVONO:
                ult = f"+{ia - ini:#x}: {mn} {op}"
        return ult

    # -- --chiamanti: chi chiama le funzioni dei backdrop e di prepare_layers_roi, fino alle funzioni esportate ------
    def prepara_stringhe(self, parole):
        cs = self.img.section("__cstring", "__TEXT")
        if not cs:
            return
        testi = self.c.read(cs.addr, cs.size)
        at = 0
        for x in testi.split(b"\0"):
            if any(p in x for p in parole):
                self.stringhe[cs.addr + at] = x.decode("ascii", "replace")[:80]
            at += len(x) + 1

    def chi_chiama(self, f):
        return self.chiamate.get(f, [])

    def albero(self, f, prof, visti, righe, max_prof=6):
        for (cf, ia) in sorted(set(self.chi_chiama(f)))[:10]:
            if len(righe) > 120:
                return
            nome = self.nome_funzione(cf)
            esp = " [esportata]" if cf in self.esportate else ""
            giro = cf in visti
            righe.append("    " + "  " * prof + f"<- {nome} +{ia - cf:#x}{esp}" + (" (già vista)" if giro else ""))
            if not giro and not esp and prof + 1 < max_prof:
                visti.add(cf)
                self.albero(cf, prof + 1, visti, righe, max_prof)

    def chiamanti(self):
        try:
            self.esportate = {self.img.address + v for n, (fl, v) in self.img.exports().items()
                              if isinstance(v, int) and not (fl & 0x18)}
        except Exception:  # noqa: BLE001
            self.esportate = set()
        print(f"== chiamanti (--chiamanti): chiamate dirette contate in QuartzCore: {sum(len(v) for v in self.chiamate.values())}, "
              f"funzioni esportate {len(self.esportate)}")
        for parte in OBIETTIVI_CH:
            fs = [a for a in self.ordinati if parte in self.leggibile(self.nomi.get(a, ""), 600)]
            for f in fs[:4]:
                _, fine = self.funzione_di(f)
                siti = sorted(set(self.chi_chiama(f)))
                print(f"== chi chiama {self.nome_funzione(f)} ({fine - f:#x} byte): {len(siti)} punti")
                for (cf, ia) in siti[:12]:
                    _, cfine = self.funzione_di(cf)
                    print(f"  da {self.nome_funzione(cf)} +{ia - cf:#x}" + (" [esportata]" if cf in self.esportate else ""))
                    for r in self.racconta(cf, ia, cfine, 0x100, 0x8)[-36:]:
                        print("  " + r)
                righe = []
                self.albero(f, 0, {f}, righe)
                print(f"  albero dei chiamanti (fino a 6 livelli, si ferma alle esportate): {len(righe)} righe")
                for r in righe[:80]:
                    print(r)
        print("== funzioni esportate di QuartzCore con Backdrop, Occlusion, Finali, Roi nel nome")
        for a in sorted(self.esportate):
            n = self.nomi.get(a, "")
            if re.search(r"(?i)backdrop|occlu|finali|roi\b|RenderUpdate", n):
                print(f"  {self.leggibile(n, 120)}")
        print("== stringhe cercate e funzioni che le usano (lea)")
        for testo, d in sorted(self.usi_stringhe.items()):
            print(f"  «{testo}»: " + "; ".join(f"{self.nome_funzione(f)} ({n})" for f, n in sorted(d.items())[:6]))
        senza = sorted(set(self.stringhe.values()) - set(self.usi_stringhe))
        print(f"  stringhe trovate ma senza lea diretta: {len(senza)}: " + " | ".join(senza[:20]))
        for f in sorted({f for d in self.usi_stringhe.values() for f in d if "OCCLUSION" in " ".join(
                t for t, dd in self.usi_stringhe.items() if f in dd)})[:3]:
            _, fine = self.funzione_di(f)
            righe = self.racconta(f, fine - 1, fine, fine - f, 0)
            print(f"== racconto intero (legge la variabile dell'occlusione): {self.nome_funzione(f)} ({fine - f:#x} byte)")
            for r in righe[:120]:
                print(r)
        # chi in SkyLight e CoreDisplay chiama le funzioni esportate di QuartzCore sui render update
        for percorso in ALTRE_IMMAGINI:
            try:
                im = self.c.image(percorso)
            except Exception as e:  # noqa: BLE001
                print(f"== {percorso}: {e}")
                continue
            self.importatori(im)

    def importatori(self, im):
        altro = Campi(self.c, im, 0, 0, [], self.descrivi, self.mem)
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            altro.carica_simboli()
        t = altro.testo
        dati = self.c.read(t.addr, t.size)
        altro.dati = dati
        altro.dettaglio = True
        per_dest = {}
        for k, ini in enumerate(altro.ordinati):
            fine = altro.ordinati[k + 1] if k + 1 < len(altro.ordinati) else t.end
            for (ia, isz, mn, op) in altro.md.disasm_lite(dati[ini - t.addr:fine - t.addr], ini):
                if mn not in ("call", "jmp"):
                    continue
                dest = altro.dest_chiamata(ia, isz, op)
                if dest is None:
                    continue
                for st in altro.stub_c:
                    if st.addr <= dest < st.end:
                        dest = altro.dest_stub(dest)
                        break
                if dest is None or not self.img.contains(dest):
                    continue
                if mn == "jmp" and t.addr <= dest < t.end:
                    continue
                per_dest.setdefault(dest, []).append((ini, ia))
        print(f"== {Path(im.path).name}: chiamate verso QuartzCore {sum(len(v) for v in per_dest.values())}, "
              f"funzioni diverse {len(per_dest)}")
        for dest, siti in sorted(per_dest.items(), key=lambda kv: self.nomi.get(kv[0], "")):
            n = self.nomi.get(dest, f"QuartzCore+{dest - self.img.address:#x}")
            if not re.search(r"(?i)render|update|backdrop|occlu|display|server|context", n):
                continue
            chi = sorted({altro.nome_funzione(f) for f, _ in siti})
            print(f"  {self.leggibile(n, 90)}: {len(siti)} volte, da " + "; ".join(x[:90] for x in chi[:4]) +
                  (" ..." if len(chi) > 4 else ""))
        for dest, siti in sorted(per_dest.items()):
            n = self.nomi.get(dest, "")
            if not re.search(r"(?i)backdrop|finali|RenderUpdateBegin|RenderUpdateFinish|OGLRender|MetalRender|"
                             r"RenderUpdateAddContext|occlu", n):
                continue
            for (f, ia) in siti[:3]:
                _, fine = altro.funzione_di(ia)
                print(f"== in {Path(im.path).name}: {altro.nome_funzione(f)} +{ia - f:#x} chiama {self.leggibile(n, 80)}")
                for r in altro.racconta(f, ia, fine, 0xc0, 0x8)[-40:]:
                    print(r)
        # il blocco di SkyLight che compone con Metal: dall'inizio alla chiamata di CARenderOGLRender, a parole
        for f in altro.ordinati:
            nf = altro.nome_funzione(f)
            if "MetalCompositeLayer_block_invoke" not in nf:
                continue
            _, fine = altro.funzione_di(f)
            righe = altro.racconta(f, fine - 1, fine, fine - f, 0)
            print(f"== racconto intero in {Path(im.path).name}: {nf} ({fine - f:#x} byte, {len(righe)} righe)")
            for r in righe[:420]:
                print(r)

    def tutto_chiamanti(self):
        print("== chi chiama le funzioni dei backdrop (--chiamanti): simboli di QuartzCore")
        self.carica_simboli()
        self.prepara_stringhe(STRINGHE_CH)
        self.passa()
        ini, fine = self.funzione_di(self.pc)
        # fix63 di Anathema: a +0x103 il salto condizionato (bit 4 di +0x56b spento) è diventato un nop; dove andava
        print(f"== {self.nome_funzione(ini)}: il pezzo a +0x1084 (dove andava il salto tolto da fix63 a +0x103)")
        for r in self.racconta(ini, ini + 0x1084, fine, 0x4, 0x24):
            print(r)
        self.dettaglio = True
        self.chiamanti()
        # le funzioni esportate sui backdrop e added_all_contexts, per intero, con gli argomenti delle chiamate
        per_nome = {self.nomi.get(a): a for a in self.ordinati}
        for n in RACCONTA_CH + ("__ZN2CA6Render6Update18added_all_contextsEb",):
            f = per_nome.get(n)
            if f is None:
                print(f"== racconto con gli argomenti: {n}: non trovata")
                continue
            _, fine = self.funzione_di(f)
            righe = self.racconta(f, fine - 1, fine, fine - f, 0)
            print(f"== racconto con gli argomenti: {self.nome_funzione(f)} ({fine - f:#x} byte, {len(righe)} righe)")
            for r in righe[:140]:
                print(r)
        print(f"== chi scrive +0x568...+0x56b (i bit dell'aggiornamento; il bit 0 di +0x56b è il bit 24 di +0x568): {len(self.bit)}")
        for f, ia, mn, op in self.bit:
            print(f"  {self.nome_funzione(f)} +{ia - f:#x}: {mn} {op}")
        if self.da_nominare:
            print("== nomi degli indirizzi visti nella traccia (QC+distanza dall'inizio di QuartzCore, o indirizzo nella cache)")
            altre = {}
            for d in self.da_nominare:
                a = d if d >= 0x7ff000000000 else self.img.address + d
                etichetta = f"{d:#x}" if d >= 0x7ff000000000 else f"QC+{d:#x}"
                im = self.c.image_at(a)
                if im is None:
                    print(f"  {etichetta} = fuori dalle immagini")
                    continue
                if im is self.img:
                    k = self
                else:
                    if im.path not in altre:
                        k = Campi(self.c, im, 0, 0, [], self.descrivi, self.mem)
                        import contextlib
                        import io
                        with contextlib.redirect_stdout(io.StringIO()):
                            k.carica_simboli()
                        altre[im.path] = k
                    k = altre[im.path]
                f, _ = k.funzione_di(a)
                print(f"  {etichetta} = {Path(im.path).name}: " +
                      (f"{k.nome_funzione(f)}+{a - f:#x}" if f is not None else "?"))
        for f, ia, mn, op, campo, taglia, base, _ in [x for x in self.scritte if x[4] == 0x218]:
            if "Updater::prepare_layer(" not in self.nome_funzione(f) and "RemoveContextNode" not in self.nome_funzione(f):
                continue
            _, fine = self.funzione_di(ia)
            print(f"== racconto largo del conteggio: {self.nome_funzione(f)} +{ia - f:#x} ({mn} {op})")
            src = op.split(",")[-1].strip()
            if re.fullmatch(r"[a-z][a-z0-9]+", src):
                print(f"    il valore scritto ({src}) viene da: {self.da_dove(f, ia, src)}")
            for r in self.racconta(f, ia, fine, 0x180, 0x20)[-50:]:
                print(r)
        le = self.lette.get(0x218, {})
        print("== chi legge +0x218 (tutte): " + "; ".join(f"{self.nome_funzione(f)} ({n})" for f, n in sorted(le.items())))

    def tutto(self):
        print("== campi del contesto di disegno (--campi): simboli di QuartzCore")
        self.carica_simboli()
        ini, _ = self.funzione_di(self.pc)
        print(f"  la funzione del crash: {self.nome_funzione(ini)} (inizio {'uguale' if ini == self.inizio_crash else 'DIVERSO'} "
              f"da quello calcolato), crash a +{self.pc - ini:#x}")
        # il pezzo prima del crash, a parole (da +0xd2 al crash)
        print("== prima del crash, a parole")
        for i in self.ins_crash:
            if self.pc - 0x60 <= i.address <= self.pc:
                print(f"  +{i.address - self.inizio_crash:#x}: {self.descrivi(i)}")
        self.passa()
        for campo, cosa in CAMPI.items():
            sc = [x for x in self.scritte if x[4] == campo]
            fn = {}
            for x in sc:
                fn.setdefault(x[0], []).append(x)
            print(f"== scritture che coprono +{campo:#x} ({cosa}): {len(sc)} in {len(fn)} funzioni")
            for f, xs in sorted(fn.items(), key=lambda kv: ("Context" not in self.nome_funzione(kv[0]), kv[0]))[:40]:
                print(f"  {self.nome_funzione(f)}: " + "; ".join(
                    f"+{x[1] - f:#x} {x[2]} {x[5]} byte da +{x[7]:#x} (base {x[6]})" for x in xs[:4]))
            le = self.lette.get(campo, {})
            print(f"  letture di +{campo:#x}: {sum(le.values())} in {len(le)} funzioni; le prime: " + "; ".join(
                f"{self.nome_funzione(f)} ({n})" for f, n in sorted(le.items(), key=lambda kv: -kv[1])[:12]))
        print(f"== indirizzo preso di +0x240/+0x248 (lea, poi passato a una funzione): {len(self.indirizzi)}")
        for f, ia, disp, base in self.indirizzi[:30]:
            print(f"  {self.nome_funzione(f)}: +{ia - f:#x} +{disp:#x} (base {base})")
        print(f"== scritture che coprono +{BIT:#x} (il bit 4 controllato prima del crash): {len(self.bit)}")
        for f, ia, mn, op in self.bit[:30]:
            print(f"  {self.nome_funzione(f)}: +{ia - f:#x} {mn} {op}")
        print(f"  letture con test di +{BIT:#x}: " + "; ".join(
            f"{self.nome_funzione(f)} ({n})" for f, n in sorted(self.bit_letto.items(), key=lambda kv: -kv[1])[:20]))
        print("== funzioni esterne per modello, scheda, preferenze o ambiente chiamate da QuartzCore (chi le chiama)")
        for nd in sorted(self.esterne):
            fs = sorted(self.esterne[nd])
            print(f"  {nd}: {len(fs)} funzioni: " + "; ".join(self.nome_funzione(f) for f in fs[:8]) + (" ..." if len(fs) > 8 else ""))
        try:
            cs = self.img.section("__cstring", "__TEXT")
            testi = self.c.read(cs.addr, cs.size) if cs else b""
            for parola in (b"board-id", b"hw.model", b"hw.product", b"IOPlatformExpertDevice", b"model", b"MacBookPro",
                           b"Macmini", b"iMac", b"GPUFamily", b"OcclusionCulling", b"occlusion", b"DISABLE_OCCLUSION"):
                trovati = [x.decode("ascii", "replace") for x in testi.split(b"\0") if parola in x]
                print(f"  stringhe di QuartzCore con «{parola.decode()}»: {len(trovati)}" +
                      (": " + " | ".join(t[:60] for t in trovati[:8]) if trovati else ""))
        except Exception as e:  # noqa: BLE001
            print(f"  stringhe: {e}")
        # il racconto delle scritture importanti
        importanti = [x for x in self.scritte if x[4] == OBIETTIVO]
        importanti.sort(key=lambda x: ("Context" not in self.nome_funzione(x[0]), x[0]))
        for f, ia, mn, op, campo, taglia, base, _ in importanti[:10]:
            _, fine = self.funzione_di(ia)
            print(f"== racconto: {self.nome_funzione(f)} +{ia - f:#x} ({mn} {op})")
            src = op.split(",")[-1].strip()
            if re.fullmatch(r"[a-z][a-z0-9]+", src):
                print(f"    il valore scritto ({src}) viene da: {self.da_dove(f, ia, src)}")
            for r in self.racconta(f, ia, fine):
                print(r)
        for f, ia, mn, op, campo, taglia, base, _ in [x for x in self.scritte if x[4] == 0x218][:8]:
            _, fine = self.funzione_di(ia)
            print(f"== racconto del conteggio: {self.nome_funzione(f)} +{ia - f:#x} ({mn} {op})")
            src = op.split(",")[-1].strip()
            if re.fullmatch(r"[a-z][a-z0-9]+", src):
                print(f"    il valore scritto ({src}) viene da: {self.da_dove(f, ia, src)}")
            for r in self.racconta(f, ia, fine, 0x80, 0x10):
                print(r)
        for ini in self.ordinati:
            n = self.nomi.get(ini, "")
            if not any(x in self.leggibile(n, 400) for x in RACCONTA):
                continue
            _, fine = self.funzione_di(ini)
            righe = self.racconta(ini, fine - 1, fine, fine - ini, 0)
            print(f"== racconto intero: {self.nome_funzione(ini)} ({fine - ini:#x} byte, {len(righe)} righe)")
            for r in righe[:160]:
                print(r)
        for f, ia, mn, op in [b for b in self.bit if "0x56b" in b[3]][:8] + self.bit[:2]:
            _, fine = self.funzione_di(ia)
            print(f"== racconto del bit: {self.nome_funzione(f)} +{ia - f:#x} ({mn} {op})")
            for r in self.racconta(f, ia, fine, 0xa0, 0x10):
                print(r)
        for f, ia, disp, base in self.indirizzi[:6]:
            _, fine = self.funzione_di(ia)
            print(f"== racconto dell'indirizzo preso: {self.nome_funzione(f)} +{ia - f:#x} (+{disp:#x})")
            for r in self.racconta(f, ia, fine, 0x40, 0x30):
                print(r)
        # i selettori di Objective-C delle funzioni del contesto Metal e delle sue sorelle
        cap = re.compile(r"(?i)^(supports|is[A-Z]|has|max|min|recommended|location|are|argumentBuffers|readWrite|"
                         r"family|feature|gpu|registry|peer|lowPower|headless|removable|sparse|current|should|"
                         r"architecture|name|vendor|targetDevice|llvm|counter|query|sample|tier)")
        for etichetta, chiave in (("CA::OGL::MetalContext", "12MetalContext"), ("altre di CA::OGL", "3OGL"),
                                  ("tutte le altre funzioni di QuartzCore", "")):
            per_sel = {}
            for f, d in self.selettori.items():
                n = self.nomi.get(f, "")
                if chiave not in n or (chiave and chiave != "12MetalContext" and "12MetalContext" in n) or \
                        (not chiave and "3OGL" in n):
                    continue
                for s in d:
                    per_sel.setdefault(s, set()).add(f)
            tutti = sorted(per_sel)
            capac = [s for s in tutti if cap.match(s)]
            print(f"== selettori usati da {etichetta}: {len(tutti)}; quelli che sembrano domande di capacità: {len(capac)}")
            for s in capac[:120]:
                fs = sorted(per_sel[s])
                print(f"  {s}: " + "; ".join(self.nome_funzione(f) for f in fs[:4]) + (" ..." if len(fs) > 4 else ""))
            if etichetta.startswith("CA::OGL::Metal"):
                riga = "  tutti:"
                for s in tutti[:400]:
                    if len(riga) + len(s) > 270:
                        print(riga)
                        riga = "   "
                    riga += " " + s
                print(riga)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hao", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--pc-c", default="0x1122bfaf")
    ap.add_argument("--nella", default="0x125")
    ap.add_argument("--fino", default="0x1100")
    ap.add_argument("--campi", action="store_true")
    ap.add_argument("--chiamanti", action="store_true")
    ap.add_argument("--nomi", default="", help="con --chiamanti: distanze dall'inizio di QuartzCore (0x..,0x..) da chiamare per nome")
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
    if A.campi:
        Campi(c, img, inizio, pc, ins, descrivi, mem).tutto()
    if A.chiamanti:
        k = Campi(c, img, inizio, pc, ins, descrivi, mem)
        k.da_nominare = [int(x, 16) for x in A.nomi.replace("QC+", "").split(",") if x.strip()]
        k.tutto_chiamanti()
    return 0


if __name__ == "__main__":
    sys.exit(main())
