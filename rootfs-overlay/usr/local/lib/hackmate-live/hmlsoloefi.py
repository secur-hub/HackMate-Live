"""Modo «solo EFI»: prepara soltanto la cartella EFI di OpenCore per questo computer, senza la
Recovery di macOS e senza cancellare niente; e controlla, in sola lettura, una EFI già esistente.

Per chi ha già macOS su questo computer (per esempio un portatile con Tahoe) e vuole una EFI nuova o
aggiornata, fatta con HackMate e con il riconoscimento di precisione della guida (hwprobe).

Come si chiama HackMate
-----------------------
HackMate sa già fare la sola EFI: è la sua modalità «senza chiavetta» (pulsante «Don't have USB»,
dispositivo "local"), che scrive OpenCore, config.plist, kext e tabelle ACPI in una cartella, senza
formattare e senza scaricare la Recovery. La stessa costruzione, senza schermate, è esposta da
``src/bridge.py``: il server JSON-RPC (una riga JSON per messaggio, su stdin/stdout) con cui HackMate fa
lavorare la sua interfaccia Flutter. Il metodo ``build.run`` con ``device: "local"`` e
``local_output_path`` è proprio la modalità «Don't have USB». Qui la live fa da interfaccia esterna come
quella: avvia bridge.py, gli passa il profilo hardware (quello corretto dalla sonda, se c'è) e le
risposte della persona, e riceve avanzamento e registro riga per riga. Nessuna funzione interna di
HackMate viene chiamata o sostituita.

Dove scrive
-----------
HackMate scrive sempre in una cartella vuota nella memoria della live (STAGING), mai direttamente sulla
chiavetta: così una EFI vecchia non si mescola con la nuova (nella modalità "local" HackMate scrive
dentro la cartella che trova) e un errore a metà non lascia la chiavetta con una EFI rotta. Solo alla
fine la EFI viene copiata sulla destinazione:

* ``efi``: nella cartella principale di una partizione FAT32 di una chiavetta, così si può avviare per
  provarla. Una cartella EFI già presente non viene mai cancellata né sovrascritta: prima si copia la
  nuova accanto (``EFI.nuova-HackMate``), poi la vecchia si rinomina ``EFI.prima-di-HackMate-AAAAMMGG``
  e la nuova prende il nome ``EFI``.
* ``folder``: in una cartella nuova ``HackMate-EFI-AAAAMMGG`` (FAT32 o exFAT), solo da copiare.

Il disco interno non è mai una destinazione: la EFI nuova si prova prima dalla chiavetta.
Il controllo di una EFI esistente monta la partizione in sola lettura (``-o ro``) e non scrive nulla.
"""

from __future__ import annotations

import datetime
import json
import os
import plistlib
import re
import shutil
import subprocess
from pathlib import Path

import hmlsys as hs
from hmli18n import L

HM = Path(os.environ.get("HML_HACKMATE_DIR", "/opt/hackmate"))
RUN_HACKMATE = "/usr/local/bin/hml-run-hackmate"
STAGING = hs.RUN / "solo-efi"
MNT_WRITE = hs.RUN / "mnt-solo-efi"
MNT_READ = hs.RUN / "mnt-controllo-efi"

ESP_GUID = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
BACKUP_PREFIX = "EFI.prima-di-HackMate-"
FOLDER_PREFIX = "HackMate-EFI-"
TMP_NAME = "EFI.nuova-HackMate"
NOTE_NAME = "HackMate-Live-solo-EFI.txt"
MARGIN = 2 * 1024 * 1024
REQUIRED = ("BOOT/BOOTx64.efi", "OC/OpenCore.efi", "OC/config.plist")
KINDS = ("efi", "folder")


def today() -> str:
    return datetime.date.today().strftime("%Y%m%d")


# --------------------------------------------------------------------------
# Partizioni
# --------------------------------------------------------------------------

def partitions() -> list[dict]:
    """Partizioni FAT32 ed exFAT di tutti i dischi (lsblk), tranne il disco da cui è partita la live.

    [{'part': '/dev/sdb1', 'name', 'disk', 'label', 'fstype', 'size', 'esp': bool, 'usb': bool,
      'model', 'disk_size'}]
    """
    rc, out = hs.run(["lsblk", "-J", "-b", "-o", "NAME,SIZE,TYPE,TRAN,VENDOR,MODEL,LABEL,FSTYPE,PARTTYPE"],
                     timeout=10)
    if rc != 0:
        return []
    try:
        data = json.loads(out)
    except ValueError:
        return []
    boot = hs.boot_disk()
    found = []
    for dev in data.get("blockdevices") or []:
        if dev.get("type") != "disk" or dev.get("name") == boot:
            continue
        tran = (dev.get("tran") or "").lower()
        model = " ".join(x for x in ((dev.get("vendor") or "").strip(), (dev.get("model") or "").strip()) if x)
        try:
            disk_size = int(dev.get("size") or 0)
        except (TypeError, ValueError):
            disk_size = 0
        for ch in dev.get("children") or []:
            fstype = ch.get("fstype") or ""
            if ch.get("type") not in ("part", None) or fstype not in ("vfat", "exfat") or not ch.get("name"):
                continue
            try:
                size = int(ch.get("size") or 0)
            except (TypeError, ValueError):
                size = 0
            found.append({
                "part": f"/dev/{ch['name']}", "name": ch["name"], "disk": dev.get("name", ""),
                "label": ch.get("label") or "", "fstype": fstype, "size": size,
                "esp": (ch.get("parttype") or "").lower() == ESP_GUID, "usb": tran == "usb",
                "model": model, "disk_size": disk_size,
            })
    return found


def write_targets(kind: str, parts: list[dict] | None = None) -> list[dict]:
    """Dove si può scrivere la EFI: solo chiavette e dischi USB, mai il disco interno.
    ``efi`` vuole FAT32 (il firmware avvia solo da lì); ``folder`` accetta anche exFAT."""
    parts = partitions() if parts is None else parts
    ok = ("vfat",) if kind == "efi" else ("vfat", "exfat")
    return [p for p in parts if p["usb"] and p["fstype"] in ok and p["size"] >= 16 * 1024 * 1024]


def check_targets(parts: list[dict] | None = None) -> list[dict]:
    """Le partizioni FAT32 che possono contenere una EFI, anche del disco interno: prima le
    partizioni EFI di sistema dei dischi interni, poi le altre."""
    parts = partitions() if parts is None else parts
    out = [p for p in parts if p["fstype"] == "vfat"]
    return sorted(out, key=lambda p: (p["usb"], not p["esp"], p["part"]))


def describe(p: dict) -> str:
    """«Chiavetta SanDisk 31 GB, partizione «EFI» FAT32 da 200 MB (/dev/sdb1)»."""
    kind = {"vfat": "FAT32", "exfat": "exFAT"}.get(p.get("fstype", ""), p.get("fstype", ""))
    where = L("Chiavetta", "USB stick") if p.get("usb") else L("Disco interno", "Internal disk")
    model = (" " + p["model"]) if p.get("model") else ""
    dsize = (" " + hs.human_size(p["disk_size"])) if p.get("disk_size") else ""
    if p.get("esp"):
        what = L("partizione EFI di sistema", "EFI system partition")
    elif p.get("label"):
        what = L(f"partizione «{p['label']}»", f'partition "{p["label"]}"')
    else:
        what = L("partizione", "partition")
    return L(f"{where}{model}{dsize}, {what} {kind} da {hs.human_size(p.get('size') or 0)} ({p['part']})",
             f"{where}{model}{dsize}, {what} {kind} of {hs.human_size(p.get('size') or 0)} ({p['part']})")


def fstype_of(part: str) -> str:
    """Il tipo di filesystem letto ora dal disco (blkid), non quello di un elenco vecchio."""
    rc, out = hs.run(["blkid", "-o", "value", "-s", "TYPE", part], timeout=10)
    return out.strip().splitlines()[0].strip() if rc == 0 and out.strip() else ""


def mount(part: str, mnt: Path, fstype: str, readonly: bool) -> tuple[bool, str]:
    if not part.startswith("/dev/") or fstype not in ("vfat", "exfat"):
        return False, L("Partizione non valida.", "Invalid partition.")
    mnt.mkdir(parents=True, exist_ok=True)
    opts = "ro,nodev,nosuid,noexec" if readonly else "rw,nodev,nosuid,noexec"
    if fstype == "vfat":
        opts += ",utf8"
    rc, out = hs.run(["mount", "-t", fstype, "-o", opts, part, str(mnt)], timeout=20)
    if rc != 0:
        hs.log(f"solo EFI mount {part} ({opts}): {out.strip()}")
        return False, L(f"Non riesco ad aprire {part}: se è aperta altrove, toglila e rimettila.",
                        f"{part} could not be opened: if it is in use elsewhere, unplug it and plug it back.")
    return True, ""


def umount(mnt: Path, readonly: bool = False) -> None:
    if not readonly:
        hs.run(["sync"], timeout=60)
    hs.run(["umount", str(mnt)], timeout=30)


# --------------------------------------------------------------------------
# File e cartelle
# --------------------------------------------------------------------------

def find_dir(parent: Path, name: str) -> Path | None:
    """Una sottocartella senza badare a maiuscole e minuscole (su FAT32 «efi» ed «EFI» sono la stessa)."""
    try:
        for child in parent.iterdir():
            if child.name.lower() == name.lower() and child.is_dir():
                return child
    except OSError:
        pass
    return None


def missing_parts(efi: Path) -> list[str]:
    return [rel for rel in REQUIRED if not (efi / rel).is_file()]


def manifest(root: Path) -> dict[str, int]:
    """{percorso relativo: dimensione} di tutti i file di una cartella."""
    out = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            out[path.relative_to(root).as_posix()] = path.stat().st_size
    return out


def copy_tree(src: Path, dst: Path) -> None:
    """Copia cartelle e contenuti dei file, senza permessi né date: FAT32 non li conserva e il kernel
    rifiuta di cambiarli (shutil.copytree, che li copia, su FAT32 fallisce)."""
    dst.mkdir()
    for dirpath, dirnames, filenames in os.walk(src):
        rel = Path(dirpath).relative_to(src)
        for name in sorted(dirnames):
            (dst / rel / name).mkdir()
        for name in sorted(filenames):
            shutil.copyfile(Path(dirpath) / name, dst / rel / name)


def tree_bytes(root: Path, cluster: int = 4096) -> int:
    """Spazio occupato da una cartella su FAT: ogni file e ogni cartella occupano cluster interi."""
    cluster = max(512, cluster)
    total = 0
    for path in root.rglob("*"):
        size = path.stat().st_size if path.is_file() else 0
        total += max(1, -(-size // cluster)) * cluster
    return total


def free_bytes(path: Path) -> tuple[int | None, int]:
    """(byte liberi o None se il filesystem non lo dice, dimensione del cluster)."""
    try:
        st = os.statvfs(path)
    except OSError:
        return None, 4096
    if not st.f_blocks:
        return None, 4096
    return st.f_bavail * st.f_frsize, st.f_bsize or 4096


def free_name(root: Path, base: str) -> str:
    """``base``, oppure ``base-2``, ``base-3``... il primo nome che non c'è (senza badare alle maiuscole)."""
    try:
        taken = {c.name.lower() for c in root.iterdir()}
    except OSError:
        taken = set()
    name, n = base, 1
    while name.lower() in taken:
        n += 1
        name = f"{base}-{n}"
    return name


def mb(n: int) -> str:
    return f"{max(n, 0) / (1024 * 1024):.1f}".replace(".", L(",", ".")) + " MB"


# --------------------------------------------------------------------------
# Identità (numero di serie) della EFI di prima
# --------------------------------------------------------------------------

IDENTITY_KEYS = ("SystemProductName", "SystemSerialNumber", "MLB", "SystemUUID", "ROM")


def read_identity(config: Path) -> dict:
    """PlatformInfo/Generic di un config.plist, se ha numero di serie e MLB; altrimenti {}."""
    try:
        cfg = plistlib.loads(config.read_bytes())
        gen = cfg.get("PlatformInfo", {}).get("Generic", {})
    except (OSError, ValueError, AttributeError, plistlib.InvalidFileException):
        return {}
    if not isinstance(gen, dict) or not gen.get("SystemSerialNumber") or not gen.get("MLB"):
        return {}
    serial = str(gen["SystemSerialNumber"])
    if serial.startswith("0000000") or serial.upper() in ("W00000000001",):
        return {}
    return {k: gen[k] for k in IDENTITY_KEYS if k in gen}


def keep_identity(config: Path, old: dict) -> dict:
    """Se la EFI di prima era per lo stesso modello di Mac, la nuova tiene il suo numero di serie,
    MLB, UUID e ROM: per macOS resta lo stesso computer (iCloud, iMessage e licenze non cambiano).
    Fa come HackMate nella sua «Repair EFI». Con un modello diverso non si tocca nulla.

    {'state': 'kept'|'different'|'none', 'old_model', 'new_model'}"""
    res = {"state": "none", "old_model": str(old.get("SystemProductName", "")), "new_model": ""}
    if not old:
        return res
    try:
        raw = config.read_bytes()
        cfg = plistlib.loads(raw)
        gen = cfg["PlatformInfo"]["Generic"]
    except (OSError, ValueError, KeyError, TypeError, plistlib.InvalidFileException):
        return res
    res["new_model"] = str(gen.get("SystemProductName", ""))
    if not res["old_model"] or res["old_model"] != res["new_model"]:
        res["state"] = "different"
        return res
    for key in IDENTITY_KEYS[1:]:
        if key in old:
            gen[key] = old[key]
    data = plistlib.dumps(cfg, fmt=plistlib.FMT_XML, sort_keys=False)
    try:
        config.write_bytes(data)
    except OSError as exc:
        hs.log(f"solo EFI identità: {exc}")
        config.write_bytes(raw)
        return res
    res["state"] = "kept"
    return res


# --------------------------------------------------------------------------
# Scrittura sulla destinazione
# --------------------------------------------------------------------------

def note_text(dest: str, backup: str, day: str) -> str:
    when = f"{day[6:8]}/{day[4:6]}/{day[0:4]}"
    lines = [L(f"Cartella EFI preparata da HackMate-Live (modo «solo EFI») il {when}.",
               f'EFI folder prepared by HackMate-Live ("EFI only" mode) on {when}.'), ""]
    lines.append(L(f"La EFI nuova è nella cartella: {dest}", f"The new EFI is in the folder: {dest}"))
    if backup:
        lines += [L(f"La EFI che c'era prima è stata rinominata: {backup}",
                    f"The EFI that was here before was renamed: {backup}"), "",
                  L("Per tornare indietro: cancella (o rinomina) la cartella EFI e rinomina "
                    f"{backup} in EFI.",
                    f"To go back: delete (or rename) the EFI folder and rename {backup} to EFI.")]
    lines += ["", L("Provala avviando da questa chiavetta (menu di avvio del PC, voce UEFI) prima di copiarla "
                    "nella partizione EFI del disco interno.",
                    "Try it by booting from this stick (the PC's boot menu, UEFI entry) before copying it to "
                    "the internal disk's EFI partition.")]
    return "\n".join(lines) + "\n"


def install(new_efi: Path, root: Path, kind: str, day: str = "") -> dict:
    """Copia la cartella EFI completa ``new_efi`` nella partizione montata in ``root``. Mai eccezioni.

    ``efi``: diventa root/EFI; quella che c'era viene prima rinominata EFI.prima-di-HackMate-AAAAMMGG.
    ``folder``: va in root/HackMate-EFI-AAAAMMGG/EFI.
    {'ok', 'error', 'dest': percorso relativo, 'backup': nome o '', 'need', 'free'}"""
    day = day or today()
    res = {"ok": False, "error": "", "dest": "", "backup": "", "need": 0, "free": None}
    if kind not in KINDS:
        res["error"] = L("Destinazione non valida.", "Invalid destination.")
        return res
    missing = missing_parts(new_efi)
    if missing:
        res["error"] = L(f"La EFI preparata non è completa (manca {', '.join(missing)}): non la scrivo.",
                         f"The prepared EFI is not complete ({', '.join(missing)} missing): I do not write it.")
        return res
    free, cluster = free_bytes(root)
    need = tree_bytes(new_efi, cluster) + MARGIN
    res["need"], res["free"] = need, free
    if free is not None and free < need:
        res["error"] = L(f"Spazio insufficiente: servono {mb(need)}, liberi {mb(free)}. Non ho scritto nulla. "
                         "Libera spazio sulla chiavetta (la EFI di prima resta: si sposta, non si cancella) "
                         "oppure usa un'altra chiavetta.",
                         f"Not enough space: {mb(need)} needed, {mb(free)} free. Nothing was written. "
                         "Free some space on the stick (the old EFI stays: it is moved, not deleted) "
                         "or use another stick.")
        return res
    want = manifest(new_efi)
    if kind == "folder":
        folder = root / free_name(root, FOLDER_PREFIX + day)
        try:
            folder.mkdir()
            copy_tree(new_efi, folder / "EFI")
            if manifest(folder / "EFI") != want:
                raise OSError("copia diversa dall'originale")
            (folder / NOTE_NAME).write_text(note_text(f"{folder.name}/EFI", "", day), encoding="utf-8")
        except OSError as exc:
            hs.log(f"solo EFI copia in {folder}: {exc}")
            shutil.rmtree(folder, ignore_errors=True)
            res["error"] = L("Copia non riuscita (chiavetta piena, tolta o protetta da scrittura?). "
                             "Ho tolto la cartella a metà.",
                             "The copy failed (stick full, unplugged or write-protected?). "
                             "I removed the half-written folder.")
            return res
        res.update(ok=True, dest=f"{folder.name}/EFI")
        return res

    tmp = root / TMP_NAME
    shutil.rmtree(tmp, ignore_errors=True)          # resto di un tentativo interrotto: è nostro
    try:
        copy_tree(new_efi, tmp)
        if manifest(tmp) != want:
            raise OSError("copia diversa dall'originale")
    except OSError as exc:
        hs.log(f"solo EFI copia: {exc}")
        shutil.rmtree(tmp, ignore_errors=True)
        res["error"] = L("Copia non riuscita (chiavetta piena, tolta o protetta da scrittura?). "
                         "La EFI che c'era non è stata toccata.",
                         "The copy failed (stick full, unplugged or write-protected?). "
                         "The EFI that was there was not touched.")
        return res
    old = find_dir(root, "EFI")
    backup = None
    if old is not None:
        backup = root / free_name(root, BACKUP_PREFIX + day)
        try:
            old.rename(backup)
        except OSError as exc:
            hs.log(f"solo EFI rinomina {old}: {exc}")
            shutil.rmtree(tmp, ignore_errors=True)
            res["error"] = L("Non riesco a spostare da parte la EFI che c'era: non ho cambiato nulla.",
                             "The EFI that was there could not be moved aside: nothing was changed.")
            return res
    try:
        tmp.rename(root / "EFI")
    except OSError as exc:
        hs.log(f"solo EFI rinomina nuova: {exc}")
        if backup is not None:
            try:
                backup.rename(root / old.name)
            except OSError as exc2:
                hs.log(f"solo EFI ripristino: {exc2}")
        shutil.rmtree(tmp, ignore_errors=True)
        res["error"] = L("Non riesco a mettere la EFI nuova al suo posto: ho rimesso quella di prima.",
                         "The new EFI could not be put in place: I put the old one back.")
        return res
    try:
        (root / NOTE_NAME).write_text(note_text("EFI", backup.name if backup else "", day), encoding="utf-8")
    except OSError as exc:
        hs.log(f"solo EFI nota: {exc}")
    res.update(ok=True, dest="EFI", backup=backup.name if backup else "")
    return res


# --------------------------------------------------------------------------
# HackMate: aggiornamento, bridge.py, --doctor
# --------------------------------------------------------------------------

def _hackmate_env() -> dict:
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)          # i moduli della guida non devono finire dentro HackMate
    env.setdefault("HOME", "/root")
    return env


def update_hackmate(timeout: int = 300) -> bool:
    """Aggiorna HackMate all'ultima versione, come prima di avviarlo (hml-run-hackmate --update-only)."""
    if not os.access(RUN_HACKMATE, os.X_OK):
        return False
    rc, out = hs.run([RUN_HACKMATE, "--update-only"], timeout=timeout)
    hs.log("solo EFI, aggiornamento di HackMate: " + " ".join(out.split())[:300])
    return rc == 0


class BridgeError(Exception):
    pass


class Bridge:
    """Client di src/bridge.py di HackMate: una richiesta JSON per riga, risposte e notifiche
    ("progress", "log") riga per riga. Le righe che non sono JSON vanno nel registro."""

    def __init__(self, hm: Path = HM, python: str = "python3", argv: list[str] | None = None) -> None:
        cmd = argv or [python, "-u", str(hm / "src" / "bridge.py")]
        self._err = open(hs.RUN / "solo-efi-bridge.log", "a", encoding="utf-8")  # noqa: SIM115
        try:
            self.proc = subprocess.Popen(cmd, cwd=str(hm), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=self._err, text=True, bufsize=1, errors="replace",
                                         env=_hackmate_env())
        except OSError as exc:
            self._err.close()
            raise BridgeError(L(f"HackMate non parte: {exc}", f"HackMate does not start: {exc}")) from exc
        self._id = 0

    def call(self, method: str, params: dict | None = None, on_event=None):
        self._id += 1
        rid = self._id
        try:
            self.proc.stdin.write(json.dumps({"id": rid, "method": method, "params": params or {}}) + "\n")
            self.proc.stdin.flush()
        except (OSError, ValueError) as exc:
            raise BridgeError(L("HackMate si è chiuso all'improvviso.", "HackMate closed unexpectedly.")) from exc
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise BridgeError(L("HackMate si è chiuso all'improvviso (dettagli in solo-efi-bridge.log).",
                                    "HackMate closed unexpectedly (details in solo-efi-bridge.log)."))
            try:
                msg = json.loads(line)
            except ValueError:
                hs.log("solo EFI, HackMate: " + line.strip()[:300])
                continue
            if not isinstance(msg, dict):
                continue
            if msg.get("method") == "fatal":
                raise BridgeError(str(msg.get("data") or "fatal"))
            if "method" in msg:
                if msg.get("request_id") == rid and on_event is not None:
                    on_event(str(msg["method"]), msg.get("data") or {})
                continue
            if msg.get("id") == rid:
                if "error" in msg:
                    raise BridgeError(str(msg["error"]))
                return msg.get("result")

    def close(self) -> None:
        try:
            if self.proc.stdin:
                self.proc.stdin.close()
            self.proc.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            self.proc.kill()
        finally:
            self._err.close()


def load_profile(bridge: Bridge) -> dict:
    """Il profilo hardware per HackMate: quello corretto dalla sonda (spec.json) se la guida l'ha
    preparato e non è stato spento, come quando si avvia HackMate; altrimenti la scansione di HackMate."""
    if hs.corrections_enabled():
        return (bridge.call("hardware.load_spec", {"path": str(hs.SPEC)}) or {}).get("profile") or {}
    return bridge.call("hardware.scan") or {}


def gather(bridge: Bridge) -> dict:
    """Ciò che serve per le domande: profilo, versioni di macOS adatte, se chiedere della seconda
    scheda video. {'profile', 'versions': [{'name','version','major','slug',...}], 'dgpu': bool}"""
    profile = load_profile(bridge)
    vers = (bridge.call("recovery.compatible_versions", {
        "cpu_gen": profile.get("cpu_generation", 0), "gpu_vendor": profile.get("gpu_vendor", ""),
        "cpu_vendor": profile.get("cpu_vendor", "intel"), "cpu_codename": profile.get("cpu_codename", ""),
        "gpu_name": profile.get("gpu_name", ""), "cpu_name": profile.get("cpu_name", ""),
    }) or {}).get("versions") or []
    dgpu = bool((bridge.call("hardware.needs_dgpu_prompt", {"profile": profile}) or {}).get("needed"))
    return {"profile": profile, "versions": vers, "dgpu": dgpu}


def build_params(info: dict, answers: dict, out: Path) -> dict:
    """I parametri di build.run per la modalità «Don't have USB» di HackMate (device "local")."""
    version = info["versions"][answers.get("version", 0)]
    return {
        "profile": info["profile"], "macos_version": version, "device": "local",
        "local_output_path": str(out), "confirm_phrase": "WRITE local",
        "wifi_kext_mode": answers.get("wifi", "itlwm"), "disable_dgpu": bool(answers.get("dgpu")),
        "dual_boot": answers.get("dual", ""),
        # Menu di avvio di testo, come quello «classico» di HackMate: quello grafico su un computer vero
        # ha lasciato lo schermo nero (vedi hmlcorrezioni).
        "hackmate_core": False,
    }


def build(bridge: Bridge, info: dict, answers: dict, on_event=None) -> dict:
    """Fa costruire a HackMate la sola EFI in STAGING/nuova. {'ok', 'efi': Path, 'result', 'error'}"""
    out = STAGING / "nuova"
    shutil.rmtree(STAGING, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    try:
        result = bridge.call("build.run", build_params(info, answers, out), on_event) or {}
    except BridgeError as exc:
        return {"ok": False, "efi": out / "EFI", "result": {}, "error": str(exc)}
    efi = Path(result.get("efi_path") or out / "EFI")
    missing = missing_parts(efi)
    if missing:
        return {"ok": False, "efi": efi, "result": result,
                "error": L(f"HackMate ha finito, ma nella EFI manca {', '.join(missing)} (download non riuscito?).",
                           f"HackMate finished, but the EFI lacks {', '.join(missing)} (failed download?).")}
    return {"ok": True, "efi": efi, "result": result, "error": ""}


_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_MARKS = {"✗": "critical", "⚠": "warn", "ℹ": "info", "✓": "ok"}


def parse_doctor(text: str) -> dict:
    """Il rapporto di ``hackmate.py --doctor``: [(livello, titolo, dettaglio)] e i conteggi."""
    items: list[list[str]] = []
    for line in _ANSI.sub("", text).splitlines():
        if line.startswith("  ") and not line.startswith("    ") and len(line) > 3 and line[2] in _MARKS \
                and line[3:4] == " ":
            items.append([_MARKS[line[2]], line[4:].strip(), ""])
        elif line.startswith("    ") and items and line.strip():
            items[-1][2] = (items[-1][2] + " " + line.strip()).strip()
    counts = {k: 0 for k in ("critical", "warn", "info", "ok")}
    for level, _, _ in items:
        counts[level] += 1
    return {"items": [tuple(i) for i in items], "counts": counts}


def run_doctor(efi: Path, timeout: int = 120) -> dict:
    """``python3 src/hackmate.py --doctor <EFI>``: il controllo di HackMate, solo lettura, in inglese.
    {'ran': bool, 'rc', 'text', 'items', 'counts'}"""
    script = HM / "src" / "hackmate.py"
    if not script.is_file():
        return {"ran": False, "rc": None, "text": "", "items": [], "counts": {}}
    try:
        proc = subprocess.run(["python3", str(script), "--doctor", str(efi)], cwd=str(HM), capture_output=True,
                              text=True, timeout=timeout, errors="replace", env=_hackmate_env(), check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        hs.log(f"solo EFI --doctor: {exc}")
        return {"ran": False, "rc": None, "text": "", "items": [], "counts": {}}
    text = _ANSI.sub("", proc.stdout or "")
    parsed = parse_doctor(text)
    if proc.returncode not in (0, 1) or not parsed["items"]:
        hs.log(f"solo EFI --doctor rc={proc.returncode}: {(proc.stderr or '')[-500:]}")
    return {"ran": bool(parsed["items"]), "rc": proc.returncode, "text": text.strip("\n"), **parsed}


# --------------------------------------------------------------------------
# I due lavori della schermata
# --------------------------------------------------------------------------

def write_to(target: dict, kind: str, new_efi: Path, macos: str = "", wifi: str = "itlwm", day: str = "",
             fix=None) -> dict:
    """Scrive la EFI preparata sulla destinazione scelta, poi la ricontrolla (kext e --doctor).

    ``fix(oc_dir)`` corregge la EFI in memoria prima della copia (hmlcorrezioni); None per non farlo.
    {'ok','error','part','dest','backup','identity','fixes','kexts','kext_check','doctor','acpi','need','free'}"""
    part = target.get("part", "")
    res = {"ok": False, "error": "", "part": part, "dest": "", "backup": "", "identity": {"state": "none"},
           "fixes": None, "kexts": None, "kext_check": {}, "doctor": {}, "acpi": 0, "need": 0, "free": None}
    allowed = ("vfat",) if kind == "efi" else ("vfat", "exfat")
    actual = fstype_of(part)
    if actual not in allowed:
        res["error"] = (L(f"{part} non è FAT32 ({actual or 'tipo sconosciuto'}): il firmware del PC avvia "
                          "OpenCore solo da una partizione FAT32. Scegli un'altra partizione, oppure "
                          "«In una cartella nuova».",
                          f"{part} is not FAT32 ({actual or 'unknown type'}): the PC firmware only boots "
                          "OpenCore from a FAT32 partition. Pick another partition, or \"In a new folder\".")
                        if kind == "efi" else
                        L(f"{part} non è FAT32 né exFAT ({actual or 'tipo sconosciuto'}): non ci scrivo.",
                          f"{part} is neither FAT32 nor exFAT ({actual or 'unknown type'}): I do not write there."))
        return res
    ok, why = mount(part, MNT_WRITE, actual, readonly=False)
    if not ok:
        res["error"] = why
        return res
    try:
        if kind == "efi":
            old = find_dir(MNT_WRITE, "EFI")
            old_oc = find_dir(old, "OC") if old else None
            cfg = old_oc / "config.plist" if old_oc else None
            res["identity"] = keep_identity(new_efi / "OC" / "config.plist",
                                            read_identity(cfg) if cfg and cfg.is_file() else {})
        if fix is not None:
            try:
                res["fixes"] = fix(new_efi / "OC")
            except Exception as exc:  # noqa: BLE001 - un aiuto in più: non deve fermare la scrittura
                hs.log(f"solo EFI correzioni: {type(exc).__name__}: {exc}")
        inst = install(new_efi, MNT_WRITE, kind, day)
        res.update(error=inst["error"], dest=inst["dest"], backup=inst["backup"], need=inst["need"],
                   free=inst["free"])
        if inst["ok"]:
            written = MNT_WRITE / inst["dest"]
            res["kexts"] = hs.list_kexts(written / "OC" / "Kexts")
            try:
                res["acpi"] = sum(1 for f in (written / "OC" / "ACPI").iterdir() if f.suffix.lower() == ".aml")
            except OSError:
                res["acpi"] = 0
            res["doctor"] = run_doctor(written)
            res["ok"] = True
    finally:
        umount(MNT_WRITE)
    res["kext_check"] = hs.check_kexts(res["kexts"], build={"wifi": wifi}) if res["ok"] else {}
    hs.log(f"solo EFI su {part} ({kind}): ok={res['ok']} dest={res['dest']} copia={res['backup']} "
           f"identità={res['identity'].get('state')} {res['error']}")
    return res


def check_existing(part: str) -> dict:
    """Controlla una EFI già esistente senza scrivere nulla: monta la partizione in sola lettura,
    esegue ``hackmate.py --doctor`` e il controllo dei kext della guida, poi smonta.

    {'ok','error','part','efi': percorso, 'opencore': bool, 'kexts', 'kext_check', 'doctor', 'model', 'other'}"""
    res = {"ok": False, "error": "", "part": part, "efi": "", "opencore": False, "kexts": None,
           "kext_check": {}, "doctor": {}, "model": "", "other": []}
    actual = fstype_of(part)
    if actual != "vfat":
        res["error"] = L(f"{part} non è FAT32 ({actual or 'tipo sconosciuto'}): una partizione EFI è sempre FAT32.",
                         f"{part} is not FAT32 ({actual or 'unknown type'}): an EFI partition is always FAT32.")
        return res
    ok, why = mount(part, MNT_READ, "vfat", readonly=True)
    if not ok:
        res["error"] = why
        return res
    try:
        efi = find_dir(MNT_READ, "EFI")
        if efi is None:
            res["error"] = L("Su questa partizione non c'è una cartella EFI.", "This partition has no EFI folder.")
            return res
        res["efi"] = "/" + efi.name
        oc = find_dir(efi, "OC")
        try:
            res["other"] = sorted(c.name for c in efi.iterdir() if c.is_dir() and c.name.lower() not in ("oc", "boot"))
        except OSError:
            pass
        if oc is None:
            res["error"] = L("C'è una cartella EFI, ma non contiene OpenCore (cartella OC): forse è di Windows o di "
                             "Linux. Non c'è niente da controllare.",
                             "There is an EFI folder, but it does not hold OpenCore (OC folder): it may belong to "
                             "Windows or Linux. There is nothing to check.")
            return res
        res["opencore"] = True
        kdir = find_dir(oc, "Kexts")
        res["kexts"] = hs.list_kexts(kdir) if kdir else []
        cfg = next((p for p in oc.iterdir() if p.is_file() and p.name.lower() == "config.plist"), None)
        if cfg is not None:
            res["model"] = str(read_identity(cfg).get("SystemProductName", ""))
        res["doctor"] = run_doctor(efi)
        res["ok"] = True
    finally:
        umount(MNT_READ, readonly=True)
    res["kext_check"] = hs.check_kexts(res["kexts"], build={})
    hs.log(f"controllo EFI {part}: opencore={res['opencore']} kext={len(res['kexts'] or [])} "
           f"doctor={res['doctor'].get('counts')} {res['error']}")
    return res
