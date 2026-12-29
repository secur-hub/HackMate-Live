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
* i PASSI aprono una schermata o uno strumento e aspettano ogni volta il sì di chi sta davanti al computer. Il sì vale per
  una richiesta sola, quella che era sullo schermo: l'agente le dà un numero a caso ('rid') e nella risposta vuole
  l'impronta di quello che la guida ha mostrato (impronta());
* il CONTROLLO COMPLETO (hmlcomandi.py) esegue comandi come root e scarica file. È spento finché chi è davanti al
  computer non lo accetta a parte, vale solo mentre il riquadro dei comandi è sul suo schermo, chiede ancora per i
  comandi che riconosce come pericolosi o lunghi e si spegne con F10, a fine collegamento o quando si apre un altro
  passo. Un comando però gira come root e può cambiare anche questi file: da quando è stato acceso, l'unica interruzione
  sicura è spegnere il computer o staccare la rete, e la guida lo dice.

Senza il controllo completo non si può eseguire altro, scrivere su un disco o inserire password e licenze. Prima che la persona sia accettata non parte
nessun dato, e da ogni testo mandato si tolgono numeri di serie, indirizzi e password (pulisci()).
"""

from __future__ import annotations

import base64
import collections
import hashlib
import json
import os
import queue
import re
import secrets
import signal
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

import hmlcomandi as hc
import hmlsys as hs
from hmlassist_rete import MAX_MESSAGGIO, Cifra, ErroreRete, Portalino, normalizza_indirizzo, nuovo_codice
from hmli18n import L

DIR = hs.RUN / "assist"
STATO = DIR / "stato.json"          # agente -> guida
RISPOSTE = DIR / "risposte.jsonl"   # guida -> agente
ATTIVA = DIR / "attiva"             # c'è mentre l'agente è acceso: hml-run-* copiano lo schermo degli strumenti
SCHERMO = DIR / "schermo.txt"       # lo scrive hmlschermo.py
VISTA = DIR / "vista"               # la guida ci scrive l'ora ogni secondo mentre mostra il riquadro dei comandi
STRUMENTO = hs.RUN / "tool-running"  # hml-session: quale strumento ha preso il posto della guida
CONF = Path(os.environ.get("HML_ASSIST_CONF", "/etc/hackmate-live/assistenza.conf"))
LOG_DIR = Path(os.environ.get("HML_LOG_DIR", "/var/log"))

PAUSA = 3.0                 # secondi tra una lettura e l'altra del portalino
PAUSA_ATTESA = 6.0          # quando non è ancora collegato nessuno
SCADENZA_PASSO = 600        # dopo dieci minuti senza risposta una richiesta decade
VISTA_VALE = 6.0            # secondi senza vedere il riquadro dei comandi: il controllo completo si spegne
# Parti fisse dei messaggi: non sono testo di questo computer. «controlli» e «passi» sono gli elenchi di qui sotto: la
# console rimanda indietro i loro identificativi, che devono restare uguali anche se una parola è tra i valori privati
# (visto con «anathema»: «Stato di Anathema» rispondeva «Richiesta sconosciuta»).
STRUTTURA = ("t", "stato", "cid", "id", "passo", "b64", "sha256", "controlli", "passi")
MAX_RIGHE = 150             # righe di un registro in un solo invio
PAROLE = ("ACCETTO", "ACCEPT")      # quella da scrivere per il controllo completo: la ricontrolla l'agente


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
        ("macos", L("Registri del macOS installato (spento)", "Logs of the installed macOS (off)")),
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
        ("comandi", L("Chiedi il controllo completo", "Ask for full control")),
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
    (re.compile(r"(/(?:Users|home)/)(?!Shared\b)[^/\s\"':,;)\]]+"), r"\1[utente]"),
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
        for f in (STATO, RISPOSTE, SCHERMO, VISTA):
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


def impronta(rid: str, *mostrato: str) -> str:
    """Lega una risposta alla richiesta e a quello che si leggeva sullo schermo: la guida la calcola da quello che ha
    mostrato, l'agente da quello che sta per fare. Se non è uguale non si fa niente."""
    return hashlib.sha256(json.dumps([str(rid), *map(str, mostrato)]).encode()).hexdigest()


def rispondi(**campi) -> None:
    """Risposta della guida all'agente: tipo='accesso' (ok, rid, impronta), 'passo' (ok, rid, impronta, motivo, parola per
    il controllo completo), 'comandi-fine' o 'fine'."""
    try:
        with open(RISPOSTE, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(campi, ensure_ascii=False) + "\n")
    except OSError as exc:
        hs.log(f"assistenza, risposta: {exc}")


def mostra() -> None:
    """La guida: il riquadro dei comandi è sullo schermo adesso."""
    hs.write_whole(VISTA, f"{time.monotonic():.1f}\n")


def _in_vista() -> bool:
    try:
        return abs(time.monotonic() - float(hs.read(VISTA))) < VISTA_VALE
    except ValueError:
        return False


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
    hc.spegni_tutto()               # di solito l'ha già fatto l'agente
    for f in (ATTIVA, STATO, RISPOSTE, SCHERMO, VISTA):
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


# Il macOS installato, spento: perché la grafica è caduta lo dicono launchd.log (chi è uscito male, e quando) e
# HMLMetal.log (visto sul NUC del 28/12). macOS non deve ripartire e il suo disco non si monta: anathema-media legge
# l'APFS da solo, aprendo la partizione in sola lettura. Gli stessi file li guarda anche HackMate Assistenza da macOS
# (anathema/nel-disco/assistenza), con lo stesso riassunto: usciti_male() va cambiata nei due posti.
MACOS_LAUNCHD = "/private/var/log/com.apple.xpc.launchd/launchd.log"
MACOS_METAL = "/private/var/tmp/HMLMetal.log"
MACOS_RAPPORTI = "/Users/Shared/HackMate"
APFS = "7c3457ef-0000-11aa-aa11-00306543ecac"
MACOS_BYTE = 15_000_000         # di ogni registro si guarda la fine: launchd.log cresce di circa 3 MB l'ora


def usciti_male(righe: list[str]) -> tuple[list[str], list[str], list[str]]:
    """(riassunto, righe, avvii) dalle righe di launchd.log: i processi usciti per un errore, con l'ora dell'ultima volta."""
    conta: collections.Counter = collections.Counter()
    ultimo, viste, avvii = {}, [], []
    for r in righe:
        m = re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", r)
        ora = m.group(0) if m else "?"
        if "BOOT_TIME" in r:
            avvii.append(ora)
        m = re.match(r"(.*?)\bexited (?:due to|with|abnormally:?)\s+([^|,]+)", r)
        if not m:
            continue
        prima, motivo = m.group(1), m.group(2).rstrip()
        if re.search(r"\ASIG(?:TERM|KILL)\b|\bexit\(0\)|\bcode:? ?0\Z", motivo):
            continue
        nomi = re.findall(r"([A-Za-z][\w.-]*\w) ?\[\d+\]", prima) or re.findall(r"\((?:[^()]*/)?([\w.-]+)\)", prima)[:1]
        chi = f"{nomi[-1] if nomi else '?'}: {motivo}"
        conta[chi] += 1
        ultimo[chi] = ora
        viste.append(r)
    return [f"{n}x  {chi}  ({L('ultima', 'last')} {ultimo[chi]})" for chi, n in sorted(conta.items(), key=lambda v: (-v[1], v[0]))], \
        viste, avvii


def _partizioni_apfs() -> list[str]:
    rc, out = hs.run(["lsblk", "-J", "-o", "PATH,TYPE,FSTYPE,PARTTYPE"], timeout=15)
    try:
        coda_ = list(json.loads(out)["blockdevices"]) if rc == 0 else []
    except (ValueError, KeyError, TypeError):
        return []
    trovate = []
    while coda_:
        d = coda_.pop(0)
        coda_ += d.get("children") or []
        percorso = str(d.get("path") or "")
        if d.get("type") == "part" and re.fullmatch(r"/dev/\w+", percorso) and \
                (d.get("fstype") == "apfs" or str(d.get("parttype") or "").lower() == APFS):
            trovate.append(percorso)
    return trovate


def controllo_macos() -> tuple[str, str, str]:
    import hmlanathema as hana
    if not (hana.chroot_dir() / "etc/alpine-release").exists() and hana.stick_copy_part():
        hana.open_stick_copy()                      # la chiavetta completa: apre la sua partizione, non i dischi del PC
    am = next((p for p in ("/work/metal/anathema-media", "/work/kci/src/target/release/anathema-media",
                           "/work/src/target/release/anathema-media") if (hana.chroot_dir() / p[1:]).is_file()), "")
    if not am:
        return "avviso", L("Prima apri la chiavetta completa o l'area di Anathema: serve anathema-media",
                           "First open the full stick or the Anathema area: anathema-media is needed"), ""
    temporaneo = "/work/.assistenza-macos"
    qui = hana.chroot_dir() / temporaneo[1:]

    def prendi(dev: str, percorso: str) -> list[str] | None:
        try:
            rc, out = hana.in_chroot(f"{am} extract {dev} {percorso} --out {temporaneo}", timeout=180)
            if rc != 0:
                hs.log(f"assistenza, {dev} {percorso}: {out.strip()[-300:]}")
                return None
            return coda(qui, 200_000, MACOS_BYTE)
        finally:
            qui.unlink(missing_ok=True)

    parti, quanti, grave = [], 0, False
    for dev in _partizioni_apfs():
        launchd, metal = prendi(dev, MACOS_LAUNCHD), prendi(dev, MACOS_METAL)
        if launchd is None and metal is None:
            continue
        quanti += 1
        riassunto, righe, avvii = usciti_male(launchd or [])
        grave = grave or any(re.search("WindowServer|loginwindow|coreaudiod|configd", r) for r in riassunto)
        finestre = [r[:300] for r in launchd or [] if re.search(r"com\.apple\.(?:WindowServer|loginwindow)\b", r)]
        parti += [f"######## {dev}", "== " + L("Avvii nel registro", "Boots in the log"), *avvii,
                  "== " + L("Processi di sistema usciti male", "System processes that exited badly"), *riassunto[:80],
                  "== " + L("Le righe, con l'ora", "The lines, with the time"), *[r[:400] for r in righe[-150:]],
                  "== WindowServer, loginwindow", *finestre[-60:],
                  "== HMLMetal.log", *([L("(non c'è)", "(missing)")] if metal is None else metal[:40] + ["[...]"] * (len(metal) > 340)
                                       + metal[40:][-300:])]
        rc, out = hana.in_chroot(f"{am} fsls {dev} {MACOS_RAPPORTI}", timeout=60)
        rapporti = sorted(re.findall(r"rapporto-mac-[\d-]+\.txt", out)) if rc == 0 else []
        if rapporti:                                # salvato da HackMate Assistenza prima che macOS si fermasse
            parti += [f"== {rapporti[-1]}", *(prendi(dev, f"{MACOS_RAPPORTI}/{rapporti[-1]}") or [])]
    if not quanti:
        return "avviso", L("Nessun macOS installato leggibile sui dischi", "No readable installed macOS on the disks"), ""
    return ("errore" if grave else "ok"), L("Registri letti dal disco di macOS, senza montarlo", "Logs read from the macOS disk, not mounted") \
        + (L(": sono caduti processi principali", ": main processes crashed") if grave else ""), "\n".join(parti)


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
             "chiavetta": controllo_chiavetta, "avvio": controllo_avvio, "anathema": controllo_anathema, "macos": controllo_macos,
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

def _per_schermo(testo: str) -> str:
    """La fine di una risposta, senza sequenze che cambierebbero lo schermo."""
    return _CONTROLLO.sub("", ANSI.sub("", testo.replace("\r\n", "\n")))[-3000:]


def _file_grafica() -> dict[str, bytes]:
    try:
        from hwprobe import igpu
        doc = igpu.collect("/", "/dev/mem")
        testo = _grafica_intel()
        return dict({"grafica-intel.txt": testo.encode()} if testo else {},
                    **({"vbt.bin": base64.b64decode(doc["vbt_b64"])} if doc.get("vbt_b64") else {}))
    except Exception as exc:  # noqa: BLE001 - gli altri file partono comunque
        hs.log(f"assistenza, file della grafica: {exc}")
        return {}


class Agente:
    def __init__(self, url: str, codice: str = "") -> None:
        self.codice = codice or nuovo_codice()
        self.cifra = Cifra(self.codice)
        self.rete = Portalino(url, self.cifra.sessione)
        self.fase, self.chi, self.cid, self.errore = "attesa", "", "", ""
        self.ospite: dict = {}                      # chi chiede di entrare: {'cid', 'nome', 'rid'}
        self.richiesta: dict = {}                   # il passo che aspetta un sì: {'id', 'passo', 'nome', 'rid', 'scade'}; id è della console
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
        self.comandi = False                        # il controllo completo, acceso solo da chi è davanti al computer
        self.gruppo = True                          # i comandi nascono in un cgroup: si vede quando si accende
        self.voci: list[dict] = []                  # comandi e risposte, per lo schermo: {'n', 'ora', 'testo', 'uscita', 'esito'}
        self._acceso = 0.0
        self._in_corso = False
        self._fermo = ""                            # perché fermare il comando in corso
        self._inviati = 0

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
                    nome = " ".join("".join(c for c in str(m.get("nome") or "") if hc.ammesso(c)).split())[:40]
                    self.ospite = {"cid": cid, "nome": nome or "?", "rid": secrets.token_hex(16)}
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
            elif tipo == "comando":
                self._comando(str(m.get("id") or "")[:40], m.get("testo"))
            elif tipo == "prendi":
                self._prendi(str(m.get("id") or "")[:40], str(m.get("percorso") or ""))
            elif tipo == "ferma-comando":
                self._fermo = L("Fermato da chi assiste", "Stopped by the helper")
            elif tipo == "fine-comandi":
                self.spegni_comandi(L("Lasciato da chi assiste", "Given up by the helper"))
            elif tipo == "fine":
                self.spegni_comandi(L("La persona si è scollegata", "The person disconnected"))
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
        if passo == "comandi" and self.comandi:
            self._esito(r, "ok", L("È già acceso", "It is already on"))
            return
        if self.richiesta:
            self._esito(r, "errore", L("C'è già una richiesta che aspetta risposta", "Another request is still waiting"))
            return
        strumento = hs.read(STRUMENTO)
        if strumento:
            self._esito(r, "errore", L(f"Ora è aperto {strumento}: la guida torna quando si chiude",
                                       f"{strumento} is open now: the guide comes back when it closes"))
            return
        self._chiedi(r)
        self._esito(r, "attesa", L("Aspetto il sì sul computer", "Waiting for the yes on the computer"))

    def _chiedi(self, r: dict) -> None:
        """Una sola richiesta alla volta (chi chiama ha già guardato), con un numero suo che la console non sceglie."""
        self.richiesta = dict(r, rid=secrets.token_hex(16), scade=time.monotonic() + SCADENZA_PASSO)

    def _controlla_scadenza(self) -> None:
        with self._lucchetto:
            if self.richiesta and time.monotonic() > self.richiesta["scade"]:
                scaduta, self.richiesta = self.richiesta, {}
                self._esito(scaduta, "errore", L("Nessuna risposta sul computer", "No answer on the computer"))

    @staticmethod
    def _si(r: dict, rid: str, *mostrato: str) -> bool:
        """È un sì, ed è per quello che si vedeva sullo schermo. Tutto il resto è un no."""
        return r.get("ok") is True and r.get("impronta") == impronta(rid, *mostrato)

    def _presentati(self) -> None:
        self.manda({"t": "stato", "stato": "collegato", "cid": self.cid, "versione": versione(), "controlli": controlli(), "passi": passi()})
        if self.comandi:
            self._stato_comandi()

    # -- il controllo completo --------------------------------------------------

    def _stato_comandi(self, motivo: str = "") -> None:
        self.manda({"t": "stato", "stato": "comandi", "cid": self.cid, "attivo": self.comandi, "motivo": motivo})

    def _accendi_comandi(self) -> None:
        self.comandi, self._acceso, self.voci = True, time.monotonic(), []
        VISTA.unlink(missing_ok=True)
        self._registra(L("controllo completo acceso", "full control on"))
        self.gruppo = hc.prepara_gruppo()
        if not self.gruppo:
            self._registra(L("cgroup non disponibile: allo spegnimento un comando può lasciare in funzione qualche processo",
                             "cgroup not available: when it goes off, a command may leave some process running"))
        self._stato_comandi()

    def spegni_comandi(self, motivo: str) -> None:
        with self._lucchetto:
            if not self.comandi:
                return
            self.comandi, self._fermo = False, motivo
            if self.richiesta.get("passo") == "comando":
                self.richiesta = {}
            self._registra(L("controllo completo spento: ", "full control off: ") + motivo)
            self._stato_comandi(motivo)
        hc.spegni_tutto()

    def _registra(self, testo: str) -> None:
        """In /var/log/hml-assistenza.log resta che cosa è stato eseguito."""
        print(time.strftime("%H:%M:%S"), self.chi, testo, file=sys.stderr, flush=True)

    def _controlla_vista(self) -> None:
        if self.comandi and time.monotonic() - self._acceso > VISTA_VALE and not _in_vista():
            self.spegni_comandi(L("Il riquadro dei comandi non è più sullo schermo",
                                  "The command panel is no longer on the screen"))

    def _voce(self, testo: str) -> dict:
        voce = {"n": self.voci[-1]["n"] + 1 if self.voci else 1, "ora": time.strftime("%H:%M:%S"), "testo": testo,
                "uscita": "", "esito": ""}
        self.voci = (self.voci + [voce])[-15:]
        return voce

    def _non_si_puo(self, r: dict) -> bool:
        if not self.comandi:
            problema = L("Il controllo completo è spento", "Full control is off")
        elif not _in_vista():
            problema = L("Il riquadro dei comandi non è ancora sullo schermo: riprova",
                         "The command panel is not on the screen yet: try again")
        elif self._in_corso:
            problema = L("Un altro comando è ancora in corso", "Another command is still running")
        elif self.richiesta or self.ospite:         # una domanda copre il riquadro: niente parte finché non si risponde
            problema = L("C'è già una richiesta che aspetta risposta", "Another request is still waiting")
        else:
            return False
        self._esito(r, "errore", problema)
        return True

    def _comando(self, id_: str, testo) -> None:
        buono = hc.testo_valido(testo)
        r = {"id": id_, "passo": "comando", "nome": "$ " + (buono.split("\n")[0][:80] or "?")}
        if self._non_si_puo(r):
            return
        if not buono:
            self._esito(r, "errore", L(
                f"Comando vuoto, oltre {hc.MAX_TESTO} caratteri, con più righe vuote di fila, più di {hc.MAX_SPAZI} spazi di "
                "fila o caratteri che non si vedrebbero bene sullo schermo",
                f"Empty command, over {hc.MAX_TESTO} characters, with several empty lines in a row, more than {hc.MAX_SPAZI} "
                "spaces in a row or characters that would not show well on the screen"))
        elif hc.pericoloso(buono) or hc.lungo(buono):
            self._chiedi(dict(r, testo=buono))
            self._esito(r, "attesa", L("Può toccare dischi o dati: aspetto il sì sul computer",
                                       "It may touch disks or data: waiting for the yes on the computer")
                        if hc.pericoloso(buono) else
                        L("È lungo: aspetto che lo leggano e dicano di sì sul computer",
                          "It is long: waiting for them to read it and say yes on the computer"))
        else:
            self._avvia_comando(r, buono)

    def _avvia_comando(self, r: dict, testo: str) -> None:
        self._in_corso, self._fermo = True, ""
        voce = self._voce(testo)
        self._registra("$ " + testo)
        self._esito(r, "corso", L("In corso...", "Working..."))
        threading.Thread(target=self._giro_comando, args=(r, testo, voce), daemon=True).start()

    def _giro_comando(self, r: dict, testo: str, voce: dict) -> None:
        prossimo = [time.monotonic() + 2]

        def uscita(scritto: str) -> None:
            voce["uscita"] = _per_schermo(scritto)
            if time.monotonic() >= prossimo[0]:
                prossimo[0] = time.monotonic() + 3
                self._esito(r, "corso", L("In corso...", "Working..."), scritto[-4000:])

        try:
            codice, scritto, motivo = hc.esegui(testo, lambda: self._fermo or ("" if self.vivo else "fine"), uscita)
        except Exception as exc:  # noqa: BLE001 - il motivo serve a chi assiste
            codice, scritto, motivo = None, traceback.format_exc(), f"{type(exc).__name__}: {exc}"
        if motivo == "tempo":
            motivo = L("Fermato: troppo lungo", "Stopped: it took too long")
        esito = motivo or L(f"Finito, codice {codice}", f"Finished, code {codice}")
        with self._lucchetto:
            voce["uscita"], voce["esito"] = _per_schermo(scritto), esito
            self._in_corso = False
        self._esito(r, "ok" if codice == 0 else "errore", esito, scritto)

    def _prendi(self, id_: str, percorso: str) -> None:
        """Un file intero verso la console, o il .tar.gz dei rapporti con percorso 'rapporto'."""
        r = {"id": id_, "passo": "file", "nome": L("File: ", "File: ") + percorso[:500]}
        if self._non_si_puo(r):
            return
        if percorso != "rapporto":
            try:                    # sullo schermo va il file vero, non il nome di un collegamento
                percorso = hc.percorso_vero(percorso)
            except (OSError, ValueError):
                self._esito(r, "errore", L("Il percorso non va bene: deve essere intero e senza caratteri che non si vedono",
                                           "The path is not valid: it must be complete and without invisible characters"))
                return
        self._in_corso, self._fermo = True, ""
        voce = self._voce(L("[copia di un file] ", "[file copy] ") + percorso)
        self._registra("file " + percorso)
        self._esito(r, "corso", L("In corso...", "Working..."))
        threading.Thread(target=self._giro_file, args=(r, percorso, voce), daemon=True).start()

    def _giro_file(self, r: dict, percorso: str, voce: dict) -> None:
        try:
            if percorso == "rapporto":
                nome, dati = "rapporto.tar.gz", hc.rapporto(
                    [hs.REPORT_DIR, hs.ANATHEMA_DIR],
                    dict(_file_grafica(), **{f"registri/{f.name}": pulisci("\n".join(coda(f, 5000, 500_000)),
                                                                          self._privati).encode() for f in registri()}))
            else:
                nome, dati = Path(percorso).name, hc.leggi_file(percorso)
            if self._inviati + len(dati) > hc.MAX_TOTALE_FILE:
                raise ValueError(L("troppi file in questa sessione", "too many files in this session"))
            self._inviati += len(dati)
            impronta, parti = hashlib.sha256(dati).hexdigest(), max(1, -(-len(dati) // hc.PEZZO))
            for i in range(parti):
                if self._fermo:
                    raise ValueError(self._fermo)
                self.manda({"t": "file", "id": r["id"], "nome": nome, "parte": i, "parti": parti, "sha256": impronta,
                            "b64": base64.b64encode(dati[i * hc.PEZZO:(i + 1) * hc.PEZZO]).decode()})
            livello, esito = "ok", L(f"Copiato: {nome}, {len(dati)} byte", f"Copied: {nome}, {len(dati)} bytes")
        except Exception as exc:  # noqa: BLE001
            livello, esito = "errore", L("Non riesco a copiarlo: ", "It cannot be copied: ") + str(exc)
        with self._lucchetto:
            voce["esito"], self._in_corso = esito, False
        self._esito(r, livello, esito)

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
            elif r.get("tipo") == "comandi-fine":
                self.spegni_comandi(L("Tolto sul computer", "Withdrawn on the computer"))
            elif r.get("tipo") == "accesso" and self.ospite and r.get("rid") == self.ospite["rid"]:
                ospite, self.ospite = self.ospite, {}
                if not self._si(r, ospite["rid"], ospite["cid"], ospite["nome"]):
                    self.manda({"t": "stato", "stato": "rifiutato", "cid": ospite["cid"]})
                    return
                self.spegni_comandi(L("Si è collegata un'altra console", "Another console connected"))
                self.fase, self.cid, self.chi = "collegato", ospite["cid"], ospite["nome"]
                self.richiesta = {}
                self._privati = valori_privati()
                self.osservatore = Osservatore(self.manda)
                self._presentati()
            elif r.get("tipo") == "passo":
                self._controlla_scadenza()
                if not self.richiesta or r.get("rid") != self.richiesta["rid"]:
                    self._registra(L("risposta a una richiesta che non c'è più: non faccio niente",
                                     "answer to a request that is gone: I do nothing"))
                    return
                fatta, self.richiesta = self.richiesta, {}
                si = self._si(r, fatta["rid"], fatta["passo"], fatta.get("testo", "")) \
                    and (fatta["passo"] != "comandi" or r.get("parola") in PAROLE)
                if si and fatta["passo"] == "comandi":
                    self._esito(fatta, "ok", L("Controllo completo acceso", "Full control is on"))
                    self._accendi_comandi()
                elif si and fatta["passo"] == "comando":
                    if self.comandi and not self._in_corso:
                        self._avvia_comando(fatta, fatta["testo"])
                    else:
                        self._esito(fatta, "errore", L("Il controllo completo è spento", "Full control is off"))
                elif si:
                    self._esito(fatta, "ok", L("Accettato e avviato", "Accepted and started"))
                    self.spegni_comandi(L("È stato aperto un altro passo: se serve, chiedilo di nuovo",
                                          "Another step was opened: ask again if you need it"))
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
                    self.spegni_comandi(self.errore)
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
                   "errore": self.errore, "richiesta": self.richiesta, "messaggi": self.messaggi, "fatti": self.fatti,
                   "comandi": {"attivo": self.comandi, "voci": self.voci if self.comandi else [], "gruppo": self.gruppo}}
        testo = json.dumps(doc, ensure_ascii=False)
        if testo != self._scritto:
            if hs.write_whole(STATO, testo):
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
            self._controlla_vista()
            self._controlla_scadenza()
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
        """Prima si ferma quello che sta girando; poi l'ultimo messaggio, se la rete risponde in fretta."""
        self.spegni_comandi(L("Interrotto sul computer", "Stopped on the computer"))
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
