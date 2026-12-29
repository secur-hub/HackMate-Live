"""anathema/attesa_grafica.py: the 10-second wait of IOAcceleratorFamily2 in the kext collection."""
import io
import os
import plistlib
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
QUI = REPO / "rootfs-overlay/usr/local/lib/hackmate-live/anathema"
sys.path.insert(0, str(QUI))
import attesa_grafica as ag  # noqa: E402

BASE = 0xFFFFFF8002000000
APPLE, NOSTRA = bytes.fromhex("48be00e40b54020000004889c7e8"), bytes.fromhex("48be40420f00000000004889c7e8")


def collezione(accel: bytes = b"\x90" * 40 + APPLE + b"\x01\x02\x03\x04", kbl: bytes = b"\x90" * 9 + APPLE, nome: str = ag.KEXT) -> bytes:
    """A collection as kcbuild.py writes it: header, two drivers, list."""
    a, b = accel.ljust(256, b"\0"), kbl.ljust(256, b"\0")
    info = [{"CFBundleIdentifier": "com.apple.driver.AppleIntelKBLGraphicsFramebuffer", "_PrelinkExecutableLoadAddr": BASE,
             "_PrelinkExecutableSize": 256},
            {"CFBundleIdentifier": nome, "_PrelinkExecutableLoadAddr": BASE + 256, "_PrelinkExecutableSize": 256},
            {"CFBundleIdentifier": "com.apple.driver.AppleMobileFileIntegrity"}]
    elenco = plistlib.dumps({"_PrelinkInfoDictionary": info}) + b"\0"
    blob = b + a + elenco + bytes(64)
    return struct.pack("<8Q", ag.MAGIC, BASE, 512, 512, len(elenco), 0, 0, len(blob)) + blob


class Attesa(unittest.TestCase):
    def test_only_the_limit_changes_and_only_in_that_driver(self):
        prima = collezione()
        self.assertEqual((ag._istruzioni(ag.APPLE), ag._istruzioni(ag.NOSTRO)), (APPLE, NOSTRA))
        self.assertEqual(ag.stato(prima), "originale")
        dopo = ag.corretta(prima)
        self.assertEqual(ag.stato(dopo), "corretta")
        self.assertEqual(len(dopo), len(prima))
        posto = 64 + 256 + 40
        self.assertTrue(all(posto + 2 <= i < posto + 10 for i, (x, y) in enumerate(zip(prima, dopo)) if x != y))
        self.assertEqual(dopo.count(APPLE), 1, "the display driver waits for another service: not touched")
        self.assertEqual((ag.corretta(dopo), ag.originale(dopo), ag.originale(prima)), (dopo, prima, prima))

    def test_anything_else_is_unknown_and_never_written(self):
        for che, xkc in (("two", collezione(APPLE + APPLE)), ("both", collezione(APPLE + NOSTRA)), ("none", collezione(b"")),
                         ("other limit", collezione(APPLE.replace(b"\xe4", b"\xe5"))), ("no driver", collezione(nome="com.x")),
                         ("cut", collezione()[:400]), ("not ours", b"collezione"), ("empty", b""),
                         ("ruined list", collezione().replace(b"<dict>", b"<dixt>"))):
            self.assertEqual(ag.stato(xkc), "sconosciuta", che)
            for f in (ag.corretta, ag.originale):
                with self.assertRaises(ValueError, msg=che):
                    f(xkc)

    def test_every_intel_collection_goes_through_it(self):
        chiavetta = (REPO / "tools/ricerca-igpu/chiavetta-intel.sh").read_text(encoding="utf-8")
        at = chiavetta.index("attesa_grafica.py immagine correggi")
        self.assertGreater(at, chiavetta.rindex("mcopy -o"), "the last thing written in the loader")
        self.assertLess(at, chiavetta.index("mv /work/m27/stick/nuova.tmp"))
        costruisci = (QUI / "costruisci-in-alpine.sh").read_text(encoding="utf-8")
        corredo = costruisci[costruisci.index('if [ "$FASE" = corredo ]'):costruisci.index('if [ "$FASE" = intel ]')]
        self.assertIn("export HML_ATTESA_OBBLIGATORIA=1", corredo)
        completa = (REPO / ".github/workflows/chiavetta-completa.yml").read_text(encoding="utf-8")
        self.assertEqual(completa.count("attesa_grafica.py immagine controlla"), 2, "every loader, then the disk")
        self.assertIn('grep -x "attesa=$(chroot "$A" python3 -I /hml/attesa_grafica.py voluta)"', completa)

    def test_one_switch(self):
        """ACCESA = False is all it takes: nothing else in the product decides by itself."""
        source = (QUI / "attesa_grafica.py").read_text(encoding="utf-8")
        self.assertEqual(source.count("\nACCESA = "), 1)
        for f in (QUI / "costruisci-in-alpine.sh", REPO / "tools/ricerca-igpu/chiavetta-intel.sh", REPO / ".github/workflows/chiavetta-completa.yml"):
            text = f.read_text(encoding="utf-8")
            self.assertNotIn("HML_ATTESA_GRAFICA", text, f.name)
            self.assertNotRegex(text, r"immagine togli|attesa=corretta", f.name)
        dati = {}

        def finto(*args, dati_=dati, dati=None):
            if dati is None:
                return dati_["img"]
            dati_["img"] = dati
            return b""
        apple, nostra, strana = collezione(), ag.corretta(collezione()), b"altro"
        saved = ag._mtools, ag.ACCESA
        try:
            ag._mtools = finto
            for accesa, ambiente, prima, metti, dopo, controlla in (
                    (True, "", apple, 0, nostra, 0), (True, "", nostra, 0, nostra, 0), (True, "", strana, 4, strana, 4),
                    (False, "", apple, 0, apple, 0), (False, "", nostra, 0, apple, 0), (False, "", strana, 0, strana, 0),
                    (True, "0", nostra, 0, apple, 0), (False, "1", apple, 0, nostra, 0)):
                ag.ACCESA, dati["img"] = accesa, prima
                with mock.patch.dict(os.environ, {"HML_ATTESA_GRAFICA": ambiente}), redirect_stdout(io.StringIO()):
                    self.assertEqual(ag.main(["immagine", "metti", "x"]), metti, (accesa, ambiente))
                    self.assertEqual(dati["img"], dopo, (accesa, ambiente))
                    self.assertEqual(ag.main(["immagine", "controlla", "x"]), controlla)
            ag.ACCESA, dati["img"] = False, nostra
            with redirect_stdout(io.StringIO()):
                self.assertEqual(ag.main(["immagine", "controlla", "x"]), 4, "one forgotten with the switch off is seen")
        finally:
            ag._mtools, ag.ACCESA = saved

    def test_the_copy_s_collection_too(self):
        """attesa_base: AMD and graphics other than Intel start with the copy's loader."""
        testo = (QUI / "costruisci-in-alpine.sh").read_text(encoding="utf-8")
        funzione = testo[testo.index("attesa_base() {"):testo.index("caricatori_uguali() {")]
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            img = t / "m27/stick/stick.img"
            img.parent.mkdir(parents=True)
            finto = ("python3() { local s; s=$(cat \"$5\"); v=corretta; [ $HML_ATTESA_GRAFICA = 1 ] || v=originale\n"
                     "case $4 in controlla) [ \"$s\" = $v ] || return 4 ;;\n"
                     "*) [ \"$s\" != strana ] || return 4; echo $v >\"$5\" ;; esac; }\n")
            for prima, spenta, uscita, dopo in (("originale", "1", 0, "corretta"), ("corretta", "1", 0, "corretta"), ("strana", "1", 4, "strana"),
                                                ("corretta", "0", 0, "originale"), ("originale", "0", 0, "originale")):
                img.write_bytes(prima.encode() + b"\n")
                (t / "p.sh").write_bytes(f"set -euo pipefail\nW=$PWD HML_ATTESA_GRAFICA={spenta}\n{finto}{funzione}r=0; attesa_base || r=$?; exit $r\n".encode())
                r = subprocess.run(["bash", "p.sh"], cwd=t, capture_output=True, text=True)
                self.assertEqual((r.returncode, img.read_text().strip()), (uscita, dopo), (prima, spenta, r.stderr))
                self.assertEqual([p.name for p in img.parent.iterdir()], ["stick.img"])
        corredo = testo[testo.index('if [ "$FASE" = corredo ]'):testo.index('if [ "$FASE" = intel ]')]
        self.assertLess(corredo.index('mv -f "$M/stick/stick.img.originale"'), corredo.index("attesa_base || exit 9"))
        scrivi = testo[testo.index('if [ "$FASE" = scrivi ]'):testo.index('if [ "$FASE" = corredo ]')]
        self.assertLess(scrivi.index("passo usb-attesa attesa_base"), scrivi.index("passo usb-caricatore"))

    @unittest.skipUnless(sys.platform.startswith("linux"), "bash")
    def test_missing_point_red_for_the_stick_but_not_on_the_pc(self):
        testo = (REPO / "tools/ricerca-igpu/chiavetta-intel.sh").read_text(encoding="utf-8")
        pezzo = testo[testo.index('if [ "$(python3 -I /hml/attesa_grafica.py voluta)" = originale ]'):testo.index("# copia e poi cambio di nome")]
        self.assertIn("M27_BUILD=//p", pezzo, "the system, not the KDK (26C60)")
        for build, esito, extra, uscita, parola in (
                ("26C62", 0, {}, 0, "corretta nella collezione"), ("26C62", 4, {}, 0, "ATTENZIONE"), ("26D1", 0, {}, 0, "ATTENZIONE"),
                ("26C62", 4, {"HML_ATTESA_OBBLIGATORIA": "1"}, 8, "obbligatoria"), ("26C62", 1, {}, 5, "non riscritta"),
                ("26C62", 1, {"HML_ATTESA_GRAFICA": "0", "HML_ATTESA_OBBLIGATORIA": "1"}, 0, "lasciata a 10 secondi")):
            prova = f"set -euo pipefail; sed() {{ echo {build}; }}; M=x; log() {{ echo \"$*\"; }}; python3() {{ [ $3 != voluta ] || {{ [ \"${{HML_ATTESA_GRAFICA:-1}}\" = 0 ] && echo originale || echo corretta; return; }}; return {esito}; }}\n{pezzo}\necho FINE"
            r = subprocess.run(["bash", "-c", prova], capture_output=True, text=True, env={"PATH": os.environ["PATH"], **extra})
            self.assertEqual((r.returncode, "FINE" in r.stdout), (uscita, uscita == 0), r.stdout + r.stderr)
            self.assertIn(parola, r.stdout)

    @unittest.skipUnless(shutil.which("mcopy") and shutil.which("mformat"), "mtools")
    def test_inside_the_loader_s_image(self):
        with tempfile.TemporaryDirectory() as t:
            img, xkc = Path(t) / "stick.img", Path(t) / "xkc.bin"
            env = dict(os.environ, MTOOLS_SKIP_CHECK="1")

            def metti(dati):
                xkc.write_bytes(dati)
                img.write_bytes(bytes(4 << 20))
                for cmd in (["mformat", "-i", str(img), "-F", "::"], ["mmd", "-i", str(img), "::/anathema"],
                            ["mcopy", "-i", str(img), str(xkc), ag.XKC]):
                    subprocess.run(cmd, check=True, env=env, capture_output=True)

            def fai(cosa):
                r = subprocess.run([sys.executable, "-I", str(QUI / "attesa_grafica.py"), "immagine", cosa, str(img)], capture_output=True, text=True)
                return r.returncode, r.stdout.strip()
            metti(collezione())
            self.assertEqual(fai("stato"), (4, "originale"))
            self.assertEqual(fai("correggi")[0], 0)
            self.assertEqual(fai("stato"), (0, "corretta"))
            self.assertEqual(fai("togli")[0], 0)
            self.assertEqual(ag._mtools("-n", "-i", str(img), ag.XKC, "-"), collezione())
            metti(collezione(b""))
            self.assertEqual(fai("correggi")[0], 4)
            self.assertEqual(ag._mtools("-n", "-i", str(img), ag.XKC, "-"), collezione(b""))
            img.write_bytes(b"")
            self.assertEqual(fai("correggi")[0], 1)


if __name__ == "__main__":
    unittest.main()
