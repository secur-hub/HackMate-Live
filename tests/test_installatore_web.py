"""Servizio dell'installatore grafico (installatore_web.py): risposte del contratto, token, origini, conferme.

Il servizio gira davvero (su 127.0.0.1, porta scelta dal sistema) ma con un «hana» finto: niente dischi veri, niente
mount, e «start» registra soltanto la chiamata. Si controlla che senza tutte le conferme della guida non si scriva niente.
"""

from __future__ import annotations

import http.client
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))
import installatore_web as iw  # noqa: E402

GB = 10**9
TOKEN = "token-di-prova-1234567890"


def disk(name, size, usb=True, ok=True, why="", opened=(), model=None):
    return {"dev": f"/dev/{name}", "name": name, "model": model or f"Disco {name}", "size": size, "usb": usb,
            "kind": "usb" if usb else "nvme", "contents": [], "windows": False, "macos": False, "empty": True,
            "boots": [], "unknown": False, "open": list(opened), "ok": ok, "why": why}


class FakeHana:
    """Le funzioni di hmlanathema che il servizio usa, con valori decisi dal test."""
    TARGET_BYTES = 36_507_222_016
    LOGIN_BASE = "Hackmate2026!"
    WIFI_NETWORKS = ("wifi", "anawifi")
    ASSIST = "assistenza"

    def __init__(self):
        self.calls = []
        self.disks = [disk("sdb", 64 * GB), disk("nvme0n1", 500 * GB, usb=False),
                      disk("sdc", 128 * GB, opened=["/media/dati"]),
                      disk("sda", 32 * GB, ok=False, why="è la chiavetta di HackMate-Live")]
        self.is_built = True
        self.is_running = False
        self.plan = {}
        self.on = {}
        self.identity_model = {}
        self.release_ok = True
        self.tmp = tempfile.mkdtemp(prefix="hml-iw-area-")

    # stato
    def area_mnt(self):
        return Path("/nessuna/area")

    def _mounted(self, _p):
        return True

    def stick_copy_part(self):
        return ""

    def open_stick_copy(self, part=""):
        return True, ""

    def running(self):
        return self.is_running

    def load_state(self):
        return {"phase": ""}

    def progress(self):
        return {"done": [("usb-disco", "OK", 3)], "current": "", "failed": "", "tail": ["riga Hackmate2026! fine"],
                "finished": False, "running": self.is_running}

    def built(self):
        return self.is_built

    def on_stick(self):
        return True

    def live_version(self):
        return "prova"

    def requirements(self, online=None):
        return [{"id": "ram", "ok": True, "text": "Memoria: 16 GB"}]

    def cpu_advice(self):
        return {"default": "tutti", "try": True, "why": ""}

    def cpu_default(self):
        return "tutti"

    def memory_mb(self):
        return 16384

    # dischi
    def install_targets(self):
        return [dict(d) for d in self.disks]

    def disk_identity(self, d):
        return {"HML_DISCO_MISURA": str(d["size"]),
                "HML_DISCO_MODELLO": self.identity_model.get(d["name"], d["model"])}

    def release_disk(self, d):
        self.calls.append(("release", d["dev"]))
        return (True, "") if self.release_ok else (False, "occupata")

    # driver
    def intel_plan(self):
        return self.plan

    def intel_state(self):
        return self.on

    def intel_ready(self, *_a, **_k):
        return False

    def loader_for_other_pc(self, plan, on):
        return bool(on.get("altro"))

    def intel_memory_text(self, _plan):
        return ""

    def drivers_space(self, *_a, **_k):
        return ""

    def intel_refused(self):
        return ""

    def remove_intel(self):
        self.calls.append(("remove_intel",))
        return True, ""

    def start_intel(self, *a, **k):
        self.calls.append(("start_intel", a, k))
        return True, ""

    # utente
    def macos_italian(self):
        return {"HML_MACOS_LINGUA": "it", "HML_MACOS_TASTIERA": "it"}

    def login_error(self, password):
        return "" if 8 <= len(password) <= 64 else "Servono da 8 a 64 caratteri."

    def login_moving_keys(self, password, italian=False):
        return "".join(sorted({c for c in password if c in "\\|<>~`{}"}))

    def assist_available(self):
        return True

    def macos_login(self):
        return ("utente", "Hackmate2026!")

    def disk_login(self):
        return "utente", "Hackmate2026!", "base"

    def copy_login(self):
        return "utente", "casuale"

    def disk_whole(self):
        return {"state": "", "free": 0}

    def wifi_error(self, ssid, key):
        return "" if ssid else "nome mancante"

    # posti accanto agli altri sistemi (install_places, place_extra)
    def install_places(self, d):
        if d["name"] != "nvme0n1":
            return {"gpt": False, "why": "il disco è vuoto", "table": "", "free": [], "parts": []}
        return {"gpt": True, "why": "", "table": "impronta-1", "esp": None, "esp_why": "",
                "free": [{"start": 1000, "end": 900000000, "size": 460 * GB, "ok": True, "why": ""}],
                "parts": [{"n": 1, "dev": "/dev/nvme0n1p1", "size": 40 * GB, "what": "NTFS", "label": "Dati",
                           "ok": True, "why": ""},
                          {"n": 2, "dev": "/dev/nvme0n1p2", "size": GB, "what": "FAT32", "label": "",
                           "ok": False, "why": "troppo piccola"}]}

    def _sector(self, d):
        return 512

    def place_extra(self, d, places, choice):
        extra = dict(self.disk_identity(d), HML_DOVE=choice["kind"], HML_DOVE_TABELLA=places["table"])
        if choice["kind"] == "libero":
            extra.update(HML_DOVE_INIZIO=str(choice["start"]), HML_DOVE_FINE=str(choice["end"]))
        else:
            extra["HML_DOVE_PARTE"] = str(choice["n"])
        return extra

    def work_dir(self):
        return Path(self.tmp)

    # azioni
    def start(self, phase, *args, **kw):
        self.calls.append(("start", phase, args, kw))
        return True, ""

    def stop(self):
        self.calls.append(("stop",))


class Server(unittest.TestCase):
    def setUp(self):
        self.web = Path(tempfile.mkdtemp(prefix="hml-iw-"))
        (self.web / "index.html").write_text("<!doctype html><html><head><title>x</title></head><body>ciao</body></html>")
        (self.web / "app.js").write_text("console.log(1)")
        (self.web / ".segreto").write_text("no")
        self.hana = FakeHana()
        hw = {"summary": [["Modello", "PC di prova"], ["Processore", "Intel Core i5"], ["Memoria", "16 GB"],
                          ["Tipo", "PC fisso"], ["Rete cablata", "Intel I219-V"]]}
        self.srv = iw.make_server(0, self.web, iw.Service(self.hana, hardware=lambda: hw), token=TOKEN)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def req(self, method, path, body=None, headers=None, token=True, origin=True, host=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        h = {"Host": host or f"127.0.0.1:{self.port}"}
        if method == "POST":
            h["Content-Type"] = "application/json"
            if token:
                h["X-HML-Token"] = TOKEN
            if origin:
                h["Origin"] = f"http://127.0.0.1:{self.port}"
        h.update(headers or {})
        raw = json.dumps(body).encode() if body is not None else None
        conn.request(method, path, body=raw, headers=h)
        r = conn.getresponse()
        data = r.read()
        conn.close()
        try:
            return r.status, json.loads(data), r
        except ValueError:
            return r.status, data, r

    def good(self, **over):
        d = self.hana.disks[0]
        body = {"disco": d["dev"], "nome": d["name"], "modo": "intero", "tabella": "", "driver": {"intel": False},
                "wifi": None, "processori": "tutti", "chiudi_aperte": False}
        body.update(over)
        return body

    def starts(self):
        return [c for c in self.hana.calls if c[0] == "start"]


class Letture(Server):
    def test_solo_su_127_0_0_1(self):
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")

    def test_pagina_con_token(self):
        status, data, r = self.req("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(f'<meta name="hml-token" content="{TOKEN}">'.encode(), data)
        self.assertIn("default-src 'self'", r.getheader("Content-Security-Policy"))
        self.assertIsNone(r.getheader("Access-Control-Allow-Origin"))
        cookie = r.getheader("Set-Cookie")
        self.assertIn(f"hml_token={TOKEN}", cookie)
        self.assertIn("SameSite=Strict", cookie)
        self.assertIn("HttpOnly", cookie)

    def test_niente_file_nascosti_ne_fuori_cartella(self):
        for path in ("/.segreto", "/../installatore_web.py", "/%2e%2e/installatore_web.py", "/a/../../etc/passwd"):
            status, _d, _r = self.req("GET", path)
            self.assertEqual(status, 404, path)

    def test_host_estraneo_rifiutato(self):
        status, _d, _r = self.req("GET", "/api/stato", host=f"esempio.it:{self.port}")
        self.assertEqual(status, 421)

    def test_stato(self):
        status, data, _r = self.req("GET", "/api/stato?lingua=it")
        self.assertEqual(status, 200)
        self.assertEqual((data["fase"], data["pronto"], data["dove"]), ("pronto", True, "chiavetta"))
        self.assertEqual(data["spazio_minimo"], FakeHana.TARGET_BYTES)
        self.hana.is_built = False
        _s, data, _r = self.req("GET", "/api/stato")
        self.assertFalse(data["pronto"])

    def test_dischi_con_posti_identita_e_motivi(self):
        status, data, _r = self.req("GET", "/api/dischi?lingua=it")
        self.assertEqual(status, 200)
        self.assertEqual([d["name"] for d in data], ["sdb", "nvme0n1", "sdc", "sda"])
        self.assertEqual(data[0]["identita"]["HML_DISCO_MISURA"], str(64 * GB))
        nvme = data[1]
        self.assertTrue(nvme["places"]["gpt"])
        self.assertEqual((nvme["places"]["sector"], nvme["places"]["total"]), (512, 500 * GB // 512))
        self.assertEqual(data[3]["why"], "è la chiavetta di HackMate-Live")
        self.assertIsNone(data[3]["places"])

    def test_hardware_dal_riepilogo(self):
        _s, data, _r = self.req("GET", "/api/hardware?lingua=it")
        self.assertEqual((data["tipo"], data["modello"], data["processore"], data["memoria"]),
                         ("desktop", "PC di prova", "Intel Core i5", "16 GB"))
        self.assertEqual(data["righe"][0], ["Modello", "PC di prova"])

    def test_driver(self):
        _s, data, _r = self.req("GET", "/api/driver")
        self.assertEqual(data, {})
        self.hana.plan = {"name": "HD 530", "model": "skl", "network": "1"}
        _s, data, _r = self.req("GET", "/api/driver")
        self.assertEqual((data["name"], data["network_name"], data["cpu"]["default"]), ("HD 530", "Intel I219-V", "tutti"))

    def test_utente_solo_alla_fine(self):
        _s, data, _r = self.req("GET", "/api/utente")
        self.assertEqual(data["password"], "")

    def test_avanzamento_senza_password(self):
        _s, data, _r = self.req("GET", "/api/avanzamento")
        self.assertNotIn("Hackmate2026!", json.dumps(data))
        self.assertEqual(data["done"], [["usb-disco", "OK", 3]])
        self.assertIn("usb-disco", data["etichette"])

    def test_lingua_per_richiesta(self):
        iw.hmli18n._current = "it"
        self.hana.disks[3]["why"] = None
        seen = []
        orig = self.hana.install_targets
        self.hana.install_targets = lambda: (seen.append(iw.get_lang()), orig())[1]
        self.req("GET", "/api/dischi?lingua=en")
        self.assertEqual(seen, ["en"])
        self.assertEqual(iw.get_lang(), "it")     # dopo la richiesta torna quella di prima


class Sicurezza(Server):
    def test_post_senza_token(self):
        status, data, _r = self.req("POST", "/api/installa", self.good(), token=False)
        self.assertEqual((status, data["codice"]), (403, "token"))
        self.assertEqual(self.starts(), [])

    def test_post_token_sbagliato(self):
        status, _d, _r = self.req("POST", "/api/installa", self.good(), token=False,
                                  headers={"X-HML-Token": "x", "Cookie": "hml_token=y"})
        self.assertEqual(status, 403)
        self.assertEqual(self.starts(), [])

    def test_post_con_il_biscotto(self):
        status, data, _r = self.req("POST", "/api/installa", self.good(), token=False,
                                    headers={"Cookie": f"altro=1; hml_token={TOKEN}"})
        self.assertEqual(status, 200, data)
        self.assertTrue(data["ok"])

    def test_post_da_altra_origine(self):
        for headers in ({"Origin": "http://esempio.it"}, {"Origin": "null"}, {"Sec-Fetch-Site": "cross-site"},
                        {"Referer": "http://esempio.it/pagina"}):
            status, data, _r = self.req("POST", "/api/installa", self.good(), headers=headers)
            self.assertEqual((status, data["codice"]), (403, "origine"), headers)
        self.assertEqual(self.starts(), [])

    def test_post_come_modulo_rifiutato(self):
        status, data, _r = self.req("POST", "/api/installa", self.good(),
                                    headers={"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual((status, data["codice"]), (403, "tipo"))

    def test_options_senza_cors(self):
        status, _d, r = self.req("OPTIONS", "/api/installa")
        self.assertEqual(status, 405)
        self.assertIsNone(r.getheader("Access-Control-Allow-Origin"))

    def test_host_estraneo_anche_con_token(self):
        status, _d, _r = self.req("POST", "/api/installa", self.good(), host="esempio.it")
        self.assertEqual(status, 421)
        self.assertEqual(self.starts(), [])


class Installa(Server):
    def refused(self, body, code):
        status, data, _r = self.req("POST", "/api/installa", body)
        self.assertEqual(status, 200)
        self.assertEqual((data["ok"], data["codice"]), (False, code), data)
        self.assertTrue(data["errore"])

    def test_tutto_il_disco_come_la_guida(self):
        status, data, _r = self.req("POST", "/api/installa", self.good())
        self.assertEqual((status, data["ok"]), (200, True), data)
        (call,) = self.starts()
        _s, phase, args, kw = call
        self.assertEqual((phase, args), ("scrivi", ("/dev/sdb",)))
        self.assertEqual(kw["password"], "Hackmate2026!")      # quella proposta, come Invio nella guida
        self.assertEqual(kw["extra"]["HML_DISCO_MISURA"], str(64 * GB))
        self.assertEqual(kw["extra"]["HML_DISCO_MODELLO"], "Disco sdb")
        self.assertEqual(kw["extra"]["HML_CPUS"], "tutti")
        self.assertEqual(kw["extra"]["HML_NEL_DISCO"], "assistenza")
        self.assertNotIn("HML_DOVE", kw["extra"])
        self.assertNotIn("Hackmate2026!", json.dumps(kw["extra"]))     # la password va solo a start(), mai nelle variabili
        _s, prog, _r = self.req("GET", "/api/avanzamento")
        self.assertEqual([p[0] for p in prog["previsti"]][:3], ["usb-controllo", "usb-disco", "usb-gpt"])
        self.assertEqual(prog["done"], [])      # il riepilogo di prima non conta

    def test_spazio_libero(self):
        d = self.hana.disks[1]
        body = self.good(disco=d["dev"], nome=d["name"], modo="libero", tabella="impronta-1", inizio=1000, fine=900000000)
        status, data, _r = self.req("POST", "/api/installa", body)
        self.assertTrue(data["ok"], data)
        extra = self.starts()[0][3]["extra"]
        self.assertEqual((extra["HML_DOVE"], extra["HML_DOVE_INIZIO"], extra["HML_DOVE_FINE"], extra["HML_DOVE_TABELLA"]),
                         ("libero", "1000", "900000000", "impronta-1"))
        self.assertEqual(extra["HML_DISCO_MODELLO"], "Disco nvme0n1")

    def test_spazio_libero_cambiato_o_tabella_cambiata(self):
        d = self.hana.disks[1]
        base = self.good(disco=d["dev"], nome=d["name"], modo="libero", tabella="impronta-1", inizio=1000, fine=900000000)
        self.refused(dict(base, tabella="vecchia"), "tabella_cambiata")
        self.refused(dict(base, inizio=5), "spazio")
        self.refused(self.good(modo="libero", tabella=""), "solo_intero")
        self.assertEqual(self.starts(), [])

    def test_partizione(self):
        d = self.hana.disks[1]
        base = self.good(disco=d["dev"], nome=d["name"], modo="partizione", tabella="impronta-1")
        self.refused(dict(base, partizione=2), "partizione")       # troppo piccola
        self.refused(dict(base, partizione=9), "partizione")
        _s, data, _r = self.req("POST", "/api/installa", dict(base, partizione=1))
        self.assertTrue(data["ok"], data)
        extra = self.starts()[0][3]["extra"]
        self.assertEqual((extra["HML_DOVE"], extra["HML_DOVE_PARTE"]), ("partizione", "1"))

    def test_nome_sbagliato_o_mancante(self):
        self.refused(self.good(nome="sdx"), "conferma_nome")
        body = self.good()
        del body["nome"]
        self.refused(body, "conferma_nome")
        self.assertEqual(self.starts(), [])

    def test_disco_cambiato_dietro_lo_stesso_nome(self):
        shown = self.hana.disk_identity(self.hana.disks[0])
        self.hana.identity_model["sdb"] = "Un altro disco"
        self.refused(self.good(identita=shown), "disco_cambiato")
        self.assertEqual(self.starts(), [])

    def test_identita_ricontrollata_dallo_script(self):
        self.hana.identity_model["sdb"] = "Modello letto da sys"
        self.req("POST", "/api/installa", self.good())
        self.assertEqual(self.starts()[0][3]["extra"]["HML_DISCO_MODELLO"], "Modello letto da sys")

    def test_partizioni_aperte(self):
        d = self.hana.disks[2]
        body = self.good(disco=d["dev"], nome=d["name"])
        self.refused(body, "conferma_chiusura")
        self.assertNotIn(("release", d["dev"]), self.hana.calls)
        self.hana.release_ok = False
        self.refused(dict(body, chiudi_aperte=True), "partizioni_aperte")
        self.assertEqual(self.starts(), [])
        self.hana.release_ok = True
        _s, data, _r = self.req("POST", "/api/installa", dict(body, chiudi_aperte=True))
        self.assertTrue(data["ok"])

    def test_disco_non_adatto_o_sparito(self):
        d = self.hana.disks[3]
        self.refused(self.good(disco=d["dev"], nome=d["name"]), "disco_non_adatto")
        self.refused(self.good(disco="/dev/sdz", nome="sdz"), "disco_sparito")
        self.assertEqual(self.starts(), [])

    def test_password_non_valida(self):
        self.refused(self.good(password="corta"), "password")
        self.assertEqual(self.starts(), [])

    def test_non_pronto_o_gia_in_corso(self):
        self.hana.is_built = False
        self.refused(self.good(), "non_pronto")
        self.hana.is_built, self.hana.is_running = True, True
        self.refused(self.good(), "in_corso")
        self.assertEqual(self.starts(), [])

    def test_driver_non_pronti(self):
        self.hana.plan = {"model": "kbl", "network": "1"}
        self.refused(self.good(driver={"intel": True}), "driver_non_pronti")
        self.assertEqual(self.starts(), [])

    def test_driver_pronti_poi_scrittura(self):
        self.hana.plan = {"model": "kbl", "network": "1", "metal": "desktop"}
        self.hana.intel_ready = lambda *a, **k: True

        def intel(*a, **k):
            self.hana.calls.append(("start_intel", a, k))
            self.hana.on = {"modello": "kbl", "rete": "1"}
            return True, ""
        self.hana.start_intel = intel
        _s, data, _r = self.req("POST", "/api/installa", self.good(driver={"intel": True}))
        self.assertTrue(data["ok"], data)
        (call,) = [c for c in self.hana.calls if c[0] == "start_intel"]
        self.assertFalse(call[2]["licenses"])
        for _ in range(50):
            if self.starts():
                break
            import time
            time.sleep(0.05)
        self.assertEqual(len(self.starts()), 1)        # dopo i driver, la scrittura
        _s, prog, _r = self.req("GET", "/api/avanzamento")
        self.assertEqual(prog["previsti"][0][0], "intel-driver")

    def test_senza_driver_toglie_quelli_di_un_altro_computer(self):
        self.hana.plan, self.hana.on = {"model": "kbl"}, {"altro": "1"}
        _s, data, _r = self.req("POST", "/api/installa", self.good(driver={"intel": False}))
        self.assertTrue(data["ok"])
        self.assertIn(("remove_intel",), self.hana.calls)

    def test_wifi(self):
        self.hana.plan, self.hana.on = {"model": "kbl"}, {"rete": "anawifi", "modello": "kbl"}
        self.refused(self.good(wifi={"nome": "", "password": "x"}), "wifi")
        _s, data, _r = self.req("POST", "/api/installa", self.good(wifi={"nome": "Casa", "password": "12345678"}))
        self.assertTrue(data["ok"])
        extra = self.starts()[0][3]["extra"]
        self.assertEqual((extra["HML_WIFI_SSID"], extra["HML_WIFI_CHIAVE"]), ("Casa", "12345678"))

    def test_corpo_troppo_grande_o_non_json(self):
        status, _d, _r = self.req("POST", "/api/installa", {"x": "a" * (iw.MAX_BODY + 10)})
        self.assertEqual(status, 413)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("POST", "/api/installa", body=b"[1, 2",
                     headers={"Host": f"127.0.0.1:{self.port}", "Content-Type": "application/json", "X-HML-Token": TOKEN})
        self.assertEqual(conn.getresponse().status, 400)
        conn.close()
        self.assertEqual(self.starts(), [])


class Altro(Server):
    def test_annulla(self):
        self.hana.is_running = True
        status, data, _r = self.req("POST", "/api/annulla", {})
        self.assertEqual((status, data["fermato"]), (200, True))
        self.assertIn(("stop",), self.hana.calls)
        _s, prog, _r = self.req("GET", "/api/avanzamento")
        self.assertTrue(prog["fermata"])

    def test_annulla_senza_token(self):
        self.hana.is_running = True
        status, _d, _r = self.req("POST", "/api/annulla", {}, token=False)
        self.assertEqual(status, 403)
        self.assertNotIn(("stop",), self.hana.calls)

    def test_riavvia_non_mentre_scrive(self):
        self.hana.is_running = True
        _s, data, _r = self.req("POST", "/api/riavvia", {})
        self.assertEqual((data["ok"], data["codice"]), (False, "in_corso"))

    def test_errore_interno_senza_dettagli(self):
        def boom():
            raise RuntimeError("segreto interno")
        self.hana.install_targets = boom
        status, data, _r = self.req("GET", "/api/dischi")
        self.assertEqual(status, 500)
        self.assertNotIn("segreto", json.dumps(data))


class Prova(unittest.TestCase):
    """La modalità di prova (hml.installatore=prova): dischi veri letti, scrittura sempre finta."""

    def test_scrittura_finta(self):
        import installatore_prova as ip
        real = FakeHana()
        real.is_built = False
        fake = ip.ProvaHana(real, speed=1000.0)
        svc = iw.Service(fake)
        self.assertTrue(svc.stato()["prova"])
        d = real.disks[0]
        out = svc.installa({"disco": d["dev"], "nome": d["name"], "modo": "intero"})
        self.assertTrue(out["ok"])
        self.assertEqual([c for c in real.calls if c[0] == "start"], [])      # quello vero mai chiamato
        import time
        time.sleep(0.3)
        prog = svc.avanzamento()
        self.assertTrue(prog["finished"])
        self.assertEqual(len(prog["done"]), len(prog["previsti"]))
        self.assertEqual(prog["done"][0][0], "usb-controllo")


class Token(unittest.TestCase):
    def test_token_diverso_a_ogni_avvio(self):
        a = iw.make_server(0, Path("."), iw.Service(FakeHana()))
        b = iw.make_server(0, Path("."), iw.Service(FakeHana()))
        try:
            self.assertNotEqual(a.token, b.token)
            self.assertGreaterEqual(len(a.token), 32)
        finally:
            a.server_close()
            b.server_close()

    def test_segnaposto_nella_pagina(self):
        raw = iw._with_token(b"<html><meta name=t content='{{HML_TOKEN}}'>{{HML_LANG}}</html>", "abc", "it")
        self.assertEqual(raw, b"<html><meta name=t content='abc'>it</html>")


if __name__ == "__main__":
    unittest.main()
