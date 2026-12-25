"""Dati audio di questo PC, in un file di testo da salvare sulla chiavetta.

Serve quando l'audio di un PC (per esempio il PC di un amico) va capito da
lontano: quale controller audio c'è, quali codec risponde, come sono
collegati i piedini (pin config) e se il monitor in HDMI è visto con i suoi
altoparlanti (ELD). Tutto in sola lettura: non cambia niente nel PC.

Nel file vanno solo modelli e codici dei componenti. Non si leggono numeri
di serie, UUID, indirizzi di rete, nomi utente o nome del computer; in più,
per sicurezza, ``ripulisci`` toglie da tutto il testo qualunque cosa sembri
un indirizzo MAC, un UUID, un indirizzo IP, un numero di serie o il nome del
computer.

Si usa dal comando ``hml-audio-info`` o dal menu F9 della guida. Il file si
chiama hackmate-audio.txt e va nella stessa cartella di «Salva il rapporto»
(HackMate-Live-Rapporto) sulla chiavetta preparata da HackMate (etichetta
HACKINTOSH); se quella non c'è, su un'altra chiavetta FAT32 o exFAT.

Solo libreria standard.
"""

from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

FILE_NAME = "hackmate-audio.txt"
MAX_FILE = 4 * 1024 * 1024   # un codec intero sta in poche decine di kB

# Classi PCI: 0403 audio HD, 0300 grafica VGA, 0380 altra grafica.
PCI_CLASSES = ("0403", "0300", "0380")
# Dalla sezione /sys/class/dmi/id si leggono solo questi due file: mai
# board_serial, product_serial, product_uuid.
DMI_FILES = ("board_vendor", "board_name")
# File di ogni codec in /sys/class/sound/hwC*D*.
HWDEP_FILES = ("vendor_id", "subsystem_id", "revision_id", "chip_name", "modelname",
               "init_pin_configs", "driver_pin_configs", "user_pin_configs")
DMESG_RE = re.compile(r"snd_hda|hda_codec|hdaudio", re.I)

# --------------------------------------------------------------------------
# Filtro: niente dati personali
# --------------------------------------------------------------------------

_MAC_RE = re.compile(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}(?![0-9A-Fa-f])")
_MAC_DOT_RE = re.compile(r"\b[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}\b")
_UUID_RE = re.compile(r"\b[0-9A-Fa-f]{8}-(?:[0-9A-Fa-f]{4}-){3}[0-9A-Fa-f]{12}\b")
_IPV4_RE = re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])")
# «Serial Number: ABC123», «serial=...», «S/N ...», «Device Serial Number 12-34-...»
_SERIAL_RE = re.compile(r"(?i)\b(serial(?:[ _-]?(?:number|no|num))?|s/n|iserial)\b([\s:=#]*)([^\s,;]+)")
# Codice 8S di Lenovo (contiene il numero di serie): 8S seguito da molte lettere e cifre.
_PART_CODE_RE = re.compile(r"\b8S[0-9A-Z]{14,}\b")


def ripulisci(text: str, hostname: str = "") -> str:
    """Toglie dal testo ciò che potrebbe identificare il PC o chi lo usa.

    È una rete di sicurezza: i dati raccolti qui non dovrebbero contenere
    niente del genere, ma un messaggio del kernel o un nome scritto male dal
    produttore potrebbero."""
    text = _MAC_RE.sub("xx:xx:xx:xx:xx:xx", text)
    text = _MAC_DOT_RE.sub("xxxx.xxxx.xxxx", text)
    text = _UUID_RE.sub("(uuid tolto)", text)
    text = _IPV4_RE.sub("(ip tolto)", text)
    text = _SERIAL_RE.sub(lambda m: f"{m.group(1)}{m.group(2) or ' '}(tolto)", text)
    text = _PART_CODE_RE.sub("(codice tolto)", text)
    host = (hostname or "").strip()
    if len(host) >= 3 and host.lower() not in ("localhost", "hackmate", "hackmate-live"):
        text = re.sub(re.escape(host), "(nome del computer)", text, flags=re.I)
    return text


# --------------------------------------------------------------------------
# Raccolta (sola lettura)
# --------------------------------------------------------------------------

def _run(cmd: list[str], timeout: float = 20) -> str | None:
    """Uscita di un comando, None se il comando non c'è."""
    if not shutil.which(cmd[0]):
        return None
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                              errors="replace", check=False, env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"({cmd[0]}: {exc})"
    return (proc.stdout or "") + (proc.stderr or "")


def _read(path: str) -> str | None:
    try:
        with open(path, "rb") as fh:
            return fh.read(MAX_FILE).decode("utf-8", errors="replace")
    except OSError:
        return None


def _natural(path: str) -> list:
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", path)]


class Fonte:
    """Da dove si leggono i dati: il sistema vero, oppure (nei test) una
    cartella con /proc e /sys finti e comandi finti."""

    def __init__(self, root: str = "/", commands: dict | None = None):
        self.root = root
        self.commands = commands

    def path(self, p: str) -> str:
        return os.path.join(self.root, p.lstrip("/"))

    def glob(self, pattern: str) -> list[str]:
        """Percorsi (senza la radice) che corrispondono, in ordine naturale."""
        found = glob.glob(self.path(pattern))
        cut = len(self.path("/")) - 1
        return sorted((f[cut:] if self.root != "/" else f for f in found), key=_natural)

    def read(self, p: str) -> str | None:
        return _read(self.path(p))

    def run(self, cmd: list[str]) -> str | None:
        if self.commands is not None:
            out = self.commands.get(" ".join(cmd))
            return out(cmd) if callable(out) else out
        return _run(cmd)


def _pci_slots(listing: str) -> list[str]:
    return [line.split()[0] for line in listing.splitlines() if line and not line[0].isspace() and line.split()]


def raccogli(src: Fonte | None = None) -> list[tuple[str, str]]:
    """Le sezioni del file: [(titolo, testo)]."""
    src = src or Fonte()
    out: list[tuple[str, str]] = []

    # Scheda madre: solo produttore e modello.
    board = []
    for name in DMI_FILES:
        val = src.read(f"/sys/class/dmi/id/{name}")
        board.append(f"{name}: {val.strip() if val is not None else '(non disponibile)'}")
    out.append(("Scheda madre", "\n".join(board)))

    # PCI: audio e grafica, con ID, sottosistema e driver.
    slots: list[str] = []
    pci = []
    for cls in PCI_CLASSES:
        listing = src.run(["lspci", "-nnk", "-d", f"::{cls}"])
        if listing is None:
            pci.append("(lspci non presente)")
            break
        pci.append(f"$ lspci -nnk -d ::{cls}\n{listing.rstrip()}")
        slots += [s for s in _pci_slots(listing) if s not in slots]
    for slot in slots:
        detail = src.run(["lspci", "-nnv", "-s", slot]) or ""
        keep = [line.strip() for line in detail.splitlines()
                if line.strip().startswith(("Subsystem:", "Kernel driver in use:", "Kernel modules:"))]
        pci.append(f"$ lspci -nnv -s {slot}  (solo Subsystem e driver)\n" + "\n".join(keep))
    out.append(("PCI: audio (0403) e grafica (0300, 0380)", "\n\n".join(pci)))

    # Schede audio viste da Linux.
    cards = []
    for p in ("/proc/asound/cards", "/proc/asound/pcm"):
        txt = src.read(p)
        cards.append(f"== {p}\n{txt.rstrip() if txt is not None else '(non presente: nessuna scheda audio?)'}")
    aplay = src.run(["aplay", "-l"])
    cards.append("$ aplay -l\n" + (aplay.rstrip() if aplay is not None
                                   else "(aplay non presente in questa live: l'elenco /proc/asound/pcm qui sopra "
                                        "dice le stesse cose)"))
    dsp = src.read("/sys/module/snd_intel_dspcfg/parameters/dsp_driver")
    if dsp is not None:
        cards.append(f"== /sys/module/snd_intel_dspcfg/parameters/dsp_driver\n{dsp.strip()}")
    out.append(("Schede audio", "\n\n".join(cards)))

    # Codec interi.
    codecs = [f"== {p}\n{(src.read(p) or '').rstrip()}" for p in src.glob("/proc/asound/card*/codec#*")]
    out.append(("Codec (interi)", "\n\n".join(codecs) or "(nessun codec in /proc/asound)"))

    # ELD: il monitor in HDMI/DisplayPort e i suoi formati audio.
    elds = [f"== {p}\n{(src.read(p) or '').rstrip()}" for p in src.glob("/proc/asound/card*/eld#*")]
    out.append(("ELD (monitor in HDMI/DisplayPort)", "\n\n".join(elds) or "(nessun file eld#)"))

    # Pin config di Linux per ogni codec.
    pins = []
    for d in src.glob("/sys/class/sound/hwC*D*"):
        part = [f"== {d}"]
        for name in HWDEP_FILES:
            val = src.read(f"{d}/{name}")
            if val is None:
                continue
            val = val.rstrip()
            part.append(f"{name}:" + (f"\n{val}" if "\n" in val else f" {val}" if val else " (vuoto)"))
        pins.append("\n".join(part))
    out.append(("Pin config di Linux (/sys/class/sound/hwC*D*)", "\n\n".join(pins) or "(nessun codec in /sys/class/sound)"))

    # Messaggi del kernel sull'audio HDA.
    dmesg = src.run(["dmesg"])
    if dmesg is None:
        msg = "(dmesg non presente)"
    else:
        msg = "\n".join(line for line in dmesg.splitlines() if DMESG_RE.search(line)) or "(nessuna riga)"
    out.append(("dmesg | grep -i -E 'snd_hda|hda_codec|hdaudio'", msg))
    return out


def componi(sections: list[tuple[str, str]], hostname: str = "", kernel: str = "") -> str:
    """Il testo del file, già ripulito."""
    head = [
        "HackMate-Live: dati audio di questo PC (hackmate-audio.txt)",
        "Solo modelli e codici dei componenti: niente numeri di serie, UUID, MAC, nomi utente, nome del computer "
        "o indirizzi IP.",
        f"Data: {time.strftime('%Y-%m-%d %H:%M')}" + (f"   Kernel: {kernel}" if kernel else ""),
    ]
    body = []
    for title, text in sections:
        body += ["", "#" * 78, f"# {title}", "#" * 78, text.rstrip()]
    return ripulisci("\n".join(head + body) + "\n", hostname)


def _hostname() -> str:
    try:
        return Path("/proc/sys/kernel/hostname").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def testo(src: Fonte | None = None) -> str:
    return componi(raccogli(src), hostname=_hostname(), kernel=os.uname().release)


# --------------------------------------------------------------------------
# Salvataggio sulla chiavetta (stesse funzioni di «Salva il rapporto»)
# --------------------------------------------------------------------------

def salva_su_chiavetta(path: Path, part: str = "", fstype: str = "") -> tuple[bool, str, list[dict]]:
    """Copia il file sulla chiavetta. Senza partizione indicata prova quella
    preparata da HackMate (etichetta HACKINTOSH, come «Salva il rapporto»),
    poi un'altra chiavetta FAT32/exFAT se ce n'è una sola. Con più chiavette
    possibili restituisce l'elenco (terzo valore) e lascia scegliere.
    (ok, messaggio, scelte)"""
    import hmlsys as hs
    from hmli18n import L
    folder = L("HackMate-Live-Rapporto", "HackMate-Live-Report")
    if part and fstype:
        ok, msg = hs.copy_files_to_partition(part, [str(path)], folder, fstype)
        return ok, msg, []
    with tempfile.TemporaryDirectory(prefix="hml-audio-") as tmp:
        shutil.copy(path, os.path.join(tmp, FILE_NAME))
        if part or hs.find_partition_by_label("HACKINTOSH"):
            ok, msg = hs.copy_report_to_stick(Path(tmp), part)
            return ok, msg, []
    targets = hs.save_targets()
    if len(targets) == 1:
        ok, msg = hs.copy_files_to_partition(targets[0]["part"], [str(path)], folder, targets[0]["fstype"])
        return ok, msg, []
    if not targets:
        return False, L("Non trovo una chiavetta su cui scrivere: inserisci la chiavetta preparata da HackMate "
                        "oppure una chiavetta FAT32 o exFAT (non quella di HackMate-Live) e riprova.",
                        "No stick to write to: plug in the stick prepared by HackMate or a FAT32 or exFAT stick "
                        "(not the HackMate-Live one) and try again."), []
    return False, L("Ci sono più chiavette: scegli quale.", "There are several sticks: choose one."), targets


def prepara(dest_dir: Path) -> Path:
    """Scrive hackmate-audio.txt in dest_dir e ne restituisce il percorso."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    path = dest_dir / FILE_NAME
    path.write_text(testo(), encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    import argparse
    from hmli18n import L
    ap = argparse.ArgumentParser(prog="hml-audio-info", description=L(
        "Salva sulla chiavetta i dati audio di questo PC (hackmate-audio.txt), senza dati personali.",
        "Save this PC's audio data on the stick (hackmate-audio.txt), with no personal data."))
    ap.add_argument("--stdout", action="store_true", help=L("scrivi solo sullo schermo", "only print it"))
    ap.add_argument("--part", default="", help=L("partizione della chiavetta (es. /dev/sdb1)",
                                                 "stick partition (e.g. /dev/sdb1)"))
    ap.add_argument("--out", default="/root", help=L("cartella per la copia locale", "folder for the local copy"))
    args = ap.parse_args(argv)
    if args.stdout:
        print(testo(), end="")
        return 0
    path = prepara(Path(args.out))
    print(L(f"File preparato: {path}", f"File ready: {path}"))
    fstype = ""
    if args.part:
        import hmlsys as hs
        fstype = hs.run(["blkid", "-o", "value", "-s", "TYPE", args.part], timeout=8)[1].strip()
        fstype = fstype if fstype in ("vfat", "exfat") else ""
    ok, msg, choices = salva_su_chiavetta(path, args.part, fstype)
    print(msg)
    for t in choices:
        print(f"  hml-audio-info --part {t['part']}    {t['label'] or t['model']}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
