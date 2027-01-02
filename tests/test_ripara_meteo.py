"""anathema/trustcache.py e ripara-meteo.sh: la lista di fiducia del caricatore per i programmi di Meteo tradotti di nuovo."""
import hashlib
import importlib.util
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"
SCRIPT = LIB / "anathema/trustcache.py"
spec = importlib.util.spec_from_file_location("trustcache", SCRIPT)
tc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tc)


def voci(n, flags, seme):
    return {hashlib.sha1(f"{seme}{i}".encode()).digest(): (2, flags) for i in range(n)}


class ListaDiFiducia(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.u_disco, self.u_copia = bytes(range(16)), bytes(range(16, 32))
        comuni = voci(30, tc.FLAG_M27AOT ^ 3, "apple")        # 2: Apple, uguali nelle due copie
        self.vecchia = {**comuni, **voci(8, tc.FLAG_M27AOT, "vecchio")}
        self.nuova = {**comuni, **voci(8, tc.FLAG_M27AOT, "nuovo")}
        (self.tmp / "nuova.bin").write_bytes(tc.encode(self.u_copia, self.nuova))
        lista = tc.encode(self.u_disco, self.vecchia)
        cap = 4096
        self.xkc = os.urandom(300) + tc.SLOT_MARK + struct.pack("<II", cap, len(lista)) + lista + bytes(cap - len(lista)) + os.urandom(200)
        (self.tmp / "xkc.bin").write_bytes(self.xkc)

    def py(self, *a):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *map(str, a)], capture_output=True, text=True)

    def test_letta_come_la_legge_il_kext(self):
        u, v = tc.lista(self.tmp / "xkc.bin")
        self.assertEqual((u, v), (self.u_disco, self.vecchia))
        rotta = bytearray(tc.encode(self.u_disco, self.vecchia)); rotta[40] ^= 1
        with self.assertRaises(ValueError):
            tc.decode(bytes(rotta))
        self.assertIn("voci 38 (m27aot 8)", self.py("info", self.tmp / "xkc.bin").stdout)

    def test_unita_tiene_il_volume_del_disco_e_tutti_e_due_i_programmi(self):
        self.assertEqual(self.py("contiene", self.tmp / "xkc.bin", self.tmp / "nuova.bin").returncode, 1)
        r = self.py("unisci", self.tmp / "xkc.bin", self.tmp / "nuova.bin", self.tmp / "unita.bin")
        self.assertEqual(r.returncode, 0, r.stderr)
        u, v = tc.decode((self.tmp / "unita.bin").read_bytes())
        self.assertEqual(u, self.u_disco, "the list must stay the one of the installed volume")
        self.assertEqual(set(v), set(self.vecchia) | set(self.nuova), "the old programs stay trusted too (ripristina)")
        self.assertEqual(self.py("contiene", self.tmp / "unita.bin", self.tmp / "nuova.bin").returncode, 0)

    def test_niente_posto_niente_lista(self):
        (self.tmp / "vuoto.bin").write_bytes(os.urandom(1000))
        self.assertEqual(self.py("info", self.tmp / "vuoto.bin").returncode, 2)

    def test_lo_script_si_legge(self):
        for f in (LIB / "anathema/ripara-meteo.sh", LIB.parent.parent / "bin/ripara-meteo"):
            self.assertEqual(subprocess.run(["sh", "-n", str(f)]).returncode, 0, f)
        testo = (LIB / "anathema/ripara-meteo.sh").read_text()
        self.assertEqual(testo.count("System/Applications/Weather.app/"), 8, "the eight translated programs of Weather.app")
        self.assertIn("08-aot-optional-a14", testo)
        self.assertTrue((LIB / "anathema/patches/070cf06/08-aot-optional-a14.patch").is_file())


if __name__ == "__main__":
    unittest.main()
