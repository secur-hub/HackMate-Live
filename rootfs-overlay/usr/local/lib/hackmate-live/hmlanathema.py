"""Anathema (macOS 27 sui PC, progetto di ricerca) costruito dalla live, sul disco fisso.

La live gira in memoria: la costruzione di Anathema chiede invece circa 75 GB e
ore di lavoro. Questo modulo prepara un'«area di lavoro» sul disco del PC senza
formattare né ridimensionare nulla:

* su una partizione con abbastanza spazio libero (ext4, xfs, btrfs, NTFS o
  exFAT) crea **un solo file**, ``HackMate-Live-Anathema/officina.img``, lo
  formatta ext4 al suo interno e lo monta: dentro c'è un piccolo Alpine con
  clang, Python e Rust (pacchetti firmati di Alpine) e la cartella di lavoro;
* lì esegue ``anathema/costruisci-in-alpine.sh``, lo stesso script che la CI
  di GitHub prova: compila gli strumenti di Anathema dal codice ufficiale a una
  versione fissata, scarica da Apple macOS 27.3 (solo dopo che l'utente ha
  scritto AGREE) e costruisce disco e caricatore;
* alla fine scrive il disco costruito su un disco USB da almeno 40 GB, che
  avvia macOS 27 da lì;
* «Elimina l'area di lavoro» cancella quel file e lo spazio torna libero.

Se la costruzione si interrompe si riprende da dove era arrivata: l'area resta
sul disco e i passi già fatti non si ripetono.

Copia personale: chi ha fatto la costruzione con la prova su GitHub (opzione
copia_personale) ne ha una copia cifrata con la sua password. Su un disco USB o
sulla partizione dell'area, ``personal_copies()`` la trova e ``start_import()``
la apre nell'area: il risultato finale si scrive subito sul disco USB, i
programmi ricompilati fanno saltare il passo più lungo della costruzione.

Driver Intel: con una copia pronta, sui computer con una grafica Intel conosciuta
(``intel_plan()``), ``start_intel()`` rifà solo il caricatore aggiungendo i driver
grafici di Tahoe; ``remove_intel()`` rimette quello di prima. Con ``opengl`` prepara in più
il driver OpenGL accelerato Intel di Tahoe, che «scrivi» copia nel sistema di macOS 27 (sperimentale).

Processori: il passo 70 di Anathema mette ``cpus=1`` negli argomenti
di avvio, quindi macOS 27 usa un solo thread. ``cpu_default()`` (da hwprobe, per ora
sempre "1") arriva allo script come ``HML_CPUS``; su un disco già installato
``cpu_disks()`` trova il caricatore e ``cpu_try()`` scrive ``\\anathema\\xargs-try.txt``
senza ``cpus=1``: il caricatore lo usa per una sola partenza e lo rinomina
``xargs-tried.txt``. ``cpu_keep()`` lo rende fisso, ``cpu_back()`` torna a un thread.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import hmlefi
import hmlsys as hs
from hmli18n import L, get_lang

ANATHEMA_REV = "070cf06ac279470e83da11e4fde85b65909a51d5"   # come in .github/workflows/anathema-prova.yml
# (installer-v0.1.5 del 28/12; i driver sono nel sottomodulo anathema-drivers, che scarica anathema/sottomodulo.sh)
ANATHEMA_REPO = "https://github.com/summythq/anathema"
AREA_DIR = "HackMate-Live-Anathema"
AREA_FILE = "officina.img"
AREA_BYTES = 110 * 10**9          # file sparso: occupa solo ciò che si usa (picco della costruzione ~75 GB)
MIN_FREE = 115 * 10**9            # libero richiesto sulla partizione per creare l'area
MIN_RAM_MB = 15 * 1024            # «16 GB»: il sistema ne vede un po' meno
TARGET_BYTES = 36_507_222_016     # il disco costruito (passo 82): il disco USB deve contenerlo
METAL_FREE = 10 * 10**9           # in più per Metal: cache di Tahoe aperta (6 GB, misurati) e strumenti da compilare
READY_FREE = 450 * 10**6         # con il corredo della chiavetta completa: due caricatori da 200 MB
INTEL_FREE = 12 * 10**9           # libero nell'area per i driver Intel (stima: due KDK aperti, SDK, clang e Rust)
GL_FREE = 10 * 10**9              # in più per OpenGL: parti di Tahoe aperte per poco (~7 GB), sorgenti e strumenti
STICK_LABEL = "HML-MACOS27"       # partizione della «chiavetta completa»: la live con macOS 27 già pronto
FS_OK = {"ext4": "ext4", "ext3": "ext3", "ext2": "ext2", "xfs": "xfs", "btrfs": "btrfs",
         "ntfs": "ntfs3", "exfat": "exfat"}
# Opzioni di montaggio in scrittura: con ntfs3 un file nuovo è sparso solo con "sparse", altrimenti
# allungarlo scrive davvero tutti gli zeri (110 GB: visto in prova).
RW_OPTIONS = {"ntfs": "rw,sparse"}
FS_NAMES = {"ntfs": "NTFS (Windows)", "bitlocker": "BitLocker (Windows)", "exfat": "exFAT", "ext4": "Linux ext4", "ext3": "Linux ext3",
            "ext2": "Linux ext2", "xfs": "Linux XFS", "btrfs": "Linux Btrfs"}
PACKAGES = ["alpine-base", "bash"]
APK_ETC = Path(os.environ.get("HML_APK_ETC", "/etc/apk"))   # chiavi e repository di Alpine della live
STEPS = ["pacchetti", "rust", "media-kextld", "loader-uefi", "m27aot", "liblzraven", "m27src", "libcxx",
         "runtime", "sdk-intestazioni", "kdk", "00-preflight", "05-src", "20-exports", "30-root", "40-aot",
         "50-payload", "81-install", "82-disk", "70-stick"]


def part_mnt() -> Path:
    return hs.RUN / "anathema-part"


def area_mnt() -> Path:
    return hs.RUN / "anathema"


def chroot_dir() -> Path:
    return area_mnt() / "alpine"


def work_dir() -> Path:
    return chroot_dir() / "work"


def script_dir() -> Path:
    return hs.LIB / "anathema"


def state_file() -> Path:
    return hs.RUN / "anathema-state.json"


def load_state() -> dict:
    try:
        st = json.loads(state_file().read_text(encoding="utf-8"))
        return st if isinstance(st, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(**values) -> dict:
    st = load_state()
    st.update(values)
    hs.write(state_file(), json.dumps(st))
    return st


# --------------------------------------------------------------------------
# Requisiti
def memory_mb() -> int:
    for line in hs.read("/proc/meminfo").splitlines():
        if line.startswith("MemTotal:"):
            try:
                return int(line.split()[1]) // 1024
            except (IndexError, ValueError):
                return 0
    return 0


def enough_memory_to_build() -> bool:
    return memory_mb() >= MIN_RAM_MB


def requirements(online: bool | None = None) -> list[dict]:
    """[{'id', 'ok', 'text'}] per la schermata: memoria, Internet, UEFI."""
    out = []
    mb = memory_mb()
    out.append({"id": "ram", "ok": mb >= MIN_RAM_MB,
                "text": L(f"Memoria: {mb / 1024:.0f} GB (per costruire ne servono almeno 16; per usare una tua "
                          "copia bastano meno)",
                          f"Memory: {mb / 1024:.0f} GB (building needs at least 16; using your copy needs less)")})
    if online is None:
        online = bool(hs.check_internet().get("ok"))
    out.append({"id": "rete", "ok": online,
                "text": L("Internet: collegato" if online else "Internet: non collegato (servono circa 22 GB di download)",
                          "Internet: connected" if online else "Internet: not connected (about 22 GB to download)")})
    uefi = Path("/sys/firmware/efi").exists()
    out.append({"id": "uefi", "ok": uefi,
                "text": L("Avvio UEFI: sì" if uefi else "Avvio UEFI: no (il caricatore di Anathema richiede UEFI)",
                          "UEFI boot: yes" if uefi else "UEFI boot: no (Anathema's loader needs UEFI)")})
    return out


# --------------------------------------------------------------------------
# Partizioni per l'area di lavoro
def _lsblk() -> list[dict]:
    rc, out = hs.run(["lsblk", "-J", "-b", "-o", "NAME,PATH,SIZE,TYPE,FSTYPE,LABEL,MOUNTPOINT,TRAN,MODEL,PKNAME,PARTTYPE,PARTUUID"],
                     timeout=10)
    if rc != 0:
        return []
    try:
        devs = json.loads(out).get("blockdevices") or []
    except ValueError:
        return []
    flat = []

    def walk(items, parent):
        for d in items:
            d = dict(d)
            d["_disk"] = parent or d
            flat.append(d)
            walk(d.get("children") or [], parent or d)
    walk(devs, None)
    return flat


def _free_bytes(path: Path) -> int:
    try:
        st = os.statvfs(path)
        return st.f_bavail * st.f_frsize
    except OSError:
        return 0


def _probe(dev: str, fstype: str) -> tuple[int, str, bool]:
    """(byte liberi, motivo se non si può usare, c'è già un'area). Monta in sola lettura un momento."""
    mnt = hs.RUN / "anathema-probe"
    mnt.mkdir(parents=True, exist_ok=True)
    rc, out = hs.run(["mount", "-t", FS_OK[fstype], "-o", "ro", dev, str(mnt)], timeout=30)
    if rc != 0:
        hs.log(f"anathema probe {dev}: {out.strip()}")
        if fstype == "ntfs":
            return 0, L("Windows non l'ha chiusa del tutto (avvio rapido o ibernazione)",
                        "Windows did not fully close it (Fast Startup or hibernation)"), False
        return 0, L("non si riesce ad aprire", "it cannot be opened"), False
    try:
        return _free_bytes(mnt), "", (mnt / AREA_DIR / AREA_FILE).is_file()
    finally:
        hs.run(["umount", str(mnt)], timeout=30)


def candidates() -> list[dict]:
    """Partizioni dove si può mettere l'area di lavoro, con lo spazio libero.
    [{'dev', 'fstype', 'label', 'model', 'size', 'free', 'ok', 'why', 'has_area'}]"""
    boot = hs.boot_disk()
    out = []
    flat = _lsblk()
    for d in flat:
        # una partizione, o un disco intero formattato senza tabella delle partizioni (exFAT o NTFS «sul disco»)
        whole = d.get("type") == "disk" and not d.get("children") and not _skip_disk(d)
        if (d.get("type") != "part" and not whole) or (d.get("fstype") or "") not in FS_OK:
            continue
        disk = d["_disk"]
        if disk.get("name") == boot:
            continue
        dev = d.get("path") or f"/dev/{d.get('name')}"
        fstype = d["fstype"]
        if d.get("mountpoint"):
            mp = Path(d["mountpoint"])
            free, why, has_area = _free_bytes(mp), "", (mp / AREA_DIR / AREA_FILE).is_file()
        else:
            free, why, has_area = _probe(dev, fstype)
        if not why and not has_area:
            why = "" if free >= MIN_FREE else L(
                f"solo {hs.human_size(free)} liberi (ne servono {hs.human_size(MIN_FREE)})",
                f"only {hs.human_size(free)} free ({hs.human_size(MIN_FREE)} needed)")
        out.append({"dev": dev, "fstype": fstype, "label": d.get("label") or "",
                    "model": " ".join(str(disk.get("model") or "").split()), "size": int(d.get("size") or 0),
                    "free": free, "ok": not why, "why": why, "has_area": has_area,
                    "usb": (disk.get("tran") or "") == "usb"})
    return out + _unusable_for_area(flat, boot)


# Partizioni da non nominare nemmeno fra quelle che non vanno: la EFI e quella riservata di Microsoft (MSR)
GPT_MSR = "e3c9e316-0b5c-4db8-817d-f92df00215ae"


def _unusable_for_area(flat: list[dict], boot: str) -> list[dict]:
    """Le partizioni e i dischi su cui l'area di lavoro non si può mettere, con il motivo, perché la guida li mostri
    invece di farli sparire (un disco vuoto, una FAT32, un disco di un Mac...). Mai 'ok'. Non si monta niente."""
    out = []

    def add(d: dict, disk: dict, fstype: str, why: str) -> None:
        out.append({"dev": d.get("path") or f"/dev/{d.get('name')}", "fstype": fstype, "label": d.get("label") or "",
                    "model": " ".join(str(disk.get("model") or "").split()), "size": int(d.get("size") or 0),
                    "free": 0, "ok": False, "why": why, "has_area": False, "usb": (disk.get("tran") or "") == "usb"})
    for disk in flat:
        if _skip_disk(disk) or disk.get("name") == boot:
            continue
        parts = [p for p in flat if p.get("type") == "part" and p.get("_disk") is disk]
        disk_fs = (disk.get("fstype") or "").lower()
        if not parts:
            if not disk_fs:
                add(disk, disk, "", L(
                    "disco vuoto, senza partizioni: l'area di lavoro va in una partizione NTFS, exFAT o Linux. Puoi "
                    "crearla con Windows o con un Mac (exFAT), oppure usare questo disco più avanti per installarci "
                    "macOS 27", "empty disk, no partitions: the work area goes on an NTFS, exFAT or Linux partition. "
                    "You can create one with Windows or a Mac (exFAT), or use this disk later to install macOS 27 on"))
            elif disk_fs not in FS_OK:
                add(disk, disk, disk_fs, _area_why(disk_fs))
            continue
        for p in parts:
            fs = (p.get("fstype") or "").lower()
            ptype = (p.get("parttype") or "").lower()
            if fs in FS_OK or ptype in (GPT_EFI, GPT_MSR) or int(p.get("size") or 0) < 10**9:
                continue
            add(p, disk, fs, _area_why(fs))
    return out


def _area_why(fs: str) -> str:
    if fs in ("apfs", "hfsplus", "hfs"):
        return L("partizione di un Mac: la live non ci scrive", "a Mac partition: the live does not write to it")
    if fs == "bitlocker":
        return L("cifrata con BitLocker: la live non la apre (in Windows si può sospendere o togliere BitLocker)",
                 "encrypted with BitLocker: the live cannot open it (in Windows BitLocker can be suspended or removed)")
    if fs == "vfat":
        return L("FAT32: non tiene file più grandi di 4 GB, l'area è un file da 110 GB (va bene exFAT o NTFS)",
                 "FAT32: it cannot hold files larger than 4 GB, the area is a 110 GB file (exFAT or NTFS is fine)")
    if fs in RAID_MEMBERS:
        return L(f"pezzo di un RAID ({RAID_MEMBERS[fs]}): la live non lo apre",
                 f"part of a RAID ({RAID_MEMBERS[fs]}): the live does not open it")
    if not fs:
        return L("senza file system (mai formattata, o di un tipo che non conosco)",
                 "no file system (never formatted, or of a kind I do not know)")
    return L(f"{fs_name(fs)}: la live non sa usarla per l'area di lavoro",
             f"{fs_name(fs)}: the live cannot use it for the work area")


# --------------------------------------------------------------------------
# L'area di lavoro
def _mounted(path: Path) -> bool:
    return any(line.split()[1] == str(path) for line in hs.read("/proc/mounts").splitlines()
               if len(line.split()) > 1)


def open_area(dev: str, fstype: str) -> tuple[bool, str]:
    """Monta la partizione, crea (o riapre) il file dell'area e lo monta."""
    if fstype not in FS_OK or not dev.startswith("/dev/"):
        return False, L("Partizione non adatta.", "Unsuitable partition.")
    if _mounted(area_mnt()):
        return True, ""
    pm, am = part_mnt(), area_mnt()
    pm.mkdir(parents=True, exist_ok=True)
    am.mkdir(parents=True, exist_ok=True)
    if not _mounted(pm):
        rc, out = hs.run(["mount", "-t", FS_OK[fstype], "-o", RW_OPTIONS.get(fstype, "rw"), dev, str(pm)], timeout=60)
        if rc != 0:
            hs.log(f"anathema mount {dev}: {out.strip()}")
            if fstype == "ntfs":
                return False, L("Non posso scrivere su questa partizione di Windows: Windows non l'ha chiusa del "
                                "tutto. Avvia Windows, disattiva «Avvio rapido» (Pannello di controllo → Opzioni "
                                "risparmio energia) e spegni il computer con Maiusc + Arresta; poi riprova.",
                                "I cannot write to this Windows partition: Windows did not fully close it. Start "
                                "Windows, turn off \"Fast startup\" (Control Panel → Power Options) and shut down "
                                "holding Shift; then try again.")
            return False, L("Non riesco ad aprire la partizione in scrittura.", "The partition cannot be opened for writing.")
    folder = pm / AREA_DIR
    image = folder / AREA_FILE
    try:
        folder.mkdir(exist_ok=True)
        fresh = not image.exists()
        if fresh:
            if _free_bytes(pm) < MIN_FREE:
                hs.run(["umount", str(pm)], timeout=60)
                return False, L("Lo spazio libero non basta più.", "There is no longer enough free space.")
            with open(image, "wb") as fh:
                fh.truncate(AREA_BYTES)
            rc, out = hs.run(["mkfs.ext4", "-F", "-q", "-m", "0", "-L", "hml-anathema",
                              "-E", "nodiscard,lazy_itable_init=1,lazy_journal_init=1", str(image)], timeout=600)
            if rc != 0:
                hs.log(f"anathema mkfs: {out.strip()}")
                image.unlink(missing_ok=True)
                return False, L("Non riesco a preparare l'area di lavoro.", "The work area could not be prepared.")
    except OSError as exc:
        hs.log(f"anathema area: {exc}")
        return False, L("Non riesco a creare il file dell'area di lavoro.", "The work area file could not be created.")
    loop = _attach_loop(image)
    if not loop:
        return False, L("Non riesco ad aprire l'area di lavoro.", "The work area could not be opened.")
    rc, out = hs.run(["mount", "-t", "ext4", loop, str(am)], timeout=60)
    if rc != 0:
        hs.log(f"anathema mount area: {out.strip()}")
        hs.run(["losetup", "-d", loop], timeout=30)
        return False, L("Non riesco ad aprire l'area di lavoro.", "The work area could not be opened.")
    save_state(dev=dev, fstype=fstype, loop=loop, stick=False)
    return True, ""


def stick_copy_part() -> str:
    """La partizione HML-MACOS27 della «chiavetta completa» (la live con macOS 27 già pronto da installare):
    prima sul disco da cui è partita la live, poi su qualunque disco. "" se non c'è."""
    boot = hs.boot_disk()
    found = [p for p in _lsblk() if p.get("type") == "part" and (p.get("label") or "") == STICK_LABEL
             and (p.get("fstype") or "") == "ext4"]
    found.sort(key=lambda p: (p.get("_disk") or {}).get("name") != boot)
    return (found[0].get("path") or f"/dev/{found[0].get('name')}") if found else ""


def on_stick() -> bool:
    """L'area aperta è la partizione della chiavetta completa (niente da eliminare)."""
    return bool(load_state().get("stick")) and _mounted(area_mnt())


def open_stick_copy(part: str = "") -> tuple[bool, str]:
    """Apre la partizione della chiavetta completa come area di lavoro: c'è già l'Alpine con gli attrezzi e
    macOS 27 pronto, quindi non serve né Internet né spazio sul disco fisso."""
    part = part or stick_copy_part()
    if not part:
        return False, L("Su questa chiavetta non c'è macOS 27.", "macOS 27 is not on this stick.")
    if not _mounted(area_mnt()):
        area_mnt().mkdir(parents=True, exist_ok=True)
        rc, out = hs.run(["mount", "-t", "ext4", "-o", "rw", part, str(area_mnt())], timeout=60)
        if rc != 0:
            hs.log(f"anathema chiavetta {part}: {out.strip()}")
            return False, L("Non riesco ad aprire macOS 27 sulla chiavetta.", "macOS 27 on the stick cannot be opened.")
        save_state(dev=part, fstype="ext4", loop="", stick=True, phase="")
    if not (chroot_dir() / "etc/alpine-release").exists():
        return False, L("La partizione di macOS 27 sulla chiavetta è incompleta: riscrivi la chiavetta.",
                        "The macOS 27 partition on the stick is incomplete: write the stick again.")
    return bootstrap()


def _last_line(out: str) -> str:
    out = out.strip()
    return out.splitlines()[-1].strip() if out else ""


def _attach_loop(image: Path) -> str:
    """Collega il file a un dispositivo loop e ne restituisce il nome ("" se non riesce).

    Il losetup di util-linux sa fare tutto in un colpo (--find --show); quello di BusyBox,
    che è quello della live, no: lì si chiede il primo loop libero (-f) e poi lo si collega."""
    rc, out = hs.run(["losetup", "--find", "--show", str(image)], timeout=30)
    loop = _last_line(out)
    if rc == 0 and loop.startswith("/dev/loop"):
        return loop
    rc, out = hs.run(["losetup", "-f"], timeout=30)
    loop = _last_line(out)
    if rc != 0 or not loop.startswith("/dev/loop"):
        hs.log(f"anathema losetup -f: {out.strip()}")
        return ""
    rc, out = hs.run(["losetup", loop, str(image)], timeout=30)
    if rc != 0:
        hs.log(f"anathema losetup {loop}: {out.strip()}")
        return ""
    return loop


def _bind_mounts() -> list[Path]:
    root = chroot_dir()
    return [root / "proc", root / "sys", root / "dev", copy_mnt()]


def close_area() -> None:
    """Smonta tutto, nell'ordine inverso. Non cancella nulla."""
    stop()
    for m in reversed(_bind_mounts()):
        if _mounted(m):
            hs.run(["umount", "-R", str(m)], timeout=60)
    if _mounted(area_mnt()):
        hs.run(["umount", str(area_mnt())], timeout=120)
    loop = load_state().get("loop")
    if loop:
        hs.run(["losetup", "-d", str(loop)], timeout=30)
    if _mounted(part_mnt()):
        hs.run(["sync"], timeout=120)
        hs.run(["umount", str(part_mnt())], timeout=120)
    save_state(loop="", stick=False)


def remove_area(dev: str, fstype: str) -> tuple[bool, str]:
    """Cancella il file dell'area (e la sua cartella): lo spazio torna libero."""
    if load_state().get("stick"):
        return False, L("macOS 27 della chiavetta non si elimina da qui.", "macOS 27 on the stick is not deleted here.")
    close_area()
    pm = part_mnt()
    pm.mkdir(parents=True, exist_ok=True)
    rc, _out = hs.run(["mount", "-t", FS_OK.get(fstype, fstype), "-o", RW_OPTIONS.get(fstype, "rw"), dev, str(pm)],
                      timeout=60)
    if rc != 0:
        return False, L("Non riesco ad aprire la partizione.", "The partition cannot be opened.")
    try:
        folder = pm / AREA_DIR
        (folder / AREA_FILE).unlink(missing_ok=True)
        try:
            folder.rmdir()
        except OSError:
            pass
    finally:
        hs.run(["sync"], timeout=120)
        hs.run(["umount", str(pm)], timeout=120)
    save_state(dev="", fstype="", loop="", phase="")
    return True, L("Area di lavoro eliminata: lo spazio è di nuovo libero.", "Work area deleted: the space is free again.")


# --------------------------------------------------------------------------
# Alpine dentro l'area
def sync_scripts() -> None:
    """Lo script e le patch della live, copiati nell'area (sempre quelli di questa versione della live)."""
    hml = chroot_dir() / "hml"
    if hml.exists():
        shutil.rmtree(hml)
    shutil.copytree(script_dir(), hml)


def bootstrap() -> tuple[bool, str]:
    """Un Alpine minimo nell'area (pacchetti firmati, con le chiavi della live); lo script installa il resto."""
    root = chroot_dir()
    if not (root / "etc/alpine-release").exists():
        root.mkdir(parents=True, exist_ok=True)
        rc, out = hs.run(["apk", "--root", str(root), "--initdb", "--keys-dir", str(APK_ETC / "keys"),
                          "--repositories-file", str(APK_ETC / "repositories"), "--no-interactive", "add", *PACKAGES],
                         timeout=1800)
        if rc != 0:
            hs.log(f"anathema apk: {out.strip()[-500:]}")
            return False, L("Non riesco a scaricare i pacchetti di Alpine: controlla Internet.",
                            "Alpine's packages could not be downloaded: check the Internet.")
        (root / "etc/apk").mkdir(parents=True, exist_ok=True)
        shutil.copy(APK_ETC / "repositories", root / "etc/apk/repositories")
    for name in ("resolv.conf",):
        try:
            shutil.copy(f"/etc/{name}", root / "etc" / name)
        except OSError:
            pass
    sync_scripts()
    (root / "work").mkdir(exist_ok=True)
    for m, src in zip(_bind_mounts(), ("/proc", "/sys", "/dev")):
        m.mkdir(parents=True, exist_ok=True)
        if not _mounted(m):
            rc, out = hs.run(["mount", "--rbind", src, str(m)], timeout=30)
            if rc != 0:
                hs.log(f"anathema bind {src}: {out.strip()}")
                return False, L("Non riesco a preparare l'ambiente di costruzione.",
                                "The build environment could not be prepared.")
    return True, ""


def _clean_env() -> dict:
    """L'ambiente dei comandi nell'Alpine dell'area: pulito, tranne l'eventuale proxy."""
    env = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "HOME": "/root"}
    for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "no_proxy"):
        if os.environ.get(k):
            env[k] = os.environ[k]
    return env


def in_chroot(command: str, timeout: float = 1800) -> tuple[int, str]:
    """Esegue un comando di shell nell'Alpine dell'area. Mai eccezioni."""
    cmd = ["env", "-i", *[f"{k}={v}" for k, v in _clean_env().items()],
           "chroot", str(chroot_dir()), "/bin/sh", "-c", command]
    return hs.run(cmd, timeout=timeout)


def source() -> tuple[bool, str]:
    """Il codice ufficiale di Anathema alla versione fissata (git verifica il commit)."""
    src = work_dir() / "src"
    if (src / ".git").exists():
        rc, head = in_chroot("git -C /work/src rev-parse HEAD", timeout=30)
        if rc == 0 and head.strip().endswith(ANATHEMA_REV):
            return True, ""
        shutil.rmtree(src, ignore_errors=True)
    cmd = (f"apk add --no-cache git >/dev/null && git init -q /work/src && "
           f"git -C /work/src fetch -q --depth 1 {ANATHEMA_REPO} {ANATHEMA_REV} && "
           f"git -C /work/src -c advice.detachedHead=false checkout -q FETCH_HEAD")
    # i driver (sottomodulo tools/m27/kext) li scarica costruisci-in-alpine.sh con sottomodulo.sh
    rc, out = in_chroot(cmd)
    if rc != 0:
        hs.log(f"anathema source: {out.strip()[-500:]}")
        return False, L("Non riesco a scaricare il codice di Anathema.", "Anathema's source could not be downloaded.")
    return True, ""


# --------------------------------------------------------------------------
# La costruzione, in un processo separato che sopravvive alla schermata
# --------------------------------------------------------------------------
# Copia personale (dalla prova su GitHub, cifrata con la password del proprietario)
_COPY_AES = re.compile(r"^anathema-(risultato|programmi-ricompilati)-([0-9a-f]{7})\.tar\.zst\.aes$")
_COPY_ZIP = re.compile(r"^PERSONALE-cifrato-anathema-(risultato-finale|programmi-ricompilati)(?: ?\(\d+\))?\.zip$")
COPY_FS = {k: v for k, v in FS_OK.items()}    # i file sono grandi: niente FAT32


def copy_mnt() -> Path:
    """Dove la partizione con la copia si vede dentro Alpine (in sola lettura)."""
    return chroot_dir() / "copia-src"


def copy_kind(name: str) -> str:
    """'risultato', 'programmi' o '' dal nome del file scaricato da GitHub."""
    m = _COPY_AES.match(name)
    if m:
        return "" if m.group(2) != ANATHEMA_REV[:7] else ("risultato" if m.group(1) == "risultato" else "programmi")
    m = _COPY_ZIP.match(name)
    if m:
        return "risultato" if m.group(1) == "risultato-finale" else "programmi"
    return ""


def _scan_copies(root: Path, depth: int = 3) -> list[tuple[str, str, int]]:
    """[(percorso relativo, tipo, byte)] delle copie sotto root, fino a depth cartelle di profondità."""
    found = []

    def walk(folder: Path, level: int) -> None:
        try:
            entries = sorted(os.scandir(folder), key=lambda e: e.name)
        except OSError:
            return
        for e in entries:
            if e.name == AREA_DIR or e.name.startswith((".", "$")):
                continue
            try:
                if e.is_file(follow_symlinks=False):
                    kind = copy_kind(e.name)
                    if kind:
                        found.append((os.path.relpath(e.path, root), kind, e.stat().st_size))
                elif e.is_dir(follow_symlinks=False) and level < depth:
                    walk(Path(e.path), level + 1)
            except OSError:
                continue
    walk(root, 1)
    return found


def personal_copies() -> list[dict]:
    """Le copie personali sui dischi del computer (non quello della live).
    [{'dev', 'fstype', 'path', 'kind', 'size', 'where'}]"""
    boot = hs.boot_disk()
    area_dev = load_state().get("dev", "")
    out = []
    for d in _lsblk():
        if d.get("type") != "part" or (d.get("fstype") or "") not in COPY_FS:
            continue
        disk = d["_disk"]
        if disk.get("name") == boot:
            continue
        dev = d.get("path") or f"/dev/{d.get('name')}"
        fstype = d["fstype"]
        where = " ".join(x for x in (d.get("label") or "", " ".join(str(disk.get("model") or "").split())) if x)
        if dev == area_dev and _mounted(part_mnt()):
            hits = _scan_copies(part_mnt())
        else:
            mnt = hs.RUN / "anathema-cerca"
            mnt.mkdir(parents=True, exist_ok=True)
            rc, _o = hs.run(["mount", "-t", COPY_FS[fstype], "-o", "ro", dev, str(mnt)], timeout=30)
            if rc != 0:
                continue
            try:
                hits = _scan_copies(mnt)
            finally:
                hs.run(["umount", str(mnt)], timeout=30)
        out += [{"dev": dev, "fstype": fstype, "path": rel, "kind": kind, "size": size, "where": where}
                for rel, kind, size in hits]
    return out


def start_import(copy: dict, password: str) -> tuple[bool, str]:
    """Apre la copia nell'area: la partizione si monta in sola lettura dentro Alpine, la password
    passa allo script nell'ambiente (mai sulla riga di comando né sul disco)."""
    if running():
        return False, L("Una costruzione è già in corso.", "A build is already running.")
    if not password:
        return False, L("Scrivi la password della copia.", "Type the copy's password.")
    cm = copy_mnt()
    if _mounted(cm):
        hs.run(["umount", str(cm)], timeout=60)
    cm.mkdir(parents=True, exist_ok=True)
    if copy["dev"] == load_state().get("dev") and _mounted(part_mnt()):
        rc, _o = hs.run(["mount", "--bind", "-o", "ro", str(part_mnt()), str(cm)], timeout=30)
    else:
        rc, _o = hs.run(["mount", "-t", COPY_FS.get(copy["fstype"], copy["fstype"]), "-o", "ro", copy["dev"], str(cm)],
                        timeout=60)
    if rc != 0:
        return False, L("Non riesco ad aprire il disco con la copia.", "The disk with the copy cannot be opened.")
    return start("importa", copy["kind"], f"/copia-src/{copy['path']}", secret=password)


def start_import_url(url: str, kind: str, password: str) -> tuple[bool, str]:
    """Scarica la copia da un indirizzo (uno spazio personale su Internet) e la apre nell'area."""
    url = url.strip()
    if not re.match(r"^https?://\S+$", url):
        return False, L("L'indirizzo deve cominciare con https:// (o http://).",
                        "The address must start with https:// (or http://).")
    if kind not in ("risultato", "programmi"):
        return False, L("Scegli che tipo di copia è.", "Choose which kind of copy it is.")
    if not password:
        return False, L("Scrivi la password della copia.", "Type the copy's password.")
    return start("importa", kind, url, secret=password)


def url_kind(url: str) -> str:
    """Il tipo di copia dal nome del file nell'indirizzo, se si capisce."""
    return copy_kind(url.split("?", 1)[0].split("#", 1)[0].rstrip("/").rsplit("/", 1)[-1])


def password_file() -> Path:
    return work_dir() / "m27" / "credentials" / "password"


def copy_login() -> tuple[str, str]:
    """(utente, password) dell'utente creato nel macOS costruito, se l'area li ha: la password è quella della copia."""
    creds = work_dir() / "m27" / "credentials"
    return hs.read(str(creds / "user")).strip(), hs.read(str(password_file())).strip()


# La password proposta per entrare in macOS 27. È scritta in un progetto pubblico, la conoscono tutti: la guida lo dice.
LOGIN_BASE = "Hackmate2026!"
# Caratteri con lo stesso tasto (e lo stesso Maiusc) sulla tastiera italiana e su quella americana, che macOS 27 usa
# se non gli si mette quella italiana (macos_italian): lettere, cifre e questi.
LOGIN_SAME_KEYS = "!$%,."
# Segni che la tastiera italiana di macOS può avere su un tasto diverso da quello stampato su una tastiera da PC.
LOGIN_ODD_KEYS = "\\|<>~`{}"


def login_error(password: str) -> str:
    """Perché quella password non va bene per macOS; '' se va bene (stessa regola di anathema/accesso-macos.py)."""
    if not re.fullmatch(r"[\x20-\x7e]*", password):
        return L("Usa solo lettere senza accenti, cifre e segni comuni.", "Use only plain letters, digits and common signs.")
    if password != password.strip(" "):
        return L("Niente spazi all'inizio o alla fine.", "No spaces at the start or at the end.")
    if not 8 <= len(password) <= 64:
        return L("Servono da 8 a 64 caratteri.", "It must be 8 to 64 characters long.")
    return ""


def macos_italian() -> dict:
    """Le variabili di «scrivi» per la lingua di macOS 27, «it» o «no». Di base italiano: lingua, paese, fuso e tastiera.
    Chi sceglie l'inglese nella guida trova macOS com'esce dalla copia; chi sceglie un'altra tastiera con F2, senza
    quella italiana."""
    lang = "no" if get_lang() == "en" else "it"
    return {"HML_MACOS_LINGUA": lang, "HML_MACOS_TASTIERA": lang if hs.current_keymap() == "it" else "no"}


def login_moving_keys(password: str, italian: bool = False) -> str:
    """I caratteri che alla schermata di accesso possono stare su altri tasti rispetto a una tastiera italiana ('' se
    nessuno). italian: macOS avrà la tastiera italiana; altrimenti è l'americana."""
    if italian:
        return "".join(sorted({c for c in password if c in LOGIN_ODD_KEYS}))
    return "".join(sorted({c for c in password if not (c.isascii() and c.isalnum()) and c not in LOGIN_SAME_KEYS}))


def _login_run() -> Path:
    return hs.RUN / "macos-password"


def _login_remember(password: str) -> None:
    """La password scelta per l'ultimo disco, solo in memoria (/run): serve alla guida per dirla alla fine."""
    path = _login_run()
    try:
        path.unlink(missing_ok=True)
        if password:
            path.parent.mkdir(parents=True, exist_ok=True)
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
                f.write(password)
    except OSError as exc:
        hs.log(f"anathema password: {type(exc).__name__}")


def disk_login() -> tuple[str, str, str]:
    """(utente, password, quale) per l'ultimo disco scritto. quale: 'base' (LOGIN_BASE), 'scelta' (password vuota se la
    live è stata riavviata: resta solo nella memoria), 'copia' (quella casuale: non si è potuta cambiare) o 'incerta' (questa
    oppure quella della copia, copy_login: vanno provate)."""
    user, copy = copy_login()
    written = written_drivers().get("accesso") or "copia"
    kind = "incerta" if written.startswith("incerta") else written
    if written.endswith("base"):
        return user, LOGIN_BASE, kind
    if written.endswith("scelta"):
        return user, hs.read(str(_login_run())).strip("\n"), kind
    return user, copy, "copia"


def password_refused() -> bool:
    """La password scelta non è andata sull'ultimo disco: vale quella della copia."""
    return any(step == "usb-password" and result != "OK" for step, result, _m in progress().get("done", []))


def macos_login() -> tuple[str, ...]:
    """Ciò che non deve uscire dal computer (hmlassist lo toglie dai testi): l'utente, la password scelta per l'ultimo disco e
    quella della copia, che può valere ancora."""
    user, copy = copy_login()
    return tuple(dict.fromkeys(x for x in (user, hs.read(str(_login_run())).strip("\n"), disk_login()[1], copy) if x))


def has_programs_copy() -> bool:
    return (work_dir() / "copia" / "aot" / "list.tsv").is_file()


def log_file(phase: str) -> Path:
    return work_dir() / "logs" / f"hml-{phase}.log"


def pid_file() -> Path:
    return hs.RUN / "anathema.pid"


def running() -> bool:
    try:
        pid = int(pid_file().read_text().strip())
    except (OSError, ValueError):
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
        return stat.split(") ", 1)[1].split()[0] not in ("Z", "X")
    except (OSError, IndexError):
        return True


def live_version() -> str:
    m = re.search(r"^HML_VERSION='?([\w.-]+)", hs.read("/etc/hackmate-live/release"), re.M)
    return m.group(1) if m else ""


def start(phase: str, *args: str, licenses: bool = False, secret: str = "",
          extra: dict | None = None, ready: bool = False, password: str = "") -> tuple[bool, str]:
    """Avvia lo script nell'area: 'completa' (strumenti + costruzione), 'intel' (driver Intel nel caricatore),
    'scrivi DEV' o 'importa TIPO FILE'. extra: altre variabili per lo script.
    ready: è già tutto sulla chiavetta completa, da Apple non si scarica niente.
    password (solo «scrivi»): quella per entrare in macOS; allo script arriva da stdin, mai da argomenti o variabili."""
    if running():
        return False, L("Una costruzione è già in corso.", "A build is already running.")
    if phase in ("completa", "intel") and not licenses and not ready:
        return False, L("Senza l'accettazione delle licenze Apple la costruzione non parte.",
                        "Without accepting Apple's licenses the build does not start.")
    if phase == "scrivi" and _accanto().BLOCCO:
        acc, ex = _accanto(), extra or {}
        try:
            acc.controlla_blocco(args[0], ex.get("HML_DOVE", "intero"), int(ex.get("HML_DOVE_PARTE") or 0))
        except (acc.Errore, OSError, ValueError, IndexError) as exc:
            return False, L(f"Non scrivo niente: {exc}.", f"Nothing is written: {exc}.")
    if phase == "scrivi" and password:      # quale delle due, mai la password: serve già alle aggiunte (HML_NEL_DISCO)
        extra = dict(extra or {}, HML_ACCESSO="base" if password == LOGIN_BASE else "scelta")
    (work_dir() / "logs").mkdir(parents=True, exist_ok=True)
    try:
        sync_scripts()
        if phase == "scrivi":
            adds = (extra or {}).get("HML_NEL_DISCO", "").split()
            if ASSIST in adds:
                write_assist_conf(chroot_dir() / "hml/nel-disco" / ASSIST / "radice/usr/local/hackmate/assistenza.conf")
            if write_access((extra or {}).get("HML_ACCESSO", "")):
                extra = dict(extra, HML_NEL_DISCO=" ".join([*adds, "accesso"]))
    except OSError as exc:
        hs.log(f"anathema scripts: {exc}")
        return False, L("Non riesco a preparare lo script di costruzione.", "The build script could not be prepared.")
    env = dict(_clean_env(), ANATHEMA_REV=ANATHEMA_REV, SKIP_BOOT="1",
               LICENZE_APPLE="AGREE" if licenses else "", **(extra or {}))
    if phase == "scrivi":
        env = {**macos_italian(), **env}
        env["HML_VERSIONE"] = live_version()        # va nella scheda del disco (anathema/installato.py)
        _login_remember(password)
    if os.environ.get("HML_ATTESA_GRAFICA") in ("0", "1"):
        env["HML_ATTESA_GRAFICA"] = os.environ["HML_ATTESA_GRAFICA"]     # vale più dell'interruttore di anathema/attesa_grafica.py
    if phase in ("completa", "scrivi") and "HML_CPUS" not in env:
        # la copia resta sempre a un processore: quanti ne partono si decide sul disco, per il computer che lo usa
        env["HML_CPUS"] = cpu_default() if phase == "scrivi" else "1"
    if secret:
        env["HML_CHIAVE"] = secret
    log = open(log_file(phase), "ab")
    try:
        proc = subprocess.Popen(["chroot", str(chroot_dir()), "/bin/bash", "/hml/costruisci-in-alpine.sh",
                                 phase, *args], stdout=log, stderr=subprocess.STDOUT,
                                stdin=subprocess.PIPE if password else subprocess.DEVNULL,
                                env=env, start_new_session=True)
        if password:
            with proc.stdin as pipe:
                pipe.write(password.encode() + b"\n")
    except OSError as exc:
        hs.log(f"anathema start: {exc}")
        return False, L("Non riesco ad avviare la costruzione.", "The build could not be started.")
    finally:
        log.close()
    hs.write(pid_file(), str(proc.pid))
    save_state(phase=phase, started=time.time())
    return True, ""


def stop() -> None:
    try:
        pid = int(pid_file().read_text().strip())
        os.killpg(pid, signal.SIGTERM)
    except (OSError, ValueError, ProcessLookupError):
        pass


def progress() -> dict:
    """{'done': [(passo, esito, minuti)], 'current': passo|'', 'failed': passo|'', 'tail': [righe],
        'finished': bool, 'running': bool}"""
    res = {"done": [], "current": "", "failed": "", "tail": [], "finished": False, "running": running()}
    summary = work_dir() / "logs" / "riepilogo.txt"
    for line in hs.read(str(summary)).splitlines():
        m = re.match(r"^(\S+)\s+(OK|ERRORE \d+)\s+(\d+) min", line)
        if m:
            # disco riscritto da capo o driver Intel rifatti: l'esito di Metal e del Wi-Fi di prima non vale più
            stale = {"usb-disco": ("usb-metal", "usb-wifi"), "intel-driver": ("metal-pezzi",)}.get(m.group(1), ())
            res["done"] = [d for d in res["done"] if d[0] not in stale]
            res["failed"] = "" if res["failed"] in stale else res["failed"]
            res["done"].append((m.group(1), m.group(2), int(m.group(3))))
            if m.group(2) != "OK" and m.group(1) != "00-preflight":
                res["failed"] = m.group(1)
            elif res["failed"] == m.group(1):   # ripreso e riuscito dopo un'interruzione
                res["failed"] = ""
    phase = load_state().get("phase") or "completa"
    text = hs.read(str(log_file(phase)))
    steps = re.findall(r"^=== \[[0-9:]+\] (.+)$", text, re.M)
    if steps and res["running"]:
        res["current"] = steps[-1]
    res["tail"] = [line for line in text.splitlines() if line.strip()][-12:]
    res["finished"] = "=== " in text and any(f"] {w}" in text for w in ("fine", "fatto: disco scritto",
                                                                       "fatto: copia importata", "fatto: driver Intel"))
    return res


def disk_whole() -> dict:
    """Disco intero, dopo «scrivi»: {'state': 'ok' | 'failed' | '', 'free': byte che macOS prenderà al primo avvio}.
    'ok': servizio nel disco e spazio libero dopo la partizione (costruisci-in-alpine.sh disco_intero scrive
    m27/disco-intero.txt);
    'failed': il passo usb-disco-intero non è riuscito (macOS parte con circa 36 GB); '': niente da allargare."""
    if any(step == "usb-disco-intero" and result != "OK" for step, result, _m in progress()["done"]):
        return {"state": "failed", "free": 0}
    m = re.search(r"^libero=(\d+)$", hs.read(str(work_dir() / "m27/disco-intero.txt")), re.M)
    return {"state": "ok", "free": int(m.group(1)) * 512} if m else {"state": "", "free": 0}


def built() -> bool:
    w = work_dir() / "m27"
    return (w / "deb/pipe273.target.qcow2").is_file() and (w / "stick/stick.img").is_file()


def release_copy() -> None:
    """La partizione con la copia personale resta aperta (in sola lettura) solo mentre la copia si importa. Dopo va
    lasciata: altrimenti il suo disco risulta «in uso» e non si può scegliere per installarci macOS 27."""
    if not running() and _mounted(copy_mnt()):
        hs.run(["umount", str(copy_mnt())], timeout=60)


BOOT_FILES = (("OpenCore", ("EFI/OC/OpenCore.efi",)),
              ("Clover", ("EFI/CLOVER/CLOVERX64.efi",)),
              ("Windows", ("EFI/Microsoft/Boot/bootmgfw.efi",)),
              ("macOS 27 (Anathema)", ("anathema/xkernel",)))
LINUX_LOADERS = ("shimx64.efi", "grubx64.efi", "systemd-bootx64.efi")


def _has_file(root: Path, path: str) -> bool:
    """Come su una FAT: maiuscole e minuscole non contano."""
    here = root
    for name in path.split("/"):
        try:
            here = next(p for p in here.iterdir() if p.name.lower() == name.lower())
        except (OSError, StopIteration):
            return False
    return here.is_file()


def esp_boots(part: str) -> list[str] | None:
    """Che cosa si avvia da una partizione EFI, guardandola in sola lettura: ["OpenCore", "Windows", ...]. None se non
    si riesce a guardare."""
    mnt = hs.RUN / "anathema-guarda" / Path(part).name
    try:
        mnt.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    if _mounted(mnt):
        hs.run(["umount", str(mnt)], timeout=30)
    rc, _out = hs.run(["mount", "-t", "vfat", "-o", "ro", part, str(mnt)], timeout=30)
    if rc != 0:
        return None
    try:
        found = [name for name, files in BOOT_FILES if any(_has_file(mnt, f) for f in files)]
        efi = next((p for p in mnt.iterdir() if p.name.lower() == "efi" and p.is_dir()), None)
        for folder in sorted(efi.iterdir()) if efi else []:
            if folder.is_dir() and folder.name.lower() != "boot" and any(_has_file(folder, f) for f in LINUX_LOADERS):
                found.append(f"Linux ({folder.name})")
        return found
    except OSError:
        return None
    finally:
        hs.run(["umount", str(mnt)], timeout=30)


def opencore_disks() -> list[str]:
    """I dischi (chiavette comprese, mai quello della live) con una EFI di OpenCore o Clover: il PC potrebbe avviare quella
    al posto di Anathema. Sola lettura."""
    with _ESP_LOCK:     # le stesse cartelle di esp_boots() che usa install_targets()
        return _opencore_disks()


def _opencore_disks() -> list[str]:
    boot, out = hs.boot_disk(), []
    for p in _lsblk():
        if p.get("type") != "part" or (p.get("fstype") or "") != "vfat" or p["_disk"].get("name") == boot \
                or p.get("mountpoint"):
            continue
        if {"OpenCore", "Clover"} & set(esp_boots(p.get("path") or f"/dev/{p.get('name')}") or []):
            d = p["_disk"]
            name = f"{d.get('path') or '/dev/' + str(d.get('name'))} ({' '.join(str(d.get('model') or '').split())})"
            out += [name] if name not in out else []
    return out


# Firme che dicono «questo disco fa parte di un RAID»: cancellarne uno rompe tutto il RAID (e i dati sugli altri dischi)
RAID_MEMBERS = {"isw_raid_member": "Intel RST", "ddf_raid_member": "RAID (DDF)", "linux_raid_member": "RAID di Linux",
                "promise_fasttrack_raid_member": "RAID Promise", "nvidia_raid_member": "RAID NVIDIA",
                "adaptec_raid_member": "RAID Adaptec", "jmicron_raid_member": "RAID JMicron",
                "hpt45x_raid_member": "RAID HighPoint", "hpt37x_raid_member": "RAID HighPoint",
                "silicon_medley_raid_member": "RAID Silicon Image", "via_raid_member": "RAID VIA",
                "lsi_mega_raid_member": "RAID LSI"}
# File system che si incontrano sui dischi ma che FS_NAMES non nomina (solo per descrivere che cosa c'è sopra)
OTHER_FS = {"vfat": "FAT32", "apfs": "APFS (macOS)", "hfsplus": "HFS+ (Mac)", "hfs": "HFS (Mac)",
            "swap": "swap di Linux", "lvm2_member": "LVM (Linux)", "crypto_luks": "cifrato LUKS (Linux)",
            "iso9660": "immagine di un CD/DVD", "udf": "UDF", "refs": "ReFS (Windows)", "zfs_member": "ZFS",
            "f2fs": "Linux F2FS", "jfs": "Linux JFS", "reiserfs": "Linux ReiserFS"}
# I nostri montaggi di un momento, sempre in sola lettura (guardare dentro una EFI, misurare lo spazio libero, cercare
# le copie): se uno è rimasto aperto lo si può chiudere senza chiedere niente a nessuno
OWN_LOOKS = ("anathema-guarda", "anathema-esp", "anathema-probe", "anathema-cerca")


def fs_name(fs: str) -> str:
    return FS_NAMES.get(fs) or OTHER_FS.get(fs) or (fs.upper() if fs else L("senza file system", "no file system"))


def _own_look(mountpoint: str) -> bool:
    return any(mountpoint.startswith(str(hs.RUN / name) + "/") or mountpoint == str(hs.RUN / name)
               for name in OWN_LOOKS)


def _skip_disk(d: dict) -> bool:
    """Non sono dischi su cui si installa: loop, CD, memorie del sistema, le parti di servizio di una eMMC
    (mmcblk0boot0, mmcblk0rpmb), i lettori di schede senza scheda (misura 0)."""
    name = d.get("name") or ""
    return d.get("type") != "disk" or name.startswith(("loop", "ram", "zram", "sr", "fd", "nbd")) \
        or bool(re.match(r"^mmcblk\d+(boot\d+|rpmb)$", name)) or not int(d.get("size") or 0)


def install_targets() -> list[dict]:
    """Tutti i dischi del computer, per scegliere dove installare macOS 27 (il disco costruito più il caricatore di
    Anathema): chiavette e dischi USB, ma anche SSD e dischi interni, vuoti, appena formattati o con partizioni (si
    cancellano), anche con Windows o macOS. Ogni disco c'è sempre: quelli che non si possono usare hanno 'ok' falso e il
    motivo in 'why' (il disco da cui gira la live, quello con l'area di lavoro, uno troppo piccolo, un pezzo di RAID).
    [{'dev', 'name', 'model', 'size', 'usb', 'kind', 'contents', 'windows', 'macos', 'empty', 'boots', 'unknown',
      'open', 'ok', 'why', 'side_only'}]
    'side_only': non si può cancellare (c'è l'area di lavoro), ma macOS 27 può andare accanto (install_places);
    'kind': "usb", "nvme", "mmc" (scheda SD o eMMC) o "sata" (gli altri dischi interni);
    'boots': che cosa si avvia da quel disco (esp_boots: OpenCore, Windows... e macOS se c'è un volume APFS o HFS+);
    'unknown': c'è una partizione EFI che non si è riusciti a guardare; 'empty': nessuna partizione e nessun file system;
    'open': le partizioni aperte (punti di montaggio, «[SWAP]») che vanno chiuse prima di scrivere: la guida chiede e le
    chiude con release_disk(), non sono un motivo per non mostrare il disco. Non si scrive niente."""
    release_copy()
    with _ESP_LOCK:     # cpu_disks() e cpu_damaged() montano le EFI un momento: non si scambiano per partizioni aperte
        return _only_locked(_install_targets())


def _install_targets() -> list[dict]:
    boot = hs.boot_disk()
    area_dev = load_state().get("dev", "")
    flat = _lsblk()
    out = []
    for d in flat:
        name = d.get("name") or ""
        if _skip_disk(d):
            continue
        below = [p for p in flat if p.get("_disk") is d and p is not d]     # partizioni, e quello che c'è dentro
        parts = [p for p in below if p.get("type") == "part"]
        tran = (d.get("tran") or "").lower()
        kind = "usb" if tran == "usb" else "nvme" if tran == "nvme" or name.startswith("nvme") else \
            "mmc" if tran == "mmc" or name.startswith("mmcblk") else "sata"
        size = int(d.get("size") or 0)
        disk_fs = (d.get("fstype") or "").lower()
        items, windows, macos, boots, unknown, opened = [], False, False, [], False, []
        if disk_fs and not parts and disk_fs not in RAID_MEMBERS:
            # file system sul disco intero, senza tabella delle partizioni (come lo lasciano certi programmi)
            items.append(" ".join(x for x in (fs_name(disk_fs), d.get("label") or "", hs.human_size(size),
                                              L("(senza partizioni)", "(no partitions)")) if x))
        for p in [d, *below]:
            mp = p.get("mountpoint") or ""
            if mp and _own_look(mp):
                hs.run(["umount", mp], timeout=30)     # nostro, in sola lettura, rimasto aperto: si chiude e basta
            elif mp:
                opened.append(mp)
        for p in parts:
            fs = (p.get("fstype") or "").lower()
            windows = windows or fs in ("ntfs", "bitlocker")   # un disco dati cifrato è comunque di Windows
            macos = macos or fs in ("apfs", "hfsplus") or (p.get("parttype") or "").lower() == GPT_APFS
            inside = []
            if fs == "vfat" and not p.get("mountpoint"):
                seen = esp_boots(p.get("path") or f"/dev/{p.get('name')}")
                unknown = unknown or seen is None
                inside = seen or []
            elif fs in ("apfs", "hfsplus") or (not fs and (p.get("parttype") or "").lower() == GPT_APFS):
                inside = ["macOS"]
            boots += [b for b in inside if b not in boots]
            items.append(" ".join(x for x in (fs_name(fs) if fs or (p.get("parttype") or "").lower() != GPT_APFS
                                              else OTHER_FS["apfs"], p.get("label") or "",
                                              hs.human_size(int(p.get("size") or 0)),
                                              "(" + ", ".join(inside) + ")" if inside and fs == "vfat" else "") if x))
        empty = not parts and not disk_fs
        raid = RAID_MEMBERS.get(disk_fs) or next((RAID_MEMBERS[f] for f in ((p.get("fstype") or "").lower()
                                                                            for p in parts) if f in RAID_MEMBERS), "")
        if raid:
            items.insert(0, L(f"pezzo di un RAID ({raid})", f"part of a RAID ({raid})"))
        why = ""
        if name == boot:
            why = L("è la chiavetta di HackMate-Live, da cui è partito il computer",
                    "it is the HackMate-Live stick the computer started from")
        elif area_dev and any((p.get("path") or f"/dev/{p.get('name')}") == area_dev for p in [d, *below]):
            why = L("qui c'è l'area di lavoro, da cui si copia macOS 27: per installare su questo disco metti l'area su "
                    "un altro disco (per esempio uno USB)",
                    "the work area is here, macOS 27 is copied from it: to install on this disk put the area on "
                    "another disk (a USB one, for example)")
        elif size < TARGET_BYTES:
            why = L(f"troppo piccolo: {hs.human_size(size)}, ne servono almeno {hs.human_size(TARGET_BYTES)}",
                    f"too small: {hs.human_size(size)}, at least {hs.human_size(TARGET_BYTES)} needed")
        elif raid:
            why = L(f"fa parte di un RAID ({raid}): cancellandolo si rompe tutto il RAID, anche sugli altri dischi. Se "
                    "il RAID non ti serve più, toglilo dal BIOS (Intel RST) o da Windows, poi riprova; se il computer "
                    "ha il disco in modalità RAID, nel BIOS metti SATA/NVMe in modalità AHCI",
                    f"it is part of a RAID ({raid}): erasing it breaks the whole RAID, on the other disks too. If you "
                    "no longer need the RAID, remove it in the BIOS (Intel RST) or in Windows and try again; if the "
                    "computer has the disks in RAID mode, set SATA/NVMe to AHCI mode in the BIOS")
        # con l'area di lavoro il disco non si cancella, ma macOS 27 può andare accanto, nello spazio libero o in un'altra
        # partizione (install_places non offre mai quella dell'area né quelle aperte)
        has_area = bool(area_dev) and any((p.get("path") or f"/dev/{p.get('name')}") == area_dev for p in [d, *below])
        side_only = bool(why) and size >= TARGET_BYTES and has_area and name != boot     # mai la chiavetta della live
        out.append({"dev": d.get("path") or f"/dev/{name}", "name": name,
                    "model": " ".join(str(d.get("model") or "").split()), "size": size, "usb": kind == "usb",
                    "kind": kind, "contents": items, "windows": windows or "Windows" in boots, "macos": macos,
                    "empty": empty, "boots": boots, "unknown": unknown, "open": opened, "ok": not why, "why": why,
                    "side_only": side_only})
    # prima quelli che si possono usare, poi gli altri; nell'ordine di lsblk
    return [d for d in out if d["ok"]] + [d for d in out if not d["ok"]]


def release_disk(disk: dict) -> tuple[bool, str]:
    """Chiude le partizioni aperte di un disco scelto per installarci macOS 27 (dopo una conferma nella guida): smonta
    ogni punto di montaggio e spegne la swap. Non scrive niente sul disco. (True, "") se alla fine non resta niente di
    aperto, altrimenti (False, che cosa non si chiude)."""
    with _ESP_LOCK:
        flat = _lsblk()
        top = next((d for d in flat if d.get("type") == "disk" and d.get("name") == disk.get("name")), None)
        if top is None:
            return False, L(f"{disk.get('dev')} non c'è più.", f"{disk.get('dev')} is gone.")
        if top.get("name") == hs.boot_disk():
            return False, L("È la chiavetta di HackMate-Live.", "It is the HackMate-Live stick.")
        area = load_state().get("dev", "")
        below = [p for p in flat if p.get("_disk") is top]
        # prima quelli più in fondo (un volume dentro una partizione), poi le partizioni
        for p in sorted(below, key=lambda p: (p.get("type") == "part", p.get("type") == "disk")):
            mp = p.get("mountpoint") or ""
            dev = p.get("path") or f"/dev/{p.get('name')}"
            if not mp:
                continue
            if dev == area:
                return False, L("Su questo disco c'è l'area di lavoro.", "The work area is on this disk.")
            if mp == "[SWAP]":
                rc, outp = hs.run(["swapoff", dev], timeout=60)
            else:
                rc, outp = hs.run(["umount", mp], timeout=60)
            if rc != 0:
                hs.log(f"anathema chiudi {dev} ({mp}): {outp.strip()}")
        left = [p.get("mountpoint") for p in _lsblk() if p.get("mountpoint")
                and (p.get("_disk") or {}).get("name") == top.get("name")]
    if left:
        return False, L(f"Non riesco a chiudere {', '.join(left)}: qualche programma la sta usando. Chiudilo (o riavvia "
                        "la live) e riprova.",
                        f"I cannot close {', '.join(left)}: some program is using it. Close it (or restart the live) "
                        "and try again.")
    return True, ""


# --------------------------------------------------------------------------
# macOS 27 accanto agli altri sistemi: nello spazio libero di un disco GPT o in una sua partizione (anathema/accanto.py)
def _accanto():
    """Il modulo anathema/accanto.py, lo stesso che usa lo script nella fase «scrivi»."""
    import importlib.util
    mod = sys.modules.get("hml_accanto")
    if mod is None:
        spec = importlib.util.spec_from_file_location("hml_accanto", Path(__file__).resolve().parent / "anathema/accanto.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sys.modules["hml_accanto"] = mod
    return mod


CONTAINER_BYTES = 8_861_686 * 4096   # il contenitore APFS del disco costruito (passo 82 di Anathema: 8861686 blocchi)
ESP_NEED = 56 * 2**20                # libero in una EFI che c'è già per il caricatore, se non si riesce a misurarlo (43 MB misurati)
ESP_NEW = 300 * 2**20                # una EFI nuova (accanto.ESP_NUOVA_MIB)
ROOMY = 60 * 10**9                   # sotto questa misura macOS parte, ma resta poco posto per i programmi


def _part_number(name: str) -> int:
    try:
        return int((hs.SYS / "class/block" / name / "partition").read_text().strip())
    except (OSError, ValueError):
        return 0


def _esp_need() -> int:
    """Byte che servono nella EFI: il caricatore pronto (stick.img) più lo stesso margine dello script (accanto.esp_serve)."""
    try:
        return _accanto().fat_usati(str(work_dir() / "m27/stick/stick.img")) + 8 * 2**20
    except (OSError, ValueError, struct.error):
        return ESP_NEED


def _esp_room(part: str) -> tuple[int | None, str | None]:
    """(byte liberi, boot-uuid del caricatore di Anathema che c'è già o None) di una partizione EFI, guardandola in sola
    lettura. (None, None) se non si riesce a guardare."""
    mnt = hs.RUN / "anathema-guarda" / Path(part).name
    try:
        mnt.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None, None
    if _mounted(mnt):
        hs.run(["umount", str(mnt)], timeout=30)
    rc, _out = hs.run(["mount", "-t", "vfat", "-o", "ro", part, str(mnt)], timeout=30)
    if rc != 0:
        return None, None
    try:
        free = _free_bytes(mnt)
        folder = next((p for p in mnt.iterdir() if p.name.lower() == "anathema" and p.is_dir()), None)
        if folder is None:
            return free, None
        args = next((p for p in folder.iterdir() if p.name.lower() == "xargs.txt"), None)
        m = re.search(r"boot-uuid=([0-9A-Fa-f-]{36})", args.read_text(errors="replace")) if args else None
        return free, (m.group(1).lower() if m else "")
    except OSError:
        return None, None
    finally:
        hs.run(["umount", str(mnt)], timeout=30)


def install_places(d: dict) -> dict:
    """Dove si può mettere macOS 27 sul disco d (uno di install_targets): oltre a «tutto il disco», lo spazio libero e le
    partizioni che si possono cancellare, lasciando le altre come sono. Sola lettura.
    {'gpt': bool, 'why': perché solo tutto il disco, 'table': impronta della tabella (la ricontrolla lo script),
     'esp': {'n', 'dev', 'free'} (la EFI che c'è già e basta per il caricatore) o None, 'esp_why',
     'free': [{'start', 'end', 'size', 'ok', 'why'}], 'parts': [{'n', 'dev', 'size', 'what', 'label', 'ok', 'why'}],
     'need_free': byte minimi di spazio libero, 'need_part': di una partizione, 'keep': [testi delle partizioni che restano],
     'bitlocker': bool, 'raid': bool}"""
    acc = _accanto()
    out = {"gpt": False, "why": "", "table": "", "esp": None, "esp_why": "", "free": [], "parts": [], "need_free": 0,
           "need_part": 0, "keep": [], "bitlocker": False, "raid": False}
    try:
        tab = acc.leggi_tabella(d["dev"], _sector(d))
    except OSError as exc:
        hs.log(f"anathema accanto {d['dev']}: {exc}")
        out["why"] = L("non riesco a leggere la tabella delle partizioni", "the partition table cannot be read")
        return out
    if tab["tipo"] == "mbr":
        out["why"] = L("il disco ha una tabella MBR (avvio BIOS «Legacy»): macOS 27 parte solo da un disco GPT. Si può "
                       "solo cancellare tutto il disco, oppure convertirlo a GPT da Windows (mbr2gpt) e poi riprovare",
                       "the disk has an MBR table (BIOS «Legacy» boot): macOS 27 starts only from a GPT disk. The whole "
                       "disk can only be erased, or converted to GPT from Windows (mbr2gpt) before trying again")
        return out
    if tab["tipo"] != "gpt" or not tab["parti"]:
        out["why"] = L("il disco è vuoto: macOS 27 prende tutto il disco", "the disk is empty: macOS 27 takes the whole disk")
        return out
    out["gpt"], out["table"] = True, acc.impronta(tab)
    sector = tab["settore"]
    lock, no_lock = None, ""
    if acc.BLOCCO:                           # solo la partizione indicata prima (accanto.controlla_blocco)
        try:
            lock = acc.leggi_blocco()
            acc.controlla_blocco(d["dev"], "partizione", lock["n"] if lock else 0)
        except (acc.Errore, OSError) as exc:
            lock, no_lock = None, str(exc)
    names = {}
    for p in _lsblk():
        if p.get("type") == "part" and p.get("_disk", {}).get("name") == d["name"]:
            names[_part_number(p.get("name") or "")] = p
    area_dev, boot = load_state().get("dev", ""), hs.boot_disk()
    target_uuid = hs.read(str(work_dir() / "m27/target_uuid")).strip().lower()
    reasons = []
    for p in tab["parti"]:
        if p["tipo"] != acc.GPT_EFI:
            continue
        info = names.get(p["n"], {})
        dev = info.get("path") or (f"/dev/{info['name']}" if info.get("name") else "")
        free, other = _esp_room(dev) if dev and not info.get("mountpoint") else (None, None)
        if free is None:
            reasons.append(L(f"la partizione EFI {p['n']} non si riesce a guardare", f"EFI partition {p['n']} cannot be read"))
        elif other is not None and (not other or other != target_uuid):
            reasons.append(L(f"nella partizione EFI {p['n']} c'è già il caricatore di un altro macOS 27",
                             f"EFI partition {p['n']} already holds another macOS 27's loader"))
        elif other is None and free < _esp_need():
            reasons.append(L(f"la partizione EFI {p['n']} ha solo {hs.human_size(free)} liberi (ne servono "
                             f"{hs.human_size(_esp_need())})", f"EFI partition {p['n']} has only {hs.human_size(free)} free "
                             f"({hs.human_size(_esp_need())} needed)"))
        else:
            out["esp"] = {"n": p["n"], "dev": dev, "free": free}
            break
    if out["esp"]:
        out["esp_why"] = L(f"il caricatore di Anathema va nella partizione EFI che c'è già ({out['esp']['dev']}), in una "
                           "cartella sua (\\anathema\\): quello che c'è, per esempio \\EFI\\Microsoft, non si tocca",
                           f"Anathema's loader goes into the existing EFI partition ({out['esp']['dev']}), in its own "
                           "folder (\\anathema\\): what is there, for example \\EFI\\Microsoft, is not touched")
    else:
        out["esp_why"] = ("; ".join(reasons) or L("sul disco non c'è una partizione EFI", "the disk has no EFI partition")) + \
            L(f": se ne crea una nuova da {hs.human_size(ESP_NEW)} nello spazio scelto",
              f": a new {hs.human_size(ESP_NEW)} one is made in the chosen space")
    need = CONTAINER_BYTES + (0 if out["esp"] else ESP_NEW) + 2 * 2**20
    out["need_free"] = out["need_part"] = need
    for a, b in acc.spazi_liberi(tab):
        size = (b - a + 1) * sector
        if size < 2**30:
            continue                         # i buchi di pochi MiB fra una partizione e l'altra non si mostrano
        why = "" if size >= need else L(f"troppo piccolo (servono {hs.human_size(need)})",
                                          f"too small ({hs.human_size(need)} needed)")
        if acc.BLOCCO:
            why = _lock_text(lock, no_lock)
        out["free"].append({"start": a, "end": b, "size": size, "ok": not why, "why": why})
    for p in tab["parti"]:
        info = names.get(p["n"], {})
        dev = info.get("path") or (f"/dev/{info['name']}" if info.get("name") else f"{d['dev']} n.{p['n']}")
        fs = (info.get("fstype") or "").lower()
        out["bitlocker"] = out["bitlocker"] or fs == "bitlocker"
        out["raid"] = out["raid"] or fs.endswith("_raid_member") or p["tipo"] == "a19d880f-05fc-4d3b-a006-743f0f84911e"
        size = (p["fine"] - p["inizio"] + 1) * sector
        what = FS_NAMES.get(fs) or acc.TIPI.get(p["tipo"]) or (fs.upper() if fs else L("sconosciuta", "unknown"))
        label = info.get("label") or p["nome"] or ""
        why = ""
        if p["tipo"] == acc.GPT_EFI:
            why = L("è la partizione di avvio (EFI): serve agli altri sistemi", "it is the boot (EFI) partition: other systems need it")
        elif d["name"] == boot:
            why = L("è il disco di HackMate-Live", "it is HackMate-Live's disk")
        elif area_dev and dev == area_dev:
            why = L("c'è l'area di lavoro, da cui si copia macOS 27", "the work area is there, macOS 27 is copied from it")
        elif info.get("mountpoint"):
            why = L(f"è aperta ({info['mountpoint']})", f"it is open ({info['mountpoint']})")
        elif fs.endswith("_raid_member") or fs in ("lvm2_member", "zfs_member"):
            why = L("fa parte di un RAID o di un volume di più dischi", "it is part of a RAID or multi-disk volume")
        elif size < need:
            why = L(f"troppo piccola (servono {hs.human_size(need)})", f"too small ({hs.human_size(need)} needed)")
        elif acc.BLOCCO and (not lock or p["n"] != lock["n"] or p["guid"] != lock["partuuid"]):
            why = _lock_text(lock, no_lock)
        out["parts"].append({"n": p["n"], "dev": dev, "size": size, "what": what, "label": label, "ok": not why, "why": why,
                             "start": p["inizio"], "end": p["fine"]})
    return out


def _lock_text(lock: dict | None, why: str = "") -> str:
    if lock:
        return L(f"BLOCCATO: si può usare solo la partizione {lock['n']} «{lock.get('etichetta', '')}», le altre non si toccano",
                 f"LOCKED: only partition {lock['n']} «{lock.get('etichetta', '')}» can be used, the others are not touched")
    return L(f"BLOCCATO: {why or 'nessuna partizione è stata indicata'}", f"LOCKED: {why or 'no partition was chosen'}")


def _only_locked(disks: list[dict]) -> list[dict]:
    """Con il blocco (accanto.BLOCCO) nessun disco si può cancellare tutto; quello bloccato si può usare solo «accanto»
    (side_only), nella partizione indicata: tutto il resto lo toglie install_places. Senza blocco non si sceglie niente."""
    acc = _accanto()
    if not acc.BLOCCO:
        return disks
    for d in disks:
        try:
            lock = acc.leggi_blocco()
            acc.controlla_blocco(d["dev"], "partizione", lock["n"] if lock else 0)
            usable = d["ok"] or d["side_only"]
            d.update(ok=False, side_only=usable, why=_lock_text(lock) if usable else d["why"])
        except (acc.Errore, OSError) as exc:
            d.update(ok=False, side_only=False, why=d["why"] or _lock_text(None, str(exc)))
    return [d for d in disks if d["side_only"]] + [d for d in disks if not d["side_only"]]


def _sector(d: dict) -> int:
    try:
        return int((hs.SYS / "block" / d["name"] / "queue/logical_block_size").read_text().strip())
    except (OSError, ValueError, KeyError):
        return 512


def place_text(part: dict) -> str:
    """Una partizione in una riga: «/dev/sda3  NTFS (Windows) «Windows» 200 GB»."""
    return "  ".join(x for x in (part["dev"], part["what"], f"«{part['label']}»" if part["label"] else "",
                                 hs.human_size(part["size"])) if x)


def place_extra(d: dict, places: dict, choice: dict) -> dict:
    """Le variabili per lo script (fase «scrivi») per una scelta della guida: {'kind': 'libero', 'start', 'end'} o
    {'kind': 'partizione', 'n'}. Con l'impronta della tabella: lo script non scrive niente se nel frattempo è cambiata."""
    extra = dict(disk_identity(d), HML_DOVE=choice["kind"], HML_DOVE_TABELLA=places["table"])
    if choice["kind"] == "libero":
        extra.update(HML_DOVE_INIZIO=str(choice["start"]), HML_DOVE_FINE=str(choice["end"]))
    else:
        extra["HML_DOVE_PARTE"] = str(choice["n"])
    if choice.get("first"):
        extra["HML_AVVIO_PRIMO"] = "1"
    return extra


def side_written() -> dict:
    """Dopo «scrivi» accanto agli altri sistemi: le righe di m27/accanto.txt (dove, tabella, apfs, esp...), {} se il disco
    è stato scritto tutto."""
    if load_state().get("phase") != "scrivi":
        return {}
    return _pairs(work_dir() / "m27/accanto.txt")


# --------------------------------------------------------------------------
# Driver grafici Intel di Tahoe nel caricatore (sperimentale: provati solo nel simulatore)
def intel_plan() -> dict:
    """I driver Intel adatti a questo computer, {} se non ce ne sono (o se la live non li ha).
    Quello di hwprobe.igpu.tahoe_driver() più quello che va messo da solo insieme ai driver, letto dal computer:
    'network': HML_RETE della scheda Ethernet che Anathema sa guidare ("1" Intel, "re" Realtek, "alc" Killer/Atheros)
    o "", 'network_id': 'vvvv:dddd' della scheda; 'audio': il driver audio ("ioaudiohda" se c'è un codec analogico
    sul controller del chipset) o "", 'audio_codec': il nome del codec; 'wifi': la scheda Wi-Fi Intel trovata (il suo
    ID PCI) o "", 'wifi_driver': chi la guida, "anathema" (il driver Wi-Fi di Anathema: 9260, 9560 come nei NUC8, AX200,
    AX201, AX210, AX211...), "itlwm" (7260-8265) o "". Con una Wi-Fi di Anathema e una Ethernet Intel (o nessuna)
    'network' è "anawifi" (M27_NET=1 e M27_WIFI=intel: anche la rete Intel); con una Wi-Fi per itlwm è "wifi", che
    comprende anche la rete Intel (M27_NET=1) e gli adattatori Ethernet USB; con una Realtek o Killer vince quella. Anche
    un portatile senza Ethernet guidabile e senza Wi-Fi di Anathema ha "wifi", per gli adattatori USB (itlwm, senza la
    sua scheda, non fa niente).
    'opengl': se questa live sa aggiungere l'OpenGL accelerato (il driver OpenGL dell'acceleratore
    AppleIntelKBLGraphics, lo stesso per tutte le varianti: Skylake e Kaby Lake come KBL, Coffee Lake).
    'metal' diventa "no" se il processore non ha AVX2 (lo vuole il compilatore degli shader di Tahoe).
    Senza grafica Intel (spenta nel BIOS o processore che non l'ha), o con una accesa che i driver di Tahoe non
    conoscono, vedi plan_without_intel()."""
    if not (script_dir() / "intel" / "chiavetta-intel.sh").is_file():
        return {}
    from hwprobe import igpu
    doc = igpu.collect("/", "/dev/mem")
    if not doc:
        return plan_without_intel()
    plan = igpu.tahoe_driver(doc["gpu"]["device"], igpu.is_laptop(), doc.get("hdmi_outputs") or "BCD",
                             doc.get("stolen_mb"))
    if not plan:
        return plan_without_intel(doc["gpu"]["device"])
    if not _avx2():
        plan["metal"] = "no"
    net, sound, wifi, wifi_ana = igpu.ethernet_anathema(), _audio_plan(), igpu.wifi_itlwm(), igpu.wifi_anathema()
    rete = net.get("rete", "")
    if wifi_ana and rete in ("", "1"):
        rete = "anawifi"       # la Wi-Fi con il driver di Anathema, e la Ethernet Intel se c'è
    elif (wifi and rete in ("", "1")) or (not rete and plan.get("laptop")):
        rete = "wifi"          # anche su un portatile senza Ethernet: almeno gli adattatori Ethernet USB
    return dict(plan, network=rete, network_id=net.get("id", ""), wifi=wifi_ana or wifi,
                wifi_driver="anathema" if wifi_ana else "itlwm" if wifi else "",
                audio=sound.get("driver", ""), audio_codec=sound.get("codec", ""),
                opengl=(script_dir() / "intel" / "opengl-intel.sh").is_file())


# Le famiglie (prime due cifre dell'ID PCI) in cui i driver Intel dei caricatori con rete e audio conoscono almeno una
# scheda: AppleIntelKBLGraphics Kaby Lake (59xx), Coffee e Comet Lake (3e92, 9bc8...) e 87C0, HMLGraficaIntel alcune
# Skylake (19xx). tools/ricerca-igpu/RISULTATI.md, «La UHD 620 dei NUC8». Per prudenza si esclude tutta la famiglia: non
# ogni ID è nelle loro liste, e che cosa succede con quelli senza una variante in tahoe_driver() non è mai stato provato.
TAHOE_FAMILIES = ("19", "59", "3e", "87", "9b")


def plan_without_intel(device: str = "") -> dict:
    """Un PC fisso senza grafica Intel (per esempio con una Radeon e quella del processore spenta nel BIOS): solo la rete
    e l'audio, 'without_intel': True. {} se non c'è niente da aggiungere, e sui portatili.
    device: l'ID di una grafica Intel accesa ma senza driver ('intel_gpu'). Se i driver dei caricatori pronti si
    potrebbero attaccare proprio a quella (TAHOE_FAMILIES: con la piattaforma sbagliata lo schermo può restare nero), 'clash':
    True e niente caricatore: resta quello di base, senza rete né audio.

    Il caricatore di base non ha né rete né audio. Quelli della chiavetta completa che li hanno contengono anche i driver
    Intel di Tahoe, che senza una scheda Intel non partono: si usa uno di quelli, sempre senza Metal e senza OpenGL.
    Si sceglie quello che c'è nella chiavetta completa: con una Realtek skl|59120000|CD, altrimenti cfl."""
    from hwprobe import igpu
    if igpu.is_laptop():
        return {}
    device = device.lower().removeprefix("0x")
    if device.startswith(TAHOE_FAMILIES):
        return {"model": "", "platform": "", "hdmi": "no", "memory": "", "needs_mb": None, "stolen_mb": None, "name": "",
                "laptop": False, "simulated": False, "metal": "no", "opengl": False, "without_intel": True, "clash": True,
                "intel_gpu": device, "network": "", "network_id": "", "wifi": "", "wifi_driver": "", "audio": "",
                "audio_codec": ""}
    net, sound, wifi = igpu.ethernet_anathema(), _audio_plan(), igpu.wifi_anathema()
    rete = net.get("rete", "")
    if wifi and rete in ("", "1"):
        rete = "anawifi"
    elif not wifi and not rete and not sound:
        return {}
    model, platform, hdmi = ("skl", "59120000", "CD") if rete == "re" else ("cfl", "", "no")
    return {"model": model, "platform": platform, "hdmi": hdmi, "memory": "", "needs_mb": None, "stolen_mb": None,
            "name": "", "laptop": False, "simulated": True, "metal": "no", "opengl": False, "without_intel": True,
            "clash": False, "intel_gpu": device,
            # senza una scheda di rete guidabile: il caricatore con la rete Intel, l'unico che ha l'audio
            "network": rete or "1", "network_id": net.get("id", ""), "wifi": wifi if rete == "anawifi" else "",
            "wifi_driver": "anathema" if rete == "anawifi" else "",
            "audio": sound.get("driver", ""), "audio_codec": sound.get("codec", "")}


def loader_for_other_pc(plan: dict, on: dict) -> bool:
    """Il caricatore preparato (intel_state) è di un altro computer? La chiavetta si usa su più PC e quello scelto per
    ultimo resta. Si confronta tutto quello che intel_plan() legge dal computer: modello, piattaforma, uscite HDMI,
    memoria, rete, audio, Metal, OpenGL, portatile e se il PC è senza grafica Intel (senza_intel). Quello che manca in
    intel.txt (caricatori fatti prima) non si confronta. Le scelte che la guida offre sullo stesso PC vanno bene: senza
    Metal, senza OpenGL, senza rete, senza audio, senza i driver da portatile."""
    if not on:
        return False
    if not plan or plan.get("clash"):
        return True             # qui nessun caricatore con i driver Intel va bene
    if "senza_intel" in on and (on["senza_intel"] == "1") != bool(plan.get("without_intel")):
        return True
    card = {"modello": plan.get("model", ""), "piattaforma": plan.get("platform", ""),
            "hdmi": plan.get("hdmi") or "no", "memoria": plan.get("memory", "")}
    if any(k in on and (on[k] or ("no" if k == "hdmi" else "")) != v for k, v in card.items()):
        return True
    return (on.get("metal") == "1" and plan.get("metal", "no") == "no"
            or on.get("opengl") == "1" and not plan.get("opengl")
            or on.get("portatile") == "1" and not plan.get("laptop")
            or on.get("rete", "0") not in ("", "0", plan.get("network") or "0")
            or on.get("audio", "") not in ("", plan.get("audio", "")))


def _audio_plan() -> dict:
    from hwprobe import audio
    return audio.m27_audio("/")


def _avx2() -> bool:
    return bool(re.search(r"^flags\s*:.*\bavx2\b", hs.read("/proc/cpuinfo"), re.M))


def _intel_file() -> Path:
    return work_dir() / "m27" / "intel.txt"


def intel_state() -> dict:
    """Che cosa c'è nel caricatore: {} senza driver Intel, altrimenti {'modello', 'piattaforma', 'hdmi', 'rete',
    'memoria', 'metal', 'audio', 'opengl', 'portatile', 'senza_intel'} (gli ultimi quattro mancano nei caricatori fatti
    prima; senza_intel=1: scelto con plan_without_intel; 'rete': 0, 1, re, alc, wifi o anawifi; portatile=1: i driver da
    portatile, M27_LAPTOP=1). metal=1 e opengl=1: i pezzi Metal e l'OpenGL accelerato sono pronti e vanno sui dischi
    installati da ora in poi."""
    return _pairs(_intel_file())


def written_drivers() -> dict:
    """Che cosa «scrivi» ha messo sull'ultimo disco finito: 'disco' e le chiavi di intel_state(), che mancano se il
    caricatore era quello di base. opengl=1 solo se copiato davvero. {} se non si sa."""
    return _pairs(work_dir() / "m27" / "scritto.txt")


def _pairs(path: Path) -> dict:
    pairs = (line.partition("=") for line in hs.read(str(path)).splitlines() if "=" in line)
    return {k.strip(): v.strip() for k, _sep, v in pairs}


def intel_memory_text(plan: dict) -> str:
    """Perché con questa memoria riservata i driver Intel non si aggiungono."""
    has, need = plan.get("stolen_mb"), plan["needs_mb"]
    alone = bool(plan.get("network") or plan.get("audio"))       # anche questi caricatori contengono i driver Intel
    return L(f"Il BIOS riserva alla grafica {has} MB e a questi driver ne servono almeno {need}: macOS si fermerebbe "
             "all'avvio. " + ("La rete e l'audio da soli non si possono mettere: i caricatori che li hanno contengono gli "
                              "stessi driver Intel. " if alone else "") +
             "Alza ad almeno 64 MB la voce DVMT Pre-Allocated del BIOS, se c'è, e riprova.",
             f"The BIOS reserves {has} MB for the graphics and these drivers need at least {need}: macOS would stop at "
             "startup. " + ("Networking and sound cannot be added alone: the loaders that have them contain the same Intel "
                            "drivers. " if alone else "") +
             "Raise the BIOS entry DVMT Pre-Allocated to at least 64 MB, if there is one, and try again.")


def clash_text(plan: dict) -> str:
    """Perché su questa grafica Intel accesa non si aggiunge nessun caricatore con rete e audio."""
    dev = plan.get("intel_gpu", "")
    return L("I caricatori con la rete e l'audio contengono anche driver Intel che potrebbero provare a guidare "
             f"questa grafica (8086:{dev}) senza essere preparati per lei: non è mai stato provato e lo schermo potrebbe "
             "restare nero. Per prudenza non si aggiungono: macOS 27 si installa con il caricatore di base: "
             "scrivania senza accelerazione, senza rete né audio. Con una scheda video a parte puoi spegnere la grafica "
             "Intel nel BIOS e riaprire questa schermata: allora la rete e l'audio si possono aggiungere.",
             "The loaders with networking and sound also contain Intel drivers that may try to drive these graphics "
             f"(8086:{dev}) without being prepared for them: it was never tested and the screen may stay black. To be safe "
             "they are not added: macOS 27 installs with the basic loader: a desktop without "
             "acceleration, without networking or sound. With a separate graphics card you can turn the Intel graphics off "
             "in the BIOS and open this screen again: then networking and sound can be added.")


NETWORKS = ("0", "1", "re", "alc", "wifi", "anawifi")
WIFI_NETWORKS = ("wifi", "anawifi")      # le reti per cui la guida chiede nome e password del Wi-Fi quando installa


def _rete(network: bool | str) -> str:
    """HML_RETE per gli script: "0" (niente rete), "1" (Ethernet Intel, M27_NET=1), "re" (in più Realtek, M27_NET_RE=1),
    "alc" (in più Killer/Atheros, M27_NET_ALC=1), "wifi" (Ethernet Intel, adattatori Ethernet USB e Wi-Fi Intel con
    itlwm) o "anawifi" (Ethernet Intel e Wi-Fi Intel con il driver di Anathema, M27_WIFI=intel). True vale "1", come
    prima."""
    if isinstance(network, str) and network.strip().lower() in NETWORKS:
        return network.strip().lower()
    if isinstance(network, str) and network.strip():
        raise ValueError(f"rete sconosciuta: {network}")
    return str(int(bool(network)))


def wifi_error(ssid: str, key: str) -> str:
    """Perché questa rete non si può dare a macOS 27, "" se va bene (come controlla() in anathema/wifi-rete.py e
    anathema/wifi-anathema.py, uguali)."""
    if not 1 <= len(ssid.encode("utf-8")) <= 32 or any(ord(c) < 32 or ord(c) == 127 for c in ssid + key):
        return L("Il nome della rete deve avere da 1 a 32 caratteri, senza caratteri speciali di controllo.",
                 "The network name must be 1 to 32 characters long, without control characters.")
    if key and not 8 <= len(key.encode("utf-8")) <= 63:
        return L("La password del Wi-Fi deve avere da 8 a 63 caratteri.",
                 "The Wi-Fi password must be 8 to 63 characters long.")
    return ""


def _audio(audio: str) -> str:
    """HML_AUDIO per gli script: "" (spento), "ioaudiohda" (IOAudioHDA: analogico e HDMI) o "anathemahda" (AnathemaHDA,
    solo analogico). Un driver solo: lo stesso controller HDA porta il codec analogico e quello HDMI."""
    audio = (audio or "").strip().lower()
    if audio in ("", "0", "no"):
        return ""
    if audio in ("1", "anathemahda"):
        return "anathemahda"
    if audio == "ioaudiohda":
        return audio
    raise ValueError(f"driver audio sconosciuto o più di uno: {audio}")


def _portatile_auto(plan: dict) -> str:
    """HML_PORTATILE che chiavetta-intel.sh sceglie da solo: "1" (M27_LAPTOP=1) con la piattaforma 59160000, quella che
    tahoe_driver dà solo ai portatili."""
    return "1" if plan.get("platform") == "59160000" else "0"


def _portatile(plan: dict, laptop: str | None) -> str:
    """HML_PORTATILE da passare: "" (da solo, il solito) oppure "0"/"1" se diverso da quello automatico."""
    if laptop in (None, ""):
        return ""
    if laptop not in ("0", "1"):
        raise ValueError(f"portatile: {laptop}")
    return "" if laptop == _portatile_auto(plan) else laptop


LOADER_SOURCES = ("intel/chiavetta-intel.sh", "intel/HMLGraficaIntel/*", "intel/memoria-kbl.py",
                  "intel/ioaudiohda-compila.sh", "intel/ioaudiohda-*.patch", "wifi-rete.py", "attesa_grafica.py")


def patch_mark() -> str:
    """L'impronta di quello che mettiamo noi in un caricatore, come patch_impronta() in costruisci-in-alpine.sh: le
    correzioni ad Anathema (patches/REV) e, dalla cartella intel, lo script che lo fa, HMLGraficaIntel, la correzione della
    memoria e quelle di IOAudioHDA, più quella di itlwm e l'attesa della grafica. I caricatori pronti fatti con altri (per esempio il driver
    Realtek di prima) non valgono più."""
    h = hashlib.sha256()
    base = script_dir()
    for pattern in (f"patches/{ANATHEMA_REV[:7]}/*.patch", *LOADER_SOURCES):
        for p in sorted((p for p in base.glob(pattern) if p.is_file()), key=lambda p: p.name.encode()):
            h.update(p.name.encode() + b"\n" + p.read_bytes())
    return h.hexdigest()[:16]


def kit_mark() -> str:
    """Il segno dei caricatori pronti (corredo/anathema): versione di Anathema e impronta di patch_mark()."""
    return f"{ANATHEMA_REV} correzioni={patch_mark()}"


def kit_outdated() -> bool:
    """Sulla chiavetta ci sono caricatori pronti, ma fatti da una versione diversa di HackMate-Live?"""
    mark = hs.read(str(work_dir() / "m27" / "corredo/anathema")).strip()
    return bool(mark) and mark != kit_mark()


def intel_ready(plan: dict, network: bool | str = False, metal: bool = False, audio: str = "",
                laptop: str | None = None) -> bool:
    """La «chiavetta completa» ha già il caricatore per questa scheda (e, se richiesti, i pezzi Metal e il driver
    audio)? Allora non serve Internet. Gli stessi controlli di corredo_vale() in costruisci-in-alpine.sh (anche il nome:
    _portatileN solo se diverso da quello automatico)."""
    if not plan or plan.get("needs_mb") or plan.get("clash"):
        return False
    m27 = work_dir() / "m27"
    try:
        aud, net, lap = _audio(audio), _rete(network), _portatile(plan, laptop)
    except ValueError:
        return False
    name = (f"{plan['model']}_{plan['platform'] or 'base'}_{plan['hdmi']}_{plan.get('memory') or 'intera'}"
            f"_rete{net}{'_audio-' + aud if aud else ''}{'_portatile' + lap if lap else ''}.img.zst")
    uuid = hs.read(str(m27 / "corredo/target_uuid")).strip()
    return bool((m27 / "corredo" / name).is_file() and uuid and uuid == hs.read(str(m27 / "target_uuid")).strip()
                and hs.read(str(m27 / "corredo/anathema")).strip() == kit_mark()
                and (not metal or hs.read(str(work_dir() / "metal/.pronto")).strip() == ANATHEMA_REV))


def _intel_need(ready: bool, metal: bool, opengl: bool) -> int:
    """I byte liberi che servono nell'area per la fase «intel»."""
    return (READY_FREE if ready else INTEL_FREE + (METAL_FREE if metal else 0)) + (GL_FREE if opengl else 0)


def drivers_space(plan: dict, network: bool | str = False, metal: bool = False, audio: str = "",
                  laptop: str | None = None, opengl: bool = False) -> str:
    """Perché questi driver non si possono aggiungere nell'area di adesso: lo spazio non basta. '' se basta. Con il
    caricatore già pronto bastano pochi MB; per costruirlo servono 12-22 GB, che sulla chiavetta completa non ci sono."""
    ready = intel_ready(plan, network, metal, audio, laptop)
    need, free = _intel_need(ready, metal, opengl), _free_bytes(area_mnt())
    if free >= need:
        return ""
    need_t, free_t = hs.human_size(need), hs.human_size(free)
    if ready:
        return L(f"Per i driver Intel servono circa {need_t} liberi nell'area di lavoro, ce ne sono {free_t}.",
                 f"The Intel drivers need about {need_t} free in the work area, there are {free_t}.")
    return L(f"Questi driver non sono fra quelli già pronti: per prepararli servono circa {need_t} liberi nell'area di lavoro "
             f"e ce ne sono {free_t}. Serve una chiavetta completa aggiornata che li contenga, oppure un'area di lavoro su "
             "un disco.",
             f"These drivers are not among the ready ones: preparing them needs about {need_t} free in the work area and "
             f"there are {free_t}. You need an updated complete stick that has them, or a work area on a disk.")


def opengl_space(plan: dict, network: bool | str = False, metal: bool = False, audio: str = "",
                 laptop: str | None = None) -> str:
    """Perché con questi driver l'OpenGL accelerato non si può aggiungere: lo spazio nell'area non basta (sulla chiavetta
    completa succede sempre). '' se basta."""
    need = _intel_need(intel_ready(plan, network, metal, audio, laptop), metal, True)
    free = _free_bytes(area_mnt())
    if free >= need:
        return ""
    alone = drivers_space(plan, network, metal, audio, laptop)      # non c'è posto nemmeno per gli altri
    return L(f"OpenGL accelerato: qui non si può aggiungere, servono circa {hs.human_size(need)} liberi nell'area di lavoro "
             f"e ce ne sono {hs.human_size(free)}." + ("" if alone else " Gli altri driver si aggiungono lo stesso."),
             f"Accelerated OpenGL: it cannot be added here, about {hs.human_size(need)} free are needed in the work area and "
             f"there are {hs.human_size(free)}." + ("" if alone else " The other drivers are added all the same."))


def intel_refused() -> str:
    """Perché l'ultima richiesta di driver non è partita; '' se è partita o non ce ne sono state."""
    return str(load_state().get("intel_refused") or "")


def start_intel(plan: dict, network: bool | str = False, licenses: bool = False, metal: bool = False,
                audio: str = "", opengl: bool = False, laptop: str | None = None) -> tuple[bool, str]:
    """_start_intel(), e se non parte il motivo resta nei registri e nello stato: senza, chi installa dopo crede di avere i
    driver (visto su un NUC8, rimasto con il caricatore di base)."""
    ok, why = _start_intel(plan, network, licenses, metal, audio, opengl, laptop)
    save_state(intel_refused="" if ok else why)
    if not ok:
        asked = f"rete={network} audio={audio or 'no'} metal={int(bool(metal))} opengl={int(bool(opengl))}"
        hs.log(f"anathema driver Intel non partiti ({asked}): {why}")
        try:
            log_file("intel").parent.mkdir(parents=True, exist_ok=True)
            with open(log_file("intel"), "a", encoding="utf-8") as log:
                log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} non partito ({asked}): {why}\n")
        except OSError as exc:
            hs.log(f"anathema registro dei driver: {exc}")
    return ok, why


def _start_intel(plan: dict, network: bool | str, licenses: bool, metal: bool, audio: str, opengl: bool,
                 laptop: str | None) -> tuple[bool, str]:
    """Rifà il caricatore della copia pronta con i driver Intel di plan e, se richiesti, la rete (_rete), Metal e il
    driver audio (_audio: spento di base); con opengl prepara anche l'OpenGL accelerato Intel per i dischi installati
    da ora in poi (si scarica sempre da Apple, anche con la chiavetta completa: vuole le licenze). laptop: i driver da
    portatile, None = da solo (_portatile_auto), "0"/"1"."""
    if not plan or not built():
        return False, L("Prima serve macOS 27 pronto e una grafica Intel conosciuta.",
                        "macOS 27 must be ready first, and the Intel graphics must be a known one.")
    if plan.get("needs_mb"):
        return False, intel_memory_text(plan)
    if plan.get("clash"):
        return False, clash_text(plan)
    metal = metal and plan.get("metal") != "no"
    opengl = bool(opengl and plan.get("opengl"))
    try:
        network = _rete(network)
    except ValueError:
        return False, L("Scheda di rete sconosciuta.", "Unknown network card.")
    try:
        audio = _audio(audio)
    except ValueError:
        return False, L("Scegli un solo driver audio: IOAudioHDA (analogico e HDMI) oppure AnathemaHDA (solo analogico).",
                        "Choose one audio driver only: IOAudioHDA (analog and HDMI) or AnathemaHDA (analog only).")
    try:
        lap = _portatile(plan, laptop)
    except ValueError:
        return False, L("Driver da portatile: 0 o 1.", "Laptop drivers: 0 or 1.")
    ready = intel_ready(plan, network, metal, audio, laptop)
    no_room = drivers_space(plan, network, metal, audio, laptop, opengl)
    if no_room:
        return False, no_room
    extra = {"HML_MODELLO": plan["model"], "HML_IGPU": plan["platform"], "HML_HDMI": plan["hdmi"],
             "HML_RETE": network, "HML_MEMORIA": plan.get("memory", ""), "HML_METAL": "1" if metal else "0"}
    if plan.get("without_intel"):
        extra["HML_SENZA_INTEL"] = "1"  # solo per intel.txt: si riconosce se poi la chiavetta va su un altro PC
    if audio:
        extra["HML_AUDIO"] = audio      # senza audio l'ambiente resta quello di prima
    if opengl:
        extra["HML_GL"] = "1"           # l'OpenGL si prepara scaricando da Apple: qui le licenze servono sempre
    if lap:
        extra["HML_PORTATILE"] = lap    # solo se diverso da quello che chiavetta-intel.sh sceglie da solo
    return start("intel", licenses=licenses, ready=ready and not opengl, extra=extra)


def remove_intel() -> tuple[bool, str]:
    """Rimette il caricatore senza driver Intel, messo da parte quando sono stati aggiunti."""
    if running():
        return False, L("Una costruzione è già in corso.", "A build is already running.")
    stick = work_dir() / "m27" / "stick" / "stick.img"
    try:
        os.replace(stick.with_name("stick.img.originale"), stick)
        _intel_file().unlink(missing_ok=True)
        shutil.rmtree(work_dir() / "m27" / "gl", ignore_errors=True)   # l'OpenGL preparato non va più nei dischi
    except OSError as exc:
        hs.log(f"anathema driver Intel: {exc}")
        return False, L("Non riesco a rimettere il caricatore di prima.", "The previous loader could not be restored.")
    save_state(phase="", intel_refused="")
    return True, L("Driver Intel tolti: il caricatore è quello di prima.",
                   "Intel drivers removed: the loader is the previous one.")


def disk_identity(d: dict) -> dict:
    """Modello e misura del disco scelto, per lo script: prima di scrivere controlla che dietro lo stesso nome ci sia
    ancora quel disco. Il modello si legge da /sys, come fa lo script (quello di lsblk può essere più lungo)."""
    try:
        raw = (hs.SYS / "block" / d["name"] / "device/model").read_bytes()
    except OSError:
        raw = b""
    # gli stessi byte che lo script si ritrova dopo tr, sed e $(): un modello non ASCII o rovinato resta identico
    # (os.fsdecode, e la variabile d'ambiente torna gli stessi byte)
    raw = re.sub(rb"[ \t\n]+", b" ", raw).removeprefix(b" ").removesuffix(b" ").replace(b"\0", b"")
    return {"HML_DISCO_MISURA": str(d["size"]), "HML_DISCO_MODELLO": os.fsdecode(raw)}


def usb_targets() -> list[dict]:
    """Dischi USB abbastanza grandi per il disco costruito (mai quello della live)."""
    return [d for d in hs.usb_disks() if not d.get("boot") and int(d.get("size") or 0) >= TARGET_BYTES]



# --------------------------------------------------------------------------
# Processori di macOS 27 (sperimentale). Gli argomenti di avvio stanno in \anathema\xargs.txt, nella partizione EFI
# del disco con macOS 27; il passo 70 di Anathema ci mette cpus=1. Il caricatore (0.1.0, 8083935, take_try) usa
# \anathema\xargs-try.txt per una sola partenza: prima di avviare il kernel ne scrive una copia, xargs-tried.txt,
# e lo cancella, così se macOS si blocca la partenza dopo torna a xargs.txt. Dopo una prova lascia boot-try.log.
CPU_TRY, CPU_TRIED, CPU_BEFORE = "xargs-try.txt", "xargs-tried.txt", "xargs-prima.txt"
_CPUS_TOKEN = re.compile(r"^cpus=(\d+)$")


def cpu_advice() -> dict:
    """Il consiglio di hwprobe per questo computer: {'sockets', 'cores', 'threads', 'default', 'try', 'why'}."""
    try:
        from hwprobe import cpu as hcpu
        from hwprobe.util import Tree
        return hcpu.macos27_cpus(hcpu.collect_cpu(Tree("/")))
    except Exception as exc:  # noqa: BLE001 - senza consiglio vale la proposta di tutti i computer sconosciuti
        hs.log(f"anathema processori: {exc}")
        return {"sockets": 0, "cores": 0, "threads": 0, "default": "tutti", "try": True, "why": "old"}


def cpu_default() -> str:
    """Quanti processori proporre all'installazione, deciso da hwprobe: "tutti", o "1" dove c'è una prova contraria."""
    value = str(cpu_advice().get("default") or "1")
    return value if value == "tutti" or value.isdigit() else "1"


def args_cpus(args: str) -> str:
    """Quanti processori chiede la riga degli argomenti: il numero di cpus= (il kernel prende il primo) o 'tutti'."""
    for token in args.split():
        m = _CPUS_TOKEN.match(token)
        if m:
            return str(int(m.group(1))) if int(m.group(1)) else "tutti"
    return "tutti"


def args_with_cpus(args: str, value: str) -> str:
    """La stessa riga con cpus= secondo value ('1', un numero o 'tutti'), come xargs_cpu() nello script."""
    put = f"cpus={int(value)}" if value.isdigit() and int(value) else ""
    out = []
    for token in args.split():
        if _CPUS_TOKEN.match(token):
            continue
        out.append(token)
        if put and token == "dart=0":
            out.append(put)
            put = ""
    if put:
        out.append(put)
    return " ".join(out)


def _esp_mnt(dev: str) -> Path:
    return hs.RUN / "anathema-esp" / Path(dev).name


def _esp_read(folder: Path, name: str) -> str | None:
    try:
        return (folder / name).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None


def _esp_state(dev: str, folder: Path) -> dict:
    args = _esp_read(folder, "xargs.txt") or ""
    trial = _esp_read(folder, CPU_TRY)
    tried = _esp_read(folder, CPU_TRIED)
    return {"dev": dev, "args": args, "cpus": args_cpus(args),
            "try": None if trial is None else args_cpus(trial),
            "tried": None if tried is None else args_cpus(tried),
            "boot_try": (folder / "boot-try.log").is_file(), "before": (folder / CPU_BEFORE).is_file()}


def cpu_disks() -> list[dict]:
    """I dischi con il caricatore di Anathema (partizione EFI con \\anathema\\xargs.txt e xkernel): chiavette e dischi
    con macOS 27 già installato, mai quello della live. Si montano un momento in sola lettura.
    [{'dev', 'model', 'size', 'usb', 'args', 'cpus', 'try', 'tried', 'boot_try', 'before'}]
    cpus/try/tried: '1', un numero o 'tutti' (try e tried sono None se il file non c'è)."""
    with _ESP_LOCK:
        return _cpu_disks()


def _cpu_disks(more=lambda folder: {}) -> list[dict]:
    """more(cartella anathema): altro da leggere finché la partizione è montata."""
    boot = hs.boot_disk()
    out = []
    for p in _lsblk():
        if p.get("type") != "part" or (p.get("fstype") or "") != "vfat" or p["_disk"].get("name") == boot:
            continue
        dev = p.get("path") or f"/dev/{p.get('name')}"
        mnt = _esp_mnt(dev)
        mnt.mkdir(parents=True, exist_ok=True)
        was_mounted = _mounted(mnt)
        if not was_mounted:
            rc, _o = hs.run(["mount", "-t", "vfat", "-o", "ro", dev, str(mnt)], timeout=30)
            if rc != 0:
                continue                # se è la nostra, rovinata da un blocco, la trova cpu_damaged()
        try:
            folder = mnt / "anathema"
            if (folder / "xargs.txt").is_file() and (folder / "xkernel").is_file():
                disk = p["_disk"]
                out.append(dict(_esp_state(dev, folder), **more(folder), model=" ".join(str(disk.get("model") or "").split()),
                                size=int(disk.get("size") or 0), usb=(disk.get("tran") or "").lower() == "usb"))
        finally:
            if not was_mounted:
                hs.run(["umount", str(mnt)], timeout=30)
    return out


GPT_EFI, GPT_APFS = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b", "7c3457ef-0000-11aa-aa11-00306543ecac"


def cpu_damaged() -> list[dict]:
    """Le partizioni EFI di macOS 27 che non si aprono nemmeno in sola lettura, come può succedere dopo un blocco:
    cpu_disks() non le vede. Si guardano solo quelle di tipo EFI con una partizione APFS sullo stesso disco, mai quello
    della live, e solo leggendo (hmlefi.look).
    [{'dev', 'model', 'size', 'usb', 'sure'}]; sure: dentro c'è il caricatore di Anathema e si sa con certezza che cosa
    rimettere. Falso se non si legge proprio niente (può essere di un altro macOS) o se non è certo com'era: non si tocca.
    Se si legge e il caricatore non c'è, non compare."""
    with _ESP_LOCK:
        boot, parts, out = hs.boot_disk(), [p for p in _lsblk() if p.get("type") == "part"], []
        apfs = {p["_disk"].get("name") for p in parts
                if p.get("fstype") == "apfs" or (p.get("parttype") or "").lower() == GPT_APFS}
        for p in parts:
            disk = p["_disk"]
            if (p.get("parttype") or "").lower() != GPT_EFI or disk.get("name") == boot or disk.get("name") not in apfs \
                    or p.get("mountpoint"):
                continue
            dev = p.get("path") or f"/dev/{p.get('name')}"
            mnt = _esp_mnt(dev)
            mnt.mkdir(parents=True, exist_ok=True)
            if _mounted(mnt):
                continue
            if hs.run(["mount", "-t", "vfat", "-o", "ro", dev, str(mnt)], timeout=30)[0] == 0:
                hs.run(["umount", str(mnt)], timeout=30)
                continue                                    # si apre: è di cpu_disks(), o non è nostra
            look = hmlefi.look(dev)
            hs.log(f"anathema processori {dev}: non si apre; {look or 'non si legge'}")
            if look.get("loader") or not look:
                out.append({"dev": dev, "model": " ".join(str(disk.get("model") or "").split()),
                            "size": int(disk.get("size") or 0), "usb": (disk.get("tran") or "").lower() == "usb",
                            "sure": bool(look) and not look["stop"]})
    return out


def _write_file(path: Path, text: str) -> None:
    """Scrive e rilegge: prima un file temporaneo, poi il cambio di nome (mai un xargs.txt a metà)."""
    tmp = path.with_name("xargs-hml.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
    if path.read_text(encoding="utf-8").strip() != text.strip():
        raise OSError(f"{path.name} riletto diverso")


@contextmanager
def stick_copies():
    """La cartella «copie-efi» sulla partizione HML-MACOS27 della chiavetta completa: resta anche dopo lo spegnimento, la
    live invece vive in memoria. None se non c'è o non si scrive. All'uscita è tutto sulla chiavetta."""
    part, mnt, folder = stick_copy_part(), hs.RUN / "chiavetta-copie", None
    if part:
        mnt.mkdir(parents=True, exist_ok=True)
        rc, out = hs.run(["mount", "-t", "ext4", "-o", "rw", part, str(mnt)], timeout=60)
        if rc != 0:
            hs.log(f"copie efi {part}: {out.strip()}")
        else:
            folder = mnt / "copie-efi"
            try:
                folder.mkdir(mode=0o700, exist_ok=True)
            except OSError as exc:
                hs.log(f"copie efi {part}: {exc}")
                folder = None
    try:
        yield folder
    finally:
        if part and rc == 0:
            os.sync()
            hs.run(["umount", str(mnt)], timeout=120)


def part_by_uuid(uuid: str) -> str:
    """Il dispositivo della partizione con quel codice (PARTUUID), "" se non è collegata o ce n'è più di una."""
    found = [p for p in _lsblk() if uuid and p.get("type") == "part" and p.get("partuuid") == uuid]
    return (found[0].get("path") or f"/dev/{found[0].get('name')}") if len(found) == 1 else ""


# la guida e la voce del menu F9 guardano gli stessi dischi: uno alla volta, le cartelle di montaggio sono le stesse
_ESP_LOCK = threading.RLock()


class _Refused(Exception):
    """change() non fa nulla, e dice perché (il disco resta com'era)."""


def _esp_change(dev: str, change) -> tuple[bool, str]:
    """Monta la partizione EFI di dev in scrittura, chiama change(cartella anathema, stato) -> messaggio, smonta. Dopo un
    blocco la partizione può essere rimasta a metà e Linux rifiutarla o tenerla in sola lettura: allora, solo se
    dentro c'è il caricatore di Anathema ed è certo com'era, se ne salva una copia sulla chiavetta (senza copia non si
    ripara), si rimette quello che manca, fsck.fat fa il resto (solo su quella) e si riprova una volta. Chi chiama lo dice prima, nella domanda di conferma (repair_note)."""
    if running():
        return False, L("Una costruzione o un'installazione è in corso: aspetta che finisca.",
                        "A build or an installation is running: wait until it is done.")
    with _ESP_LOCK:
        ok, msg, broken = _esp_once(dev, change)
        if broken:
            look = hmlefi.look(dev)
            if not look.get("loader") or look["stop"]:
                hs.log(f"anathema processori {dev}: non si ripara; {look or 'non si legge'}")
                return False, msg + " " + L(
                    "Non la riparo: da quello che resta non è certo com'era, e provando potrei perdere altro. Non ho scritto "
                    "niente: serve l'assistenza (F9 → Modalità assistita) o installare di nuovo macOS 27.",
                    "I do not repair it: from what is left it is not certain how it was, and trying could lose more. I wrote "
                    "nothing: get remote help (F9 → Assisted mode) or install macOS 27 again.")
            part = next((p for p in _lsblk() if (p.get("path") or f"/dev/{p.get('name')}") == dev), {})
            with stick_copies() as folder:
                saved = hmlefi.save(dev, look["head"], folder, {
                    "partuuid": part.get("partuuid") or "",
                    "model": " ".join(str((part.get("_disk") or {}).get("model") or "").split())}) if folder else ""
            if not saved:
                return False, msg + " " + L(
                    "Si potrebbe riparare, ma prima devo salvarne una copia sulla chiavetta e non ci riesco: serve la "
                    "chiavetta completa di HackMate-Live (quella con macOS 27 dentro), collegata e con un po' di posto libero. Non ho "
                    "scritto niente su quel disco.",
                    "It could be repaired, but first I must save a copy of it on the stick and I cannot: the complete "
                    "HackMate-Live stick is needed (the one with macOS 27 inside), connected and with some free space. I wrote nothing on "
                    "that disk.")
            try:
                hmlefi.write(dev, look["writes"])
            except OSError as exc:
                hs.log(f"anathema processori {dev}: {exc}")
            rc, out = hs.run(["fsck.fat", "-a", dev], timeout=120)
            hs.log(f"anathema processori {dev}: fsck.fat {rc}: {out.strip()[-300:]}")
            ok, msg, broken = _esp_once(dev, change)
            if not broken:
                msg = L(f"La partizione EFI era rimasta a metà: l'ho riparata. Com'era prima è nella copia {saved} sulla "
                        "chiavetta (per rimetterla: hml-rimetti-efi nella shell). ",
                        f"The EFI partition had been left half-written: I repaired it. How it was before is in the copy "
                        f"{saved} on the stick (to put it back: hml-rimetti-efi in the shell). ") + msg
            else:
                msg += " " + L("Ho provato anche a ripararla, senza riuscirci: serve l'assistenza (F9 → Modalità assistita) "
                               f"o installare di nuovo macOS 27. Com'era prima è nella copia {saved} sulla chiavetta.",
                               "I also tried to repair it, without success: get remote help (F9 → Assisted mode) or "
                               f"install macOS 27 again. How it was before is in the copy {saved} on the stick.")
    return ok, msg


def repair_note() -> str:
    """Da dire prima di cambiare i processori di un disco: che cosa si fa se la sua partizione EFI non si apre."""
    return L("Se dopo un blocco la partizione di avvio (EFI) di quel disco è rovinata, prima ne salvo una copia sulla "
             "chiavetta e poi la riparo, con le mie correzioni e fsck.fat: solo quella partizione, non i tuoi file.",
             "If a hang left that disk's boot partition (EFI) damaged, I first save a copy of it on the stick and then "
             "repair it, with my own fixes and fsck.fat: only that partition, not your files.")


INSTALLED = "hackmate-installato.json"       # anathema/installato.py: che cosa la live ha messo su quel disco


def _installed_follow(folder: Path) -> None:
    """Dopo un cambio dei processori: la scheda del disco dice quelli di adesso. Un disco di prima non ce l'ha, e se non si
    riesce a scriverla la modifica vale lo stesso."""
    path = folder / INSTALLED
    if not path.is_file():
        return
    try:
        text = path.read_text(encoding="utf-8")
        data = json.loads(text)
        data["scelte"]["processori"] = args_cpus(_esp_read(folder, "xargs.txt") or "")
        if "argomenti" in data:
            data["argomenti"] = args_with_cpus(" ".join(data["argomenti"]), data["scelte"]["processori"]).split()
        before = f"anathema/{CPU_BEFORE}"
        data["efi"] = [f for f in data["efi"] if f["file"] != before]
        if (folder / CPU_BEFORE).is_file():
            data["efi"].append({"file": before, "personale": True})
        data["efi"].sort(key=lambda f: f["file"])
        new = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
        if new != text:
            _write_file(path, new)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        hs.log(f"anathema {INSTALLED}: {exc}")
        try:
            (folder / "xargs-hml.tmp").unlink(missing_ok=True)
        except OSError:
            pass


def _esp_once(dev: str, change) -> tuple[bool, str, bool]:
    """Un tentativo di _esp_change: (riuscito, messaggio, la partizione non si apre o non si scrive)."""
    mnt = _esp_mnt(dev)
    mnt.mkdir(parents=True, exist_ok=True)
    if _mounted(mnt):
        hs.run(["umount", str(mnt)], timeout=30)
    rc, out = hs.run(["mount", "-t", "vfat", "-o", "rw", dev, str(mnt)], timeout=30)
    if rc != 0:
        hs.log(f"anathema processori {dev}: {out.strip()}")
        return False, L("Non riesco ad aprire la partizione EFI di quel disco.", "That disk's EFI partition cannot be opened."), True
    try:
        folder = mnt / "anathema"
        if not (folder / "xargs.txt").is_file():
            return False, L("Su quel disco non c'è il caricatore di Anathema.", "Anathema's loader is not on that disk."), False
        msg = change(folder, _esp_state(dev, folder))
        _installed_follow(folder)
        return True, msg, False
    except _Refused as exc:
        return False, str(exc), False
    except (OSError, ValueError) as exc:
        hs.log(f"anathema processori {dev}: {exc}")
        return False, L("Non riesco a scrivere sulla partizione EFI: il disco resta com'era.",
                        "Writing to the EFI partition failed: the disk stays as it was."), True
    finally:
        os.sync()
        hs.run(["umount", str(mnt)], timeout=60)


def cpu_try(dev: str, value: str = "tutti") -> tuple[bool, str]:
    """Una sola partenza con value processori ('tutti' o un numero): \\anathema\\xargs-try.txt, la riga di xargs.txt con
    cpus= cambiato. Toglie xargs-tried.txt e boot-try.log della prova di prima, così dopo si capisce se è partita."""
    def change(folder: Path, st: dict) -> str:
        if st["cpus"] == value:
            raise _Refused(L("macOS 27 su quel disco parte già così: non serve una prova.",
                             "macOS 27 on that disk already starts like that: no test needed."))
        _write_file(folder / CPU_TRY, args_with_cpus(st["args"], value))
        for old in (CPU_TRIED, "boot-try.log"):
            (folder / old).unlink(missing_ok=True)
        return L("Prova pronta: alla prossima accensione macOS 27 parte una volta con tutti i processori, poi torna da "
                 "solo a come prima. Se si blocca, spegni e riaccendi.",
                 "Test ready: at the next start macOS 27 boots once with all the processors, then goes back by itself "
                 "to how it was. If it hangs, power off and on again.") if value == "tutti" else \
            L(f"Prova pronta: alla prossima accensione macOS 27 parte una volta con {value} processori.",
              f"Test ready: at the next start macOS 27 boots once with {value} processors.")
    return _esp_change(dev, change)


def cpu_cancel(dev: str) -> tuple[bool, str]:
    """Toglie la prova non ancora fatta (xargs-try.txt)."""
    def change(folder: Path, st: dict) -> str:
        (folder / CPU_TRY).unlink(missing_ok=True)
        return L("Prova tolta: macOS 27 parte come prima.", "Test removed: macOS 27 starts as before.")
    return _esp_change(dev, change)


def cpu_keep(dev: str, value: str = "tutti") -> tuple[bool, str]:
    """Rende fissa la scelta: xargs.txt con value processori; quello di prima resta in xargs-prima.txt."""
    def change(folder: Path, st: dict) -> str:
        if not (folder / CPU_BEFORE).is_file():
            _write_file(folder / CPU_BEFORE, st["args"])
        _write_file(folder / "xargs.txt", args_with_cpus(st["args"], value))
        (folder / CPU_TRY).unlink(missing_ok=True)
        return L("Fatto: macOS 27 parte sempre con tutti i processori. Se dà problemi, da qui torni a uno solo.",
                 "Done: macOS 27 always starts with all the processors. If it gives trouble, go back to one here.")
    return _esp_change(dev, change)


def cpu_back(dev: str) -> tuple[bool, str]:
    """Torna a un solo processore: la riga di adesso con cpus=1, il resto (Wi-Fi compreso) non cambia. xargs-prima.txt
    serve solo se quella di adesso è rimasta vuota. Va bene anche per i dischi installati con la 1.12."""
    def change(folder: Path, st: dict) -> str:
        args = st["args"] or _esp_read(folder, CPU_BEFORE) or ""
        if not args:
            raise _Refused(L("Gli argomenti di avvio di quel disco sono vuoti: installa di nuovo macOS 27.",
                             "That disk's boot arguments are empty: install macOS 27 again."))
        _write_file(folder / "xargs.txt", args_with_cpus(args, "1"))
        (folder / CPU_BEFORE).unlink(missing_ok=True)
        (folder / CPU_TRY).unlink(missing_ok=True)
        return L("Fatto: macOS 27 parte di nuovo con un solo processore.", "Done: macOS 27 starts with one processor again.")
    return _esp_change(dev, change)


def _wait_tools():
    """anathema/attesa_grafica.py e installato.py: gli stessi controlli e gli stessi byte di chi scrive il disco."""
    if str(script_dir()) not in sys.path:
        sys.path.append(str(script_dir()))
    import attesa_grafica
    import installato
    return attesa_grafica, installato


def wait_disks() -> list[dict]:
    """Come cpu_disks(), con «attesa»: com'è sul disco la correzione delle pause dello schermo (attesa_grafica.stato):
    'corretta', 'originale' o 'sconosciuta' (niente grafica Intel, o una collezione mai vista: non si tocca)."""
    def look(folder: Path) -> dict:
        try:
            return {"attesa": _wait_tools()[0].stato((folder / "xkc.bin").read_bytes())}
        except OSError:
            return {"attesa": "sconosciuta"}
    with _ESP_LOCK:
        return _cpu_disks(look)


def wait_set(dev: str, want: str) -> tuple[bool, str]:
    """Toglie (want='originale', i byte di Apple) o rimette ('corretta') la correzione delle pause, sul disco già installato.
    Cambia solo gli otto byte del limite, al loro posto nel file: la partizione può non avere spazio per una seconda copia.
    Se il punto non è esattamente quello atteso non scrive niente."""
    def change(folder: Path, st: dict) -> str:
        tools, record = _wait_tools()
        path = folder / "xkc.bin"
        before = path.read_bytes()
        now = tools.stato(before)
        if now == "sconosciuta":
            raise _Refused(L("Su quel disco non riconosco il punto da cambiare: non ho scritto niente.",
                             "On that disk I do not recognise the place to change: I wrote nothing."))
        if now == want:
            raise _Refused(L("Quel disco è già così: non ho scritto niente.", "That disk is already like that: I wrote nothing."))
        after = tools.corretta(before) if want == "corretta" else tools.originale(before)
        places = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
        first, last = places[0], places[-1] + 1
        with open(path, "r+b") as fh:
            fh.seek(first)
            fh.write(after[first:last])
            fh.flush()
            os.fsync(fh.fileno())
        if path.read_bytes() != after:
            raise OSError("xkc.bin riletto diverso")
        _installed_wait(folder, before, after, want, record)
        return L("Fatto: la correzione è tolta. Aprendo un programma lo schermo può di nuovo fermarsi per 10 secondi.",
                 "Done: the fix is removed. Opening a program may freeze the screen for 10 seconds again.") if want == "originale" else \
            L("Fatto: la correzione è di nuovo al suo posto.", "Done: the fix is back in place.")
    return _esp_change(dev, change)


def _installed_wait(folder: Path, before: bytes, after: bytes, want: str, record) -> None:
    """La scheda del disco dopo wait_set(). L'impronta si aggiorna solo se era quella di prima: se il file l'aveva già
    cambiato qualcun altro, deve continuare a vedersi. Se non si riesce, la modifica vale lo stesso."""
    path = folder / INSTALLED
    if not path.is_file():
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        data["attesa_grafica"] = want
        for f in data["efi"]:
            if f["file"].lower() != "anathema/xkc.bin":
                continue
            for key, how in (("sha256", lambda b: hashlib.sha256(b).hexdigest()), ("sha256_senza_rete", record.senza_rete)):
                if f.get(key) and f[key] == how(before):
                    f[key] = how(after)
        _write_file(path, json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        hs.log(f"anathema {INSTALLED}: {exc}")
        try:
            (folder / "xargs-hml.tmp").unlink(missing_ok=True)
        except OSError:
            pass


ASSIST = "assistenza"      # anathema/nel-disco/assistenza: l'assistenza a distanza per il macOS installato


def assist_available() -> bool:
    """La live ha il programma di assistenza a distanza da mettere nel macOS installato?"""
    return (script_dir() / "nel-disco" / ASSIST / "radice").is_dir()


ASSIST_APP = "HackMate Assistenza.app"
ASSIST_FOLDER = "HackMate-macOS"        # sulla chiavetta FAT32/exFAT
_CODICE = re.compile(r"(?:[A-Za-z2-9]{4}-){3}[A-Za-z2-9]{4}|[A-Z2-9]{16}")


def assist_address() -> str:
    """L'indirizzo del portalino da lasciare al programma per macOS: solo https, solo caratteri che non escono dalle
    virgolette, e mai qualcosa che somigli a un codice di collegamento. "" se non c'è o non va: lo chiede la finestra."""
    import hmlassist
    url = hmlassist.indirizzo()
    m = re.fullmatch(r"https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?(/[A-Za-z0-9._~/-]*)", url)
    if not m or any(_CODICE.fullmatch(p) for p in m.group(1).split("/")):
        return ""
    return url


def write_assist_conf(file: Path) -> bool:
    """La riga che legge motore.pl. Non c'è altro: nessun codice, nessuna password. Senza un indirizzo buono niente file."""
    file.unlink(missing_ok=True)
    url = assist_address()
    if not url:
        return False
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(f"HML_ASSIST_URL='{url}'\n", encoding="ascii", newline="\n")
    return True


def write_access(kind: str) -> str:
    """Quale password di accesso va sul disco, 'base' (la proposta della guida, che è pubblica) o 'scelta': solo questo, mai la
    password. Diventa un file di root nel macOS installato, solo per saperlo: HackMate Assistenza prova da sé se quella pubblica
    apre ancora il Mac. Ritorna il nome dell'aggiunta per HML_NEL_DISCO, vuoto se non c'è niente da dire."""
    file = chroot_dir() / "hml/nel-disco/accesso/radice/usr/local/hackmate/accesso.conf"
    file.unlink(missing_ok=True)
    if kind not in ("base", "scelta"):
        return ""
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(f"HML_ACCESSO='{kind}'\n", encoding="ascii", newline="\n")
    return "accesso"


def copy_assist(part: str, fstype: str = "vfat") -> tuple[bool, str]:
    """HackMate Assistenza su una chiavetta FAT32/exFAT, per un macOS 27 già installato: lì si trascina in Applicazioni.
    I dischi con macOS non si toccano, e sulla chiavetta non si cancella niente."""
    src = script_dir() / "nel-disco" / ASSIST / "radice/Applications" / ASSIST_APP
    tmp = hs.RUN / "assistenza-mac"
    try:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.copytree(src, tmp / ASSIST_APP)
        write_assist_conf(tmp / ASSIST_APP / "Contents/Resources/assistenza.conf")
    except OSError as exc:
        hs.log(f"assistenza per macOS: {exc}")
        return False, L("Non riesco a preparare la copia.", "The copy could not be prepared.")
    try:
        return hs.copy_files_to_partition(part, [str(tmp / ASSIST_APP)], ASSIST_FOLDER, fstype)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
