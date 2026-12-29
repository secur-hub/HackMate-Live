#!/usr/bin/env python3
"""La rete Wi-Fi per il driver Wi-Fi di Anathema (AnathemaWiFi, HML_RETE=anawifi) negli argomenti di avvio.

AnathemaWiFi (Anathema, BSD-3-Clause) guida le Intel Wi-Fi 5, 6 e 6E (9260, 9560, AX200, AX201, AX210, AX211...) e per
macOS è una scheda Ethernet: la rete a cui collegarsi la legge dagli argomenti di avvio anxwifi_ssid= e anxwifi_psk=,
che stanno in \\anathema\\xargs.txt nella partizione EFI. Un argomento finisce al primo spazio, quindi nome e password si
scrivono con %XX per gli spazi, il segno di percento e ogni byte che non sia un carattere ASCII visibile; il driver li
rilegge così con la correzione patches/VERSIONE/05-wifi-nome-con-spazi.patch.

  wifi-anathema.py controlla COLLEZIONE  il driver e il firmware Intel della 9560 ci sono, e la collezione finisce prima
                                         dell'area dei registri del caricatore?
  wifi-anathema.py disco DEV@@INIZIO     mette negli argomenti di avvio la rete di HML_WIFI_SSID e HML_WIFI_CHIAVE
                                         (variabili, mai sulla riga di comando) nella partizione EFI di un disco già
                                         scritto (nome come per mtools).

La password resta leggibile nel file e, con macOS acceso, da ogni utente (sysctl kern.bootargs), come scrive il driver
stesso: si scrive solo nel disco dove va macOS 27, mai nella chiavetta né nell'area di lavoro.
"""
import os
import subprocess
import sys
from pathlib import Path

XARGS = "::/anathema/xargs.txt"
MASSIMO = 0x6000000 - 0x2000000      # crates/anathema-xboot: la collezione parte a 0x2000000, i registri a 0x6000000
DRIVER = b"net.summyt.anathema.wifi"
FIRMWARE_9560 = b"iwlwifi-9000-pu-b0-jf-b0-46.ucode"
CHIAVI = ("anxwifi_ssid=", "anxwifi_psk=")


def controlla(ssid: str, chiave: str) -> str:
    """Perché questa rete non va bene, "" se va bene (le stesse regole di wifi-rete.py per itlwm)."""
    if not 1 <= len(ssid.encode("utf-8")) <= 32:
        return "il nome della rete deve avere da 1 a 32 caratteri"
    if chiave and not 8 <= len(chiave.encode("utf-8")) <= 63:
        return "la password deve avere da 8 a 63 caratteri (vuota per una rete aperta)"
    if any(ord(c) < 32 or ord(c) == 127 for c in ssid + chiave):
        return "nome o password contengono caratteri non ammessi"
    return ""


def codifica(testo: str) -> str:
    """Il testo come sta in un argomento di avvio: %XX per lo spazio, il %, i caratteri non ASCII e quelli di controllo."""
    return "".join(chr(b) if 0x21 <= b <= 0x7E and b != 0x25 else f"%{b:02X}" for b in testo.encode("utf-8"))


def con_rete(riga: str, ssid: str, chiave: str) -> str:
    """La stessa riga di argomenti, senza un'eventuale rete di prima e con questa in fondo."""
    perche = controlla(ssid, chiave)
    if perche:
        raise SystemExit(perche)
    resto = [a for a in riga.split() if not a.startswith(CHIAVI)]
    resto.append("anxwifi_ssid=" + codifica(ssid))
    if chiave:
        resto.append("anxwifi_psk=" + codifica(chiave))
    return " ".join(resto)


def leggi(immagine: str) -> str:
    env = dict(os.environ, MTOOLS_SKIP_CHECK="1")
    return subprocess.run(["mcopy", "-n", "-i", immagine, XARGS, "-"], check=True, stdout=subprocess.PIPE,
                          env=env).stdout.decode("utf-8")


def disco(immagine: str, ssid: str, chiave: str) -> None:
    riga = con_rete(leggi(immagine), ssid, chiave)
    fd = os.memfd_create("xargs")                 # un file che sta solo in memoria
    with os.fdopen(fd, "wb") as f:
        f.write(riga.encode("utf-8"))
        f.flush()
        subprocess.run(["mcopy", "-o", "-i", immagine, f"/proc/self/fd/{fd}", XARGS], check=True, pass_fds=(fd,),
                       env=dict(os.environ, MTOOLS_SKIP_CHECK="1"))
    if leggi(immagine) != riga:
        raise SystemExit("gli argomenti di avvio riletti dal disco non sono quelli scritti")


def controlla_collezione(dati: bytes) -> str:
    """Perché questa collezione non va, "" se va."""
    if DRIVER not in dati:
        return "nella collezione manca il driver Wi-Fi di Anathema (net.summyt.anathema.wifi)"
    if FIRMWARE_9560 not in dati:
        return "nella collezione manca il firmware Intel della 9560 (iwlwifi-9000-pu-b0-jf-b0-46)"
    if len(dati) >= MASSIMO:
        return f"collezione troppo grande: {len(dati)} byte"
    return ""


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] not in ("controlla", "disco"):
        print(__doc__, file=sys.stderr)
        return 2
    if argv[1] == "controlla":
        dati = Path(argv[2]).read_bytes()
        perche = controlla_collezione(dati)
        if perche:
            raise SystemExit(perche)
        print(f"Wi-Fi di Anathema nella collezione, con il firmware della 9560 ({len(dati) >> 20} MB)")
    else:
        disco(argv[2], os.environ.get("HML_WIFI_SSID", ""), os.environ.get("HML_WIFI_CHIAVE", ""))
        print("rete Wi-Fi messa negli argomenti di avvio di questo disco")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
