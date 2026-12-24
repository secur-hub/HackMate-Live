#!/usr/bin/env python3
"""Aggiunge a un Mach-O x86_64 (singolo) un comando LC_LOAD_WEAK_DYLIB verso una nostra libreria, nello spazio libero
tra i comandi e il primo contenuto del file. Poi il file va rifirmato (m27aot --sign, come già fanno i nostri script).

    aggiungi-dylib.py FILE /usr/lib/HMLMetalAdattatore.dylib [--prova]

Perché: con il main nuovo di Anathema (lista di fiducia, 084301ec) WindowServer e MTLCompilerService sono programmi di
piattaforma e la politica di dyld di AnathemaAMFI toglie loro le variabili DYLD_: DYLD_INSERT_LIBRARIES non porta più
l'adattatore. Se invece il driver Metal che rifirmiamo noi (AppleIntelKBLGraphicsMTLDriver, che WindowServer carica da
solo) chiede l'adattatore fra le sue librerie, dyld lo carica con lui, senza variabili e senza allentare niente.
«Debole»: se l'adattatore manca il driver si carica lo stesso. Con --prova dice solo se c'è posto.
"""
import struct
import sys

LC_SEGMENT_64, LC_LOAD_WEAK_DYLIB = 0x19, 0x80000018
LC_DYLIBS = (0xC, LC_LOAD_WEAK_DYLIB, 0x8000001F, 0x80000023)   # LOAD, WEAK, REEXPORT, LOAD_UPWARD


def spazio(d):
    """(fine dei comandi, primo byte occupato dopo l'intestazione, comandi, nomi delle librerie già chieste)."""
    if d[:4] != b"\xcf\xfa\xed\xfe" or struct.unpack_from("<I", d, 4)[0] != 0x01000007:
        sys.exit("non è un Mach-O x86_64 singolo")
    ncmds, sizeofcmds = struct.unpack_from("<II", d, 16)
    fine, primo, p, nomi = 32 + sizeofcmds, len(d), 32, []
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", d, p)
        if cmd == LC_SEGMENT_64:
            fileoff, filesize = struct.unpack_from("<QQ", d, p + 40)
            nsect = struct.unpack_from("<I", d, p + 64)[0]
            if filesize and fileoff:
                primo = min(primo, fileoff)
            for s in range(nsect):
                q = p + 72 + 80 * s
                off, flags = struct.unpack_from("<I", d, q + 48)[0], struct.unpack_from("<I", d, q + 64)[0]
                if off and flags & 0xFF not in (1, 0xC, 0x12):   # zerofill: nessun byte nel file
                    primo = min(primo, off)
        elif cmd in LC_DYLIBS:
            o = struct.unpack_from("<I", d, p + 8)[0]
            nomi.append(d[p + o:p + size].split(b"\0", 1)[0].decode())
        p += size
    return fine, primo, ncmds, nomi


def main():
    args = [a for a in sys.argv[1:] if a != "--prova"]
    if len(args) != 2:
        sys.exit(__doc__)
    f, lib = args
    d = bytearray(open(f, "rb").read())
    fine, primo, ncmds, nomi = spazio(d)
    nome = lib.encode() + b"\0"
    lc = 24 + len(nome)
    lc += -lc % 8
    libero = primo - fine
    print(f"{f.rsplit('/', 1)[-1]}: {ncmds} comandi, {libero} byte liberi dopo di loro, ne servono {lc}")
    if lib in nomi:
        print(f"  {lib} c'è già")
        return
    if lc > libero:
        sys.exit("  non c'è posto: serve un'altra strada")
    if "--prova" in sys.argv:
        return
    if any(d[fine:fine + lc]):
        sys.exit("  lo spazio dopo i comandi non è vuoto")
    # nome, ora (2), versione corrente e di compatibilità (1.0.0)
    d[fine:fine + lc] = struct.pack("<IIIIII", LC_LOAD_WEAK_DYLIB, lc, 24, 2, 0x10000, 0x10000) + nome.ljust(lc - 24, b"\0")
    struct.pack_into("<II", d, 16, ncmds + 1, fine - 32 + lc)
    open(f, "wb").write(d)
    print(f"  aggiunto LC_LOAD_WEAK_DYLIB {lib}: rifirmare il file (m27aot --sign)")


if __name__ == "__main__":
    main()
