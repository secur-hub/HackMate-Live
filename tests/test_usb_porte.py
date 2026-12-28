"""anathema/usb-porte.py: la riga di usbmap.txt per le schede che il caricatore di Anathema non capisce."""
import contextlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live/anathema/usb-porte.py"
spec = importlib.util.spec_from_file_location("usb_porte", SCRIPT)
up = importlib.util.module_from_spec(spec)
spec.loader.exec_module(up)

B85, XHCI = "B85M-E45 (MS-7817)", "0x8086:0x8c31"


def porte(riga: str) -> list[int]:
    dove, lista = riga.split(" ")
    assert dove == "8086:8c31"
    return [int(p.split("=")[0]) for p in lista.split(",")]


class UsbPorte(unittest.TestCase):
    def test_tutte_le_usb3_vere_e_quindici_porte(self):
        r, _ = up.riga(B85, XHCI, set())
        self.assertEqual(porte(r), [1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 16, 17, 20, 21])
        self.assertIn("16=usb3", r)

    def test_mai_una_porta_in_uso(self):
        for uso in ({8}, {8, 7}, {3, 6, 7, 8}):
            r, _ = up.riga(B85, XHCI, uso)
            self.assertEqual(len(porte(r)), 15)
            self.assertLessEqual(uso, set(porte(r)))

    def test_nel_dubbio_niente(self):
        self.assertIsNone(up.riga(B85, XHCI, {5, 6, 7, 8})[0])      # nessuna da togliere
        self.assertIsNone(up.riga(B85, XHCI, {13})[0])              # la tabella non corrisponde a questa scheda
        self.assertIsNone(up.riga("Z170-A", XHCI, set())[0])
        self.assertIsNone(up.riga(B85, "0x8086:0xa12f", set())[0])

    @mock.patch.object(up, "XHCI", "xhci")      # Windows non vuole i due punti nei nomi
    def test_da_sys(self):
        with tempfile.TemporaryDirectory() as t:
            s = Path(t)
            pci = s / "bus/pci/devices" / up.XHCI
            (s / "class/dmi/id").mkdir(parents=True)
            (s / "class/dmi/id/board_name").write_text(B85 + "\n")
            for hub, velocita, figli in (("usb3", "480", ("3-8", "3-8.1", "ep_00")), ("usb4", "5000", ("4-2",))):
                for f in figli:
                    (pci / hub / f).mkdir(parents=True)
                (pci / hub / "speed").write_text(velocita + "\n")
            (pci / "vendor").write_text("0x8086\n")
            (pci / "device").write_text("0x8c31\n")
            self.assertEqual(up.in_uso(s), {8, 17})
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(up.main(s), 0)
                self.assertEqual(up.main(s / "niente"), 1)
            self.assertNotIn(7, porte(out.getvalue().strip()))
            self.assertIn(8, porte(out.getvalue().strip()))


if __name__ == "__main__":
    unittest.main()
