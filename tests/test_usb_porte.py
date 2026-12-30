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

    def test_z270_tutte_le_prese(self):
        z = "0x8086:0xa2af"
        r, _ = up.riga("PRIME Z270-P", z, {9, 10})
        self.assertEqual(r, "8086:a2af 1=usb3,5=usb3,6=usb3,7=usb3,8=usb3,9,10,11,12,17=usb3,21=usb3,22=usb3,23=usb3,24=usb3")
        self.assertIsNone(up.riga("PRIME Z270-P", z, {2})[0], "qualcosa in una porta che la mappa non conosce")
        for scheda, xhci in (("PRIME Z270-P", "0x8086:0xa12f"), ("PRIME Z270-P", XHCI), ("PRIME Z270-PLUS", z),
                             ("PRIME Z270-A", z), ("PRIME Z270M-PLUS", z), (B85, z), ("", z)):
            self.assertIsNone(up.riga(scheda, xhci, {9})[0], (scheda, xhci))

    @mock.patch.object(up, "XHCI", "xhci")
    def test_z270_da_sys(self):
        """Sedici porte USB 2: la prima USB 3 è la 17, non la 16."""
        with tempfile.TemporaryDirectory() as t:
            s, pci = Path(t), Path(t) / "bus/pci/devices" / up.XHCI
            (s / "class/dmi/id").mkdir(parents=True)
            (s / "class/dmi/id/board_name").write_text("PRIME Z270-P\n")
            for bus, velocita, porte in ((1, "480", (9, 10)), (2, "5000", (1, 5))):
                for p in porte:
                    (pci / f"usb{bus}/{bus}-{p}").mkdir(parents=True)
                (pci / f"usb{bus}/speed").write_text(velocita + "\n")
            (pci / "vendor").write_text("0x8086\n")
            for device, esce in (("0xa2af", 0), ("0xa12f", 1)):
                (pci / "device").write_text(device + "\n")
                out = io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(up.main(s), esce)
                self.assertEqual(out.getvalue().startswith("8086:a2af 1=usb3,5=usb3,"), not esce, out.getvalue())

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
