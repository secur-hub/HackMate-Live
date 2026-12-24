"""La lista dei programmi di sistema nella collezione di una chiavetta di Anathema (tools/ricerca-igpu/lista-fiducia.py).

La collezione qui è finta: byte a caso con dentro lo spazio di AnathemaAMFI come lo scrive il suo build.sh
(grandezza, tre zeri, segno, spazio, lunghezza, lista) e una lista nel formato di trustcache.h.
"""
import hashlib
import importlib.util
import os
import shutil
import struct
import subprocess
import tempfile
import unittest
import uuid
from pathlib import Path

TOP = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("lista_fiducia", TOP / "tools/ricerca-igpu/lista-fiducia.py")
lf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lf)

VOLUME = "0F1E2D3C-4B5A-4978-8695-A4B3C2D1E0F9"


def lista(n=3, volume=VOLUME, ordine=True):
    voci = sorted(hashlib.sha1(bytes([i])).digest() for i in range(n))
    if not ordine:
        voci.reverse()
    corpo = b"ANTC" + struct.pack("<I", 1) + uuid.UUID(volume).bytes + struct.pack("<II", n, 0)
    corpo += b"".join(v + bytes([2, 1]) for v in voci)
    return corpo + hashlib.sha256(corpo).digest()


def collezione(contenuto=b"", room=4096, grandezza=None):
    spazio = lf.SEGNO + struct.pack("<II", room, len(contenuto)) + contenuto.ljust(room, b"\0")
    testa = struct.pack("<I", lf.TESTA_SPAZIO + room if grandezza is None else grandezza) + bytes(12)
    return os.urandom(1000) + testa + spazio + os.urandom(500)


class ListaFiducia(unittest.TestCase):
    def esegui(self, kc, *altro):
        with tempfile.TemporaryDirectory() as d:
            p, out = Path(d) / "xkc.bin", Path(d) / "trustcache.bin"
            p.write_bytes(kc)
            codice = lf.main([str(p), str(out), *altro])
            return codice, (out.read_bytes() if out.exists() else None)

    def test_riprende_la_lista_intera(self):
        t = lista(5)
        self.assertEqual(self.esegui(collezione(t)), (0, t))
        self.assertEqual(self.esegui(collezione(t), "--uuid", VOLUME.lower()), (0, t))
        self.assertEqual(lf.controlla(t), (VOLUME, 5))

    def test_lista_di_un_altro_volume(self):
        self.assertEqual(self.esegui(collezione(lista()), "--uuid", str(uuid.uuid4())), (1, None))

    def test_senza_lista(self):
        self.assertEqual(self.esegui(os.urandom(4000)), (2, None), "AnathemaAMFI di prima: niente spazio")
        self.assertEqual(self.esegui(collezione(b"")), (2, None), "spazio vuoto (M27_TRUST_CACHE=0)")

    def test_rovinata(self):
        t = lista(4)
        guasta = bytearray(t)
        guasta[40] ^= 1
        self.assertEqual(self.esegui(collezione(bytes(guasta)))[0], 1, "SHA-256")
        self.assertEqual(self.esegui(collezione(lista(4, ordine=False)))[0], 1, "ordine")
        self.assertEqual(self.esegui(collezione(t, grandezza=12))[0], 1, "grandezza prima del segno")
        self.assertEqual(self.esegui(collezione(t) + collezione(t))[0], 1, "due spazi")
        self.assertEqual(self.esegui(collezione(t, room=len(t) - 1))[0], 1, "lista più lunga dello spazio")


@unittest.skipUnless(shutil.which("bash"), "serve bash")
class PezzoDiChiavettaIntel(unittest.TestCase):
    """Il pezzo di chiavetta-intel.sh che sceglie la lista, preso dallo script com'è; mcopy finto, niente Apple."""

    def esegui(self, passo70, caricatore, kc, volume=VOLUME, trustcache=None):
        script = (TOP / "tools/ricerca-igpu/chiavetta-intel.sh").read_text(encoding="utf-8")
        inizio = script.index("caricatore_nuovo=0")
        pezzo = script[inizio:script.index("\nexport WORK=$M", inizio)]
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            copia, w, p = d / "work/m27", d / "W", d / "P"
            for x in (copia / "stick", w / "m27", p):
                x.mkdir(parents=True)
            (w / "m27/target_uuid").write_text(volume + "\n")
            (p / "70-stick-portable.sh").write_text(passo70)
            (w / "BOOTX64.EFI").write_bytes(caricatore)
            (d / "xkc.bin").write_bytes(kc)
            if trustcache is not None:
                (copia / "trustcache.bin").write_bytes(trustcache)
            prova = (f"set -euo pipefail\nlog() {{ echo \"=== $*\"; }}\nmcopy() {{ cp '{d}/xkc.bin' \"$5\"; }}\n"
                     f"REV=d7a1104; W='{w}'; M='{w}/m27'; P='{p}'; RICERCA='{TOP}/tools/ricerca-igpu'\n"
                     + pezzo.replace("/work/m27", str(copia))
                     + '\necho "lista=${M27_TRUST_CACHE:-1}"\n')
            r = subprocess.run(["bash", "-c", prova], capture_output=True, text=True)
            tc = w / "m27/trustcache.bin"
            return r.returncode, r.stdout, (tc.read_bytes() if tc.exists() else None)

    NUOVO, VECCHIO = "# M27_TRUST_CACHE=0 ...\n", "# 0.1.2\n"
    CAR_NUOVO, CAR_VECCHIO = b"MZ ... anx_no_trust_list=1 ...", b"MZ ..."

    def test_versione_nuova_riprende_la_lista(self):
        t = lista(6)
        codice, out, tc = self.esegui(self.NUOVO, self.CAR_NUOVO, collezione(t))
        self.assertEqual((codice, tc), (0, t), out)
        self.assertIn("lista=1", out)

    def test_versione_nuova_lista_della_copia(self):
        t = lista(2)
        codice, out, tc = self.esegui(self.NUOVO, self.CAR_NUOVO, os.urandom(100), trustcache=t)
        self.assertEqual((codice, tc), (0, t), out)

    def test_versione_nuova_copia_senza_lista(self):
        codice, out, tc = self.esegui(self.NUOVO, self.CAR_NUOVO, collezione(b""))
        self.assertEqual((codice, tc), (0, None), out)
        self.assertIn("lista=0", out)

    def test_versione_nuova_lista_di_un_altro_volume(self):
        self.assertEqual(self.esegui(self.NUOVO, self.CAR_NUOVO, collezione(lista()), volume=str(uuid.uuid4()))[0], 6)

    def test_caricatore_e_passo_70_di_versioni_diverse(self):
        self.assertEqual(self.esegui(self.NUOVO, self.CAR_VECCHIO, collezione(lista()))[0], 6)
        self.assertEqual(self.esegui(self.VECCHIO, self.CAR_NUOVO, collezione(lista()))[0], 6)

    def test_versione_vecchia_come_prima(self):
        codice, out, tc = self.esegui(self.VECCHIO, self.CAR_VECCHIO, collezione(lista()))
        self.assertEqual((codice, tc), (0, None), out)
        self.assertIn("lista=1", out)


if __name__ == "__main__":
    unittest.main()
