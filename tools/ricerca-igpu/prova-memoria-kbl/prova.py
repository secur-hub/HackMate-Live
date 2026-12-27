#!/usr/bin/env python3
"""Prova di memoria-kbl.py su driver finti: un programma in C compilato in tre modi e pezzi in assembly, uno per caso.

    python3 prova.py ["python3 -m ziglang cc -target x86_64-macos.13.0"]

Il confronto non si fida del programma provato: lo stesso sorgente compilato con i numeri nuovi deve dare gli stessi byte.
"""
import importlib.util
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

QUI = Path(__file__).resolve().parent
ZIG = shlex.split(sys.argv.pop(1)) if len(sys.argv) > 1 and "zig" in sys.argv[1] else None
spec = importlib.util.spec_from_file_location("memoria_kbl", QUI.parent / "memoria-kbl.py")
mk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mk)
VECCHI, NUOVI = (0x02200000, 0), (0x01300000, 0x00900000)


def compila(sorgente, *opzioni):
    """Il file .dylib (niente librerie: il codice non chiama nessuno)."""
    with tempfile.TemporaryDirectory() as t:
        o, lib = Path(t) / "f.o", Path(t) / "f.dylib"
        cc = [*ZIG, "-fno-sanitize=all"] if ZIG else ["clang", "-target", "x86_64-apple-macos13"]
        subprocess.run([*cc, *opzioni, "-fno-stack-protector", "-c", str(sorgente), "-o", str(o)], check=True)
        tbd = str(QUI.parent / "prova-kernel-campo" / "finta.tbd")
        if ZIG:
            com = [*ZIG, "-shared", "-nostdlib", str(o), tbd, "-o", str(lib)]
        else:
            com = ["lld", "-flavor", "darwin", "-arch", "x86_64", "-dylib", "-platform_version", "macos", "13.0", "13.0",
                   "-no_fixup_chains", "-o", str(lib), str(o), tbd]
        subprocess.run(com, check=True)
        return lib.read_bytes()


def assembla(codice, dati=""):
    with tempfile.TemporaryDirectory() as t:
        s = Path(t) / "f.s"
        s.write_text(f".text\n.globl _riempi\n.p2align 4\n_riempi:\n{codice}\n ret\n.globl _dopo\n.p2align 4\n_dopo:\n"
                     f" movl $0x59160000, %eax\n ret\n{dati}\n.zerofill __DATA,__bss,_tab,1024,4\n"
                     ".subsections_via_symbols\n")
        return compila(s)


def q(a, b):
    return b << 32 | a


def voce(pos, ident, stolen, fbmem, reg="rax"):
    """La forma del driver vero: numeri a 64 bit in un registro, e da lì in memoria."""
    r = []
    for off, v in ((0, ident), (0x10, q(0x03030301, stolen)), (0x18, q(fbmem, 0x60000000))):
        r += [f" movabsq ${v:#x}, %{reg}", f" movq %{reg}, _tab+{pos + off}(%rip)"]
    return "\n".join(r)


def gira(d, stolen=19, fbmem=9):
    righe = []
    return mk.correggi(d, stolen, fbmem, righe.append), "\n".join(righe)


# due voci con gli stessi numeri: ogni numero sta nel file una volta sola
def insieme(stolen, fbmem):
    return (f" movabsq ${q(0x03030301, stolen):#x}, %rcx\n movabsq ${q(fbmem, 0x60000000):#x}, %rdx\n"
            " movl $0x59160000, %eax\n movq %rax, _tab(%rip)\n movq %rcx, _tab+0x10(%rip)\n movq %rdx, _tab+0x18(%rip)\n"
            " movl $0x591e0000, %eax\n movq %rax, _tab+0x100(%rip)\n movq %rcx, _tab+0x110(%rip)\n"
            " movq %rdx, _tab+0x118(%rip)")


COSTANTI = (" movl $0x59160000, %eax\n movq %rax, _tab(%rip)\n movaps _num(%rip), %xmm0\n leaq _tab(%rip), %rcx\n"
            " movaps %xmm0, 0x10(%rcx)")


def costante(stolen, fbmem):
    return (".section __TEXT,__literal16,16byte_literals\n.p2align 4\n_num:\n"
            f" .long 0x03030301, {stolen:#x}, {fbmem:#x}, 0x60000000\n")


class Memoria(unittest.TestCase):
    def test_compilato(self):
        for liv in ("-O1", "-O2", "-O3", "-Os"):
            with self.subTest(liv):
                d = compila(QUI / "finto.c", liv)
                atteso = compila(QUI / "finto.c", liv, "-DSTOLEN=0x01300000u", "-DFBMEM=0x00900000u")
                try:
                    out, testo = gira(d)
                except mk.Errore as e:
                    self.fail(f"{liv}: {e}")
                self.assertIn("stolen: da 34 a 19 MB", testo)
                if "RESTA" in testo:                             # lo zero non era un numero scritto nel file
                    atteso = compila(QUI / "finto.c", liv, "-DSTOLEN=0x01300000u")
                self.assertEqual(self.senza_uuid(out), self.senza_uuid(atteso))

    def test_non_ottimizzato(self):
        """A -O0 la voce passa dalla pila e da memcpy: non la si segue, e allora ci si ferma."""
        self.rifiuta(compila(QUI / "finto.c", "-O0"), "trovata 0 volte")

    @staticmethod
    def senza_uuid(d):
        """Il codice e i dati, senza UUID, simboli e firma."""
        drv = mk.Driver(d)
        return [(va, n, c, d[f:f + n] if f is not None else None) for va, n, f, c in drv.sezioni]

    def uguali(self, sorgente, prima=VECCHI, dopo=NUOVI):
        d = sorgente(*prima)
        out, testo = gira(d)
        self.assertEqual(self.senza_uuid(out), self.senza_uuid(sorgente(*dopo)))
        return testo

    def test_da_sola(self):
        testo = self.uguali(lambda s, f: assembla(voce(0, 0x59160000, s, f) + "\n"
                                                  + voce(0x100, 0x591E0000, 0x02200000, 0, "rcx")))
        self.assertIn("memoria chiesta in tutto: 29 MB", testo)
        self.assertNotIn("insieme", testo)
        self.assertIn("byte cambiati nel file: 3", testo)

    def test_insieme_a_un_altra_piattaforma(self):
        testo = self.uguali(lambda s, f: assembla(insieme(s, f)))
        self.assertEqual(testo.count("insieme a 0x591e0000"), 2)

    def test_da_una_costante(self):
        self.uguali(lambda s, f: assembla(COSTANTI, costante(s, f)))

    def test_tabella_gia_pronta(self):
        testo = self.uguali(lambda s, f: assembla(" nop", ".data\n.p2align 4\n_v:\n .long 0x59160000, 0, 0, 0\n"
                                                          f" .long 0x03030301, {s:#x}, {f:#x}, 0x60000000\n"))
        self.assertIn("già pronta nel file", testo)

    def test_fbmem_da_un_registro_azzerato(self):
        def s(st, fb):
            return assembla(f" movl $0x59160000, %eax\n movq %rax, _tab(%rip)\n movabsq ${q(0x03030301, st):#x}, %rax\n"
                            " movq %rax, _tab+0x10(%rip)\n xorl %ecx, %ecx\n movl %ecx, _tab+0x18(%rip)\n"
                            " movl $0x60000000, _tab+0x1c(%rip)")
        testo = self.uguali(s, dopo=(NUOVI[0], 0))
        self.assertIn("fbmem: RESTA 0 MB", testo)
        self.assertIn("in tutto: 20 MB", testo)

    def rifiuta(self, d, perche, **k):
        with self.assertRaisesRegex(mk.Errore, perche):
            gira(d, **k)

    def test_numero_usato_altrove(self):
        self.rifiuta(assembla(voce(0, 0x59160000, *VECCHI) + f"\n movabsq ${q(0x03030301, VECCHI[0]):#x}, %rcx\n"
                              " movq %rcx, _tab+0x10(%rip)\n movq %rcx, _tab+0x200(%rip)"), "fuori dalla tabella")
        self.rifiuta(assembla(voce(0, 0x59160000, *VECCHI) + f"\n movabsq ${q(0x03030301, VECCHI[0]):#x}, %rcx\n"
                              " movq %rcx, _tab+0x10(%rip)\n addq %rcx, %rdx"), "altra istruzione")

    def test_costante_usata_altrove(self):
        d = assembla(COSTANTI, costante(*VECCHI) + ".text\n.globl _altra\n.p2align 4\n_altra:\n movaps _num(%rip), %xmm3\n ret")
        self.rifiuta(d, "altro codice")

    def test_driver_diverso(self):
        self.rifiuta(assembla(voce(0, 0x59160000, 0x02600000, 0)), "trovata 0 volte")
        self.rifiuta(assembla(voce(0, 0x59160000, 0x02200000, 0x00600000)), "trovata 0 volte")
        self.rifiuta(assembla(voce(0, 0x591B0000, *VECCHI)), "trovata 0 volte")
        self.rifiuta(assembla(voce(0, 0x59160000, *VECCHI) + "\n" + voce(0x100, 0x59160000, *VECCHI)), "trovata 2 volte")
        # un valore che dipende da un salto non si può sapere
        self.rifiuta(assembla(f" movl $0x59160000, %eax\n movabsq ${q(0x03030301, VECCHI[0]):#x}, %rcx\n testl %edi, %edi\n"
                              " je 1f\n incq %rcx\n1:\n movq %rax, _tab(%rip)\n movq %rcx, _tab+0x10(%rip)\n"), "trovata 0 volte")

    def test_file_sbagliato(self):
        self.rifiuta(b"", "Mach-O")
        self.rifiuta(b"\x7fELF" + bytes(100), "Mach-O")

    def test_due_volte(self):
        out, _ = gira(assembla(voce(0, 0x59160000, *VECCHI)))
        self.rifiuta(out, "già corretto")

    def test_valori(self):
        d = assembla(voce(0, 0x59160000, *VECCHI))
        self.rifiuta(d, "non accettati", stolen=0)
        self.rifiuta(d, "non accettati", stolen=64)

    def test_programma(self):
        """Dalla riga di comando: se sbaglia il file resta com'è, con --guarda pure."""
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "driver"
            d, male = assembla(voce(0, 0x59160000, *VECCHI)), assembla(voce(0, 0x591B0000, *VECCHI))
            prog = [sys.executable, "-I", str(QUI.parent / "memoria-kbl.py"), str(p)]
            p.write_bytes(male)
            self.assertNotEqual(subprocess.run(prog, capture_output=True).returncode, 0)
            self.assertEqual(p.read_bytes(), male)
            p.write_bytes(d)
            self.assertEqual(subprocess.run([*prog, "--guarda"], capture_output=True).returncode, 0)
            self.assertEqual(p.read_bytes(), d)
            self.assertEqual(subprocess.run(prog, capture_output=True).returncode, 0)
            self.assertEqual(p.read_bytes(), gira(d)[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
