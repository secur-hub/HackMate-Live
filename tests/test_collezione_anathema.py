"""tools/ricerca-igpu/collezione-anathema.py, con collezioni finte fatte come nel test di Anathema
(kc.rs, a_collection_that_lacks_an_installed_kext_is_refused): intestazione, un posto per la lista, l'elenco dei kext."""
import hashlib
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "tools/ricerca-igpu/collezione-anathema.py"


def lista(b):
    """una trust cache con un programma: intestazione ANTC, una voce, l'impronta in fondo"""
    corpo = b"ANTC" + struct.pack("<I", 1) + bytes([b]) * 16 + struct.pack("<II", 1, 0)
    corpo += bytes([b]) * 20 + bytes([2, 1])
    return corpo + hashlib.sha256(corpo).digest()


def collezione(kext, dati=None, posto=True):
    blocco = b""
    if posto:
        blocco = b"AnathemaTCSlot1\0" + struct.pack("<II", 4096, len(dati or b""))
        blocco += (dati or b"").ljust(4096, b"\0")
    voci = "".join(f"<dict><key>CFBundleIdentifier</key><string>{i}</string><key>CFBundleVersion</key>"
                   f"<string>{v}</string><key>X</key><integer size=\"64\">7</integer></dict>" for i, v in kext)
    plist = f"<plist version=\"1.0\"><dict><key>_PrelinkInfoDictionary</key><array>{voci}</array></dict></plist>\0".encode()
    testa = struct.pack("<8Q", 0x434B58414E41, 0, 0, len(blocco), len(plist), 0, 0, 0)
    return testa + blocco + plist


class Collezione(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())

    def run_it(self, *a):
        return subprocess.run([sys.executable, "-I", SCRIPT.as_posix(), *a], capture_output=True, text=True)

    def scrivi(self, nome, dati):
        (self.d / nome).write_bytes(dati)
        return (self.d / nome).as_posix()

    def test_confronta(self):
        aveva = [("com.apple.security.sandbox", "300.0"), ("net.summyt.anathema.re", "1.9.0")]
        inst = self.scrivi("inst", collezione(aveva, lista(1)))
        def esito(kext):
            return self.run_it("confronta", inst, self.scrivi("nuova", collezione(kext, lista(1))))
        self.assertEqual(esito(aveva).returncode, 0)
        # in più i driver Intel e i nostri: va bene; i loro più nuovi anche
        self.assertEqual(esito(aveva + [("com.apple.driver.AppleIntelKBLGraphics", "18.0.8"),
                                        ("org.hackmate-live.grafica-intel", "1.0")]).returncode, 0)
        self.assertEqual(esito([aveva[0], ("net.summyt.anathema.re", "1.10.0")]).returncode, 0)
        r = esito(aveva[1:])
        self.assertEqual(r.returncode, 1)
        self.assertIn("com.apple.security.sandbox", r.stdout)
        self.assertIn("300.0 (ha 301.0)", esito([("com.apple.security.sandbox", "301.0"), aveva[1]]).stdout)
        self.assertEqual(esito([aveva[0], ("net.summyt.anathema.re", "1.8.0")]).returncode, 1)

    def test_lista(self):
        l1 = lista(1)
        r = self.run_it("lista", self.scrivi("c", collezione([("a", "1")], l1)), (self.d / "out").as_posix())
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual((self.d / "out").read_bytes(), l1)
        self.assertIn("1 programmi", r.stdout)
        self.assertEqual(self.run_it("lista", self.scrivi("v", collezione([("a", "1")], b"")), "x").returncode, 3)
        self.assertEqual(self.run_it("lista", self.scrivi("p", collezione([("a", "1")], posto=False)), "x").returncode, 2)
        doppia = collezione([("a", "1")], l1) + b"AnathemaTCSlot1\0"
        self.assertEqual(self.run_it("lista", self.scrivi("d", doppia), "x").returncode, 1)

    def test_aggiungi(self):
        l1 = lista(0x50)                       # una voce: cdhash 0x50 * 20, sha256, segno 1
        voci = (f"{'10' * 20}\t2\tradice/driver\n{'50' * 20}\t2\tgià dentro\n\n"
                f"{'90' * 20}\t1\tradice/adattatore (parte 1)\n")
        out = (self.d / "nuova").as_posix()
        r = self.run_it("aggiungi", self.scrivi("l", l1), self.scrivi("v", voci.encode()), out)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("1 voci prima, 3 dopo (2 aggiunte, 1 già dentro)", r.stdout)
        self.assertIn("radice/driver", r.stdout)
        n = (self.d / "nuova").read_bytes()
        self.assertEqual(n[:24], l1[:24], "stesso UUID")
        self.assertEqual(struct.unpack_from("<II", n, 24), (3, 0))
        self.assertEqual(len(n), 32 + 3 * 22 + 32)
        self.assertEqual(hashlib.sha256(n[:-32]).digest(), n[-32:])
        voci_n = [n[32 + 22 * k:54 + 22 * k] for k in range(3)]
        self.assertEqual([v[:20] for v in voci_n], sorted(v[:20] for v in voci_n))
        self.assertEqual({v[0]: (v[20], v[21]) for v in voci_n}, {0x10: (2, 8), 0x50: (2, 1 | 8), 0x90: (1, 8)})
        # la collezione nuova la porta così com'è
        r = self.run_it("lista", self.scrivi("c", collezione([("a", "1")], n)), (self.d / "di-nuovo").as_posix())
        self.assertEqual((r.returncode, (self.d / "di-nuovo").read_bytes()), (0, n))
        # righe sbagliate, lista rovinata, tipo diverso per lo stesso CDHash
        for cattive in ("zz\t2\tx\n", f"{'10' * 19}\t2\tx\n", f"{'10' * 20}\t9\tx\n", f"{'50' * 20}\t1\tx\n"):
            self.assertEqual(self.run_it("aggiungi", self.scrivi("l", l1), self.scrivi("v", cattive.encode()),
                                         out).returncode, 1, cattive)
        self.assertEqual(self.run_it("aggiungi", self.scrivi("l", l1[:-1] + b"x"), self.scrivi("v", voci.encode()),
                                     out).returncode, 1)

    def test_kext(self):
        r = self.run_it("kext", self.scrivi("c", collezione([("b", "2"), ("a", "1")], lista(1))))
        self.assertEqual(r.stdout.splitlines(), ["a\t1", "b\t2"])


if __name__ == "__main__":
    unittest.main()
