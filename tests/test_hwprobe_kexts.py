"""hwprobe.kexts: the kexts the finished HackMate stick should carry."""

from __future__ import annotations

import json
import unittest

import hwprobe_fixtures as fx
from hwprobe_fixtures import ProbeCase

import hwprobe
from hwprobe import kexts, upstream

KEYS = {"id", "level", "any_of", "what", "effect"}
MACHINES = (
    ("t480s", fx.build_thinkpad_t480s, fx.hackmate_profile_t480s),
    ("z390", fx.build_desktop_z390, fx.hackmate_profile_z390),
    ("ryzen", fx.build_desktop_ryzen, fx.hackmate_profile_ryzen),
    ("tigerlake", fx.build_laptop_tigerlake, fx.hackmate_profile_tigerlake),
    ("pentium", fx.build_desktop_pentium, fx.hackmate_profile_pentium),
)


class KextCase(ProbeCase):
    def expected(self, build, profile_of, name="machine"):
        build(self.root(name))
        facts = hwprobe.collect(self.root(name))
        profile, _corrections = hwprobe.reconcile(profile_of(), facts)
        doc = kexts.expected(facts, profile)
        self.assert_well_formed(doc)
        return doc, {i["id"]: i for i in doc["items"]}, profile

    def assert_well_formed(self, doc):
        self.assertEqual(set(doc), {"items", "hackmate"})
        ids = [i["id"] for i in doc["items"]]
        self.assertEqual(len(ids), len(set(ids)), "ids are unique")
        for item in doc["items"]:
            self.assertEqual(set(item), KEYS)
            self.assertTrue(item["id"].startswith("kext-"))
            self.assertIn(item["level"], ("warn", "info"))
            self.assertTrue(item["any_of"] and all(isinstance(n, str) and n for n in item["any_of"]))
            self.assertTrue(item["what"].strip() and item["effect"].strip())
        json.dumps(doc)


class Expected(KextCase):
    def test_laptop_with_intel_wifi(self):
        doc, by_id, _profile = self.expected(fx.build_thinkpad_t480s, fx.hackmate_profile_t480s)
        self.assertEqual(by_id["kext-ethernet"]["any_of"], ["IntelMausiEthernet"])
        self.assertEqual(by_id["kext-ethernet"]["level"], "warn")
        self.assertIn("I219", by_id["kext-ethernet"]["what"])
        self.assertEqual(by_id["kext-wifi"]["any_of"], ["itlwm", "AirportItlwm"])
        self.assertEqual(by_id["kext-bluetooth"]["any_of"], ["IntelBluetoothFirmware"])
        self.assertEqual(by_id["kext-tastiera"]["level"], "warn")
        self.assertIn("kext-batteria", by_id)
        self.assertIn("kext-nvme", by_id)
        self.assertEqual(by_id["kext-lilu"]["level"], "warn")
        self.assertEqual(by_id["kext-smc"]["any_of"], ["VirtualSMC", "FakeSMC"])
        self.assertIsNone(doc["hackmate"], "HackMate is not importable in this test")

    def test_desktop_has_no_laptop_kexts(self):
        _doc, by_id, _profile = self.expected(fx.build_desktop_z390, fx.hackmate_profile_z390)
        for cid in ("kext-tastiera", "kext-touchpad", "kext-batteria", "kext-wifi", "kext-bluetooth"):
            self.assertNotIn(cid, by_id)
        self.assertIn("RX 470/480", by_id["kext-grafica"]["what"], "the AMD card, not the integrated graphics")

    def test_realtek_ethernet(self):
        _doc, by_id, _profile = self.expected(fx.build_desktop_ryzen, fx.hackmate_profile_ryzen)
        self.assertEqual(by_id["kext-ethernet"]["any_of"], ["RealtekRTL8111"])

    def test_i2c_touchpad_gets_its_own_rule(self):
        _doc, by_id, profile = self.expected(fx.build_laptop_tigerlake, fx.hackmate_profile_tigerlake)
        self.assertTrue(str(profile.get("touchpad_type", "")).startswith("i2c"))
        self.assertEqual(by_id["kext-touchpad"]["any_of"], ["VoodooI2C"])
        self.assertEqual(by_id["kext-tastiera"]["any_of"], ["VoodooPS2Controller"])
        self.assertNotIn("kext-ethernet", by_id, "no wired network on this laptop")

    def test_audio_only_when_hackmate_has_a_layout(self):
        # without HackMate nobody knows whether AppleALC was meant to be there
        _doc, by_id, _profile = self.expected(fx.build_desktop_z390, fx.hackmate_profile_z390, "a")
        self.assertNotIn("kext-audio", by_id)
        self.use_stub_hackmate()
        _doc, by_id, _profile = self.expected(fx.build_desktop_z390, fx.hackmate_profile_z390, "b")
        self.assertEqual(by_id["kext-audio"]["any_of"], ["AppleALC", "VoodooHDA", "IOAudioHDA"])
        self.assertIn("ALC1220", by_id["kext-audio"]["what"])

    def test_garbage_never_raises(self):
        for facts, profile in ((None, None), ({"gpus": 3, "network": "x"}, {"platform": "laptop"}), ({}, {})):
            doc = kexts.expected(facts, profile)
            self.assertEqual(set(doc), {"items", "hackmate"})

    def test_english(self):
        self.addCleanup(hwprobe.set_language, hwprobe.get_language())
        hwprobe.set_language("en")
        _doc, by_id, _profile = self.expected(fx.build_thinkpad_t480s, fx.hackmate_profile_t480s)
        self.assertIn("Wired network", by_id["kext-ethernet"]["what"])
        self.assertTrue(by_id["kext-ethernet"]["effect"].startswith("without it"))


class Missing(KextCase):
    def setUp(self):
        super().setUp()
        self.doc, self.by_id, _profile = self.expected(fx.build_thinkpad_t480s, fx.hackmate_profile_t480s)
        self.full = [i["any_of"][0] for i in self.doc["items"]]

    def test_everything_there(self):
        self.assertEqual(kexts.missing(self.doc, self.full), {"items": [], "others": [], "level": "ok"})

    def test_names_as_found_on_the_stick(self):
        on_stick = [f"{name.upper()}.kext" for name in self.full]
        self.assertEqual(kexts.missing(self.doc, on_stick)["level"], "ok")

    def test_missing_ethernet_is_serious(self):
        found = kexts.missing(self.doc, [n for n in self.full if n != "IntelMausiEthernet"])
        self.assertEqual([i["id"] for i in found["items"]], ["kext-ethernet"])
        self.assertEqual(found["level"], "warn")

    def test_missing_battery_is_a_note(self):
        found = kexts.missing(self.doc, [n for n in self.full if n != "SMCBatteryManager"])
        self.assertEqual([i["id"] for i in found["items"]], ["kext-batteria"])
        self.assertEqual(found["level"], "info")

    def test_any_alternative_is_enough(self):
        swapped = [{"itlwm": "AirportItlwm", "VirtualSMC": "FakeSMC"}.get(n, n) for n in self.full]
        self.assertEqual(kexts.missing(self.doc, swapped)["level"], "ok")

    def test_wifi_left_alone_on_purpose(self):
        without = [n for n in self.full if n not in ("itlwm", "IntelBluetoothFirmware")]
        self.assertEqual([i["id"] for i in kexts.missing(self.doc, without)["items"]],
                         ["kext-wifi", "kext-bluetooth"])
        self.assertEqual(kexts.missing(self.doc, without, wireless=False)["level"], "ok")

    def test_others_are_what_hackmate_selects_beyond_the_rules(self):
        doc = dict(self.doc, hackmate=self.full + ["RestrictEvents", "CPUFriend", "IntelBTPatcher"])
        found = kexts.missing(doc, self.full + ["CPUFriend"])
        self.assertEqual(found["others"], ["RestrictEvents"], "wireless companions are never listed here")
        self.assertEqual(found["level"], "info")

    def test_empty_inputs(self):
        self.assertEqual(kexts.missing({}, []), {"items": [], "others": [], "level": "ok"})
        self.assertEqual(kexts.missing(None, None)["level"], "ok")
        self.assertEqual(len(kexts.missing(self.doc, [])["items"]), len(self.doc["items"]))


class Upstream(KextCase):
    """No false alarms: what HackMate itself selects satisfies every rule
    (skipped without a HackMate checkout)."""

    def test_hackmates_own_selection_misses_nothing(self):
        self.use_real_hackmate()
        for name, build, profile_of in MACHINES:
            with self.subTest(machine=name):
                doc, _by_id, _profile = self.expected(build, profile_of, name)
                self.assertTrue(doc["hackmate"])
                found = kexts.missing(doc, doc["hackmate"])
                self.assertEqual([(i["id"], i["any_of"]) for i in found["items"]], [])
                self.assertEqual(found["others"], [])

    def test_every_ethernet_chipset_maps_to_hackmates_kext(self):
        self.use_real_hackmate()
        base = upstream.empty_profile()
        for chipset, kext in kexts.ETHERNET.items():
            with self.subTest(chipset=chipset):
                profile = dict(base, cpu_vendor="intel", cpu_generation=9, ethernet_chipset=chipset,
                               platform="desktop")
                self.assertIn(kext, upstream.selected_kexts(profile))

    def test_names_exist_in_hackmates_catalogue(self):
        self.use_real_hackmate()
        catalogue = upstream._module("kexts").DB
        names = set(kexts.ETHERNET.values()) | kexts._WIRELESS
        for _name, build, profile_of in MACHINES[:1] + MACHINES[3:4]:
            doc, _by_id, _profile = self.expected(build, profile_of, _name)
            names |= {n for i in doc["items"] for n in i["any_of"]}
        names -= kexts.NOT_FROM_HACKMATE
        self.assertEqual(sorted(n for n in names if n not in catalogue), [])

    def test_user_generated_kexts_are_not_expected(self):
        self.use_real_hackmate()
        profile = dict(upstream.empty_profile(), cpu_vendor="intel", cpu_generation=9, platform="desktop")
        self.assertNotIn("UTBMap", upstream.selected_kexts(profile))

    def test_stub_hackmate_cannot_be_asked(self):
        self.use_stub_hackmate()
        self.assertIsNone(upstream.selected_kexts({"cpu_vendor": "intel"}))


if __name__ == "__main__":
    unittest.main()
