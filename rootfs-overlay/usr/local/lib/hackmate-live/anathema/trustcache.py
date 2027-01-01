#!/usr/bin/env python3
"""La lista di fiducia (trust cache) di Anathema dentro un caricatore (\\anathema\\xkc.bin), per ripara-meteo.sh.

Il formato è quello di crates/anathema-media/src/trustcache.rs (Anathema 070cf06): intestazione di 32 byte («ANTC»,
versione 1, UUID del volume, numero di voci, 0), voci di 22 byte (cdhash di 20 byte, tipo di hash, segni) in ordine di
cdhash e senza doppi, in fondo lo SHA-256 di tutto quello che viene prima. Nella collezione dei driver la lista sta dopo il
segno «AnathemaTCSlot1\\0», lo spazio (u32) e la lunghezza (u32). Si legge con gli stessi controlli del kext; la si mette nel
caricatore con «anathema-media trust-cache-embed», non da qui.

  trustcache.py info XKC|LISTA            volume, voci, quante di m27aot
  trustcache.py contiene XKC LISTA        0 se ogni cdhash di LISTA è anche nella lista di XKC
  trustcache.py unisci XKC LISTA USCITA   USCITA = la lista di XKC (con il suo volume) più le voci di LISTA
"""
import hashlib
import struct
import sys

MAGIC, VERSION, HEADER, ENTRY, TRAILER = b"ANTC", 1, 32, 22, 32
MAX_ENTRIES = 1 << 20
SLOT_MARK = b"AnathemaTCSlot1\0"
FLAG_M27AOT = 1


def decode(b):
    if len(b) < HEADER + TRAILER or b[:4] != MAGIC:
        raise ValueError("non è una lista di fiducia di Anathema")
    version, n, reserved = struct.unpack_from("<I", b, 4)[0], *struct.unpack_from("<II", b, 24)
    if version != VERSION or reserved != 0 or n > MAX_ENTRIES or len(b) != HEADER + n * ENTRY + TRAILER:
        raise ValueError("intestazione sbagliata")
    if hashlib.sha256(b[:-TRAILER]).digest() != b[-TRAILER:]:
        raise ValueError("la somma di controllo non torna")
    voci, prima = {}, None
    for i in range(n):
        e = b[HEADER + i * ENTRY:HEADER + (i + 1) * ENTRY]
        if prima is not None and e[:20] <= prima:
            raise ValueError("voci fuori ordine o doppie")
        prima = e[:20]
        voci[e[:20]] = (e[20], e[21])
    return b[8:24], voci


def encode(uuid, voci):
    out = bytearray(MAGIC + struct.pack("<I", VERSION) + uuid + struct.pack("<II", len(voci), 0))
    for c in sorted(voci):
        out += c + bytes(voci[c])
    return bytes(out + hashlib.sha256(out).digest())


def lista(percorso):
    """La lista di un file: di una collezione dei driver (xkc.bin) o da sola (trustcache.bin)."""
    b = open(percorso, "rb").read()
    if b[:4] == MAGIC:
        return decode(b)
    i = b.find(SLOT_MARK)
    if i < 0 or b.find(SLOT_MARK, i + 1) >= 0:
        raise ValueError(f"{percorso}: nessun posto (o più di uno) per la lista di fiducia")
    cap, n = struct.unpack_from("<II", b, i + len(SLOT_MARK))
    if not 0 < n <= cap:
        raise ValueError(f"{percorso}: la lista di fiducia è vuota")
    inizio = i + len(SLOT_MARK) + 8
    return decode(b[inizio:inizio + n])


def testo_uuid(u):
    h = u.hex().upper()
    return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}"


def main(argv):
    try:
        if len(argv) == 3 and argv[1] == "info":
            u, v = lista(argv[2])
            aot = sum(1 for t, f in v.values() if f & FLAG_M27AOT)
            print(f"lista di fiducia: build {testo_uuid(u)} voci {len(v)} (m27aot {aot})")
            return 0
        if len(argv) == 4 and argv[1] == "contiene":
            _, v = lista(argv[2])
            _, w = lista(argv[3])
            mancano = [c for c in w if c not in v]
            print(f"mancano {len(mancano)} voci su {len(w)}")
            return 0 if not mancano else 1
        if len(argv) == 5 and argv[1] == "unisci":
            u, v = lista(argv[2])
            _, w = lista(argv[3])
            for c, (t, f) in w.items():
                if c in v and v[c][0] != t:
                    raise ValueError("lo stesso cdhash con due tipi di hash")
                v[c] = (t, (v[c][1] if c in v else 0) | f)
            dati = encode(u, v)
            decode(dati)
            open(argv[4], "wb").write(dati)
            print(f"lista di fiducia: build {testo_uuid(u)} voci {len(v)} ({len(dati)} byte)")
            return 0
    except (OSError, ValueError) as e:
        print(f"trustcache.py: {e}", file=sys.stderr)
        return 2
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
