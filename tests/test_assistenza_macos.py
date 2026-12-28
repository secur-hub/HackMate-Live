"""HackMate Assistenza per il macOS installato (anathema/nel-disco/assistenza): il motore in perl confrontato con i moduli
della live, e un dialogo intero col portalino finto. Senza perl si salta; il dialogo vuole anche /usr/bin/curl.

Esecuzione: python3 -m unittest tests.test_assistenza_macos
"""

import base64
import json
import os
import plistlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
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

    def test_no_door_left_open(self):
        for f in (MOTORE, APP / "Resources/finestra.js"):
            testo = f.read_text(encoding="utf-8")
            for no in ("LISTEN", "listen(", "sudo -S", "-k,", "--insecure", "LaunchAgent", "LaunchDaemon", "LoginItem"):
                self.assertNotIn(no, testo, f"{f.name}: {no}")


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
                "Provisioning UDID: 00008103-000A1B2C3D4E001E": "3D4E", "BSSID : aa:bb:cc:dd:ee:ff": "ee:ff", "/Users/tizio/x": "tizio"}
        out = json.loads(perl("local $/; my $j = JSON::PP->new->utf8; print $j->encode([map { pulisci($_) } @{$j->decode(<STDIN>)}]);", dati=json.dumps(list(casi))))
        for (prima, segreto), dopo in zip(casi.items(), out):
            self.assertNotIn(segreto, dopo, prima)
        utili = ["HMLMetal: 3555 command buffer, 0 errori", "com.anathema.driver.AnathemaRE 1.0.1", "AppleIntelKBLGraphics 16.0.4.1 versione", "cpus=1 debug=0x100"]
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

    def test_commands(self):
        out = perl("""while (<STDIN>) { chomp; s/\\\\n/\\n/g; print join(',', testo_valido(caratteri($_)) ne '' ? 1 : 0, pericoloso($_), vietato($_)), qq{\\n} }""",
                   dati="\n".join(["ls -l /Library/Logs", "rm -rf x", "r''m x", "diskutil list", "cat ~/Documents/a", "sudo -S ls", "sudo dmesg", "a\u202eb", "",
                                   "osascript -e 'display dialog \"x\" with hidden answer'", "security find-generic-password -w", "ls formato", "nvram -p"]) + "\n").split()
        self.assertEqual(out, ["1,0,0", "1,1,0", "1,1,0", "1,1,0", "1,1,0", "1,0,1", "1,0,0", "0,0,0", "0,0,0", "1,1,1", "1,1,1", "1,0,0", "1,1,0"])


class MacosSpento(Base):
    """Il controllo della live che legge gli stessi registri dal disco di macOS, con anathema-media."""

    def test_reads_without_mounting(self):
        ha = self.ha
        import hmlanathema as hana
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
    """Il motore come lo usa la finestra: righe JSON da stdin, stato.json, e la console dall'altra parte."""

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
        self.proc = subprocess.Popen([PERL, str(MOTORE), "--stato", str(self.stato)], stdin=subprocess.PIPE, env=ambiente)
        self.addCleanup(self.proc.wait)
        self.addCleanup(self.proc.kill)
        self.console = None

    def dice(self, **r):
        self.proc.stdin.write((json.dumps(r) + "\n").encode())
        self.proc.stdin.flush()

    def doc(self) -> dict:
        try:
            return json.loads((self.stato / "stato.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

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
        self.dice(tipo="accesso", ok=1, cid="c1")
        m = self.aspetta(lambda m: m.get("stato") == "collegato")
        self.assertIn(["uscite", "Processi usciti male (launchd)"], m["controlli"])
        self.assertIn("comandi", [p[0] for p in m["passi"]])
        return codice

    def accendi(self):
        self.manda(t="esegui", id="cc", passo="comandi")
        r = self.finche(lambda d: d["richiesta"])["richiesta"]
        self.assertEqual(r["parola"], "ACCETTO")
        self.dice(tipo="passo", ok=1, id=r["id"])
        self.dice(tipo="passo", ok=1, id=r["id"], parola="si")
        self.finche(lambda d: "ACCETTO" in d["errore"], "la parola sbagliata")
        self.assertFalse(self.doc()["comandi"])
        self.dice(tipo="vista")
        self.dice(tipo="passo", ok=1, id=r["id"], parola=" accetto ")
        self.aspetta(lambda m: m.get("stato") == "comandi" and m["attivo"] is True)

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
        segno = self.dir / "segno"
        self.dice(tipo="vista")
        self.manda(t="comando", id="e", testo=f"echo ciao 10.1.2.3; echo /Users/tizio/x; (sleep 300; touch {segno}) & exit 3")
        m = self.esito("e")
        self.assertEqual((m["testo"], "ciao [ip]" in m["dettagli"], "tizio" in m["dettagli"]), ("Finito, codice 3", True, False))
        self.assertTrue(any(r["tipo"] == "comando" and r["testo"].startswith("$ echo ciao") for r in self.doc()["righe"]))
        self.dice(tipo="vista")
        self.manda(t="comando", id="r", testo=f"rm {self.dir}/launchd.log")     # pericoloso: chiede ancora
        r = self.finche(lambda d: d["richiesta"])["richiesta"]
        self.assertIn("rm ", r["testo"])
        self.dice(tipo="passo", ok=0, id=r["id"])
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
        self.assertIn("visibile", m["motivo"])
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

    def sleep_vivi(self) -> str:
        out = subprocess.run(["ps", "-axo", "pid=,args="], capture_output=True, text=True).stdout
        return "\n".join(r for r in out.splitlines() if re.search(r"\bsleep (?:200|300|400)$", r))

    def test_window_dies_everything_stops(self):
        self.entra()
        self.aspetta(lambda m: m["t"] == "file")
        self.accendi()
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
        self.dice(tipo="accesso", ok=0, cid="c1")
        self.aspetta(lambda m: m.get("stato") == "rifiutato")
        self.assertEqual({m["t"] for m in self.console.visti}, {"stato"})

    def test_guard_of_administrator_commands(self):
        """La parte che gira da amministratore: esce col comando, e lo uccide se il motore se ne va o si preme Ferma."""
        segno = self.dir / "acceso"

        def guardia(comando, motore=os.getpid()):
            segno.touch()
            return subprocess.Popen([PERL, str(MOTORE), "--guardia", str(motore), str(segno), base64.b64encode(comando.encode()).decode()],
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
