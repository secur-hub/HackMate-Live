"""Test della modalità assistita: codice e cifratura, dati tolti, permessi dell'agente, portalino, copia dello schermo.

Le prove con PHP (il portalino vero) e con node (la console) si saltano se i programmi non ci sono.
Esecuzione: python3 -m unittest discover -s tests
"""

import base64
import hashlib
import io
import json
import os
import random
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "rootfs-overlay/usr/local/lib/hackmate-live"
PAGINE = ROOT / "tools/assistenza/portalino"
sys.path[:0] = [str(LIB), str(ROOT / "tests")]

import portalino_finto  # noqa: E402

CODICE = "ABCD-EFGH-JKMN-2345"


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="hml-assist-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        os.environ.update(HML_RUN=str(self.dir), HML_GUIDE_LOG=str(self.dir / "hml-guide.log"), HML_LOG_DIR=str(self.dir),
                          HML_SYS=str(self.dir / "sys"), HML_ASSIST_CONF=str(self.dir / "assistenza.conf"))
        self.addCleanup(lambda: [os.environ.pop(k, None) for k in
                                 ("HML_RUN", "HML_GUIDE_LOG", "HML_LOG_DIR", "HML_SYS", "HML_ASSIST_CONF")])
        for mod in ("hmlassist", "hmlassist_rete", "hmlcomandi", "hmlanathema", "hmlsys", "hmli18n"):
            sys.modules.pop(mod, None)
        import hmlassist
        import hmlassist_rete
        self.ha, self.rete, self.hs = hmlassist, hmlassist_rete, hmlassist.hs


class Codice(Base):
    def test_code(self):
        r = self.rete
        codici = {r.nuovo_codice() for _ in range(50)}
        self.assertEqual(len(codici), 50)
        self.assertTrue(all(len(r.normalizza_codice(c)) == 16 for c in codici))
        self.assertEqual(r.normalizza_codice(" abcd efgh-jkmn 2345 "), "ABCDEFGHJKMN2345")
        for sbagliato in ("", "ABCD", "ABCD-EFGH-JKMN-234O", "ABCD-EFGH-JKMN-23456"):
            self.assertEqual(r.normalizza_codice(sbagliato), "")

    def test_address(self):
        n = self.rete.normalizza_indirizzo
        self.assertEqual(n("esempio.it/assistenza"), "https://esempio.it/assistenza/")
        self.assertEqual(n("https://esempio.it/a/api.php"), "https://esempio.it/a/")
        self.assertEqual(n("https://esempio.it"), "https://esempio.it/")
        self.assertEqual(n("http://127.0.0.1:80/x/"), "http://127.0.0.1:80/x/")
        for no in ("http://esempio.it/", "ftp://esempio.it/", "https://u:p@esempio.it/", "https://e.it/?a=1", "", "https://"):
            self.assertEqual(n(no), "", no)

    def test_seal_and_open(self):
        c = self.rete.Cifra(CODICE)
        doc = {"t": "evento", "testo": "perché no? " * 500}
        m = c.chiudi("a", 7, doc)
        self.assertEqual(c.apri("a", m), (7, doc))
        self.assertIsNone(c.apri("c", m))                                       # l'altro verso ha altre chiavi
        self.assertIsNone(self.rete.Cifra("ABCD-EFGH-JKMN-2346").apri("a", m))
        self.assertIsNone(c.apri("a", ("B" if m[5] != "B" else "C").join((m[:5], m[6:]))))
        for strano in ("", "xx", "!!!!", m[:40]):
            self.assertIsNone(c.apri("a", strano))
        self.assertNotIn("ABCD", c.sessione.upper())

    def test_huge_message_refused(self):
        c = self.rete.Cifra(CODICE)
        self.assertIsNone(c.apri("a", c.chiudi("a", 1, {"x": "a" * 5_000_000})))

    @unittest.skipUnless(shutil.which("node"), "node non installato")
    def test_same_format_as_the_console(self):
        c = self.rete.Cifra(CODICE)
        doc = {"t": "evento", "testo": "è così — " * 300}
        script = """
const {Cifra} = require(process.argv[1]);
(async () => {
  const c = await Cifra.da(process.argv[2]);
  const m = await c.apri('a', process.argv[3]);
  console.log(JSON.stringify({s: c.sessione, m, r: await c.chiudi('c', 1766440000123, {t: 'ciao', nome: 'Peppe è'}),
                              no: await c.apri('c', process.argv[3])}));
})();"""
        out = subprocess.run(["node", "-e", script, str(PAGINE / "console.js"), CODICE.lower(), c.chiudi("a", 5, doc)],
                             capture_output=True, text=True, encoding="utf-8", timeout=60)
        res = json.loads(out.stdout or "null") or self.fail(out.stderr)
        self.assertEqual(res["s"], c.sessione)
        self.assertEqual(res["m"], {"numero": 5, "oggetto": doc})
        self.assertIsNone(res["no"])
        self.assertEqual(c.apri("c", res["r"]), (1766440000123, {"t": "ciao", "nome": "Peppe è"}))


class Pulizia(Base):
    def test_private_values_removed(self):
        casi = {
            "wlan0 aa:bb:cc:dd:ee:0f su": "aa:bb:cc:dd:ee:0f",
            "indirizzo 192.168.1.37 dal router": "192.168.1.37",
            "inet6 fe80::1ff:fe23:4567:890a/64": "4567:890a",
            "Serial Number: PF1ABCDE": "PF1ABCDE",
            '"serial": "XY-99 Z"': "99 Z",
            "UUID 12345678-90ab-cdef-1234-567890abcdef": "567890abcdef",
            "scrivi a mario.rossi@esempio.it": "mario",
            "GET https://obj.esempio.com/p/abcDEF123/n/x/o/copia": "abcDEF123",
            "GET https://e.it/f?token=abc": "token=abc",
            "psk=0a1b2c3d": "0a1b2c3d",
            "ghp_" + "a1B2" * 9: "a1B2a1B2",
            "SSID: CasaRossi": "CasaRossi",
            "disco S4EVNF0M123 e \x1b[31mrosso\x1b[0m": "S4EVNF0M123",
        }
        for testo, segreto in casi.items():
            self.assertNotIn(segreto, self.ha.pulisci(testo, ["S4EVNF0M123"]), testo)

    def test_useful_text_kept(self):
        for testo in ("20:43:11 kext sulla chiavetta: 23", "Lilu 1.7.0, OpenCore 1.0.8", "version 1.0.0.8",
                      "pci 0000:00:1f.3: 8086:a348", "std::string non trovato", "errore 0x8000000000000014",
                      "sda1 vfat HACKINTOSH", "=== [12:30:05] 40-aot"):
            self.assertEqual(self.ha.pulisci(testo), testo)

    def test_nested(self):
        self.assertEqual(self.ha.pulisci_tutto({"a": ["x 10.0.0.1", 3], "b": ("Nome",)}, ["Nome"]),
                         {"a": ["x [ip]", 3], "b": ["[privato]"]})

    def test_graphics_data_arrive_identical(self):
        from hwprobe import igpu
        caso = random.Random(5285)
        for _n in range(40):
            tabella = b"$VBT" + caso.randbytes(9000)
            b64 = base64.b64encode(tabella).decode()
            doc = {"vbt_b64": b64, "vbt_length": len(tabella), "vbt_sha256": hashlib.sha256(tabella).hexdigest()}
            testo = "router 10.0.0.1\n" + igpu.render_data(doc) + "\nseriale S4EVNF0M123"
            pulito = self.ha.pulisci(testo, ["S4EVNF0M123", b64[:6]])
            self.assertIn(igpu.render_data(doc), pulito)
            self.assertNotIn("10.0.0.1", pulito)
            self.assertNotIn("S4EVNF0M123", pulito)

    def test_only_real_graphics_data_skip_the_cleaning(self):
        edid = bytes.fromhex("00ffffffffffff00") + b"\x30\xe4\x01\x02" + b"\xde\xad\xbe\xef" + bytes(112)
        for nome, dati in (("VBT", b"segreto del computer"), ("EDID", edid), ("EDID", b"altro")):
            b64 = base64.b64encode(dati).decode()
            testo = f"-----BEGIN {nome}-----\n{b64}\n-----END {nome}-----"
            self.assertNotIn(b64.rstrip("="), self.ha.pulisci(testo, [b64.rstrip("=")]), nome)

    def test_hardware_check_always_has_the_graphics(self):
        """Anche se nessuno ha ancora fatto il rapporto per Anathema."""
        from unittest import mock
        from hwprobe import igpu
        tabella = b"$VBT" + bytes(range(256)) * 20
        doc = {"gpu": dict.fromkeys(("device", "subsystem_vendor", "subsystem_device", "revision"), "0x5916"),
               "errors": [], "ggc": "0x01c1", "stolen_mb": 32, "vbt": {"version": 209, "children": []},
               "vbt_b64": base64.b64encode(tabella).decode(), "vbt_length": len(tabella), "vbt_sha256": "x"}
        with mock.patch.object(self.ha.hs, "cached_hardware", return_value={"summary": [], "checks": []}), \
                mock.patch.object(igpu, "collect", return_value=doc):
            testo = self.ha.controllo_hardware()[2]
        self.assertIn("32 MB (GGC 0x01c1)", testo)
        corpo = self.ha.pulisci(testo).split("-----BEGIN VBT-----\n")[1].split("\n-----END")[0]
        self.assertEqual(base64.b64decode(corpo), tabella)


class FintaRete:
    """Al posto del portalino: l'agente non deve accorgersene."""
    attesa, url = 1, "https://esempio.it/api.php"


class SenzaRete(Base):
    """L'agente senza rete: quello che riceve e quello che manda."""

    def setUp(self):
        super().setUp()
        self.ag = self.ha.Agente("https://esempio.it/", CODICE)
        self.ha.valori_privati = lambda: []

    def usciti(self) -> list[dict]:
        with self.ag._lucchetto:
            testi, self.ag._uscita = [t for _x, t in self.ag._uscita], type(self.ag._uscita)()
        return [self.ag.cifra.apri("a", t)[1] for t in testi]

    def collega(self, cid="c1") -> None:
        self.ag.ricevi({"t": "ciao", "cid": cid, "nome": "Peppe"})
        self.entra(True)
        self.usciti()

    def entra(self, ok: bool, **altro) -> None:
        """La risposta della guida a chi vuole entrare, come la scrive lei."""
        o = self.ag.ospite
        if not o:                   # è già dentro
            return
        self.ag.risposta(dict({"tipo": "accesso", "ok": ok, "rid": o["rid"],
                               "impronta": self.ha.impronta(o["rid"], o["cid"], o["nome"])}, **altro))

    def risposta(self, si: bool, **altro) -> dict:
        """La risposta della guida alla richiesta di adesso, come la scrive lei. La restituisce."""
        q = self.ag.richiesta
        r = dict({"tipo": "passo", "ok": si, "rid": q["rid"],
                  "impronta": self.ha.impronta(q["rid"], q["passo"], q.get("testo", ""))},
                 **({"parola": "ACCETTO"} if si and q["passo"] == "comandi" else {}))
        r.update(altro)
        self.ag.risposta(r)
        return r


class Permessi(SenzaRete):
    """Che cosa accetta, da chi, e che cosa manda prima e dopo il sì."""

    def test_nothing_before_the_yes(self):
        self.ag.manda({"t": "evento", "testo": "segreto"})
        self.ag.ricevi({"t": "esegui", "cid": "c1", "id": "1", "passo": "registri"})
        self.ag.ricevi({"t": "ciao", "cid": "c1", "nome": "Peppe\x1b[31m"})
        self.ag.ricevi({"t": "esegui", "cid": "c1", "id": "1", "passo": "registri"})
        usciti = self.usciti()
        self.assertEqual([(m["t"], m["stato"]) for m in usciti], [("stato", "chiede")])
        self.assertEqual(self.ag._lavori.qsize(), 0)
        self.assertEqual(self.ag.ospite["nome"], "Peppe[31m")

    def test_refused(self):
        self.ag.ricevi({"t": "ciao", "cid": "c1", "nome": "?"})
        self.entra(False)
        self.assertEqual(self.usciti()[-1]["stato"], "rifiutato")
        self.ag.ricevi({"t": "esegui", "cid": "c1", "id": "1", "passo": "registri"})
        self.assertEqual((self.ag.fase, self.usciti(), self.ag._lavori.qsize()), ("attesa", [], 0))

    def test_yes_is_for_one_console(self):
        self.ag.ricevi({"t": "ciao", "cid": "c1", "nome": "Peppe"})
        self.entra(True, rid="altro")
        self.assertEqual(self.ag.fase, "attesa")
        self.entra(True)
        benvenuto = self.usciti()[-1]
        self.assertEqual((benvenuto["stato"], benvenuto["cid"]), ("collegato", "c1"))
        self.assertIn("hackmate", dict(benvenuto["passi"]))
        self.ag.ricevi({"t": "esegui", "cid": "c2", "id": "1", "passo": "registri"})
        self.assertEqual(self.ag._lavori.qsize(), 0)

    def test_steps_wait_for_the_yes(self):
        self.collega()
        self.ag.ricevi({"t": "esegui", "cid": "c1", "id": "7", "passo": "hackmate"})
        self.assertEqual(self.ag.richiesta["passo"], "hackmate")
        self.assertEqual(self.usciti()[-1]["livello"], "attesa")
        self.ag.ricevi({"t": "esegui", "cid": "c1", "id": "8", "passo": "riavvia"})      # una alla volta
        self.assertEqual((self.ag.richiesta["id"], self.usciti()[-1]["livello"]), ("7", "errore"))
        self.risposta(False)
        self.assertEqual((self.ag.richiesta, self.usciti()[-1]["livello"]), ({}, "errore"))
        self.hs.write(self.ha.STRUMENTO, "HackMate\n")
        self.ag.ricevi({"t": "esegui", "cid": "c1", "id": "9", "passo": "vai-internet"})
        self.assertEqual((self.ag.richiesta, self.usciti()[-1]["livello"]), ({}, "errore"))

    def chiedi(self, passo: str, id_: str = "1") -> dict:
        self.ag.ricevi({"t": "esegui", "cid": "c1", "id": id_, "passo": passo})
        return dict(self.ag.richiesta)

    def test_the_number_of_a_request_is_never_the_console_s(self):
        """Lo stesso id (o nessuno) due volte: due richieste diverse, e il sì di una non vale per l'altra."""
        self.collega()
        for id_ in ("7", ""):
            prima = self.chiedi("vai-internet", id_)
            si = self.risposta(True)
            dopo = self.chiedi("comandi", id_)
            self.assertNotEqual(prima["rid"], dopo["rid"])
            self.assertGreaterEqual(len(dopo["rid"]), 32)
            self.ag.risposta(dict(si, parola="ACCETTO"))
            self.assertEqual((self.ag.comandi, self.ag.richiesta["passo"]), (False, "comandi"), "ignorata")
            self.risposta(False)
        self.ag.ricevi({"t": "ciao", "cid": "c2", "nome": "Uno"})
        uno = dict(self.ag.ospite)
        self.entra(False)
        self.ag.ricevi({"t": "ciao", "cid": "c2", "nome": "Due"})
        self.ag.risposta({"tipo": "accesso", "ok": True, "rid": uno["rid"], "impronta": self.ha.impronta(uno["rid"], "c2", "Uno")})
        self.assertEqual((self.ag.cid, self.ag.ospite["nome"]), ("c1", "Due"))

    def test_an_expired_request_cannot_be_accepted(self):
        self.collega()
        self.chiedi("vai-internet")
        vecchia = dict(self.ag.richiesta)
        self.ag.richiesta["scade"] = time.monotonic() - 1
        self.usciti()
        self.ag.risposta({"tipo": "passo", "ok": True, "rid": vecchia["rid"],
                          "impronta": self.ha.impronta(vecchia["rid"], "vai-internet", "")})
        self.assertEqual([(m["livello"], m["id"]) for m in self.usciti()], [("errore", "1")])
        self.assertEqual(self.ag.richiesta, {})

    def test_the_yes_is_for_what_was_on_the_screen(self):
        """Un sì calcolato su un altro passo, su un altro testo o senza impronta è un no."""
        self.collega()
        for altro in ({"impronta": ""}, {"impronta": None}, {"ok": 1}, {"ok": "si"}):
            self.chiedi("comandi")
            self.risposta(True, **altro)
            self.assertEqual((self.ag.comandi, self.ag.richiesta), (False, {}), altro)
        rid = self.chiedi("comandi")["rid"]
        self.risposta(True, impronta=self.ha.impronta(rid, "vai-internet", ""))
        self.assertFalse(self.ag.comandi)

    def test_the_word_is_checked_here_too(self):
        self.collega()
        for parola in (None, "", "accetto", "SI", True):
            self.chiedi("comandi")
            self.risposta(True, parola=parola)
            self.assertFalse(self.ag.comandi, parola)
        self.chiedi("comandi")
        self.risposta(True, parola="ACCEPT")
        self.assertTrue(self.ag.comandi)
        self.ag.spegni_comandi("fine prova")

    def test_only_known_requests(self):
        self.collega()
        for passo in ("rm -rf /", "../x", "", "spegni"):
            self.ag.ricevi({"t": "esegui", "cid": "c1", "id": "1", "passo": passo})
            self.assertEqual(self.usciti()[-1]["livello"], "errore")
        self.assertEqual((self.ag.richiesta, self.ag._lavori.qsize()), ({}, 0))
        self.assertEqual(set(self.ha.CONTROLLI), {k for k, _n in self.ha.controlli()})

    def test_outgoing_text_is_cleaned(self):
        self.collega()
        self.ag._privati = ["SERIALE99"]
        self.ag.manda({"t": "evento", "testo": "x", "dettagli": "disco SERIALE99 su 10.1.2.3"})
        self.assertEqual(self.usciti()[-1]["dettagli"], "disco [privato] su [ip]")

    def test_lists_keep_their_identifiers_even_if_one_is_a_private_word(self):
        """Visto su un PC vero: tra i valori privati c'era «anathema» e la console rimandava indietro «[privato]»."""
        self.ha.valori_privati = lambda: ["anathema"]
        self.collega()
        self.ag._privati = ["anathema"]
        self.ag._presentati()
        m = self.usciti()[-1]
        self.assertIn("anathema", [k for k, _n in m["controlli"]])
        self.assertIn("schermata-anathema", [k for k, _n in m["passi"]])
        for passo in ("anathema", "schermata-anathema"):
            self.assertIn(passo, [k for k, _n in m["controlli"] + m["passi"]])
            self.ag.ricevi({"t": "esegui", "cid": "c1", "id": passo, "passo": passo})
            esito = self.usciti()[-1]
            self.assertEqual((esito["passo"], esito["livello"] in ("corso", "attesa")), (passo, True), esito)
        self.ag.manda({"t": "evento", "testo": "utente anathema", "dettagli": ""})
        self.assertEqual(self.usciti()[-1]["testo"], "utente [privato]", "i testi si puliscono come prima")

    def test_identifiers_of_the_console_come_back_untouched(self):
        """La console riconosce le risposte da questi: sono UUID, che nel testo invece si tolgono."""
        cid, id_ = "0b3e08de-f150-4adf-856c-bd8cabec4b45", "1f3e08de-f150-4adf-856c-bd8cabec4b46"
        self.ag.ricevi({"t": "ciao", "cid": cid, "nome": "Peppe"})
        self.entra(True)
        self.assertEqual({m["cid"] for m in self.usciti()}, {cid})
        self.ag.ricevi({"t": "esegui", "cid": cid, "id": id_, "passo": "registri"})
        self.assertEqual(self.usciti()[-1]["id"], id_)

    def test_huge_details_fit(self):
        self.collega()
        self.ag.manda({"t": "evento", "testo": "x", "dettagli": os.urandom(600_000).hex()})
        self.assertLessEqual(len(self.ag._uscita[-1][1]), self.rete.MAX_MESSAGGIO)


class ControlloCompleto(SenzaRete):
    """Spento finché non lo accetta chi è davanti al computer, e solo mentre i comandi si vedono."""

    def aspetta(self, id_: str, secondi: float = 10) -> dict:
        scade = time.time() + secondi
        while time.time() < scade:
            for m in self.usciti():
                self.visti.append(m)
            finiti = [m for m in self.visti if m.get("id") == id_ and m["t"] == "esito" and m["livello"] in ("ok", "errore")]
            if finiti:
                return finiti[-1]
            time.sleep(0.05)
        self.fail(f"nessun esito per {id_}: {self.visti}")

    def accendi(self) -> None:
        self.visti = []
        self.collega()
        self.ag.ricevi({"t": "esegui", "cid": "c1", "id": "cc", "passo": "comandi"})
        self.assertFalse(self.ag.comandi)
        self.risposta(True)
        self.ha.mostra()
        self.assertTrue(self.ag.comandi)
        self.addCleanup(self.ag.spegni_comandi, "fine prova")

    def comando(self, testo: str, id_: str = "k", cid: str = "c1") -> None:
        self.ag.ricevi({"t": "comando", "cid": cid, "id": id_, "testo": testo})

    def test_off_by_default(self):
        self.visti = []
        self.collega()
        prova = self.dir / "non-deve-esserci"
        self.comando(f"echo x > '{prova.as_posix()}'")
        self.assertIn("spento", self.aspetta("k")["testo"])
        self.ag.ricevi({"t": "prendi", "cid": "c1", "id": "f", "percorso": str(self.dir / "hml-guide.log")})
        self.assertIn("spento", self.aspetta("f")["testo"])
        self.ag.ricevi({"t": "esegui", "cid": "c1", "id": "cc", "passo": "comandi"})
        self.risposta(False)
        self.comando(f"echo x > '{prova.as_posix()}'", "k2")
        self.assertEqual(self.aspetta("k2")["livello"], "errore")
        self.assertFalse(prova.exists())

    def test_command_and_answer(self):
        self.accendi()
        self.comando("echo ciao 10.0.0.1; exit 3")
        esito = self.aspetta("k")
        self.assertEqual((esito["livello"], esito["dettagli"]), ("errore", "ciao [ip]\n"))
        self.assertIn("3", esito["testo"])
        voce = self.ag.voci[-1]
        self.assertEqual((voce["testo"], voce["uscita"]), ("echo ciao 10.0.0.1; exit 3", "ciao 10.0.0.1\n"))

    def test_only_while_visible(self):
        self.accendi()
        self.ha.VISTA.unlink()
        self.comando("echo ciao")
        self.assertEqual(self.aspetta("k")["livello"], "errore")
        self.ag._controlla_vista()
        self.assertTrue(self.ag.comandi)                    # appena acceso: il riquadro sta arrivando
        self.ag._acceso -= 60
        self.ag._controlla_vista()
        self.assertFalse(self.ag.comandi)

    def test_dangerous_ones_ask_again(self):
        self.accendi()
        prova = self.dir / "rm-prova"
        prova.write_text("x")
        testo = f"rm '{prova.as_posix()}'"
        self.comando(testo)
        self.assertEqual((self.ag.richiesta["passo"], self.ag.richiesta["testo"]), ("comando", testo))
        self.risposta(False)
        self.assertTrue(prova.exists())
        self.comando(testo, "k2")
        self.risposta(True)
        self.assertEqual(self.aspetta("k2")["livello"], "ok")
        self.assertFalse(prova.exists())
        self.comando(testo, "k3")
        self.ag.spegni_comandi("prova")
        self.assertEqual(self.ag.richiesta, {})             # la domanda rimasta aperta non vale più

    def test_the_yes_is_for_that_command(self):
        self.accendi()
        prova = self.dir / "resta"
        prova.write_text("x")
        self.comando(f"rm '{prova.as_posix()}'")
        rid = self.ag.richiesta["rid"]
        self.risposta(True, impronta=self.ha.impronta(rid, "comando", "rm /altro"))
        self.assertEqual((self.aspetta("k")["livello"], self.ag.voci, prova.exists()), ("errore", [], True))

    def test_what_counts_as_dangerous(self):
        from hmlcomandi import pericoloso, testo_valido
        for si in ("dd if=/dev/zero of=x", "mkfs.vfat x", "echo 1 >/dev/sda", "r'm' -rf /mnt", "a; reboot", "find / -delete",
                   "sgdisk -Z x", "ls\nwipefs -a x", "/sbin/fdisk -l", "efibootmgr", "echo b > /proc/sysrq-trigger"):
            self.assertTrue(pericoloso(si), si)
        for no in ("lsblk", "dmesg | tail", "lspci -nnvv -s 02.0", "cat /etc/issue", "add x", "cat form.txt", "ls -la"):
            self.assertFalse(pericoloso(no), no)
        for no in ("", "  ", "ls \u202e x", "ls\x1b[2J", "echo a\u200bb", "x" * 5000):
            self.assertEqual(testo_valido(no), "", repr(no))

    def test_the_view_file_is_never_half_written(self):
        """La guida lo riscrive ogni secondo: chi legge in quell'istante trova sempre un'ora intera."""
        self.ha.mostra()
        viste, scrivi = [], Path.write_text

        def a_meta(path, testo, *a, **k):
            scrivi(path, "", *a, **k)                       # il file è appena stato troncato
            viste.append(self.ha._in_vista())
            return scrivi(path, testo, *a, **k)

        with mock.patch.object(Path, "write_text", a_meta):
            self.ha.mostra()
        self.assertEqual((viste, self.ha._in_vista()), ([True], True))
        self.assertEqual([p.name for p in self.ha.VISTA.parent.glob("vista*")], ["vista"])

    def test_nothing_runs_under_an_open_question(self):
        self.accendi()
        self.ag.ricevi({"t": "ciao", "cid": "c2", "nome": "Altro"})
        self.comando("echo coperto")
        self.assertEqual((self.aspetta("k")["livello"], self.ag.voci), ("errore", []))
        self.entra(False)
        self.comando("echo visto", "k2")
        self.assertEqual(self.aspetta("k2")["livello"], "ok")

    def test_without_a_group_it_is_written_down(self):
        import hmlcomandi
        for c_e in (False, True):
            with mock.patch.object(hmlcomandi, "prepara_gruppo", lambda c_e=c_e: c_e), \
                    mock.patch("sys.stderr", io.StringIO()) as registro:
                self.accendi()
                self.ha.ATTIVA.write_text("1")
                self.ag.scrivi_stato()
                self.ag.spegni_comandi("fine")
            self.assertEqual("cgroup non disponibile" in registro.getvalue(), not c_e)
            self.assertIs(self.ha.stato()["comandi"]["gruppo"], c_e)

    def test_only_text_that_can_be_seen(self):
        from hmlcomandi import lungo, testo_valido
        for si in ("ls", "for f in *; do\n\techo \"$f\"\ndone", "echo 'perché è così' €", "a\n\nb", "x" + " " * 16 + "y",
                   "\n\n ls \n\n"):
            self.assertEqual(testo_valido(si), si.strip(), repr(si))
        for no in ("ls" + "\n" * 300 + "id", "a\n\n\nb", "a\n \n\t\nb", "ls" + " " * 17 + "; id", "ls\t\t\t\t\t; id", "ls\x0bid",
                   *(f"ls{chr(c)}id" for c in (0x34F, 0xFE0F, 0x2800, 0x3164, 0x115F, 0x1160, 0xFFA0, 0x17B4, 0xA0, 0xAD, 0x200B,
                                             0x202E, 0x2028, 0x2060, 0x3000, 0xE0020, 0x0430, 0x85, 0x0D))):
            self.assertEqual(testo_valido(no), "", ascii(no))
        self.assertTrue(lungo("a\n" * 10 + "a") and lungo("x" * 601))
        self.assertFalse(lungo("a\n" * 9 + "a") or lungo("x" * 600))

    def test_a_long_one_is_shown_whole_before_it_runs(self):
        self.accendi()
        testo = "\n".join(f"echo {i}" for i in range(30))
        self.comando(testo)
        self.assertEqual((self.ag.richiesta["testo"], self.ag.voci), (testo, []))
        self.risposta(True)
        self.assertEqual(self.aspetta("k")["livello"], "ok")

    def test_the_real_path_of_a_file_is_shown(self):
        self.accendi()
        vero = Path(os.path.realpath(self.dir)) / "vero.txt"
        vero.write_text("x")
        (self.dir / "sotto").mkdir()
        giro = str(self.dir / "sotto" / ".." / "vero.txt")
        self.ag.ricevi({"t": "prendi", "cid": "c1", "id": "g", "percorso": giro})
        self.assertEqual(self.aspetta("g")["livello"], "ok")
        self.assertIn(str(vero), self.ag.voci[-1]["testo"])
        self.assertNotIn("..", self.ag.voci[-1]["testo"])
        quante = len(self.ag.voci)
        for i, no in enumerate((str(vero) + "\u3164", "vero.txt", str(vero) + "\n", str(self.dir / ("x" + " " * 40 + "y")))):
            self.ag.ricevi({"t": "prendi", "cid": "c1", "id": f"n{i}", "percorso": no})
            self.assertEqual(self.aspetta(f"n{i}")["livello"], "errore", ascii(no))
        self.assertEqual(len(self.ag.voci), quante)

    @unittest.skipIf(os.name == "nt", "servono i collegamenti di Linux")
    def test_links_show_where_they_go(self):
        import hmlcomandi
        self.accendi()
        vero = Path(os.path.realpath(self.dir)) / "vero.txt"
        vero.write_text("x")
        (self.dir / "innocuo.txt").symlink_to(vero)
        self.ag.ricevi({"t": "prendi", "cid": "c1", "id": "l", "percorso": str(self.dir / "innocuo.txt")})
        self.assertEqual(self.aspetta("l")["livello"], "ok")
        self.assertTrue(self.ag.voci[-1]["testo"].endswith(str(vero)), self.ag.voci[-1])
        os.mkfifo(self.dir / "tubo")
        for no in (vero.parent / "innocuo.txt", vero.parent / "tubo", vero.parent):
            with self.assertRaises((ValueError, OSError)):
                hmlcomandi.leggi_file(str(no))

    def test_who_and_when_it_ends(self):
        self.accendi()
        self.comando("echo x", cid="c2")
        self.assertEqual(self.ag.voci, [])
        self.ag.ricevi({"t": "esegui", "cid": "c1", "id": "p", "passo": "vai-internet"})
        self.risposta(True)
        self.assertFalse(self.ag.comandi)                   # si apre un altro passo: il riquadro non c'è più
        for fine in (lambda: self.ag.risposta({"tipo": "comandi-fine"}), lambda: self.ag.ricevi({"t": "fine-comandi", "cid": "c1"}),
                     lambda: self.ag.ricevi({"t": "fine", "cid": "c1"})):
            self.accendi()
            fine()
            self.assertFalse(self.ag.comandi)

    def test_killed_from_outside_keeps_the_reason(self):
        """F10 uccide il processo da un altro filo: l'esito deve dire perché, non un codice -9."""
        from unittest import mock
        import hmlcomandi

        class Ucciso:
            returncode, pid = -9, 0

            def __init__(self, *_a, **_k):
                r, w = os.pipe()
                os.close(w)
                self.stdout = os.fdopen(r, "rb")

            def poll(self):
                return -9

        with mock.patch.object(hmlcomandi.subprocess, "Popen", Ucciso):
            self.assertEqual(hmlcomandi.esegui("x", lambda: "interrotto"), (None, "", "interrotto"))
            self.assertEqual(hmlcomandi.esegui("x", lambda: ""), (-9, "", ""))

    @unittest.skipIf(os.name == "nt", "servono i processi di Linux")
    def test_everything_stops(self):
        self.accendi()
        segno = self.dir / "vivo"
        self.comando(f"(while :; do date +%N > '{segno}'; sleep 0.1; done) & setsid sleep 987 & sleep 987")
        scade = time.time() + 5
        while not segno.exists() and time.time() < scade:
            time.sleep(0.05)
        self.assertTrue(segno.exists())
        self.ag.spegni_comandi("basta")
        esito = self.aspetta("k")
        self.assertEqual((esito["livello"], esito["testo"]), ("errore", "basta"))
        time.sleep(0.3)
        prima = segno.read_text()
        time.sleep(0.5)
        self.assertEqual(segno.read_text(), prima)
        import hmlcomandi
        self.assertEqual(hmlcomandi.spegni_tutto(), 0)

    @unittest.skipIf(os.name == "nt", "servono i processi di Linux")
    def test_commands_are_born_in_their_group(self):
        """Un gruppo finto: il comando ci entra prima di partire e lo spegnimento lo ferma tutto insieme."""
        import hmlcomandi as hc
        self.assertEqual(hc.GRUPPO.parent.parent, self.dir)
        hc.GRUPPO.mkdir(parents=True)
        (hc.GRUPPO / "cgroup.procs").write_text("")
        self.assertEqual(hc.esegui("echo \"$0 'uno' $(cat '%s')\"; exit 4" % (hc.GRUPPO / "cgroup.procs"), lambda: "")[:2],
                         (4, f"{shutil.which('sh')} 'uno' 0\n"))
        (hc.GRUPPO / "cgroup.procs").write_text("")
        hc.spegni_tutto()
        self.assertEqual((hc.GRUPPO / "cgroup.kill").read_text(), "1")

    @unittest.skipUnless(os.environ.get("GITHUB_ACTIONS") and shutil.which("sudo"), "serve essere root su una macchina di prova")
    def test_a_child_that_hides_is_stopped_too(self):
        """Da root, con il kernel vero: un figlio in un'altra sessione e con l'ambiente vuoto si ferma lo stesso."""
        prova = """
import subprocess, sys, time
import hmlcomandi as hc
hc.esegui("setsid env -i /bin/sleep 98765 >/dev/null 2>&1 & sleep 0.5", lambda: "")
vivi = lambda: subprocess.run(["pgrep", "-fx", "/bin/sleep 98765"], capture_output=True, text=True).stdout.split()
prima = vivi(); hc.spegni_tutto(); time.sleep(0.5)
print(hc.prepara_gruppo(), len(prima), len(vivi()))
subprocess.run(["umount", str(hc.GRUPPI)])
"""
        out = subprocess.run(["sudo", "env", f"PYTHONPATH={LIB}", f"HML_RUN={self.dir}/r", sys.executable, "-c", prova],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.stdout.split(), ["True", "1", "0"], out.stderr)
        subprocess.run(["sudo", "rm", "-rf", f"{self.dir}/r"], check=False)

    @unittest.skipIf(os.name == "nt", "servono i processi di Linux")
    def test_stop_button(self):
        self.accendi()
        self.comando("echo prima; sleep 987")
        time.sleep(0.5)
        self.comando("echo altro", "k2")
        self.assertIn("in corso", self.aspetta("k2")["testo"])
        self.ag.ricevi({"t": "ferma-comando", "cid": "c1"})
        self.assertEqual(self.aspetta("k")["dettagli"], "prima\n")
        self.assertTrue(self.ag.comandi)

    def test_files(self):
        self.accendi()
        dati = random.Random(1).randbytes(400_000)
        (self.dir / "tabella.bin").write_bytes(dati)
        self.ag.ricevi({"t": "prendi", "cid": "c1", "id": "f", "percorso": str(self.dir / "tabella.bin")})
        self.assertEqual(self.aspetta("f")["livello"], "ok")
        pezzi = [m for m in self.visti if m["t"] == "file"]
        self.assertEqual([(m["parte"], m["parti"]) for m in pezzi], [(0, 3), (1, 3), (2, 3)])
        self.assertEqual(b"".join(base64.b64decode(m["b64"]) for m in pezzi), dati)
        self.assertEqual({m["sha256"] for m in pezzi}, {hashlib.sha256(dati).hexdigest()})
        for i, no in enumerate(("relativo", str(self.dir), str(self.dir / "manca"))):
            self.ag.ricevi({"t": "prendi", "cid": "c1", "id": f"no{i}", "percorso": no})
            self.assertEqual(self.aspetta(f"no{i}")["livello"], "errore", no)

    def test_report_archive(self):
        import io
        import tarfile
        self.accendi()
        for nome in ("report/facts.json", "report/acpi/DSDT.aml", "report/acpi/MSDM.aml", "report/dmi/DMI.bin", "anathema/a.txt"):
            (self.dir / nome).parent.mkdir(parents=True, exist_ok=True)
            (self.dir / nome).write_bytes(b"x")
        self.hs.log("router 10.0.0.1")
        self.ag.ricevi({"t": "prendi", "cid": "c1", "id": "r", "percorso": "rapporto"})
        self.assertEqual(self.aspetta("r")["livello"], "ok", self.visti)
        dati = b"".join(base64.b64decode(m["b64"]) for m in self.visti if m["t"] == "file")
        with tarfile.open(fileobj=io.BytesIO(dati)) as tar:
            nomi = {n.removeprefix("rapporto/") for n in tar.getnames()}
            registro = tar.extractfile("rapporto/registri/hml-guide.log").read().decode()
        self.assertTrue({"report/facts.json", "report/acpi/DSDT.aml", "anathema/a.txt"} <= nomi, nomi)
        self.assertFalse({n for n in nomi if "MSDM" in n or "DMI" in n})
        self.assertIn("router [ip]", registro)


class Osserva(Base):
    def test_events(self):
        visti = []
        o = self.ha.Osservatore(visti.append)
        self.hs.log("riga vecchia")
        self.hs.save_state({"step": 0})
        o.guarda()
        self.assertEqual([(m["t"], m.get("nome")) for m in visti], [("registro", "hml-guide.log")])
        visti.clear()
        self.hs.save_state({"step": 3, "target": {"dev": "/dev/sdb", "model": "SanDisk"}})
        self.hs.write(self.ha.STRUMENTO, "HackMate\n")
        self.hs.write(self.dir / "hackmate-rc", "1\n")
        self.hs.write(self.ha.SCHERMO, "Building EFI")
        with open(self.dir / "hml-guide.log", "ab") as fh:
            fh.write(b"10%\r50%\r100%\nmezza")
        o.guarda()
        testi = " | ".join(m.get("testo", "") for m in visti)
        for atteso in ("Chiavetta", "SanDisk", "HackMate", "errore 1"):
            self.assertIn(atteso, testi)
        self.assertEqual([m["righe"] for m in visti if m["t"] == "registro"], [["100%"]])
        self.assertEqual([m["testo"] for m in visti if m["t"] == "schermo"], ["Building EFI"])
        visti.clear()
        o.guarda()
        self.assertEqual(visti, [])

    def test_boot_logs(self):
        efi = self.dir / "efi"
        (efi / "EFI/OC").mkdir(parents=True)
        for i, nome in enumerate(("opencore-1.txt", "EFI/OC/opencore-2.txt", "panic-3.txt", "documento.txt")):
            (efi / nome).write_text(nome)
            os.utime(efi / nome, (i + 1, i + 1))
        self.assertEqual([f.name for f in self.ha.registri_avvio(efi)], ["panic-3.txt", "opencore-2.txt", "opencore-1.txt"])

    def test_address_from_the_iso(self):
        self.assertEqual(self.ha.indirizzo(), "")
        (self.dir / "assistenza.conf").write_text("HML_ASSIST_URL='https://esempio.it/assistenza'\n")
        self.assertEqual(self.ha.indirizzo(), "https://esempio.it/assistenza/")
        self.assertFalse(self.ha.imposta_indirizzo("http://altro.it"))
        self.assertTrue(self.ha.imposta_indirizzo("altro.it/x"))
        self.assertEqual(self.ha.indirizzo(), "https://altro.it/x/")


class Giro(Base):
    """L'agente vero e una console finta che si parlano attraverso il portalino."""

    def portalino(self) -> str:
        server = portalino_finto.crea()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_address[1]}/"

    def test_whole_conversation(self):
        import threading
        ha = self.ha
        ha.PAUSA = ha.PAUSA_ATTESA = 0.2
        ha.CONTROLLI["kernel"] = lambda: ("avviso", "2 righe", "usb 1-1: reset da 10.0.0.9")
        ha.CONTROLLI["dischi"] = lambda: 1 / 0
        url = self.portalino()
        ag = ha.Agente(url, CODICE)
        filo = threading.Thread(target=ag.gira, daemon=True)
        filo.start()
        cifra = self.rete.Cifra(CODICE)
        console = self.rete.Portalino(url, cifra.sessione)
        numero, da, visti = [100], [0], []

        def manda(**m):
            numero[0] += 1
            testo = cifra.chiudi("c", numero[0], dict(m, cid="c1"))
            console.scrivi("c", [testo, testo])                 # ripetuto: deve valere una volta sola

        def aspetta(cosa, secondi=15):
            scade = time.time() + secondi
            while time.time() < scade:
                righe, da[0] = console.leggi("a", da[0])
                visti.extend(cifra.apri("a", r)[1] for r in righe)
                trovati = [m for m in visti if cosa(m)]
                if trovati:
                    return trovati[0]
                time.sleep(0.1)
            self.fail(f"non arrivato; visti {len(visti)}: {visti[-8:]}"[:3000])

        scade = time.time() + 10
        while time.time() < scade:                              # la casella nasce quando l'agente si presenta
            try:
                manda(t="ciao", nome="Peppe")
                break
            except self.rete.ErroreRete:
                time.sleep(0.1)
        aspetta(lambda m: m.get("stato") == "chiede")
        scade = time.time() + 5                                 # la guida lo legge da qui
        while json.loads(ha.STATO.read_text(encoding="utf-8"))["fase"] != "chiede" and time.time() < scade:
            time.sleep(0.1)
        ospite = json.loads(ha.STATO.read_text(encoding="utf-8"))["ospite"]
        self.assertEqual((ospite["cid"], ospite["nome"]), ("c1", "Peppe"))
        ha.rispondi(tipo="accesso", ok=True, rid=ospite["rid"], impronta=ha.impronta(ospite["rid"], "c1", "Peppe"))
        aspetta(lambda m: m.get("stato") == "collegato")
        manda(t="esegui", id="k", passo="kernel")
        self.assertEqual(aspetta(lambda m: m.get("livello") == "avviso" and m.get("id") == "k")["dettagli"],
                         "usb 1-1: reset da [ip]")
        manda(t="esegui", id="d", passo="dischi")
        self.assertIn("ZeroDivisionError", aspetta(lambda m: m.get("livello") == "errore" and m.get("id") == "d")["testo"])
        manda(t="esegui", id="p", passo="vai-internet")
        aspetta(lambda m: m.get("livello") == "attesa")
        scade = time.time() + 5
        while not (richiesta := json.loads(ha.STATO.read_text(encoding="utf-8"))["richiesta"]) and time.time() < scade:
            time.sleep(0.1)
        ha.rispondi(tipo="passo", ok=True, rid=richiesta["rid"], impronta=ha.impronta(richiesta["rid"], "vai-internet", ""))
        aspetta(lambda m: m.get("livello") == "ok" and m.get("id") == "p")
        manda(t="scrivi", testo="prova la porta USB dietro")
        scade = time.time() + 5
        while not ag.messaggi and time.time() < scade:
            time.sleep(0.1)
        self.assertEqual([m["testo"] for m in ag.messaggi], ["prova la porta USB dietro"])
        ha.rispondi(tipo="fine")
        aspetta(lambda m: m.get("stato") == "fine")
        chiavi = [json.dumps(m, sort_keys=True) for m in visti if m["t"] == "esito"]
        self.assertEqual(len(chiavi), len(set(chiavi)))         # ogni messaggio spedito una volta sola
        filo.join(5)
        self.assertFalse(filo.is_alive())


@unittest.skipUnless(shutil.which("php"), "PHP non installato")
class ColPortalinoVero(Giro):
    def portalino(self) -> str:
        cartella = self.dir / "sito"
        shutil.copytree(PAGINE, cartella)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            porta = s.getsockname()[1]
        proc = subprocess.Popen(["php", "-S", f"127.0.0.1:{porta}", "-t", str(cartella)], stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.terminate)
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", porta), 0.2).close()
                break
            except OSError:
                time.sleep(0.05)
        self.sito = cartella
        return f"http://127.0.0.1:{porta}/"

    def test_mailbox_rules(self):
        url = self.portalino()
        p = self.rete.Portalino(url, "a" * 32)

        def rifiuto(cosa, *args):
            with self.assertRaises(self.rete.ErroreRete) as ctx:
                cosa(*args)
            return ctx.exception.codice

        self.assertEqual(rifiuto(p.leggi, "a", 0), "sessione-sconosciuta")
        p.apri()
        p.apri()
        p.scrivi("a", ["QUJD", "REVG"])
        righe, fine = p.leggi("a", 0)
        self.assertEqual(righe, ["QUJD", "REVG"])
        self.assertEqual(p.leggi("a", fine), ([], fine))
        self.assertEqual(p.leggi("c", 0)[0], [])
        p.scrivi("a", ["R0hJ"])
        self.assertEqual(p.leggi("a", fine)[0], ["R0hJ"])
        for cattivo in ("<?php echo 1;", "", "A\r"):
            self.assertEqual(rifiuto(p.scrivi, "a", [cattivo]), "messaggio-non-valido")
        self.assertEqual(rifiuto(p.scrivi, "a", ["A" * 300_001]), "messaggio-non-valido")
        self.assertEqual(rifiuto(p.scrivi, "x", ["QUJD"]), "casella-non-valida")
        self.assertEqual(rifiuto(self.rete.Portalino(url, "../../etc/passwd").apri), "sessione-non-valida")
        import urllib.request
        with urllib.request.urlopen(url + "hml-dati/" + "a" * 32 + "-a.php") as r:
            self.assertEqual(r.read(), b"")                     # aperti dal browser i file non mostrano niente
        with urllib.request.urlopen(url + "api.php") as r:
            self.assertEqual(json.load(r)["cartella"], "scrivibile")
        for i in range(29):
            self.rete.Portalino(url, f"{i:032x}").apri()
        self.assertEqual(rifiuto(self.rete.Portalino(url, "b" * 32).apri), "troppe-sessioni")
        vecchio = time.time() - 3 * 3600
        for f in (self.sito / "hml-dati").glob("0*.php"):       # mai usate da tre ore: fanno posto
            os.utime(f, (vecchio, vecchio))
        self.rete.Portalino(url, "b" * 32).apri()
        p.elimina()
        self.assertEqual(rifiuto(p.leggi, "a", 0), "sessione-sconosciuta")


class CopiaSchermo(unittest.TestCase):
    def schermo(self, *pezzi, righe=5, colonne=20):
        from hmlschermo import Schermo
        s = Schermo(righe, colonne)
        for p in pezzi:
            s.scrivi(p)
        return s.testo()

    def test_text_and_cursor(self):
        self.assertEqual(self.schermo("ciao\r\nmondo"), "ciao\nmondo")
        self.assertEqual(self.schermo("\x1b[2;3H\x1b[1;31mOK\x1b[0m\x1b[1;1Hx"), "x\n  OK")
        self.assertEqual(self.schermo("abc\x1b[2D-\x1b[K"), "a-")
        self.assertEqual(self.schermo("vecchio\x1b[?1049h\x1b[Hnuovo"), "nuovo")
        self.assertEqual(self.schermo("a\x1b]0;titolo\x07b\x1b(Bc\x1b[?2026$pd"), "abcd")

    def test_sequences_cut_in_half(self):
        intera = "\x1b[2;3H\x1b[38;2;1;2;3mOK\x1b]0;t\x1b\\!"
        for taglio in range(1, len(intera)):
            self.assertEqual(self.schermo(intera[:taglio], intera[taglio:]), "\n  OK!", taglio)

    def test_scroll_and_wrap(self):
        self.assertEqual(self.schermo("1\r\n2\r\n3\r\n4", righe=3), "2\n3\n4")
        self.assertEqual(self.schermo("abcdef", colonne=4), "abcd\nef")
        self.assertEqual(self.schermo("1\r\n2\r\n3\x1b[1;2r\x1b[2;1H\n", righe=3), "2\n\n3")
        self.assertEqual(self.schermo("漢字ok"), "漢字ok")

    def test_random_bytes_do_not_break_it(self):
        import random
        caso = random.Random(1)
        for _ in range(300):
            self.schermo("".join(caso.choice("\x1b[]0;19?HJKLMPSTXrm@\n\ré漢ab ") for _ in range(120)))

    @unittest.skipIf(os.name == "nt", "serve un terminale Unix")
    def test_wrapper_passes_everything_through(self):
        import pty
        with tempfile.TemporaryDirectory() as d:
            file = Path(d) / "schermo.txt"
            comando = 'read r; printf "\\033[2J\\033[2;1Hletto %s" "$r"; exit 7'
            pid, capo = pty.fork()
            if pid == 0:
                os.execv(sys.executable, [sys.executable, str(LIB / "hmlschermo.py"), str(file), "sh", "-c", comando])
            time.sleep(0.7)
            os.write(capo, b"ciao\r")
            uscita = b""
            try:
                while pezzo := os.read(capo, 4096):
                    uscita += pezzo
            except OSError:
                pass
            self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), 7)
            self.assertIn(b"letto ciao", uscita)
            self.assertIn("letto ciao", file.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
