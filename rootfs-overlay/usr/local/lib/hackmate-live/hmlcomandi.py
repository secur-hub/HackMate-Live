"""Controllo completo della modalità assistita: i comandi di chi assiste (vedi hmlassist.py, che decide quando).

Qui c'è solo il mestiere: controllare il testo, riconoscere i comandi che toccano i dischi, eseguirne uno alla volta e
spegnere tutto quello che ne è nato. Un comando gira come root: le protezioni aiutano contro gli sbagli e tengono
informato chi è davanti al computer, non fermano una persona che vuole fare danni.
"""

from __future__ import annotations

import io
import os
import re
import shutil
import signal
import subprocess
import tarfile
import threading
import time
from pathlib import Path

MARCA = "HML_COMANDO_ASSISTENZA"        # nell'ambiente di ogni comando: così si ritrovano anche i figli in sottofondo
MAX_TESTO = 4000
MAX_USCITA = 300_000                    # byte tenuti: gli ultimi
MAX_DURATA = 1800
MAX_FILE = 3_000_000
MAX_TOTALE_FILE = 15_000_000            # per sessione: il portalino ha un limite per casella
PEZZO = 150_000

_STRUMENTI = (r"mkfs(?:\.\w+)?|mke2fs|mkswap|mkdosfs|mkntfs|dd|wipefs|sgdisk|gdisk|cgdisk|sfdisk|fdisk|cfdisk|parted|partprobe|"
              r"blkdiscard|shred|hdparm|nvme|cryptsetup|lvremove|vgremove|pvremove|pvcreate|mdadm|zpool|ntfsfix|ntfsresize|"
              r"resize2fs|e2fsck|fsck(?:\.\w+)?|efibootmgr|flashrom|fwupdmgr|setpci|mount|reboot|poweroff|halt|shutdown")
_PERICOLO = re.compile(
    r"(?<![\w.-])(?:" + _STRUMENTI + r")(?![\w-])"
    r"|(?<![\w.-])(?:rm|rmdir|unlink|truncate|find\b[^\n;|&]*\s-delete)(?![\w-])"
    r"|/dev/(?:sd|nvme|mmcblk|hd|vd|xvd|disk|mapper|loop|dm-|mem)"
    r"|/sys/firmware/efi/efivars|/proc/sysrq-trigger", re.I)


def testo_valido(testo) -> str:
    """Il comando così come si vedrà e si eseguirà, '' se non va bene. Niente caratteri invisibili: quello che si legge
    sullo schermo deve essere quello che parte."""
    testo = str(testo or "").replace("\r\n", "\n").strip()
    if not testo or len(testo) > MAX_TESTO or not all(c.isprintable() or c in "\n\t" for c in testo):
        return ""
    return testo


def pericoloso(testo: str) -> bool:
    """Un comando che può cancellare dati, toccare un disco o l'avvio: si chiede ancora. Non può riconoscerli tutti."""
    semplice = re.sub(r"\\\n|['\"\\]", "", testo)              # r''m, "dd" e simili
    return bool(_PERICOLO.search(testo) or _PERICOLO.search(semplice))


def spegni_tutto() -> int:
    """Ferma ogni processo nato da un comando, anche in sottofondo. Quanti ne ha trovati."""
    trovati = set()
    for _giro in range(5):                                      # uno può nascere mentre si guarda
        vivi = []
        for ambiente in Path("/proc").glob("[0-9]*/environ"):
            try:
                if MARCA.encode() + b"=1" in ambiente.read_bytes().split(b"\0"):
                    vivi.append(int(ambiente.parent.name))
            except (OSError, ValueError):
                continue
        vivi = [p for p in vivi if p != os.getpid()]
        if not vivi:
            break
        for pid in vivi:
            trovati.add(pid)
            try:
                os.kill(pid, getattr(signal, "SIGKILL", signal.SIGTERM))
            except OSError:
                pass
        time.sleep(0.05)
    return len(trovati)


def _ferma(proc: subprocess.Popen) -> None:
    for segnale in (signal.SIGTERM, getattr(signal, "SIGKILL", signal.SIGTERM)):
        try:
            if hasattr(os, "killpg"):
                os.killpg(proc.pid, segnale)
            else:
                proc.kill()
        except OSError:
            pass
        try:
            proc.wait(1.5)
            if segnale != signal.SIGTERM:
                return
        except subprocess.TimeoutExpired:
            continue


def esegui(testo: str, fermo, uscita=lambda t: None, durata: float = MAX_DURATA) -> tuple[int | None, str, str]:
    """(codice, risposta, motivo). fermo() dà il motivo per cui smettere, '' per andare avanti; uscita(testo) riceve
    la risposta mentre cresce. codice None se il comando è stato fermato o non è partito."""
    casa = "/root" if os.access("/root", os.R_OK | os.X_OK) else None       # chi non è root (i test) non ci entra
    ambiente = dict(os.environ, **{MARCA: "1", "TERM": "dumb", "PAGER": "cat", "HOME": casa or os.path.expanduser("~")})
    try:
        proc = subprocess.Popen([shutil.which("sh") or "/bin/sh", "-c", testo], stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True, cwd=casa,
                                env=ambiente)
    except OSError as exc:
        return None, "", str(exc)
    dati, tagliati = bytearray(), [0]

    def leggi() -> None:
        while True:
            try:
                pezzo = os.read(proc.stdout.fileno(), 65536)
            except (OSError, ValueError):
                return
            if not pezzo:
                return
            dati.extend(pezzo)
            if len(dati) > MAX_USCITA * 2:
                tagliati[0] += len(dati) - MAX_USCITA
                del dati[:-MAX_USCITA]

    def scritto() -> str:
        fine = bytes(dati)[-MAX_USCITA:]
        prima = f"[... {tagliati[0] + len(dati) - len(fine)} byte]\n" if tagliati[0] or len(dati) > len(fine) else ""
        return prima + fine.decode("utf-8", "replace")

    lettore = threading.Thread(target=leggi, daemon=True)
    lettore.start()
    scade, motivo, lungo = time.monotonic() + durata, "", 0
    while proc.poll() is None:
        motivo = fermo() or ("tempo" if time.monotonic() > scade else "")
        if motivo:
            _ferma(proc)
            break
        if len(dati) + tagliati[0] != lungo:
            lungo = len(dati) + tagliati[0]
            uscita(scritto())
        time.sleep(0.1)
    if not motivo and (proc.returncode or 0) < 0:
        motivo = fermo()                # spegni_tutto() è arrivato prima di questo giro
    lettore.join(1)                     # un figlio in sottofondo può tenere aperta l'uscita: non si aspetta oltre
    return (None if motivo else proc.returncode), scritto(), motivo


def leggi_file(percorso: str) -> bytes:
    """Un file normale, intero. OSError o ValueError se non si può."""
    f = Path(percorso)
    if not f.is_absolute() or not f.is_file():
        raise ValueError(percorso)
    with open(f, "rb") as fh:
        dati = fh.read(MAX_FILE + 1)
    if len(dati) > MAX_FILE:
        raise ValueError(f"> {MAX_FILE} byte")
    return dati


def rapporto(cartelle: list[Path], altri: dict[str, bytes]) -> bytes:
    """I file dei rapporti, e altri già pronti, in un .tar.gz. Restano fuori la tabella con numero di serie e UUID
    (dmi) e la licenza di Windows nel BIOS (MSDM)."""
    fuori = io.BytesIO()
    with tarfile.open(fileobj=fuori, mode="w:gz") as tar:
        def metti(nome: str, dati: bytes) -> None:
            voce = tarfile.TarInfo("rapporto/" + nome)
            voce.size, voce.mtime = len(dati), int(time.time())
            tar.addfile(voce, io.BytesIO(dati))
        for cartella in cartelle:
            for f in sorted(cartella.rglob("*")) if cartella.is_dir() else []:
                if f.is_file() and not f.is_symlink() and "msdm" not in f.name.lower() and f.parent.name != "dmi" \
                        and f.stat().st_size <= MAX_FILE:
                    metti(f"{cartella.name}/{f.relative_to(cartella).as_posix()}", f.read_bytes())
        for nome, dati in altri.items():
            metti(nome, dati)
    return fuori.getvalue()
