"""F27a: il Wi-Fi Intel Wireless-AC 9560 del NUC8 (CNVi 8086:9df0) con il driver Wi-Fi di Anathema (HML_RETE=anawifi).

Senza macOS: su un NUC8 finto la guida sceglie la Ethernet Intel e il Wi-Fi di Anathema insieme, e la chiavetta completa
ha il caricatore già pronto con quel nome.
"""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

from hwprobe_fixtures import ProbeCase
from test_hwprobe_audio_m27 import build_nuc8, corredo_piu_names

from hwprobe import audio, igpu

TOP = Path(__file__).resolve().parent.parent
LIB = TOP / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))
import hmlanathema as hana  # noqa: E402
hana._accanto().BLOCCO = False       # qui si prova il resto; il blocco è in test_accanto.py

NUC8 = "cfl||no||anawifi|ioaudiohda"


def build_nuc8_wifi(root: str):
    m = build_nuc8(root)
    m.pci("00:14.3", 0x8086, 0x9df0, 0x028000, driver="iwlwifi", subsys=(0x8086, 0x0034))
    return m


def build_nuc8_be_uhd620(root: str, wifi: bool = True):
    """Un NUC8i7 della serie BE con la UHD 620 (8086:3ea9), I219-V, ALC233 (Vendor Id 0x10ec0233) e Wi-Fi 9560."""
    m = build_nuc8_wifi(root) if wifi else build_nuc8(root)
    m.pci("00:02.0", 0x8086, 0x3ea9, 0x030000, driver="i915", boot_vga=True)
    m.codec(0, 0, 0x10EC0233, "ALC233", "Realtek", "00:1f.3", subsystem_id=0x80862074)
    return m


class Nuc8Wifi(ProbeCase):
    def plan(self, build=build_nuc8_wifi, device: str = "0x3ea5", stolen_mb: int = 64) -> dict:
        build(self.root())
        root = self.root()
        names = ("collect", "is_laptop", "ethernet_anathema", "wifi_itlwm", "wifi_anathema")
        saved = {k: getattr(igpu, k) for k in names}
        saved_h = {k: getattr(hana, k) for k in ("_audio_plan", "_avx2", "script_dir")}
        self.addCleanup(lambda: [setattr(igpu, k, v) for k, v in saved.items()] +
                        [setattr(hana, k, v) for k, v in saved_h.items()])
        igpu.collect = lambda r="/", mem="/dev/mem": {"gpu": {"device": device}, "errors": [], "stolen_mb": stolen_mb}
        for k in names[1:]:
            setattr(igpu, k, (lambda f: lambda r="/": f(root))(saved[k]))
        hana._audio_plan = lambda: audio.m27_audio(root)
        hana._avx2 = lambda: True
        src = Path(root) / "script"
        (src / "intel").mkdir(parents=True)
        (src / "intel/chiavetta-intel.sh").write_text("")
        hana.script_dir = lambda: src
        return hana.intel_plan()

    def test_what_the_live_reads(self):
        build_nuc8_wifi(self.root())
        self.assertEqual(igpu.wifi_anathema(self.root()), "9df0")
        self.assertEqual(igpu.wifi_itlwm(self.root()), "")
        self.assertEqual(igpu.ethernet_anathema(self.root())["rete"], "1")

    def test_the_guide_picks_ethernet_and_anathemas_wifi(self):
        plan = self.plan()
        self.assertEqual((plan["network"], plan["network_id"], plan["wifi"], plan["wifi_driver"], plan["audio"]),
                         ("anawifi", "8086:15be", "9df0", "anathema", "ioaudiohda"))

    def test_the_complete_stick_has_the_loader(self):
        plan = self.plan()
        want = (f"{plan['model']}_{plan['platform'] or 'base'}_{plan['hdmi']}_{plan.get('memory') or 'intera'}"
                f"_rete{hana._rete(plan['network'])}_audio-{hana._audio(plan['audio'])}.img.zst")
        self.assertEqual(want, "cfl_base_no_intera_reteanawifi_audio-ioaudiohda.img.zst")
        names = corredo_piu_names()
        self.assertEqual(names[NUC8], want, "same name in the guide and in costruisci-in-alpine.sh")
        self.assertIn("cfl_base_no_intera_rete1_audio-ioaudiohda.img.zst", names.values(), "the cable-only one stays")
        self.assertNotEqual(list(names)[-1], NUC8, "the last entry is the Latitude's (the check writes it to a disk)")

    def be_loader(self, wifi: bool, net: str, entry: str) -> None:
        plan = self.plan(lambda r: build_nuc8_be_uhd620(r, wifi=wifi), "0x3ea9")
        self.assertEqual((plan["model"], plan["platform"], plan["hdmi"], plan["name"], plan["metal"]),
                         ("cfl", "", "no", "UHD 620", "desktop"))
        self.assertEqual((plan["network"], plan["audio"], "ALC233" in plan["audio_codec"]), (net, "ioaudiohda", True))
        want = (f"{plan['model']}_{plan['platform'] or 'base'}_{plan['hdmi']}_{plan.get('memory') or 'intera'}"
                f"_rete{hana._rete(plan['network'])}_audio-{hana._audio(plan['audio'])}.img.zst")
        self.assertEqual(corredo_piu_names()[entry], want, "the complete stick has it: no Internet needed")

    def test_nuc8i7_be_with_uhd620_uses_the_wifi_loader(self):
        """NUC8i7 BE (3ea9, I219-V, Wi-Fi 9560, ALC233): la guida sceglie cfl||no||anawifi|ioaudiohda."""
        self.be_loader(True, "anawifi", NUC8)

    def test_nuc8i7_be_without_wifi_uses_the_cable_loader(self):
        """Lo stesso NUC con la Wi-Fi spenta nel BIOS: il caricatore con la sola rete Intel, cfl||no||1|ioaudiohda."""
        self.be_loader(False, "1", "cfl||no||1|ioaudiohda")

    def test_nuc8i7_be_with_little_reserved_memory_gets_no_driver(self):
        plan = self.plan(build_nuc8_be_uhd620, "0x3ea9", stolen_mb=32)
        self.assertEqual(plan["needs_mb"], 58, "with less than 64 MB of DVMT the guide asks to raise it in the BIOS")


class Scripts(unittest.TestCase):
    def test_network_values_everywhere(self):
        self.assertIn("anawifi", hana.NETWORKS)
        self.assertEqual(hana._rete("anawifi"), "anawifi")
        self.assertEqual(hana.WIFI_NETWORKS, ("wifi", "anawifi"))
        wf = (TOP / ".github/workflows/chiavetta-completa.yml").read_text(encoding="utf-8")
        self.assertIn("(0|1|re|alc|wifi|anawifi)", wf)

    def test_chiavetta_intel_accepts_anawifi(self):
        text = (TOP / "tools/ricerca-igpu/chiavetta-intel.sh").read_text(encoding="utf-8")
        i = text.index("case ${HML_RETE:-0} in 0|1|re|alc|wifi|anawifi)")
        line = text[i:text.index("\n", i)]
        for rete, rc in (("anawifi", 0), ("wifi", 0), ("0", 0), ("wifi9560", 3)):
            r = subprocess.run(["bash", "-c", line + "\necho ok"], capture_output=True, text=True,
                               env={"PATH": "/usr/bin:/bin", "HML_RETE": rete})
            self.assertEqual(r.returncode, rc, rete)


if __name__ == "__main__":
    unittest.main()
