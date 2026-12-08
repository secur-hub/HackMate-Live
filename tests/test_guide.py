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


@unittest.skipUnless(HAVE_TEXTUAL, "Textual non installato")
class GuideFlow(unittest.TestCase):
    def setUp(self):
        self.run_dir = Path(tempfile.mkdtemp(prefix="hml-guide-"))
        os.environ["HML_RUN"] = str(self.run_dir)
        os.environ["HML_GUIDE_LOG"] = str(self.run_dir / "guide.log")
        os.environ.pop("HML_LANG", None)
        for mod in ("guide", "hmlsys", "hmli18n"):
            sys.modules.pop(mod, None)
        import hmlsys as hs
        import guide
        self.hs, self.guide = hs, guide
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

    def _run(self, coro):
        return asyncio.run(coro)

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
                for _ in range(4):
                    await pilot.press("down")
                await pilot.press("enter")              # Apri una shell
                await pilot.pause(0.3)
            return app.return_value

        self.assertEqual(self._run(go()), guide.EXIT_SHELL)

    # -- lingua ---------------------------------------------------------------

    def _texts(self, screen) -> str:
        from textual.widgets import Button, Static
        out = [str(w.render()) for w in screen.query(Static)]
        out += [str(b.label) for b in screen.query(Button)]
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
                for name in ("welcome", "net", "hw"):
                    await pilot.pause(0.8)
                    seen[name] = self._texts(app.screen)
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
                await pilot.press("down", "down", "enter")    # Lingua / Language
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
