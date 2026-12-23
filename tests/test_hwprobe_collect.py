"""hwprobe.collect(): raw facts read from synthetic sysfs/procfs trees."""

from __future__ import annotations

import json
import os
import struct
import unittest
from unittest import mock

import hwprobe_fixtures as fx
from hwprobe_fixtures import ProbeCase

import hwprobe
from hwprobe import audio, cpu, dmi, pci
from hwprobe.util import Tree


class ThinkPadT480s(ProbeCase):
    def setUp(self):
        super().setUp()
        fx.build_thinkpad_t480s(self.root())
        self.facts = hwprobe.collect(self.root())

    def test_no_errors_and_json_serializable(self):
        self.assertEqual(self.facts["errors"], [])
        json.dumps(self.facts)
        self.assertEqual(self.facts["hwprobe_facts"], hwprobe.FACTS_VERSION)

    def test_cpu_from_cpuid_signature(self):
        c = self.facts["cpu"]
        self.assertEqual((c["vendor"], c["family"], c["model"], c["stepping"]), ("intel", 6, 0x8E, 10))
        self.assertEqual(c["class"], "client")
        self.assertEqual({k["generation"] for k in c["candidates"]}, {8})
        self.assertIn("Kaby Lake-R", [k["codename"] for k in c["candidates"]])
        self.assertEqual((c["cores"], c["threads"]), (4, 8))
        self.assertTrue(c["flags"]["avx2"])

    def test_gpu_is_the_integrated_one(self):
        gpus = self.facts["gpus"]
        self.assertEqual(len(gpus), 1)
        self.assertEqual((gpus[0]["vendor"], gpus[0]["role"], gpus[0]["ids"]), ("intel", "igpu", "8086:5917"))
        self.assertEqual(gpus[0]["name"], "Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620]")

    def test_audio_codec_by_numeric_id(self):
        a = self.facts["audio"]
        self.assertEqual(len(a["codecs"]), 2)
        self.assertEqual((a["onboard"]["vendor"], a["onboard"]["model"]), ("Realtek", "ALC257"))
        self.assertEqual(a["onboard"]["vendor_id"], "0x10ec0257")
        hdmi = [c for c in a["codecs"] if c["display_audio"]]
        self.assertEqual(len(hdmi), 1)
        self.assertEqual(a["onboard"]["controller"], "0000:00:1f.3")
        self.assertTrue(a["onboard"]["controller_on_root_bus"])

    def test_ethernet_and_wifi_split_by_pci_class(self):
        net = self.facts["network"]
        self.assertEqual([e["chipset"] for e in net["ethernet"]], ["i219"])
        eth = net["ethernet"][0]
        self.assertEqual((eth["on_root_bus"], eth["pci_device"], eth["pci_function"]), (True, 31, 6))
        self.assertEqual(eth["oc_path"], "PciRoot(0x0)/Pci(0x1F,0x6)")
        wifi = net["wifi"][0]
        self.assertEqual((wifi["chipset"], wifi["ids"], wifi["on_root_bus"]), ("intel", "8086:24fd", False))
        self.assertTrue(wifi["driver_confirms_wifi"])
        # full path through the root port, which HackMate's device/function pair cannot express
        self.assertEqual(wifi["oc_path"], "PciRoot(0x0)/Pci(0x1C,0x0)/Pci(0x0,0x0)")

    def test_storage(self):
        st = self.facts["storage"]
        kinds = {c["address"]: c["kind"] for c in st["controllers"]}
        self.assertEqual(kinds, {"0000:3e:00.0": "nvme"})
        disks = {d["name"]: d for d in st["disks"]}
        self.assertEqual(disks["nvme0n1"]["transport"], "nvme")
        self.assertTrue(disks["nvme0n1"]["internal"])
        self.assertEqual(disks["nvme0n1"]["problem"]["level"], "warn")      # PM981 (MZVLB...)
        self.assertEqual(disks["sda"]["transport"], "usb")
        self.assertFalse(disks["sda"]["internal"])
        self.assertNotIn("serial", json.dumps(st).lower())

    def test_platform_is_laptop_from_chassis(self):
        self.assertEqual(self.facts["dmi"]["chassis_type"], 10)
        p = self.facts["platform"]
        self.assertEqual((p["form_factor"], p["confidence"], p["conflict"]), ("laptop", "alta", False))
        self.assertTrue(self.facts["power"]["has_system_battery"])

    def test_firmware_state_with_sources(self):
        fw = self.facts["firmware"]
        self.assertEqual(fw["boot_mode"]["value"], "uefi")
        self.assertEqual(fw["efi_bits"], 64)
        self.assertEqual(fw["secure_boot"], {"value": False, "source": "variabile EFI SecureBoot"})
        self.assertIs(fw["cfg_lock"]["value"], True)
        self.assertEqual(fw["cfg_lock"]["source"], "MSR 0xE2 bit 15")
        self.assertIs(fw["vt_d"]["value"], True)
        self.assertIs(fw["tpm"]["value"], True)
        self.assertIs(fw["virtual_machine"]["value"], False)

    def test_acpi_namespace(self):
        a = self.facts["acpi"]
        self.assertIn("DSDT", a["tables"])
        self.assertEqual(a["dynamic_tables"], ["SSDT10"])
        self.assertEqual(a["ssdt_count"], 2)
        self.assertEqual([e["name"] for e in a["embedded_controllers"]], ["EC"])
        self.assertTrue(a["has_lid"] and a["has_ac_adapter"])
        self.assertEqual(len(a["batteries"]), 1)

    def test_bluetooth_and_memory(self):
        bt = self.facts["usb"]["bluetooth"]
        self.assertEqual([(b["ids"], b["vendor_label"]) for b in bt], [("8087:0a2b", "Intel")])
        self.assertEqual(self.facts["memory"]["usable_mb"], 15900)

    def test_smbus_touchpad_is_not_i2c(self):
        tp = self.facts["input"]["touchpad"]
        self.assertEqual((tp["type"], tp["confidence"]), ("ps2", "alta"))
        self.assertEqual(tp["name"], "Synaptics TM3276-031")
        # the TrackPoint is a pointing stick, not a touchpad
        self.assertEqual(len(self.facts["input"]["touchpads"]), 1)

    def test_mobile_lpc_has_no_chipset_sku(self):
        self.assertEqual(self.facts["chipset"]["model"], "")
        self.assertEqual(self.facts["chipset"]["lpc_ids"], "8086:9d4e")


class ThinkPadWithoutBattery(ProbeCase):
    def test_still_a_laptop_when_the_battery_driver_is_not_loaded(self):
        fx.build_thinkpad_t480s(self.root(), battery=False)
        facts = hwprobe.collect(self.root())
        self.assertFalse(facts["power"]["has_system_battery"])           # no /sys/class/power_supply/BAT0
        self.assertEqual(len(facts["acpi"]["batteries"]), 1)             # but the ACPI device is there
        self.assertEqual(facts["platform"]["form_factor"], "laptop")
        self.assertEqual(facts["platform"]["confidence"], "alta")

    def test_notebook_chassis_without_battery_or_lid_is_not_trusted(self):
        # mini PC on a laptop board: chassis type "Notebook", ACPI namespace readable, nothing portable in it
        m = fx.build_desktop_pentium(self.root(), chassis_type=10)
        m.acpi_device("PNP0C0C:00", "PNP0C0C", "\\_SB_.PWRB")
        p = hwprobe.collect(self.root())["platform"]
        self.assertEqual((p["form_factor"], p["conflict"]), ("", True))
        profile, corrections = hwprobe.reconcile(fx.hackmate_profile_pentium(), hwprobe.collect(self.root()))
        self.assertEqual(profile["platform"], "desktop")

    def test_notebook_chassis_alone_when_acpi_is_unreadable(self):
        fx.build_desktop_pentium(self.root(), chassis_type=10)
        p = hwprobe.collect(self.root())["platform"]
        self.assertEqual((p["form_factor"], p["confidence"]), ("laptop", "media"))


class DesktopZ390(ProbeCase):
    def setUp(self):
        super().setUp()
        fx.build_desktop_z390(self.root())
        self.facts = hwprobe.collect(self.root())

    def test_cpu_coffee_lake_refresh(self):
        c = self.facts["cpu"]
        self.assertEqual((c["model"], c["stepping"]), (0x9E, 13))
        self.assertIn(9, {k["generation"] for k in c["candidates"]})
        self.assertEqual(cpu.pick_candidate(c)["codename"], "Coffee Lake Refresh")
        self.assertEqual(cpu.pick_candidate(c)["oc_platform"], "Coffee Lake")

    def test_two_gpus_with_roles(self):
        roles = {g["ids"]: (g["vendor"], g["role"]) for g in self.facts["gpus"]}
        self.assertEqual(roles, {"8086:3e98": ("intel", "igpu"), "1002:67df": ("amd", "dgpu")})
        rx = next(g for g in self.facts["gpus"] if g["vendor"] == "amd")
        self.assertFalse(rx["on_root_bus"])
        self.assertEqual(rx["oc_path"], "PciRoot(0x0)/Pci(0x1,0x0)/Pci(0x0,0x0)")
        self.assertEqual(rx["rebar"]["current_size_mb"], 8192)

    def test_onboard_codec_found_on_card1(self):
        on = self.facts["audio"]["onboard"]
        self.assertEqual((on["card"], on["model"], on["vendor_id"]), (1, "ALCS1220A", "0x10ec1168"))
        self.assertEqual(on["linux_name"], "ALC1220")
        card0 = [c for c in self.facts["audio"]["codecs"] if c["card"] == 0]
        self.assertTrue(all(c["display_audio"] for c in card0))

    def test_chipset_from_lpc_bridge(self):
        self.assertEqual(self.facts["chipset"]["model"], "Z390")

    def test_exact_opencore_paths(self):
        self.assertEqual(self.facts["oc_paths"], {
            "igpu": ["PciRoot(0x0)/Pci(0x2,0x0)"],
            "dgpu": ["PciRoot(0x0)/Pci(0x1,0x0)/Pci(0x0,0x0)"],
            "audio": ["PciRoot(0x0)/Pci(0x1F,0x3)"],
            "ethernet": ["PciRoot(0x0)/Pci(0x1F,0x6)"],
            "wifi": [],
            "nvme": ["PciRoot(0x0)/Pci(0x1B,0x0)/Pci(0x0,0x0)"],
        })

    def test_firmware_and_platform(self):
        self.assertIs(self.facts["firmware"]["cfg_lock"]["value"], False)
        self.assertIs(self.facts["firmware"]["vt_d"]["value"], False)
        self.assertEqual(self.facts["platform"]["form_factor"], "desktop")
        self.assertEqual(self.facts["dmi"]["product_name"], "")      # "System Product Name" is a filler
        self.assertEqual(self.facts["dmi"]["board_name"], "ROG STRIX Z390-E GAMING")

    def test_storage_controllers(self):
        kinds = sorted(c["kind"] for c in self.facts["storage"]["controllers"])
        self.assertEqual(kinds, ["ahci", "nvme"])
        hdd = next(d for d in self.facts["storage"]["disks"] if d["name"] == "sda")
        self.assertEqual((hdd["transport"], hdd["rotational"]), ("sata", True))

    def test_sata_raid_mode(self):
        fx.build_desktop_z390(self.root("raid"), sata_raid=True)
        facts = hwprobe.collect(self.root("raid"))
        raid = [c for c in facts["storage"]["controllers"] if c["kind"] == "raid"]
        self.assertEqual(len(raid), 1)
        self.assertTrue(raid[0]["intel_rst"])


class DesktopRyzen(ProbeCase):
    def setUp(self):
        super().setUp()
        fx.build_desktop_ryzen(self.root())
        self.facts = hwprobe.collect(self.root())

    def test_cpu_zen2(self):
        c = self.facts["cpu"]
        self.assertEqual((c["vendor"], c["family"], c["model"], c["amd_zen"], c["apu"]),
                         ("amd", 23, 0x71, "Zen 2", False))

    def test_nvidia_is_discrete(self):
        self.assertEqual([(g["vendor"], g["role"]) for g in self.facts["gpus"]], [("nvidia", "dgpu")])

    def test_realtek_nic_behind_bridge(self):
        eth = self.facts["network"]["ethernet"][0]
        self.assertEqual((eth["chipset"], eth["on_root_bus"]), ("rtl8111", False))
        self.assertEqual(eth["oc_path"], "PciRoot(0x0)/Pci(0x1,0x3)/Pci(0x0,0x0)")
        self.assertEqual(self.facts["network"]["wifi"], [])

    def test_onboard_codec_is_not_the_nvidia_one(self):
        on = self.facts["audio"]["onboard"]
        self.assertEqual((on["card"], on["model"]), (1, "ALC892"))
        self.assertFalse(on["controller_on_root_bus"])

    def test_firmware(self):
        fw = self.facts["firmware"]
        self.assertIs(fw["secure_boot"]["value"], True)
        self.assertIs(fw["vt_d"]["value"], True)
        self.assertIn("IVRS", fw["vt_d"]["source"])
        self.assertIsNone(fw["cfg_lock"]["value"])                   # not an Intel CPU

    def test_peripheral_batteries_do_not_make_a_laptop(self):
        for name, kwargs in (("mouse", {"mouse_battery": True}), ("ups", {"ups": True})):
            with self.subTest(name):
                fx.build_desktop_ryzen(self.root(name), **kwargs)
                facts = hwprobe.collect(self.root(name))
                self.assertFalse(facts["power"]["has_system_battery"])
                self.assertEqual(len(facts["power"]["peripheral_batteries"]), 1)
                self.assertEqual((facts["platform"]["form_factor"], facts["platform"]["conflict"]),
                                 ("desktop", False))


class LaptopTigerLake(ProbeCase):
    def setUp(self):
        super().setUp()
        fx.build_laptop_tigerlake(self.root())
        self.facts = hwprobe.collect(self.root())

    def test_cpu(self):
        c = self.facts["cpu"]
        self.assertEqual(c["model"], 0x8C)
        self.assertEqual([k["generation"] for k in c["candidates"]], [11])

    def test_vmd_controller_and_hidden_nvme(self):
        ctrls = {c["address"]: c for c in self.facts["storage"]["controllers"]}
        self.assertEqual(ctrls["0000:00:0e.0"]["kind"], "vmd")
        self.assertEqual(ctrls["10000:e1:00.0"]["kind"], "nvme")
        self.assertTrue(ctrls["10000:e1:00.0"]["behind_vmd"])
        disk = self.facts["storage"]["disks"][0]
        self.assertTrue(disk["behind_vmd"])

    def test_vmd_without_linux_driver(self):
        fx.build_laptop_tigerlake(self.root("novmd"), vmd_driver=False)
        facts = hwprobe.collect(self.root("novmd"))
        self.assertEqual([c["kind"] for c in facts["storage"]["controllers"]], ["vmd"])
        self.assertEqual(facts["storage"]["disks"], [])

    def test_cnvi_wifi_on_root_bus(self):
        w = self.facts["network"]["wifi"][0]
        self.assertEqual((w["chipset"], w["on_root_bus"], w["pci_device"], w["pci_function"]),
                         ("intel", True, 20, 3))
        self.assertEqual(self.facts["network"]["ethernet"], [])

    def test_thunderbolt(self):
        self.assertTrue(self.facts["thunderbolt"]["present"])

    def test_i2c_hid_touchpad(self):
        tp = self.facts["input"]["touchpad"]
        self.assertEqual((tp["type"], tp["confidence"], tp["acpi_hid"]), ("i2c", "alta", "DELL0991"))

    def test_sof_audio_has_no_codec_but_says_why(self):
        a = self.facts["audio"]
        self.assertIsNone(a["onboard"])
        self.assertIn("SOF", a["note"])

    def test_mediatek_wifi_has_no_hackmate_chipset(self):
        fx.build_laptop_tigerlake(self.root("mtk"), wifi=(0x14C3, 0x7961))
        w = hwprobe.collect(self.root("mtk"))["network"]["wifi"][0]
        self.assertEqual((w["chipset"], w["ids"]), ("", "14c3:7961"))
        self.assertIn("MediaTek", w["vendor_label"])


class DesktopPentium(ProbeCase):
    def setUp(self):
        super().setUp()
        fx.build_desktop_pentium(self.root())
        self.facts = hwprobe.collect(self.root())

    def test_generation_from_cpuid_not_from_name(self):
        c = self.facts["cpu"]
        self.assertEqual((c["model"], c["stepping"], c["class"]), (0x9E, 10, "client"))
        first = cpu.pick_candidate(c)
        self.assertEqual((first["generation"], first["codename"], first["oc_platform"]),
                         (8, "Coffee Lake", "Coffee Lake"))
        self.assertIs(c["flags"]["avx2"], False)

    def test_legacy_boot(self):
        fw = self.facts["firmware"]
        self.assertEqual(fw["boot_mode"]["value"], "legacy")
        self.assertIs(fw["secure_boot"]["value"], False)

    def test_codec_suffix_dropped(self):
        on = self.facts["audio"]["onboard"]
        self.assertEqual((on["model"], on["linux_name"], on["renamed_by_linux"]), ("ALC887", "ALC887-VD", True))

    def test_chipset(self):
        self.assertEqual(self.facts["chipset"]["model"], "H310")


class Robustness(ProbeCase):
    def test_empty_tree(self):
        os.makedirs(self.root())
        facts = hwprobe.collect(self.root())
        json.dumps(facts)
        self.assertEqual(facts["errors"], [])
        self.assertEqual(facts["pci"], [])
        self.assertEqual(facts["cpu"]["vendor"], "")
        self.assertIsNone(facts["firmware"]["boot_mode"]["value"])
        self.assertEqual(facts["platform"]["form_factor"], "")
        hwprobe.run_checks(facts)
        hwprobe.summary(facts)

    def test_missing_root(self):
        facts = hwprobe.collect(os.path.join(self.tmp, "does", "not", "exist"))
        self.assertEqual(facts["pci"], [])
        json.dumps(facts)

    def test_garbage_everywhere(self):
        m = fx.Machine(self.root())
        junk = bytes(range(256)) * 8
        m.file("/proc/cpuinfo", junk)
        m.file("/proc/meminfo", junk)
        m.file("/proc/bus/input/devices", junk)
        m.file("/sys/class/dmi/id/chassis_type", junk)
        m.file("/sys/firmware/dmi/tables/DMI", junk)
        m.file("/sys/firmware/efi/efivars/SecureBoot-" + fx.EFI_GUID, b"\x01")
        m.file("/dev/cpu/0/msr", b"\x00\x01")
        for name in ("vendor", "device", "class", "config", "revision"):
            m.file(f"/sys/devices/pci0000:00/0000:00:02.0/{name}", junk)
        m.link("/sys/bus/pci/devices/0000:00:02.0", "/sys/devices/pci0000:00/0000:00:02.0")
        m.file("/sys/bus/pci/devices/not-an-address/vendor", "0x8086")
        m.file("/sys/block/sda/size", "not a number")
        m.file("/sys/class/sound/hwC0D0/vendor_id", "zzzz")
        m.file("/sys/bus/acpi/devices/XXXX:00/hid", junk)
        m.file("/sys/class/power_supply/BAT0/type", junk)
        facts = hwprobe.collect(self.root())
        json.dumps(facts)
        self.assertIsInstance(hwprobe.run_checks(facts), list)
        self.assertIsInstance(hwprobe.summary(facts), list)
        profile, corrections = hwprobe.reconcile({"cpu_vendor": "genuineintel"}, facts)
        self.assertEqual(profile["cpu_vendor"], "intel")

    def test_section_failure_is_recorded_not_raised(self):
        fx.build_desktop_pentium(self.root())
        with mock.patch("hwprobe.collect.dmi.collect_dmi", side_effect=RuntimeError("boom")):
            facts = hwprobe.collect(self.root())
        self.assertEqual([e["section"] for e in facts["errors"]], ["dmi"])
        self.assertIn("boom", facts["errors"][0]["error"])
        self.assertEqual(facts["cpu"]["model"], 0x9E)                 # the other sections still ran
        ids = [c["id"] for c in hwprobe.run_checks(facts)]
        self.assertIn("rilevazione-parziale", ids)

    def test_msr_unreadable_degrades_to_unknown(self):
        fx.build_desktop_pentium(self.root())
        os.remove(os.path.join(self.root(), "dev/cpu/0/msr"))
        cfg = hwprobe.collect(self.root())["firmware"]["cfg_lock"]
        self.assertIsNone(cfg["value"])
        self.assertIn("msr", cfg["source"])

    def test_cfg_lock_not_read_in_a_virtual_machine(self):
        m = fx.build_desktop_pentium(self.root())
        m.cpu("GenuineIntel", 6, 0x9E, 10, "Intel(R) Pentium(R) Gold G5400 CPU @ 3.70GHz", 2, 4, hypervisor=True)
        fw = hwprobe.collect(self.root())["firmware"]
        self.assertIsNone(fw["cfg_lock"]["value"])
        self.assertIs(fw["virtual_machine"]["value"], True)


class CpuidDecoding(ProbeCase):
    def test_signature_from_eax(self):
        self.assertEqual(cpu.signature_from_eax(0x000806EA), (6, 0x8E, 10))     # i5-8350U
        self.assertEqual(cpu.signature_from_eax(0x000906ED), (6, 0x9E, 13))     # i9-9900K
        self.assertEqual(cpu.signature_from_eax(0x00870F10), (23, 0x71, 0))     # Ryzen 5 3600
        self.assertEqual(cpu.signature_from_eax(0x00A20F12), (25, 0x21, 2))     # Ryzen 5 5600X
        self.assertEqual(cpu.signature_from_eax(0x000306A9), (6, 0x3A, 9))      # Ivy Bridge

    def test_cpuid_device_fills_in_for_a_poor_cpuinfo(self):
        m = fx.Machine(self.root())
        m.file("/proc/cpuinfo", "processor\t: 0\nmodel name\t: Mystery CPU\n")
        leaf0 = struct.pack("<I", 0x16) + b"Genu" + b"ntel" + b"ineI"       # eax, ebx, ecx, edx
        leaf1 = struct.pack("<IIII", 0x000A0655, 0, 0, 0)                   # Comet Lake-S

        def fake_pread(self_, rel, length, offset):
            if rel == "/dev/cpu/0/cpuid":
                return {0: leaf0, 1: leaf1}.get(offset)
            return None

        with mock.patch.object(Tree, "pread", fake_pread):
            c = cpu.collect_cpu(Tree(self.root()))
        self.assertEqual((c["vendor"], c["family"], c["model"], c["stepping"]), ("intel", 6, 0xA5, 5))
        self.assertEqual(c["source"], "/dev/cpu/0/cpuid")
        self.assertEqual(c["candidates"][0]["oc_platform"], "Comet Lake")
        self.assertIsNone(c["flags"]["avx2"])                          # unknown, not "absent"

    def test_intel_model_table(self):
        cases = {
            (0x2A, 7): (2, "Sandy Bridge"), (0x3A, 9): (3, "Ivy Bridge"), (0x3C, 3): (4, "Haswell"),
            (0x45, 1): (4, "Haswell"), (0x3D, 4): (5, "Broadwell"), (0x4E, 3): (6, "Skylake"),
            (0x5E, 3): (6, "Skylake"), (0x8E, 9): (7, "Kaby Lake"), (0x9E, 9): (7, "Kaby Lake"),
            (0x8E, 11): (8, "Whiskey Lake"), (0x7E, 5): (10, "Ice Lake"), (0xA5, 5): (10, "Comet Lake"),
            (0xA6, 0): (10, "Comet Lake"), (0x8C, 1): (11, "Tiger Lake"), (0xA7, 1): (11, "Rocket Lake"),
            (0x97, 2): (12, "Alder Lake"), (0x9A, 3): (12, "Alder Lake"),
        }
        for (model, stepping), (gen, codename) in cases.items():
            with self.subTest(model=hex(model), stepping=stepping):
                _, klass, cands, _ = cpu._intel_fam6(model, stepping)
                self.assertEqual(klass, "client")
                self.assertEqual((cands[0][0], cands[0][1]), (gen, codename))

    def test_non_client_intel_classes(self):
        for model, klass in ((0x7A, "atom"), (0x5C, "atom"), (0x9C, "atom"), (0x55, "hedt"), (0x4F, "hedt"),
                             (0x0F, "legacy"), (0x17, "legacy")):
            with self.subTest(model=hex(model)):
                self.assertEqual(cpu._intel_fam6(model, 1)[1], klass)
        self.assertEqual(cpu._intel_fam6(0xEE, 1)[1], "unknown")
        # first-generation Core: HackMate has a profile for it (generation 1)
        self.assertEqual(cpu._intel_fam6(0x1E, 5)[2][0][:2], (1, "Nehalem/Westmere"))

    def test_one_signature_two_generations_is_not_guessed(self):
        whl_cml = {"model": 0x8E, "stepping": 12,
                   "candidates": [{"generation": g, "codename": c, "oc_platform": c}
                                  for g, c in ((8, "Whiskey Lake"), (10, "Comet Lake"))]}
        decide = cpu.decide_candidate
        self.assertEqual(decide(whl_cml, "Intel(R) Core(TM) i5-8265U CPU @ 1.60GHz")["generation"], 8)
        self.assertEqual(decide(whl_cml, "Intel(R) Core(TM) i5-10210U CPU @ 1.60GHz")["generation"], 10)
        self.assertEqual(decide(whl_cml, "Intel(R) Pentium(R) Gold 6405U CPU @ 2.40GHz")["codename"], "Comet Lake")
        self.assertEqual(decide(whl_cml, "Intel(R) Celeron(R) CPU 4205U @ 1.80GHz")["codename"], "Whiskey Lake")
        self.assertIsNone(decide(whl_cml, "Genuine Intel(R) CPU 0000 @ 1.60GHz"))

    def test_amd_families(self):
        self.assertEqual(cpu._amd(23, 0x01)[1], "Zen")
        self.assertEqual(cpu._amd(23, 0x08)[1], "Zen+")
        self.assertEqual(cpu._amd(23, 0x71)[1], "Zen 2")
        self.assertEqual(cpu._amd(25, 0x21)[1], "Zen 3")
        self.assertEqual(cpu._amd(25, 0x61)[1], "Zen 4")
        self.assertEqual(cpu._amd(21, 0x02)[1], "pre-zen")
        self.assertTrue(cpu._amd(25, 0x50)[2])                         # Cezanne is an APU
        self.assertFalse(cpu._amd(23, 0x71)[2])

    def test_generation_hint_from_name(self):
        hint = cpu.generation_hint_from_name
        self.assertEqual(hint("Intel(R) Core(TM) i7-10700K CPU @ 3.80GHz"), 10)
        self.assertEqual(hint("Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz"), 8)
        self.assertEqual(hint("Intel(R) Core(TM) i7-1065G7 CPU @ 1.30GHz"), 10)
        self.assertEqual(hint("11th Gen Intel(R) Core(TM) i7-1165G7 @ 2.80GHz"), 11)
        self.assertEqual(hint("Intel(R) Pentium(R) Gold G5400 CPU @ 3.70GHz"), 0)
        self.assertEqual(hint("Intel(R) Core(TM) m3-7Y30 CPU @ 1.00GHz"), 0)


class LowLevelParsers(ProbeCase):
    def test_realtek_codec_names_from_ids(self):
        name = audio.canonical_codec_name
        self.assertEqual(name(0x10EC0256, "ALC3246"), ("Realtek", "ALC256"))      # Dell
        self.assertEqual(name(0x10EC0295, "ALC3254"), ("Realtek", "ALC295"))      # Dell/HP
        self.assertEqual(name(0x10EC0887, "ALC887-VD"), ("Realtek", "ALC887"))
        self.assertEqual(name(0x10EC1220, "ALC1220"), ("Realtek", "ALC1220"))
        self.assertEqual(name(0x10EC1168, "ALCS1220A"), ("Realtek", "ALCS1220A"))
        self.assertEqual(name(0x10EC0900, "ALC1150"), ("Realtek", "ALC1150"))
        self.assertEqual(name(0x10EC0B00, "ALCS1200A"), ("Realtek", "ALCS1200A"))
        # other vendors: Linux's name is kept, nothing is invented
        self.assertEqual(name(0x14F15098, "CX20632")[1], "CX20632")

    def test_pci_address_parsing(self):
        self.assertEqual(pci.parse_address("0000:3d:00.0"), (0, 0x3D, 0, 0))
        self.assertEqual(pci.parse_address("10000:e1:00.0"), (0x10000, 0xE1, 0, 0))
        self.assertIsNone(pci.parse_address("3d:00.0"))
        self.assertIsNone(pci.parse_address("pci0000:00"))

    def test_resizable_bar_capability(self):
        caps = pci.parse_config(fx.Machine.config_space(0x1002, 0x73DF, 0x030000, rebar_size_code=14))
        self.assertEqual(caps["rebar"]["current_size_mb"], 16384)
        self.assertEqual(pci.parse_config(b"\x00" * 64).get("rebar"), None)
        self.assertEqual(pci.parse_config(None), {})
        self.assertEqual(pci.parse_config(b"\xff" * 4096).get("header_type"), 0x7F)

    def test_topology_fallback_without_directory_nesting(self):
        # Flat tree (no symlinks into /sys/devices): parent found through the bridge's secondary bus.
        m = fx.Machine(self.root())
        bridge = bytearray(fx.Machine.config_space(0x8086, 0x9D10, 0x060400))
        bridge[0x19], bridge[0x1A] = 0x02, 0x02
        for addr, vid, did, klass, cfg in (
            ("0000:00:1c.0", 0x8086, 0x9D10, 0x060400, bytes(bridge)),
            ("0000:02:00.0", 0x10EC, 0x8168, 0x020000, fx.Machine.config_space(0x10EC, 0x8168, 0x020000)),
        ):
            d = f"/sys/bus/pci/devices/{addr}"
            m.file(f"{d}/vendor", f"0x{vid:04x}")
            m.file(f"{d}/device", f"0x{did:04x}")
            m.file(f"{d}/class", f"0x{klass:06x}")
            m.file(f"{d}/config", cfg)
        devs = {d["address"]: d for d in hwprobe.collect(self.root())["pci"]}
        nic = devs["0000:02:00.0"]
        self.assertEqual(nic["parent"], "0000:00:1c.0")
        self.assertFalse(pci.on_root_bus(nic))
        self.assertEqual(nic["oc_path"], "PciRoot(0x0)/Pci(0x1C,0x0)/Pci(0x0,0x0)")

    def test_codec_known_only_through_proc_asound(self):
        m = fx.Machine(self.root())
        m.pci_root()
        m.pci("00:1f.3", 0x8086, 0xa348, 0x040300, driver="snd_hda_intel")
        m.codec(0, 0, 0x10EC0295, "ALC3254", "Realtek", "00:1f.3", sysfs=False)
        on = hwprobe.collect(self.root())["audio"]["onboard"]
        self.assertEqual((on["model"], on["linux_name"], on["sources"]), ("ALC295", "ALC3254", ["/proc/asound"]))
        self.assertEqual(on["controller"], "0000:00:1f.3")

    def test_id_tables_agree_with_the_real_pci_ids(self):
        """Every hand-written PCI id must carry the expected name in pci.ids (needs a real copy)."""
        from hwprobe import tables
        from hwprobe.pciids import IdDatabase

        src = fx.real_hackmate_src()
        candidates = [os.path.join(src, "assets", "data", "pci.ids")] if src else []
        candidates += ["/usr/share/hwdata/pci.ids", "/usr/share/misc/pci.ids"]
        path = next((c for c in candidates if os.path.isfile(c)), "")
        if not path:
            self.skipTest("no pci.ids on this machine")
        db = IdDatabase(Tree("/"), (), (path,))
        # The system copy can be years older than the tables (Ubuntu 24.04 ships the March 2024
        # one): an id it does not know yet proves nothing. A *wrong* name fails with any copy.
        strict = bool(src) and path.startswith(src)

        def known(name: str) -> bool:
            return bool(name) or strict
        expect = {"i217": ("I217", "82579"), "i218": ("I218",), "i219": ("I219", "GbE Controller"),
                  "i210": ("I210",), "i211": ("I211",), "i225": ("I225", "E3100"), "i226": ("I226",),
                  "e1000e": ("82574",), "rtl8111": ("8111", "8168", "E2600"), "rtl8100": ("810",),
                  "rtl8169": ("8169",), "rtl8125": ("8125", "E3000"), "ar81xx": ("AR81", "QCA81", "Killer E2"),
                  "bcm5722": ("BCM5722",), "": ("8126", "E5000")}
        for (vid, did), (key, _label) in tables.ETHERNET_IDS.items():
            with self.subTest(ethernet=f"{vid:04x}:{did:04x}"):
                name = db.device(vid, did)
                if not known(name):
                    continue
                self.assertTrue(name, "id not in pci.ids")
                self.assertTrue(any(word in name for word in expect[key]), name)
        for did in tables.INTEL_VMD:
            with self.subTest(vmd=f"{did:04x}"):
                if known(db.device(0x8086, did)):
                    self.assertRegex(db.device(0x8086, did), r"Volume Management Device|VMD")
        for did in tables.THUNDERBOLT_IDS:
            with self.subTest(thunderbolt=f"{did:04x}"):
                if known(db.device(0x8086, did)):
                    self.assertIn("Thunderbolt", db.device(0x8086, did))
        for did in tables.AMD_APU_GPU:
            with self.subTest(apu=f"{did:04x}"):
                self.assertTrue(db.device(0x1002, did) or not strict)
        for did, label in tables.BROADCOM_NATIVE.items():
            with self.subTest(broadcom=f"{did:04x}"):
                if known(db.device(0x14E4, did)):
                    self.assertIn(label, db.device(0x14E4, did))

    def test_usb4_host_is_usb_class_progif_40(self):
        fx.build_laptop_tigerlake(self.root())
        facts = hwprobe.collect(self.root())
        types = {c["address"]: c["type"] for c in facts["usb"]["controllers"]}
        self.assertEqual(types["0000:00:0d.2"], "USB4")
        self.assertEqual(types["0000:00:14.0"], "xHCI")

    def test_raw_smbios_table(self):
        def structure(stype: int, handle: int, body: bytes, strings: tuple[bytes, ...] = ()) -> bytes:
            head = struct.pack("<BBH", stype, 4 + len(body), handle)
            tail = b"\x00".join(strings) + b"\x00\x00" if strings else b"\x00\x00"
            return head + body + tail

        chassis = structure(3, 0x0300, bytes([1, 0x89, 0, 0, 0]), (b"Acme",))       # type 9 (Laptop) + lock bit
        mem = bytearray(0x28 - 4)
        struct.pack_into("<H", mem, 0x0C - 4, 8192)       # size in MB
        mem[0x10 - 4] = 1                                 # locator string
        mem[0x12 - 4] = 0x1A                              # DDR4
        struct.pack_into("<H", mem, 0x15 - 4, 2666)
        dimm = structure(17, 0x1100, bytes(mem), (b"DIMM A",))
        empty = bytearray(0x28 - 4)
        empty[0x10 - 4] = 1
        slot = structure(17, 0x1101, bytes(empty), (b"DIMM B",))
        table = chassis + dimm + slot + structure(127, 0x7F00, b"")

        parsed = dmi.parse_table(table)
        self.assertEqual([s["type"] for s in parsed], [3, 17, 17, 127])

        m = fx.Machine(self.root())
        m.dmi_table(table)
        d = hwprobe.collect(self.root())["dmi"]
        self.assertTrue(d["raw_table"])
        self.assertEqual((d["chassis_type"], d["form_factor"]), (9, "laptop"))
        self.assertEqual(d["chassis_source"], "tabella SMBIOS tipo 3")
        self.assertEqual(d["installed_memory_mb"], 8192)
        self.assertEqual([m_["type"] for m_ in d["memory_devices"] if m_["populated"]], ["DDR4"])
        self.assertEqual(dmi.parse_table(b"\x03"), [])
        self.assertEqual(dmi.parse_table(None), [])

    def test_i2c_touchscreen_does_not_hide_a_ps2_touchpad(self):
        m = fx.build_desktop_pentium(self.root(), chassis_type=10)
        m.pci("00:15.0", 0x8086, 0xa0e8, 0x0c8000, driver="intel-lpss")
        m.acpi_device("ELAN2514:00", "ELAN2514", "\\_SB_.PCI0.I2C0.TPL1", cids=("PNP0C50",))
        m.input_device(0x0018, 0x04F3, 0x2A1C, "ELAN2514:00 04F3:2A1C",
                       "/devices/pci0000:00/0000:00:15.0/i2c_designware.0/i2c-1/i2c-ELAN2514:00/"
                       "0018:04F3:2A1C.0001/input/input9", prop=0x2, abs_bits="273800000000003")
        m.input_device(0x0011, 0x0002, 0x0007, "SynPS/2 Synaptics TouchPad",
                       "/devices/platform/i8042/serio1/input/input5", prop=0x1, abs_bits="660800011000003")
        inp = hwprobe.collect(self.root())["input"]
        self.assertTrue(inp["touchscreen"])
        self.assertEqual((inp["touchpad"]["type"], inp["touchpad"]["confidence"]), ("ps2", "alta"))


if __name__ == "__main__":
    unittest.main()
