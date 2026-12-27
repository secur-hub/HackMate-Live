"""F24: il codec finto alc225 (Latitude 5285) nel simulatore e la rete USB nella prova macOS (solo simulatore).

Controlli sui file: il modello alc225 ha l'ID, il coefficiente e le prese giuste, la prova macOS sa mettere un adattatore
USB RTL8153 con HML_RETE=wifi e guarda i driver da portatile, itlwm e la riga del coefficiente.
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

    def test_model_alc225(self):
        row = re.search(r'\{ "alc225", "Realtek ALC225", (.*?)\},\n', self.src, re.S).group(1)
        self.assertIn("0x10ec0225, 0x00100002, 2, 0x10, 0x0200", row, "ID, due DAC, coefficiente 0x10 bit 9 come Linux")
        self.assertIn("FAM_269, 0x10280000, 0x14", row, "famiglia ALC269, sottosistema Dell, si ascoltano gli altoparlanti")
        self.assertIn('"14", pins_alc225, ARRAY_SIZE(pins_alc225)', row)

    def test_latitude_pins(self):
        table = re.search(r"pins_alc225\[\] = \{(.*?)\};", self.src, re.S).group(1)
        pins = {int(n, 16): v for n, v in re.findall(r"\{ (0x[0-9a-f]{2}), (0x[0-9a-f]{8}|NC) \}", table)}
        self.assertEqual(sorted(pins), [0x12, 0x13, 0x14, 0x18, 0x19, 0x1A, 0x1B, 0x1D, 0x1E, 0x21])
        spk, hp, dmic = int(pins[0x14], 16), int(pins[0x21], 16), int(pins[0x12], 16)
        self.assertEqual((spk >> 30, (spk >> 20) & 0xF), (2, 1), "altoparlante fisso interno")
        self.assertEqual((hp >> 30, (hp >> 20) & 0xF), (0, 2), "cuffie in una presa")
        self.assertEqual(((dmic >> 20) & 0xF, dmic), (0xA, 0xB7A60130), "microfono digitale dei Dell con ALC225 (Linux)")
        self.assertEqual(pins[0x19], "NC", "la presa combinata il BIOS dei Dell non la dichiara")

    def test_the_nuc8_model_did_not_change(self):
        row = re.search(r'\{ "alc235", "Realtek ALC235", (.*?)\},\n', self.src, re.S).group(1)
        self.assertIn('"21:19", pins_alc235, ARRAY_SIZE(pins_alc235)', row)
        self.assertIn("for (size_t i = 0; i < s->m->npins; i++)", self.src, "build_269 takes the pins of the model")


class MacosRun(unittest.TestCase):
    def setUp(self):
        self.wf = read(TOP / ".github/workflows/prova-igpu-macos.yml")

    def test_usb_network(self):
        self.assertIn("options: [\"false\", \"true\", realtek, killer, usb", self.wf)   # F27b: più wifi9560
        self.assertIn("github.event.inputs.rete == 'usb' || github.event.inputs.rete == 'wifi9560') && 'wifi'", self.wf)
        self.assertIn('[ "$RETE" = wifi ] && NET="-netdev user,id=n0 -device usb-rtl8153,bus=xhci.0,port=2,netdev=n0', self.wf)
        self.assertIn('[ "$RETE" = wifi ] || [ "$CHIPSET" = a2f0 ]', self.wf, "the Anthem QEMU, which has usb-rtl8153")

    def test_laptop_lines_in_the_report(self):
        self.assertIn("AnathemaPlatform|AnathemaBattery", self.wf)
        self.assertIn('grep -a "coefficient 0x" serial.log', self.wf)
        self.assertIn("itlwm nella collezione", self.wf)

    def test_codec_option_documented(self):
        self.assertIn("alc225 = il codec del Latitude 5285", self.wf)


if __name__ == "__main__":
    unittest.main()
