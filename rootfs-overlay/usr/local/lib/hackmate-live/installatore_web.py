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
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmlanathema as hana  # noqa: E402
import hmlsys as hs  # noqa: E402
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


class Service:
    """Le risposte del contratto (tools/installatore-grafico/API.md). Tutto passa da hana: nei test se ne mette uno finto."""

    def __init__(self, api=None):
        self.hana = api or hana
        self._lock = threading.Lock()          # una scrittura o un annullamento alla volta
        self._stick_tried = False
        self._hardware: dict | None = None

    # -- letture --------------------------------------------------------------------------------
    def _open_stick(self) -> str:
        """Come la guida (refresh_state): la «chiavetta completa» si apre da sola la prima volta."""
        h = self.hana
        if self._stick_tried or h._mounted(h.area_mnt()):
            return ""
        self._stick_tried = True
        if h.stick_copy_part():
            ok, why = h.open_stick_copy()
            if not ok:
                hs.log(f"installatore: chiavetta completa non aperta: {why}")
                return why
        return ""

    def stato(self) -> dict:
        h = self.hana
        with self._lock:
            note = self._open_stick()
        opened = h._mounted(h.area_mnt())
        running = h.running()
        phase = h.load_state().get("phase", "")
        prog = h.progress() if opened else {}
        built = opened and h.built()
        written = bool(built and phase == "scrivi" and prog.get("finished") and prog.get("failed") not in WRITE_FAILED)
        return {"lingua": get_lang(), "versione": h.live_version(), "prova": bool(getattr(h, "prova", False)), "area_aperta": opened,
                "chiavetta_completa": bool(opened and h.on_stick()), "pronto": bool(built and not running),
                "costruito": bool(built), "in_corso": running, "fase": phase, "scritto": written,
                "messaggio": note or ("" if built or running else L(
                    "macOS 27 non è ancora pronto su questa chiavetta né in un'area di lavoro: si prepara dalla guida "
                    "testuale (macOS 27 con Anathema).",
                    "macOS 27 is not ready yet on this stick or in a work area: it is prepared from the text guide "
                    "(macOS 27 with Anathema)."))}

    def hardware(self) -> dict:
        h = self.hana
        if self._hardware is None:           # la prova di Internet e la lettura dei processori costano: una volta sola
            self._hardware = {"requisiti": h.requirements(), "processori": h.cpu_advice(),
                              "memoria_mb": h.memory_mb()}
        return self._hardware

    def dischi(self) -> dict:
        h = self.hana
        out = []
        for d in h.install_targets():
            item = dict(d, interno=not d.get("usb"))
            # l'identità del disco come lo si mostra: torna indietro con «installa» e lo script la ricontrolla
            item["identita"] = h.disk_identity(d) if d.get("ok") else {}
            out.append(item)
        return {"dischi": out, "minimo": h.TARGET_BYTES, "nota": missing_disk()}

    def driver(self) -> dict:
        h = self.hana
        if not h.built():
            return {"piano": {}, "nel_caricatore": {}, "pronti": False, "altro_pc": False, "wifi_richiesto": False,
                    "mancano": [], "spazio": "", "rifiutati": ""}
        plan = h.intel_plan()
        on = h.intel_state()
        net, audio = (plan or {}).get("network") or "0", (plan or {}).get("audio", "")
        return {"piano": plan, "nel_caricatore": on, "pronti": h.intel_ready(plan, net, False, audio),
                "altro_pc": h.loader_for_other_pc(plan, on), "wifi_richiesto": on.get("rete") in h.WIFI_NETWORKS,
                "mancano": self._missing(plan, on), "memoria": h.intel_memory_text(plan) if plan.get("needs_mb") else "",
                "spazio": h.drivers_space(plan, net, False, audio) if plan and not plan.get("clash") else "",
                "rifiutati": h.intel_refused()}

    @staticmethod
    def _missing(plan: dict, on: dict) -> list[str]:
        """Che cosa mancherà nel macOS installato con il caricatore di adesso (come guide.py _missing)."""
        if not plan and not on:
            return []
        return [t for t, there in (("metal", on.get("metal") == "1"), ("rete", on.get("rete", "0") not in ("", "0")),
                                   ("audio", bool(on.get("audio")))) if not there]

    def utente(self) -> dict:
        h = self.hana
        it = h.macos_italian()
        out = {"proposta": h.LOGIN_BASE, "tastiera_italiana": it.get("HML_MACOS_TASTIERA") == "it",
               "lingua_macos": it.get("HML_MACOS_LINGUA"), "min": 8, "max": 64,
               "assistenza_disponibile": h.assist_available(), "processori": h.cpu_advice(),
               "utente": "", "password": "", "quale": ""}
        st = h.load_state()
        prog = h.progress() if h._mounted(h.area_mnt()) else {}
        if st.get("phase") == "scrivi" and prog.get("finished") and not h.running():
            user, password, kind = h.disk_login()     # come la guida alla fine: utente e password di quel disco
            out.update(utente=user, password=password, quale=kind,
                       password_copia=h.copy_login()[1] if kind == "incerta" else "")
        return out

    def controlla_password(self, body: dict) -> dict:
        h = self.hana
        password = str(body.get("password") or "")
        italian = h.macos_italian().get("HML_MACOS_TASTIERA") == "it"
        return {"errore": h.login_error(password), "tasti_spostati": h.login_moving_keys(password, italian)}

    def avanzamento(self) -> dict:
        h = self.hana
        if not h._mounted(h.area_mnt()):
            return {"done": [], "current": "", "failed": "", "tail": [], "finished": False, "running": h.running(),
                    "disco_intero": {"state": "", "free": 0}}
        prog = dict(h.progress())
        prog["done"] = [list(x) for x in prog.get("done") or []]
        secret = [x for x in h.macos_login() if x]
        # le righe del registro passano come nella guida, ma senza utente e password
        prog["tail"] = [_mask(line, secret) for line in prog.get("tail") or []]
        prog["disco_intero"] = h.disk_whole()
        prog["fase"] = h.load_state().get("phase", "")
        return prog

    # -- azioni --------------------------------------------------------------------------------
    def installa(self, body: dict) -> dict:
        """Le stesse domande della guida (_ask_write, _ask_wifi_then_disk, _ask_assist, _ask_start, _ask_login,
        _ask_disk), ricevute tutte insieme dalla pagina: se ne manca una o non torna, non si scrive niente."""
        h = self.hana
        with self._lock:
            if h.running():
                raise Refused(409, L("Una costruzione è già in corso.", "A build is already running."), "in_corso")
            if not h.built():
                raise Refused(409, L("macOS 27 non è pronto: prima va preparato dalla guida testuale.",
                                     "macOS 27 is not ready: prepare it from the text guide first."), "non_pronto")
            dev = str(body.get("dev") or "")
            disks = h.install_targets()
            d = next((x for x in disks if x.get("dev") == dev), None)
            if d is None:
                raise Refused(404, L(f"{dev or 'Il disco'} non c'è più: aggiorna l'elenco.",
                                     f"{dev or 'The disk'} is gone: refresh the list."), "disco_sparito")
            if not d.get("ok"):
                raise Refused(409, d.get("why") or L("Questo disco non si può usare.", "This disk cannot be used."),
                              "disco_non_adatto")
            # 1. il caricatore: mai di un altro computer, e senza i driver solo se lo si è detto (guide _ask_write)
            plan, on = h.intel_plan(), h.intel_state()
            if h.loader_for_other_pc(plan, on):
                raise Refused(409, L("Il caricatore ha i driver di un altro computer: toglili o rifalli per questo prima "
                                     "di installare.",
                                     "The loader has another computer's drivers: remove them or redo them for this one "
                                     "before installing."), "driver_altro_pc")
            if not on and plan and not plan.get("clash") and not body.get("senza_driver"):
                raise Refused(409, L("Nel caricatore non ci sono i driver di questo computer: conferma che vuoi "
                                     "installare senza.",
                                     "The loader does not have this computer's drivers: confirm you want to install "
                                     "without them."), "conferma_senza_driver")
            # 2. il Wi-Fi, se nel caricatore c'è (guide _ask_wifi_then_disk)
            extra: dict[str, str] = {}
            wifi = body.get("wifi")
            if on.get("rete") in h.WIFI_NETWORKS and wifi:
                ssid, key = str(wifi.get("ssid") or ""), str(wifi.get("chiave") or "")
                why = h.wifi_error(ssid, key)
                if why:
                    raise Refused(400, why, "wifi")
                extra.update(HML_WIFI_SSID=ssid, HML_WIFI_CHIAVE=key)
            # 3. l'assistenza a distanza (guide _ask_assist)
            if body.get("assistenza") and h.assist_available():
                extra["HML_NEL_DISCO"] = h.ASSIST
            # 4. i processori (guide _ask_start)
            cpus = str(body.get("processori") or h.cpu_default())
            if cpus != "tutti" and not cpus.isdigit():
                raise Refused(400, L("Processori: «tutti» oppure un numero.", "Processors: \"tutti\" or a number."),
                              "processori")
            extra["HML_CPUS"] = cpus
            # 5. la password per entrare in macOS (guide _ask_login)
            password = str(body.get("password") or "")
            why = h.login_error(password)
            if why:
                raise Refused(400, why, "password")
            # 6. il disco (guide _ask_disk): interno con un sì in più, partizioni aperte con un sì, nome scritto a mano
            if not d.get("usb") and body.get("conferma_interno") is not True:
                raise Refused(409, L(f"{d['dev']} è un disco DENTRO il computer: conferma che va cancellato tutto.",
                                     f"{d['dev']} is a disk INSIDE the computer: confirm everything is to be erased."),
                              "conferma_interno")
            if str(body.get("nome") or "") != d["name"]:
                raise Refused(409, L(f"Per confermare scrivi il nome del disco: {d['name']}",
                                     f"To confirm, type the disk's name: {d['name']}"), "conferma_nome")
            shown = body.get("identita") or {}
            identity = h.disk_identity(d)
            if not isinstance(shown, dict) or {k: str(v) for k, v in shown.items()} != identity:
                raise Refused(409, L(f"Dietro {d['dev']} adesso c'è un altro disco (o è cambiato): aggiorna l'elenco e "
                                     "scegli di nuovo.",
                                     f"There is another disk behind {d['dev']} now (or it changed): refresh the list and "
                                     "choose again."), "disco_cambiato")
            if d.get("open"):
                if body.get("chiudi_partizioni") is not True:
                    raise Refused(409, L(f"Su {d['dev']} ci sono partizioni aperte ({', '.join(d['open'])}): conferma che "
                                         "le chiudo.",
                                         f"{d['dev']} has open partitions ({', '.join(d['open'])}): confirm I close them."),
                                  "conferma_chiusura")
                ok, why = h.release_disk(d)
                if not ok:
                    raise Refused(409, why, "partizioni_aperte")
            if on and plan.get("needs_mb"):      # come la guida: la memoria riservata va detta anche con i driver
                hs.log("installatore: memoria riservata dal BIOS sotto il necessario, si installa lo stesso")
            # identità: quella mostrata alla persona (uguale a quella di adesso, appena controllata)
            extra.update(identity)
            hs.log(f"installatore: scrivo {d['dev']} ({d.get('model', '')}, {d.get('size', 0)} byte), processori={cpus}, "
                   f"assistenza={'si' if 'HML_NEL_DISCO' in extra else 'no'}, wifi={'si' if 'HML_WIFI_SSID' in extra else 'no'}")
            ok, why = h.start("scrivi", d["dev"], password=password, extra=extra)
            if not ok:
                raise Refused(409, why, "non_partito")
            return {"ok": True, "dev": d["dev"]}

    def annulla(self, body: dict) -> dict:
        if body.get("conferma") is not True:
            raise Refused(409, L("Conferma che vuoi fermare.", "Confirm you want to stop."), "conferma")
        with self._lock:
            if not self.hana.running():
                return {"ok": True, "fermato": False}
            hs.log("installatore: fermato dalla persona")
            self.hana.stop()
            return {"ok": True, "fermato": True}

    def aggiungi_driver(self, body: dict) -> dict:
        """Solo i driver già pronti sulla chiavetta completa (niente da Apple, niente licenze): «aggiungi» o «togli».
        Le altre scelte (Metal, OpenGL, driver da scaricare) restano nella guida testuale."""
        h = self.hana
        with self._lock:
            if h.running():
                raise Refused(409, L("Una costruzione è già in corso.", "A build is already running."), "in_corso")
            if body.get("azione") == "togli":
                ok, why = h.remove_intel()
                if not ok:
                    raise Refused(409, why, "non_tolti")
                return {"ok": True}
            if body.get("azione") != "aggiungi":
                raise Refused(400, L("Azione sconosciuta.", "Unknown action."), "azione")
            plan = h.intel_plan()
            net, audio = (plan or {}).get("network") or "0", (plan or {}).get("audio", "")
            if not h.intel_ready(plan, net, False, audio):
                raise Refused(409, L("I driver di questo computer non sono pronti sulla chiavetta: si aggiungono dalla guida "
                                     "testuale.",
                                     "This computer's drivers are not ready on the stick: add them from the text guide."),
                              "driver_non_pronti")
            ok, why = h.start_intel(plan, net, licenses=False, metal=False, audio=audio)
            if not ok:
                raise Refused(409, why, "non_partito")
            return {"ok": True}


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
POST_ROUTES = {"/api/installa": "installa", "/api/annulla": "annulla", "/api/utente": "controlla_password",
               "/api/driver": "aggiungi_driver", "/api/esci": None}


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
        if not hmac.compare_digest((self.headers.get("X-HML-Token") or "").encode(), self.token.encode()):
            return "token"
        if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            return "tipo"
        return ""

    # -- risposte --------------------------------------------------------------------------------
    def _headers(self, status: int, ctype: str, length: int) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", CSP)
        self.end_headers()

    def _json(self, status: int, data: dict) -> None:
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
        if target.suffix.lower() == ".html":
            raw = _with_token(raw, self.token, get_lang())
        self._headers(200, ctype, len(raw))
        if self.command != "HEAD":
            self.wfile.write(raw)

    # -- metodi ----------------------------------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        if not self._host_ok():
            self._error(421, "host", "host")
            return
        path = urlsplit(self.path).path
        if path in GET_ROUTES:
            self._call(GET_ROUTES[path], None)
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
        self._call(POST_ROUTES[path], body)

    def do_OPTIONS(self) -> None:  # noqa: N802 - nessuna richiesta preliminare CORS: le altre origini restano fuori
        self._error(405, "metodo", "metodo")

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS

    def _call(self, name: str, body: dict | None) -> None:
        try:
            fn = getattr(self.service, name)
            data = fn() if body is None else fn(body)
        except Refused as exc:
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
