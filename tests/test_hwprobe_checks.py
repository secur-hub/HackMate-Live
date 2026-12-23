"""hwprobe.run_checks(), summary(), write_report() and the command line."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import unittest

import hwprobe_fixtures as fx
from hwprobe_fixtures import ProbeCase

import hwprobe
from hwprobe import __main__ as cli
from hwprobe import checks as checks_mod

KEYS = {"id", "level", "title", "detail", "fix"}


class ChecksCase(ProbeCase):
    def checks_for(self, build, profile_fn=None, root_name="machine", **kwargs):
        """Collect, reconcile HackMate's profile (when given) and run the checks."""
        build(self.root(root_name), **kwargs)
        facts = hwprobe.collect(self.root(root_name))
        profile = None
        if profile_fn is not None:
            profile, _ = hwprobe.reconcile(profile_fn() if callable(profile_fn) else profile_fn, facts)
        result = hwprobe.run_checks(facts, profile)
        self.assert_well_formed(result)
        return self.by_id(result), facts, profile

    def assert_well_formed(self, result):
        self.assertIsInstance(result, list)
        order = [hwprobe.LEVELS.index(c["level"]) for c in result]
        self.assertEqual(order, sorted(order), "most severe first")
        ids = [c["id"] for c in result]
        self.assertEqual(len(ids), len(set(ids)), "ids are unique")
        for c in result:
            self.assertEqual(set(c), KEYS)
            self.assertIn(c["level"], hwprobe.LEVELS)
            self.assertTrue(c["title"].strip() and c["detail"].strip())
            for key in KEYS:
                self.assertIsInstance(c[key], str)
            if c["level"] in ("warn", "block"):
                self.assertTrue(c["fix"].strip(), f"{c['id']} needs a concrete fix")
        json.dumps(result)


class Machines(ChecksCase):
    def test_thinkpad_t480s(self):
        by_id, _, _ = self.checks_for(fx.build_thinkpad_t480s, fx.hackmate_profile_t480s)
        levels = {k: v["level"] for k, v in by_id.items()}
        self.assertEqual(levels["cpu"], "ok")
        self.assertIn("8ª generazione", by_id["cpu"]["detail"])
        self.assertEqual(levels["disco-nvme0n1"], "warn")              # Samsung PM981
        self.assertIn("PM981", by_id["disco-nvme0n1"]["detail"])
        self.assertEqual(levels["cfg-lock"], "info")
        self.assertEqual(levels["vt-d"], "info")
        self.assertEqual(levels["secure-boot"], "ok")
        self.assertEqual(levels["avvio-uefi"], "ok")
        self.assertEqual(levels["wifi-intel"], "info")
        self.assertEqual(levels["ethernet"], "ok")
        self.assertEqual(levels["ram"], "ok")
        self.assertNotIn("block", levels.values())
        self.assertNotIn("gpu-unsupported", levels)
        self.assertEqual(hwprobe.worst_level(list(by_id.values())), "warn")

    def test_thinkpad_with_secure_boot(self):
        by_id, _, _ = self.checks_for(fx.build_thinkpad_t480s, fx.hackmate_profile_t480s, secure_boot=True)
        self.assertEqual(by_id["secure-boot"]["level"], "warn")
        self.assertIn("Disabled", by_id["secure-boot"]["fix"])

    def test_desktop_z390_is_clean(self):
        by_id, _, _ = self.checks_for(fx.build_desktop_z390, fx.hackmate_profile_z390)
        levels = {k: v["level"] for k, v in by_id.items()}
        self.assertEqual(levels["cfg-lock"], "ok")
        self.assertNotIn("vt-d", levels)
        self.assertNotIn("sata-raid", levels)
        self.assertEqual(levels["wifi"], "info")                       # no Wi-Fi card: wired only
        self.assertFalse({"warn", "block"} & set(levels.values()), levels)
        self.assertEqual(hwprobe.worst_level(list(by_id.values())), "info")

    def test_desktop_z390_sata_raid(self):
        by_id, _, _ = self.checks_for(fx.build_desktop_z390, fx.hackmate_profile_z390, sata_raid=True)
        self.assertEqual(by_id["sata-raid"]["level"], "warn")
        self.assertIn("AHCI", by_id["sata-raid"]["fix"])
        self.assertIn("Windows", by_id["sata-raid"]["fix"])

    def test_ryzen_with_nvidia(self):
        by_id, _, _ = self.checks_for(fx.build_desktop_ryzen, fx.hackmate_profile_ryzen)
        self.assertEqual(by_id["gpu-unsupported"]["level"], "warn")
        self.assertEqual(by_id["secure-boot"]["level"], "warn")
        self.assertEqual(by_id["vt-d"]["level"], "info")
        self.assertIn("AMD-Vi", by_id["vt-d"]["title"])
        self.assertEqual(by_id["cpu"]["level"], "ok")
        self.assertNotIn("cfg-lock", by_id)                            # Intel-only register
        self.assertNotIn("amd-laptop", by_id)
        self.assertNotIn("block", {c["level"] for c in by_id.values()})

    def test_tiger_lake_laptop(self):
        by_id, _, _ = self.checks_for(fx.build_laptop_tigerlake, fx.hackmate_profile_tigerlake)
        self.assertEqual(by_id["vmd"]["level"], "warn")
        self.assertIn("VMD", by_id["vmd"]["fix"])
        self.assertEqual(by_id["igpu-xe-laptop"]["level"], "warn")
        self.assertNotIn("gpu-unsupported", by_id)                     # same cause, said once
        self.assertEqual(by_id["secure-boot"]["level"], "warn")
        self.assertEqual(by_id["audio"]["level"], "info")              # SOF: codec not readable
        self.assertEqual(by_id["wifi-intel"]["level"], "info")
        # with the vmd driver loaded the disk is visible: no "no disk" alarm on top
        self.assertNotIn("nessun-disco", by_id)

    def test_tiger_lake_vmd_without_driver_hides_the_disk(self):
        by_id, _, _ = self.checks_for(fx.build_laptop_tigerlake, fx.hackmate_profile_tigerlake, vmd_driver=False)
        self.assertEqual(by_id["vmd"]["level"], "warn")
        self.assertEqual(by_id["nessun-disco"]["level"], "warn")
        self.assertIn("RAID/VMD", by_id["nessun-disco"]["detail"])

    def test_mediatek_wifi(self):
        profile = fx.hackmate_profile_tigerlake()
        profile.update(wifi_chipset="", wifi_name="MEDIATEK Corp. MT7921")
        by_id, _, _ = self.checks_for(fx.build_laptop_tigerlake, profile, wifi=(0x14C3, 0x7961))
        self.assertEqual(by_id["wifi"]["level"], "info")
        self.assertIn("MediaTek", by_id["wifi"]["detail"])
        self.assertNotIn("wifi-intel", by_id)

    def test_pentium_desktop(self):
        by_id, _, _ = self.checks_for(fx.build_desktop_pentium, fx.hackmate_profile_pentium)
        self.assertEqual(by_id["avvio-legacy"]["level"], "warn")
        self.assertIn("CSM", by_id["avvio-legacy"]["fix"])
        self.assertEqual(by_id["cpu"]["level"], "ok")                  # desktop Pentium: generation 8, supported
        self.assertEqual(by_id["cpu-avx2"]["level"], "info")
        self.assertEqual(by_id["ram"]["level"], "info")                # 4 GB: enough, barely
        self.assertEqual(by_id["cfg-lock"]["level"], "info")
        self.assertNotIn("secure-boot", by_id)                         # meaningless in legacy mode
        self.assertNotIn("cpu-lowend-laptop", by_id)
        self.assertNotIn("gpu-unsupported", by_id)                     # UHD 610, generation 8

    def test_checks_without_a_hackmate_profile(self):
        by_id, _, _ = self.checks_for(fx.build_laptop_tigerlake)
        self.assertEqual(by_id["igpu-xe-laptop"]["level"], "warn")
        self.assertEqual(by_id["vmd"]["level"], "warn")


class Blockers(ChecksCase):
    def test_amd_laptop(self):
        def build(root):
            m = fx.build_desktop_ryzen(root)
            m.cpu("AuthenticAMD", 23, 0x60, 1, "AMD Ryzen 5 4500U with Radeon Graphics", cores=6, threads=6)
            m.dmi(chassis_type=10)
            m.battery()
            return m

        profile = fx.hackmate_profile_ryzen(battery_seen=True)
        profile.update(cpu_name="AMD Ryzen 5 4500U with Radeon Graphics")
        by_id, _, new = self.checks_for(build, profile)
        self.assertEqual(new["platform"], "laptop")
        self.assertEqual(by_id["amd-laptop"]["level"], "block")
        self.assertEqual(hwprobe.worst_level(list(by_id.values())), "block")

    def test_pentium_laptop(self):
        profile = fx.hackmate_profile_pentium()
        profile.update(platform="laptop")
        by_id, _, _ = self.checks_for(fx.build_desktop_pentium, profile, chassis_type=10)
        self.assertEqual(by_id["cpu-lowend-laptop"]["level"], "block")

    def test_non_x86(self):
        def build(root):
            m = fx.Machine(root)
            m.file("/proc/cpuinfo", "processor\t: 0\nvendor_id\t: ARM\ncpu family\t: 8\nmodel\t\t: 1\n"
                                    "model name\t: Cortex-A76\nflags\t\t: fp asimd")
            return m

        by_id, _, _ = self.checks_for(build)
        self.assertEqual(by_id["cpu-non-x86"]["level"], "block")

    def test_fixable_bios_settings_are_never_blockers(self):
        for build, profile, kwargs in (
            (fx.build_laptop_tigerlake, fx.hackmate_profile_tigerlake, {}),
            (fx.build_desktop_z390, fx.hackmate_profile_z390, {"sata_raid": True}),
            (fx.build_desktop_pentium, fx.hackmate_profile_pentium, {}),
        ):
            with self.subTest(build.__name__):
                by_id, _, _ = self.checks_for(build, profile, root_name=build.__name__, **kwargs)
                self.assertNotIn("block", {c["level"] for c in by_id.values()})


class SingleConditions(ChecksCase):
    def test_low_memory(self):
        def build(root):
            m = fx.build_desktop_pentium(root)
            m.meminfo(1900)
            return m

        by_id, _, _ = self.checks_for(build, fx.hackmate_profile_pentium)
        self.assertEqual(by_id["ram"]["level"], "warn")
        self.assertEqual(by_id["ram-live"]["level"], "warn")

    def test_emmc_only(self):
        def build(root):
            m = fx.build_desktop_pentium(root, chassis_type=10)
            os.remove(os.path.join(root, "sys/block/sda"))
            m.pci("00:1e.4", 0x8086, 0x9d2b, 0x080501, driver="sdhci-pci")
            m.disk_emmc("mmcblk0", "00:1e.4", "DF4064", 64)
            return m

        by_id, facts, _ = self.checks_for(build)
        self.assertEqual([d["transport"] for d in facts["storage"]["disks"]], ["emmc"])
        self.assertEqual(by_id["solo-emmc"]["level"], "warn")

    def test_no_internal_disk(self):
        def build(root):
            m = fx.build_desktop_pentium(root)
            os.remove(os.path.join(root, "sys/block/sda"))
            m.disk_usb("sdb", "00:14.0", "Cruzer Blade", 16)
            return m

        by_id, _, _ = self.checks_for(build)
        self.assertEqual(by_id["nessun-disco"]["level"], "warn")
        self.assertNotIn("solo-emmc", by_id)

    def test_amd_apu_graphics(self):
        def build(root):
            m = fx.build_desktop_ryzen(root)
            m.cpu("AuthenticAMD", 25, 0x50, 0, "AMD Ryzen 7 5700G with Radeon Graphics", cores=8, threads=16)
            d = m.pci_dir("09:00.0")
            m.file(f"{d}/vendor", "0x1002")
            m.file(f"{d}/device", "0x1638")
            return m

        by_id, facts, _ = self.checks_for(build)
        self.assertEqual([(g["vendor"], g["role"]) for g in facts["gpus"]], [("amd", "igpu")])
        self.assertEqual(by_id["gpu-amd-integrata"]["level"], "warn")

    def test_optimus_laptop(self):
        def build(root):
            m = fx.build_thinkpad_t480s(root)
            m.pci("00:1c.4", 0x8086, 0x9d10, 0x060400, driver="pcieport")
            m.pci("01:00.0", 0x10DE, 0x1C8C, 0x030200, parent="00:1c.4", driver="nouveau")
            return m

        profile = fx.hackmate_profile_t480s()
        by_id, facts, new = self.checks_for(build, profile)
        self.assertEqual((new["dgpu_vendor"], new["dgpu_device_id"]), ("nvidia", "10de:1c8c"))
        self.assertEqual(by_id["gpu-nvidia-spenta"]["level"], "info")
        self.assertNotIn("gpu-unsupported", by_id)

    def test_virtual_machine(self):
        def build(root):
            m = fx.build_desktop_pentium(root)
            m.cpu("GenuineIntel", 6, 0x9E, 10, "Intel(R) Pentium(R) Gold G5400 CPU @ 3.70GHz", 2, 4, hypervisor=True)
            return m

        by_id, _, _ = self.checks_for(build)
        self.assertEqual(by_id["macchina-virtuale"]["level"], "info")
        self.assertEqual(by_id["avvio-legacy"]["level"], "info")       # downgraded: not the real firmware

    def test_atom_class_cpu(self):
        def build(root):
            m = fx.build_desktop_pentium(root, chassis_type=3)
            m.cpu("GenuineIntel", 6, 0x7A, 1, "Intel(R) Celeron(R) J4005 CPU @ 2.00GHz", cores=2, threads=2)
            return m

        by_id, _, _ = self.checks_for(build)
        self.assertEqual(by_id["cpu-atom"]["level"], "warn")
        self.assertNotIn("cpu", by_id)

    def test_platform_conflict_is_reported(self):
        def build(root):
            m = fx.build_desktop_pentium(root)
            m.battery()
            return m

        by_id, _, _ = self.checks_for(build, fx.hackmate_profile_pentium)
        self.assertEqual(by_id["tipo-computer"]["level"], "info")

    def test_unreadable_inputs_never_raise(self):
        for facts in (None, {}, {"cpu": None, "firmware": None, "storage": None, "network": None}, []):
            with self.subTest(facts=facts):
                self.assert_well_formed(hwprobe.run_checks(facts))
        junk = {"cpu": 1, "gpus": "x", "storage": {"disks": [3], "controllers": "y"}, "firmware": [],
                "memory": {"usable_mb": "many"}, "network": 5, "pci": [1], "audio": {"onboard": 7},
                "platform": "?", "errors": ["boom"]}
        result = hwprobe.run_checks(junk, {"cpu_generation": "eight"})
        self.assert_well_formed(result)
        self.assertTrue(any(c["id"].startswith("errore-") for c in result))


class HackMateVerdicts(ChecksCase):
    def test_translated_and_unknown_rules_from_hackmate(self):
        self.use_stub_hackmate()
        by_id, _, _ = self.checks_for(fx.build_desktop_ryzen, fx.hackmate_profile_ryzen)
        # the stub has a rule this wizard does not know: passed through, not dropped
        self.assertEqual(by_id["hackmate-1"]["level"], "warn")
        self.assertIn("A brand new rule", by_id["hackmate-1"]["detail"])
        # ...and the stub does *not* flag the GPU, so neither does the wizard
        self.assertNotIn("gpu-unsupported", by_id)

    def test_will_not_boot_maps_to_block(self):
        self.use_stub_hackmate()
        result = hwprobe.run_checks({}, {"cpu_vendor": "amd", "platform": "laptop", "wifi_chipset": "intel"})
        by_id = self.by_id(result)
        self.assertEqual(by_id["amd-laptop"]["level"], "block")
        self.assertEqual(by_id["wifi-intel"]["level"], "info")

    def test_mirror_matches_real_hackmate(self):
        self.use_real_hackmate()
        from hwprobe import upstream

        cases = [
            {"cpu_vendor": "amd", "platform": "laptop", "gpu_vendor": "amd"},
            {"cpu_vendor": "intel", "platform": "laptop", "cpu_name": "Intel(R) Celeron(R) N4000", "gpu_vendor": "intel",
             "cpu_generation": 0},
            {"cpu_vendor": "intel", "platform": "laptop", "cpu_generation": 11, "gpu_vendor": "intel"},
            {"cpu_vendor": "intel", "platform": "desktop", "cpu_generation": 12, "gpu_vendor": "intel"},
            {"cpu_vendor": "intel", "platform": "desktop", "cpu_generation": 12, "gpu_vendor": "intel",
             "dgpu_vendor": "amd"},
            {"cpu_vendor": "amd", "platform": "desktop", "gpu_vendor": "nvidia", "cpu_generation": 10},
            {"cpu_vendor": "intel", "platform": "desktop", "cpu_generation": 9, "gpu_vendor": "intel",
             "wifi_chipset": "atheros"},
            {"cpu_vendor": "intel", "platform": "laptop", "cpu_generation": 8, "gpu_vendor": "intel",
             "wifi_chipset": "intel"},
        ]
        for profile in cases:
            with self.subTest(profile=profile):
                warnings = upstream.warnings_for(profile)
                self.assertIsNotNone(warnings)
                translated = []
                for text in warnings:
                    hits = [cid for cid, row in checks_mod._UPSTREAM.items() if row[0] in text]
                    self.assertEqual(len(hits), 1, f"no single translation for: {text[:60]}")
                    translated.append(hits[0])
                self.assertEqual(sorted(translated), sorted(checks_mod._mirror_hackmate(profile)))

    def test_real_hackmate_on_the_reference_machines(self):
        self.use_real_hackmate()
        by_id, _, _ = self.checks_for(fx.build_laptop_tigerlake, fx.hackmate_profile_tigerlake, root_name="tgl")
        self.assertEqual(by_id["igpu-xe-laptop"]["level"], "warn")
        self.assertNotIn("gpu-unsupported", by_id)
        self.assertFalse([c for c in by_id if c.startswith("hackmate-")], "untranslated HackMate warning")
        by_id, _, _ = self.checks_for(fx.build_desktop_ryzen, fx.hackmate_profile_ryzen, root_name="ryzen")
        self.assertEqual(by_id["gpu-unsupported"]["level"], "warn")
        self.assertEqual(by_id["audio"]["level"], "ok")                # ALC892 has a layout upstream
        by_id, _, _ = self.checks_for(fx.build_desktop_z390, fx.hackmate_profile_z390, root_name="z390")
        self.assertFalse({"warn", "block"} & {c["level"] for c in by_id.values()})

    def test_audio_layout_known_to_hackmate(self):
        self.use_stub_hackmate()
        by_id, _, _ = self.checks_for(fx.build_thinkpad_t480s, fx.hackmate_profile_t480s)
        self.assertEqual(by_id["audio"]["level"], "ok")

        def conexant(root):
            m = fx.build_thinkpad_t480s(root)
            m.codec(0, 0, 0x14F15098, "CX20632", "Conexant", "00:1f.3")
            return m

        profile = fx.hackmate_profile_t480s()
        profile["audio_codec"] = "Conexant CX20632"
        by_id, _, _ = self.checks_for(conexant, profile, root_name="cx")
        self.assertEqual(by_id["audio"]["level"], "info")


class Summary(ChecksCase):
    LABELS = ["Modello", "Processore", "Scheda grafica", "Audio", "Rete cablata", "Wi-Fi", "Bluetooth", "Dischi",
              "Memoria", "Tipo", "Firmware"]

    def rows(self, build, profile_fn=None, **kwargs):
        build(self.root(), **kwargs)
        facts = hwprobe.collect(self.root())
        profile = hwprobe.reconcile(profile_fn(), facts)[0] if profile_fn else None
        rows = hwprobe.summary(facts, profile)
        for row in rows:
            self.assertIsInstance(row, tuple)
            self.assertEqual(len(row), 2)
            self.assertTrue(all(isinstance(x, str) and x for x in row))
        return rows, dict(rows)

    def test_thinkpad(self):
        rows, d = self.rows(fx.build_thinkpad_t480s, fx.hackmate_profile_t480s)
        labels = [label for label, _ in rows]
        self.assertEqual(labels[:len(self.LABELS)], self.LABELS)
        self.assertEqual(d["Modello"], "LENOVO ThinkPad T480s (20L7CTO1WW)")
        self.assertIn("Intel Core i5-8350U", d["Processore"])
        self.assertIn("8ª generazione (Kaby Lake-R)", d["Processore"])
        self.assertIn("4 core / 8 thread", d["Processore"])
        self.assertIn("UHD Graphics 620", d["Scheda grafica"])
        self.assertIn("integrata", d["Scheda grafica"])
        self.assertEqual(d["Audio"], "Realtek ALC257")
        self.assertIn("I219", d["Rete cablata"])
        self.assertIn("8265", d["Wi-Fi"])
        self.assertIn("Intel", d["Bluetooth"])
        self.assertIn("512 GB", d["Dischi"])
        self.assertIn("NVMe", d["Dischi"])
        self.assertTrue(d["Tipo"].startswith("portatile"))
        self.assertIn("UEFI", d["Firmware"])
        self.assertIn("Secure Boot disattivato", d["Firmware"])
        self.assertEqual(d["CFG Lock"], "attivo")
        self.assertIn("SMBus", d["Touchpad"])
        self.assertEqual(d["Mac di riferimento"], "MacBookPro15,2")

    def test_desktop_with_filler_product_name(self):
        rows, d = self.rows(fx.build_desktop_z390, fx.hackmate_profile_z390)
        self.assertEqual(d["Modello"], "scheda madre ASUSTeK COMPUTER INC. ROG STRIX Z390-E GAMING")
        self.assertIn("integrata", d["Scheda grafica"])
        self.assertIn("dedicata", d["Scheda grafica 2"])
        self.assertIn("ALCS1220A", d["Audio"])
        self.assertEqual(d["Wi-Fi"], "non presente")
        self.assertTrue(d["Tipo"].startswith("fisso"))
        self.assertEqual(d["Chipset"], "Z390")
        self.assertNotIn("Touchpad", d)

    def test_without_profile_and_legacy(self):
        rows, d = self.rows(fx.build_desktop_pentium)
        self.assertIn("8ª generazione (Coffee Lake)", d["Processore"])
        self.assertIn("Legacy", d["Firmware"])
        self.assertNotIn("Secure Boot", d["Firmware"])
        self.assertNotIn("Mac di riferimento", d)

    def test_dell_codec_shows_both_names(self):
        def build(root):
            m = fx.build_thinkpad_t480s(root)
            m.codec(0, 0, 0x10EC0256, "ALC3246", "Realtek", "00:1f.3")

        rows, d = self.rows(build)
        self.assertEqual(d["Audio"], "Realtek ALC256 (per Linux: ALC3246)")

    def test_never_raises(self):
        for facts in (None, {}, {"cpu": 3, "dmi": [], "gpus": 1, "storage": "x", "network": None, "memory": 2}):
            with self.subTest(facts=facts):
                rows = hwprobe.summary(facts, {"platform": 9})
                self.assertIsInstance(rows, list)
                self.assertEqual(rows[0][0], "Modello")


class Report(ChecksCase):
    def test_bundle(self):
        m = fx.build_thinkpad_t480s(self.root())
        m.dmi_table(b"\x7f\x04\x00\x7f\x00\x00")
        facts = hwprobe.collect(self.root())
        profile, corrections = hwprobe.reconcile(fx.hackmate_profile_t480s(), facts)
        out = os.path.join(self.tmp, "report-acpi-named-dir")
        written = hwprobe.write_report(facts, out, profile, corrections)
        rel = sorted(os.path.relpath(p, out) for p in written)
        self.assertTrue(all(os.path.isfile(p) for p in written))
        for expected in ("facts.json", "rapporto-hardware.txt", "profilo-hackmate.json", "acpi/DSDT.aml",
                         "acpi/DMAR.aml", "acpi/dynamic/SSDT10.aml", "dmi/DMI.bin"):
            self.assertIn(expected, rel)
        with open(os.path.join(out, "facts.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["cpu"]["model"], 0x8E)
        with open(os.path.join(out, "acpi", "DSDT.aml"), "rb") as fh:
            self.assertTrue(fh.read().startswith(b"DSDT"))
        with open(os.path.join(out, "rapporto-hardware.txt"), encoding="utf-8") as fh:
            text = fh.read()
        for needle in ("RIEPILOGO", "ThinkPad T480s", "CONTROLLI PRIMA DI INIZIARE", "CORREZIONI AL PROFILO",
                       "cpu_vendor: 'genuineintel' -> 'intel'", "PciRoot(0x0)/Pci(0x1C,0x0)/Pci(0x0,0x0)",
                       "MSR 0xE2 bit 15", "numeri di serie"):
            self.assertIn(needle, text)
        with open(os.path.join(out, "profilo-hackmate.json"), encoding="utf-8") as fh:
            saved = json.load(fh)
        self.assertEqual(saved["profile"]["cpu_vendor"], "intel")
        self.assertEqual(len(saved["corrections"]), len(corrections))

    def test_minimal_report_without_profile(self):
        os.makedirs(self.root())
        facts = hwprobe.collect(self.root())
        out = os.path.join(self.tmp, "out", "nested")
        written = hwprobe.write_report(facts, out)
        self.assertEqual(sorted(os.path.basename(p) for p in written), ["facts.json", "rapporto-hardware.txt"])


class CommandLine(ChecksCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_json_alone_is_the_facts(self):
        fx.build_desktop_z390(self.root())
        code, out, _ = self.run_cli("--root", self.root(), "--json")
        self.assertEqual(code, 0)
        facts = json.loads(out)
        self.assertEqual(facts["hwprobe_facts"], 1)
        self.assertEqual(facts["chipset"]["model"], "Z390")

    def test_summary_and_checks_text(self):
        fx.build_laptop_tigerlake(self.root())
        code, out, _ = self.run_cli("--root", self.root(), "--summary")
        self.assertEqual(code, 0)
        self.assertIn("Modello:", out)
        self.assertIn("Dell Inc. XPS 13 9310", out)
        self.assertNotIn("[ATTENZIONE]", out)
        code, out, _ = self.run_cli("--root", self.root(), "--checks")
        self.assertEqual(code, 0)
        self.assertIn("[ATTENZIONE] Intel VMD attivo", out)
        self.assertIn("Cosa fare:", out)
        code, out, _ = self.run_cli("--root", self.root())
        self.assertIn("Modello:", out)
        self.assertIn("[ATTENZIONE]", out)

    def test_exit_zero_even_with_blockers(self):
        fx.build_desktop_pentium(self.root(), chassis_type=10)
        code, out, _ = self.run_cli("--root", self.root(), "--json", "--checks", "--summary")
        self.assertEqual(code, 0)
        doc = json.loads(out)
        self.assertEqual(doc["worst_level"], "block")
        self.assertIn("cpu-lowend-laptop", [c["id"] for c in doc["checks"]])
        self.assertEqual(doc["summary"][0][0], "Modello")

    def test_spec_with_hackmates_writer(self):
        src = self.use_stub_hackmate()
        fx.build_desktop_ryzen(self.root())
        profile_path = os.path.join(self.tmp, "scan.json")
        with open(profile_path, "w", encoding="utf-8") as fh:
            json.dump({"hackmate_spec": 1, "profile": fx.hackmate_profile_ryzen()}, fh)
        spec = os.path.join(self.tmp, "out", "spec.json")
        code, out, _ = self.run_cli("--root", self.root(), "--profile", profile_path, "--spec", spec,
                                    "--hackmate-src", src)
        self.assertEqual(code, 0)
        with open(spec, encoding="utf-8") as fh:
            doc = json.load(fh)
        self.assertEqual(doc["written_by"], "stub")
        self.assertEqual(doc["hackmate_spec"], 1)
        self.assertEqual(doc["profile"]["cpu_vendor"], "amd")
        self.assertEqual(doc["profile"]["smbios_model"], "MacPro7,1")
        self.assertIn("cpu_vendor: 'authenticamd' -> 'amd'", out)
        self.assertIn("Spec scritto in", out)

    def test_spec_without_hackmate_keeps_the_same_shape(self):
        fx.build_desktop_z390(self.root())
        profile_path = os.path.join(self.tmp, "scan.json")
        with open(profile_path, "w", encoding="utf-8") as fh:
            json.dump(fx.hackmate_profile_z390(), fh)                  # bare profile, no envelope
        spec = os.path.join(self.tmp, "spec.json")
        code, out, _ = self.run_cli("--root", self.root(), "--profile", profile_path, "--spec", spec, "--json",
                                    "--hackmate-src", os.path.join(self.tmp, "missing"))
        self.assertEqual(code, 0)
        with open(spec, encoding="utf-8") as fh:
            doc = json.load(fh)
        self.assertEqual(sorted(doc), ["hackmate_spec", "profile"])
        self.assertEqual(doc["profile"]["audio_codec"], "Realtek ALCS1220A (ALC1220)")
        self.assertEqual(doc["profile"]["raw_pci"], [])
        result = json.loads(out)
        self.assertEqual(result["spec"]["writer"], "hwprobe")
        self.assertIn("audio_codec", [c["field"] for c in result["corrections"]])

    def test_spec_from_facts_alone_warns_on_stderr(self):
        fx.build_desktop_z390(self.root())
        spec = os.path.join(self.tmp, "spec.json")
        code, _, err = self.run_cli("--root", self.root(), "--spec", spec,
                                    "--hackmate-src", os.path.join(self.tmp, "missing"))
        self.assertEqual(code, 0)
        self.assertIn("non importabili", err)
        with open(spec, encoding="utf-8") as fh:
            profile = json.load(fh)["profile"]
        self.assertEqual((profile["cpu_generation"], profile["platform"]), (9, "desktop"))

    def test_report_option(self):
        fx.build_thinkpad_t480s(self.root())
        out_dir = os.path.join(self.tmp, "rep")
        code, out, _ = self.run_cli("--root", self.root(), "--report", out_dir)
        self.assertEqual(code, 0)
        self.assertTrue(os.path.isfile(os.path.join(out_dir, "rapporto-hardware.txt")))
        self.assertIn("Rapporto scritto in", out)

    def test_module_entry_point(self):
        fx.build_desktop_pentium(self.root())
        env = dict(os.environ, PYTHONPATH=fx.LIB)
        env.pop("HACKMATE_SRC", None)
        done = subprocess.run([sys.executable, "-m", "hwprobe", "--root", self.root(), "--json", "--checks"],
                              capture_output=True, text=True, env=env, timeout=60, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("avvio-legacy", [c["id"] for c in json.loads(done.stdout)["checks"]])
        bad = subprocess.run([sys.executable, "-m", "hwprobe", "--profile", os.path.join(self.tmp, "nope.json")],
                             capture_output=True, text=True, env=env, timeout=60, check=False)
        self.assertEqual(bad.returncode, 1)
        self.assertIn("errore interno", bad.stderr)


if __name__ == "__main__":
    unittest.main()
