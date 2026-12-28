"""The scripts of prova-base-nuova.yml (a new Anathema in the simulator), without macOS and without the simulator."""
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
QUI = REPO / "tools/ricerca-desktop/base-nuova"
sys.path.insert(0, str(REPO / "rootfs-overlay/usr/local/lib/hackmate-live"))
import hmlanathema as hana  # noqa: E402


class Workflow(unittest.TestCase):
    def setUp(self):
        self.prova = (REPO / ".github/workflows/prova-base-nuova.yml").read_text(encoding="utf-8")
        self.guest = (QUI / "prova.sh").read_text(encoding="utf-8")

    def test_same_anathema_as_the_live(self):
        self.assertIn(f"NUOVA: {hana.ANATHEMA_REV} ", self.prova)

    def test_nothing_from_apple_and_no_pictures(self):
        for word in ("LICENZE_APPLE", "licenze_apple", "swcdn", "screendump"):
            self.assertNotIn(word, self.prova + self.guest)

    def test_what_the_host_waits_for_is_what_macos_says(self):
        for line in ("HMLBN PRONTO $n", "HMLBN CHIUSO", "ESITO scrivania SI", "ESITO processori", "ESITO $n vista SI",
                     "ESITO $n lettura SI", "ESITO $n scrittura SI", "ESITO $n non blocca niente SI", "IMPRONTA $n",
                     "ESITO $x SI", "ESITO WebKit pagina SI", "ESITO WebKit $x SI"):
            self.assertIn(line, self.guest)
        self.assertIn("for x in WebContent GPU", self.guest)

    def test_started_from_the_workflow_on_main(self):
        caller = (REPO / ".github/workflows/prova-desktop-a34.yml").read_text(encoding="utf-8")
        self.assertIn("uses: ./.github/workflows/prova-base-nuova.yml", caller)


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
            "formato": 1, "anathema": {"commit": hana.ANATHEMA_REV, "certo": True, "correzioni": "abc"},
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
