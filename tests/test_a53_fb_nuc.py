"""A53: varianti del driver dello schermo CFL nella collezione (tools/ricerca-igpu/a53/fb-nuc.py), su una collezione finta."""
import importlib.util
import os
import plistlib
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
FB = RADICE / "tools/ricerca-igpu/a53/fb-nuc.py"
spec = importlib.util.spec_from_file_location("fb_nuc", FB)
fb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fb)
FIRME_DEL_FILE = dict(fb.FIRME)

BASE = 0xFFFFFF8000100000
# una getDisplayStatus finta come quella vera: il risultato in r15d, un solo ritorno con mov eax, r15d e i pop
FUNZ = bytes.fromhex("554889e5415741565348" "83ec18" "41bf02000000") + fb.FINE_APPLE
FIRMA = "55 48 89 e5 41 57 41 56 53 48 83 ec 18 41 bf 02"


def collezione(piattaforma=True, funz=FUNZ):
    code = bytearray(0x2000)
    code[0x100:0x100 + len(funz)] = funz
    if piattaforma:
        code[0x200:0x20A] = fb.PIATTAFORMA
    mh = bytearray(0x1000)
    struct.pack_into("<IiiIIIII", mh, 0, 0xFEEDFACF, 0x01000007, 3, 0xB, 1, 72, 0, 0)
    mh[32:104] = struct.pack("<II16s4Q4I", 0x19, 72, b"__TEXT_EXEC", BASE + 0x2000, 0x2000, 0x1000, 0x2000, 5, 5, 0, 0)
    kext = bytes(mh) + bytes(code)
    body = bytearray(0x1000) + kext
    plist = plistlib.dumps({"_PrelinkInfoDictionary": [{"CFBundleIdentifier": fb.KEXT,
                                                        "_PrelinkExecutableLoadAddr": BASE + 0x1000,
                                                        "_PrelinkExecutableSize": len(kext)}]})
    dove = len(body)
    body += plist + bytes(64)
    return struct.pack("<5Q", fb.MAGIC, BASE, 0, dove, len(plist)) + bytes(24) + bytes(body)


class Varianti(unittest.TestCase):
    def setUp(self):
        self.vecchia = fb.FIRME["getDisplayStatus"]
        fb.FIRME["getDisplayStatus"] = FIRMA

    def tearDown(self):
        fb.FIRME["getDisplayStatus"] = self.vecchia

    def test_andata_e_ritorno(self):
        x = collezione()
        self.assertEqual(fb.stato(x), "nessuna")
        for vv, atteso in ((["online"], "online"), (["p3ea50009"], "p3ea50009"), (["online", "p3ea50004"], "online,p3ea50004")):
            nuovo, _ = fb.applica(x, vv)
            self.assertEqual(fb.stato(nuovo), atteso)
            self.assertEqual(len(nuovo), len(x))
            self.assertEqual(fb.applica(nuovo, [])[0], x, "togli rimette i byte di Apple")
            # da una variante all'altra senza passare da Apple
            altro, _ = fb.applica(nuovo, ["p3ea50004"])
            self.assertEqual(fb.stato(altro), "p3ea50004")

    def test_rifiuti(self):
        with self.assertRaises(ValueError):
            fb.applica(collezione(piattaforma=False), ["p3ea50009"])
        with self.assertRaises(ValueError):       # la fine della funzione non è quella attesa
            fb.applica(collezione(funz=FUNZ[:-len(fb.FINE_APPLE)] + bytes(14)), ["online"])
        with self.assertRaises(ValueError):       # due volte la stessa firma
            x = bytearray(collezione()); i = x.find(FUNZ); x[i + 0x80:i + 0x80 + len(FUNZ)] = FUNZ
            fb.applica(bytes(x), ["online"])
        with self.assertRaises(ValueError):
            fb.applica(b"non una collezione" * 10, ["online"])
        with self.assertRaises(ValueError):
            fb.applica(collezione(), ["boh"])
        fb.FIRME["getDisplayStatus"] = ""
        with self.assertRaises(ValueError):
            fb.applica(collezione(), ["online"])

    def test_fine_della_funzione(self):
        x = collezione()
        nuovo, note = fb.applica(x, ["online"])
        self.assertIn("fine della funzione", note[-1])
        self.assertEqual(sum(a != b for a, b in zip(x, nuovo)), 3, "cambiano solo tre byte")
        self.assertEqual(nuovo.count(fb.FINE_NOSTRA), 1)
        self.assertEqual(fb.applica(nuovo, ["online"])[0], nuovo)

    def test_metti_sul_posto(self):
        x = collezione()
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "xkc.bin")
            Path(p).write_bytes(x)
            nuovo, _ = fb.applica(x, ["online", "p3ea50009"])
            fb.sul_posto(p, x, nuovo)
            self.assertEqual(Path(p).read_bytes(), nuovo)
            fb.sul_posto(p, nuovo, x)
            self.assertEqual(Path(p).read_bytes(), x)

    def test_firma_vera_se_scritta(self):
        """le firme scritte nel file valgono per il driver 25G342: devono avere byte veri e qualche «..» al massimo"""
        for nome, firma in FIRME_DEL_FILE.items():
            if firma:
                parti = firma.split()
                self.assertGreaterEqual(len(parti), 16, nome)
                self.assertTrue(all(p == ".." or len(p) == 2 for p in parti), nome)
                self.assertGreater(sum(p != ".." for p in parti), len(parti) // 2, nome)

    def test_kit_sintassi(self):
        r = subprocess.run(["sh", "-n", str(FB.parent / "prova-nuc.sh")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
