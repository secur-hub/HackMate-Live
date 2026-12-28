"""La password dell'utente di macOS 27 sul disco appena scritto (costruisci-in-alpine.sh «scrivi»).

La copia ha una password casuale fatta da Anathema (gen_credentials.py). Quella scelta nella guida va nel record
dell'utente, /private/var/db/dslocal/nodes/Default/users/UTENTE.plist, come la mette Anathema: ShadowHashData, cioè un
plist binario con SALTED-SHA512-PBKDF2, stessi giri e stesse lunghezze, ma sale nuovo a ogni disco. Il resto del record,
il proprietario e i permessi del file non cambiano.

    accesso-macos.py ANATHEMA_MEDIA PARTIZIONE UTENTE CARTELLA     la password arriva da stdin, mai negli argomenti

CARTELLA è di passaggio, solo di root: ci passa il record, che contiene l'impronta della password.
Uscita 0: la password nuova è sul disco, riletta e controllata. 1: vale ancora quella della copia. 2: non si sa quale
delle due vale, il disco va riscritto. La password non si stampa mai.
"""
import hashlib
import hmac
import os
import plistlib
import re
import secrets
import subprocess
import sys
from pathlib import Path

TIPO = "SALTED-SHA512-PBKDF2"
UTENTI = "/private/var/db/dslocal/nodes/Default/users"


class NonFatto(Exception):
    pass


def valida(parola: bytes) -> bool:
    """La stessa regola di hmlanathema.login_error: da 8 a 64 caratteri ASCII stampabili, niente spazi ai bordi."""
    return bool(re.fullmatch(rb"[\x21-\x7e][\x20-\x7e]{6,62}[\x21-\x7e]", parola))


def impronta(parola: bytes, sale: bytes, giri: int, lunga: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha512", parola, sale, giri, dklen=lunga)


def dentro(record: dict) -> dict:
    """entropy, iterations e salt del record."""
    blob = record["ShadowHashData"]
    if len(blob) != 1:
        raise NonFatto("il record dell'utente ha più di una password")
    dati = plistlib.loads(blob[0])
    if list(dati) != [TIPO] or set(dati[TIPO]) != {"entropy", "iterations", "salt"}:
        raise NonFatto("il formato della password non è quello atteso")
    return dati[TIPO]


def apre(record: dict, parola: bytes) -> bool:
    d = dentro(record)
    return hmac.compare_digest(impronta(parola, d["salt"], d["iterations"], len(d["entropy"])), d["entropy"])


def con_password(record: dict, parola: bytes) -> dict:
    d = dentro(record)
    if not 1000 <= d["iterations"] <= 10_000_000 or len(d["salt"]) < 16 or len(d["entropy"]) < 64:
        raise NonFatto("giri o lunghezze della password diversi da quelli attesi")
    sale = secrets.token_bytes(len(d["salt"]))
    nuovo = {"entropy": impronta(parola, sale, d["iterations"], len(d["entropy"])), "iterations": d["iterations"],
             "salt": sale}
    return dict(record, ShadowHashData=[plistlib.dumps({TIPO: nuovo}, fmt=plistlib.FMT_BINARY)])


class Volume:
    """Il volume M27 con anathema-media apfs-edit."""

    def __init__(self, am: str, dove: str, cartella: Path) -> None:
        self.base, self.cartella = [am, "apfs-edit", dove, "--volume", "M27"], cartella

    def _fa(self, *parole: str) -> tuple[bool, str]:
        r = subprocess.run([*self.base, *parole], capture_output=True, text=True, errors="replace")
        return r.returncode == 0, r.stdout + r.stderr

    def nomi(self, percorso: str) -> list[str]:
        """I nomi in una cartella; [] se non c'è."""
        ok, testo = self._fa("ls", percorso)
        if not ok:
            if "not found" in testo:
                return []
            raise NonFatto(f"non si legge {percorso}")
        return [riga.split(None, 2)[2] for riga in testo.splitlines() if len(riga.split(None, 2)) == 3]

    def leggi(self, percorso: str) -> bytes:
        fuori = self.cartella / "letto"
        fuori.unlink(missing_ok=True)
        ok, _testo = self._fa("get", percorso, "--out", str(fuori))
        if not ok:
            raise NonFatto(f"non si legge {percorso}")
        dati = fuori.read_bytes()
        fuori.unlink()
        return dati

    def permessi(self, percorso: str) -> str:
        ok, testo = self._fa("stat", percorso)
        m = re.search(r" mode ([0-7]+) uid (\d+) gid (\d+) ", testo)
        if not ok or not m:
            raise NonFatto(f"non si leggono i permessi di {percorso}")
        return " ".join(m.groups())

    def scrivi(self, percorso: str, dati: bytes) -> bool:
        """Solo il contenuto: senza --mode e --owner apfs-edit lascia quelli che ci sono."""
        entra = self.cartella / "nuovo"
        entra.unlink(missing_ok=True)
        with os.fdopen(os.open(entra, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(dati)
        ok, _testo = self._fa("put", percorso, "--from", str(entra))
        entra.unlink()
        return ok


def mai_entrato(v: Volume, utente: str) -> None:
    """Il portachiavi nasce al primo accesso, chiuso con la password di allora: se c'è già, cambiarla da fuori lo
    lascerebbe legato alla vecchia. E con un accesso automatico la password vecchia resterebbe in uso."""
    if utente not in v.nomi("/Users"):
        raise NonFatto(f"manca la cartella di {utente}")
    if "Library" in v.nomi(f"/Users/{utente}") and "Keychains" in v.nomi(f"/Users/{utente}/Library") \
            and v.nomi(f"/Users/{utente}/Library/Keychains"):
        raise NonFatto("in quel macOS si è già entrati: c'è un portachiavi")
    if "kcpassword" in v.nomi("/private/etc"):
        raise NonFatto("quel macOS entra da solo, senza chiedere la password")


def cambia(v: Volume, utente: str, parola: bytes) -> int:
    percorso = f"{UTENTI}/{utente}.plist"
    try:
        mai_entrato(v, utente)
        prima, permessi = v.leggi(percorso), v.permessi(percorso)
        record = plistlib.loads(prima)
        if record.get("name") != [utente]:
            raise NonFatto("il record non è di quell'utente")
        nuovo = con_password(record, parola)
    except (NonFatto, OSError, ValueError, KeyError, TypeError, plistlib.InvalidFileException) as e:
        print(f"password di macOS non cambiata: {e if isinstance(e, NonFatto) else type(e).__name__}")
        return 1
    try:
        scritto = v.scrivi(percorso, plistlib.dumps(nuovo, fmt=plistlib.FMT_BINARY, sort_keys=False))
        riletto = plistlib.loads(v.leggi(percorso))
        if scritto and riletto == nuovo and apre(riletto, parola) and v.permessi(percorso) == permessi:
            print(f"password di macOS per «{utente}»: messa e riletta dal disco, sale nuovo, permessi come prima")
            return 0
        perche = "riletta diversa"
    except (NonFatto, OSError, ValueError, KeyError, TypeError, plistlib.InvalidFileException) as e:
        perche = str(e) if isinstance(e, NonFatto) else type(e).__name__
    try:
        if v.leggi(percorso) != prima:
            v.scrivi(percorso, prima)
        if v.leggi(percorso) == prima and v.permessi(percorso) == permessi:
            print(f"password di macOS non cambiata ({perche}): rimessa quella della copia")
            return 1
    except (NonFatto, OSError):
        pass
    print(f"password di macOS: non si sa quale vale ({perche}), il disco va riscritto")
    return 2


def main(argv: list[str]) -> int:
    if len(argv) != 4 or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,30}", argv[2]):
        print(__doc__, file=sys.stderr)
        return 1
    parola = sys.stdin.buffer.read(200)
    if not valida(parola):
        print("password di macOS non cambiata: servono da 8 a 64 caratteri ASCII, senza spazi all'inizio e alla fine")
        return 1
    return cambia(Volume(argv[0], argv[1], Path(argv[3])), argv[2], parola)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
