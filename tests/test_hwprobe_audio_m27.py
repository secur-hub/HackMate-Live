"""Audio per macOS 27 (Anathema): quale driver mettere nella chiavetta, letto dal computer con dati finti."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from hwprobe import audio, i18n, report  # noqa: E402
from hwprobe.collect import collect  # noqa: E402
import hwprobe_fixtures as fx  # noqa: E402


def desktop_i5_6600(root: str, hdmi: bool = True, codecs: bool = True, amd: bool = False) -> fx.Machine:
    """PC fisso i5-6600, HD 530 come schermo, HDA 8086:a170 con ALC892 (indirizzo 0) e HDMI Intel (indirizzo 2)."""
    m = fx.Machine(root)
    m.pci_ids()
    m.cpu("GenuineIntel", 6, 0x5E, 3, "Intel(R) Core(TM) i5-6600 CPU @ 3.30GHz", cores=4, threads=4)
    m.meminfo(16000)
    m.efi(secure_boot=False)
    m.pci_root()
    m.pci("00:00.0", 0x8086, 0x191F, 0x060000)
    m.pci("00:01.0", 0x8086, 0x1901, 0x060400, driver="pcieport")
    m.pci("00:02.0", 0x8086, 0x1912, 0x030000, driver="i915", boot_vga=not amd)
    m.pci("00:1f.3", 0x8086, 0xA170, 0x040300, driver="snd_hda_intel" if codecs else "")
    if amd:
        m.pci("01:00.0", 0x1002, 0x67DF, 0x030000, parent="00:01.0", driver="amdgpu", boot_vga=True)
        m.pci("01:00.1", 0x1002, 0xAAF0, 0x040300, parent="00:01.0", driver="snd_hda_intel")
        m.codec(1, 0, 0x1002AA01, "R6xx HDMI", "ATI", "01:00.1")
    if codecs:
        m.codec(0, 0, 0x10EC0892, "ALC892", "Realtek", "00:1f.3", subsystem_id=0x1458A182)
        if hdmi:
            m.codec(0, 2, 0x80862809, "Skylake HDMI", "Intel", "00:1f.3")
    return m


def laptop_alc225(root: str, hdmi: bool = False) -> fx.Machine:
    """Portatile Kaby Lake (HD 620), HDA 8086:9d71 con ALC225, che Linux chiama ALC3253."""
    m = fx.Machine(root)
    m.pci_ids()
    m.cpu("GenuineIntel", 6, 0x8E, 9, "Intel(R) Core(TM) i5-7300U CPU @ 2.60GHz", cores=2, threads=4)
    m.meminfo(8000)
    m.efi(secure_boot=True)
    m.pci_root()
    m.pci("00:02.0", 0x8086, 0x5916, 0x030000, driver="i915", boot_vga=True)
    m.pci("00:1f.3", 0x8086, 0x9D71, 0x040300, driver="snd_hda_intel")
    m.codec(0, 0, 0x10EC0225, "ALC3253", "Realtek", "00:1f.3", subsystem_id=0x102807A8)
    if hdmi:
        m.codec(0, 2, 0x8086280B, "Kabylake HDMI", "Intel", "00:1f.3")
    return m


def nuc8_alc235(root: str) -> fx.Machine:
    """NUC8 (Iris Plus 655, 8086:3ea5), HDA 8086:9dc8 (sottosistema 8086:2074) con ALC235 e HDMI Intel 8086:280b."""
    m = fx.Machine(root)
    m.pci_ids()
    m.cpu("GenuineIntel", 6, 0x8E, 10, "Intel(R) Core(TM) i5-8259U CPU @ 2.30GHz", cores=4, threads=8)
    m.meminfo(16000)
    m.efi(secure_boot=False)
    m.pci_root()
    m.pci("00:02.0", 0x8086, 0x3EA5, 0x030000, driver="i915", boot_vga=True)
    m.pci("00:1f.3", 0x8086, 0x9DC8, 0x040380, driver="snd_hda_intel")
    m.codec(0, 0, 0x10EC0235, "ALC233", "Realtek", "00:1f.3", subsystem_id=0x80862074)
    m.codec(0, 2, 0x8086280B, "Kabylake HDMI", "Intel", "00:1f.3")
    return m


class Base(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="hml-audio27-")
        self.addCleanup(shutil.rmtree, self.root, True)
        i18n.set_language("it")
        self.addCleanup(i18n.set_language, "it")

    def facts(self) -> dict:
        return collect(self.root)

    def proposal(self) -> dict:
        return self.facts()["audio"]["anathema"]


class Recognition(Base):
    def test_desktop_with_hdmi_monitor(self):
        desktop_i5_6600(self.root)
        doc = self.facts()["audio"]
        self.assertEqual([c["ids"] for c in doc["controllers"]], ["8086:a170"])
        self.assertEqual([(c["codec_address"], c["model"], c["display_audio"]) for c in doc["codecs"]],
                         [(0, "ALC892", False), (2, "Skylake HDMI", True)])
        a = doc["anathema"]
        self.assertEqual((a["kind"], a["controller"], a["analog"], a["analog_id"], a["hdmi_id"]),
                         ("analog+hdmi", "8086:a170", "Realtek ALC892", "0x10ec0892", "0x80862809"))
        self.assertEqual((a["choice"], a["alternative"]), ("anathemahda", "ioaudiohda"),
                         "the jacks first, the monitor's HDMI as the other one to try")

    def test_the_choice_is_one_constant(self):
        desktop_i5_6600(self.root)
        saved = audio.PREFER_HDMI
        self.addCleanup(setattr, audio, "PREFER_HDMI", saved)
        audio.PREFER_HDMI = True
        a = self.proposal()
        self.assertEqual((a["choice"], a["alternative"]), ("ioaudiohda", "anathemahda"))

    def test_desktop_without_hdmi_codec(self):
        desktop_i5_6600(self.root, hdmi=False)
        a = self.proposal()
        self.assertEqual((a["kind"], a["choice"], a["alternative"]), ("analog", "anathemahda", ""))

    def test_desktop_with_a_radeon_on_screen(self):
        """The Intel HDMI does not count when the screen is on another card, nor does the Radeon's own audio."""
        desktop_i5_6600(self.root, amd=True)
        a = self.proposal()
        self.assertFalse(audio.intel_screen(self.facts()["pci"]))
        self.assertEqual((a["kind"], a["choice"], a["alternative"], a["analog"]),
                         ("analog", "anathemahda", "", "Realtek ALC892"))

    def test_laptop_alc225(self):
        laptop_alc225(self.root)
        a = self.proposal()
        self.assertEqual((a["kind"], a["choice"], a["analog"], a["controller"]),
                         ("analog", "anathemahda", "Realtek ALC225", "8086:9d71"), "Linux's ALC3253 is the ALC225")

    def test_laptop_with_hdmi(self):
        laptop_alc225(self.root, hdmi=True)
        self.assertEqual(self.proposal()["kind"], "analog+hdmi")

    def test_nuc8_alc235(self):
        """F22: Linux chiama «ALC233» l'ALC235 del NUC8; conta l'ID, come per gli altri Realtek (niente elenco a parte)."""
        nuc8_alc235(self.root)
        doc = self.facts()["audio"]
        self.assertEqual([c["ids"] for c in doc["controllers"]], ["8086:9dc8"])
        a = doc["anathema"]
        self.assertEqual((a["kind"], a["controller"], a["analog"], a["analog_id"], a["hdmi_id"]),
                         ("analog+hdmi", "8086:9dc8", "Realtek ALC235", "0x10ec0235", "0x8086280b"))
        self.assertEqual((a["choice"], a["alternative"]), ("anathemahda", "ioaudiohda"))

    def test_no_codec(self):
        desktop_i5_6600(self.root, codecs=False)
        a = self.proposal()
        self.assertEqual((a["kind"], a["choice"], a["alternative"], a["controller"]), ("none", "", "", "8086:a170"))

    def test_no_audio_at_all(self):
        m = fx.Machine(self.root)
        m.pci_root()
        m.pci("00:02.0", 0x8086, 0x1912, 0x030000, driver="i915", boot_vga=True)
        a = self.proposal()
        self.assertEqual((a["kind"], a["choice"], a["alternative"], a["controller"]), ("none", "", "", ""))


class Choice(unittest.TestCase):
    """anathema_audio() alone, on the codec lists collect_audio() returns."""

    @staticmethod
    def codec(vendor_id: int, display: bool, ctrl: str = "8086:a170", addr: int = 0) -> dict:
        return {"card": 0, "codec_address": addr, "vendor_id": f"0x{vendor_id:08x}", "display_audio": display,
                "vendor": "", "model": "", "controller_ids": ctrl, "controller_on_root_bus": True}

    def test_only_intel_hdmi(self):
        doc = {"controllers": [{"ids": "8086:a170"}], "codecs": [self.codec(0x80862809, True, addr=2)]}
        self.assertEqual(audio.anathema_audio(doc, True)["choice"], "ioaudiohda")
        self.assertEqual(audio.anathema_audio(doc, False)["kind"], "other", "HDMI of a card that is not on screen")

    def test_analog_not_realtek(self):
        doc = {"controllers": [{"ids": "8086:9d70"}], "codecs": [self.codec(0x14F150F4, False, "8086:9d70")]}
        a = audio.anathema_audio(doc, True)
        self.assertEqual((a["kind"], a["choice"], a["alternative"]), ("other-analog", "", "anathemahda"),
                         "a Conexant: worth a try, not a proposal")

    def test_never_both(self):
        for doc in ({"codecs": [self.codec(0x10EC0892, False), self.codec(0x80862809, True, addr=2)]},
                    {"codecs": [self.codec(0x14F150F4, False), self.codec(0x80862809, True, addr=2)]}):
            for screen in (True, False):
                a = audio.anathema_audio(doc, screen)
                self.assertNotEqual(a["choice"], a["alternative"])
                self.assertIn(a["choice"], ("", "anathemahda", "ioaudiohda"))

    def test_plan_for_the_live(self):
        with tempfile.TemporaryDirectory() as root:
            desktop_i5_6600(root)
            self.assertEqual(audio.audio_plan(root, screen_intel=True)["choice"], "anathemahda")
            self.assertEqual(audio.audio_plan(root, screen_intel=False)["kind"], "analog")
        self.assertEqual(audio.audio_plan("/nonexistent-root")["kind"], "none")


class Report(Base):
    def test_summary_line(self):
        desktop_i5_6600(self.root)
        text = report._audio_m27(self.facts())
        self.assertEqual(text, "proposto AnathemaHDA (prese della scheda madre); "
                               "in alternativa IOAudioHDA (HDMI della grafica Intel)")
        i18n.set_language("en")
        self.assertEqual(report._audio_m27(self.facts()),
                         "suggested AnathemaHDA (motherboard jacks); alternatively IOAudioHDA (Intel graphics HDMI)")

    def test_nothing_to_say(self):
        desktop_i5_6600(self.root, codecs=False)
        self.assertEqual(report._audio_m27(self.facts()), "")


if __name__ == "__main__":
    unittest.main()
