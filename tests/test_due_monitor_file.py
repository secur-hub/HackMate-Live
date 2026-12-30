"""collezione.py della prova «due monitor»: confronto e trapianto su collezioni finte."""
import importlib.util
import plistlib
import struct
import unittest
from pathlib import Path

_s = importlib.util.spec_from_file_location("collezione", Path(__file__).parents[1] / "tools/due-monitor-file/collezione.py")
c = importlib.util.module_from_spec(_s)
_s.loader.exec_module(c)
BASE, PAG = 0xffffff8002000000, 0x4000


def finta(pezzi, libs=None, coda=b""):
    """pezzi: {id: (byte di riempimento, pagine)}"""
    blocco, info = b"", []
    for bid, (b, n) in pezzi.items():
        info.append({"CFBundleIdentifier": bid, "OSBundleLibraries": (libs or {}).get(bid, {}),
                     "_PrelinkExecutableLoadAddr": BASE + len(blocco), "_PrelinkExecutableSize": n * PAG})
        blocco += bytes([b]) * (n * PAG)
    pl = plistlib.dumps({"_PrelinkInfoDictionary": info}) + b"\0"
    blob = blocco + pl + bytes(0x80000 - len(pl)) + coda.ljust(0x2000, b"\0")
    return struct.pack("<8Q", c.MAGIC, BASE, len(blocco), len(blocco), len(pl), 0, 0, len(blob)) + blob


class Prova(unittest.TestCase):
    def test_confronto(self):
        a = c.Collezione(finta({"pci": (1, 1), "hml": (2, 2), "fb": (3, 1)}))
        self.assertEqual(c.confronto(a, a), (True, {}))
        b = c.Collezione(finta({"pci": (1, 1), "hml": (9, 2), "fb": (3, 1)}))
        self.assertEqual(c.confronto(a, b), (True, {"hml": 2 * PAG}))
        z = c.Collezione(finta({"pci": (1, 1), "hml": (2, 2), "fb": (3, 1)}, coda=b"x"))
        self.assertEqual(c.confronto(a, z), (True, {"(fuori dai driver)": 1}))
        lungo = c.Collezione(finta({"pci": (1, 1), "hml": (2, 3), "fb": (3, 1)}))
        self.assertEqual(c.confronto(a, lungo), (False, {"hml": PAG}))

    def test_dettagli(self):
        # un driver con un comando UUID (24 byte dopo l'intestazione): cambia solo quello
        def con(u):
            d = bytearray(finta({"pci": (0, 1)}))
            d[c.TESTA:c.TESTA + 32] = struct.pack("<8I", 0xFEEDFACF, 0x01000007, 3, 11, 1, 24, 0, 0)
            d[c.TESTA + 32:c.TESTA + 56] = struct.pack("<II", 0x1B, 24) + bytes([u]) * 16
            return c.Collezione(bytes(d))
        self.assertEqual(c.dettagli(con(1), con(2), "pci"), "1 tratti; UUID 16")

    def test_trapianto(self):
        libs = {"hml": {"pci": "1"}}
        inst = c.Collezione(finta({"pci": (1, 1), "hml": (2, 2), "audio": (3, 1)}, libs))
        # l'audio diverso non conta: resta quello installato
        cost = c.Collezione(finta({"pci": (1, 1), "hml": (9, 2), "audio": (4, 1)}, libs))
        nuova = c.Collezione(c.trapianta(inst, cost, ["hml"]))
        self.assertEqual(c.confronto(inst, nuova), (True, {"hml": 2 * PAG}))
        self.assertEqual(nuova.driver("hml"), cost.driver("hml"))

    def test_trapianto_rifiutato(self):
        libs = {"hml": {"pci": "1"}}
        inst = c.Collezione(finta({"pci": (1, 1), "hml": (2, 2)}, libs))
        for altra in (finta({"pci": (7, 1), "hml": (9, 2)}, libs),          # dipendenza diversa
                      finta({"pci": (1, 2), "hml": (9, 2)}, libs),          # tutto spostato
                      finta({"pci": (1, 1), "hml": (9, 2)})):               # descrizione diversa
            with self.assertRaises(c.NonVa):
                c.trapianta(inst, c.Collezione(altra), ["hml"])
        with self.assertRaises(c.NonVa):
            c.trapianta(inst, inst, ["manca"])

    def test_rovinata(self):
        buona = finta({"pci": (1, 1)})
        for d in (b"", bytes(100), buona[:-1], b"x" + buona[1:]):
            with self.assertRaises(c.NonVa):
                c.Collezione(d)


if __name__ == "__main__":
    unittest.main()
