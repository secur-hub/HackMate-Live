#!/usr/bin/env python3
"""Porte USB per il caricatore di Anathema sulle schede che la sua scelta automatica non capisce.

L'xHCI del chipset B85 ha 21 porte (USB 2 1-15, USB 3 16-21) e macOS ne crea al massimo 15. Il caricatore sceglie leggendo
le tabelle ACPI, ma una porta USB 3 che si chiama «SSP1» e ha _ADR calcolato non la riconosce (d7a1104, usbmap.rs,
port_of: conosce solo «SS01») e la toglie per prima, a meno che all'avvio non ci sia già attaccato qualcosa: ciò che
si attacca dopo in quella presa blu sotto macOS non compare. Qui, per le schede in SCHEDE, si prepara la riga di
\\anathema\\usbmap.txt, che vince sulla scelta automatica.

    usb-porte.py     stampa la riga per questo PC (uscita 0), oppure niente e il motivo su stderr (uscita 1)

Nel dubbio non dà nessuna riga: una tastiera che non va è peggio di una presa USB 3 che non va.
"""
import re
import sys
from pathlib import Path

LIMITE = 15
XHCI = "0000:00:14.0"
SCHEDE = {
    # MSI MS-7817 (B85M-E45, anche Medion), dal suo DSDT: SSP3/SSP4 (18, 19) e HS15 non collegate, HS13/HS14 senza
    # presa; le coppie USB 2/USB 3 sono 10-16, 9-17, 11-20, 12-21; 5-8 solo USB 2. Sono 16 porte, una di troppo.
    "MS-7817": {"id": "0x8086:0x8c31", "usb3": (16, 17, 20, 21), "coppie": (9, 10, 11, 12), "usb2": range(1, 13),
                "sacrificabili": (8, 7, 6, 5), "quante_usb2": 15},
    # ASUS PRIME Z270-P, dalla mappa delle porte che un PC vero usa con OpenCore: 9 prese, 14 porte su 26 (USB 2 1-16, USB 3
    # 17-26). Il caricatore tiene tutte le dieci USB 3, anche le cinque senza presa, e restano fuori le USB 2 4-8 e
    # 11-16. Vista su un PC vero: con questa riga due porte prima spente, la 5 e la 12, vedono le chiavette, e mouse e
    # tastiera vanno; 6, 7, 8 e 11 non sono ancora provate. Con un altro controllore la voce non scatta.
    "PRIME Z270-P": {"id": "0x8086:0xa2af", "usb3": (17, 21, 22, 23, 24), "coppie": (1, 5, 6, 7, 8),
                     "usb2": (1, *range(5, 13)), "sacrificabili": (), "quante_usb2": 16},
}


def nota(scheda: str) -> dict | None:
    """La voce di SCHEDE per questo nome (intero: «PRIME Z270-P» non è «PRIME Z270-PLUS»)."""
    return next((v for k, v in SCHEDE.items() if re.search(rf"(?<![\w-]){re.escape(k)}(?![\w-])", scheda)), None)


def riga(scheda: str, xhci: str, in_uso) -> tuple[str | None, str]:
    """(riga di usbmap.txt o None, perché). in_uso: le porte dell'xHCI con qualcosa attaccato, numerate da 1."""
    s = nota(scheda)
    if s is None or xhci != s["id"]:
        return None, "scheda madre senza correzione"
    porte = set(s["usb2"]) | set(s["usb3"])
    strane = sorted(set(in_uso) - porte)
    if strane:
        return None, f"porte in uso che non dovrebbero esserci: {strane}"
    libere = [p for p in s["sacrificabili"] if p not in in_uso]
    troppe = len(porte) - LIMITE
    if len(libere) < troppe:
        return None, "tutte le porte sono occupate: si lascia scegliere al caricatore"
    porte -= set(libere[:troppe])
    tipo = {p: "=usb3" for p in (*s["usb3"], *s["coppie"])}
    # la riga vale per il chipset (per esempio 8086:8c31), non per il posto 00:14.0: il disco può passare a un altro PC
    elenco = ",".join(f"{p}{tipo.get(p, '')}" for p in sorted(porte))
    return f"{xhci.replace('0x', '')} {elenco}", f"tolte: {libere[:troppe]}"


def in_uso(sys_dir: Path, usb2: int = 15) -> set[int]:
    """Le porte con un dispositivo, da /sys: usbN è un hub radice (480 = USB 2, da 5000 in su = USB 3), N-P la porta P."""
    out = set()
    for hub in (sys_dir / "bus/pci/devices" / XHCI).glob("usb[0-9]*"):
        primo = usb2 if float((hub / "speed").read_text()) >= 5000 else 0
        for d in hub.iterdir():
            if m := re.fullmatch(r"\d+-(\d+)", d.name):
                out.add(primo + int(m[1]))
    return out


def main(sys_dir: Path = Path("/sys")) -> int:
    try:
        scheda = (sys_dir / "class/dmi/id/board_name").read_text(errors="replace")
        pci = sys_dir / "bus/pci/devices" / XHCI
        xhci = ":".join((pci / n).read_text().strip() for n in ("vendor", "device"))
        r, perche = riga(scheda, xhci, in_uso(sys_dir, (nota(scheda) or {}).get("quante_usb2", 15)))
    except (OSError, ValueError) as exc:
        r, perche = None, str(exc)
    print(f"usb-porte: {perche}", file=sys.stderr)
    if r:
        print(r)
    return 0 if r else 1


if __name__ == "__main__":
    sys.exit(main())
