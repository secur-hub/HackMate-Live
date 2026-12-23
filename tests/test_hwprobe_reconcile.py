"""hwprobe.reconcile(): correcting HackMate's Linux profile with the raw facts."""

from __future__ import annotations

import copy
import json
import unittest

import hwprobe_fixtures as fx
from hwprobe_fixtures import ProbeCase

import hwprobe
from hwprobe import upstream


class ReconcileCase(ProbeCase):
    def run_reconcile(self, profile: dict, root: str | None = None):
        facts = hwprobe.collect(root or self.root())
        new, corrections = hwprobe.reconcile(profile, facts)
        return new, self.by_field(corrections), facts


class Contract(ReconcileCase):
    def test_shape_of_corrections_and_input_untouched(self):
        fx.build_thinkpad_t480s(self.root())
        original = fx.hackmate_profile_t480s()
        frozen = copy.deepcopy(original)
        new, corrections = hwprobe.reconcile(original, hwprobe.collect(self.root()))
        self.assertEqual(original, frozen)
        self.assertIsNot(new, original)
        self.assertTrue(corrections)
        for c in corrections:
            self.assertEqual(set(c), {"field", "old", "new", "reason"})
            self.assertEqual(new[c["field"]], c["new"])
            self.assertNotEqual(c["old"], c["new"])
            self.assertTrue(c["reason"].strip())
        json.dumps(corrections)

    def test_only_listed_fields_change(self):
        fx.build_thinkpad_t480s(self.root())
        original = fx.hackmate_profile_t480s()
        new, by_field, _ = self.run_reconcile(original)
        changed = {k for k in new if new[k] != original.get(k)}
        self.assertEqual(changed, set(by_field))

    def test_no_facts_no_corrections(self):
        profile = fx.hackmate_profile_z390()
        profile["cpu_vendor"] = "intel"
        for facts in ({}, {"errors": []}, None):
            with self.subTest(facts=facts):
                new, corrections = hwprobe.reconcile(profile, facts)
                self.assertEqual(corrections, [])
                self.assertEqual(new, profile)

    def test_vendor_string_normalised_even_without_facts(self):
        new, corrections = hwprobe.reconcile({"cpu_vendor": "authenticamd"}, {})
        self.assertEqual(new["cpu_vendor"], "amd")
        self.assertEqual([c["field"] for c in corrections], ["cpu_vendor"])

    def test_idempotent(self):
        fx.build_desktop_z390(self.root())
        facts = hwprobe.collect(self.root())
        once, _ = hwprobe.reconcile(fx.hackmate_profile_z390(), facts)
        twice, corrections = hwprobe.reconcile(once, facts)
        self.assertEqual(corrections, [])
        self.assertEqual(once, twice)

    def test_broken_facts_never_raise(self):
        profile = fx.hackmate_profile_t480s()
        bad = {"cpu": "nope", "gpus": [{"role": "igpu"}], "audio": {"onboard": {"model": "ALC1"}},
               "network": {"ethernet": [{}], "wifi": [{}]}, "pci": [1], "storage": {"controllers": [{"kind": "nvme"}]},
               "platform": [], "input": {"touchpad": {"type": "i2c"}}, "dmi": 3}
        result = hwprobe.reconcile_full(profile, bad)
        self.assertEqual(result["profile"]["cpu_name"], profile["cpu_name"])
        self.assertTrue(any("errore interno" in n["reason"] for n in result["notes"]))


class ThinkPad(ReconcileCase):
    def setUp(self):
        super().setUp()
        fx.build_thinkpad_t480s(self.root())
        self.new, self.fixed, self.facts = self.run_reconcile(fx.hackmate_profile_t480s())

    def test_cpu_vendor_uses_hackmate_vocabulary(self):
        self.assertEqual(self.new["cpu_vendor"], "intel")
        self.assertEqual(self.fixed["cpu_vendor"]["old"], "genuineintel")

    def test_correct_values_are_left_alone(self):
        for field in ("cpu_generation", "cpu_codename", "oc_platform", "platform", "gpu_vendor", "gpu_device_id",
                      "gpu_name", "audio_codec", "ethernet_chipset", "ethernet_pci_device", "ethernet_pci_function",
                      "wifi_chipset", "audio_pci_device", "nvme_present", "smbios_model", "chipset"):
            with self.subTest(field):
                self.assertNotIn(field, self.fixed)

    def test_devices_behind_bridges_lose_the_bogus_address(self):
        # 3d:00.0 and 3e:00.0 were stored as device 0 function 0 = the host bridge
        self.assertEqual((self.new["wifi_pci_device"], self.new["wifi_pci_function"]), (-1, -1))
        self.assertEqual((self.new["nvme_pci_device"], self.new["nvme_pci_function"]), (-1, -1))
        self.assertIn("0000:3d:00.0", self.fixed["wifi_pci_device"]["reason"])

    def test_real_path_is_kept_as_a_note(self):
        result = hwprobe.reconcile_full(fx.hackmate_profile_t480s(), self.facts)
        notes = {n["field"]: n["suggested"] for n in result["notes"]}
        self.assertEqual(notes["wifi_pci_device"], "PciRoot(0x0)/Pci(0x1C,0x0)/Pci(0x0,0x0)")
        self.assertEqual(notes["nvme_pci_device"], "PciRoot(0x0)/Pci(0x1D,0x0)/Pci(0x0,0x0)")

    def test_smbus_touchpad_is_ps2_for_macos(self):
        self.assertEqual(self.new["touchpad_type"], "ps2")
        self.assertEqual(self.fixed["touchpad_type"]["old"], "i2c")
        self.assertTrue(self.new["has_touchpad"])

    def test_types_are_preserved(self):
        for field in ("wifi_pci_device", "wifi_pci_function", "nvme_pci_device", "cpu_generation"):
            self.assertIs(type(self.new[field]), int)
        for field in ("has_touchpad", "nvme_present", "has_thunderbolt", "resizable_bar"):
            self.assertIs(type(self.new[field]), bool)


class LaptopSeenAsDesktop(ReconcileCase):
    """Battery driver not loaded: HackMate finds no BAT* and says "desktop"."""

    def setUp(self):
        super().setUp()
        fx.build_thinkpad_t480s(self.root(), battery=False)

    def test_chassis_type_wins(self):
        new, fixed, _ = self.run_reconcile(fx.hackmate_profile_t480s(battery=False))
        self.assertEqual(new["platform"], "laptop")
        self.assertIn("Notebook", fixed["platform"]["reason"])
        self.assertTrue(new["has_touchpad"])
        self.assertEqual(new["touchpad_type"], "ps2")
        # without HackMate's sources the dependent SMBIOS model is not invented
        self.assertEqual(new["smbios_model"], "iMac19,1")
        self.assertNotIn("smbios_model", fixed)

    def test_smbios_recomputed_by_hackmate_itself(self):
        self.use_stub_hackmate()
        new, fixed, _ = self.run_reconcile(fx.hackmate_profile_t480s(battery=False))
        self.assertEqual(new["smbios_model"], "MacBookPro15,2")
        self.assertEqual(fixed["smbios_model"]["old"], "iMac19,1")

    def test_note_when_smbios_cannot_be_recomputed(self):
        result = hwprobe.reconcile_full(fx.hackmate_profile_t480s(battery=False), hwprobe.collect(self.root()))
        self.assertIn("smbios_model", [n["field"] for n in result["notes"]])


class DesktopWithBatteries(ReconcileCase):
    """Wireless-mouse or UPS battery: HackMate's "is there a battery" test says laptop."""

    def test_mouse_battery(self):
        self.use_stub_hackmate()
        fx.build_desktop_ryzen(self.root(), mouse_battery=True)
        new, fixed, _ = self.run_reconcile(fx.hackmate_profile_ryzen(battery_seen=True))
        self.assertEqual(new["platform"], "desktop")
        self.assertIs(new["has_touchpad"], False)
        self.assertEqual(new["touchpad_type"], "n/a")
        self.assertEqual(new["cpu_vendor"], "amd")
        self.assertEqual(new["smbios_model"], "MacPro7,1")

    def test_ups(self):
        fx.build_desktop_ryzen(self.root(), ups=True)
        new, fixed, _ = self.run_reconcile(fx.hackmate_profile_ryzen(battery_seen=True))
        self.assertEqual(new["platform"], "desktop")
        self.assertIn("Desktop", fixed["platform"]["reason"])

    def test_desktop_chassis_with_real_acpi_battery_is_left_to_hackmate(self):
        m = fx.build_desktop_pentium(self.root())
        m.battery("BAT0")
        profile = fx.hackmate_profile_pentium()
        profile.update(platform="laptop", has_touchpad=True, touchpad_type="ps2")
        result = hwprobe.reconcile_full(profile, hwprobe.collect(self.root()))
        self.assertEqual(result["profile"]["platform"], "laptop")
        self.assertNotIn("platform", self.by_field(result["corrections"]))
        self.assertIn("platform", [n["field"] for n in result["notes"]])


class GenerationFromCpuid(ReconcileCase):
    def test_pentium_gold(self):
        self.use_stub_hackmate()
        fx.build_desktop_pentium(self.root())
        new, fixed, _ = self.run_reconcile(fx.hackmate_profile_pentium())
        self.assertEqual((new["cpu_generation"], new["cpu_codename"], new["oc_platform"]),
                         (8, "Coffee Lake", "Coffee Lake"))
        self.assertEqual(fixed["cpu_generation"]["old"], 0)
        self.assertIn("06_9EH", fixed["cpu_generation"]["reason"])
        self.assertEqual(new["smbios_model"], "iMac19,1")              # was the MacBookPro15,2 fallback
        self.assertEqual(new["cpu_vendor"], "intel")
        # the RTL8111 sits at 02:00.0
        self.assertEqual((new["ethernet_pci_device"], new["ethernet_pci_function"]), (-1, -1))
        self.assertEqual(new["ethernet_chipset"], "rtl8111")
        self.assertNotIn("chipset", fixed)                             # H310 was already right

    def _variant(self, family: int, model: int, stepping: int, name: str, chassis: int = 10):
        m = fx.build_desktop_pentium(self.root(name[:12].replace(" ", "_") + str(model)), chassis_type=chassis)
        m.cpu("GenuineIntel", family, model, stepping, name, cores=2, threads=4)
        profile = fx.hackmate_profile_pentium()
        profile.update(cpu_name=name, platform="laptop" if chassis == 10 else "desktop")
        result = hwprobe.reconcile_full(profile, hwprobe.collect(m.root))
        return result["profile"], self.by_field(result["corrections"]), result["notes"]

    def test_core_m(self):
        new, fixed, _ = self._variant(6, 0x8E, 9, "Intel(R) Core(TM) m3-7Y30 CPU @ 1.00GHz")
        self.assertEqual((new["cpu_generation"], new["cpu_codename"], new["oc_platform"]),
                         (7, "Kaby Lake", "Kaby Lake"))

    def test_celeron_skylake(self):
        new, _, _ = self._variant(6, 0x4E, 3, "Intel(R) Celeron(R) CPU 3855U @ 1.60GHz")
        self.assertEqual((new["cpu_generation"], new["cpu_codename"], new["oc_platform"]), (6, "Skylake", "Skylake"))

    def test_pentium_haswell_desktop(self):
        new, _, _ = self._variant(6, 0x3C, 3, "Intel(R) Pentium(R) CPU G3258 @ 3.20GHz", chassis=3)
        self.assertEqual((new["cpu_generation"], new["cpu_codename"]), (4, "Haswell"))

    def test_core_series_1_name_without_generation(self):
        new, _, _ = self._variant(6, 0xBA, 3, "Intel(R) Core(TM) 7 150U")
        self.assertEqual(new["cpu_generation"], 13)
        self.assertEqual(new["oc_platform"], "Raptor Lake")

    def test_atom_class_celeron_is_not_given_a_generation(self):
        new, fixed, notes = self._variant(6, 0x7A, 1, "Intel(R) Celeron(R) N4000 CPU @ 1.10GHz")
        self.assertEqual(new["cpu_generation"], 0)
        self.assertNotIn("cpu_generation", fixed)
        self.assertTrue(any(n["field"] == "cpu_generation" and "Atom" in n["reason"] for n in notes))

    def test_unknown_model_is_not_given_a_generation(self):
        new, fixed, _ = self._variant(6, 0xEE, 1, "Intel(R) Something New")
        self.assertEqual(new["cpu_generation"], 0)
        self.assertNotIn("cpu_generation", fixed)

    def test_ambiguous_signature_without_a_telling_name(self):
        new, fixed, notes = self._variant(6, 0x8E, 12, "Genuine Intel(R) CPU 0000 @ 1.60GHz")
        self.assertEqual(new["cpu_generation"], 0)
        self.assertNotIn("cpu_generation", fixed)
        self.assertTrue(any(n["field"] == "cpu_generation" for n in notes))

    def test_ambiguous_signature_settled_by_the_model_number(self):
        new, _, _ = self._variant(6, 0x8E, 12, "Intel(R) Pentium(R) Gold 6405U CPU @ 2.40GHz")
        self.assertEqual((new["cpu_generation"], new["oc_platform"]), (10, "Comet Lake"))

    def test_hackmate_generation_kept_when_cpuid_agrees(self):
        fx.build_desktop_z390(self.root())
        new, fixed, _ = self.run_reconcile(fx.hackmate_profile_z390())
        self.assertEqual((new["cpu_generation"], new["cpu_codename"], new["oc_platform"]),
                         (9, "Coffee Lake Refresh", "Coffee Lake"))
        self.assertFalse({"cpu_generation", "cpu_codename", "oc_platform"} & set(fixed))

    def test_wrong_generation_from_the_name_is_overruled(self):
        fx.build_desktop_z390(self.root())
        profile = fx.hackmate_profile_z390()
        profile.update(cpu_generation=7, cpu_codename="Kaby Lake", oc_platform="Kaby Lake", smbios_model="iMac18,3")
        new, fixed, _ = self.run_reconcile(profile)
        self.assertEqual((new["cpu_generation"], new["cpu_codename"], new["oc_platform"]),
                         (9, "Coffee Lake Refresh", "Coffee Lake"))
        self.assertIn("generazione 7", fixed["cpu_generation"]["reason"])

    def test_comet_lake_labelled_ice_lake(self):
        # i7-10700K: HackMate parses "10" from the name and maps generation 10 to "Ice Lake"
        m = fx.build_desktop_z390(self.root())
        m.cpu("GenuineIntel", 6, 0xA5, 5, "Intel(R) Core(TM) i7-10700K CPU @ 3.80GHz", cores=8, threads=16)
        profile = fx.hackmate_profile_z390()
        profile.update(cpu_name="Intel(R) Core(TM) i7-10700K CPU @ 3.80GHz", cpu_generation=10,
                       cpu_codename="Comet Lake", oc_platform="Ice Lake", smbios_model="iMac20,1")
        new, fixed, _ = self.run_reconcile(profile)
        self.assertEqual(new["oc_platform"], "Comet Lake")
        self.assertEqual(fixed["oc_platform"]["old"], "Ice Lake")
        self.assertEqual((new["cpu_generation"], new["cpu_codename"]), (10, "Comet Lake"))
        self.assertNotIn("cpu_generation", fixed)

    def test_real_ice_lake_is_left_alone(self):
        m = fx.build_laptop_tigerlake(self.root())
        m.cpu("GenuineIntel", 6, 0x7E, 5, "Intel(R) Core(TM) i7-1065G7 CPU @ 1.30GHz", cores=4, threads=8)
        profile = fx.hackmate_profile_tigerlake()
        profile.update(cpu_name="Intel(R) Core(TM) i7-1065G7 CPU @ 1.30GHz", cpu_generation=10,
                       cpu_codename="Ice Lake", oc_platform="Ice Lake", smbios_model="MacBookPro16,2")
        _, fixed, _ = self.run_reconcile(profile)
        self.assertFalse({"cpu_generation", "cpu_codename", "oc_platform"} & set(fixed))

    def test_generation_11_follows_hackmates_form_factor_rule(self):
        m = fx.build_desktop_z390(self.root())
        m.cpu("GenuineIntel", 6, 0xA7, 1, "11th Gen Intel(R) Core(TM) i5-11400 @ 2.60GHz", cores=6, threads=12)
        profile = fx.hackmate_profile_z390()
        profile.update(cpu_generation=0, cpu_codename="", oc_platform="Unknown")
        new, _, _ = self.run_reconcile(profile)
        self.assertEqual((new["cpu_generation"], new["cpu_codename"], new["oc_platform"]),
                         (11, "Rocket Lake", "Rocket Lake"))

    def test_xeon_workstation_is_not_touched(self):
        m = fx.build_desktop_z390(self.root())
        m.cpu("GenuineIntel", 6, 0x55, 4, "Intel(R) Xeon(R) W-2145 CPU @ 3.70GHz", cores=8, threads=16)
        profile = fx.hackmate_profile_z390()
        profile.update(cpu_generation=0, cpu_codename="", oc_platform="Unknown")
        result = hwprobe.reconcile_full(profile, hwprobe.collect(self.root()))
        self.assertEqual(result["profile"]["cpu_generation"], 0)
        self.assertTrue(any(n["field"] == "cpu_generation" for n in result["notes"]))


class Amd(ReconcileCase):
    def test_zen2_desktop(self):
        self.use_stub_hackmate()
        fx.build_desktop_ryzen(self.root())
        new, fixed, _ = self.run_reconcile(fx.hackmate_profile_ryzen())
        self.assertEqual(new["cpu_vendor"], "amd")
        self.assertEqual((new["cpu_generation"], new["cpu_codename"], new["oc_platform"]), (10, "Zen 2", "Ryzen"))
        self.assertNotIn("cpu_generation", fixed)
        # with the vendor fixed, HackMate's own rule now yields the AMD model
        self.assertEqual(new["smbios_model"], "MacPro7,1")
        self.assertEqual(fixed["smbios_model"]["old"], "iMac20,1")

    def test_unknown_amd_name_gets_generation_from_family(self):
        fx.build_desktop_ryzen(self.root())
        profile = fx.hackmate_profile_ryzen()
        profile.update(cpu_codename="AMD (unknown)", cpu_generation=8)
        new, fixed, _ = self.run_reconcile(profile)
        self.assertEqual((new["cpu_generation"], new["cpu_codename"]), (10, "Zen 2"))
        self.assertIn("17_71H", fixed["cpu_codename"]["reason"])

    def test_apu_suffix_in_hackmates_codename_is_kept(self):
        m = fx.build_desktop_ryzen(self.root())
        m.cpu("AuthenticAMD", 25, 0x50, 0, "AMD Ryzen 7 5700G with Radeon Graphics", cores=8, threads=16)
        profile = fx.hackmate_profile_ryzen()
        profile.update(cpu_codename="Zen 3 APU", cpu_generation=11)
        _, fixed, _ = self.run_reconcile(profile)
        self.assertFalse({"cpu_generation", "cpu_codename"} & set(fixed))

    def test_nvidia_and_addresses(self):
        fx.build_desktop_ryzen(self.root())
        new, fixed, _ = self.run_reconcile(fx.hackmate_profile_ryzen())
        self.assertEqual((new["gpu_vendor"], new["gpu_device_id"], new["dgpu_vendor"]), ("nvidia", "10de:2504", ""))
        self.assertNotIn("gpu_vendor", fixed)
        self.assertEqual((new["ethernet_pci_device"], new["ethernet_pci_function"]), (-1, -1))
        # codec: card0 is the NVIDIA HDMI audio, the ALC892 is on card1
        self.assertEqual(new["audio_codec"], "Realtek ALC892")
        self.assertIn("HDMI", fixed["audio_codec"]["reason"])
        # the HD-audio controller is at 0b:00.4, not on the root bus: its address is not rewritten
        self.assertNotIn("audio_pci_device", fixed)


class Audio(ReconcileCase):
    def test_codec_on_card1_behind_hdmi_card0(self):
        fx.build_desktop_z390(self.root())
        new, fixed, _ = self.run_reconcile(fx.hackmate_profile_z390(hdmi_first=True))
        self.assertEqual(fixed["audio_codec"]["old"], "ATI R6xx HDMI")
        # keeps "ALC1220" in the string: that is the key HackMate's layout table matches on
        self.assertEqual(new["audio_codec"], "Realtek ALCS1220A (ALC1220)")
        self.assertIn("ALC1220", new["audio_codec"])

    def test_right_codec_is_not_rewritten(self):
        fx.build_desktop_z390(self.root(), hdmi_first=False)
        new, fixed, _ = self.run_reconcile(fx.hackmate_profile_z390(hdmi_first=False))
        self.assertEqual(new["audio_codec"], "Realtek ALC1220")
        self.assertNotIn("audio_codec", fixed)

    def test_controller_ids_in_place_of_a_codec_are_replaced(self):
        fx.build_desktop_z390(self.root())
        profile = fx.hackmate_profile_z390()
        profile["audio_codec"] = "8086:a348"
        new, _, _ = self.run_reconcile(profile)
        self.assertEqual(new["audio_codec"], "Realtek ALCS1220A (ALC1220)")

    def test_dell_alc3246_is_alc256(self):
        m = fx.build_thinkpad_t480s(self.root())
        m.codec(0, 0, 0x10EC0256, "ALC3246", "Realtek", "00:1f.3", subsystem_id=0x10280792)
        profile = fx.hackmate_profile_t480s()
        profile["audio_codec"] = "Realtek ALC3246"
        new, fixed, _ = self.run_reconcile(profile)
        self.assertEqual(new["audio_codec"], "Realtek ALC256")
        self.assertIn("ALC3246", fixed["audio_codec"]["reason"])

    def test_suffix_variant_is_left_as_hackmate_read_it(self):
        fx.build_desktop_pentium(self.root())
        new, fixed, _ = self.run_reconcile(fx.hackmate_profile_pentium())
        self.assertEqual(new["audio_codec"], "Realtek ALC887-VD")       # already contains ALC887
        self.assertNotIn("audio_codec", fixed)

    def test_non_realtek_codec_only_fills_gaps(self):
        m = fx.build_thinkpad_t480s(self.root())
        m.codec(0, 0, 0x14F15098, "CX20632", "Conexant", "00:1f.3")
        profile = fx.hackmate_profile_t480s()
        profile["audio_codec"] = "Conexant CX20632"
        _, fixed, _ = self.run_reconcile(profile)
        self.assertNotIn("audio_codec", fixed)
        profile["audio_codec"] = ""
        new, _, _ = self.run_reconcile(profile)
        self.assertEqual(new["audio_codec"], "Conexant CX20632")

    def test_no_codec_no_invention(self):
        fx.build_laptop_tigerlake(self.root())
        result = hwprobe.reconcile_full(fx.hackmate_profile_tigerlake(), hwprobe.collect(self.root()))
        self.assertEqual(result["profile"]["audio_codec"], "8086:a0c8")
        self.assertNotIn("audio_codec", self.by_field(result["corrections"]))
        self.assertIn("audio_codec", [n["field"] for n in result["notes"]])


class Network(ReconcileCase):
    def test_wifi_missing_from_pci_ids_was_filed_as_ethernet(self):
        # lspci printed "Network controller: Intel Corporation Device a0f0": no wireless keyword
        m = fx.build_laptop_tigerlake(self.root())
        table = copy.deepcopy(fx.PCI_IDS)
        del table[0x8086][1][0xA0F0]
        m.pci_ids(table)
        profile = fx.hackmate_profile_tigerlake()
        profile.update(ethernet_name="Intel Corporation Device a0f0", ethernet_chipset="",
                       ethernet_pci_device=20, ethernet_pci_function=3,
                       wifi_name="", wifi_chipset="", wifi_pci_device=-1, wifi_pci_function=-1)
        new, fixed, _ = self.run_reconcile(profile)
        self.assertEqual((new["ethernet_name"], new["ethernet_chipset"]), ("", ""))
        self.assertEqual((new["ethernet_pci_device"], new["ethernet_pci_function"]), (-1, -1))
        self.assertEqual(new["wifi_chipset"], "intel")
        self.assertEqual((new["wifi_pci_device"], new["wifi_pci_function"]), (20, 3))
        self.assertIn("a0f0", new["wifi_name"])
        self.assertIn("0200", fixed["ethernet_name"]["reason"])

    def test_mediatek_wifi_gets_no_invented_chipset(self):
        fx.build_laptop_tigerlake(self.root(), wifi=(0x14C3, 0x7961))
        profile = fx.hackmate_profile_tigerlake()
        profile.update(wifi_name="MEDIATEK Corp. MT7921 802.11ax PCIe Wireless Network Adapter [Filogic 330]",
                       wifi_chipset="")
        new, fixed, _ = self.run_reconcile(profile)
        self.assertEqual(new["wifi_chipset"], "")
        self.assertNotIn("wifi_chipset", fixed)
        self.assertNotIn("wifi_name", fixed)

    def test_mediatek_mislabelled_by_hackmate_is_noted_not_overwritten(self):
        fx.build_laptop_tigerlake(self.root(), wifi=(0x14C3, 0x7961))
        profile = fx.hackmate_profile_tigerlake()          # says wifi_chipset "intel"
        result = hwprobe.reconcile_full(profile, hwprobe.collect(self.root()))
        self.assertEqual(result["profile"]["wifi_chipset"], "intel")
        self.assertIn("wifi_chipset", [n["field"] for n in result["notes"]])

    def test_realtek_wifi_behind_bridge(self):
        # HackMate disables Realtek Wi-Fi with an SSDT aimed at (device, function): a wrong pair hits another device
        m = fx.build_desktop_pentium(self.root(), chassis_type=10)
        m.pci("00:1d.0", 0x8086, 0xa338, 0x060400, driver="pcieport")
        m.pci("03:00.0", 0x10EC, 0xC821, 0x028000, parent="00:1d.0", driver="rtw88_8821ce")
        profile = fx.hackmate_profile_pentium()
        profile.update(platform="laptop", wifi_chipset="realtek", wifi_pci_device=0, wifi_pci_function=0,
                       wifi_name="Realtek Semiconductor Co., Ltd. RTL8821CE 802.11ac PCIe Wireless Network Adapter")
        new, fixed, _ = self.run_reconcile(profile)
        self.assertEqual(new["wifi_chipset"], "realtek")
        self.assertEqual((new["wifi_pci_device"], new["wifi_pci_function"]), (-1, -1))

    def test_hackmates_choice_among_two_nics_is_kept(self):
        m = fx.build_desktop_z390(self.root())
        m.pci("00:1c.0", 0x8086, 0xa338, 0x060400, driver="pcieport")
        m.pci("04:00.0", 0x8086, 0x15F3, 0x020000, parent="00:1c.0", driver="igc")
        profile = fx.hackmate_profile_z390()
        profile.update(ethernet_chipset="i225", ethernet_name="Intel Corporation Ethernet Controller I225-V",
                       ethernet_pci_device=0, ethernet_pci_function=0)
        new, fixed, _ = self.run_reconcile(profile)
        self.assertEqual(new["ethernet_chipset"], "i225")
        self.assertEqual((new["ethernet_pci_device"], new["ethernet_pci_function"]), (-1, -1))

    def test_onboard_nic_address_is_filled_in(self):
        fx.build_desktop_z390(self.root())
        profile = fx.hackmate_profile_z390()
        profile.update(ethernet_pci_device=-1, ethernet_pci_function=-1)
        new, _, _ = self.run_reconcile(profile)
        self.assertEqual((new["ethernet_pci_device"], new["ethernet_pci_function"]), (31, 6))

    def test_failed_network_probe_does_not_clear_ethernet(self):
        from unittest import mock

        fx.build_desktop_z390(self.root())
        with mock.patch("hwprobe.devices.collect_network", side_effect=OSError("boom")):
            facts = hwprobe.collect(self.root())
        self.assertEqual(facts["network"]["ethernet"], [])
        new, corrections = hwprobe.reconcile(fx.hackmate_profile_z390(), facts)
        self.assertEqual(new["ethernet_chipset"], "i219")
        self.assertNotIn("ethernet_name", self.by_field(corrections))

    def test_unknown_nic_does_not_erase_hackmates_match(self):
        m = fx.build_desktop_pentium(self.root())
        d = m.pci_dir("02:00.0")
        m.file(f"{d}/vendor", "0x1d6a")                       # Aquantia: no key in HackMate's vocabulary
        m.file(f"{d}/device", "0x07b1")
        profile = fx.hackmate_profile_pentium()
        profile.update(ethernet_chipset="rtl8111")
        result = hwprobe.reconcile_full(profile, hwprobe.collect(self.root()))
        self.assertEqual(result["profile"]["ethernet_chipset"], "rtl8111")
        self.assertIn("ethernet_chipset", [n["field"] for n in result["notes"]])


class Storage(ReconcileCase):
    def test_nvme_hidden_by_vmd_is_not_declared_present(self):
        fx.build_laptop_tigerlake(self.root(), vmd_driver=False)
        profile = fx.hackmate_profile_tigerlake()
        profile.update(nvme_present=False)
        new, fixed, _ = self.run_reconcile(profile)
        self.assertIs(new["nvme_present"], False)
        self.assertNotIn("nvme_present", fixed)

    def test_nvme_in_vmd_domain_gets_no_pci_path(self):
        fx.build_laptop_tigerlake(self.root())
        new, fixed, _ = self.run_reconcile(fx.hackmate_profile_tigerlake())
        self.assertEqual((new["nvme_pci_device"], new["nvme_pci_function"]), (-1, -1))
        self.assertNotIn("nvme_pci_device", fixed)

    def test_nvme_found_by_class_code(self):
        fx.build_desktop_z390(self.root())
        profile = fx.hackmate_profile_z390()
        profile.update(nvme_present=False, nvme_pci_device=-1, nvme_pci_function=-1)
        new, fixed, _ = self.run_reconcile(profile)
        self.assertIs(new["nvme_present"], True)
        self.assertIn("0108", fixed["nvme_present"]["reason"])

    def test_nvme_is_never_switched_off(self):
        fx.build_desktop_pentium(self.root())                 # SATA only
        profile = fx.hackmate_profile_pentium()
        profile.update(nvme_present=True)
        new, _, _ = self.run_reconcile(profile)
        self.assertIs(new["nvme_present"], True)


class Graphics(ReconcileCase):
    def test_roles_from_topology_when_hackmate_swapped_them(self):
        fx.build_desktop_z390(self.root())
        profile = fx.hackmate_profile_z390()
        intel_name, amd_name = profile["gpu_name"], profile["dgpu_name"]
        profile.update(gpu_name=amd_name, gpu_vendor="amd", gpu_device_id="1002:67df",
                       dgpu_name=intel_name, dgpu_vendor="intel", dgpu_device_id="8086:3e98")
        new, fixed, _ = self.run_reconcile(profile)
        self.assertEqual((new["gpu_vendor"], new["gpu_device_id"]), ("intel", "8086:3e98"))
        self.assertEqual((new["dgpu_vendor"], new["dgpu_device_id"]), ("amd", "1002:67df"))
        # HackMate's own strings are reused, since its framebuffer logic greps them
        self.assertEqual((new["gpu_name"], new["dgpu_name"]), (intel_name, amd_name))

    def test_missed_discrete_gpu_is_added(self):
        fx.build_desktop_z390(self.root())
        profile = fx.hackmate_profile_z390()
        profile.update(dgpu_name="", dgpu_vendor="", dgpu_device_id="")
        new, _, _ = self.run_reconcile(profile)
        self.assertEqual((new["dgpu_vendor"], new["dgpu_device_id"]), ("amd", "1002:67df"))
        self.assertIn("Radeon RX", new["dgpu_name"])

    def test_resizable_bar_read_from_config_space(self):
        fx.build_desktop_z390(self.root())
        new, fixed, _ = self.run_reconcile(fx.hackmate_profile_z390())
        self.assertIs(new["resizable_bar"], True)
        self.assertIn("8192", fixed["resizable_bar"]["reason"])

    def test_amd_gpu_of_unknown_role_is_left_alone(self):
        m = fx.build_desktop_ryzen(self.root())
        m.cpu("AuthenticAMD", 25, 0x50, 0, "AMD Ryzen 7 5700G with Radeon Graphics", cores=8, threads=16)
        m.pci("00:08.2", 0x1022, 0x1483, 0x060400, driver="pcieport")
        m.pci("0d:00.0", 0x1002, 0x9999, 0x030000, parent="00:08.2", driver="amdgpu")   # id in no table
        profile = fx.hackmate_profile_ryzen()
        result = hwprobe.reconcile_full(profile, hwprobe.collect(self.root()))
        self.assertEqual(result["profile"]["gpu_vendor"], "nvidia")
        self.assertIn("gpu_vendor", [n["field"] for n in result["notes"]])

    def test_virtual_gpu_only(self):
        m = fx.Machine(self.root())
        m.pci_root()
        m.pci("00:02.0", 0x1234, 0x1111, 0x030000, driver="bochs-drm")
        profile = {"gpu_name": "Device 1234:1111", "gpu_vendor": "", "gpu_device_id": "1234:1111"}
        _, fixed, _ = self.run_reconcile(profile)
        self.assertFalse({"gpu_vendor", "gpu_name", "gpu_device_id"} & set(fixed))


class Misc(ReconcileCase):
    def test_thunderbolt_and_i2c_touchpad(self):
        fx.build_laptop_tigerlake(self.root())
        new, fixed, _ = self.run_reconcile(fx.hackmate_profile_tigerlake())
        self.assertIs(new["has_thunderbolt"], True)
        self.assertEqual(new["touchpad_type"], "i2c")
        self.assertNotIn("touchpad_type", fixed)
        self.assertEqual(new["oc_platform"], "Tiger Lake")

    def test_chipset_filled_from_lpc_bridge_only_when_empty(self):
        fx.build_desktop_z390(self.root())
        profile = fx.hackmate_profile_z390()
        profile["chipset"] = ""
        new, fixed, _ = self.run_reconcile(profile)
        self.assertEqual(new["chipset"], "Z390")
        self.assertIn("8086:a305", fixed["chipset"]["reason"])
        profile["chipset"] = "Z370"
        result = hwprobe.reconcile_full(profile, hwprobe.collect(self.root()))
        self.assertEqual(result["profile"]["chipset"], "Z370")
        self.assertIn("chipset", [n["field"] for n in result["notes"]])

    def test_profile_from_facts_alone(self):
        fx.build_desktop_z390(self.root())
        new, _ = hwprobe.reconcile({}, hwprobe.collect(self.root()))
        self.assertEqual((new["cpu_vendor"], new["cpu_generation"], new["platform"]), ("intel", 9, "desktop"))
        self.assertEqual((new["gpu_vendor"], new["dgpu_vendor"]), ("intel", "amd"))
        self.assertEqual((new["ethernet_chipset"], new["nvme_present"]), ("i219", True))
        self.assertEqual(new["touchpad_type"], "n/a")


class WithRealHackMate(ReconcileCase):
    """Runs only when a real HackMate checkout is available (HACKMATE_SRC or /opt/hackmate/src)."""

    MACHINES = (
        (fx.build_thinkpad_t480s, fx.hackmate_profile_t480s),
        (fx.build_desktop_z390, fx.hackmate_profile_z390),
        (fx.build_desktop_ryzen, fx.hackmate_profile_ryzen),
        (fx.build_laptop_tigerlake, fx.hackmate_profile_tigerlake),
        (fx.build_desktop_pentium, fx.hackmate_profile_pentium),
    )

    def test_field_names_and_types_match_the_dataclass(self):
        self.use_real_hackmate()
        defaults = upstream.empty_profile()
        self.assertIsNotNone(defaults)
        for build, profile in self.MACHINES:
            with self.subTest(build.__name__):
                build(self.root(build.__name__))
                new, corrections = hwprobe.reconcile(profile(), hwprobe.collect(self.root(build.__name__)))
                self.assertLessEqual(set(new), set(defaults))
                for c in corrections:
                    self.assertIs(type(c["new"]), type(defaults[c["field"]]), c["field"])

    def test_vocabulary_is_hackmates(self):
        self.use_real_hackmate()
        hardware = upstream._module("hardware")

        oc_values = set(hardware._OC_PLATFORM_MAP.values()) | {v[2] for v in hardware.INTEL_GENERATIONS.values()} \
            | {"Rocket Lake", "Meteor Lake", "Ryzen"}
        from hwprobe import cpu as cpu_mod
        smbios_gens = {gen for gen, _platform in hardware.SMBIOS_MAP}
        for model, (_, _klass, cands) in cpu_mod._INTEL_FAM6.items():
            for gen, _codename, oc in cands:
                with self.subTest(model=hex(model)):
                    self.assertIn(oc, oc_values)
                    self.assertIn(gen, smbios_gens)
        kexts = upstream._module("kexts")
        from hwprobe import tables
        eth_keys = {key for key, _ in tables.ETHERNET_IDS.values() if key}
        with open(kexts.__file__, encoding="utf-8") as fh:
            source = fh.read()
        for key in eth_keys:
            with self.subTest(ethernet=key):
                self.assertIn(f'"{key}"', source)

    def test_smbios_and_warnings_from_upstream(self):
        self.use_real_hackmate()
        fx.build_desktop_pentium(self.root())
        new, fixed, _ = self.run_reconcile(fx.hackmate_profile_pentium())
        self.assertEqual(new["smbios_model"], "iMac19,1")
        fx.build_desktop_ryzen(self.root("r"))
        new, fixed, _ = self.run_reconcile(fx.hackmate_profile_ryzen(), self.root("r"))
        self.assertEqual(new["smbios_model"], "MacPro7,1")

    def test_alcs1220a_string_resolves_to_a_layout(self):
        self.use_real_hackmate()
        self.assertIs(upstream.alc_supported("Realtek ALCS1220A (ALC1220)"), True)
        self.assertIs(upstream.alc_supported("Realtek ALC256"), True)
        self.assertIs(upstream.alc_supported("Realtek ALC3246"), False)

    def test_spec_round_trip(self):
        self.use_real_hackmate()
        hardware = upstream._module("hardware")
        fx.build_desktop_z390(self.root())
        new, _, _ = self.run_reconcile(fx.hackmate_profile_z390())
        path = self.root("spec.json")
        self.assertTrue(upstream.save_spec(new, path))
        loaded, _ = hardware.load_spec(path)
        loaded = hardware.profile_to_dict(loaded)
        self.assertEqual({k: loaded[k] for k in new}, new)


if __name__ == "__main__":
    unittest.main()
