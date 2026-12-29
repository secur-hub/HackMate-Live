"""tools/ricerca-igpu/due-monitor.py: hwRegsNeedUpdate always answers yes, on drivers written here (nothing from Apple)."""
import importlib.util
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
QUI = REPO / "tools/ricerca-igpu/due-monitor.py"
spec = importlib.util.spec_from_file_location("due_monitor", QUI)
dm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dm)

VA, PRIMA = 0x1000, 32
FUNZIONE = bytes.fromhex("554889e54157415641554154534881ec88000000") + b"\x90" * 20


def driver(nomi=(dm.NOME,), lunga=len(FUNZIONE), riloca=(), codice=True, cpu=0x01000007) -> bytes:
    """A Mach-O kext with one code section: 32 bytes of another function, ours, another one after."""
    testo = b"\xcc" * PRIMA + FUNZIONE[:lunga] + b"\xc3" * 16
    simboli = [(b"_prima", VA)] + [(n, VA + PRIMA) for n in nomi] + [(b"_dopo", VA + PRIMA + lunga)]
    if len(nomi) > 1:
        simboli[2] = (nomi[1], VA + 8)
    parole, tabella = b"\0", b""
    for n, v in simboli:
        tabella += struct.pack("<IBBHQ", len(parole), 0x0F, 1, 0, v)
        parole += n + b"\0"
    tabella += struct.pack("<IBBHQ", 0, 0x01, 0, 0, 0)          # undefined
    inizio = 32 + 152 + 24 + 80
    rel = b"".join(struct.pack("<iI", r, 0) for r in riloca)
    dove_r = inizio + len(testo)
    dove_s = dove_r + len(rel)
    seg = struct.pack("<II16s4Q4I", 0x19, 152, b"__TEXT", VA, len(testo), inizio, len(testo), 7, 5, 1, 0)
    seg += struct.pack("<16s16sQQ8I", b"__text", b"__TEXT", VA, len(testo), inizio, 0, 0, 0, 0x80000400 if codice else 0, 0, 0, 0)
    sym = struct.pack("<6I", 2, 24, dove_s, len(simboli) + 1, dove_s + len(tabella), len(parole))
    dys = struct.pack("<20I", 0xB, 80, *[0] * 14, dove_r, len(riloca), 0, 0)
    testa = struct.pack("<8I", 0xFEEDFACF, cpu, 3, 11, 3, len(seg + sym + dys), 0, 0)
    out = testa + seg + sym + dys + testo + rel + tabella + parole
    assert out[inizio:dove_r] == testo
    return out


class DueMonitor(unittest.TestCase):
    def test_only_the_start_of_that_function_changes(self):
        d = driver(riloca=(0, PRIMA + 8, PRIMA - 12))
        i = dm.posto(d)
        self.assertEqual(d[i:i + len(FUNZIONE)], FUNZIONE)
        self.assertEqual(dm.stato(d), "originale")
        c = dm.corretto(d)
        self.assertEqual((dm.stato(c), len(c)), ("corretto", len(d)))
        self.assertEqual(c[i:i + 6], bytes.fromhex("b801000000c3"), "mov eax, 1; ret")
        self.assertEqual((c[:i], c[i + 6:]), (d[:i], d[i + 6:]))
        self.assertEqual(dm.corretto(c), c, "twice is the same")

    def test_anything_else_is_left_alone(self):
        for che, d in (("no function", driver(nomi=())), ("two", driver(nomi=(dm.NOME, dm.NOME))),
                       ("older signature", driver(nomi=(dm.NOME.split(b"EPK")[0] + b"E",))), ("too short", driver(lunga=5)),
                       ("relocated", driver(riloca=(PRIMA + 2,))), ("relocated across", driver(riloca=(PRIMA - 4,))),
                       ("not code", driver(codice=False)),
                       ("arm64", driver(cpu=0x0100000C)), ("cut", driver()[:200]), ("empty", b""), ("text", b"ciao" * 30)):
            with self.subTest(che), self.assertRaises(dm.Sconosciuto):
                dm.corretto(d)

    def test_the_program(self):
        def lancia(*a):
            return subprocess.run([sys.executable, "-I", str(QUI), *map(str, a)], capture_output=True).returncode
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "d"
            f.write_bytes(driver())
            self.assertEqual(lancia("correggi", f), 0)
            self.assertEqual(f.read_bytes(), dm.corretto(driver()))
            strano = driver(nomi=())
            f.write_bytes(strano)
            self.assertEqual((lancia("correggi", f), f.read_bytes()), (4, strano))
            self.assertEqual((lancia("correggi", Path(t) / "manca"), lancia()), (1, 2))

    def test_off_by_default_and_only_for_desktops(self):
        script = (REPO / "tools/ricerca-igpu/chiavetta-intel.sh").read_text(encoding="utf-8")
        a = script.index('if [ "${HML_DUE_MONITOR:-0}" = 1 ]; then')
        pezzo = script[a:script.index("\nfi\n", a) + 4]
        self.assertGreater(script.index('log "HMLGraficaIntel"'), a, "before the collection is made")
        for chi, env, codice in (("off", {}, 0), ("desktop", {"HML_DUE_MONITOR": "1", "MODELLO": "skl", "PORTATILE": "0"}, 7),
                                 ("nuc8", {"HML_DUE_MONITOR": "1", "MODELLO": "cfl", "PORTATILE": "0"}, 3),
                                 ("laptop", {"HML_DUE_MONITOR": "1", "MODELLO": "skl", "PORTATILE": "1"}, 3)):
            testa = "set -euo pipefail; log() { :; }; python3() { exit 7; }; RICERCA=r W=w FB=f\n"
            testa += "".join(f"{k}={v}\n" for k, v in env.items())
            r = subprocess.run([shutil.which("bash")], input=(testa + pezzo).encode(), capture_output=True)
            self.assertEqual(r.returncode, codice, chi + r.stderr.decode(errors="replace"))


if __name__ == "__main__":
    unittest.main()
