"""Correzioni automatiche della chiavetta appena preparata da HackMate.

HackMate prepara la chiavetta come sempre; poi, prima di dire che è pronta,
la guida la riguarda e corregge da sola i difetti già noti.

Per tutti i computer, solo se il difetto c'è davvero:

* Wi-Fi Intel: al posto di itlwm HackMate può mettere AirportItlwm per Big Sur
  (cerca «itlwm_» nei nomi dei file e trova prima «AirportItlwm_...»);
* tastiera e touchpad: VoodooPS2Controller e VoodooI2C sono nella
  configurazione senza i loro componenti interni, che OpenCore non carica da sé;
* menu di OpenCore: di testo al posto di quello grafico, che su un computer
  vero si è bloccato lasciando lo schermo nero;
* rete Wi-Fi aperta in uso adesso: scritta in itlwm, così c'è Internet anche
  nell'installazione di macOS. Le reti con password non vengono salvate.

In più, per i computer riconosciuti (SCHEDE), ciò che si è imparato lavorando
su quel modello. Una voce ``provata: False`` resta spenta finché non ha
funzionato su un computer vero.

Prima di scrivere si salvano config.plist (BACKUP) e i kext sostituiti
(KEXT_PRIMA): ``revert`` rimette tutto com'era. Se HackMate rifà la chiavetta,
le correzioni si rifanno sulla configurazione nuova. Con «hml.nofix» tra i
parametri di avvio non si corregge nulla.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import plistlib
import shutil
import zipfile
from pathlib import Path

import hmlaudio
import hmlsys as hs
from hmli18n import L

BACKUP = "config.plist.prima-delle-correzioni"
KEXT_PRIMA = "Kexts-prima-delle-correzioni"
STATO = "correzioni-hackmate-live.json"
BOOT_GUID = "7C436110-AB2A-4BBB-A880-FE41995C9F82"
IGPU = "PciRoot(0x0)/Pci(0x2,0x0)"
KEXT_TOCCATI = ("itlwm.kext", "UTBMap.kext")          # gli unici che questo modulo scrive

ITLWM_VERSION = "2.3.0"
ITLWM_FILE = f"itlwm_v{ITLWM_VERSION}_stable.kext.zip"
ITLWM_URL = f"https://github.com/OpenIntelWireless/itlwm/releases/download/v{ITLWM_VERSION}/{ITLWM_FILE}"
ITLWM_SHA256 = "31ed2e5b4bca92645bfab0a397a1f50212c72a04ea15591c061fe74233e4f82b"
ITLWM_ID = "com.zxystd.itlwm"
SCORTA = Path("/usr/share/hackmate-live/kext-correzioni")
MAX_KEXT_BYTES = 64 * 1024 * 1024

# Porte USB (nome, numero, connettore): 0 = USB 2, 3 = USB 3 tipo A, 255 = interna.
_USB_5285 = (("HS01", 1, 3), ("HS02", 2, 0), ("HS03", 3, 3), ("HS04", 4, 255), ("HS05", 5, 255), ("HS07", 7, 255),
             ("HS09", 9, 3), ("HS10", 10, 255), ("SS01", 13, 3), ("SS02", 14, 255), ("SS03", 15, 3), ("SS04", 16, 3))

# Grafica di un Dell gemello (5290 2-in-1) con lo stesso pannello Sharp:
# https://github.com/ocboot/Dell-Latitude-Hackintosh-EFI
_IGPU_5285 = {
    "AAPL,GfxYTile": "AQAAAA==", "AAPL,ig-platform-id": "AgAmWQ==", "device-id": "FlkAAA==",
    "dpcd-max-link-rate": "CgAAAA==", "enable-dpcd-max-link-rate-fix": "AQAAAA==", "enable-hdmi20": "AQAAAA==",
    "framebuffer-con0-alldata": "AAASAAIAAACYAAAAAQUSAAAEAADHAwAAAgQSAAAEAADHAwAA",
    "framebuffer-con0-enable": "AQAAAA==", "framebuffer-con1-enable": "AQAAAA==", "framebuffer-con1-type": "AAgAAA==",
    "framebuffer-fbmem": "AACQAA==", "framebuffer-patch-enable": "AQAAAA==", "framebuffer-stolenmem": "AAAwAQ==",
    "framebuffer-unifiedmem": "AAAAgA==",
}

SCHEDE = (
    {
        "id": "latitude-5285", "nome": "Dell Latitude 5285", "vendor": "dell", "prodotto": "latitude 5285", "gpu": "5916",
        "attesa_menu": 0,
        # MacBookPro14,1 non è ammesso da macOS 14 in poi: con questa opzione il kernel di Sequoia è partito su questo modello
        "revpatch_da": 14,
        "usb": {"controller": "XHC", "porte": _USB_5285, "totale": 16},
        # Provata il 23/12/2026: con queste impostazioni l'installazione di Sequoia si apre su un 5285 vero.
        "grafica": {"pannello": "SHP1479", "proprieta": _IGPU_5285, "argomenti": ("igfxonln=1",), "provata": True},
    },
)


def _copia_albero(sorgente: Path, dest: Path) -> None:
    """Copia cartelle e contenuti dei file, senza permessi né date. Sulla chiavetta (FAT32) il kernel rifiuta di
    cambiarli, e shutil.copytree, che li copia, fallirebbe annullando tutte le correzioni. Come copytree, segue i
    collegamenti simbolici (FAT32 non li conosce)."""
    dest.mkdir(parents=True)
    for p in sorted(sorgente.iterdir()):
        if p.is_dir():
            _copia_albero(p, dest / p.name)
        else:
            shutil.copyfile(p, dest / p.name)


# --------------------------------------------------------------------------
# Il computer
def pannello(edid: bytes) -> str:
    """Produttore e modello dello schermo dall'EDID, per esempio 'SHP1479'."""
    if len(edid) < 12 or edid[:8] != b"\x00\xff\xff\xff\xff\xff\xff\x00":
        return ""
    v = edid[8] << 8 | edid[9]
    lettere = "".join(chr(64 + (v >> s & 31)) for s in (10, 5, 0))
    return f"{lettere}{edid[10] | edid[11] << 8:04X}" if lettere.isalpha() else ""


def computer() -> dict:
    """Marca, modello, grafica Intel e pannello di questo computer."""
    dmi = hs.SYS / "class/dmi/id"
    pc = {"vendor": hs.read(dmi / "sys_vendor"), "prodotto": hs.read(dmi / "product_name"), "gpu": "", "pannello": ""}
    try:
        from hwprobe import igpu
        root = str(hs.SYS.parent)
        gpu = igpu.find_gpu(root) or {}
        pc["gpu"] = str(gpu.get("device") or "").lower().removeprefix("0x")
        pc["pannello"] = pannello(igpu.boot_edid(root))
    except Exception as exc:  # noqa: BLE001 - senza questi dati la scheda del modello non si applica, il resto sì
        hs.log(f"correzioni, grafica: {type(exc).__name__}: {exc}")
    return pc


def scheda_di(pc: dict) -> dict | None:
    for s in SCHEDE:
        if (str(pc.get("vendor", "")).lower().startswith(s["vendor"])
                and str(pc.get("prodotto", "")).strip().lower() == s["prodotto"] and pc.get("gpu") == s["gpu"]):
            return s
    return None


def rete_aperta() -> str:
    """Il nome della rete Wi-Fi senza password a cui il computer è collegato adesso; '' negli altri casi."""
    for i in hs.interfaces():
        if not i.get("wifi"):
            continue
        rc, out = hs._wpa(i["name"], "status", timeout=4)
        st = dict(r.split("=", 1) for r in out.splitlines() if "=" in r) if rc == 0 else {}
        if (st.get("wpa_state") == "COMPLETED" and st.get("key_mgmt") == "NONE"
                and st.get("pairwise_cipher", "NONE") == "NONE"):          # con WEP qui c'è WEP-40 o WEP-104
            return hs._decode_ssid(st.get("ssid", ""))
    return ""


# --------------------------------------------------------------------------
# I kext
def _info(kext: Path) -> dict:
    try:
        d = plistlib.loads((kext / "Contents/Info.plist").read_bytes())
    except (OSError, ValueError, plistlib.InvalidFileException):
        return {}
    return d if isinstance(d, dict) else {}


def _itlwm_vero(kext: Path) -> bool:
    return _info(kext).get("CFBundleIdentifier") == ITLWM_ID and (kext / "Contents/MacOS/itlwm").is_file()


def prendi_itlwm(work: Path, timeout: int = 90) -> Path | None:
    """itlwm vero, dalla scorta nella live oppure da Internet, sempre con l'impronta controllata."""
    archivio = SCORTA / ITLWM_FILE
    if not (archivio.is_file() and hmlaudio.sha256_file(archivio) == ITLWM_SHA256):
        archivio = work / ITLWM_FILE
        rc, _ = hs.run(["curl", "-fsSL", "--retry", "2", "--max-time", str(timeout), "-o", str(archivio), ITLWM_URL],
                       timeout=timeout + 10)
        if rc != 0 or not archivio.is_file() or hmlaudio.sha256_file(archivio) != ITLWM_SHA256:
            hs.log(f"correzioni: itlwm non disponibile (curl {rc})")
            return None
    dest = work / "itlwm"
    shutil.rmtree(dest, ignore_errors=True)
    try:
        with zipfile.ZipFile(archivio) as z:
            voci = z.infolist()
            if any(v.filename.startswith("/") or "\\" in v.filename or ".." in Path(v.filename).parts for v in voci) \
                    or sum(v.file_size for v in voci) > MAX_KEXT_BYTES:
                raise ValueError("archivio non ammesso")
            z.extractall(dest)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        hs.log(f"correzioni: itlwm: {exc}")
        return None
    return dest / "itlwm.kext" if _itlwm_vero(dest / "itlwm.kext") else None


def mappa_usb(usb: dict) -> dict:
    """Info.plist di UTBMap.kext, nella stessa forma scritta da HackMate e da USBToolBox."""
    le = lambda n: n.to_bytes(4, "little")  # noqa: E731
    porte = {n: {"port": le(i), "UsbConnector": c} for n, i, c in usb["porte"]}
    return {
        "CFBundleDevelopmentRegion": "English", "CFBundleGetInfoString": "v1.1",
        "CFBundleIdentifier": "com.dhinakg.USBToolBox.map", "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": "UTBMap", "CFBundlePackageType": "KEXT", "CFBundleShortVersionString": "1.1",
        "CFBundleSignature": "????", "CFBundleVersion": "1.1", "OSBundleRequired": "Root",
        "IOKitPersonalities": {usb["controller"]: {
            "CFBundleIdentifier": "com.dhinakg.USBToolBox.kext", "IOClass": "USBToolBox",
            "IOProviderClass": "IOPCIDevice", "IOMatchCategory": "USBToolBox", "IONameMatch": usb["controller"],
            "IOProviderMergeProperties": {"ports": porte, "port-count": le(usb["totale"])}}},
    }


# --------------------------------------------------------------------------
# config.plist
def _aggiunti(cfg: dict) -> list:
    return cfg["Kernel"]["Add"]


def _voce(cfg: dict, bundle: str) -> dict | None:
    return next((e for e in _aggiunti(cfg) if isinstance(e, dict) and e.get("BundlePath") == bundle), None)


def _nuova_voce(bundle: str, exe: str) -> dict:
    return {"Arch": "x86_64", "BundlePath": bundle, "Comment": "HackMate-Live", "Enabled": True,
            "ExecutablePath": exe, "MaxKernel": "", "MinKernel": "", "PlistPath": "Contents/Info.plist"}


def _componenti(cfg: dict, kexts: Path, padre: str, nomi: tuple, dopo: bool) -> bool:
    """Aggiunge i componenti interni (PlugIns) di ``padre`` subito prima o dopo di lui, se ci sono e non sono già elencati."""
    genitore = _voce(cfg, f"{padre}.kext")
    if genitore is None or not genitore.get("Enabled"):
        return False
    elencati = {str(e.get("BundlePath", "")).split("/")[-1] for e in _aggiunti(cfg)
                if isinstance(e, dict) and e.get("Enabled")}
    nuovi = []
    for nome in nomi:
        rel = f"{padre}.kext/Contents/PlugIns/{nome}.kext"
        exe = str(_info(kexts / rel).get("CFBundleExecutable") or "")
        if f"{nome}.kext" in elencati or not exe or not (kexts / rel / "Contents/MacOS" / exe).is_file():
            continue
        v = _nuova_voce(rel, f"Contents/MacOS/{exe}")
        v["MinKernel"], v["MaxKernel"] = genitore.get("MinKernel", ""), genitore.get("MaxKernel", "")
        nuovi.append(v)
    if nuovi:
        i = next(n for n, e in enumerate(_aggiunti(cfg)) if e is genitore) + (1 if dopo else 0)
        _aggiunti(cfg)[i:i] = nuovi
    return bool(nuovi)


def _argomenti(cfg: dict, nuovi: tuple) -> bool:
    """Aggiunge argomenti di avvio, senza toccare quelli con lo stesso nome già presenti."""
    nv = ((cfg.get("NVRAM") or {}).get("Add") or {}).get(BOOT_GUID)
    if not isinstance(nv, dict) or not isinstance(nv.get("boot-args"), str):
        return False
    ci_sono = {a.split("=")[0] for a in nv["boot-args"].split()}
    manca = [a for a in nuovi if a.split("=")[0] not in ci_sono]
    if manca:
        nv["boot-args"] = " ".join([nv["boot-args"].strip(), *manca]).strip()
    return bool(manca)


def prepara(oc: Path, cfg: dict, pc: dict, macos: tuple, rete: str, work: Path) -> tuple[dict, dict, list[str], list[str]]:
    """Calcola le correzioni senza scrivere sulla chiavetta.

    (config nuova, {nome kext: cartella pronta}, [voci corrette], [voci che servivano ma non riuscite])"""
    cfg = copy.deepcopy(cfg)
    kexts = oc / "Kexts"
    pronti: dict[str, Path] = {}
    fatte: list[str] = []
    mancate: list[str] = []

    # Wi-Fi Intel
    voce = _voce(cfg, "itlwm.kext")
    if voce is not None and voce.get("Enabled") and (kexts / "itlwm.kext").is_dir():
        sorgente = kexts / "itlwm.kext"
        if not _itlwm_vero(sorgente):
            sorgente = prendi_itlwm(work)
            if sorgente is None:
                mancate.append("itlwm")
            else:
                pronti["itlwm.kext"] = sorgente
                voce["ExecutablePath"] = "Contents/MacOS/itlwm"
                voce["PlistPath"] = "Contents/Info.plist"
                fatte.append("itlwm")
        if rete and sorgente is not None:
            info = _info(sorgente)
            conf = ((info.get("IOKitPersonalities") or {}).get("itlwm") or {})
            voluta = {"WiFi_1": {"ssid": rete, "password": ""}}
            if "WiFiConfig" in conf and conf["WiFiConfig"] != voluta:
                conf["WiFiConfig"] = voluta
                copia = work / "itlwm-rete/itlwm.kext"
                shutil.rmtree(copia, ignore_errors=True)
                _copia_albero(sorgente, copia)
                (copia / "Contents/Info.plist").write_bytes(plistlib.dumps(info))
                pronti["itlwm.kext"] = copia
                fatte.append("rete")

    # tastiera e touchpad
    if _componenti(cfg, kexts, "VoodooPS2Controller", ("VoodooPS2Keyboard", "VoodooPS2Mouse", "VoodooPS2Trackpad"), True):
        fatte.append("tastiera")
    if _componenti(cfg, kexts, "VoodooI2C", ("VoodooGPIO", "VoodooI2CServices"), False):
        fatte.append("touch")

    # menu di OpenCore
    boot = (cfg.get("Misc") or {}).get("Boot")
    if isinstance(boot, dict) and boot.get("PickerMode") == "External":
        boot["PickerMode"] = "Builtin"
        for d in (cfg.get("UEFI") or {}).get("Drivers") or []:
            if isinstance(d, dict) and d.get("Path") == "OpenCanopy.efi":
                d["Enabled"] = False                         # il programma del menu grafico: qui non serve più
        fatte.append("menu")

    scheda = scheda_di(pc)
    if scheda:
        if "menu" in fatte and "attesa_menu" in scheda:
            boot["Timeout"] = scheda["attesa_menu"]
        if macos and macos[0] >= scheda.get("revpatch_da", 999) and _argomenti(cfg, ("revpatch=sbvmm",)):
            fatte.append("modello")
        # porte USB, solo se HackMate non ha già fatto una mappa
        utb, driver = _voce(cfg, "UTBMap.kext"), _voce(cfg, "USBToolBox.kext")
        mappa_buona = utb is not None and utb.get("Enabled") and _info(kexts / "UTBMap.kext").get("IOKitPersonalities")
        if scheda.get("usb") and driver is not None and (kexts / "USBToolBox.kext").is_dir() and not mappa_buona:
            cartella = work / "usb/UTBMap.kext"
            (cartella / "Contents").mkdir(parents=True, exist_ok=True)
            (cartella / "Contents/Info.plist").write_bytes(plistlib.dumps(mappa_usb(scheda["usb"])))
            pronti["UTBMap.kext"] = cartella
            if utb is None:
                utb = _nuova_voce("UTBMap.kext", "")
                _aggiunti(cfg).insert(next(n for n, e in enumerate(_aggiunti(cfg)) if e is driver) + 1, utb)
            driver["Enabled"] = utb["Enabled"] = True
            utb["ExecutablePath"] = ""
            fatte.append("usb")
        grafica = scheda.get("grafica") or {}
        dev = ((cfg.get("DeviceProperties") or {}).get("Add") or {})
        if grafica.get("provata") and pc.get("pannello") == grafica["pannello"] and IGPU in dev:
            nuove = {k: base64.b64decode(v) for k, v in grafica["proprieta"].items()}
            cambia = dev[IGPU] != nuove
            dev[IGPU] = nuove
            if _argomenti(cfg, grafica["argomenti"]) or cambia:
                fatte.append("grafica")

    # OpenCore 1.0.8 vuole questa chiave in ogni driver: da sola non è un motivo per scrivere
    if fatte:
        for d in (cfg.get("UEFI") or {}).get("Drivers") or []:
            if isinstance(d, dict):
                d.setdefault("HideVerbose", False)
    return cfg, pronti, fatte, mancate


def descrivi(voce: str, scheda: str = "") -> str:
    return {
        "itlwm": L("Wi-Fi Intel: messo il driver giusto (itlwm); quello copiato da HackMate era per macOS Big Sur",
                   "Intel Wi-Fi: right driver in place (itlwm); the one HackMate copied was for macOS Big Sur"),
        "rete": L("Wi-Fi: la rete senza password che usi adesso è già impostata per l'installazione di macOS",
                  "Wi-Fi: the network without a password you are using now is already set for the macOS installation"),
        "tastiera": L("Tastiera: attivati i componenti che mancavano", "Keyboard: missing components switched on"),
        "touch": L("Touchpad e touch screen: attivati i componenti che mancavano",
                   "Touchpad and touch screen: missing components switched on"),
        "menu": L("Menu di OpenCore: di testo, perché quello grafico su alcuni computer resta nero",
                  "OpenCore menu: text one, because the graphical one stays black on some computers"),
        "modello": L(f"{scheda}: macOS accetta il modello di Mac scelto da HackMate",
                     f"{scheda}: macOS accepts the Mac model chosen by HackMate"),
        "usb": L(f"{scheda}: porte USB già mappate", f"{scheda}: USB ports already mapped"),
        "grafica": L(f"{scheda}: impostazioni della grafica e dello schermo",
                     f"{scheda}: graphics and screen settings"),
    }.get(voce, voce)


# --------------------------------------------------------------------------
# La chiavetta
def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def leggi_stato(oc: Path) -> dict:
    try:
        d = json.loads((oc / STATO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _esito(**kw) -> dict:
    return dict({"fatte": [], "mancate": [], "scheda": "", "annullabile": False, "annullate": False, "errore": ""}, **kw)


def correggi_cartella(oc: Path, pc: dict, macos: tuple = (), rete: str = "") -> dict:
    """Corregge una cartella EFI/OC. Se qualcosa va storto rimette tutto com'era."""
    config = oc / "config.plist"
    stato = leggi_stato(oc)
    try:
        raw = config.read_bytes()
        cfg = plistlib.loads(raw)
    except (OSError, ValueError, plistlib.InvalidFileException):
        return _esito(errore=L("Non riesco a leggere config.plist sulla chiavetta.",
                               "config.plist on the stick could not be read."))
    if not isinstance(cfg, dict) or not isinstance((cfg.get("Kernel") or {}).get("Add"), list):
        return _esito(errore=L("config.plist non ha la forma attesa: non lo tocco.",
                               "config.plist does not look as expected: I leave it alone."))
    scheda = scheda_di(pc)
    nome = scheda["nome"] if scheda else ""
    if stato.get("annullate") and stato.get("config_sha256") == _sha(raw):
        return _esito(annullate=True, scheda=nome)           # rimessa com'era su richiesta: non insisto

    work = hs.RUN / "correzioni"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    nuova, pronti, fatte, mancate = prepara(oc, cfg, pc, macos, rete, work)
    backup = oc / BACKUP
    # Nostra se è rimasta come l'abbiamo scritta, o se dopo è stato aggiunto solo l'audio di Tahoe.
    nostra = bool(stato.get("voci")) and backup.is_file() and (
        stato.get("config_sha256") == _sha(raw) or hmlaudio.is_patched(cfg))
    prima = [v for v in stato.get("voci") or [] if isinstance(v, str)] if nostra else []
    if not fatte:
        return _esito(fatte=prima, mancate=mancate, scheda=nome, annullabile=nostra)

    kexts, vecchi = oc / "Kexts", oc / KEXT_PRIMA
    spostati: list[str] = []
    messi: list[str] = []
    scritta = False
    try:
        if not nostra:
            shutil.rmtree(vecchi, ignore_errors=True)
            backup.write_bytes(raw)
            if backup.read_bytes() != raw:
                raise OSError("copia di config.plist diversa")
        for n, sorgente in pronti.items():
            nuovo = kexts / f"{n}.nuovo"
            shutil.rmtree(nuovo, ignore_errors=True)
            _copia_albero(sorgente, nuovo)
            if (kexts / n).exists():
                if (vecchi / n).exists():                   # l'originale di HackMate è già al sicuro
                    shutil.rmtree(kexts / n)
                else:
                    vecchi.mkdir(exist_ok=True)
                    (kexts / n).replace(vecchi / n)
                    spostati.append(n)
            nuovo.replace(kexts / n)
            messi.append(n)
            if _info(kexts / n) != _info(sorgente):
                raise OSError(f"{n} riletto diverso")
        data = hmlaudio.dumps(nuova)
        scritta = True
        config.write_bytes(data)
        if config.read_bytes() != data or plistlib.loads(data) != nuova:
            raise OSError("config.plist riletto diverso")
        voci = prima + [v for v in fatte if v not in prima]
        aggiunti = [n for n in KEXT_TOCCATI
                    if n in (set(stato.get("kext_aggiunti") or []) if nostra else set()) | (set(messi) - set(spostati))
                    and not (vecchi / n).exists()]
        (oc / STATO).write_text(json.dumps({"versione": 1, "scheda": nome, "voci": voci, "kext_aggiunti": aggiunti,
                                            "config_sha256": _sha(data), "annullate": False}, indent=1) + "\n",
                                encoding="utf-8")
    except (OSError, ValueError, plistlib.InvalidFileException) as exc:
        hs.log(f"correzioni: {exc}")
        try:
            if scritta:
                config.write_bytes(raw)
            for n in pronti:
                shutil.rmtree(kexts / f"{n}.nuovo", ignore_errors=True)
                if n in messi and (n in spostati or not (vecchi / n).exists()):
                    shutil.rmtree(kexts / n, ignore_errors=True)
                if n in spostati:
                    (vecchi / n).replace(kexts / n)
        except OSError as exc2:
            hs.log(f"correzioni, ripristino: {exc2}")
        return _esito(mancate=mancate + fatte, scheda=nome,
                      errore=L("Non sono riuscito a scrivere le correzioni sulla chiavetta.",
                               "The fixes could not be written to the stick."))
    hs.log(f"correzioni: {', '.join(fatte)}" + (f" ({nome})" if nome else ""))
    return _esito(fatte=voci, mancate=mancate, scheda=nome, annullabile=True)


def ripristina_cartella(oc: Path) -> tuple[bool, str]:
    """Rimette configurazione e kext come li aveva lasciati HackMate."""
    if (oc / hmlaudio.BACKUP).is_file():
        return False, L("Prima rimetti AppleALC (qui sotto), poi togli le correzioni.",
                        "First put AppleALC back (below), then remove the fixes.")
    backup = oc / BACKUP
    try:
        raw = backup.read_bytes()
        plistlib.loads(raw)
        aggiunti = leggi_stato(oc).get("kext_aggiunti") or []
        (oc / "config.plist").write_bytes(raw)
        if (oc / "config.plist").read_bytes() != raw:
            raise OSError("config.plist riletto diverso")
        for n in KEXT_TOCCATI:                                # mai nomi letti dalla chiavetta
            if (oc / KEXT_PRIMA / n).is_dir():
                shutil.rmtree(oc / "Kexts" / n, ignore_errors=True)
                (oc / KEXT_PRIMA / n).replace(oc / "Kexts" / n)
            elif n in aggiunti:
                shutil.rmtree(oc / "Kexts" / n, ignore_errors=True)
        shutil.rmtree(oc / KEXT_PRIMA, ignore_errors=True)
        (oc / STATO).write_text(json.dumps({"versione": 1, "annullate": True, "config_sha256": _sha(raw)}) + "\n",
                                encoding="utf-8")
        backup.unlink()
    except (OSError, ValueError, plistlib.InvalidFileException) as exc:
        hs.log(f"correzioni, ripristino: {exc}")
        return False, L("Ripristino non riuscito.", "The restore failed.")
    return True, L("La chiavetta è di nuovo come l'ha preparata HackMate.",
                   "The stick is again as HackMate prepared it.")


def spente() -> bool:
    return "hml.nofix" in hs.read("/proc/cmdline").split()


def _sulla_chiavetta(part: str, lavoro):
    """Monta la partizione in scrittura e passa la cartella EFI/OC a ``lavoro``; None se non si apre."""
    mnt = hs.RUN / "mnt-correzioni"
    if not part.startswith("/dev/") or not hmlaudio._mount_rw(part, mnt):
        return None
    try:
        return lavoro(mnt / "EFI/OC")
    finally:
        hmlaudio._umount(mnt)


def correggi(part: str, macos: str = "") -> dict:
    """Corregge la chiavetta preparata da HackMate. Mai eccezioni: è un aiuto in più, non deve fermare la guida."""
    if spente():
        return _esito()
    try:
        pc, rete = computer(), rete_aperta()
        res = _sulla_chiavetta(part, lambda oc: correggi_cartella(oc, pc, hs._version_key(macos), rete))
    except Exception as exc:  # noqa: BLE001
        hs.log(f"correzioni: {type(exc).__name__}: {exc}")
        res = None
    return res or _esito(errore=L("Non riesco ad aprire la chiavetta in scrittura: le correzioni automatiche non sono "
                                  "state fatte.",
                                  "The stick could not be opened for writing: the automatic fixes were not made."))


def ripristina(part: str) -> tuple[bool, str]:
    return _sulla_chiavetta(part, ripristina_cartella) or (
        False, L("Non riesco ad aprire la chiavetta in scrittura.", "The stick could not be opened for writing."))
