"""Funzioni di sistema usate dalla procedura guidata di HackMate-Live.

Qui non c'è interfaccia: solo letture e comandi (rete, Wi-Fi, chiavette USB,
orologio, rilevazione hardware). Tutto è scritto per non sollevare eccezioni
verso l'interfaccia: in caso di problemi le funzioni restituiscono valori
"vuoti" e una descrizione leggibile.

Solo libreria standard.
"""

from __future__ import annotations

import email.utils
import hashlib
import http.client
import json
import os
import shutil
import socket
import ssl
import subprocess
import time
from pathlib import Path

from hmli18n import L, get_lang

RUN = Path(os.environ.get("HML_RUN", "/run/hml"))
LIB = Path(__file__).resolve().parent
SYS = Path(os.environ.get("HML_SYS", "/sys"))
LOG = Path(os.environ.get("HML_GUIDE_LOG", "/var/log/hml-guide.log"))

# Dimensione minima della chiavetta di destinazione. HackMate vi scrive
# OpenCore e la "Recovery" di macOS (circa 700 MB): 4 GB bastano con margine.
MIN_USB_BYTES = 3_500_000_000
# Le due strade verso macOS: HackMate (OpenCore, fino a Tahoe 26) e Stambha
# (macOS 27 per Apple Silicon, tradotto: sperimentale). Stambha chiede 8 GB.
ROUTES = ("hackmate", "stambha")
MIN_USB_BYTES_STAMBHA = 7_500_000_000
STAMBHA_TARGET = RUN / "stambha-target"


def min_usb_bytes(route: str = "hackmate") -> int:
    return MIN_USB_BYTES_STAMBHA if route == "stambha" else MIN_USB_BYTES

# Tastiere proposte: (codice usato da XKB e da bkeymaps, nome mostrato).
KEYMAPS = [
    ("it", "Italiano"),
    ("us", "English (US)"),
    ("gb", "English (UK)"),
    ("de", "Deutsch"),
    ("fr", "Français"),
    ("es", "Español"),
    ("pt", "Português"),
    ("ch", "Schweiz / Suisse"),
    ("be", "Belgique / België"),
    ("nl", "Nederlands"),
    ("pl", "Polski"),
    ("se", "Svenska"),
    ("no", "Norsk"),
    ("dk", "Dansk"),
    ("fi", "Suomi"),
    ("cz", "Čeština"),
    ("hu", "Magyar"),
    ("ro", "Română"),
    ("tr", "Türkçe"),
    ("br", "Português (Brasil)"),
    ("latam", "Español (Latinoamérica)"),
]


def log(msg: str) -> None:
    try:
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except OSError:
        pass


def read(path, default: str = "") -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return default


def write(path, text: str) -> bool:
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(text, encoding="utf-8")
        return True
    except OSError as exc:
        log(f"write {path}: {exc}")
        return False


def write_whole(path, text: str) -> bool:
    """Come write(), ma chi legge nello stesso istante trova il testo di prima o quello nuovo, mai un file vuoto o a metà:
    si scrive accanto e si rinomina. Solo per file normali, non per /sys e /dev."""
    accanto = Path(f"{path}.{os.getpid()}.nuovo")
    if not write(accanto, text):
        return False
    try:
        os.replace(accanto, path)
        return True
    except OSError as exc:
        log(f"write {path}: {exc}")
        accanto.unlink(missing_ok=True)
        return False


def run(cmd: list[str], timeout: float = 15, input_text: str | None = None) -> tuple[int, str]:
    """Esegue un comando; restituisce (codice, output). Mai eccezioni."""
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, input=input_text,
            errors="replace", check=False,
        )
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except subprocess.TimeoutExpired:
        log(f"timeout: {' '.join(cmd)}")
        return 124, ""
    except OSError as exc:
        log(f"{cmd[0]}: {exc}")
        return 127, ""


def human_size(n: int) -> str:
    """Dimensione come la stampano i produttori (1 GB = 1000 MB)."""
    if n >= 10**12:
        return f"{n / 10**12:.1f} TB".replace(".", L(",", "."))
    if n >= 10**9:
        return f"{n / 10**9:.0f} GB"
    if n >= 10**6:
        return f"{n / 10**6:.0f} MB"
    return f"{n} " + L("byte", "bytes")


# --------------------------------------------------------------------------
# Stato del sistema live
# --------------------------------------------------------------------------

def live_mode() -> str:
    """'ram' se il sistema gira in memoria (chiavetta di avvio libera), sennò 'media'."""
    return read(RUN / "mode", "media") or "media"


def boot_disk() -> str:
    """Nome del disco da cui è partito il sistema (es. 'sdb'), o ''. '' anche se quel disco non c'è più: con il
    sistema in memoria la chiavetta si può togliere, e un disco collegato dopo può prendere lo stesso nome; lo si
    riconosce dal numero di sequenza (diskseq) letto all'avvio, che per un disco nuovo è diverso."""
    name = read(RUN / "bootdisk")
    seq = read(RUN / "bootdiskseq")
    if name and seq:
        now = read(SYS / "class/block" / name / "diskseq")
        if now != seq:      # tolta (nessun diskseq) o sostituita da un altro disco
            return ""
    return name


def text_mode() -> bool:
    return (RUN / "text-mode").exists() or os.environ.get("TERM", "") == "linux"


def mem_total_gb() -> float:
    for line in read("/proc/meminfo").splitlines():
        if line.startswith("MemTotal:"):
            try:
                return int(line.split()[1]) / 1024 / 1024
            except (ValueError, IndexError):
                return 0.0
    return 0.0


def on_battery() -> dict:
    """Stato dell'alimentazione: {'laptop': bool, 'ac': bool|None, 'percent': int|None}."""
    out = {"laptop": False, "ac": None, "percent": None}
    base = SYS / "class/power_supply"
    try:
        entries = sorted(os.listdir(base))
    except OSError:
        return out
    for name in entries:
        kind = read(base / name / "type")
        if kind == "Battery" and read(base / name / "scope") != "Device":
            out["laptop"] = True
            try:
                out["percent"] = int(read(base / name / "capacity"))
            except ValueError:
                pass
        elif kind in ("Mains", "USB") and read(base / name / "online") in ("0", "1"):
            online = read(base / name / "online") == "1"
            out["ac"] = bool(out["ac"]) or online
    return out


# --------------------------------------------------------------------------
# Tastiera
# --------------------------------------------------------------------------

def current_keymap() -> str:
    return read(RUN / "keymap", "it") or "it"


def set_keymap(code: str) -> bool:
    """Salva la tastiera scelta. In console la applica subito; in grafica
    serve riavviare il terminale (lo fa il chiamante uscendo con codice 42)."""
    write(RUN / "keymap", code + "\n")
    if text_mode():
        bmap = f"/usr/share/bkeymaps/{code}/{code}.bmap.gz"
        if os.path.exists(bmap):
            rc, _ = run(["sh", "-c", f"zcat '{bmap}' | loadkmap"])
            return rc == 0
        return False
    return True


# --------------------------------------------------------------------------
# Rete
# --------------------------------------------------------------------------

def interfaces() -> list[dict]:
    """Schede di rete reali: [{'name','wifi','carrier','ip','driver'}]."""
    result = []
    base = SYS / "class/net"
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return result
    _, addr_out = run(["ip", "-4", "-o", "addr", "show"], timeout=5)
    addrs: dict[str, str] = {}
    for line in addr_out.splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[2] == "inet":
            addrs.setdefault(parts[1], parts[3].split("/")[0])
    for name in names:
        dev = base / name
        if name == "lo" or not (dev / "device").exists():
            continue  # solo schede fisiche
        wifi = (dev / "wireless").exists() or (dev / "phy80211").exists()
        driver = ""
        try:
            driver = os.path.basename(os.readlink(dev / "device/driver"))
        except OSError:
            pass
        result.append({
            "name": name,
            "wifi": wifi,
            "carrier": read(dev / "carrier") == "1",
            "ip": addrs.get(name, ""),
            "driver": driver,
        })
    return result


def rfkill_state() -> dict:
    """{'soft': bool, 'hard': bool} per il Wi-Fi."""
    soft = hard = False
    base = SYS / "class/rfkill"
    try:
        for name in os.listdir(base):
            if read(base / name / "type") != "wlan":
                continue
            soft = soft or read(base / name / "soft") == "1"
            hard = hard or read(base / name / "hard") == "1"
    except OSError:
        pass
    return {"soft": soft, "hard": hard}


def rfkill_unblock() -> None:
    run(["rfkill", "unblock", "wlan"], timeout=5)
    run(["rfkill", "unblock", "all"], timeout=5)


def fix_clock(timeout: float = 6) -> str:
    """Se l'orologio del PC è sbagliato (batteria della scheda madre scarica)
    le connessioni sicure falliscono. Legge l'ora da un'intestazione HTTP
    e, se la differenza supera i due minuti, corregge l'orologio di sistema.
    Restituisce una descrizione della correzione, o '' se non è servita."""
    for host in ("github.com", "www.apple.com"):
        try:
            conn = http.client.HTTPConnection(host, 80, timeout=timeout)
            conn.request("HEAD", "/")
            date = conn.getresponse().getheader("Date")
            conn.close()
            if not date:
                continue
            remote = email.utils.parsedate_to_datetime(date).timestamp()
        except (OSError, http.client.HTTPException, ValueError, TypeError):
            continue
        if abs(remote - time.time()) < 120:
            return ""
        try:
            time.clock_settime(time.CLOCK_REALTIME, remote)
        except (OSError, AttributeError) as exc:
            log(f"clock_settime: {exc}")
            return ""
        run(["hwclock", "-w", "-u"], timeout=5)
        fixed = time.strftime("%d/%m/%Y %H:%M", time.localtime(remote))
        log(f"orologio corretto: {fixed} UTC")
        return fixed
    return ""


def _tls_probe(host: str, timeout: float) -> str:
    """'' se la connessione sicura riesce, altrimenti il tipo di errore:
    'dns', 'connect', 'tls'."""
    try:
        socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError:
        return "dns"
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((host, 443), timeout=timeout) as raw:
            with ctx.wrap_socket(raw, server_hostname=host):
                return ""
    except ssl.SSLError:
        return "tls"
    except OSError:
        return "connect"


def check_internet(timeout: float = 7) -> dict:
    """Prova reale: HackMate scarica da GitHub (OpenCore, kext) e da Apple
    (macOS Recovery). Un semplice 'ping' non basterebbe.

    Restituisce {'ok', 'stage', 'message', 'clock_fixed', 'apple'}.
    stage: 'ok' | 'nolink' | 'noip' | 'dns' | 'connect' | 'tls'.
    """
    res = {"ok": False, "stage": "", "message": "", "clock_fixed": "", "apple": True}
    ifs = interfaces()
    if not any(i["ip"] for i in ifs):
        if any(i["carrier"] for i in ifs):
            res["stage"] = "noip"
            res["message"] = L("Il collegamento c'è, ma il router non ha ancora assegnato un indirizzo. "
                               "Attendo qualche secondo...",
                               "The link is up, but the router has not assigned an address yet. "
                               "Waiting a few seconds...")
        else:
            res["stage"] = "nolink"
            res["message"] = L("Nessun cavo di rete collegato e nessuna rete Wi-Fi configurata.",
                               "No network cable plugged in and no Wi-Fi network set up.")
        return res
    err = _tls_probe("github.com", timeout)
    if err in ("tls", ""):
        res["clock_fixed"] = fix_clock(timeout)
        if err == "tls" and res["clock_fixed"]:
            err = _tls_probe("github.com", timeout)
    if err:
        res["stage"] = err
        res["message"] = {
            "dns": L("Sei collegato alla rete locale, ma Internet non risponde (nomi dei siti non risolti). "
                     "Controlla che il router sia connesso.",
                     "You are connected to the local network, but the Internet is not answering "
                     "(site names cannot be resolved). Check that the router is online."),
            "connect": L("Sei collegato alla rete locale, ma non riesco a raggiungere GitHub. "
                         "Potrebbe esserci un blocco (rete aziendale, hotel) o una pagina di accesso.",
                         "You are connected to the local network, but GitHub cannot be reached. "
                         "There may be a block (company or hotel network) or a sign-in page."),
            "tls": L("La connessione sicura a GitHub non riesce: di solito è una rete con pagina di accesso "
                     "(hotel, università) o un filtro. Prova un'altra rete o l'hotspot del telefono.",
                     "The secure connection to GitHub fails: usually a network with a sign-in page "
                     "(hotel, university) or a filter. Try another network or your phone's hotspot."),
        }[err]
        return res
    res["ok"] = True
    res["stage"] = "ok"
    # Server da cui HackMate scarica macOS Recovery (HTTP semplice).
    try:
        socket.create_connection(("osrecovery.apple.com", 80), timeout=timeout).close()
    except OSError:
        res["apple"] = False
    res["message"] = L("Internet funziona.", "The Internet connection works.")
    return res


# --------------------------------------------------------------------------
# Wi-Fi (wpa_supplicant pilotato con wpa_cli)
# --------------------------------------------------------------------------

WPA_CONF = RUN / "wpa.conf"
WPA_CTRL = "/run/wpa_supplicant"


def _wpa(iface: str, *args: str, timeout: float = 10) -> tuple[int, str]:
    return run(["wpa_cli", "-p", WPA_CTRL, "-i", iface, *args], timeout=timeout)


def wifi_start(iface: str) -> bool:
    """Avvia wpa_supplicant sull'interfaccia, se non è già attivo."""
    rc, out = _wpa(iface, "ping", timeout=4)
    if rc == 0 and "PONG" in out:
        return True
    rfkill_unblock()
    write(WPA_CONF, f"ctrl_interface={WPA_CTRL}\nupdate_config=0\nap_scan=1\n")
    run(["ip", "link", "set", iface, "up"], timeout=5)
    rc, out = run(["wpa_supplicant", "-B", "-i", iface, "-c", str(WPA_CONF), "-D", "nl80211,wext"], timeout=15)
    if rc != 0:
        log(f"wpa_supplicant: {out.strip()}")
    for _ in range(20):
        rc, out = _wpa(iface, "ping", timeout=3)
        if rc == 0 and "PONG" in out:
            return True
        time.sleep(0.25)
    return False


def _decode_ssid(raw: str) -> str:
    """wpa_cli stampa i caratteri non ASCII come \\xNN."""
    if "\\" not in raw:
        return raw
    try:
        return raw.encode("latin-1").decode("unicode_escape").encode("latin-1").decode("utf-8", "replace")
    except (UnicodeError, ValueError):
        return raw


def parse_scan_results(text: str) -> list[dict]:
    """Converte 'wpa_cli scan_results' in reti uniche, dalla più forte."""
    best: dict[str, dict] = {}
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) < 5 or ":" not in parts[0]:
            continue
        ssid = _decode_ssid(parts[4])
        if not ssid or ssid.startswith("\x00"):
            continue  # rete nascosta
        try:
            signal = int(parts[2])
            freq = int(parts[1])
        except ValueError:
            continue
        flags = parts[3]
        if "EAP" in flags and "PSK" not in flags and "SAE" not in flags:
            security = "eap"
        elif "SAE" in flags and "PSK" not in flags:
            security = "sae"
        elif "PSK" in flags or "SAE" in flags:
            security = "psk"
        elif "WEP" in flags:
            security = "wep"
        elif "OWE" in flags:
            security = "owe"
        else:
            security = "open"
        net = {"ssid": ssid, "signal": signal, "freq": freq, "security": security}
        if ssid not in best or signal > best[ssid]["signal"]:
            best[ssid] = net
    return sorted(best.values(), key=lambda n: -n["signal"])


def signal_bars(dbm: int) -> int:
    """Da dBm a 1-4 tacche."""
    if dbm >= -55:
        return 4
    if dbm >= -67:
        return 3
    if dbm >= -78:
        return 2
    return 1


def wifi_scan(iface: str) -> list[dict]:
    if not wifi_start(iface):
        return []
    _wpa(iface, "scan")
    nets: list[dict] = []
    for _ in range(8):
        time.sleep(1)
        _, out = _wpa(iface, "scan_results")
        nets = parse_scan_results(out)
        if nets and _ >= 2:
            break
    return nets


def wifi_connect(iface: str, ssid: str, password: str, security: str) -> tuple[bool, str]:
    """Collega alla rete. Restituisce (riuscito, messaggio per l'utente)."""
    if security == "eap":
        return False, L("Questa rete richiede nome utente e password (rete aziendale/universitaria): "
                        "non è supportata. Usa un cavo, un'altra rete o l'hotspot del telefono.",
                        "This network asks for a user name and password (company/university network): "
                        "it is not supported. Use a cable, another network or your phone's hotspot.")
    if security in ("psk", "sae") and not 8 <= len(password.encode()) <= 63:
        return False, L("La password del Wi-Fi deve avere da 8 a 63 caratteri.",
                        "The Wi-Fi password must be 8 to 63 characters long.")
    if not wifi_start(iface):
        return False, L("Non riesco ad attivare la scheda Wi-Fi.", "The Wi-Fi adapter could not be turned on.")
    _wpa(iface, "remove_network", "all")
    rc, out = _wpa(iface, "add_network")
    net_id = out.strip().splitlines()[-1] if out.strip() else ""
    if rc != 0 or not net_id.isdigit():
        return False, L("Errore interno del Wi-Fi (add_network).", "Internal Wi-Fi error (add_network).")
    ssid_hex = ssid.encode("utf-8").hex()
    steps = [("ssid", ssid_hex), ("scan_ssid", "1")]
    if security == "psk":
        # Chiave derivata qui (PBKDF2): evita ogni problema con spazi e
        # caratteri speciali nella password.
        psk = hashlib.pbkdf2_hmac("sha1", password.encode(), ssid.encode("utf-8"), 4096, 32).hex()
        steps += [("key_mgmt", "WPA-PSK WPA-PSK-SHA256"), ("psk", psk), ("ieee80211w", "1")]
    elif security == "sae":
        steps += [("key_mgmt", "SAE"), ("sae_password", '"' + password.replace('"', '\\"') + '"'),
                  ("ieee80211w", "2")]
    elif security == "wep":
        steps += [("key_mgmt", "NONE"), ("wep_key0", '"' + password + '"')]
    elif security == "owe":
        steps += [("key_mgmt", "OWE"), ("ieee80211w", "2")]
    else:
        steps += [("key_mgmt", "NONE")]
    for key, value in steps:
        rc, out = _wpa(iface, "set_network", net_id, key, value)
        if "OK" not in out:
            log(f"wifi set_network {key}: {out.strip()}")
            if key in ("ieee80211w",):
                continue
            return False, L("La scheda Wi-Fi ha rifiutato le impostazioni di questa rete.",
                            "The Wi-Fi adapter rejected the settings for this network.")
    _wpa(iface, "select_network", net_id)
    deadline = time.time() + 30
    state = ""
    while time.time() < deadline:
        time.sleep(1)
        _, out = _wpa(iface, "status", timeout=4)
        state = ""
        for line in out.splitlines():
            if line.startswith("wpa_state="):
                state = line.split("=", 1)[1]
        if state == "COMPLETED":
            break
    if state != "COMPLETED":
        _wpa(iface, "remove_network", net_id)
        if security in ("psk", "sae", "wep"):
            return False, L("Collegamento non riuscito: controlla la password (maiuscole/minuscole) e riprova.",
                            "Could not connect: check the password (upper/lower case) and try again.")
        return False, L("Collegamento non riuscito: segnale troppo debole o rete non disponibile.",
                        "Could not connect: the signal is too weak or the network is unavailable.")
    # dhcpcd è già in esecuzione e nota il collegamento; lo sollecito comunque.
    run(["dhcpcd", "-n", iface], timeout=10)
    _remember_live_wifi(iface, ssid, password, security)
    for _ in range(25):
        if any(i["name"] == iface and i["ip"] for i in interfaces()):
            return True, L(f"Collegato a «{ssid}».", f'Connected to "{ssid}".')
        time.sleep(1)
    return False, L(f"Collegato a «{ssid}», ma il router non assegna un indirizzo. Riprova tra poco.",
                    f'Connected to "{ssid}", but the router is not assigning an address. Try again shortly.')


LIVE_WIFI = "wifi-live.json"          # in RUN


def _remember_live_wifi(iface: str, ssid: str, password: str, security: str) -> None:
    """La rete Wi-Fi a cui si è collegata la live, con la sua password, solo in memoria (/run, permessi 0600, mai nel
    registro): serve a dare a macOS 27 la stessa rete senza riscriverla (live_wifi). Sparisce allo spegnimento."""
    path = RUN / LIVE_WIFI
    try:
        path.unlink(missing_ok=True)
        path.parent.mkdir(parents=True, exist_ok=True)
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            json.dump({"iface": iface, "ssid": ssid, "password": password, "security": security}, f)
    except OSError as exc:
        log(f"wifi della live: {type(exc).__name__}")


def wifi_current(iface: str) -> str:
    """Il nome della rete Wi-Fi a cui è collegata adesso la scheda ('' se nessuna), da wpa_cli status."""
    rc, out = _wpa(iface, "status", timeout=4)
    if rc != 0:
        return ""
    fields = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    return _decode_ssid(fields.get("ssid", "")) if fields.get("wpa_state") == "COMPLETED" else ""


def live_wifi() -> dict:
    """La rete Wi-Fi della live, se la live è collegata adesso a quella che ha ricordato _remember_live_wifi:
    {'iface', 'ssid', 'password', 'security'}; {} altrimenti (collegata a mano, con il cavo, o a un'altra rete)."""
    try:
        saved = json.loads((RUN / LIVE_WIFI).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(saved, dict) or not saved.get("ssid") or not saved.get("iface"):
        return {}
    if wifi_current(str(saved["iface"])) != saved["ssid"]:
        return {}
    return {k: str(saved.get(k) or "") for k in ("iface", "ssid", "password", "security")}


# --------------------------------------------------------------------------
# Chiavette USB
# --------------------------------------------------------------------------

def _mounts() -> dict[str, str]:
    return {name: mnt for name, (mnt, _opts) in _mount_info().items()}


def _mount_info() -> dict[str, tuple[str, str]]:
    """Dispositivi montati: nome (sdb1) -> (punto di montaggio, opzioni)."""
    out = {}
    for line in read("/proc/mounts").splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[0].startswith("/dev/"):
            out[os.path.basename(parts[0])] = (parts[1].replace("\\040", " "), parts[3])
    return out


# Etichetta della ISO di HackMate-Live; Rufus in modalità «ISO» la accorcia a 11 caratteri (FAT32).
LIVE_LABELS = ("HACKMATE_LIVE", "HACKMATE_LI")
# File system su cui si salva un rapporto (o HackMate Assistenza): nome che vede chi usa la live.
SAVE_FS = {"vfat": "FAT32", "exfat": "exFAT", "ntfs": "NTFS"}
MIN_SAVE_BYTES = 2_000_000
# Sulla chiavetta della live la parte di avvio UEFI della ISO è una FAT di pochi MB: non è uno spazio per i dati.
LIVE_DATA_MIN = 256_000_000


def _int(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _sysfs_usb(name: str) -> bool:
    """Il disco sta dietro un controller USB (anche UAS, o un adattatore che lsblk non riconosce come «usb»)."""
    try:
        return "/usb" in os.path.realpath(SYS / "class/block" / name)
    except OSError:
        return False


def _sd_card(name: str) -> bool:
    """mmcblkN è una scheda SD nel lettore (sì) o la memoria eMMC saldata del computer (no)."""
    return read(SYS / "class/block" / name / "device/type").upper() == "SD"


def usb_disks() -> list[dict]:
    """Chiavette, dischi USB e schede SD (lsblk). Ogni disco collegato compare: chi chiama decide se si può usare.

    [{'name','dev','size','model','boot','live','usb','kind','mounted','fstype','label',
      'parts':[{'name','label','fstype','size'}]}]
    'usb': HackMate lo vede (trasporto «usb» per lsblk); 'kind': 'usb' o 'sd' (lettore di schede interno, che
    HackMate non elenca); 'fstype'/'label': file system sul disco intero, senza tabella delle partizioni;
    'boot': è la chiavetta da cui è partita la live; 'live': contiene HackMate-Live (la stessa o un'altra copia).
    """
    rc, out = run(["lsblk", "-J", "-b", "-o", "NAME,SIZE,TYPE,TRAN,VENDOR,MODEL,LABEL,FSTYPE"], timeout=10)
    if rc != 0:
        return []
    try:
        data = json.loads(out)
    except ValueError:
        return []
    boot = boot_disk()
    mounts = _mounts()
    disks = []
    for dev in data.get("blockdevices") or []:
        if dev.get("type") != "disk":
            continue
        name = dev.get("name") or ""
        tran = (dev.get("tran") or "").lower()
        if tran == "usb" or (tran in ("", "sata", "scsi", "ata") and name.startswith("sd") and _sysfs_usb(name)):
            kind = "usb"
        elif name.startswith("mmcblk") and "boot" not in name and "rpmb" not in name and _sd_card(name):
            kind = "sd"
        else:
            continue
        size = _int(dev.get("size"))
        if size == 0:
            continue  # lettore di schede vuoto
        vendor = (dev.get("vendor") or "").strip()
        model = (dev.get("model") or "").strip()
        label = " ".join(x for x in (vendor, model) if x) or (
            L("Scheda SD", "SD card") if kind == "sd" else L("Chiavetta USB", "USB stick"))
        parts = []
        for ch in dev.get("children") or []:
            parts.append({"name": ch.get("name", ""), "label": ch.get("label") or "",
                          "fstype": ch.get("fstype") or "", "size": _int(ch.get("size"))})
        mounted = any(n == name or n.startswith(name) for n in mounts)
        labels = [dev.get("label") or ""] + [p["label"] for p in parts]
        disks.append({
            "name": name, "dev": f"/dev/{name}", "size": size, "model": label,
            "boot": name == boot, "mounted": mounted, "parts": parts,
            "fstype": dev.get("fstype") or "", "label": dev.get("label") or "",
            "usb": tran == "usb", "kind": kind,
            "live": name == boot or any(x.upper() in LIVE_LABELS for x in labels),
        })
    return disks


FS_LABELS = {"vfat": "FAT32", "exfat": "exFAT", "ntfs": "NTFS (Windows)", "ext4": "Linux", "ext3": "Linux",
             "ext2": "Linux", "xfs": "Linux", "btrfs": "Linux", "swap": "Linux (swap)",
             "hfsplus": "Mac", "apfs": "Mac", "BitLocker": "BitLocker (Windows)"}


def _fs_name(fstype: str) -> str:
    if fstype == "iso9660":
        return L("immagine ISO", "ISO image")
    return FS_LABELS.get(fstype, fstype or L("non formattata", "not formatted"))


def describe_contents(disk: dict) -> str:
    """Frase che aiuta a riconoscere la chiavetta da ciò che contiene."""
    if disk.get("boot"):
        return L("contiene HackMate-Live (è la chiavetta da cui hai avviato)",
                 "contains HackMate-Live (it is the stick you booted from)")
    if disk.get("live"):
        return L("contiene HackMate-Live (un'altra copia, non quella da cui hai avviato)",
                 "contains HackMate-Live (another copy, not the one you booted from)")
    seen = []
    for p in disk.get("parts", []):
        if p["size"] < 50_000_000 and not p["label"]:
            continue
        kind = _fs_name(p["fstype"])
        seen.append(f"«{p['label']}» ({kind})" if p["label"] else kind)
    if not seen and not disk.get("parts") and disk.get("fstype"):
        kind = _fs_name(disk["fstype"])
        what = f"«{disk['label']}» ({kind})" if disk.get("label") else kind
        return L(f"contiene: {what}, su tutto il disco (senza partizioni)",
                 f"contains: {what}, on the whole disk (no partitions)")
    if not seen:
        return L("vuota o non formattata", "empty or not formatted")
    return L("contiene: ", "contains: ") + ", ".join(seen[:3])


def detach_disk(name: str) -> bool:
    """Scollega via software un disco USB (come 'rimozione sicura'): sparisce
    dal sistema finché non viene tolto e reinserito."""
    if not name or "/" in name:
        return False
    run(["sync"], timeout=30)
    try:
        with open(SYS / "block" / name / "device/delete", "w", encoding="ascii") as fh:
            fh.write("1\n")
        return True
    except OSError as exc:
        log(f"detach {name}: {exc}")
        return False


def find_partition_by_label(label: str) -> str:
    rc, out = run(["blkid", "-L", label], timeout=8)
    return out.strip().splitlines()[0] if rc == 0 and out.strip() else ""


def copy_report_to_stick(report_dir: Path, part: str = "", fstype: str = "vfat") -> tuple[bool, str]:
    """Copia il rapporto hardware sulla chiavetta: la partizione indicata (strada Stambha, o quella scelta da
    chi usa la live) oppure quella con etichetta HACKINTOSH, che è quella creata da HackMate."""
    if not part:
        part = find_partition_by_label("HACKINTOSH")
        fstype = "vfat"
        if not part:
            return False, L("Non trovo la chiavetta preparata da HackMate (etichetta HACKINTOSH).",
                            "The stick prepared by HackMate (label HACKINTOSH) was not found.")
    if not report_dir.is_dir():
        return False, L("Il rapporto hardware non è disponibile: ripeti la rilevazione.",
                        "The hardware report is not available: run the detection again.")
    folder = L("HackMate-Live-Rapporto", "HackMate-Live-Report")
    where, ours, err = _open_for_write(part, fstype if fstype in SAVE_FS else "vfat", RUN / "mnt-report")
    if err:
        return False, L("Non riesco ad aprire la chiavetta per scriverci il rapporto. ",
                        "The stick could not be opened to write the report. ") + err
    try:
        dest = Path(where) / folder
        try:
            dest.mkdir(exist_ok=True)
        except OSError as exc:
            log(f"report {part}: {exc}")
        rc, out = run(["cp", "-r", str(report_dir) + "/.", str(dest)], timeout=60)
        ok = rc == 0
    finally:
        _close(where, ours)
    if not ok:
        return False, L("Copia del rapporto non riuscita (spazio insufficiente?).",
                        "The report could not be copied (not enough space?).")
    return True, L(f"Rapporto salvato sulla chiavetta, nella cartella «{folder}» ({part}).",
                   f'Report saved on the stick, in the "{folder}" folder ({part}).')


# --------------------------------------------------------------------------
# Rapporto hardware per Anathema (macOS 27, progetto di ricerca)
# --------------------------------------------------------------------------

ANATHEMA_URL = "https://raw.githubusercontent.com/summythq/anathema-hwdb/main/data/compat.json"
ANATHEMA_COMPAT = RUN / "anathema-compat.json"
ANATHEMA_DIR = RUN / "anathema"


def fetch_anathema_compat(timeout: int = 20) -> Path | None:
    """Scarica il compat.json più recente di anathema-hwdb. Senza rete, o se il
    file non c'è ancora o non ha la forma attesa, None: la sonda usa la copia
    inclusa. Il file vecchio non viene mai sostituito da uno guasto."""
    part = RUN / "anathema-compat.part"
    RUN.mkdir(parents=True, exist_ok=True)
    rc, out = run(["curl", "-fsSL", "--max-time", str(timeout), "-o", str(part), ANATHEMA_URL], timeout=timeout + 5)
    if rc != 0:
        log(f"anathema compat: curl {rc} {out.strip()[:200]}")
        part.unlink(missing_ok=True)
        return ANATHEMA_COMPAT if ANATHEMA_COMPAT.is_file() else None
    try:
        import sys
        if str(LIB) not in sys.path:
            sys.path.insert(0, str(LIB))
        from hwprobe.anathema import valid_compat
        ok = valid_compat(json.loads(part.read_text(encoding="utf-8")))
    except (OSError, ValueError, ImportError) as exc:
        log(f"anathema compat: {exc}")
        ok = False
    if not ok:
        part.unlink(missing_ok=True)
        return ANATHEMA_COMPAT if ANATHEMA_COMPAT.is_file() else None
    part.replace(ANATHEMA_COMPAT)
    return ANATHEMA_COMPAT


def anathema_report(online: bool = True) -> dict:
    """Il rapporto della sonda (python3 -m hwprobe --anathema), con i file da
    inviare scritti in ANATHEMA_DIR. In caso di errore {'error': testo}."""
    compat = fetch_anathema_compat() if online else None
    run(["rm", "-rf", str(ANATHEMA_DIR)], timeout=10)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(LIB) + (":" + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    cmd = ["python3", "-m", "hwprobe", "--lang", get_lang(), "--anathema", "--json",
           "--anathema-out", str(ANATHEMA_DIR)]
    if compat:
        cmd += ["--anathema-compat", str(compat)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, env=env,
                              errors="replace", check=False, cwd="/")
        doc = json.loads(proc.stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
        log(f"anathema report: {exc}")
        return {"error": L("Non sono riuscito a preparare il rapporto.", "I could not prepare the report.")}
    if proc.stderr.strip():
        log("anathema report stderr: " + proc.stderr.strip()[-1000:])
    return doc if isinstance(doc, dict) else {"error": L("Rapporto non valido.", "Invalid report.")}


def save_candidates() -> list[dict]:
    """Dove si può salvare un rapporto (o HackMate Assistenza): ogni chiavetta collegata compare.

    Una voce per ogni partizione utilizzabile (FAT32, exFAT o NTFS, anche sul disco intero senza partizioni),
    con 'ok': True; per una chiavetta senza niente di utilizzabile una sola voce con 'ok': False, il motivo
    ('why') e cosa fare ('todo'). Della chiavetta di HackMate-Live si propone solo uno spazio dati vero (per
    esempio la FAT32 di una chiavetta scritta con Rufus in modalità «ISO», quando il sistema è in memoria), mai la
    piccola parte di avvio della ISO; non si formatta mai niente.
    [{'part','disk','label','fstype','model','size','ok','why','todo','live'}]"""
    mode = live_mode()
    bootdev = read(RUN / "bootdev")
    mounts = _mount_info()
    good, bad = [], []
    for disk in usb_disks():
        live = bool(disk.get("live") or disk.get("boot"))
        disk = dict(disk, live=live)
        base = {"disk": disk.get("name", ""), "model": disk.get("model") or "", "live": live}
        parts = disk.get("parts") or []
        if not parts and disk.get("fstype"):        # file system sul disco intero
            parts = [{"name": disk.get("name", ""), "label": disk.get("label") or "", "fstype": disk["fstype"],
                      "size": disk.get("size") or 0}]
        found, kinds, notes = [], [], []
        for p in parts:
            fs, size, pname = p.get("fstype") or "", p.get("size") or 0, p.get("name") or ""
            if not pname:
                continue
            if fs not in SAVE_FS:
                if fs and (size >= 50_000_000 or p.get("label")):
                    kinds.append(fs)
                continue
            if size < MIN_SAVE_BYTES or (disk.get("live") and size < LIVE_DATA_MIN):
                continue
            if disk.get("live") and f"/dev/{pname}" == bootdev and mode != "ram":
                notes.append("live-busy")
                continue
            info = mounts.get(pname)
            if info and "ro" in info[1].split(","):
                notes.append("ro")
                continue
            found.append(dict(base, part=f"/dev/{pname}", label=p.get("label") or "", fstype=fs, size=size,
                              ok=True, why="", todo=""))
        if found:
            good.extend(found)
            continue
        why, todo = _save_problem(disk, parts, kinds, notes)
        bad.append(dict(base, part="", label=disk.get("label") or "", fstype=disk.get("fstype") or "",
                        size=disk.get("size") or 0, ok=False, why=why, todo=todo))
    good.sort(key=lambda t: (t["live"], t["part"]))
    return good + bad


def _save_problem(disk: dict, parts: list, kinds: list, notes: list) -> tuple[str, str]:
    other = L("usa un'altra chiavetta formattata FAT32, exFAT o NTFS",
              "use another stick formatted FAT32, exFAT or NTFS")
    fmt = L("Formattarla qui la cancellerebbe tutta: non lo faccio io. Da Windows: Esplora file, tasto destro sulla "
            "chiavetta, «Formatta», exFAT; dal Mac: Utility Disco, «Inizializza», ExFAT.",
            "Formatting it here would erase all of it: I do not do that. From Windows: File Explorer, right-click the "
            "stick, \"Format\", exFAT; from a Mac: Disk Utility, \"Erase\", ExFAT.")
    if disk.get("live"):
        if "live-busy" in notes:
            return (L("è la chiavetta di HackMate-Live e il sistema la sta leggendo (non è caricato in memoria)",
                      "it is the HackMate-Live stick and the system is reading from it (it is not loaded in memory)"),
                    other[0].upper() + other[1:] + ".")
        return (L("è la chiavetta di HackMate-Live e non ha uno spazio per i dati: la sua parte di avvio non si tocca",
                  "it is the HackMate-Live stick and it has no data space: its boot part is not touched"),
                other[0].upper() + other[1:] + ".")
    if "ro" in notes:
        return (L("è aperta in sola lettura (forse è protetta da scrittura: alcune schede SD hanno una levetta)",
                  "it is open read-only (maybe it is write-protected: some SD cards have a small switch)"),
                L("Controlla la levetta, poi toglila e rimettila.", "Check the switch, then unplug it and plug it back."))
    if not parts:
        return (L("è vuota: non ha partizioni né un file system", "it is empty: no partitions and no file system"),
                fmt + " " + L("Oppure ", "Or ") + other + ".")
    if "BitLocker" in kinds:
        return (L("è cifrata con BitLocker", "it is encrypted with BitLocker"),
                L("Salva su un'altra chiavetta, oppure aprila in Windows e copiaci il file da lì.",
                  "Save to another stick, or open it in Windows and copy the file there."))
    if kinds:
        names = ", ".join(dict.fromkeys(_fs_name(k) for k in kinds))
        return (L(f"contiene solo {names}, su cui da qui non scrivo", f"it only holds {names}, which I do not write to here"),
                other[0].upper() + other[1:] + ". " + fmt)
    return (L("non ha partizioni formattate abbastanza grandi", "it has no formatted partition large enough"),
            fmt + " " + L("Oppure ", "Or ") + other + ".")


def save_targets() -> list[dict]:
    """Solo le destinazioni utilizzabili di save_candidates()."""
    return [t for t in save_candidates() if t.get("ok")]


def _open_for_write(part: str, fstype: str, mnt: Path) -> tuple[str, bool, str]:
    """Apre in scrittura una partizione FAT32/exFAT/NTFS: (cartella, montata da noi, errore).
    Se è già aperta in scrittura (montata a mano, o rimasta aperta) si usa lì; in sola lettura no."""
    info = _mount_info().get(os.path.basename(part))
    if info:
        if "ro" in info[1].split(","):
            return "", False, L("La chiavetta è aperta in sola lettura: toglila e rimettila.",
                                "The stick is open read-only: unplug it and plug it back.")
        return info[0], False, ""
    mnt.mkdir(parents=True, exist_ok=True)
    if fstype == "ntfs":
        # ntfs3 è nel kernel; ntfs-3g (FUSE) si prova solo se c'è.
        tries = [["mount", "-t", "ntfs3", "-o", "rw", part, str(mnt)]]
        if shutil.which("ntfs-3g"):
            tries.append(["mount", "-t", "ntfs-3g", "-o", "rw", part, str(mnt)])
    elif fstype == "vfat":
        tries = [["mount", "-t", "vfat", "-o", "rw,utf8", part, str(mnt)]]
    else:
        tries = [["mount", "-t", fstype, "-o", "rw", part, str(mnt)]]
    for cmd in tries:
        rc, out = run(cmd, timeout=20)
        if rc == 0:
            return str(mnt), True, ""
        log(f"mount {part} ({cmd[2]}): {out.strip()}")
    if fstype == "ntfs":
        return "", False, L("La chiavetta NTFS non si apre in scrittura: di solito Windows non l'ha chiusa del tutto "
                            "(avvio rapido o ibernazione). Collegala a Windows, usa «Rimozione sicura» e riprova, "
                            "oppure usa una chiavetta FAT32 o exFAT.",
                            "The NTFS stick cannot be opened for writing: usually Windows did not close it fully "
                            "(fast startup or hibernation). Plug it into Windows, use \"Safely remove\" and try "
                            "again, or use a FAT32 or exFAT stick.")
    return "", False, L("Non riesco ad aprire la chiavetta: se è aperta altrove, toglila e rimettila.",
                        "The stick could not be opened: if it is in use elsewhere, unplug it and plug it back.")


def _close(mnt: str, ours: bool) -> None:
    run(["sync"], timeout=60)
    if ours:
        run(["umount", mnt], timeout=30)


def copy_files_to_partition(part: str, files: list[str], folder: str, fstype: str = "vfat") -> tuple[bool, str]:
    """Copia dei file in una cartella di una partizione FAT32/exFAT/NTFS (anche un disco intero senza
    partizioni), poi la smonta. Non formatta e non cancella nulla di ciò che c'era. Il tipo va indicato: il
    modulo exfat del kernel si carica solo se richiesto per nome."""
    if not part.startswith("/dev/") or "/" in folder or not folder or fstype not in SAVE_FS:
        return False, L("Destinazione non valida.", "Invalid destination.")
    where, ours, err = _open_for_write(part, fstype, RUN / "mnt-save")
    if err:
        return False, err
    ok = True
    try:
        dest = Path(where) / folder
        dest.mkdir(exist_ok=True)
        for f in files:
            rc, out = run(["cp", "-r", str(f), str(dest)], timeout=60)
            ok = ok and rc == 0
    except OSError as exc:
        log(f"save {part}: {exc}")
        ok = False
    finally:
        _close(where, ours)
    if not ok:
        return False, L("Copia non riuscita (chiavetta piena o protetta da scrittura?).",
                        "The copy failed (stick full or write-protected?).")
    return True, L(f"Salvato sulla chiavetta, nella cartella «{folder}» ({part}). Ora puoi toglierla.",
                   f'Saved on the stick, in the "{folder}" folder ({part}). You can unplug it now.')


# --------------------------------------------------------------------------
# Rilevazione hardware (pacchetto hwprobe, in un processo separato)
# --------------------------------------------------------------------------

SPEC = RUN / "spec.json"
SPEC_DISABLED = RUN / "spec-disabled"
REPORT_DIR = RUN / "report"
HW_CACHE = RUN / "hw.json"


def probe_hardware() -> dict:
    """Esegue la rilevazione a basso livello e la confronta con quella di
    HackMate. Restituisce il documento JSON di 'python3 -m hwprobe' con in più
    'error' (stringa vuota se è andato tutto bene)."""
    run(["udevadm", "settle", "--timeout=10"], timeout=15)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(LIB) + (":" + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    lang = get_lang()
    env["HML_LANG"] = lang
    cmd = ["python3", "-m", "hwprobe", "--lang", lang, "--json", "--summary", "--checks",
           "--spec", str(SPEC), "--report", str(REPORT_DIR)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, env=env,
                              errors="replace", check=False, cwd="/")
    except (OSError, subprocess.TimeoutExpired) as exc:
        log(f"hwprobe: {exc}")
        return {"error": L("La rilevazione non ha risposto in tempo.", "The detection did not answer in time."),
                "summary": [], "checks": []}
    if proc.stderr.strip():
        log("hwprobe stderr: " + proc.stderr.strip()[-2000:])
    try:
        doc = json.loads(proc.stdout)
    except ValueError:
        log(f"hwprobe rc={proc.returncode} stdout non valido: {proc.stdout[:500]}")
        SPEC.unlink(missing_ok=True)
        return {"error": L("La rilevazione avanzata non è riuscita: HackMate userà la propria.",
                           "The advanced detection failed: HackMate will use its own."),
                "summary": [], "checks": []}
    doc["error"] = ""
    doc["lang"] = lang
    # Il file di correzioni serve solo se c'è davvero qualcosa da correggere.
    if not doc.get("corrections"):
        SPEC.unlink(missing_ok=True)
    write(HW_CACHE, json.dumps(doc, ensure_ascii=False))
    return doc


def cached_hardware() -> dict | None:
    """L'ultima rilevazione, se è nella lingua corrente (i testi degli
    avvisi sono già tradotti dentro il documento)."""
    try:
        doc = json.loads(HW_CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict) or doc.get("lang", "it") != get_lang():
        return None
    return doc


def corrections_enabled() -> bool:
    return SPEC.exists() and not SPEC_DISABLED.exists()


def set_corrections_enabled(enabled: bool) -> None:
    if enabled:
        SPEC_DISABLED.unlink(missing_ok=True)
    else:
        write(SPEC_DISABLED, "1\n")


# --------------------------------------------------------------------------
# Stato della procedura guidata (sopravvive al riavvio del terminale)
# --------------------------------------------------------------------------

STATE = RUN / "guide-state.json"


def load_state() -> dict:
    try:
        data = json.loads(STATE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(state: dict) -> None:
    write(STATE, json.dumps(state, ensure_ascii=False))


# --------------------------------------------------------------------------
# Verifica della chiavetta preparata da HackMate
# --------------------------------------------------------------------------

def verify_stick() -> dict:
    """Controlla (in sola lettura) che la chiavetta contenga ciò che serve.

    {'found': bool, 'part': str, 'opencore': bool, 'config': bool, 'recovery': bool,
     'kexts': [nomi] | None, 'audio': hmlaudio.state_from(...) | None}
    'kexts' sono i driver di macOS trovati in EFI/OC/Kexts (None se la
    cartella non si legge).
    """
    res = {"found": False, "part": "", "opencore": False, "config": False, "recovery": False, "kexts": None,
           "audio": None}
    run(["udevadm", "settle", "--timeout=5"], timeout=8)
    part = find_partition_by_label("HACKINTOSH")
    if not part:
        return res
    res["found"] = True
    res["part"] = part
    mnt = RUN / "mnt-verify"
    mnt.mkdir(parents=True, exist_ok=True)
    rc, out = run(["mount", "-t", "vfat", "-o", "ro", part, str(mnt)], timeout=20)
    if rc != 0:
        log(f"verify mount {part}: {out.strip()}")
        return res
    try:
        res["opencore"] = (mnt / "EFI/OC/OpenCore.efi").exists() and (mnt / "EFI/BOOT/BOOTx64.efi").exists()
        res["config"] = (mnt / "EFI/OC/config.plist").exists()
        rec = mnt / "com.apple.recovery.boot"
        try:
            res["recovery"] = any(n.lower().endswith((".dmg", ".chunklist")) for n in os.listdir(rec))
        except OSError:
            res["recovery"] = False
        res["kexts"] = list_kexts(mnt / "EFI/OC/Kexts")
        try:
            import hmlaudio
            res["audio"] = hmlaudio.state_from(mnt / "EFI/OC")
        except Exception as exc:  # noqa: BLE001 - the audio option is optional
            log(f"verify audio: {exc}")
    finally:
        run(["umount", str(mnt)], timeout=30)
    return res


def list_kexts(folder) -> list[str] | None:
    """Nomi (senza '.kext') dei kext di una cartella EFI/OC/Kexts che hanno
    almeno il proprio Info.plist; None se la cartella non si legge."""
    try:
        names = sorted(os.listdir(folder), key=str.lower)
    except OSError:
        return None
    out = []
    for name in names:
        if name.startswith(".") or not name.lower().endswith(".kext"):
            continue
        if (Path(folder) / name / "Contents" / "Info.plist").exists():
            out.append(name[:-5])
    return out


HACKMATE_HISTORY = Path(os.environ.get("HML_HACKMATE_HOME", "/root/.hackmate")) / "history"


def last_build() -> dict:
    """L'ultima preparazione registrata da HackMate in questa sessione:
    {'macos': 'macOS Sequoia (15)', 'wifi': 'itlwm'}; vuoto se non ce n'è.
    Il sistema vive in memoria: ciò che si trova è di questa accensione."""
    best: dict = {}
    try:
        files = list(HACKMATE_HISTORY.glob("*.json"))
    except OSError:
        return {}
    for path in files:
        try:
            rec = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict) and isinstance(rec.get("timestamp"), (int, float)):
            if not best or rec["timestamp"] > best["timestamp"]:
                best = rec
    if not best:
        return {}
    name = str(best.get("macos_version") or "")
    return {"macos": "" if name == "unknown" else name, "wifi": str(best.get("wifi_kext_mode") or "")}


def _version_key(text: str) -> tuple[int, ...]:
    """'macOS Catalina (10.15)' oppure '10.15' -> (10, 15); () se non si legge."""
    import re
    m = re.search(r"(\d+(?:\.\d+)*)\)?\s*$", str(text))
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def compare_macos(build: dict | None = None, doc: dict | None = None) -> dict:
    """La versione di macOS scelta in HackMate rispetto a quella consigliata
    per questo computer (sezione 'macos' dell'ultima rilevazione).

    {'chosen': nome, 'recommended': nome, 'relation': 'same'|'newer'|'older'|'unknown', 'reasons': [...]}
    'reasons' sono i limiti che la versione scelta, più recente, non evita.
    """
    build = last_build() if build is None else build
    doc = cached_hardware() if doc is None else doc
    advice = (doc or {}).get("macos") or {}
    chosen = str((build or {}).get("macos") or "")
    recommended = str((advice.get("recommended") or {}).get("name") or "")
    res = {"chosen": chosen, "recommended": recommended, "relation": "unknown", "reasons": []}
    a, b = _version_key(chosen), _version_key(recommended)
    if not a or not b:
        return res
    if a == b:
        res["relation"] = "same"
    elif a < b:
        res["relation"] = "older"
    else:
        res["relation"] = "newer"
        res["reasons"] = [r for r in advice.get("reasons") or []
                          if isinstance(r, dict) and _version_key(r.get("max", "")) < a]
    return res


KEXT_EXTRA = "/usr/share/hackmate-live/kext-extra"


def kext_extra(root: str = KEXT_EXTRA) -> dict:
    """{nome del kext: file zip} dei kext storici inclusi nella chiavetta (cartella kext-extra), letti da
    elenco.json, che scrive la build. Vuoto se la cartella non c'è."""
    try:
        with open(os.path.join(root, "elenco.json"), encoding="utf-8") as f:
            voci = json.load(f)
    except (OSError, ValueError):
        return {}
    out: dict = {}
    for v in voci if isinstance(voci, list) else []:
        for k in v.get("kexts") or []:
            out.setdefault(str(k), str(v.get("file", "")))
    return out


def check_kexts(present: list[str] | None, doc: dict | None = None, build: dict | None = None) -> dict:
    """Confronta i kext trovati sulla chiavetta con quelli che servono
    all'hardware rilevato (sezione 'kexts' dell'ultima rilevazione).

    {'checked': bool, 'count': int, 'level': 'ok'|'info'|'warn', 'items': [...], 'others': [nomi]}
    'checked' è falso se manca uno dei due termini del confronto: in quel
    caso non si afferma nulla.
    """
    res = {"checked": False, "count": len(present or []), "level": "ok", "items": [], "others": []}
    doc = cached_hardware() if doc is None else doc
    expected = (doc or {}).get("kexts")
    if present is None or not isinstance(expected, dict) or not expected.get("items"):
        return res
    wireless = (build if build is not None else last_build()).get("wifi") != "none"
    try:
        from hwprobe import kexts as rules
        found = rules.missing(expected, present, wireless=wireless)
    except Exception as exc:  # noqa: BLE001 - è un controllo in più: non deve fermare la guida
        log(f"controllo kext: {type(exc).__name__}: {exc}")
        return res
    res.update(checked=True, level=found["level"], items=found["items"], others=found["others"])
    log(f"kext sulla chiavetta: {res['count']}; mancanti: "
        f"{[i.get('id') for i in res['items']]} altri: {res['others']}")
    return res


def verify_stambha_stick(preferred: str = "") -> dict:
    """Controlla (in sola lettura) che una chiavetta USB contenga Stambha:
    il suo programma di avvio e la sua configurazione su una partizione FAT.

    {'found': bool, 'part': str, 'boot': bool, 'config': bool}
    'preferred' è il nome del disco scelto nella guida (es. 'sdb'): viene
    guardato per primo.
    """
    res = {"found": False, "part": "", "boot": False, "config": False}
    run(["udevadm", "settle", "--timeout=5"], timeout=8)
    disks = sorted(usb_disks(), key=lambda d: d["name"] != preferred)
    mnt = RUN / "mnt-verify"
    mnt.mkdir(parents=True, exist_ok=True)
    for disk in disks:
        for p in disk["parts"]:
            if p["fstype"] != "vfat" or not p["name"]:
                continue
            part = f"/dev/{p['name']}"
            rc, out = run(["mount", "-t", "vfat", "-o", "ro", part, str(mnt)], timeout=20)
            if rc != 0:
                log(f"verify mount {part}: {out.strip()}")
                continue
            try:
                folder = mnt / "EFI" / "stela"
                if not folder.is_dir():
                    continue
                res.update(found=True, part=part)
                res["config"] = (folder / "stela.cfg").exists()
                boot = mnt / "EFI" / "BOOT"
                try:
                    res["boot"] = any(n.lower() == "bootx64.efi" for n in os.listdir(boot))
                except OSError:
                    res["boot"] = False
                return res
            finally:
                run(["umount", str(mnt)], timeout=30)
    return res

