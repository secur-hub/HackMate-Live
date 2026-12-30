"""The scripts of prova-base-nuova.yml (a new Anathema in the simulator), without macOS and without the simulator."""
import hashlib
import importlib.util
import json
import os
import plistlib
import re
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
QUI = REPO / "tools/ricerca-desktop/base-nuova"
sys.path.insert(0, str(REPO / "rootfs-overlay/usr/local/lib/hackmate-live"))
os.environ.setdefault("HML_RUN", tempfile.mkdtemp(prefix="hml-test-"))      # as the other tests: hmlsys reads it once
import hmlanathema as hana  # noqa: E402
hana._accanto().BLOCCO = False       # qui si prova il resto; il blocco è in test_accanto.py


class Workflow(unittest.TestCase):
    def setUp(self):
        self.prova = (REPO / ".github/workflows/prova-base-nuova.yml").read_text(encoding="utf-8")
        self.guest = (QUI / "prova.sh").read_text(encoding="utf-8")

    def test_same_anathema_as_the_live(self):
        self.assertIn(f"NUOVA: {hana.ANATHEMA_REV} ", self.prova)

    def test_the_trial_without_apple_runs_the_real_steps(self):
        vera = (REPO / ".github/workflows/chiavetta-completa.yml").read_text(encoding="utf-8")
        passi = re.findall(r'^ +- name: "?(.*?)"?$', vera, re.M)
        job = self.prova[self.prova.index("  corredo-finto:\n"):self.prova.index("  corredo-rotto:\n")]
        usati = [n for riga in re.findall(r'for p in ("[^\n]*"); do fa', job) for n in re.findall(r'"([^"]+)"', riga)]
        usati += re.findall(r'^ +(?:python3.*; )?fa "([^"]+)"', job, re.M)
        self.assertEqual(len(usati), 9)
        for nome in usati:
            self.assertEqual(len([p for p in passi if p.startswith(nome)]), 1, nome)
        for f in ("chiavetta-intel.sh", "metal-pezzi.sh"):      # the only two that download from Apple
            self.assertIn(f"$B/finti/{f}", job)
            finto = (QUI / "finti" / f).read_text(encoding="utf-8")
            self.assertNotRegex(finto, r"(?m)^[^#]*(apk add|curl|https?://)")
            self.assertNotRegex(finto.replace("HML_SOLO_STRUMENTI=1 bash", ""), r"(?m)^[^#]*bash [^\n]*vero")
            self.assertTrue((REPO / "tools/ricerca-igpu" / f).is_file())

    def test_the_trial_disk_leaves_nothing_on_the_stick(self):
        vera = (REPO / ".github/workflows/chiavetta-completa.yml").read_text(encoding="utf-8")
        via = re.search(r'\n +rm -rf ("\$M/intel\.txt"[^\n]*)', vera)[1]
        for name in ("scritto.txt", "nel-volume.txt", "disco-intero.txt"):      # what «scrivi» writes next to the copy
            self.assertIn(f'"$M/{name}"', via)
        for name in ("scritto.txt", "nel-volume.txt"):
            self.assertIn(f"! -e $M/{name}", self.prova)

    def test_a_stick_with_something_missing_is_never_made(self):
        passi = re.findall(r'^ +- name: "?(.*?)"?$', (REPO / ".github/workflows/chiavetta-completa.yml").read_text(encoding="utf-8"), re.M)
        i = passi.index("Non manca niente")
        self.assertTrue(passi[i - 1].startswith("Collaudo senza rete"))
        self.assertEqual(passi[i + 1], "Immagine della chiavetta")

    def test_the_wifi_driver_finds_the_firmware_list(self):
        """52465445570: fw_pins.py looks four folders up, but step 70 builds in a copy. The fix is there before step 70 runs."""
        text = (REPO / "tools/ricerca-igpu/chiavetta-intel.sh").read_text(encoding="utf-8")
        block = re.search(r"^PINS=.*?^fi$", text, re.S | re.M)
        self.assertLess(block.end(), text.index("./70-stick-portable.sh)"))
        self.assertIn('tail -n 80 "$reg"', text)

    def test_the_driver_list_is_measured_from_the_header(self):
        spec = importlib.util.spec_from_file_location("letta", QUI / "chiavetta-letta.py")
        letta = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(letta)
        blob = bytes(0x3000 + 0x80000 + 0x2000)      # kexts, the reserved list, two spare pages: as kcbuild.py writes it
        head = struct.pack("<8Q", letta.MAGIA, 0, 0x2f00, 0x3000, 490000, 0, 0, len(blob))
        self.assertEqual(letta.misure(head + blob), (490000, 0x80000))
        with self.assertRaises(ValueError):
            letta.misure(head + blob[:-1])

    def test_nothing_from_apple_and_no_pictures(self):
        for word in ("LICENZE_APPLE", "licenze_apple", "swcdn", "screendump"):
            self.assertNotIn(word, self.prova + self.guest)

    def test_what_the_host_waits_for_is_what_macos_says(self):
        for line in ("HMLBN PRONTO $n", "HMLBN CHIUSO", "ESITO scrivania SI", "ESITO processori", "ESITO $n vista SI",
                     "ESITO $n lettura SI", "ESITO $n scrittura SI", "ESITO $n non blocca niente SI", "IMPRONTA $n",
                     "ESITO $x SI", "ESITO WebKit pagina SI", "ESITO WebKit $x SI"):
            self.assertIn(line, self.guest)
        self.assertIn("for x in WebContent GPU", self.guest)
        entra, dischi = ((QUI / f).read_text(encoding="utf-8") for f in ("accesso.sh", "dischi.sh"))
        self.assertIn("HMLBN PRONTO ACCESSO$t", entra)
        wanted = re.search(r"for c in ('nessun portachiavi.*?); do", self.prova, re.S)[1]
        for what in re.findall("'([^']+)'", wanted):
            self.assertIn(f"HMLBN ESITO {what} SI", entra)
        for line in ('dico "$1 aperta da sola"', 'dico "$s agganciato"', 'dico "$s montato"', '"METTI $2 $3"', '"TOGLI $3"',
                     "inserita subito HMLMBR 1", "inserita exfat HMLEXFAT 2", "inserita tardi HMLMBR 4", "inserita rimessa HMLMBR 1",
                     "guarda_chiavetta accesa", "un_dmg hdiutil", "un_dmg diskutil", "un_dmg doppio-clic"):
            self.assertIn(line, dischi)

    def test_the_two_passwords_are_accepted_by_the_guide_and_can_be_typed(self):
        chosen = re.search(r"QUALE=scelta PW='([^']+)'", self.prova)[1]
        for password, kind in ((hana.LOGIN_BASE, "base"), (chosen, "scelta")):
            self.assertEqual((hana.login_error(password), hana.login_moving_keys(password)), ("", ""))
            out = subprocess.run([sys.executable, "-I", str(QUI / "tasti.py")], input=password, capture_output=True, text=True)
            self.assertEqual(len(out.stdout.split()), len(password), out.stderr)
        self.assertEqual(out.stdout.split()[-3:], ["dot", "shift-4", "shift-5"])

    def test_started_from_the_workflow_on_main(self):
        caller = (REPO / ".github/workflows/prova-desktop-a34.yml").read_text(encoding="utf-8")
        self.assertIn("uses: ./.github/workflows/prova-base-nuova.yml", caller)


class Cestino(unittest.TestCase):
    """The Trash trial: macOS writes orders on the serial console, the host obeys each one once."""

    def setUp(self):
        spec = importlib.util.spec_from_file_location("cestino", QUI / "cestino.py")
        self.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.mod)

    def test_each_order_once_even_with_a_spoiled_line(self):
        text = ("HMLBN TASTI 1 meta_l-backspace .\r\nHMLBN TASTI 1 meta_l-backspace .\nHMLBN PREMI 3 Empty|Svuota .\n"
                "HMLBN LEGGI 2 avvkernel: noise\nHMLBN LEGGI 2 avviso .\nHMLBN TASTI 4 ctrl-f3 t r a s r")
        self.assertEqual(self.mod.ordini(text), [("TASTI", 1, "meta_l-backspace"), ("LEGGI", 2, "avviso"), ("PREMI", 3, "Empty|Svuota")])

    def test_every_order_of_the_trial_is_understood(self):
        guest = (QUI / "cestino.sh").read_text(encoding="utf-8")
        orders = re.findall(r"host (TASTI|PREMI|LEGGI) ('[^']+'|[\w-]+)[; ]", guest)
        self.assertGreater(len(orders), 5)
        for che, cosa in orders:
            self.assertEqual(self.mod.ordini(f"HMLBN {che} 1 {cosa.strip(chr(39))} .\n"), [(che, 1, cosa.strip("'"))])

    def test_only_lines_about_the_trash_are_written(self):
        p = [("Ada", (1, 1, 1), 0, 0), ("Empty", (1, 1, 2), 0, 0), ("Trash", (1, 1, 2), 0, 0)]
        self.assertEqual(self.mod.righe(p), ["Empty Trash"])


class Dmg(unittest.TestCase):
    def test_the_image_comes_back(self):
        spec = importlib.util.spec_from_file_location("fai_dmg", QUI / "fai-dmg.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        raw = b"inizio" * 50000 + bytes(1 << 20) + b"fine"
        whole = raw + bytes(-len(raw) % 512)
        dmg = mod.fai(raw)
        end = dmg[-512:]
        self.assertEqual((end[:4], int.from_bytes(end[492:500], "big") * 512), (b"koly", len(whole)))
        start, size = (int.from_bytes(end[i:i + 8], "big") for i in (216, 224))
        table = plistlib.loads(dmg[start:start + size])["resource-fork"]["blkx"][0]["Data"]
        out = b""
        for i in range(204, len(table), 40):
            kind = int.from_bytes(table[i:i + 4], "big")
            n, at, size = (int.from_bytes(table[i + j:i + j + 8], "big") for j in (16, 24, 32))
            out += zlib.decompress(dmg[at:at + size]) if kind == 0x80000005 else bytes(n * 512)
        self.assertEqual(out, whole)
        self.assertEqual(int.from_bytes(table[72:76], "big"), zlib.crc32(whole))


class Sporca(unittest.TestCase):
    """The mark of a stick that was not ejected, on made-up boot sectors."""

    def fai(self, img, *args):
        out = subprocess.run([sys.executable, "-I", "-X", "utf8", str(QUI / "sporca.py"), *args, str(img)], capture_output=True,
                             text=True, encoding="utf-8")
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout.strip()

    def test_fat32(self):
        with tempfile.TemporaryDirectory() as d:
            img, b = Path(d) / "fat", bytearray(512 * 64)
            for s in (0, 6):
                b[512 * s + 11:512 * s + 13] = (512).to_bytes(2, "little")
                b[512 * s + 14:512 * s + 16] = (32).to_bytes(2, "little")
                b[512 * s + 16], b[512 * s + 36], b[512 * s + 50] = 2, 8, 6
                b[512 * s + 0x52:512 * s + 0x5A] = b"FAT32   "
            for s in (32, 40):
                b[512 * s:512 * s + 8] = bytes.fromhex("f8ffff0fffffff0f")
            img.write_bytes(b)
            self.assertNotIn("da controllare", self.fai(img, "guarda"))
            self.assertEqual(self.fai(img, "segna").count("da controllare"), 2)
            now = img.read_bytes()
            self.assertEqual([i for i in range(len(b)) if b[i] != now[i]],
                             [0x41, 512 * 6 + 0x41, 512 * 32 + 7, 512 * 40 + 7], "nothing but the mark")
            self.assertEqual(now[512 * 32 + 4:512 * 32 + 8].hex(), "ffffff07")

    def test_exfat(self):
        with tempfile.TemporaryDirectory() as d:
            img, b = Path(d) / "ex", bytearray(512 * 32)
            for s in (0, 12):
                b[512 * s + 3:512 * s + 11], b[512 * s + 108] = b"EXFAT   ", 9
            img.write_bytes(b)
            self.assertEqual(self.fai(img, "guarda"), "exFAT pulita")
            self.assertEqual(self.fai(img, "segna"), "exFAT da controllare")
            now = img.read_bytes()
            self.assertEqual([i for i in range(len(b)) if b[i] != now[i]], [0x6A, 512 * 12 + 0x6A])


class Caduti(unittest.TestCase):
    def test_compares_two_runs(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "a", Path(d) / "b"
            a.write_bytes(b"m27aot-crash[WeatherIntents:12] x\nm27aot-crash[WeatherIntents:13] x\n")
            b.write_bytes(b"m27aot-crash[WeatherIntents:12] x\nm27aot-crash[Safari:99] x\n")
            for args, code, said in (((a, b), 3, "nuovi 1 (Safari)"), ((b, a), 0, "nuovi 0")):
                out = subprocess.run([sys.executable, "-I", "-X", "utf8", str(QUI / "caduti.py"), *map(str, args)],
                                     capture_output=True, text=True, encoding="utf-8")
                self.assertEqual((out.returncode, said in out.stdout), (code, True), out.stdout + out.stderr)


class Scheda(unittest.TestCase):
    """scheda.py on a made-up EFI partition."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.efi = Path(tmp.name)
        (self.efi / "anathema").mkdir()
        (self.efi / "anathema/xkernel").write_bytes(b"kernel")
        (self.efi / "anathema/xargs.txt").write_text("-v dart=0 boot-uuid=VALORE-UNICO serial=3\n")
        self.card = {
            "formato": 1, "anathema": {"commit": hana.ANATHEMA_REV, "certo": True, "correzioni": "abc", "versione": "0.1.5",
                                       "patch": None, "patch_caricatore": None}, "attesa_grafica": "corretta",
            "scelte": {"processori": "tutti"}, "argomenti": ["-v", "dart=0", "serial=3"],
            "efi": [{"file": "anathema/xkernel", "byte": 6, "sha256": hashlib.sha256(b"kernel").hexdigest()}],
            "volume": [{"pezzo": "prova", "come": "messo", "sha256": "0" * 64}]}

    def male(self, cpus="tutti", extra="prova"):
        (self.efi / "anathema/hackmate-installato.json").write_text(json.dumps(self.card))
        out = subprocess.run([sys.executable, "-I", "-X", "utf8", str(QUI / "scheda.py"), str(self.efi), cpus, hana.ANATHEMA_REV,
                              extra], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(out.returncode, 0 if out.stdout.strip().endswith("disco SI") else 1, out.stderr)
        return re.sub(r"^ESITO scheda del disco (SI|NO: )", "", out.stdout.strip())

    def test_good(self):
        self.assertEqual(self.male(), "")

    def test_what_is_wrong_is_said(self):
        self.assertIn("processori", self.male(cpus="1"))
        self.assertIn("manca l'aggiunta", self.male(extra="altra"))
        self.card["nota"] = "VALORE-UNICO"
        self.assertIn("valore che non deve esserci", self.male())
        del self.card["nota"]
        (self.efi / "anathema/xkernel").write_bytes(b"cambiato")
        self.assertIn("diverso: anathema/xkernel", self.male())


if __name__ == "__main__":
    unittest.main()
