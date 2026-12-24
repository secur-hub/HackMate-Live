"""Test del PC fisso i7-6700K + Z170 + HD 530 + RX 580/570 (A30, 24/12).

Due gruppi:
* ``Oggi``: cosa fanno adesso hwprobe e HackMate (devono passare sulla live così com'è);
* ``Proposta``: i controlli e la nota di ``proposta-hwprobe.patch``; saltati se la patch non è applicata.

Uso (dalla radice del repository):
    python3 -m unittest discover -s tools/ricerca-desktop/a30 -p 'test_*.py'
Con ``HACKMATE_SRC=/percorso/hackmate/src`` girano anche i test con HackMate vero (config.plist).
"""

from __future__ import annotations

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pc_6700k  # noqa: E402

from hwprobe_fixtures import ProbeCase  # noqa: E402

import hwprobe  # noqa: E402
from hwprobe import checks as checks_mod  # noqa: E402

PROPOSTA = hasattr(checks_mod, "_polaris_extra")


class Base(ProbeCase):
    def setUp(self):
        super().setUp()
        hwprobe.set_language("it")

    def run_all(self, card="rx580-8gb", igpu=True, real=False):
        if real:
            self.use_real_hackmate()
        root = self.root(card + ("" if igpu else "-noigpu"))
        pc_6700k.build_desktop_z170(root, card=card, igpu=igpu)
        facts = hwprobe.collect(root)
        full = hwprobe.reconcile_full(pc_6700k.hackmate_profile_z170(card, igpu=igpu), facts)
        profile = full["profile"]
        checks = hwprobe.run_checks(facts, profile)
        macos = hwprobe.advise_macos(facts, profile, checks)
        return facts, full, profile, self.by_id(checks), macos


class Oggi(Base):
    def test_riconoscimento(self):
        facts, full, profile, by_id, _ = self.run_all()
        self.assertEqual(facts["cpu"]["microarch"], "Skylake-S/H")
        self.assertEqual(facts["chipset"]["model"], "Z170")
        roles = {g["ids"]: g["role"] for g in facts["gpus"]}
        self.assertEqual(roles, {"8086:1912": "igpu", "1002:67df": "dgpu"})
        self.assertEqual((profile["cpu_generation"], profile["cpu_codename"], profile["oc_platform"]),
                         (6, "Skylake", "Skylake"))
        self.assertEqual(profile["smbios_model"], "iMac17,1")
        self.assertEqual(profile["audio_codec"], "Realtek ALC1150")      # corretto: HackMate leggeva l'HDMI della RX
        self.assertEqual(by_id["cpu"]["level"], "ok")
        # il controllo «audio» compare solo con HackMate importabile (tabella dei layout di AppleALC)
        # oggi nessun controllo parla della scheda AMD o della HD 530 senza schermo
        self.assertFalse({"gpu-unsupported", "igpu-unused", "igpu-needs-amd"} & set(by_id))

    def test_versione_consigliata_ventura(self):
        _f, _full, _p, _c, macos = self.run_all()
        self.assertEqual(macos["status"], "ok")
        self.assertEqual(macos["recommended"]["version"], "13")
        self.assertEqual(macos["available"][0]["version"], "13")          # 14, 15 e 26 chiedono la 7ª generazione
        self.assertEqual([r["id"] for r in macos["reasons"]], ["macos-hackmate"])

    def test_tutte_le_schede_uguali_per_la_live(self):
        for card in sorted(pc_6700k.CARDS):
            with self.subTest(card=card):
                facts, _full, profile, by_id, macos = self.run_all(card)
                self.assertEqual(profile["dgpu_vendor"], "amd")
                self.assertEqual(macos["recommended"]["version"], "13")
                if not PROPOSTA:
                    # anche la 2048SP (6FDF) passa senza avvisi: è il buco che la proposta chiude
                    self.assertNotIn("gpu-amd-6fdf", by_id)

    def test_hd530_spenta(self):
        facts, _full, profile, by_id, macos = self.run_all("rx570-4gb", igpu=False)
        self.assertEqual([g["role"] for g in facts["gpus"]], ["dgpu"])
        self.assertEqual((profile["gpu_vendor"], profile["dgpu_vendor"]), ("amd", ""))
        self.assertEqual(macos["recommended"]["version"], "13")
        self.assertNotIn("igpu-senza-schermo", by_id)


@unittest.skipUnless(PROPOSTA, "proposta-hwprobe.patch non applicata")
class Proposta(Base):
    def test_hd530_senza_schermo(self):
        _f, _full, _p, by_id, _m = self.run_all()
        self.assertEqual(by_id["igpu-senza-schermo"]["level"], "info")
        self.assertIn("HD Graphics 530", by_id["igpu-senza-schermo"]["detail"])
        self.assertIn("PEG", by_id["igpu-senza-schermo"]["fix"])

    def test_2048sp(self):
        _f, _full, _p, by_id, macos = self.run_all("rx580-2048sp")
        c = by_id["gpu-amd-6fdf"]
        self.assertEqual(c["level"], "warn")
        self.assertIn("1002:6fdf", c["detail"])
        self.assertIn("PciRoot(0x0)/Pci(0x1,0x0)/Pci(0x0,0x0)", c["fix"])
        self.assertIn("DF670000", c["fix"])
        self.assertNotIn("igpu-senza-schermo", by_id)                  # la HD 530 non ha una scheda AMD da aiutare
        self.assertNotIn("macos-hackmate-amd", [n["id"] for n in macos["notes"]])

    def test_nota_hackmate(self):
        for card in ("rx580-8gb", "rx570-4gb", "rx590"):
            with self.subTest(card=card):
                _f, _full, _p, _c, macos = self.run_all(card)
                notes = {n["id"]: n for n in macos["notes"]}
                self.assertIn("macos-hackmate-amd", notes)
                self.assertIn("6ª generazione", notes["macos-hackmate-amd"]["detail"])
                self.assertIn("Tahoe (26)", notes["macos-hackmate-amd"]["detail"])

    def test_inglese(self):
        hwprobe.set_language("en")
        try:
            _f, _full, _p, by_id, macos = self.run_all("rx580-2048sp")
            self.assertTrue(by_id["gpu-amd-6fdf"]["title"].startswith("Radeon RX 580 2048SP: macOS has no driver"))
            _f, _full, _p, by_id, macos = self.run_all()
            self.assertIn("6th generation", {n["id"]: n for n in macos["notes"]}["macos-hackmate-amd"]["detail"])
        finally:
            hwprobe.set_language("it")


class ConHackMate(Base):
    """config.plist che HackMate genera per questo PC (serve ``HACKMATE_SRC``)."""

    def config(self, card="rx580-8gb", igpu=True, major=13):
        _f, _full, profile, _c, macos = self.run_all(card, igpu, real=True)
        from hwprobe import upstream
        hw, cg, sm = (upstream._module(n) for n in ("hardware", "config_gen", "smbios"))
        prof = hw.profile_from_dict(profile)
        return cg.generate(prof, sm.generate(prof), major), macos

    def test_ventura_con_hd530(self):
        cfg, macos = self.config()
        self.assertEqual(macos["source"], "hackmate")
        self.assertEqual(macos["available"][0]["version"], "13")
        self.assertEqual(cfg["PlatformInfo"]["Generic"]["SystemProductName"], "iMac17,1")
        igpu = cfg["DeviceProperties"]["Add"]["PciRoot(0x0)/Pci(0x2,0x0)"]
        self.assertEqual(igpu["AAPL,ig-platform-id"], bytes.fromhex("03001259"))   # 0x59120003, KBL senza schermo
        self.assertEqual(igpu["device-id"], bytes.fromhex("12590000"))             # 1912 presentata come 5912
        self.assertEqual(igpu["AAPL,GfxYTile"], bytes.fromhex("01000000"))
        self.assertFalse(any("Pci(0x1,0x0)" in k for k in cfg["DeviceProperties"]["Add"]))  # la RX non ha bisogno di nulla
        args = cfg["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]["boot-args"].split()
        self.assertIn("-no_compat_check", args)
        self.assertNotIn("revpatch=sbvmm", args)          # iMac17,1 non è supportato da Ventura: solo -no_compat_check
        kexts = [k["BundlePath"] for k in cfg["Kernel"]["Add"]]
        for name in ("Lilu.kext", "WhateverGreen.kext", "RestrictEvents.kext", "SMCRadeonGPU.kext"):
            self.assertIn(name, kexts)

    def test_monterey_senza_spoof(self):
        cfg, _ = self.config(major=12)
        igpu = cfg["DeviceProperties"]["Add"]["PciRoot(0x0)/Pci(0x2,0x0)"]
        self.assertEqual(igpu["AAPL,ig-platform-id"], bytes.fromhex("01001219"))   # 0x19120001, Skylake senza schermo
        self.assertNotIn("device-id", igpu)

    def test_hd530_spenta(self):
        cfg, _ = self.config("rx570-4gb", igpu=False)
        self.assertNotIn("PciRoot(0x0)/Pci(0x2,0x0)", cfg["DeviceProperties"]["Add"])
        self.assertEqual(cfg["PlatformInfo"]["Generic"]["SystemProductName"], "iMac17,1")   # senza iGPU resta iMac17,1

    def test_2048sp_nessuno_spoof(self):
        cfg, _ = self.config("rx580-2048sp")
        self.assertFalse(any("Pci(0x1,0x0)" in k for k in cfg["DeviceProperties"]["Add"]))


if __name__ == "__main__":
    unittest.main()
