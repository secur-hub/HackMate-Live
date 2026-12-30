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

    def requirements(self):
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
        self.srv = iw.make_server(0, self.web, iw.Service(self.hana), token=TOKEN)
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
        body = {"dev": d["dev"], "nome": d["name"], "identita": self.hana.disk_identity(d),
                "password": "Hackmate2026!", "processori": "tutti", "assistenza": True}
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

    def test_niente_file_nascosti_ne_fuori_cartella(self):
        for path in ("/.segreto", "/../installatore_web.py", "/%2e%2e/installatore_web.py", "/a/../../etc/passwd"):
            status, _d, _r = self.req("GET", path)
            self.assertEqual(status, 404, path)

    def test_host_estraneo_rifiutato(self):
        status, _d, _r = self.req("GET", "/api/stato", host=f"esempio.it:{self.port}")
        self.assertEqual(status, 421)

    def test_stato(self):
        status, data, _r = self.req("GET", "/api/stato")
        self.assertEqual(status, 200)
        self.assertTrue(data["pronto"])
        self.assertTrue(data["chiavetta_completa"])

    def test_dischi_con_identita_e_motivi(self):
        status, data, _r = self.req("GET", "/api/dischi")
        self.assertEqual(status, 200)
        names = [d["name"] for d in data["dischi"]]
        self.assertEqual(names, ["sdb", "nvme0n1", "sdc", "sda"])
        self.assertEqual(data["dischi"][0]["identita"]["HML_DISCO_MISURA"], str(64 * GB))
        self.assertTrue(data["dischi"][1]["interno"])
        self.assertEqual(data["dischi"][3]["why"], "è la chiavetta di HackMate-Live")
        self.assertEqual(data["dischi"][3]["identita"], {})

    def test_altre_letture(self):
        for path in ("/api/hardware", "/api/driver", "/api/utente", "/api/avanzamento"):
            status, data, _r = self.req("GET", path)
            self.assertEqual(status, 200, path)
            self.assertIsInstance(data, dict)

    def test_avanzamento_senza_password(self):
        _s, data, _r = self.req("GET", "/api/avanzamento")
        self.assertNotIn("Hackmate2026!", json.dumps(data))
        self.assertEqual(data["done"], [["usb-disco", "OK", 3]])


class Sicurezza(Server):
    def test_post_senza_token(self):
        status, data, _r = self.req("POST", "/api/installa", self.good(), token=False)
        self.assertEqual((status, data["codice"]), (403, "token"))
        self.assertEqual(self.starts(), [])

    def test_post_token_sbagliato(self):
        status, _d, _r = self.req("POST", "/api/installa", self.good(), token=False, headers={"X-HML-Token": "x"})
        self.assertEqual(status, 403)
        self.assertEqual(self.starts(), [])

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
    def test_tutto_a_posto_scrive_come_la_guida(self):
        status, data, _r = self.req("POST", "/api/installa", self.good())
        self.assertEqual(status, 200, data)
        (call,) = self.starts()
        _s, phase, args, kw = call
        self.assertEqual((phase, args), ("scrivi", ("/dev/sdb",)))
        self.assertEqual(kw["password"], "Hackmate2026!")
        self.assertEqual(kw["extra"]["HML_DISCO_MISURA"], str(64 * GB))
        self.assertEqual(kw["extra"]["HML_DISCO_MODELLO"], "Disco sdb")
        self.assertEqual(kw["extra"]["HML_CPUS"], "tutti")
        self.assertEqual(kw["extra"]["HML_NEL_DISCO"], "assistenza")
        self.assertNotIn("Hackmate2026!", json.dumps(kw["extra"]))     # la password va solo a start(), mai nelle variabili

    def test_nome_sbagliato(self):
        status, data, _r = self.req("POST", "/api/installa", self.good(nome="sdx"))
        self.assertEqual((status, data["codice"]), (409, "conferma_nome"))
        self.assertEqual(self.starts(), [])

    def test_nome_mancante(self):
        body = self.good()
        del body["nome"]
        status, _d, _r = self.req("POST", "/api/installa", body)
        self.assertEqual(status, 409)
        self.assertEqual(self.starts(), [])

    def test_disco_cambiato_dietro_lo_stesso_nome(self):
        self.hana.identity_model["sdb"] = "Un altro disco"
        status, data, _r = self.req("POST", "/api/installa", self.good(identita={"HML_DISCO_MISURA": str(64 * GB),
                                                                              "HML_DISCO_MODELLO": "Disco sdb"}))
        self.assertEqual((status, data["codice"]), (409, "disco_cambiato"))
        self.assertEqual(self.starts(), [])

    def test_identita_mancante(self):
        status, data, _r = self.req("POST", "/api/installa", self.good(identita=None))
        self.assertEqual((status, data["codice"]), (409, "disco_cambiato"))

    def test_disco_interno_vuole_un_si_in_piu(self):
        d = self.hana.disks[1]
        body = self.good(dev=d["dev"], nome=d["name"], identita=self.hana.disk_identity(d))
        status, data, _r = self.req("POST", "/api/installa", body)
        self.assertEqual((status, data["codice"]), (409, "conferma_interno"))
        self.assertEqual(self.starts(), [])
        status, _d, _r = self.req("POST", "/api/installa", dict(body, conferma_interno=True))
        self.assertEqual(status, 200)
        self.assertEqual(len(self.starts()), 1)

    def test_partizioni_aperte(self):
        d = self.hana.disks[2]
        body = self.good(dev=d["dev"], nome=d["name"], identita=self.hana.disk_identity(d))
        status, data, _r = self.req("POST", "/api/installa", body)
        self.assertEqual((status, data["codice"]), (409, "conferma_chiusura"))
        self.assertNotIn(("release", d["dev"]), self.hana.calls)
        self.hana.release_ok = False
        status, data, _r = self.req("POST", "/api/installa", dict(body, chiudi_partizioni=True))
        self.assertEqual((status, data["codice"]), (409, "partizioni_aperte"))
        self.assertEqual(self.starts(), [])
        self.hana.release_ok = True
        status, _d, _r = self.req("POST", "/api/installa", dict(body, chiudi_partizioni=True))
        self.assertEqual(status, 200)

    def test_disco_non_adatto_o_sparito(self):
        d = self.hana.disks[3]
        status, data, _r = self.req("POST", "/api/installa", self.good(dev=d["dev"], nome=d["name"]))
        self.assertEqual((status, data["codice"]), (409, "disco_non_adatto"))
        status, data, _r = self.req("POST", "/api/installa", self.good(dev="/dev/sdz", nome="sdz"))
        self.assertEqual((status, data["codice"]), (404, "disco_sparito"))
        self.assertEqual(self.starts(), [])

    def test_password_non_valida(self):
        status, data, _r = self.req("POST", "/api/installa", self.good(password="corta"))
        self.assertEqual((status, data["codice"]), (400, "password"))
        self.assertEqual(self.starts(), [])

    def test_non_pronto_o_gia_in_corso(self):
        self.hana.is_built = False
        status, data, _r = self.req("POST", "/api/installa", self.good())
        self.assertEqual((status, data["codice"]), (409, "non_pronto"))
        self.hana.is_built, self.hana.is_running = True, True
        status, data, _r = self.req("POST", "/api/installa", self.good())
        self.assertEqual((status, data["codice"]), (409, "in_corso"))
        self.assertEqual(self.starts(), [])

    def test_senza_driver_va_detto(self):
        self.hana.plan = {"model": "kbl", "network": "1"}
        status, data, _r = self.req("POST", "/api/installa", self.good())
        self.assertEqual((status, data["codice"]), (409, "conferma_senza_driver"))
        status, _d, _r = self.req("POST", "/api/installa", self.good(senza_driver=True))
        self.assertEqual(status, 200)

    def test_driver_di_un_altro_computer(self):
        self.hana.plan, self.hana.on = {"model": "kbl"}, {"altro": "1"}
        status, data, _r = self.req("POST", "/api/installa", self.good(senza_driver=True))
        self.assertEqual((status, data["codice"]), (409, "driver_altro_pc"))
        self.assertEqual(self.starts(), [])

    def test_wifi(self):
        self.hana.plan, self.hana.on = {"model": "kbl"}, {"rete": "anawifi"}
        status, data, _r = self.req("POST", "/api/installa", self.good(wifi={"ssid": "", "chiave": "x"}))
        self.assertEqual((status, data["codice"]), (400, "wifi"))
        status, _d, _r = self.req("POST", "/api/installa", self.good(wifi={"ssid": "Casa", "chiave": "12345678"}))
        self.assertEqual(status, 200)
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
    def test_annulla_vuole_conferma(self):
        self.hana.is_running = True
        status, _d, _r = self.req("POST", "/api/annulla", {})
        self.assertEqual(status, 409)
        self.assertNotIn(("stop",), self.hana.calls)
        status, data, _r = self.req("POST", "/api/annulla", {"conferma": True})
        self.assertEqual((status, data["fermato"]), (200, True))
        self.assertIn(("stop",), self.hana.calls)

    def test_annulla_senza_token(self):
        self.hana.is_running = True
        status, _d, _r = self.req("POST", "/api/annulla", {"conferma": True}, token=False)
        self.assertEqual(status, 403)
        self.assertNotIn(("stop",), self.hana.calls)

    def test_controllo_password(self):
        status, data, _r = self.req("POST", "/api/utente", {"password": "abc{defgh"})
        self.assertEqual(status, 200)
        self.assertEqual((data["errore"], data["tasti_spostati"]), ("", "{"))

    def test_driver_solo_se_pronti(self):
        self.hana.plan = {"model": "kbl", "network": "1"}
        status, data, _r = self.req("POST", "/api/driver", {"azione": "aggiungi"})
        self.assertEqual((status, data["codice"]), (409, "driver_non_pronti"))
        self.assertFalse([c for c in self.hana.calls if c[0] == "start_intel"])
        self.hana.intel_ready = lambda *a, **k: True
        status, _d, _r = self.req("POST", "/api/driver", {"azione": "aggiungi"})
        self.assertEqual(status, 200)
        (call,) = [c for c in self.hana.calls if c[0] == "start_intel"]
        self.assertFalse(call[2]["licenses"])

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
        out = svc.installa({"dev": d["dev"], "nome": d["name"], "identita": real.disk_identity(d),
                            "password": "Hackmate2026!", "senza_driver": True})
        self.assertTrue(out["ok"])
        self.assertEqual([c for c in real.calls if c[0] == "start"], [])      # quello vero mai chiamato
        import time
        time.sleep(0.05)
        prog = svc.avanzamento()
        self.assertTrue(prog["finished"])
        self.assertEqual(len(prog["done"]), len(ip.STEPS))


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
