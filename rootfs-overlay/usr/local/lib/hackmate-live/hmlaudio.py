"""Audio sperimentale per macOS Tahoe: IOAudioHDA al posto di AppleALC.

In macOS Tahoe (26) Apple ha tolto AppleHDA, il driver su cui si appoggia
AppleALC: con la configurazione di HackMate l'audio integrato resta muto.
IOAudioHDA (https://github.com/chris1111/IOAudioHDA, GPL-3.0, di chris1111)
comanda direttamente il controller audio e legge dal codec come sono
collegati altoparlanti, cuffie e microfono: niente AppleALC, niente layout.

Questo modulo, su richiesta esplicita, modifica la chiavetta preparata da
HackMate come indica l'autore di IOAudioHDA:

* copia IOAudioHDA.kext in EFI/OC/Kexts e lo aggiunge in Kernel -> Add;
* disattiva (Enabled = false, senza cancellarli) i driver che non vanno
  usati insieme: AppleALC, SimpleHDA, VoodooHDA, HDAUniversal;
* commenta layout-id nelle DeviceProperties (diventa #layout-id, che
  OpenCore ignora) e toglie alcid= dagli argomenti di avvio.

Prima di cambiare config.plist ne salva una copia identica accanto
(BACKUP): ``revert`` la rimette al suo posto. La versione è fissa e il file
scaricato viene controllato con la sua impronta SHA-256.
"""

from __future__ import annotations

import hashlib
import os
import plistlib
import re
import shutil
import zipfile
from pathlib import Path

import hmlsys as hs
from hmli18n import L

VERSION = "1.0.3"
PROJECT = "https://github.com/chris1111/IOAudioHDA"
URL = f"{PROJECT}/releases/download/v{VERSION}/IOAudioHDA-{VERSION}.zip"
SHA256 = "3f0ca923bfee08b8591b46d8eb6aa02c2f49a1efe60e7111d933e2548366f2bf"
BUNDLE_ID = "com.chris1111.IOAudioHDA"
KEXT = "IOAudioHDA.kext"
# The README's "Do not use with" list.
CONFLICTS = ("AppleALC.kext", "SimpleHDA.kext", "VoodooHDA.kext", "HDAUniversal.kext")
BACKUP = "config.plist.prima-di-IOAudioHDA"
def _work() -> Path:
    return hs.RUN / "ioaudiohda"

MAX_KEXT_BYTES = 16 * 1024 * 1024

_ALCID = re.compile(r"(^|\s)alcid=\S*")

# Mach-O: 64-bit magic, x86_64, MH_KEXT_BUNDLE
_MH_MAGIC_64 = 0xFEEDFACF
_CPU_X86_64 = 0x01000007
_MH_KEXT_BUNDLE = 0xB


# --------------------------------------------------------------------------
# config.plist (pure functions)
def _entries(cfg: dict) -> list:
    add = ((cfg.get("Kernel") or {}).get("Add"))
    return add if isinstance(add, list) else []


def _boot_args(cfg: dict) -> str | None:
    nv = (((cfg.get("NVRAM") or {}).get("Add") or {}).get("7C436110-AB2A-4BBB-A880-FE41995C9F82") or {})
    value = nv.get("boot-args")
    return value if isinstance(value, str) else None


def is_patched(cfg: dict) -> bool:
    """IOAudioHDA attivo e nessun driver in conflitto attivo."""
    entries = [e for e in _entries(cfg) if isinstance(e, dict)]
    ours = any(e.get("BundlePath") == KEXT and e.get("Enabled") for e in entries)
    clash = any(e.get("BundlePath") in CONFLICTS and e.get("Enabled") for e in entries)
    return ours and not clash


def uses_applealc(cfg: dict) -> bool:
    return any(isinstance(e, dict) and e.get("BundlePath") == "AppleALC.kext" and e.get("Enabled")
               for e in _entries(cfg))


def patch_config(cfg: dict) -> list[str]:
    """Modifica ``cfg`` per IOAudioHDA e restituisce l'elenco delle modifiche."""
    changes: list[str] = []
    kernel = cfg.setdefault("Kernel", {})
    add = kernel.get("Add")
    if not isinstance(add, list):
        add = kernel["Add"] = []
    for e in add:
        if isinstance(e, dict) and e.get("BundlePath") in CONFLICTS and e.get("Enabled"):
            e["Enabled"] = False
            changes.append(f"Kernel/Add: {e['BundlePath']} disattivato")
    ours = next((e for e in add if isinstance(e, dict) and e.get("BundlePath") == KEXT), None)
    if ours is None:
        add.append({
            "Arch": "x86_64",
            "BundlePath": KEXT,
            "Comment": f"IOAudioHDA {VERSION} (HD Audio without AppleALC), added by HackMate-Live",
            "Enabled": True,
            "ExecutablePath": "Contents/MacOS/IOAudioHDA",
            "MaxKernel": "",
            "MinKernel": "",
            "PlistPath": "Contents/Info.plist",
        })
        changes.append(f"Kernel/Add: {KEXT} aggiunto")
    elif not ours.get("Enabled"):
        ours["Enabled"] = True
        changes.append(f"Kernel/Add: {KEXT} attivato")
    props = ((cfg.get("DeviceProperties") or {}).get("Add") or {})
    if isinstance(props, dict):
        for path, dev in props.items():
            if isinstance(dev, dict) and "layout-id" in dev:
                value = dev.pop("layout-id")
                dev.setdefault("#layout-id", value)
                changes.append(f"DeviceProperties/{path}: layout-id -> #layout-id")
    args = _boot_args(cfg)
    if args is not None and _ALCID.search(args):
        new = " ".join(_ALCID.sub(" ", args).split())
        cfg["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]["boot-args"] = new
        changes.append("boot-args: alcid tolto")
    return changes


def dumps(cfg: dict) -> bytes:
    """Come la scrive HackMate (plistlib, XML, chiavi nel loro ordine)."""
    return plistlib.dumps(cfg, fmt=plistlib.FMT_XML, sort_keys=False)


# --------------------------------------------------------------------------
# The download
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_kext(kext: Path) -> str:
    """'' se è proprio IOAudioHDA per x86_64, altrimenti il motivo."""
    try:
        info = plistlib.loads((kext / "Contents/Info.plist").read_bytes())
    except (OSError, ValueError, plistlib.InvalidFileException):
        return "Info.plist illeggibile"
    if not isinstance(info, dict) or info.get("CFBundleIdentifier") != BUNDLE_ID:
        return "identificativo inatteso"
    exe = kext / "Contents/MacOS" / str(info.get("CFBundleExecutable") or "")
    try:
        head = exe.read_bytes()[:16]
    except OSError:
        return "eseguibile mancante"
    if len(head) < 16:
        return "eseguibile troppo corto"
    magic, cpu, _sub, ftype = (int.from_bytes(head[i:i + 4], "little") for i in (0, 4, 8, 12))
    if magic != _MH_MAGIC_64 or cpu != _CPU_X86_64 or ftype != _MH_KEXT_BUNDLE:
        return "non è un kext x86_64"
    return ""


def extract(zip_path: Path, dest: Path) -> Path:
    """Estrae soltanto IOAudioHDA.kext, rifiutando percorsi assoluti, '..' e
    collegamenti. Restituisce il percorso del kext estratto."""
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    total = 0
    with zipfile.ZipFile(zip_path) as zf:
        for item in zf.infolist():
            parts = Path(item.filename).parts
            if item.filename.startswith(("/", "\\")) or ".." in parts or "\\" in item.filename:
                raise ValueError(f"percorso non ammesso nell'archivio: {item.filename}")
            if KEXT not in parts:
                continue
            if (item.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError(f"collegamento non ammesso nell'archivio: {item.filename}")
            rel = Path(*parts[parts.index(KEXT):])
            total += item.file_size
            if total > MAX_KEXT_BYTES:
                raise ValueError("archivio troppo grande")
            target = dest / rel
            if item.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(item) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
    kext = dest / KEXT
    if not kext.is_dir():
        raise ValueError("IOAudioHDA.kext non è nell'archivio")
    return kext


def fetch(timeout: int = 60) -> tuple[Path | None, str]:
    """Scarica (o riusa, se già scaricato e integro) la versione fissata,
    controlla l'impronta e il kext. (percorso del kext, '') oppure (None, motivo)."""
    work = _work()
    work.mkdir(parents=True, exist_ok=True)
    archive = work / f"IOAudioHDA-{VERSION}.zip"
    if not (archive.is_file() and sha256_file(archive) == SHA256):
        part = work / "download.part"
        rc, out = hs.run(["curl", "-fsSL", "--retry", "2", "--max-time", str(timeout), "-o", str(part), URL],
                         timeout=timeout + 10)
        if rc != 0:
            hs.log(f"ioaudiohda: curl {rc} {out.strip()[:200]}")
            part.unlink(missing_ok=True)
            return None, L("Download non riuscito: serve Internet (cavo o Wi-Fi).",
                           "Download failed: the Internet is needed (cable or Wi-Fi).")
        if sha256_file(part) != SHA256:
            part.unlink(missing_ok=True)
            return None, L("Il file scaricato non corrisponde a quello atteso: non lo uso.",
                           "The downloaded file does not match the expected one: I will not use it.")
        part.replace(archive)
    try:
        kext = extract(archive, work / "kext")
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        hs.log(f"ioaudiohda: {exc}")
        return None, L("L'archivio di IOAudioHDA non è valido.", "The IOAudioHDA archive is not valid.")
    why = check_kext(kext)
    if why:
        hs.log(f"ioaudiohda: {why}")
        return None, L("Il kext scaricato non è quello atteso: non lo uso.",
                       "The downloaded kext is not the expected one: I will not use it.")
    return kext, ""


# --------------------------------------------------------------------------
# The stick
def state_from(oc: Path) -> dict:
    """Situazione dell'audio nella cartella EFI/OC di una chiavetta montata.
    {'readable', 'applealc', 'applied', 'backup'}"""
    res = {"readable": False, "applealc": False, "applied": False, "backup": (oc / BACKUP).is_file()}
    try:
        cfg = plistlib.loads((oc / "config.plist").read_bytes())
    except (OSError, ValueError, plistlib.InvalidFileException):
        return res
    if not isinstance(cfg, dict):
        return res
    res["readable"] = True
    res["applealc"] = uses_applealc(cfg)
    res["applied"] = is_patched(cfg) and (oc / "Kexts" / KEXT / "Contents/Info.plist").is_file()
    return res


def _mount_rw(part: str, mnt: Path) -> bool:
    mnt.mkdir(parents=True, exist_ok=True)
    rc, out = hs.run(["mount", "-t", "vfat", "-o", "rw,utf8", part, str(mnt)], timeout=20)
    if rc != 0:
        hs.log(f"ioaudiohda mount {part}: {out.strip()}")
    return rc == 0


def _umount(mnt: Path) -> None:
    hs.run(["sync"], timeout=60)
    hs.run(["umount", str(mnt)], timeout=30)


def apply(part: str, kext: Path) -> tuple[bool, str]:
    """Installa IOAudioHDA sulla chiavetta di HackMate (partizione ``part``)."""
    if not part.startswith("/dev/"):
        return False, L("Chiavetta non valida.", "Invalid stick.")
    mnt = hs.RUN / "mnt-audio"
    if not _mount_rw(part, mnt):
        return False, L("Non riesco ad aprire la chiavetta in scrittura.", "The stick could not be opened for writing.")
    try:
        oc = mnt / "EFI/OC"
        config = oc / "config.plist"
        try:
            raw = config.read_bytes()
            cfg = plistlib.loads(raw)
        except (OSError, ValueError, plistlib.InvalidFileException):
            return False, L("Non riesco a leggere config.plist sulla chiavetta.",
                            "config.plist on the stick could not be read.")
        if not isinstance(cfg, dict) or not isinstance((cfg.get("Kernel") or {}).get("Add"), list):
            return False, L("config.plist non ha la forma attesa: non lo tocco.",
                            "config.plist does not look as expected: I leave it alone.")
        backup = oc / BACKUP
        if not backup.exists():
            backup.write_bytes(raw)
            if backup.read_bytes() != raw:
                return False, L("Non riesco a salvare la copia di config.plist: non cambio nulla.",
                                "The copy of config.plist could not be saved: I change nothing.")
        dest = oc / "Kexts" / KEXT
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(kext, dest)
        changes = patch_config(cfg)
        data = dumps(cfg)
        config.write_bytes(data)
        check = plistlib.loads(config.read_bytes())
        if not is_patched(check) or check_kext(dest):
            config.write_bytes(raw)
            return False, L("La verifica dopo la scrittura non è riuscita: ho rimesso config.plist com'era.",
                            "The check after writing failed: config.plist is back as it was.")
        hs.log("ioaudiohda: " + "; ".join(changes))
    except OSError as exc:
        hs.log(f"ioaudiohda apply: {exc}")
        return False, L("Scrittura sulla chiavetta non riuscita.", "Writing to the stick failed.")
    finally:
        _umount(mnt)
    return True, L(f"IOAudioHDA {VERSION} è sulla chiavetta. La configurazione di HackMate è salvata in "
                   f"EFI/OC/{BACKUP}.",
                   f"IOAudioHDA {VERSION} is on the stick. HackMate's configuration is saved in EFI/OC/{BACKUP}.")


def revert(part: str) -> tuple[bool, str]:
    """Rimette la configurazione di HackMate e toglie IOAudioHDA.kext."""
    if not part.startswith("/dev/"):
        return False, L("Chiavetta non valida.", "Invalid stick.")
    mnt = hs.RUN / "mnt-audio"
    if not _mount_rw(part, mnt):
        return False, L("Non riesco ad aprire la chiavetta in scrittura.", "The stick could not be opened for writing.")
    try:
        oc = mnt / "EFI/OC"
        backup = oc / BACKUP
        if not backup.is_file():
            return False, L("Non trovo la copia della configurazione di HackMate.",
                            "HackMate's saved configuration was not found.")
        raw = backup.read_bytes()
        plistlib.loads(raw)
        (oc / "config.plist").write_bytes(raw)
        if (oc / "config.plist").read_bytes() != raw:
            return False, L("Ripristino non riuscito.", "The restore failed.")
        backup.unlink()
        shutil.rmtree(oc / "Kexts" / KEXT, ignore_errors=True)
    except (OSError, ValueError, plistlib.InvalidFileException) as exc:
        hs.log(f"ioaudiohda revert: {exc}")
        return False, L("Ripristino non riuscito.", "The restore failed.")
    finally:
        _umount(mnt)
    return True, L("La chiavetta ha di nuovo la configurazione audio di HackMate (AppleALC).",
                   "The stick has HackMate's audio configuration (AppleALC) again.")


def offer(stick: dict, chosen: str, advice: dict) -> str:
    """Cosa proporre nella schermata finale: 'offer' (provare IOAudioHDA),
    'applied' (è già sulla chiavetta) oppure 'none'.

    Si propone solo con Tahoe (26) o successivo scelto in HackMate e un codec
    audio integrato riconosciuto (il limite 'macos-audio' del consiglio): con
    AppleALC, o senza alcun driver audio quando HackMate non ha un layout per
    quel codec, in Tahoe l'audio integrato resta comunque muto."""
    state = (stick or {}).get("audio") or {}
    if not state.get("readable"):
        return "none"
    if state.get("applied"):
        return "applied"
    tahoe = hs._version_key(chosen or "") >= (26,)
    codec = any(isinstance(r, dict) and r.get("id") == "macos-audio" for r in (advice or {}).get("reasons") or [])
    return "offer" if tahoe and codec else "none"
