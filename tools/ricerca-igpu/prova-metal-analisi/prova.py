#!/usr/bin/env python3
"""Prova di metal-analisi.py su un driver finto (finto.m), compilato a -O0, -O2 e -Os: i controlli che contiene sono
noti, quindi si sa che cosa l'analisi deve trovare. Servono capstone, clang e lld (Linux), oppure zig:

    python3 prova.py ["python3 -m ziglang cc -target x86_64-macos.13.0"]
"""
import importlib.util
import re
import shlex
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

QUI = Path(__file__).resolve().parent
ZIG = shlex.split(sys.argv.pop(1)) if len(sys.argv) > 1 and "zig" in sys.argv[1] else None
spec = importlib.util.spec_from_file_location("metal_analisi", QUI.parent / "metal-analisi.py")
ma = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ma)
INIT = "-[Finto initializeDevice:sharedRef:]"


def compila(livello, dove):
    ogg, lib = Path(dove) / f"finto{livello}.o", Path(dove) / f"finto{livello}.dylib"
    cc = [*ZIG, "-fno-sanitize=all"] if ZIG else ["clang", "-target", "x86_64-apple-macos13"]
    subprocess.run([*cc, livello, "-fno-objc-arc", "-fblocks", "-fno-stack-protector", "-c", str(QUI / "finto.m"),
                    "-o", str(ogg)], check=True)
    if ZIG:
        com = [*ZIG, "-shared", "-nostdlib", str(ogg), str(QUI / "finta.tbd"), "-o", str(lib)]
    else:
        com = ["lld", "-flavor", "darwin", "-arch", "x86_64", "-dylib", "-platform_version", "macos", "13.0", "13.0",
               "-no_fixup_chains", "-o", str(lib), str(ogg), str(QUI / "finta.tbd")]
    subprocess.run(com, check=True)
    return lib.read_bytes()


class Analisi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.testi = {}
        with tempfile.TemporaryDirectory() as t:
            for liv in ("-O0", "-O2", "-Os"):
                righe, cls.ultimo = [], compila(liv, t)
                ma.rapporto(cls.ultimo, [INIT, "-[Finto scelta:]", "-[Finto chiede:]", "-[Finto doppio:]", "-[Finto strano:]", "-[Finto manca:]"], 2, righe.append)
                cls.testi[liv] = f"compilato con {liv}\n" + "\n".join(righe)

    def per_tutti(self):
        return self.testi.values()

    def test_controlli_trovati(self):
        for testo in self.per_tutti():
            for atteso in (r"risultato di \[super initializeDevice:sharedRef:\] \(\S+\) è uguale a 0",
                           r"risultato di _CFBundleGetBundleWithIdentifier \(\S+\) è uguale a 0",
                           r"risultato di _controlla \(\S+\) è uguale a 0",
                           r"(risultato di _malloc \(\S+\)|variabile Finto\.mem) è uguale a 0",
                           r"risultato di \[self pronta\] \(\S+\) è uguale a 0",
                           r"risultato di \[self scelta:\] \(\S+\) è uguale a 7",
                           r"argomento 1 è minore di 0x5900",
                           r"risultato di _gpu_bundle_is_path_trusted \(\S+\) è diverso da 0"):
                self.assertRegex(testo, atteso)

    def test_ultimo_controllo_anche_senza_salto(self):
        for testo in self.per_tutti():
            self.assertRegex(testo, r"i bit 0x10 di .*mancano|restituisce: .*Finto\.famiglia")

    def test_nessun_bivio_in_piu(self):
        for testo in self.per_tutti():
            n = int(re.search(r"bivi decisivi \((\d+)\)", testo)[1])
            self.assertIn(n, (6, 7))

    def test_campi_dell_uscita_del_kernel(self):
        for testo in self.per_tutti():
            self.assertRegex(testo, r"byte \+0x14 \(letti 4\) dell'uscita di _IOConnectCallMethod \(\+0x[0-9a-f]+, selettore "
                                    r"0xa, byte in entrata 0xbb, byte in uscita 0xbb[^)]*\) è uguale a 0")
            self.assertRegex(testo, r"byte \+0x18 \(letti [14]\) dell'uscita di _IOConnectCallStructMethod \(\+0x[0-9a-f]+, "
                                    r"selettore 0xb[^)]*\) (è uguale a 0|mancano)")

    def test_da_dove_viene_una_variabile_locale(self):
        """Un puntatore messo in due modi diversi: l'analisi non sa quale, ma dice da dove può venire."""
        for testo in self.per_tutti():
            pezzo = testo.split("== -[Finto doppio:]")[1].split("\n==")[0]
            self.assertIn("_malloc", pezzo.split("bivi decisivi")[1])
            self.assertIn("argomento doppio:", pezzo.split("bivi decisivi")[1])

    def test_puntatore_non_capito_ma_riconosciuto(self):
        for testo in (t for liv, t in self.testi.items() if liv != "-O0"):
            pezzo = testo.split("== -[Finto strano:]")[1].split("\n==")[0]
            self.assertRegex(pezzo, r"byte \+0x38 \(letti 4\) dell'uscita di _IOConnectCallStructMethod \(\+0x[0-9a-f]+, "
                                    r"selettore 0xb[^)]*\) è uguale a 0")

    def test_salti_a_tabella(self):
        for testo in self.per_tutti():
            self.assertIn("valori restituiti: 0x0, 0x2, 0x7, 0x9, 0xb, 0xd", testo)
            self.assertNotIn("salti non seguiti", testo)

    def test_solo_nomi_e_numeri(self):
        for testo in self.per_tutti():
            self.assertNotIn("una frase", testo)                      # le frasi non si riportano
            self.assertNotRegex(testo, r"\b(mov|lea|cmp|test|jmp|jne?|rax|rdi|eax)\b")

    def test_liste_di_metodi_relative(self):
        """Come nella cache di Tahoe: voci da 12 byte, il nome attraverso __objc_selrefs."""
        m, d = ma.MachO(self.ultimo), bytearray(self.ultimo)

        def posto(ind):
            return next(fo + ind - va for _, va, _, fo, fs in m.segmenti if va <= ind < va + fs)
        selref = {m.u64(a): a for ini, n in m.sezioni["__objc_selrefs"] for a in range(ini, ini + n, 8)}
        selref = {m.stringa(k): v for k, v in selref.items()}
        lista = m.u64((m.u64(m.u64(m.sezioni["__objc_classlist"][0][0]) + 32) & ~7) + 32)
        _, n = struct.unpack("<II", m.leggi(lista, 8))
        voci = [struct.unpack("<QQQ", m.leggi(lista + 8 + i * 24, 24)) for i in range(n)]
        struct.pack_into("<I", d, posto(lista), 0x80000000 | 12)
        for i, (nome, tipi, imp) in enumerate(voci):
            e = lista + 8 + i * 12
            struct.pack_into("<iii", d, posto(e), selref[m.stringa(nome)] - e, tipi - e - 4, imp - e - 8)
        prima, dopo = ma.metodi_objc(m), ma.metodi_objc(ma.MachO(bytes(d)))
        self.assertEqual(n, 6)
        self.assertNotEqual(bytes(d), self.ultimo)
        self.assertEqual(prima, dopo)

    def test_blocchi_e_metodo_assente(self):
        for testo in self.per_tutti():
            self.assertIn("passata come blocco", testo)
            self.assertIn("non trovato", testo)


if __name__ == "__main__":
    unittest.main()
