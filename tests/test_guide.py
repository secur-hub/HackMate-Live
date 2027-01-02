"""Prova "a schermo spento" della procedura guidata: percorre tutti i passi
con dati finti e controlla i codici di uscita. Richiede Textual (lo stesso
pacchetto usato da HackMate); senza, i test vengono saltati.

Esecuzione: python3 -m unittest discover -s tests
"""

import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))

try:
    import textual  # noqa: F401  (serve solo sapere se c'è)
    HAVE_TEXTUAL = True
except ImportError:
    HAVE_TEXTUAL = False

DISKS = [
    {"name": "sda", "dev": "/dev/sda", "size": 15_500_000_000, "model": "Kingston DT", "boot": True,
     "mounted": False, "parts": [{"name": "sda1", "label": "HACKMATE_LIVE", "fstype": "iso9660", "size": 4 * 10**8}]},
    {"name": "sdb", "dev": "/dev/sdb", "size": 31_000_000_000, "model": "SanDisk [Ultra]", "boot": False,
     "mounted": False, "parts": [{"name": "sdb1", "label": "FOTO", "fstype": "exfat", "size": 3 * 10**10}]},
    {"name": "sdc", "dev": "/dev/sdc", "size": 2_000_000_000, "model": "Piccola", "boot": False,
     "mounted": False, "parts": []},
]
HW = {
    "error": "", "worst_level": "warn",
    "summary": [["Processore", "Intel Core i5-8350U [prova]"], ["Firmware", "UEFI, Secure Boot attivo"]],
    "checks": [
        {"id": "sb", "level": "warn", "title": "Secure Boot attivo", "detail": "Dettaglio [x]", "fix": "Disattivalo."},
        {"id": "ram", "level": "ok", "title": "Memoria sufficiente", "detail": "", "fix": ""},
    ],
    "corrections": [{"field": "cpu_vendor", "old": "genuineintel", "new": "intel", "reason": "r"}],
}
STAMBHA_OK = {
    "version": "0.6.5", "verdict": "ok", "todo": 1,
    "items": [
        {"id": "stambha-secure-boot", "level": "warn", "title": "Secure Boot attivo", "detail": "Dettaglio [y]",
         "fix": "Disattiva Secure Boot."},
        {"id": "stambha-gpu", "level": "ok", "title": "Scheda video supportata", "detail": "RTX 3060", "fix": ""},
    ],
}
MACOS_SEQUOIA = {
    "status": "ok", "recommended": {"version": "15", "name": "macOS Sequoia (15)"}, "position": 2,
    "source": "hackmate",
    "available": [{"version": "26", "name": "macOS Tahoe (26)"}, {"version": "15", "name": "macOS Sequoia (15)"},
                  {"version": "14", "name": "macOS Sonoma (14)"}],
    "reasons": [{"id": "macos-audio", "max": "15", "title": "Audio integrato: in macOS Tahoe (26) resta muto",
                 "detail": "ALC257 [z]: Apple ha tolto AppleHDA."}],
    "notes": [{"id": "macos-wifi-intel", "title": "Wi-Fi Intel", "detail": "Si gestisce con HeliPort."}],
}
KEXTS = {
    "items": [
        {"id": "kext-lilu", "level": "warn", "any_of": ["Lilu"], "what": "Base di quasi tutti gli altri kext",
         "effect": "senza, macOS non si avvia"},
        {"id": "kext-ethernet", "level": "warn", "any_of": ["LucyRTL8125Ethernet"],
         "what": "Rete cablata: Realtek RTL8125 (2.5GbE)", "effect": "senza, la presa di rete non funziona"},
        {"id": "kext-wifi", "level": "info", "any_of": ["itlwm", "AirportItlwm"], "what": "Wi-Fi Intel",
         "effect": "senza, il Wi-Fi integrato non funziona in macOS"},
    ],
    "hackmate": ["Lilu", "LucyRTL8125Ethernet", "itlwm", "RestrictEvents"],
}
STAMBHA_NO = {
    "version": "0.6.5", "verdict": "no", "todo": 0,
    "items": [{"id": "stambha-gpu", "level": "block", "title": "Scheda video non supportata da Stambha",
               "detail": "GTX 1060", "fix": "Serve una NVIDIA più recente."}],
}


@unittest.skipUnless(HAVE_TEXTUAL, "Textual non installato")
class GuideFlow(unittest.TestCase):
    def setUp(self):
        self.run_dir = Path(tempfile.mkdtemp(prefix="hml-guide-"))
        os.environ["HML_RUN"] = str(self.run_dir)
        os.environ["HML_GUIDE_LOG"] = str(self.run_dir / "guide.log")
        os.environ.pop("HML_LANG", None)
        os.environ["HML_HACKMATE_HOME"] = str(self.run_dir / "hackmate")     # nessuna cronologia vera
        for mod in ("guide", "hmlaggiorna", "hmlassist", "hmlanathema", "hmlaudio", "hmlcorrezioni", "hmlsys", "hmli18n"):
            sys.modules.pop(mod, None)
        import hmlsys as hs
        import guide
        self.hs, self.guide = hs, guide
        self.fixes = {"fatte": [], "mancate": [], "scheda": "", "annullabile": False, "annullate": False, "errore": ""}
        guide.hmlcorrezioni.correggi = lambda part, macos="": dict(self.fixes)      # mai un disco vero nei test
        (self.run_dir / "mode").write_text("ram")
        (self.run_dir / "bootdisk").write_text("sda")
        (self.run_dir / "keymap").write_text("it")
        (self.run_dir / "lang").write_text("it\n")        # lingua già scelta: niente schermata iniziale
        self.detached = []
        hs.set_keymap = lambda code: (self.run_dir / "keymap").write_text(code)
        hs.interfaces = lambda: [{"name": "eth0", "wifi": False, "carrier": True, "ip": "10.0.0.2", "driver": "x"}]
        hs.check_internet = lambda timeout=7: {"ok": True, "stage": "ok", "message": "", "clock_fixed": "",
                                                "apple": True}
        hs.rfkill_state = lambda: {"soft": False, "hard": False}
        hs.usb_disks = lambda: DISKS
        hs.on_battery = lambda: {"laptop": False, "ac": None, "percent": None}
        hs.detach_disk = lambda name: (self.detached.append(name), True)[1]
        hs.probe_hardware = lambda: (hs.write(hs.HW_CACHE, json.dumps(HW)), HW)[1]
        hs.verify_stick = lambda: {"found": True, "part": "/dev/sdb1", "opencore": True, "config": True,
                                   "recovery": True}
        guide.hana.cpu_disks = lambda: []                  # mai una partizione EFI vera nei test
        guide.hana.cpu_damaged = lambda: []
        guide.hagg.dischi = lambda: []
        guide.hana.cpu_advice = lambda: {"cores": 4, "threads": 4, "default": "1", "try": True, "tried": True, "why": "intel"}

    def _run(self, coro):
        return asyncio.run(coro)

    def test_f9_disco_di_macos(self):
        """F9 → «Apri il disco di macOS»: apre in sola lettura (hmlmacosdisco, qui finto) e propone la shell di root."""
        guide = self.guide
        import hmlmacosdisco
        risposte = [{"ok": False, "trovato": False, "volumi": [], "cartella": "", "problemi": [],
                     "messaggio": "Nessun macOS trovato sui dischi (nessuna partizione APFS o HFS+)."},
                    {"ok": True, "trovato": True, "cartella": "/mnt/macos/nvme0n1p2", "problemi": [], "messaggio": "Aperto.",
                     "volumi": [{"tipo": "dati", "dove": "/mnt/macos/nvme0n1p2/Dati", "versione": "", "utenti": ["anathema"]}]}]

        class Finto:
            def apri(self):
                return risposte.pop(0)
        vero = hmlmacosdisco.Disco
        hmlmacosdisco.Disco = Finto
        visti = []

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(120, 45)) as pilot:
                await pilot.pause(0.5)
                for _ in range(2):
                    await pilot.press("f9")
                    await pilot.pause(0.3)
                    lst = app.screen.query_one("#choices")
                    lst.highlighted = [lst.get_option_at_index(i).id for i in range(lst.option_count)].index("macos-disco")
                    await pilot.press("enter")
                    await pilot.pause(0.8)
                    scelte = app.screen.query_one("#choices")
                    voci = [str(scelte.get_option_at_index(i).prompt) for i in range(scelte.option_count)]
                    visti.append(" ".join((self._texts(app.screen) + " " + " ".join(voci)).split()))
                    await pilot.press("escape")
                    await pilot.pause(0.3)
        try:
            self._run(go())
        finally:
            hmlmacosdisco.Disco = vero
        self.assertIn("Nessun macOS trovato", visti[0])
        self.assertIn("cd /mnt/macos/nvme0n1p2", visti[1])
        self.assertIn("Apri la shell di root", visti[1])

    def test_full_path_starts_hackmate(self):
        guide, hs = self.guide, self.hs

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                await pilot.pause(0.5)
                self.assertIsInstance(app.screen, guide.WelcomeScreen)
                await pilot.press("enter")              # Inizia
                await pilot.pause(1.0)
                self.assertIsInstance(app.screen, guide.NetScreen)
                await pilot.press("enter")              # Avanti (Internet ok)
                await pilot.pause(1.0)
                self.assertIsInstance(app.screen, guide.HwScreen)
                await pilot.press("enter")              # Avanti
                await pilot.pause(0.5)
                self.assertIsInstance(app.screen, guide.ChoiceModal)    # quale macOS?
                await pilot.press("enter")              # la prima: fino a Tahoe, con HackMate
                await pilot.pause(1.0)
                self.assertIsInstance(app.screen, guide.UsbScreen)
                await pilot.press("enter")              # prima chiavetta utilizzabile
                await pilot.pause(0.5)
                self.assertIsInstance(app.screen, guide.ConfirmModal)
                await pilot.press("enter")              # Sì, usa questa
                await pilot.pause(0.5)
                self.assertIsInstance(app.screen, guide.GoScreen)
                await pilot.press("enter")              # Avvia HackMate
                await pilot.pause(0.3)
            return app.return_value

        self.assertEqual(self._run(go()), guide.EXIT_HACKMATE)
        state = hs.load_state()
        self.assertEqual(state["target"]["dev"], "/dev/sdb")
        self.assertEqual(state["target"]["listed"], "/dev/sdb1")
        # La chiavetta di avvio non serve più: viene scollegata.
        self.assertEqual(self.detached, ["sda"])
        self.assertTrue(state["boot_detached"])

    def test_boot_stick_not_selectable_without_toram(self):
        guide = self.guide
        (self.run_dir / "mode").write_text("media")

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                app.goto(3)
                await pilot.pause(1.0)
                screen = app.screen
                names = [d["name"] for d in screen._disks]
                self.assertEqual(names[0], "sdb")                     # utilizzabile per prima
                usable = {d["name"]: screen._usable(d)[0] for d in screen._disks}
                self.assertEqual(usable, {"sdb": True, "sda": False, "sdc": False})
        self._run(go())
        self.assertEqual(self.detached, [])

    def test_too_small_stick_refused(self):
        guide = self.guide

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                app.goto(3)
                await pilot.pause(1.0)
                small = next(d for d in app.screen._disks if d["name"] == "sdc")
                self.assertFalse(app.screen._usable(small)[0])
        self._run(go())

    def test_every_stick_is_listed_with_the_reason(self):
        """Passo «Chiavetta»: una scheda SD nel lettore interno, un FAT32 sul disco intero, un'altra copia della live."""
        guide, hs = self.guide, self.hs
        (self.run_dir / "mode").write_text("media")
        whole = {"name": "sdd", "dev": "/dev/sdd", "size": 32 * 10**9, "model": "Superfloppy", "boot": False,
                 "mounted": False, "parts": [], "fstype": "vfat", "label": "TUTTO", "usb": True, "kind": "usb"}
        sd = {"name": "mmcblk0", "dev": "/dev/mmcblk0", "size": 64 * 10**9, "model": "Scheda SD", "boot": False,
              "mounted": False, "parts": [{"name": "mmcblk0p1", "label": "", "fstype": "exfat", "size": 64 * 10**9}],
              "usb": False, "kind": "sd"}
        copy = {"name": "sde", "dev": "/dev/sde", "size": 16 * 10**9, "model": "Vecchia live", "boot": False,
                "mounted": False, "live": True, "usb": True, "kind": "usb",
                "parts": [{"name": "sde1", "label": "HACKMATE_LIVE", "fstype": "iso9660", "size": 4 * 10**8}]}
        hs.usb_disks = lambda: DISKS + [whole, sd, copy]
        boot = {"name": "sda"}
        hs.boot_disk = lambda: boot["name"]
        seen = {}

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 45)) as pilot:
                app.goto(3)
                await pilot.pause(1.0)
                screen = app.screen
                usable = {d["name"]: screen._usable(d) for d in screen._disks}
                seen["usable"] = usable
                lst = screen.query_one("#usb-list")
                seen["rows"] = " ".join(str(lst.get_option_at_index(i).prompt) for i in range(lst.option_count))
                i = next(i for i, d in enumerate(screen._disks) if d["name"] == "sdd")
                screen._detail(i)
                seen["whole"] = self._texts(screen)
                boot["name"] = ""            # la live non si ritrova più per nome: la copia potrebbe essere lei
                seen["lost"] = screen._usable(copy)
        self._run(go())
        u = seen["usable"]
        self.assertEqual(u["sdd"], (True, ""))
        self.assertFalse(u["mmcblk0"][0])
        self.assertIn("solo con dispositivi USB", u["mmcblk0"][1])
        self.assertTrue(u["sde"][0])                                  # un'altra copia: si può, con l'avviso
        self.assertIn("scheda SD, non USB", seen["rows"])
        self.assertIn("contiene HackMate-Live", seen["rows"])
        self.assertIn("su tutto il disco (senza partizioni)", seen["whole"])
        self.assertFalse(seen["lost"][0])
        self.assertIn("potrebbe essere la chiavetta da cui sta funzionando", seen["lost"][1])

    def test_report_without_a_prepared_stick_goes_to_any_stick(self):
        """«Salva rapporto» quando HackMate non ha preparato la chiavetta: si sceglie una chiavetta qualsiasi."""
        guide, hs = self.guide, self.hs
        (self.run_dir / "guide-stage").write_text("post")
        hs.verify_stick = lambda: {"found": False, "part": "", "opencore": False, "config": False, "recovery": False}
        hs.save_candidates = lambda: [
            {"part": "/dev/sdc1", "disk": "sdc", "label": "", "fstype": "ntfs", "model": "Toshiba", "size": 32 * 10**9,
             "ok": True},
            {"part": "", "disk": "sdd", "label": "", "fstype": "", "model": "Nuova", "size": 8 * 10**9, "ok": False,
             "why": "è vuota", "todo": ""}]
        saved = []
        hs.copy_report_to_stick = lambda report_dir, part="", fstype="vfat": (saved.append((part, fstype)), (True, "ok"))[1]
        hs.REPORT_DIR.mkdir(parents=True, exist_ok=True)

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 45)) as pilot:
                await pilot.pause(1.0)
                self.assertIn("Non trovo una chiavetta preparata da HackMate", self._texts(app.screen))
                report = app.screen.query_one("#report")
                self.assertFalse(report.disabled)
                report.press()
                await pilot.pause(0.6)
                self.assertIsInstance(app.screen, guide.SaveTargetModal)
                await pilot.press("enter")
                await pilot.pause(0.6)
        self._run(go())
        self.assertEqual(saved, [("/dev/sdc1", "ntfs")])

    def test_post_stage_and_poweroff(self):
        guide = self.guide
        (self.run_dir / "guide-stage").write_text("post")

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(80, 25)) as pilot:
                await pilot.pause(1.0)
                self.assertIsInstance(app.screen, guide.PostScreen)
                await pilot.press("enter")              # Spegni (chiavetta pronta: fuoco lì)
                await pilot.pause(0.5)
                self.assertIsInstance(app.screen, guide.ConfirmModal)
                await pilot.press("enter")
                await pilot.pause(0.3)
            return app.return_value

        self.assertEqual(self._run(go()), guide.EXIT_POWEROFF)

    def test_menu_shell_and_text_mode(self):
        guide = self.guide
        (self.run_dir / "text-mode").write_text("")

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(80, 25)) as pilot:
                await pilot.pause(0.5)
                self.assertTrue(app.text_mode)
                self.assertEqual(app.sym.ok, "[OK]")
                await pilot.press("f9")
                await pilot.pause(0.3)
                for _ in range(9):
                    await pilot.press("down")
                await pilot.press("enter")              # Apri una shell (dopo le due voci di Anathema)
                await pilot.pause(0.3)
            return app.return_value

        self.assertEqual(self._run(go()), guide.EXIT_SHELL)

    def test_wifi_network_with_a_password(self):
        """Dalla 1.8 alla 1.10 la finestra della password del Wi-Fi non si apriva: due classi con lo stesso nome."""
        guide, hs = self.guide, self.hs
        joined = []
        hs.interfaces = lambda: [{"name": "wlan0", "wifi": True, "carrier": False, "ip": "", "driver": "iwlwifi"}]
        hs.check_internet = lambda timeout=7: {"ok": False, "stage": "nolink", "message": "Nessun cavo",
                                               "clock_fixed": "", "apple": True}
        hs.wifi_scan = lambda iface: [{"ssid": "Casa [5G]", "signal": -50, "freq": 5200, "security": "psk"}]
        hs.wifi_connect = lambda *a: (joined.append(a), (True, "Collegato"))[1]

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                await pilot.pause(0.5)
                app.goto(1)
                await pilot.pause(1.5)
                await pilot.press("enter")              # la prima rete dell'elenco
                await pilot.pause(0.3)
                self.assertIsInstance(app.screen, guide.WifiPasswordModal)
                self.assertIn("Casa [5G]", self._texts(app.screen))
                await pilot.press(*"segreta-1", "enter")
                await pilot.pause(0.5)

        self._run(go())
        self.assertEqual(joined, [("wlan0", "Casa [5G]", "segreta-1", "psk")])

    # -- modalità assistita ------------------------------------------------------

    def _assist(self, **state) -> list:
        """L'agente finto: stato() restituisce 'state', le risposte della guida finiscono nell'elenco."""
        ha, answers = self.guide.hassist, []
        self.assist = dict({"pid": 1, "fase": "attesa", "codice": "ABCD-EFGH-JKMN-2345"}, **state)
        ha.stato = lambda: self.assist
        ha.rispondi = lambda **c: answers.append(c)
        ha.indirizzo = lambda: "https://esempio.it/a/"
        return answers

    def test_assisted_mode_start_and_stop(self):
        guide = self.guide
        self._assist()
        code, self.assist = self.assist, {}
        guide.hassist.avvia = lambda: (setattr(self, "assist", code), (True, ""))[1]
        guide.hassist.ferma = lambda: setattr(self, "assist", {})

        async def go():
            for size in ((80, 25), (110, 37)):
                app = guide.Guide()
                async with app.run_test(size=size) as pilot:
                    await pilot.pause(0.5)
                    await pilot.press("f9", *["down"] * 10, "enter")
                    await pilot.pause(0.6)
                    self.assertIsInstance(app.screen, guide.AssistScreen)
                    self.assertIn("https://esempio.it/a/", self._texts(app.screen))
                    await pilot.press("enter")              # Avvia
                    await pilot.pause(1.5)
                    self.assertIn("ABCD-EFGH-JKMN-2345", self._texts(app.screen))
                    self.assertIn("F10", self._texts(app.screen))
                    await pilot.press("enter")              # Torna alla guida: l'avviso resta
                    await pilot.pause(1.3)
                    self.assertIsInstance(app.screen, guide.WelcomeScreen)
                    self.assertIn("ASSISTENZA ATTIVA", self._texts(app.screen))
                    await pilot.press("f10")
                    await pilot.pause(1.5)
                    self.assertEqual(self.assist, {})
                    self.assertNotIn("ASSISTENZA ATTIVA", self._texts(app.screen))

        self._run(go())

    def test_assisted_mode_asks_every_time(self):
        guide = self.guide
        mark = guide.hassist.impronta
        answers = self._assist(fase="chiede", ospite={"cid": "c1", "nome": "Peppe [x]", "rid": "r1"})

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(80, 25)) as pilot:
                await pilot.pause(1.5)
                self.assertIsInstance(app.screen, guide.ConfirmModal)
                self.assertIn("Peppe [x]", self._texts(app.screen))
                await pilot.press("enter")                  # il fuoco è sul no
                await pilot.pause(1.3)
                self.assertEqual(answers.pop(), {"tipo": "accesso", "ok": False, "rid": "r1", "impronta": mark("r1", "c1", "Peppe [x]")})
                self.assertNotIsInstance(app.screen, guide.ConfirmModal)    # la stessa domanda non torna
                self.assist.update(ospite={"cid": "c2", "nome": "Peppe", "rid": "r2"})
                await pilot.pause(1.3)
                await pilot.press("right", "enter")
                self.assertEqual(answers.pop(), {"tipo": "accesso", "ok": True, "rid": "r2", "impronta": mark("r2", "c2", "Peppe")})
                self.assist.update(fase="collegato", chi="Peppe", ospite={}, richiesta={"id": "x", "rid": "1", "passo": "vai-pronti"})
                await pilot.pause(1.3)
                await pilot.press("enter")                  # sì, ma senza chiavetta scelta non si può
                await pilot.pause(0.2)
                self.assertFalse(answers.pop()["ok"])
                self.assertIsInstance(app.screen, guide.WelcomeScreen)
                self.assist.update(richiesta={"id": "x", "rid": "2", "passo": "vai-internet"})
                await pilot.pause(1.3)
                await pilot.press("enter")
                await pilot.pause(0.5)
                self.assertEqual(answers.pop(), {"tipo": "passo", "ok": True, "rid": "2", "impronta": mark("2", "vai-internet", "")})
                self.assertIsInstance(app.screen, guide.NetScreen)
                self.assist.update(richiesta={"id": "x", "rid": "3", "passo": "hackmate"})
                await pilot.pause(1.3)
                await pilot.press("escape")                 # Esc = no
                await pilot.pause(0.2)
                self.assertFalse(answers.pop()["ok"])
                self.assist.update(richiesta={"id": "x", "rid": "4", "passo": "hackmate"})
                await pilot.pause(1.3)
                await pilot.press("enter")
                await pilot.pause(0.3)
            return app.return_value

        self.assertEqual(self._run(go()), guide.EXIT_HACKMATE)
        self.assertEqual(answers.pop(), {"tipo": "passo", "ok": True, "rid": "4", "impronta": mark("4", "hackmate", "")})

    def test_full_control_is_a_separate_yes_and_always_visible(self):
        guide = self.guide
        mark = guide.hassist.impronta
        answers = self._assist(fase="collegato", chi="Peppe", richiesta={"id": "x", "rid": "1", "passo": "comandi"})
        shown = []
        guide.hassist.mostra = lambda: shown.append(1)
        guide.hassist.ferma = lambda: setattr(self, "assist", {})

        async def go():
            for size in ((80, 25), (110, 37)):
                app = guide.Guide()
                self.assist.update(richiesta={"id": "x", "rid": f"a{size[0]}", "passo": "comandi"}, comandi={})
                async with app.run_test(size=size) as pilot:
                    await pilot.pause(1.5)
                    self.assertIsInstance(app.screen, guide.TypeModal)
                    self.assertIn("qualsiasi comando", self._texts(app.screen))
                    self.assertIn("l'unica interruzione sicura è spegnere il computer o staccare la rete", self._texts(app.screen))
                    self.assertNotIn("interrompe tutto", self._texts(app.screen))
                    for button in app.screen.query("Button"):       # si deve vedere tutto anche a 80x25
                        self.assertTrue(app.screen.region.contains_region(button.region), (size, button.region))
                    await pilot.press("enter")                      # senza la parola è un no
                    await pilot.pause(0.2)
                    self.assertEqual(answers.pop(), {"tipo": "passo", "ok": False, "rid": f"a{size[0]}",
                                                     "impronta": mark(f"a{size[0]}", "comandi", "")})
                    self.assist.update(richiesta={"id": "x", "rid": f"b{size[0]}", "passo": "comandi"})
                    await pilot.pause(1.3)
                    await pilot.press(*"ACCETTO", "enter")
                    await pilot.pause(0.2)
                    self.assertEqual({k: v for k, v in answers.pop().items() if k in ("ok", "parola")},
                                     {"ok": True, "parola": "ACCETTO"})
                    self.assertEqual(shown, [])
                    voce = {"n": 1, "ora": "10:00:00", "testo": "ls [b]x", "uscita": "uno\ndue [/x]", "esito": ""}
                    self.assist.update(richiesta={}, comandi={"attivo": True, "voci": [voce]})
                    await pilot.pause(2.3)
                    self.assertIsInstance(app.screen, guide.AssistCommandsScreen)
                    text = self._texts(app.screen)
                    for part in ("Peppe", "ls [b]x", "due [/x]", "in corso"):
                        self.assertIn(part, text)
                    self.assertTrue(shown)
                    await pilot.press("escape", "f9")               # non si nasconde
                    await pilot.pause(0.2)
                    self.assertIsInstance(app.screen, guide.AssistCommandsScreen)
                    self.assist.update(richiesta={"id": "x", "rid": f"c{size[0]}", "passo": "comando", "testo": "mkfs.vfat /dev/sdb1"})
                    await pilot.pause(1.3)
                    self.assertIsInstance(app.screen, guide.AssistCommandModal)
                    self.assertIn("mkfs.vfat /dev/sdb1", self._texts(app.screen))
                    self.assertIn("1 riga, 19 caratteri", self._texts(app.screen))
                    self.assertFalse(app.screen.query_one("#yes").disabled, "si vede tutto")
                    shown.clear()
                    await pilot.pause(1.2)
                    self.assertTrue(shown)                          # sotto la domanda il riquadro c'è ancora
                    await pilot.press("enter")                      # il fuoco è sul no
                    await pilot.pause(0.2)
                    self.assertEqual(answers.pop(), {"tipo": "passo", "ok": False, "rid": f"c{size[0]}",
                                                     "impronta": mark(f"c{size[0]}", "comando", "mkfs.vfat /dev/sdb1")})
                    await pilot.press("enter")                      # Togli il controllo completo
                    await pilot.pause(0.2)
                    self.assertEqual(answers.pop(), {"tipo": "comandi-fine"})
                    self.assist.update(richiesta={}, comandi={"attivo": False})
                    await pilot.pause(1.3)
                    self.assertIsInstance(app.screen, guide.WelcomeScreen)
                    shown.clear()
                    self.assist.update(comandi={"attivo": True, "voci": [], "gruppo": size[0] != 80})
                    await pilot.pause(1.3)
                    await pilot.press("f10")
                    await pilot.pause(1.5)
                    self.assertEqual(self.assist, {})
                    self.assertIsInstance(app.screen, guide.WelcomeScreen)
                    said = " ".join(n.message for n in app._notifications)
                    self.assertIn("spegni il computer o stacca la rete", said)
                    (self.assertIn if size[0] == 80 else self.assertNotIn)("cgroup non disponibile", said)
                answers.clear(), shown.clear()
                self._assist(fase="collegato", chi="Peppe").clear()
                guide.hassist.mostra = lambda: shown.append(1)
                guide.hassist.rispondi = lambda **c: answers.append(c)

        self._run(go())

    def test_only_the_assistance_question_may_cover_the_command_panel(self):
        """Sotto la domanda dell'assistenza il riquadro vale come visto; sotto qualunque altra finestra no."""
        guide = self.guide
        self._assist(fase="collegato", chi="Peppe", comandi={"attivo": True, "voci": []})
        shown = []
        guide.hassist.mostra = lambda: shown.append(1)

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(80, 25)) as pilot:
                await pilot.pause(2.5)
                self.assertIsInstance(app.screen, guide.AssistCommandsScreen)
                for req in ({"rid": "r1", "passo": "vai-internet"}, {"rid": "r2", "passo": "comandi"}):
                    self.assist.update(richiesta=dict(req, id="x"))
                    await pilot.pause(2.3)
                    self.assertIsInstance(app.screen, (guide.ConfirmModal, guide.TypeModal))
                    shown.clear()
                    await pilot.pause(2.2)
                    self.assertTrue(shown, req)
                    app.push_screen(guide.ConfirmModal("Altro", "copre tutto", "Sì"))       # sopra la domanda
                    await pilot.pause(0.2)
                    shown.clear()
                    await pilot.pause(2.2)
                    self.assertEqual(shown, [])
                    app.pop_screen()
                    await pilot.press("escape")
                    await pilot.pause(0.2)
                self.assist.update(richiesta={})
                app.push_screen(guide.ConfirmModal("Altro", "copre il riquadro", "Sì"))
                await pilot.pause(0.2)
                shown.clear()
                await pilot.pause(2.2)
                self.assertEqual(shown, [])

        self._run(go())

    def test_a_long_command_must_be_seen_to_the_end(self):
        guide = self.guide
        text = "\n".join(["ls [b]x"] + [f"echo {i}" for i in range(28)] + ["rm -rf /mnt \\"])
        voce = {"n": 1, "ora": "10:00:00", "testo": "a\nb", "uscita": "\n".join(f"riga {i}" for i in range(90)), "esito": "Finito"}

        async def go():
            for size in ((80, 25), (110, 37)):
                answers = self._assist(fase="collegato", chi="Peppe", comandi={"attivo": True, "voci": [voce]})
                guide.hassist.mostra = lambda: None
                app = guide.Guide()
                async with app.run_test(size=size) as pilot:
                    await pilot.pause(2.5)
                    self.assertIsInstance(app.screen, guide.AssistCommandsScreen)
                    text_now = self._texts(app.screen)
                    for part in ("$ (2 righe, 3 caratteri)\n  1  a\n  2  b", "│ riga 0", "↑ continua sopra"):
                        self.assertIn(part, text_now)
                    self.assist.update(richiesta={"id": "x", "rid": "r1", "passo": "comando", "testo": text})
                    await pilot.pause(1.6)
                    self.assertIsInstance(app.screen, guide.AssistCommandModal)
                    shown = self._texts(app.screen)
                    for part in ("30 righe", "↓ continua", "  1  ls [b]x", " 30  rm -rf /mnt \\"):
                        self.assertIn(part, shown)
                    for button in app.screen.query("Button"):
                        self.assertTrue(app.screen.region.contains_region(button.region), (size, button.region))
                    yes = app.screen.query_one("#yes")
                    self.assertTrue(yes.disabled)
                    await pilot.press("right", "enter")         # il fuoco resta sul no: «Esegui» è spento
                    await pilot.pause(0.3)
                    self.assertEqual([a["ok"] for a in answers], [False])
                    self.assist.update(richiesta={"id": "x", "rid": "r2", "passo": "comando", "testo": text})
                    await pilot.pause(1.6)
                    await pilot.press(*["pagedown"] * 8)
                    await pilot.pause(0.5)
                    self.assertIn("Fine del comando", self._texts(app.screen))
                    await pilot.press("right", "enter")
                    await pilot.pause(0.3)
                    self.assertEqual((answers[-1]["ok"], answers[-1]["rid"]), (True, "r2"))
                    self.assertEqual(answers[-1]["impronta"], guide.hassist.impronta("r2", "comando", text))

        self._run(go())

    def test_a_question_leaves_the_screen_with_its_request(self):
        """La richiesta scade, cambia o viene ritirata: la domanda si chiude da sola e non risponde per un'altra."""
        guide = self.guide
        answers = self._assist(fase="collegato", chi="Peppe", richiesta={"id": "1", "rid": "r1", "passo": "vai-internet"})

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(80, 25)) as pilot:
                await pilot.pause(1.5)
                self.assertIn("Apri il passo Internet", self._texts(app.screen))
                self.assist.update(richiesta={})                                    # scaduta
                await pilot.pause(1.3)
                self.assertIsInstance(app.screen, guide.WelcomeScreen)
                self.assist.update(richiesta={"id": "1", "rid": "r2", "passo": "vai-internet"})
                await pilot.pause(1.3)
                self.assist.update(richiesta={"id": "1", "rid": "r3", "passo": "comandi"})     # stesso id, altra cosa
                await pilot.pause(2.3)
                self.assertIsInstance(app.screen, guide.TypeModal)
                self.assertIn("qualsiasi comando", self._texts(app.screen))
                await pilot.press("escape")
                await pilot.pause(0.2)
                self.assertEqual([(a["rid"], a["ok"]) for a in answers], [("r3", False)])
                self.assist.update(richiesta={"id": "1", "rid": "r4", "passo": "vai-internet"})
                await pilot.pause(1.3)
                self.assertIsInstance(app.screen, guide.ConfirmModal)
                self.assist.update(richiesta={"id": "1", "rid": "r5", "passo": "riavvia"})
                await pilot.press("enter")                          # prima che la domanda si chiuda: non vale
                await pilot.pause(0.1)
                self.assertEqual(len(answers), 1)
                self.assertIsInstance(app.screen, guide.WelcomeScreen)
                self.assist.clear()
                await pilot.pause(1.2)

        self._run(go())

    # -- la seconda strada: macOS 27 con Stambha -------------------------------

    def _hardware_with(self, stambha: dict) -> None:
        hs = self.hs
        doc = dict(HW, stambha=stambha)
        hs.probe_hardware = lambda: (hs.write(hs.HW_CACHE, json.dumps(doc)), doc)[1]

    def test_stambha_card_on_the_hardware_step(self):
        guide = self.guide
        self._hardware_with(STAMBHA_OK)

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                app.goto(2)
                await pilot.pause(1.0)
                text = self._texts(app.screen)
                self.assertIn("MACOS 27 CON STAMBHA", text)
                self.assertIn("ha i requisiti di Stambha", text)
                self.assertIn("va sistemato 1 punto", text)
                self.assertIn("Disattiva Secure Boot.", text)
                self.assertIn("Scheda video supportata", text)
                self.assertIn("Dettaglio [y]", text)          # le parentesi quadre restano testo
                self.assertIn("Dal menu F9 puoi preparare un rapporto hardware", text)
                # Il riquadro deve occupare spazio sullo schermo, non solo esistere:
                # un contenitore senza altezza resta invisibile anche se pieno.
                box = app.screen.query_one("#hw-stambha")
                self.assertGreaterEqual(box.outer_size.height, 5)
                self.assertTrue(all(w.outer_size.height > 0 for w in box.children))
        self._run(go())

    def test_stambha_card_keeps_its_height_on_a_long_page(self):
        # Su un computer vero gli avvisi riempiono più di una schermata: il
        # riquadro di Stambha, in fondo, non deve ridursi a zero righe.
        guide = self.guide
        self._hardware_with(STAMBHA_OK)

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 16)) as pilot:
                app.goto(2)
                await pilot.pause(1.0)
                box = app.screen.query_one("#hw-stambha")
                self.assertGreaterEqual(box.outer_size.height, 5)
                self.assertTrue(all(w.outer_size.height > 0 for w in box.children))
        self._run(go())

    def test_stambha_speed_estimate_on_the_hardware_step(self):
        guide = self.guide
        speed = {"level": "fair", "title": "Velocità attesa: discreta, con qualche freno",
                 "brakes": [{"id": "stambha-speed-core", "weight": "mild", "text": "Il processore ha 4 core [k]."}],
                 "helps": ["processore con AVX2", "disco NVMe"],
                 "note": "È una stima dai componenti, non una misura."}
        self._hardware_with(dict(STAMBHA_OK, speed=speed))

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 16)) as pilot:
                app.goto(2)
                await pilot.pause(1.0)
                text = self._texts(app.screen)
                self.assertIn("Velocità attesa: discreta, con qualche freno", text)
                self.assertIn("• Il processore ha 4 core [k].", text)
                self.assertIn("A favore: processore con AVX2, disco NVMe.", text)
                self.assertIn("non una misura", text)
                box = app.screen.query_one("#hw-stambha")
                self.assertTrue(all(w.outer_size.height > 0 for w in box.children))
        self._run(go())

    def test_no_speed_estimate_no_lines(self):
        guide = self.guide
        for speed in (None, "x", {}):
            self._hardware_with(dict(STAMBHA_NO, speed=speed))

            async def go():
                app = guide.Guide()
                async with app.run_test(size=(100, 37)) as pilot:
                    app.goto(2)
                    await pilot.pause(1.0)
                    text = self._texts(app.screen)
                    self.assertIn("non ha i requisiti di Stambha", text)
                    self.assertNotIn("Velocità", text)
                    self.assertNotIn("A favore", text)
            self._run(go())

    # ------------------------------------------------------------------
    # Quale macOS scegliere e controllo dei kext sulla chiavetta
    # ------------------------------------------------------------------
    def _hardware_doc(self, **extra) -> dict:
        hs = self.hs
        doc = dict(HW, **extra)
        hs.probe_hardware = lambda: (hs.write(hs.HW_CACHE, json.dumps(doc)), doc)[1]
        return doc

    def _stick(self, kexts, macos="", wifi="itlwm") -> None:
        """Chiavetta completa con questi kext; HackMate ha registrato questa scelta."""
        hs = self.hs
        hs.verify_stick = lambda: {"found": True, "part": "/dev/sdb1", "opencore": True, "config": True,
                                   "recovery": True, "kexts": kexts}
        if macos:
            hs.HACKMATE_HISTORY.mkdir(parents=True, exist_ok=True)
            (hs.HACKMATE_HISTORY / "1.json").write_text(json.dumps(
                {"timestamp": 1.0, "macos_version": macos, "wifi_kext_mode": wifi}))

    def test_recommended_macos_on_the_hardware_step(self):
        guide = self.guide
        self._hardware_doc(macos=MACOS_SEQUOIA)

        async def go(size):
            app = guide.Guide()
            async with app.run_test(size=size) as pilot:
                app.goto(2)
                await pilot.pause(1.0)
                text = self._texts(app.screen)
                self.assertIn("QUALE MACOS SCEGLIERE", text)
                self.assertIn("Consigliato per questo computer: macOS Sequoia (15)", text)
                self.assertIn("Perché non una più recente:", text)
                self.assertIn("in macOS Tahoe (26) resta muto", text)
                self.assertIn("ALC257 [z]", text)                    # le parentesi quadre restano testo
                self.assertIn("tra 3 versioni, da macOS Sonoma (14) a macOS Tahoe (26)", text)
                self.assertIn("Si gestisce con HeliPort.", text)
                box = app.screen.query_one("#hw-macos")
                self.assertGreaterEqual(box.outer_size.height, 6)
                self.assertTrue(all(w.outer_size.height > 0 for w in box.children))
                await pilot.press("enter")                          # Avanti: quale macOS?
                await pilot.pause(0.5)
                self.assertIn("per questo computer consiglio macOS Sequoia (15)", self._texts(app.screen))
        self._run(go((100, 40)))
        self._run(go((100, 16)))          # pagina più lunga dello schermo: il riquadro non si azzera

    def test_macos_box_variants(self):
        guide = self.guide
        cases = (
            (dict(MACOS_SEQUOIA, position=1, reasons=[], notes=[],
                  recommended={"version": "26", "name": "macOS Tahoe (26)"}),
             ("Consigliato per questo computer: macOS Tahoe (26)", "È anche la più recente"), "Perché non"),
            (dict(MACOS_SEQUOIA, status="compromise"),
             ("La più adatta tra quelle che HackMate propone: macOS Sequoia (15)",), "Consigliato per"),
            (dict(MACOS_SEQUOIA, status="blocked", recommended=None, position=0, reasons=[], notes=[]),
             ("Nessun consiglio finché restano gli ostacoli",), "Consigliato per"),
            (dict(MACOS_SEQUOIA, status="none", recommended=None, position=0, available=[], reasons=[], notes=[]),
             ("HackMate non propone alcuna versione",), "Consigliato per"),
        )

        async def go(advice, present, absent):
            self._hardware_doc(macos=advice)
            self.hs.HW_CACHE.unlink(missing_ok=True)
            app = guide.Guide()
            async with app.run_test(size=(100, 40)) as pilot:
                app.goto(2)
                await pilot.pause(1.0)
                text = self._texts(app.screen)
                for needle in present:
                    self.assertIn(needle, text)
                self.assertNotIn(absent, text)
        for advice, present, absent in cases:
            with self.subTest(status=advice["status"], position=advice["position"]):
                self._run(go(advice, present, absent))

    def test_no_macos_data_no_box(self):
        guide = self.guide

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                app.goto(2)
                await pilot.pause(1.0)
                self.assertNotIn("QUALE MACOS SCEGLIERE", self._texts(app.screen))
                self.assertTrue(app.screen.query_one("#hw-macos").has_class("hidden"))
        self._run(go())

    def test_cheat_sheet_says_which_row_to_take(self):
        guide, hs = self.guide, self.hs
        target = {"name": "sdb", "dev": "/dev/sdb", "listed": "/dev/sdb1", "model": "SanDisk", "bytes": 31 * 10**9}

        async def go(advice):
            doc = dict(HW, **({"macos": advice} if advice else {}))
            hs.write(hs.HW_CACHE, json.dumps(doc))
            app = guide.Guide()
            async with app.run_test(size=(100, 45)) as pilot:
                app.state["target"] = target
                app.goto(4)
                await pilot.pause(0.8)
                return self._texts(app.screen)

        text = self._run(go(MACOS_SEQUOIA))
        self.assertIn("scendi con la freccia giù fino a macOS Sequoia (15) (riga 2 dell'elenco)", text)
        self.assertIn("La prima riga, macOS Tahoe (26)", text)
        self.assertNotIn("lascia la versione proposta", text)
        first = dict(MACOS_SEQUOIA, position=1, recommended={"version": "26", "name": "macOS Tahoe (26)"})
        text = self._run(go(first))
        self.assertIn("lascia la prima riga, macOS Tahoe (26)", text)
        self.assertNotIn("freccia giù", text)
        for advice in (None, dict(MACOS_SEQUOIA, status="blocked", recommended=None, position=0)):
            text = self._run(go(advice))
            self.assertIn("lascia la versione proposta", text)
        self.assertIn("WRITE /dev/sdb1", text)

    def test_post_screen_confirms_kexts_and_version(self):
        guide, hs = self.guide, self.hs
        (self.run_dir / "guide-stage").write_text("post")
        hs.write(hs.HW_CACHE, json.dumps(dict(HW, macos=MACOS_SEQUOIA, kexts=KEXTS)))
        self._stick(["Lilu", "LucyRTL8125Ethernet", "itlwm", "RestrictEvents"], "macOS Sequoia (15)")

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 45)) as pilot:
                await pilot.pause(1.0)
                text = self._texts(app.screen)
                self.assertIn("La chiavetta è pronta.", text)
                self.assertIn("CONTROLLI SULLA CHIAVETTA", text)
                self.assertIn("Driver (kext): 4 sulla chiavetta; ci sono tutti", text)
                self.assertIn("macOS scelto: macOS Sequoia (15), la versione consigliata", text)
                self.assertIn("1. IMPOSTA IL BIOS", text)
                self.assertEqual(app.focused.id, "primary")          # Spegni
        self._run(go())

    def test_post_screen_reports_a_missing_important_kext(self):
        guide, hs = self.guide, self.hs
        (self.run_dir / "guide-stage").write_text("post")
        hs.write(hs.HW_CACHE, json.dumps(dict(HW, macos=MACOS_SEQUOIA, kexts=KEXTS)))
        self._stick(["Lilu", "itlwm"], "macOS Tahoe (26)")

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 50)) as pilot:
                await pilot.pause(1.0)
                text = self._texts(app.screen)
                self.assertIn("le manca un driver importante", text)
                self.assertNotIn("La chiavetta è pronta.", text)
                self.assertIn("Rete cablata: Realtek RTL8125 (2.5GbE)", text)
                self.assertIn("manca LucyRTL8125Ethernet", text)
                self.assertIn("senza, la presa di rete non funziona", text)
                self.assertIn("altri che HackMate di solito include: RestrictEvents", text)
                self.assertIn("questo non posso correggerlo io.", text)
                self.assertNotIn("Wi-Fi Intel", text)                 # quello c'è
                # versione più recente di quella consigliata: lo dico, con il motivo
                self.assertIn("macOS scelto: macOS Tahoe (26).", text)
                self.assertIn("consigliavo macOS Sequoia (15)", text)
                self.assertIn("in macOS Tahoe (26) resta muto", text)
                self.assertIn("1. IMPOSTA IL BIOS", text)             # le istruzioni restano
                self.assertEqual(app.focused.id, "hackmate")         # Riapri HackMate
                self.assertTrue(app.screen.query_one("#post-verdict").has_class("warn"))
        self._run(go())

    # -- correzioni automatiche della chiavetta -------------------------------
    def test_post_screen_shows_the_fixes_and_can_remove_them(self):
        guide = self.guide
        (self.run_dir / "guide-stage").write_text("post")
        self.fixes.update(fatte=["itlwm", "tastiera", "usb"], scheda="Dell Latitude 5285", annullabile=True)
        calls = []

        def revert(part):
            calls.append(part)
            self.fixes.update(fatte=[], annullabile=False, annullate=True)
            return True, "di nuovo come prima"
        guide.hmlcorrezioni.ripristina = revert

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 45)) as pilot:
                await pilot.pause(1.0)
                text = self._texts(app.screen)
                self.assertIn("Ho riconosciuto il computer (Dell Latitude 5285)", text)
                self.assertIn("Wi-Fi Intel: messo il driver giusto", text)
                self.assertIn("Dell Latitude 5285: porte USB già mappate", text)
                app.screen.query_one("#fix-revert").press()
                await pilot.pause(0.5)
                self.assertEqual(app.focused.id, "no")
                app.screen.query_one("#yes").press()
                await pilot.pause(1.0)
                text = self._texts(app.screen)
                self.assertIn("Le correzioni automatiche sono state tolte", text)
                self.assertIn("di nuovo come prima", text)
                self.assertFalse(app.screen.query("#fix-revert"))
        self._run(go())
        self.assertEqual(calls, ["/dev/sdb1"])

    def test_no_fix_section_when_there_is_nothing_to_say_and_none_on_a_broken_stick(self):
        guide, hs = self.guide, self.hs
        (self.run_dir / "guide-stage").write_text("post")
        calls = []
        guide.hmlcorrezioni.correggi = lambda part, macos="": (calls.append(part), dict(self.fixes))[1]

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 45)) as pilot:
                await pilot.pause(1.0)
                self.assertTrue(app.screen.query_one("#post-fix").has_class("hidden"))
                self.assertEqual(calls, ["/dev/sdb1"])
                hs.verify_stick = lambda: {"found": True, "part": "/dev/sdb1", "opencore": False, "config": True,
                                           "recovery": True}
                app.screen.verify()
                await pilot.pause(1.0)
                self.assertEqual(calls, ["/dev/sdb1"])          # incompleta: non la tocco
        self._run(go())

    # -- audio sperimentale per Tahoe (IOAudioHDA) ---------------------------
    def _audio_stick(self, macos, **state):
        hs = self.hs
        self._stick(["Lilu", "LucyRTL8125Ethernet", "itlwm", "RestrictEvents", "AppleALC"], macos)
        audio = dict({"readable": True, "applealc": True, "applied": False, "backup": False}, **state)
        hs.verify_stick = lambda: {"found": True, "part": "/dev/sdb1", "opencore": True, "config": True,
                                   "recovery": True, "kexts": ["Lilu", "LucyRTL8125Ethernet", "itlwm",
                                                               "RestrictEvents", "AppleALC"], "audio": audio}
        (self.run_dir / "guide-stage").write_text("post")
        hs.write(hs.HW_CACHE, json.dumps(dict(HW, macos=MACOS_SEQUOIA, kexts=KEXTS)))

    def test_post_screen_offers_ioaudiohda_for_tahoe(self):
        guide = self.guide
        self._audio_stick("macOS Tahoe (26)")
        calls = []
        guide.hmlaudio.fetch = lambda: (calls.append("fetch"), (Path("/k/IOAudioHDA.kext"), ""))[1]
        guide.hmlaudio.apply = lambda part, kext: (calls.append(("apply", part, str(kext))), (True, "IOAudioHDA ok"))[1]
        seen = {}

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 45)) as pilot:
                await pilot.pause(1.0)
                seen["post"] = self._texts(app.screen)
                box = app.screen.query_one("#post-audio")
                self.assertFalse(box.has_class("hidden"))
                self.assertTrue(all(w.outer_size.height > 0 for w in box.children))
                app.screen.query_one("#audio-apply").press()
                await pilot.pause(0.5)
                self.assertIsInstance(app.screen, guide.ConfirmModal)
                seen["confirm"] = self._texts(app.screen)
                self.assertEqual(app.focused.id, "no")              # azione rischiosa: si parte da Annulla
                app.screen.query_one("#yes").press()
                await pilot.pause(1.0)
                seen["after"] = self._texts(app.screen)
        self._run(go())
        self.assertIn("AUDIO INTEGRATO IN TAHOE (SPERIMENTALE)", seen["post"])
        self.assertIn("Prova IOAudioHDA 1.0.3", seen["post"])
        self.assertIn("disattivo AppleALC (non lo cancello)", seen["confirm"])
        self.assertIn("«Rimetti AppleALC»", seen["confirm"])
        self.assertEqual(calls, ["fetch", ("apply", "/dev/sdb1", "/k/IOAudioHDA.kext")])
        self.assertIn("IOAudioHDA ok", seen["after"])

    def test_post_screen_can_put_applealc_back(self):
        guide = self.guide
        self._audio_stick("macOS Tahoe (26)", applealc=False, applied=True, backup=True)
        calls = []
        guide.hmlaudio.revert = lambda part: (calls.append(part), (True, "AppleALC di nuovo"))[1]

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 45)) as pilot:
                await pilot.pause(1.0)
                text = self._texts(app.screen)
                self.assertIn("Sulla chiavetta c'è IOAudioHDA 1.0.3", text)
                self.assertIn("sulla chiavetta c'è IOAudioHDA al posto di AppleALC", text)
                self.assertNotIn("in macOS Tahoe (26) resta muto", text)
                self.assertNotIn("Prova IOAudioHDA", text)
                app.screen.query_one("#audio-revert").press()
                await pilot.pause(0.5)
                app.screen.query_one("#yes").press()
                await pilot.pause(1.0)
                self.assertIn("AppleALC di nuovo", self._texts(app.screen))
        self._run(go())
        self.assertEqual(calls, ["/dev/sdb1"])

    def test_no_audio_offer_without_tahoe_or_on_failure(self):
        guide = self.guide
        self._audio_stick("macOS Sequoia (15)")
        guide.hmlaudio.fetch = lambda: (None, "Download non riuscito: serve Internet (cavo o Wi-Fi).")

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 45)) as pilot:
                await pilot.pause(1.0)
                self.assertTrue(app.screen.query_one("#post-audio").has_class("hidden"))
                self.assertNotIn("IOAudioHDA", self._texts(app.screen))
                # con Tahoe la proposta c'è; se il download non riesce lo dico e non tocco nulla
                self.hs.HACKMATE_HISTORY.joinpath("1.json").write_text(json.dumps(
                    {"timestamp": 1.0, "macos_version": "macOS Tahoe (26)", "wifi_kext_mode": "itlwm"}))
                app.screen.verify()
                await pilot.pause(1.0)
                app.screen.query_one("#audio-apply").press()
                await pilot.pause(0.5)
                app.screen.query_one("#yes").press()
                await pilot.pause(1.0)
                self.assertIn("serve Internet", self._texts(app.screen))
        self._run(go())

    def test_post_screen_minor_kext_and_wifi_left_alone(self):
        guide, hs = self.guide, self.hs
        (self.run_dir / "guide-stage").write_text("post")
        hs.write(hs.HW_CACHE, json.dumps(dict(HW, macos=MACOS_SEQUOIA, kexts=KEXTS)))

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 50)) as pilot:
                await pilot.pause(1.0)
                return self._texts(app.screen)

        # Wi-Fi mancante: una nota, la chiavetta resta "pronta"
        self._stick(["Lilu", "LucyRTL8125Ethernet", "RestrictEvents"], "macOS Sonoma (14)")
        text = self._run(go())
        self.assertIn("La chiavetta è pronta.", text)
        self.assertIn("manca itlwm oppure AirportItlwm", text)
        self.assertIn("più vecchio di quello consigliato (macOS Sequoia (15))", text)
        # ...ma se in HackMate si è scelto di non toccare il Wi-Fi, non è una mancanza
        self._stick(["Lilu", "LucyRTL8125Ethernet", "RestrictEvents"], "macOS Sonoma (14)", wifi="none")
        text = self._run(go())
        self.assertIn("ci sono tutti quelli che servono", text)

    def test_post_screen_says_nothing_it_cannot_check(self):
        guide = self.guide
        (self.run_dir / "guide-stage").write_text("post")     # rilevazione vecchia, chiavetta senza elenco

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 45)) as pilot:
                await pilot.pause(1.0)
                text = self._texts(app.screen)
                self.assertIn("La chiavetta è pronta.", text)
                self.assertNotIn("CONTROLLI SULLA CHIAVETTA", text)
                self.assertNotIn("kext", text)
        self._run(go())

    def test_macos_and_kexts_in_english(self):
        guide, hs = self.guide, self.hs
        (self.run_dir / "lang").write_text("en\n")
        doc = dict(HW, lang="en", macos=MACOS_SEQUOIA, kexts=KEXTS)
        hs.probe_hardware = lambda: (hs.write(hs.HW_CACHE, json.dumps(doc)), doc)[1]
        self._stick(["Lilu", "itlwm"], "macOS Tahoe (26)")

        async def go():
            app = guide.Guide()
            seen = {}
            async with app.run_test(size=(100, 50)) as pilot:
                app.goto(2)
                await pilot.pause(1.0)
                seen["hw"] = self._texts(app.screen)
                app.state["target"] = {"name": "sdb", "dev": "/dev/sdb", "listed": "/dev/sdb1", "bytes": 31 * 10**9}
                app.goto(4)
                await pilot.pause(0.8)
                seen["go"] = self._texts(app.screen)
                app.switch_screen(guide.PostScreen())
                await pilot.pause(1.0)
                seen["post"] = self._texts(app.screen)
            return seen

        seen = self._run(go())
        self.assertIn("WHICH MACOS TO PICK", seen["hw"])
        self.assertIn("Recommended for this computer: macOS Sequoia (15)", seen["hw"])
        self.assertIn("Why not a newer one:", seen["hw"])
        self.assertIn("go down with the arrow key to macOS Sequoia (15) (row 2 of the list)", seen["go"])
        self.assertIn("SCREEN BY SCREEN", seen["go"])
        self.assertIn("an important driver is missing", seen["post"])
        self.assertIn("LucyRTL8125Ethernet is missing", seen["post"])
        self.assertIn("CHECKS ON THE STICK", seen["post"])
        self.assertIn("For this computer I recommended macOS Sequoia (15)", seen["post"])
        for name, text in seen.items():
            for word in ("Consigliato", "Perché", "scelto", "manca ", "CONTROLLI", "riga "):
                self.assertNotIn(word, text, f"parola italiana «{word}» nella schermata {name}")

    def test_no_stambha_data_no_card(self):
        guide = self.guide

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                app.goto(2)
                await pilot.pause(1.0)
                self.assertNotIn("STAMBHA", self._texts(app.screen))
        self._run(go())

    def test_stambha_full_path(self):
        guide, hs = self.guide, self.hs
        self._hardware_with(STAMBHA_OK)
        seen = {}

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 40)) as pilot:
                app.goto(2)
                await pilot.pause(1.0)
                await pilot.press("enter")              # Avanti
                await pilot.pause(0.5)
                self.assertIsInstance(app.screen, guide.ChoiceModal)
                await pilot.press("down")               # macOS 27 - Stambha
                await pilot.press("enter")
                await pilot.pause(1.0)
                self.assertIsInstance(app.screen, guide.UsbScreen)
                await pilot.press("enter")
                await pilot.pause(0.5)
                seen["confirm"] = self._texts(app.screen)
                await pilot.press("enter")              # Sì, usa questa
                await pilot.pause(0.5)
                self.assertIsInstance(app.screen, guide.GoScreen)
                seen["go"] = self._texts(app.screen)
                await pilot.press("enter")              # Avvia Stambha
                await pilot.pause(0.3)
            return app.return_value

        self.assertEqual(self._run(go()), guide.EXIT_STAMBHA)
        state = hs.load_state()
        self.assertEqual(state["route"], "stambha")
        self.assertEqual(state["target"]["listed"], "/dev/sdb")      # Stambha vuole il disco intero
        self.assertEqual(hs.read(hs.STAMBHA_TARGET).strip(), "/dev/sdb")
        self.assertIn("in Stambha", seen["confirm"])
        self.assertIn("ora parte Stambha", seen["go"])
        self.assertIn("Everything on it is deleted", seen["go"])
        self.assertIn("Erase sdb (", seen["go"])                     # la domanda come la scrive Stambha
        self.assertIn("parte da «No»", seen["go"])
        self.assertNotIn("Erase and create", seen["go"])             # quella è la procedura senza chiavetta
        self.assertIn("Online", seen["go"])
        self.assertIn("sperimentale", seen["go"])
        self.assertIn("Avvia Stambha", seen["go"])
        self.assertNotIn("WRITE /dev", seen["go"])

    def test_stambha_needs_an_8_gb_stick(self):
        guide, hs = self.guide, self.hs
        stick = {"name": "sdd", "dev": "/dev/sdd", "size": 4_000_000_000, "model": "Quattro GB", "boot": False,
                 "mounted": False, "parts": []}
        hs.usb_disks = lambda: [stick]

        async def go(route):
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                app.state["route"] = route
                app.goto(3)
                await pilot.pause(1.0)
                return app.screen._usable(stick)
        self.assertEqual(self._run(go("hackmate")), (True, ""))
        usable, why = self._run(go("stambha"))
        self.assertFalse(usable)
        self.assertIn("8 GB", why)

    def test_unsuitable_computer_asks_before_going_on(self):
        guide, hs = self.guide, self.hs
        self._hardware_with(STAMBHA_NO)

        async def go(confirm_key):
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                app.goto(2)
                await pilot.pause(1.0)
                await pilot.press("enter")
                await pilot.pause(0.5)
                await pilot.press("down")
                await pilot.press("enter")              # Stambha, ma il computer non ha i requisiti
                await pilot.pause(0.5)
                self.assertIsInstance(app.screen, guide.ConfirmModal)
                self.assertIn("non ha i requisiti", self._texts(app.screen))
                await pilot.press(confirm_key)
                await pilot.pause(0.8)
                return type(app.screen).__name__, app.state.get("route")
        self.assertEqual(self._run(go("escape")), ("HwScreen", None))
        self.assertEqual(self._run(go("enter")), ("UsbScreen", "stambha"))

    def test_changing_route_forgets_the_stick(self):
        guide, hs = self.guide, self.hs
        self._hardware_with(STAMBHA_OK)

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                app.state["target"] = {"name": "sdb", "dev": "/dev/sdb", "listed": "/dev/sdb1"}
                app.goto(2)
                await pilot.pause(1.0)
                await pilot.press("enter")
                await pilot.pause(0.5)
                await pilot.press("down")
                await pilot.press("enter")
                await pilot.pause(0.8)
                return app.state.get("target")
        self.assertIsNone(self._run(go()))

    def test_route_choice_offers_anathema(self):
        guide = self.guide
        self._hardware_with(STAMBHA_OK)
        hana = guide.hana
        saved = {k: getattr(hana, k) for k in ("_mounted", "running", "requirements", "candidates")}
        self.addCleanup(lambda: [setattr(hana, k, v) for k, v in saved.items()])
        hana._mounted = lambda p: False
        hana.running = lambda: False
        hana.requirements = lambda online=None: []
        hana.candidates = lambda: []

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(110, 40)) as pilot:
                app.goto(2)
                await pilot.pause(1.0)
                await pilot.press("enter")
                await pilot.pause(0.5)
                self.assertIsInstance(app.screen, guide.ChoiceModal)
                self.assertIn("Anathema", str(app.screen.query_one("#choices").get_option_at_index(2).prompt))
                await pilot.press("down", "down", "enter")
                await pilot.pause(1.0)
                self.assertIsInstance(app.screen, guide.AnathemaScreen)
                return app.state.get("route", "hackmate")
        self.assertEqual(self._run(go()), "hackmate", "choosing Anathema does not change the route")

    def test_post_screen_for_stambha(self):
        guide, hs = self.guide, self.hs
        (self.run_dir / "guide-stage").write_text("post")
        hs.save_state({"route": "stambha", "target": {"name": "sdb", "dev": "/dev/sdb"}})
        hs.write(hs.HW_CACHE, json.dumps(dict(HW, stambha=STAMBHA_OK)))
        asked = []
        hs.verify_stambha_stick = lambda preferred="": (asked.append(preferred), {
            "found": True, "part": "/dev/sdb1", "boot": True, "config": True})[1]
        saved = []
        hs.copy_report_to_stick = lambda report_dir, part="", fstype="vfat": (saved.append(part), (True, "ok"))[1]
        hs.REPORT_DIR.mkdir(parents=True, exist_ok=True)

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 45)) as pilot:
                await pilot.pause(1.0)
                self.assertIsInstance(app.screen, guide.PostScreen)
                text = self._texts(app.screen)
                self.assertIn("Stambha si è chiuso", text)
                self.assertIn("Contiene Stambha", text)
                self.assertIn("Install macOS", text)
                self.assertIn("60 GB non allocati", text)
                self.assertIn("Disattiva Secure Boot.", text)       # il punto da sistemare di questo computer
                self.assertIn("Riapri Stambha", text)
                self.assertNotIn("OpenCore", text)
                app.screen.query_one("#report").press()
                await pilot.pause(0.8)
                app.screen.query_one("#hackmate").press()           # Riapri Stambha
                await pilot.pause(0.3)
            return app.return_value

        self.assertEqual(self._run(go()), guide.EXIT_STAMBHA)
        self.assertEqual(asked, ["sdb"])
        self.assertEqual(saved, ["/dev/sdb1"])                       # il rapporto va sulla chiavetta di Stambha

    def test_post_screen_follows_the_tool_that_just_ran(self):
        # hml-session annota quale strumento si è appena chiuso: vale più della
        # strada salvata (es. Stambha avviato dal menu di recupero).
        guide, hs = self.guide, self.hs
        (self.run_dir / "guide-stage").write_text("post")
        (self.run_dir / "last-tool").write_text("stambha\n")
        hs.save_state({"route": "hackmate"})
        hs.verify_stambha_stick = lambda preferred="": {"found": False, "part": "", "boot": False, "config": False}

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 45)) as pilot:
                await pilot.pause(1.0)
                text = self._texts(app.screen)
                self.assertIn("Stambha si è chiuso", text)
                self.assertIn("Riapri Stambha", text)
        self._run(go())

        (self.run_dir / "last-tool").write_text("hackmate\n")
        hs.save_state({"route": "stambha"})

        async def back():
            app = guide.Guide()
            async with app.run_test(size=(100, 45)) as pilot:
                await pilot.pause(1.0)
                self.assertNotIn("Stambha si è chiuso", self._texts(app.screen))
        self._run(back())

    def test_incomplete_stambha_stick(self):
        guide, hs = self.guide, self.hs
        (self.run_dir / "guide-stage").write_text("post")
        hs.save_state({"route": "stambha"})
        hs.verify_stambha_stick = lambda preferred="": {"found": False, "part": "", "boot": False, "config": False}

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                await pilot.pause(1.0)
                text = self._texts(app.screen)
                self.assertIn("Non trovo una chiavetta preparata da Stambha", text)
                self.assertNotIn("Install macOS", text)
        self._run(go())

    def test_menu_starts_stambha_without_a_stick(self):
        guide, hs = self.guide, self.hs

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                await pilot.pause(0.5)
                await pilot.press("f9")
                await pilot.pause(0.3)
                for _ in range(6):
                    await pilot.press("down")
                await pilot.press("enter")              # Avvia subito Stambha
                await pilot.pause(0.3)
            return app.return_value

        self.assertEqual(self._run(go()), guide.EXIT_STAMBHA)
        self.assertEqual(hs.read(hs.STAMBHA_TARGET).strip(), "")     # la chiavetta la chiederà Stambha
        self.assertEqual(hs.load_state()["route"], "stambha")

    def test_stambha_screens_in_english(self):
        guide, hs = self.guide, self.hs
        (self.run_dir / "lang").write_text("en\n")
        en = {"version": "0.6.5", "verdict": "experimental", "todo": 2, "items": [
            {"id": "stambha-gpu", "level": "warn", "title": "Graphics card: experimental support",
             "detail": "UHD 630", "fix": "You can try."}],
            "speed": {"level": "slow", "title": "Expected speed: low", "note": "It is an estimate.",
                      "brakes": [{"id": "stambha-speed-avx2", "weight": "strong", "text": "No AVX2."}],
                      "helps": ["NVMe disk"]}}
        doc = dict(HW, lang="en", stambha=en)
        hs.probe_hardware = lambda: (hs.write(hs.HW_CACHE, json.dumps(doc)), doc)[1]
        seen = {}

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 45)) as pilot:
                app.goto(2)
                await pilot.pause(1.0)
                seen["hw"] = self._texts(app.screen)
                app.state["route"] = "stambha"
                app.state["target"] = {"name": "sdb", "dev": "/dev/sdb", "model": "SanDisk", "bytes": 31 * 10**9,
                                       "listed": "/dev/sdb"}
                app.goto(4)
                await pilot.pause(0.8)
                seen["go"] = self._texts(app.screen)
                hs.verify_stambha_stick = lambda preferred="": {"found": True, "part": "/dev/sdb1", "boot": True,
                                                                "config": True}
                app.switch_screen(guide.PostScreen())
                await pilot.pause(1.0)
                seen["post"] = self._texts(app.screen)
        self._run(go())
        self.assertIn("MACOS 27 WITH STAMBHA", seen["hw"])
        self.assertIn("You can try", seen["hw"])
        self.assertIn("2 points have to be fixed", seen["hw"])
        self.assertIn("Expected speed: low", seen["hw"])
        self.assertIn("In its favour: NVMe disk.", seen["hw"])
        self.assertIn("Start Stambha", seen["go"])
        self.assertIn("Everything on it is deleted", seen["go"])
        self.assertIn("WHAT STAMBHA ASKS", seen["go"])
        self.assertIn("starts on \"No\"", seen["go"])
        self.assertIn("Stambha has closed", seen["post"])
        self.assertIn("Install macOS", seen["post"])
        italian = ("Avanti", "Indietro", "chiavetta", "Spegni", "sperimentale", "requisiti", "Riapri", "Avvia ")
        for name, text in seen.items():
            for word in italian:
                self.assertNotIn(word, text, f"parola italiana «{word}» nella schermata {name}")

    # -- lingua ---------------------------------------------------------------

    # ------------------------------------------------------------------
    # Rapporto hardware per Anathema (menu F9)
    ANATHEMA_DOC = {
        "text": "RAPPORTO HARDWARE PER ANATHEMA [x]\n- pci 8086:15b8 Intel I219-V: c'è un driver",
        "instructions": "Come inviarlo: apri anathema-segnalazione.html",
        "files": ["/run/hml/anathema/anathema-segnalazione.txt", "/run/hml/anathema/anathema-segnalazione.html"],
        "url": "https://github.com/summythq/anathema-hwdb/issues/new?x",
    }

    def _open_anathema(self, pilot):
        async def go():
            await pilot.press("f9")
            await pilot.pause(0.3)
            for _ in range(7):
                await pilot.press("down")
            await pilot.press("enter")                  # Rapporto hardware per Anathema
            await pilot.pause(1.2)
        return go()

    def test_anathema_report_from_the_menu(self):
        guide, hs = self.guide, self.hs
        hs.anathema_report = lambda online=True: dict(self.ANATHEMA_DOC)
        saved = []
        targets = []
        hs.save_candidates = lambda: list(targets)
        hs.copy_files_to_partition = lambda part, files, folder, fstype="vfat": (
            saved.append((part, files, folder, fstype)), (True, "Salvato sulla chiavetta"))[1]
        seen = {}

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                await pilot.pause(0.5)
                await self._open_anathema(pilot)
                self.assertIsInstance(app.screen, guide.AnathemaModal)
                seen["text"] = self._texts(app.screen)
                save = app.screen.query_one("#save")
                self.assertFalse(save.disabled)
                save.press()
                await pilot.pause(0.5)
                self.assertIsInstance(app.screen, guide.SaveTargetModal)     # nessuna chiavetta: la finestra aspetta
                seen["none"] = self._texts(app.screen)
                # la chiavetta inserita dopo, prima una vuota: compare da sola, con il motivo
                targets.append({"part": "", "disk": "sdc", "model": "Nuova", "size": 16 * 10**9, "ok": False,
                                "why": "è vuota: non ha partizioni né un file system", "todo": "Formattala altrove."})
                await pilot.pause(1.8)
                seen["empty"] = self._texts(app.screen)
                await pilot.press("enter")                                   # non si può usare: resta qui
                await pilot.pause(0.3)
                self.assertIsInstance(app.screen, guide.SaveTargetModal)
                targets.insert(0, {"part": "/dev/sdb1", "disk": "sdb", "label": "DATI", "fstype": "exfat",
                                   "model": "SanDisk", "size": 64 * 10**9, "ok": True})
                await pilot.pause(1.8)
                seen["two"] = self._texts(app.screen)
                await pilot.press("enter")
                await pilot.pause(0.8)
                self.assertIsInstance(app.screen, guide.AnathemaModal)
                seen["saved"] = self._texts(app.screen)
                await pilot.press("escape")
                await pilot.pause(0.3)
                self.assertNotIsInstance(app.screen, guide.AnathemaModal)
        self._run(go())
        self.assertIn("Anathema è un altro progetto per macOS 27", seen["text"])
        self.assertIn("RAPPORTO HARDWARE PER ANATHEMA [x]", seen["text"])          # testo, non markup
        self.assertIn("niente numeri di serie", seen["text"])
        self.assertIn("Come inviarlo", seen["text"])
        self.assertIn("Nessuna chiavetta collegata", seen["none"])
        self.assertIn("FAT32, exFAT o NTFS", seen["none"])
        self.assertIn("compare qui da sola", seen["none"])
        self.assertIn("/dev/sdc", seen["empty"])
        self.assertIn("non si può usare", seen["empty"])
        self.assertIn("è vuota", seen["empty"])
        self.assertIn("/dev/sdb1", seen["two"])
        self.assertEqual(saved, [("/dev/sdb1", self.ANATHEMA_DOC["files"], "Anathema-Rapporto", "exfat")])
        self.assertIn("Salvato sulla chiavetta", seen["saved"])

    def test_anathema_report_one_stick_saves_at_once(self):
        guide, hs = self.guide, self.hs
        hs.anathema_report = lambda online=True: dict(self.ANATHEMA_DOC)
        saved = []
        hs.save_candidates = lambda: [{"part": "/dev/sdb", "disk": "sdb", "label": "", "fstype": "ntfs",
                                       "model": "Toshiba", "size": 32 * 10**9, "ok": True}]
        hs.copy_files_to_partition = lambda part, files, folder, fstype="vfat": (saved.append((part, fstype)),
                                                                                (True, "ok"))[1]

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                await pilot.pause(0.5)
                await self._open_anathema(pilot)
                app.screen.query_one("#save").press()
                await pilot.pause(0.8)
                self.assertIsInstance(app.screen, guide.AnathemaModal)
        self._run(go())
        self.assertEqual(saved, [("/dev/sdb", "ntfs")])      # NTFS sul disco intero

    def test_anathema_report_with_two_sticks_asks_which(self):
        guide, hs = self.guide, self.hs
        hs.anathema_report = lambda online=True: dict(self.ANATHEMA_DOC)
        saved = []
        hs.save_candidates = lambda: [
            {"part": "/dev/sdb1", "label": "DATI", "fstype": "exfat", "model": "SanDisk", "size": 64 * 10**9},
            {"part": "/dev/sdc1", "label": "", "fstype": "vfat", "model": "Kingston", "size": 16 * 10**9}]
        hs.copy_files_to_partition = lambda part, files, folder, fstype="vfat": (saved.append((part, fstype)),
                                                                                (True, "ok"))[1]

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                await pilot.pause(0.5)
                await self._open_anathema(pilot)
                app.screen.query_one("#save").press()
                await pilot.pause(0.5)
                self.assertIsInstance(app.screen, guide.SaveTargetModal)
                await pilot.pause(0.3)
                await pilot.press("down")
                await pilot.press("enter")
                await pilot.pause(0.8)
        self._run(go())
        self.assertEqual(saved, [("/dev/sdc1", "vfat")])

    def test_anathema_report_failure_and_english(self):
        guide, hs = self.guide, self.hs
        (self.run_dir / "lang").write_text("en\n")
        hs.anathema_report = lambda online=True: {"error": "I could not prepare the report."}
        seen = {}

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                await pilot.pause(0.5)
                await self._open_anathema(pilot)
                seen["text"] = self._texts(app.screen)
                self.assertTrue(app.screen.query_one("#save").disabled)
        self._run(go())
        self.assertIn("Hardware report for Anathema", seen["text"])
        self.assertIn("I could not prepare the report.", seen["text"])
        self.assertIn("Save to a USB stick", seen["text"])

    # ------------------------------------------------------------------
    # Anathema: costruzione sul disco fisso (menu F9)
    def _hana(self, opened=False, running=False, built=False, phase="", progress=None, cands=None, copies=None,
              programs=False, login=("", ""), mem_ok=True, stick=False, stick_part="", intel=None, intel_on=None,
              ready=False, cpu_disks=None, opencore=None, no_gl="", refused="", written=None, no_room="", assist=False,
              damaged=None, disk_login=None, places=None):
        hana = self.guide.hana
        calls = []
        # dove mettere macOS 27 su un disco: di base solo tutto il disco (niente tabella GPT da leggere)
        hana.install_places = lambda d: (places or {}).get(d["dev"], {
            "gpt": False, "why": "", "table": "", "esp": None, "esp_why": "", "free": [], "parts": [],
            "need_free": 0, "need_part": 0, "keep": [], "bitlocker": False, "raid": False})
        hana.stick_copy_part = lambda: stick_part
        hana.on_stick = lambda: stick
        hana.open_stick_copy = lambda part="": (calls.append(("open-stick",)), (True, ""))[1]
        hana._mounted = lambda p: opened and str(p) == str(hana.area_mnt())
        hana.running = lambda: running
        hana.built = lambda: built
        hana.load_state = lambda: {"phase": phase, "dev": "/dev/nvme0n1p3", "fstype": "ntfs"}
        hana.progress = lambda: dict({"done": [], "current": "", "failed": "", "tail": [], "finished": False,
                                      "running": running}, **(progress or {}))
        hana.enough_memory_to_build = lambda: mem_ok
        hana.requirements = lambda online=None: [{"id": "ram", "ok": mem_ok, "text": "Memoria: 32 GB"},
                                                 {"id": "rete", "ok": True, "text": "Internet: collegato"},
                                                 {"id": "uefi", "ok": True, "text": "Avvio UEFI: sì"}]
        hana.candidates = lambda: cands if cands is not None else [
            {"dev": "/dev/nvme0n1p3", "fstype": "ntfs", "label": "Windows", "model": "Samsung", "size": 800 * 10**9,
             "free": 300 * 10**9, "ok": True, "why": "", "has_area": False, "usb": False},
            {"dev": "/dev/nvme0n1p4", "fstype": "ext4", "label": "dati", "model": "Samsung", "size": 150 * 10**9,
             "free": 60 * 10**9, "ok": False, "why": "solo 60 GB liberi", "has_area": False, "usb": False}]
        hana.open_area = lambda dev, fs: (calls.append(("open", dev, fs)), (True, ""))[1]
        hana.bootstrap = lambda: (calls.append(("bootstrap",)), (True, ""))[1]
        hana.source = lambda: (calls.append(("source",)), (True, ""))[1]
        self.passwords = []
        hana.start = lambda phase, *a, licenses=False, extra=None, password="": (
            self.passwords.append(password),
            calls.append(("start", phase, *a, licenses, *([extra] if extra else []))), (True, ""))[2]
        hana.stop = lambda: calls.append(("stop",))
        hana.close_area = lambda: calls.append(("close",))
        hana.remove_area = lambda dev, fs: (calls.append(("remove", dev, fs)), (True, "Area eliminata"))[1]
        hana.usb_targets = lambda: [{"dev": "/dev/sdc", "model": "SanDisk Extreme", "size": 64 * 10**9}]
        hana.install_targets = lambda: [
            {"dev": "/dev/sdc", "name": "sdc", "model": "SanDisk Extreme", "size": 64 * 10**9, "usb": True,
             "kind": "usb", "contents": ["exFAT 64 GB"], "windows": False, "ok": True, "why": ""},
            {"dev": "/dev/nvme1n1", "name": "nvme1n1", "model": "Samsung 970", "size": 500 * 10**9, "usb": False,
             "kind": "nvme", "contents": ["NTFS (Windows) Dati 500 GB"], "windows": True, "ok": True, "why": ""},
            {"dev": "/dev/nvme0n1", "name": "nvme0n1", "model": "Samsung 980", "size": 1000 * 10**9, "usb": False,
             "kind": "nvme", "contents": [], "windows": True, "ok": False, "why": "qui c'è l'area di lavoro"}]
        hana.personal_copies = lambda: list(copies or [])
        hana.start_import = lambda copy, pw: (calls.append(("import", copy["kind"], copy["path"], pw)), (True, ""))[1]
        hana.start_import_url = lambda url, kind, pw: (calls.append(("import-url", kind, url, pw)), (True, ""))[1]
        hana.has_programs_copy = lambda: programs
        hana.copy_login = lambda: login
        hana.disk_login = lambda: disk_login or (*login, "copia")
        hana.intel_plan = lambda: dict(intel or {})
        hana.intel_state = lambda: dict(intel_on or {})
        hana.intel_ready = lambda plan, network=False, metal=False, audio="", laptop=None: bool(plan) and ready
        # («gl» in fondo solo con l'OpenGL accelerato, «portatile» solo quando la guida sceglie i driver da portatile)
        hana.start_intel = lambda plan, network=False, licenses=False, metal=False, audio="", opengl=False, laptop=None: (
            calls.append(("intel", plan["model"], network, licenses, metal, audio) + (("gl",) if opengl else ())
                         + ((("portatile", laptop),) if laptop is not None else ())),
            (True, ""))[1]
        hana.remove_intel = lambda: (calls.append(("intel-via",)), (True, "Driver Intel tolti"))[1]
        hana.opengl_space = lambda plan, network=False, metal=False, audio="", laptop=None: no_gl
        # no_room: why, or a function of (network, metal, audio, laptop, opengl) when only some choices fit
        hana.drivers_space = lambda plan, network=False, metal=False, audio="", laptop=None, opengl=False: (
            no_room(network, metal, audio, laptop, opengl) if callable(no_room) else no_room)
        hana.assist_available = lambda: assist
        hana.intel_refused = lambda: refused
        hana.written_drivers = lambda: dict(written or {})
        hana.kit_outdated = lambda: False
        hana.disk_identity = lambda d: {}
        hana.cpu_disks = lambda: [dict(d) for d in cpu_disks or []]
        hana.cpu_damaged = lambda: [dict(d) for d in damaged or []]
        hana.wait_disks = lambda: [dict(d) for d in cpu_disks or []]
        hana.wait_set = lambda dev, want: (calls.append(("cpu", want, dev)), (True, f"fatto {want}"))[1]
        hana.opencore_disks = lambda: list(opencore or [])
        for name in ("try", "cancel", "keep", "back"):
            setattr(hana, f"cpu_{name}", lambda dev, *a, n=name: (calls.append(("cpu", n, dev)), (True, f"fatto {n}"))[1])
        return calls

    async def _open_hana(self, app, pilot):
        app.push_screen(self.guide.AnathemaScreen())
        await pilot.pause(1.2)

    INTEL = {"model": "skl", "platform": "59120000", "hdmi": "D", "name": "HD 530", "laptop": False,
             "simulated": True, "network": "1", "network_id": "8086:15b8", "metal": "shaders"}
    # il PC di un amico: ASUS Z270, HD 530, Realtek RTL8111 e codec Realtek ALC887
    FRIEND = dict(INTEL, hdmi="CD", network="re", network_id="10ec:8168", audio="ioaudiohda",
                  audio_codec="Realtek ALC887", metal="desktop")

    def _intel(self, steps, **state):
        """Opens the screen with a ready copy, presses «Driver Intel» and hands over to steps(app, pilot)."""
        calls = self._hana(opened=True, built=True, **state)

        async def go():
            app = self.guide.Guide()
            async with app.run_test(size=(120, 50)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                await steps(app, pilot)
        self._run(go())
        return calls

    def test_intel_drivers_with_network(self):
        seen = {}

        async def steps(app, pilot):
            seen["state"] = self._texts(app.screen)
            await pilot.click("#third")
            await pilot.pause(0.3)
            seen["choice"] = self._texts(app.screen)
            box = app.screen.query_one("#choices")
            seen["count"] = box.option_count
            seen["options"] = [str(box.get_option_at_index(i).prompt) for i in range(box.option_count)]
            await pilot.press("down", "enter")
            await pilot.pause(0.3)
            seen["license"] = self._texts(app.screen)
            await pilot.press(*"AGREE", "enter")
            await pilot.pause(0.3)
        calls = self._intel(steps, intel=self.INTEL)
        self.assertIn("Grafica Intel HD 530", seen["state"])
        self.assertIn("solo in un simulatore", seen["choice"])
        self.assertIn("la scrivania non è ancora stata provata", " ".join(seen["choice"].split()))
        self.assertEqual(seen["count"], 3, "with and without Metal (the network goes with them), or graphics only")
        self.assertIn("Aggiungi i driver grafici Intel, la rete, senza Metal", seen["options"])
        self.assertIn("Anche la rete è stata provata solo in un simulatore", " ".join(seen["choice"].split()))
        self.assertIn("ho trovato la scheda Ethernet Intel (8086:15b8)", " ".join(seen["choice"].split()))
        self.assertIn("scrivi AGREE", seen["license"])
        self.assertIn(("intel", "skl", "1", True, False, ""), calls)

    def test_complete_stick_offers_the_drivers_by_itself(self):
        seen = {}

        async def steps(app, pilot):
            await pilot.pause(0.3)
            seen["choice"] = " ".join(self._texts(app.screen).split())
            seen["count"] = app.screen.query_one("#choices").option_count
            await pilot.press("home", "enter")
            await pilot.pause(0.3)
        calls = self._intel(steps, intel=self.INTEL, stick=True, ready=True)
        self.assertIn("non serve Internet", seen["choice"])
        self.assertEqual(seen["count"], 4, "with and without Metal, graphics only, or no drivers at all")
        self.assertIn(("intel", "skl", "1", False, True, ""), calls, "straight away: nothing is downloaded from Apple")

    def test_friend_pc_gets_network_and_sound_by_itself(self):
        """Complete stick on the friend's PC: one screen, the first choice already has Metal, network and sound."""
        seen = {}

        async def steps(app, pilot):
            await pilot.pause(0.3)
            seen["choice"] = " ".join(self._texts(app.screen).split())
            box = app.screen.query_one("#choices")
            seen["options"] = [str(box.get_option_at_index(i).prompt) for i in range(box.option_count)]
            await pilot.press("home", "enter")
            await pilot.pause(0.3)
        calls = self._intel(steps, intel=self.FRIEND, stick=True, ready=True)
        self.assertEqual(seen["options"], [
            "Aggiungi i driver grafici Intel con Metal, la rete e l'audio (prova)",
            "Aggiungi i driver grafici Intel, la rete e l'audio, senza Metal",
            "Solo i driver grafici Intel, senza altro (se qualcosa non va)",
            "Nessun driver: installa macOS 27 senza"])
        self.assertIn("ho trovato la scheda Ethernet Realtek (10ec:8168) e la aggiungo da sola", seen["choice"])
        self.assertIn("ho trovato Realtek ALC887 e lo aggiungo da solo", seen["choice"])
        self.assertIn("non serve Internet", seen["choice"])
        self.assertIn(("intel", "skl", "re", False, True, "ioaudiohda"), calls, "no AGREE: all of it is on the stick")

    def test_friend_pc_graphics_only_leaves_network_and_sound_out(self):
        async def steps(app, pilot):
            await pilot.pause(0.3)
            await pilot.press("down", "down", "enter")
            await pilot.pause(0.3)
        calls = self._intel(steps, intel=self.FRIEND, stick=True, ready=True)
        self.assertIn(("intel", "skl", "0", False, False, "", ("portatile", "0")), calls)

    def test_friend_pc_without_metal_keeps_network_and_sound(self):
        async def steps(app, pilot):
            await pilot.pause(0.3)
            await pilot.press("down", "enter")
            await pilot.pause(0.3)
        calls = self._intel(steps, intel=self.FRIEND, stick=True, ready=True)
        self.assertIn(("intel", "skl", "re", False, False, "ioaudiohda"), calls)

    def test_ready_line_names_network_and_sound(self):
        seen = {}

        async def steps(app, pilot):
            seen["state"] = " ".join(self._texts(app.screen).split())
        self._intel(steps, intel=self.FRIEND, intel_on={"modello": "skl", "rete": "re", "metal": "1",
                                                        "audio": "ioaudiohda"})
        self.assertIn("Sono pronti i driver grafici Intel, Metal, la rete Ethernet e l'audio", seen["state"])

    def test_intel_wifi_choice(self):
        seen = {}

        async def steps(app, pilot):
            await pilot.click("#third")
            await pilot.pause(0.3)
            seen["choice"] = " ".join(self._texts(app.screen).split())
            seen["count"] = app.screen.query_one("#choices").option_count
            await pilot.press("down", "enter")
            await pilot.pause(0.3)
        # intel_plan() dà già network="wifi" con una Wi-Fi da itlwm: la guida la aggiunge da sola, come la rete via cavo
        calls = self._intel(steps, intel=dict(self.INTEL, network="wifi", network_id="", wifi="24fd"), ready=True)
        self.assertEqual(seen["count"], 4, "with or without Metal, graphics only, or nothing")
        self.assertIn("mai provato su macOS 27 con una scheda vera", seen["choice"])
        self.assertIn(("intel", "skl", "wifi", False, False, ""), calls)

    def test_intel_anathema_wifi_choice(self):
        seen = {}

        async def steps(app, pilot):
            await pilot.click("#third")
            await pilot.pause(0.3)
            seen["choice"] = " ".join(self._texts(app.screen).split())
            await pilot.press("down", "enter")
            await pilot.pause(0.3)
        # intel_plan() dà network="anawifi" con la 9560 del NUC8 e la sua Ethernet Intel: la guida li aggiunge da sola
        calls = self._intel(steps, intel=dict(self.INTEL, network="anawifi", network_id="8086:15be", wifi="9df0",
                                              wifi_driver="anathema"), ready=True)
        self.assertIn("ho trovato il Wi-Fi Intel (9df0) e la scheda Ethernet Intel", seen["choice"])
        self.assertIn("driver di Anathema", seen["choice"])
        self.assertIn(("intel", "skl", "anawifi", False, False, ""), calls)

    def test_intel_desktop_uhd630_says_to_use_displayport(self):
        """F30: la UHD 630 di un PC fisso (3E92) con una presa HDMI nativa sull'uscita D: la guida dice di collegare il
        monitor a una DisplayPort, perché il driver CFL di Tahoe non accende le HDMI native."""
        seen = {}

        async def steps(app, pilot):
            seen["state"] = self._texts(app.screen)
            await pilot.click("#third")
            await pilot.pause(0.3)
            seen["choice"] = " ".join(self._texts(app.screen).split())
            await pilot.press("escape")
            await pilot.pause(0.3)
        desk = dict(self.INTEL, model="cfl", platform="3e9b0007", hdmi="no", name="UHD 630", hdmi_native="D",
                    network="1", network_id="8086:15bb", metal="never")
        self._intel(steps, intel=desk, ready=True)
        self.assertIn("Grafica Intel UHD 630", seen["state"])
        self.assertIn("solo le uscite DisplayPort", seen["choice"])
        self.assertIn("uscita D", seen["choice"])

    def _wifi_write(self, steps, rete="wifi", seen=None):
        """«Installa su un disco» with the Wi-Fi in the loader; steps(app, pilot) answers the Wi-Fi questions."""
        guide = self.guide
        calls = self._hana(opened=True, built=True, intel=dict(self.INTEL, network=rete, wifi="24fd" if rete == "wifi" else "9df0"),
                           intel_on={"modello": "skl", "rete": rete, "metal": "0"})
        ready = {"wifi": "il Wi-Fi Intel con gli adattatori", "anawifi": "il Wi-Fi Intel con il driver di Anathema"}[rete]

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(120, 50)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                self.assertIn(ready, " ".join(self._texts(app.screen).split()))
                app.screen.query_one("#primary").press()
                await pilot.pause(0.4)
                self.assertIn("A quale Wi-Fi", self._texts(app.screen))
                if seen is not None:
                    seen["question"] = " ".join(self._texts(app.screen).split())
                await steps(app, pilot)
                if not isinstance(app.screen, guide.ChoiceModal):
                    return
                await pilot.press("enter")          # what will be missing and the processors: all of them
                await pilot.pause(0.4)
                await self._login_question(app, pilot)
                await pilot.press("enter")
                await pilot.pause(0.4)
                app.screen.query_one("#typed").value = "sdc"
                app.screen.query_one("#yes").press()
                await pilot.pause(0.4)
        self._run(go())
        return [c for c in calls if c[0] == "start"]

    async def _login_question(self, app, pilot, password=""):
        """The password for macOS: Enter takes the suggested one."""
        self.assertIsInstance(app.screen, self.guide.PasswordModal)
        self.assertIn("Password per entrare in macOS", self._texts(app.screen))
        if password:
            app.screen.query_one("#secret").value = password
        await pilot.press("enter")
        await pilot.pause(0.4)

    def _wifi_answer(self, key):
        async def steps(app, pilot):
            await pilot.press("enter")
            await pilot.pause(0.3)
            app.screen.query_one("#secret").value = "Casa & figli"
            await pilot.press("enter")
            await pilot.pause(0.3)
            app.screen.query_one("#pw").value = key
            await pilot.press("enter")
            await pilot.pause(0.4)
        return steps

    def test_wifi_network_goes_to_the_disk(self):
        self.assertEqual(self._wifi_write(self._wifi_answer("parola segreta")), [
            ("start", "scrivi", "/dev/sdc", False, {"HML_WIFI_SSID": "Casa & figli", "HML_WIFI_CHIAVE": "parola segreta", "HML_CPUS": "tutti"})])

    def test_anathema_wifi_network_goes_to_the_disk_too(self):
        """HML_RETE=anawifi (the NUC8's 9560): the same questions, the same variables for «scrivi»."""
        seen = {}
        self.assertEqual(self._wifi_write(self._wifi_answer("parola segreta"), rete="anawifi", seen=seen), [
            ("start", "scrivi", "/dev/sdc", False, {"HML_WIFI_SSID": "Casa & figli", "HML_WIFI_CHIAVE": "parola segreta", "HML_CPUS": "tutti"})])
        self.assertIn("sudo sysctl -w net.anxwifi.ssid=", seen["question"], "the network can also change from macOS")

    def test_wifi_same_network_as_the_live(self):
        """La rete a cui è collegata la live si offre per prima: nome e password non si riscrivono."""
        hs = self.guide.hs
        saved = hs.live_wifi
        hs.live_wifi = lambda: {"iface": "wlan0", "ssid": "Casa", "password": "segretissima", "security": "psk"}
        seen = {}

        async def same(app, pilot):
            await pilot.press("enter")
            await pilot.pause(0.4)
        try:
            calls = self._wifi_write(same, seen=seen)
        finally:
            hs.live_wifi = saved
        self.assertEqual(calls, [("start", "scrivi", "/dev/sdc", False,
                                  {"HML_WIFI_SSID": "Casa", "HML_WIFI_CHIAVE": "segretissima", "HML_CPUS": "tutti"})])

    def test_wifi_wrong_password_writes_nothing(self):
        self.assertEqual(self._wifi_write(self._wifi_answer("corta")), [])

    def test_wifi_can_be_skipped_or_cancelled(self):
        async def skip(app, pilot):
            await pilot.press("end", "enter")
            await pilot.pause(0.4)

        async def cancel(app, pilot):
            await pilot.press("escape")
            await pilot.pause(0.4)
        self.assertEqual(self._wifi_write(skip), [("start", "scrivi", "/dev/sdc", False, {"HML_CPUS": "tutti"})])
        self.assertEqual(self._wifi_write(cancel), [])

    def test_intel_drivers_without_metal(self):
        seen = {}

        async def steps(app, pilot):
            await pilot.click("#third")
            await pilot.pause(0.3)
            seen["choice"] = self._texts(app.screen)
            await pilot.press("enter")
            await pilot.pause(0.3)
            await pilot.press(*"AGREE", "enter")
            await pilot.pause(0.3)
        calls = self._intel(steps, intel=dict(self.INTEL, network="", metal="no"))
        self.assertIn("AVX2", seen["choice"])
        self.assertIn(("intel", "skl", "0", True, False, ""), calls)

    def test_intel_drivers_need_agree(self):
        seen = {}

        async def steps(app, pilot):
            await pilot.click("#third")
            await pilot.pause(0.3)
            seen["choice"] = self._texts(app.screen)
            seen["count"] = app.screen.query_one("#choices").option_count
            await pilot.press("enter")
            await pilot.pause(0.3)
            await pilot.press(*"no", "enter")
            await pilot.pause(0.3)
            seen["end"] = self._texts(app.screen)
        calls = self._intel(steps, intel=dict(self.INTEL, name="HD 620", laptop=True, simulated=False, network="",
                                              metal="never"))
        self.assertIn("mai stati provati", seen["choice"])
        self.assertIn("non è mai stato provato", " ".join(seen["choice"].split()))
        self.assertEqual(seen["count"], 3, "laptop: «graphics only» leaves the laptop drivers out")
        self.assertIn("serve AGREE", seen["end"])
        self.assertFalse([c for c in calls if c[0] == "intel"])

    def test_intel_drivers_adapted_to_little_memory(self):
        seen = {}

        async def steps(app, pilot):
            await pilot.click("#third")
            await pilot.pause(0.3)
            seen["choice"] = self._texts(app.screen)
        self._intel(steps, intel=dict(self.INTEL, name="HD 620", laptop=True, memory="19,9", stolen_mb=32))
        self.assertIn("solo 32 MB", seen["choice"])
        self.assertIn("2560x1440", seen["choice"])
        self.assertIn("64 MB riservati", " ".join(seen["choice"].split()))

    def test_intel_drivers_refused_with_too_little_memory(self):
        seen = {}

        async def steps(app, pilot):
            seen["state"] = self._texts(app.screen)
            await pilot.click("#third")
            await pilot.pause(0.3)
            seen["choices"] = len(app.screen.query("#choices"))
        calls = self._intel(steps, intel=dict(self.INTEL, needs_mb=39, stolen_mb=32))
        self.assertIn("DVMT", seen["state"])
        self.assertEqual(seen["choices"], 0)
        self.assertFalse([c for c in calls if c[0] == "intel"])

    def test_intel_drivers_removed(self):
        seen = {}

        async def steps(app, pilot):
            seen["state"] = self._texts(app.screen)
            await pilot.click("#third")
            await pilot.pause(0.3)
            await pilot.press("end", "enter")
            await pilot.pause(0.3)
        calls = self._intel(steps, intel=self.INTEL, intel_on={"modello": "skl", "rete": "1", "metal": "1"})
        self.assertIn("Sono pronti i driver grafici Intel, Metal e la rete Ethernet", seen["state"])
        self.assertIn(("intel-via",), calls)

    def test_intel_drivers_with_opengl(self):
        seen = {}

        async def steps(app, pilot):
            await pilot.click("#third")
            await pilot.pause(0.3)
            await pilot.press("enter")                       # con Metal (e la rete)
            await pilot.pause(0.3)
            seen["opengl"] = self._texts(app.screen)
            seen["count"] = app.screen.query_one("#choices").option_count
            await pilot.press("down", "enter")               # sì, anche OpenGL
            await pilot.pause(0.3)
            seen["license"] = self._texts(app.screen)
            await pilot.press(*"AGREE", "enter")
            await pilot.pause(0.3)
        calls = self._intel(steps, intel=dict(self.INTEL, opengl=True))
        self.assertIn("SPERIMENTALE", seen["opengl"])
        self.assertIn("simulatore", seen["opengl"])
        self.assertIn("Insieme a Metal non è ancora stato provato", " ".join(seen["opengl"].split()))
        self.assertEqual(seen["count"], 2)
        self.assertIn("Tahoe 26.7.3", seen["license"])
        self.assertIn(("intel", "skl", "1", True, True, "", "gl"), calls)

    def test_intel_drivers_without_opengl(self):
        seen = {}

        async def steps(app, pilot):
            await pilot.click("#third")
            await pilot.pause(0.3)
            await pilot.press("down", "enter")               # driver e rete, senza Metal
            await pilot.pause(0.3)
            await pilot.press("enter")                       # no, solo i driver
            await pilot.pause(0.3)
            seen["license"] = self._texts(app.screen)
            await pilot.press(*"AGREE", "enter")
            await pilot.pause(0.3)
        calls = self._intel(steps, intel=dict(self.INTEL, opengl=True))
        self.assertNotIn("Tahoe 26.7.3", seen["license"])
        self.assertIn(("intel", "skl", "1", True, False, ""), calls)

    def test_complete_stick_with_opengl_asks_for_the_licenses(self):
        """On the complete stick the drivers need no Internet, accelerated OpenGL does: only then AGREE is asked."""
        seen = {}

        async def steps(app, pilot):
            await pilot.pause(0.3)
            await pilot.press("home", "enter")               # con Metal, la rete e l'audio
            await pilot.pause(0.3)
            seen["opengl"] = " ".join(self._texts(app.screen).split())
            await pilot.press("enter")                       # no
            await pilot.pause(0.3)
        calls = self._intel(steps, intel=dict(self.FRIEND, opengl=True), stick=True, ready=True)
        self.assertIn("anche con la chiavetta completa", seen["opengl"])
        self.assertIn(("intel", "skl", "re", False, True, "ioaudiohda"), calls, "without OpenGL: straight away")

        async def steps_gl(app, pilot):
            await pilot.pause(0.3)
            await pilot.press("home", "enter")
            await pilot.pause(0.3)
            await pilot.press("down", "enter")               # sì, anche OpenGL
            await pilot.pause(0.3)
            seen["license"] = self._texts(app.screen)
            await pilot.press(*"AGREE", "enter")
            await pilot.pause(0.3)
        calls = self._intel(steps_gl, intel=dict(self.FRIEND, opengl=True), stick=True, ready=True)
        self.assertIn("Tahoe 26.7.3", seen["license"])
        self.assertIn(("intel", "skl", "re", True, True, "ioaudiohda", "gl"), calls)

    def test_opengl_question_cancelled(self):
        async def steps(app, pilot):
            await pilot.click("#third")
            await pilot.pause(0.3)
            await pilot.press("enter")
            await pilot.pause(0.3)
            await pilot.press("escape")
            await pilot.pause(0.3)
        calls = self._intel(steps, intel=dict(self.INTEL, opengl=True))
        self.assertFalse([c for c in calls if c[0] == "intel"])

    def test_opengl_state_lines(self):
        seen = {}

        async def steps(app, pilot):
            seen["state"] = self._texts(app.screen)
        self._intel(steps, intel=dict(self.INTEL, opengl=True), intel_on={"modello": "skl", "rete": "0", "opengl": "1"})
        self.assertIn("Sono pronti i driver grafici Intel e l'OpenGL accelerato (sperimentale)", seen["state"])
        self._intel(steps, intel=dict(self.INTEL, opengl=True), intel_on={"modello": "skl", "opengl": "0"},
                    phase="intel", progress={"failed": "intel-opengl"})
        self.assertIn("non è stato preparato", seen["state"])
        self.assertNotIn("l'OpenGL accelerato (sperimentale)", seen["state"])
        self._intel(steps, intel=dict(self.INTEL, opengl=True), intel_on={"modello": "skl", "opengl": "1"},
                    phase="scrivi", progress={"failed": "usb-opengl", "finished": True})
        self.assertIn("non è stato copiato sul disco", seen["state"])

    def test_no_intel_button_without_known_graphics(self):
        seen = {}

        async def steps(app, pilot):
            seen["third"] = len(app.screen.query("#third"))
            seen["state"] = self._texts(app.screen)
        self._intel(steps)
        self.assertEqual(seen["third"], 0)
        self.assertNotIn("Grafica Intel", seen["state"])

    # PC fisso B85 con una Radeon e la grafica Intel spenta: rete e audio, mai Metal
    B85 = {"model": "skl", "platform": "59120000", "hdmi": "CD", "memory": "", "needs_mb": None, "name": "",
           "laptop": False, "simulated": True, "metal": "no", "opengl": False, "without_intel": True, "network": "re",
           "network_id": "10ec:8168", "wifi": "", "audio": "ioaudiohda", "audio_codec": "Realtek ALC887-VD"}

    def test_pc_without_intel_gets_network_and_sound_only(self):
        seen = {}

        async def steps(app, pilot):
            await pilot.pause(0.3)
            seen["choice"] = " ".join(self._texts(app.screen).split())
            box = app.screen.query_one("#choices")
            seen["options"] = [str(box.get_option_at_index(i).prompt) for i in range(box.option_count)]
            await pilot.press("home", "enter")
            await pilot.pause(0.3)
            seen["state"] = " ".join(self._texts(app.screen).split())
            seen["button"] = str(app.screen.query_one("#third").label)
        calls = self._intel(steps, intel=self.B85, stick=True, ready=True)
        self.assertEqual(seen["options"], ["Aggiungi la rete e l'audio", "Solo la rete (se con l'audio qualcosa non va)",
                                           "Niente: installa macOS 27 senza rete né audio"])
        self.assertIn("scheda Ethernet Realtek (10ec:8168)", seen["choice"])
        self.assertIn("non serve Internet", seen["choice"])
        self.assertEqual(seen["button"], "Rete e audio")
        self.assertNotIn("driver grafici Intel", seen["state"] + seen["choice"])
        self.assertIn("senza accelerazione grafica", seen["state"])
        self.assertIn(("intel", "skl", "re", False, False, "ioaudiohda"), calls, "no AGREE, no Metal")

    def test_stick_prepared_for_another_pc_is_noticed(self):
        """La chiavetta usata prima su un PC Intel con Metal: qui non si installa finché non si rifà la scelta."""
        seen = {}

        async def steps(app, pilot):
            await pilot.pause(0.3)
            seen["auto"] = " ".join(self._texts(app.screen).split())
            await pilot.press("escape")
            await pilot.pause(0.3)
            seen["state"] = " ".join(self._texts(app.screen).split())
            await pilot.click("#primary")
            await pilot.pause(0.3)
            seen["again"] = " ".join(self._texts(app.screen).split())
        self._intel(steps, intel=self.B85, stick=True, ready=True,
                    intel_on={"modello": "cfl", "rete": "anawifi", "audio": "ioaudiohda", "metal": "1"})
        for k in ("auto", "state", "again"):
            self.assertIn("preparato per un altro computer", seen[k], k)
        self.assertNotIn("Su quale disco", seen["again"])

    NUC = {"model": "cfl", "platform": "", "hdmi": "no", "memory": "", "needs_mb": None, "name": "Iris Plus 655",
           "laptop": False, "simulated": True, "metal": "desktop", "opengl": True, "network": "anawifi",
           "network_id": "8086:15be", "wifi": "9df0", "wifi_driver": "anathema", "audio": "ioaudiohda",
           "audio_codec": "Realtek ALC233"}

    def _install(self, answer, **state):
        """Presses «Installa su un disco» and gives the answer; returns the texts seen and the calls."""
        seen = {}

        async def steps(app, pilot):
            await pilot.pause(0.3)
            if isinstance(app.screen, self.guide.ChoiceModal):     # the complete stick offers the drivers by itself
                await pilot.press("escape")
                await pilot.pause(0.3)
            seen["state"] = " ".join(self._texts(app.screen).split())
            app.screen.query_one("#primary").press()
            await pilot.pause(0.4)
            seen["asked"] = " ".join(self._texts(app.screen).split())
            if isinstance(app.screen, self.guide.ChoiceModal):
                box = app.screen.query_one("#choices")
                seen["options"] = [str(box.get_option_at_index(i).prompt) for i in range(box.option_count)]
            await pilot.press(*answer)
            await pilot.pause(0.4)
            seen["next"] = " ".join(self._texts(app.screen).split())
        return seen, self._intel(steps, **state)

    def test_never_installs_in_silence_without_the_ready_drivers(self):
        """The NUC8: drivers on the stick, never added, and the disk got the basic loader without a word."""
        seen, calls = self._install(["enter"], intel=self.NUC, stick=True, ready=True,
                                    refused="Per i driver Intel servono circa 10 GB liberi")
        self.assertEqual(seen["options"], ["Metti prima i driver (consigliato)", "Installa senza driver"])
        self.assertIn("mancheranno: l'accelerazione grafica, la rete, l'audio", seen["asked"])
        self.assertIn("I driver sono già sulla chiavetta", seen["asked"])
        self.assertIn("servono circa 10 GB liberi", seen["asked"])
        self.assertIn("I driver non sono stati aggiunti: Per i driver Intel servono", seen["state"], "it stays on screen")
        self.assertIn("Driver grafici Intel (sperimentali)", seen["next"], "Enter takes the default: the drivers")
        self.assertEqual(calls, [])

    def test_installing_without_the_drivers_is_a_clear_choice(self):
        seen, calls = self._install(["down", "enter"], intel=self.NUC, stick=True, ready=True)
        self.assertIn("mancheranno: Metal (l'accelerazione grafica), la rete, l'audio", seen["next"], "said once more")
        self.assertNotIn(("intel-via",), calls)

    def test_another_pcs_loader_is_removed_before_installing_without_drivers(self):
        on = {"modello": "skl", "piattaforma": "59120000", "hdmi": "CD", "rete": "re", "audio": "ioaudiohda", "metal": "0",
              "senza_intel": "1"}
        seen, calls = self._install(["down", "enter"], intel=self.NUC, stick=True, ready=True, intel_on=on)
        self.assertIn("preparato per un altro computer", seen["asked"])
        self.assertIn(("intel-via",), calls)
        self.assertIn("Prima di installare macOS 27", seen["next"])

    LOW = dict(needs_mb=48, stolen_mb=32)
    FULL = "Questi driver non sono fra quelli già pronti: per prepararli servono circa 22 GB. Serve una chiavetta completa aggiornata"

    def test_low_bios_memory_is_a_clear_choice_too(self):
        """A supported PC whose BIOS reserves 32 MB: it went straight to the disks, without a word on networking and sound."""
        plan = dict(self.NUC, **self.LOW)
        seen, calls = self._install(["enter"], intel=plan, stick=True)
        self.assertEqual(seen["options"], ["Torna indietro: prima cambio il BIOS (consigliato)", "Installa senza driver"])
        self.assertIn("mancheranno: l'accelerazione grafica, la rete, l'audio", seen["asked"])
        self.assertIn("La rete e l'audio da soli non si possono mettere", seen["asked"])
        self.assertIn("Alza ad almeno 64 MB la voce DVMT Pre-Allocated", seen["asked"])
        self.assertNotIn("Su quale disco", seen["next"], "Enter goes back")
        self.assertEqual(calls, [])
        seen, calls = self._install(["down", "enter"], intel=plan, stick=True)
        self.assertNotIn("Installare macOS 27 senza i driver?", seen["next"], "going on is possible")

    def test_low_bios_memory_with_the_drivers_already_added(self):
        """The BIOS was changed after adding them: macOS would stop at startup, so they are removed first."""
        plan = dict(self.NUC, **self.LOW)
        on = {"modello": "cfl", "rete": "anawifi", "audio": "ioaudiohda", "metal": "1"}
        seen, calls = self._install(["down", "enter"], intel=plan, stick=True, intel_on=on)
        self.assertIn("macOS si fermerebbe all'avvio", seen["state"])
        self.assertIn("rimette prima il caricatore di base", seen["asked"])
        self.assertNotIn("Nel caricatore non ci sono", seen["asked"])
        self.assertIn(("intel-via",), calls)

    def test_no_drivers_offered_when_the_stick_cannot_make_them(self):
        """Not among the ready loaders and 1 GB free: no «recommended» way that then fails, and no licenses to accept."""
        seen, calls = self._install(["enter"], intel=self.NUC, stick=True, no_room=self.FULL)
        self.assertIn("Serve una chiavetta completa aggiornata", seen["state"])
        self.assertEqual(seen["options"], ["Torna indietro: prima aggiorno la chiavetta (consigliato)",
                                           "Installa senza driver"])
        self.assertIn("servono circa 22 GB", seen["asked"])
        self.assertNotIn("si scaricano da Apple", seen["asked"])
        self.assertEqual(calls, [])

    def _drivers_button(self, keys, **state):
        seen = {}

        async def steps(app, pilot):
            await pilot.pause(0.3)
            app.screen.query_one("#third").press()
            await pilot.pause(0.4)
            seen["asked"] = " ".join(self._texts(app.screen).split())
            box = app.screen.query("#choices")
            seen["options"] = [str(box.first().get_option_at_index(i).prompt) for i in range(box.first().option_count)] \
                if box else []
            await pilot.press(*keys)
            await pilot.pause(0.4)
            seen["next"] = " ".join(self._texts(app.screen).split())
        return seen, self._intel(steps, **state)

    def test_the_drivers_button_says_why_instead_of_asking_the_licenses(self):
        for plan in (self.NUC, self.B85):
            seen, calls = self._drivers_button(["escape"], intel=plan, stick=True, no_room=self.FULL)
            self.assertEqual(seen["options"], [])
            self.assertIn("Serve una chiavetta completa aggiornata", seen["asked"])
            self.assertNotIn("AGREE", seen["asked"])
            self.assertEqual(calls, [])

    def test_only_the_choices_with_room_are_offered(self):
        """The loader without Metal is ready, Metal would need 22 GB."""
        seen, calls = self._drivers_button(["escape"], intel=self.NUC, stick=True,
                                           no_room=lambda net, metal, audio, laptop, gl: self.FULL if metal or gl else "")
        self.assertTrue(seen["options"])
        self.assertFalse([o for o in seen["options"] if "con Metal" in o], seen["options"])
        self.assertIn("servono circa 22 GB", seen["asked"], "and why Metal is missing")

    def test_opengl_is_not_offered_without_the_space(self):
        seen = {}

        async def steps(app, pilot):
            await pilot.pause(0.3)
            seen["choice"] = " ".join(self._texts(app.screen).split())
            await pilot.press("home", "enter")
            await pilot.pause(0.3)
            seen["next"] = " ".join(self._texts(app.screen).split())
        calls = self._intel(steps, intel=self.NUC, stick=True, ready=True,
                            no_gl="OpenGL accelerato: qui non si può aggiungere, ce ne sono 1,15 GB")
        self.assertIn("OpenGL accelerato: qui non si può aggiungere", seen["choice"])
        self.assertNotIn("OpenGL accelerato Intel?", seen["next"])
        self.assertIn(("intel", "cfl", "anawifi", False, True, "ioaudiohda"), calls, "the same drivers, without OpenGL")

    def test_after_installing_the_disk_is_described(self):
        seen = {}

        async def steps(app, pilot):
            seen["state"] = " ".join(self._texts(app.screen).split())
        done = {"phase": "scrivi", "progress": {"finished": True}, "stick": True, "intel": self.NUC}
        self._intel(steps, **done, written={"disco": "/dev/sda", "opengl": "0"})
        self.assertIn("Driver su questo disco: grafica Intel no, Metal no, rete no, audio no", seen["state"])
        self.assertIn("installa di nuovo", seen["state"])
        self._intel(steps, **done, written={"disco": "/dev/sda", "modello": "cfl", "rete": "anawifi", "metal": "1",
                                            "audio": "ioaudiohda", "senza_intel": "0", "opengl": "0"})
        self.assertIn("grafica Intel sì, Metal sì, rete sì (Wi-Fi Intel con il driver di Anathema), audio sì", seen["state"])
        self.assertNotIn("pause dello schermo", seen["state"], "a loader of before says nothing")
        for state, warned in (("corretta", False), ("originale", True), ("sconosciuta", True)):
            self._intel(steps, **done, written={"disco": "/dev/sda", "modello": "cfl", "attesa": state})
            self.assertEqual("La correzione per le pause dello schermo non è su questo disco" in seen["state"], warned, state)
        # on AMD too: the same driver is in the basic loader; and the loader of an old copy, without the USB fix
        for on, pause, ports in (({"attesa": "originale"}, True, False), ({"caricatore": "copia"}, False, True),
                                 ({"attesa": "corretta", "caricatore": "corretto"}, False, False), ({"caricatore": "base"}, False, False)):
            self._intel(steps, **done, written={"disco": "/dev/sda", **on})
            self.assertEqual(("pause dello schermo non è" in seen["state"], "delle prese USB non è" in seen["state"]), (pause, ports), on)
        self._intel(steps, **done, written={"disco": "/dev/sda", "modello": "skl", "rete": "re", "metal": "0",
                                            "audio": "ioaudiohda", "senza_intel": "1", "opengl": "0"})
        self.assertIn("grafica Intel no, Metal no, rete sì (Ethernet Realtek), audio sì", seen["state"])

    def test_intel_graphics_without_drivers_are_explained(self):
        seen = {}

        async def steps(app, pilot):
            seen["state"] = " ".join(self._texts(app.screen).split())
            seen["third"] = len(app.screen.query("#third"))
        self._intel(steps, intel=dict(self.B85, clash=False, intel_gpu="0412"))
        self.assertIn("Scrivania senza accelerazione: per la grafica Intel di questo computer (8086:0412)", seen["state"])
        self.assertEqual(seen["third"], 1)
        self._intel(steps, intel=dict(self.B85, clash=True, intel_gpu="3e92", network="", audio=""))
        self.assertIn("potrebbero provare a guidare questa grafica (8086:3e92)", seen["state"])
        self.assertEqual(seen["third"], 0, "nothing to choose")

    def test_the_chosen_disk_goes_to_the_script(self):
        """Model and size of the disk the user saw reach «scrivi», which checks them before writing."""
        identity = {"HML_DISCO_MISURA": "64000000000", "HML_DISCO_MODELLO": "SanDisk Extreme"}

        async def steps(app, pilot):
            self.guide.hana.disk_identity = lambda d: dict(identity)
            app.screen.query_one("#primary").press()
            await pilot.pause(0.4)
            await pilot.press("enter")
            await pilot.pause(0.4)
            await self._login_question(app, pilot)
            await pilot.press("enter")
            await pilot.pause(0.4)
            app.screen.query_one("#typed").value = "sdc"
            app.screen.query_one("#yes").press()
            await pilot.pause(0.4)
        calls = self._intel(steps)
        self.assertIn(("start", "scrivi", "/dev/sdc", False, dict(identity, HML_CPUS="tutti")), calls)

    def _before_writing(self, presses, advice=None, **state):
        """From «Installa su un disco» to the disk: the texts seen after each group of keys, and the calls."""
        seen = []

        def look(app):
            box = app.screen.query("#choices")
            names = [str(box.first().get_option_at_index(i).prompt) for i in range(box.first().option_count)] if box else []
            seen.append(" ".join(" ".join([self._texts(app.screen), *names]).split()))

        async def steps(app, pilot):
            if advice is not None:
                app.screen._cpu_advice = advice
            app.screen.query_one("#primary").press()
            await pilot.pause(0.4)
            look(app)
            for keys in presses:
                await pilot.press(*keys)
                await pilot.pause(0.4)
                if isinstance(app.screen, self.guide.PasswordModal):
                    await self._login_question(app, pilot)
                look(app)
            app.screen.query_one("#typed").value = "sdc"
            app.screen.query_one("#yes").press()
            await pilot.pause(0.4)
        calls = self._intel(steps, **state)
        return seen, [c for c in calls if c[0] == "start"]

    def test_all_the_processors_from_the_start_with_a_warning(self):
        on = {"modello": "skl", "rete": "re", "audio": "ioaudiohda", "metal": "0", "opengl": "0"}
        seen, calls = self._before_writing([["enter"], ["enter"]], intel=self.B85, intel_on=on)
        self.assertIn("mancheranno: Metal (l'accelerazione grafica).", seen[0], "networking and sound are there")
        self.assertIn("su alcuni modelli può bloccarsi: schermo nero, immagine ferma o riavvii da solo", seen[0])
        self.assertNotIn("veloce", seen[0], "not measured on a real PC")
        self.assertIn("premi F9 e scegli «macOS 27 non parte? Torna a un processore»", seen[0])
        self.assertIn("Tutti i processori (consigliato)", seen[0])
        self.assertIn("Su quale disco", seen[1])
        self.assertEqual(calls, [("start", "scrivi", "/dev/sdc", False, {"HML_CPUS": "tutti"})])
        seen, calls = self._before_writing([["down", "enter"], ["enter"]], intel=self.B85, intel_on=on)
        self.assertEqual(calls[0][-1], {"HML_CPUS": "1"}, "one processor is a choice")

    def test_never_tried_on_this_model_is_said(self):
        adv = {"cores": 4, "threads": 8, "default": "tutti", "try": True, "tried": False, "why": "intel"}
        seen, calls = self._before_writing([["enter"], ["enter"]], advice=adv)
        self.assertIn("Tutti i processori (proposto: mai provato su questo modello)", seen[0])
        self.assertNotIn("consigliato", seen[0])
        self.assertEqual(calls[0][-1], {"HML_CPUS": "tutti"}, "still the proposal")

    def test_one_processor_is_the_proposal_where_the_start_hung(self):
        adv = {"cores": 10, "threads": 16, "default": "1", "try": False, "why": "hybrid"}
        seen, calls = self._before_writing([["enter"], ["enter"]], advice=adv)
        self.assertIn("Un solo processore (consigliato qui)", seen[0])
        self.assertIn("su un processore ibrido come questo", seen[0])
        self.assertEqual(calls[0][-1], {"HML_CPUS": "1"})
        seen, calls = self._before_writing([["down", "enter"], ["enter"]], advice=adv)
        self.assertEqual(calls[0][-1], {"HML_CPUS": "tutti"})

    def test_a_single_thread_has_nothing_to_choose(self):
        seen, calls = self._before_writing([["enter"], ["enter"]],
                                           advice={"threads": 1, "default": "1", "try": False, "why": "one"})
        self.assertNotIn("può bloccarsi", seen[0])
        self.assertIn("mancheranno", seen[0], "the warning on the drivers stays")
        self.assertEqual(calls[0][-1], {"HML_CPUS": "1"})

    def test_remote_assistance_is_installed_unless_refused(self):
        seen, calls = self._before_writing([["enter"], ["enter"], ["enter"]], assist=True)
        self.assertIn("resta spenta finché non la apri tu", seen[0])
        self.assertEqual(calls[0][-1], {"HML_CPUS": "tutti", "HML_NEL_DISCO": "assistenza"})
        seen, calls = self._before_writing([["down", "enter"], ["enter"], ["enter"]], assist=True)
        self.assertEqual(calls[0][-1], {"HML_CPUS": "tutti"})

    def test_the_end_says_what_starts_and_how_to_go_back(self):
        seen = {}

        async def steps(app, pilot):
            seen["state"] = " ".join(self._texts(app.screen).split())
        done = {"phase": "scrivi", "progress": {"finished": True}, "stick": True, "intel": self.NUC}
        disk = dict(self.CPU_DISK, cpus="tutti")
        self._intel(steps, **done, cpu_disks=[disk], assist=True,
                    written={"disco": "/dev/sdc", "opengl": "0", "aggiunte": "assistenza", "processori": "tutti"})
        self.assertIn("Driver su questo disco: grafica Intel no, Metal no, rete no, audio no", seen["state"])
        self.assertIn("macOS 27 parte con tutti i processori: su alcuni computer può bloccarsi", seen["state"])
        self.assertEqual(seen["state"].count("macOS 27 non parte? Torna a un processore"), 1, "said once")
        self.assertIn("Assistenza a distanza: installata, spenta finché non la apri.", seen["state"])
        self._intel(steps, **done, cpu_disks=[self.CPU_DISK], assist=True,
                    written={"disco": "/dev/sdc", "opengl": "0", "aggiunte": "", "processori": "1"})
        self.assertIn("macOS 27 parte con un solo processore, il modo più prudente", seen["state"])
        self.assertIn("Assistenza a distanza: non installata.", seen["state"])

    def _rescue(self, keys, disks, entry=1, **state):
        """F9 on the first screen → the second entry; returns the texts after each group of keys and the calls."""
        calls, seen = self._hana(cpu_disks=disks, **state), []

        async def go():
            app = self.guide.Guide()
            async with app.run_test(size=(120, 45)) as pilot:
                await pilot.pause(0.5)
                if isinstance(app.screen, self.guide.LanguageScreen):
                    await pilot.press("enter")
                    await pilot.pause(0.3)
                await pilot.press("f9")
                await pilot.pause(0.3)
                seen.append(" ".join(self._texts(app.screen).split()))
                seen.append(str(app.screen.query_one("#choices").get_option_at_index(entry).prompt))
                await pilot.press(*["down"] * entry, "enter")
                await pilot.pause(0.6)
                seen.append(" ".join(self._texts(app.screen).split()))
                for k in keys:
                    await pilot.press(*k)
                    await pilot.pause(0.5)
                    seen.append(" ".join(self._texts(app.screen).split()))
        self._run(go())
        return seen[1:], [c for c in calls if c[0] == "cpu"]

    def test_assistance_for_an_installed_macos_goes_to_a_stick(self):
        guide, hs, seen, copied, targets = self.guide, self.hs, [], [], []
        hs.save_candidates = lambda: list(targets)
        guide.hana.copy_assist = lambda part, fstype: (copied.append((part, fstype)), (True, "Salvato"))[1]

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(80, 25)) as pilot:
                await pilot.pause(0.5)
                if isinstance(app.screen, guide.LanguageScreen):
                    await pilot.press("enter")
                    await pilot.pause(0.3)
                await pilot.press("f9")
                await pilot.pause(0.3)
                await pilot.press("end", "enter")
                await pilot.pause(0.6)
                seen.append(" ".join(self._texts(app.screen).split()))        # nessuna chiavetta: aspetta
                targets[:] = [{"part": "/dev/sdb1", "label": "DATI", "fstype": "exfat", "model": "Kingston",
                               "size": 32 * 10**9}]
                await pilot.pause(1.8)                                       # compare da sola
                seen.append(" ".join(self._texts(app.screen).split()))
                await pilot.press("enter")
                await pilot.pause(0.6)
                await pilot.press("f9")                                      # anche con una sola chiavetta chiede
                await pilot.pause(0.3)
                await pilot.press("end", "enter")
                await pilot.pause(0.6)
                self.assertIsInstance(app.screen, guide.SaveTargetModal)
                await pilot.press("escape")
                await pilot.pause(0.6)
        self._run(go())
        self.assertIn("Nessuna chiavetta collegata", seen[0])
        self.assertIn("trascinala in Applicazioni", seen[0])
        self.assertIn("/dev/sdb1", seen[1])
        self.assertIn("non viene cancellato nulla", seen[1])
        self.assertEqual(copied, [("/dev/sdb1", "exfat")], "only after choosing the stick")

    def test_mac_does_not_start_go_back_to_one_processor(self):
        seen, calls = self._rescue([["enter"]], [dict(self.CPU_DISK, cpus="tutti")])
        self.assertEqual(seen[0], "macOS 27 non parte? Torna a un processore")
        self.assertIn("Il macOS 27 su /dev/sdc1 SanDisk Extreme", seen[1])
        self.assertIn("i tuoi file, i programmi e i driver restano come sono", seen[1])
        self.assertIn("prima ne salvo una copia sulla chiavetta e poi la riparo, con le mie correzioni e fsck.fat: solo quella", seen[1], "said before doing it")
        self.assertEqual(calls, [("cpu", "back", "/dev/sdc1")])
        self.assertIn("fatto back Ora riavvia", seen[2])
        seen, calls = self._rescue([["escape"]], [dict(self.CPU_DISK, cpus="tutti")])
        self.assertEqual(calls, [], "nothing without the confirmation")

    DAMAGED = {"dev": "/dev/sdc1", "model": "SanDisk Extreme", "size": 64 * 10**9, "usb": True, "sure": True}

    def test_damaged_boot_partition_is_repaired_only_after_saying_it(self):
        seen, calls = self._rescue([["enter"]], [], damaged=[self.DAMAGED])
        self.assertIn("La partizione di avvio (EFI) su /dev/sdc1 SanDisk Extreme (64 GB) è rovinata", seen[1])
        self.assertIn("ho trovato il caricatore di macOS 27", seen[1])
        self.assertIn("Prima ne salvo una copia su questa chiavetta: senza la copia non tocco niente", seen[1])
        self.assertIn("rimetto io i pezzi di cui sono certo", seen[1])
        self.assertIn("il resto lo fa fsck.fat", seen[1])
        self.assertIn("Ripara e torna a un processore", seen[1])
        self.assertEqual(calls, [("cpu", "back", "/dev/sdc1")])
        self.assertEqual(self._rescue([["escape"]], [], damaged=[self.DAMAGED])[1], [], "nothing without the confirmation")
        seen, calls = self._rescue([["enter"]], [], damaged=[dict(self.DAMAGED, sure=False)])
        self.assertIn("anche di un altro macOS: non la tocco", seen[1])
        self.assertEqual(calls, [])
        seen, calls = self._rescue([["down", "enter"], ["escape"]], [dict(self.CPU_DISK, cpus="tutti", dev="/dev/sdd1")],
                                   damaged=[self.DAMAGED])
        self.assertIn("Su quale disco?", seen[1])
        self.assertIn("su /dev/sdc1 SanDisk Extreme (64 GB) è rovinata", seen[2])

    def test_the_fix_for_the_pauses_from_the_menu(self):
        seen, calls = self._rescue([["enter"]], [dict(self.CPU_DISK, attesa="corretta")], entry=2)
        self.assertIn("Togli o rimetti la correzione delle pause", seen[0])
        self.assertIn("le pause torneranno", seen[1])
        self.assertIn("torna prima a un processore", seen[1])
        self.assertIn("non è detto che basti", seen[1])
        self.assertEqual(calls, [("cpu", "originale", "/dev/sdc1")])
        self.assertIn("fatto originale Ora riavvia", seen[2])
        seen, calls = self._rescue([["enter"]], [dict(self.CPU_DISK, attesa="originale")], entry=2)
        self.assertIn("può fermarsi 10 secondi. La rimetto?", seen[1])
        self.assertEqual(calls, [("cpu", "corretta", "/dev/sdc1")])
        self.assertEqual(self._rescue([["escape"]], [dict(self.CPU_DISK, attesa="corretta")], entry=2)[1], [], "nothing without the confirmation")
        seen, calls = self._rescue([["enter"]], [dict(self.CPU_DISK, attesa="sconosciuta")], entry=2)
        self.assertEqual(("Non ho cambiato niente" in seen[1], calls), (True, []))
        two = [dict(self.CPU_DISK, attesa="corretta"), dict(self.CPU_DISK, dev="/dev/nvme1n1p1", attesa="originale")]
        seen, calls = self._rescue([["down", "enter"], ["enter"]], two, entry=2)
        self.assertEqual(calls, [("cpu", "corretta", "/dev/nvme1n1p1")])

    def test_going_back_asks_which_disk_and_explains_when_there_is_none(self):
        other = dict(self.CPU_DISK, dev="/dev/nvme1n1p1", model="Samsung 970", cpus="tutti")
        seen, calls = self._rescue([["down", "enter"], ["enter"]], [dict(self.CPU_DISK, cpus="4"), other])
        self.assertIn("Su quale disco?", seen[1])
        self.assertEqual(calls, [("cpu", "back", "/dev/nvme1n1p1")])
        seen, calls = self._rescue([], [self.CPU_DISK])
        self.assertIn("parte già con un solo processore", seen[1])
        seen, calls = self._rescue([], [])
        self.assertIn("Non trovo dischi con macOS 27", seen[1])
        seen, calls = self._rescue([], [dict(self.CPU_DISK, cpus="tutti")], running=True)
        self.assertIn("aspetta che finisca", seen[1])
        self.assertEqual(calls, [])

    def test_own_loader_goes_straight_to_the_disk(self):
        seen = {}

        async def steps(app, pilot):
            seen["state"] = " ".join(self._texts(app.screen).split())
            await pilot.click("#primary")
            await pilot.pause(0.3)
            await pilot.press("enter")
            await pilot.pause(0.4)
            await self._login_question(app, pilot)
            seen["disk"] = " ".join(self._texts(app.screen).split())
        self._intel(steps, intel=self.B85, stick=True, ready=True,
                    intel_on={"modello": "skl", "rete": "re", "audio": "ioaudiohda", "metal": "0", "opengl": "0"})
        self.assertIn("Nel caricatore ci sono la rete e l'audio", seen["state"])
        self.assertIn("Su quale disco installare macOS 27?", seen["disk"])

    def test_after_installing_opencore_and_processors_are_explained(self):
        seen = {}

        async def steps(app, pilot):
            seen["state"] = " ".join(self._texts(app.screen).split())
        self._intel(steps, intel=self.B85, stick=True, phase="scrivi", progress={"finished": True},
                    intel_on={"modello": "skl", "rete": "re", "audio": "ioaudiohda", "metal": "0"},
                    opencore=["/dev/sdb (Vecchio disco)"],
                    cpu_disks=[{"dev": "/dev/sda1", "cpus": "1", "try": None, "tried": None, "size": 1}])
        self.assertIn("un altro caricatore (OpenCore o Clover) su /dev/sdb (Vecchio disco)", seen["state"])
        self.assertIn("premi «Processori»", seen["state"])

    def test_intel_drivers_failed(self):
        seen = {}

        async def steps(app, pilot):
            seen["state"] = self._texts(app.screen)
        self._intel(steps, intel=self.INTEL, phase="intel", progress={"failed": "intel-driver"})
        self.assertIn("non sono stati aggiunti", seen["state"])

    # -- processori di macOS 27 -----------------------------------------------------------------
    CPU_DISK = {"dev": "/dev/sdc1", "model": "SanDisk Extreme", "size": 64 * 10**9, "usb": True, "args": "-v cpus=1",
                "cpus": "1", "try": None, "tried": None, "boot_try": False, "before": False}

    def _cpu(self, steps, disks, **state):
        calls = self._hana(opened=True, built=True, stick=True, cpu_disks=disks, **state)

        async def go():
            app = self.guide.Guide()
            async with app.run_test(size=(130, 50)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                await steps(app, pilot)
        self._run(go())
        return calls

    def test_processors_one_test_boot(self):
        seen = {}

        async def steps(app, pilot):
            seen["button"] = str(app.screen.query_one("#cpu").label)
            await pilot.click("#cpu")
            await pilot.pause(0.3)
            seen["choice"] = " ".join(self._texts(app.screen).split())
            seen["count"] = app.screen.query_one("#choices").option_count
            await pilot.press("enter")
            await pilot.pause(0.5)
            seen["end"] = self._texts(app.screen)
        calls = self._cpu(steps, [self.CPU_DISK])
        self.assertEqual(seen["button"], "Processori")
        self.assertIn("oggi macOS 27 parte con un solo processore", seen["choice"])
        self.assertIn("4 core e 4 thread. La prova è consigliata", seen["choice"])
        self.assertIn("una volta sola", seen["choice"])
        self.assertEqual(seen["count"], 1, "nothing to keep yet, nothing to go back to")
        self.assertIn(("cpu", "try", "/dev/sdc1"), calls)
        self.assertIn("fatto try", seen["end"])

    def test_processors_after_the_test_can_be_kept(self):
        seen = {}

        async def steps(app, pilot):
            seen["state"] = " ".join(self._texts(app.screen).split())
            await pilot.click("#cpu")
            await pilot.pause(0.3)
            seen["count"] = app.screen.query_one("#choices").option_count
            await pilot.press("down", "enter")
            await pilot.pause(0.5)
        calls = self._cpu(steps, [dict(self.CPU_DISK, tried="tutti", boot_try=True)])
        self.assertIn("Processori (/dev/sdc1): la prova è stata fatta", seen["state"])
        self.assertEqual(seen["count"], 2, "try again, or keep it")
        self.assertIn(("cpu", "keep", "/dev/sdc1"), calls)

    def test_processors_pending_test_and_going_back(self):
        seen = {}

        async def steps(app, pilot):
            seen["state"] = " ".join(self._texts(app.screen).split())
            await pilot.click("#cpu")
            await pilot.pause(0.3)
            seen["count"] = app.screen.query_one("#choices").option_count
            await pilot.press("enter")
            await pilot.pause(0.5)
        calls = self._cpu(steps, [dict(self.CPU_DISK, **{"try": "tutti"})])
        self.assertIn("alla prossima accensione macOS 27 parte una volta con tutti", seen["state"])
        self.assertEqual(seen["count"], 1)
        self.assertIn(("cpu", "cancel", "/dev/sdc1"), calls)
        calls = self._cpu(steps, [dict(self.CPU_DISK, cpus="tutti", args="-v")])
        self.assertIn(("cpu", "back", "/dev/sdc1"), calls)

    def test_processors_two_disks_ask_which(self):
        seen = {}

        async def steps(app, pilot):
            await pilot.click("#cpu")
            await pilot.pause(0.3)
            seen["which"] = self._texts(app.screen)
            await pilot.press("down", "enter")
            await pilot.pause(0.3)
            seen["menu"] = self._texts(app.screen)
            await pilot.press("enter")
            await pilot.pause(0.5)
        other = dict(self.CPU_DISK, dev="/dev/nvme1n1p1", model="Samsung 970", usb=False)
        calls = self._cpu(steps, [self.CPU_DISK, other])
        self.assertIn("quale disco", seen["which"])
        self.assertIn("Samsung 970", seen["menu"])
        self.assertIn(("cpu", "try", "/dev/nvme1n1p1"), calls)

    def test_no_processors_button_without_a_disk_or_while_writing(self):
        seen = {}

        async def steps(app, pilot):
            seen["cpu"] = len(app.screen.query("#cpu"))
        self._cpu(steps, [])
        self.assertEqual(seen["cpu"], 0)
        self._cpu(steps, [self.CPU_DISK], running=True, phase="scrivi")
        self.assertEqual(seen["cpu"], 0, "the disk being written is not touched")

    def test_processors_in_english(self):
        (self.run_dir / "lang").write_text("en\n")
        seen = {}

        async def steps(app, pilot):
            seen["button"] = str(app.screen.query_one("#cpu").label)
            await pilot.click("#cpu")
            await pilot.pause(0.3)
            seen["choice"] = " ".join(self._texts(app.screen).split())
            lst = app.screen.query_one("#choices")
            seen["options"] = [str(lst.get_option_at_index(i).prompt) for i in range(lst.option_count)]
        self._cpu(steps, [dict(self.CPU_DISK, tried="tutti")])
        self.assertEqual(seen["button"], "Processors")
        self.assertIn("today macOS 27 starts with one processor", seen["choice"])
        self.assertEqual(seen["options"], ["Try with all the processors (one start only)",
                                           "Always use all the processors"])
        self.assertNotIn("processore", seen["choice"] + " ".join(seen["options"]))

    def test_anathema_build_starts_from_a_partition(self):
        guide = self.guide
        calls = self._hana()

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(110, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                text = self._texts(app.screen)
                self.assertIn("costruzione sul disco fisso", text)
                self.assertIn("Non formatto e non ridimensiono nulla", text)
                self.assertIn("solo 60 GB liberi", text)               # shown, but not offered
                lst = app.screen.query_one("#hana-list")
                self.assertEqual(lst.option_count, 1)
                primary = app.screen.query_one("#primary")
                self.assertGreaterEqual(primary.content_size.width, len("Prepara l'area di lavoro"),
                                        "the button grows with its new label")
                self.assertIn("/dev/nvme0n1p3  NTFS (Windows)  Windows Samsung  (300 GB liberi)",
                              str(lst.get_option_at_index(0).prompt))
                app.screen.query_one("#primary").press()
                await pilot.pause(0.4)
                self.assertIsInstance(app.screen, guide.ConfirmModal)
                app.screen.query_one("#yes").press()
                await pilot.pause(1.0)
        self._run(go())
        self.assertEqual(calls[:3], [("open", "/dev/nvme0n1p3", "ntfs"), ("bootstrap",), ("source",)])

    def test_anathema_build_needs_agree(self):
        guide = self.guide
        calls = self._hana(opened=True)

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(110, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                text = self._texts(app.screen)
                self.assertIn("Area di lavoro pronta", text)
                self.assertIn("scrivi AGREE qui sotto", text)
                app.screen.query_one("#primary").press()
                await pilot.pause(0.3)
                self.assertIn("Per avviare scrivi AGREE", self._texts(app.screen))
                self.assertEqual([c for c in calls if c[0] == "start"], [])
                app.screen.query_one("#hana-agree").value = "AGREE"
                app.screen.query_one("#primary").press()
                await pilot.pause(0.3)
        self._run(go())
        self.assertIn(("start", "completa", True), calls)

    def test_anathema_build_progress_and_failure(self):
        guide = self.guide
        self._hana(opened=True, running=True, phase="completa",
                   progress={"done": [("pacchetti", "OK", 0), ("05-src", "OK", 12)], "current": "40-aot",
                             "tail": ["m27aot: 312/1008 [x]"]})

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(110, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                text = self._texts(app.screen)
                self.assertIn("Costruzione in corso", text)
                self.assertIn("download ed estrazione di macOS 27.3", text)
                self.assertIn("ricompilazione dei programmi (la più lunga)", text)
                self.assertIn("m27aot: 312/1008 [x]", text)              # text, not markup
                self.assertIn("Ferma", str(app.screen.query_one("#primary").label))
        self._run(go())
        self._hana(opened=True, phase="completa", progress={"done": [("05-src", "ERRORE 137", 3)], "failed": "05-src"})

        async def go2():
            app = guide.Guide()
            async with app.run_test(size=(110, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                text = self._texts(app.screen)
                self.assertIn("La costruzione si è fermata a: download ed estrazione", text)
                self.assertIn("Riprova", str(app.screen.query_one("#primary").label))
        self._run(go2())

    def test_anathema_write_needs_the_disk_name(self):
        guide = self.guide
        calls = self._hana(opened=True, built=True, phase="completa", progress={"finished": True})

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(110, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                self.assertIn("Costruzione finita", self._texts(app.screen))
                app.screen.query_one("#primary").press()
                await pilot.pause(0.4)
                self.assertIsInstance(app.screen, guide.ChoiceModal)
                await pilot.press("enter")
                await pilot.pause(0.4)
                await self._login_question(app, pilot, "Prova<2027.x")
                self.assertIsInstance(app.screen, guide.ConfirmModal)    # «<» may be elsewhere on macOS's Italian keyboard
                self.assertIn("possono cambiare posto", self._texts(app.screen))
                app.screen.query_one("#yes").press()
                await pilot.pause(0.4)
                await pilot.press("enter")
                await pilot.pause(0.4)
                self.assertIsInstance(app.screen, guide.TypeModal)
                app.screen.query_one("#typed").value = "sdb"          # wrong name: nothing happens
                app.screen.query_one("#yes").press()
                await pilot.pause(0.4)
                self.assertEqual([c for c in calls if c[0] == "start"], [])
                app.screen.query_one("#primary").press()
                await pilot.pause(0.4)
                await pilot.press("enter")
                await pilot.pause(0.4)
                await self._login_question(app, pilot, "corta")
                self.assertIn("da 8 a 64 caratteri.", self._texts(app.screen))
                self.assertEqual(app.screen.query_one("#secret").value, "corta", "to correct, not to type again")
                await self._login_question(app, pilot, "Lunga2027!")
                await pilot.press("enter")
                await pilot.pause(0.4)
                app.screen.query_one("#typed").value = "sdc"
                app.screen.query_one("#yes").press()
                await pilot.pause(0.4)
        self._run(go())
        self.assertIn(("start", "scrivi", "/dev/sdc", False, {"HML_CPUS": "tutti"}), calls)
        self.assertEqual(self.passwords[-1], "Lunga2027!")

    def test_macos_password_suggested_and_shown_for_that_disk(self):
        seen = {}

        async def steps(app, pilot):
            app.screen.query_one("#primary").press()
            await pilot.pause(0.4)
            await pilot.press("enter")
            await pilot.pause(0.4)
            box = app.screen.query_one("#secret")
            seen["box"] = (box.value, box.password)
            seen["text"] = " ".join(self._texts(app.screen).split())
            await self._login_question(app, pilot)
            await pilot.press("enter")
            await pilot.pause(0.4)
            app.screen.query_one("#typed").value = "sdc"
            app.screen.query_one("#yes").press()
            await pilot.pause(0.4)
        calls = self._intel(steps, login=("anathema", "Casuale1"))
        self.assertEqual(seen["box"], ("Hackmate2026!", False), "visible, Enter accepts it")
        self.assertIn("scritta in un progetto pubblico: la conoscono tutti", seen["text"])
        self.assertEqual(self.passwords, ["Hackmate2026!"])
        self.assertNotIn("Hackmate2026!", str(calls), "never among the script's variables")

        async def look(app, pilot):
            seen["state"] = " ".join(self._texts(app.screen).split())
        done = {"phase": "scrivi", "progress": {"finished": True}, "stick": True, "login": ("anathema", "Casuale1")}
        self._intel(look, **done, disk_login=("anathema", "Hackmate2026!", "base"))
        self.assertIn("utente anathema, password Hackmate2026!", seen["state"])
        self.assertIn("Utenti e gruppi", seen["state"])
        self.assertNotIn("Casuale1", seen["state"])
        self._intel(look, **done, disk_login=("anathema", "", "scelta"))
        self.assertIn("password quella che hai scelto prima di installare", seen["state"])
        failed = dict(done, progress={"finished": True, "failed": "usb-password", "done": [("usb-password", "ERRORE 1", 0)]})
        self.addCleanup(setattr, self.guide.hana, "password_refused", self.guide.hana.password_refused)
        self.guide.hana.password_refused = lambda: True
        self._intel(look, **failed, written={"accesso": "copia"})
        self.assertIn("non si è potuta mettere su questo disco", seen["state"])
        self.assertIn("password Casuale1", seen["state"])
        self._intel(look, **failed, written={"accesso": "incerta-scelta"}, disk_login=("anathema", "Scelta2027!", "incerta"))
        self.assertIn("Le password da provare sono due", seen["state"])
        self.assertIn("Scelta2027! oppure Casuale1", seen["state"])
        self._intel(look, **failed)
        self.assertNotIn("macOS 27 è sul disco", seen["state"], "stopped there: nothing says how the disk is")

    def test_anathema_install_on_an_internal_disk(self):
        guide = self.guide
        calls = self._hana(opened=True, built=True, phase="importa", progress={"finished": True})

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(120, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                self.assertEqual(str(app.screen.query_one("#primary").label), "Installa su un disco")
                app.screen.query_one("#primary").press()
                await pilot.pause(0.4)
                await pilot.press("enter")
                await pilot.pause(0.4)
                await self._login_question(app, pilot)
                lst = app.screen.query_one("#choices")
                self.assertEqual(lst.option_count, 2, "the work area's disk is never offered")
                note = self._texts(app.screen)
                self.assertIn("anche un disco pieno, con Windows o con macOS", note)
                self.assertIn("Non disponibili:", note)                 # but it is listed, with the reason
                self.assertIn("/dev/nvme0n1 Samsung 980: qui c'è l'area di lavoro", note)
                self.assertIn("interno NVMe", str(lst.get_option_at_index(1).prompt))
                self.assertIn("ATTENZIONE", str(lst.get_option_at_index(1).prompt))
                await pilot.press("down", "enter")
                await pilot.pause(0.4)
                self.assertIsInstance(app.screen, guide.ConfirmModal)      # internal: what is on it, first
                text = self._texts(app.screen)
                self.assertIn("DENTRO il computer", text)
                self.assertIn("NTFS (Windows) Dati 500 GB", text)
                self.assertIn("Windows non partirà più", text)
                app.screen.query_one("#yes").press()
                await pilot.pause(0.4)
                self.assertIsInstance(app.screen, guide.TypeModal)
                app.screen.query_one("#typed").value = "nvme1n1"
                app.screen.query_one("#yes").press()
                await pilot.pause(0.4)
        self._run(go())
        self.assertIn(("start", "scrivi", "/dev/nvme1n1", False, {"HML_CPUS": "tutti"}), calls)

    def test_anathema_disk_with_open_partitions_and_empty_disks(self):
        """Segnalazione di un utente: i dischi vuoti, quelli di un Mac e quelli con una partizione aperta devono
        comparire. Una partizione aperta si chiude dopo un sì (release_disk), e poi si va avanti come sempre."""
        guide = self.guide
        calls = self._hana(opened=True, built=True, phase="importa", progress={"finished": True})
        hana = guide.hana
        released = []
        self.addCleanup(setattr, hana, "release_disk", hana.release_disk)
        hana.release_disk = lambda d: (released.append(d["dev"]), (True, ""))[1]
        hana.install_targets = lambda: [
            {"dev": "/dev/sdb", "name": "sdb", "model": "Nuovo", "size": 500 * 10**9, "usb": False, "kind": "sata",
             "contents": [], "windows": False, "macos": False, "empty": True, "boots": [], "open": [], "ok": True,
             "why": ""},
            {"dev": "/dev/sdn", "name": "sdn", "model": "Casa", "size": 500 * 10**9, "usb": True, "kind": "usb",
             "contents": ["Linux ext4 casa 492 GB"], "windows": False, "macos": False, "empty": False, "boots": [],
             "open": ["/mnt/casa"], "ok": True, "why": ""},
            {"dev": "/dev/mmcblk0", "name": "mmcblk0", "model": "", "size": 64 * 10**9, "usb": False, "kind": "mmc",
             "contents": ["NTFS (Windows) 64 GB"], "windows": True, "macos": False, "empty": False, "boots": [],
             "open": [], "ok": True, "why": ""},
            {"dev": "/dev/sda", "name": "sda", "model": "Live", "size": 32 * 10**9, "usb": True, "kind": "usb",
             "contents": [], "windows": False, "ok": False, "why": "è la chiavetta di HackMate-Live"}]

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(120, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                app.screen.query_one("#primary").press()
                await pilot.pause(0.4)
                await pilot.press("enter")
                await pilot.pause(0.4)
                await self._login_question(app, pilot)
                lst = app.screen.query_one("#choices")
                self.assertEqual(lst.option_count, 3)
                self.assertIn("vuoto", str(lst.get_option_at_index(0).prompt))
                self.assertIn("partizioni aperte", str(lst.get_option_at_index(1).prompt))
                self.assertIn("scheda SD o eMMC", str(lst.get_option_at_index(2).prompt))
                note = self._texts(app.screen)
                self.assertIn("/dev/sda Live: è la chiavetta di HackMate-Live", note)
                self.assertIn("Manca un disco?", note)
                await pilot.press("down", "enter")
                await pilot.pause(0.4)
                self.assertIsInstance(app.screen, guide.ConfirmModal)
                self.assertIn("/mnt/casa", self._texts(app.screen))
                app.screen.query_one("#yes").press()
                await pilot.pause(0.4)
                self.assertEqual(released, ["/dev/sdn"])
                self.assertIsInstance(app.screen, guide.TypeModal)      # USB: straight to typing its name
        self._run(go())

    def test_anathema_area_lists_the_disks_that_do_not_fit(self):
        guide = self.guide
        self._hana(cands=[
            {"dev": "/dev/nvme0n1p3", "fstype": "ntfs", "label": "Windows", "model": "Samsung", "size": 800 * 10**9,
             "free": 300 * 10**9, "ok": True, "why": "", "has_area": False, "usb": False},
            {"dev": "/dev/sdb", "fstype": "", "label": "", "model": "Nuovo", "size": 500 * 10**9, "free": 0,
             "ok": False, "why": "disco vuoto, senza partizioni", "has_area": False, "usb": False},
            {"dev": "/dev/nvme1n1p2", "fstype": "apfs", "label": "", "model": "APPLE SSD", "size": 511 * 10**9,
             "free": 0, "ok": False, "why": "partizione di un Mac", "has_area": False, "usb": False}])

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(120, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                text = self._texts(app.screen)
                self.assertIn("/dev/sdb senza file system Nuovo 500 GB: disco vuoto", text)
                self.assertIn("/dev/nvme1n1p2 APFS (macOS) APPLE SSD 511 GB: partizione di un Mac", text)
                self.assertNotIn("Non trovo partizioni adatte", text)
        self._run(go())

    PLACES = {"/dev/nvme1n1": {
        "gpt": True, "why": "", "table": "abcdef0123456789", "esp": {"n": 1, "dev": "/dev/nvme1n1p1", "free": 70 * 10**6},
        "esp_why": "il caricatore di Anathema va nella partizione EFI che c'è già (/dev/nvme1n1p1)",
        "free": [{"start": 400_000_000, "end": 976_773_134, "size": 295 * 10**9, "ok": True, "why": ""},
                 {"start": 2048, "end": 4095, "size": 2 * 10**9, "ok": False, "why": "troppo piccolo"}],
        "parts": [{"n": 1, "dev": "/dev/nvme1n1p1", "size": 100 * 10**6, "what": "EFI", "label": "", "ok": False,
                   "why": "è la partizione di avvio (EFI): serve agli altri sistemi", "start": 2048, "end": 206847},
                  {"n": 3, "dev": "/dev/nvme1n1p3", "size": 200 * 10**9, "what": "NTFS (Windows)", "label": "Dati",
                   "ok": True, "why": "", "start": 206848, "end": 399_999_999}],
        "need_free": 36 * 10**9, "need_part": 36 * 10**9, "keep": [], "bitlocker": True, "raid": False}}

    def _install_alongside(self, keys_where, keys_order, part=False, side_only=False):
        guide = self.guide
        calls = self._hana(opened=True, built=True, phase="importa", progress={"finished": True}, places=self.PLACES)
        if side_only:       # il disco con l'area di lavoro: non si cancella, ma macOS 27 può andare accanto
            targets = guide.hana.install_targets()
            targets[1].update(ok=False, why="qui c'è l'area di lavoro", side_only=True)
            guide.hana.install_targets = lambda: targets
        seen = {}

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(120, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                app.screen.query_one("#primary").press()
                await pilot.pause(0.4)
                await pilot.press("enter")
                await pilot.pause(0.4)
                await self._login_question(app, pilot)
                await pilot.press("down", "enter")                      # il disco interno con Windows
                await pilot.pause(0.4)
                lst = app.screen.query_one("#choices")
                seen["where"] = [str(lst.get_option_at_index(i).prompt) for i in range(lst.option_count)]
                seen["where_text"] = " ".join(self._texts(app.screen).split())
                await pilot.press(*keys_where)
                await pilot.pause(0.4)
                if part:
                    lst = app.screen.query_one("#choices")
                    seen["parts"] = [str(lst.get_option_at_index(i).prompt) for i in range(lst.option_count)]
                    seen["parts_text"] = " ".join(self._texts(app.screen).split())
                    await pilot.press("enter")
                    await pilot.pause(0.4)
                self.assertIsInstance(app.screen, guide.ConfirmModal)
                seen["confirm"] = " ".join(self._texts(app.screen).split())
                app.screen.query_one("#yes").press()
                await pilot.pause(0.4)
                seen["order"] = " ".join(self._texts(app.screen).split())
                await pilot.press(*keys_order)
                await pilot.pause(0.4)
                self.assertIsInstance(app.screen, guide.TypeModal)
                seen["type"] = " ".join(self._texts(app.screen).split())
                app.screen.query_one("#typed").value = "nvme1n1"
                app.screen.query_one("#yes").press()
                await pilot.pause(0.4)
        self._run(go())
        return calls, seen

    def test_anathema_install_in_free_space(self):
        calls, seen = self._install_alongside(("down", "enter"), ("enter",))
        self.assertEqual(len(seen["where"]), 3)
        self.assertIn("Tutto il disco", seen["where"][0])
        self.assertIn("Spazio libero di 295", seen["where"][1])
        self.assertIn("Una partizione che c'è già", seen["where"][2])
        self.assertIn("/dev/nvme1n1p3 NTFS (Windows) «Dati»", seen["where_text"])
        self.assertIn("Spazio libero troppo piccolo", seen["where_text"])
        self.assertIn("Non si cancella niente", seen["confirm"])
        self.assertIn("Restano come sono:", seen["confirm"])
        self.assertIn("/dev/nvme1n1p1 EFI", seen["confirm"])
        self.assertIn("BitLocker", seen["confirm"])
        self.assertIn("copia nell'area di lavoro", seen["confirm"])
        self.assertIn("L'ordine di avvio si cambia solo se lo scegli qui", seen["order"])
        self.assertIn("nvme1n1", seen["type"])
        self.assertIn(("start", "scrivi", "/dev/nvme1n1", False,
                       {"HML_DOVE": "libero", "HML_DOVE_TABELLA": "abcdef0123456789", "HML_DOVE_INIZIO": "400000000",
                        "HML_DOVE_FINE": "976773134", "HML_CPUS": "tutti"}), calls)

    def test_anathema_alongside_on_the_work_area_disk(self):
        calls, seen = self._install_alongside(("enter",), ("enter",), side_only=True)
        self.assertEqual(len(seen["where"]), 2)
        self.assertFalse(any("Tutto il disco" in w for w in seen["where"]))
        self.assertIn(("start", "scrivi", "/dev/nvme1n1", False,
                       {"HML_DOVE": "libero", "HML_DOVE_TABELLA": "abcdef0123456789", "HML_DOVE_INIZIO": "400000000",
                        "HML_DOVE_FINE": "976773134", "HML_CPUS": "tutti"}), calls)

    def test_anathema_install_in_a_partition(self):
        calls, seen = self._install_alongside(("down", "down", "enter"), ("down", "enter"), part=True)
        self.assertEqual(len(seen["parts"]), 1)                       # la EFI non si offre
        self.assertIn("/dev/nvme1n1p3  NTFS (Windows)  «Dati»", seen["parts"][0])
        self.assertIn("è la partizione di avvio (EFI)", seen["parts_text"])
        self.assertIn("SI CANCELLA la partizione /dev/nvme1n1p3", seen["confirm"])
        self.assertIn("SI CANCELLA", seen["type"])
        self.assertIn(("start", "scrivi", "/dev/nvme1n1", False,
                       {"HML_DOVE": "partizione", "HML_DOVE_TABELLA": "abcdef0123456789", "HML_DOVE_PARTE": "3",
                        "HML_AVVIO_PRIMO": "1", "HML_CPUS": "tutti"}), calls)

    def test_anathema_full_stick(self):
        guide = self.guide
        calls = self._hana(opened=True, built=True, stick=True, login=("utente", "segreta"))

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(120, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                text = self._texts(app.screen)
                self.assertIn("macOS 27 è già su questa chiavetta", text)
                self.assertEqual(str(app.screen.query_one("#primary").label), "Installa su un disco")
                self.assertFalse(app.screen.query("#second"), "nothing to delete on the stick")
        self._run(go())

    def test_anathema_full_stick_opens_by_itself(self):
        guide = self.guide
        calls = self._hana(stick_part="/dev/sda5")

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(120, 45)) as pilot:
                await pilot.pause(0.5)
                if isinstance(app.screen, guide.LanguageScreen):
                    await pilot.press("enter")
                await pilot.pause(1.5)
                self.assertIsInstance(app.screen, guide.AnathemaScreen)
        self._run(go())
        self.assertIn(("open-stick",), calls)

    def test_anathema_little_memory_can_still_use_a_copy(self):
        guide = self.guide
        self._hana(mem_ok=False)

        async def start():
            app = guide.Guide()
            async with app.run_test(size=(110, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                self.assertFalse(app.screen.query_one("#primary").disabled, "the area opens without 16 GB")
        self._run(start())
        self._hana(opened=True, mem_ok=False)

        async def opened():
            app = guide.Guide()
            async with app.run_test(size=(110, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                self.assertIn("Per costruire servono almeno 16 GB", self._texts(app.screen))
                self.assertTrue(app.screen.query_one("#primary").disabled, "no build without the memory")
                self.assertFalse(app.screen.query_one("#third").disabled, "«Usa la mia copia» stays")
        self._run(opened())

    def test_anathema_use_my_copy(self):
        guide = self.guide
        copy = {"dev": "/dev/sdb1", "fstype": "exfat", "path": "PERSONALE-cifrato-anathema-risultato-finale.zip",
                "kind": "risultato", "size": 17 * 10**9, "where": "Samsung T7"}
        calls = self._hana(opened=True, copies=[copy])

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(110, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                app.screen.query_one("#third").press()                 # «Usa la mia copia»
                await pilot.pause(0.5)
                self.assertIsInstance(app.screen, guide.ChoiceModal)     # da dove: Internet o disco
                await pilot.press("down", "enter")
                await pilot.pause(0.8)
                self.assertIsInstance(app.screen, guide.ChoiceModal)
                self.assertIn("risultato finale", str(app.screen.query_one("#choices").get_option_at_index(0).prompt))
                await pilot.press("enter")
                await pilot.pause(0.4)
                self.assertIsInstance(app.screen, guide.PasswordModal)
                field = app.screen.query_one("#secret")
                self.assertTrue(field.password, "the password is not shown")
                field.value = "la-mia-password"
                await pilot.press("enter")
                await pilot.pause(0.6)
        self._run(go())
        self.assertIn(("import", "risultato", copy["path"], "la-mia-password"), calls)

    def test_anathema_copy_from_my_web_space(self):
        guide = self.guide
        calls = self._hana(opened=True)
        url = "https://mio-spazio.example/anathema/PERSONALE-cifrato-anathema-risultato-finale.zip"

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(110, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                app.screen.query_one("#third").press()
                await pilot.pause(0.5)
                await pilot.press("enter")                              # Internet
                await pilot.pause(0.4)
                field = app.screen.query_one("#secret")
                self.assertFalse(field.password, "the address is visible while typing")
                field.value = url
                await pilot.press("enter")
                await pilot.pause(0.4)
                field = app.screen.query_one("#secret")                 # the kind comes from the name
                self.assertTrue(field.password)
                field.value = "la-mia-password"
                await pilot.press("enter")
                await pilot.pause(0.6)
        self._run(go())
        self.assertIn(("import-url", "risultato", url, "la-mia-password"), calls)

    def test_anathema_copy_address_without_a_name_asks_the_kind(self):
        guide = self.guide
        calls = self._hana(opened=True)

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(110, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                app.screen.query_one("#third").press()
                await pilot.pause(0.5)
                await pilot.press("enter")
                await pilot.pause(0.4)
                app.screen.query_one("#secret").value = "https://nas.example/s/Ab12Cd"
                await pilot.press("enter")
                await pilot.pause(0.4)
                self.assertIsInstance(app.screen, guide.ChoiceModal)    # risultato / programmi
                await pilot.press("down", "enter")
                await pilot.pause(0.4)
                app.screen.query_one("#secret").value = "pw-12345678"
                await pilot.press("enter")
                await pilot.pause(0.6)
        self._run(go())
        self.assertIn(("import-url", "programmi", "https://nas.example/s/Ab12Cd", "pw-12345678"), calls)

    def test_anathema_no_copy_found_says_where_to_put_it(self):
        guide = self.guide
        calls = self._hana(opened=True, copies=[])

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(110, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                self.assertEqual(str(app.screen.query_one("#third").label), "Usa la mia copia")
                app.screen.query_one("#third").press()
                await pilot.pause(0.5)
                await pilot.press("down", "enter")
                await pilot.pause(0.8)
                self.assertIn("Non trovo copie", self._texts(app.screen))
        self._run(go())
        self.assertEqual([c for c in calls if c[0] == "import"], [])

    def test_anathema_copy_states(self):
        guide = self.guide
        self._hana(opened=True, programs=True, progress={"failed": "importa-copia"})

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(110, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                text = self._texts(app.screen)
                self.assertIn("La tua copia non si è aperta", text)
                self.assertIn("salterà il passo più lungo", text)
                self.assertNotIn("La costruzione si è fermata", text)
        self._run(go())
        self._hana(opened=True, built=True, phase="importa", login=("anathema", "Xy7-pass"),
                   progress={"finished": True, "done": [("importa-copia", "ERRORE 2", 0), ("importa-copia", "OK", 0)]})

        async def built():
            app = guide.Guide()
            async with app.run_test(size=(110, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                text = self._texts(app.screen)
                self.assertIn("La tua copia è pronta", text)
                self.assertIn("utente anathema; la password la scegli installando", " ".join(text.split()))
                self.assertNotIn("Xy7-pass", text, "it is not the one of the disk to come")
                self.assertEqual(text.count("apertura della tua copia"), 1, "only the last attempt is listed")
        self._run(built())
        self._hana(opened=True, built=True, phase="intel", login=("anathema", "Xy7-pass"),
                   progress={"failed": "copia-versione", "done": [("copia-versione", "ERRORE 1", 0)]})

        async def other_version():
            app = guide.Guide()
            async with app.run_test(size=(110, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                text = self._texts(app.screen)
                self.assertIn("è di un'altra versione di Anathema", text)
                self.assertIn("rifai la copia", text)
        self._run(other_version())

    def test_anathema_written_and_remove(self):
        guide = self.guide
        calls = self._hana(opened=True, built=True, phase="scrivi", progress={"finished": True})

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(110, 45)) as pilot:
                await pilot.pause(0.5)
                await self._open_hana(app, pilot)
                text = self._texts(app.screen)
                self.assertIn("macOS 27 è sul disco", text)
                self.assertIn("Rapporto hardware per Anathema", text)
                app.screen.query_one("#second").press()
                await pilot.pause(0.4)
                self.assertEqual(app.focused.id, "no")
                app.screen.query_one("#yes").press()
                await pilot.pause(1.0)
                self.assertIn("Area eliminata", self._texts(app.screen))
        self._run(go())
        self.assertIn(("remove", "/dev/nvme0n1p3", "ntfs"), calls)

    def test_anathema_build_in_english_and_menu(self):
        guide = self.guide
        (self.run_dir / "lang").write_text("en\n")
        self._hana()

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(110, 45)) as pilot:
                await pilot.pause(0.5)
                await pilot.press("f9")
                await pilot.pause(0.3)
                for _ in range(8):
                    await pilot.press("down")
                await pilot.press("enter")
                await pilot.pause(1.5)
                self.assertIsInstance(app.screen, guide.AnathemaScreen)
                text = self._texts(app.screen)
                self.assertIn("build on the hard disk (research)", text)
                self.assertIn("Nothing is formatted or resized", text)
                app.screen.query_one("#back").press()
                await pilot.pause(0.3)
                self.assertNotIsInstance(app.screen, guide.AnathemaScreen)
        self._run(go())

    def _update(self, disk: dict, *keys: str, preview=(True, "Adesso: vecchia\nDopo: nuova")) -> tuple[list, str, list]:
        """F9 → aggiorna un macOS 27 installato: (che cosa è stato chiamato, il testo della domanda, le scelte)."""
        guide, calls = self.guide, []
        full = {"dev": "/dev/sdc1", "model": "SanDisk [Extreme]", "size": 64 * 10**9, "usb": True, "chi": {"disco": "x"},
                "stato": "normale", "prima": "", "dopo": "", "installato": "1.13", **disk}
        for name, value in (("dischi", lambda: [full]), ("anteprima", lambda d: (calls.append("anteprima"), preview)[1]),
                            ("volume_aggiorna", lambda d, say: (say("Copio…"), calls.append("volume"), (True, "fatto"))[2]),
                            ("volume_indietro", lambda d, say: (calls.append("volume-indietro"), (True, "fatto"))[1]),
                            ("volume_pulisci", lambda d, say: (calls.append("volume-pulisci"), (True, "fatto"))[1]),
                            ("aggiorna", lambda d, prova=True: (calls.append(("aggiorna", prova)), (True, "fatto"))[1]),
                            ("tieni", lambda d: (calls.append("tieni"), (True, "fatto"))[1]),
                            ("indietro", lambda d: (calls.append("indietro"), (True, "fatto"))[1])):
            self.addCleanup(setattr, guide.hagg, name, getattr(guide.hagg, name))
            setattr(guide.hagg, name, value)
        seen = {}

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(110, 45)) as pilot:
                await pilot.pause(0.5)
                await pilot.press("f9")
                await pilot.pause(0.3)
                lst = app.screen.query_one("#choices")
                lst.highlighted = lst.get_option_index("aggiorna-m27")
                await pilot.press("enter")
                await pilot.pause(1.0)
                seen["text"] = " ".join(self._texts(app.screen).split())
                seen["choices"] = [o.id for o in app.screen.query_one("#choices").options]
                for key in keys:
                    await pilot.press(key)
                await pilot.pause(0.5)
                if keys:
                    self.assertIn("fatto", self._texts(app.screen))
        self._run(go())
        return calls, seen["text"], seen["choices"]

    def test_update_an_installed_macos(self):
        calls, text, choices = self._update({}, "enter")
        self.assertEqual((calls, choices), (["anteprima", ("aggiorna", True)], ["prova"]))
        for words in ("SanDisk [Extreme]", "HackMate-Live 1.13", "Dopo: nuova", "Prima salvo una copia"):
            self.assertIn(words, text)
        calls, text, choices = self._update({"stato": "tornata"}, "down", "enter")
        self.assertEqual((calls, choices), (["anteprima", ("aggiorna", False)], ["prova", "subito"]))

    def test_update_refused_says_why_and_writes_nothing(self):
        calls, text, choices = self._update({}, preview=(False, "serve installare di nuovo"))
        self.assertEqual((calls, choices), (["anteprima"], ["ok"]))
        self.assertIn("serve installare di nuovo", text)
        self.assertNotIn("Cambio solo", text)

    def test_update_after_the_trial(self):
        done = {"stato": "provata", "prima": "HackMate-Live 1.13", "dopo": "HackMate-Live 1.14"}
        calls, text, choices = self._update(done, "enter")
        self.assertEqual((calls, choices), (["tieni"], ["tieni", "indietro"]))
        self.assertIn("alla prossima partenza torna HackMate-Live 1.13", text)
        self.assertEqual(self._update(done, "down", "enter")[0], ["indietro"])
        self.assertEqual(self._update({**done, "stato": "pronta"}, "enter")[0], ["indietro"])
        self.assertEqual(self._update({**done, "stato": "meta"}, "enter")[0], ["indietro"])
        calls, text, choices = self._update({**done, "stato": "confermata"}, "enter", preview=(False, "niente da aggiornare"))
        self.assertEqual((calls, choices), (["anteprima", "indietro"], ["indietro"]))
        self.assertEqual(self._update({"stato": "altra"})[2], ["ok"])

    def test_the_second_step(self):
        ready = {"stato": "confermata", "prima": "HackMate-Live 1.12", "volume": "serve", "installato": self.guide.hana.live_version()}
        calls, text, choices = self._update(ready, "enter")
        self.assertEqual((calls, choices), (["volume"], ["volume", "indietro"]))
        self.assertIn("I tuoi file, i programmi e le impostazioni restano", text)
        # fermata fra la EFI e il volume: indietro si passa prima dal volume
        self.assertEqual(self._update({**ready, "messo": True})[2], ["volume", "volume-indietro"])
        calls, text, choices = self._update({**ready, "volume": "fatto", "messo": True}, "down", "enter")
        self.assertEqual((calls, choices), (["volume-indietro"], ["volume-pulisci", "volume-indietro"]))

    def _texts(self, screen) -> str:
        from textual.widgets import Button, Static
        out = [str(w.render()) for w in screen.query(Static)]
        out += [str(b.label) for b in screen.query(Button)]
        if isinstance(screen, self.guide.SaveTargetModal):      # le righe dell'elenco delle chiavette
            lst = screen.query_one("#save-list")
            out += [str(lst.get_option_at_index(i).prompt) for i in range(lst.option_count)]
        return "\n".join(out)

    def test_language_is_the_very_first_screen(self):
        guide = self.guide
        (self.run_dir / "lang").unlink()
        (self.run_dir / "text-mode").write_text("")      # in modo testo la tastiera cambia senza riavvio

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(80, 25)) as pilot:
                await pilot.pause(0.5)
                self.assertIsInstance(app.screen, guide.LanguageScreen)
                both = self._texts(app.screen)
                self.assertIn("Lingua", both)
                self.assertIn("Language", both)
                await pilot.press("f9")                 # nessun menu prima di aver scelto la lingua
                await pilot.pause(0.2)
                self.assertIsInstance(app.screen, guide.LanguageScreen)
                await pilot.press("down")
                await pilot.press("enter")              # English
                await pilot.pause(1.0)
                # Con l'inglese e la tastiera ancora italiana si chiede subito la tastiera,
                # proponendo quella americana.
                self.assertIsInstance(app.screen, guide.ChoiceModal)
                lst = app.screen.query_one("#choices")
                self.assertEqual(lst.get_option_at_index(lst.highlighted).id, "us")
                await pilot.press("enter")
                await pilot.pause(0.5)
                self.assertIsInstance(app.screen, guide.WelcomeScreen)
                text = self._texts(app.screen)
                self.assertIn("WHAT YOU NEED", text)
                self.assertIn("Language: English", text)
                self.assertIn("Keyboard: English (US)", text)
                self.assertNotIn("COSA TI SERVE", text)
        self._run(go())
        self.assertEqual((self.run_dir / "lang").read_text().strip(), "en")
        self.assertEqual((self.run_dir / "keymap").read_text().strip(), "us")

    def test_italian_choice_asks_nothing_else(self):
        guide = self.guide
        (self.run_dir / "lang").unlink()

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                await pilot.pause(0.5)
                self.assertIsInstance(app.screen, guide.LanguageScreen)
                await pilot.press("enter")              # Italiano (prima voce)
                await pilot.pause(1.0)
                self.assertIsInstance(app.screen, guide.WelcomeScreen)
                self.assertIn("COSA TI SERVE", self._texts(app.screen))
        self._run(go())
        self.assertEqual((self.run_dir / "lang").read_text().strip(), "it")

    def test_boot_parameter_skips_the_question(self):
        guide = self.guide
        (self.run_dir / "lang").write_text("en\n")       # scritto dal launcher per hml.lang=en

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                await pilot.pause(0.5)
                self.assertIsInstance(app.screen, guide.WelcomeScreen)
                self.assertIn("WHAT HAPPENS NOW", self._texts(app.screen))
        self._run(go())

    def test_english_full_path(self):
        guide, hs = self.guide, self.hs
        (self.run_dir / "lang").write_text("en\n")
        (self.run_dir / "keymap").write_text("us")
        hw_en = dict(HW, lang="en")
        hs.probe_hardware = lambda: (hs.write(hs.HW_CACHE, json.dumps(hw_en)), hw_en)[1]
        seen = {}

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                await pilot.pause(0.5)
                for name in ("welcome", "net", "hw", "route"):
                    await pilot.pause(0.8)
                    seen[name] = self._texts(app.screen)
                    if name == "route":
                        from textual.widgets import OptionList
                        options = app.screen.query_one(OptionList)
                        seen[name] += "\n" + "\n".join(
                            str(options.get_option_at_index(i).prompt) for i in range(options.option_count))
                    await pilot.press("enter")
                await pilot.pause(1.0)
                seen["usb"] = self._texts(app.screen)
                await pilot.press("enter")
                await pilot.pause(0.5)
                seen["confirm"] = self._texts(app.screen)
                await pilot.press("enter")
                await pilot.pause(0.5)
                seen["go"] = self._texts(app.screen)
                await pilot.press("enter")
                await pilot.pause(0.3)
            return app.return_value

        self.assertEqual(self._run(go()), guide.EXIT_HACKMATE)
        self.assertIn("1 Welcome", seen["welcome"])
        self.assertIn("The Internet works", seen["net"])
        self.assertIn("It can be done", seen["hw"])
        self.assertIn("What to do:", seen["hw"])
        self.assertIn("Which macOS do you want to install?", seen["route"])
        self.assertIn("Up to macOS Tahoe 26", seen["route"])
        self.assertIn("macOS 27 - Stambha, experimental", seen["route"])
        self.assertIn("will be completely erased", seen["usb"])
        self.assertIn("Use this stick?", seen["confirm"])
        self.assertIn("WRITE /dev/sdb1", seen["go"])
        self.assertIn("SCREEN BY SCREEN", seen["go"])
        self.assertNotIn("Shift + 7", seen["go"])        # il promemoria vale solo per la tastiera italiana
        italian = ("Avanti", "Indietro", "chiavetta", "Tastiera", "Spegni", "Annulla", "Lingua:")
        for name, text in seen.items():
            for word in italian:
                self.assertNotIn(word, text, f"parola italiana «{word}» nella schermata {name}")
        self.assertEqual(hs.human_size(2_000_000_000_000), "2.0 TB")

    def test_language_change_from_menu_redraws_the_step(self):
        guide = self.guide

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 37)) as pilot:
                await pilot.pause(0.5)
                await pilot.press("enter")              # Inizia -> Internet
                await pilot.pause(1.0)
                self.assertIn("Internet funziona", self._texts(app.screen))
                await pilot.press("f9")
                await pilot.pause(0.3)
                await pilot.press(*["down"] * 4, "enter")    # Lingua / Language
                await pilot.pause(0.5)
                self.assertIsInstance(app.screen, guide.ChoiceModal)
                await pilot.press("down", "enter")            # English
                await pilot.pause(1.2)
                self.assertIsInstance(app.screen, guide.NetScreen)
                self.assertIn("The Internet works", self._texts(app.screen))
        self._run(go())
        self.assertEqual((self.run_dir / "lang").read_text().strip(), "en")

    def test_post_screen_in_english(self):
        guide = self.guide
        (self.run_dir / "lang").write_text("en\n")
        (self.run_dir / "guide-stage").write_text("post")

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(100, 40)) as pilot:
                await pilot.pause(1.0)
                text = self._texts(app.screen)
                self.assertIn("The stick is ready", text)
                self.assertIn("BOOT FROM THE STICK", text)
                self.assertIn("Power off", text)
                self.assertNotIn("AVVIA DALLA CHIAVETTA", text)
        self._run(go())

    def test_hardware_cache_is_per_language(self):
        hs = self.hs
        hs.write(hs.HW_CACHE, json.dumps(HW))            # rilevazione fatta in italiano
        self.assertIsNotNone(hs.cached_hardware())
        import hmli18n
        hmli18n.set_lang("en")
        self.assertIsNone(hs.cached_hardware())          # in inglese va rifatta: gli avvisi sono testo

    def test_escape_keeps_brackets(self):
        from textual.content import Content
        for text in ("[OK]", "Bar [Centrale]", "[/]", "[bold]x", "a\\[b]"):
            self.assertEqual(Content.from_markup(self.guide.escape(text)).plain, text)


if __name__ == "__main__":
    unittest.main()
