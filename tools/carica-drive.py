#!/usr/bin/env python3
"""Carica un file grande in una cartella di Google Drive e, se Google lo interrompe, riprende da dove era arrivato.

Dai computer di GitHub Google risponde spesso 429 dopo 3-4 GB: rclone ricomincia il file da capo, e 13 GB non
arrivano mai in fondo. Qui la sessione di caricamento resta la stessa: si chiede a Google fin dove è arrivato e si
continua da lì. Alla fine si confronta l'impronta sha256 calcolata da Google con quella del file.

Uso: carica-drive.py FILE CARTELLA NOME
  CARTELLA  percorso dentro Il mio Drive, deve esistere già (per esempio programmi/mate)
Il permesso è nella configurazione di rclone (RCLONE_CONFIG, sezione «drive»). Non sovrascrive e non cancella niente.
Il registro è pubblico: si scrivono solo percentuali e codici di risposta, mai indirizzi, permessi o altri nomi.
"""
import configparser
import hashlib
import http.client
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = os.environ.get("HML_DRIVE_API", "https://www.googleapis.com")
BLOCCO = int(os.environ.get("HML_DRIVE_BLOCCO", 64 << 20))      # multiplo di 256 KiB, come vuole Google
ATTESE = [float(x) for x in os.environ.get("HML_DRIVE_ATTESE", "15,30,60,120,180,300").split(",")]
TEMPO = float(os.environ.get("HML_DRIVE_TEMPO", 150 * 60))      # in tutto
RCLONE = os.environ.get("HML_RCLONE", "rclone")


class Fermo(Exception):
    """Motivo per cui ci si ferma, già adatto a un registro pubblico."""


class SessionePersa(Exception):
    pass


class NienteRimbalzi(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):    # 308 qui vuol dire «continua», non «vai altrove»
        return None


apri = urllib.request.build_opener(NienteRimbalzi).open


def scrivi(testo):
    print(time.strftime("%H:%M:%S"), testo, flush=True)


def chiedi(metodo, url, dati=None, testate=None):
    """(codice, testate, corpo); codice 0 se la connessione è caduta."""
    r = urllib.request.Request(url, data=dati, method=metodo, headers=testate or {})
    try:
        with apri(r, timeout=300) as risposta:
            return risposta.status, risposta.headers, risposta.read()
    except urllib.error.HTTPError as e:
        try:
            corpo = e.read()
        except (OSError, http.client.HTTPException):
            corpo = b""
        return e.code, e.headers, corpo
    except (OSError, http.client.HTTPException):
        return 0, {}, b""


def rclone(*argomenti):
    p = subprocess.run([RCLONE, *argomenti], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode:
        # il messaggio di rclone può contenere nomi e indirizzi: si tiene solo il tipo di errore
        e = p.stderr
        motivo = ("Google rifiuta questo indirizzo (429)" if "429" in e or "Sorry" in e else
                  "il permesso è scaduto o revocato" if "invalid_grant" in e or "token" in e else
                  "non trovato" if "not found" in e else "errore di rclone")
        raise Fermo(motivo)
    return p.stdout


def riprova(cosa, *argomenti):
    for attesa in [*ATTESE[:4], None]:
        try:
            return rclone(*argomenti)
        except Fermo as e:
            if attesa is None or "429" not in str(e):
                raise Fermo(f"{cosa}: {e}") from None
            scrivi(f"{cosa}: {e}, riprovo tra {attesa:g} s")
            time.sleep(attesa)


def permesso():
    """Il permesso valido adesso: lo rinnova rclone, che lo riscrive nella sua configurazione."""
    riprova("permesso", "about", "drive:", "--json")
    c = configparser.ConfigParser(interpolation=None)
    c.read(os.environ["RCLONE_CONFIG"], encoding="utf-8")
    return {"Authorization": "Bearer " + json.loads(c["drive"]["token"])["access_token"]}


def nuova_sessione(cartella, nome, misura):
    corpo = json.dumps({"name": nome, "parents": [cartella]}).encode()
    codice, testate, risposta = chiedi(
        "POST", f"{API}/upload/drive/v3/files?uploadType=resumable&supportsAllDrives=true&fields=id,size,sha256Checksum",
        corpo, {**permesso(), "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Type": "application/x-7z-compressed", "X-Upload-Content-Length": str(misura)})
    if codice == 200 and testate.get("Location"):
        return testate["Location"]
    if codice == 403 and b"storageQuotaExceeded" in risposta:
        raise Fermo("in Google Drive non c'è abbastanza spazio")
    if codice in (400, 401, 404):
        raise Fermo(f"Google non apre il caricamento (codice {codice})")
    return None


def esito(codice, testate, corpo):
    """Dalla risposta: (byte già arrivati, None) oppure (None, dati del file finito); None se c'è da riprovare."""
    if codice == 308:
        m = re.fullmatch(r"bytes=0-(\d+)", testate.get("Range") or "")
        return (int(m[1]) + 1 if m else 0), None
    if codice in (200, 201):
        return None, json.loads(corpo)
    if codice in (404, 410):
        raise SessionePersa
    if codice == 403 and b"storageQuotaExceeded" in corpo:
        raise Fermo("lo spazio in Google Drive è finito")
    return None


def carica(percorso, cartella, nome):
    misura = os.path.getsize(percorso)
    fine = time.monotonic() + TEMPO
    indirizzo, arrivati, falliti, interruzioni, detto = None, 0, 0, 0, -1

    def aspetta(perche):
        nonlocal falliti, interruzioni
        attesa = ATTESE[min(falliti, len(ATTESE) - 1)]
        falliti += 1
        interruzioni += 1
        if time.monotonic() + attesa > fine:
            raise Fermo(f"tempo finito, arrivato al {arrivati * 100 // misura}%")
        scrivi(f"{perche}: aspetto {attesa:g} s e riprendo dal {arrivati * 100 // misura}%")
        time.sleep(attesa)

    with open(percorso, "rb") as f:
        while True:
            if indirizzo is None:
                arrivati = 0
                indirizzo = nuova_sessione(cartella, nome, misura)
                if indirizzo is None:
                    aspetta("Google non apre il caricamento")
                continue
            prima = interruzioni
            try:
                f.seek(arrivati)
                pezzo = f.read(BLOCCO)      # vuoto se Google ha già tutto ma non ha ancora chiuso il file
                risposta = chiedi("PUT", indirizzo, pezzo, {
                    "Content-Range": f"bytes {arrivati}-{arrivati + len(pezzo) - 1}/{misura}" if pezzo else f"bytes */{misura}"})
                e = esito(*risposta)
                while e is None:
                    aspetta(f"Google ha interrotto (codice {risposta[0]})" if risposta[0] else "connessione caduta")
                    # quanti byte ha davvero? può averli anche se ha risposto con un errore
                    risposta = chiedi("PUT", indirizzo, b"", {"Content-Range": f"bytes */{misura}"})
                    e = esito(*risposta)
            except SessionePersa:
                indirizzo = None
                aspetta("Google ha chiuso il caricamento, ricomincio")
                continue
            if e[1] is not None:
                scrivi(f"100%, interruzioni superate: {interruzioni}")
                return e[1]
            if e[0] > arrivati:
                falliti = 0
            elif interruzioni == prima:     # risponde «continua» ma non avanza
                aspetta("Google non ha tenuto il blocco")
            arrivati = e[0]
            if arrivati * 20 // misura != detto:
                detto = arrivati * 20 // misura
                scrivi(f"{arrivati * 100 // misura}%")


def impronta(percorso):
    h = hashlib.sha256()
    with open(percorso, "rb") as f:
        while b := f.read(16 << 20):
            h.update(b)
    return h.hexdigest()


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    percorso, dove, nome = sys.argv[1], sys.argv[2].strip("/"), sys.argv[3]
    try:
        if not dove or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", nome):
            raise Fermo("cartella o nome non validi")
        misura, giusta = os.path.getsize(percorso), impronta(percorso)
        sopra, _, ultima = dove.rpartition("/")     # il codice della cartella c'è solo nell'elenco di quella sopra
        cartelle = [x["ID"] for x in json.loads(riprova("cartella", "lsjson", f"drive:{sopra}", "--dirs-only"))
                    if x["Name"] == ultima and x.get("ID")]
        if len(cartelle) != 1:      # in Drive due cartelle possono avere lo stesso nome
            raise Fermo("la cartella non c'è" if not cartelle else "ci sono più cartelle con questo nome")
        for x in json.loads(riprova("cartella", "lsjson", f"drive:{dove}", "--files-only", "--no-modtime", "--no-mimetype")):
            if x["Name"] == nome:
                raise Fermo("in Drive c'è già un file con questo nome: non lo sovrascrivo")
        libero = json.loads(riprova("spazio", "about", "drive:", "--json")).get("free")
        if libero is not None and libero < misura + (1 << 30):
            raise Fermo("in Google Drive non c'è abbastanza spazio")
        scrivi(f"carico {misura / 1e9:.1f} GB")
        file = carica(percorso, cartelle[0], nome)
        for attesa in [*ATTESE, None]:      # l'impronta di un file appena arrivato può tardare un po'
            if file.get("sha256Checksum") or attesa is None:
                break
            time.sleep(attesa)
            codice, _, corpo = chiedi(
                "GET", f"{API}/drive/v3/files/{urllib.parse.quote(file['id'])}?supportsAllDrives=true&fields=id,size,sha256Checksum",
                testate=permesso())
            if codice == 200:
                file = json.loads(corpo)
        if not file.get("sha256Checksum"):
            raise Fermo("caricato, ma Google non ha dato l'impronta: da controllare a mano")
        if int(file["size"]) != misura or file["sha256Checksum"] != giusta:
            raise Fermo("il file in Google Drive non è uguale all'originale")
        scrivi("Fatto: il file unico è in Google Drive, uguale all'originale (sha256 confrontata)")
    except Fermo as e:
        print(f"::error::{e}", flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
