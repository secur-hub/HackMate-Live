"""F28b: il codec finto alc233 (NUC8i7 «BE» con l'ALC233 vero, 0x10ec0233) nel simulatore (solo simulatore).

Controlli sui file: il modello alc233 c'è solo se lo si chiede, ha l'ID dell'ALC233, lo stesso coefficiente e bit
dell'ALC235 (Linux alc_fill_eapd_coef), i piedini del NUC8; la prova macOS gli dà il controller 9dc8 del NUC8.
"""
import re
import unittest
from pathlib import Path

TOP = Path(__file__).resolve().parent.parent
SIM = TOP / "tools/simulatore-igpu"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class FakeCodec(unittest.TestCase):
    def setUp(self):
        self.src = read(SIM / "hml-hda-realtek.c")

    def test_model_alc233(self):
        row = re.search(r'\{ "alc233", "Realtek ALC233", (.*?)\},\n', self.src, re.S).group(1)
        self.assertIn("0x10ec0233, 0x00100002, 2, 0x10, 0x0200", row, "ID dell'ALC233, due DAC, coefficiente 0x10 bit 9")
        self.assertIn("FAM_269, 0x80862074, 0x21", row, "famiglia ALC269, sottosistema del NUC8, si ascoltano le cuffie")
        self.assertIn('"21:19", pins_alc235, ARRAY_SIZE(pins_alc235)', row, "piedini del NUC8")

    def test_off_by_default(self):
        self.assertIn('strcmp(s->model_name ? s->model_name : "alc892", models[i].name)', self.src, "di base alc892")
        self.assertIn("alc235, alc225, alc233)", self.src)

    def test_alc235_unchanged(self):
        row = re.search(r'\{ "alc235", "Realtek ALC235", (.*?)\},\n', self.src, re.S).group(1)
        self.assertIn("0x10ec0235, 0x00100002, 2, 0x10, 0x0200", row)


class MacosRun(unittest.TestCase):
    def test_nuc8_controller_for_alc233(self):
        wf = read(TOP / ".github/workflows/prova-igpu-macos.yml")
        self.assertIn("*-realtek:9dc8:alc235*|*-realtek:9dc8:alc233*) PCH=9dc8-nuc8 ;;", wf)
        self.assertIn("alc233 = un NUC8 con l'ALC233 vero", wf)


if __name__ == "__main__":
    unittest.main()
