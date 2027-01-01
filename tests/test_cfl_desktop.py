"""F30: la UHD 630 dei PC fissi Coffee Lake (8086:3E92) con i driver di Tahoe e la piattaforma da fisso 0x3E9B0007.

Senza macOS: su un mini PC per ufficio finto (UHD 630, Ethernet Intel I219-LM, codec Realtek) la guida sceglie la
variante da fisso con la rete Intel e IOAudioHDA, e la chiavetta completa ha il caricatore già pronto con quel nome.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import hwprobe_fixtures as fx
from hwprobe_fixtures import ProbeCase
from test_hwprobe_audio_m27 import corredo_piu_names

from hwprobe import audio, igpu

TOP = Path(__file__).resolve().parent.parent
LIB = TOP / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))
import hmlanathema as hana  # noqa: E402

DESKTOP = "cfl|3e9b0007|no||1|ioaudiohda"


def build_office_mini_pc(root: str) -> fx.Machine:
    """Un mini PC per ufficio Coffee Lake: i5-8500T con UHD 630 8086:3e92, HDA 8086:a348 con un codec Realtek e l'HDMI
    Intel, Ethernet I219-LM 8086:15bb."""
    m = fx.Machine(root)
    m.pci_ids()
    m.pci_root()
    m.pci("00:00.0", 0x8086, 0x3ec2, 0x060000)
    m.pci("00:02.0", 0x8086, 0x3e92, 0x030000, driver="i915", boot_vga=True)
    m.pci("00:14.0", 0x8086, 0xa36d, 0x0c0330, driver="xhci_hcd")
    m.pci("00:1f.3", 0x8086, 0xa348, 0x040300, driver="snd_hda_intel")
    m.pci("00:1f.6", 0x8086, 0x15bb, 0x020000, driver="e1000e")
    m.codec(0, 0, 0x10EC0215, "ALC215", "Realtek", "00:1f.3")
    m.codec(0, 2, 0x8086280B, "Kabylake HDMI", "Intel", "00:1f.3")
    return m


class OfficeMiniPc(ProbeCase):
    def plan(self, hdmi: str = "no", stolen_mb: int = 64) -> dict:
        build_office_mini_pc(self.root())
        root = self.root()
        names = ("collect", "is_laptop", "ethernet_anathema", "wifi_itlwm", "wifi_anathema")
        saved = {k: getattr(igpu, k) for k in names}
        saved_h = {k: getattr(hana, k) for k in ("_audio_plan", "_avx2", "script_dir")}
        self.addCleanup(lambda: [setattr(igpu, k, v) for k, v in saved.items()] +
                        [setattr(hana, k, v) for k, v in saved_h.items()])
        igpu.collect = lambda r="/", mem="/dev/mem": {"gpu": {"device": "0x3e92"}, "errors": [], "stolen_mb": stolen_mb,
                                                      "hdmi_outputs": hdmi}
        for k in names[1:]:
            setattr(igpu, k, (lambda f: lambda r="/": f(root))(saved[k]))
        hana._audio_plan = lambda: audio.m27_audio(root)
        hana._avx2 = lambda: True
        src = Path(root) / "script"
        (src / "intel").mkdir(parents=True)
        (src / "intel/chiavetta-intel.sh").write_text("")
        hana.script_dir = lambda: src
        return hana.intel_plan()

    def test_the_guide_picks_the_desktop_variant(self):
        plan = self.plan()
        self.assertEqual((plan["model"], plan["platform"], plan["hdmi"], plan["name"], plan["laptop"]),
                         ("cfl", "3e9b0007", "no", "UHD 630", False))
        self.assertEqual((plan["network"], plan["network_id"], plan["audio"]), ("1", "8086:15bb", "ioaudiohda"))
        self.assertNotIn("clash", plan, "the ready drivers are meant for this card now")

    def test_the_complete_stick_has_the_loader(self):
        plan = self.plan()
        want = (f"{plan['model']}_{plan['platform'] or 'base'}_{plan['hdmi']}_{plan.get('memory') or 'intera'}"
                f"_rete{hana._rete(plan['network'])}_audio-{hana._audio(plan['audio'])}.img.zst")
        self.assertEqual(want, "cfl_3e9b0007_no_intera_rete1_audio-ioaudiohda.img.zst")
        names = corredo_piu_names()
        self.assertEqual(names[DESKTOP], want, "same name in the guide and in costruisci-in-alpine.sh")
        self.assertNotEqual(list(names)[-1], DESKTOP, "the last entry is the Latitude's (the check writes it to a disk)")
        self.assertIn("cfl_base_no_intera_rete1_audio-ioaudiohda.img.zst", names.values(), "the NUC8 one stays")

    def test_the_hdmi_socket_is_reported(self):
        self.assertEqual(self.plan(hdmi="D")["hdmi_native"], "D")

    def test_only_displayport_nothing_to_report(self):
        self.assertEqual(self.plan(hdmi="no")["hdmi_native"], "")

    def test_little_reserved_memory_gets_no_driver(self):
        plan = self.plan(stolen_mb=32)
        self.assertEqual(plan["needs_mb"], 58, "with less than 64 MB of DVMT the guide asks to raise it in the BIOS")
        self.assertFalse(hana.intel_ready(plan, "1", False, "ioaudiohda"))


class Workflows(unittest.TestCase):
    def test_complete_stick_accepts_hex_platforms(self):
        wf = (TOP / ".github/workflows/chiavetta-completa.yml").read_text(encoding="utf-8")
        self.assertIn(r"(cfl|skl)\|[0-9a-f]*\|", wf)


if __name__ == "__main__":
    unittest.main()
