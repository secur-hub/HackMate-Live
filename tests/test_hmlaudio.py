"""hmlaudio: IOAudioHDA al posto di AppleALC sulla chiavetta di HackMate.

Nessuna rete e nessun disco veri: il download e il montaggio sono finti, la
chiavetta è una cartella. Se c'è un checkout vero di HackMate, la modifica
viene provata anche sulla configurazione che genera davvero.
"""

import hashlib
import io
import os
import plistlib
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))
sys.path.insert(0, str(Path(__file__).resolve().parent))
_TMP = tempfile.mkdtemp(prefix="hml-audio-")
os.environ.setdefault("HML_RUN", _TMP)

import hmlaudio  # noqa: E402
import hmlsys as hs  # noqa: E402
from hwprobe_fixtures import real_hackmate_src  # noqa: E402

BOOT = "7C436110-AB2A-4BBB-A880-FE41995C9F82"
MACHO = (0xFEEDFACF).to_bytes(4, "little") + (0x01000007).to_bytes(4, "little") + bytes(4) + (0xB).to_bytes(4, "little")


def entry(name, enabled=True):
    return {"Arch": "x86_64", "BundlePath": f"{name}.kext", "Comment": "", "Enabled": enabled,
            "ExecutablePath": f"Contents/MacOS/{name}", "MaxKernel": "", "MinKernel": "",
            "PlistPath": "Contents/Info.plist"}


def config():
    return {
        "DeviceProperties": {"Add": {"PciRoot(0x0)/Pci(0x1f,0x3)": {"layout-id": (11).to_bytes(4, "little")},
                                     "PciRoot(0x0)/Pci(0x2,0x0)": {"AAPL,ig-platform-id": b"\x00\x00\x9b\x3e"}}},
        "Kernel": {"Add": [entry("Lilu"), entry("AppleALC"), entry("WhateverGreen"), entry("SimpleHDA"),
                           entry("VoodooHDA", enabled=False)]},
        "NVRAM": {"Add": {BOOT: {"boot-args": "-v keepsyms=1 alcid=11 agdpmod=vit9696"}}},
    }


def kext_zip(bundle="com.chris1111.IOAudioHDA", binary=MACHO, extra=()):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        root = "IOAudioHDA-1.0.3/IOAudioHDA.kext/Contents/"
        zf.writestr("IOAudioHDA-1.0.3/README.md", "readme")
        zf.writestr(root + "Info.plist", plistlib.dumps({"CFBundleIdentifier": bundle,
                                                         "CFBundleExecutable": "IOAudioHDA"}))
        zf.writestr(root + "MacOS/IOAudioHDA", binary + bytes(64))
        for name, data in extra:
            zf.writestr(name, data)
    return buf.getvalue()


class PatchConfig(unittest.TestCase):
    def test_what_changes(self):
        cfg = config()
        changes = hmlaudio.patch_config(cfg)
        add = {e["BundlePath"]: e for e in cfg["Kernel"]["Add"]}
        self.assertFalse(add["AppleALC.kext"]["Enabled"])
        self.assertFalse(add["SimpleHDA.kext"]["Enabled"])
        self.assertFalse(add["VoodooHDA.kext"]["Enabled"])
        self.assertTrue(add["Lilu.kext"]["Enabled"])                       # the rest is untouched
        self.assertTrue(add["WhateverGreen.kext"]["Enabled"])
        ours = add["IOAudioHDA.kext"]
        self.assertTrue(ours["Enabled"])
        self.assertEqual(ours["ExecutablePath"], "Contents/MacOS/IOAudioHDA")
        self.assertEqual(set(ours), set(add["Lilu.kext"]), "same keys as HackMate's entries")
        self.assertEqual(len(cfg["Kernel"]["Add"]), 6, "nothing deleted")
        audio = cfg["DeviceProperties"]["Add"]["PciRoot(0x0)/Pci(0x1f,0x3)"]
        self.assertNotIn("layout-id", audio)
        self.assertEqual(audio["#layout-id"], (11).to_bytes(4, "little"))
        self.assertIn("AAPL,ig-platform-id", cfg["DeviceProperties"]["Add"]["PciRoot(0x0)/Pci(0x2,0x0)"])
        self.assertEqual(cfg["NVRAM"]["Add"][BOOT]["boot-args"], "-v keepsyms=1 agdpmod=vit9696")
        self.assertTrue(hmlaudio.is_patched(cfg))
        self.assertEqual(len(changes), 5)              # ALC, SimpleHDA, ours, layout, alcid
        self.assertEqual(hmlaudio.patch_config(cfg), [], "a second run changes nothing")

    def test_round_trip_keeps_everything_else(self):
        cfg = config()
        hmlaudio.patch_config(cfg)
        again = plistlib.loads(hmlaudio.dumps(cfg))
        self.assertEqual(again, cfg)

    def test_detection(self):
        cfg = config()
        self.assertTrue(hmlaudio.uses_applealc(cfg))
        self.assertFalse(hmlaudio.is_patched(cfg))
        hmlaudio.patch_config(cfg)
        self.assertFalse(hmlaudio.uses_applealc(cfg))
        cfg["Kernel"]["Add"][1]["Enabled"] = True                          # AppleALC back on: not patched
        self.assertFalse(hmlaudio.is_patched(cfg))

    def test_odd_configs(self):
        for cfg in ({}, {"Kernel": {"Add": "x"}}, {"Kernel": {"Add": [1, None]}, "NVRAM": {"Add": {BOOT: {}}}},
                    {"DeviceProperties": {"Add": {"x": "y"}}, "Kernel": {}}):
            hmlaudio.patch_config(cfg)
            self.assertTrue(any(isinstance(e, dict) and e.get("BundlePath") == "IOAudioHDA.kext"
                                for e in cfg["Kernel"]["Add"]))

    def test_on_the_configuration_hackmate_generates(self):
        src = real_hackmate_src()
        if not src:
            self.skipTest("real HackMate checkout not available (set HACKMATE_SRC)")
        sys.path.insert(0, src)
        try:
            import config_gen
            import hardware
            import smbios
        finally:
            sys.path.remove(src)
        p = hardware.profile_from_dict({"cpu_vendor": "intel", "cpu_generation": 8, "cpu_name": "Intel Core i5-8350U",
                                        "audio_codec": "ALC257", "platform": "laptop", "gpu_vendor": "intel"})
        cfg = config_gen.generate(p, smbios.generate(p), macos_major=26)
        self.assertTrue(hmlaudio.uses_applealc(cfg))
        before = {e["BundlePath"]: e["Enabled"] for e in cfg["Kernel"]["Add"]}
        hmlaudio.patch_config(cfg)
        cfg = plistlib.loads(hmlaudio.dumps(cfg))
        self.assertTrue(hmlaudio.is_patched(cfg))
        after = {e["BundlePath"]: e["Enabled"] for e in cfg["Kernel"]["Add"]}
        self.assertEqual({k: v for k, v in after.items() if k not in ("AppleALC.kext", "IOAudioHDA.kext")},
                         {k: v for k, v in before.items() if k != "AppleALC.kext"})
        keys = {frozenset(e) for e in cfg["Kernel"]["Add"]}
        self.assertEqual(len(keys), 1, "every Kernel/Add entry has the same keys")
        self.assertNotIn("alcid=", cfg["NVRAM"]["Add"][BOOT]["boot-args"])
        self.assertFalse(any("layout-id" in d for d in cfg["DeviceProperties"]["Add"].values()))


class Download(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-audio-dl-"))
        self._saved = (hs.run, hs.RUN, hmlaudio.SHA256)
        hs.RUN = self.tmp
        self.calls = []

    def tearDown(self):
        hs.run, hs.RUN, hmlaudio.SHA256 = self._saved

    def _serve(self, data, rc=0):
        def fake(cmd, timeout=15, input_text=None):
            self.calls.append(cmd)
            if cmd[0] == "curl" and rc == 0:
                Path(cmd[cmd.index("-o") + 1]).write_bytes(data)
            return rc, ""
        hs.run = fake

    def test_download_checked_and_reused(self):
        data = kext_zip()
        hmlaudio.SHA256 = hashlib.sha256(data).hexdigest()
        self._serve(data)
        kext, why = hmlaudio.fetch()
        self.assertEqual(why, "")
        self.assertEqual(kext.name, "IOAudioHDA.kext")
        self.assertEqual(hmlaudio.check_kext(kext), "")
        self.assertIn(hmlaudio.URL, self.calls[0])
        self.assertFalse((kext.parent / "README.md").exists(), "only the kext is extracted")
        self.calls.clear()
        self.assertIsNotNone(hmlaudio.fetch()[0])
        self.assertEqual(self.calls, [], "an intact earlier download is reused")

    def test_wrong_checksum_or_no_network(self):
        hmlaudio.SHA256 = "0" * 64
        self._serve(kext_zip())
        kext, why = hmlaudio.fetch()
        self.assertIsNone(kext)
        self.assertIn("non corrisponde", why)
        self.assertFalse(any(p.name.endswith(".zip") for p in (self.tmp / "ioaudiohda").iterdir()))
        self._serve(b"", rc=6)
        self.assertIn("Internet", hmlaudio.fetch()[1])

    def test_wrong_kext(self):
        for data in (kext_zip(bundle="com.example.Other"), kext_zip(binary=b"\x7fELF" + bytes(12)),
                     kext_zip(binary=(0xFEEDFACF).to_bytes(4, "little") + (0x0100000C).to_bytes(4, "little")
                              + bytes(4) + (0xB).to_bytes(4, "little"))):           # arm64
            hmlaudio.SHA256 = hashlib.sha256(data).hexdigest()
            self._serve(data)
            shutil.rmtree(self.tmp / "ioaudiohda", ignore_errors=True)
            self.assertIsNone(hmlaudio.fetch()[0])

    def test_unsafe_archives(self):
        out = self.tmp / "x"
        for name in ("../IOAudioHDA.kext/evil", "/IOAudioHDA.kext/evil", "a\\IOAudioHDA.kext\\evil"):
            z = self.tmp / "z.zip"
            z.write_bytes(kext_zip(extra=[(name, "x")]))
            with self.assertRaises(ValueError):
                hmlaudio.extract(z, out)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            info = zipfile.ZipInfo("IOAudioHDA.kext/Contents/link")
            info.external_attr = (0o120777 << 16)
            zf.writestr(info, "/etc/passwd")
        z.write_bytes(buf.getvalue())
        with self.assertRaises(ValueError):
            hmlaudio.extract(z, out)
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("README.md", "no kext here")
        with self.assertRaises(ValueError):
            hmlaudio.extract(z, out)


class Stick(unittest.TestCase):
    """La chiavetta è una cartella: il montaggio è finto."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-audio-stick-"))
        self._saved = (hs.run, hs.RUN)
        hs.RUN = self.tmp
        self.calls = []
        hs.run = lambda cmd, timeout=15, input_text=None: (self.calls.append(cmd), (0, ""))[1]
        self.oc = self.tmp / "mnt-audio/EFI/OC"
        (self.oc / "Kexts/AppleALC.kext/Contents").mkdir(parents=True)
        (self.oc / "Kexts/AppleALC.kext/Contents/Info.plist").write_bytes(b"<plist/>")
        self.original = hmlaudio.dumps(config())
        (self.oc / "config.plist").write_bytes(self.original)
        self.kext = self.tmp / "src/IOAudioHDA.kext"
        (self.kext / "Contents/MacOS").mkdir(parents=True)
        (self.kext / "Contents/Info.plist").write_bytes(plistlib.dumps(
            {"CFBundleIdentifier": hmlaudio.BUNDLE_ID, "CFBundleExecutable": "IOAudioHDA"}))
        (self.kext / "Contents/MacOS/IOAudioHDA").write_bytes(MACHO + bytes(32))

    def tearDown(self):
        hs.run, hs.RUN = self._saved

    def test_apply_and_revert(self):
        self.assertEqual(hmlaudio.state_from(self.oc), {"readable": True, "applealc": True, "applied": False,
                                                        "backup": False})
        ok, msg = hmlaudio.apply("/dev/sdb1", self.kext)
        self.assertTrue(ok, msg)
        self.assertEqual((self.oc / hmlaudio.BACKUP).read_bytes(), self.original)
        self.assertTrue(hmlaudio.is_patched(plistlib.loads((self.oc / "config.plist").read_bytes())))
        self.assertEqual(hmlaudio.check_kext(self.oc / "Kexts/IOAudioHDA.kext"), "")
        self.assertTrue((self.oc / "Kexts/AppleALC.kext").is_dir(), "AppleALC is switched off, not deleted")
        self.assertEqual(hmlaudio.state_from(self.oc), {"readable": True, "applealc": False, "applied": True,
                                                        "backup": True})
        self.assertEqual(self.calls[0][:5], ["mount", "-t", "vfat", "-o", "rw,utf8"])
        self.assertEqual(self.calls[-1][0], "umount")
        # a second run keeps the very first copy of HackMate's configuration
        self.assertTrue(hmlaudio.apply("/dev/sdb1", self.kext)[0])
        self.assertEqual((self.oc / hmlaudio.BACKUP).read_bytes(), self.original)
        ok, msg = hmlaudio.revert("/dev/sdb1")
        self.assertTrue(ok, msg)
        self.assertEqual((self.oc / "config.plist").read_bytes(), self.original)
        self.assertFalse((self.oc / hmlaudio.BACKUP).exists())
        self.assertFalse((self.oc / "Kexts/IOAudioHDA.kext").exists())
        self.assertFalse(hmlaudio.revert("/dev/sdb1")[0], "nothing to restore")

    def test_unexpected_config_is_left_alone(self):
        for content in (b"not a plist", plistlib.dumps({"Kernel": {}}), plistlib.dumps([1, 2])):
            (self.oc / "config.plist").write_bytes(content)
            ok, _msg = hmlaudio.apply("/dev/sdb1", self.kext)
            self.assertFalse(ok)
            self.assertEqual((self.oc / "config.plist").read_bytes(), content)
            self.assertFalse((self.oc / hmlaudio.BACKUP).exists())

    def test_mount_failure_and_bad_target(self):
        hs.run = lambda cmd, timeout=15, input_text=None: (32, "busy") if cmd[0] == "mount" else (0, "")
        self.assertFalse(hmlaudio.apply("/dev/sdb1", self.kext)[0])
        self.assertFalse(hmlaudio.apply("sdb1", self.kext)[0])
        self.assertEqual((self.oc / "config.plist").read_bytes(), self.original)


class Offer(unittest.TestCase):
    AUDIO = {"reasons": [{"id": "macos-audio", "max": "15"}]}

    def stick(self, **state):
        base = {"readable": True, "applealc": True, "applied": False, "backup": False}
        return {"audio": dict(base, **state)}

    def test_when(self):
        self.assertEqual(hmlaudio.offer(self.stick(), "macOS Tahoe (26)", self.AUDIO), "offer")
        self.assertEqual(hmlaudio.offer(self.stick(applealc=False), "macOS Tahoe (26)", self.AUDIO), "offer")
        self.assertEqual(hmlaudio.offer(self.stick(), "macOS Sequoia (15)", self.AUDIO), "none")
        self.assertEqual(hmlaudio.offer(self.stick(), "", self.AUDIO), "none")
        self.assertEqual(hmlaudio.offer(self.stick(), "macOS Tahoe (26)", {"reasons": []}), "none")   # no codec
        self.assertEqual(hmlaudio.offer(self.stick(readable=False), "macOS Tahoe (26)", self.AUDIO), "none")
        self.assertEqual(hmlaudio.offer({}, "macOS Tahoe (26)", self.AUDIO), "none")
        self.assertEqual(hmlaudio.offer(self.stick(applied=True, backup=True), "macOS Sequoia (15)", {}),
                         "applied")

    def test_pinned_release(self):
        self.assertRegex(hmlaudio.SHA256, r"^[0-9a-f]{64}$")
        self.assertTrue(hmlaudio.URL.startswith("https://github.com/chris1111/IOAudioHDA/releases/download/v"))
        self.assertIn(hmlaudio.VERSION, hmlaudio.URL)


if __name__ == "__main__":
    unittest.main()
