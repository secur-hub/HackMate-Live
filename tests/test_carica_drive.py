"""tools/carica-drive.py contro un finto Google che interrompe il caricamento come fa quello vero (429, connessioni chiuse)."""
import contextlib
import hashlib
import http.server
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import threading
import unittest
from unittest import mock

QUI = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("carica_drive", os.path.join(QUI, "..", "tools", "carica-drive.py"))
cd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cd)

NOME = "hackmate-live-1.12-macos27_2026-12-28.7z"
SEGRETO = "PERMESSO-SEGRETO"


class FintoGoogle(http.server.BaseHTTPRequestHandler):
    """«guasti»: per ogni PUT con dati, quanti byte tenere e che cosa rispondere (None = va tutto bene)."""

    def log_message(self, *a):
        pass

    def rispondi(self, codice, testate=None, corpo=b""):
        self.send_response(codice)
        for k, v in (testate or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def finito(self):
        s = self.server
        dati = bytes(s.dati)
        if s.rovina:
            dati = b"x" + dati[1:]
        f = {"id": "abc", "size": str(len(dati))}
        if not s.senza_impronta:
            f["sha256Checksum"] = hashlib.sha256(dati).hexdigest()
        self.rispondi(200, corpo=json.dumps(f).encode())

    def do_POST(self):
        s = self.server
        corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        s.aperture += 1
        assert self.headers["Authorization"] == "Bearer " + SEGRETO
        assert corpo == {"name": NOME, "parents": ["ID-CARTELLA"]}, corpo
        if s.apri:
            codice, risposta = s.apri.pop(0)
            return self.rispondi(codice, corpo=risposta)
        s.dati = bytearray()
        self.rispondi(200, {"Location": f"http://127.0.0.1:{s.server_port}/sessione-segreta-{s.aperture}"})

    def do_GET(self):
        self.server.senza_impronta = False
        self.finito()

    def do_PUT(self):
        s = self.server
        dati = self.rfile.read(int(self.headers["Content-Length"]))
        zona = self.headers["Content-Range"]
        m = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", zona)
        if m:
            inizio, ultimo, tutto = map(int, m.groups())
            assert ultimo - inizio + 1 == len(dati)
            assert inizio == len(s.dati), f"buco: {inizio} invece di {len(s.dati)}"
            tieni, codice = (s.guasti.pop(0) or (len(dati), 0)) if s.guasti else (len(dati), 0)
            s.dati += dati[:tieni]
            s.inviati += len(dati)
            if codice == -1:
                self.close_connection = True
                return self.connection.close()
            if codice == 404:
                return self.rispondi(404)
            if codice:
                return self.rispondi(codice, corpo=b"<html>Sorry... indirizzo-segreto</html>")
        else:
            tutto = int(re.fullmatch(r"bytes \*/(\d+)", zona)[1])
            if s.domande:
                return self.rispondi(s.domande.pop(0), corpo=b"<html>Sorry...</html>")
        if len(s.dati) == tutto:
            if not s.non_chiude:
                return self.finito()
            s.non_chiude = False
        self.rispondi(308, {"Range": f"bytes=0-{len(s.dati) - 1}"} if s.dati else {})


class Prova(unittest.TestCase):
    def setUp(self):
        self.s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FintoGoogle)
        for k, v in dict(guasti=[], domande=[], apri=[], dati=bytearray(), aperture=0, inviati=0,
                         rovina=False, senza_impronta=False, non_chiude=False).items():
            setattr(self.s, k, v)
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.file = os.path.join(t.name, "copia.7z")
        self.dati = os.urandom(1000_003)
        with open(self.file, "wb") as f:
            f.write(self.dati)
        self.conf = os.path.join(t.name, "rclone.conf")
        with open(self.conf, "w") as f:
            f.write("[drive]\ntype = drive\ntoken = " + json.dumps({"access_token": SEGRETO, "refresh_token": "ALTRO"}) + "\n")
        self.presenti, self.libero, self.cartelle = [], 10 << 30, [{"Name": "mate", "ID": "ID-CARTELLA"}, {"Name": "altra", "ID": "NO"}]

    def finto_rclone(self, *a):
        if a[0] == "about":
            return json.dumps({"free": self.libero})
        if "--dirs-only" in a:
            self.assertEqual(a[1], "drive:programmi")
            return json.dumps(self.cartelle)
        self.assertEqual(a[1], "drive:programmi/mate")
        return json.dumps([{"Name": n} for n in self.presenti])

    def gira(self, tempo=60):
        fuori, codice = io.StringIO(), 0
        with mock.patch.multiple(cd, API=f"http://127.0.0.1:{self.s.server_port}", BLOCCO=100_000,
                                 ATTESE=[0.01, 0.02], TEMPO=tempo, rclone=self.finto_rclone), \
                mock.patch.dict(os.environ, {"RCLONE_CONFIG": self.conf}), \
                mock.patch.object(sys, "argv", ["carica-drive.py", self.file, "programmi/mate", NOME]), \
                contextlib.redirect_stdout(fuori):
            try:
                cd.main()
            except SystemExit as e:
                codice = e.code
        testo = fuori.getvalue()
        for segreto in (SEGRETO, "segreta", "127.0.0.1", "Sorry", "ID-CARTELLA"):
            self.assertNotIn(segreto, testo)
        return codice, testo

    def riuscita(self, **k):
        codice, testo = self.gira(**k)
        self.assertEqual(codice, 0, testo)
        self.assertEqual(bytes(self.s.dati), self.dati)
        self.assertIn("Fatto", testo)
        return testo

    def test_liscia(self):
        self.riuscita()
        self.assertEqual((self.s.aperture, self.s.inviati), (1, len(self.dati)))

    def test_429_riprende_dal_punto_giusto(self):
        # tutto il blocco tenuto, metà, niente: comunque nessun ricominciare da capo
        self.s.guasti = [None, None, (100_000, 429), None, (50_000, 429), None, (0, 429), None]
        self.riuscita()
        self.assertEqual(self.s.aperture, 1)
        self.assertLess(self.s.inviati, len(self.dati) + 200_000)

    def test_429_anche_alla_domanda(self):
        self.s.guasti, self.s.domande = [None, (0, 429)], [429, 500, 429]
        self.riuscita()

    def test_connessione_chiusa(self):
        self.s.guasti = [None, (30_000, -1), None, (0, -1)]
        self.riuscita()

    def test_429_sull_ultimo_blocco(self):
        self.s.guasti = [None] * 10 + [(3, 429)]
        self.riuscita()

    def test_ha_tutto_ma_non_chiude(self):
        self.s.guasti, self.s.non_chiude = [None] * 10 + [(3, 429)], True
        self.riuscita()
        self.assertFalse(self.s.non_chiude)     # il caso c'è stato davvero

    def test_continua_senza_avanzare(self):
        self.s.guasti = [None, (0, 0), (0, 0), (0, 0)]
        testo = self.riuscita()
        self.assertIn("non ha tenuto", testo)

    def test_sessione_persa_ricomincia(self):
        self.s.guasti = [None, None, (0, 404)]
        self.riuscita()
        self.assertEqual(self.s.aperture, 2)

    def test_apertura_rifiutata(self):
        self.s.apri = [(429, b"Sorry..."), (503, b"")]
        self.riuscita()

    def test_impronta_in_ritardo(self):
        self.s.senza_impronta = True
        self.riuscita()

    def ferma(self, parola, **k):
        codice, testo = self.gira(**k)
        self.assertEqual(codice, 1, testo)
        self.assertIn("::error::", testo)
        self.assertIn(parola, testo)

    def test_file_diverso(self):
        self.s.rovina = True
        self.ferma("non è uguale")

    def test_non_sovrascrive(self):
        self.presenti = [NOME]
        self.ferma("non lo sovrascrivo")
        self.assertEqual(self.s.aperture, 0)

    def test_cartella_assente(self):
        self.cartelle = self.cartelle[1:]
        self.ferma("la cartella non c'è")

    def test_cartella_doppia(self):
        self.cartelle *= 2
        self.ferma("più cartelle")

    def test_spazio(self):
        self.libero = 1000
        self.ferma("spazio")
        self.assertEqual(self.s.aperture, 0)

    def test_spazio_finito_aprendo(self):
        self.s.apri = [(403, b'{"reason": "storageQuotaExceeded"}')]
        self.ferma("spazio")

    def test_tempo_finito(self):
        self.s.guasti = [None] + [(0, 429)] * 500
        self.ferma("tempo finito", tempo=0.3)


if __name__ == "__main__":
    unittest.main()
