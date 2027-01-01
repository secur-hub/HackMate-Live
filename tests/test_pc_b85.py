"""C1: PC fisso Haswell su B85 senza grafica Intel (RX 570, RTL8111, ALC887) con la strada Anathema.

La guida deve aggiungere rete e audio con un caricatore che è già sulla chiavetta completa, senza mai proporre Metal o
OpenGL, e i dischi con un altro sistema (OpenCore, Windows) vanno riconosciuti prima di cancellarli.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import test_hmlanathema as tha
from hwprobe_fixtures import ProbeCase
from pc_b85 import build_b85
from test_hwprobe_audio_m27 import corredo_piu_names

from hwprobe import audio, igpu
from hwprobe.cpu import collect_cpu, macos27_cpus
from hwprobe.util import Tree

LIB = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))
import hmlanathema as hana  # noqa: E402

GB = tha.GB


def plan_for(case, **machine) -> dict:
    """hana.intel_plan() sul PC finto: le stesse funzioni di hwprobe, con la radice del PC finto."""
    root = case.root()
    build_b85(root, **machine)
    names = ("collect", "is_laptop", "ethernet_anathema", "wifi_itlwm", "wifi_anathema")
    saved = {k: getattr(igpu, k) for k in names}
    saved_h = {k: getattr(hana, k) for k in ("_audio_plan", "_avx2", "script_dir")}
    case.addCleanup(lambda: [setattr(igpu, k, v) for k, v in saved.items()] +
                    [setattr(hana, k, v) for k, v in saved_h.items()])
    igpu.collect = lambda r="/", mem="/dev/mem": saved["collect"](root, "/dev/null")
    for k in names[1:]:
        setattr(igpu, k, (lambda f: lambda r="/": f(root))(saved[k]))
    hana._audio_plan = lambda: audio.m27_audio(root)
    hana._avx2 = lambda: True
    src = Path(root) / "script"
    (src / "intel").mkdir(parents=True)
    (src / "intel/chiavetta-intel.sh").write_text("")
    (src / "intel/opengl-intel.sh").write_text("")
    hana.script_dir = lambda: src
    return hana.intel_plan()


class Plan(ProbeCase):
    def name(self, plan: dict) -> str:
        return (f"{plan['model']}_{plan['platform'] or 'base'}_{plan['hdmi']}_{plan.get('memory') or 'intera'}"
                f"_rete{hana._rete(plan['network'])}{'_audio-' + plan['audio'] if plan['audio'] else ''}.img.zst")

    def test_network_and_sound_without_metal(self):
        plan = plan_for(self)
        self.assertTrue(plan["without_intel"])
        self.assertEqual((plan["network"], plan["network_id"], plan["audio"]), ("re", "10ec:8168", "ioaudiohda"))
        self.assertIn("ALC887", plan["audio_codec"])
        self.assertEqual((plan["metal"], plan["opengl"]), ("no", False))

    def test_the_loader_is_on_the_complete_stick(self):
        self.assertIn(self.name(plan_for(self)), corredo_piu_names().values(), "no Internet needed")

    def test_the_loader_without_sound_too(self):
        self.assertIn(self.name(dict(plan_for(self), audio="")), corredo_piu_names().values())

    def test_sound_only(self):
        plan = plan_for(self, ethernet=False)
        self.assertEqual((plan["network"], plan["network_id"], plan["audio"]), ("1", "", "ioaudiohda"))
        self.assertIn(self.name(plan), corredo_piu_names().values())

    def test_nothing_to_add(self):
        self.assertEqual(plan_for(self, ethernet=False, sound=False), {})

    def test_laptops_are_left_alone(self):
        self.assertEqual(plan_for(self, chassis=10), {})

    def test_all_the_processors_are_advised(self):
        root = self.root()
        build_b85(root)
        advice = macos27_cpus(collect_cpu(Tree(root)))
        self.assertEqual((advice["cores"], advice["threads"], advice["try"], advice["why"]), (4, 8, True, "intel"))


class UnsupportedIntel(ProbeCase):
    """Grafica Intel accesa ma senza driver per macOS 27: scrivania senza accelerazione, mai un piano vuoto."""

    def setUp(self):
        super().setUp()
        plan_for(self)                      # mette al loro posto le funzioni finte del PC B85

    def plan(self, device: str) -> dict:
        igpu.collect = lambda r="/", mem="/dev/mem": {"gpu": {"device": device}, "errors": []}
        return hana.intel_plan()

    def test_haswell_falls_back_to_network_and_sound(self):
        plan = self.plan("0x0412")
        self.assertEqual((plan["without_intel"], plan["clash"], plan["intel_gpu"]), (True, False, "0412"))
        self.assertEqual((plan["network"], plan["audio"], plan["metal"]), ("re", "ioaudiohda", "no"))

    def test_cards_the_ready_drivers_would_grab_get_the_basic_loader(self):
        """AppleIntelKBLGraphics e il framebuffer Coffee Lake conoscono 3E9B (senza una variante su un PC non portatile),
        9BC8 e 87C0: con quei caricatori partirebbero male. La 3E92 dei PC fissi ha la sua variante (F30)."""
        for dev in ("0x3e9b", "0x9bc8", "0x87c0"):
            plan = self.plan(dev)
            self.assertTrue(plan["clash"], dev)
            self.assertEqual((plan["network"], plan["audio"]), ("", ""), dev)
            self.assertFalse(hana.intel_ready(plan, "re", False, "ioaudiohda"), dev)
            ok, why = hana._start_intel(plan, "re", True, False, "ioaudiohda", False, None)
            self.assertFalse(ok, dev)

    def test_the_text_says_why(self):
        self.assertIn("8086:3e9b", hana.clash_text({"intel_gpu": "3e9b"}))
        self.assertIn("scrivania senza accelerazione", hana.clash_text({"intel_gpu": "3e9b"}))


class OtherPc(unittest.TestCase):
    """Un caricatore è di questo PC solo se tutto quello che dipende dal computer coincide, in tutti e due i versi."""

    PLAN = {"model": "skl", "platform": "59120000", "hdmi": "CD", "memory": "", "laptop": False, "without_intel": True,
            "metal": "no", "opengl": False, "network": "re", "audio": "ioaudiohda"}
    INTEL = dict(PLAN, without_intel=False, metal="desktop", opengl=True)
    PCS = {
        "B85 senza Intel": PLAN,
        "NUC8 3EA9": dict(INTEL, model="cfl", platform="", hdmi="no", network="anawifi"),
        "portatile 5916": dict(INTEL, platform="59160000", hdmi="no", laptop=True, network="wifi"),
        "portatile 5916 con 32 MB": dict(INTEL, platform="59160000", hdmi="no", laptop=True, network="wifi",
                                         memory="19,9"),
        "fisso 1912, stesse prese, rete e audio del B85": INTEL,
        "fisso 1912 con HDMI su D": dict(INTEL, hdmi="D"),
        "fisso 1912 con rete Intel": dict(INTEL, network="1"),
        "fisso 1912 senza audio": dict(INTEL, audio=""),
    }

    @staticmethod
    def loader(plan: dict, **changes) -> dict:
        """intel.txt come lo scrive la fase «intel» con la prima scelta della guida."""
        on = {"modello": plan["model"], "piattaforma": plan["platform"], "hdmi": plan["hdmi"], "rete": plan["network"] or "0",
              "memoria": plan["memory"], "metal": str(int(plan["metal"] != "no")), "audio": plan["audio"],
              "opengl": str(int(plan["opengl"])), "portatile": str(int(plan["platform"] == "59160000")),
              "senza_intel": str(int(plan["without_intel"]))}
        return dict(on, **changes)

    def test_every_pc_against_every_other(self):
        for a, mine in self.PCS.items():
            for b, other in self.PCS.items():
                got = hana.loader_for_other_pc(mine, self.loader(other))
                if a == b:
                    self.assertFalse(got, f"{a}: è il suo, non si rifà")
                elif (a, b) != ("fisso 1912, stesse prese, rete e audio del B85", "fisso 1912 senza audio"):
                    self.assertTrue(got, f"caricatore di «{b}» su «{a}»")

    def test_the_choices_of_the_guide_on_the_same_pc_are_not_redone(self):
        for name, plan in self.PCS.items():
            for change in ({"metal": "0"}, {"opengl": "0"}, {"audio": ""}, {"rete": "0"}, {"portatile": "0"},
                           {"metal": "0", "opengl": "0", "rete": "0", "audio": "", "portatile": "0"}):
                self.assertFalse(hana.loader_for_other_pc(plan, self.loader(plan, **change)), (name, change))

    def test_loaders_made_by_an_older_version_say_less(self):
        old = {k: v for k, v in self.loader(self.PLAN).items() if k not in ("audio", "opengl", "portatile", "senza_intel")}
        self.assertFalse(hana.loader_for_other_pc(self.PLAN, old))
        self.assertTrue(hana.loader_for_other_pc(self.PCS["NUC8 3EA9"], old))

    def test_no_loader_suits_a_pc_the_drivers_would_break(self):
        self.assertTrue(hana.loader_for_other_pc({"clash": True, "without_intel": True}, self.loader(self.PLAN)))
        self.assertFalse(hana.loader_for_other_pc({"clash": True, "without_intel": True}, {}))

    def test_a_stick_used_on_an_intel_pc_with_metal(self):
        on = {"modello": "cfl", "rete": "anawifi", "audio": "ioaudiohda", "metal": "1", "opengl": "0"}
        self.assertTrue(hana.loader_for_other_pc(self.PLAN, on))
        self.assertTrue(hana.loader_for_other_pc({}, on), "a PC with no plan at all cannot use Metal either")

    def test_this_pcs_own_loader(self):
        own = {"modello": "skl", "rete": "re", "audio": "ioaudiohda", "metal": "0", "opengl": "0", "portatile": "0"}
        self.assertFalse(hana.loader_for_other_pc(self.PLAN, own))
        self.assertFalse(hana.loader_for_other_pc(self.PLAN, dict(own, audio="")), "networking only is a choice")
        self.assertTrue(hana.loader_for_other_pc(self.PLAN, dict(own, rete="anawifi")))
        self.assertTrue(hana.loader_for_other_pc(self.PLAN, dict(own, portatile="1")))
        self.assertFalse(hana.loader_for_other_pc(self.PLAN, {}))


class FourDisks(tha.Base):
    """Quattro dischi: una vecchia EFI di OpenCore, l'avvio di Windows su un disco e i suoi dati su un altro, uno vuoto."""

    ESP = {"/dev/sdb1": ("EFI/OC/OpenCore.efi", "EFI/BOOT/BOOTx64.efi"),
           "/dev/sdc1": ("efi/microsoft/boot/bootmgfw.efi", "efi/ubuntu/shimx64.efi")}

    def setUp(self):
        super().setUp()

        def part(name, size, fs, label=""):
            return {"name": name, "path": f"/dev/{name}", "size": size, "type": "part", "fstype": fs, "label": label}

        def disk(name, size, *parts):
            return {"name": name, "path": f"/dev/{name}", "size": size, "type": "disk", "tran": "sata",
                    "model": f"Disco {name}", "children": list(parts)}
        self.disks = {"blockdevices": [
            disk("sdb", 250 * GB, part("sdb1", GB // 5, "vfat", "EFI"), part("sdb2", 240 * GB, "apfs")),
            disk("sdc", 500 * GB, part("sdc1", GB // 10, "vfat")),           # solo la partizione di avvio di Windows
            disk("sdd", 1000 * GB, part("sdd1", 1000 * GB, "ntfs", "Dati")),
            disk("sde", 1000 * GB),
            disk("sdf", 1000 * GB, part("sdf1", 1000 * GB, "BitLocker"))]}

    def _run(self, cmd, timeout=15, input_text=None):
        if cmd[0] == "lsblk":
            self.calls.append(cmd)
            return 0, json.dumps(self.disks)
        if cmd[0] == "mount" and cmd[-2] in self.failing:
            self.calls.append(cmd)
            return 32, "bad superblock"
        if cmd[0] == "mount":
            for f in self.ESP.get(cmd[-2], ()):
                (Path(cmd[-1]) / f).parent.mkdir(parents=True, exist_ok=True)
                (Path(cmd[-1]) / f).write_text("")
        return super()._run(cmd, timeout, input_text)

    def targets(self):
        return {d["name"]: d for d in hana.install_targets()}

    def test_what_starts_from_each_disk(self):
        by = self.targets()
        self.assertEqual(by["sdb"]["boots"], ["OpenCore", "macOS"])
        self.assertEqual(by["sdc"]["boots"], ["Windows", "Linux (ubuntu)"])
        self.assertTrue(by["sdc"]["windows"], "Windows' boot partition counts even without an NTFS partition next to it")
        self.assertEqual((by["sdd"]["boots"], by["sdd"]["windows"]), ([], True))
        self.assertEqual((by["sde"]["boots"], by["sde"]["windows"], by["sde"]["contents"]), ([], False, []))
        self.assertIn("(OpenCore)", by["sdb"]["contents"][0])
        self.assertTrue(by["sdf"]["windows"], "a data disk locked by BitLocker is Windows' too")
        self.assertIn("BitLocker", by["sdf"]["contents"][0])

    def test_looking_never_writes(self):
        self.targets()
        mounts = [c for c in self.calls if c[0] == "mount"]
        self.assertEqual([c[-2] for c in mounts], ["/dev/sdb1", "/dev/sdc1"])
        self.assertTrue(all(c[c.index("-o") + 1] == "ro" for c in mounts))
        self.assertEqual(self.mounted, set(), "nothing stays mounted: the disk can still be chosen")
        self.assertEqual({c[0] for c in self.calls}, {"lsblk", "mount", "umount"})

    def test_an_unreadable_boot_partition_is_said(self):
        self.failing.add("/dev/sdb1")
        self.assertTrue(self.targets()["sdb"]["unknown"])

    def test_other_opencore_loaders_are_named_after_installing(self):
        self.assertEqual(hana.opencore_disks(), ["/dev/sdb (Disco sdb)"])


class ChosenDisk(unittest.TestCase):
    """«scrivi» ricontrolla modello e misura subito prima di scrivere: sdb può essere diventato un altro disco."""

    def check(self, size: str, model: str, raw: bytes = b"Disco  Finto 1TB \n") -> subprocess.CompletedProcess:
        text = (LIB / "anathema/costruisci-in-alpine.sh").read_text(encoding="utf-8")
        body = re.search(r"^\tdisco_giusto\(\) \{.*?^\t\}", text, re.S | re.M).group(0)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "model").write_bytes(raw)
            script = ("set -e\nblockdev() { echo 1000; }\nDEV=/dev/sdz\n"
                      + body.replace('"/sys/block/${DEV##*/}/device/model"', "model") + "\ndisco_giusto\n")
            (Path(tmp) / "prova.sh").write_bytes(script.encode())
            return subprocess.run(["bash", "prova.sh"], cwd=tmp, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", env=dict(os.environ, HML_DISCO_MISURA=size, HML_DISCO_MODELLO=model))

    def test_same_disk(self):
        out = self.check("1000", "Disco Finto 1TB")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)

    def test_another_disk_is_not_written(self):
        for size, model in (("2000", "Disco Finto 1TB"), ("1000", "Un altro"), ("1000", "")):
            out = self.check(size, model)
            self.assertNotEqual(out.returncode, 0, (size, model))
            self.assertIn("Non è stato scritto niente", out.stdout)

    def test_the_check_comes_right_before_writing(self):
        text = (LIB / "anathema/costruisci-in-alpine.sh").read_text(encoding="utf-8")
        self.assertLess(text.index("passo usb-controllo disco_giusto || exit 2"), text.index("passo usb-disco qemu-img"))
        between = text[text.index("passo usb-controllo disco_giusto"):text.index("passo usb-disco qemu-img")]
        self.assertNotIn("passo ", between[10:], "nothing slow in between")

    def test_the_guide_passes_model_and_size(self):
        self.assertEqual(self.identity(b"Disco  Finto 1TB \n"),
                         {"HML_DISCO_MISURA": "1000", "HML_DISCO_MODELLO": "Disco Finto 1TB"})
        self.assertEqual(self.identity(None)["HML_DISCO_MODELLO"], "", "no model file (eMMC, loop)")

    def identity(self, raw: bytes | None) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            saved, hana.hs.SYS = hana.hs.SYS, Path(tmp)
            self.addCleanup(setattr, hana.hs, "SYS", saved)
            if raw is not None:
                (Path(tmp) / "block/sdz/device").mkdir(parents=True)
                (Path(tmp) / "block/sdz/device/model").write_bytes(raw)
            return hana.disk_identity({"name": "sdz", "size": 1000})

    @unittest.skipIf(os.name == "nt", "the environment holds bytes only on Linux")
    def test_a_model_that_is_not_ascii_is_still_the_same_disk(self):
        """Some cheap SSDs and USB bridges report broken bytes: the same disk must not be refused."""
        for raw in (b"SSD \xff\xfe 1TB\n", "Unità  è \n".encode(), "SSD è".encode("latin-1"), b" \t A\x0bB\r \n", b"X\0Y \n", b""):
            model = self.identity(raw)["HML_DISCO_MODELLO"]
            out = self.check("1000", model, raw)
            self.assertEqual(out.returncode, 0, (raw, model, out.stdout))
            self.assertNotEqual(self.check("1000", model + "x", raw).returncode, 0, raw)


if __name__ == "__main__":
    unittest.main()
