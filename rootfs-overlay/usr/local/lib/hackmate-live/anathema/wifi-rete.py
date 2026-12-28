#!/usr/bin/env python3
"""La rete Wi-Fi per itlwm dentro la collezione dei driver di Anathema (\\anathema\\xkc.bin).

itlwm (OpenIntelWireless, GPL-2.0) legge nome e password della rete dal proprio Info.plist, che nella collezione è testo
XML. Il caricatore già pronto non può contenere la rete di chi lo userà, quindi:

  wifi-rete.py prepara ITLWM.kext    prima di fare la collezione: toglie le reti d'esempio degli autori e lascia un posto
                                     vuoto di grandezza fissa (con una rete che non esiste: senza nessuna rete itlwm si
                                     collegherebbe da solo alla prima rete aperta)
  wifi-rete.py controlla COLLEZIONE  c'è il posto, e la collezione finisce prima dell'area dei registri del caricatore?
  wifi-rete.py disco DEV@@INIZIO     mette nel posto vuoto la rete di HML_WIFI_SSID e HML_WIFI_CHIAVE (variabili, mai sulla
                                     riga di comando) nella partizione EFI di un disco già scritto (nome come per mtools).
                                     La grandezza del file non cambia, quindi nemmeno gli indirizzi.

La password resta leggibile nella collezione: si scrive solo nel disco dove va macOS 27, mai nella chiavetta né
nell'area di lavoro (qui passa solo dalla memoria).
"""
import os
import plistlib
import re
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

ITLWM = "com.zxystd.itlwm"
NESSUNA = "HML-nessuna-rete"
SPAZIO = 560                       # nome (32 byte) e password (64) tutti di «&», che nell'XML diventano 5 caratteri
POSTO = "HML" + "-" * (SPAZIO - 3)
XKC = "::/anathema/xkc.bin"
MASSIMO = 0x6000000 - 0x2000000      # crates/anathema-xboot: la collezione parte a 0x2000000, i registri a 0x6000000
BLOCCO = re.compile(rb"<key>WiFiConfig</key>\s*<dict>\s*<key>WiFi_1</key>\s*<dict>.*?</dict>\s*</dict>", re.S)


def controlla(ssid: str, chiave: str) -> str:
    """Perché questa rete non va bene, "" se va bene. Oltre 32 byte itlwm scriverebbe fuori dalla sua memoria."""
    if not 1 <= len(ssid.encode("utf-8")) <= 32:
        return "il nome della rete deve avere da 1 a 32 caratteri"
    if chiave and not 8 <= len(chiave.encode("utf-8")) <= 63:
        return "la password deve avere da 8 a 63 caratteri (vuota per una rete aperta)"
    if any(ord(c) < 32 or ord(c) == 127 for c in ssid + chiave):
        return "nome o password contengono caratteri non ammessi"
    return ""


def prepara(kext: Path) -> None:
    plist = kext / "Contents/Info.plist"
    info = plistlib.loads(plist.read_bytes())
    if info.get("CFBundleIdentifier") != ITLWM or not (kext / "Contents/MacOS/itlwm").is_file():
        raise SystemExit(f"{kext} non è itlwm")
    con_reti = [p for p in info["IOKitPersonalities"].values() if "WiFiConfig" in p]
    if len(con_reti) != 1:
        raise SystemExit("itlwm: WiFiConfig non è dove ci si aspetta")
    con_reti[0]["WiFiConfig"] = {"WiFi_1": {"ssid": NESSUNA, "password": "", "hml": POSTO}}
    plist.write_bytes(plistlib.dumps(info))


def blocco_nuovo(ssid: str, chiave: str) -> bytes:
    return ("<key>WiFiConfig</key><dict><key>WiFi_1</key><dict>"
            f"<key>ssid</key><string>{escape(ssid)}</string>"
            f"<key>password</key><string>{escape(chiave)}</string></dict></dict>").encode()


def posto(dati: bytes) -> re.Match:
    trovati = [m for m in BLOCCO.finditer(dati) if POSTO.encode() in m.group()]
    if len(trovati) != 1:
        raise SystemExit("in questo caricatore non c'è il posto per la rete Wi-Fi (itlwm)")
    return trovati[0]


def con_rete(dati: bytes, ssid: str, chiave: str) -> bytes:
    """La stessa collezione, con la rete al posto di quello vuoto."""
    perche = controlla(ssid, chiave)
    if perche:
        raise SystemExit(perche)
    m, nuovo = posto(dati), blocco_nuovo(ssid, chiave)
    vecchio = m.end() - m.start()
    if len(nuovo) > vecchio:
        raise SystemExit("la rete non sta nel posto previsto")
    return dati[:m.start()] + nuovo.ljust(vecchio) + dati[m.end():]    # gli spazi dopo un elemento non contano nell'XML


def leggi(immagine: str) -> bytes:
    return subprocess.run(["mcopy", "-n", "-i", immagine, XKC, "-"], check=True, stdout=subprocess.PIPE).stdout


def disco(immagine: str, ssid: str, chiave: str) -> None:
    dati = con_rete(leggi(immagine), ssid, chiave)
    fd = os.memfd_create("xkc")                   # un file che sta solo in memoria
    with os.fdopen(fd, "wb") as f:
        f.write(dati)
        f.flush()
        subprocess.run(["mcopy", "-o", "-i", immagine, f"/proc/self/fd/{fd}", XKC], check=True, pass_fds=(fd,))
    if leggi(immagine) != dati:
        raise SystemExit("il caricatore riletto dal disco non è quello scritto")


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] not in ("prepara", "controlla", "disco"):
        print(__doc__, file=sys.stderr)
        return 2
    if argv[1] == "prepara":
        prepara(Path(argv[2]))
        print("itlwm: reti d'esempio tolte, posto per la rete pronto")
    elif argv[1] == "controlla":
        dati = Path(argv[2]).read_bytes()
        posto(dati)
        if len(dati) >= MASSIMO:
            raise SystemExit(f"collezione troppo grande: {len(dati)} byte")
        print(f"itlwm nella collezione, con il posto per la rete ({len(dati) >> 20} MB)")
    else:
        disco(argv[2], os.environ.get("HML_WIFI_SSID", ""), os.environ.get("HML_WIFI_CHIAVE", ""))
        print("rete Wi-Fi messa nel caricatore di questo disco")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
