#!/usr/bin/env python3
"""La lista dei programmi di sistema (trust cache) dentro la collezione dei driver di una chiavetta di Anathema.

Dal main di Anathema d7a1104 in poi (merge #468, f6249666) la lista sta nella collezione (xkc.bin), dentro AnathemaAMFI,
in uno spazio segnato da «AnathemaTCSlot1». Il caricatore la controlla prima di avviare il kernel: se manca, è vuota o
rovinata non avvia macOS (a meno di anx_no_trust_list=1 negli argomenti, e solo per una lista vuota apposta).
La lista porta l'UUID del volume per cui è stata fatta.

chiavetta-intel.sh rifà la collezione con i driver Intel per una copia già costruita: con questo programma riprende la
lista dalla collezione della copia, così la collezione nuova porta la stessa e il caricatore la accetta.

  lista-fiducia.py XKC USCITA [--uuid UUID]
    scrive in USCITA la lista trovata in XKC (gli stessi byte che il passo 81 mette in trustcache.bin)
    esce con 0 se l'ha scritta, 2 se la collezione non ha una lista (niente spazio, o spazio vuoto), 1 se è rovinata
    o, con --uuid, se è di un altro volume.

Stesse regole di crates/anathema-xboot/src/trustlist.rs e del formato di tools/m27/kext/AnathemaAMFI/trustcache.h:
  spazio  16 byte di segno, spazio u32, lunghezza u32, poi lo spazio; 16 byte prima del segno la grandezza 24 + spazio
  lista   «ANTC», versione u32 = 1, UUID (16 byte, ordine RFC 4122), quante voci u32, riservato u32 = 0;
          voci da 22 byte (cdhash di 20, tipo, segni) in ordine crescente; in fondo lo SHA-256 di tutto quello prima
"""
import hashlib
import struct
import sys
import uuid as uuidmod

SEGNO = b"AnathemaTCSlot1\0"
TESTA_SPAZIO = 24
PRIMA = 16
TESTA = 32
VOCE = 22
CODA = 32
MAX_VOCI = 1 << 20


class Rovinata(Exception):
    pass


def spazio(kc: bytes) -> bytes | None:
    """I byte della lista nello spazio di AnathemaAMFI; None se lo spazio non c'è, b"" se è vuoto."""
    at = kc.find(SEGNO)
    if at < 0:
        return None
    if kc.find(SEGNO, at + 1) >= 0:
        raise Rovinata("ci sono due spazi per la lista")
    if len(kc) < at + TESTA_SPAZIO:
        raise Rovinata("spazio tagliato")
    room, lung = struct.unpack_from("<II", kc, at + 16)
    if (lung > room or len(kc) - at - TESTA_SPAZIO < room or at < PRIMA
            or struct.unpack_from("<I", kc, at - PRIMA)[0] != TESTA_SPAZIO + room):
        raise Rovinata("le grandezze dello spazio non tornano")
    return kc[at + TESTA_SPAZIO:at + TESTA_SPAZIO + lung]


def controlla(lista: bytes) -> tuple[str, int]:
    """UUID del volume (testo, maiuscolo) e numero di programmi; Rovinata se la lista non va."""
    if len(lista) < TESTA + CODA:
        raise Rovinata("lista troppo corta")
    magia, versione = lista[:4], struct.unpack_from("<I", lista, 4)[0]
    n, riservato = struct.unpack_from("<II", lista, 24)
    if magia != b"ANTC" or versione != 1 or riservato != 0:
        raise Rovinata("intestazione della lista sbagliata")
    if n > MAX_VOCI or len(lista) != TESTA + n * VOCE + CODA:
        raise Rovinata("la grandezza non torna con il numero di voci")
    if hashlib.sha256(lista[:-CODA]).digest() != lista[-CODA:]:
        raise Rovinata("SHA-256 della lista sbagliato")
    voci = [lista[TESTA + i * VOCE:TESTA + i * VOCE + 20] for i in range(n)]
    if any(a >= b for a, b in zip(voci, voci[1:])):
        raise Rovinata("voci non in ordine crescente")
    return str(uuidmod.UUID(bytes=bytes(lista[8:24]))).upper(), n


def main(argv: list[str]) -> int:
    args = list(argv)
    voluto = None
    if "--uuid" in args:
        i = args.index("--uuid")
        voluto = args[i + 1].strip().upper()
        del args[i:i + 2]
    if len(args) != 2:
        print("uso: lista-fiducia.py XKC USCITA [--uuid UUID]", file=sys.stderr)
        return 1
    with open(args[0], "rb") as f:
        kc = f.read()
    try:
        lista = spazio(kc)
        if not lista:
            print("nessuna lista dei programmi di sistema nella collezione"
                  + (" (spazio vuoto)" if lista is not None else " (niente spazio: AnathemaAMFI più vecchia)"))
            return 2
        vol, n = controlla(lista)
    except Rovinata as e:
        print(f"lista dei programmi di sistema rovinata: {e}", file=sys.stderr)
        return 1
    if voluto and vol != voluto:
        print(f"la lista è del volume {vol}, non di {voluto}", file=sys.stderr)
        return 1
    with open(args[1], "wb") as f:
        f.write(lista)
    print(f"lista dei programmi di sistema: {n} programmi, volume {vol}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
