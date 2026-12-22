#!/usr/bin/env python3
"""Modalità assistita: una persona di fiducia segue questo computer dalla sua console web, passo per passo.

Sono due pezzi:

* l'agente (python3 hmlassist.py --agente), un processo a parte che resta acceso anche quando la guida si chiude per
  lasciare il posto a HackMate o Stambha. Parla col portalino (hmlassist_rete.py), manda registri ed esiti e riceve
  le richieste;
* le funzioni usate dalla guida (avvia, ferma, stato, rispondi). I due si parlano con file in /run/hml/assist, che
  solo root può leggere.

Che cosa può fare chi assiste:

* i CONTROLLI (rapporto hardware, rete, dischi, registri...) partono subito: leggono e basta;
* i PASSI aprono una schermata o uno strumento e aspettano ogni volta il sì di chi sta davanti al computer.

Non esiste un comando per eseguire altro, scrivere su un disco o inserire password e licenze: tutto quello resta alle
domande della guida, da rispondere con la tastiera di questo computer. Prima che la persona sia accettata non parte
nessun dato, e da ogni testo mandato si tolgono numeri di serie, indirizzi e password (pulisci()).
"""

from __future__ import annotations

import base64
import collections
import json
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

import hmlsys as hs
from hmlassist_rete import MAX_MESSAGGIO, Cifra, ErroreRete, Portalino, normalizza_indirizzo, nuovo_codice
from hmli18n import L

DIR = hs.RUN / "assist"
STATO = DIR / "stato.json"          # agente -> guida
RISPOSTE = DIR / "risposte.jsonl"   # guida -> agente
ATTIVA = DIR / "attiva"             # c'è mentre l'agente è acceso: hml-run-* copiano lo schermo degli strumenti
SCHERMO = DIR / "schermo.txt"       # lo scrive hmlschermo.py
STRUMENTO = hs.RUN / "tool-running"  # hml-session: quale strumento ha preso il posto della guida
CONF = Path(os.environ.get("HML_ASSIST_CONF", "/etc/hackmate-live/assistenza.conf"))
LOG_DIR = Path(os.environ.get("HML_LOG_DIR", "/var/log"))

PAUSA = 3.0                 # secondi tra una lettura e l'altra del portalino
PAUSA_ATTESA = 6.0          # quando non è ancora collegato nessuno
SCADENZA_PASSO = 600        # dopo dieci minuti senza risposta una richiesta decade
STRUTTURA = ("t", "stato", "cid", "id", "passo")    # parti fisse dei messaggi: non sono testo di questo computer
MAX_RIGHE = 150             # righe di un registro in un solo invio


def versione() -> str:
    for riga in hs.read("/etc/hackmate-live/release").splitlines():
        if riga.startswith("HML_VERSION="):
            return riga.split("=", 1)[1].strip("'\"")
    return ""


def controlli() -> list[tuple[str, str]]:
    """Le letture che partono senza chiedere: [(id, nome)]"""
    return [
        ("hardware", L("Rapporto hardware", "Hardware report")),
        ("internet", L("Controllo di Internet", "Internet check")),
        ("dischi", L("Dischi e partizioni", "Disks and partitions")),
        ("chiavetta", L("Controllo della chiavetta preparata", "Check of the prepared stick")),
        ("avvio", L("Registri di avvio di OpenCore e macOS", "OpenCore and macOS boot logs")),
        ("anathema", L("Stato di Anathema (macOS 27)", "Anathema status (macOS 27)")),
        ("kernel", L("Errori del kernel", "Kernel errors")),
        ("registri", L("Ultime righe di tutti i registri", "Last lines of every log")),
    ]


def passi() -> list[tuple[str, str]]:
    """Quello che chiede il sì di chi è davanti al computer: [(id, nome)]"""
    return [
        ("vai-internet", L("Apri il passo Internet", "Open the Internet step")),
        ("vai-computer", L("Apri il passo Il tuo computer", "Open the Your computer step")),
        ("vai-chiavetta", L("Apri il passo Chiavetta", "Open the USB stick step")),
        ("vai-pronti", L("Apri il passo Si parte", "Open the Ready step")),
        ("hackmate", L("Avvia HackMate", "Start HackMate")),
        ("stambha", L("Avvia Stambha", "Start Stambha")),
        ("schermata-anathema", L("Apri Anathema (macOS 27)", "Open Anathema (macOS 27)")),
        ("riavvia", L("Riavvia il computer", "Reboot the computer")),
    ]


# --------------------------------------------------------------------------
# Quello che non deve uscire da questo computer
# --------------------------------------------------------------------------

ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[PX^_][^\x1b]*\x1b\\|[ -/]*[0-~])")
_CONTROLLO = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_REGOLE = [
    (re.compile(r"https?://[^\s\"'<>]*(?:/p/|[?])[^\s\"'<>]*"), "[url]"),       # indirizzi con dentro una chiave
    (re.compile(r"(https?://)[^\s/@\"']+@"), r"\1[...]@"),
    (re.compile(r"\b(?:gh[pousr]_|github_pat_)\w{20,}"), "[token]"),
    (re.compile(r"\b[0-9A-Fa-f]{8}-(?:[0-9A-Fa-f]{4}-){3}[0-9A-Fa-f]{12}\b"), "[uuid]"),
    (re.compile(r"\b[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}\b"), "[mac]"),
    (re.compile(r"(?<![\w:.])(?=[0-9A-Fa-f:]*[0-9])(?:[0-9A-Fa-f]{1,4}:){3,7}(?::?[0-9A-Fa-f]{1,4})(?![\w:])"), "[ip]"),
    (re.compile(r"(?<![\w:.])[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4})*::(?:[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4})*)?(?![\w:])"),
     "[ip]"),
    (re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"), "[email]"),
    (re.compile(r"(?i)\b((?:system|board|disk|chassis)?[ _-]?serial(?:[ _-]?(?:number|no|num))?|s/n|mlb|smuuid|systemuuid|"
                r"ssid|psk|passphrase|password|passwd)(\"?\s*[:=]\s*)(\"[^\"\n]*\"|\S+)"), r"\1\2[...]"),
]
# Quattro numeri con i punti: un indirizzo, a meno che la riga non parli di versioni (1.0.0.8 di un kext).
_IPV4 = re.compile(r"(?<![\w.-])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\w-]|\.\d)")
# I dati grezzi di hwprobe/igpu.py: servono identici, quindi non passano dalle regole. Solo se sono davvero quelli.
_BLOCCO = re.compile(r"(-----BEGIN (VBT|EDID)-----\n([A-Za-z0-9+/=\n]{1,100000})\n-----END \2-----)")
_INUTILI = {"to be filled by o.e.m.", "default string", "none", "not specified", "system serial number", "0123456789",
            "not applicable", "unknown", "123456789", "empty", "oem", "n/a"}


def valori_privati() -> list[str]:
    """I valori di questo computer da cercare alla lettera: numeri di serie, nome del Wi-Fi, credenziali di macOS 27."""
    trovati = [hs.read(hs.SYS / "class/dmi/id" / n) for n in
               ("product_serial", "board_serial", "chassis_serial", "product_uuid", "board_asset_tag",
                "chassis_asset_tag")]
    rc, out = hs.run(["lsblk", "-dn", "-o", "SERIAL"], timeout=8)
    if rc == 0:
        trovati += out.splitlines()
    for iface in (i["name"] for i in hs.interfaces() if i.get("wifi")):
        rc, out = hs.run(["wpa_cli", "-p", "/run/wpa_supplicant", "-i", iface, "status"], timeout=4)
        trovati += [r.split("=", 1)[1] for r in out.splitlines() if r.startswith("ssid=")]
    try:
        import hmlanathema as hana
        trovati += list(hana.macos_login())
    except Exception as exc:  # noqa: BLE001 - l'area di Anathema può non esserci
        hs.log(f"assistenza, credenziali: {exc}")
    puliti = {" ".join(t.split()) for t in trovati}
    return sorted((t for t in puliti if len(t) >= 4 and t.lower() not in _INUTILI and len(set(t)) > 1),
                  key=len, reverse=True)


def _dati_grafica(nome: str, b64: str) -> bool:
    """Vero se il blocco è una tabella video del BIOS o un EDID già senza numero di serie."""
    from hwprobe import igpu
    try:
        dati = base64.b64decode(b64.replace("\n", ""), validate=True)
    except ValueError:
        return False
    return dati[:4] == igpu.VBT_SIGNATURE if nome == "VBT" else bool(dati) and igpu.edid_without_serial(dati) == dati


def pulisci(testo: str, privati: list[str] = ()) -> str:
    testo = _CONTROLLO.sub("", ANSI.sub("", str(testo).replace("\r\n", "\n")))
    pezzi, da = [], 0
    for m in _BLOCCO.finditer(testo):
        if _dati_grafica(m.group(2), m.group(3)):
            pezzi += [_pulisci(testo[da:m.start()], privati), m.group(1)]
            da = m.end()
    return "".join(pezzi) + _pulisci(testo[da:], privati)


def _pulisci(testo: str, privati: list[str]) -> str:
    for valore in privati:
        testo = re.sub(r"(?<!\w)" + re.escape(valore) + r"(?!\w)", "[privato]", testo, flags=re.I)
    for regola, al_posto in _REGOLE:
        testo = regola.sub(al_posto, testo)
    return "\n".join(r if re.search(r"(?i)\bver(?:s\w*)?\b", r) else _IPV4.sub("[ip]", r) for r in testo.split("\n"))


def pulisci_tutto(cosa, privati: list[str]):
    if isinstance(cosa, str):
        return pulisci(cosa, privati)
    if isinstance(cosa, dict):
        return {k: pulisci_tutto(v, privati) for k, v in cosa.items()}
    if isinstance(cosa, (list, tuple)):
        return [pulisci_tutto(v, privati) for v in cosa]
    return cosa


# --------------------------------------------------------------------------
# Per la guida
# --------------------------------------------------------------------------

def indirizzo() -> str:
    """Il portalino: quello scritto qui, oppure quello messo nella ISO alla costruzione. '' se non c'è."""
    scelto = hs.read(DIR / "indirizzo")
    if not scelto:
        for riga in hs.read(CONF).splitlines():
            if riga.startswith("HML_ASSIST_URL="):
                scelto = riga.split("=", 1)[1].strip().strip("'\"")
    return normalizza_indirizzo(scelto) if scelto else ""


def imposta_indirizzo(testo: str) -> bool:
    buono = normalizza_indirizzo(testo)
    if buono:
        _cartella()
        hs.write(DIR / "indirizzo", buono + "\n")
    return bool(buono)


def _cartella() -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(DIR, 0o700)


def _vivo(pid) -> bool:
    try:
        os.kill(int(pid), 0)
        stat = hs.read(f"/proc/{int(pid)}/stat")
        return not stat or stat.split(") ", 1)[1].split()[0] not in ("Z", "X")
    except (OSError, ValueError, TypeError, IndexError):
        return False


def stato() -> dict:
    """{} se l'assistenza è spenta, altrimenti {'pid', 'fase', 'codice', 'chi', 'errore', 'richiesta', 'messaggi', 'fatti'}.
    fase: 'attesa' (del collegamento), 'chiede' (qualcuno vuole entrare), 'collegato'."""
    if not ATTIVA.exists():         # guardato ogni secondo dalla guida: di solito finisce qui
        return {}
    try:
        doc = json.loads(STATO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) and _vivo(doc.get("pid")) else {}


def avvia() -> tuple[bool, str]:
    if stato():
        return True, ""
    if not indirizzo():
        return False, L("Manca l'indirizzo del portalino.", "The portal address is missing.")
    try:
        _cartella()
        for f in (STATO, RISPOSTE, SCHERMO):
            f.unlink(missing_ok=True)
        with open(LOG_DIR / "hml-assistenza.log", "ab") as log:
            proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--agente"], stdout=log, stderr=log,
                                    stdin=subprocess.DEVNULL, start_new_session=True, cwd="/")
    except OSError as exc:
        hs.log(f"assistenza: {exc}")
        return False, L("Non riesco ad avviare la modalità assistita.", "Assisted mode could not be started.")
    for _ in range(100):
        if stato():
            return True, ""
        if proc.poll() is not None:
            break
        time.sleep(0.1)
    return False, L("La modalità assistita si è chiusa subito: vedi /var/log/hml-assistenza.log.",
                    "Assisted mode closed at once: see /var/log/hml-assistenza.log.")


def rispondi(**campi) -> None:
    """Risposta della guida all'agente: tipo='accesso' (ok, cid), 'passo' (ok, id, motivo) o 'fine'."""
    try:
        with open(RISPOSTE, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(campi, ensure_ascii=False) + "\n")
    except OSError as exc:
        hs.log(f"assistenza, risposta: {exc}")


def ferma() -> None:
    """Chiude il collegamento. L'agente ha due secondi per salutare, poi viene fermato comunque."""
    pid = stato().get("pid")
    if pid:
        rispondi(tipo="fine")
        for segnale in (None, signal.SIGTERM, getattr(signal, "SIGKILL", signal.SIGTERM)):
            if segnale is not None:
                try:
                    os.kill(pid, segnale)
                except OSError:
                    break
            scade = time.time() + 2
            while _vivo(pid) and time.time() < scade:
                time.sleep(0.1)
            if not _vivo(pid):
                break
    for f in (ATTIVA, STATO, RISPOSTE, SCHERMO):
        f.unlink(missing_ok=True)


# --------------------------------------------------------------------------
# I controlli: (livello, testo, dettagli). Livelli: ok, avviso, errore.
# --------------------------------------------------------------------------

def _grafica_intel() -> str:
    """Letta sul momento: il file c'è solo dopo il rapporto per Anathema."""
    try:
        from hwprobe import i18n, igpu
        i18n.set_language(hs.get_lang())
        doc = igpu.collect("/", "/dev/mem")
        return "\n\n".join(t for t in (igpu.render_text(doc), igpu.render_data(doc)) if t) if doc else ""
    except Exception as exc:  # noqa: BLE001 - è un'aggiunta: il resto del rapporto parte comunque
        hs.log(f"assistenza, grafica Intel: {exc}")
        return ""


def controllo_hardware() -> tuple[str, str, str]:
    doc = hs.cached_hardware() or hs.probe_hardware()
    if doc.get("error"):
        return "errore", doc["error"], ""
    righe = [f"{r[0]}: {r[1]}" for r in doc.get("summary") or [] if len(r) >= 2]
    problemi = [c for c in doc.get("checks") or [] if c.get("level") in ("block", "warn")]
    for c in problemi:
        righe.append(f"[{'NO' if c['level'] == 'block' else '!!'}] {c.get('title', '')} - {c.get('detail', '')} {c.get('fix', '')}")
    for f in sorted(hs.REPORT_DIR.glob("*.txt")) if hs.REPORT_DIR.is_dir() else []:
        if f.name != "grafica-intel.txt":
            righe += ["", f"=== {f.name}", hs.read(f)]
    grafica = _grafica_intel()               # per ultima: se il testo è troppo lungo si taglia l'inizio
    if grafica:
        righe += ["", "=== grafica-intel.txt", grafica]
    livello = "errore" if any(c["level"] == "block" for c in problemi) else "avviso" if problemi else "ok"
    return livello, L(f"Hardware riconosciuto, {len(problemi)} avvisi", f"Hardware detected, {len(problemi)} warnings"), \
        "\n".join(righe)


def controllo_internet() -> tuple[str, str, str]:
    res = hs.check_internet()
    schede = "\n".join(f"{i['name']}: driver {i.get('driver') or '?'}, {'Wi-Fi' if i.get('wifi') else L('cavo', 'cable')}, "
                       f"{L('collegata', 'link up') if i.get('carrier') else L('non collegata', 'no link')}, "
                       f"{L('con indirizzo', 'has address') if i.get('ip') else L('senza indirizzo', 'no address')}"
                       for i in hs.interfaces())
    if not res.get("ok"):
        return "errore", res.get("message") or res.get("stage") or "?", schede
    if not res.get("apple"):
        return "avviso", L("Internet funziona, ma i server Apple non rispondono",
                           "The Internet works, but Apple's servers do not answer"), schede
    return "ok", L("Internet funziona, i server Apple rispondono", "The Internet works, Apple's servers answer"), schede


def controllo_dischi() -> tuple[str, str, str]:
    rc, out = hs.run(["lsblk", "-o", "NAME,SIZE,TYPE,FSTYPE,LABEL,MODEL,TRAN,RO,MOUNTPOINT"], timeout=15)
    if rc != 0:
        return "errore", L("Non riesco a leggere i dischi", "The disks could not be read"), out
    avvio = hs.boot_disk()
    return "ok", L(f"Dischi letti (la live è partita da: {avvio or '?'})", f"Disks read (live booted from: {avvio or '?'})"), out


def controllo_chiavetta() -> tuple[str, str, str]:
    res = hs.verify_stick()
    if not res.get("found"):
        return "avviso", L("Nessuna chiavetta preparata da HackMate (etichetta HACKINTOSH)",
                           "No stick prepared by HackMate (label HACKINTOSH)"), ""
    pezzi = [("OpenCore", res.get("opencore")), ("config.plist", res.get("config")), ("Recovery", res.get("recovery"))]
    righe = [f"{nome}: {'OK' if c_e else L('MANCA', 'MISSING')}" for nome, c_e in pezzi]
    righe.append("kext: " + (", ".join(res["kexts"]) if res.get("kexts") else L("nessuno letto", "none read")))
    mancanti = ["/".join(k.get("any_of") or [str(k.get("id", "?"))]) for k in hs.check_kexts(res.get("kexts"))["items"]]
    if mancanti:
        righe.append(L("kext mancanti: ", "missing kexts: ") + ", ".join(mancanti))
    if not all(c_e for _n, c_e in pezzi):
        return "errore", L("La chiavetta è incompleta", "The stick is incomplete"), "\n".join(righe)
    return ("avviso" if mancanti else "ok"), L("Chiavetta controllata", "Stick checked"), "\n".join(righe)


def _partizioni_fat() -> list[tuple[str, str]]:
    rc, out = hs.run(["lsblk", "-J", "-o", "PATH,TYPE,FSTYPE,MOUNTPOINT"], timeout=15)
    try:
        coda = list(json.loads(out)["blockdevices"]) if rc == 0 else []
    except (ValueError, KeyError, TypeError):
        return []
    trovate = []
    while coda:
        d = coda.pop(0)
        coda += d.get("children") or []
        if d.get("type") == "part" and d.get("fstype") == "vfat" and str(d.get("path", "")).startswith("/dev/"):
            trovate.append((d["path"], d.get("mountpoint") or ""))
    return trovate


def registri_avvio(radice: Path) -> list[Path]:
    """I registri lasciati da OpenCore e dai blocchi del kernel di macOS in una partizione EFI, dal più recente."""
    trovati: set[Path] = set()
    for cartella in (radice, radice / "EFI", radice / "EFI/OC"):
        for modello in ("opencore-*.txt", "panic-*.txt", "*.panic"):
            try:
                trovati |= {f for f in cartella.glob(modello) if f.is_file() and not f.is_symlink()}
            except OSError:
                pass

    def quando(f: Path) -> float:
        try:
            return f.stat().st_mtime
        except OSError:
            return 0
    return sorted(trovati, key=quando, reverse=True)


def controllo_avvio() -> tuple[str, str, str]:
    """Sola lettura: le partizioni EFI si aprono con «ro» e si richiudono subito."""
    righe, quanti = [], 0
    for dev, punto in _partizioni_fat():
        mnt = Path(punto) if punto else hs.RUN / "mnt-assist"
        if not punto:
            mnt.mkdir(parents=True, exist_ok=True)
            rc, out = hs.run(["mount", "-t", "vfat", "-o", "ro", dev, str(mnt)], timeout=20)
            if rc != 0:
                righe.append(f"{dev}: {out.strip()}")
                continue
        try:
            for f in registri_avvio(mnt)[:3]:
                quanti += 1
                righe += [f"=== {dev} {f.name}", "\n".join(coda(f, 300)), ""]
        finally:
            if not punto:
                hs.run(["umount", str(mnt)], timeout=30)
    if not quanti:
        return "avviso", L("Nessun registro di avvio: OpenCore lo scrive solo se «OC file logging» è attivo in HackMate",
                           "No boot log: OpenCore writes it only if \"OC file logging\" is on in HackMate"), "\n".join(righe)
    return "ok", L(f"Registri di avvio trovati: {quanti}", f"Boot logs found: {quanti}"), "\n".join(righe)


def controllo_anathema() -> tuple[str, str, str]:
    import hmlanathema as hana
    p = hana.progress()
    righe = [f"{nome}: {esito}, {minuti} min" for nome, esito, minuti in p["done"]] + p["tail"]
    if hana.intel_state():
        righe.insert(0, L("driver Intel nel caricatore: ", "Intel drivers in the loader: ") + json.dumps(hana.intel_state()))
    testo = "\n".join(righe)
    if p["running"]:
        return "ok", L("In corso: ", "Running: ") + (p["current"] or "..."), testo
    if p["failed"]:
        return "errore", L("Fermo al passo ", "Stopped at step ") + p["failed"], testo
    if hana.built():
        return "ok", L("macOS 27 è pronto da installare", "macOS 27 is ready to install"), testo
    return "avviso", L("Non ancora costruito", "Not built yet"), testo


def controllo_kernel() -> tuple[str, str, str]:
    rc, out = hs.run(["dmesg"], timeout=10)
    if rc != 0:
        return "errore", L("Non riesco a leggere i messaggi del kernel", "The kernel messages could not be read"), out
    righe = [r for r in out.splitlines() if re.search(r"(?i)error|fail|fault|timed? ?out|warn|unable|cannot|reset", r)]
    return "avviso" if righe else "ok", L(f"{len(righe)} righe da guardare", f"{len(righe)} lines to look at"), \
        "\n".join(righe[-200:])


def registri() -> list[Path]:
    fissi = [hs.LOG] + [LOG_DIR / n for n in ("hml-hackmate.log", "hml-stambha.log", "hackmate-launcher.log")]
    try:
        import hmlanathema as hana
        cartella = hana.work_dir() / "logs"
        fissi += sorted(cartella.glob("*.log")) + [cartella / "riepilogo.txt"]
    except Exception as exc:  # noqa: BLE001
        hs.log(f"assistenza, registri di Anathema: {exc}")
    return [f for f in fissi if f.is_file()]


def coda(file: Path, righe: int, byte: int = 200_000) -> list[str]:
    try:
        with open(file, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - byte))
            return fh.read().decode("utf-8", "replace").splitlines()[-righe:]
    except OSError:
        return []


def controllo_registri() -> tuple[str, str, str]:
    trovati = registri()
    return "ok", L(f"{len(trovati)} registri", f"{len(trovati)} logs"), \
        "\n".join(f"=== {f.name}\n" + "\n".join(coda(f, 120)) + "\n" for f in trovati)


CONTROLLI = {"hardware": controllo_hardware, "internet": controllo_internet, "dischi": controllo_dischi,
             "chiavetta": controllo_chiavetta, "avvio": controllo_avvio, "anathema": controllo_anathema,
             "kernel": controllo_kernel, "registri": controllo_registri}


# --------------------------------------------------------------------------
# L'osservatore: che cosa è cambiato dall'ultimo sguardo
# --------------------------------------------------------------------------

class Osservatore:
    """Ricava gli eventi dai file che la guida e gli strumenti scrivono già. manda(messaggio) li spedisce."""

    def __init__(self, manda) -> None:
        self.manda = manda
        self._punti: dict[Path, int] = {}
        self._visti: dict[str, object] = {}

    def _cambiato(self, chiave: str, valore) -> bool:
        """True se il valore è diverso da prima; la prima volta si prende solo nota."""
        prima = self._visti.get(chiave, self)
        self._visti[chiave] = valore
        return prima is not self and prima != valore

    @staticmethod
    def _segno(file: Path) -> int:
        try:
            return file.stat().st_mtime_ns
        except OSError:
            return 0

    def evento(self, livello: str, testo: str, dettagli: str = "") -> None:
        self.manda({"t": "evento", "livello": livello, "testo": testo, "dettagli": dettagli})

    def guarda(self) -> None:
        for parte in (self._guida, self._strumenti, self._anathema, self._schermo, self._registri):
            try:
                parte()
            except Exception as exc:  # noqa: BLE001 - un pezzo rotto non deve fermare gli altri
                if self._visti.get(parte.__name__) != repr(exc):
                    self._visti[parte.__name__] = repr(exc)
                    hs.log(f"assistenza, {parte.__name__}: {traceback.format_exc()}")

    def _guida(self) -> None:
        st = hs.load_state()
        nomi = [L("Benvenuto", "Welcome"), "Internet", L("Il tuo computer", "Your computer"),
                L("Chiavetta", "USB stick"), L("Si parte", "Ready")]
        passo = st.get("step", 0)
        if self._cambiato("passo", passo) and isinstance(passo, int) and 0 <= passo < len(nomi):
            self.evento("info", L("Guida, passo: ", "Guide, step: ") + nomi[passo])
        scelta = st.get("target") if isinstance(st.get("target"), dict) else {}
        if self._cambiato("chiavetta", scelta.get("dev")) and scelta.get("dev"):
            self.evento("info", L("Chiavetta scelta: ", "Chosen stick: ") + f"{scelta.get('model', '?')} ({scelta['dev']})")
        if self._cambiato("strada", st.get("route")) and st.get("route"):
            self.evento("info", L("Strada scelta: ", "Chosen route: ") + str(st["route"]))
        if self._cambiato("hw", self._segno(hs.HW_CACHE)):
            livello, testo, dettagli = controllo_hardware()
            self.evento(livello, testo, dettagli)

    def _strumenti(self) -> None:
        ora = hs.read(STRUMENTO)
        if self._cambiato("strumento", ora) and ora:
            self.evento("info", L("Avviato: ", "Started: ") + ora)
        for nome, file in (("HackMate", "hackmate-rc"), ("Stambha", "stambha-rc")):
            if not self._cambiato(file, self._segno(hs.RUN / file)):
                continue
            rc = hs.read(hs.RUN / file)
            if rc == "0":
                self.evento("ok", L(f"{nome} si è chiuso senza errori", f"{nome} closed without errors"))
                if nome == "HackMate":
                    self.evento(*controllo_chiavetta())
            else:
                self.evento("errore", L(f"{nome} si è chiuso con l'errore {rc}", f"{nome} closed with error {rc}"),
                            hs.read(SCHERMO))

    def _anathema(self) -> None:
        import hmlanathema as hana
        if not (hana.work_dir() / "logs").is_dir():
            return
        p = hana.progress()
        fatti = [tuple(x) for x in p["done"]]
        prima = self._visti.get("ana-fatti")
        self._visti["ana-fatti"] = fatti
        if prima is not None:
            for nome, esito, minuti in [x for x in fatti if x not in prima]:
                self.evento("ok" if esito == "OK" else "errore", f"Anathema {nome}: {esito} ({minuti} min)",
                            "" if esito == "OK" else "\n".join(p["tail"]))
        if self._cambiato("ana-ora", p["current"]) and p["current"]:
            self.evento("info", f"Anathema: {p['current']}")
        if self._cambiato("ana-corso", p["running"]):
            if p["running"]:
                self.evento("info", L("Anathema: costruzione avviata", "Anathema: build started"))
            elif p["finished"]:
                self.evento("ok", L("Anathema: finito", "Anathema: finished"))
            else:
                self.evento("errore", L("Anathema: si è fermato prima della fine", "Anathema: stopped before the end"),
                            "\n".join(p["tail"]))

    def _schermo(self) -> None:
        testo = hs.read(SCHERMO)
        if testo and testo != self._visti.get("schermo"):
            self._visti["schermo"] = testo
            self.manda({"t": "schermo", "testo": testo[:20_000]})

    def _registri(self) -> None:
        for f in registri():
            righe = self._nuove(f)
            if len(righe) > MAX_RIGHE:
                saltate = len(righe) - MAX_RIGHE
                righe = [L(f"[... {saltate} righe saltate]", f"[... {saltate} lines skipped]")] + righe[-MAX_RIGHE:]
            if righe:
                self.manda({"t": "registro", "nome": f.name, "righe": [r[:600] for r in righe]})

    def _nuove(self, f: Path) -> list[str]:
        try:
            lungo = f.stat().st_size
            da = self._punti.get(f)
            if da is None:
                self._punti[f] = lungo
                return coda(f, 40)
            if lungo < da:              # ricominciato da capo
                da = 0
            if lungo == da:
                return []
            da = max(da, lungo - 400_000)
            with open(f, "rb") as fh:
                fh.seek(da)
                pezzo = fh.read(lungo - da)
        except OSError:
            return []
        fine = pezzo.rfind(b"\n") + 1
        if not fine:
            if len(pezzo) < 60_000:     # riga ancora a metà: la prossima volta
                self._punti[f] = da
                return []
            fine = len(pezzo)
        self._punti[f] = da + fine
        # Delle barre di avanzamento (riscritte con \r) interessa solo l'ultimo stato.
        righe = [r.rstrip("\r").rsplit("\r", 1)[-1] for r in pezzo[:fine].decode("utf-8", "replace").split("\n")]
        return [r for r in righe if r.strip()]


# --------------------------------------------------------------------------
# L'agente
# --------------------------------------------------------------------------

class Agente:
    def __init__(self, url: str, codice: str = "") -> None:
        self.codice = codice or nuovo_codice()
        self.cifra = Cifra(self.codice)
        self.rete = Portalino(url, self.cifra.sessione)
        self.fase, self.chi, self.cid, self.errore = "attesa", "", "", ""
        self.ospite: dict = {}                      # chi chiede di entrare: {'cid', 'nome'}
        self.richiesta: dict = {}                   # il passo che aspetta un sì: {'id', 'passo', 'nome', 'scade'}
        self.messaggi: list[dict] = []              # testo scritto da chi assiste, per lo schermo: {'n', 'testo'}
        self.fatti: list[str] = []                  # che cosa ha chiesto, per lo schermo
        self.vivo = True
        self._numero = int(time.time() * 1000)
        self._letto = 0                             # l'ultimo numero visto: niente messaggi ripetuti
        self._punto = 0
        self._punto_risposte = 0
        self._uscita: collections.deque[tuple[str, str]] = collections.deque()
        self._lucchetto = threading.RLock()
        self._sveglia = threading.Event()
        self._lavori: queue.Queue = queue.Queue(maxsize=20)
        self._privati: list[str] = []
        self._scritto = ""
        self.osservatore: Osservatore | None = None

    # -- verso la console ------------------------------------------------------

    def manda(self, messaggio: dict) -> None:
        """Mette in coda un messaggio, ripulito. Prima che la console sia accettata passa solo lo stato."""
        with self._lucchetto:
            if self.fase != "collegato" and messaggio.get("t") != "stato":
                return
            messaggio = {k: v if k in STRUTTURA else pulisci_tutto(v, self._privati) for k, v in messaggio.items()}
            messaggio["ora"] = time.strftime("%H:%M:%S")
            if len(messaggio.get("dettagli", "")) > 400_000:
                messaggio["dettagli"] = "[...]\n" + messaggio["dettagli"][-400_000:]
            self._numero += 1
            testo = self.cifra.chiudi("a", self._numero, messaggio)
            if len(testo) > MAX_MESSAGGIO:          # anche compresso è troppo: resta la fine, che di solito conta di più
                self._numero += 1
                corto = {k: (v[-150_000:] if isinstance(v, str) else v) for k, v in messaggio.items()}
                testo = self.cifra.chiudi("a", self._numero, corto)
                if len(testo) > MAX_MESSAGGIO:
                    return
            self._uscita.append((messaggio["t"], testo))
            if len(self._uscita) > 400:             # rete ferma da molto: prima si perdono registri e schermate
                for i, (tipo, _x) in enumerate(self._uscita):
                    if tipo in ("registro", "schermo"):
                        del self._uscita[i]
                        break
                else:
                    self._uscita.popleft()
        if messaggio["t"] not in ("registro", "schermo"):       # quelli possono aspettare il giro normale
            self._sveglia.set()

    def _esito(self, richiesta: dict, livello: str, testo: str, dettagli: str = "") -> None:
        self.manda({"t": "esito", "id": richiesta["id"], "passo": richiesta["passo"], "nome": richiesta["nome"],
                    "livello": livello, "testo": testo, "dettagli": dettagli})

    # -- dalla console ---------------------------------------------------------

    def ricevi(self, m: dict) -> None:
        """Un messaggio autentico (firma già controllata). Si accetta solo ciò che è previsto qui."""
        tipo, cid = m.get("t"), str(m.get("cid") or "")[:40]
        if not cid:
            return
        with self._lucchetto:
            if tipo == "ciao":
                if self.fase == "collegato" and cid == self.cid:
                    self._presentati()
                elif not self.ospite:
                    nome = " ".join(_CONTROLLO.sub("", str(m.get("nome") or "")).split())[:40]
                    self.ospite = {"cid": cid, "nome": nome or "?"}
                    self.manda({"t": "stato", "stato": "chiede", "cid": cid})
                return
            if self.fase != "collegato" or cid != self.cid:
                return
            if tipo == "scrivi":
                testo = _CONTROLLO.sub("", str(m.get("testo") or "")).strip()[:500]
                if testo:
                    n = self.messaggi[-1]["n"] + 1 if self.messaggi else 1
                    self.messaggi = (self.messaggi + [{"n": n, "testo": testo}])[-20:]
            elif tipo == "esegui":
                self._esegui(str(m.get("id") or "")[:40], str(m.get("passo") or "")[:40])
            elif tipo == "fine":
                self.fase, self.cid, self.chi, self.richiesta = "attesa", "", "", {}
                self.fatti.append(L("La persona si è scollegata", "The person disconnected"))

    def _esegui(self, id_: str, passo: str) -> None:
        nomi = dict(controlli() + passi())
        r = {"id": id_, "passo": passo, "nome": nomi.get(passo, "?")}
        if passo not in nomi:
            self._esito(r, "errore", L("Richiesta sconosciuta", "Unknown request"))
            return
        self.fatti = (self.fatti + [f"{time.strftime('%H:%M')}  {r['nome']}"])[-30:]
        if passo in CONTROLLI:
            try:
                self._lavori.put_nowait(r)
                self._esito(r, "corso", L("In corso...", "Working..."))
            except queue.Full:
                self._esito(r, "errore", L("Troppe richieste in coda", "Too many queued requests"))
            return
        if self.richiesta:
            self._esito(r, "errore", L("C'è già una richiesta che aspetta risposta", "Another request is still waiting"))
            return
        strumento = hs.read(STRUMENTO)
        if strumento:
            self._esito(r, "errore", L(f"Ora è aperto {strumento}: la guida torna quando si chiude",
                                       f"{strumento} is open now: the guide comes back when it closes"))
            return
        self.richiesta = dict(r, scade=time.time() + SCADENZA_PASSO)
        self._esito(r, "attesa", L("Aspetto il sì sul computer", "Waiting for the yes on the computer"))

    def _presentati(self) -> None:
        self.manda({"t": "stato", "stato": "collegato", "cid": self.cid, "versione": versione(), "controlli": controlli(), "passi": passi()})

    # -- dalla guida -----------------------------------------------------------

    def _dalla_guida(self) -> None:
        try:
            with open(RISPOSTE, "rb") as fh:
                fh.seek(self._punto_risposte)
                pezzo = fh.read()
        except OSError:
            return
        fine = pezzo.rfind(b"\n") + 1
        self._punto_risposte += fine
        for riga in pezzo[:fine].splitlines():
            try:
                self.risposta(json.loads(riga))
            except (ValueError, AttributeError):
                continue

    def risposta(self, r: dict) -> None:
        with self._lucchetto:
            if r.get("tipo") == "fine":
                self.vivo = False
            elif r.get("tipo") == "accesso" and self.ospite and r.get("cid") == self.ospite["cid"]:
                ospite, self.ospite = self.ospite, {}
                if not r.get("ok"):
                    self.manda({"t": "stato", "stato": "rifiutato", "cid": ospite["cid"]})
                    return
                self.fase, self.cid, self.chi = "collegato", ospite["cid"], ospite["nome"]
                self.richiesta = {}
                self._privati = valori_privati()
                self.osservatore = Osservatore(self.manda)
                self._presentati()
            elif r.get("tipo") == "passo" and self.richiesta and r.get("id") == self.richiesta["id"]:
                fatta, self.richiesta = self.richiesta, {}
                if r.get("ok"):
                    self._esito(fatta, "ok", L("Accettato e avviato", "Accepted and started"))
                else:
                    self._esito(fatta, "errore", str(r.get("motivo") or L("Rifiutato sul computer",
                                                                          "Refused on the computer")))

    # -- i tre lavori in parallelo ----------------------------------------------

    def _giro_rete(self) -> None:
        aperta, pausa = False, 1.0
        while self.vivo:
            try:
                if not aperta:
                    self.rete.apri()
                    aperta = True
                self._spedisci()
                self._ritira()
                self.errore, pausa = "", PAUSA if self.fase == "collegato" or self.ospite else PAUSA_ATTESA
            except ErroreRete as exc:
                if self.errore != str(exc):
                    hs.log(f"assistenza: {exc}")
                self.errore, pausa = str(exc), min(20.0, max(3.0, pausa * 1.5))
                if exc.codice == "sessione-sconosciuta":     # cancellata dalla console o scaduta
                    self.errore = L("La sessione è stata chiusa. Interrompi e riavvia l'assistenza per un codice nuovo.",
                                    "The session was closed. Stop and restart assisted mode to get a new code.")
                    with self._lucchetto:
                        self.fase, self.cid, self.chi, self.richiesta, self.ospite = "attesa", "", "", {}, {}
            self._sveglia.clear()
            if self._uscita and not self.errore:
                pausa = min(pausa, 1.0)
            self._sveglia.wait(pausa) if not self.errore else time.sleep(pausa)

    def _spedisci(self) -> None:
        while self._uscita:
            with self._lucchetto:
                lotto, peso = [], 0
                for voce in self._uscita:
                    if lotto and peso + len(voce[1]) > 500_000:
                        break
                    lotto.append(voce)
                    peso += len(voce[1])
            self.rete.scrivi("a", [t for _x, t in lotto])
            with self._lucchetto:
                spediti = {id(v) for v in lotto}
                self._uscita = collections.deque(v for v in self._uscita if id(v) not in spediti)

    def _ritira(self) -> None:
        messaggi, self._punto = self.rete.leggi("c", self._punto)
        for testo in messaggi:
            aperto = self.cifra.apri("c", testo)
            if aperto and aperto[0] > self._letto:
                self._letto = aperto[0]
                self.ricevi(aperto[1])

    def _giro_lavori(self) -> None:
        while self.vivo:
            try:
                r = self._lavori.get(timeout=1)
            except queue.Empty:
                continue
            try:
                self._esito(r, *CONTROLLI[r["passo"]]())
            except Exception as exc:  # noqa: BLE001 - l'errore è proprio ciò che chi assiste vuole vedere
                hs.log("assistenza, controllo:\n" + traceback.format_exc())
                self._esito(r, "errore", f"{type(exc).__name__}: {exc}", traceback.format_exc())

    def scrivi_stato(self) -> None:
        with self._lucchetto:
            doc = {"pid": os.getpid(), "fase": "chiede" if self.ospite else self.fase, "codice": self.codice,
                   "portalino": self.rete.url.rsplit("/", 1)[0] + "/", "chi": self.chi, "ospite": self.ospite,
                   "errore": self.errore, "richiesta": self.richiesta, "messaggi": self.messaggi, "fatti": self.fatti}
        testo = json.dumps(doc, ensure_ascii=False)
        if testo != self._scritto:
            nuovo = STATO.with_suffix(".nuovo")
            if hs.write(nuovo, testo):
                os.replace(nuovo, STATO)
                self._scritto = testo

    def gira(self) -> None:
        _cartella()
        self.scrivi_stato()
        hs.write(ATTIVA, "1\n")
        for lavoro in (self._giro_rete, self._giro_lavori):
            threading.Thread(target=lavoro, daemon=True).start()
        prossimo = privati = 0.0
        while self.vivo:
            self._dalla_guida()
            with self._lucchetto:
                if self.richiesta and time.time() > self.richiesta["scade"]:
                    scaduta, self.richiesta = self.richiesta, {}
                    self._esito(scaduta, "errore", L("Nessuna risposta sul computer", "No answer on the computer"))
            if self.fase == "collegato" and time.time() >= privati:
                self._privati = valori_privati()                # un disco o una rete nuovi hanno valori nuovi
                privati = time.time() + 30
            if self.fase == "collegato" and self.osservatore and time.time() >= prossimo:
                self.osservatore.guarda()
                prossimo = time.time() + 2
            self.scrivi_stato()
            time.sleep(0.4)
        self.saluta()

    def saluta(self) -> None:
        """Ultimo messaggio, se la rete risponde in fretta."""
        self.manda({"t": "stato", "stato": "fine", "cid": self.cid})
        self.rete.attesa = 1.5
        try:
            with self._lucchetto:
                ultimi = [t for tipo, t in self._uscita if tipo != "schermo"][-30:]
            self.rete.scrivi("a", ultimi)
        except ErroreRete as exc:
            hs.log(f"assistenza, saluto: {exc}")


def main() -> int:
    if sys.argv[1:] != ["--agente"]:
        print(__doc__)
        return 2
    url = indirizzo()
    if not url:
        return 1
    agente = Agente(url)

    def fermati(_segnale, _quadro) -> None:
        agente.vivo = False
    signal.signal(signal.SIGTERM, fermati)
    try:
        agente.gira()
    finally:
        ATTIVA.unlink(missing_ok=True)
        STATO.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
