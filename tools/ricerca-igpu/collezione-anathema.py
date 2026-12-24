#!/usr/bin/env python3
"""Due controlli sull'insieme dei driver del kernel (xkc.bin) di Anathema, per le versioni dal loro main d7a1104 in poi.

    collezione-anathema.py lista XKC USCITA
        copia in USCITA la lista dei programmi di sistema (trust cache) che c'è dentro XKC, nel posto che AnathemaAMFI
        tiene per lei («AnathemaTCSlot1»). È quello che fa `anathema-core collection --installed-xkc` (6f737459,
        9c4f920b): la collezione nuova prende la lista di quella installata. Esce con 0 se la lista c'è, con 2 se XKC
        non ha il posto per una lista (collezione di prima, per esempio della 0.1.0), con 3 se il posto è vuoto, con 1 se
        è rovinato. La lista non si controlla tutta qui: lo fa `anathema-media trust-cache-info`.

    collezione-anathema.py confronta INSTALLATA NUOVA
        la regola di 61b2b397 (anathema-core kc.rs, fits): ogni kext di INSTALLATA deve essere anche in NUOVA, quelli di
        Apple nella stessa versione, i loro (net.summyt.) non più vecchi. I kext in più di NUOVA vanno bene. Esce con 1 ed
        elenca quelli che mancano.

    collezione-anathema.py kext XKC
        elenca identificativo e versione di ogni kext di XKC.

    collezione-anathema.py aggiungi LISTA VOCI USCITA
        solo per le prove con la lista accesa (prova-igpu-macos, metal): scrive in USCITA la lista LISTA (trustcache.bin)
        più i CDHash di VOCI (righe «CDHash, tipo di hash, nome», come le scrive diritti-amfi.py --voci), con il segno 8
        («programma di Apple cambiato e rifirmato», come fa il passo 81 per i programmi che la loro costruzione
        corregge). Sono i pezzi che cambiamo nel disco dopo la copia (driver Metal rifirmato, adattatore, pacchetti di
        Tahoe): fuori lista non sarebbero di piattaforma. Stesso UUID, voci in ordine, SHA-256 rifatto. Scrive ogni
        voce aggiunta. Esce con 1 se LISTA è rovinata o VOCI ha righe sbagliate. ATTENZIONE: un pezzo in lista diventa
        di piattaforma per il kernel e passa `anchor apple`: è un rilassamento, solo per le prove.

    collezione-anathema.py finta UUID USCITA
        solo per le prove (prova-f3-kc.yml): una lista finta per il disco UUID, con un solo programma inventato segnato
        «da non rendere di piattaforma». Serve a provare la strada con la lista senza una copia fatta con l'Anathema nuovo.

Solo testo: non scrive niente di Apple, legge l'intestazione e l'elenco dei kext (prelink info).
"""
import hashlib
import plistlib
import struct
import sys

MAGIC = 0x434B58414E41          # anathema-kc link.rs, kcbuild.py: «ANAXKC»
SLOT = b"AnathemaTCSlot1\0"     # trustcache.rs SLOT_MARK
LORO = "net.summyt."            # catalog.rs ANATHEMA_PREFIX


def kext(xkc):
    if len(xkc) < 64:
        sys.exit("xkc.bin più corto della sua intestazione")
    w = struct.unpack_from("<8Q", xkc, 0)
    if w[0] != MAGIC:
        sys.exit(f"non è un xkc.bin di Anathema (magic {w[0]:#x})")
    off, n = 64 + w[3], w[4]
    testo = xkc[off:off + n].rstrip(b"\0")
    radice = plistlib.loads(testo)
    out = []
    for i in radice.get("_PrelinkInfoDictionary", []):
        if isinstance(i, dict) and "CFBundleIdentifier" in i:
            out.append((i["CFBundleIdentifier"], str(i.get("CFBundleVersion", ""))))
    return out


def numero(v):
    out = []
    for p in v.split("."):
        try:
            out.append(int(p))
        except ValueError:
            out.append(0)
    return out


def confronta(installata, nuova):
    nuovi = dict(kext(nuova))
    mancano = []
    for ident, aveva in kext(installata):
        v = nuovi.get(ident)
        if v is None:
            mancano.append(ident)
        elif ident.startswith(LORO) and numero(v) >= numero(aveva):
            pass
        elif v != aveva:
            mancano.append(f"{ident} {aveva} (ha {v})")
    return mancano


def lista(xkc):
    posti = []
    i = xkc.find(SLOT)
    while i >= 0:
        posti.append(i)
        i = xkc.find(SLOT, i + 1)
    if not posti:
        return 2, None, "nessun posto per la lista (collezione di una versione di prima)"
    if len(posti) > 1:
        return 1, None, "più di un posto per la lista"
    testa = posti[0] + len(SLOT)
    if len(xkc) < testa + 8:
        return 1, None, "lista tagliata"
    spazio, lung = struct.unpack_from("<II", xkc, testa)
    if lung == 0:
        return 3, None, "il posto per la lista è vuoto"
    if lung > spazio or len(xkc) < testa + 8 + lung:
        return 1, None, "la lunghezza della lista non torna"
    dati = xkc[testa + 8:testa + 8 + lung]
    if dati[:4] != b"ANTC":
        return 1, None, "la lista non comincia con ANTC"
    return 0, dati, f"lista di {(lung - 64) // 22} programmi ({lung} byte)"


SEGNO_NOSTRO = 8                # trustcache.rs FLAG_APPLE_PATCHED
POSTO_VOCI = 16384              # tc_data.c: AnathemaAMFI ha posto per 16384 programmi


def aggiungi(lista_b, righe):
    """(lista nuova, aggiunte [(cdhash, nome)], già dentro [(cdhash, nome)]); ValueError se qualcosa non va."""
    if len(lista_b) < 64 or lista_b[:4] != b"ANTC" or struct.unpack_from("<I", lista_b, 4)[0] != 1:
        raise ValueError("non è una lista ANTC versione 1")
    n = struct.unpack_from("<I", lista_b, 24)[0]
    if len(lista_b) != 32 + 22 * n + 32 or hashlib.sha256(lista_b[:-32]).digest() != lista_b[-32:]:
        raise ValueError("grandezza o SHA-256 della lista sbagliati")
    voci = {}
    for k in range(n):
        e = lista_b[32 + 22 * k:32 + 22 * k + 22]
        voci[e[:20]] = [e[20], e[21]]
    aggiunte, gia = [], []
    for num, riga in enumerate(righe, 1):
        riga = riga.rstrip("\n")
        if not riga.strip():
            continue
        parti = riga.split("\t")
        try:
            h, tipo = bytes.fromhex(parti[0]), int(parti[1])
        except (ValueError, IndexError):
            raise ValueError(f"riga {num} delle voci sbagliata: {riga[:80]}")
        if len(h) != 20 or not 1 <= tipo <= 5:
            raise ValueError(f"riga {num} delle voci sbagliata: CDHash di {len(h)} byte, tipo {tipo}")
        nome = parti[2] if len(parti) > 2 else "?"
        v = voci.get(h)
        if v is None:
            voci[h] = [tipo, SEGNO_NOSTRO]
            aggiunte.append((h, nome))
        else:
            if v[0] != tipo:
                raise ValueError(f"{nome}: CDHash già in lista con un altro tipo di hash")
            v[1] |= SEGNO_NOSTRO
            gia.append((h, nome))
    if len(voci) > POSTO_VOCI:
        raise ValueError(f"{len(voci)} voci: AnathemaAMFI ha posto per {POSTO_VOCI}")
    out = lista_b[:24] + struct.pack("<II", len(voci), 0)
    for h in sorted(voci):
        out += h + bytes(voci[h])
    return out + hashlib.sha256(out).digest(), aggiunte, gia


def finta(uuid):
    u = bytes.fromhex(uuid.replace("-", ""))
    if len(u) != 16:
        sys.exit(f"non è un uuid: {uuid}")
    corpo = b"ANTC" + struct.pack("<I", 1) + u + struct.pack("<II", 1, 0)
    corpo += hashlib.sha256(b"hackmate-live prova").digest()[:20] + bytes([2, 4])   # sha256, FLAG_NO_PLATFORM
    return corpo + hashlib.sha256(corpo).digest()


def main(a):
    if len(a) == 3 and a[0] == "finta":
        open(a[2], "wb").write(finta(a[1]))
        print(f"lista finta per {a[1]} in {a[2]}")
        return 0
    if len(a) == 4 and a[0] == "aggiungi":
        prima = open(a[1], "rb").read()
        try:
            nuova, aggiunte, gia = aggiungi(prima, open(a[2], encoding="utf-8").readlines())
        except ValueError as e:
            print(f"lista: {e}", file=sys.stderr)
            return 1
        for h, nome in aggiunte:
            print(f"  lista: aggiunto {h.hex()[:16]}... {nome}")
        for h, nome in gia:
            print(f"  lista: già dentro {h.hex()[:16]}... {nome} (segno {SEGNO_NOSTRO} in più)")
        open(a[3], "wb").write(nuova)
        n0, n1 = struct.unpack_from("<I", prima, 24)[0], struct.unpack_from("<I", nuova, 24)[0]
        print(f"lista: {n0} voci prima, {n1} dopo ({len(aggiunte)} aggiunte, {len(gia)} già dentro), segno {SEGNO_NOSTRO}")
        return 0
    if len(a) == 3 and a[0] == "lista":
        codice, dati, cosa = lista(open(a[1], "rb").read())
        print(f"{a[1]}: {cosa}")
        if dati is not None:
            open(a[2], "wb").write(dati)
        return codice
    if len(a) == 3 and a[0] == "confronta":
        inst, nuova = open(a[1], "rb").read(), open(a[2], "rb").read()
        mancano = confronta(inst, nuova)
        ni, nn = len(kext(inst)), len(kext(nuova))
        if mancano:
            print(f"la collezione nuova ({nn} kext) non va bene per quella installata ({ni} kext): mancano "
                  + ", ".join(mancano))
            return 1
        print(f"la collezione nuova ({nn} kext) ha tutti i {ni} kext di quella installata, nelle versioni giuste")
        return 0
    if len(a) == 2 and a[0] == "kext":
        for ident, v in sorted(kext(open(a[1], "rb").read())):
            print(f"{ident}\t{v}")
        return 0
    print(__doc__, file=sys.stderr)
    return 4


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
