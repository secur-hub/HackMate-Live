"""Servizio dell'installatore grafico di macOS 27 (Anathema): un piccolo server HTTP per la pagina in web/.

Gira solo su 127.0.0.1, con la libreria standard di Python. Non installa niente da sé: ogni risposta viene dalle stesse
funzioni che usa la guida testuale (hmlanathema, qui «hana»), e per scrivere il disco percorre la stessa strada della guida:
elenco dei dischi (install_targets), conferme (disco interno, partizioni aperte da chiudere, nome del disco scritto a mano),
identità del disco mostrato (disk_identity, che lo script ricontrolla subito prima di scrivere) e poi
hana.start("scrivi", ...), come guide.py _write().

Sicurezza:
- ascolta solo su 127.0.0.1 e risponde solo se l'intestazione Host è 127.0.0.1 o localhost con la sua porta (una pagina
  estranea non può arrivarci cambiando i nomi DNS);
- a ogni avvio un token casuale: la pagina lo trova in <meta name="hml-token"> e lo rimanda in X-HML-Token. Ogni POST
  senza quel token, con un Origin diverso dal nostro o con Sec-Fetch-Site «cross-site» viene rifiutato. Nessuna
  intestazione CORS: un altro sito non può leggere le risposte;
- password e chiavi del Wi-Fi non finiscono mai nel registro (lo stesso della guida, /var/log/hml-guide.log);
- il terminale di root (Strumenti → Terminale, hmlterminale) vuole il token anche per leggere, con Origin e
  Sec-Fetch-Site controllati come le POST; i tasti non vanno nel registro. Il disco di macOS (hmlmacosdisco) si apre in
  sola lettura; la scrittura vuole la conferma «SCRIVI» e non c'è nella modalità di prova.

Avvio: python3 installatore_web.py [--porta N] [--web CARTELLA] [--info FILE]
--info scrive {"porta", "url"} (permessi 0600) quando il server è pronto: lo legge chi apre la finestra.
"""

from __future__ import annotations

import argparse
import base64
import hmac
import json
import os
import re
import secrets
import signal
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmlaggiorna  # noqa: E402
import hmlanathema as hana  # noqa: E402
import hmlsys as hs  # noqa: E402
import hmli18n  # noqa: E402
import hmlmacosdisco  # noqa: E402
import hmlterminale  # noqa: E402
from hmli18n import L, get_lang  # noqa: E402

HOST = "127.0.0.1"
WEB = Path(os.environ.get("HML_INSTALLATORE_WEB", str(Path(__file__).resolve().parent / "installatore-grafico")))
MAX_BODY = 64 * 1024
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg",
         ".woff2": "font/woff2", ".ico": "image/x-icon", ".txt": "text/plain; charset=utf-8"}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "connect-src 'self'; font-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
WRITE_FAILED = ("usb-metal", "usb-wifi", "usb-controllo", "usb-disco")    # come la guida: il disco non è a posto
EXIT_FILE = "installatore-uscita"           # lo legge la guida (guide.graphic_request) quando la finestra si chiude
EXIT_WAYS = ("guida", "hackmate", "stambha", "soloefi", "anathema", "riavvia", "spegni")


def write_exit(sysmod, way: str) -> None:
    """Dove va la persona chiudendo la pagina: la guida lo legge una volta sola (guide.apply_graphic_request)."""
    sysmod.write(sysmod.RUN / EXIT_FILE, way + "\n")
    hs.log(f"installatore: alla chiusura: {way}")

def missing_disk() -> str:
    return L("Manca un disco? Se è dentro il computer e non compare, nel BIOS è probabilmente attivo Intel RST o VMD "
             "(modalità RAID): metti i dischi in modalità AHCI e disattiva VMD. Un disco USB appena collegato si vede "
             "aggiornando l'elenco.",
             "A disk missing? If it is inside the computer and does not show, Intel RST or VMD (RAID mode) is probably "
             "on in the BIOS: set the disks to AHCI mode and turn VMD off. A USB disk just plugged in shows up when the "
             "list is refreshed.")


class Refused(Exception):
    """Una richiesta che non si fa: (stato HTTP, messaggio per la persona, codice breve per la pagina)."""

    def __init__(self, status: int, message: str, code: str = ""):
        super().__init__(message)
        self.status, self.message, self.code = status, message, code


# i passi di «scrivi» (costruisci-in-alpine.sh) con i minuti tipici, per la barra della pagina
LABELS = {
    "intel-scarica": ("file gratuiti di Apple per i driver", "free Apple files for the drivers"),
    "intel-driver": ("caricatore con i driver grafici Intel", "loader with the Intel graphics drivers"),
    "metal-pezzi": ("driver Metal per la grafica Intel", "Metal driver for the Intel graphics"),
    "intel-opengl": ("OpenGL accelerato Intel", "accelerated Intel OpenGL"),
    "usb-pacchetti": ("strumenti per la scrittura", "writing tools"),
    "usb-controllo": ("controllo del disco scelto", "check of the chosen disk"),
    "usb-accanto-piano": ("posto per macOS 27 accanto agli altri sistemi", "room for macOS 27 next to the other systems"),
    "usb-accanto-tabella": ("copia della tabella delle partizioni", "copy of the partition table"),
    "usb-accanto-partizioni": ("nuova partizione «macOS 27»", "new «macOS 27» partition"),
    "usb-disco": ("scrittura di macOS 27 sul disco", "writing macOS 27 to the disk"),
    "usb-gpt": ("tabella delle partizioni", "partition table"),
    "usb-caricatore": ("caricatore di Anathema sul disco", "Anathema's loader on the disk"),
    "usb-processori": ("processori di macOS 27 sul disco", "macOS 27 processors on the disk"),
    "usb-wifi": ("rete Wi-Fi sul disco", "Wi-Fi network on the disk"),
    "usb-metal": ("driver Metal sul disco", "Metal driver on the disk"),
    "usb-opengl": ("OpenGL accelerato Intel nel disco", "accelerated Intel OpenGL on the disk"),
    "usb-disco-intero": ("macOS a tutto il disco (finisce al primo avvio)", "macOS on the whole disk (finished at first start)"),
    "usb-password": ("password per entrare in macOS", "password to log in to macOS"),
    "usb-italiano": ("lingua, fuso orario e tastiera italiani", "Italian language, time zone and keyboard"),
    "usb-aggiunta-assistenza": ("assistenza a distanza nel disco", "remote assistance on the disk"),
    "usb-voce": ("voce «macOS 27» nel menu di avvio", "«macOS 27» boot menu entry"),
    "usb-installato": ("scheda di che cosa c'è sul disco", "record of what is on the disk"),
}


def planned_steps(mode: str, drivers: dict, wifi: bool, assist: bool) -> list[list]:
    """I passi che la fase «scrivi» farà con queste scelte, nell'ordine di costruisci-in-alpine.sh, con i minuti tipici."""
    steps: list[list] = []
    if drivers.get("intel"):
        steps.append(["intel-driver", 2])
    if drivers.get("metal"):
        steps.append(["metal-pezzi", 2])
    if drivers.get("opengl"):
        steps.append(["intel-opengl", 3])
    steps += [["usb-controllo", 1]]
    if mode == "intero":
        steps += [["usb-disco", 9], ["usb-gpt", 1], ["usb-caricatore", 1]]
    else:
        steps += [["usb-accanto-piano", 1], ["usb-accanto-tabella", 1], ["usb-accanto-partizioni", 1], ["usb-disco", 9],
                  ["usb-caricatore", 1]]
    steps.append(["usb-processori", 1])
    if wifi:
        steps.append(["usb-wifi", 1])
    if drivers.get("metal"):
        steps.append(["usb-metal", 1])
    if drivers.get("opengl"):
        steps.append(["usb-opengl", 1])
    if mode == "intero":
        steps.append(["usb-disco-intero", 1])
    steps += [["usb-password", 1], ["usb-italiano", 1]]
    if assist:
        steps.append(["usb-aggiunta-assistenza", 1])
    if mode != "intero":
        steps.append(["usb-voce", 1])
    steps.append(["usb-installato", 1])
    return steps


_SUMMARY_KEYS = {"modello": ("Modello", "Model"), "processore": ("Processore", "Processor"),
                 "memoria": ("Memoria", "Memory"), "grafica": ("Scheda grafica", "Graphics card"),
                 "tipo": ("Tipo", "Type"), "rete": ("Rete cablata", "Wired network"), "wifi": ("Wi-Fi", "Wi-Fi"),
                 "audio": ("Audio", "Audio")}


class Service:
    """Le risposte del contratto (tools/installatore-grafico/API.md). Tutto passa da hana: nei test se ne mette uno finto."""

    def __init__(self, api=None, hardware=None, sysmod=None, assist=None, soloefi=None):
        self.hana = api or hana
        self.hs = sysmod or hs
        self._assist, self._soloefi = assist, soloefi
        self.aggiorna_mod = hmlaggiorna
        self._aggiorna = hmlaggiorna.Lavoro()
        self._probe = hardware or _probe_hardware
        self._area_msg = ""
        self._settings: dict[str, bool] = {}      # gli interruttori cambiati dalla persona (POST /api/impostazioni)
        self.exit_now = False                  # dopo questa risposta la finestra si chiude (POST /api/esci e simili)
        self._lock = threading.Lock()          # una scrittura o un annullamento alla volta
        self._stick_tried = False
        self._hw: dict[str, dict] = {}
        self._job: dict = {}                   # l'installazione chiesta da questa pagina: passi previsti, riepilogo
        self._prep: dict = {}                  # la preparazione dei driver chiesta da questa pagina (POST /api/driver/prepara)
        self._stopped = False
        self._terminali = None                 # i terminali di root (Strumenti → Terminale), aperti solo se la pagina li chiede
        self._disco = None                     # il disco di macOS aperto dal terminale (hmlmacosdisco)

    @property
    def terminali(self) -> hmlterminale.Terminali:
        if self._terminali is None:
            self._terminali = hmlterminale.Terminali()
        return self._terminali

    @property
    def disco(self) -> hmlmacosdisco.Disco:
        if self._disco is None:
            self._disco = hmlmacosdisco.Disco()
        return self._disco

    def chiudi_tutto(self) -> None:
        """Quando il servizio esce: i terminali si chiudono (processi compresi) e il disco di macOS si smonta."""
        if self._terminali is not None:
            self._terminali.chiudi_tutti()
        if self._disco is not None and self._disco.stato()["volumi"]:
            self._disco.chiudi()

    # -- terminale di root e disco di macOS (Strumenti → Terminale) --------------------------------
    def _terminale(self, body: dict) -> hmlterminale.Terminale:
        t = self.terminali.prendi(str(body.get("id") or ""))
        if t is None:
            raise Refused(404, L("Terminale non trovato: aprine uno nuovo.", "Terminal not found: open a new one."), "terminale")
        return t

    def terminale_apri(self, body: dict) -> dict:
        try:
            t = self.terminali.apri(int(body.get("righe") or 24), int(body.get("colonne") or 80))
        except OverflowError:
            raise Refused(429, L(f"Al massimo {hmlterminale.MAX_TERMINALI} terminali insieme.",
                                 f"At most {hmlterminale.MAX_TERMINALI} terminals at once."), "troppi") from None
        except (TypeError, ValueError):
            raise Refused(400, "righe/colonne", "misura") from None
        hs.log(f"installatore: terminale di root aperto ({t.id})")
        return {"ok": True, "id": t.id, "righe": t.righe, "colonne": t.colonne}

    def terminale_scrivi(self, body: dict) -> dict:
        dati = body.get("dati")
        if not isinstance(dati, str) or len(dati) > hmlterminale.MAX_SCRITTURA:
            raise Refused(400, "dati", "dati")
        self._terminale(body).scrivi(dati.encode("utf-8", "surrogateescape"))
        return {"ok": True}

    def terminale_misura(self, body: dict) -> dict:
        try:
            self._terminale(body).misura(int(body.get("righe")), int(body.get("colonne")))
        except (TypeError, ValueError):
            raise Refused(400, "righe/colonne", "misura") from None
        return {"ok": True}

    def terminale_chiudi(self, body: dict) -> dict:
        chiuso = self.terminali.chiudi(str(body.get("id") or ""))
        if chiuso:
            hs.log("installatore: terminale di root chiuso")
        return {"ok": True, "chiuso": chiuso}

    def terminale_leggi(self, query: dict) -> dict:
        t = self._terminale(query)
        try:
            da = max(0, int(query.get("da") or 0))
            attesa = min(float(query.get("attesa") or hmlterminale.ATTESA), hmlterminale.ATTESA)
        except ValueError:
            raise Refused(400, "da", "da") from None
        r = t.leggi(da, attesa)
        r["dati"] = base64.b64encode(r["dati"]).decode()
        return r

    def _al_terminale(self, body: dict, testo: str) -> None:
        """Un comando scritto nel terminale aperto dalla pagina (se c'è), come se la persona lo battesse."""
        t = self.terminali.prendi(str(body.get("id") or "")) if body.get("id") else None
        if t is not None:
            t.scrivi(testo.encode())

    def macos(self) -> dict:
        st = self.disco.stato()
        return {"aperto": bool(st["volumi"]), "scrittura": bool(st["scrittura"]), "volumi": st["volumi"],
                "prova": self.disco.prova}

    def macos_apri(self, body: dict) -> dict:
        r = self.disco.apri()
        testo = hmlmacosdisco.spiegazione(r)
        r["spiegazione"] = testo
        hs.log(f"installatore: disco di macOS: {r.get('messaggio')}")
        info = hs.RUN / "macos-disco.txt"
        hs.write(info, testo + "\n")
        if r.get("ok"):
            self._al_terminale(body, f" cd -- '{r['cartella']}' && cat {info} && ls\n")
        else:
            self._al_terminale(body, f" cat {info}\n")
        return r

    def macos_scrittura(self, body: dict) -> dict:
        r = self.disco.permetti_scrittura(str(body.get("conferma") or ""))
        info = hs.RUN / "macos-disco.txt"
        hs.write(info, "\n".join([r.get("messaggio", ""), *r.get("righe", [])]) + "\n")
        self._al_terminale(body, f" cat {info}\n")
        return r

    def macos_chiudi(self, body: dict) -> dict:
        self._al_terminale(body, " cd /root\n")
        time.sleep(0.3 if body.get("id") else 0)          # la shell esce dalla cartella prima di smontare
        return self.disco.chiudi()

    @property
    def assist_mod(self):
        if self._assist is None:
            import hmlassist
            self._assist = hmlassist
        return self._assist

    @property
    def soloefi_mod(self):
        if self._soloefi is None:
            import hmlsoloefi
            self._soloefi = hmlsoloefi
        return self._soloefi

    # -- letture --------------------------------------------------------------------------------
    def _open_stick(self) -> None:
        """Come la guida (refresh_state): la «chiavetta completa» si apre da sola la prima volta."""
        h = self.hana
        if self._stick_tried or h._mounted(h.area_mnt()):
            return
        self._stick_tried = True
        if h.stick_copy_part():
            ok, why = h.open_stick_copy()
            if not ok:
                hs.log(f"installatore: chiavetta completa non aperta: {why}")

    def stato(self) -> dict:
        h = self.hana
        with self._lock:
            self._open_stick()
        opened = h._mounted(h.area_mnt())
        running = h.running() or bool(self._job.get("waiting"))
        phase = h.load_state().get("phase", "")
        built = bool(opened and h.built())
        prog = self.avanzamento() if opened else {}
        if running and (phase in ("scrivi", "intel") and self._job or phase == "scrivi"):
            fase = "installazione"
        elif running:
            fase = "costruzione"
        elif phase == "scrivi" and prog.get("finished") and prog.get("failed") not in WRITE_FAILED:
            fase = "finito"
        elif phase == "scrivi" and (prog.get("failed") or self._job.get("error")):
            fase = "errore"
        else:
            fase = "pronto" if built else "costruzione"
        return {"fase": fase, "pronto": built and not running, "dove": "chiavetta" if opened and h.on_stick() else "area",
                "versione": h.live_version(), "spazio_minimo": h.TARGET_BYTES, "avanzamento": prog,
                "prova": bool(getattr(h, "prova", False)),
                "messaggio": "" if built or running else L(
                    "macOS 27 non è ancora pronto su questa chiavetta né in un'area di lavoro: si prepara dalla guida "
                    "testuale (macOS 27 con Anathema).",
                    "macOS 27 is not ready yet on this stick or in a work area: it is prepared from the text guide "
                    "(macOS 27 with Anathema).")}

    def _summary(self) -> dict:
        lang = get_lang()
        if lang not in self._hw:           # la sonda costa qualche secondo: una volta per lingua
            doc = self._probe() or {}
            rows = [tuple(r[:2]) for r in doc.get("summary") or [] if isinstance(r, (list, tuple)) and len(r) >= 2]
            self._hw[lang] = {"righe": [[str(k), str(v)] for k, v in rows]}
        return self._hw[lang]

    def _row(self, key: str) -> str:
        names = _SUMMARY_KEYS[key]
        return next((v for k, v in self._summary()["righe"] if k in names), "")

    def hardware(self) -> dict:
        tipo = self._row("tipo").lower()
        return {"tipo": "portatile" if any(w in tipo for w in ("portatile", "laptop")) else "desktop",
                "modello": self._row("modello"), "processore": self._row("processore"), "memoria": self._row("memoria"),
                "grafica": self._row("grafica"), "righe": self._summary()["righe"]}

    def dischi(self) -> list:
        h = self.hana
        out = []
        for d in h.install_targets():
            item = dict(d, places=None, identita={})
            if d.get("ok"):
                item["identita"] = h.disk_identity(d)    # come lo si mostra: torna con «installa» e si ricontrolla
                places = dict(h.install_places(d))
                places.setdefault("sector", h._sector(d) if hasattr(h, "_sector") else 512)
                places.setdefault("total", int(d.get("size") or 0) // max(1, int(places["sector"])))
                item["places"] = places
            out.append(item)
        return out

    def driver(self) -> dict:
        h = self.hana
        plan = dict(h.intel_plan() or {})
        if not plan:
            return {}
        names = {"network_name": self._row("rete"), "wifi_name": self._row("wifi")}
        plan.update({k: v for k, v in names.items() if v})
        plan["cpu"] = h.cpu_advice()
        plan.update(self._driver_extra(plan))      # le scelte della guida, con licenze e spazio (F36)
        if h.built():
            on = h.intel_state()
            plan["nel_caricatore"] = on
            plan["altro_pc"] = h.loader_for_other_pc(plan, on)
            plan["pronti"] = h.intel_ready(plan, plan.get("network") or "0", False, plan.get("audio", ""))
        return plan

    def utente(self) -> dict:
        h = self.hana
        if h.load_state().get("phase") != "scrivi" or h.running() or not self.avanzamento().get("finished"):
            return {"utente": "", "password": "", "quale": ""}
        user, password, kind = h.disk_login()     # come la guida alla fine: utente e password di quel disco
        out = {"utente": user, "password": password, "quale": kind}
        if kind == "incerta":
            out["password_copia"] = h.copy_login()[1]
        return out

    def avanzamento(self) -> dict:
        h = self.hana
        empty = {"done": [], "current": "", "failed": "", "finished": False, "running": h.running(), "tail": [],
                 "previsti": self._job.get("steps", []), "etichette": self._labels(), "fermata": self._stopped}
        if not h._mounted(h.area_mnt()):
            return empty
        prog = dict(h.progress())
        done = [list(x) for x in prog.get("done") or []]
        job = self._job if self._job.get("summary_lines") is not None else self._prep
        if job.get("summary_lines") is not None:
            # solo i passi di questa installazione: il riepilogo della costruzione e delle scritture di prima resta lì
            new = self._new_steps(job)
            done = [x for x in done if x[0] in new]
            if prog.get("failed") and prog["failed"] not in new:
                prog["failed"] = ""
        secret = [x for x in h.macos_login() if x] + [self._job.get("wifi_key", "")]
        prog.update(done=done, tail=[_mask(line, [s for s in secret if s]) for line in prog.get("tail") or []],
                    previsti=self._job.get("steps", []), etichette=self._labels(), fermata=self._stopped)
        if self._job.get("waiting"):
            prog["running"] = True
            prog["finished"] = False
        if self._job.get("error"):
            prog["failed"] = prog.get("failed") or self._job.get("error_step", "intel-driver")
        if self._job.get("steps") and h.load_state().get("phase") != "scrivi":
            prog["finished"] = False        # i driver sono finiti, la scrittura non ancora
        if self._prep and not self._job.get("steps"):
            self._prep_progress(prog)
        prog["disco_intero"] = h.disk_whole()
        return prog

    # i titoli di chiavetta-intel.sh fino agli scaricamenti da Apple compresi (pacchetti, Anathema, Rust, SDK, KDK): il primo
    # titolo diverso che segue quello dei KDK vuol dire che «intel-scarica» è finito
    _DOWNLOAD = ("pacchetti", "Anathema ", "Rust", "intestazioni del kernel", "KDK di")

    def _prep_progress(self, prog: dict) -> None:
        """La preparazione dei driver con le licenze: i passi previsti e «intel-scarica», che nello script è la prima parte
        di «intel-driver» (intestazioni dell'SDK e KDK scaricati da Apple, nel registro come titoli rientrati)."""
        steps = self._prep.get("steps") or []
        prog["previsti"] = steps
        if not any(x[0] == "intel-scarica" for x in steps):
            return
        names = [x[0] for x in prog.get("done") or []]
        for line in prog.get("tail") or []:
            if not line.startswith("  "):
                continue
            title = line.strip()
            if title.startswith("KDK di"):
                self._prep["kdk"] = True
            elif self._prep.get("kdk") and not title.startswith(self._DOWNLOAD):
                self._prep["scaricato"] = True
        downloaded = "intel-driver" in names or bool(self._prep.get("scaricato"))
        if downloaded:
            if "intel-scarica" not in names:
                prog["done"] = [["intel-scarica", "OK", 0], *prog.get("done", [])]
        elif prog.get("current") == "intel-driver" or (prog.get("running") and not prog.get("current")):
            prog["current"] = "intel-scarica"
        if prog.get("failed") == "intel-driver" and not downloaded:
            prog["failed"] = "intel-scarica"

    def _summary_file(self) -> Path:
        return self.hana.work_dir() / "logs" / "riepilogo.txt"

    def _new_steps(self, job: dict | None = None) -> set[str]:
        lines = hs.read(str(self._summary_file())).splitlines()
        start = (self._job if job is None else job).get("summary_lines") or 0
        return {m.group(1) for m in (re.match(r"^(\S+)\s+(OK|ERRORE \d+)\s+\d+ min", x) for x in lines[start:]) if m}

    @staticmethod
    def _labels() -> dict:
        return {k: list(v) for k, v in LABELS.items()}

    # -- azioni --------------------------------------------------------------------------------
    def installa(self, body: dict) -> dict:
        """Le stesse domande della guida (_ask_write, _ask_wifi_then_disk, _ask_assist, _ask_start, _ask_login,
        _ask_disk), ricevute tutte insieme dalla pagina: se una non torna non si scrive niente."""
        h = self.hana
        with self._lock:
            if h.running() or self._job.get("waiting"):
                raise Refused(409, L("Una costruzione è già in corso.", "A build is already running."), "in_corso")
            if not h.built():
                raise Refused(409, L("macOS 27 non è pronto: prima va preparato dalla guida testuale.",
                                     "macOS 27 is not ready: prepare it from the text guide first."), "non_pronto")
            dev = str(body.get("disco") or body.get("dev") or "")
            d = next((x for x in h.install_targets() if x.get("dev") == dev), None)
            if d is None:
                raise Refused(404, L(f"{dev or 'Il disco'} non c'è più: torna alla scelta del disco.",
                                     f"{dev or 'The disk'} is gone: go back to the disk choice."), "disco_sparito")
            if not d.get("ok"):
                raise Refused(409, d.get("why") or L("Questo disco non si può usare.", "This disk cannot be used."),
                              "disco_non_adatto")
            # il nome del disco scritto a mano (guide TypeModal): sempre, anche per lo spazio libero
            if str(body.get("nome") or "").strip() != d["name"]:
                raise Refused(409, L(f"Per confermare scrivi il nome del disco: {d['name']}",
                                     f"To confirm, type the disk's name: {d['name']}"), "conferma_nome")
            identity = h.disk_identity(d)
            shown = body.get("identita")
            if shown is not None and (not isinstance(shown, dict) or {k: str(v) for k, v in shown.items()} != identity):
                raise Refused(409, L(f"Dietro {d['dev']} adesso c'è un altro disco (o è cambiato): torna alla scelta del "
                                     "disco.",
                                     f"There is another disk behind {d['dev']} now (or it changed): go back to the disk "
                                     "choice."), "disco_cambiato")
            # dove: tutto il disco, lo spazio libero o una partizione (guide _ask_disk, install_places, place_extra)
            mode = str(body.get("modo") or "intero")
            extra: dict[str, str] = {}
            if mode == "intero":
                extra.update(identity)
            elif mode in ("libero", "partizione"):
                places = h.install_places(d)
                if not places.get("gpt"):
                    raise Refused(409, places.get("why") or L("Qui si può solo usare tutto il disco.",
                                                              "Only the whole disk can be used here."), "solo_intero")
                if str(body.get("tabella") or "") != places.get("table"):
                    raise Refused(409, L("Le partizioni del disco sono cambiate: torna alla scelta del disco.",
                                         "The disk's partitions changed: go back to the disk choice."), "tabella_cambiata")
                if mode == "libero":
                    try:
                        start, end = int(body.get("inizio")), int(body.get("fine"))
                    except (TypeError, ValueError):
                        start = end = -1
                    free = next((f for f in places["free"] if f["start"] == start and f["end"] == end and f["ok"]), None)
                    if not free:
                        raise Refused(409, L("Quello spazio libero non c'è più o non basta.",
                                             "That free space is gone or too small."), "spazio")
                    choice = {"kind": "libero", "start": start, "end": end, "size": free["size"]}
                else:
                    part = next((p for p in places["parts"] if str(p["n"]) == str(body.get("partizione")) and p["ok"]), None)
                    if not part:
                        raise Refused(409, L("Quella partizione non si può usare.", "That partition cannot be used."),
                                      "partizione")
                    choice = {"kind": "partizione", "n": part["n"], "part": part, "size": part["size"]}
                if body.get("avvio_primo"):
                    choice["first"] = True
                extra.update(h.place_extra(d, places, choice))
            else:
                raise Refused(400, L("Scelta del posto sconosciuta.", "Unknown place choice."), "modo")
            # gli interruttori (POST /api/impostazioni): se la pagina lo chiede, o se li ha cambiati e non manda i driver
            if body.get("usa_impostazioni") or (self._settings and "driver" not in body):
                sw = self.piano().get("installa") or {}
                body = dict(body, **{k: sw[k] for k in ("driver", "rete", "audio", "attesa", "processori", "assistenza",
                                                        "portatile", "lingua_mac") if k in sw})
            # i driver (guide _ask_write e _ask_intel): mai quelli di un altro computer
            plan, on = h.intel_plan() or {}, h.intel_state()
            want = body.get("driver") or {}
            want = {k: bool(want.get(k)) for k in ("intel", "metal", "opengl")} if isinstance(want, dict) else {}
            intel_job = None
            if want.get("intel") and plan and not plan.get("clash"):
                net = (plan.get("network") or "0") if body.get("rete", True) else "0"
                audio = plan.get("audio", "") if body.get("audio", True) else ""
                metal = want.get("metal") and plan.get("metal", "no") != "no"
                laptop = _laptop(body) if plan.get("laptop") else None
                have = on and not h.loader_for_other_pc(plan, on) and (not metal or on.get("metal") == "1") \
                    and (not want.get("opengl") or on.get("opengl") == "1") \
                    and (laptop != "0" or on.get("portatile") != "1")
                if not have:
                    if want.get("opengl") or not h.intel_ready(plan, net, metal, audio, laptop):
                        raise Refused(409, L("Questi driver non sono pronti sulla chiavetta: vanno scaricati da Apple "
                                             "accettando le licenze, dalla guida testuale (macOS 27 con Anathema › Driver "
                                             "Intel). Oppure installa senza.",
                                             "These drivers are not ready on the stick: they must be downloaded from Apple "
                                             "accepting the licenses, from the text guide (macOS 27 with Anathema › Intel "
                                             "drivers). Or install without them."), "driver_non_pronti")
                    no_room = h.drivers_space(plan, net, metal, audio, laptop)
                    if no_room:
                        raise Refused(409, no_room, "driver_spazio")
                    intel_job = (plan, net, metal, audio, laptop)
            elif h.loader_for_other_pc(plan, on):
                # senza driver: come «Installa senza driver» della guida, prima si rimette il caricatore di base
                ok, why = h.remove_intel()
                if not ok:
                    raise Refused(409, why, "driver_altro_pc")
                on = {}
            # il Wi-Fi, se nel caricatore ci sarà (guide _ask_wifi_then_disk)
            wifi = body.get("wifi") if isinstance(body.get("wifi"), dict) else None
            rete = (intel_job[1] if intel_job else on.get("rete"))
            if wifi and rete in h.WIFI_NETWORKS:
                ssid, key = str(wifi.get("nome") or ""), str(wifi.get("password") or "")
                if wifi.get("stessa_della_live") is True:
                    # nome e password dalla connessione della live (hs.live_wifi): la password non passa dalla pagina
                    live = self.hs.live_wifi() if hasattr(self.hs, "live_wifi") else {}
                    if not live.get("ssid") or live.get("security") not in ("psk", "open") \
                            or (ssid and ssid != live["ssid"]):
                        raise Refused(409, L("La live non è più collegata a quella rete Wi-Fi: scrivi nome e password della "
                                             "rete per macOS, oppure collega di nuovo la live.",
                                             "The live is no longer connected to that Wi-Fi network: type the network name "
                                             "and password for macOS, or connect the live again."), "wifi_live")
                    ssid, key = live["ssid"], live.get("password", "") if live.get("security") == "psk" else ""
                why = h.wifi_error(ssid, key)
                if why:
                    raise Refused(400, why, "wifi")
                extra.update(HML_WIFI_SSID=ssid, HML_WIFI_CHIAVE=key)
            # la lingua di macOS (interruttore «lingua_mac»): senza, quella della guida (hana.macos_italian)
            if isinstance(body.get("lingua_mac"), bool):
                italian = body["lingua_mac"]
                extra.update(HML_MACOS_LINGUA="it" if italian else "no",
                             HML_MACOS_TASTIERA="it" if italian and self.hs.current_keymap() == "it" else "no")
            # l'attesa della grafica accorciata (anathema/attesa_grafica.py): di base sì, come l'interruttore dello script
            if body.get("attesa") is False:
                extra["HML_ATTESA_GRAFICA"] = "0"
            # l'assistenza a distanza (guide _ask_assist: di base sì, spenta)
            assist = body.get("assistenza", True) and h.assist_available()
            if assist:
                extra["HML_NEL_DISCO"] = h.ASSIST
            # i processori (guide _ask_start)
            cpus = str(body.get("processori") or h.cpu_default())
            if cpus != "tutti" and not cpus.isdigit():
                raise Refused(400, L("Processori: «tutti» oppure un numero.", "Processors: \"tutti\" or a number."),
                              "processori")
            extra["HML_CPUS"] = cpus
            # la password per entrare in macOS (guide _ask_login: quella proposta, se la pagina non ne manda una)
            password = str(body.get("password") or h.LOGIN_BASE)
            why = h.login_error(password)
            if why:
                raise Refused(400, why, "password")
            # partizioni aperte: si chiudono solo con un sì (guide _ask_disk, release_disk)
            if d.get("open") and mode == "intero":
                if body.get("chiudi_aperte") is not True:
                    raise Refused(409, L(f"Su {d['dev']} ci sono partizioni aperte ({', '.join(d['open'])}): conferma che "
                                         "le chiudo.",
                                         f"{d['dev']} has open partitions ({', '.join(d['open'])}): confirm I close them."),
                                  "conferma_chiusura")
                ok, why = h.release_disk(d)
                if not ok:
                    raise Refused(409, why, "partizioni_aperte")
            gl = bool(want.get("opengl")) and (on.get("opengl") == "1" or bool(intel_job and want.get("opengl")))
            steps = planned_steps(mode, {"intel": bool(intel_job) or bool(on), "metal": bool(intel_job and intel_job[2]),
                                         "opengl": gl}, "HML_WIFI_SSID" in extra, bool(assist))
            self._job = {"steps": steps, "summary_lines": len(hs.read(str(self._summary_file())).splitlines()),
                         "wifi_key": extra.get("HML_WIFI_CHIAVE", "")}
            self._prep = {}
            self._stopped = False
            hs.log(f"installatore: scrivo {d['dev']} ({d.get('model', '')}, {d.get('size', 0)} byte), posto={mode}, "
                   f"driver={'si' if intel_job else 'no'}, processori={cpus}, assistenza={'si' if assist else 'no'}, "
                   f"wifi={'si' if 'HML_WIFI_SSID' in extra else 'no'}")
            if intel_job:
                ok, why = h.start_intel(intel_job[0], intel_job[1], licenses=False, metal=intel_job[2], audio=intel_job[3],
                                        laptop=intel_job[4])
                if not ok:
                    self._job = {}
                    raise Refused(409, why, "non_partito")
                self._job["waiting"] = True
                threading.Thread(target=self._then_write, args=(d["dev"], password, extra), daemon=True).start()
                return {"ok": True}
            ok, why = h.start("scrivi", d["dev"], password=password, extra=extra)
            if not ok:
                self._job = {}
                raise Refused(409, why, "non_partito")
            return {"ok": True}

    def _then_write(self, dev: str, password: str, extra: dict) -> None:
        """Dopo i driver (fase «intel», pochi minuti con quelli pronti) la scrittura, come farebbe la persona nella guida."""
        h = self.hana
        while h.running():
            time.sleep(2)
        with self._lock:
            prog = h.progress()
            failed = prog.get("failed") in ("intel-driver", "metal-pezzi") or not h.intel_state()
            if self._stopped or failed:
                self._job.update(waiting=False, error=not self._stopped, error_step=prog.get("failed") or "intel-driver")
                hs.log("installatore: driver non aggiunti, il disco non si scrive" if failed else "installatore: fermato")
                return
            ok, why = h.start("scrivi", dev, password=password, extra=extra)
            self._job["waiting"] = False
            if not ok:
                self._job.update(error=True, error_step="usb-controllo")
                hs.log(f"installatore: scrittura non partita: {why}")

    def annulla(self, body: dict) -> dict:
        with self._lock:
            self._stopped = True
            if not self.hana.running():
                return {"ok": True, "fermato": False}
            hs.log("installatore: fermato dalla persona")
            self.hana.stop()
            return {"ok": True, "fermato": True}

    def riavvia(self, body: dict) -> dict:
        if self.hana.running() or self._job.get("waiting"):
            raise Refused(409, L("Non ora: si sta scrivendo il disco.", "Not now: the disk is being written."), "in_corso")
        hs.log("installatore: riavvio chiesto dalla pagina")
        threading.Timer(1.0, lambda: hs.run(["reboot"], timeout=30)).start()
        return {"ok": True}

    # -- tutto il sistema della chiavetta (F36, API.md «Tutto il sistema della chiavetta») ------------------------------
    # Ogni chiamata usa le funzioni della guida (self.hs = hmlsys, self.hana = hmlanathema, self.assist = hmlassist,
    # self.soloefi = hmlsoloefi, hmlpiano). Quelle che scrivono su un disco vogliono la stessa conferma della guida.

    @staticmethod
    def _need(body: dict, question: str, key: str = "conferma", value=True) -> None:
        """Senza la conferma esplicita nel corpo non si fa niente: la risposta porta la domanda della guida."""
        if body.get(key) != value:
            raise Refused(409, question, "conferma" if key == "conferma" else key)

    def _state(self) -> dict:
        return self.hs.load_state()

    def _set_state(self, **values) -> dict:
        st = self.hs.load_state()
        for k, v in values.items():
            if v is None:
                st.pop(k, None)
            else:
                st[k] = v
        self.hs.save_state(st)
        return st

    def _doc(self) -> dict:
        """Il rapporto di hwprobe nella lingua della richiesta: quello della guida, o una rilevazione nuova."""
        return self.hs.cached_hardware() or self.hs.probe_hardware() or {}

    def inizio(self) -> dict:
        st = self._state()
        last = self.hs.read(self.hs.RUN / "last-tool").strip() if self.hs.read(self.hs.RUN / "guide-stage") == "post" else ""
        return {"lingua": get_lang(), "lingue": [list(x) for x in hmli18n.LANGS], "lingua_scelta": hmli18n.lang_chosen(),
                "tastiera": self.hs.current_keymap(), "tastiere": [list(x) for x in self.hs.KEYMAPS],
                "modo": st.get("modo_grafico", ""), "strada": st.get("route_grafica") or st.get("route", ""),
                "prova": bool(getattr(self.hana, "prova", False)), "versione": self.hana.live_version(),
                "dopo_strumento": last if last in ("hackmate", "stambha") else "",
                "batteria": self.hs.on_battery()}       # per «collega l'alimentatore» (come la guida prima di scrivere)

    def lingua(self, body: dict) -> dict:
        code = str(body.get("lingua") or "")
        if code not in dict(hmli18n.LANGS):
            raise Refused(400, L("Lingua sconosciuta.", "Unknown language."), "lingua")
        hmli18n.set_lang(code)
        self._hw.clear()
        hs.log(f"installatore: lingua {code}")
        return {"ok": True, "lingua": code}

    def tastiera(self, body: dict) -> dict:
        code = str(body.get("codice") or "")
        if code not in dict(self.hs.KEYMAPS):
            raise Refused(400, L("Tastiera sconosciuta.", "Unknown keyboard."), "tastiera")
        self.hs.set_keymap(code)
        return {"ok": True, "tastiera": code}

    def modo(self, body: dict) -> dict:
        mode = str(body.get("modo") or "")
        if mode not in ("automatico", "esperti"):
            raise Refused(400, L("Modo sconosciuto.", "Unknown mode."), "modo")
        self._set_state(modo_grafico=mode)
        return {"ok": True, "modo": mode}

    def piano(self) -> dict:
        """Il piano per questo PC (hmlpiano), con gli interruttori come li ha lasciati la persona."""
        import hmlpiano
        disks = self.dischi() if self.hana.built() else []
        nomi = {k: self._row(k) for k in ("processore", "grafica", "rete", "wifi", "audio")}
        data = hmlpiano.raccogli(self.hana, self.hs, disks, nomi)
        if not data["doc"]:
            data["doc"] = self._doc()
        out = hmlpiano.piano(data)
        if out.get("impostazioni") and self._settings:
            out.update(hmlpiano.installa_da(out, self._settings))
            for sw in out["impostazioni"]:
                sw["acceso"] = out["valori"][sw["id"]]
            out["pezzi"] = hmlpiano.pezzi(out, data["plan"], nomi, disks)
        return out

    def impostazioni(self) -> dict:
        p = self.piano()
        return {"impostazioni": p.get("impostazioni") or [], "installa": p.get("installa") or {}, "chiedi": p.get("chiedi")}

    def impostazioni_cambia(self, body: dict) -> dict:
        values = body.get("valori")
        if not isinstance(values, dict):
            raise Refused(400, L("Mancano i valori degli interruttori.", "The switch values are missing."), "valori")
        known = {sw["id"]: sw for sw in self.piano().get("impostazioni") or []}
        for key, value in values.items():
            if key not in known or not isinstance(value, bool):
                raise Refused(400, L(f"Interruttore sconosciuto: {key}", f"Unknown switch: {key}"), "interruttore")
            if not known[key]["modificabile"] and value != known[key]["acceso"]:
                raise Refused(409, L(f"«{known[key]['titolo']}» qui non si può cambiare.",
                                     f"\"{known[key]['titolo']}\" cannot be changed here."), "non_modificabile")
        self._settings.update(values)
        return dict(self.impostazioni(), ok=True)

    def pezzi(self) -> list:
        return self.piano().get("pezzi") or []

    # rete e Wi-Fi (NetScreen)
    def rete(self, query: dict | None = None) -> dict:
        ifs = self.hs.interfaces()
        quick = (query or {}).get("veloce") == "1"
        wifi = next((i["name"] for i in ifs if i.get("wifi")), "")
        on = next((i["name"] for i in ifs if i.get("wifi") and i.get("ip")), "")
        return {"internet": None if quick else self.hs.check_internet(), "schede": ifs, "wifi": wifi,
                "bloccato": self.hs.rfkill_state(), "collegata": self.hs.wifi_current(on) if on else ""}

    def wifi_reti(self, query: dict | None = None) -> list:
        iface = str((query or {}).get("scheda") or "")
        names = [i["name"] for i in self.hs.interfaces() if i.get("wifi")]
        if iface not in names:
            if not names:
                raise Refused(404, L("Nessuna scheda Wi-Fi.", "No Wi-Fi card."), "no_wifi")
            iface = names[0]
        if self.hs.rfkill_state().get("soft"):
            self.hs.rfkill_unblock()
        self.hs.wifi_start(iface)
        return [dict(n, tacche=self.hs.signal_bars(int(n.get("signal") or -100))) for n in self.hs.wifi_scan(iface)]

    def wifi_collega(self, body: dict) -> dict:
        iface, ssid = str(body.get("scheda") or ""), str(body.get("ssid") or "")
        if iface not in [i["name"] for i in self.hs.interfaces() if i.get("wifi")] or not ssid:
            raise Refused(400, L("Scegli una rete Wi-Fi.", "Choose a Wi-Fi network."), "wifi")
        ok, msg = self.hs.wifi_connect(iface, ssid, str(body.get("password") or ""), str(body.get("security") or "psk"))
        hs.log(f"installatore: Wi-Fi {'collegato' if ok else 'non collegato'}")      # niente nome né password
        return {"ok": True, "messaggio": msg} if ok else {"ok": False, "errore": msg, "codice": "wifi"}

    # il computer (HwScreen) e i rapporti
    def controlli(self) -> dict:
        doc = self._doc()
        return {"errore": doc.get("error", ""), "esito": doc.get("worst_level") or "ok",
                "controlli": [c for c in doc.get("checks") or [] if isinstance(c, dict)],
                "macos": doc.get("macos") or {}, "stambha": doc.get("stambha") or {},
                "correzioni": len(doc.get("corrections") or [])}

    def controlli_rifai(self, body: dict) -> dict:
        self.hs.HW_CACHE.unlink(missing_ok=True)
        self._hw.clear()
        return {"ok": True}

    def rapporto_destinazioni(self) -> dict:
        """Ogni chiavetta collegata (save_candidates della guida): quelle che non vanno con 'ok' falso, il motivo ('why') e
        che cosa fare ('todo'); 'live' è la chiavetta di HackMate-Live."""
        return {"chiavette": self.hs.save_candidates()}

    def _save_target(self, part: str) -> dict:
        """La chiavetta scelta, se è ancora fra quelle su cui si salva; altrimenti il motivo (Refused)."""
        items = self.hs.save_candidates()
        target = next((t for t in items if t.get("ok") and t.get("part") == part), None)
        if target:
            return target
        raise Refused(409, L("Quella chiavetta non c'è più o non si può usare: guarda l'elenco aggiornato e riprova.",
                             "That stick is gone or cannot be used: look at the updated list and try again."), "chiavetta")

    def rapporto_salva(self, body: dict) -> dict:
        what, part = str(body.get("cosa") or "hackmate"), str(body.get("part") or "")
        target = self._save_target(part)
        if what == "anathema":
            doc = self.hs.anathema_report()
            if doc.get("error"):
                raise Refused(500, doc["error"], "rapporto")
            files = [f for f in doc.get("files") or [] if isinstance(f, str)]
            folder = L("Anathema-Rapporto", "Anathema-Report")
        elif what == "hackmate":
            if not self.hs.REPORT_DIR.is_dir():
                self._doc()
            files = [str(p) for p in sorted(self.hs.REPORT_DIR.glob("*"))] if self.hs.REPORT_DIR.is_dir() else []
            folder = L("HackMate-Live-Rapporto", "HackMate-Live-Report")
        else:
            raise Refused(400, L("Rapporto sconosciuto.", "Unknown report."), "cosa")
        if not files:
            raise Refused(409, L("Il rapporto non è pronto: ripeti la rilevazione.",
                                 "The report is not ready: run the detection again."), "rapporto")
        if getattr(self.hana, "prova", False):
            hs.log(f"installatore prova: rapporto NON salvato su {part} (prova)")
            return {"ok": True, "messaggio": L("(prova: niente scritto)", "(test: nothing written)")}
        ok, msg = self.hs.copy_files_to_partition(part, files, folder, target.get("fstype") or "vfat")
        return {"ok": True, "messaggio": msg} if ok else {"ok": False, "errore": msg, "codice": "copia"}

    # le strade (HwScreen._choose_route)
    def strade(self) -> dict:
        """I sistemi da scegliere, con i nomi scelti dal proprietario: «macOS 27 Golden Gate (Anatema)» e, per HackMate, la
        versione che installa davvero su questo PC (hmlpiano.nome_hackmate: «macOS Sonoma 14», «macOS Tahoe 26»…);
        gli avvisi stanno in «info»."""
        import hmlpiano
        doc = self._doc()
        advice = doc.get("macos") or {}
        best = (advice.get("recommended") or {}).get("name") or ""
        verdict = (doc.get("stambha") or {}).get("verdict") or "unknown"
        p = self.piano()
        route = p.get("strada") or ""
        tahoe_ok = advice.get("status") in ("ok", "compromise") and bool(best)

        def esito(rid: str, ok: bool) -> str:
            return "consigliata" if rid == route else "possibile" if ok else "non_adatta"
        out = [
            {"id": "hackmate", "titolo": hmlpiano.nome_hackmate(best), "sottotitolo": L("con OpenCore, su una chiavetta",
                                                                             "with OpenCore, on a stick"),
             "esito": esito("hackmate", tahoe_ok),
             "perche": (p.get("strada_perche", "") if route == "hackmate" else
                        L(f"Per questo computer HackMate propone {hmlpiano.nome_hackmate(best)}.",
                          f"For this computer HackMate offers {hmlpiano.nome_hackmate(best)}.")
                        if tahoe_ok else L("Non c'è una versione adatta a questo hardware.",
                                           "There is no version that suits this hardware.")),
             "info": L("HackMate prepara una chiavetta OpenCore fatta su misura per questo computer e scarica macOS da "
                       "Apple. È la strada più collaudata.",
                       "HackMate prepares an OpenCore stick tailored to this computer and downloads macOS from Apple. It "
                       "is the best proven route.")},
            {"id": "anathema", "titolo": hmlpiano.MACOS27, "sottotitolo": L("su un disco di questo computer",
                                                                       "on a disk of this computer"),
             "esito": esito("anathema", route == "anathema" or self.hana.built()),
             "perche": p.get("strada_perche", "") if route == "anathema" else
             L(f"{hmlpiano.MACOS27} si installa su un SSD o un disco che scegli.",
               f"{hmlpiano.MACOS27} is installed on an SSD or disk you choose."),
             "info": L("Usa Anathema, un progetto di ricerca: macOS 27 per i Mac con processore Intel ricostruito per i PC. "
                       "Alcuni driver sono stati provati solo in un simulatore. Se non è pronto sulla chiavetta, si "
                       "costruisce sul disco in alcune ore.",
                       "It uses Anathema, a research project: macOS 27 for Intel Macs rebuilt for PCs. Some drivers were "
                       "tested only in a simulator. If it is not ready on the stick, it is built on the disk in a few "
                       "hours.")},
            {"id": "stambha", "titolo": "macOS 27", "sottotitolo": L("su una chiavetta, altro metodo di avvio",
                                                                      "on a stick, another start method"),
             "esito": "non_adatta" if verdict == "no" else "possibile",
             "perche": {"ok": L("Questo computer ha i requisiti.", "This computer meets the requirements."),
                        "experimental": L("Questa scheda grafica potrebbe non andare.", "This graphics card may not work."),
                        "no": L("Questo computer non ha i requisiti.", "This computer does not meet the requirements.")}.get(
                 verdict, L("Requisiti non verificati.", "Requirements not checked.")),
             "info": L("Usa Stambha: avvia il macOS 27 dei Mac con Apple Silicon traducendolo mentre gira. È nuovo, più "
                       "lento di un vero Mac e i suoi autori lo dichiarano sperimentale.",
                       "It uses Stambha: it starts the macOS 27 of Apple Silicon Macs translating it as it runs. It is new, "
                       "slower than a real Mac and its authors call it experimental.")},
            {"id": "soloefi", "titolo": L("Solo la cartella EFI", "Only the EFI folder"),
             "sottotitolo": L("ho già macOS su questo computer", "I already have macOS on this computer"),
             "esito": "possibile",
             "perche": L("Prepara o controlla la cartella EFI di OpenCore, senza installare né cancellare niente.",
                         "Prepares or checks the OpenCore EFI folder, installing and erasing nothing."),
             "info": L("Per chi ha già macOS qui: niente installazione, niente cancellato.",
                       "For people who already have macOS here: no installation, nothing erased.")}]
        return {"consigliata": route, "sistema": p.get("sistema", ""), "strade": out}

    def strada(self, body: dict) -> dict:
        route = str(body.get("strada") or "")
        if route not in ("hackmate", "stambha", "anathema", "soloefi"):
            raise Refused(400, L("Strada sconosciuta.", "Unknown route."), "strada")
        if route == "stambha" and (self._doc().get("stambha") or {}).get("verdict") == "no":
            self._need(body, L("Stambha qui non si avvierebbe. La sua chiavetta però non è legata a questo computer: ha senso "
                               "prepararla solo se la userai su un altro PC che ha i requisiti.",
                               "Stambha would not boot here. Its stick, however, is not tied to this computer: preparing it "
                               "makes sense only if you will use it on another PC that qualifies."),
                       key="anche_se_non_adatta")
        st = self._state()
        values = {"route_grafica": route}
        if route in hs.ROUTES:
            if st.get("route", "hackmate") != route:
                values["target"] = None           # la chiavetta adatta non è la stessa (HwScreen._set_route)
            values["route"] = route
        self._set_state(**values)
        hs.log(f"installatore: strada scelta {route}")
        return {"ok": True}

    # la chiavetta di HackMate o Stambha (UsbScreen)
    def _stick_usable(self, d: dict, route: str) -> tuple[bool, str]:
        if d["boot"] and self.hs.live_mode() != "ram":
            return False, L("è la chiavetta da cui sta funzionando HackMate-Live: non si può cancellare",
                            "it is the stick HackMate-Live is running from: it cannot be erased")
        if d["size"] < self.hs.min_usb_bytes(route):
            gb = 8 if route == "stambha" else 4
            return False, L(f"è troppo piccola: servono almeno {gb} GB", f"it is too small: at least {gb} GB are needed")
        return True, ""

    def chiavette(self, query: dict | None = None) -> dict:
        route = str((query or {}).get("strada") or self._state().get("route") or "hackmate")
        route = route if route in hs.ROUTES else "hackmate"
        ram = self.hs.live_mode() == "ram"
        out = []
        for d in self.hs.usb_disks():
            ok, why = self._stick_usable(d, route)
            item = {"name": d["name"], "dev": d["dev"], "model": d["model"], "size": d["size"], "boot": d["boot"],
                    "contenuto": self.hs.describe_contents(d), "ok": ok, "why": why, "avviso": ""}
            if ok and d["boot"]:
                item["avviso"] = L("Se la scegli, HackMate-Live verrà cancellato dalla chiavetta. Continuerà a funzionare "
                                   "fino allo spegnimento, perché è in memoria.",
                                   "If you choose it, HackMate-Live will be erased from the stick. It keeps working until "
                                   "you power off, because it is in memory.")
            out.append(item)
        out.sort(key=lambda d: (not d["ok"], d["boot"], d["name"]))
        return {"live": "ram" if ram else "chiavetta", "strada": route, "chiavette": out,
                "scelta": (self._state().get("target") or {}).get("dev", ""),
                "spiegazione": L("HackMate-Live sta funzionando dalla memoria: la chiavetta da cui hai avviato è libera.",
                                 "HackMate-Live is running from memory: the stick you booted from is free.") if ram else
                L("HackMate-Live sta funzionando dalla chiavetta di avvio: non toglierla, serve una seconda chiavetta.",
                  "HackMate-Live is running from the boot stick: do not unplug it, a second stick is needed.")}

    def chiavetta(self, body: dict) -> dict:
        st = self._state()
        route = st.get("route") if st.get("route") in hs.ROUTES else "hackmate"
        disks = self.hs.usb_disks()
        d = next((x for x in disks if x["dev"] == str(body.get("dev") or "")), None)
        if not d:
            raise Refused(404, L("Quella chiavetta non c'è più.", "That stick is gone."), "chiavetta_sparita")
        ok, why = self._stick_usable(d, route)
        if not ok:
            raise Refused(409, why, "chiavetta_non_adatta")
        tool = "Stambha" if route == "stambha" else "HackMate"
        others = [o["dev"] for o in disks if o["name"] != d["name"] and not o["boot"]]
        self._need(body, L(f"Tutto quello che c'è su {d['dev']} ({d['model']}) verrà cancellato quando, in {tool}, darai la "
                           "conferma finale.",
                           f"Everything on {d['dev']} ({d['model']}) will be erased when you give the final confirmation in "
                           f"{tool}."))
        target = f"/dev/{d['parts'][0]['name']}" if d["parts"] and route != "stambha" else d["dev"]
        detached = False
        boot = self.hs.boot_disk()
        if self.hs.live_mode() == "ram" and not d["boot"] and any(o["boot"] for o in disks) \
                and not getattr(self.hana, "prova", False):
            detached = self.hs.detach_disk(boot)
        self._set_state(target={"name": d["name"], "dev": d["dev"], "model": d["model"],
                                "size": self.hs.human_size(d["size"]), "bytes": d["size"], "listed": target,
                                "boot": d["boot"]}, boot_detached=detached, step=4)
        hs.log(f"installatore: chiavetta per {tool}: {d['dev']}")
        return {"ok": True, "altri_usb": others}

    # macOS 27 con Anathema: preparazione (AnathemaScreen)
    def anathema(self, query: dict | None = None) -> dict:
        h, q = self.hana, query or {}
        out = {"pronto": bool(h.built()), "chiavetta_completa": bool(h.on_stick()), "area_aperta": h._mounted(h.area_mnt()),
               "in_corso": bool(h.running()), "messaggio": self._area_msg,
               "requisiti": h.requirements(None if q.get("internet") == "1" else True)}
        if q.get("internet") != "1":
            out["requisiti"] = [r for r in out["requisiti"] if r.get("id") != "rete"]
        if q.get("tutto") == "1":
            out["aree"] = h.candidates()
            out["copie"] = h.personal_copies()
        return out

    def anathema_area(self, body: dict) -> dict:
        h = self.hana
        c = next((x for x in h.candidates() if x["dev"] == str(body.get("dev") or "")), None)
        if not c or not (c.get("ok") or c.get("has_area")):
            raise Refused(409, (c or {}).get("why") or L("Questa partizione non si può usare.",
                                                       "This partition cannot be used."), "area")
        self._need(body, L(f"Su {c['dev']} creo la cartella {h.AREA_DIR} con un file di lavoro da "
                           f"{self.hs.human_size(h.AREA_BYTES)} (occupa spazio solo man mano che serve). Non cancello e non "
                           "sposto nulla di ciò che c'è già.",
                           f"On {c['dev']} I create the {h.AREA_DIR} folder with a {self.hs.human_size(h.AREA_BYTES)} work "
                           "file (it takes space only as needed). I delete and move nothing that is already there."))

        def work() -> None:
            for fn, msg in ((lambda: h.open_area(c["dev"], c["fstype"]), L("Preparo l'area di lavoro…",
                                                                             "Preparing the work area…")),
                            (h.bootstrap, L("Scarico i pacchetti di Alpine…", "Downloading Alpine's packages…")),
                            (h.source, L("Scarico il codice di Anathema…", "Downloading Anathema's source…"))):
                self._area_msg = msg
                ok, why = fn()
                if not ok:
                    self._area_msg = why
                    return
            self._area_msg = ""
        threading.Thread(target=work, daemon=True).start()
        return {"ok": True}

    def anathema_costruisci(self, body: dict) -> dict:
        self._need(body, L("Per avviare scrivi AGREE: vuol dire che accetti le licenze Apple.",
                           "To start, type AGREE: it means you accept Apple's licenses."), key="licenze", value="AGREE")
        ok, why = self.hana.start("completa", licenses=True)
        return {"ok": True} if ok else {"ok": False, "errore": why, "codice": "non_partito"}

    def anathema_importa(self, body: dict) -> dict:
        h, key = self.hana, str(body.get("chiave") or "")
        if body.get("url"):
            url = str(body["url"])
            kind = str(body.get("tipo") or h.url_kind(url) or "")
            ok, why = h.start_import_url(url, kind, key)
        else:
            copy = next((c for c in h.personal_copies() if c.get("path") == body.get("percorso")
                         and c.get("dev") == body.get("dev", c.get("dev"))), None)
            if not copy:
                raise Refused(404, L("Quella copia non c'è più.", "That copy is gone."), "copia")
            ok, why = h.start_import(copy, key)
        hs.log(f"installatore: importazione della copia {'partita' if ok else 'non partita'}")      # mai la chiave
        return {"ok": True} if ok else {"ok": False, "errore": why, "codice": "non_partito"}

    # driver Intel, Metal, OpenGL e licenze (AnathemaScreen._ask_intel)
    LICENSES = ("I driver arrivano dai kit di sviluppo del kernel di macOS 26 e 27, dalle intestazioni dell'SDK e, per Metal, "
                "da macOS 26: li scarico da Apple.{gl} L'SDK di norma si può usare solo su computer Apple. Se hai letto le "
                "licenze e le accetti, scrivi AGREE.",
                "The drivers come from the macOS 26 and 27 Kernel Debug Kits, from the SDK headers and, for Metal, from "
                "macOS 26: I download them from Apple.{gl} The SDK may normally be used on Apple computers only. If you "
                "have read the licenses and accept them, type AGREE.")
    LICENSES_GL = (" Per l'OpenGL accelerato scarico in più, a pezzi, il programma di installazione di macOS 26 (Tahoe "
                   "26.7.3), con la sua licenza, e ne uso il driver OpenGL Intel.",
                   " For accelerated OpenGL I also download, in pieces, the macOS 26 installer (Tahoe 26.7.3), under its "
                   "license, and use its Intel OpenGL driver.")

    def _choices(self, plan: dict) -> dict:
        """Le scelte della guida (_driver_choices): id -> (rete, metal, audio, portatile)."""
        net, audio = plan.get("network") or "0", plan.get("audio", "")
        out = {}
        if plan.get("metal", "no") != "no":
            out["metal"] = (net, True, audio, None)
        out["schermo"] = (net, False, audio, None)
        if (plan.get("network") or plan.get("audio")) or plan.get("laptop"):
            out["solo"] = ("0", False, "", "0" if plan.get("laptop") else None)
        return out

    def _licenses_text(self, opengl: bool) -> str:
        return L(*self.LICENSES).format(gl=L(*self.LICENSES_GL) if opengl else "")

    def _driver_extra(self, plan: dict) -> dict:
        h = self.hana
        if not plan or plan.get("clash") or plan.get("without_intel"):
            return {}
        names = {"metal": L("Driver grafici Intel con Metal, la rete e l'audio",
                            "Intel graphics drivers with Metal, networking and sound"),
                 "schermo": L("Driver grafici Intel, la rete e l'audio, senza Metal",
                              "Intel graphics drivers, networking and sound, without Metal"),
                 "solo": L("Solo i driver grafici Intel, senza altro", "Only the Intel graphics drivers, nothing else")}
        scelte = []
        for key, (net, metal, audio, laptop) in self._choices(plan).items():
            ready = bool(h.intel_ready(plan, net, metal, audio, laptop))
            scelte.append({"id": key, "testo": names[key], "pronta": ready, "licenze": not ready,
                           "spazio": h.drivers_space(plan, net, metal, audio, laptop, False)})
        net, audio = plan.get("network") or "0", plan.get("audio", "")
        gl_room = h.opengl_space(plan, net, plan.get("metal", "no") != "no", audio) if plan.get("opengl") else ""
        notes = [L("Su questo modello sono stati provati solo in un simulatore, mai su un computer vero.",
                   "On this model they were tested only in a simulator, never on a real computer.") if plan.get("simulated")
                 else L("ATTENZIONE: su questo modello non sono mai stati provati, nemmeno nel simulatore.",
                        "WARNING: on this model they were never tested, not even in the simulator.")]
        if plan.get("needs_mb"):
            notes.append(h.intel_memory_text(plan))
        return {"scelte": scelte, "opengl_possibile": bool(plan.get("opengl")) and not gl_room, "opengl_spazio": gl_room,
                "note": notes, "licenze_testo": self._licenses_text(False),
                "licenze_testo_opengl": self._licenses_text(True), "hdmi_spente": plan.get("hdmi_native", "")}

    def driver_prepara(self, body: dict) -> dict:
        h = self.hana
        with self._lock:
            if h.running() or self._job.get("waiting"):
                raise Refused(409, L("Una costruzione è già in corso.", "A build is already running."), "in_corso")
            plan = dict(h.intel_plan() or {})
            if plan.get("needs_mb"):
                raise Refused(409, h.intel_memory_text(plan), "memoria_bios")
            if body.get("usa_impostazioni"):     # la scelta dagli interruttori (installazione automatica)
                sw = self.piano().get("installa") or {}
                want = sw.get("driver") or {}
                if not want.get("intel"):
                    raise Refused(409, L("I driver grafici sono spenti nelle impostazioni.",
                                         "The graphics drivers are off in the settings."), "scelta")
                choice = (((plan.get("network") or "0") if sw.get("rete") else "0"), bool(want.get("metal")),
                          plan.get("audio", "") if sw.get("audio") else "", _laptop(sw))
                body = dict(body, opengl=bool(want.get("opengl")))
            else:
                choice = self._choices(plan).get(str(body.get("scelta") or "")) if plan and not plan.get("clash") else None
            if not choice:
                raise Refused(409, L("Questa scelta di driver non c'è per questo computer.",
                                     "This driver choice does not exist for this computer."), "scelta")
            net, metal, audio, laptop = choice
            opengl = bool(body.get("opengl")) and bool(plan.get("opengl")) and not h.opengl_space(plan, net, metal, audio,
                                                                                                    laptop)
            ready = not opengl and h.intel_ready(plan, net, metal, audio, laptop)
            room = h.drivers_space(plan, net, metal, audio, laptop, opengl)
            licenses = False
            if not ready and not room:      # senza posto start_intel rifiuta e lo dice: prima delle licenze
                if body.get("licenze") != "AGREE":
                    return {"ok": False, "codice": "licenze", "errore": L("Serve AGREE per scaricare i driver da Apple.",
                                                                          "AGREE is needed to download the drivers from Apple."),
                            "domanda": self._licenses_text(opengl)}
                licenses = True
            ok, why = h.start_intel(plan, net, licenses=licenses, metal=metal, audio=audio, opengl=opengl, laptop=laptop)
            hs.log(f"installatore: driver Intel {body.get('scelta')} opengl={int(opengl)} licenze={int(licenses)}: "
                   f"{'partiti' if ok else why}")
            if ok:
                # i passi che la pagina mostra; con le licenze prima si scaricano i file di Apple (dentro «intel-driver»)
                steps = ([["intel-scarica", 6]] if licenses else []) + [["intel-driver", 3 if licenses else 2]] \
                    + ([["metal-pezzi", 2]] if metal else []) + ([["intel-opengl", 8]] if opengl else [])
                self._job = {}
                self._prep = {"steps": steps, "summary_lines": len(hs.read(str(self._summary_file())).splitlines())}
            return {"ok": True} if ok else {"ok": False, "errore": why, "codice": "non_partito"}

    def driver_togli(self, body: dict) -> dict:
        self._need(body, L("Tolgo i driver Intel dal caricatore: si rimette quello di base.",
                           "I remove the Intel drivers from the loader: the basic one goes back."))
        ok, msg = self.hana.remove_intel()
        return {"ok": True, "messaggio": msg} if ok else {"ok": False, "errore": msg, "codice": "togli"}

    # utente e password di macOS 27 (_ask_login)
    def accesso(self) -> dict:
        h = self.hana
        user = h.copy_login()[0] if h.built() else ""
        # il nome utente è quello della copia di macOS: lo script cambia solo la password (anathema/accesso-macos.py)
        return {"utente": user, "utente_modificabile": False, "password_proposta": h.LOGIN_BASE, "minimo": 8, "massimo": 64,
                "tastiera_italiana": h.macos_italian().get("HML_MACOS_TASTIERA") == "it",
                "avviso": L("Quella proposta è scritta in un progetto pubblico: la conoscono tutti. Se nel Mac metterai dati "
                            "veri cambiala, qui o dopo in Impostazioni di Sistema › Utenti e gruppi.",
                            "The suggested one is written in a public project: everybody knows it. If the Mac will hold "
                            "real data change it, here or later in System Settings › Users & Groups.")}

    def accesso_controlla(self, body: dict) -> dict:
        h = self.hana
        password = str(body.get("password") or "")
        wrong = h.login_error(password)
        italian = h.macos_italian().get("HML_MACOS_TASTIERA") == "it"
        moving = " ".join(h.login_moving_keys(password, italian).replace(" ", "")) if not wrong else ""
        warn = ""
        if moving:
            warn = L(f"Nella schermata di accesso questi segni possono stare su altri tasti: {moving} . Potresti non "
                     "riuscire a scriverli.",
                     f"At the login window these signs may be on other keys: {moving} . You may be unable to type them.")
        return {"ok": not wrong, "errore": wrong, "tasti_spostati": moving, "avviso": warn}

    # dopo l'installazione (PostScreen, _after_install_lines)
    def dopo(self) -> dict:
        st = self._state()
        route = st.get("route_grafica") or st.get("route") or ""
        out: dict = {"strada": route}
        h = self.hana
        if h._mounted(h.area_mnt()) and h.load_state().get("phase") == "scrivi":
            out["anathema"] = {"utente": self.utente(), "disco_intero": h.disk_whole(), "accanto": h.side_written(),
                               "driver": h.written_drivers()}
        if route == "hackmate":
            out["chiavetta"] = self.hs.verify_stick()
        elif route == "stambha":
            out["chiavetta"] = self.hs.verify_stambha_stick((st.get("target") or {}).get("name", ""))
        return out

    def processori_dischi(self) -> dict:
        return {"dischi": self.hana.cpu_disks(), "danneggiati": self.hana.cpu_damaged()}

    def processori(self, body: dict) -> dict:
        h = self.hana
        dev = str(body.get("dev") or "")
        if dev not in [d["dev"] for d in h.cpu_disks()]:
            raise Refused(404, L("Su quel disco non trovo macOS 27.", "macOS 27 is not on that disk."), "disco")
        value = str(body.get("valore") or "tutti")
        if value != "tutti" and not value.isdigit():
            raise Refused(400, L("Processori: «tutti» oppure un numero.", "Processors: \"tutti\" or a number."), "valore")
        acts = {"prova": lambda: h.cpu_try(dev, value), "mantieni": lambda: h.cpu_keep(dev, value),
                "annulla": lambda: h.cpu_cancel(dev), "indietro": lambda: h.cpu_back(dev)}
        act = acts.get(str(body.get("azione") or ""))
        if not act:
            raise Refused(400, L("Azione sconosciuta.", "Unknown action."), "azione")
        ok, msg = act()
        hs.log(f"installatore: processori {body.get('azione')} {dev}: {'ok' if ok else msg}")
        return {"ok": True, "messaggio": msg} if ok else {"ok": False, "errore": msg, "codice": "processori"}

    def pause_dischi(self) -> list:
        return self.hana.wait_disks()

    def pause(self, body: dict) -> dict:
        h = self.hana
        dev, want = str(body.get("dev") or ""), str(body.get("vuoi") or "")
        if want not in ("originale", "corretta"):
            raise Refused(400, L("Scelta sconosciuta.", "Unknown choice."), "vuoi")
        if dev not in [d["dev"] for d in h.wait_disks()]:
            raise Refused(404, L("Su quel disco non trovo macOS 27.", "macOS 27 is not on that disk."), "disco")
        self._need(body, L(f"Cambio la correzione delle pause dello schermo nel macOS 27 di {dev} ({want}).",
                           f"I change the screen pause fix in the macOS 27 on {dev} ({want})."))
        ok, msg = h.wait_set(dev, want)
        return {"ok": True, "messaggio": msg} if ok else {"ok": False, "errore": msg, "codice": "pause"}

    # «Aggiorna Anathema» in un macOS 27 già installato (hmlaggiorna): le domande sono le stesse della guida, e il lavoro va per conto
    # suo; la pagina chiede a che punto è
    def aggiorna_dischi(self) -> list:
        if self.hana.running():
            raise Refused(409, L("Una costruzione o un'installazione è in corso: aspetta che finisca.",
                                 "A build or an installation is running: wait until it is done."), "occupato")
        return [{k: d.get(k) for k in ("dev", "model", "size", "usb", "installato", "stato", "volume")} for d in self.aggiorna_mod.dischi()]

    def aggiorna_stato(self) -> dict:
        return self._aggiorna.stato()

    def aggiorna(self, body: dict) -> dict:
        m, dev, what = self.aggiorna_mod, str(body.get("dev") or ""), str(body.get("azione") or "")
        if what not in ("guarda", "prova", "subito", "tieni", "indietro", "volume", "volume-indietro", "volume-pulisci"):
            raise Refused(400, L("Azione sconosciuta.", "Unknown action."), "azione")
        busy = L("C'è già un aggiornamento in corso: aspetta che finisca.", "An update is already running: wait until it is done.")
        if self._aggiorna.stato()["corso"]:
            raise Refused(409, busy, "occupato")
        d = next((d for d in m.dischi() if d["dev"] == dev), None)
        if not d:
            raise Refused(404, L("Su quel disco non trovo macOS 27.", "macOS 27 is not on that disk."), "disco")
        if what != "guarda":
            self._need(body, L(f"Cambio il macOS 27 di {dev}.", f"I change the macOS 27 on {dev}."))

        def do(say) -> dict:
            if what == "guarda":
                text, choices = m.menu(d)
                return {"ok": True, "testo": text, "scelte": [{"k": k, "testo": name} for k, name in choices]}
            ok, text = m.fai(what, d, say)
            self.hs.log(f"installatore: aggiorna {what} {dev}: {'ok' if ok else 'no'}")
            return {"ok": ok, "testo": text, "scelte": []}
        if not self._aggiorna.avvia(do):
            raise Refused(409, busy, "occupato")
        return {"ok": True}

    # solo la cartella EFI (SoloEfiScreen): qui solo il controllo in sola lettura
    def soloefi(self, query: dict | None = None) -> list:
        se = self.soloefi_mod
        kind = str((query or {}).get("tipo") or "controlla")
        parts = se.check_targets() if kind == "controlla" else se.write_targets("efi")
        return [dict(p, descrizione=se.describe(p)) for p in parts]

    def soloefi_controlla(self, body: dict) -> dict:
        se = self.soloefi_mod
        part = str(body.get("part") or "")
        if part not in [p["part"] for p in se.check_targets()]:
            raise Refused(404, L("Quella partizione non c'è più.", "That partition is gone."), "part")
        return se.check_existing(part)

    # assistenza da remoto (AssistScreen, Guide.assist_tick)
    def assistenza(self) -> dict:
        a = self.assist_mod
        st = a.stato()
        out = {"attiva": bool(st), "fase": st.get("fase", ""), "codice": st.get("codice", ""), "chi": st.get("chi", ""),
               "errore": st.get("errore", ""), "indirizzo": a.indirizzo(), "messaggi": st.get("messaggi") or [],
               "fatti": st.get("fatti") or [], "domanda": None,
               "controllo_completo": bool((st.get("comandi") or {}).get("attivo"))}
        guest, req = st.get("ospite") or {}, st.get("richiesta") or {}
        if guest.get("rid"):
            name = guest.get("nome") or "?"
            out["domanda"] = {"rid": guest["rid"], "tipo": "accesso", "chi": name, "testo": L(
                f"Si presenta come «{name}» e conosce il tuo codice. Accetta solo se è la persona con cui stai parlando in "
                "questo momento.",
                f'They call themselves "{name}" and know your code. Accept only if it is the person you are talking to '
                "right now.")}
        elif req.get("rid"):
            step = req.get("passo", "")
            out["domanda"] = {"rid": req["rid"], "tipo": "passo", "passo": step, "testo": dict(a.passi()).get(step, "?"),
                              "solo_guida": step in ("comandi", "comando")}
        return out

    def assistenza_azione(self, body: dict) -> dict:
        a, act = self.assist_mod, str(body.get("azione") or "")
        if act == "indirizzo":
            if not a.imposta_indirizzo(str(body.get("indirizzo") or "")):
                return {"ok": False, "errore": L("L'indirizzo non è valido: serve https://...",
                                                 "The address is not valid: https://... is needed"), "codice": "indirizzo"}
            return {"ok": True}
        if act == "avvia":
            ok, msg = a.avvia()
            return {"ok": True} if ok else {"ok": False, "errore": msg, "codice": "avvia"}
        if act == "ferma":
            a.ferma()
            return {"ok": True}
        raise Refused(400, L("Azione sconosciuta.", "Unknown action."), "azione")

    def assistenza_rispondi(self, body: dict) -> dict:
        a = self.assist_mod
        st = a.stato()
        rid, yes = str(body.get("rid") or ""), body.get("si") is True
        guest, req = st.get("ospite") or {}, st.get("richiesta") or {}
        if rid and guest.get("rid") == rid:
            a.rispondi(tipo="accesso", ok=yes, rid=rid, impronta=a.impronta(rid, guest.get("cid", ""), guest.get("nome", "")))
            return {"ok": True, "vai": ""}
        if not rid or req.get("rid") != rid:
            raise Refused(409, L("La richiesta è scaduta o è stata ritirata.", "The request expired or was withdrawn."),
                          "scaduta")
        step = req.get("passo", "")
        mark = a.impronta(rid, step, req.get("testo", ""))
        if step in ("comandi", "comando"):          # il controllo completo si concede solo dalla guida testuale
            a.rispondi(tipo="passo", ok=False, rid=rid, impronta=mark, motivo=L(
                "Dalla pagina grafica non si concede il controllo completo", "Full control is not granted from the graphical page"))
            return {"ok": True, "vai": ""}
        if yes and step == "vai-pronti" and not self._state().get("target"):
            a.rispondi(tipo="passo", ok=False, rid=rid, impronta=mark,
                       motivo=L("Prima va scelta la chiavetta", "The stick must be chosen first"))
            return {"ok": True, "vai": ""}
        a.rispondi(tipo="passo", ok=yes, rid=rid, impronta=mark)
        if yes and step in ("hackmate", "stambha", "riavvia"):
            write_exit(self.hs, step)         # la guida avvia lo strumento (o riavvia) quando la finestra si chiude
            self.exit_now = True
        return {"ok": True, "vai": step if yes else ""}

    def assistenza_copia(self, body: dict) -> dict:
        """HackMate Assistenza su una chiavetta, per un macOS 27 già installato (guida: F9, assist_mac): lì la si trascina
        in Applicazioni. Sulla chiavetta non si cancella niente; i dischi con macOS non si toccano."""
        h = self.hana
        if not h.assist_available():
            raise Refused(409, L("In questa live non c'è HackMate Assistenza.", "This live has no HackMate Assistance."),
                          "assistenza")
        target = self._save_target(str(body.get("part") or ""))
        if getattr(h, "prova", False):
            hs.log(f"installatore prova: HackMate Assistenza NON copiata su {target['part']} (prova)")
            return {"ok": True, "messaggio": L("(prova: niente scritto)", "(test: nothing written)")}
        ok, msg = h.copy_assist(target["part"], target.get("fstype") or "vfat")
        hs.log(f"installatore: HackMate Assistenza su {target['part']}: {'copiata' if ok else 'non copiata'}")
        return {"ok": True, "messaggio": msg} if ok else {"ok": False, "errore": msg, "codice": "copia"}

    def esci_verso(self, body: dict) -> str:
        way = str(body.get("verso") or "guida")
        if way not in EXIT_WAYS:
            raise Refused(400, L("Destinazione sconosciuta.", "Unknown destination."), "verso")
        write_exit(self.hs, way)
        return way


def _laptop(values: dict) -> str | None:
    """L'interruttore «portatile» per start_intel: acceso (o assente) = come la guida, i driver da portatile ci sono sui
    portatili (None); spento = come la scelta «solo» della guida, senza ("0")."""
    return "0" if values.get("portatile") is False else None


def _probe_hardware() -> dict:
    """Il riepilogo di hwprobe, come la guida: quello già fatto se è nella lingua giusta, altrimenti di nuovo."""
    return hs.cached_hardware() or hs.probe_hardware()


def _mask(line: str, secret: list[str]) -> str:
    for s in secret:
        line = line.replace(s, "•••")
    return line


def _clean(value):
    """Le risposte in JSON: tuple come liste, niente oggetti strani."""
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


GET_ROUTES = {"/api/stato": "stato", "/api/hardware": "hardware", "/api/dischi": "dischi", "/api/driver": "driver",
              "/api/utente": "utente", "/api/avanzamento": "avanzamento",
              # tutto il sistema della chiavetta (F36)
              "/api/inizio": "inizio", "/api/piano": "piano", "/api/rete": "rete", "/api/wifi/reti": "wifi_reti",
              "/api/controlli": "controlli", "/api/rapporto/destinazioni": "rapporto_destinazioni",
              "/api/strade": "strade", "/api/chiavette": "chiavette", "/api/anathema": "anathema",
              "/api/accesso": "accesso", "/api/dopo": "dopo", "/api/processori/dischi": "processori_dischi",
              "/api/pause/dischi": "pause_dischi", "/api/soloefi": "soloefi",
              "/api/aggiorna/dischi": "aggiorna_dischi", "/api/aggiorna": "aggiorna_stato", "/api/assistenza": "assistenza",
              "/api/impostazioni": "impostazioni", "/api/pezzi": "pezzi", "/api/macos": "macos"}
POST_ROUTES = {"/api/installa": "installa", "/api/annulla": "annulla", "/api/riavvia": "riavvia", "/api/esci": None,
               "/api/lingua": "lingua", "/api/tastiera": "tastiera", "/api/modo": "modo",
               "/api/wifi/collega": "wifi_collega", "/api/controlli/rifai": "controlli_rifai",
               "/api/rapporto/salva": "rapporto_salva", "/api/strada": "strada", "/api/chiavetta": "chiavetta",
               "/api/anathema/area": "anathema_area", "/api/anathema/costruisci": "anathema_costruisci",
               "/api/anathema/importa": "anathema_importa", "/api/driver/prepara": "driver_prepara",
               "/api/driver/togli": "driver_togli", "/api/accesso/controlla": "accesso_controlla",
               "/api/processori": "processori", "/api/pause": "pause", "/api/aggiorna": "aggiorna", "/api/soloefi/controlla": "soloefi_controlla",
               "/api/assistenza": "assistenza_azione", "/api/assistenza/rispondi": "assistenza_rispondi",
               "/api/impostazioni": "impostazioni_cambia", "/api/assistenza/copia": "assistenza_copia",
               # terminale di root e disco di macOS (F36d)
               "/api/macos/apri": "macos_apri", "/api/macos/scrittura": "macos_scrittura", "/api/macos/chiudi": "macos_chiudi"}
# il terminale: fuori da API_LOCK (una lettura lunga aspetta fino a 20 secondi e non deve fermare le altre chiamate)
TERM_POST = {"/api/terminale/apri": "terminale_apri", "/api/terminale/scrivi": "terminale_scrivi",
             "/api/terminale/misura": "terminale_misura", "/api/terminale/chiudi": "terminale_chiudi"}
TERM_GET = {"/api/terminale/leggi": "terminale_leggi"}
QUERY_GETS = {"rete", "wifi_reti", "chiavette", "anathema", "soloefi"}     # leggono anche i parametri dell'indirizzo
# le letture nuove che montano partizioni in sola lettura, accendono il Wi-Fi, rifanno la rilevazione o mostrano il codice
# dell'assistenza: anche per loro serve il token (o il biscotto), come per le POST
TOKEN_GETS = {"/api/" + p for p in ("piano", "impostazioni", "pezzi", "rete", "wifi/reti", "controlli", "strade", "chiavette", "anathema", "dopo",
                                    "processori/dischi", "pause/dischi", "aggiorna/dischi", "aggiorna", "soloefi", "assistenza", "macos", "terminale/leggi")}
API_LOCK = threading.Lock()      # la lingua di ogni richiesta (?lingua=) vale per tutto il processo: una richiesta alla volta
COOKIE = "hml_token"


class Handler(BaseHTTPRequestHandler):
    server_version = "HackMate"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    # impostati da make_server
    service: Service
    token: str = ""
    web: Path = WEB
    on_exit = None

    def log_message(self, fmt: str, *args) -> None:   # niente su stderr: il registro è quello della guida, e solo l'essenziale
        pass

    # -- controlli -------------------------------------------------------------------------------
    def _origins(self) -> set[str]:
        port = self.server.server_address[1]
        return {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}

    def _host_ok(self) -> bool:
        port = self.server.server_address[1]
        return (self.headers.get("Host") or "") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def _post_refusal(self) -> str:
        """Perché questo POST non viene da noi; '' se va bene."""
        origin = self.headers.get("Origin")
        if origin is not None and origin not in self._origins():
            return "origine"
        referer = self.headers.get("Referer")
        if referer and f"{urlsplit(referer).scheme}://{urlsplit(referer).netloc}" not in self._origins():
            return "origine"
        if (self.headers.get("Sec-Fetch-Site") or "same-origin") not in ("same-origin", "none"):
            return "origine"
        if not self._token_ok():
            return "token"
        if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            return "tipo"
        return ""

    def _token_ok(self) -> bool:
        return (hmac.compare_digest((self.headers.get("X-HML-Token") or "").encode(), self.token.encode())
                or hmac.compare_digest(self._cookie().encode(), self.token.encode()))

    def _cookie(self) -> str:
        for part in (self.headers.get("Cookie") or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == COOKIE:
                return value
        return ""

    # -- risposte --------------------------------------------------------------------------------
    def _headers(self, status: int, ctype: str, length: int, cookie: bool = False) -> None:
        self.send_response(status)
        if cookie:
            # lo stesso token in un biscotto SameSite=Strict: una pagina di un altro sito non lo manda mai
            self.send_header("Set-Cookie", f"{COOKIE}={self.token}; Path=/; HttpOnly; SameSite=Strict")
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", CSP)
        self.end_headers()

    def _json(self, status: int, data) -> None:
        raw = json.dumps(_clean(data), ensure_ascii=False).encode()
        self._headers(status, "application/json; charset=utf-8", len(raw))
        if self.command != "HEAD":
            self.wfile.write(raw)

    def _error(self, status: int, message: str, code: str = "") -> None:
        self._json(status, {"ok": False, "errore": message, "codice": code})

    def _static(self, path: str) -> None:
        rel = path.lstrip("/") or "index.html"
        if rel.endswith("/"):
            rel += "index.html"
        parts = rel.split("/")
        if any(p in ("", ".", "..") or p.startswith(".") for p in parts):
            self._error(404, "non trovato", "non_trovato")
            return
        root = self.web.resolve()
        target = (root / rel).resolve()
        if root not in target.parents or not target.is_file():
            self._error(404, "non trovato", "non_trovato")
            return
        raw = target.read_bytes()
        ctype = TYPES.get(target.suffix.lower(), "application/octet-stream")
        html = target.suffix.lower() == ".html"
        if html:
            raw = _with_token(raw, self.token, get_lang())
        self._headers(200, ctype, len(raw), cookie=html)
        if self.command != "HEAD":
            self.wfile.write(raw)

    # -- metodi ----------------------------------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        if not self._host_ok():
            self._error(421, "host", "host")
            return
        path = urlsplit(self.path).path
        if path in TOKEN_GETS and (not self._token_ok()
                                   or (self.headers.get("Sec-Fetch-Site") or "same-origin") not in ("same-origin", "none")):
            self._error(403, L("Richiesta rifiutata.", "Request refused."), "token")
            return
        if path in TERM_GET:
            if not self._origin_ok():
                self._error(403, L("Richiesta rifiutata.", "Request refused."), "origine")
                return
            self._term_call(TERM_GET[path], {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}, "GET")
        elif path in GET_ROUTES:
            self._call(GET_ROUTES[path], None, method="GET")
        elif path.startswith("/api/"):
            self._error(404, "non trovato", "non_trovato")
        else:
            self._static(path)

    do_HEAD = do_GET

    def do_POST(self) -> None:  # noqa: N802
        if not self._host_ok():
            self._error(421, "host", "host")
            return
        why = self._post_refusal()
        if why:
            hs.log(f"installatore: richiesta rifiutata ({why}) {urlsplit(self.path).path}")
            self._error(403, L("Richiesta rifiutata.", "Request refused."), why)
            return
        path = urlsplit(self.path).path
        if path not in POST_ROUTES and path not in TERM_POST:
            self._error(404, "non trovato", "non_trovato")
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if not 0 <= length <= MAX_BODY:
            self._error(413, L("Richiesta troppo grande.", "Request too large."), "misura")
            return
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, UnicodeDecodeError):
            self._error(400, "JSON", "json")
            return
        if not isinstance(body, dict):
            self._error(400, "JSON", "json")
            return
        if path in TERM_POST:
            self._term_call(TERM_POST[path], body, "POST")
            return
        if path == "/api/esci":
            if body:            # con «verso»: dove andare dopo (API.md, POST /api/esci); senza, si torna alla guida
                self._call("esci_verso", body, method="POST")
                if not self.service.exit_now:
                    return
            self.service.exit_now = False
            self._json(200, {"ok": True})
            if self.on_exit:
                threading.Thread(target=self.on_exit, daemon=True).start()
            return
        self._call(POST_ROUTES[path], body, method="POST")
        if self.service.exit_now and self.on_exit:      # per esempio un passo dell'assistenza che apre HackMate
            self.service.exit_now = False
            threading.Timer(0.5, self.on_exit).start()

    def do_OPTIONS(self) -> None:  # noqa: N802 - nessuna richiesta preliminare CORS: le altre origini restano fuori
        self._error(405, "metodo", "metodo")

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS

    def _origin_ok(self) -> bool:
        origin = self.headers.get("Origin")
        return origin is None or origin in self._origins()

    def _term_call(self, name: str, body: dict, method: str) -> None:
        """Le chiamate del terminale: come _call, ma senza API_LOCK e senza cambiare la lingua del processo."""
        try:
            data = getattr(self.service, name)(body)
        except Refused as exc:
            self._error(exc.status, exc.message, exc.code)
            return
        except Exception as exc:  # noqa: BLE001
            hs.log(f"installatore: {name}: {type(exc).__name__}: {exc}")
            self._error(500, L("Errore interno: i dettagli sono nel registro della guida.",
                               "Internal error: the details are in the guide's log."), "interno")
            return
        self._json(200, data)

    def _call(self, name: str, body: dict | None, method: str = "GET") -> None:
        qs = parse_qs(urlsplit(self.path).query)
        lang = qs.get("lingua", [""])[0]
        try:
            with API_LOCK:
                saved = hmli18n._current
                if lang in ("it", "en"):
                    hmli18n._current = lang      # solo in questo processo: il file della lingua della guida non cambia
                try:
                    fn = getattr(self.service, name)
                    if body is not None:
                        data = fn(body)
                    elif name in QUERY_GETS:
                        data = fn({k: v[0] for k, v in qs.items()})
                    else:
                        data = fn()
                finally:
                    if name != "lingua":         # POST /api/lingua: la lingua nuova resta (set_lang)
                        hmli18n._current = saved
        except Refused as exc:
            self.service.exit_now = False
            if method == "POST":
                # la pagina mostra «errore» delle POST con ok falso (API.md): il motivo arriva sempre alla persona
                self._json(200, {"ok": False, "errore": exc.message, "codice": exc.code})
            else:
                self._error(exc.status, exc.message, exc.code)
            return
        except Exception as exc:  # noqa: BLE001 - la pagina riceve un errore semplice, il dettaglio va nel registro
            hs.log(f"installatore: {name}: {type(exc).__name__}: {exc}")
            self._error(500, L("Errore interno: i dettagli sono nel registro della guida.",
                               "Internal error: the details are in the guide's log."), "interno")
            return
        if name == "esci_verso":
            self.service.exit_now = True
            return
        self._json(200, data)


def _with_token(raw: bytes, token: str, lang: str) -> bytes:
    """Il token (e la lingua) dentro la pagina: un <meta> prima di </head>, oppure al posto di {{HML_TOKEN}}."""
    if b"{{HML_TOKEN}}" in raw:
        return raw.replace(b"{{HML_TOKEN}}", token.encode()).replace(b"{{HML_LANG}}", lang.encode())
    meta = f'<meta name="hml-token" content="{token}"><meta name="hml-lang" content="{lang}">'.encode()
    m = re.search(rb"</head>", raw, re.I)
    return raw[:m.start()] + meta + raw[m.start():] if m else meta + raw


def make_server(port: int = 0, web: Path | None = None, service: Service | None = None, token: str | None = None,
                on_exit=None) -> ThreadingHTTPServer:
    attrs = {"service": service or Service(), "token": token or secrets.token_urlsafe(32), "web": web or WEB,
             "on_exit": staticmethod(on_exit) if on_exit else None}
    handler = type("InstallatoreHandler", (Handler,), attrs)
    srv = ThreadingHTTPServer((HOST, port), handler)
    srv.daemon_threads = True
    srv.token = attrs["token"]  # type: ignore[attr-defined]
    return srv


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Installatore grafico di macOS 27: servizio locale")
    ap.add_argument("--porta", type=int, default=0)
    ap.add_argument("--web", default=str(WEB))
    ap.add_argument("--info", default="")
    ap.add_argument("--prova", action="store_true", help="modalità di prova: macOS «pronto», scritture finte")
    a = ap.parse_args(argv)
    service = Service()
    if a.prova or os.environ.get("HML_INSTALLATORE_PROVA") == "1":
        import installatore_prova
        service = Service(installatore_prova.ProvaHana(pc=os.environ.get("HML_INSTALLATORE_PROVA_PC", "")))
        service._disco = hmlmacosdisco.Disco(prova=True)       # il disco di macOS si apre, ma resta in sola lettura
        hs.log("installatore: MODALITÀ DI PROVA, nessuna scrittura sui dischi")
    srv = make_server(a.porta, Path(a.web), service, on_exit=lambda: srv.shutdown())
    port = srv.server_address[1]
    hs.log(f"installatore: servizio pronto su {HOST}:{port}")
    if a.info:
        info = Path(a.info)
        info.parent.mkdir(parents=True, exist_ok=True)
        tmp = info.with_name(info.name + ".nuovo")
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump({"porta": port, "url": f"http://{HOST}:{port}/", "pid": os.getpid(), "avvio": time.time()}, f)
        os.replace(tmp, info)
    def fine(*_a):          # la finestra chiude il servizio con SIGTERM: anche così terminali e disco di macOS si chiudono
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, fine)
    signal.signal(signal.SIGHUP, fine)
    # i segnali ignorati passano ai programmi avviati: la shell del terminale deve ricevere Ctrl+C (SIGINT) e Ctrl+\
    signal.signal(signal.SIGINT, signal.default_int_handler)
    signal.signal(signal.SIGQUIT, signal.SIG_DFL)
    try:
        srv.serve_forever(poll_interval=0.5)
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        service.chiudi_tutto()
        srv.server_close()
        hs.log("installatore: servizio chiuso")
    return 0


if __name__ == "__main__":
    sys.exit(main())
