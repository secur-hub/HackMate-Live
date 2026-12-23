"""Modalità assistita: codice di sessione, cifratura e dialogo col portalino.

Il portalino (tools/assistenza/portalino/api.php) è una coppia di caselle di posta per ogni sessione: "a" (dalla live alla
console) e "c" (dalla console alla live). Non legge niente: i messaggi sono cifrati e firmati dai due capi con chiavi
ricavate dal codice di sessione, che la live inventa ogni volta e che al portalino non arriva mai. Il portalino vede solo
il nome della casella, ricavato anch'esso dal codice con una funzione che non si può invertire.

Lo stesso formato è scritto in JavaScript in tools/assistenza/portalino/console.js: vanno cambiati insieme
(tests/test_hmlassist.py li confronta se c'è node).

    messaggio = base64( 1 | numero (8 byte) | nonce (16) | testo cifrato | firma (32) )
    testo cifrato = zlib(JSON) XOR HMAC-SHA512(chiave, nonce | contatore da 4 byte) ...
    firma = HMAC-SHA256(altra chiave, tutto quello che precede)

Solo libreria standard: nella live non ci sono altre librerie di cifratura.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import struct
import urllib.error
import urllib.parse
import urllib.request
import zlib

# Senza caratteri che si confondono (0/O, 1/I/L, U/V a voce): 16 su 30 simboli sono circa 78 bit.
ALFABETO = "23456789ABCDEFGHJKMNPQRSTVWXYZ"
LUNGHEZZA = 16
SALE = b"hackmate-live/assistenza/1"
GIRI = 200_000
VERSIONE = 1
MAX_CHIARO = 4_000_000          # un messaggio aperto non può superare questa dimensione
MAX_MESSAGGIO = 280_000         # base64: api.php rifiuta oltre 300.000


class ErroreRete(Exception):
    """Il portalino non risponde o rifiuta; il testo è breve e leggibile. codice: quello di api.php, o ''."""

    def __init__(self, testo: str, codice: str = "") -> None:
        super().__init__(testo)
        self.codice = codice


def nuovo_codice() -> str:
    grezzo = "".join(secrets.choice(ALFABETO) for _ in range(LUNGHEZZA))
    return "-".join(grezzo[i:i + 4] for i in range(0, LUNGHEZZA, 4))


def normalizza_codice(testo: str) -> str:
    """Il codice senza trattini e spazi, maiuscolo; '' se non può essere un codice."""
    pulito = "".join(c for c in str(testo).upper() if c not in " -\t\r\n")
    return pulito if len(pulito) == LUNGHEZZA and all(c in ALFABETO for c in pulito) else ""


def normalizza_indirizzo(testo: str) -> str:
    """L'indirizzo del portalino, con la barra finale; '' se non è valido. Solo HTTPS, tranne che verso questo stesso PC."""
    testo = str(testo).strip()
    if testo and "://" not in testo:
        testo = "https://" + testo
    try:
        u = urllib.parse.urlsplit(testo)
        host, _porta = u.hostname or "", u.port
    except ValueError:
        return ""
    if not host or u.username or u.password or u.query or u.fragment or any(c.isspace() for c in testo):
        return ""
    if u.scheme != "https" and not (u.scheme == "http" and host in ("127.0.0.1", "localhost")):
        return ""
    percorso = u.path
    if percorso.rsplit("/", 1)[-1] in ("api.php", "index.html"):
        percorso = percorso.rsplit("/", 1)[0]
    return f"{u.scheme}://{u.netloc}{percorso.rstrip('/')}/"


class Cifra:
    """Le chiavi di una sessione, tutte ricavate dal codice. Verso 'a': live -> console; 'c': console -> live."""

    def __init__(self, codice: str) -> None:
        pulito = normalizza_codice(codice)
        if not pulito:
            raise ValueError("codice non valido")
        radice = hashlib.pbkdf2_hmac("sha256", pulito.encode("ascii"), SALE, GIRI, 32)

        def chiave(nome: str) -> bytes:
            return hmac.digest(radice, nome.encode("ascii"), "sha256")

        self.sessione = chiave("casella").hex()[:32]
        self._cifra = {v: chiave("cifra-" + v) for v in "ac"}
        self._firma = {v: chiave("firma-" + v) for v in "ac"}

    def _flusso(self, verso: str, nonce: bytes, dati: bytes) -> bytes:
        blocchi = (len(dati) + 63) // 64
        flusso = b"".join(hmac.digest(self._cifra[verso], nonce + struct.pack(">I", i), "sha512") for i in range(blocchi))
        n = len(dati)
        return (int.from_bytes(dati, "big") ^ int.from_bytes(flusso[:n], "big")).to_bytes(n, "big")

    def chiudi(self, verso: str, numero: int, oggetto: dict) -> str:
        chiaro = zlib.compress(json.dumps(oggetto, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 6)
        nonce = secrets.token_bytes(16)
        corpo = struct.pack(">BQ", VERSIONE, numero) + nonce + self._flusso(verso, nonce, chiaro)
        return base64.b64encode(corpo + hmac.digest(self._firma[verso], corpo, "sha256")).decode("ascii")

    def apri(self, verso: str, testo: str) -> tuple[int, dict] | None:
        """(numero, oggetto), o None se il messaggio non è nostro, è stato toccato o non è leggibile."""
        try:
            tutto = base64.b64decode(testo, validate=True)
            if len(tutto) < 9 + 16 + 32:
                return None
            corpo, firma = tutto[:-32], tutto[-32:]
            if not hmac.compare_digest(hmac.digest(self._firma[verso], corpo, "sha256"), firma):
                return None
            versione, numero = struct.unpack(">BQ", corpo[:9])
            if versione != VERSIONE:
                return None
            apertura = zlib.decompressobj()
            chiaro = apertura.decompress(self._flusso(verso, corpo[9:25], corpo[25:]), MAX_CHIARO)
            if apertura.unconsumed_tail:
                return None
            oggetto = json.loads(chiaro.decode("utf-8"))
        except (ValueError, zlib.error, struct.error, RecursionError):
            return None
        return (numero, oggetto) if isinstance(oggetto, dict) else None


class _NienteRinvii(urllib.request.HTTPRedirectHandler):
    """Un rinvio trasformerebbe il POST in un GET, o lo porterebbe altrove: meglio dirlo."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        return None


class Portalino:
    """Le quattro richieste di api.php. Sempre POST: niente nomi di casella nei registri e nelle cache del server."""

    def __init__(self, indirizzo: str, sessione: str, attesa: float = 15) -> None:
        self.url, self.sessione, self.attesa = normalizza_indirizzo(indirizzo) + "api.php", sessione, attesa
        self._apri = urllib.request.build_opener(_NienteRinvii())

    def _chiedi(self, azione: str, **campi) -> dict:
        dati = urllib.parse.urlencode({"a": azione, "s": self.sessione, **campi}).encode("ascii")
        richiesta = urllib.request.Request(self.url, data=dati, headers={
            "User-Agent": "HackMate-Live", "Content-Type": "application/x-www-form-urlencoded"})
        try:
            with self._apri.open(richiesta, timeout=self.attesa) as risposta:
                doc = json.loads(risposta.read(2_000_000).decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if 300 <= exc.code < 400:
                raise ErroreRete(f"il portalino rinvia a un altro indirizzo: {exc.headers.get('Location', '?')[:120]}") from exc
            raise ErroreRete(f"il portalino risponde {exc.code}") from exc
        except (OSError, ValueError) as exc:        # URLError, scadenze e certificati sono OSError
            motivo = getattr(exc, "reason", exc)
            raise ErroreRete(f"{type(motivo).__name__}: {motivo}"[:200]) from exc
        if not isinstance(doc, dict) or not doc.get("ok"):
            codice = str(doc.get("errore") or "?") if isinstance(doc, dict) else "?"
            raise ErroreRete(f"il portalino rifiuta: {codice}"[:200], codice)
        return doc

    def apri(self) -> None:
        self._chiedi("apri")

    def scrivi(self, casella: str, messaggi: list[str]) -> None:
        self._chiedi("scrivi", b=casella, m="\n".join(messaggi))

    def leggi(self, casella: str, da: int) -> tuple[list[str], int]:
        """(messaggi nuovi, punto da cui leggere la prossima volta)"""
        doc = self._chiedi("leggi", b=casella, da=str(da))
        try:
            return [str(m) for m in doc["m"]], int(doc["fine"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ErroreRete("risposta del portalino non valida") from exc

    def elimina(self) -> None:
        self._chiedi("chiudi")
