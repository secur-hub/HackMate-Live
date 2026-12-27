"""F24: il Dell Latitude 5285 nella chiavetta completa: audio (ALC225 con IOAudioHDA), rete (Wi-Fi 8265 con itlwm e
adattatori Ethernet USB, HML_RETE=wifi) e driver da portatile (M27_LAPTOP=1, HML_PORTATILE).

Senza macOS: la guida su un Latitude finto sceglie quello che il caricatore già pronto della chiavetta completa ha, e
gli script accendono M27_LAPTOP solo dove serve.
"""
from __future__ import annotations

import re
import subprocess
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

CHIAVETTA = TOP / "tools/ricerca-igpu/chiavetta-intel.sh"
COSTRUISCI = LIB / "anathema/costruisci-in-alpine.sh"
LATITUDE = "skl|59160000|no|19,9|wifi|ioaudiohda"


def build_latitude(root: str, ethernet: bool = False, wifi: bool = True) -> fx.Machine:
    """Un Latitude 5285 come lo vede la live (ID pubblici del modello, nessun dato del PC vero): HD 620 8086:5916,
    HDA 8086:9d71 con ALC225 (Dell: ALC3253) e HDMI Intel, Wi-Fi 8265 8086:24fd, niente Ethernet, batteria."""
    m = fx.Machine(root)
    m.pci_ids()
    m.pci_root()
    m.dmi(chassis_type=32)       # Detachable
    m.file("/sys/class/power_supply/BAT0/type", "Battery")
    m.pci("00:00.0", 0x8086, 0x5904, 0x060000)
    m.pci("00:02.0", 0x8086, 0x5916, 0x030000, driver="i915", boot_vga=True)
    m.pci("00:14.0", 0x8086, 0x9d2f, 0x0c0330, driver="xhci_hcd")
    m.pci("00:1c.0", 0x8086, 0x9d10, 0x060400, driver="pcieport")
    if wifi:
        m.pci("01:00.0", 0x8086, 0x24fd, 0x028000, parent="00:1c.0", driver="iwlwifi")
    m.pci("00:1f.3", 0x8086, 0x9d71, 0x040300, driver="snd_hda_intel")
    if ethernet:
        m.pci("00:1f.6", 0x8086, 0x15d8, 0x020000, driver="e1000e")
    m.codec(0, 0, 0x10EC0225, "ALC225", "Realtek", "00:1f.3")
    m.codec(0, 2, 0x8086280B, "Kabylake HDMI", "Intel", "00:1f.3")
    return m


class Latitude(ProbeCase):
    def test_what_the_live_reads(self):
        build_latitude(self.root())
        self.assertTrue(igpu.is_laptop(self.root()))
        self.assertEqual(igpu.ethernet_anathema(self.root()), {}, "no wired Ethernet: USB adapters only")
        self.assertEqual(igpu.wifi_itlwm(self.root()), "24fd")
        sound = audio.m27_audio(self.root())
        self.assertEqual((sound["driver"], sound["codec_id"], sound["controller"]),
                         ("ioaudiohda", "0x10ec0225", "8086:9d71"))
        plan = igpu.tahoe_driver("5916", True, "BCD", 32)
        self.assertEqual((plan["model"], plan["platform"], plan["hdmi"], plan["memory"]), ("skl", "59160000", "no", "19,9"))

    def plan(self, ethernet: bool = False, wifi: bool = True) -> dict:
        """intel_plan() su questo Latitude finto."""
        build_latitude(self.root(), ethernet, wifi)
        root = self.root()
        saved = (igpu.collect, igpu.is_laptop, igpu.ethernet_anathema, igpu.wifi_itlwm, hana._audio_plan, hana._avx2,
                 hana.script_dir)
        self.addCleanup(lambda: [setattr(o, k, v) for (o, k), v in zip(
            ((igpu, "collect"), (igpu, "is_laptop"), (igpu, "ethernet_anathema"), (igpu, "wifi_itlwm"),
             (hana, "_audio_plan"), (hana, "_avx2"), (hana, "script_dir")), saved)])
        real = saved
        igpu.collect = lambda r="/", mem="/dev/mem": {"gpu": {"device": "0x5916"}, "errors": [], "stolen_mb": 32}
        igpu.is_laptop = lambda r="/": real[1](root)
        igpu.ethernet_anathema = lambda r="/": real[2](root)
        igpu.wifi_itlwm = lambda r="/": real[3](root)
        hana._audio_plan = lambda: audio.m27_audio(root)
        hana._avx2 = lambda: True
        src = Path(root) / "script"
        (src / "intel").mkdir(parents=True)
        (src / "intel/chiavetta-intel.sh").write_text("")
        hana.script_dir = lambda: src
        return hana.intel_plan()

    def test_the_guide_picks_wifi_sound_and_laptop(self):
        plan = self.plan()
        self.assertEqual((plan["network"], plan["wifi"], plan["audio"], plan["laptop"]), ("wifi", "24fd", "ioaudiohda", True))

    def test_with_an_intel_ethernet_too(self):
        plan = self.plan(ethernet=True)
        self.assertEqual(plan["network"], "wifi", "wifi has M27_NET=1 too: the Intel Ethernet keeps working")

    def test_a_laptop_without_ethernet_or_itlwm_card_gets_usb_adapters(self):
        plan = self.plan(wifi=False)
        self.assertEqual((plan["network"], plan["wifi"]), ("wifi", ""))

    def test_the_complete_stick_has_the_latitude_loader(self):
        plan = self.plan()
        self.assertEqual(hana._portatile(plan, None), "", "laptop drivers come by themselves with 59160000")
        want = (f"{plan['model']}_{plan['platform']}_{plan['hdmi']}_{plan['memory']}"
                f"_rete{hana._rete(plan['network'])}_audio-{hana._audio(plan['audio'])}.img.zst")
        self.assertEqual(want, "skl_59160000_no_19,9_retewifi_audio-ioaudiohda.img.zst")
        names = corredo_piu_names()
        self.assertEqual(names[LATITUDE], want, "same name in the guide and in costruisci-in-alpine.sh")
        self.assertEqual(list(names)[-1], LATITUDE, "the last entry is the one the check writes to the fake disk")

    def test_only_graphics_turns_the_laptop_drivers_off(self):
        plan = self.plan()
        self.assertEqual(hana._portatile(plan, "0"), "0")
        self.assertEqual(hana._portatile(plan, "1"), "", "1 is already the automatic value here")
        self.assertEqual(hana._portatile({"platform": "59120000"}, "1"), "1")
        with self.assertRaises(ValueError):
            hana._portatile(plan, "si")


def bash_block(path: Path, start: str) -> str:
    """Le righe di uno script da `start` al primo `esac` (compreso)."""
    text = path.read_text(encoding="utf-8")
    i = text.index(start)
    return text[i:text.index("\nesac\n", i) + 6]


class Scripts(unittest.TestCase):
    def portatile(self, **env: str) -> subprocess.CompletedProcess:
        code = bash_block(CHIAVETTA, "case ${HML_PORTATILE:-} in") + 'echo "PORTATILE=$PORTATILE"\n'
        return subprocess.run(["bash", "-c", code], capture_output=True, text=True,
                              env={"PATH": "/usr/bin:/bin", **env})

    def test_chiavetta_intel_turns_m27_laptop_on_for_59160000(self):
        self.assertEqual(self.portatile(HML_IGPU="59160000").stdout.strip(), "PORTATILE=1")
        self.assertEqual(self.portatile(HML_IGPU="59120000").stdout.strip(), "PORTATILE=0")
        self.assertEqual(self.portatile(HML_IGPU="").stdout.strip(), "PORTATILE=0")
        self.assertEqual(self.portatile(HML_IGPU="59160000", HML_PORTATILE="0").stdout.strip(), "PORTATILE=0")
        self.assertEqual(self.portatile(HML_IGPU="59120000", HML_PORTATILE="1").stdout.strip(), "PORTATILE=1")
        self.assertEqual(self.portatile(HML_PORTATILE="si").returncode, 3)
        text = CHIAVETTA.read_text(encoding="utf-8")
        self.assertIn('export M27_LAPTOP=1', text)
        self.assertIn("grep -qw 'anacpi_events=1'", text, "checks that the step 70 really got M27_LAPTOP")

    def test_bigger_driver_list_for_laptops_and_wifi(self):
        """F24: with Wi-Fi, USB adapters, sound and laptop drivers the prelink plist outgrows kcbuild.py's 512 KB."""
        text = CHIAVETTA.read_text(encoding="utf-8")
        self.assertIn('if [ "$PORTATILE" = 1 ] || [ "${HML_RETE:-0}" = wifi ]; then', text)
        self.assertIn("sed -i 's/^    PLIST_RESERVE = 0x80000$/    PLIST_RESERVE = 0x100000/' tools/kcbuild.py", text)
        self.assertLess(text.index("PLIST_RESERVE = 0x100000"), text.index('(cd "$P" && ./70-stick-portable.sh)'))

    def test_wifi_network_value(self):
        text = CHIAVETTA.read_text(encoding="utf-8")
        self.assertIn("wifi) export M27_NET=1 M27_NET_URE=1 M27_NET_AXEN=1;", text)
        self.assertRegex(text, r"case \$\{HML_RETE:-0\} in 0\|1\|re\|alc\|wifi\) ;;")

    def test_itlwm_stays_out_with_anathema_wifi(self):
        """F27b: with M27_WIFI (Anathema's Wi-Fi, which drives the 9260/9560 too) itlwm is not put in the loader:
        never two drivers for the same card. Only the decision, not the download."""
        text = CHIAVETTA.read_text(encoding="utf-8")
        i = text.index('if [ "${HML_RETE:-0}" = wifi ] && [ -n "${M27_WIFI:-}" ]; then')
        block = text[i:text.index("\nfi\n", i) + 4]
        block = block.replace("\tIT=", "\techo ITLWM; exit 0; IT=", 1)
        code = 'log() { echo "$*"; }\n' + block + "echo SENZA\n"
        run = lambda **env: subprocess.run(["bash", "-c", code], capture_output=True, text=True,  # noqa: E731
                                           env={"PATH": "/usr/bin:/bin", **env}).stdout
        self.assertIn("ITLWM", run(HML_RETE="wifi"))
        out = run(HML_RETE="wifi", M27_WIFI="intel")
        self.assertNotIn("ITLWM", out)
        self.assertIn("itlwm lasciato fuori", out)
        self.assertEqual(run(HML_RETE="1").strip(), "SENZA")
        self.assertIn('if [ "${HML_RETE:-0}" = wifi ] && [ -z "${M27_WIFI:-}" ]; then', text,
                      "the final check (symbols, room for the network) only when itlwm is there")

    def test_corredo_name_with_explicit_laptop_value(self):
        text = COSTRUISCI.read_text(encoding="utf-8")
        funcs = re.search(r"^audio_nome\(\) \{.*?^corredo_nome\(\) \{.*?^\}", text, re.M | re.S).group(0)

        def name(**env: str) -> str:
            return subprocess.run(["bash", "-c", funcs + "\ncorredo_nome"], capture_output=True, text=True, check=True,
                                  env={"PATH": "/usr/bin:/bin", "HML_MODELLO": "skl", "HML_HDMI": "no", **env}).stdout
        self.assertEqual(name(HML_IGPU="59160000", HML_RETE="wifi"), "skl_59160000_no_intera_retewifi.img.zst")
        self.assertEqual(name(HML_IGPU="59160000", HML_RETE="wifi", HML_PORTATILE="1"),
                         "skl_59160000_no_intera_retewifi.img.zst")
        self.assertEqual(name(HML_IGPU="59160000", HML_RETE="0", HML_PORTATILE="0"),
                         "skl_59160000_no_intera_rete0_portatile0.img.zst")

    def test_workflow_writes_the_latitude_loader_with_a_fake_wifi(self):
        wf = (TOP / ".github/workflows/chiavetta-completa.yml").read_text(encoding="utf-8")
        self.assertIn('grep -x "portatile=1" "$M/intel.txt"', wf)
        self.assertIn('if grep -qx "rete=wifi" "$M/intel.txt"; then', wf)


if __name__ == "__main__":
    unittest.main()
