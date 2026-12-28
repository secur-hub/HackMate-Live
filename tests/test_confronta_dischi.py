"""tools/ricerca-desktop/b85/confronta.py: nella prova del PC B85 gli altri dischi possono cambiare solo nel file NvVars
che il firmware di QEMU ha già creato da solo. Qui una piccola FAT32 finta."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "tools/ricerca-desktop/b85/confronta.py"
sys.path.insert(0, str(TOOL.parent))
import confronta  # noqa: E402

EFI, RIS, LUNG, SETTORI = confronta.EFI, 32, 4, 600
DATI = RIS + 2 * LUNG
FINE = 0x0FFFFFFF


class Disco:
    """La cartella principale nel blocco 2, una cartella EFI nel 3, il file da proteggere nel 4."""

    def __init__(self):
        self.b = bytearray(EFI + (SETTORI + 40) * 512)      # 40 settori dopo la partizione
        boot = bytearray(512)
        for a, n, v in ((11, 2, 512), (13, 1, 1), (14, 2, RIS), (16, 1, 2), (32, 4, SETTORI), (36, 4, LUNG), (44, 4, 2)):
            boot[a:a + n] = v.to_bytes(n, "little")
        self.settore(0, boot)
        for c in (2, 3, 4):
            self.fat(c, FINE)
        self.voce(0, b"EFI        ", 0x10, 3)
        self.settore(DATI + 2, b"config vecchio".ljust(512, b"\0"))

    def settore(self, s, dati):
        self.b[EFI + s * 512:EFI + (s + 1) * 512] = dati

    def fat(self, c, v):
        for copia in range(2):
            p = EFI + (RIS + copia * LUNG) * 512 + c * 4
            self.b[p:p + 4] = v.to_bytes(4, "little")

    def voce(self, i, nome, attr, blocco):
        v = bytearray(nome + bytes([attr]) + bytes(20))
        v[26:28] = blocco.to_bytes(2, "little")
        p = EFI + DATI * 512 + i * 32
        self.b[p:p + 32] = v

    def nvvars(self, blocchi, testo):
        """Come OVMF: nome lungo «NvVars», voce corta, contenuto, contatori."""
        lungo = bytearray(32)
        lungo[0], lungo[11], lungo[13] = 0x41, 0x0F, confronta.somma(confronta.NV)
        p = EFI + DATI * 512
        self.b[p + 32:p + 64] = lungo
        self.voce(2, confronta.NV, 0x20, blocchi[0])
        for c, dopo in zip(blocchi, [*blocchi[1:], FINE]):
            self.fat(c, dopo)
            self.settore(DATI + c - 2, testo.ljust(512, b"\0"))
        self.b[EFI + 512 + 488:EFI + 512 + 496] = len(testo).to_bytes(8, "little")


class Confronta(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def esito(self, rif, dopo=None, orig=None):
        nomi = []
        for nome, disco in (("orig", orig or Disco()), ("rif", rif), ("dopo", dopo)):
            if disco:
                (self.dir / nome).write_bytes(disco.b)
                nomi.append(str(self.dir / nome))
        out = subprocess.run([sys.executable, "-I", str(TOOL), *nomi], capture_output=True, text=True, encoding="utf-8",
                             env={"PYTHONUTF8": "1", "SYSTEMROOT": "C:/Windows"})
        self.assertEqual(out.stderr, "")
        return out.returncode, out.stdout

    def firmware(self, blocchi=(10, 11), testo=b"primo"):
        d = Disco()
        d.nvvars(list(blocchi), testo)
        return d

    def test_firmware_alone(self):
        self.assertEqual(self.esito(self.firmware())[0], 0)

    def test_nvvars_may_change_grow_and_move(self):
        for blocchi in ((10, 11), (10, 11, 12), (20,)):
            rc, out = self.esito(self.firmware(), self.firmware(blocchi, b"secondo giro"))
            self.assertEqual(rc, 0, out)
            self.assertIn("solo NvVars", out)
        self.assertIn("IDENTICO", self.esito(self.firmware(), self.firmware())[1])

    def test_everything_else_is_red(self):
        def contenuto(d):
            d.settore(DATI + 2, b"config nuovo".ljust(512, b"\0"))

        def cartella(d):                    # stesso settore delle voci di NvVars
            d.voce(0, b"EFI        ", 0x10, 5)

        def file_nuovo(d):
            d.voce(5, b"BOOT    LOG", 0x20, 30)

        def fat(d):                         # stesso settore della FAT di NvVars
            d.fat(4, 5)

        def avvio(d):
            d.b[EFI + 60] ^= 1

        def tabella(d):
            d.b[600] ^= 1

        def windows(d):
            d.b[EFI + (SETTORI + 3) * 512] ^= 1

        def libero(d):
            d.settore(DATI + 100, b"x" * 512)

        def sopra(d):                       # NvVars finito nei blocchi di un altro file
            d.nvvars([4], b"sopra")
        for cambia in (contenuto, cartella, file_nuovo, fat, avvio, tabella, windows, libero, sopra):
            dopo = self.firmware(testo=b"secondo giro")
            cambia(dopo)
            rc, out = self.esito(self.firmware(), dopo)
            self.assertEqual(rc, 1, cambia.__name__ + out)
            self.assertIn("ROSSO", out)

    def test_nvvars_is_no_excuse_where_the_firmware_did_not_write_it(self):
        self.assertEqual(self.esito(Disco(), self.firmware())[0], 1)
        self.assertEqual(self.esito(Disco(), Disco())[0], 0)


if __name__ == "__main__":
    unittest.main()
