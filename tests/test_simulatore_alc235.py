"""F22: l'ALC235 del NUC8 nel simulatore: il codec finto alc235, il controller 9dc8 del NUC8 e le prove che li usano.

Controlli sui file, senza QEMU: il modello alc235 ha i numeri del NUC8 vero, i modelli da fisso restano come prima.
"""
import re
import struct
import unittest
from pathlib import Path

TOP = Path(__file__).resolve().parent.parent
SIM = TOP / "tools/simulatore-igpu"

# PinConfigurations che macOS mostra sul NUC8 vero (AppleALC, layout 7): solo numeri del codec
NUC8_PIN_CONFIGURATIONS = ("2001a69000000040f0111141f01111413010a700f0111141f011114101009040f011114110102102"
                           "e0005628")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class NucPinConfigurations(unittest.TestCase):
    """Le configurazioni dei piedini del modello alc235 vengono da quelle del NUC8 vero."""

    def words(self) -> list[int]:
        raw = bytes.fromhex(NUC8_PIN_CONFIGURATIONS)
        return [struct.unpack("<I", raw[i:i + 4])[0] for i in range(0, len(raw), 4)]

    def test_decoded(self):
        w = self.words()
        self.assertEqual(len(w), 11)
        dmic, jack_mic, hp = 0x90A60120, 0x00A71030, 0x02211010
        self.assertEqual((w[0], w[4], w[9]), (dmic, jack_mic, hp))
        # microfono interno: fisso (bit 31:30 = 2), interno (29:28 = 1), microfono (0xa), collegamento digitale (6)
        self.assertEqual((dmic >> 30, (dmic >> 28) & 3, (dmic >> 20) & 0xF, (dmic >> 16) & 0xF), (2, 1, 0xA, 6))
        # presa combinata: presa (0), microfono, nera
        self.assertEqual((jack_mic >> 30, (jack_mic >> 20) & 0xF, (jack_mic >> 12) & 0xF), (0, 0xA, 1))
        # cuffie: presa davanti (0x02), cuffie (2), 1/8" (1)
        self.assertEqual(((hp >> 24) & 0x3F, (hp >> 20) & 0xF, (hp >> 16) & 0xF), (0x02, 2, 1))
        self.assertEqual(sum(1 for x in w if x == 0x411111F0), 5, "cinque piedini non collegati")

    def test_same_numbers_in_the_fake_codec(self):
        src = read(SIM / "hml-hda-realtek.c")
        table = re.search(r"pins_alc235\[\] = \{(.*?)\};", src, re.S).group(1)
        pins = {int(n, 16): v for n, v in re.findall(r"\{ (0x[0-9a-f]{2}), (0x[0-9a-f]{8}|NC) \}", table)}
        self.assertEqual(sorted(pins), [0x12, 0x13, 0x14, 0x18, 0x19, 0x1A, 0x1B, 0x1D, 0x1E, 0x21])
        self.assertEqual((pins[0x12], pins[0x19], pins[0x21], pins[0x13], pins[0x1D]),
                         ("0x90a60120", "0x00a71030", "0x02211010", "0x40000000", "0x40900001"))
        for nid in (0x14, 0x18, 0x1A, 0x1B, 0x1E):
            self.assertEqual(pins[nid], "NC", hex(nid))


class FakeCodec(unittest.TestCase):
    def test_model_alc235(self):
        src = read(SIM / "hml-hda-realtek.c")
        row = re.search(r'\{ "alc235", "Realtek ALC235", (.*?)\s*\},\n\};', src, re.S).group(1)
        self.assertIn("0x10ec0235, 0x00100002, 2, 0x10, 0x0200", row, "ID, revisione del NUC8, due DAC, coefficiente")
        self.assertIn("FAM_269, 0x80862074, 0x21", row, "famiglia ALC269, sottosistema del NUC8, si ascoltano le cuffie")
        self.assertIn('"21:19"', row, "cuffia con microfono infilata di base")
        self.assertIn('DEFINE_PROP_BOOL("muto-coef10"', src)
        self.assertIn("REGISTRAZIONE: flusso", src, "una riga quando macOS apre un microfono")

    def test_desktop_models_unchanged(self):
        """I modelli di H restano quelli: stessi numeri, la stessa presa ascoltata (0x14) e le stesse prese ("14")."""
        src = read(SIM / "hml-hda-realtek.c")
        for line in ('{ "alc892", "Realtek ALC892", 0x10ec0892, 0x00100302, 4, 7, 0x0020, 0x0000, CFG_SEI },',
                     '{ "alc887", "Realtek ALC887-VD", 0x10ec0887, 0x00100302, 4, -1, 0, 0x0030, CFG_TRE },',
                     '{ "alc1220", "Realtek ALC1220", 0x10ec1220, 0x00100003, 4, 7, 0x0002, 0x0000, CFG_SEI },'):
            self.assertIn(line, src)
        self.assertIn('s->m->def_jacks ? s->m->def_jacks : "14"', src)
        self.assertIn("s->m->def_out ? s->m->def_out : 0x14", src)
        self.assertIn("return s->m->ssid ? s->m->ssid : 0x1458a182;", src)

    def test_nuc8_controller(self):
        src = read(SIM / "hml-hda.c")
        self.assertIn("id_9dc8_nuc8[4] = { 0x9dc8, 0x30, 0x8086, 0x2074 }", src)
        self.assertIn('"hml-hda-9dc8-nuc8"', src)
        self.assertIn("id_9dc8[4] = { 0x9dc8, 0x30, 0, 0 }", src, "il 9dc8 di prima resta con il sottosistema di QEMU")


class Workflows(unittest.TestCase):
    def test_macos_run_uses_the_nuc8_controller(self):
        wf = read(TOP / ".github/workflows/prova-igpu-macos.yml")
        self.assertIn("*-realtek:9dc8:alc235*) PCH=9dc8-nuc8", wf)
        self.assertIn("-device hml-hda-$PCH,id=hda,addr=1b.0", wf)
        self.assertIn("alc1220, alc235;", wf)

    def test_linux_run_has_alc235(self):
        wf = read(TOP / ".github/workflows/prova-simulatore-linux.yml")
        self.assertIn("alc235) o=modello=alc235,muto-coef10=on; c=9dc8-nuc8", wf)
        self.assertIn("vendor-id=0x10ec0269; c=9dc8-nuc8", wf, "con l'ID dell'ALC269 Linux non spegne il bit")
        self.assertIn("*-muto) atteso=muto", wf)
        self.assertIn("snd_hda_codec_alc269", read(SIM / "crea-sistema-prova.sh"))


if __name__ == "__main__":
    unittest.main()
