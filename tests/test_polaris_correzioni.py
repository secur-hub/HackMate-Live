"""tools/ricerca-amd/polaris-correzioni.py e aggiungi-dylib.py su Mach-O finti scritti qui: nessun file di Apple.

I casi "una volta sola / già fatta / ambigua" vengono da patches/golden-gate-amd-metal-polaris/tests e
golden-gate-amd-media-gl/tests di HacktinMac (minhnhan-tran, licenza MIT, Copyright (c) 2026 lythka: testo intero in
tools/ricerca-amd/LICENZA-HacktinMac.txt); il resto è nostro.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import plistlib
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools"


def carica(nome, percorso):
    spec = importlib.util.spec_from_file_location(nome, percorso)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


PC = carica("polaris_correzioni", TOOLS / "ricerca-amd/polaris-correzioni.py")
VECCHIE = [bytes.fromhex(v) for v, _ in PC.MANAGED.values()]
NUOVE = [bytes.fromhex(n) for _, n in PC.MANAGED.values()]
HEAP, HEAP_N = map(bytes.fromhex, PC.HEAP)
VCE, VCE_N = map(bytes.fromhex, PC.VCE)
CODICE = b"\x90" * 64 + VECCHIE[0] + b"\xcc" * 32 + VECCHIE[1] + b"\x90" * 16 + HEAP + b"\xcc" * 24


def macho(codice, resto=b"", vuoto=256, sottotipo=3):
    """Mach-O x86_64 minimo: __TEXT con __text (codice) e __cstring (resto), e `vuoto` byte dopo i comandi."""
    inizio = 32 + 72 + 160 + vuoto
    fine = inizio + len(codice)
    seg = struct.pack("<II16s4Q4I", 0x19, 72 + 160, b"__TEXT", 0, fine + len(resto), 0, fine + len(resto), 7, 5, 2, 0)

    def sez(nome, off, lung):
        return struct.pack("<16s16sQQ8I", nome, b"__TEXT", off, lung, off, 0, 0, 0, 0, 0, 0, 0)

    testa = struct.pack("<8I", 0xFEEDFACF, 0x01000007, sottotipo, 6, 1, len(seg) + 160, 0, 0)
    return testa + seg + sez(b"__text", inizio, len(codice)) + sez(b"__cstring", fine, len(resto)) + bytes(vuoto) + codice + resto


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)

    def lancia(self, *a):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = PC.main([str(x) for x in a])
        return rc, out.getvalue()


class Metal(Base):
    def file(self, dati):
        f = self.dir / "driver"
        f.write_bytes(dati)
        return f

    def test_tre_correzioni_una_volta(self):
        f = self.file(macho(CODICE))
        prima = f.read_bytes()
        self.assertEqual(self.lancia("metal", f)[0], 0)
        dopo = f.read_bytes()
        self.assertEqual(len(dopo), len(prima))
        for v, n in zip(VECCHIE + [HEAP], NUOVE + [HEAP_N]):
            self.assertEqual((dopo.count(v), dopo.count(n)), (0, 1))
        cambiati = sum(a != b for a, b in zip(prima, dopo))
        self.assertLessEqual(cambiati, 22 + 22 + 21)
        # la seconda volta non fa niente
        rc, out = self.lancia("metal", f)
        self.assertEqual((rc, out.count("c'è già")), (0, 3))
        self.assertEqual(f.read_bytes(), dopo)

    def test_prova_a_secco(self):
        f = self.file(macho(CODICE))
        prima = f.read_bytes()
        rc, out = self.lancia("metal", f, "--prova")
        self.assertEqual((rc, out.count("[solo prova]")), (0, 3))
        self.assertEqual(f.read_bytes(), prima)

    def test_tutto_o_niente(self):
        # manca l'ultima, oppure una è doppia: errore e file com'era, anche se le altre andavano bene
        for codice in (CODICE.replace(HEAP, b"\x90" * 21), CODICE + VECCHIE[0], CODICE + VECCHIE[1], CODICE + HEAP, CODICE + NUOVE[0]):
            f = self.file(macho(codice))
            prima = f.read_bytes()
            rc, out = self.lancia("metal", f)
            self.assertEqual(rc, 1, out)
            self.assertIn("NON fatte", out)
            self.assertEqual(f.read_bytes(), prima)

    def test_solo_nel_codice(self):
        # la stessa sequenza fuori da __text non conta e non si tocca
        f = self.file(macho(CODICE, VECCHIE[0] + HEAP))
        self.assertEqual(self.lancia("metal", f)[0], 0)
        self.assertTrue(f.read_bytes().endswith(VECCHIE[0] + HEAP))

    def test_riserva_heap(self):
        altro = HEAP[:7] + bytes.fromhex("0a0b0c0d") + HEAP[11:]
        f = self.file(macho(CODICE.replace(HEAP, altro)))
        rc, out = self.lancia("metal", f)
        self.assertEqual(rc, 0)
        self.assertIn("riserva", out)
        self.assertEqual(f.read_bytes().count(HEAP_N), 1)
        # un altro campo del dispositivo (non 0x25a0) non è lo stesso metodo; due candidati sono ambigui
        for codice in (CODICE.replace(HEAP, altro.replace(bytes.fromhex("a0250000"), bytes.fromhex("a1250000"))),
                       CODICE.replace(HEAP, altro + altro)):
            self.assertEqual(self.lancia("metal", self.file(macho(codice)))[0], 1)

    def test_rifiuta_altri_file(self):
        for dati in (b"", b"ciao" * 20, macho(CODICE)[:300]):
            self.assertEqual(self.lancia("metal", self.file(dati))[0], 1)


class Vce(Base):
    def kext(self, dati, nome="AMDSupport"):
        d = self.dir / "amd" / (nome + ".kext") / "Contents"
        (d / "MacOS").mkdir(parents=True, exist_ok=True)
        (d / "Info.plist").write_bytes(plistlib.dumps({"CFBundleExecutable": nome}))
        (d / "MacOS" / nome).write_bytes(dati)
        return d / "MacOS" / nome

    def test_salto_tolto(self):
        f = self.kext(macho(b"\x90" * 9 + VCE + bytes(4)))
        altro = self.kext(macho(VCE), "AMDFramebuffer")
        prima = f.read_bytes()
        self.assertEqual(self.lancia("vce", self.dir / "amd")[0], 0)
        dopo = f.read_bytes()
        diversi = [i for i, (a, b) in enumerate(zip(prima, dopo)) if a != b]
        self.assertEqual(diversi, [prima.index(VCE) + 19, prima.index(VCE) + 20])
        self.assertEqual(dopo[diversi[0]:diversi[1] + 1], b"\x90\x90")
        self.assertIn(VCE, altro.read_bytes())   # solo AMDSupport
        rc, out = self.lancia("vce", self.dir / "amd")
        self.assertEqual(rc, 0)
        self.assertIn("c'è già", out)

    def test_universale(self):
        # parte arm64e (non toccata, anche se per caso ha gli stessi byte) e parte x86_64
        x = macho(VCE + bytes(4))
        arm = b"\xcf\xfa\xed\xfe" + VCE
        o1, o2 = 4096, 8192
        fat = struct.pack(">2I", 0xCAFEBABE, 2) + struct.pack(">5I", 0x0100000C, 2, o1, len(arm), 12) + \
            struct.pack(">5I", 0x01000007, 3, o2, len(x), 12)
        dati = fat.ljust(o1, b"\0") + arm.ljust(o2 - o1, b"\0") + x
        f = self.kext(dati)
        self.assertEqual(self.lancia("vce", self.dir / "amd")[0], 0)
        dopo = f.read_bytes()
        self.assertEqual(dopo[:o2], dati[:o2])
        self.assertIn(VCE_N, dopo[o2:])

    def test_rifiuti(self):
        for dati in (macho(b"\x90" * 40), macho(VCE + VCE), macho(VCE + VCE_N)):
            f = self.kext(dati)
            self.assertEqual(self.lancia("vce", self.dir / "amd")[0], 1)
            self.assertEqual(f.read_bytes(), dati)
        (self.dir / "vuota").mkdir()
        self.assertEqual(self.lancia("vce", self.dir / "vuota")[0], 1)


class AdattatoreNelDriver(Base):
    """L'ordine di polaris-pezzi.sh: correzioni, poi la libreria debole; il codice corretto non si sposta."""

    def aggiungi(self, f):
        return subprocess.run([sys.executable, "-I", str(TOOLS / "ricerca-igpu/aggiungi-dylib.py"), str(f),
                               "/usr/lib/HMLMetalAdattatore.dylib", "--libera-sezioni"], capture_output=True)

    def test_dopo_le_correzioni(self):
        for vuoto in (256, 8):   # 8: posto solo togliendo l'intestazione di __cstring
            f = self.dir / "driver"
            f.write_bytes(macho(CODICE, b"ciao\0", vuoto))
            self.assertEqual(self.lancia("metal", f)[0], 0)
            prima = f.read_bytes()
            r = self.aggiungi(f)
            self.assertEqual(r.returncode, 0, r.stderr)
            dopo = f.read_bytes()
            self.assertEqual(len(dopo), len(prima))
            self.assertEqual(dopo[32 + 72 + 160 + vuoto:], prima[32 + 72 + 160 + vuoto:])
            self.assertEqual(dopo.count(b"/usr/lib/HMLMetalAdattatore.dylib\0"), 1)
            self.assertEqual(struct.unpack_from("<I", dopo, 16)[0], 2)
            self.assertEqual(self.lancia("metal", f)[0], 0)   # il file si legge ancora


if __name__ == "__main__":
    unittest.main()
