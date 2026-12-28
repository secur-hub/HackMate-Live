#!/usr/bin/env python3
# Derivato da HacktinMac (https://github.com/minhnhan-tran/macOS27-HacktinMac), commit a9659189f3fd526b933ed2420c25eaf67d763acd:
#   patches/golden-gate-amd-metal-polaris/src/managed_to_shared.py   (correzioni "managed" del driver Metal)
#   patches/golden-gate-amd-metal-polaris/src/shared_heaps.py        (correzione "heap" del driver Metal)
#   patches/golden-gate-amd-media-gl/src/edit_vce_irq.py             (correzione "vce" del kext AMDSupport)
# Autore: minhnhan-tran. Licenza MIT, Copyright (c) 2026 lythka: testo intero in LICENZA-HacktinMac.txt, qui accanto.
# Cambiato da noi: un solo programma; ricerca limitata a __TEXT,__text; tutto o niente; "vce" lavora sul kext del KDK
# prima di kcbuild (l'originale lavora sulla collezione System già collegata); riserva per "heap"; prova a secco.
"""Correzioni di pochi byte ai pezzi di Polaris di Tahoe 26.7.3 (25G342), sulla copia della prova, mai sugli originali.

  polaris-correzioni.py metal FILE [--prova]       FILE = AMDMTLBronzeDriver tagliato, PRIMA della firma ad hoc
  polaris-correzioni.py vce CARTELLA [--prova]     CARTELLA = copia dei kext AMD del KDK, PRIMA di kcbuild

metal
  managed  -[BronzeMtlDevice newBufferWithLength:options:] e newBufferWithBytes:length:options: creano «Shared» i buffer
           chiesti «Managed» (bit 4 delle opzioni). QuartzCore di macOS 27 scrive i suoi buffer dopo aver avvisato la
           scheda (didModifyRange:) o senza avvisarla: su una scheda separata il fotogramma dopo usa dati vecchi
           (sfarfallio del vetro, barre nere). «Private» e gli altri bit non cambiano.
  heap     -[BronzeMtlDevice supportsSharedStorageHeapResources] risponde sì. Il driver risponde no per la RX 580 e
           macOS 27 chiede lo stesso heap «Shared» (MPSGraph): mediaanalysisd e simili si chiudono con un errore.
vce
  AtiFbInterrupt::enable(void*) di AMDSupport riaccende sempre l'interruzione del codificatore video: senza, la prima
  codifica dopo l'accensione aspetta fino allo scadere del tempo (circa 3 minuti visti dall'autore sulla RX 580).

Ogni sequenza deve esserci una volta sola nel codice; altrimenti si esce con errore e il file resta com'era. Se la
correzione c'è già non fa niente. --prova dice solo che cosa farebbe. Stampa nomi e posizioni, mai contenuti dei file.
"""
import os
import plistlib
import re
import struct
import sys

CPU_X86_64, MH_MAGIC_64, LC_SEGMENT_64 = 0x01000007, 0xFEEDFACF, 0x19

# nome: (sequenza originale, sequenza nuova), di pari lunghezza
MANAGED = {
    # opzioni in rbx, lunghezza in r14, dispositivo in r15
    "managed newBufferWithLength:options:": (
        "48c7042400000000" "4889c7" "4c89fa" "31c9" "4d89f0" "4989d9",
        "4889c7" "4c89fa" "31c9" "48890c24" "4d89f0" "4989d9" "4180e1ef"),    # and r9b, 0xef
    # opzioni in r15, lunghezza in rbx, dispositivo in r12
    "managed newBufferWithBytes:length:options:": (
        "48c7042400000000" "4889c7" "4c89e2" "31c9" "4989d8" "4d89f9",
        "4889c7" "4c89e2" "31c9" "48890c24" "4989d8" "4d89f9" "4180e1ef"),
}
# push rbp; mov rbp,rsp; mov rax,[rip+X]; movsx eax,byte [rdi+rax+0x25a0]; pop rbp; ret  ->  ... mov eax,1; nop ...
HEAP = ("554889e5" "488b053f240733" "0fbe8407a0250000" "5dc3",
        "554889e5" "b801000000" "0f1f840000000000" "6690" "5dc3")
# X dipende da dove la cache mette i dati: riserva con quei 4 byte liberi, il resto (con 0x25a0) uguale
HEAP_RISERVA = re.compile(re.escape(bytes.fromhex("554889e5488b05")) + b".{4}"
                          + re.escape(bytes.fromhex("0fbe8407a02500005dc3")), re.S)
# mov rax,[rbp-0x30]; mov al,[rax+0x84]; and al,1; movzx ecx,al; xor eax,eax; cmp eax,ecx; jne +0xb -> nop nop; ...
VCE = ("488b45d08a80840000002401" "0fb6c831c039c8" "750b" "488b7dd0e8",
       "488b45d08a80840000002401" "0fb6c831c039c8" "9090" "488b7dd0e8")


class Errore(Exception):
    pass


def fette(d):
    """Posizioni delle parti x86_64 (e x86_64h) di un Mach-O singolo o universale."""
    if d[:4] == b"\xca\xfe\xba\xbe":
        n = struct.unpack_from(">I", d, 4)[0]
        if n < 40:
            for i in range(n):
                cpu, _, off, _, _ = struct.unpack_from(">5I", d, 8 + 20 * i)
                if cpu == CPU_X86_64:
                    yield off
    elif len(d) >= 32 and struct.unpack_from("<II", d) == (MH_MAGIC_64, CPU_X86_64):
        yield 0


def testo(d, base):
    """(inizio, fine) nel file della sezione __TEXT,__text della parte che comincia a base."""
    if struct.unpack_from("<II", d, base) != (MH_MAGIC_64, CPU_X86_64):
        raise Errore("la parte a %#x non è un Mach-O x86_64" % base)
    ncmds = struct.unpack_from("<I", d, base + 16)[0]
    p, trovate = base + 32, []
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", d, p)
        if size < 8 or p + size > len(d):
            raise Errore("comandi di caricamento non validi")
        if cmd == LC_SEGMENT_64:
            for i in range(struct.unpack_from("<I", d, p + 64)[0]):
                s = p + 72 + 80 * i
                if d[s:s + 16].rstrip(b"\0") == b"__text" and d[s + 16:s + 32].rstrip(b"\0") == b"__TEXT":
                    lung, off = struct.unpack_from("<QI", d, s + 40)
                    trovate.append((base + off, base + off + lung))
        p += size
    if len(trovate) != 1:
        raise Errore("sezioni __TEXT,__text: %d, ne serve una" % len(trovate))
    if trovate[0][1] > len(d):
        raise Errore("__text finisce oltre il file")
    return trovate[0]


def posti(d, seq, lo, hi):
    out, i = [], d.find(seq, lo, hi)
    while i >= 0:
        out.append(i)
        i = d.find(seq, i + 1, hi)
    return out


def correggi(d, nome, coppia, lo, hi, riserva=None):
    """Applica una correzione in d (bytearray); dice che cosa ha fatto. Errore se la sequenza non è una sola."""
    vecchia, nuova = map(bytes.fromhex, coppia)
    assert len(vecchia) == len(nuova), nome
    qui, fatte, come = posti(d, vecchia, lo, hi), posti(d, nuova, lo, hi), ""
    if not qui and riserva is not None:
        # finditer sulla sezione sola: le posizioni tornano riferite al file
        qui = [lo + m.start() for m in riserva.finditer(bytes(d[lo:hi]))]
        come = " (sequenza di riserva: lo spostamento dei dati è diverso da quello di HacktinMac)" if qui else ""
    if not qui and len(fatte) == 1:
        return "%s: c'è già, a %#x" % (nome, fatte[0])
    if len(qui) != 1 or fatte:
        raise Errore("%s: sequenza trovata %d volte (già corretta: %d), ne serve una" % (nome, len(qui), len(fatte)))
    d[qui[0]:qui[0] + len(nuova)] = nuova
    return "%s: corretta a %#x%s" % (nome, qui[0], come)


def metal(d):
    parti = list(fette(d))
    if len(parti) != 1:
        raise Errore("parti x86_64: %d, ne serve una" % len(parti))
    lo, hi = testo(d, parti[0])
    righe = [correggi(d, n, c, lo, hi) for n, c in MANAGED.items()]
    return righe + [correggi(d, "heap supportsSharedStorageHeapResources", HEAP, lo, hi, HEAP_RISERVA)]


def vce(d):
    parti = list(fette(d))
    if not parti:
        raise Errore("nessuna parte x86_64")
    return [correggi(d, "vce AtiFbInterrupt::enable(void*)", VCE, *testo(d, b)) for b in parti]


def eseguibile(cartella, kext):
    """L'eseguibile di kext (nome.kext) sotto cartella; ce ne deve essere uno solo."""
    trovati = []
    for r, dirs, _ in os.walk(cartella):
        dirs.sort()
        if os.path.basename(r) != kext:
            continue
        for ip in (r + "/Contents/Info.plist", r + "/Info.plist"):
            if os.path.isfile(ip):
                with open(ip, "rb") as f:
                    exe = plistlib.load(f).get("CFBundleExecutable")
                trovati += [c for c in (r + "/Contents/MacOS/" + str(exe), r + "/" + str(exe)) if exe and os.path.isfile(c)][:1]
                break
    if len(trovati) != 1:
        raise Errore("%s con eseguibile: %d, ne serve uno" % (kext, len(trovati)))
    return trovati[0]


def main(argv):
    secco = "--prova" in argv
    a = [x for x in argv if x != "--prova"]
    if len(a) != 2 or a[0] not in ("metal", "vce"):
        print(__doc__)
        return 2
    try:
        f = a[1] if a[0] == "metal" else eseguibile(a[1], "AMDSupport.kext")
        with open(f, "rb") as h:
            prima = h.read()
        d = bytearray(prima)
        righe = (metal if a[0] == "metal" else vce)(d)
    except (Errore, struct.error) as e:
        print("correzioni %s: NON fatte, file lasciato com'era: %s" % (a[0], e))
        return 1
    for r in righe:
        print("correzioni %s: %s%s" % (os.path.basename(f), r, " [solo prova]" if secco else ""))
    if not secco and d != prima:
        with open(f, "wb") as h:
            h.write(d)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
