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

NUC8 = "cfl||no||anawifi|ioaudiohda"


def build_nuc8_wifi(root: str):
    m = build_nuc8(root)
    m.pci("00:14.3", 0x8086, 0x9df0, 0x028000, driver="iwlwifi", subsys=(0x8086, 0x0034))
    return m


class Nuc8Wifi(ProbeCase):
    def plan(self) -> dict:
        build_nuc8_wifi(self.root())
        root = self.root()
        names = ("collect", "is_laptop", "ethernet_anathema", "wifi_itlwm", "wifi_anathema")
        saved = {k: getattr(igpu, k) for k in names}
        saved_h = {k: getattr(hana, k) for k in ("_audio_plan", "_avx2", "script_dir")}
        self.addCleanup(lambda: [setattr(igpu, k, v) for k, v in saved.items()] +
                        [setattr(hana, k, v) for k, v in saved_h.items()])
        igpu.collect = lambda r="/", mem="/dev/mem": {"gpu": {"device": "0x3ea5"}, "errors": [], "stolen_mb": 64}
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
