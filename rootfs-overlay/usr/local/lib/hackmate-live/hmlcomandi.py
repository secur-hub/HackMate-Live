"""Controllo completo della modalità assistita: i comandi di chi assiste (vedi hmlassist.py, che decide quando).

Qui c'è solo il mestiere: controllare il testo, riconoscere i comandi che toccano i dischi, eseguirne uno alla volta e
spegnere tutto quello che ne è nato. Un comando gira come root: le protezioni aiutano contro gli sbagli e tengono
informato chi è davanti al computer, non fermano una persona che vuole fare danni. I comandi stanno in un gruppo del kernel
(cgroup) che si ferma tutto insieme, ma root può uscirne: l'interruzione sicura è spegnere il computer o staccare la rete.
"""

from __future__ import annotations

import io
import os
import re
import shutil
import signal
import stat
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
GRUPPI = Path(os.environ.get("HML_RUN", "/run/hml")) / "gruppi"      # cgroup v2, montato qui solo per questo
GRUPPO = GRUPPI / "comandi"
MAX_SPAZI, TAB = 16, 4                  # colonne vuote di fila in una riga, e quante ne vale una tabulazione
CORTO = (10, 600)                       # righe e caratteri: oltre, il comando si mostra intero e si chiede il sì

_STRUMENTI = (r"mkfs(?:\.\w+)?|mke2fs|mkswap|mkdosfs|mkntfs|dd|wipefs|sgdisk|gdisk|cgdisk|sfdisk|fdisk|cfdisk|parted|partprobe|"
              r"blkdiscard|shred|hdparm|nvme|cryptsetup|lvremove|vgremove|pvremove|pvcreate|mdadm|zpool|ntfsfix|ntfsresize|"
              r"resize2fs|e2fsck|fsck(?:\.\w+)?|efibootmgr|flashrom|fwupdmgr|setpci|mount|reboot|poweroff|halt|shutdown")
_PERICOLO = re.compile(
    r"(?<![\w.-])(?:" + _STRUMENTI + r")(?![\w-])"
    r"|(?<![\w.-])(?:rm|rmdir|unlink|truncate|find\b[^\n;|&]*\s-delete)(?![\w-])"
    r"|/dev/(?:sd|nvme|mmcblk|hd|vd|xvd|disk|mapper|loop|dm-|mem)"
    r"|/sys/firmware/efi/efivars|/proc/sysrq-trigger", re.I)


def ammesso(c: str) -> bool:
    """I caratteri che si vedono di sicuro: ASCII, lettere e segni delle lingue latine, euro. Un elenco di ciò che va bene,
    perché quelli invisibili sono troppi per elencarli."""
    return " " <= c <= "~" or "\u00a1" <= c <= "\u017f" and c != "\u00ad" or c == "\u20ac"


def testo_valido(testo) -> str:
    """Il comando così come si vedrà e si eseguirà, '' se non va bene: quello che si legge sullo schermo deve essere quello
    che parte. Niente caratteri fuori da ammesso(), più di una riga vuota di fila, o lunghi spazi in una riga."""
    testo = str(testo or "").replace("\r\n", "\n").strip(" \t\n")
    if not testo or len(testo) > MAX_TESTO or not all(ammesso(c) or c in "\n\t" for c in testo) \
            or re.search(r"\n[ \t]*\n[ \t]*\n", testo) or " " * (MAX_SPAZI + 1) in testo.replace("\t", " " * TAB):
        return ""
    return testo


def lungo(testo: str) -> bool:
    """Non si legge in un colpo d'occhio nel riquadro dei comandi: va mostrato intero prima di partire."""
    return testo.count("\n") >= CORTO[0] or len(testo) > CORTO[1]


def percorso_vero(percorso: str) -> str:
    """Il file che si leggerebbe davvero, senza collegamenti né «..». ValueError se non è un percorso che si può mostrare."""
    if testo_valido(percorso) != percorso or "\n" in percorso or not Path(percorso).is_absolute():
        raise ValueError(percorso)
    vero = os.path.realpath(percorso)
    if testo_valido(vero) != vero or "\n" in vero:
        raise ValueError(percorso)
    return vero


def pericoloso(testo: str) -> bool:
    """Un comando che può cancellare dati, toccare un disco o l'avvio: si chiede ancora. Non può riconoscerli tutti."""
    semplice = re.sub(r"\\\n|['\"\\]", "", testo)              # r''m, "dd" e simili
    return bool(_PERICOLO.search(testo) or _PERICOLO.search(semplice))


def prepara_gruppo() -> bool:
    """Il gruppo dove nascono i comandi, così si fermano anche i figli che hanno cambiato sessione o ambiente. Se non si può
    (non è Linux, non si è root) resta la ricerca per ambiente di spegni_tutto()."""
    if not (GRUPPO / "cgroup.procs").exists() and hasattr(os, "geteuid") and os.geteuid() == 0:
        try:
            GRUPPI.mkdir(parents=True, exist_ok=True)
            if not (GRUPPI / "cgroup.procs").exists():
                subprocess.run(["mount", "-t", "cgroup2", "none", str(GRUPPI)], capture_output=True, timeout=10, check=True)
            GRUPPO.mkdir(exist_ok=True)
        except (OSError, subprocess.SubprocessError):
            return False
    return (GRUPPO / "cgroup.procs").exists()


def spegni_tutto() -> int:
    """Ferma ogni processo nato da un comando, anche in sottofondo. Quanti ne ha trovati."""
    trovati = set()
    try:
        if (GRUPPO / "cgroup.procs").exists():
            trovati |= {int(p) for p in (GRUPPO / "cgroup.procs").read_text().split()}
            (GRUPPO / "cgroup.kill").write_text("1")
    except (OSError, ValueError):
        pass                                                    # un kernel senza cgroup.kill: li trova il giro qui sotto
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
    sh = shutil.which("sh") or "/bin/sh"
    comando = [sh, "-c", testo]
    if prepara_gruppo():            # prima entra nel gruppo, poi diventa il comando
        comando = [sh, "-c", 'echo 0 2>/dev/null >"$1"; exec "$0" -c "$2"', sh, str(GRUPPO / "cgroup.procs"), testo]
    try:
        proc = subprocess.Popen(comando, stdin=subprocess.DEVNULL,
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
    """Un file normale, intero, proprio quello: percorso viene da percorso_vero(). OSError o ValueError se non si può."""
    if percorso_vero(percorso) != percorso:
        raise ValueError(percorso)
    modo = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    with open(os.open(percorso, modo), "rb") as fh:
        aperto = f"/proc/self/fd/{fh.fileno()}"
        if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode) or os.path.exists(aperto) and os.path.realpath(aperto) != percorso:
            raise ValueError(percorso)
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
