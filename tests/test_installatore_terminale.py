"""Terminale di root e disco di macOS dell'installatore grafico (hmlterminale, hmlmacosdisco, /api/terminale/*, /api/macos/*).

Il servizio gira davvero su 127.0.0.1 con un «hana» finto. Il terminale apre un vero pseudo-terminale con /bin/sh (non
serve root: la shell è quella dell'utente che fa i test). Il disco di macOS è simulato: lsblk, apfs-fuse, mount e
apfs-edit sono finti (nessun file di Apple), le «cartelle di macOS» sono cartelle vuote fatte dal test.
"""

from __future__ import annotations

import base64
import http.client
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmlmacosdisco  # noqa: E402
import hmlterminale  # noqa: E402
import installatore_web as iw  # noqa: E402
from test_installatore_web import TOKEN, FakeHana  # noqa: E402


class Server(unittest.TestCase):
    def setUp(self):
        self.web = Path(tempfile.mkdtemp(prefix="hml-term-"))
        (self.web / "index.html").write_text("<!doctype html><html><head></head><body></body></html>")
        self.service = iw.Service(FakeHana(), hardware=lambda: {"summary": []})
        self.service._terminali = hmlterminale.Terminali(["/bin/sh"])
        self.srv = iw.make_server(0, self.web, self.service, token=TOKEN)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.service.chiudi_tutto()
        self.srv.server_close()

    def req(self, method, path, body=None, token=True, origin=None, fetch_site=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        h = {"Host": f"127.0.0.1:{self.port}"}
        if token:
            h["X-HML-Token"] = TOKEN
        if origin is not None:
            h["Origin"] = origin
        elif method == "POST":
            h["Origin"] = f"http://127.0.0.1:{self.port}"
        if fetch_site:
            h["Sec-Fetch-Site"] = fetch_site
        if method == "POST":
            h["Content-Type"] = "application/json"
        conn.request(method, path, body=json.dumps(body).encode() if body is not None else None, headers=h)
        r = conn.getresponse()
        data = r.read()
        conn.close()
        return r.status, json.loads(data)

    def apri(self):
        st, r = self.req("POST", "/api/terminale/apri", {"righe": 30, "colonne": 100})
        self.assertEqual(st, 200, r)
        self.assertTrue(r["ok"])
        return r["id"]

    def leggi_fino(self, tid, cosa, secondi=10):
        da, testo = 0, b""
        fine = time.time() + secondi
        while time.time() < fine:
            st, r = self.req("GET", f"/api/terminale/leggi?id={tid}&da={da}&attesa=2")
            self.assertEqual(st, 200, r)
            testo += base64.b64decode(r["dati"])
            da = r["fino"]
            if cosa in testo or r["chiuso"]:
                return testo, r
        return testo, r

    # -- sicurezza ------------------------------------------------------------------------------
    def test_token_obbligatorio(self):
        st, r = self.req("POST", "/api/terminale/apri", {"righe": 24, "colonne": 80}, token=False)
        self.assertEqual(st, 403)
        self.assertEqual(r["codice"], "token")
        self.assertEqual(self.service.terminali.elenco(), [])
        tid = self.apri()
        st, r = self.req("GET", f"/api/terminale/leggi?id={tid}&da=0", token=False)
        self.assertEqual((st, r["codice"]), (403, "token"))
        st, r = self.req("POST", "/api/terminale/scrivi", {"id": tid, "dati": "echo no\n"}, token=False)
        self.assertEqual(st, 403)
        st, _r = self.req("POST", "/api/macos/apri", {}, token=False)
        self.assertEqual(st, 403)
        st, _r = self.req("GET", "/api/macos", token=False)
        self.assertEqual(st, 403)

    def test_altre_origini_rifiutate(self):
        st, r = self.req("POST", "/api/terminale/apri", {"righe": 24, "colonne": 80}, origin="http://cattivo.example")
        self.assertEqual((st, r["codice"]), (403, "origine"))
        st, r = self.req("POST", "/api/terminale/apri", {}, fetch_site="cross-site")
        self.assertEqual(st, 403)
        tid = self.apri()
        st, r = self.req("GET", f"/api/terminale/leggi?id={tid}&da=0", origin="http://cattivo.example")
        self.assertEqual((st, r["codice"]), (403, "origine"))
        st, r = self.req("GET", f"/api/terminale/leggi?id={tid}&da=0", fetch_site="cross-site")
        self.assertEqual(st, 403)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("POST", "/api/terminale/apri", body=b"{}", headers={"Host": "cattivo.example", "X-HML-Token": TOKEN,
                                                                          "Content-Type": "application/json"})
        self.assertEqual(conn.getresponse().status, 421)
        conn.close()

    def test_id_sconosciuto(self):
        st, r = self.req("GET", "/api/terminale/leggi?id=nessuno&da=0")
        self.assertEqual((st, r["codice"]), (404, "terminale"))
        st, r = self.req("POST", "/api/terminale/scrivi", {"id": "nessuno", "dati": "x"})
        self.assertEqual(st, 404)

    # -- il pseudo-terminale ----------------------------------------------------------------------
    def test_echo_risponde(self):
        tid = self.apri()
        st, r = self.req("POST", "/api/terminale/scrivi", {"id": tid, "dati": "echo ciao-$((40+2))\n"})
        self.assertEqual((st, r["ok"]), (200, True))
        testo, _r = self.leggi_fino(tid, b"ciao-42")
        self.assertIn(b"ciao-42", testo)

    def test_misura_e_ctrl_c(self):
        tid = self.apri()
        self.assertEqual(self.req("POST", "/api/terminale/misura", {"id": tid, "righe": 33, "colonne": 111})[0], 200)
        self.req("POST", "/api/terminale/scrivi", {"id": tid, "dati": "stty size\n"})
        testo, _r = self.leggi_fino(tid, b"33 111")
        self.assertIn(b"33 111", testo)
        self.req("POST", "/api/terminale/scrivi", {"id": tid, "dati": "sleep 30; echo dopo\n"})
        time.sleep(0.3)
        self.req("POST", "/api/terminale/scrivi", {"id": tid, "dati": "\x03echo fermato-$((1+1))\n"})
        testo, _r = self.leggi_fino(tid, b"fermato-2")
        self.assertIn(b"fermato-2", testo)
        self.assertNotIn(b"\r\ndopo\r\n", testo)

    def test_lettura_lunga_non_ferma_le_altre(self):
        tid = self.apri()
        self.leggi_fino(tid, b"$", 3)
        st, r = self.req("GET", f"/api/terminale/leggi?id={tid}&da=0")
        da = r["fino"]
        fatto = {}

        def lunga():
            fatto["r"] = self.req("GET", f"/api/terminale/leggi?id={tid}&da={da}&attesa=3")
        th = threading.Thread(target=lunga)
        th.start()
        time.sleep(0.2)
        t0 = time.time()
        self.assertEqual(self.req("GET", "/api/stato")[0], 200)     # mentre la lettura lunga aspetta
        self.assertLess(time.time() - t0, 1.5)
        th.join(5)
        self.assertEqual(fatto["r"][0], 200)

    def test_chiusura_pulita(self):
        tid = self.apri()
        t = self.service.terminali.prendi(tid)
        pid = t.pid
        st, r = self.req("POST", "/api/terminale/chiudi", {"id": tid})
        self.assertTrue(r["chiuso"])
        self.assertIsNotNone(t.codice)
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)
        st, r = self.req("GET", f"/api/terminale/leggi?id={tid}&da=0")
        self.assertEqual(st, 404)

    def test_exit_finisce(self):
        tid = self.apri()
        self.req("POST", "/api/terminale/scrivi", {"id": tid, "dati": "exit 3\n"})
        _testo, r = self.leggi_fino(tid, b"\x00impossibile", 8)
        self.assertTrue(r["chiuso"])
        self.assertEqual(r["codice"], 3)

    def test_al_massimo_quattro(self):
        for _ in range(hmlterminale.MAX_TERMINALI):
            self.apri()
        st, r = self.req("POST", "/api/terminale/apri", {})
        self.assertEqual((st, r["codice"]), (429, "troppi"))

    def test_chiudi_tutto_ferma_i_processi(self):
        pids = [self.service.terminali.prendi(self.apri()).pid for _ in range(2)]
        self.service.chiudi_tutto()
        for pid in pids:
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)

    # -- disco di macOS dal servizio --------------------------------------------------------------
    def test_macos_nessuno(self):
        finto = FintoMac(partizioni=[])
        self.service._disco = finto.disco()
        tid = self.apri()
        st, r = self.req("POST", "/api/macos/apri", {"id": tid})
        self.assertEqual(st, 200)
        self.assertFalse(r["ok"])
        self.assertIn("Nessun macOS", r["messaggio"])

    def test_macos_apri_fa_cd(self):
        finto = FintoMac()
        self.service._disco = finto.disco()
        tid = self.apri()
        st, r = self.req("POST", "/api/macos/apri", {"id": tid})
        self.assertTrue(r["ok"], r)
        self.req("POST", "/api/terminale/scrivi", {"id": tid, "dati": "echo qui=$(pwd)\n"})
        testo, _r = self.leggi_fino(tid, b"qui=" + r["cartella"].encode())
        self.assertIn(b"qui=" + r["cartella"].encode(), testo)
        st, r = self.req("POST", "/api/macos/scrittura", {"id": tid, "conferma": "no"})
        self.assertFalse(r["ok"])
        st, r = self.req("POST", "/api/macos/chiudi", {"id": tid})
        self.assertTrue(r["ok"])
        self.assertEqual(self.service.disco.stato()["volumi"], [])


class FintoMac:
    """lsblk, apfs-fuse, fusermount3, mount e apfs-edit finti. Un «montaggio» crea le cartelle di un volume di macOS
    (vuote, senza file di Apple) nella cartella di destinazione; smontare le svuota."""

    def __init__(self, partizioni=None, volumi=None, cifrato=(), apfs_edit=""):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-mac-"))
        self.partizioni = [{"path": "/dev/nvme0n1p2", "name": "nvme0n1p2", "type": "part", "fstype": "apfs",
                            "parttype": hmlmacosdisco.GPT_APFS, "size": 128 * 10**9, "label": None, "pkname": "nvme0n1"}] \
            if partizioni is None else partizioni
        # indice → che cosa c'è dentro
        self.volumi = volumi if volumi is not None else {0: "sistema", 1: "dati", 2: "preboot"}
        self.cifrato = set(cifrato)
        self.apfs_edit = apfs_edit
        self.chiamate = []

    def disco(self, prova=False):
        return hmlmacosdisco.Disco(run=self.run, base=self.tmp / "mnt", stato=self.tmp / "stato.json", prova=prova)

    def run(self, cmd, timeout=30):
        self.chiamate.append(cmd)
        if cmd[0] == "lsblk":
            return 0, json.dumps({"blockdevices": [{"path": "/dev/nvme0n1", "name": "nvme0n1", "type": "disk",
                                                     "children": self.partizioni}]})
        if cmd[0] == "apfs-fuse":
            i, dove = int(cmd[2]), Path(cmd[-1])
            if i in self.cifrato:
                return 1, "Volume is encrypted. Please enter password:"
            cosa = self.volumi.get(i)
            if cosa is None:
                return 1, "Unable to get volume!"
            if cosa in ("sistema", "sistema-dati"):
                (dove / "System/Library/CoreServices").mkdir(parents=True)
            if cosa == "sistema":
                (dove / "Users").mkdir()
            if cosa in ("dati", "sistema-dati"):
                (dove / "Users/anathema").mkdir(parents=True)
                (dove / "private/var").mkdir(parents=True)
            if cosa == "preboot":
                (dove / "ABCD-1234").mkdir()
            return 0, ""
        if cmd[0] in ("fusermount3", "umount"):
            dove = Path(cmd[-1])
            import shutil
            for p in list(dove.iterdir()) if dove.is_dir() else []:
                shutil.rmtree(p)
            return 0, ""
        if cmd[0] == "mount":
            return 0, ""
        if cmd[0] == "modprobe":
            return 0, ""
        if cmd[0] == "env" and "apfs-edit" in cmd:
            return 0, self.apfs_edit
        return 127, "?"


class Disco(unittest.TestCase):
    def test_nessuna_partizione(self):
        r = FintoMac(partizioni=[]).disco().apri()
        self.assertFalse(r["ok"])
        self.assertFalse(r["trovato"])
        self.assertIn("Nessun macOS", hmlmacosdisco.spiegazione(r))

    def test_sistema_e_dati_in_sola_lettura(self):
        f = FintoMac()
        d = f.disco()
        r = d.apri()
        self.assertTrue(r["ok"], r)
        dove = {v["tipo"]: v["dove"] for v in r["volumi"]}
        self.assertEqual(set(dove), {"sistema", "dati"})              # Preboot non si apre
        self.assertTrue(dove["sistema"].endswith("nvme0n1p2/Sistema"))
        self.assertTrue(dove["dati"].endswith("nvme0n1p2/Dati"))
        self.assertEqual(r["cartella"], str(f.tmp / "mnt/nvme0n1p2"))
        self.assertEqual([v["utenti"] for v in r["volumi"] if v["tipo"] == "dati"], [["anathema"]])
        for c in f.chiamate:
            if c[0] == "apfs-fuse":
                self.assertIn("ro,allow_other", c)                  # mai in scrittura
        testo = hmlmacosdisco.spiegazione(r)
        self.assertIn("Sola lettura", testo)
        self.assertIn("non si eseguono", testo)
        self.assertEqual(len(d.stato()["volumi"]), 2)
        self.assertFalse(d.stato()["scrittura"])
        d.chiudi()
        self.assertEqual(d.stato()["volumi"], [])
        self.assertFalse((f.tmp / "mnt/nvme0n1p2").exists())

    def test_macos27_un_volume(self):
        r = FintoMac(volumi={0: "sistema-dati"}).disco().apri()
        self.assertEqual([(v["tipo"], Path(v["dove"]).name) for v in r["volumi"]], [("sistema-dati", "Sistema")])

    def test_apfs_senza_macos(self):
        r = FintoMac(volumi={0: "vuoto"}).disco().apri()
        self.assertFalse(r["ok"])
        self.assertIn("Nessun macOS trovato", r["messaggio"])
        self.assertTrue(any("1 volumi letti" in p for p in r["problemi"]))

    def test_cifrato_spiegato(self):
        r = FintoMac(volumi={0: "sistema"}, cifrato={1}).disco().apri()
        self.assertTrue(r["ok"])
        self.assertTrue(any("FileVault" in p for p in r["problemi"]))

    def test_scrittura_serve_conferma_e_non_in_prova(self):
        f = FintoMac()
        d = f.disco()
        d.apri()
        self.assertFalse(d.permetti_scrittura("si")["ok"])
        self.assertFalse(f.disco(prova=True).permetti_scrittura("SCRIVI")["ok"])
        self.assertFalse(d.stato()["scrittura"])

    def test_scrittura_con_apfs_edit(self):
        f = FintoMac(volumi={0: "sistema-dati"}, apfs_edit='container: transaction 5\n  cleanly unmounted\n'
                     '  volume "M27" role system editable\n  volume "Preboot" role preboot not editable: sealed\n')
        d = f.disco()
        d.apri()
        root = f.tmp / "alpine"
        (root / "work/metal").mkdir(parents=True)
        d.anathema_media = lambda: (str(root), "/work/metal/anathema-media")
        r = d.permetti_scrittura("SCRIVI")
        self.assertTrue(r["ok"], r)
        st = d.stato()
        self.assertTrue(st["scrittura"])
        self.assertEqual((st["volumi"][0]["nome_volume"], st["volumi"][0]["scrivibile"]), ("M27", True))
        v, dentro = d.volume_di(st["volumi"][0]["dove"] + "/Users/anathema/nota.txt")
        self.assertEqual((v["nome_volume"], dentro), ("M27", "/Users/anathema/nota.txt"))
        self.assertEqual(d.volume_di("/etc/passwd"), ({}, ""))

    def test_volumi_sigillati_restano_in_lettura(self):
        f = FintoMac(apfs_edit='  volume "Macintosh HD" role system not editable: sealed\n'
                     '  volume "Macintosh HD - Data" role data not editable: encrypted\n')
        d = f.disco()
        d.apri()
        d.anathema_media = lambda: (str(f.tmp), "/am")
        r = d.permetti_scrittura("SCRIVI")
        self.assertFalse(r["ok"])
        self.assertFalse(d.stato()["scrittura"])

    def test_la_chiavetta_della_live_non_si_tocca(self):
        f = FintoMac()
        f.partizioni[0]["pkname"] = "sda"
        orig = hmlmacosdisco.hs.boot_disk
        hmlmacosdisco.hs.boot_disk = lambda: "sda"
        try:
            self.assertEqual(f.disco().partizioni(), [])
        finally:
            hmlmacosdisco.hs.boot_disk = orig


class Terminale(unittest.TestCase):
    def test_buffer_limitato_e_perso(self):
        t = hmlterminale.Terminale(["/bin/sh", "-c", "head -c 1500000 /dev/zero | tr '\\0' x; sleep 0.2"], 24, 80, "/")
        try:
            fine = time.time() + 10
            while not t.chiuso and time.time() < fine:
                time.sleep(0.05)
            r = t.leggi(0, 0)
            self.assertTrue(r["perso"])
            self.assertLessEqual(len(r["dati"]), hmlterminale.MAX_BUFFER)
            self.assertGreater(r["da"], 0)
        finally:
            t.chiudi()


if __name__ == "__main__":
    unittest.main()
