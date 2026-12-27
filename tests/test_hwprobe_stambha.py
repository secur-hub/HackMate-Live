"""hwprobe.stambha: can this PC run macOS 27 with Stambha?"""

from __future__ import annotations

import contextlib
import io
import json
import unittest

import hwprobe_fixtures as fx
from hwprobe_fixtures import ProbeCase

import hwprobe
from hwprobe import __main__ as cli
from hwprobe import stambha

KEYS = {"id", "level", "title", "detail", "fix"}


class StambhaCase(ProbeCase):
    def assess(self, build, tweak=None, **kwargs):
        m = build(self.root(), **kwargs)
        if tweak:
            tweak(m)
        facts = hwprobe.collect(self.root())
        result = stambha.assess(facts)
        self.assert_well_formed(result)
        return result, self.by_id(result["items"]), facts

    def assert_well_formed(self, result):
        self.assertEqual(set(result), {"version", "verdict", "todo", "items", "speed"})
        speed = result["speed"]
        if result["verdict"] in ("no", "unknown"):
            self.assertIsNone(speed, "no estimate for a computer that cannot run it")
        else:
            self.assertEqual(set(speed), {"level", "title", "brakes", "helps", "note"})
            self.assertIn(speed["level"], stambha.SPEEDS)
            self.assertTrue(speed["title"].strip() and speed["note"].strip())
            weights = [b["weight"] for b in speed["brakes"]]
            self.assertTrue(set(weights) <= {"strong", "mild"})
            self.assertEqual(weights, sorted(weights, key=lambda w: w != "strong"), "strong brakes first")
            for b in speed["brakes"]:
                self.assertTrue(b["id"].startswith("stambha-speed-") and b["text"].strip())
            expected = "slow" if "strong" in weights else "fair" if weights else "good"
            self.assertEqual(speed["level"], expected)
        self.assertIn(result["verdict"], stambha.VERDICTS)
        self.assertEqual(result["version"], stambha.REQUIREMENTS_VERSION)
        ids = [c["id"] for c in result["items"]]
        self.assertEqual(len(ids), len(set(ids)), "ids are unique")
        order = [stambha.LEVELS.index(c["level"]) for c in result["items"]]
        self.assertEqual(order, sorted(order), "most severe first")
        for c in result["items"]:
            self.assertEqual(set(c), KEYS)
            self.assertTrue(c["id"].startswith("stambha-"))
            self.assertTrue(c["title"].strip() and c["detail"].strip())
            if c["level"] in ("warn", "block"):
                self.assertTrue(c["fix"].strip(), f"{c['id']} needs a concrete fix")
        json.dumps(result)


class Machines(StambhaCase):
    def test_ryzen_with_rtx_3060_meets_the_requirements(self):
        result, by_id, _ = self.assess(fx.build_desktop_ryzen)
        self.assertEqual(result["verdict"], "ok")
        self.assertEqual(by_id["stambha-gpu"]["level"], "ok")
        self.assertIn("RTX 3060", by_id["stambha-gpu"]["detail"])
        self.assertEqual(by_id["stambha-cpu"]["level"], "ok")
        self.assertIn("AVX2", by_id["stambha-cpu"]["detail"])
        self.assertEqual(by_id["stambha-ethernet"]["level"], "ok")
        # Secure Boot is on in this fixture: one thing to fix first
        self.assertEqual(by_id["stambha-secure-boot"]["level"], "warn")
        self.assertEqual(result["todo"], 1)
        self.assertIn("1", stambha.headline(result))

    def test_intel_laptop_is_experimental(self):
        result, by_id, _ = self.assess(fx.build_thinkpad_t480s)
        self.assertEqual(result["verdict"], "experimental")
        self.assertEqual(by_id["stambha-gpu"]["level"], "warn")
        self.assertEqual(result["todo"], 0, "experimental graphics is the verdict, not a thing to fix")
        self.assertEqual(by_id["stambha-wifi"]["level"], "info")       # Intel 8265: no driver
        self.assertIn("8265", by_id["stambha-wifi"]["detail"])

    def test_tiger_lake_ax201_wifi_is_enough_for_the_install(self):
        result, by_id, _ = self.assess(fx.build_laptop_tigerlake)
        self.assertEqual(result["verdict"], "experimental")
        self.assertEqual(by_id["stambha-wifi"]["level"], "ok")
        self.assertNotIn("stambha-rete", by_id)

    def test_intel_graphics_known_problems_of_066(self):
        result, by_id, _ = self.assess(fx.build_laptop_tigerlake)
        self.assertNotIn("stambha-gpu-noto", by_id)
        for device, word in ((0x7d51, "Arrow Lake"), (0x64a0, "Lunar Lake")):
            def newer_gpu(m, device=device):
                m.pci("00:02.0", 0x8086, device, 0x030000, driver="i915", boot_vga=True)
            with self.subTest(word):
                result, by_id, _ = self.assess(fx.build_laptop_tigerlake, newer_gpu)
                self.assertEqual(result["verdict"], "experimental")
                self.assertEqual(by_id["stambha-gpu-noto"]["level"], "warn")
                self.assertIn(word, by_id["stambha-gpu-noto"]["title"])

    def test_no_wired_network_and_unsupported_wifi(self):
        result, by_id, _ = self.assess(fx.build_laptop_tigerlake, wifi=(0x14e4, 0x43a0))   # Broadcom
        self.assertEqual(by_id["stambha-wifi"]["level"], "info")
        self.assertEqual(by_id["stambha-rete"]["level"], "warn")
        self.assertIn("USB", by_id["stambha-rete"]["fix"])

    def test_small_memory_blocks(self):
        result, by_id, _ = self.assess(fx.build_desktop_pentium)
        self.assertEqual(result["verdict"], "no")
        self.assertEqual(by_id["stambha-ram"]["level"], "block")
        self.assertEqual(by_id["stambha-uefi"]["level"], "warn")      # booted in Legacy mode
        self.assertEqual(by_id["stambha-cpu"]["level"], "info")       # no AVX2: slower

    def test_old_amd_card_does_not_count_but_intel_graphics_do(self):
        result, by_id, _ = self.assess(fx.build_desktop_z390)        # RX 580 + UHD 630
        self.assertEqual(result["verdict"], "experimental")
        self.assertIn("UHD", by_id["stambha-gpu"]["detail"])

    def test_old_nvidia_card_blocks(self):
        def gtx1060(m):
            m.pci("09:00.0", 0x10de, 0x1c03, 0x030000, parent="00:03.1", driver="nouveau", boot_vga=True)
        result, by_id, _ = self.assess(fx.build_desktop_ryzen, gtx1060)
        self.assertEqual(result["verdict"], "no")
        self.assertEqual(by_id["stambha-gpu"]["level"], "block")
        self.assertIn("GTX 16", by_id["stambha-gpu"]["fix"])

    def test_cpu_without_sse4_2_blocks(self):
        def old_cpu(m):
            m.cpu("AuthenticAMD", 16, 4, 2, "AMD Phenom(tm) II X4 955 Processor", cores=4, threads=4,
                  flags=fx.AMD_FLAGS.replace(" sse4_2", "").replace(" sse4_1", "").replace(" ssse3", "")
                  .replace(" popcnt", "").replace(" avx2", "").replace(" avx ", " "))
        result, by_id, _ = self.assess(fx.build_desktop_ryzen, old_cpu)
        self.assertEqual(result["verdict"], "no")
        self.assertEqual(by_id["stambha-cpu"]["level"], "block")
        self.assertIn("SSE4.2", by_id["stambha-cpu"]["detail"])


class Speed(StambhaCase):
    """An estimate from the parts: which ones brake the translation."""

    def brakes(self, result):
        return {b["id"][len("stambha-speed-"):]: b["weight"] for b in result["speed"]["brakes"]}

    def test_ryzen_with_rtx_has_no_brakes(self):
        result, _, _ = self.assess(fx.build_desktop_ryzen)
        speed = result["speed"]
        self.assertEqual(speed["level"], "good")
        self.assertEqual(speed["brakes"], [])
        helps = " ".join(speed["helps"])
        for word in ("AVX2", "6 core", "16 GB", "NVIDIA", "SSD"):
            self.assertIn(word, helps)
        self.assertIn("non una misura", speed["note"])
        self.assertIn("più lento", speed["note"])

    def test_four_core_laptop_on_built_in_graphics_is_fair(self):
        result, _, _ = self.assess(fx.build_thinkpad_t480s)
        self.assertEqual(result["speed"]["level"], "fair")
        self.assertEqual(self.brakes(result), {"core": "mild", "grafica": "mild"})
        self.assertIn("disco NVMe", result["speed"]["helps"])

    def test_eight_cores_on_built_in_graphics_have_one_brake(self):
        result, _, _ = self.assess(fx.build_desktop_z390)          # NVMe + a hard disk: the NVMe counts
        self.assertEqual(self.brakes(result), {"grafica": "mild"})
        self.assertIn("8 core", result["speed"]["helps"])

    def test_no_avx2_is_slow(self):
        def ivy_bridge(m):
            m.cpu("GenuineIntel", 6, 0x3A, 9, "Intel(R) Core(TM) i7-3770 CPU @ 3.40GHz", cores=4, threads=8,
                  flags=fx.INTEL_FLAGS.replace(" avx2", ""))
        result, by_id, _ = self.assess(fx.build_desktop_ryzen, ivy_bridge)
        self.assertEqual(result["verdict"], "ok", "AVX2 is not a requirement")
        self.assertEqual(result["speed"]["level"], "slow")
        self.assertEqual(self.brakes(result), {"avx2": "strong", "core": "mild"})
        self.assertEqual(result["speed"]["brakes"][0]["id"], "stambha-speed-avx2")
        self.assertNotIn("AVX2", " ".join(result["speed"]["helps"]))

    def test_two_cores_are_slow(self):
        def dual(m):
            m.cpu("GenuineIntel", 6, 0x9E, 10, "Intel(R) Pentium(R) Gold G5400 CPU @ 3.70GHz", cores=2, threads=4)
        result, _, _ = self.assess(fx.build_desktop_ryzen, dual)
        self.assertEqual(self.brakes(result)["core"], "strong")
        self.assertEqual(result["speed"]["level"], "slow")

    def test_eight_gb_is_a_mild_brake(self):
        result, _, _ = self.assess(fx.build_desktop_ryzen, lambda m: m.meminfo(8000))
        self.assertEqual(self.brakes(result), {"ram": "mild"})
        self.assertEqual(result["speed"]["level"], "fair")

    def test_eight_gb_shared_with_built_in_graphics_is_a_strong_one(self):
        result, by_id, _ = self.assess(fx.build_thinkpad_t480s, lambda m: m.meminfo(8000))
        self.assertEqual(by_id["stambha-ram"]["level"], "warn")
        self.assertEqual(self.brakes(result)["ram"], "strong")
        self.assertEqual(result["speed"]["level"], "slow")

    def test_hard_disk_is_slow(self):
        def hdd(m):
            m.disk_sata("sda", "0c:00.0", "WDC WD10EZEX-08WN4A0", 1000, rotational=True)
        result, _, _ = self.assess(fx.build_desktop_ryzen, hdd)
        self.assertEqual(self.brakes(result), {"disco": "strong"})
        self.assertIn("SSD", result["speed"]["brakes"][0]["text"])

    def test_no_estimate_when_the_requirements_are_not_met(self):
        result, _, _ = self.assess(fx.build_desktop_pentium)
        self.assertEqual(result["verdict"], "no")
        self.assertIsNone(result["speed"])
        self.assertEqual(stambha.speed_lines(result), [])

    def test_unreadable_parts_are_left_out_not_guessed(self):
        result = stambha.assess({"cpu": {"vendor": "intel", "flags": {}}, "pci": [1]})
        self.assert_well_formed(result)
        if result["speed"]:
            self.assertEqual(result["speed"]["brakes"], [])
            self.assertEqual(result["speed"]["helps"], [])

    def test_lines_for_report_and_terminal(self):
        result, _, facts = self.assess(fx.build_thinkpad_t480s)
        lines = stambha.speed_lines(result)
        self.assertEqual(lines[0], "Velocità attesa: discreta, con qualche freno")
        self.assertTrue(any("A favore:" in line for line in lines))
        self.assertIn("Velocità attesa", hwprobe.render_text(facts))

    def test_english(self):
        fx.build_thinkpad_t480s(self.root())
        facts = hwprobe.collect(self.root())
        previous = hwprobe.get_language()
        self.addCleanup(hwprobe.set_language, previous)
        hwprobe.set_language("en")
        result = stambha.assess(facts)
        text = " ".join(stambha.speed_lines(result))
        self.assertIn("Expected speed: fair", text)
        self.assertIn("In its favour:", text)
        for word in (" non ", " per ", " che ", "Memoria", "processore", "Velocità"):
            self.assertNotIn(word, text)


class FreeSpace(StambhaCase):
    def test_an_empty_disk_is_all_unallocated(self):
        _, by_id, facts = self.assess(fx.build_desktop_ryzen)
        disk = facts["storage"]["disks"][0]
        self.assertEqual(disk["partitions"], 0)
        self.assertGreater(disk["unallocated_bytes"], 499 * 10**9)
        self.assertEqual(by_id["stambha-spazio"]["level"], "ok")

    def test_a_full_disk_needs_shrinking(self):
        def windows(m):
            m.partition("sda", 1, 0.001, 0.1)       # EFI
            m.partition("sda", 2, 0.11, 499.0)      # Windows, to the end
        result, by_id, facts = self.assess(fx.build_desktop_ryzen, windows)
        disk = facts["storage"]["disks"][0]
        self.assertEqual(disk["partitions"], 2)
        self.assertLess(disk["unallocated_bytes"], 2 * 10**9)
        self.assertEqual(by_id["stambha-spazio"]["level"], "warn")
        self.assertIn("60 GB", by_id["stambha-spazio"]["fix"])
        self.assertEqual(result["verdict"], "ok", "a fixable setting does not change the verdict")
        self.assertEqual(result["todo"], 2)         # Secure Boot + free space

    def test_a_gap_of_80_gb_is_enough(self):
        def shrunk(m):
            m.partition("sda", 1, 0.001, 0.1)
            m.partition("sda", 2, 0.11, 400.0)
            m.partition("sda", 3, 480.2, 19.0)      # recovery at the end: the gap is in the middle
        _, by_id, facts = self.assess(fx.build_desktop_ryzen, shrunk)
        free = facts["storage"]["disks"][0]["unallocated_bytes"]
        self.assertTrue(79 * 10**9 < free < 81 * 10**9, free)
        self.assertEqual(by_id["stambha-spazio"]["level"], "ok")
        self.assertIn("80 GB", by_id["stambha-spazio"]["detail"])

    def test_nvme_partitions_are_named_with_p(self):
        def parts(m):
            m.partition("nvme0n1", 1, 0.001, 0.5)
            m.partition("nvme0n1", 2, 0.6, 400.0)
        _, _, facts = self.assess(fx.build_thinkpad_t480s, parts)
        disk = next(d for d in facts["storage"]["disks"] if d["name"] == "nvme0n1")
        self.assertEqual(disk["partitions"], 2)
        self.assertTrue(110 * 10**9 < disk["unallocated_bytes"] < 112 * 10**9, disk["unallocated_bytes"])

    def test_the_usb_stick_is_never_the_install_disk(self):
        _, by_id, _ = self.assess(fx.build_thinkpad_t480s)
        self.assertIn("nvme0n1", by_id["stambha-spazio"]["detail"])


class Tables(unittest.TestCase):
    def gpu(self, ids, name="", role="dgpu"):
        vendor = {"10de": "nvidia", "1002": "amd", "8086": "intel"}[ids[:4]]
        return {"ids": ids, "vendor": vendor, "device_name": name, "role": role}

    def test_nvidia_generations(self):
        for ids in ("10de:2182", "10de:1f08", "10de:1e04", "10de:2204", "10de:2504", "10de:2684", "10de:2882",
                    "10de:2b85", "10de:2c02", "10de:2d04", "10de:2f04"):
            self.assertEqual(stambha.gpu_class(self.gpu(ids)), "ok", ids)
        for ids in ("10de:1c03", "10de:1b80", "10de:13c2", "10de:1180", "10de:0fc6", "10de:2000"):
            self.assertEqual(stambha.gpu_class(self.gpu(ids)), "no", ids)

    def test_amd_cards(self):
        # 0.6.7: Radeon RX 6000, 7000 and 9000 work
        self.assertEqual(stambha.gpu_class(self.gpu("1002:73ff", "Navi 23 [Radeon RX 6600/6600 XT/6600M]")), "ok")
        self.assertEqual(stambha.gpu_class(self.gpu("1002:744c", "Navi 31 [Radeon RX 7900 XT/7900 XTX]")), "ok")
        self.assertEqual(stambha.gpu_class(self.gpu("1002:7550", "Navi 48 [Radeon RX 9070/9070 XT]")), "ok")
        self.assertEqual(stambha.gpu_class(self.gpu("1002:7590", "Navi 44 [Radeon RX 9060 XT]")), "ok")
        self.assertEqual(stambha.gpu_class(self.gpu("1002:67df", "Ellesmere [Radeon RX 470/480/570/580]")), "no")
        self.assertEqual(stambha.gpu_class(self.gpu("1002:731f", "Navi 10 [Radeon RX 5600 OEM/5600 XT / 5700/5700 XT]")),
                         "no")
        # 0.6.7: Ryzen built-in graphics are experimental
        self.assertEqual(stambha.gpu_class(self.gpu("1002:1681", "Rembrandt [Radeon 680M]", role="igpu")),
                         "experimental")

    def test_intel_graphics(self):
        self.assertEqual(stambha.gpu_class(self.gpu("8086:9a49", "TigerLake-LP GT2 [Iris Xe Graphics]", "igpu"), 11),
                         "experimental")
        self.assertEqual(stambha.gpu_class(self.gpu("8086:4680", "AlderLake-S GT1", "igpu"), 12), "experimental")
        self.assertEqual(stambha.gpu_class(self.gpu("8086:0166", "3rd Gen Core processor Graphics Controller", "igpu"), 3),
                         "no")

    def test_wifi(self):
        cases = {
            ("10ec:c852", "RTL8852CE"): "works",
            ("14c3:0616", "MT7922"): "works",
            ("8086:a0f0", "Wi-Fi 6 AX201"): "works",
            ("8086:51f0", "Alder Lake-P PCH CNVi WiFi"): "depends",
            ("8086:a0f0", "Wireless-AC 9560"): "no",
            ("8086:2723", "Wi-Fi 6 AX200"): "experimental",
            ("14c3:7961", "MT7921"): "works",                # working since 0.6.7
            ("8086:272b", "Wi-Fi 7 BE200"): "experimental",   # new in 0.6.7
            ("8086:3166", "Dual Band Wireless-AC 3165"): "option",
            ("8086:3165", "Wireless 3165"): "no",
            ("10ec:b852", "RTL8852BE"): "experimental",      # driver since 0.6.6
            ("14c3:7920", "MT7920"): "experimental",
            ("14e4:43a3", "BCM4350 802.11ac"): "experimental",
            ("8086:7af0", "Wi-Fi 6E AX211 160MHz"): "works",
            ("14e4:43a0", "BCM4360"): "no",
            ("8086:24fd", "Wireless 8265 / 8275"): "no",
            ("168c:003e", "QCA6174"): "no",
        }
        for (ids, name), expected in cases.items():
            self.assertEqual(stambha.wifi_class({"ids": ids, "device_name": name})[0], expected, (ids, name))


class Stambha067(StambhaCase):
    def radeon(self, m):
        m.pci("09:00.0", 0x1002, 0x73ff, 0x030000, parent="00:03.1", driver="amdgpu", boot_vga=True)

    def test_radeon_rx6000_is_supported(self):
        result, by_id, _ = self.assess(fx.build_desktop_ryzen, self.radeon)
        self.assertEqual(by_id["stambha-gpu"]["level"], "ok")
        self.assertIn("Radeon", by_id["stambha-gpu"]["detail"])
        self.assertNotEqual(result["verdict"], "experimental")

    def test_ac3165_needs_its_boot_option(self):
        wifi = {"pci": [{}], "network": {"wifi": [{"ids": "8086:3166", "device_name": "Dual Band Wireless-AC 3165"}]}}
        out = []
        stambha._network(wifi, {}, out)
        item = next(i for i in out if i["id"] == "stambha-wifi")
        self.assertIn("--intel-wifi-7000", item["detail"])


class Robustness(StambhaCase):
    def test_garbage_never_raises(self):
        for facts in (None, {}, [], "x", {"cpu": None, "pci": None}):
            result = stambha.assess(facts)
            self.assertEqual(result["verdict"], "unknown")
            self.assertEqual(result["items"], [])
        result = stambha.assess({"cpu": {"vendor": "intel", "flags": {}}, "gpus": "nonsense", "pci": [1]})
        self.assert_well_formed(result)
        self.assertEqual(stambha.headline({}), stambha.headline({"verdict": "unknown"}))

    def test_virtual_machine_says_so(self):
        def vm(m):
            m.cpu("AuthenticAMD", 23, 0x71, 0, "QEMU Virtual CPU", cores=2, threads=2, hypervisor=True)
            m.pci("09:00.0", 0x1234, 0x1111, 0x030000, parent="00:03.1", driver="bochs-drm", boot_vga=True)
        result, by_id, _ = self.assess(fx.build_desktop_ryzen, vm)
        self.assertEqual(result["verdict"], "no")
        self.assertEqual(by_id["stambha-gpu"]["level"], "block")


class Output(StambhaCase):
    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main(list(args))
        return rc, out.getvalue(), err.getvalue()

    def test_json_document_carries_the_assessment(self):
        fx.build_desktop_ryzen(self.root())
        rc, out, _ = self.run_cli("--root", self.root(), "--json", "--checks")
        self.assertEqual(rc, 0)
        doc = json.loads(out)
        self.assertEqual(doc["stambha"]["verdict"], "ok")
        self.assertTrue(all(c["id"].startswith("stambha-") for c in doc["stambha"]["items"]))
        self.assertFalse(any(c["id"].startswith("stambha-") for c in doc["checks"]), "the two routes stay apart")

    def test_text_output_and_report_in_both_languages(self):
        fx.build_desktop_ryzen(self.root())
        rc, out, _ = self.run_cli("--root", self.root(), "--checks")
        self.assertIn("macOS 27 con Stambha (sperimentale): requisiti soddisfatti", out)
        rc, out, _ = self.run_cli("--root", self.root(), "--checks", "--lang", "en")
        self.assertIn("macOS 27 with Stambha (experimental): requirements met (1 to fix first)", out)
        self.assertIn("Supported graphics card", out)
        self.assertIn("Expected speed: good, for Stambha", out)
        facts = hwprobe.collect(self.root())
        self.assertIn("macOS 27 CON STAMBHA", hwprobe.render_text(facts))

    def test_english_items_carry_no_italian(self):
        fx.build_desktop_pentium(self.root())
        facts = hwprobe.collect(self.root())
        previous = hwprobe.get_language()
        self.addCleanup(hwprobe.set_language, previous)
        hwprobe.set_language("en")
        result = stambha.assess(facts)
        text = " ".join(f"{c['title']} {c['detail']} {c['fix']}" for c in result["items"])
        for word in (" non ", " per ", " che ", " della ", " memoria ", "Scheda", "Processore"):
            self.assertNotIn(word, text)
        self.assertEqual(stambha.headline(result), "requirements not met")


if __name__ == "__main__":
    unittest.main()
