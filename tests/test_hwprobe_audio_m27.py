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


def build_nuc8(root: str) -> fx.Machine:
    """A NUC8 (NUC8i5BEH/BEK): Iris Plus 655 8086:3ea5, I219-V 8086:15be, HDA 8086:9dc8 with ALC235 and Intel HDMI."""
    m = fx.Machine(root)
    m.pci_ids()
    m.pci_root()
    m.pci("00:00.0", 0x8086, 0x3ed0, 0x060000)
    m.pci("00:02.0", 0x8086, 0x3ea5, 0x030000, driver="i915", boot_vga=True)
    m.pci("00:14.0", 0x8086, 0x9ded, 0x0c0330, driver="xhci_hcd")
    m.pci("00:1f.3", 0x8086, 0x9dc8, 0x040300, driver="snd_hda_intel", subsys=(0x8086, 0x2074))
    m.pci("00:1f.6", 0x8086, 0x15be, 0x020000, driver="e1000e")
    m.codec(0, 0, 0x10EC0235, "ALC235", "Realtek", "00:1f.3", subsystem_id=0x80862074)
    m.codec(0, 2, 0x8086280B, "Kabylake HDMI", "Intel", "00:1f.3")
    return m


def corredo_piu_names() -> dict:
    """The extra loaders of the complete stick (chiavetta-completa.yml, corredo_piu default) with the names that
    costruisci-in-alpine.sh corredo_nome gives them: {entry: file name}."""
    import re
    import subprocess
    from pathlib import Path
    repo = Path(__file__).resolve().parent.parent
    wf = (repo / ".github/workflows/chiavetta-completa.yml").read_text(encoding="utf-8")
    block = wf[wf.index("      corredo_piu:"):]
    entries = re.search(r'^\s*default: "([^"]*)"', block, re.M).group(1).split()
    script = repo / "rootfs-overlay/usr/local/lib/hackmate-live/anathema/costruisci-in-alpine.sh"
    funcs = re.search(r"^audio_nome\(\) \{.*?^corredo_nome\(\) \{.*?^\}", script.read_text(encoding="utf-8"),
                      re.M | re.S).group(0)
    out = {}
    for v in entries:
        mo, pi, hd, me, re_, au = (v.split("|") + [""] * 6)[:6]
        name = subprocess.run(["bash", "-c", funcs + "\ncorredo_nome"], capture_output=True, text=True, check=True,
                              env={"PATH": "/usr/bin:/bin", "HML_MODELLO": mo, "HML_IGPU": pi, "HML_HDMI": hd,
                                   "HML_MEMORIA": me, "HML_RETE": re_ or "0", "HML_AUDIO": au}).stdout
        out[v] = name
    return out


class Nuc8(ProbeCase):
    """On a NUC8 the guide picks the Intel network and IOAudioHDA, and the complete stick has that loader ready."""

    def test_network_and_sound(self):
        build_nuc8(self.root())
        self.assertEqual(igpu.ethernet_anathema(self.root()), {"driver": "em", "rete": "1", "id": "8086:15be"})
        sound = audio.m27_audio(self.root())
        self.assertEqual((sound["driver"], sound["codec_id"], sound["controller"]),
                         ("ioaudiohda", "0x10ec0235", "8086:9dc8"))

    def test_linux_calls_it_alc233(self):
        """F22: Linux names the NUC8's ALC235 «ALC233»; the ID counts, as for every Realtek."""
        m = build_nuc8(self.root())
        m.codec(0, 0, 0x10EC0235, "ALC233", "Realtek", "00:1f.3", subsystem_id=0x80862074)
        sound = audio.m27_audio(self.root())
        self.assertEqual((sound["driver"], sound["codec_id"]), ("ioaudiohda", "0x10ec0235"))

    def test_nuc8_with_alc233(self):
        """F28b: a NUC8 «BE» with the real ALC233 (0x10ec0233) on the same 9dc8 controller gets IOAudioHDA too."""
        m = build_nuc8(self.root())
        m.codec(0, 0, 0x10EC0233, "ALC233", "Realtek", "00:1f.3", subsystem_id=0x80862074)
        sound = audio.m27_audio(self.root())
        self.assertEqual((sound["driver"], sound["codec"], sound["codec_id"], sound["controller"]),
                         ("ioaudiohda", "Realtek ALC233", "0x10ec0233", "8086:9dc8"))

    def test_the_complete_stick_has_the_nuc8_loader(self):
        import sys
        from pathlib import Path
        sys.path.insert(0, str(Path(igpu.__file__).resolve().parent.parent))
        import hmlanathema as hana
        build_nuc8(self.root())
        plan = igpu.tahoe_driver("3ea5", False, "BCD", 64)
        self.assertEqual((plan["model"], plan["platform"], plan["hdmi"], plan["memory"]), ("cfl", "", "no", ""))
        rete = igpu.ethernet_anathema(self.root())["rete"]
        aud = audio.m27_audio(self.root())["driver"]
        # the same name intel_ready() looks for
        want = (f"{plan['model']}_{plan['platform'] or 'base'}_{plan['hdmi']}_{plan.get('memory') or 'intera'}"
                f"_rete{hana._rete(rete)}_audio-{hana._audio(aud)}.img.zst")
        self.assertEqual(want, "cfl_base_no_intera_rete1_audio-ioaudiohda.img.zst")
        self.assertIn(want, corredo_piu_names().values(), "the NUC8 loader is precomputed on the complete stick")

    def test_the_friend_pc_loader_is_still_there(self):
        self.assertIn("skl_59120000_CD_intera_retere_audio-ioaudiohda.img.zst", corredo_piu_names().values())


if __name__ == "__main__":
    unittest.main()
