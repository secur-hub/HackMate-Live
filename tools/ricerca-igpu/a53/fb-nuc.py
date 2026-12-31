#!/usr/bin/env python3
"""A53: il driver dello schermo CFL di Tahoe (25G342) nella collezione dei driver del NUC8 BE, e le varianti da provare.

Le configurazioni pubbliche dei NUC8 con OpenCore usano WhateverGreen (Lilu) per tre cose che sotto Anathema non ci sono:
force-online (igfxonln=1), disable-agdc (igfxagdc=0) e una piattaforma da NUC (0x3EA50004 o 0x3EA50009). Qui si fanno
le stesse cose cambiando pochi byte del driver dentro la collezione (\\anathema\\xkc.bin), come fa attesa_grafica.py per
l'attesa della grafica: niente da compilare, niente da scaricare sul PC, e si torna indietro rimettendo i byte di Apple.

  fb-nuc.py analizza KEXT XKC        (solo nelle prove) il driver del KDK, con i simboli, messo accanto alla collezione:
                                     dove stanno le funzioni, chi le chiama, firme dei byte e spazio libero. Solo testo.
  fb-nuc.py stato XKC                quali varianti ci sono nella collezione
  fb-nuc.py metti VARIANTI XKC       VARIANTI separate da virgole: online, agdc, p3ea50004, p3ea50009 (o «nessuna»);
                                     scrive solo i byte cambiati, al loro posto nel file
  fb-nuc.py immagine stato|metti VARIANTI|togli IMMAGINE    lo stesso dentro una chiavetta o una partizione EFI (mtools)

Le varianti (ognuna vale da sola; «metti» parte sempre dai byte di Apple, quindi «metti online» toglie le altre):
  online     come force-online di WhateverGreen: AppleIntelFramebuffer::getDisplayStatus risponde «acceso» (1) anche quando
             il driver direbbe spento (0) o convertitore senza monitor (2). La funzione di Apple gira comunque: all'inizio
             un salto porta a un pezzetto scritto nello spazio vuoto in fondo al codice del driver, che la chiama e poi
             cambia la risposta.
  agdc       come disable-agdc: IntelFBClientControl::doAttribute rifiuta la richiesta 0x923 (registrazione di AGDC)
             con kIOReturnUnsupported. Sotto Anathema di solito non serve: AppleGraphicsDevicePolicy non c'è.
  p3ea50004, p3ea50009   la piattaforma predefinita del driver (getPlatformID) come nelle configurazioni dei NUC8.
Uscita 0 a posto; 4 i byte non sono quelli attesi (non si scrive niente); 1 errore.
"""
import os
import plistlib
import re
import struct
import subprocess
import sys
import tempfile

KEXT = "com.apple.driver.AppleIntelCFLGraphicsFramebuffer"
XKC = "::/anathema/xkc.bin"
MAGIC, TESTA = 0x434B58414E41, 64

# getPlatformID del driver CFL di Tahoe 25G342: mov eax, 0x3ea50000; jmp (come in chiavetta-intel.sh)
PIATTAFORMA = bytes.fromhex("b80000a53ee960ffffff")
PIATTAFORME = {"p3ea50004": 0x3EA50004, "p3ea50009": 0x3EA50009}

# Firme lette con «analizza» nella prova (driver 25G342). Byte esadecimali, «..» = un byte qualsiasi (indirizzi relativi).
# Vuote finché la prova non le ha scritte: in quel caso la variante dice «firma sconosciuta» e non scrive niente.
FIRME = {
    # prova 52996118726 (parte nucfb): unica nel driver e in tutta la collezione; la funzione è lunga 590 byte, un solo ritorno
    "getDisplayStatus": "55 48 89 e5 41 57 41 56 53 48 83 ec 18 48 ff 05 .. .. .. .. 49 89 f6 48 89 fb",
}
LUNGA = {"getDisplayStatus": 590}
# la fine di getDisplayStatus se è quella attesa: mov eax, r15d; add rsp, 0x18; pop rbx; pop r14; pop r15; pop rbp; ret.
# Con «online» il primo mov diventa push 1; pop rax (stessa lunghezza): la funzione fa tutto come prima e risponde 1.
FINE_APPLE = bytes.fromhex("4489f84883c4185b415e415f5dc3")
FINE_NOSTRA = bytes.fromhex("6a01584883c4185b415e415f5dc3")

SIMBOLI = {
    "getDisplayStatus": "__ZN21AppleIntelFramebuffer16getDisplayStatusEP21AppleIntelDisplayPath",
    "doAttribute": "__ZN20IntelFBClientControl11doAttributeEjPmmS0_S0_P25IOExternalMethodArguments",
    "RegisterAGDCCallback": "__ZN31AppleIntelFramebufferController20RegisterAGDCCallbackEP25AGDCRegisterLinkControl_t",
    "getDisplayStatusFB": "__ZN21AppleIntelFramebuffer16getDisplayStatusEPS_",
    "IsHPDLow": "__ZN31AppleIntelFramebufferController8IsHPDLowEP21AppleIntelFramebufferP21AppleIntelDisplayPath",
    "processConnectChange": "__ZN21AppleIntelFramebuffer20processConnectChangeEPm",
    "GetDPCDInfo": "__ZN31AppleIntelFramebufferController11GetDPCDInfoEP21AppleIntelFramebufferP21AppleIntelDisplayPath",
}
CERCA = re.compile(r"DisplayStatus|Online|online|AGDC|Agdc|HPD|Hpd|[Hh]ot[Pp]lug|LSPCON|Lspcon|SinkCount|[Cc]onnectChange|"
                   r"ConnectionChange|setAttributeForConnection|ProcessDisplay|ShortPulse|[Ii]rq")


# --- collezione -------------------------------------------------------------------------------------------------------
def kext_nella_collezione(xkc: bytes, ident: str = KEXT):
    """(base, inizio, fine) del driver: indirizzo virtuale della collezione e posizione nel file"""
    try:
        magic, base, _, dove, lungo = struct.unpack_from("<5Q", xkc, 0)
        if magic != MAGIC:
            raise ValueError
        elenco = plistlib.loads(xkc[TESTA + dove:TESTA + dove + lungo].rstrip(b"\0"))["_PrelinkInfoDictionary"]
        k, = (k for k in elenco if k.get("CFBundleIdentifier") == ident and "_PrelinkExecutableLoadAddr" in k)
        inizio = TESTA + k["_PrelinkExecutableLoadAddr"] - base
        fine = inizio + k["_PrelinkExecutableSize"]
        if not TESTA <= inizio < fine <= len(xkc):
            raise ValueError
    except Exception:
        raise ValueError(f"collezione o {ident} non riconosciuti") from None
    return base, inizio, fine


def segmenti(d: bytes, p0: int = 0):
    """{nome: (vmaddr, vmsize, fileoff, filesize)} e le sezioni [(seg, nome, addr, size, off)] di un Mach-O a 64 bit"""
    if struct.unpack_from("<I", d, p0)[0] != 0xFEEDFACF:
        raise ValueError("non è un Mach-O a 64 bit")
    segs, sez, p = {}, [], p0 + 32
    for _ in range(struct.unpack_from("<I", d, p0 + 16)[0]):
        cmd, size = struct.unpack_from("<II", d, p)
        if cmd == 0x19:
            nome = d[p + 8:p + 24].rstrip(b"\0").decode()
            segs[nome] = struct.unpack_from("<4Q", d, p + 24)
            for k in range(struct.unpack_from("<I", d, p + 64)[0]):
                s = p + 72 + k * 80
                a, n = struct.unpack_from("<QQ", d, s + 32)
                sez.append((d[s + 16:s + 32].rstrip(b"\0").decode(), d[s:s + 16].rstrip(b"\0").decode(), a, n,
                            struct.unpack_from("<I", d, s + 48)[0]))
        p += size
    return segs, sez


def firma_cerca(xkc: bytes, firma: str, inizio: int, fine: int) -> list[int]:
    """posizioni nel file dove la firma combacia (con «..» qualsiasi)"""
    parti = firma.split()
    rx = re.compile(b"".join(b"." if x == ".." else re.escape(bytes.fromhex(x)) for x in parti), re.S)
    return [m.start() for m in rx.finditer(xkc, inizio, fine)]


# --- le varianti --------------------------------------------------------------------------------------------------------
def _spazio(xkc: bytes, base: int, inizio: int, fine: int, serve: int):
    """posto libero (zeri) in fondo al segmento eseguibile del driver, dentro la sua grandezza in memoria"""
    segs, _ = segmenti(xkc, inizio)
    va, vs, _, _ = segs["__TEXT_EXEC"] if "__TEXT_EXEC" in segs else segs["__TEXT"]      # 25G342: il codice sta in __TEXT
    f0, f1 = TESTA + va - base, TESTA + va - base + vs
    if not inizio <= f0 < f1 <= fine:
        raise ValueError("segmento eseguibile fuori dal driver")
    k = f1
    while k > f0 and xkc[k - 1] == 0:
        k -= 1
    k = (k + 15) & ~15
    if f1 - k < serve + 16:
        raise ValueError(f"poco spazio in fondo al codice: {f1 - k} byte")
    return k + 16, f1                                # 16 zeri di margine dopo il codice


TROVA_CAVE = b"\x48\x83\xec\x08\xe8"       # inizio del pezzetto di «online»: sub rsp,8; call


def _trova_online(xkc: bytes, firma: str, inizio: int, fine: int) -> list[int]:
    """dove sta getDisplayStatus, con i byte di Apple o già con il salto al pezzetto (i primi 5-8 byte cambiati)"""
    posti = firma_cerca(xkc, firma, inizio, fine)
    parti = firma.split()
    for n in range(5, 9):
        posti += firma_cerca(xkc, " ".join(["e9", "..", "..", "..", ".."] + ["90"] * (n - 5) + parti[n:]), inizio, fine)
    return sorted(set(posti))


def _online(xkc: bytearray, base: int, inizio: int, fine: int, firma: str, mettere: bool) -> str:
    posti = _trova_online(xkc, firma, inizio, fine)
    if len(posti) != 1:
        return f"firma di getDisplayStatus trovata {len(posti)} volte"
    f = posti[0]
    zona = bytes(xkc[f:f + LUNGA["getDisplayStatus"]])
    apple, nostra = zona.count(FINE_APPLE), zona.count(FINE_NOSTRA)
    if nostra == 1 and apple == 0:                   # già corretta con la fine cambiata
        if mettere:
            return "già"
        i = f + zona.find(FINE_NOSTRA)
        xkc[i:i + len(FINE_APPLE)] = FINE_APPLE
        return "tolta"
    if mettere and apple == 1 and xkc[f] != 0xE9:    # la strada semplice: tre byte
        i = f + zona.find(FINE_APPLE)
        xkc[i:i + len(FINE_NOSTRA)] = FINE_NOSTRA
        return f"messa (risposta 1 alla fine della funzione, a +{i - f:#x})"
    if xkc[f] == 0xE9:                               # già corretta: salto verso il pezzetto
        c = f + 5 + struct.unpack_from("<i", xkc, f + 1)[0]
        if xkc[c:c + 5] != TROVA_CAVE:
            return "getDisplayStatus comincia con un salto che non è nostro"
        if mettere:
            return "già"
        n = xkc[c + 0x20]                            # quanti byte spostati
        xkc[f:f + n] = xkc[c + 0x21:c + 0x21 + n]
        xkc[c:c + 0x40] = bytes(0x40)
        return "tolta"
    if not mettere:
        return "non c'è"
    # i primi byte, a istruzioni intere: push rbp (55), mov rbp,rsp (48 89 e5), push r15..r12 (41 57..41 54), push rbx (53)
    n, i = 0, f
    while n < 5:
        if xkc[i] in (0x55, 0x53):
            l = 1
        elif xkc[i:i + 3] == b"\x48\x89\xe5":
            l = 3
        elif xkc[i] == 0x41 and 0x50 <= xkc[i + 1] <= 0x57:
            l = 2
        else:
            return f"inizio di getDisplayStatus inatteso ({xkc[f:f + 8].hex()})"
        n, i = n + l, i + l
    c, _ = _spazio(xkc, base, inizio, fine, 0x40)
    va = lambda off: off - TESTA + base      # noqa: E731
    # pezzetto: sub rsp,8; call corpo; add rsp,8; cmp eax,1; je fine; mov eax,1; fine: ret   (0x18 byte)
    p = bytearray(b"\x48\x83\xec\x08\xe8\0\0\0\0\x48\x83\xc4\x08\x83\xf8\x01\x74\x05\xb8\x01\0\0\0\xc3")
    corpo = c + 0x30
    struct.pack_into("<i", p, 5, corpo - (c + 9))
    pezzo = bytearray(0x40)
    pezzo[0:len(p)] = p
    pezzo[0x20] = n                                  # i byte spostati, anche come copia per «togli»
    pezzo[0x21:0x21 + n] = xkc[f:f + n]
    # corpo (a +0x30): i byte spostati, poi jmp all'istruzione dopo di loro nella funzione di Apple
    pezzo[0x30:0x30 + n] = xkc[f:f + n]
    pezzo[0x30 + n] = 0xE9
    struct.pack_into("<i", pezzo, 0x30 + n + 1, (f + n) - (corpo + n + 5))
    if 0x30 + n + 5 > 0x40 or 0x21 + n > 0x30:
        return "troppi byte da spostare"
    xkc[c:c + 0x40] = pezzo
    salto = b"\xe9" + struct.pack("<i", c - (f + 5))
    xkc[f:f + n] = salto + b"\x90" * (n - 5)
    return f"messa (pezzetto a {va(c):#x}, {n} byte spostati)"


def _agdc(xkc: bytearray, inizio: int, fine: int, firma: str, mettere: bool) -> str:
    """nella firma di doAttribute il punto «cmp …, 0x923; jne» diventa un ritorno kIOReturnUnsupported"""
    return "da fare dopo l'analisi" if firma else "firma sconosciuta"


def applica(xkc: bytes, varianti: list[str]) -> tuple[bytes, list[str]]:
    """dai byte di Apple alle varianti chieste; ValueError se qualcosa non è come atteso"""
    base, inizio, fine = kext_nella_collezione(xkc)
    d = bytearray(xkc)
    note = []
    # prima tutto com'era
    if FIRME["getDisplayStatus"]:
        note.append("online: " + _online(d, base, inizio, fine, FIRME["getDisplayStatus"], False))
    for v in ("p3ea50004", "p3ea50009"):
        vecchio = b"\xb8" + struct.pack("<I", PIATTAFORME[v]) + PIATTAFORMA[5:]
        i = d.find(vecchio, inizio, fine)
        if i >= 0:
            d[i:i + 10] = PIATTAFORMA
            note.append(f"{v}: tolta")
    for v in varianti:
        if v == "online":
            if not FIRME["getDisplayStatus"]:
                raise ValueError("online: firma di getDisplayStatus sconosciuta")
            r = _online(d, base, inizio, fine, FIRME["getDisplayStatus"], True)
            if not r.startswith("messa"):
                raise ValueError("online: " + r)
            note.append("online: " + r)
        elif v == "agdc":
            raise ValueError("agdc: " + _agdc(d, inizio, fine, FIRME["doAttribute"], True))
        elif v in PIATTAFORME:
            posti = [m.start() for m in re.finditer(re.escape(PIATTAFORMA), bytes(d[inizio:fine]))]
            if len(posti) != 1:
                raise ValueError(f"{v}: getPlatformID trovata {len(posti)} volte")
            i = inizio + posti[0]
            d[i:i + 10] = b"\xb8" + struct.pack("<I", PIATTAFORME[v]) + PIATTAFORMA[5:]
            note.append(f"{v}: messa")
        elif v not in ("nessuna", ""):
            raise ValueError(f"variante sconosciuta: {v}")
    return bytes(d), note


def stato(xkc: bytes) -> str:
    try:
        base, inizio, fine = kext_nella_collezione(xkc)
    except ValueError as e:
        return f"sconosciuta ({e})"
    out = []
    if FIRME["getDisplayStatus"]:
        posti = _trova_online(xkc, FIRME["getDisplayStatus"], inizio, fine)
        if len(posti) == 1 and (xkc[posti[0]] == 0xE9 or
                                xkc[posti[0]:posti[0] + LUNGA["getDisplayStatus"]].count(FINE_NOSTRA) == 1):
            out.append("online")
        elif len(posti) != 1:
            out.append(f"online?({len(posti)})")
    for v, n in PIATTAFORME.items():
        if xkc.find(b"\xb8" + struct.pack("<I", n) + PIATTAFORMA[5:], inizio, fine) >= 0:
            out.append(v)
    if xkc.find(PIATTAFORMA, inizio, fine) < 0 and not any(v in out for v in PIATTAFORME):
        out.append("piattaforma?")
    return ",".join(out) or "nessuna"


# --- analisi (solo nelle prove: servono il driver del KDK e capstone) ----------------------------------------------------
def analizza(kext_path: str, xkc_path: str) -> int:
    import bisect
    import capstone
    from capstone import x86 as X
    k = open(kext_path, "rb").read()
    xkc = open(xkc_path, "rb").read()
    base, inizio, fine = kext_nella_collezione(xkc)
    ksegs, ksez = segmenti(k)
    csegs, csez = segmenti(xkc, inizio)
    print(f"driver nella collezione: {fine - inizio} byte; segmenti del KDK {sorted(ksegs)}; nella collezione {sorted(csegs)}")
    for n in sorted(csegs):
        print(f"  {n}: collezione {csegs[n][0]:#x}+{csegs[n][1]:#x}; KDK {ksegs.get(n, (0, 0))[0]:#x}+{ksegs.get(n, (0, 0))[1]:#x}")
    # simboli del KDK
    simboli = []
    p = 32
    for _ in range(struct.unpack_from("<I", k, 16)[0]):
        cmd, size = struct.unpack_from("<II", k, p)
        if cmd == 0x2:
            so, nn, st, _ = struct.unpack_from("<4I", k, p + 8)
            for i in range(nn):
                sx, t, sect, _, v = struct.unpack_from("<IBBHQ", k, so + i * 16)
                if t & 0xE0 or t & 0x0E != 0x0E or not sect:
                    continue
                e = k.index(b"\0", st + sx)
                simboli.append((v, k[st + sx:e].decode(errors="replace")))
        p += size
    simboli.sort()
    inizi = [v for v, _ in simboli]
    print(f"simboli definiti nel KDK: {len(simboli)}")
    ktext = next(s for s in ksez if s[1] == "__text")
    seg_k = ktext[0]
    if seg_k not in csegs:
        print(f"il segmento {seg_k} non c'è nella collezione")
        return 1
    delta = csegs[seg_k][0] - ksegs[seg_k][0]

    def kva_off(v):            # posizione nel file del KDK
        sg = next(s for s in ksegs.values() if s[0] <= v < s[0] + s[1])
        return sg[2] + v - sg[0]

    def cva_off(v):
        return TESTA + v - base
    cs = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    cs.detail = True
    tx_va, tx_n = csegs[seg_k][0], csegs[seg_k][1]
    testo = xkc[cva_off(tx_va):cva_off(tx_va) + tx_n]
    # chiamate e salti diretti nel codice del driver
    chiamate = {}
    for m in re.finditer(rb"[\xe8\xe9]", testo):
        i = m.start()
        if i + 5 <= len(testo):
            t = tx_va + i + 5 + struct.unpack_from("<i", testo, i + 1)[0]
            chiamate.setdefault(t, []).append((tx_va + i, testo[i]))
    dati = b"".join(xkc[cva_off(s[0]):cva_off(s[0]) + s[1]] for n, s in csegs.items() if n.startswith("__DATA"))

    def nome(va_k):
        j = bisect.bisect_right(inizi, va_k) - 1
        return f"{simboli[j][1]}+{va_k - simboli[j][0]:#x}" if j >= 0 else "?"

    def firma(off, quanto):
        """byte della collezione con gli indirizzi relativi a «..»"""
        out, fatto = [], 0
        for ins in cs.disasm(xkc[off:off + quanto + 16], off):
            b = list(ins.bytes)
            maschera = set()
            for o in ins.operands:
                if o.type == X.X86_OP_MEM and o.mem.base == X.X86_REG_RIP:
                    maschera |= set(range(ins.disp_offset, ins.disp_offset + ins.disp_size))
                if o.type == X.X86_OP_IMM and ins.group(capstone.CS_GRP_BRANCH_RELATIVE) and ins.imm_size == 4:
                    maschera |= set(range(ins.imm_offset, ins.imm_offset + 4))
            out += [".." if j in maschera else f"{x:02x}" for j, x in enumerate(b)]
            fatto += ins.size
            if fatto >= quanto:
                break
        return " ".join(out)
    nomi_ok = {}
    for chiave, sim in SIMBOLI.items():
        v = next((a for a, n in simboli if n == sim), None)
        if v is None:
            alt = [n for _, n in simboli if sim[sim.index("N") + 1:].split("E")[0][-14:] in n][:5]
            print(f"\n== {chiave}: simbolo non trovato; simili: {alt}")
            continue
        j = inizi.index(v)
        lung = (simboli[j + 1][0] if j + 1 < len(simboli) else v + 64) - v
        cv = v + delta
        off = cva_off(cv)
        kb, cb = k[kva_off(v):kva_off(v) + lung], xkc[off:off + lung]
        uguali = sum(a == b for a, b in zip(kb, cb))
        nomi_ok[chiave] = (v, cv, lung)
        print(f"\n== {chiave} ({sim}): KDK {v:#x}, collezione {cv:#x}, {lung} byte, byte uguali al KDK {uguali}/{lung}")
        ch = chiamate.get(cv, [])
        print(f"   chiamate dirette (e8) {sum(1 for _, o in ch if o == 0xe8)}, salti (e9) {sum(1 for _, o in ch if o == 0xe9)}:"
              f" {sorted({nome(a - delta).split('+')[0] for a, _ in ch})[:12]}")
        refs = [m.start() for m in re.finditer(re.escape(struct.pack('<Q', cv)), dati)]
        refs_k = [m.start() for m in re.finditer(re.escape(struct.pack('<Q', v)), k)]
        print(f"   puntatori alla funzione nei dati della collezione: {len(refs)}; nel KDK (indirizzo del KDK): {len(refs_k)}")
        for quanto in (16, 24, 32, 48):
            fi = firma(off, quanto)
            print(f"   firma {quanto}: «{fi}» trovata {len(firma_cerca(xkc, fi, inizio, fine))} volte nel driver,"
                  f" {len(firma_cerca(xkc, fi, TESTA, len(xkc)))} nella collezione")
        rets, n_ins = [], 0
        for ins in cs.disasm(cb, cv):
            n_ins += 1
            if ins.mnemonic == "ret":
                rets.append(ins.address - cv)
        print(f"   istruzioni {n_ins}, ritorni a +{[hex(r) for r in rets]}")
        if chiave == "getDisplayStatus":
            tutte = list(cs.disasm(cb, cv))
            print("   fine della funzione:")
            for ins in tutte[max(0, len(tutte) - 60):]:
                extra = ""
                if ins.mnemonic in ("call", "jmp") and ins.operands and ins.operands[0].type == X.X86_OP_IMM:
                    extra = "  ; " + nome(ins.operands[0].imm - delta)
                print(f"     +{ins.address - cv:04x} {ins.mnemonic} {ins.op_str}{extra}")
            print(f"   fine attesa (mov eax, r15d ... ret) {cb.count(FINE_APPLE)} volte")
        if chiave in ("doAttribute", "IsHPDLow") or lung <= 200:
            for ins in list(cs.disasm(cb, cv))[:40]:
                extra = ""
                if ins.mnemonic in ("call", "jmp") and ins.operands and ins.operands[0].type == X.X86_OP_IMM:
                    extra = "  ; " + nome(ins.operands[0].imm - delta)
                print(f"     +{ins.address - cv:04x} {ins.mnemonic} {ins.op_str}{extra}")
        if chiave == "doAttribute":
            for ins in cs.disasm(cb, cv):
                if "0x923" in ins.op_str:
                    print(f"   0x923 a +{ins.address - cv:#x}: {ins.mnemonic} {ins.op_str}")
    print("\n== simboli che parlano di schermo acceso, AGDC, hotplug, LSPCON (fino a 150)")
    for v, n in [s for s in simboli if CERCA.search(s[1]) and not s[1].startswith("__ZTV")][:150]:
        print(f"   {v + delta:#x} {n[:170]}")
    print("\n== getPlatformID (byte di chiavetta-intel.sh)")
    print(f"   nel driver della collezione: {len([m for m in re.finditer(re.escape(PIATTAFORMA), xkc[inizio:fine])])} volte")
    print("\n== sezioni del driver nella collezione")
    for sg, nm, a, n, o in csez:
        print(f"   {sg},{nm}: {a:#x}+{n:#x} (fine {a + n:#x})")
    print("\n== spazio libero in fondo al segmento eseguibile")
    try:
        c, f1 = _spazio(xkc, base, inizio, fine, 0x40)
        print(f"   pezzetto possibile a {c - TESTA + base:#x}, fine del segmento {f1 - TESTA + base:#x} ({f1 - c} byte)")
    except ValueError as e:
        print(f"   {e}")
    print("\n== testi del driver con AGDC, online, hotplug (fino a 60)")
    for m in list(re.finditer(rb"[\x20-\x7e]{6,}", xkc[inizio:fine])):
        t = m.group().decode()
        if re.search(r"AGDC|nline|[Hh]ot ?[Pp]lug|HPD|LSPCON|[Ss]ink [Cc]ount|getDisplayStatus|DisplayStatus", t):
            print(f"   {t[:160]}")
    # prova delle varianti su una copia in memoria
    print("\n== prova delle varianti in memoria")
    for vv in (["p3ea50004"], ["p3ea50009"]):
        try:
            nuovo, note = applica(xkc, vv)
            print(f"   {vv}: {note}; stato dopo: {stato(nuovo)}; di nuovo com'era: {applica(nuovo, [])[0] == xkc}")
        except ValueError as e:
            print(f"   {vv}: {e}")
    if "getDisplayStatus" in nomi_ok:
        v, cv, lung = nomi_ok["getDisplayStatus"]
        fi = firma(cva_off(cv), 24)
        FIRME["getDisplayStatus"] = fi
        try:
            nuovo, note = applica(xkc, ["online"])
            back, _ = applica(nuovo, [])
            print(f"   online (firma 24 di questa prova): {note}; stato dopo: {stato(nuovo)}; tolta = come Apple: {back == xkc}")
            c = cva_off(cv)
            print("   inizio della funzione dopo: " + "; ".join(f"{i.mnemonic} {i.op_str}" for i in list(cs.disasm(nuovo[c:c + 16], cv))[:3]))
            dst = cv + 5 + struct.unpack_from("<i", nuovo, c + 1)[0]
            print("   pezzetto: " + "; ".join(f"{i.mnemonic} {i.op_str}" for i in cs.disasm(nuovo[cva_off(dst):cva_off(dst) + 0x18], dst)))
            print("   corpo: " + "; ".join(f"{i.mnemonic} {i.op_str}" for i in cs.disasm(nuovo[cva_off(dst) + 0x30:cva_off(dst) + 0x40], dst + 0x30))[:300])
        except ValueError as e:
            print(f"   online: {e}")
    return 0


def sul_posto(path: str, prima: bytes, dopo: bytes) -> None:
    """scrive solo i pezzi cambiati, al loro posto (la partizione EFI può non avere spazio per una seconda copia)"""
    if len(prima) != len(dopo):
        raise ValueError("grandezza cambiata")
    pezzi, i = [], 0
    while i < len(prima):
        if prima[i] != dopo[i]:
            j = i
            while j < len(prima) and prima[j] != dopo[j]:
                j += 1
            pezzi.append((i, j))
            i = j
        else:
            i += 1
    if not pezzi:
        return
    with open(path, "r+b") as fh:
        for a, b in pezzi:
            fh.seek(a)
            fh.write(dopo[a:b])
        fh.flush()
        os.fsync(fh.fileno())
    if open(path, "rb").read() != dopo:
        raise OSError("xkc.bin riletta diversa da quella scritta")


# --- immagine (mtools) ---------------------------------------------------------------------------------------------------
def _leggi(img: str) -> bytes:
    env = dict(os.environ, MTOOLS_SKIP_CHECK="1")
    return subprocess.run(["mcopy", "-n", "-i", img, XKC, "-"], check=True, capture_output=True, env=env).stdout


def _scrivi(img: str, dati: bytes) -> None:
    env = dict(os.environ, MTOOLS_SKIP_CHECK="1")
    with tempfile.TemporaryDirectory() as t:
        f = os.path.join(t, "xkc.bin")
        with open(f, "wb") as h:
            h.write(dati)
        subprocess.run(["mcopy", "-o", "-n", "-i", img, f, XKC], check=True, env=env)
    if _leggi(img) != dati:
        raise OSError("riletta diversa da quella scritta")


def main(argv: list[str]) -> int:
    try:
        if argv[:1] == ["analizza"] and len(argv) == 3:
            return analizza(argv[1], argv[2])
        if argv[:1] == ["stato"] and len(argv) == 2:
            print(stato(open(argv[1], "rb").read()))
            return 0
        if argv[:1] == ["metti"] and len(argv) == 3:
            d = open(argv[2], "rb").read()
            nuovo, note = applica(d, argv[1].split(","))
            sul_posto(argv[2], d, nuovo)
            print("; ".join(note) or "com'era", "->", stato(nuovo))
            return 0
        if argv[:2] == ["immagine", "stato"] and len(argv) == 3:
            print(stato(_leggi(argv[2])))
            return 0
        if argv[:2] in (["immagine", "metti"], ["immagine", "togli"]) and len(argv) in (3, 4):
            img = argv[-1]
            vv = argv[2].split(",") if argv[1] == "metti" and len(argv) == 4 else []
            d = _leggi(img)
            nuovo, note = applica(d, vv)
            if nuovo != d:
                _scrivi(img, nuovo)
            print("; ".join(note) or "com'era", "->", stato(nuovo))
            return 0
    except ValueError as e:
        print(f"non fatto: {e}")
        return 4
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"errore: {e}")
        return 1
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
