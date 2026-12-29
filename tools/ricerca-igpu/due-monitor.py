#!/usr/bin/env python3
"""Due monitor insieme con il driver dello schermo KBL di Tahoe: ogni schermo si riaccende da capo.

    due-monitor.py stato DRIVER        originale, corretto o sconosciuto
    due-monitor.py correggi DRIVER

DRIVER è l'eseguibile di AppleIntelKBLGraphicsFramebuffer (x86_64). Quando macOS prende gli schermi dal BIOS, la funzione
hwRegsNeedUpdate decide se i registri di un'uscita vanno riscritti. Con due monitor può rispondere «no» per un'uscita che
invece va riaccesa, e quella resta nera (descritto in WhateverGreen, kern_igfx.cpp, «Force Complete Modeset»: HDMI e DVI
insieme). Qui risponde sempre «sì», come fa WhateverGreen per gli schermi esterni. Solo per i PC fissi: lo schermo interno di
un portatile deve seguire la funzione vera.

La funzione si trova con il suo nome. Se manca, è doppia, è troppo corta o il driver ci scrive sopra quando si carica, non
si scrive niente. Uscita 0: è come si voleva, riletto dal file. 4: non riconosciuto, file com'era. 1: errore.
"""
import struct
import sys

NOME = (b"__ZN31AppleIntelFramebufferController16hwRegsNeedUpdateEP21AppleIntelFramebufferP21AppleIntelDisplayPath"
        b"PNS_10CRTCParamsEPK29IODetailedTimingInformationV2")
SEMPRE = bytes.fromhex("b801000000c3")          # mov eax, 1; ret


class Sconosciuto(Exception):
    pass


def posto(d: bytes) -> int:
    """Dove comincia la funzione nel file. Sconosciuto se non è il driver atteso."""
    try:
        return _posto(d)
    except (struct.error, IndexError):
        raise Sconosciuto("eseguibile rovinato") from None


def _posto(d: bytes) -> int:
    if struct.unpack_from("<II", d) != (0xFEEDFACF, 0x01000007):
        raise Sconosciuto("non è un eseguibile Mach-O x86_64")
    codice, segmenti, simboli, sposta = [], [], None, []
    p = 32
    for _ in range(struct.unpack_from("<I", d, 16)[0]):
        cmd, size = struct.unpack_from("<II", d, p)
        if size < 8:
            raise Sconosciuto("eseguibile rovinato")
        if cmd == 0x19:                                         # LC_SEGMENT_64
            segmenti.append(struct.unpack_from("<Q", d, p + 24)[0])
            for k in range(struct.unpack_from("<I", d, p + 64)[0]):
                s = p + 72 + k * 80
                va, n = struct.unpack_from("<QQ", d, s + 32)
                fo, _, _, _, fl = struct.unpack_from("<5I", d, s + 48)
                if fl & 0x80000400:
                    codice.append((va, n, fo))
        elif cmd == 0x2:                                        # LC_SYMTAB
            simboli = struct.unpack_from("<4I", d, p + 8)
        elif cmd == 0xB:                                        # LC_DYSYMTAB: rilocazioni esterne e locali
            sposta = [struct.unpack_from("<II", d, p + 64), struct.unpack_from("<II", d, p + 72)]
        p += size
    if not simboli:
        raise Sconosciuto("senza nomi delle funzioni")
    so, n, st, stn = simboli
    trovati, inizi = set(), set()
    for k in range(n):
        x, t, _, _, v = struct.unpack_from("<IBBHQ", d, so + k * 16)
        if t & 0xE0 or t & 0x0E != 0x0E:                        # solo quelli definiti qui
            continue
        inizi.add(v)
        if d[st + x:d.index(b"\0", st + x, st + stn)] == NOME:
            trovati.add(v)
    if len(trovati) != 1:
        raise Sconosciuto(f"hwRegsNeedUpdate trovata {len(trovati)} volte")
    va, = trovati
    sezione = [(a, m, f) for a, m, f in codice if a <= va < a + m]
    if len(sezione) != 1:
        raise Sconosciuto("hwRegsNeedUpdate fuori dal codice")
    a, m, f = sezione[0]
    if min([v for v in inizi if v > va] + [a + m]) - va < len(SEMPRE):
        raise Sconosciuto("hwRegsNeedUpdate troppo corta")
    for dove, quante in sposta:
        for k in range(quante):
            r = struct.unpack_from("<i", d, dove + k * 8)[0]
            if any(va - 8 < b + r < va + len(SEMPRE) for b in {0, *segmenti}):
                raise Sconosciuto("il caricamento del driver riscrive l'inizio di hwRegsNeedUpdate")
    return f + va - a


def stato(d: bytes) -> str:
    i = posto(d)
    return "corretto" if d[i:i + len(SEMPRE)] == SEMPRE else "originale"


def corretto(d: bytes) -> bytes:
    i = posto(d)
    return d[:i] + SEMPRE + d[i + len(SEMPRE):]


def main(a: list) -> int:
    if len(a) != 2 or a[0] not in ("stato", "correggi"):
        print(__doc__, file=sys.stderr)
        return 2
    try:
        with open(a[1], "rb") as f:
            prima = f.read()
        if a[0] == "stato":
            print(stato(prima))
            return 0
        nuovo = corretto(prima)
        if nuovo != prima:
            with open(a[1], "r+b") as f:
                f.write(nuovo)
        with open(a[1], "rb") as f:
            if f.read() != nuovo:
                raise OSError("riletto diverso")
        print("due monitor: ogni schermo si riaccende da capo (hwRegsNeedUpdate, 1 posto, riletto)")
        return 0
    except Sconosciuto as e:
        print(f"due monitor: sconosciuto, driver lasciato com'era: {e}")
        return 4
    except OSError as e:
        print(f"due monitor: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
