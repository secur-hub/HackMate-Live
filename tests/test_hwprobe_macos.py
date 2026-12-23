"""hwprobe.macos: which macOS to pick in HackMate for this computer."""

from __future__ import annotations

import contextlib
import io
import json
import unittest

import hwprobe_fixtures as fx
from hwprobe_fixtures import ProbeCase

import hwprobe
from hwprobe import __main__ as cli
from hwprobe import macos, upstream

KEYS = {"status", "recommended", "position", "available", "source", "reasons", "notes"}
ALC = {"vendor": "Realtek", "model": "ALC892"}


def intel(generation: int, **extra) -> dict:
    profile = {"cpu_vendor": "intel", "cpu_generation": generation, "cpu_name": f"Intel Core i5 gen {generation}",
               "gpu_vendor": "intel", "gpu_name": "Intel HD Graphics", "platform": "desktop"}
    profile.update(extra)
    return profile


def igpu(name: str = "HD Graphics") -> dict:
    return {"vendor": "intel", "role": "igpu", "device_name": name, "name": f"Intel Corporation {name}"}


def amd_card(name: str) -> dict:
    return {"vendor": "amd", "role": "dgpu", "device_name": name, "name": f"AMD {name}"}


class MacosCase(ProbeCase):
    def assert_well_formed(self, result):
        self.assertEqual(set(result), KEYS)
        self.assertIn(result["status"], macos.STATUSES)
        versions = [v["version"] for v in result["available"]]
        self.assertEqual(versions, sorted(versions, key=macos.version_key, reverse=True), "newest first")
        if result["recommended"]:
            self.assertEqual(result["available"][result["position"] - 1], result["recommended"])
        else:
            self.assertEqual(result["position"], 0)
        for item in result["reasons"]:
            self.assertEqual(set(item), {"id", "max", "title", "detail"})
            self.assertTrue(item["id"].startswith("macos-") and item["title"].strip() and item["detail"].strip())
        for item in result["notes"]:
            self.assertEqual(set(item), {"id", "title", "detail"})
        json.dumps(result)
        self.assertTrue(macos.headline(result).strip())

    def advise(self, facts, profile, checks=None):
        result = macos.advise(facts, profile, checks)
        self.assert_well_formed(result)
        return result

    def machine(self, build, profile_of, **kwargs):
        build(self.root(), **kwargs)
        facts = hwprobe.collect(self.root())
        profile, _corrections = hwprobe.reconcile(profile_of(), facts)
        checks = hwprobe.run_checks(facts, profile)
        return self.advise(facts, profile, checks), facts, profile


class Machines(MacosCase):
    def test_coffee_lake_laptop_gets_sequoia_because_of_tahoe_audio(self):
        result, _facts, _profile = self.machine(fx.build_thinkpad_t480s, fx.hackmate_profile_t480s)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["recommended"], {"version": "15", "name": "macOS Sequoia (15)"})
        self.assertEqual(result["position"], 2, "second row of HackMate's list: Tahoe comes first")
        self.assertEqual(result["available"][0]["version"], "26")
        self.assertEqual([r["id"] for r in result["reasons"]], ["macos-audio"])
        self.assertIn("AppleHDA", result["reasons"][0]["detail"])
        self.assertIn("ALC257", result["reasons"][0]["detail"])
        self.assertIn("macos-wifi-intel", [n["id"] for n in result["notes"]])
        self.assertEqual(macos.headline(result), "macOS Sequoia (15)")

    def test_desktop_with_amd_card_gets_sequoia_too(self):
        result, _facts, _profile = self.machine(fx.build_desktop_z390, fx.hackmate_profile_z390)
        self.assertEqual(result["recommended"]["version"], "15")
        self.assertEqual(result["notes"], [])

    def test_pentium_without_avx2_stops_at_monterey(self):
        result, _facts, _profile = self.machine(fx.build_desktop_pentium, fx.hackmate_profile_pentium)
        self.assertEqual(result["recommended"]["version"], "12")
        self.assertEqual(result["position"], 1)
        self.assertEqual([r["id"] for r in result["reasons"]], ["macos-avx2"])

    def test_no_supported_graphics_is_said_whatever_the_version(self):
        result, _facts, _profile = self.machine(fx.build_desktop_ryzen, fx.hackmate_profile_ryzen)
        self.assertIn("macos-no-gpu", [n["id"] for n in result["notes"]])
        self.assertEqual(result["recommended"]["version"], "15")

    def test_blocked_computer_gets_no_recommendation(self):
        facts = {"audio": {"onboard": ALC}}
        result = self.advise(facts, intel(9), [{"id": "x", "level": "block"}])
        self.assertEqual(result["status"], "blocked")
        self.assertIsNone(result["recommended"])
        self.assertTrue(result["available"], "the list is still reported")
        self.assertIn("ostacoli", macos.headline(result))


class Limits(MacosCase):
    def test_no_limit_means_the_newest(self):
        result = self.advise({"gpus": [igpu("UHD Graphics 630")]}, intel(9))
        self.assertEqual(result["recommended"]["version"], "26")
        self.assertEqual(result["position"], 1)
        self.assertEqual(result["reasons"], [])

    def test_intel_graphics_by_generation(self):
        # generation -> (recommended, reason id): HackMate does not offer Big Sur
        # below the 4th generation, so Ivy Bridge lands on Mojave.
        for generation, version in ((2, "10.13"), (3, "10.14"), (4, "12"), (5, "12")):
            with self.subTest(generation=generation):
                profile = intel(generation, platform="laptop")
                result = self.advise({"gpus": [igpu()], "audio": {"onboard": ALC}}, profile)
                self.assertEqual(result["recommended"]["version"], version)
                self.assertEqual([r["id"] for r in result["reasons"]], ["macos-igpu"])
                self.assertEqual(result["status"], "ok")

    def test_ivy_bridge_graphics_limit_names_big_sur(self):
        result = self.advise({"gpus": [igpu("HD Graphics 4000")]}, intel(3, platform="laptop"))
        reason = result["reasons"][0]
        self.assertEqual(reason["max"], "11")
        self.assertIn("HD Graphics 4000", reason["detail"])
        self.assertIn("macOS Big Sur (11)", reason["detail"])

    def test_desktop_with_amd_card_ignores_the_old_integrated_graphics(self):
        facts = {"gpus": [igpu("HD Graphics 4000"), amd_card("Ellesmere [Radeon RX 580]")]}
        result = self.advise(facts, intel(3, dgpu_vendor="amd"))
        self.assertEqual(result["recommended"]["version"], "12")
        self.assertNotIn("macos-igpu", [r["id"] for r in result["reasons"]])

    def test_skylake_is_capped_by_hackmate_itself(self):
        result = self.advise({"gpus": [igpu("HD Graphics 530")], "audio": {"onboard": ALC}}, intel(6))
        self.assertEqual(result["recommended"]["version"], "13")
        self.assertEqual([r["id"] for r in result["reasons"]], ["macos-hackmate"])
        self.assertIn("macOS Ventura (13)", result["reasons"][0]["detail"])

    def test_old_amd_card_stops_at_monterey(self):
        for name in ("Curacao XT / Trinidad XT [Radeon R7 370 / R9 270X/370X]", "Tahiti XT [Radeon HD 7970/8970 OEM]",
                     "Fiji [Radeon R9 FURY / NANO Series]"):
            with self.subTest(card=name):
                facts = {"gpus": [amd_card(name)]}
                profile = {"cpu_vendor": "amd", "cpu_codename": "Zen 2", "gpu_vendor": "amd", "gpu_name": name,
                           "platform": "desktop"}
                result = self.advise(facts, profile)
                self.assertEqual(result["recommended"]["version"], "12")
                self.assertEqual([r["id"] for r in result["reasons"]], ["macos-gpu-amd"])

    def test_recent_amd_cards_are_not_called_old(self):
        for name in ("Ellesmere [Radeon RX 470/480/570/570X/580/580X/590]", "Navi 23 [Radeon RX 6600/6600 XT/6600M]",
                     "Navi 10 [Radeon RX 5600 OEM/5600 XT / 5700/5700 XT]", "Vega 10 XL/XT [Radeon RX Vega 56/64]"):
            with self.subTest(card=name):
                self.assertEqual([i["id"] for i in macos.limits({"gpus": [amd_card(name)]}, {"platform": "desktop"})],
                                 [])

    def test_sse42_is_the_tightest_and_listed_first(self):
        facts = {"cpu": {"flags": {"sse4_2": False, "avx2": False}}, "audio": {"onboard": ALC}}
        result = self.advise(facts, intel(2, gpu_vendor="nvidia", gpu_name="GeForce GTX 1060"))
        self.assertEqual(result["recommended"]["version"], "10.13")
        self.assertEqual(result["reasons"][0]["id"], "macos-sse42")

    def test_compromise_when_no_offered_version_fits(self):
        # Zen 5 starts at Sequoia; a limit below that leaves only a compromise.
        facts = {"cpu": {"flags": {"avx2": False}}}
        profile = {"cpu_vendor": "amd", "cpu_codename": "Zen 5", "gpu_vendor": "amd", "platform": "desktop"}
        result = self.advise(facts, profile)
        self.assertEqual(result["status"], "compromise")
        self.assertEqual(result["recommended"]["version"], "15", "the oldest one offered")
        self.assertIn("limiti", macos.headline(result))

    def test_unknown_processor_generation_means_no_version(self):
        result = self.advise({}, intel(0))
        self.assertEqual(result["status"], "none")
        self.assertEqual(result["available"], [])

    def test_broadcom_wifi_note_points_at_ventura(self):
        facts = {"network": {"wifi": [{"chipset": "broadcom", "broadcom_native": "BCM4360"}]},
                 "audio": {"onboard": ALC}}
        result = self.advise(facts, intel(9))
        note = next(n for n in result["notes"] if n["id"] == "macos-wifi-broadcom")
        self.assertIn("BCM4360", note["title"])
        self.assertIn("Ventura", note["detail"])
        self.assertEqual(result["recommended"]["version"], "15", "a note does not move the recommendation")

    def test_garbage_never_raises(self):
        for facts, profile in ((None, None), ({"gpus": "x", "audio": 3}, {"cpu_generation": "many"}), ({}, {})):
            result = macos.advise(facts, profile, ["not a check"])
            self.assertEqual(set(result), KEYS)


class Upstream(MacosCase):
    """The mirror against HackMate itself (skipped without a HackMate checkout)."""

    GPUS = (("intel", "Intel UHD Graphics 630"), ("amd", "Radeon RX 580"), ("nvidia", "GeForce GTX 1060 6GB"),
            ("nvidia", "GeForce GTX 770"), ("nvidia", "GeForce RTX 3060"), ("nvidia", "GeForce GT 710"), ("", ""))
    CPUS = (("intel", "", "Intel(R) Core(TM) i5 CPU"), ("intel", "", "Intel(R) Pentium(R) Gold G5400"),
            ("amd", "Zen 2", "AMD Ryzen 5 3600"), ("amd", "Zen 3", "AMD Ryzen 5 5600X"),
            ("amd", "Zen 4", "AMD Ryzen 5 7600"), ("amd", "Zen 5", "AMD Ryzen 5 9600X"), ("amd", "", "AMD FX-8350"),
            ("", "", ""))

    def test_mirror_agrees_with_hackmate(self):
        self.use_real_hackmate()
        for vendor, codename, cpu_name in self.CPUS:
            for generation in range(0, 15):
                for gpu_vendor, gpu_name in self.GPUS:
                    profile = {"cpu_vendor": vendor, "cpu_codename": codename, "cpu_name": cpu_name,
                               "cpu_generation": generation, "gpu_vendor": gpu_vendor, "gpu_name": gpu_name}
                    with self.subTest(profile=profile):
                        self.assertEqual(macos.mirror_versions(profile), upstream.macos_versions(profile))

    def test_names_are_hackmates(self):
        self.use_real_hackmate()
        recovery = upstream._module("recovery")
        self.assertEqual([(v.version, v.name, v.min_gen) for v in recovery.MACOS_VERSIONS], list(macos.VERSIONS))
        self.assertEqual(macos.VERSIONS[0][0], macos.NEWEST)

    def test_hackmate_is_asked_when_it_is_there(self):
        self.use_real_hackmate()
        result = self.advise({}, intel(9))
        self.assertEqual(result["source"], "hackmate")

    def test_without_hackmate_the_mirror_answers(self):
        result = self.advise({}, intel(9))
        self.assertEqual(result["source"], "hwprobe")
        self.assertEqual(result["available"][0]["version"], "26")

    def test_stub_hackmate_without_recovery_module_falls_back(self):
        self.use_stub_hackmate()
        self.assertIsNone(upstream.macos_versions(intel(9)))
        self.assertEqual(self.advise({}, intel(9))["source"], "hwprobe")


class Output(MacosCase):
    def test_json_document_carries_the_advice_and_the_kexts(self):
        fx.build_desktop_z390(self.root())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["--root", self.root(), "--json", "--checks"]), 0)
        doc = json.loads(out.getvalue())
        self.assertEqual(doc["macos"]["recommended"]["version"], "15")
        self.assertTrue(doc["kexts"]["items"])

    def test_text_output_and_report_name_the_version(self):
        fx.build_desktop_z390(self.root())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["--root", self.root(), "--checks"]), 0)
        text = out.getvalue()
        self.assertIn("macOS consigliato per questo computer: macOS Sequoia (15)", text)
        self.assertIn("Perché non una versione più recente:", text)
        self.assertIn("HackMate propone: da macOS High Sierra (10.13) a macOS Tahoe (26)", text)
        facts = hwprobe.collect(self.root())
        report = hwprobe.render_text(facts)
        self.assertIn("QUALE macOS SCEGLIERE IN HACKMATE", report)
        self.assertIn("Consigliato per questo computer: macOS Sequoia (15)", report)

    def test_english(self):
        self.addCleanup(hwprobe.set_language, hwprobe.get_language())
        hwprobe.set_language("en")
        fx.build_thinkpad_t480s(self.root())
        facts = hwprobe.collect(self.root())
        result = self.advise(facts, None)
        self.assertIn("silent in macOS Tahoe", result["reasons"][0]["title"])
        self.assertIn("HeliPort", " ".join(n["detail"] for n in result["notes"]))
        blocked = self.advise({}, intel(9), [{"id": "x", "level": "block"}])
        self.assertIn("obstacles", macos.headline(blocked))


if __name__ == "__main__":
    unittest.main()
