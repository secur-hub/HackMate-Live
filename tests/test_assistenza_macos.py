"""HackMate Assistenza per il macOS installato (anathema/nel-disco/assistenza): il motore in perl confrontato con i moduli
della live, e un dialogo intero col portalino finto. Senza perl si salta; il dialogo vuole anche /usr/bin/curl.

Esecuzione: python3 -m unittest tests.test_assistenza_macos
"""

import base64
import inspect
import json
import os
import plistlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "rootfs-overlay/usr/local/lib/hackmate-live"
RADICE = LIB / "anathema/nel-disco/assistenza/radice"
APP = RADICE / "Applications/HackMate Assistenza.app/Contents"
MOTORE = APP / "Resources/motore.pl"
sys.path[:0] = [str(LIB), str(ROOT / "tests")]

import portalino_finto  # noqa: E402
from console_finta import Console  # noqa: E402

CODICE = "ABCD-EFGH-JKMN-2345"
SCRIVE_ROOT = os.environ.get("HML_PROVA_ROOT") == "1"       # solo sulle macchine di GitHub
SBAGLIATA = "1\n<dscl_cmd> DS Error: -14090 (eDSAuthFailed)\nAuthentication for node /Local/Default failed. (-14090, eDSAuthFailed)\n"
DSCL = """#!/bin/sh
# finto, solo per la prova su Linux: /tmp/hml-dscl ha l'uscita nella prima riga e il testo nelle altre
[ "$2" = -read ] && { echo "GroupMembership: root $(id -un)"; exit; }
echo "$3" >> /tmp/hml-dscl-visti; sed 1d /tmp/hml-dscl; exit "$(head -1 /tmp/hml-dscl)"
"""
PERL = "/usr/bin/perl" if sys.platform == "darwin" else shutil.which("perl")

# Righe nella forma vista sul NUC (28/12) e nelle uscite normali di launchd
LAUNCHD = """2026-12-28 09:38:01.000001 (system) <Notice>: BOOT_TIME = 1798450681
2026-12-28 09:38:20.120000 (system/com.apple.cfprefsd.xpc.daemon [88]) <Notice>: exited due to SIGKILL | sent by launchd[1]
2026-12-28 09:38:30.120000 (system/com.apple.finto [90]) <Notice>: exited due to exit(0), ran for 12ms
2026-12-28 09:40:00.500000 (gui/501/com.apple.WindowManager.controls [301]) <Notice>: exited due to SIGILL | sent by exc handler[301], ran for 88ms
2026-12-28 09:41:00.500000 (gui/501/com.apple.WindowManager.controls [322]) <Notice>: exited due to SIGILL | sent by exc handler[322], ran for 90ms
2026-12-28 09:48:36.700000 (system/com.apple.WindowServer [162]) <Notice>: exited due to SIGSEGV | sent by exc handler[162], ran for 619908ms
2026-12-28 09:48:37.000000 (system/com.apple.altro [400]) <Notice>: exited with exit reason (namespace: 6 code: 0x9) - ucciso, ran for 5ms
riga senza ora
"""


def perl(corpo: str, *args: str, dati: str = "", ambiente: dict | None = None, motore: Path = MOTORE) -> str:
    """Esegue corpo dopo aver caricato il motore come libreria."""
    out = subprocess.run([PERL, "-e", "binmode STDOUT, ':raw'; my $m = shift; require $m; " + corpo, motore.as_posix(), *args],
                         input=dati.encode(), capture_output=True, timeout=120, env=dict(os.environ, **(ambiente or {})))
    if out.returncode:
        raise AssertionError(out.stderr.decode("utf-8", "replace"))
    return out.stdout.decode("utf-8")


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="hml-mac-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        os.environ.update(HML_RUN=str(self.dir), HML_GUIDE_LOG=str(self.dir / "g.log"), HML_LOG_DIR=str(self.dir))
        self.addCleanup(lambda: [os.environ.pop(k, None) for k in ("HML_RUN", "HML_GUIDE_LOG", "HML_LOG_DIR")])
        for mod in ("hmlassist", "hmlassist_rete", "hmlcomandi", "hmlanathema", "hmlsys", "hmli18n"):
            sys.modules.pop(mod, None)
        import hmlassist
        import hmlassist_rete
        self.ha, self.rete = hmlassist, hmlassist_rete


class Cartella(unittest.TestCase):
    def test_what_goes_on_the_disk(self):
        file = [f.relative_to(RADICE).as_posix() for f in RADICE.rglob("*") if f.is_file()]
        self.assertTrue(all(f.startswith("Applications/HackMate Assistenza.app/Contents/") for f in file), file)
        self.assertFalse([f for f in file if "Launch" in f])                    # mai in avvio automatico
        for f in RADICE.rglob("*"):
            if f.is_file():
                self.assertNotIn(b"\r", f.read_bytes(), f)
                self.assertNotIn(f.read_bytes()[:4], (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\x7fELF"), f)     # niente binari
        info = plistlib.loads((APP / "Info.plist").read_bytes())
        self.assertTrue((APP / "MacOS" / info["CFBundleExecutable"]).read_bytes().startswith(b"#!/bin/sh\n"))
        self.assertTrue(info["CFBundleExecutable"].endswith(".sh"))             # nel_disco dà 755 ai .sh

    def test_window_runs_the_normal_event_loop(self):
        """Il giro scritto a mano non sentiva né mouse né tastiera, poi non faceva ricomparire la finestra: solo NSApp.run."""
        codice = "\n".join(r.split("//")[0] for r in (APP / "Resources/finestra.js").read_text(encoding="utf-8").split("*/", 1)[1].splitlines())
        self.assertIn("\n  app.run;\n", codice)
        for no in ("nextEvent", "NSEventMask", "makeFirstResponder(null)", "HML_SONDA", "ObjC.super(this)."):      # null è un oggetto NSNull; super può essere sé stessa (KVO)
            self.assertNotIn(no, codice)

    @unittest.skipUnless(shutil.which("node"), "node non installato")
    def test_a_yes_needs_a_gesture_that_started_in_the_active_window(self):
        codice = (APP / "Resources/finestra.js").read_text(encoding="utf-8")
        regola = re.search(r"^function consenso\(ora\) \{\n.*?^\}\n", codice, re.M | re.S).group(0)
        prova = regola + '''
let t = 100000;
const c = consenso(() => t), s = (o) => Object.assign({ attivaDal: 90000, pronta: 95000, acceso: true, domanda: 'q1' }, o);
const caso = (nome, atteso, fai) => { c.vale(s()); t = 100000; const e = fai(); if (e !== atteso) { console.log(nome + ': ' + e); process.exitCode = 1; } };
const clic = (giu, su, sopra = true, dura = 80, ritardo = 0) => { c.premuto(s(giu), sopra); t += dura; c.rilasciato(); t += ritardo; return c.vale(s(su)); };
caso('clic buono', 'si', () => clic());
caso('clic lungo', 'si', () => clic({}, {}, true, 4000));
caso('nessun gesto', 'niente', () => c.vale(s()));
caso('un gesto vale una volta', 'niente', () => { clic(); return c.vale(s()); });
caso('da finestra non attiva', 'no', () => clic({ attivaDal: Infinity }, { attivaDal: 100000 }));
caso('scatto in ritardo da finestra non attiva', 'niente', () => clic({ attivaDal: Infinity }, { attivaDal: 100000 }, true, 80, 1500));
caso('scatto in ritardo di mezzo secondo', 'no', () => clic({ attivaDal: Infinity }, { attivaDal: 100000 }, true, 80, 500));
caso('attiva da poco', 'no', () => clic({ attivaDal: 99700 }, { attivaDal: 99700 }, true, 3000));
caso('scatto in ritardo di un clic buono', 'niente', () => clic({}, {}, true, 80, 1500));
caso('acceso a mouse gia premuto', 'no', () => clic({ acceso: false }, {}, true, 3000));
caso('domanda non ancora leggibile', 'no', () => clic({ pronta: 100500 }, { pronta: 100500 }, true, 3000));
caso('spento prima dello scatto', 'no', () => clic({}, { acceso: false }));
caso('domanda cambiata a mouse premuto', 'no', () => clic({}, { domanda: 'q2' }, true, 3000));
caso('finestra lasciata a mouse premuto', 'no', () => clic({}, { attivaDal: 101000 }, true, 3000));
caso('clic altrove', 'no', () => clic({}, {}, false));
caso('spazio', 'si', () => { c.spazio(s()); return c.vale(s()); });
caso('spazio appena attiva', 'no', () => { c.spazio(s({ attivaDal: 99800 })); return c.vale(s({ attivaDal: 99800 })); });
caso('spazio prima del tempo', 'no', () => { c.spazio(s({ pronta: 100500 })); return c.vale(s({ pronta: 100500 })); });
'''
        out = subprocess.run(["node", "-e", prova], capture_output=True, text=True, timeout=60)
        self.assertEqual((out.returncode, out.stdout + out.stderr), (0, ""))
        # la finestra usa quella regola e nessun'altra; Spazio con Opzione o Controllo passa dalle stesse righe; niente resta sul disco
        self.assertIn("if (come !== 'si') si.state = 0;", codice)
        self.assertEqual(codice.count("gesti.vale("), 1)
        self.assertIn("(k !== 49 && con &", codice)
        self.assertIn("try { saluta(); } finally { $.exit(1); }", codice)
        self.assertRegex(codice, r"finally \{ fm\.removeItemAtPathError\(\$\(cartella\), null\); \}")

    def test_no_door_left_open(self):
        for f in (MOTORE, APP / "Resources/finestra.js"):
            testo = f.read_text(encoding="utf-8")
            for no in ("LISTEN", "listen(", "sudo -S", "-k,", "--insecure", "LaunchAgents/", "LaunchDaemons/", "SMLoginItem"):
                self.assertNotIn(no, testo, f"{f.name}: {no}")


class EsitiObbligatori(unittest.TestCase):
    """La prova in macOS 27 che non arriva in fondo è rossa: la 52431283664 era verde senza aver premuto un pulsante."""

    def test_missing_or_refused_is_a_failure(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("esiti", Path(__file__).resolve().parent.parent / "tools/ricerca-desktop/assistenza/esiti.py")
        esiti = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(esiti)
        tutti = "".join(f"HMLASSIST ESITO {n} SI\r\n" for n in esiti.OBBLIGATORI)
        self.assertEqual(esiti.mancanti(tutti), [])
        self.assertEqual(esiti.mancanti(tutti + "ESITO collega-col-mouse NO\n"), [("collega-col-mouse", "NO")])
        self.assertEqual(esiti.mancanti(tutti.replace("ESITO caduta-ferma-tutto SI", "")), [("caduta-ferma-tutto", "mai provato")])
        self.assertEqual(len(esiti.mancanti("")), len(esiti.OBBLIGATORI))
        # divisa in due macchine non si perde nessun controllo, e a una metà non si chiede quello dell'altra
        self.assertEqual(set(esiti.obbligatori("ingresso")) | set(esiti.obbligatori("caduta")), set(esiti.OBBLIGATORI))
        self.assertNotIn("caduta-ferma-tutto", esiti.obbligatori("ingresso"))
        self.assertNotIn("collega-col-mouse", esiti.obbligatori("caduta"))


def schermata(*righe) -> list:
    """Quello che dà la lettura dello schermo: (parola, riga, x, y). Una riga è (x di sinistra, y, testo); 7 punti a lettera."""
    fuori = []
    for n, (x, y, testo) in enumerate(righe):
        for t in testo.split():
            fuori.append((t, (n, 1, 1), x + len(t) * 3.5, y + len(t) % 3 - 1))
            x += len(t) * 7 + 7
    return fuori


class Pulsanti(unittest.TestCase):
    """La prova preme il pulsante e non la stessa parola in un titolo o in una domanda (run 52566877379: «entrare» del titolo)."""

    SOTTO = {"it": (300, 680, "Interrompi tutto Salva un rapporto"), "en": (300, 680, "Stop everything Save a report")}
    CHIEDE = {
        "it": [(570, 52, "HackMate Assistenza"), (300, 100, "Qualcuno chiede di entrare"), (300, 128, "Di' questo codice alla persona che ti aiuta"),
               (300, 195, "«Prova B» vuole collegarsi a questo Mac. Lo conosci e lo aspettavi?"), (316, 225, "Fai entrare"), (430, 225, "Rifiuta"),
               (300, 262, "Che cosa succede"), (300, 285, "18:26:39 Collegamento acceso: aspetto chi ti aiuta"), (300, 301, "18:27:11 Chiede di entrare: Prova B"),
               (1170, 225, "HackMate Assistenza"), SOTTO["it"]],
        "en": [(570, 52, "HackMate Assistenza"), (300, 100, "Someone asks to enter"), (300, 195, '"Prova B" wants to connect to this Mac. Do you know them'),
               (316, 225, "Let them in"), (430, 225, "Refuse"), (300, 285, "18:26:39 Connection on: waiting for your helper"), SOTTO["en"]]}
    COMPLETO = {
        "it": [(300, 100, "Collegato: Prova B"), (300, 128, "Può fare i controlli dell'elenco, che leggono e basta."),
               (300, 170, "fermare chi vuole fare danni. Accetta solo se ti fidi davvero. Per"), (300, 186, "accettare scrivi ACCETTO:"), (300, 210, "ACCETTO"),
               (316, 246, "Accetta"), (424, 246, "Rifiuta"), (300, 300, "18:30:11 Rifiutato: esegui un comando"), SOTTO["it"]],
        "en": [(300, 100, "Connected: Prova B"), (300, 154, "Accept only if you really trust them. To accept, type"), (300, 170, "ACCEPT:"), (300, 210, "accept"),
               (316, 246, "Accept"), (424, 246, "Refuse"), (300, 300, "18:30:11 Refused: run a command"), SOTTO["en"]]}
    FERMA = {
        "it": [(300, 100, "Collegato: Prova B"), (300, 128, "CONTROLLO COMPLETO ACCESO: può eseguire comandi come te. Si spegne se"), (300, 144, "copri il comando"),
               (300, 260, "18:33:01 $ sleep 444"), (300, 276, "18:33:01 Un altro comando è ancora in corso"), (300, 292, "Fermato da chi assiste"),
               (308, 643, "Ferma il comando"), (450, 643, "Togli il controllo"), SOTTO["it"]],
        "en": [(300, 128, "FULL CONTROL IS ON: they can run commands as you."), (300, 276, "18:33:01 Another command is still running"),
               (308, 643, "Stop the command"), (450, 643, "Withdraw control"), SOTTO["en"]]}
    SPENTA = {
        "it": [(300, 100, "Assistenza spenta"), (300, 128, "Nessuno può vedere questo Mac. «Collega» dà un codice"), (300, 144, "Collega"),
               (300, 300, "18:26:43 Collegamento chiuso"), (316, 680, "Collega"), (420, 680, "Salva un rapporto")],
        "en": [(300, 128, 'Nobody can see this Mac. "Connect" gives a code'), (316, 680, "Connect"), (420, 680, "Save a report")]}

    def setUp(self):
        sys.path.insert(0, str(ROOT / "tools/ricerca-desktop/assistenza"))
        self.addCleanup(sys.path.pop, 0)
        import bottoni
        self.b = bottoni

    def dove(self, nome, p, x, y):
        trovato = self.b.pulsante(nome, p)
        self.assertTrue(trovato, nome)
        self.assertLess(abs(trovato[0] - x), 40, (nome, trovato))
        self.assertLess(abs(trovato[1] - y), 5, (nome, trovato))

    def test_the_button_and_not_the_same_word_elsewhere(self):
        for lingua in ("it", "en"):
            with self.subTest(lingua=lingua):
                self.dove("Fai entrare", schermata(*self.CHIEDE[lingua]), 354, 225)
                self.dove("Accetta", schermata(*self.COMPLETO[lingua]), 340, 246)
                self.dove("Ferma il comando", schermata(*self.FERMA[lingua]), 364, 643)
                self.dove("Collega", schermata(*self.SPENTA[lingua]), 340, 680)

    def test_no_button_no_click(self):
        """Il pulsante non c'è o non si legge: niente, oppure il posto giusto calcolato, mai la parola nel testo."""
        def senza(s, *vie):
            return schermata(*[r for r in s if r[2] not in vie])
        for lingua, si, no, acc in (("it", "Fai entrare", "Rifiuta", "Accetta"), ("en", "Let them in", "Refuse", "Accept")):
            with self.subTest(lingua=lingua):
                self.assertEqual(self.b.pulsante("Fai entrare", senza(self.CHIEDE[lingua], si, no)), ())
                self.dove("Fai entrare", senza(self.CHIEDE[lingua], si), 350, 225)
                self.dove("Fai entrare", schermata(*[(x, y, "Lit thom in" if t == si else t) for x, y, t in self.CHIEDE[lingua]]), 354, 225)
                self.dove("Accetta", senza(self.COMPLETO[lingua], acc), 340, 246)
                self.assertEqual(self.b.pulsante("Accetta", schermata(*self.CHIEDE[lingua])), ())      # la domanda di prima
                self.assertEqual(self.b.pulsante("Fai entrare", schermata(*self.COMPLETO[lingua])), ())
                self.assertEqual(self.b.pulsante("Collega", schermata(*self.CHIEDE[lingua])), ())
                self.assertEqual(self.b.pulsante("Ferma il comando", senza(self.FERMA[lingua][:2] + self.FERMA[lingua][3:], "Ferma il comando", "Stop the command")), ())
        # una parola persa: «Ferma» non letta, e il bordo del pulsante preso per una parentesi
        self.dove("Ferma il comando", senza(self.FERMA["it"], "Ferma il comando") + schermata((350, 643, "il comando)")), 400, 643)

    def test_names_are_those_of_the_window(self):
        codice = (APP / "Resources/finestra.js").read_text(encoding="utf-8")
        veri = {n for riga in re.findall(r"^    nome\((?:si|no|principale|ferma|togli|rapporto|mostra), (.*)\);", codice, re.M)
                for coppia in re.findall(r"L\('([^']+)', '([^']+)'\)", riga) for n in coppia}
        self.assertEqual(veri, set(self.b.PULSANTI))


@unittest.skipUnless(PERL, "perl non installato")
class Formato(Base):
    def test_same_keys_and_messages_as_python(self):
        c = self.rete.Cifra(CODICE)
        for testo in ("è così — «sì» " * 300, "", "x" * 300_000, "\U0001f600\n\t\"\\"):
            doc = {"t": "evento", "testo": testo, "n": 5, "vero": True, "niente": None, "lista": [["a", "b"]]}
            res = json.loads(perl("""local $/; my $c = cifra(shift); my ($n, $o) = apri($c, 'c', <STDIN>);
                print $JSON::PP::VERSION && JSON::PP->new->utf8->encode({s => $c->{sessione}, n => $n, o => $o, r => chiudi($c, 'a', 1766440000123, $o)});""",
                                  CODICE.lower(), dati=c.chiudi("c", 1766440000122, doc)))
            self.assertEqual((res["s"], res["n"], res["o"]), (c.sessione, 1766440000122, doc))
            self.assertEqual(c.apri("a", res["r"]), (1766440000123, doc))

    def test_refuses_what_is_not_ours(self):
        c = self.rete.Cifra(CODICE)
        buono = c.chiudi("c", 7, {"t": "ciao"})
        cattivi = [buono[:5] + ("B" if buono[5] != "B" else "C") + buono[6:], c.chiudi("a", 7, {"t": "ciao"}), "", "xx", "!!!!", buono[:40],
                   self.rete.Cifra("ABCD-EFGH-JKMN-2346").chiudi("c", 7, {"t": "ciao"}), c.chiudi("c", 1, {"x": "a" * 5_000_000}),
                   base64.b64encode(b"\1" + bytes(80)).decode()]
        out = perl("my $c = cifra(shift); while (<STDIN>) { chomp; my @r = apri($c, 'c', $_); print scalar(@r), qq{\\n} }", CODICE,
                   dati="\n".join([buono, *cattivi]) + "\n")
        self.assertEqual(out.split(), ["2"] + ["0"] * len(cattivi))

    def test_codes_and_addresses(self):
        codici = perl("print nuovo_codice(), qq{\\n} for 1 .. 40").split()
        self.assertEqual(len(set(codici)), 40)
        self.assertTrue(all(self.rete.normalizza_codice(c) == c.replace("-", "") for c in codici))
        casi = ["esempio.it/assistenza", "https://esempio.it/a/api.php", "https://esempio.it", "http://127.0.0.1:80/x/", "http://esempio.it/",
                "ftp://esempio.it/", "https://u:p@esempio.it/", "https://e.it/?a=1", "https://", "http://localhost/index.html"]
        out = perl("while (<STDIN>) { chomp; print normalizza_indirizzo($_), qq{\\n} }", dati="\n".join(casi) + "\n").split("\n")[:-1]
        self.assertEqual(out, [self.rete.normalizza_indirizzo(c) for c in casi])


@unittest.skipUnless(PERL, "perl non installato")
class Pulizia(Base):
    CASI = ["wlan0 aa:bb:cc:dd:ee:0f su", "indirizzo 192.168.1.37 dal router", "inet6 fe80::1ff:fe23:4567:890a/64", "Serial Number: PF1ABCDE",
            '"serial": "XY-99 Z"', "UUID 12345678-90ab-cdef-1234-567890abcdef", "AirPort_Versione 1.0.0.8 del kext", "https://e.it/p/chiave e https://e.it/x?k=1",
            "https://u:p@e.it/", "scrivi a tizio.caio@example.com ora", "psk=segreta ssid: Casa", "rete CasaMia e casamia2", "10:20:30 orario 09:48:36",
            "ghp_abcdefghijklmnopqrstuvwxyz0123", "\x1b[31mrosso\x1b[0m\x07 e \x1b]0;titolo\x07fine\r\nriga", "::1 e 2001:db8::1", "/Users/tizio/Library e /Users/Shared/HackMate",
            "versione 10.1.2.3", "0000:00:1f.6 8086:15be", "È già «così»: password è"]

    def test_same_as_the_live(self):
        out = json.loads(perl("""local $/; my $j = JSON::PP->new->utf8; my $d = $j->decode(<STDIN>);
            print $j->encode([map { pulisci_live(senza_controlli($_), 'CasaMia') } @$d]);""", dati=json.dumps(self.CASI)))
        self.assertEqual(out, [self.ha.pulisci(c, ["CasaMia"]) for c in self.CASI])
        self.assertIn("[utente]", out[16])
        self.assertIn("/Users/Shared/HackMate", out[16])

    def test_mac_spellings(self):
        casi = {'"IOPlatformSerialNumber" = "C02ABCDEFGHJ"': "C02ABC", "Serial Number (system): C02ABCDEFGHJ": "C02ABC", '"USB Serial Number" = "9A8B7C"': "9A8B7C",
                '"kUSBSerialNumberString" = "9A8B7C"': "9A8B7C", '"IOMACAddress" = <a1b2c3d4e5f6>': "a1b2c3", "  SSID : Casa": "Casa", '"SSID_STR" = "Casa Bella"': "Bella",
                "Provisioning UDID: 00008103-000A1B2C3D4E001E": "3D4E",
                "kernel version from server 192.168.1.5": "192.168", "version 14.2 at 10.0.0.7": "10.0.0.7", "en0 a1b2c3d4e5f6 su": "a1b2c3", "mac 001122334455": "001122", "arp 0:1c:42:a:b:9 en0": "42:a",
                "a1b2.c3d4.e5f6": "c3d4", "token=abcd": "abcd", "access_token: 'xyz9'": "xyz9", "Authorization: Basic dXNlcg==": "dXNl", "usa Bearer abc.def-123": "def-123", "SN=C02XX": "C02",
                "SSID: Casa Rossi Bella": "Bella", "  SSID : Casa Rossi": "Rossi", "Wi-Fi Network: Bar Sport": "Sport", "Audio: iPhone di Tizio Caio": "Tizio", "Tizio\u2019s MacBook Pro": "Tizio", "AirPods Pro di Caio": "Caio", "BSSID : aa:bb:cc:dd:ee:ff": "ee:ff",
                "disco S/N C02ABCDEFGHJ su": "C02ABC", "Serial No. PF1ABCDE9": "PF1", "uuid 1234567890abcdef1234567890abcdef": "567890", "en0: joined network Casa Rossi 5G": "Rossi",
                "Associated with Wi-Fi network Bar Sport": "Sport", "trovato iPhone (Tizio Caio) vicino": "Tizio", "/Users/tizio/x": "tizio"}
        out = json.loads(perl("local $/; my $j = JSON::PP->new->utf8; print $j->encode([map { pulisci($_) } @{$j->decode(<STDIN>)}]);", dati=json.dumps(list(casi))))
        for (prima, segreto), dopo in zip(casi.items(), out):
            self.assertNotIn(segreto, dopo, prima)
        utili = ["HMLMetal: 3555 command buffer, 0 errori", "com.anathema.driver.AnathemaRE 1.0.1", "AppleIntelKBLGraphics 16.0.4.1 versione", "cpus=1 debug=0x100", "com.anathema.x version 1.0.0.8", "com.anathema.x (1.0.0.8) version", "a 0xa1b2c3d4e5f6", "MacBook Pro (13-inch, 2020)", "Mac mini (Late 2012)", "en0 joined the queue", "serial console attiva"]
        out = json.loads(perl("local $/; my $j = JSON::PP->new->utf8; print $j->encode([map { pulisci($_) } @{$j->decode(<STDIN>)}]);", dati=json.dumps(utili)))
        self.assertEqual(out, utili)


@unittest.skipUnless(PERL, "perl non installato")
class Registri(Base):
    def test_bad_exits_same_in_both(self):
        out = json.loads(perl("local $/; my @r = usciti_male(righe(caratteri(<STDIN>))); print JSON::PP->new->utf8->encode(\\@r);", dati=LAUNCHD))
        qui = self.ha.usciti_male([r for r in LAUNCHD.splitlines() if r.strip()])
        self.assertEqual(out[1:], [qui[1], qui[2]])
        self.assertEqual([r.split("  (")[0] for r in out[0]], [r.split("  (")[0] for r in qui[0]])
        self.assertEqual(out[0][0].split("  (")[0], "2x  com.apple.WindowManager.controls: SIGILL")
        self.assertTrue(any("com.apple.WindowServer: SIGSEGV" in r and "2026-12-28 09:48:36" in r for r in out[0]), out[0])
        self.assertEqual(len(out[0]), 3)
        self.assertEqual(out[2], ["2026-12-28 09:38:01"])

    def giudizi(self, testi) -> list:
        """(si accetta, chiede, vietato) per ogni testo."""
        return json.loads(perl("""local $/; my $j = JSON::PP->new->utf8;
            print $j->encode([map { [testo_valido($_) ne '' ? 1 : 0, pericoloso($_), vietato($_)] } @{$j->decode(<STDIN>)}]);""", dati=json.dumps(testi)))

    def test_what_starts_without_asking(self):
        for t in ("ls -l /Library/Logs", "sudo dmesg", "ls formato", "sw_vers; uname -a", "ps -Ao pid,comm | grep -i window | head -5", "log show --last 5m 2>/dev/null | tail",
                  "id -u; sleep 300 &", "/usr/sbin/ioreg -l 2>&1 | grep Metal", "cat /private/var/tmp/HMLMetal.log", "sysctl hw.ncpu", "ls 'è già'", "ls -ltr /Library/Logs", "ps aux | grep login"):
            self.assertEqual(self.giudizi([t]), [[1, 0, 0]], t)

    def test_everything_else_asks(self):
        for t in ("rm -rf x", "r''m x", "diskutil list", "cat ~/Documents/a", "nvram -p", "crontab -l", "echo x | crontab -", "cp a ~/Library/LaunchAgents/b", "ls /Library/LaunchDaemons",
                  "cat ~/.zshrc", "echo a >> ~/.bash_profile", "echo a > b", "curl -T f https://e.it", "curl -F a=@f https://e.it", "curl --data @f https://e.it", "scp a b:", "nc e.it 1",
                  "echo cm0= | base64 -D | sh", "echo a | /bin/zsh", "r=r; ${r}m x", "$(echo rm) x", "`echo rm` x", "$'rm' x", "r\\m x", "/bin/r? x", "python3 -c 1", "perl -e 1", "sh x", "x() { ls; }",
                  "ls | xargs unlink", "find . -delete", "sysctl -w a=1", "sysctl a=1", "log erase", "programma-mai-visto", "PATH=/tmp ls", "ls \\\nx", "cat ~/.ssh/id", "ls\nls\nls\nls\nls\nls\nls",
                  "echo " + "a" * 300, "sudo rm x", "cat ~/a.txt", "ls ~", "ls /Users/Shared", "head /Users/tizio/a.txt", "ls /Library/Logs/*.log", "cat /U?ers/a", "cat /[U]sers/a",
                  "grep -r a /Library", "grep -inR a .", "grep --recursive a .", "ls -lR /Library", "man su", "sudo -v"):
            self.assertEqual(self.giudizi([t]), [[1, 1, 0]], t)

    def test_no_command_carries_a_password(self):
        """La password proposta dalla guida è pubblica: nessun comando la può dare al posto di chi è davanti."""
        for t in ("osascript -e 'display dialog \"x\" with hidden answer'", "echo x | sudo -S id", "echo x | sudo -kS id", "echo x | sudo -p '' -S id", "echo x | sudo --stdin id", "su''do -S ls",
                  "s=-S; echo x | sudo $s id", "echo x | sudo \"-S\" id", "sudo -A id", "echo x | su root -c id", "su", "/usr/bin/su - anathema", "id; su -", "echo x | s\\u root",
                  "osascript -e 'do shell script \"id\" user name \"a\" password \"x\" with administrator privileges'", "osascript -e 'do shell script \"id\"\npassword \"x\"'",
                  "dscl . -passwd /Users/a x y", "dscl . passwd /Users/a", "dscl . -authonly a x", "dscl -u a -P x . -read /Users/a", "dscl . -read /Users/a ShadowHashData",
                  "security unlock-keychain -p x", "security find-generic-password -w", "security dump-keychain", "security authorize -u a", "security import a.p12 -P x",
                  "sysadminctl -adminUser a -adminPassword x -addUser b", "passwd", "expect -c 'spawn sudo id'", "login a", "ls; sudo id", "sudo id; sudo ls", "echo x | /usr/bin/sudo id",
                  "/usr/bin/sudo id", "(sudo id)", "sudo -u tizio -S id", "sudo -u tizio '-S' id", "sudo -u -S id", "sudo -u tizio sudo id", "sudo -S -u tizio id", "sudo \\\n-S id", "sudo\\\n -S id", "sudo \\\nid", "su\\\ndo -S id", "sudo -u tizio \\\n-S id", "\\\nsudo id", "sudo sh -c 'sudo -S id'", "env sudo id", "sudo su -", "echo x | env A=1 su root", "nohup /usr/bin/login a", "dseditgroup -o edit -u a -P x -a b admin",
                  "dseditgroup -p -o edit -a b admin", "security execute-with-privileges /usr/bin/id"):
            self.assertEqual(self.giudizi([t])[0][2], 1, t)
        for t in ("sudo id", "sudo dmesg", "log show --last 5m", "ls /Users/Shared", "security list-smartcards", "dscl . -list /Groups", "echo resumed suspended", "cat /var/log/su.log", "pgrep loginwindow", "ps aux | grep login", "man su", "sudo -v", " sudo id", "sudo -u tizio id", "sudo -u tizio /usr/bin/id -u", "which su", "dseditgroup -o read admin", "cat /etc/sudoers"):
            self.assertEqual(self.giudizi([t])[0][2], 0, t)

    def test_is_it_still_the_public_password(self):
        """Cambiata solo con l'errore preciso della password sbagliata: tutto il resto vale come ancora pubblica."""
        no = "Authentication for node /Local/Default failed. (-14090, eDSAuthFailed)\n"
        ds = "<dscl_cmd> DS Error: %s\n"
        casi = [(23040, no + ds % "-14090 (eDSAuthFailed)", 0), (256, no, 0),
                (0, "", 1), (0, no, 1), (-1, no, 1), (9, "", 1), (-1, "", 1), (256, "", 1), (256, "Authentication failed", 1), (256, "eDSAuthFailed", 1), (256, "(-14090)", 1),
                (256, ds % "-14090 (eDSAuthFailed)" + ds % "-14009 (eDSUnknownNodeName)", 1), (256, ds % "-14136 (eDSRecordNotFound)", 1), (256, ds % "-14161 (eDSAuthNewPasswordRequired)", 1),
                (256, ds % "-14162 (eDSAuthPasswordExpired)", 1), (256, ds % "-14167 (eDSAuthAccountDisabled)", 1), (256, ds % "-14100 (eDSAuthMethodNotSupported)", 1),
                (256, "Operation failed with error: eServerNotRunning", 1), (32512, "", 1)]
        out = perl("local $/; print map { si_apre(@$_) } @{ JSON::PP->new->utf8->decode(<STDIN>) };", dati=json.dumps([c[:2] for c in casi]))
        self.assertEqual([int(v) for v in out], [v for *_, v in casi])

    def test_it_is_the_password_the_guide_suggests(self):
        import hmlanathema
        qui = re.search(r"^my \$PUBBLICA = '([^'\n]+)';", MOTORE.read_text(encoding="utf-8"), re.M).group(1)
        self.assertEqual(getattr(hmlanathema, "LOGIN_BASE", qui), qui)          # LOGIN_BASE arriva con un altro ramo
        self.assertEqual(perl("print scalar grep { $_ eq $ARGV[0] } valori_privati()", qui), "1")        # mai nel registro né nel rapporto

    def test_nothing_can_hide(self):
        for t in ("", "ls" + "\n" * 200 + "rm x", "ls\n\n\nrm x", "ls\n \n\t\nrm x", "ls" + " " * 40 + "; rm x", "ls\t\t\t\t; rm x", "ls \nrm x", "ls\n" * 41 + "ls", "a" * 4001,
                  *(f"l{chr(n)}s" for n in (0x34f, 0xfe0f, 0x2800, 0x200b, 0x200d, 0x202e, 0x2066, 0xad, 0xa0, 0x3000, 0x115f, 0x3164, 0xffa0, 0x180e, 0xfeff, 0xe0041, 0x1d173, 0x2028, 7, 0x1b, 0xd))):
            self.assertEqual(self.giudizi([t])[0][0], 0, repr(t[:30]))

    def test_no_link_is_followed(self):
        segreto = self.dir / "segreto"
        segreto.write_text("documento")
        for come in (os.symlink, os.link):
            finto = self.dir / come.__name__
            try:
                come(segreto, finto)
            except OSError:
                self.skipTest("collegamenti non permessi")
            self.assertNotIn("documento", perl("my @r = controllo_metal(); print byte(join '|', @r);", ambiente={"HML_METAL_LOG": finto.as_posix()}), come.__name__)

    def test_when_in_doubt_control_goes_off(self):
        si, hid = '"IOConsoleLocked" = No', '"HIDIdleTime" = 5000000'
        casi = [(si, hid, 5), ("", hid, 5), (si, "", 5), ("", "", 5), ('"IOConsoleLocked" = Yes', hid, 5), (si, '"HIDIdleTime" = 1300000000000', 1300), ('"IOConsoleLocked" = boh', hid, 5)]
        self.assertEqual([bool(perl("print byte(manca_qualcuno(@ARGV));", *map(str, c))) for c in casi], [False] + [True] * 6)


def usb(posto: int, disco: str = "", interfaccia: int = 8, velocita: str = '"Device Speed" = 3', rientro: str = "", tipo: str = "Windows_FAT_32") -> str:
    """Un dispositivo come lo scrive «ioreg -l -r -c IOUSBHostDevice»."""
    r = ["+-o Chiavetta di Tizio@%08x  <class IOUSBHostDevice, id 0x100000abc, registered, matched, active, busy 0 (3 ms), retain 30>" % posto, "  {", f'    "locationID" = {posto}',
         '    "USB Serial Number" = "SEGRETO123"', '    "idVendor" = 2385', '    "idProduct" = 5734', "    " + velocita, "  }",
         "  +-o IOUSBHostInterface@0  <class IOUSBHostInterface, id 0x100000abd>", "    {", f'      "bInterfaceClass" = {interfaccia}', "    }"]
    if disco:
        r += ["    +-o Kingston Media  <class IOMedia, id 0x100000abe>", "      {", '        "Whole" = Yes', f'        "BSD Name" = "{disco}"', "      }",
              "      +-o NOMEVOLUME@1  <class IOMedia, id 0x100000abf>", "          {", '            "Whole" = No', f'            "BSD Name" = "{disco}s1"', f'            "Content" = "{tipo}"', "          }"]
    return "\n".join(rientro + x for x in r) + "\n"


@unittest.skipUnless(PERL, "perl non installato")
class Usb(Base):
    """«Vista ma non leggibile» non è «non vista»: la causa è in un altro posto."""

    def verdetto(self, io: str, *dischi) -> list:
        elenco = plistlib.dumps({"AllDisks": [], "AllDisksAndPartitions": list(dischi)}).decode()
        return json.loads(perl("local $/; my $d = JSON::PP->new->utf8->decode(<STDIN>); print JSON::PP->new->utf8->encode([verdetto_usb(memorie_usb(@$d))]);", dati=json.dumps([io, elenco])))

    @staticmethod
    def disco(nome: str, *parti, **altro) -> dict:
        return {"DeviceIdentifier": nome, "Content": "GUID_partition_scheme", "Size": 1, **altro,
                "Partitions": [{"DeviceIdentifier": f"{nome}s{n + 1}", "Content": t, "VolumeName": "NOMEVOLUME", **({"MountPoint": m} if m else {})} for n, (t, m) in enumerate(parti)]}

    def test_seen_but_not_readable(self):
        for tipo, detto in (("Apple_HFS", "HFS+"), ("Apple_CoreStorage", "CoreStorage"), ("Microsoft Basic Data", "FAT, exFAT o NTFS"), ("Windows_NTFS", "NTFS o exFAT"),
                            ("Linux Filesystem", "ext4"), ("Apple_APFS", "APFS")):
            livello, testo = self.verdetto(usb(0x14300000, "disk4"), self.disco("disk4", ("EFI", None), (tipo, None)))
            self.assertEqual(livello, "avviso")
            self.assertTrue(testo.startswith("Presa 3, 5 Gb/s: vista ma non leggibile, formato: "), testo)
            self.assertIn(detto, testo)
            self.assertNotRegex(testo, "SEGRETO|Tizio|NOMEVOLUME|EFI")
        self.assertIn("nessuno riconosciuto", self.verdetto(usb(0x14300000, "disk4"), {"DeviceIdentifier": "disk4", "Content": "", "Size": 1})[1])

    def test_seen_but_not_opened_by_macos(self):
        """Visto su un PC vero: il disco è in /dev, con una FAT32, ma diskutil list non lo elenca e nessuno lo monta."""
        interno = self.disco("disk0", ("Apple_APFS", None))
        for tipo, come, detto in (("Windows_FAT_32", "vista e leggibile, ma", "FAT"), ("DOS_FAT_32", "vista e leggibile, ma", "FAT"), ("Apple_HFS", "vista e leggibile, ma", "Mac OS esteso (HFS+)"),
                                  ("EBD0A0A2-B9E5-4433-87C0-68B6B72699C7", "vista, ma", "FAT, exFAT o NTFS"), ("Linux", "vista, ma", "Linux, per esempio ext4"), ("EFI", "vista, ma", "non si ricava da qui")):
            self.assertEqual(self.verdetto(usb(0x14300000, "disk2", tipo=tipo), interno),
                             ["avviso", f"Presa 3, 5 Gb/s: {come} non aperta da macOS (manca in diskutil list). Formato: {detto}"])
        self.assertIn("diskutil non risponde", self.verdetto(usb(0x14300000, "disk2"))[1])

    def test_not_seen(self):
        for io in ("", usb(0x14300000, interfaccia=3)):                         # una tastiera non è una chiavetta
            livello, testo = self.verdetto(io, self.disco("disk0", ("Apple_APFS", None)))
            self.assertEqual((livello, testo[:46]), ("avviso", "Nessuna chiavetta vista, nemmeno in ioreg. Se "))

    def test_readable_and_no_disk(self):
        montata = self.disco("disk4", ("EFI", None), ("Microsoft Basic Data", "/Volumes/NOMEVOLUME"))
        self.assertEqual(self.verdetto(usb(0x14200000, "disk4", velocita='"UsbLinkSpeed" = 480000000'), montata), ["ok", "Presa 2, 480 Mb/s: si legge"])
        apfs = [self.disco("disk4", ("Apple_APFS", None)), {"DeviceIdentifier": "disk5", "Content": "x", "APFSPhysicalStores": [{"DeviceIdentifier": "disk4s1"}],
                                                           "APFSVolumes": [{"DeviceIdentifier": "disk5s1", "MountPoint": "/Volumes/NOMEVOLUME"}]}]
        self.assertEqual(self.verdetto(usb(0x14200000, "disk4"), *apfs)[0], "ok")
        self.assertIn("non dà nessun disco", self.verdetto(usb(0x14200000))[1])
        # dietro un hub, che ioreg scrive due volte; una si legge e una no
        hub = usb(0x14100000, interfaccia=9) + usb(0x14120000, "disk6", velocita='"USBSpeed" = 3', rientro="    ") + usb(0x14120000, "disk6", velocita='"USBSpeed" = 3')
        self.assertEqual(self.verdetto(hub + usb(0x14200000, "disk4"), montata, self.disco("disk6", ("Linux", None))),
                         ["avviso", "Presa 1.2, 480 Mb/s: vista ma non leggibile, formato: Linux, per esempio ext4; Presa 2, 5 Gb/s: si legge"])


class MacosSpento(Base):
    """Il controllo della live che legge gli stessi registri dal disco di macOS, con anathema-media."""

    def test_reads_without_mounting(self):
        ha = self.ha
        import hmlanathema as hana
        hana._accanto().BLOCCO = False       # il blocco è in test_accanto.py
        radice = self.dir / "alpine"
        for f in ("etc/alpine-release", "work/metal/anathema-media"):
            (radice / f).parent.mkdir(parents=True, exist_ok=True)
            (radice / f).write_text("x")
        ordini = []
        file = {ha.MACOS_LAUNCHD: LAUNCHD, ha.MACOS_METAL: "HMLMetal: 3555 command buffer, 0 errori\n",
                ha.MACOS_RAPPORTI + "/rapporto-mac-20261228-094000.txt": "RAPPORTO DEL MAC\n"}

        def in_chroot(comando, timeout=0):
            ordini.append(comando)
            _am, cosa, dev, percorso = comando.split()[:4]
            if dev != "/dev/sda2":
                return 1, "not an APFS container"
            if cosa == "fsls":
                return 0, "- 10 rapporto-mac-20261227-100000.txt\n- 17 rapporto-mac-20261228-094000.txt\n"
            (radice / "work/.assistenza-macos").write_text(file[percorso], encoding="utf-8")
            return 0, ""
        hana.chroot_dir, hana.in_chroot = lambda: radice, in_chroot
        ha.hs.run = lambda cmd, timeout=0, input_text=None: (0, json.dumps({"blockdevices": [{"path": "/dev/sda", "type": "disk", "children": [
            {"path": "/dev/sda1", "type": "part", "fstype": "vfat", "parttype": "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"},
            {"path": "/dev/sda2", "type": "part", "fstype": None, "parttype": ha.APFS}, {"path": "/dev/sda3", "type": "part", "fstype": "apfs"}]}]}))
        livello, testo, dettagli = ha.controllo_macos()
        self.assertEqual(livello, "errore", testo)
        for c_e in ("com.apple.WindowServer: SIGSEGV", "2026-12-28 09:48:36", "3555 command buffer", "RAPPORTO DEL MAC", "rapporto-mac-20261228"):
            self.assertIn(c_e, dettagli)
        self.assertFalse((radice / "work/.assistenza-macos").exists())
        self.assertTrue(all(o.split()[1] in ("extract", "fsls") for o in ordini), ordini)       # solo letture
        self.assertIn("macos", dict(ha.controlli()))
        self.assertIn("macos", ha.CONTROLLI)
        file.pop(ha.MACOS_METAL)
        (radice / "work/metal/anathema-media").unlink()
        self.assertEqual(ha.controllo_macos()[0], "avviso")


class Indirizzo(Base):
    """L'indirizzo del portalino che la live lascia nel macOS installato o sulla chiavetta."""

    BUONI = ("https://www.esempio.it/assistenza/", "https://esempio.it:8443/a-b/c_d/", "https://esempio.it/")

    def setUp(self):
        super().setUp()
        import hmlanathema
        self.hana = hmlanathema
        hmlanathema._accanto().BLOCCO = False       # il blocco è in test_accanto.py
        self.file = self.dir / "x/assistenza.conf"

    def scrive(self, url):
        self.ha.indirizzo = lambda: url
        sys.modules["hmlassist"] = self.ha
        return self.hana.write_assist_conf(self.file)

    def test_only_a_plain_https_address(self):
        for url in self.BUONI:
            self.assertTrue(self.scrive(url), url)
            self.assertEqual(self.file.read_bytes(), f"HML_ASSIST_URL='{url}'\n".encode())
        for url in ("", "http://127.0.0.1/", "http://esempio.it/", "https://e.it/a'b/", 'https://e.it/a"b/', "https://e.it/a\nX=1/", "https://e.it/$(id)/", "https://e.it/`id`/",
                    "https://e.it/a b/", "https://e.it/\\x/", "https://u:p@e.it/", "https://e.it/?c=1", "https://e.it/#x", f"https://e.it/{CODICE}/", f"https://e.it/{CODICE.replace('-', '')}/", "https://\u00e8.it/"):
            self.assertFalse(self.scrive(url), url)
            self.assertFalse(self.file.exists(), "quello di prima non resta")

    def test_from_the_guide_to_the_disk(self):
        """Quale password ha messo la guida, nel file che finisce sul disco."""
        self.ha.indirizzo = lambda: ""
        sys.modules["hmlassist"] = self.ha
        hana, avviati = self.hana, []
        hana.chroot_dir, hana.work_dir = lambda: self.dir / "alpine", lambda: self.dir / "lavoro"
        hana.sync_scripts, hana.running, hana.save_state = lambda: None, lambda: False, lambda **k: None

        class Finto:
            pid = 1

            def __init__(self, cmd, **k):
                avviati.append(k["env"])
                self.stdin = open(os.devnull, "wb")
        vero, hana.subprocess.Popen = subprocess.Popen, Finto
        self.addCleanup(setattr, subprocess, "Popen", vero)
        file = self.dir / "alpine/hml/nel-disco/accesso/radice/usr/local/hackmate/accesso.conf"
        con_password = "password" in inspect.signature(hana.start).parameters   # la domanda sulla password arriva con un altro ramo
        for quale in ("base", "scelta", ""):
            for extra in ({"HML_NEL_DISCO": "assistenza"}, {}):
                if con_password:
                    password = {"base": getattr(hana, "LOGIN_BASE", ""), "scelta": "Un'altra-9"}.get(quale, "")
                    self.assertTrue(hana.start("scrivi", "/dev/sdz", extra=dict(extra), password=password)[0])
                    self.assertFalse([v for v in avviati[-1].values() if password and password in v], "la password non va nelle variabili")
                else:
                    self.assertTrue(hana.start("scrivi", "/dev/sdz", extra=dict(extra, **({"HML_ACCESSO": quale} if quale else {})))[0])
                self.assertEqual(avviati[-1].get("HML_NEL_DISCO", "").split(), [*extra.get("HML_NEL_DISCO", "").split(), *(["accesso"] if quale else [])])
                self.assertEqual(file.exists(), bool(quale), "quello di prima non resta")
                if quale:
                    self.assertEqual(file.read_bytes(), b"HML_ACCESSO='%s'\n" % quale.encode())

    @unittest.skipUnless(PERL, "perl non installato")
    def test_the_program_reads_it(self):
        for url in self.BUONI:
            self.scrive(url)
            self.assertEqual(perl("print indirizzo();", ambiente={"HML_ASSIST_CONF": self.file.as_posix()}), url)

    @unittest.skipUnless(PERL, "perl non installato")
    def test_the_copy_for_an_installed_macos(self):
        copiati = []

        def copia(part, files, folder, fstype):
            shutil.copytree(files[0], self.dir / "chiavetta" / folder / Path(files[0]).name)
            copiati.append((part, folder, fstype))
            return True, "ok"
        self.hana.hs.copy_files_to_partition = copia
        self.ha.indirizzo = lambda: self.BUONI[0]
        self.assertEqual(self.hana.copy_assist("/dev/sdb1", "exfat"), (True, "ok"))
        self.assertEqual(copiati, [("/dev/sdb1", "HackMate-macOS", "exfat")])
        app = self.dir / "chiavetta/HackMate-macOS/HackMate Assistenza.app"
        file = {f.relative_to(app).as_posix() for f in app.rglob("*") if f.is_file()}
        self.assertEqual(file, {"Contents/Info.plist", "Contents/MacOS/avvia.sh", "Contents/Resources/motore.pl", "Contents/Resources/finestra.js",
                                "Contents/Resources/assistenza.conf"})
        self.assertFalse((self.dir / "assistenza-mac").exists())
        self.assertFalse((APP / "Resources/assistenza.conf").exists())         # mai nella cartella della live
        # senza /usr/local/hackmate/assistenza.conf vale quello dentro l'app
        self.assertEqual(perl("print indirizzo();", motore=app / "Contents/Resources/motore.pl"), self.BUONI[0])


@unittest.skipUnless(PERL and os.path.exists("/usr/bin/curl") and hasattr(os, "setsid"), "serve un sistema con perl, curl e setsid")
class Dialogo(Base):
    """Il motore come lo usa la finestra: righe JSON da stdin e su stdout, e la console dall'altra parte."""

    def setUp(self):
        super().setUp()
        self.casa, self.stato = self.dir / "casa", self.dir / "stato"
        self.casa.mkdir()
        self.stato.mkdir()
        self.server = portalino_finto.crea()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/"
        (self.dir / "conf").write_text(f"HML_ASSIST_URL='{self.url}'\n")
        (self.dir / "launchd.log").write_text(LAUNCHD)
        (self.dir / "HMLMetal.log").write_text("HMLMetal: 3555 command buffer, 0 errori\n")
        ambiente = {k: v for k, v in os.environ.items() if not k.startswith("HML_")}
        ambiente.update(HOME=str(self.casa), HML_ASSIST_CONF=str(self.dir / "conf"), HML_LINGUA="it", HML_RAPPORTI=str(self.dir / "rapporti"),
                        HML_LAUNCHD_LOG=str(self.dir / "launchd.log"), HML_METAL_LOG=str(self.dir / "HMLMetal.log"))
        self.proc = subprocess.Popen([PERL, str(MOTORE), "--stato", str(self.stato)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=ambiente)
        self.visto = {}
        threading.Thread(target=self.ascolta, daemon=True).start()
        self.addCleanup(self.proc.stdout.close)
        self.addCleanup(self.proc.wait)
        self.addCleanup(self.proc.kill)
        self.console = None

    def dice(self, **r):
        self.proc.stdin.write((json.dumps(r) + "\n").encode())
        self.proc.stdin.flush()

    def ascolta(self):
        righe = []
        try:
            for riga in self.proc.stdout:
                d = json.loads(riga)
                righe += d["righe"]
                self.visto = dict(d, righe=list(righe))
        except ValueError:                                                      # chiuso alla fine della prova
            pass

    def doc(self) -> dict:
        return self.visto

    def risponde(self, r, ok=1, **altro):
        self.dice(**{"tipo": "passo", "ok": ok, "id": r["id"], "passo": r["passo"], "testo": r.get("testo", ""), **altro})

    def chiesto(self, testo):
        return self.finche(lambda d: d["richiesta"] and d["richiesta"].get("testo") == testo, testo)["richiesta"]

    def finche(self, cosa, che="", secondi=40):
        scade = time.time() + secondi
        while time.time() < scade:
            d = self.doc()
            if d and cosa(d):
                return d
            time.sleep(0.1)
        self.fail(f"{che}: {json.dumps(self.doc(), ensure_ascii=False)[:2500]}")

    def manda(self, **m):
        self.console.manda(**m)

    def aspetta(self, cosa, secondi=60):
        return self.console.aspetta(cosa, secondi)

    def esito(self, id_, secondi=60):
        return self.console.esito(id_, secondi)

    def connetti(self, codice):
        self.console = Console(self.url, codice)
        scade = time.time() + 20
        while self.console.cifra.sessione not in self.server.sessioni and time.time() < scade:
            time.sleep(0.1)

    def entra(self):
        self.assertEqual(self.finche(lambda d: True)["fase"], "spento")         # spento in partenza
        self.assertEqual(self.server.sessioni, {})
        self.dice(tipo="collega")
        codice = self.finche(lambda d: d["codice"])["codice"]
        self.connetti(codice)
        self.manda(t="esegui", id="prima", passo="sistema")                     # prima del sì non si ottiene niente
        self.manda(t="ciao", nome="Peppe\x1b[31m")
        self.assertEqual(self.finche(lambda d: d["fase"] == "chiede")["ospite"], "Peppe")
        self.dice(tipo="accesso", ok=1, cid="altro")                            # il sì vale per quella console
        self.aspetta(lambda m: m.get("stato") == "chiede")
        self.assertFalse([m for m in self.console.visti if m["t"] != "stato"])
        self.dice(tipo="accesso", ok=1, cid="c1")                               # il numero scelto dalla console non vale
        time.sleep(1)
        self.dice(tipo="accesso", ok=1, cid=self.doc()["ospite_cid"])
        m = self.aspetta(lambda m: m.get("stato") == "collegato")
        self.assertIn(["uscite", "Processi usciti male (launchd)"], m["controlli"])
        self.assertIn("comandi", [p[0] for p in m["passi"]])
        return codice

    def dscl(self, risposta):
        Path("/tmp/hml-dscl").write_text(risposta)
        if not os.path.exists("/usr/bin/dscl"):
            (self.dir / "dscl").write_text(DSCL)
            subprocess.run(["sudo", "install", "-m", "755", str(self.dir / "dscl"), "/usr/bin/dscl"], check=True)
            self.addCleanup(subprocess.run, ["sudo", "rm", "-f", "/usr/bin/dscl"])

    def chiede_controllo(self, id_):
        """Fra due richieste ci vogliono 30 secondi: prima di allora non si prova nessuna password."""
        resta = getattr(self, "ultima_richiesta", 0) + 31 - time.time()
        if resta > 5:
            visti = Path("/tmp/hml-dscl-visti")
            prima = visti.read_text() if visti.exists() else ""
            self.manda(t="esegui", id=id_ + "p", passo="comandi")
            self.assertIn("Troppo presto", self.esito(id_ + "p")["testo"])
            self.assertEqual(visti.read_text() if visti.exists() else "", prima)
        time.sleep(max(0, resta))
        self.manda(t="esegui", id=id_, passo="comandi")
        self.ultima_richiesta = time.time()

    def rifiutato(self, id_):
        self.chiede_controllo(id_)
        m = self.esito(id_)
        self.ultima_richiesta = time.time()                                     # il motore conta da quando l'ha ricevuta, non da quando è partita
        self.assertEqual((m["livello"], "pubblica" in m["testo"]), ("errore", True))
        d = self.finche(lambda d: d["blocco"], "la spiegazione")
        self.assertFalse(d["richiesta"] or d["comandi"])
        self.manda(t="comando", id=id_ + "x", testo="echo no")
        self.assertIn("spento", self.esito(id_ + "x")["testo"])

    def accendi(self):
        if perl("print password_pubblica()") != "0":                          # su Linux dscl non c'è: non si sa, quindi niente domanda
            self.rifiutato("c0")
            if not SCRIVE_ROOT:
                self.skipTest("serve sudo senza password (HML_PROVA_ROOT=1) per provare anche il controllo completo")
            self.dscl("0\n")                                                 # la password pubblica apre ancora
            self.rifiutato("c1")
            self.dscl(SBAGLIATA)
        self.chiede_controllo("cc")
        r = self.finche(lambda d: d["richiesta"])["richiesta"]
        self.assertEqual(r["parola"], "ACCETTO")
        self.risponde(r)
        self.risponde(r, parola="si")
        self.finche(lambda d: "ACCETTO" in d["errore"], "la parola sbagliata")
        self.assertFalse(self.doc()["comandi"])
        self.dice(tipo="vista")
        self.risponde(r, parola=" accetto ")
        self.aspetta(lambda m: m.get("stato") == "comandi" and m["attivo"] is True)

    @unittest.skipUnless(SCRIVE_ROOT and sys.platform == "linux", "solo su Linux, con dscl finto")
    def test_tried_again_after_the_word(self):
        """Fra la domanda e ACCETTO la password torna quella pubblica: non si accende. E non si prova a ripetizione."""
        self.entra()
        self.dscl(SBAGLIATA)
        Path("/tmp/hml-dscl-visti").unlink(missing_ok=True)
        self.manda(t="esegui", id="cc", passo="comandi")
        r = self.finche(lambda d: d["richiesta"])["richiesta"]
        self.dscl("0\n")
        self.dice(tipo="vista")
        self.risponde(r, parola="ACCETTO")
        self.assertEqual(self.esito("cc")["livello"], "errore")
        self.assertFalse(self.finche(lambda d: d["blocco"])["comandi"])
        self.assertEqual(len(Path("/tmp/hml-dscl-visti").read_text().split()), 2)
        registro = (self.casa / "Library/Logs/HackMate/assistenza.log").read_text(encoding="utf-8")
        self.assertNotIn("2026!", registro)

    def test_checks_then_commands(self):
        codice = self.entra()
        self.manda(t="comando", id="no", testo="echo presa")                    # comandi prima di ACCETTO: no
        m = self.esito("no")
        self.assertEqual((m["livello"], "spento" in m["testo"]), ("errore", True))
        self.manda(t="prendi", id="no2", percorso="/etc/hosts")
        self.assertEqual(self.esito("no2")["livello"], "errore")
        self.manda(t="esegui", id="strano", passo="vai-internet")
        self.assertIn("sconosciuta", self.esito("strano")["testo"])
        self.manda(t="esegui", id="u", passo="uscite")
        m = self.esito("u")
        self.assertEqual(m["livello"], "errore")
        self.assertIn("com.apple.WindowServer: SIGSEGV", m["dettagli"])
        file = self.aspetta(lambda m: m["t"] == "file")                         # il rapporto parte da solo all'ingresso
        testo = base64.b64decode(file["b64"]).decode()
        self.assertIn("FINE DEL RAPPORTO", testo)
        self.assertEqual((self.dir / "rapporti" / file["nome"]).read_text(encoding="utf-8"), testo)
        self.accendi()
        self.dice(tipo="vista")
        self.manda(t="comando", id="e", testo="echo ciao 10.1.2.3; echo /Users/tizio/x; (sleep 300) & exit 3")
        self.risponde(self.chiesto("echo ciao 10.1.2.3; echo /Users/tizio/x; (sleep 300) & exit 3"))       # parla di /Users: chiede
        m = self.esito("e")
        self.assertEqual((m["testo"], "ciao [ip]" in m["dettagli"], "tizio" in m["dettagli"]), ("Finito, codice 3", True, False))
        self.assertTrue(any(r["tipo"] == "comando" and r["testo"].startswith("$ echo ciao") for r in self.doc()["righe"]))
        self.dice(tipo="vista")
        self.manda(t="comando", id="r", testo=f"rm {self.dir}/launchd.log")     # pericoloso: chiede ancora
        r = self.finche(lambda d: d["richiesta"])["richiesta"]
        self.assertIn("rm ", r["testo"])
        self.risponde(r, 0)
        self.assertIn("Rifiutato", self.esito("r")["testo"])
        self.assertTrue((self.dir / "launchd.log").exists())
        self.dice(tipo="vista")
        self.manda(t="comando", id="p", testo="sudo -S id")
        self.assertIn("password", self.esito("p")["testo"])
        self.dice(tipo="vista")
        self.manda(t="comando", id="l", testo="echo parto; sleep 200")
        self.finche(lambda d: d["in_corso"])
        self.dice(tipo="ferma-comando")
        self.assertIn("Fermato", self.esito("l")["testo"])
        m = self.aspetta(lambda m: m.get("stato") == "comandi" and m["attivo"] is False)        # la finestra non si vede più
        self.assertIn("non si vede bene", m["motivo"])
        self.assertFalse(self.sleep_vivi())
        registro = (self.casa / "Library/Logs/HackMate/assistenza.log").read_text(encoding="utf-8")
        self.assertIn("$ echo ciao", registro)
        self.assertNotIn(codice, registro)
        self.dice(tipo="stacca")
        self.aspetta(lambda m: m.get("stato") == "fine")
        self.assertEqual(self.finche(lambda d: d["fase"] == "spento")["codice"], "")
        self.dice(tipo="collega")
        self.assertNotEqual(self.finche(lambda d: d["codice"])["codice"], codice)               # codice nuovo
        self.assertEqual(len([m for m in self.console.visti if m["t"] == "esito" and m["id"] == "e" and m["livello"] == "errore"]), 1)

    def test_the_yes_is_for_the_text_on_the_screen(self):
        self.entra()
        self.accendi()
        self.dice(tipo="vista")                                                 # vale 8 secondi, e su una macchina lenta passano
        uno, due, tre = (self.dir / n for n in ("uno", "due", "tre"))
        self.manda(t="comando", id="x", testo=f"touch {uno}")
        prima = self.chiesto(f"touch {uno}")
        self.assertNotIn("x", prima["id"])
        self.dice(tipo="vista")
        self.manda(t="comando", id="x", testo=f"touch {due}")                   # stesso numero, altro testo: una alla volta
        self.assertIn("aspetta risposta", self.aspetta(lambda m: m["t"] == "esito" and m["id"] == "x" and m["livello"] == "errore")["testo"])
        self.risponde(prima, testo=f"touch {due}")                              # la finestra mostrava altro
        self.finche(lambda d: not d["richiesta"] and "testo diverso" in json.dumps(d["righe"]), "testo diverso")
        for numero in ("x", ""):
            self.dice(tipo="vista")
            self.manda(t="comando", id=numero, testo=f"touch {due}")
            dopo = self.chiesto(f"touch {due}")
            self.assertNotEqual(dopo["id"], prima["id"])
            self.risponde(prima)                                                # un sì in ritardo, per la domanda di prima
            self.dice(tipo="passo", ok=1, id=numero)
            time.sleep(1)
            self.assertEqual(self.doc()["richiesta"]["id"], dopo["id"])
            self.assertFalse(uno.exists() or due.exists())
            self.risponde(dopo, 0)
            self.finche(lambda d: not d["richiesta"])
        self.dice(tipo="vista")
        self.manda(t="comando", id="x", testo=f"touch {tre}")
        self.risponde(self.chiesto(f"touch {tre}"))
        self.finche(lambda d: tre.exists(), "il comando accettato")
        self.assertFalse(uno.exists() or due.exists())
        self.assertFalse((self.stato / "stato.json").exists())                  # niente che un comando possa riscrivere
        self.dice(tipo="vista")
        (self.dir / "nome innocuo").symlink_to(self.dir / "launchd.log")        # di un file si mostra il vero percorso
        self.manda(t="prendi", id="f", percorso=str(self.dir / "nome innocuo"))
        self.risponde(self.chiesto(str((self.dir / "launchd.log").resolve())), 0)
        self.dice(tipo="vista")
        self.manda(t="comando", id="lungo", testo="sudo echo " + "a" * 300)     # nella richiesta della password non ci starebbe
        self.assertIn("Troppo lungo", self.esito("lungo")["testo"])

    def sleep_vivi(self) -> str:
        out = subprocess.run(["ps", "-axo", "pid=,args="], capture_output=True, text=True).stdout
        return "\n".join(r for r in out.splitlines() if re.search(r"\bsleep (?:200|300|400)$", r))

    def test_window_dies_everything_stops(self):
        self.entra()
        self.aspetta(lambda m: m["t"] == "file")
        self.accendi()
        self.dice(tipo="vista")
        self.manda(t="comando", id="l", testo="sleep 400 & sleep 400")
        self.finche(lambda d: d["in_corso"])
        time.sleep(1.5)
        self.assertTrue(self.sleep_vivi())
        self.proc.stdin.close()                                                 # la finestra è caduta (WindowServer)
        self.proc.wait(20)
        self.assertFalse(self.sleep_vivi())
        self.aspetta(lambda m: m.get("stato") == "fine")
        self.assertEqual(len(list((self.dir / "rapporti").glob("rapporto-mac-*.txt"))), 1)      # il rapporto resta
        self.assertIn("la finestra si è chiusa", (self.casa / "Library/Logs/HackMate/assistenza.log").read_text(encoding="utf-8"))

    def test_report_without_network(self):
        self.server.shutdown()
        self.finche(lambda d: True)
        self.dice(tipo="rapporto")
        d = self.finche(lambda d: d["file"], "rapporto", 120)
        testo = Path(d["file"]).read_text(encoding="utf-8")
        for c_e in ("RAPPORTO DEL MAC", "com.apple.WindowServer: SIGSEGV", "3555 command buffer", "FINE DEL RAPPORTO"):
            self.assertIn(c_e, testo)
        self.assertEqual(d["fase"], "spento")

    def test_refused(self):
        self.finche(lambda d: True)
        self.dice(tipo="collega")
        self.connetti(self.finche(lambda d: d["codice"])["codice"])
        self.manda(t="ciao", nome="X")
        self.finche(lambda d: d["fase"] == "chiede")
        self.dice(tipo="accesso", ok=0, cid=self.doc()["ospite_cid"])
        self.aspetta(lambda m: m.get("stato") == "rifiutato")
        self.assertEqual({m["t"] for m in self.console.visti}, {"stato"})

    def test_guard_of_administrator_commands(self):
        """La parte che gira da amministratore: esce col comando, e lo uccide se il motore se ne va o si preme Ferma."""
        segno = self.dir / "acceso"
        testo = perl("print testo_guardia();")                                  # non rilegge motore.pl dal disco
        self.assertLess(len(testo), 12_000)

        def guardia(comando, motore=os.getpid()):
            segno.touch()
            return subprocess.Popen([PERL, "-e", testo, str(motore), str(segno), base64.b64encode(comando.encode()).decode()],
                                    stdout=subprocess.PIPE, text=True)
        out, _ = guardia("echo fatto; exit 4").communicate(timeout=20)
        self.assertEqual(out.split(), ["fatto", "HMLCODICE", "4"])
        p = guardia("sleep 300 & sleep 300")
        time.sleep(1.5)
        segno.unlink()
        self.assertIn("fermato", p.communicate(timeout=20)[0])
        self.assertFalse(self.sleep_vivi())
        finto = subprocess.Popen(["sleep", "2"])
        p = guardia("sleep 300", finto.pid)
        finto.wait()
        self.assertIn("fermato", p.communicate(timeout=20)[0])
        self.assertFalse(self.sleep_vivi())


if __name__ == "__main__":
    signal.signal(signal.SIGPIPE, signal.SIG_DFL) if hasattr(signal, "SIGPIPE") else None
    unittest.main()
