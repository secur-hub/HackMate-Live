"""Test dei dati audio da salvare sulla chiavetta (hmlaudioinfo).

Non richiedono root né hardware: /proc e /sys sono una cartella finta e i
comandi (lspci, dmesg, aplay) restituiscono testi di prova.
Esecuzione: python3 -m unittest discover -s tests
"""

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

import hmlaudioinfo as hai  # noqa: E402

CODEC0 = """Codec: Realtek ALC887-VD
Address: 0
AFG Function Id: 0x1 (unsol 1)
Vendor Id: 0x10ec0887
Subsystem Id: 0x10438445
Revision Id: 0x100302
Node 0x14 [Pin Complex] wcaps 0x40058d: Stereo Amp-Out
  Pin Default 0x01014010: [Jack] Line Out at Ext Rear
    Conn = 1/8, Color = Green
"""
CODEC2 = """Codec: Intel Skylake HDMI
Address: 2
Vendor Id: 0x80862809
Subsystem Id: 0x80860101
Node 0x05 [Pin Complex] wcaps 0x40778d: 8-Channels Digital Amp-Out CP
  Pin Default 0x18560010: [Jack] Digital Out at Int HDMI
"""
ELD = """monitor_present		1
eld_valid		1
monitor_name		DELL U2415
connection_type		HDMI
sad0_coding_type	[0x1] LPCM
"""
LSPCI = {
    "lspci -nnk -d ::0403": ("00:1f.3 Audio device [0403]: Intel Corporation 100 Series/C230 Series Chipset Family "
                             "HD Audio Controller [8086:a170] (rev 31)\n"
                             "\tSubsystem: ASUSTeK Computer Inc. Device [1043:8723]\n"
                             "\tKernel driver in use: snd_hda_intel\n\tKernel modules: snd_hda_intel\n"),
    "lspci -nnk -d ::0300": ("00:02.0 VGA compatible controller [0300]: Intel Corporation HD Graphics 530 "
                             "[8086:1912] (rev 06)\n\tSubsystem: ASUSTeK Computer Inc. Device [1043:8694]\n"
                             "\tKernel driver in use: i915\n"),
    "lspci -nnk -d ::0380": "",
    "lspci -nnv -s 00:1f.3": ("00:1f.3 Audio device [0403]: Intel Corporation HD Audio [8086:a170]\n"
                              "\tSubsystem: ASUSTeK Computer Inc. Device [1043:8723]\n"
                              "\tFlags: bus master, fast devsel, latency 32, IRQ 130\n"
                              "\tMemory at df140000 (64-bit, non-prefetchable) [size=16K]\n"
                              "\tKernel driver in use: snd_hda_intel\n"),
    "lspci -nnv -s 00:02.0": ("00:02.0 VGA compatible controller [0300]: Intel HD 530 [8086:1912]\n"
                              "\tSubsystem: ASUSTeK Computer Inc. Device [1043:8694]\n"
                              "\tMemory at de000000 (64-bit, non-prefetchable) [size=16M]\n"
                              "\tKernel driver in use: i915\n"),
    "dmesg": ("[    1.0] e1000e 0000:00:1f.6 eth0: (PCI Express:2.5GT/s:Width x1) 30:9c:23:aa:bb:cc\n"
              "[    2.1] snd_hda_intel 0000:00:1f.3: enabling device (0000 -> 0002)\n"
              "[    2.3] snd_hda_codec_realtek hdaudioC0D0: autoconfig for ALC887-VD: line_outs=1\n"
              "[    2.4] snd_hda_codec_realtek hdaudioC0D0: dhcp from 192.168.1.20 on pc-di-mario\n"
              "[    3.0] usb 1-4: SerialNumber: 4C530001230915117283\n"),
    "aplay -l": None,
}


def _tree(root: Path) -> None:
    files = {
        "proc/asound/cards": " 0 [PCH            ]: HDA-Intel - HDA Intel PCH\n",
        "proc/asound/pcm": "00-00: ALC887-VD Analog : ALC887-VD Analog : playback 1 : capture 1\n"
                           "00-03: HDMI 0 : HDMI 0 : playback 1\n",
        "proc/asound/card0/codec#0": CODEC0,
        "proc/asound/card0/codec#2": CODEC2,
        "proc/asound/card0/eld#2.0": ELD,
        "proc/asound/card0/eld#2.1": "monitor_present		0\neld_valid		0\n",
        "sys/class/dmi/id/board_vendor": "ASUSTeK COMPUTER INC.\n",
        "sys/class/dmi/id/board_name": "H110M-K\n",
        "sys/class/dmi/id/board_serial": "MT7012345678901\n",
        "sys/class/dmi/id/product_uuid": "4c4c4544-0042-3510-8051-b4c04f4e3732\n",
        "sys/class/sound/hwC0D0/vendor_id": "0x10ec0887\n",
        "sys/class/sound/hwC0D0/subsystem_id": "0x10438445\n",
        "sys/class/sound/hwC0D0/chip_name": "ALC887-VD\n",
        "sys/class/sound/hwC0D0/init_pin_configs": "0x11 0x411111f0\n0x14 0x01014010\n",
        "sys/class/sound/hwC0D0/driver_pin_configs": "",
        "sys/class/sound/hwC0D0/user_pin_configs": "",
        "sys/class/sound/hwC0D2/vendor_id": "0x80862809\n",
        "sys/class/sound/hwC0D2/chip_name": "Skylake HDMI\n",
        "sys/class/sound/hwC0D2/init_pin_configs": "0x05 0x18560010\n",
        "sys/module/snd_intel_dspcfg/parameters/dsp_driver": "1\n",
    }
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)


class Filtro(unittest.TestCase):
    def test_mac_uuid_ip_serial(self):
        text = ("eth0 30:9c:23:AA:bb:cc e 30-9c-23-aa-bb-cc, cisco 309c.23aa.bbcc\n"
                "uuid 4c4c4544-0042-3510-8051-b4c04f4e3732\n"
                "ip 192.168.1.20 e 10.0.0.1\n"
                "Serial Number: ABC123XYZ\nSerialNumber: 4C5300012309\nserial=XYZ987\nS/N 1234\n"
                "Lenovo 8SSB20K1234567890ABCD\n")
        out = hai.ripulisci(text)
        for bad in ("30:9c:23", "30-9c-23", "309c.23aa", "4c4c4544", "192.168", "10.0.0.1", "ABC123XYZ",
                    "4C5300012309", "XYZ987", "1234\n", "8SSB20K"):
            self.assertNotIn(bad, out, bad)
        self.assertIn("xx:xx:xx:xx:xx:xx", out)
        self.assertIn("(uuid tolto)", out)
        self.assertIn("(ip tolto)", out)
        self.assertIn("Serial Number: (tolto)", out)

    def test_codec_data_untouched(self):
        # Gli ID dei codec, gli indirizzi PCI e i pin config non devono cambiare.
        text = CODEC0 + "00:1f.3 [8086:a170]\n0x14 0x01014010\nkernel 6.12.13-0-lts\n" + ELD
        self.assertEqual(hai.ripulisci(text), text)

    def test_hostname(self):
        self.assertEqual(hai.ripulisci("ciao pc-di-mario!", "pc-di-mario"), "ciao (nome del computer)!")
        # Il nome della live non è un dato personale e non va confuso con altro.
        self.assertEqual(hai.ripulisci("hackmate-live", "hackmate-live"), "hackmate-live")


class Formato(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="hml-audio-"))
        _tree(self.root)
        self.src = hai.Fonte(str(self.root), LSPCI)
        self.text = hai.componi(hai.raccogli(self.src), hostname="pc-di-mario", kernel="6.12.13-0-lts")

    def test_sections_in_order(self):
        titles = ["# Scheda madre", "# PCI: audio", "# Schede audio", "# Codec (interi)", "# ELD",
                  "# Pin config di Linux", "# dmesg"]
        pos = [self.text.find(t) for t in titles]
        self.assertTrue(all(p > 0 for p in pos), pos)
        self.assertEqual(pos, sorted(pos))
        self.assertTrue(self.text.startswith("HackMate-Live: dati audio"))
        self.assertIn("Kernel: 6.12.13-0-lts", self.text)

    def test_contents(self):
        t = self.text
        self.assertIn("board_vendor: ASUSTeK COMPUTER INC.", t)
        self.assertIn("board_name: H110M-K", t)
        self.assertIn(CODEC0.rstrip(), t)                       # codec interi
        self.assertIn(CODEC2.rstrip(), t)
        self.assertLess(t.find("codec#0"), t.find("codec#2"))
        self.assertIn("== /proc/asound/card0/eld#2.0\n" + ELD.rstrip(), t)
        self.assertIn("eld#2.1", t)
        self.assertIn("HDA Intel PCH", t)
        self.assertIn("00-03: HDMI 0", t)
        self.assertIn("aplay non presente", t)
        self.assertIn("[8086:a170]", t)
        self.assertIn("[8086:1912]", t)
        self.assertIn("Subsystem: ASUSTeK Computer Inc. Device [1043:8723]", t)
        self.assertIn("== /sys/class/sound/hwC0D0", t)
        self.assertIn("init_pin_configs:\n0x11 0x411111f0\n0x14 0x01014010", t)
        self.assertIn("driver_pin_configs: (vuoto)", t)
        self.assertIn("chip_name: Skylake HDMI", t)
        self.assertIn("autoconfig for ALC887-VD", t)
        self.assertIn("dsp_driver\n1", t)

    def test_nothing_personal(self):
        t = self.text
        for bad in ("MT7012345678901", "4c4c4544", "30:9c:23", "192.168", "pc-di-mario", "4C530001230915117283",
                    "Memory at", "IRQ 130", "board_serial", "product_uuid"):
            self.assertNotIn(bad, t, bad)
        self.assertNotIn("e1000e", t)                          # dmesg filtrato sull'audio
        self.assertNotIn("SerialNumber", t)

    def test_empty_machine(self):
        empty = Path(tempfile.mkdtemp(prefix="hml-audio-vuoto-"))
        text = hai.componi(hai.raccogli(hai.Fonte(str(empty), {})), kernel="x")
        self.assertIn("(nessun codec in /proc/asound)", text)
        self.assertIn("(nessun file eld#)", text)
        self.assertIn("board_name: (non disponibile)", text)


class Salvataggio(unittest.TestCase):
    def setUp(self):
        import hmlsys as hs
        self.hs = hs
        self.saved = []
        self._orig = {n: getattr(hs, n) for n in ("find_partition_by_label", "copy_report_to_stick",
                                                   "save_targets", "copy_files_to_partition")}
        hs.copy_report_to_stick = lambda d, part="": (
            self.saved.append(("rapporto", part, sorted(os.listdir(d)))), (True, "ok"))[1]
        hs.copy_files_to_partition = lambda part, files, folder, fstype="vfat": (
            self.saved.append(("file", part, folder, fstype, [os.path.basename(f) for f in files])), (True, "ok"))[1]
        self.file = Path(tempfile.mkdtemp(prefix="hml-audio-out-")) / hai.FILE_NAME
        self.file.write_text("x")

    def tearDown(self):
        for n, f in self._orig.items():
            setattr(self.hs, n, f)

    def test_prepared_stick_first(self):
        self.hs.find_partition_by_label = lambda label: "/dev/sdb2" if label == "HACKINTOSH" else ""
        self.hs.save_targets = lambda: self.fail("non serve")
        ok, _, choices = hai.salva_su_chiavetta(self.file)
        self.assertTrue(ok)
        self.assertEqual(self.saved, [("rapporto", "", ["hackmate-audio.txt"])])

    def test_other_stick_or_choice(self):
        self.hs.find_partition_by_label = lambda label: ""
        one = [{"part": "/dev/sdc1", "label": "DATI", "fstype": "exfat", "model": "X", "size": 1}]
        self.hs.save_targets = lambda: list(one)
        self.assertTrue(hai.salva_su_chiavetta(self.file)[0])
        self.assertEqual(self.saved[-1], ("file", "/dev/sdc1", "HackMate-Live-Rapporto", "exfat",
                                          ["hackmate-audio.txt"]))
        one.append({"part": "/dev/sdd1", "label": "", "fstype": "vfat", "model": "Y", "size": 1})
        ok, _, choices = hai.salva_su_chiavetta(self.file)
        self.assertFalse(ok)
        self.assertEqual([c["part"] for c in choices], ["/dev/sdc1", "/dev/sdd1"])
        one.clear()
        ok, msg, choices = hai.salva_su_chiavetta(self.file)
        self.assertFalse(ok)
        self.assertEqual(choices, [])
        self.assertIn("FAT32 o exFAT", msg)
        self.assertTrue(hai.salva_su_chiavetta(self.file, "/dev/sdd1", "vfat")[0])
        self.assertEqual(self.saved[-1][1], "/dev/sdd1")


if __name__ == "__main__":
    unittest.main()
