"""Installatore grafico, tutto il sistema della chiavetta (F36): le chiamate nuove di installatore_web.py.

Il servizio gira davvero su 127.0.0.1 con hmlanathema, hmlsys, hmlassist e hmlsoloefi finti: si controlla che ogni
chiamata usi le funzioni della guida e che quelle che scrivono non facciano niente senza la conferma della guida.
"""

from __future__ import annotations

import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_installatore_web as base  # noqa: E402
from test_installatore_web import GB, TOKEN, FakeHana  # noqa: E402

iw = base.iw
import hmli18n  # noqa: E402

PLAN = {"model": "cfl", "platform": "", "hdmi": "no", "name": "Iris Plus 655", "laptop": False, "simulated": True,
        "metal": "desktop", "memory": "", "needs_mb": 0, "stolen_mb": 64, "network": "anawifi", "network_id": "8086:15be",
        "wifi": "9df0", "wifi_driver": "anathema", "audio": "ioaudiohda", "audio_codec": "ALC233", "opengl": True}


class FakeHana2(FakeHana):
    AREA_DIR = "HackMate-Live-Anathema"
    AREA_BYTES = 110 * GB

    def __init__(self):
        super().__init__()
        self.ready = False
        self.cands = [{"dev": "/dev/sda2", "fstype": "ntfs", "label": "Dati", "model": "SSD", "size": 900 * GB,
                       "free": 300 * GB, "ok": True, "why": "", "has_area": False, "usb": False}]
        self.cpu = [{"dev": "/dev/nvme0n1p1", "model": "SSD", "size": 500 * GB, "usb": False, "cpus": "1"}]

    def requirements(self, online=None):
        self.calls.append(("requirements", online))
        return [{"id": "ram", "ok": True, "text": "Memoria"}, {"id": "rete", "ok": bool(online), "text": "Internet"}]

    def candidates(self):
        return self.cands

    def personal_copies(self):
        return [{"dev": "/dev/sda2", "fstype": "ntfs", "path": "copie/a.zip", "kind": "risultato", "size": 9 * GB}]

    def open_area(self, dev, fstype):
        self.calls.append(("open_area", dev, fstype))
        return True, ""

    def bootstrap(self):
        return True, ""

    def source(self):
        return True, ""

    def start_import(self, copy, password):
        self.calls.append(("start_import", copy["path"], password))
        return True, ""

    def url_kind(self, url):
        return "risultato"

    def start_import_url(self, url, kind, password):
        self.calls.append(("start_import_url", url, kind))
        return True, ""

    def intel_ready(self, *_a, **_k):
        return self.ready

    def start_intel(self, *a, **k):
        self.on = {"metal": "1" if k.get("metal") else "0"}     # come il caricatore rifatto dalla fase «intel»
        return super().start_intel(*a, **k)

    def opengl_space(self, *_a, **_k):
        return ""

    def cpu_disks(self):
        return self.cpu

    def cpu_damaged(self):
        return []

    def wait_disks(self):
        return [dict(self.cpu[0], attesa="corretta")]

    def cpu_try(self, dev, value="tutti"):
        self.calls.append(("cpu_try", dev, value))
        return True, "fatto"

    def cpu_keep(self, dev, value="tutti"):
        return True, ""

    def cpu_cancel(self, dev):
        return True, ""

    def cpu_back(self, dev):
        self.calls.append(("cpu_back", dev))
        return True, ""

    def wait_set(self, dev, want):
        self.calls.append(("wait_set", dev, want))
        return True, ""

    def side_written(self):
        return {}

    def written_drivers(self):
        return {}


class FakeSys:
    """Le funzioni di hmlsys che usa il servizio."""
    KEYMAPS = [("it", "Italiano"), ("us", "English (US)")]

    def __init__(self):
        self.RUN = Path(tempfile.mkdtemp(prefix="hml-iw-run-"))
        self.HW_CACHE = self.RUN / "hw.json"
        self.REPORT_DIR = self.RUN / "report"
        self.REPORT_DIR.mkdir()
        (self.REPORT_DIR / "rapporto.txt").write_text("x")
        self.state = {}
        self.calls = []
        self.keymap = "it"
        self.live = {}           # la rete Wi-Fi della live (live_wifi)
        self.usb = [{"name": "sdc", "dev": "/dev/sdc", "size": 16 * GB, "model": "Chiavetta", "boot": False,
                     "mounted": False, "parts": [{"name": "sdc1", "label": "", "fstype": "vfat", "size": 16 * GB}]},
                    {"name": "sdd", "dev": "/dev/sdd", "size": 2 * GB, "model": "Piccola", "boot": False,
                     "mounted": False, "parts": []},
                    {"name": "sdb", "dev": "/dev/sdb", "size": 32 * GB, "model": "Live", "boot": True,
                     "mounted": True, "parts": []}]
        self.doc = {"summary": [], "checks": [{"level": "warn", "title": "Secure Boot"}], "worst_level": "warn",
                    "macos": {"status": "ok", "recommended": {"name": "macOS Tahoe 26"}},
                    "stambha": {"verdict": "no"}, "corrections": [1]}

    def load_state(self):
        return dict(self.state)

    def save_state(self, st):
        self.state = dict(st)

    def read(self, path, default=""):
        try:
            return Path(path).read_text().strip()
        except OSError:
            return default

    def write(self, path, text):
        Path(path).write_text(text)
        return True

    def log(self, msg):
        pass

    def current_keymap(self):
        return self.keymap

    def set_keymap(self, code):
        self.keymap = code
        return True

    def interfaces(self):
        return [{"name": "eth0", "wifi": False, "carrier": True, "ip": "10.0.0.2", "driver": "e1000e"},
                {"name": "wlan0", "wifi": True, "carrier": False, "ip": "", "driver": "iwlwifi"}]

    def check_internet(self):
        self.calls.append("check_internet")
        return {"ok": True, "stage": "ok", "message": "Internet funziona."}

    def rfkill_state(self):
        return {"soft": True, "hard": False}

    def rfkill_unblock(self):
        self.calls.append("rfkill_unblock")

    def wifi_start(self, iface):
        return True

    def wifi_scan(self, iface):
        return [{"ssid": "Casa", "signal": -50, "freq": 2412, "security": "psk"}]

    def signal_bars(self, dbm):
        return 4

    def wifi_connect(self, iface, ssid, password, security):
        self.calls.append(("wifi_connect", iface, ssid, security))
        return (True, "Collegato.") if len(password) >= 8 else (False, "Password corta.")

    def cached_hardware(self):
        return self.doc

    def probe_hardware(self):
        return self.doc

    def save_candidates(self):
        return [{"part": "/dev/sdc1", "disk": "sdc", "label": "", "fstype": "vfat", "model": "Chiavetta", "size": 16 * GB,
                 "ok": True, "why": "", "todo": "", "live": False},
                {"part": "", "disk": "sde", "label": "", "fstype": "", "model": "Vuota", "size": 8 * GB, "ok": False,
                 "why": "è vuota", "todo": "formattala exFAT da Windows o dal Mac", "live": False}]

    def save_targets(self):
        return [t for t in self.save_candidates() if t["ok"]]

    def on_battery(self):
        return {"laptop": True, "ac": False, "percent": 41}

    def wifi_current(self, iface):
        return self.live.get("ssid", "") if iface == "wlan0" else ""

    def live_wifi(self):
        return dict(self.live)

    def copy_files_to_partition(self, part, files, folder, fstype="vfat"):
        self.calls.append(("copy", part, folder, fstype))
        return True, "Salvato."

    def anathema_report(self):
        return {"files": [str(self.REPORT_DIR / "rapporto.txt")]}

    def usb_disks(self):
        return [dict(d) for d in self.usb]

    def describe_contents(self, d):
        return "FAT32"

    def live_mode(self):
        return "ram"

    def min_usb_bytes(self, route="hackmate"):
        return 7_500_000_000 if route == "stambha" else 3_500_000_000

    def human_size(self, n):
        return f"{n // GB} GB"

    def boot_disk(self):
        return "sdb"

    def detach_disk(self, name):
        self.calls.append(("detach", name))
        return True

    def verify_stick(self):
        return {"found": True, "part": "/dev/sdc1"}

    def verify_stambha_stick(self, preferred=""):
        return {"found": False}


class FakeAssist:
    PAROLE = ("ACCETTO", "ACCEPT")

    def __init__(self):
        self.st = {}
        self.answers = []
        self.addr = ""

    def stato(self):
        return dict(self.st)

    def indirizzo(self):
        return self.addr

    def imposta_indirizzo(self, text):
        if text.startswith("https://"):
            self.addr = text
            return True
        return False

    def avvia(self):
        self.st = {"pid": 1, "fase": "attesa", "codice": "ABCD-EFGH-JKLM-NPQR"}
        return True, ""

    def ferma(self):
        self.st = {}

    def passi(self):
        return [("vai-computer", "Apri il passo Il tuo computer"), ("hackmate", "Avvia HackMate"),
                ("comandi", "Controllo completo")]

    def impronta(self, rid, *shown):
        return "|".join([rid, *shown])

    def rispondi(self, **fields):
        self.answers.append(fields)


class FakeSoloEfi:
    def check_targets(self):
        return [{"part": "/dev/nvme0n1p1", "fstype": "vfat", "usb": False, "esp": True, "size": 100 * 2**20}]

    def write_targets(self, kind):
        return []

    def describe(self, p):
        return f"Disco interno {p['part']}"

    def check_existing(self, part):
        return {"ok": True, "part": part, "opencore": True}


class Sistema(base.Server):
    def setUp(self):
        self._lang = hmli18n._current
        hmli18n._current = "it"
        self.web = Path(tempfile.mkdtemp(prefix="hml-iw-"))
        (self.web / "index.html").write_text("<!doctype html><html><head></head><body>x</body></html>")
        self.hana = FakeHana2()
        self.sys = FakeSys()
        self.assist = FakeAssist()
        self.exited = threading.Event()
        hw = {"summary": [["Processore", "Intel Core i5-8259U"], ["Rete cablata", "Intel I219-V"]]}
        service = self.service = iw.Service(self.hana, hardware=lambda: hw, sysmod=self.sys, assist=self.assist,
                             soloefi=FakeSoloEfi())
        self.srv = iw.make_server(0, self.web, service, token=TOKEN, on_exit=self.exited.set)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        self._lang_file = hmli18n.LANG_FILE
        hmli18n.LANG_FILE = self.sys.RUN / "lang"

    def tearDown(self):
        super().tearDown()
        hmli18n.LANG_FILE = self._lang_file
        hmli18n._current = self._lang

    def post(self, path, body):
        return self.req("POST", path, body)[1]

    def get(self, path):
        status, data, _r = self.req("GET", path, headers={"X-HML-Token": TOKEN})
        self.assertEqual(status, 200, data)
        return data


class Inizio(Sistema):
    def test_inizio_e_modo(self):
        d = self.get("/api/inizio")
        self.assertEqual((d["modo"], d["tastiera"]), ("", "it"))
        self.assertIn(["en", "English"], d["lingue"])
        self.assertEqual(self.post("/api/modo", {"modo": "automatico"}), {"ok": True, "modo": "automatico"})
        self.assertEqual(self.get("/api/inizio")["modo"], "automatico")
        self.assertFalse(self.post("/api/modo", {"modo": "boh"})["ok"])

    def test_lingua_resta(self):
        self.assertTrue(self.post("/api/lingua", {"lingua": "en"})["ok"])
        self.assertEqual(self.get("/api/inizio")["lingua"], "en")
        self.assertEqual((self.sys.RUN / "lang").read_text().strip(), "en")
        self.assertFalse(self.post("/api/lingua", {"lingua": "xx"})["ok"])

    def test_tastiera(self):
        self.assertTrue(self.post("/api/tastiera", {"codice": "us"})["ok"])
        self.assertEqual(self.sys.keymap, "us")
        self.assertFalse(self.post("/api/tastiera", {"codice": "zz"})["ok"])

    def test_post_senza_token_rifiutato(self):
        status, data, _r = self.req("POST", "/api/modo", {"modo": "esperti"}, token=False)
        self.assertEqual(status, 403)
        status, data, _r = self.req("POST", "/api/chiavetta", {"dev": "/dev/sdc", "conferma": True},
                                    headers={"Origin": "http://cattivo.example"})
        self.assertEqual(status, 403)
        self.assertNotIn("target", self.sys.state)


class LettureConToken(Sistema):
    def test_senza_token_rifiutate(self):
        for path in sorted(iw.TOKEN_GETS):
            status, data, _r = self.req("GET", path)
            self.assertEqual((status, data["codice"]), (403, "token"), path)
        status, _d, _r = self.req("GET", "/api/assistenza", headers={"X-HML-Token": TOKEN, "Sec-Fetch-Site": "cross-site"})
        self.assertEqual(status, 403)
        status, _d, _r = self.req("GET", "/api/assistenza", headers={"Cookie": f"hml_token={TOKEN}"})
        self.assertEqual(status, 200)
        self.assertEqual(self.req("GET", "/api/inizio")[0], 200)        # le letture semplici restano libere


class Piano(Sistema):
    def test_piano_dal_servizio(self):
        self.hana.plan = dict(PLAN)
        p = self.get("/api/piano")
        self.assertEqual(p["strada"], "anathema")
        self.assertIn("licenze", p["chiedi"])          # i driver non sono pronti sulla chiavetta finta
        self.assertFalse(p["disco"]["deciso"])          # tre dischi adatti
        self.assertEqual(p["installa"]["driver"], {"intel": True, "metal": True, "opengl": True})
        self.assertEqual(p["sistema"], "macOS 27 Golden Gate (Anatema)")
        p = self.get("/api/piano?lingua=en")
        self.assertIn("suitable disks", p["disco"]["perche"])

    def test_piano_senza_driver_tahoe(self):
        p = self.get("/api/piano")
        self.assertEqual(p["strada"], "hackmate")
        self.assertEqual(p["chiedi"], ["chiavetta"])

    def test_strade(self):
        self.hana.plan = dict(PLAN)
        d = self.get("/api/strade")
        self.assertEqual(d["consigliata"], "anathema")
        by = {s["id"]: s for s in d["strade"]}
        self.assertEqual(by["stambha"]["esito"], "non_adatta")
        self.assertEqual(by["hackmate"]["esito"], "possibile")
        self.assertEqual((by["hackmate"]["titolo"], by["anathema"]["titolo"], by["stambha"]["titolo"]),
                         ("macOS Tahoe 26", "macOS 27 Golden Gate (Anatema)", "macOS 27"))
        for item in d["strade"]:
            shown = item["titolo"] + item["sottotitolo"] + item["perche"]
            for word in ("perimental", "prova", "ricerca"):
                self.assertNotIn(word, shown)
            for word in ("Anathema", "Anatema"):
                self.assertNotIn(word, shown.replace("macOS 27 Golden Gate (Anatema)", ""))
            self.assertTrue(item["info"])

    def test_impostazioni(self):
        self.hana.plan = dict(PLAN)
        d = self.get("/api/impostazioni")
        by = {x["id"]: x for x in d["impostazioni"]}
        self.assertTrue(by["metal"]["acceso"] and by["attesa"]["acceso"] and by["processori"]["acceso"])
        self.assertTrue(by["metal"]["info"])
        r = self.post("/api/impostazioni", {"valori": {"metal": False, "attesa": False}})
        self.assertTrue(r["ok"])
        self.assertEqual(r["installa"]["driver"]["metal"], False)
        self.assertFalse({x["id"]: x for x in self.get("/api/impostazioni")["impostazioni"]}["metal"]["acceso"])
        self.assertFalse(self.get("/api/piano")["installa"]["driver"]["metal"])
        self.assertEqual(self.post("/api/impostazioni", {"valori": {"boh": True}})["codice"], "interruttore")
        self.assertEqual(self.post("/api/impostazioni", {"valori": {"metal": "si"}})["codice"], "interruttore")

    def test_non_modificabile(self):
        self.hana.plan = dict(PLAN, metal="no")
        r = self.post("/api/impostazioni", {"valori": {"metal": True}})
        self.assertEqual(r["codice"], "non_modificabile")

    def test_pezzi(self):
        self.hana.plan = dict(PLAN)
        by = {x["tipo"]: x for x in self.get("/api/pezzi") if x["tipo"] != "disco"}
        self.assertEqual(by["grafica"]["cosa"], "driver grafici con Metal")
        self.assertEqual(by["wifi"]["interruttore"], "rete")
        self.assertEqual(by["rete"]["nome"], "Intel I219-V")          # dal riepilogo di hwprobe
        disks = [x for x in self.get("/api/pezzi") if x["tipo"] == "disco"]
        self.assertEqual([x["stato"] for x in disks], ["da_scegliere"] * 3 + ["no"])

    def test_installa_con_gli_interruttori(self):
        self.hana.plan = dict(PLAN)
        self.hana.ready = True
        self.hana.on = {}
        self.post("/api/impostazioni", {"valori": {"metal": False, "audio": False, "attesa": False, "opengl": False}})
        d = self.hana.disks[0]
        r = self.post("/api/installa", {"disco": d["dev"], "nome": d["name"], "modo": "intero", "usa_impostazioni": True})
        self.assertTrue(r["ok"], r)
        call = [c for c in self.hana.calls if c[0] == "start_intel"]
        self.assertTrue(call, (r, self.hana.calls))
        call = call[0]
        self.assertEqual(call[1][1], "anawifi")
        self.assertEqual((call[2]["metal"], call[2]["audio"]), (False, ""))
        for _ in range(100):
            if self.starts():
                break
            threading.Event().wait(0.02)
        self.assertEqual(self.starts()[0][3]["extra"]["HML_ATTESA_GRAFICA"], "0")

    def test_driver_dagli_interruttori(self):
        self.hana.plan = dict(PLAN)
        r = self.post("/api/driver/prepara", {"usa_impostazioni": True})
        self.assertEqual(r["codice"], "licenze")                  # le licenze le accetta la persona, con un clic
        self.assertTrue(self.post("/api/driver/prepara", {"usa_impostazioni": True, "licenze": "AGREE"})["ok"])
        call = [c for c in self.hana.calls if c[0] == "start_intel"][0]
        self.assertEqual((call[2]["metal"], call[2]["opengl"], call[2]["licenses"]), (True, True, True))


class Rete(Sistema):
    def test_rete(self):
        d = self.get("/api/rete?veloce=1")
        self.assertIsNone(d["internet"])
        self.assertEqual(d["wifi"], "wlan0")
        self.assertTrue(self.get("/api/rete")["internet"]["ok"])

    def test_wifi(self):
        nets = self.get("/api/wifi/reti?scheda=wlan0")
        self.assertEqual(nets[0]["tacche"], 4)
        self.assertIn("rfkill_unblock", self.sys.calls)
        self.assertTrue(self.post("/api/wifi/collega", {"scheda": "wlan0", "ssid": "Casa", "password": "12345678",
                                                        "security": "psk"})["ok"])
        r = self.post("/api/wifi/collega", {"scheda": "wlan0", "ssid": "Casa", "password": "1", "security": "psk"})
        self.assertEqual((r["ok"], r["errore"]), (False, "Password corta."))
        self.assertFalse(self.post("/api/wifi/collega", {"scheda": "eth9", "ssid": "Casa"})["ok"])


class Computer(Sistema):
    def test_controlli(self):
        d = self.get("/api/controlli")
        self.assertEqual((d["esito"], d["correzioni"]), ("warn", 1))
        self.assertEqual(d["controlli"][0]["title"], "Secure Boot")

    def test_rapporto(self):
        self.assertEqual(self.get("/api/rapporto/destinazioni")["chiavette"][0]["part"], "/dev/sdc1")
        r = self.post("/api/rapporto/salva", {"cosa": "hackmate", "part": "/dev/sdc1"})
        self.assertTrue(r["ok"])
        self.assertIn(("copy", "/dev/sdc1", "HackMate-Live-Rapporto", "vfat"), self.sys.calls)
        r = self.post("/api/rapporto/salva", {"cosa": "anathema", "part": "/dev/sdc1"})
        self.assertIn(("copy", "/dev/sdc1", "Anathema-Rapporto", "vfat"), self.sys.calls)
        r = self.post("/api/rapporto/salva", {"cosa": "hackmate", "part": "/dev/sda1"})
        self.assertEqual(r["codice"], "chiavetta")


class Chiavetta(Sistema):
    def test_strada_stambha_non_adatta_chiede(self):
        r = self.post("/api/strada", {"strada": "stambha"})
        self.assertEqual((r["ok"], r["codice"]), (False, "anche_se_non_adatta"))
        self.assertNotIn("route", self.sys.state)
        self.assertTrue(self.post("/api/strada", {"strada": "stambha", "anche_se_non_adatta": True})["ok"])
        self.assertEqual(self.sys.state["route"], "stambha")

    def test_elenco_e_scelta(self):
        self.post("/api/strada", {"strada": "hackmate"})
        d = self.get("/api/chiavette")
        by = {c["name"]: c for c in d["chiavette"]}
        self.assertTrue(by["sdc"]["ok"])
        self.assertFalse(by["sdd"]["ok"])
        self.assertIn("4 GB", by["sdd"]["why"])
        self.assertTrue(by["sdb"]["avviso"])
        r = self.post("/api/chiavetta", {"dev": "/dev/sdc"})          # senza conferma: solo la domanda
        self.assertEqual((r["ok"], r["codice"]), (False, "conferma"))
        self.assertIn("conferma finale", r["errore"])
        self.assertNotIn("target", self.sys.state)
        r = self.post("/api/chiavetta", {"dev": "/dev/sdc", "conferma": True})
        self.assertTrue(r["ok"])
        self.assertEqual(self.sys.state["target"]["listed"], "/dev/sdc1")
        self.assertIn(("detach", "sdb"), self.sys.calls)
        self.assertEqual(self.post("/api/chiavetta", {"dev": "/dev/sdd", "conferma": True})["codice"],
                         "chiavetta_non_adatta")

    def test_esci_verso_hackmate(self):
        status, data, _r = self.req("POST", "/api/esci", {"verso": "hackmate"})
        self.assertEqual(data, {"ok": True})
        self.assertTrue(self.exited.wait(2))
        self.assertEqual((self.sys.RUN / iw.EXIT_FILE).read_text().strip(), "hackmate")

    def test_esci_verso_sbagliato(self):
        r = self.post("/api/esci", {"verso": "rm -rf"})
        self.assertFalse(r["ok"])
        self.assertFalse(self.exited.is_set())
        self.assertFalse((self.sys.RUN / iw.EXIT_FILE).exists())


class Anathema(Sistema):
    def test_stato(self):
        d = self.get("/api/anathema")
        self.assertTrue(d["pronto"])
        self.assertEqual([r["id"] for r in d["requisiti"]], ["ram"])
        self.assertNotIn("aree", d)
        d = self.get("/api/anathema?tutto=1")
        self.assertEqual(d["aree"][0]["dev"], "/dev/sda2")

    def test_area_vuole_conferma(self):
        r = self.post("/api/anathema/area", {"dev": "/dev/sda2", "fstype": "ntfs"})
        self.assertEqual(r["codice"], "conferma")
        self.assertIn("Non cancello", r["errore"])
        self.assertFalse([c for c in self.hana.calls if c[0] == "open_area"])
        self.assertTrue(self.post("/api/anathema/area", {"dev": "/dev/sda2", "conferma": True})["ok"])
        for _ in range(50):
            if any(c[0] == "open_area" for c in self.hana.calls):
                break
            threading.Event().wait(0.02)
        self.assertIn(("open_area", "/dev/sda2", "ntfs"), self.hana.calls)

    def test_costruisci_vuole_agree(self):
        r = self.post("/api/anathema/costruisci", {"licenze": "agree"})
        self.assertEqual(r["codice"], "licenze")
        self.assertFalse(self.starts())
        self.assertTrue(self.post("/api/anathema/costruisci", {"licenze": "AGREE"})["ok"])
        self.assertEqual(self.starts()[0][1:], ("completa", (), {"licenses": True}))

    def test_importa(self):
        self.assertTrue(self.post("/api/anathema/importa", {"percorso": "copie/a.zip", "chiave": "k"})["ok"])
        self.assertIn(("start_import", "copie/a.zip", "k"), self.hana.calls)
        self.assertEqual(self.post("/api/anathema/importa", {"percorso": "altro", "chiave": "k"})["codice"], "copia")
        self.assertTrue(self.post("/api/anathema/importa", {"url": "https://x/y.zip", "chiave": "k"})["ok"])


class Driver(Sistema):
    def test_scelte_e_licenze(self):
        self.hana.plan = dict(PLAN)
        d = self.get("/api/driver")
        self.assertEqual([s["id"] for s in d["scelte"]], ["metal", "schermo", "solo"])
        self.assertTrue(all(s["licenze"] for s in d["scelte"]))
        self.assertIn("AGREE", d["licenze_testo"])
        r = self.post("/api/driver/prepara", {"scelta": "schermo"})
        self.assertEqual(r["codice"], "licenze")
        self.assertIn("AGREE", r["domanda"])
        self.assertFalse([c for c in self.hana.calls if c[0] == "start_intel"])
        self.assertTrue(self.post("/api/driver/prepara", {"scelta": "metal", "licenze": "AGREE"})["ok"])
        call = [c for c in self.hana.calls if c[0] == "start_intel"][0]
        self.assertEqual(call[2], {"licenses": True, "metal": True, "audio": "ioaudiohda", "opengl": False,
                                   "laptop": None})

    def test_pronti_senza_licenze(self):
        self.hana.plan = dict(PLAN)
        self.hana.ready = True
        self.assertTrue(self.post("/api/driver/prepara", {"scelta": "schermo"})["ok"])
        call = [c for c in self.hana.calls if c[0] == "start_intel"][0]
        self.assertFalse(call[2]["licenses"])

    def test_scelta_inesistente_e_conflitto(self):
        self.hana.plan = {"clash": True, "without_intel": True}
        self.assertEqual(self.post("/api/driver/prepara", {"scelta": "metal", "licenze": "AGREE"})["codice"], "scelta")
        self.assertEqual(self.get("/api/driver").get("scelte"), None)

    def test_togli(self):
        self.assertEqual(self.post("/api/driver/togli", {})["codice"], "conferma")
        self.assertNotIn(("remove_intel",), self.hana.calls)
        self.assertTrue(self.post("/api/driver/togli", {"conferma": True})["ok"])
        self.assertIn(("remove_intel",), self.hana.calls)


class Accesso(Sistema):
    def test_accesso(self):
        d = self.get("/api/accesso")
        self.assertEqual((d["utente"], d["password_proposta"]), ("utente", "Hackmate2026!"))
        r = self.post("/api/accesso/controlla", {"password": "corta"})
        self.assertFalse(r["ok"])
        r = self.post("/api/accesso/controlla", {"password": "buona|password<"})
        self.assertTrue(r["ok"])
        self.assertEqual(r["tasti_spostati"], "< |")


class Dopo(Sistema):
    def test_dopo_hackmate(self):
        self.post("/api/strada", {"strada": "hackmate"})
        self.assertEqual(self.get("/api/dopo")["chiavetta"]["part"], "/dev/sdc1")

    def test_processori(self):
        self.assertEqual(self.get("/api/processori/dischi")["dischi"][0]["dev"], "/dev/nvme0n1p1")
        self.assertTrue(self.post("/api/processori", {"azione": "prova", "dev": "/dev/nvme0n1p1"})["ok"])
        self.assertIn(("cpu_try", "/dev/nvme0n1p1", "tutti"), self.hana.calls)
        self.assertEqual(self.post("/api/processori", {"azione": "prova", "dev": "/dev/sda1"})["codice"], "disco")
        self.assertEqual(self.post("/api/processori", {"azione": "x", "dev": "/dev/nvme0n1p1"})["codice"], "azione")

    def test_pause_vuole_conferma(self):
        r = self.post("/api/pause", {"dev": "/dev/nvme0n1p1", "vuoi": "originale"})
        self.assertEqual(r["codice"], "conferma")
        self.assertFalse([c for c in self.hana.calls if c[0] == "wait_set"])
        self.assertTrue(self.post("/api/pause", {"dev": "/dev/nvme0n1p1", "vuoi": "originale", "conferma": True})["ok"])

    def test_aggiorna_anathema(self):
        """Prima si guarda, poi si fa una delle cose offerte, con la conferma; il lavoro va per conto suo."""
        m, fatto, via = self.service.aggiorna_mod, [], threading.Event()
        disco = {"dev": "/dev/nvme0n1p1", "model": "SSD", "size": 5, "usb": False, "installato": "1.12", "stato": "normale", "volume": "",
                 "chi": {"seriale": "segreto"}}

        def fai(what, d, say):
            say("Copio")
            via.wait(5)
            fatto.append((what, d["dev"]))
            return True, "fatto"
        for name, value in (("dischi", lambda: [disco]), ("menu", lambda d: ("che cosa cambia", [("prova", "Aggiorna")])), ("fai", fai)):
            self.enterContext(mock.patch.object(m, name, value))

        def fine():
            for _ in range(200):
                s = self.get("/api/aggiorna")
                if not s["corso"]:
                    return s["fine"]
                time.sleep(0.02)
        d = self.get("/api/aggiorna/dischi")
        self.assertEqual(d[0]["installato"], "1.12")
        self.assertNotIn("chi", d[0])
        self.assertTrue(self.post("/api/aggiorna", {"dev": disco["dev"], "azione": "guarda"})["ok"])
        self.assertEqual(fine(), {"ok": True, "testo": "che cosa cambia", "scelte": [{"k": "prova", "testo": "Aggiorna"}]})
        self.assertEqual(self.post("/api/aggiorna", {"dev": disco["dev"], "azione": "prova"})["codice"], "conferma")
        self.assertEqual(self.post("/api/aggiorna", {"dev": "/dev/sdz1", "azione": "guarda"})["codice"], "disco")
        self.assertEqual(self.post("/api/aggiorna", {"dev": disco["dev"], "azione": "x"})["codice"], "azione")
        self.assertEqual(fatto, [])
        self.assertTrue(self.post("/api/aggiorna", {"dev": disco["dev"], "azione": "prova", "conferma": True})["ok"])
        self.assertEqual(self.post("/api/aggiorna", {"dev": disco["dev"], "azione": "prova", "conferma": True})["codice"], "occupato")
        via.set()
        self.assertEqual(fine(), {"ok": True, "testo": "fatto", "scelte": []})
        self.assertEqual(fatto, [("prova", "/dev/nvme0n1p1")])

    def test_soloefi(self):
        d = self.get("/api/soloefi?tipo=controlla")
        self.assertEqual(d[0]["descrizione"], "Disco interno /dev/nvme0n1p1")
        self.assertTrue(self.post("/api/soloefi/controlla", {"part": "/dev/nvme0n1p1"})["ok"])
        self.assertEqual(self.post("/api/soloefi/controlla", {"part": "/dev/sdz1"})["codice"], "part")


class Assistenza(Sistema):
    def test_avvio_e_indirizzo(self):
        self.assertFalse(self.get("/api/assistenza")["attiva"])
        self.assertFalse(self.post("/api/assistenza", {"azione": "indirizzo", "indirizzo": "ftp://x"})["ok"])
        self.assertTrue(self.post("/api/assistenza", {"azione": "indirizzo", "indirizzo": "https://portale"})["ok"])
        self.assertTrue(self.post("/api/assistenza", {"azione": "avvia"})["ok"])
        self.assertEqual(self.get("/api/assistenza")["codice"], "ABCD-EFGH-JKLM-NPQR")
        self.assertTrue(self.post("/api/assistenza", {"azione": "ferma"})["ok"])

    def test_accesso_con_impronta(self):
        self.assistance_with(ospite={"rid": "r1", "cid": "c", "nome": "Aiuto"})
        q = self.get("/api/assistenza")["domanda"]
        self.assertEqual((q["tipo"], q["rid"]), ("accesso", "r1"))
        self.assertTrue(self.post("/api/assistenza/rispondi", {"rid": "r1", "si": True})["ok"])
        self.assertEqual(self.assist.answers[-1], {"tipo": "accesso", "ok": True, "rid": "r1", "impronta": "r1|c|Aiuto"})

    def test_controllo_completo_mai_dalla_pagina(self):
        self.assistance_with(richiesta={"rid": "r2", "passo": "comandi", "testo": ""})
        self.assertTrue(self.get("/api/assistenza")["domanda"]["solo_guida"])
        self.post("/api/assistenza/rispondi", {"rid": "r2", "si": True})
        self.assertFalse(self.assist.answers[-1]["ok"])

    def test_passo_hackmate_chiude(self):
        self.assistance_with(richiesta={"rid": "r3", "passo": "hackmate", "testo": ""})
        r = self.post("/api/assistenza/rispondi", {"rid": "r3", "si": True})
        self.assertEqual(r["vai"], "hackmate")
        self.assertTrue(self.exited.wait(2))
        self.assertEqual((self.sys.RUN / iw.EXIT_FILE).read_text().strip(), "hackmate")

    def test_richiesta_scaduta(self):
        self.assistance_with()
        self.assertEqual(self.post("/api/assistenza/rispondi", {"rid": "r9", "si": True})["codice"], "scaduta")

    def assistance_with(self, **more):
        self.assist.st = dict({"pid": 1, "fase": "chiede", "codice": "X"}, **more)


if __name__ == "__main__":
    unittest.main()


class RichiesteF36a(Sistema):
    """Le «Richieste di F36a» di API.md: batteria, SSID della live, stessa rete Wi-Fi in macOS, voci delle licenze e
    passo «intel-scarica», nome utente, tutte le chiavette, copia di HackMate Assistenza, interruttori portatile e lingua."""

    def wait_start(self):
        for _ in range(200):
            if self.starts():
                return self.starts()[0]
            threading.Event().wait(0.02)
        self.fail("la scrittura non è partita")

    def test_batteria(self):
        self.assertEqual(self.get("/api/inizio")["batteria"], {"laptop": True, "ac": False, "percent": 41})

    def test_collegata(self):
        self.assertEqual(self.get("/api/rete?veloce=1")["collegata"], "")       # wlan0 senza indirizzo
        self.sys.interfaces = lambda: [{"name": "wlan0", "wifi": True, "carrier": True, "ip": "10.0.0.9", "driver": "x"}]
        self.sys.live = {"iface": "wlan0", "ssid": "Casa", "password": "segretissima", "security": "psk"}
        self.assertEqual(self.get("/api/rete?veloce=1")["collegata"], "Casa")

    def test_wifi_della_live_nel_piano(self):
        self.hana.plan = dict(PLAN)
        self.assertEqual(self.get("/api/piano")["rete"]["wifi_live"], "")
        self.sys.live = {"iface": "wlan0", "ssid": "Casa", "password": "segretissima", "security": "psk"}
        self.assertEqual(self.get("/api/piano")["rete"]["wifi_live"], "Casa")
        self.sys.live["security"] = "eap"            # una rete aziendale non si può dare a macOS
        self.assertEqual(self.get("/api/piano")["rete"]["wifi_live"], "")
        self.hana.plan = dict(PLAN, network="1", wifi="")           # senza Wi-Fi in macOS non si propone
        self.sys.live["security"] = "psk"
        self.assertEqual(self.get("/api/piano")["rete"]["wifi_live"], "")

    def test_installa_con_la_rete_della_live(self):
        self.hana.plan = dict(PLAN)
        self.hana.on = {"rete": "anawifi", "metal": "1", "opengl": "1"}       # driver già nel caricatore
        self.sys.live = {"iface": "wlan0", "ssid": "Casa", "password": "segretissima", "security": "psk"}
        d = self.hana.disks[1]
        body = {"disco": d["dev"], "nome": d["name"], "modo": "intero", "driver": {"intel": True, "metal": True},
                "wifi": {"stessa_della_live": True, "nome": "Casa"}}
        self.assertTrue(self.post("/api/installa", body)["ok"])
        extra = self.wait_start()[3]["extra"]
        self.assertEqual((extra["HML_WIFI_SSID"], extra["HML_WIFI_CHIAVE"]), ("Casa", "segretissima"))
        # la password non torna mai alla pagina, nemmeno nelle righe del registro
        self.hana.progress = lambda: {"done": [], "current": "", "failed": "", "tail": ["wifi segretissima"],
                                      "finished": False, "running": True}
        self.assertNotIn("segretissima", str(self.get("/api/avanzamento")))

    def test_rete_della_live_cambiata(self):
        self.hana.plan = dict(PLAN)
        self.hana.on = {"rete": "anawifi", "metal": "1"}
        self.sys.live = {"iface": "wlan0", "ssid": "Ufficio", "password": "segretissima", "security": "psk"}
        d = self.hana.disks[1]
        r = self.post("/api/installa", {"disco": d["dev"], "nome": d["name"], "modo": "intero",
                                        "driver": {"intel": True, "metal": True},
                                        "wifi": {"stessa_della_live": True, "nome": "Casa"}})
        self.assertEqual((r["ok"], r["codice"]), (False, "wifi_live"))
        self.assertFalse(self.starts())

    def test_licenze_voci_e_intel_scarica(self):
        self.hana.plan = dict(PLAN)
        voci = self.get("/api/piano")["licenze_voci"]
        self.assertTrue(any("KDK" in v["nome"] for v in voci))
        self.assertTrue(any("OpenGL" in v["nome"] for v in voci))          # OpenGL acceso: anche il programma di Tahoe
        self.post("/api/impostazioni", {"valori": {"opengl": False}})
        self.assertFalse(any("OpenGL" in v["nome"] for v in self.get("/api/piano")["licenze_voci"]))
        self.assertTrue(self.post("/api/driver/prepara", {"usa_impostazioni": True, "licenze": "AGREE"})["ok"])
        self.hana.progress = lambda: {"done": [], "current": "intel-driver", "failed": "", "running": True,
                                      "tail": ["=== [10:00:00] intel-driver", "  KDK di macOS 27.3 (26C5056a)"],
                                      "finished": False}
        pr = self.get("/api/avanzamento")
        self.assertEqual([x[0] for x in pr["previsti"]][:2], ["intel-scarica", "intel-driver"])
        self.assertEqual(pr["current"], "intel-scarica")
        self.assertIn("intel-scarica", pr["etichette"])
        self.hana.progress = lambda: {"done": [], "current": "intel-driver", "failed": "", "running": True,
                                      "tail": ["  KDK di macOS 27.3 (26C5056a)", "  HMLGraficaIntel"], "finished": False}
        pr = self.get("/api/avanzamento")
        self.assertEqual((pr["current"], pr["done"][0][0]), ("intel-driver", "intel-scarica"))

    def test_senza_licenze_niente_intel_scarica(self):
        self.hana.plan = dict(PLAN)
        self.hana.ready = True
        self.assertTrue(self.get("/api/piano")["licenze_voci"])     # OpenGL si scarica sempre da Apple
        self.post("/api/impostazioni", {"valori": {"opengl": False}})
        self.assertEqual(self.get("/api/piano")["licenze_voci"], [])
        self.assertTrue(self.post("/api/driver/prepara", {"scelta": "schermo"})["ok"])
        self.assertEqual([x[0] for x in self.get("/api/avanzamento")["previsti"]], ["intel-driver"])

    def test_utente_non_modificabile(self):
        self.assertIs(self.get("/api/accesso")["utente_modificabile"], False)

    def test_tutte_le_chiavette(self):
        ch = self.get("/api/rapporto/destinazioni")["chiavette"]
        self.assertEqual([(c["ok"], c["why"]) for c in ch], [(True, ""), (False, "è vuota")])
        self.assertTrue(ch[1]["todo"])
        r = self.post("/api/rapporto/salva", {"cosa": "hackmate", "part": ""})
        self.assertEqual(r["codice"], "chiavetta")

    def test_copia_assistenza(self):
        self.hana.copy_assist = lambda part, fstype="vfat": (self.hana.calls.append(("copy_assist", part, fstype))
                                                             or (True, "Copiata."))
        self.assertEqual(self.post("/api/assistenza/copia", {"part": "/dev/sda9"})["codice"], "chiavetta")
        r = self.post("/api/assistenza/copia", {"part": "/dev/sdc1"})
        self.assertEqual((r["ok"], r["messaggio"]), (True, "Copiata."))
        self.assertIn(("copy_assist", "/dev/sdc1", "vfat"), self.hana.calls)
        self.hana.prova = True                         # modalità di prova: niente scritto
        self.hana.calls.clear()
        self.assertTrue(self.post("/api/assistenza/copia", {"part": "/dev/sdc1"})["ok"])
        self.assertFalse([c for c in self.hana.calls if c[0] == "copy_assist"])

    def test_interruttore_portatile(self):
        self.hana.plan = dict(PLAN, laptop=True)
        by = {x["id"]: x for x in self.get("/api/impostazioni")["impostazioni"]}
        self.assertTrue(by["portatile"]["acceso"] and by["portatile"]["modificabile"])
        self.assertTrue(any(x["tipo"] == "portatile" for x in self.get("/api/pezzi")))
        self.post("/api/impostazioni", {"valori": {"portatile": False}})
        self.assertTrue(self.post("/api/driver/prepara", {"usa_impostazioni": True, "licenze": "AGREE"})["ok"])
        call = [c for c in self.hana.calls if c[0] == "start_intel"][0]
        self.assertEqual(call[2]["laptop"], "0")          # come la scelta «solo» della guida: HML_PORTATILE=0

    def test_interruttore_lingua(self):
        self.hana.plan = dict(PLAN)
        self.hana.on = {"rete": "anawifi", "metal": "1", "opengl": "1"}
        by = {x["id"]: x for x in self.get("/api/impostazioni")["impostazioni"]}
        self.assertTrue(by["lingua_mac"]["acceso"])
        self.assertNotIn("portatile", by)                  # un PC fisso non ha l'interruttore del portatile
        self.post("/api/impostazioni", {"valori": {"lingua_mac": False}})
        d = self.hana.disks[1]
        self.assertTrue(self.post("/api/installa", {"disco": d["dev"], "nome": d["name"], "modo": "intero",
                                                    "usa_impostazioni": True})["ok"])
        extra = self.wait_start()[3]["extra"]
        self.assertEqual((extra["HML_MACOS_LINGUA"], extra["HML_MACOS_TASTIERA"]), ("no", "no"))


class PaginaSemplice(unittest.TestCase):
    """L'installatore semplice si apre dalla guida (F9, HML_INSTALLATORE_PAGINA) o con hml.installatore=semplice."""

    def test_prima_pagina(self):
        import os
        import installatore_finestra as fin
        saved = os.environ.pop("HML_INSTALLATORE_PAGINA", None)
        try:
            self.assertEqual(fin.first_page("quiet hml.installatore"), "")
            self.assertEqual(fin.first_page("quiet hml.installatore=semplice"), "semplice.html")
            os.environ["HML_INSTALLATORE_PAGINA"] = "semplice.html"
            self.assertEqual(fin.first_page(""), "semplice.html")
            os.environ["HML_INSTALLATORE_PAGINA"] = "../../etc/passwd"
            self.assertEqual(fin.first_page(""), "")
        finally:
            os.environ.pop("HML_INSTALLATORE_PAGINA", None)
            if saved is not None:
                os.environ["HML_INSTALLATORE_PAGINA"] = saved
        guide_src = (Path(fin.__file__).parent / "guide.py").read_text(encoding="utf-8")
        self.assertIn('GRAPHIC_SIMPLE = "semplice.html"', guide_src)
        self.assertIn(("grafica-semplice"), guide_src)


class GuidaDopoLaPagina(unittest.TestCase):
    """guide.py legge una volta sola dove andare dopo la pagina (POST /api/esci) e lo fa."""

    def setUp(self):
        try:
            import guide
        except ImportError:
            self.skipTest("textual non installato")
        self.guide = guide
        self._run = guide.hs.RUN
        guide.hs.RUN = Path(tempfile.mkdtemp(prefix="hml-guida-run-"))

    def tearDown(self):
        self.guide.hs.RUN = self._run

    def test_una_volta_sola(self):
        g = self.guide
        (g.hs.RUN / g.GRAPHIC_REQUEST).write_text("hackmate\n")
        self.assertEqual(g.graphic_request(), "hackmate")
        self.assertEqual(g.graphic_request(), "")
        (g.hs.RUN / g.GRAPHIC_REQUEST).write_text("rm -rf /\n")
        self.assertEqual(g.graphic_request(), "")
        self.assertEqual(g.GRAPHIC_REQUEST, iw.EXIT_FILE)
        self.assertEqual(g.GRAPHIC_WAYS, iw.EXIT_WAYS)

    def test_applica(self):
        g = self.guide

        class App:
            def __init__(self):
                self.done = []
                self.state = {}

            def start_tool(self, route=""):
                self.done.append(("tool", route))

            def ask_power(self, code):
                self.done.append(("power", code))

            def push_screen(self, screen):
                self.done.append(("screen", type(screen).__name__))

        app = App()
        for way in ("guida", "", "stambha", "riavvia", "spegni"):
            g.apply_graphic_request(app, way)
        self.assertEqual(app.done, [("tool", "stambha"), ("power", g.EXIT_REBOOT), ("power", g.EXIT_POWEROFF)])
