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
- password e chiavi del Wi-Fi non finiscono mai nel registro (lo stesso della guida, /var/log/hml-guide.log).

Avvio: python3 installatore_web.py [--porta N] [--web CARTELLA] [--info FILE]
--info scrive {"porta", "url"} (permessi 0600) quando il server è pronto: lo legge chi apre la finestra.
"""

from __future__ import annotations

import argparse
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmlanathema as hana  # noqa: E402
import hmlsys as hs  # noqa: E402
import hmli18n  # noqa: E402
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
                 "tipo": ("Tipo", "Type"), "rete": ("Rete cablata", "Wired network"), "wifi": ("Wi-Fi", "Wi-Fi")}


class Service:
    """Le risposte del contratto (tools/installatore-grafico/API.md). Tutto passa da hana: nei test se ne mette uno finto."""

    def __init__(self, api=None, hardware=None):
        self.hana = api or hana
        self._probe = hardware or _probe_hardware
        self._lock = threading.Lock()          # una scrittura o un annullamento alla volta
        self._stick_tried = False
        self._hw: dict[str, dict] = {}
        self._job: dict = {}                   # l'installazione chiesta da questa pagina: passi previsti, riepilogo
        self._stopped = False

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
        if self._job.get("summary_lines") is not None:
            # solo i passi di questa installazione: il riepilogo della costruzione e delle scritture di prima resta lì
            new = self._new_steps()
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
        prog["disco_intero"] = h.disk_whole()
        return prog

    def _summary_file(self) -> Path:
        return self.hana.work_dir() / "logs" / "riepilogo.txt"

    def _new_steps(self) -> set[str]:
        lines = hs.read(str(self._summary_file())).splitlines()
        start = self._job.get("summary_lines") or 0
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
            # i driver (guide _ask_write e _ask_intel): mai quelli di un altro computer
            plan, on = h.intel_plan() or {}, h.intel_state()
            want = body.get("driver") or {}
            want = {k: bool(want.get(k)) for k in ("intel", "metal", "opengl")} if isinstance(want, dict) else {}
            intel_job = None
            if want.get("intel") and plan and not plan.get("clash"):
                net, audio = plan.get("network") or "0", plan.get("audio", "")
                metal = want.get("metal") and plan.get("metal", "no") not in ("no", "never")
                have = on and not h.loader_for_other_pc(plan, on) and (not metal or on.get("metal") == "1") \
                    and (not want.get("opengl") or on.get("opengl") == "1")
                if not have:
                    if want.get("opengl") or not h.intel_ready(plan, net, metal, audio):
                        raise Refused(409, L("Questi driver non sono pronti sulla chiavetta: vanno scaricati da Apple "
                                             "accettando le licenze, dalla guida testuale (macOS 27 con Anathema › Driver "
                                             "Intel). Oppure installa senza.",
                                             "These drivers are not ready on the stick: they must be downloaded from Apple "
                                             "accepting the licenses, from the text guide (macOS 27 with Anathema › Intel "
                                             "drivers). Or install without them."), "driver_non_pronti")
                    no_room = h.drivers_space(plan, net, metal, audio)
                    if no_room:
                        raise Refused(409, no_room, "driver_spazio")
                    intel_job = (plan, net, metal, audio)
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
                why = h.wifi_error(ssid, key)
                if why:
                    raise Refused(400, why, "wifi")
                extra.update(HML_WIFI_SSID=ssid, HML_WIFI_CHIAVE=key)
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
            steps = planned_steps(mode, {"intel": bool(intel_job), "metal": bool(intel_job and intel_job[2]),
                                         "opengl": False}, "HML_WIFI_SSID" in extra, bool(assist))
            self._job = {"steps": steps, "summary_lines": len(hs.read(str(self._summary_file())).splitlines()),
                         "wifi_key": extra.get("HML_WIFI_CHIAVE", "")}
            self._stopped = False
            hs.log(f"installatore: scrivo {d['dev']} ({d.get('model', '')}, {d.get('size', 0)} byte), posto={mode}, "
                   f"driver={'si' if intel_job else 'no'}, processori={cpus}, assistenza={'si' if assist else 'no'}, "
                   f"wifi={'si' if 'HML_WIFI_SSID' in extra else 'no'}")
            if intel_job:
                ok, why = h.start_intel(intel_job[0], intel_job[1], licenses=False, metal=intel_job[2], audio=intel_job[3])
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
              "/api/utente": "utente", "/api/avanzamento": "avanzamento"}
POST_ROUTES = {"/api/installa": "installa", "/api/annulla": "annulla", "/api/riavvia": "riavvia", "/api/esci": None}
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
        if not (hmac.compare_digest((self.headers.get("X-HML-Token") or "").encode(), self.token.encode())
                or hmac.compare_digest(self._cookie().encode(), self.token.encode())):
            return "token"
        if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            return "tipo"
        return ""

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
        if path in GET_ROUTES:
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
        if path not in POST_ROUTES:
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
        if path == "/api/esci":
            self._json(200, {"ok": True})
            if self.on_exit:
                threading.Thread(target=self.on_exit, daemon=True).start()
            return
        self._call(POST_ROUTES[path], body, method="POST")

    def do_OPTIONS(self) -> None:  # noqa: N802 - nessuna richiesta preliminare CORS: le altre origini restano fuori
        self._error(405, "metodo", "metodo")

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS

    def _call(self, name: str, body: dict | None, method: str = "GET") -> None:
        lang = parse_qs(urlsplit(self.path).query).get("lingua", [""])[0]
        try:
            with API_LOCK:
                saved = hmli18n._current
                if lang in ("it", "en"):
                    hmli18n._current = lang      # solo in questo processo: il file della lingua della guida non cambia
                try:
                    fn = getattr(self.service, name)
                    data = fn() if body is None else fn(body)
                finally:
                    hmli18n._current = saved
        except Refused as exc:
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
        service = Service(installatore_prova.ProvaHana())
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
    try:
        srv.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        hs.log("installatore: servizio chiuso")
    return 0


if __name__ == "__main__":
    sys.exit(main())
