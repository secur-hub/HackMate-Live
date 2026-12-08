"""Test delle funzioni di sistema usate dalla procedura guidata (hmlsys).

Non richiedono root né hardware: lavorano su testi e file di prova.
Esecuzione: python3 -m unittest discover -s tests
"""

import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))
_TMP = tempfile.mkdtemp(prefix="hml-test-")
os.environ["HML_RUN"] = _TMP
os.environ["HML_GUIDE_LOG"] = os.path.join(_TMP, "guide.log")

import hmlsys as hs  # noqa: E402

SCAN = (
    "bssid / frequency / signal level / flags / ssid\n"
    "aa:bb:cc:dd:ee:01\t5180\t-48\t[WPA2-PSK-CCMP][ESS]\tCasa-Rossi\n"
    "aa:bb:cc:dd:ee:02\t2437\t-70\t[WPA2-PSK-CCMP][ESS]\tCasa-Rossi\n"
    "aa:bb:cc:dd:ee:03\t2412\t-80\t[ESS]\tBar [Centrale]\n"
    "aa:bb:cc:dd:ee:04\t5200\t-66\t[WPA2-EAP-CCMP][ESS]\teduroam\n"
    "aa:bb:cc:dd:ee:05\t5500\t-60\t[WPA3-SAE-CCMP][ESS]\tSolo WPA3\n"
    "aa:bb:cc:dd:ee:06\t2462\t-61\t[WPA2-PSK+SAE-CCMP][ESS]\tMista\n"
    "aa:bb:cc:dd:ee:07\t2462\t-90\t[WEP][ESS]\tVecchia\n"
    "aa:bb:cc:dd:ee:08\t2462\t-55\t[WPA2-PSK-CCMP][ESS]\t\n"
    "aa:bb:cc:dd:ee:09\t2462\t-58\t[WPA2-PSK-CCMP][ESS]\tCaff\\xc3\\xa8\n"
    "riga non valida\n"
)


class ScanResults(unittest.TestCase):
    def setUp(self):
        self.nets = hs.parse_scan_results(SCAN)
        self.by = {n["ssid"]: n for n in self.nets}

    def test_dedup_keeps_strongest(self):
        self.assertEqual(self.by["Casa-Rossi"]["signal"], -48)
        self.assertEqual(sum(1 for n in self.nets if n["ssid"] == "Casa-Rossi"), 1)

    def test_sorted_by_signal(self):
        signals = [n["signal"] for n in self.nets]
        self.assertEqual(signals, sorted(signals, reverse=True))

    def test_security_kinds(self):
        self.assertEqual(self.by["Casa-Rossi"]["security"], "psk")
        self.assertEqual(self.by["Bar [Centrale]"]["security"], "open")
        self.assertEqual(self.by["eduroam"]["security"], "eap")
        self.assertEqual(self.by["Solo WPA3"]["security"], "sae")
        self.assertEqual(self.by["Mista"]["security"], "psk")
        self.assertEqual(self.by["Vecchia"]["security"], "wep")

    def test_hidden_and_garbage_skipped(self):
        self.assertNotIn("", self.by)
        self.assertEqual(len(self.nets), 7)

    def test_utf8_ssid_decoded(self):
        self.assertIn("Caffè", self.by)

    def test_empty(self):
        self.assertEqual(hs.parse_scan_results(""), [])


class Misc(unittest.TestCase):
    def test_signal_bars(self):
        self.assertEqual([hs.signal_bars(d) for d in (-40, -60, -70, -85)], [4, 3, 2, 1])

    def test_human_size(self):
        self.assertEqual(hs.human_size(31_000_000_000), "31 GB")
        self.assertEqual(hs.human_size(512_000_000), "512 MB")
        self.assertEqual(hs.human_size(2_000_000_000_000), "2,0 TB")

    def test_psk_derivation_matches_wpa_passphrase(self):
        # Vettore di prova di IEEE 802.11i (H.4.3): passphrase "password", SSID "IEEE".
        psk = hashlib.pbkdf2_hmac("sha1", b"password", b"IEEE", 4096, 32).hex()
        self.assertEqual(psk, "f42c6fc52df0ebef9ebb4b90b38a5f902e83fe1b135a70e23aed762e9710a12e")

    def test_wifi_connect_rejects_bad_input_without_touching_system(self):
        ok, msg = hs.wifi_connect("wlan-inesistente", "Rete", "corta", "psk")
        self.assertFalse(ok)
        self.assertIn("8 a 63", msg)
        ok, msg = hs.wifi_connect("wlan-inesistente", "eduroam", "x", "eap")
        self.assertFalse(ok)

    def test_describe_contents(self):
        boot = {"boot": True, "parts": []}
        self.assertIn("HackMate-Live", hs.describe_contents(boot))
        empty = {"boot": False, "parts": []}
        self.assertIn("vuota", hs.describe_contents(empty))
        data = {"boot": False, "parts": [{"name": "sdb1", "label": "FOTO", "fstype": "exfat", "size": 10**10}]}
        self.assertIn("«FOTO»", hs.describe_contents(data))

    def test_detach_refuses_paths(self):
        self.assertFalse(hs.detach_disk(""))
        self.assertFalse(hs.detach_disk("../sda"))

    def test_state_roundtrip(self):
        hs.save_state({"step": 3, "target": {"dev": "/dev/sdb"}})
        self.assertEqual(hs.load_state()["target"]["dev"], "/dev/sdb")

    def test_state_garbage_is_empty(self):
        hs.STATE.write_text("{non json")
        self.assertEqual(hs.load_state(), {})

    def test_keymaps_unique(self):
        codes = [c for c, _ in hs.KEYMAPS]
        self.assertEqual(len(codes), len(set(codes)))
        self.assertEqual(codes[0], "it")

    def test_mode_defaults_to_media(self):
        (hs.RUN / "mode").unlink(missing_ok=True)
        self.assertEqual(hs.live_mode(), "media")



class StambhaStick(unittest.TestCase):
    """Riconoscimento di una chiavetta preparata da Stambha, senza dischi veri:
    'mount' viene sostituito da una funzione che riempie il punto di montaggio."""

    def setUp(self):
        self.mounted = []
        self.contents = {}
        self._saved = (hs.run, hs.usb_disks)

        def fake_run(cmd, timeout=None, **kw):
            if cmd[0] == "mount":
                part, mnt = cmd[-2], Path(cmd[-1])
                files = self.contents.get(part)
                if files is None:
                    return 32, "mount: wrong fs type"
                self.mounted.append(part)
                for rel in files:
                    f = mnt / rel
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_text("x")
                return 0, ""
            if cmd[0] == "umount":
                import shutil
                for child in Path(cmd[-1]).iterdir():
                    shutil.rmtree(child) if child.is_dir() else child.unlink()
                return 0, ""
            return 0, ""

        hs.run = fake_run

    def tearDown(self):
        hs.run, hs.usb_disks = self._saved

    def _disks(self, *disks):
        hs.usb_disks = lambda: [
            {"name": name, "parts": [{"name": pn, "fstype": fs} for pn, fs in parts]}
            for name, parts in disks
        ]

    def test_complete_stick(self):
        self._disks(("sdb", [("sdb1", "vfat"), ("sdb2", "")]))
        self.contents["/dev/sdb1"] = ["EFI/stela/stela.cfg", "EFI/BOOT/BOOTX64.EFI"]
        res = hs.verify_stambha_stick("sdb")
        self.assertEqual(res, {"found": True, "part": "/dev/sdb1", "boot": True, "config": True})

    def test_incomplete_stick(self):
        self._disks(("sdb", [("sdb1", "vfat")]))
        self.contents["/dev/sdb1"] = ["EFI/stela/boot.log"]
        res = hs.verify_stambha_stick("sdb")
        self.assertTrue(res["found"])
        self.assertFalse(res["boot"])
        self.assertFalse(res["config"])

    def test_other_sticks_are_not_stambha(self):
        # Una chiavetta di HackMate (OpenCore) e una non leggibile.
        self._disks(("sdb", [("sdb1", "vfat")]), ("sdc", [("sdc1", "vfat"), ("sdc2", "ntfs")]))
        self.contents["/dev/sdb1"] = ["EFI/OC/OpenCore.efi", "EFI/BOOT/BOOTx64.efi"]
        res = hs.verify_stambha_stick()
        self.assertEqual(res, {"found": False, "part": "", "boot": False, "config": False})
        self.assertEqual(self.mounted, ["/dev/sdb1"])   # sdc1 non si monta, sdc2 non è FAT

    def test_chosen_disk_is_checked_first(self):
        self._disks(("sdb", [("sdb1", "vfat")]), ("sdc", [("sdc1", "vfat")]))
        for part in ("/dev/sdb1", "/dev/sdc1"):
            self.contents[part] = ["EFI/stela/stela.cfg", "EFI/BOOT/BOOTX64.EFI"]
        self.assertEqual(hs.verify_stambha_stick("sdc")["part"], "/dev/sdc1")
        self.assertEqual(self.mounted, ["/dev/sdc1"])

    def test_minimum_size_depends_on_route(self):
        self.assertEqual(hs.min_usb_bytes(), hs.MIN_USB_BYTES)
        self.assertEqual(hs.min_usb_bytes("stambha"), hs.MIN_USB_BYTES_STAMBHA)
        self.assertGreater(hs.MIN_USB_BYTES_STAMBHA, hs.MIN_USB_BYTES)
        # Una chiavetta "da 8 GB" vera ne ha un po' meno.
        self.assertLess(hs.MIN_USB_BYTES_STAMBHA, 7_800_000_000)


if __name__ == "__main__":
    unittest.main()
