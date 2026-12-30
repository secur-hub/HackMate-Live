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


class HackMateStick(unittest.TestCase):
    """Chiavetta di HackMate: elenco dei kext, confronto con l'hardware
    rilevato e con la versione di macOS consigliata. Nessun disco vero."""

    EXPECTED = {
        "items": [
            {"id": "kext-lilu", "level": "warn", "any_of": ["Lilu"], "what": "Base", "effect": "e"},
            {"id": "kext-ethernet", "level": "warn", "any_of": ["LucyRTL8125Ethernet"],
             "what": "Rete cablata: Realtek RTL8125 (2.5GbE)", "effect": "e"},
            {"id": "kext-wifi", "level": "info", "any_of": ["itlwm", "AirportItlwm"], "what": "Wi-Fi Intel",
             "effect": "e"},
        ],
        "hackmate": ["Lilu", "LucyRTL8125Ethernet", "itlwm", "RestrictEvents"],
    }
    ADVICE = {"status": "ok", "recommended": {"version": "15", "name": "macOS Sequoia (15)"},
              "reasons": [{"id": "macos-audio", "max": "15", "title": "Audio integrato", "detail": "d"},
                          {"id": "macos-igpu", "max": "12", "title": "Grafica", "detail": "d"}]}

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-stick-"))
        self._saved = (hs.run, hs.find_partition_by_label, hs.HACKMATE_HISTORY)
        hs.HACKMATE_HISTORY = self.tmp / "history"

    def tearDown(self):
        hs.run, hs.find_partition_by_label, hs.HACKMATE_HISTORY = self._saved

    def _kext(self, folder: Path, name: str, plist: bool = True) -> None:
        d = folder / name / "Contents"
        d.mkdir(parents=True)
        if plist:
            (d / "Info.plist").write_text("<plist/>")

    def _history(self, name: str, stamp: float, macos: str, wifi: str = "itlwm") -> None:
        import json
        hs.HACKMATE_HISTORY.mkdir(parents=True, exist_ok=True)
        (hs.HACKMATE_HISTORY / name).write_text(json.dumps(
            {"id": name, "timestamp": stamp, "macos_version": macos, "wifi_kext_mode": wifi}))

    def test_list_kexts(self):
        folder = self.tmp / "Kexts"
        folder.mkdir()
        self._kext(folder, "Lilu.kext")
        self._kext(folder, "itlwm.KEXT")
        self._kext(folder, "Vuoto.kext", plist=False)          # scaricato a metà
        self._kext(folder, "._Lilu.kext")                      # file di servizio di macOS
        (folder / "leggimi.txt").write_text("x")
        self.assertEqual(hs.list_kexts(folder), ["itlwm", "Lilu"])
        self.assertIsNone(hs.list_kexts(self.tmp / "non-esiste"))

    def test_verify_stick_reports_the_kexts(self):
        def fake_run(cmd, timeout=None, **kw):
            if cmd[0] == "mount":
                mnt = Path(cmd[-1])
                for rel in ("EFI/OC/OpenCore.efi", "EFI/BOOT/BOOTx64.efi", "EFI/OC/config.plist",
                            "com.apple.recovery.boot/BaseSystem.dmg", "EFI/OC/Kexts/Lilu.kext/Contents/Info.plist",
                            "EFI/OC/Kexts/VirtualSMC.kext/Contents/Info.plist"):
                    f = mnt / rel
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_text("x")
            elif cmd[0] == "umount":
                import shutil
                for child in Path(cmd[-1]).iterdir():
                    shutil.rmtree(child)
            return 0, ""

        hs.run = fake_run
        hs.find_partition_by_label = lambda label: "/dev/sdb1"
        res = hs.verify_stick()
        self.assertTrue(res["found"] and res["opencore"] and res["config"] and res["recovery"])
        self.assertEqual(res["kexts"], ["Lilu", "VirtualSMC"])
        hs.find_partition_by_label = lambda label: ""
        self.assertIsNone(hs.verify_stick()["kexts"])

    def test_last_build_is_the_newest_record(self):
        self.assertEqual(hs.last_build(), {})
        self._history("a.json", 100.0, "macOS Sequoia (15)")
        self._history("b.json", 200.0, "macOS Tahoe (26)", wifi="none")
        (hs.HACKMATE_HISTORY / "rotto.json").write_text("{")
        self.assertEqual(hs.last_build(), {"macos": "macOS Tahoe (26)", "wifi": "none"})
        self._history("c.json", 300.0, "unknown")
        self.assertEqual(hs.last_build()["macos"], "")

    def test_check_kexts_all_there(self):
        doc = {"kexts": self.EXPECTED}
        res = hs.check_kexts(["Lilu", "LucyRTL8125Ethernet", "AirportItlwm", "RestrictEvents"], doc, {})
        self.assertEqual((res["checked"], res["level"], res["count"]), (True, "ok", 4))
        self.assertEqual((res["items"], res["others"]), ([], []))

    def test_check_kexts_missing_ethernet(self):
        res = hs.check_kexts(["Lilu", "itlwm"], {"kexts": self.EXPECTED}, {})
        self.assertEqual(res["level"], "warn")
        self.assertEqual([i["id"] for i in res["items"]], ["kext-ethernet"])
        self.assertEqual(res["others"], ["RestrictEvents"])

    def test_check_kexts_respects_the_wifi_choice(self):
        present = ["Lilu", "LucyRTL8125Ethernet", "RestrictEvents"]
        doc = {"kexts": self.EXPECTED}
        self.assertEqual(hs.check_kexts(present, doc, {"wifi": "itlwm"})["level"], "info")
        self.assertEqual(hs.check_kexts(present, doc, {"wifi": "none"})["level"], "ok")

    def test_check_kexts_says_nothing_without_both_sides(self):
        self.assertFalse(hs.check_kexts(None, {"kexts": self.EXPECTED}, {})["checked"])
        self.assertFalse(hs.check_kexts(["Lilu"], {}, {})["checked"])
        self.assertFalse(hs.check_kexts(["Lilu"], {"kexts": {"items": []}}, {})["checked"])

    def test_compare_macos(self):
        doc = {"macos": self.ADVICE}
        same = hs.compare_macos({"macos": "macOS Sequoia (15)"}, doc)
        self.assertEqual((same["relation"], same["reasons"]), ("same", []))
        newer = hs.compare_macos({"macos": "macOS Tahoe (26)"}, doc)
        self.assertEqual(newer["relation"], "newer")
        self.assertEqual([r["id"] for r in newer["reasons"]], ["macos-audio", "macos-igpu"])
        self.assertEqual(newer["recommended"], "macOS Sequoia (15)")
        older = hs.compare_macos({"macos": "macOS Catalina (10.15)"}, doc)
        self.assertEqual((older["relation"], older["reasons"]), ("older", []))
        for build, hw in (({}, doc), ({"macos": "macOS Tahoe (26)"}, {}), ({"macos": "boh"}, doc)):
            self.assertEqual(hs.compare_macos(build, hw)["relation"], "unknown")


class AnathemaHelpers(unittest.TestCase):
    """Rapporto per Anathema: download del database, chiavette su cui salvare,
    copia dei file. Nessuna rete e nessun disco veri."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-anathema-"))
        self._saved = (hs.run, hs.usb_disks, hs.ANATHEMA_COMPAT, hs.RUN)
        hs.RUN = self.tmp
        hs.ANATHEMA_COMPAT = self.tmp / "anathema-compat.json"
        self.calls = []

    def tearDown(self):
        hs.run, hs.usb_disks, hs.ANATHEMA_COMPAT, hs.RUN = self._saved

    def _curl(self, content, rc=0):
        def fake(cmd, timeout=15, input_text=None):
            self.calls.append(cmd)
            if cmd[0] == "curl" and rc == 0:
                Path(cmd[cmd.index("-o") + 1]).write_text(content, encoding="utf-8")
            return rc, ""
        hs.run = fake

    def _valid(self):
        import json
        from hwprobe import anathema
        return json.dumps(anathema.load_compat()[0])

    def test_download_kept_only_when_valid(self):
        self._curl(self._valid())
        self.assertEqual(hs.fetch_anathema_compat(), hs.ANATHEMA_COMPAT)
        self.assertIn(hs.ANATHEMA_URL, self.calls[0])
        good = hs.ANATHEMA_COMPAT.read_text(encoding="utf-8")
        # a broken or unexpected file never replaces the good one, and a failed download keeps it too
        for content, rc in (("<html>404</html>", 0), ('{"meta": {"schema": 9}}', 0), ("", 22)):
            self._curl(content, rc)
            self.assertEqual(hs.fetch_anathema_compat(), hs.ANATHEMA_COMPAT)
            self.assertEqual(hs.ANATHEMA_COMPAT.read_text(encoding="utf-8"), good)
        self.assertFalse((self.tmp / "anathema-compat.part").exists())

    def test_no_download_no_file(self):
        self._curl("", rc=6)                        # no network
        self.assertIsNone(hs.fetch_anathema_compat())
        self._curl("not json")
        self.assertIsNone(hs.fetch_anathema_compat())

    def test_save_targets(self):
        hs.usb_disks = lambda: [
            {"name": "sda", "boot": True, "model": "Live", "parts": [
                {"name": "sda2", "label": "EFI", "fstype": "vfat", "size": 3_000_000}]},
            {"name": "sdb", "boot": False, "model": "SanDisk Ultra", "parts": [
                {"name": "sdb1", "label": "DATI", "fstype": "exfat", "size": 60_000_000_000},
                {"name": "sdb2", "label": "", "fstype": "ntfs", "size": 1_000_000_000}]},
            {"name": "sdc", "boot": False, "model": "Kingston", "parts": [
                {"name": "sdc1", "label": "HACKINTOSH", "fstype": "vfat", "size": 30_000_000_000},
                {"name": "sdc2", "label": "", "fstype": "vfat", "size": 512}]},
        ]
        parts = [t["part"] for t in hs.save_targets()]
        # mai la piccola parte di avvio della chiavetta della live; NTFS sì (ntfs3)
        self.assertEqual(parts, ["/dev/sdb1", "/dev/sdb2", "/dev/sdc1"])

    def test_copy_files(self):
        src = self.tmp / "a.txt"
        src.write_text("x")
        mounted = []

        def fake(cmd, timeout=15, input_text=None):
            self.calls.append(cmd)
            if cmd[0] == "mount":
                mounted.append(cmd[-1])
            elif cmd[0] == "cp":
                import shutil
                shutil.copy(cmd[-2], cmd[-1])
            return 0, ""
        hs.run = fake
        ok, msg = hs.copy_files_to_partition("/dev/sdb1", [str(src)], "Anathema-Rapporto")
        self.assertTrue(ok, msg)
        self.assertTrue((Path(mounted[0]) / "Anathema-Rapporto" / "a.txt").is_file())
        self.assertEqual([c[0] for c in self.calls], ["mount", "cp", "sync", "umount"])
        self.calls[1:] = []
        self.assertNotIn("mkfs", " ".join(" ".join(c) for c in self.calls))
        self.assertEqual(self.calls[0][:3], ["mount", "-t", "vfat"])
        self.calls.clear()
        self.assertTrue(hs.copy_files_to_partition("/dev/sdb1", [str(src)], "Anathema-Rapporto", "exfat")[0])
        self.assertEqual(self.calls[0][:3], ["mount", "-t", "exfat"])
        for part, folder, kind in (("sdb1", "x", "vfat"), ("/dev/sdb1", "../x", "vfat"), ("/dev/sdb1", "", "vfat"),
                                   ("/dev/sdb1", "x", "ext4")):
            self.assertFalse(hs.copy_files_to_partition(part, [str(src)], folder, kind)[0])

    def test_copy_reports_a_mount_failure(self):
        hs.run = lambda cmd, timeout=15, input_text=None: (32, "wrong fs type") if cmd[0] == "mount" else (0, "")
        ok, msg = hs.copy_files_to_partition("/dev/sdb1", ["/x"], "Anathema-Rapporto")
        self.assertFalse(ok)
        self.assertIn("chiavetta", msg)


class LiveWifi(unittest.TestCase):
    """La rete Wi-Fi della live, per darla anche a macOS 27 (installatore grafico, «stessa rete della live»)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-wifi-"))
        self._saved = (hs.RUN, hs._wpa)
        hs.RUN = self.tmp
        self.status = "wpa_state=COMPLETED\nssid=Casa\n"
        hs._wpa = lambda iface, *a, timeout=10: (0, self.status if a[0] == "status" else "")

    def tearDown(self):
        hs.RUN, hs._wpa = self._saved

    def test_ricordata_solo_in_memoria(self):
        hs._remember_live_wifi("wlan0", "Casa", "segretissima", "psk")
        f = self.tmp / hs.LIVE_WIFI
        self.assertEqual(f.stat().st_mode & 0o777, 0o600)
        self.assertEqual(hs.live_wifi(), {"iface": "wlan0", "ssid": "Casa", "password": "segretissima", "security": "psk"})
        self.assertEqual(hs.wifi_current("wlan0"), "Casa")

    def test_collegata_a_un_altra_rete(self):
        hs._remember_live_wifi("wlan0", "Casa", "segretissima", "psk")
        self.status = "wpa_state=COMPLETED\nssid=Vicino\n"
        self.assertEqual(hs.live_wifi(), {})
        self.status = "wpa_state=SCANNING\n"
        self.assertEqual(hs.wifi_current("wlan0"), "")
        self.assertEqual(hs.live_wifi(), {})

    def test_niente_ricordato(self):
        self.assertEqual(hs.live_wifi(), {})


if __name__ == "__main__":
    unittest.main()


class KextExtra(unittest.TestCase):
    def test_elenco(self):
        d = tempfile.mkdtemp(prefix="hml-kext-extra-")
        Path(d, "elenco.json").write_text(
            '[{"file": "FakePCIID.zip", "kexts": ["FakePCIID", "FakePCIID_Intel_HDMI_Audio"]},'
            ' {"file": "TSC.zip", "kexts": ["VoodooTSCSync"]}]', encoding="utf-8")
        m = hs.kext_extra(d)
        self.assertEqual(m["FakePCIID_Intel_HDMI_Audio"], "FakePCIID.zip")
        self.assertEqual(m["VoodooTSCSync"], "TSC.zip")

    def test_assente_o_rotto(self):
        d = tempfile.mkdtemp(prefix="hml-kext-extra-")
        self.assertEqual(hs.kext_extra(d), {})
        Path(d, "elenco.json").write_text("non json", encoding="utf-8")
        self.assertEqual(hs.kext_extra(d), {})
