"""hwprobe.audio.m27_audio(): the sound driver that the stick adds by itself next to the Intel drivers."""

from __future__ import annotations

import unittest

import hwprobe_fixtures as fx
from hwprobe_fixtures import ProbeCase

from hwprobe import audio, igpu


def build_z270(root: str, analog: bool = True, hdmi: bool = True, rx580: bool = False) -> fx.Machine:
    """The friend's PC: ASUS PRIME Z270-P, i5-6600 with HD 530, HDA 8086:a2f0 with ALC887 and Intel HDMI, RTL8111."""
    m = fx.Machine(root)
    m.pci_ids()
    m.pci_root()
    m.pci("00:00.0", 0x8086, 0x191f, 0x060000)
    m.pci("00:02.0", 0x8086, 0x1912, 0x030000, driver="i915", boot_vga=not rx580)
    m.pci("00:14.0", 0x8086, 0xa2af, 0x0c0330, driver="xhci_hcd")
    m.pci("00:1c.0", 0x8086, 0xa290, 0x060400, driver="pcieport")
    m.pci("00:1f.3", 0x8086, 0xa2f0, 0x040300, driver="snd_hda_intel", subsys=(0x1043, 0x8723))
    m.pci("03:00.0", 0x10ec, 0x8168, 0x020000, parent="00:1c.0", driver="r8169")
    card = 0
    if rx580:
        m.pci("00:01.0", 0x8086, 0x1901, 0x060400, driver="pcieport")
        m.pci("01:00.0", 0x1002, 0x67df, 0x030000, parent="00:01.0", driver="amdgpu", boot_vga=True)
        m.pci("01:00.1", 0x1002, 0xaaf0, 0x040300, parent="00:01.0", driver="snd_hda_intel")
        m.codec(0, 0, 0x1002AA01, "R6xx HDMI", "ATI", "01:00.1")
        card = 1
    if analog:
        m.codec(card, 0, 0x10EC0887, "ALC887-VD", "Realtek", "00:1f.3", subsystem_id=0x10438723)
    if hdmi:
        m.codec(card, 2, 0x80862809, "Skylake HDMI", "Intel", "00:1f.3")
    return m


class FriendZ270(ProbeCase):
    def test_analog_codec_gets_ioaudiohda(self):
        build_z270(self.root())
        self.assertEqual(audio.m27_audio(self.root()),
                         {"driver": "ioaudiohda", "codec": "Realtek ALC887", "codec_id": "0x10ec0887",
                          "controller": "8086:a2f0"})

    def test_only_hdmi_no_sound_driver(self):
        build_z270(self.root(), analog=False)
        self.assertEqual(audio.m27_audio(self.root()), {}, "without an analog codec nothing is added")

    def test_no_codec_at_all(self):
        build_z270(self.root(), analog=False, hdmi=False)
        self.assertEqual(audio.m27_audio(self.root()), {})

    def test_graphics_card_audio_does_not_count(self):
        build_z270(self.root(), rx580=True)
        self.assertEqual(audio.m27_audio(self.root())["controller"], "8086:a2f0",
                         "the analog codec of the chipset, not the HDMI of the AMD card")

    def test_nothing_readable(self):
        self.assertEqual(audio.m27_audio(self.root() + "/non-c-e"), {})

    def test_network_of_the_same_pc(self):
        build_z270(self.root())
        self.assertEqual(igpu.ethernet_anathema(self.root()), {"driver": "re", "rete": "re", "id": "10ec:8168"})


if __name__ == "__main__":
    unittest.main()
