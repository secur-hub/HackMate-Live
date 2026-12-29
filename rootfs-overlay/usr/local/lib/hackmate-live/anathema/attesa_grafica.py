#!/usr/bin/env python3
"""L'attesa di 10 secondi della grafica nella collezione dei driver (\\anathema\\xkc.bin), accorciata a un millesimo.

Quando un programma apre la grafica accelerata, IOAcceleratorFamily2 cerca il servizio AppleMobileFileIntegrity per sapere
se quel programma ha un permesso, e lo aspetta fino a 10 secondi. Con Anathema il servizio non c'è (al suo posto c'è
AnathemaAMFI, che non ne pubblica uno con quel nome): passati i 10 secondi la risposta è «no», e intanto lo schermo è fermo.
Qui cambia solo il limite: senza servizio la risposta resta «no», 10 secondi prima. Vista su un PC vero, HD 530.
Si toglie quando Anathema pubblica AppleMobileFileIntegrity con il suo metodo (README.md, «a ogni cambio di base»).

  attesa_grafica.py stato XKC                       corretta, originale o sconosciuta
  attesa_grafica.py immagine stato IMMAGINE         lo stesso per la chiavetta o la partizione EFI (come per mtools)
  attesa_grafica.py immagine correggi|togli IMMAGINE
  attesa_grafica.py voluta                          che cosa vuole l'interruttore qui sotto: corretta o originale
  attesa_grafica.py immagine metti|controlla IMMAGINE       come vuole l'interruttore; controlla legge e basta
Uscita 0: è come si voleva, riletto dall'immagine. 4: il punto non è quello atteso, non è stato scritto niente. 1: errore.

Si importa senza effetti: stato(xkc), corretta(xkc), originale(xkc).
"""
import os
import plistlib
import struct
import subprocess
import sys

# L'INTERRUTTORE. False e la chiavetta esce senza la correzione: ogni collezione, anche quella della copia, resta con i byte di
# Apple e i controlli finali lo pretendono. Non serve rifare la copia. HML_ATTESA_GRAFICA=0 o 1 vale di più, per le prove.
ACCESA = True

KEXT = "com.apple.iokit.IOAcceleratorFamily2"
XKC = "::/anathema/xkc.bin"
MAGIC, TESTA = 0x434B58414E41, 64       # «ANAXKC», come in Anathema (tools/kcbuild.py)
APPLE, NOSTRO = 10_000_000_000, 1_000_000       # nanosecondi


def _istruzioni(ns: int) -> bytes:
    """mov rsi, ns; mov rdi, rax; call: il limite passato a IOService::waitForMatchingService."""
    return b"\x48\xbe" + struct.pack("<Q", ns) + b"\x48\x89\xc7\xe8"


def _posti(xkc: bytes) -> tuple[list[int], list[int]]:
    """Dove sta l'attesa dentro IOAcceleratorFamily2: quelle di Apple, le nostre. Altri driver hanno la stessa forma con
    un altro servizio (lo schermo KBL): non si guardano. ValueError se la collezione o il driver non si riconoscono."""
    try:
        magic, base, _, dove, lungo = struct.unpack_from("<5Q", xkc, 0)
        if magic != MAGIC:
            raise ValueError
        elenco = plistlib.loads(xkc[TESTA + dove:TESTA + dove + lungo].rstrip(b"\0"))["_PrelinkInfoDictionary"]
        kext, = (k for k in elenco if k.get("CFBundleIdentifier") == KEXT and "_PrelinkExecutableLoadAddr" in k)
        inizio = TESTA + kext["_PrelinkExecutableLoadAddr"] - base
        fine = inizio + kext["_PrelinkExecutableSize"]
        if not TESTA <= inizio < fine <= len(xkc):
            raise ValueError
    except Exception:       # anche i mille modi in cui un plist può essere rovinato
        raise ValueError("collezione o IOAcceleratorFamily2 non riconosciuti") from None
    out = []
    for ns in (APPLE, NOSTRO):
        cerca, posti = _istruzioni(ns), []
        i = xkc.find(cerca, inizio, fine)
        while i >= 0:
            posti.append(i)
            i = xkc.find(cerca, i + 1, fine)
        out.append(posti)
    return out[0], out[1]


def stato(xkc: bytes) -> str:
    """"corretta", "originale" o "sconosciuta" (niente di atteso, o più di un posto possibile)."""
    try:
        apple, nostre = _posti(xkc)
    except ValueError:
        return "sconosciuta"
    return {(1, 0): "originale", (0, 1): "corretta"}.get((len(apple), len(nostre)), "sconosciuta")


def _con(xkc: bytes, ns: int) -> bytes:
    if stato(xkc) == "sconosciuta":
        raise ValueError("il punto dell'attesa non è quello atteso")
    apple, nostre = _posti(xkc)
    i, nuove = (apple + nostre)[0], _istruzioni(ns)
    return xkc[:i] + nuove + xkc[i + len(nuove):]


def corretta(xkc: bytes) -> bytes:
    """La collezione con l'attesa accorciata; ValueError se è «sconosciuta»."""
    return _con(xkc, NOSTRO)


def originale(xkc: bytes) -> bytes:
    """La collezione con i byte di Apple; ValueError se è «sconosciuta»."""
    return _con(xkc, APPLE)


def voluta() -> str:
    accesa = {"0": False, "1": True}.get(os.environ.get("HML_ATTESA_GRAFICA", ""), ACCESA)
    return "corretta" if accesa else "originale"


def _mtools(*args: str, dati: bytes | None = None) -> bytes:
    r = subprocess.run(["mcopy", *args], input=dati, capture_output=True, env=dict(os.environ, MTOOLS_SKIP_CHECK="1"))
    if r.returncode:
        raise OSError(r.stderr.decode(errors="replace").strip()[:200] or "mcopy")
    return r.stdout


def immagine(cosa: str, img: str) -> int:
    prima = _mtools("-n", "-i", img, XKC, "-")
    com = stato(prima)
    if cosa == "stato":
        print(com)
        return 0 if com == "corretta" else 4
    if cosa == "controlla":     # spenta: va bene tutto quello che non abbiamo cambiato noi
        print(f"{com}, voluta {voluta()}")
        return 0 if com == voluta() or (voluta() == "originale" and com == "sconosciuta") else 4
    if cosa == "metti":
        if voluta() == "originale" and com == "sconosciuta":
            print("attesa della grafica: correzione spenta, collezione lasciata com'era")
            return 0
        cosa = "correggi" if voluta() == "corretta" else "togli"
    voluto = "corretta" if cosa == "correggi" else "originale"
    if com == "sconosciuta":
        print("attesa della grafica: il punto non è quello atteso in IOAcceleratorFamily2, collezione lasciata com'era")
        return 4
    if com != voluto:
        nuova = (corretta if cosa == "correggi" else originale)(prima)
        _mtools("-o", "-i", img, "-", XKC, dati=nuova)
        dopo = _mtools("-n", "-i", img, XKC, "-")
        if dopo != nuova or stato(dopo) != voluto:
            raise OSError("riletta diversa")
    print(f"attesa della grafica: {voluto} (1 posto in IOAcceleratorFamily2, riletto dalla collezione finale)")
    return 0


def main(a: list) -> int:
    try:
        if len(a) == 2 and a[0] == "stato":
            with open(a[1], "rb") as f:
                com = stato(f.read())
            print(com)
            return 0 if com == "corretta" else 4
        if a == ["voluta"]:
            print(voluta())
            return 0
        if len(a) == 3 and a[0] == "immagine" and a[1] in ("stato", "correggi", "togli", "metti", "controlla"):
            return immagine(a[1], a[2])
    except OSError as e:
        print(f"attesa della grafica: {e}", file=sys.stderr)
        return 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
