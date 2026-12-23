#!/usr/bin/env python3
"""Prova di kernel-campo.py su un driver finto (finto.cpp): si sa già chi scrive il campo +0x14 e da dove viene.

    python3 prova.py ["python3 -m ziglang c++ -target x86_64-macos.13.0"]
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
spec = importlib.util.spec_from_file_location("kernel_campo", QUI.parent / "kernel-campo.py")
kc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kc)


def compila(livello, dove):
    ogg, lib = Path(dove) / f"finto{livello}.o", Path(dove) / f"finto{livello}.dylib"
    cc = [*ZIG, "-fno-sanitize=all"] if ZIG else ["clang++", "-target", "x86_64-apple-macos13"]
    subprocess.run([*cc, livello, "-fno-rtti", "-fno-exceptions", "-fno-stack-protector", "-c", str(QUI / "finto.cpp"),
                    "-o", str(ogg)], check=True)
    if ZIG:
        com = [ZIG[0], *(x if x != "c++" else "cc" for x in ZIG[1:]), "-shared", "-nostdlib", str(ogg),
               str(QUI / "finta.tbd"), "-o", str(lib)]
    else:
        com = ["lld", "-flavor", "darwin", "-arch", "x86_64", "-dylib", "-platform_version", "macos", "13.0", "13.0",
               "-no_fixup_chains", "-o", str(lib), str(ogg), str(QUI / "finta.tbd")]
    subprocess.run(com, check=True)
    return lib.read_bytes()


def kext_a_mano():
    """Un kext minimo: una funzione che chiama un nome esterno attraverso una rilocazione."""
    codice = b"\x53\x48\x89\xfb\xe8\0\0\0\0\x89\x83\x34\x12\0\0\x5b\xc3"     # chiamata, poi [arg+0x1234] = risultato
    nomi = b"\0__ZN5Prova3faiEv\0_dammi_un_numero\0"
    testa = 32 + 72 + 80 + 24 + 80
    simb = struct.pack("<IBBHQ", 1, 0xE, 1, 0, testa) + struct.pack("<IBBHQ", 18, 1, 0, 0, 0)
    ril = struct.pack("<iI", testa + 5, 1 | 1 << 24 | 2 << 25 | 1 << 27 | 2 << 28)
    s0 = testa + len(codice)
    seg = struct.pack("<II16sQQQQiiII", 0x19, 152, b"__TEXT", 0, 0x1000, 0, s0, 5, 5, 1, 0)
    sez = struct.pack("<16s16sQQIIIIIIII", b"__text", b"__TEXT", testa, len(codice), testa, 0, 0, 0, 0, 0, 0, 0)
    sy = struct.pack("<6I", 2, 24, s0, 2, s0 + len(simb) + 8, len(nomi))
    dy = struct.pack("<II18I", 0xB, 80, 0, 0, 0, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, s0 + len(simb), 1, 0, 0)
    mach = struct.pack("<IiiIIIII", 0xFEEDFACF, 0x01000007, 3, 11, 3, 152 + 24 + 80, 0, 0)
    return mach + seg + sez + sy + dy + codice + simb + ril + nomi


class Campo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.testi, cls.driver = {}, {}
        with tempfile.TemporaryDirectory() as t:
            for liv in ("-O0", "-O2", "-Os"):
                righe, cls.driver[liv] = [], compila(liv, t)
                kc.rapporto([("finto", cls.driver[liv])], 0x5C, 0x14, scrivi=righe.append)
                cls.testi[liv] = f"compilato con {liv}\n" + "\n".join(righe)

    def parte(self, testo, n):
        return "\n".join(re.findall(rf"(?ms)^{n}\. .*?(?=^\d\. |\Z)", testo))

    def test_comando(self):
        for testo in self.testi.values():
            self.assertRegex(self.parte(testo, 1), r"tabella\+0x\w+: Scheda::dammi \(tipo 4, in entrata 0x0\)")

    def test_chi_riempie(self):
        for testo in self.testi.values():
            due = self.parte(testo, 2)
            self.assertRegex(due, r"Scheda::dammi: scrive 23 campi")
            self.assertRegex(due, r"(copia di 92 byte: viene da \[argomento 1\]\+0x1224|campo \+0x1224 di \[argomento 1\])")

    def test_campo_per_campo(self):
        for liv, testo in self.testi.items():
            if liv != "-O0":                                            # a -O0 i cicli passano da un indice
                self.assertRegex(self.parte(testo, 2), r"Scheda::perCampi: [^\n]*\n(    \+0x\w+ 0[^\n]*\n)*"
                                                       r"    \+0x\w+ campo \+0x1008 di \[argomento 1\]")

    def test_catena_fino_all_origine(self):
        """caps+0x14 <- banchi <- popcount32(...) in accendi."""
        for testo in self.testi.values():
            tre = self.parte(testo, 3)
            self.assertRegex(tre, r"(?s)Scheda::prepara\n    \+0x\w+ [^\n]*campo \+0x1008 di \[argomento 1\]")
            self.assertRegex(tre, r"(?s)campo \+0x1008 di un oggetto.*Scheda::accendi\n    \+0x\w+ un valore "
                                  r"calcolato da [^\n]*risultato di _popcount32")

    def test_dettaglio_con_registri_e_tabelle(self):
        for liv, dati in self.driver.items():
            righe = []
            kc.rapporto([("finto", dati)], 0x5C, 0x14, dettagli=["Scheda::info"], scrivi=righe.append)
            testo = f"compilato con {liv}\n" + "\n".join(righe)
            self.assertRegex(testo, r"letture da registri[^\n]*\n  \+0x\w+ campo \+0x9120 di \[campo \+0x108 di \[arg")
            self.assertRegex(testo, r"\]\+0x1008 \(4 byte\): [^\n]*#0x")
            self.assertRegex(testo, r"(?s)valori calcolati.*lettura con indice.*campo \+0x9120 di")

    def test_tante_strade(self):
        for liv, dati in self.driver.items():
            righe = []
            kc.rapporto([("finto", dati)], 0x5C, 0x14, dettagli=["Scheda::unita"], scrivi=righe.append)
            testo = f"compilato con {liv}\n" + "\n".join(righe)
            fine = testo.split("scritture fuori dalla pila")[1]
            for pezzo in ("campo +0x8000 di", "campo +0xc000 di", "_popcount32", "campo +0x100c di"):
                self.assertIn(pezzo, fine)
            self.assertRegex(testo, r"(?s)confronti:.*campo \+0x100c di \[argomento 1\] con 9")

    def test_registri_sommati_dalla_pila(self):
        for liv, dati in self.driver.items():
            righe = []
            kc.rapporto([("finto", dati)], 0x5C, 0x14, dettagli=["Scheda::somma"], scrivi=righe.append)
            testo = f"compilato con {liv}\n" + "\n".join(righe)
            primo = re.search(r"pila (-0x\w+): \+0x\w+ campo \+0xa260 di", testo)
            self.assertIsNotNone(primo, testo)
            base = int(primo[1], 16)
            self.assertRegex(testo, rf"pila {base + 8:+#x}: \+0x\w+ campo \+0xa268 di")
            formula = re.search(rf"pila {base + 4:+#x}: \+0x\w+ (.*campo \+0xa264 di.*)", testo)
            self.assertIsNotNone(formula, testo)
            self.assertRegex(formula[1], r">> 0x9\b.*& 0x3f|0x7e00.*>> 0x9\b")          # i bit 9-14 del registro
            if liv != "-O0":                                              # a -O0 la somma passa da una variabile
                letti = re.findall(r"  \+0x\w+ lettura con indice di \d byte, passo 4, a ([-+]0x\w+) da .*?"
                                   r"pila ([-+]0x\w+)", testo)
                self.assertIn(base, [int(a, 16) + int(b, 16) for a, b in letti], testo)

    def test_maschera_in_un_registro(self):
        for liv, dati in self.driver.items():
            righe = []
            kc.rapporto([("finto", dati)], 0x5C, 0x14, dettagli=["Scheda::maschera"], scrivi=righe.append)
            testo = f"compilato con {liv}\n" + "\n".join(righe)
            self.assertRegex(testo, r"pila -0x\w+: \+0x\w+ \(campo \+0xa260 di .*\) & 0x1f")

    def test_conteggio_dei_bit(self):
        for liv, dati in self.driver.items():
            for metodo, atteso in (("Scheda::conta", self.assertRegex), ("Scheda::somma", self.assertNotRegex)):
                righe = []
                kc.rapporto([("finto", dati)], 0x5C, 0x14, dettagli=[metodo], scrivi=righe.append)
                atteso(f"compilato con {liv}\n" + "\n".join(righe), r"lettura con indice.*contando i bit a 1")

    def test_rilocazioni_dei_kext(self):
        righe = []
        kc.rapporto([("mano", kext_a_mano())], 0x5C, 0x14, segui=[0x1234], scrivi=righe.append)
        testo = "\n".join(righe)
        self.assertIn("cadono su una chiamata: 1 su 1", testo)
        self.assertRegex(testo, r"Prova::fai\n    \+0x9 risultato di _dammi_un_numero \(\+0x4\) \(4 byte\)")

    def test_solo_nomi_e_numeri(self):
        for testo in self.testi.values():
            self.assertNotRegex(testo, r"\b(mov|lea|cmp|test|jmp|jne?|rax|rdi|eax|xmm\d)\b")


if __name__ == "__main__":
    unittest.main()
