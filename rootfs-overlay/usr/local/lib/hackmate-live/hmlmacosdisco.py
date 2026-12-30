"""Il disco di macOS installato, aperto dalla live: per il terminale di root dell'installatore grafico e per il menu F9.

Cerca sui dischi le partizioni APFS (e HFS+) e le apre IN SOLA LETTURA sotto /mnt/macos/PARTIZIONE:

    /mnt/macos/nvme0n1p2/Sistema   il volume con /System (in macOS 27 di HackMate è uno solo, con dentro anche gli Utenti)
    /mnt/macos/nvme0n1p2/Dati      il volume dei dati (Utenti in Dati/Users)

APFS si legge con apfs-fuse (pacchetto di Alpine, sempre in sola lettura); HFS+ con il modulo hfsplus del kernel (-o ro).
Linux non ha un modo sicuro per scrivere su APFS come su un disco normale: «Permetti la scrittura» (con una conferma
esplicita) accende il comando hml-macos-scrivi, che cambia un file alla volta con «anathema-media apfs-edit» (lo stesso
attrezzo con cui la live scrive nel volume di macOS 27), solo nei volumi che apfs-edit accetta: non cifrati, non sigillati,
senza istantanee. I programmi di macOS non si possono eseguire da Linux (niente chroot): si leggono e si cambiano solo file.

Lo stato (che cosa è aperto, se la scrittura è permessa) sta in /run/hml/macos-disco.json, solo di root: lo legge
hml-macos-scrivi. Tutto si chiude con chiudi() (il servizio lo fa quando esce).
"""

from __future__ import annotations

import json
import os
import plistlib
import re
import subprocess
from pathlib import Path

import hmlsys as hs
from hmli18n import L

BASE = Path(os.environ.get("HML_MACOS_BASE", "/mnt/macos"))
STATE = Path(os.environ.get("HML_MACOS_STATO", str(hs.RUN / "macos-disco.json")))
GPT_APFS = "7c3457ef-0000-11aa-aa11-00306543ecac"
GPT_HFS = "48465300-0000-11aa-aa11-00306543ecac"
MAX_VOLUMI = 8                 # un contenitore APFS di macOS ne ha di solito 5-6 (Sistema, Dati, Preboot, Recovery, VM...)
AM_PERCORSI = ("/work/metal/anathema-media", "/work/kci/src/target/release/anathema-media",
               "/work/src/target/release/anathema-media")


def _run(cmd: list[str], timeout: float = 30) -> tuple[int, str]:
    """Come hs.run, ma senza terminale e senza stdin: apfs-fuse con un volume cifrato chiederebbe la password e resterebbe
    fermo per sempre; così finisce subito con un errore."""
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
                           timeout=timeout, start_new_session=True, check=False)
        return p.returncode, p.stdout + p.stderr
    except FileNotFoundError:
        return 127, f"{cmd[0]}: non trovato"
    except subprocess.TimeoutExpired:
        return 124, f"{cmd[0]}: tempo scaduto"
    except OSError as exc:
        return 126, str(exc)


class Disco:
    """Apre e chiude i volumi di macOS. run, base e stato si cambiano nei test."""

    def __init__(self, run=None, base: Path | None = None, stato: Path | None = None, prova: bool | None = None):
        self.run = run or _run
        self.base = Path(base or BASE)
        self.stato_file = Path(stato or STATE)
        self.prova = (os.environ.get("HML_INSTALLATORE_PROVA") == "1") if prova is None else prova

    # -- stato ------------------------------------------------------------------------------------
    def stato(self) -> dict:
        try:
            dati = json.loads(self.stato_file.read_text(encoding="utf-8"))
            if isinstance(dati, dict):
                dati.setdefault("volumi", [])
                dati.setdefault("scrittura", False)
                return dati
        except (OSError, ValueError):
            pass
        return {"volumi": [], "scrittura": False}

    def _salva(self, dati: dict) -> None:
        self.stato_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.stato_file.with_name(self.stato_file.name + ".nuovo")
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(dati, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.stato_file)

    def _montati(self) -> set[str]:
        return {line.split()[1].replace("\\040", " ") for line in hs.read("/proc/mounts").splitlines() if len(line.split()) > 1}

    # -- ricerca ----------------------------------------------------------------------------------
    def partizioni(self) -> list[dict]:
        """Le partizioni APFS e HFS+ di tutti i dischi, tranne quella della live: [{dev, fs, disco, misura, etichetta}]."""
        rc, out = self.run(["lsblk", "-J", "-b", "-o", "PATH,NAME,TYPE,FSTYPE,PARTTYPE,SIZE,LABEL,PKNAME"], 20)
        try:
            coda = list(json.loads(out)["blockdevices"]) if rc == 0 else []
        except (ValueError, KeyError, TypeError):
            return []
        boot = hs.boot_disk()
        trovate = []
        while coda:
            d = coda.pop(0)
            coda += d.get("children") or []
            dev = str(d.get("path") or "")
            fs = str(d.get("fstype") or "")
            pt = str(d.get("parttype") or "").lower()
            if d.get("type") != "part" or not re.fullmatch(r"/dev/[\w.-]+", dev) or (boot and d.get("pkname") == boot):
                continue
            tipo = "apfs" if fs == "apfs" or (not fs and pt == GPT_APFS) else "hfsplus" if fs == "hfsplus" or pt == GPT_HFS else ""
            if tipo:
                trovate.append({"dev": dev, "fs": tipo, "disco": d.get("pkname") or "", "misura": int(d.get("size") or 0),
                                "etichetta": d.get("label") or ""})
        return trovate

    @staticmethod
    def classifica(cartella: Path) -> tuple[str, str]:
        """(tipo, versione) dal contenuto: «sistema» (c'è /System/Library/CoreServices), «dati» (c'è /Users o /private
        senza /System), «sistema-dati» (tutti e due, come macOS 27 di HackMate) o «» (Preboot, Recovery, VM...)."""
        def c(*p: str) -> bool:
            try:
                return (cartella.joinpath(*p)).is_dir()
            except OSError:
                return False
        sistema = c("System", "Library", "CoreServices")
        dati = c("Users") or (c("private", "var") and not c("System"))
        versione = ""
        if sistema:
            try:
                with open(cartella / "System/Library/CoreServices/SystemVersion.plist", "rb") as f:
                    v = plistlib.load(f)
                versione = f"{v.get('ProductName', 'macOS')} {v.get('ProductVersion', '')}".strip()
            except Exception:  # noqa: BLE001 - la versione è solo un'informazione in più
                versione = ""
        if sistema and c("Users") and any(p.name != "Shared" for p in _lista(cartella / "Users")):
            return "sistema-dati", versione
        if sistema:
            return "sistema", versione
        return ("dati" if dati else ""), versione

    # -- apertura ---------------------------------------------------------------------------------
    def _monta_uno(self, part: dict, indice: int, dove: Path) -> tuple[bool, str]:
        dove.mkdir(parents=True, exist_ok=True)
        if part["fs"] == "apfs":
            rc, out = self.run(["apfs-fuse", "-v", str(indice), "-o", "ro,allow_other", part["dev"], str(dove)], 40)
        else:
            rc, out = self.run(["mount", "-t", "hfsplus", "-o", "ro", part["dev"], str(dove)], 40)
        if rc != 0:
            try:
                dove.rmdir()
            except OSError:
                pass
        return rc == 0, out

    def _smonta(self, dove: Path) -> None:
        rc, _ = self.run(["fusermount3", "-u", "-z", str(dove)], 20)
        if rc != 0:
            self.run(["umount", "-l", str(dove)], 20)
        try:
            dove.rmdir()
        except OSError:
            pass

    def apri(self) -> dict:
        """Apre in sola lettura tutti i volumi di macOS che trova. {ok, volumi, cartella, messaggio, problemi}."""
        if self.stato()["volumi"]:
            self.chiudi()
        parti = self.partizioni()
        if not parti:
            return {"ok": False, "trovato": False, "volumi": [], "cartella": "", "problemi": [],
                    "messaggio": L("Nessun macOS trovato sui dischi (nessuna partizione APFS o HFS+).",
                                   "No macOS found on the disks (no APFS or HFS+ partition).")}
        volumi, problemi = [], []
        if any(p["fs"] == "apfs" for p in parti):
            self.run(["modprobe", "fuse"], 15)          # /dev/fuse per apfs-fuse (di solito il kernel lo carica da sé)
        prova = self.base / ".prova"
        for part in parti:
            nome = Path(part["dev"]).name
            indici = range(MAX_VOLUMI) if part["fs"] == "apfs" else range(1)
            visti = letti = 0
            for i in indici:
                ok, out = self._monta_uno(part, i, prova)
                if not ok:
                    if re.search(r"(?i)encrypt|password|passphrase|cifrat", out):
                        problemi.append(L(f"{part['dev']}, volume {i}: è cifrato (FileVault), serve la password: "
                                          f"apfs-fuse -v {i} -r PASSWORD {part['dev']} CARTELLA",
                                          f"{part['dev']}, volume {i}: encrypted (FileVault), the password is needed: "
                                          f"apfs-fuse -v {i} -r PASSWORD {part['dev']} FOLDER"))
                    elif i == 0:
                        problemi.append(f"{part['dev']}: {(out.strip().splitlines() or ['?'])[-1][:200]}")
                    continue
                letti += 1
                tipo, versione = self.classifica(prova)
                self._smonta(prova)
                if not tipo:
                    continue
                visti += 1
                etichetta = {"sistema": "Sistema", "dati": "Dati", "sistema-dati": "Sistema"}[tipo]
                dove = self.base / nome / etichetta
                if any(v["dove"] == str(dove) for v in volumi):
                    dove = self.base / nome / f"{etichetta}-{i}"
                ok, out = self._monta_uno(part, i, dove)
                if not ok:
                    problemi.append(f"{part['dev']} volume {i}: {(out.strip().splitlines() or ['?'])[-1][:200]}")
                    continue
                volumi.append({"dev": part["dev"], "fs": part["fs"], "indice": i, "tipo": tipo, "versione": versione,
                               "dove": str(dove), "utenti": _utenti(dove, tipo), "nome_volume": "", "scrivibile": False})
            if not visti and letti:
                problemi.append(L(f"{part['dev']}: {letti} volumi letti, nessuno con un macOS (mancano System e Users)",
                                  f"{part['dev']}: {letti} volumes read, none with a macOS (no System or Users)"))
            elif not visti and not any(part["dev"] in p for p in problemi):
                problemi.append(L(f"{part['dev']}: nessun volume di macOS leggibile", f"{part['dev']}: no readable macOS volume"))
        self._salva({"volumi": volumi, "scrittura": False})
        if not volumi:
            aperte = any("System e Users" in p or "System or Users" in p for p in problemi)
            return {"ok": False, "trovato": not aperte, "volumi": [], "cartella": "", "problemi": problemi,
                    "messaggio": L("Nessun macOS trovato: le partizioni APFS si aprono, ma non contengono un sistema macOS.",
                                   "No macOS found: the APFS partitions open, but they do not contain a macOS system.")
                    if aperte else L("Ho trovato partizioni di macOS, ma nessun volume si apre.",
                                     "macOS partitions were found, but no volume opens.")}
        cartella = str(Path(volumi[0]["dove"]).parent)
        return {"ok": True, "trovato": True, "volumi": volumi, "cartella": cartella, "problemi": problemi,
                "messaggio": L(f"Disco di macOS aperto in sola lettura in {cartella}.",
                               f"macOS disk opened read-only in {cartella}.")}

    def chiudi(self) -> dict:
        st = self.stato()
        montati = self._montati()
        for v in reversed(st["volumi"]):
            if v.get("dove") in montati or Path(v.get("dove", "/nessuno")).is_dir():
                self._smonta(Path(v["dove"]))
            try:
                Path(v["dove"]).parent.rmdir()
            except OSError:
                pass
        if (self.base / ".prova").is_dir():
            self._smonta(self.base / ".prova")
        self._salva({"volumi": [], "scrittura": False})
        return {"ok": True, "messaggio": L("Disco di macOS chiuso.", "macOS disk closed.")}

    # -- scrittura --------------------------------------------------------------------------------
    def anathema_media(self) -> tuple[str, str]:
        """(radice dell'Alpine dell'area, percorso di anathema-media dentro) oppure ("", motivo)."""
        try:
            import hmlanathema as hana
        except Exception as exc:  # noqa: BLE001
            return "", str(exc)
        root = hana.chroot_dir()
        if not (root / "etc/alpine-release").exists() and hana.stick_copy_part():
            hana.open_stick_copy()
        am = next((p for p in AM_PERCORSI if (root / p[1:]).is_file()), "")
        if not am:
            return "", L("Serve anathema-media: apri prima la chiavetta completa o l'area di Anathema.",
                         "anathema-media is needed: first open the full stick or the Anathema area.")
        dev = root / "dev"
        if not any(m == str(dev) for m in self._montati()):
            dev.mkdir(parents=True, exist_ok=True)
            self.run(["mount", "--rbind", "/dev", str(dev)], 30)
        return str(root), am

    def apfs_edit(self, root: str, am: str, *argomenti: str, timeout: float = 300) -> tuple[int, str]:
        """anathema-media apfs-edit nell'Alpine dell'area (come hmlassist con extract e fsls)."""
        return self.run(["env", "-i", "PATH=/usr/sbin:/usr/bin:/sbin:/bin", "HOME=/root", "chroot", root, am, "apfs-edit",
                         *argomenti], timeout)

    @staticmethod
    def volumi_apfs_edit(testo: str) -> list[tuple[str, str, str]]:
        """Le righe «volume "NOME" role RUOLO editable|not editable: perché» di apfs-edit senza operazioni, in ordine."""
        return [(m.group(1), m.group(2), m.group(3)) for m in
                re.finditer(r'^\s*volume "((?:[^"\\]|\\.)*)" role (\S+) (editable|not editable: .*)$', testo, re.M)]

    def permetti_scrittura(self, conferma: str) -> dict:
        if conferma != "SCRIVI":
            return {"ok": False, "messaggio": L("Per permettere la scrittura serve la conferma.", "Confirmation is needed to allow writing.")}
        if self.prova:
            return {"ok": False, "messaggio": L("Modalità di prova: il disco di macOS resta in sola lettura.",
                                                "Test mode: the macOS disk stays read-only.")}
        st = self.stato()
        if not st["volumi"]:
            return {"ok": False, "messaggio": L("Prima apri il disco di macOS.", "First open the macOS disk.")}
        root, am = self.anathema_media()
        if not root:
            return {"ok": False, "messaggio": am}
        righe, scrivibili = [], 0
        for dev in dict.fromkeys(v["dev"] for v in st["volumi"] if v["fs"] == "apfs"):
            rc, out = self.apfs_edit(root, am, dev, timeout=120)
            elenco = self.volumi_apfs_edit(out) if rc == 0 else []
            for v in st["volumi"]:
                if v["dev"] != dev:
                    continue
                if v["indice"] < len(elenco):
                    nome, _ruolo, esito = elenco[v["indice"]]
                    v["nome_volume"], v["scrivibile"] = nome, esito == "editable"
                    scrivibili += v["scrivibile"]
                    righe.append(f"{v['dove']}: " + (L("si può scrivere", "writable") if v["scrivibile"] else esito.replace("not editable", L("non si può", "not writable"))))
                else:
                    righe.append(f"{v['dove']}: " + L("apfs-edit non lo vede", "apfs-edit does not see it"))
        st["scrittura"] = scrivibili > 0
        self._salva(st)
        hs.log(f"disco di macOS: scrittura permessa su {scrivibili} volumi")
        if not scrivibili:
            return {"ok": False, "righe": righe, "messaggio": L(
                "Nessun volume si può cambiare da Linux (cifrato, sigillato o con istantanee): resta in sola lettura.",
                "No volume can be changed from Linux (encrypted, sealed or with snapshots): it stays read-only.")}
        return {"ok": True, "righe": righe, "messaggio": L(
            "Scrittura permessa: usa il comando hml-macos-scrivi (copia, cartella, togli, permessi), un file alla volta.",
            "Writing allowed: use the hml-macos-scrivi command (copia, cartella, togli, permessi), one file at a time.")}

    def volume_di(self, percorso: str) -> tuple[dict, str]:
        """Il volume aperto che contiene il percorso, e il percorso dentro il volume ('/...')."""
        p = os.path.normpath(os.path.abspath(percorso))
        for v in sorted(self.stato()["volumi"], key=lambda v: -len(v["dove"])):
            if p == v["dove"] or p.startswith(v["dove"] + "/"):
                return v, "/" + p[len(v["dove"]):].lstrip("/")
        return {}, ""

    def riapri(self, v: dict) -> tuple[bool, str]:
        """Dopo una scrittura: richiude e riapre quel volume, così si vede quello che c'è adesso sul disco."""
        dove = Path(v["dove"])
        self._smonta(dove)
        return self._monta_uno({"dev": v["dev"], "fs": v["fs"]}, v["indice"], dove)


def _lista(cartella: Path) -> list[Path]:
    try:
        return list(cartella.iterdir())
    except OSError:
        return []


def _utenti(dove: Path, tipo: str) -> list[str]:
    if tipo not in ("dati", "sistema-dati"):
        return []
    return sorted(p.name for p in _lista(dove / "Users") if not p.name.startswith(".") and p.name != "Shared")


def spiegazione(r: dict) -> str:
    """Il testo che il terminale mostra dopo l'apertura: dove sono Sistema, Dati e Utenti, e che cosa si può fare."""
    if not r.get("ok"):
        righe = [r.get("messaggio", "")] + [f"  - {p}" for p in r.get("problemi", [])]
        return "\n".join(righe)
    righe = [r["messaggio"]]
    for v in r["volumi"]:
        nome = {"sistema": L("Sistema", "System"), "dati": L("Dati", "Data"),
                "sistema-dati": L("Sistema e dati", "System and data")}[v["tipo"]]
        righe.append(f"  {nome:<16} {v['dove']}" + (f"   ({v['versione']})" if v.get("versione") else ""))
        if v.get("utenti"):
            righe.append(f"  {L('Utenti', 'Users'):<16} {v['dove']}/Users: {', '.join(v['utenti'])}")
    righe += [L("Sola lettura. I programmi di macOS non si eseguono da Linux: qui si leggono (e, se permesso, si cambiano) solo file.",
                "Read-only. macOS programs cannot run from Linux: here you can only read (and, if allowed, change) files.")]
    righe += [f"  - {p}" for p in r.get("problemi", [])]
    return "\n".join(righe)
