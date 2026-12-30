"""Test del modo «solo EFI» (hmlsoloefi e la sua schermata nella guida).

Nessun disco vero: i comandi di sistema (lsblk, blkid, mount...) sono finti e le «partizioni» sono
cartelle temporanee. HackMate è sostituito da un bridge.py finto che parla lo stesso protocollo.

Esecuzione: python3 -m pytest tests/test_hmlsoloefi.py
"""

import asyncio
import hashlib
import json
import os
import plistlib
import shutil
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

LIB = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))

try:
    import textual  # noqa: F401
    HAVE_TEXTUAL = True
except ImportError:
    HAVE_TEXTUAL = False

DAY = "20261227"
ESP = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
LSBLK = {"blockdevices": [
    {"name": "sda", "size": 15_500_000_000, "type": "disk", "tran": "usb", "vendor": "Kingston", "model": "DT",
     "children": [{"name": "sda1", "size": 4 * 10**8, "type": "part", "label": "HACKMATE_LIVE", "fstype": "vfat",
                   "parttype": ESP}]},
    {"name": "sdb", "size": 31_000_000_000, "type": "disk", "tran": "usb", "vendor": "SanDisk", "model": "Ultra",
     "children": [{"name": "sdb1", "size": 200 * 10**6, "type": "part", "label": "EFI", "fstype": "vfat",
                   "parttype": ESP},
                  {"name": "sdb2", "size": 30 * 10**9, "type": "part", "label": "FOTO", "fstype": "exfat",
                   "parttype": "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7"}]},
    {"name": "sdc", "size": 64_000_000_000, "type": "disk", "tran": "usb", "vendor": "", "model": "Toshiba",
     "children": [{"name": "sdc1", "size": 64 * 10**9, "type": "part", "label": "DATI", "fstype": "ntfs",
                   "parttype": "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7"}]},
    {"name": "nvme0n1", "size": 512_000_000_000, "type": "disk", "tran": "nvme", "vendor": None,
     "model": "Samsung SSD 970",
     "children": [{"name": "nvme0n1p1", "size": 209_715_200, "type": "part", "label": "EFI", "fstype": "vfat",
                   "parttype": ESP},
                  {"name": "nvme0n1p2", "size": 500 * 10**9, "type": "part", "label": None, "fstype": "apfs",
                   "parttype": "7c3457ef-0000-11aa-aa11-00306543ecac"}]},
    {"name": "loop0", "size": 10**8, "type": "loop", "tran": None, "fstype": "squashfs"},
]}


def make_efi(root: Path, kexts=("Lilu", "VirtualSMC", "WhateverGreen"), model="MacBookPro15,2",
             serial="C02NUOVO0001", tag="nuova") -> Path:
    """Una cartella EFI di OpenCore finta ma con la forma giusta."""
    efi = root / "EFI"
    (efi / "BOOT").mkdir(parents=True, exist_ok=True)
    (efi / "OC" / "Drivers").mkdir(parents=True, exist_ok=True)
    (efi / "OC" / "ACPI").mkdir(parents=True, exist_ok=True)
    (efi / "BOOT" / "BOOTx64.efi").write_bytes(b"MZ" + tag.encode() * 100)
    (efi / "OC" / "OpenCore.efi").write_bytes(b"MZ" + tag.encode() * 200)
    (efi / "OC" / "Drivers" / "OpenRuntime.efi").write_bytes(b"MZ" + b"r" * 100)
    (efi / "OC" / "ACPI" / "SSDT-PLUG.aml").write_bytes(b"SSDT" + b"p" * 60)
    for k in kexts:
        info = efi / "OC" / "Kexts" / f"{k}.kext" / "Contents"
        info.mkdir(parents=True, exist_ok=True)
        (info / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": f"x.{k}"}))
    cfg = {"Kernel": {"Add": [{"BundlePath": f"{k}.kext", "Enabled": True} for k in kexts]},
           "PlatformInfo": {"Generic": {"SystemProductName": model, "SystemSerialNumber": serial,
                                        "MLB": serial + "MLB00", "SystemUUID": f"UUID-{tag}",
                                        "ROM": tag.encode()[:6].ljust(6, b"0")}}}
    (efi / "OC" / "config.plist").write_bytes(plistlib.dumps(cfg))
    return efi


def digest(root: Path) -> dict:
    """Impronta di ogni file e cartella (contenuto e data), per dire «non è cambiato niente»."""
    out = {}
    for p in sorted(root.rglob("*")):
        st = p.stat()
        rel = p.relative_to(root).as_posix()
        out[rel] = (hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "dir", st.st_mtime_ns)
    return out


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-soloefi-"))
        os.environ["HML_RUN"] = str(self.tmp / "run")
        os.environ["HML_GUIDE_LOG"] = str(self.tmp / "guide.log")
        os.environ["HML_HACKMATE_HOME"] = str(self.tmp / "hackmate-home")
        os.environ["HML_HACKMATE_DIR"] = str(self.tmp / "hackmate")
        for mod in ("guide", "hmlsoloefi", "hmlassist", "hmlanathema", "hmlaudio", "hmlcorrezioni", "hmlsys",
                    "hmli18n"):
            sys.modules.pop(mod, None)
        import hmlsoloefi as hse
        import hmlsys as hs
        self.hs, self.hse = hs, hse
        hs.RUN.mkdir(parents=True, exist_ok=True)
        (hs.RUN / "lang").write_text("it\n")
        (hs.RUN / "bootdisk").write_text("sda")
        self.cmds = []
        self.fstype = {"/dev/sdb1": "vfat", "/dev/sdb2": "exfat", "/dev/sdc1": "ntfs", "/dev/nvme0n1p1": "vfat"}
        hs.run = self.fake_run

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fake_run(self, cmd, timeout=15, input_text=None):
        self.cmds.append(list(cmd))
        if cmd[0] == "lsblk":
            return 0, json.dumps(LSBLK)
        if cmd[0] == "blkid":
            return (0, self.fstype[cmd[-1]] + "\n") if cmd[-1] in self.fstype else (2, "")
        return 0, ""

    def staging(self, **kw) -> Path:
        return make_efi(self.tmp / "staging", **kw)

    def mount_cmds(self):
        return [c for c in self.cmds if c[0] == "mount"]


# --------------------------------------------------------------------------
# Scelta della destinazione
# --------------------------------------------------------------------------

class Destinations(Base):
    def test_partitions_skip_boot_disk_and_other_filesystems(self):
        parts = {p["part"]: p for p in self.hse.partitions()}
        self.assertEqual(set(parts), {"/dev/sdb1", "/dev/sdb2", "/dev/nvme0n1p1"})
        self.assertTrue(parts["/dev/sdb1"]["usb"] and parts["/dev/sdb1"]["esp"])
        self.assertFalse(parts["/dev/nvme0n1p1"]["usb"])
        self.assertEqual(parts["/dev/sdb1"]["model"], "SanDisk Ultra")

    def test_write_targets_are_usb_only(self):
        self.assertEqual([p["part"] for p in self.hse.write_targets("efi")], ["/dev/sdb1"])
        self.assertEqual([p["part"] for p in self.hse.write_targets("folder")], ["/dev/sdb1", "/dev/sdb2"])

    def test_check_targets_include_internal_esp_first(self):
        self.assertEqual([p["part"] for p in self.hse.check_targets()], ["/dev/nvme0n1p1", "/dev/sdb1"])

    def test_describe(self):
        parts = {p["part"]: p for p in self.hse.partitions()}
        self.assertEqual(self.hse.describe(parts["/dev/sdb1"]),
                         "Chiavetta SanDisk Ultra 31 GB, partizione EFI di sistema FAT32 da 200 MB (/dev/sdb1)")
        self.assertIn("Disco interno Samsung SSD 970", self.hse.describe(parts["/dev/nvme0n1p1"]))
        self.assertIn("«FOTO» exFAT", self.hse.describe(parts["/dev/sdb2"]))

    def test_lsblk_failure_gives_nothing(self):
        self.hs.run = lambda cmd, timeout=15, input_text=None: (1, "")
        self.assertEqual(self.hse.partitions(), [])


# --------------------------------------------------------------------------
# Scrittura, con la copia di sicurezza della EFI esistente
# --------------------------------------------------------------------------

class Install(Base):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "chiavetta"
        self.root.mkdir()
        (self.root / "foto.jpg").write_bytes(b"jpg" * 50)

    def test_new_efi_on_empty_stick(self):
        new = self.staging()
        res = self.hse.install(new, self.root, "efi", DAY)
        self.assertTrue(res["ok"], res)
        self.assertEqual((res["dest"], res["backup"]), ("EFI", ""))
        self.assertEqual(self.hse.manifest(self.root / "EFI"), self.hse.manifest(new))
        self.assertEqual((self.root / "foto.jpg").read_bytes(), b"jpg" * 50)
        self.assertTrue((self.root / self.hse.NOTE_NAME).is_file())
        self.assertFalse((self.root / self.hse.TMP_NAME).exists())

    def test_existing_efi_is_moved_aside_untouched(self):
        make_efi(self.root, kexts=("Lilu", "VoodooPS2Controller"), tag="vecchia")
        before = digest(self.root / "EFI")
        res = self.hse.install(self.staging(), self.root, "efi", DAY)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["backup"], "EFI.prima-di-HackMate-20261227")
        self.assertEqual(digest(self.root / res["backup"]), before)
        self.assertIn("WhateverGreen.kext", os.listdir(self.root / "EFI/OC/Kexts"))
        self.assertNotIn("VoodooPS2Controller.kext", os.listdir(self.root / "EFI/OC/Kexts"))   # niente miscugli
        note = (self.root / self.hse.NOTE_NAME).read_text(encoding="utf-8")
        self.assertIn("EFI.prima-di-HackMate-20261227", note)

    def test_second_run_same_day_keeps_both_backups(self):
        make_efi(self.root, tag="vecchia")
        self.hse.install(self.staging(), self.root, "efi", DAY)
        res = self.hse.install(self.staging(tag="terza"), self.root, "efi", DAY)
        self.assertEqual(res["backup"], "EFI.prima-di-HackMate-20261227-2")
        self.assertEqual((self.root / "EFI.prima-di-HackMate-20261227/BOOT/BOOTx64.efi").read_bytes()[:9],
                         b"MZvecchia")
        self.assertEqual((self.root / "EFI/BOOT/BOOTx64.efi").read_bytes()[:7], b"MZterza")

    def test_lowercase_efi_folder_is_found(self):
        (self.root / "efi" / "Microsoft").mkdir(parents=True)
        res = self.hse.install(self.staging(), self.root, "efi", DAY)
        self.assertTrue(res["ok"])
        self.assertTrue((self.root / "EFI.prima-di-HackMate-20261227" / "Microsoft").is_dir())

    def test_folder_mode_leaves_existing_efi_alone(self):
        make_efi(self.root, tag="vecchia")
        before = digest(self.root / "EFI")
        res = self.hse.install(self.staging(), self.root, "folder", DAY)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["dest"], "HackMate-EFI-20261227/EFI")
        self.assertEqual(digest(self.root / "EFI"), before)
        self.assertTrue((self.root / "HackMate-EFI-20261227/EFI/OC/config.plist").is_file())
        res2 = self.hse.install(self.staging(), self.root, "folder", DAY)
        self.assertEqual(res2["dest"], "HackMate-EFI-20261227-2/EFI")

    def test_incomplete_efi_is_not_written(self):
        new = self.staging()
        (new / "OC" / "OpenCore.efi").unlink()
        before = digest(self.root)
        res = self.hse.install(new, self.root, "efi", DAY)
        self.assertFalse(res["ok"])
        self.assertIn("OC/OpenCore.efi", res["error"])
        self.assertEqual(digest(self.root), before)

    def test_not_enough_space(self):
        make_efi(self.root, tag="vecchia")
        before = digest(self.root)
        with mock.patch.object(self.hse, "free_bytes", return_value=(100_000, 4096)):
            res = self.hse.install(self.staging(), self.root, "efi", DAY)
        self.assertFalse(res["ok"])
        self.assertIn("Spazio insufficiente", res["error"])
        self.assertIn("Non ho scritto nulla", res["error"])
        self.assertEqual(digest(self.root), before)

    def test_unknown_free_space_does_not_block(self):
        with mock.patch.object(self.hse, "free_bytes", return_value=(None, 4096)):
            self.assertTrue(self.hse.install(self.staging(), self.root, "efi", DAY)["ok"])

    def test_copy_failure_leaves_old_efi(self):
        make_efi(self.root, tag="vecchia")
        before = digest(self.root)
        real = self.hse.copy_tree

        def broken(src, dst):
            real(src, dst)
            next(Path(dst).rglob("*.efi")).write_bytes(b"troncato")      # una copia riuscita male

        with mock.patch.object(self.hse, "copy_tree", broken):
            res = self.hse.install(self.staging(), self.root, "efi", DAY)
        self.assertFalse(res["ok"])
        self.assertIn("non è stata toccata", res["error"])
        self.assertEqual(digest(self.root), before)

    def test_copy_does_not_touch_permissions(self):
        """Su FAT32 cambiare permessi e date fallisce: la copia non deve provarci."""
        def no(*a, **kw):
            raise OSError(38, "Function not implemented")
        with mock.patch.object(os, "chmod", no), mock.patch.object(os, "utime", no):
            res = self.hse.install(self.staging(), self.root, "efi", DAY)
        self.assertTrue(res["ok"], res)

    def test_final_rename_failure_puts_old_efi_back(self):
        make_efi(self.root, tag="vecchia")
        real = Path.rename

        def rename(self_, target):
            if self_.name == "EFI.nuova-HackMate":
                raise OSError("finto")
            return real(self_, target)

        with mock.patch.object(Path, "rename", rename):
            res = self.hse.install(self.staging(), self.root, "efi", DAY)
        self.assertFalse(res["ok"])
        self.assertEqual((self.root / "EFI/BOOT/BOOTx64.efi").read_bytes()[:9], b"MZvecchia")
        self.assertFalse((self.root / "EFI.nuova-HackMate").exists())
        self.assertFalse(any(n.startswith("EFI.prima") for n in os.listdir(self.root)))


class Identity(Base):
    def test_same_model_keeps_serial(self):
        old = make_efi(self.tmp / "vecchia", serial="C02VECCHIO01", tag="vecchia")
        new = self.staging(serial="C02NUOVO0001")
        res = self.hse.keep_identity(new / "OC/config.plist", self.hse.read_identity(old / "OC/config.plist"))
        self.assertEqual(res["state"], "kept")
        gen = plistlib.loads((new / "OC/config.plist").read_bytes())["PlatformInfo"]["Generic"]
        self.assertEqual((gen["SystemSerialNumber"], gen["MLB"], gen["SystemUUID"], gen["ROM"]),
                         ("C02VECCHIO01", "C02VECCHIO01MLB00", "UUID-vecchia", b"vecchi"))

    def test_other_model_keeps_new_serial(self):
        old = make_efi(self.tmp / "vecchia", model="MacBookPro16,3", serial="C02VECCHIO01")
        new = self.staging(serial="C02NUOVO0001")
        res = self.hse.keep_identity(new / "OC/config.plist", self.hse.read_identity(old / "OC/config.plist"))
        self.assertEqual((res["state"], res["old_model"], res["new_model"]),
                         ("different", "MacBookPro16,3", "MacBookPro15,2"))
        gen = plistlib.loads((new / "OC/config.plist").read_bytes())["PlatformInfo"]["Generic"]
        self.assertEqual(gen["SystemSerialNumber"], "C02NUOVO0001")

    def test_placeholder_serial_is_ignored(self):
        old = make_efi(self.tmp / "vecchia", serial="000000000000")
        self.assertEqual(self.hse.read_identity(old / "OC/config.plist"), {})


# --------------------------------------------------------------------------
# write_to: dalla EFI in memoria alla chiavetta, con i controlli dopo
# --------------------------------------------------------------------------

class WriteTo(Base):
    def setUp(self):
        super().setUp()
        self.hse.run_doctor = lambda efi, timeout=120: {"ran": True, "rc": 0, "text": "", "items": [],
                                                        "counts": {"critical": 0, "warn": 0, "info": 0, "ok": 5}}
        self.target = {"part": "/dev/sdb1", "fstype": "vfat", "usb": True}

    def test_not_fat32_is_refused_before_mounting(self):
        res = self.hse.write_to({"part": "/dev/sdc1"}, "efi", self.staging())
        self.assertFalse(res["ok"])
        self.assertIn("non è FAT32 (ntfs)", res["error"])
        self.assertEqual(self.mount_cmds(), [])

    def test_exfat_only_for_folder(self):
        res = self.hse.write_to({"part": "/dev/sdb2"}, "efi", self.staging())
        self.assertIn("non è FAT32 (exfat)", res["error"])
        res = self.hse.write_to({"part": "/dev/sdb2"}, "folder", self.staging(), day=DAY)
        self.assertTrue(res["ok"], res)
        self.assertEqual(self.mount_cmds()[-1][:4], ["mount", "-t", "exfat", "-o"])

    def test_writes_backs_up_keeps_identity_and_checks_kexts(self):
        mnt = self.hse.MNT_WRITE
        make_efi(mnt, serial="C02VECCHIO01", tag="vecchia")
        fixed = []
        res = self.hse.write_to(self.target, "efi", self.staging(), "macOS Tahoe (26)", "itlwm", day=DAY,
                                fix=lambda oc: (fixed.append(oc), {"fatte": ["menu-testo"]})[1])
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["backup"], "EFI.prima-di-HackMate-20261227")
        self.assertEqual(res["identity"]["state"], "kept")
        self.assertEqual(res["fixes"], {"fatte": ["menu-testo"]})
        self.assertEqual(fixed, [self.tmp / "staging/EFI/OC"])            # corretta in memoria, prima della copia
        self.assertEqual(res["kexts"], ["Lilu", "VirtualSMC", "WhateverGreen"])
        self.assertEqual(res["acpi"], 1)
        mount = self.mount_cmds()[0]
        self.assertEqual(mount[:4], ["mount", "-t", "vfat", "-o"])
        self.assertTrue(mount[4].startswith("rw,"))
        self.assertEqual(self.cmds[-1], ["umount", str(mnt)])
        gen = plistlib.loads((mnt / "EFI/OC/config.plist").read_bytes())["PlatformInfo"]["Generic"]
        self.assertEqual(gen["SystemSerialNumber"], "C02VECCHIO01")
        self.assertFalse(res["kext_check"].get("checked"))     # senza rilevazione dell'hardware non si afferma nulla

    def test_kext_check_uses_the_detection(self):
        self.hs.write(self.hs.HW_CACHE, json.dumps({"lang": "it", "kexts": {
            "items": [{"id": "kext-lilu", "level": "warn", "any_of": ["Lilu"], "what": "Base"},
                      {"id": "kext-eth", "level": "warn", "any_of": ["IntelMausi"], "what": "Rete Intel"}],
            "hackmate": ["Lilu", "IntelMausi"]}}))
        res = self.hse.write_to(self.target, "efi", self.staging(), day=DAY)
        kc = res["kext_check"]
        self.assertTrue(kc["checked"])
        self.assertEqual([i["id"] for i in kc["items"]], ["kext-eth"])

    def test_mount_failure(self):
        def run(cmd, timeout=15, input_text=None):
            self.cmds.append(list(cmd))
            if cmd[0] == "mount":
                return 32, "mount: busy"
            return self.fake_run(cmd, timeout)
        self.hs.run = run
        res = self.hse.write_to(self.target, "efi", self.staging())
        self.assertFalse(res["ok"])
        self.assertIn("Non riesco ad aprire /dev/sdb1", res["error"])


# --------------------------------------------------------------------------
# Controllo di una EFI esistente: mai una scrittura
# --------------------------------------------------------------------------

DOCTOR_OUT = (
    "\n\x1b[1mHackMate EFI Health Check\x1b[0m  \x1b[38;5;244m/mnt/EFI\x1b[0m\n\n"
    "  \x1b[38;5;203m✗\x1b[0m BOOTx64.efi is missing\n"
    "    \x1b[38;5;244mFirmware has nothing to load.\x1b[0m\n"
    "  \x1b[38;5;220m⚠\x1b[0m No USB map found\n"
    "    \x1b[38;5;244mWithout a map macOS sees only 15 ports\x1b[0m\n"
    "    \x1b[38;5;244mper controller.\x1b[0m\n"
    "  \x1b[38;5;74mℹ\x1b[0m Verbose boot is on\n"
    "  \x1b[38;5;48m✓\x1b[0m SIP is fully enabled\n\n"
    "  \x1b[38;5;203m1 critical\x1b[0m · 1 warning(s) · 1 note(s)\n")


class CheckExisting(Base):
    def setUp(self):
        super().setUp()
        self.doctor_calls = []

        def doctor(efi, timeout=120):
            self.doctor_calls.append(Path(efi))
            for p in Path(efi).rglob("*"):          # legge tutto, come HackMate
                if p.is_file():
                    p.read_bytes()
            return {"ran": True, "rc": 0, **self.hse.parse_doctor(DOCTOR_OUT), "text": ""}

        self.hse.run_doctor = doctor

    def test_reads_only(self):
        mnt = self.hse.MNT_READ
        make_efi(mnt, kexts=("Lilu", "AppleALC"), tag="interna")
        (mnt / "EFI" / "Microsoft").mkdir()
        before = digest(mnt)
        res = self.hse.check_existing("/dev/nvme0n1p1")
        self.assertTrue(res["ok"], res)
        self.assertEqual(digest(mnt), before)
        mounts = self.mount_cmds()
        self.assertEqual(len(mounts), 1)
        self.assertTrue(mounts[0][4].startswith("ro,"), mounts)
        # nessuna scrittura chiesta: né «rw»/«-w»/«--rw» come argomento intero né «rw» o «remount» fra le opzioni di
        # mount (il valore di -o, diviso alle virgole). Le parti dei percorsi temporanei, casuali, possono contenere «rw».
        for cmd in self.cmds:
            self.assertFalse({"rw", "-w", "--rw", "--read-write"} & set(cmd), cmd)
        for cmd in mounts:
            opts = [o for i, a in enumerate(cmd[:-1]) if a == "-o" for o in cmd[i + 1].split(",")]
            self.assertIn("ro", opts, cmd)
            self.assertFalse({"rw", "remount"} & set(opts), cmd)
        self.assertNotIn(["sync"], self.cmds)
        self.assertEqual(self.cmds[-1], ["umount", str(mnt)])
        self.assertEqual(res["kexts"], ["AppleALC", "Lilu"])
        self.assertEqual(res["model"], "MacBookPro15,2")
        self.assertEqual(res["other"], ["Microsoft"])
        self.assertEqual(res["doctor"]["counts"]["critical"], 1)
        self.assertEqual(self.doctor_calls, [mnt / "EFI"])

    def test_not_fat32(self):
        res = self.hse.check_existing("/dev/sdc1")
        self.assertFalse(res["ok"])
        self.assertIn("una partizione EFI è sempre FAT32", res["error"])
        self.assertEqual(self.mount_cmds(), [])

    def test_windows_only_esp(self):
        (self.hse.MNT_READ / "EFI" / "Microsoft" / "Boot").mkdir(parents=True)
        res = self.hse.check_existing("/dev/nvme0n1p1")
        self.assertFalse(res["ok"])
        self.assertIn("non contiene OpenCore", res["error"])
        self.assertEqual(res["other"], ["Microsoft"])
        self.assertEqual(self.cmds[-1][0], "umount")

    def test_no_efi_folder(self):
        self.hse.MNT_READ.mkdir(parents=True)
        res = self.hse.check_existing("/dev/sdb1")
        self.assertIn("non c'è una cartella EFI", res["error"])

    def test_parse_doctor(self):
        doc = self.hse.parse_doctor(DOCTOR_OUT)
        self.assertEqual(doc["counts"], {"critical": 1, "warn": 1, "info": 1, "ok": 1})
        self.assertEqual(doc["items"][1], ("warn", "No USB map found",
                                           "Without a map macOS sees only 15 ports per controller."))


@unittest.skipUnless(os.environ.get("HACKMATE_SRC"), "real HackMate checkout not available (set HACKMATE_SRC)")
class RealDoctor(Base):
    """``hackmate.py --doctor`` vero su una EFI finta: il formato che leggiamo è ancora quello."""

    def test_real_doctor(self):
        self.hse.HM = Path(os.environ["HACKMATE_SRC"]).resolve().parent
        efi = make_efi(self.tmp / "vera")
        before = digest(efi)
        doc = self.hse.run_doctor(efi)
        self.assertTrue(doc["ran"], doc)
        self.assertIn(doc["rc"], (0, 1))
        self.assertGreater(sum(doc["counts"].values()), 0)
        self.assertEqual(digest(efi), before)


# --------------------------------------------------------------------------
# Il client di bridge.py e la costruzione
# --------------------------------------------------------------------------

FAKE_BRIDGE = textwrap.dedent('''
    import json, os, sys
    from pathlib import Path
    print("rumore che non è JSON", flush=True)
    for line in sys.stdin:
        req = json.loads(line)
        rid, method, p = req["id"], req["method"], req.get("params") or {}
        def out(o): print(json.dumps(o), flush=True)
        if method == "hardware.scan":
            out({"id": rid, "result": {"cpu_name": "i5-8350U", "wifi_chipset": "intel", "cpu_generation": 8}})
        elif method == "hardware.load_spec":
            out({"id": rid, "result": {"profile": {"cpu_name": "dallo spec", "spec": p["path"]}, "macos_major": 0}})
        elif method == "recovery.compatible_versions":
            out({"id": rid, "result": {"versions": [{"name": "macOS Tahoe (26)", "version": "26", "major": 26},
                                                    {"name": "macOS Sequoia (15)", "version": "15", "major": 15}]}})
        elif method == "hardware.needs_dgpu_prompt":
            out({"id": rid, "result": {"needed": False}})
        elif method == "build.run":
            Path(os.environ["HML_FAKE_PARAMS"]).write_text(json.dumps(p))
            out({"request_id": rid, "method": "progress", "data": {"pct": 50, "message": "Downloading kexts..."}})
            out({"request_id": 999, "method": "log", "data": {"message": "di un'altra richiesta"}})
            out({"request_id": rid, "method": "log", "data": {"level": "ok", "message": "Lilu OK"}})
            efi = Path(p["local_output_path"]) / "EFI"
            if not Path(os.environ["HML_FAKE_PARAMS"] + ".rotta").exists():
                for rel in ("BOOT/BOOTx64.efi", "OC/OpenCore.efi", "OC/config.plist"):
                    (efi / rel).parent.mkdir(parents=True, exist_ok=True)
                    (efi / rel).write_text("x")
            out({"id": rid, "result": {"ok": True, "efi_path": str(efi), "needs_manual_ssdts": ["SSDT-EC"]}})
        elif method == "boom":
            out({"id": rid, "error": "qualcosa non va"})
        elif method == "exit":
            sys.exit(3)
''')


class BridgeClient(Base):
    def setUp(self):
        super().setUp()
        self.script = self.tmp / "bridge_finto.py"
        self.script.write_text(FAKE_BRIDGE, encoding="utf-8")
        os.environ["HML_FAKE_PARAMS"] = str(self.tmp / "params.json")
        (self.tmp / "hackmate").mkdir()
        self.bridge = self.hse.Bridge(argv=[sys.executable, "-u", str(self.script)])

    def tearDown(self):
        self.bridge.close()
        super().tearDown()

    def test_gather_uses_spec_when_corrections_on(self):
        self.hs.write(self.hs.SPEC, "{}")
        info = self.hse.gather(self.bridge)
        self.assertEqual(info["profile"]["cpu_name"], "dallo spec")
        self.assertEqual([v["version"] for v in info["versions"]], ["26", "15"])
        self.hs.set_corrections_enabled(False)
        self.assertEqual(self.hse.gather(self.bridge)["profile"]["cpu_name"], "i5-8350U")

    def test_build_is_hackmate_local_mode(self):
        info = self.hse.gather(self.bridge)
        events = []
        built = self.hse.build(self.bridge, info, {"version": 1, "wifi": "none", "dual": "windows"},
                               lambda m, d: events.append((m, d)))
        self.assertTrue(built["ok"], built)
        params = json.loads(Path(os.environ["HML_FAKE_PARAMS"]).read_text())
        self.assertEqual(params["device"], "local")
        self.assertEqual(params["confirm_phrase"], "WRITE local")
        self.assertEqual(params["local_output_path"], str(self.hse.STAGING / "nuova"))
        self.assertEqual(params["macos_version"]["name"], "macOS Sequoia (15)")
        self.assertEqual((params["wifi_kext_mode"], params["dual_boot"], params["disable_dgpu"],
                          params["hackmate_core"]), ("none", "windows", False, False))
        self.assertEqual(events, [("progress", {"pct": 50, "message": "Downloading kexts..."}),
                                  ("log", {"level": "ok", "message": "Lilu OK"})])
        self.assertEqual(built["result"]["needs_manual_ssdts"], ["SSDT-EC"])

    def test_build_with_missing_files(self):
        Path(os.environ["HML_FAKE_PARAMS"] + ".rotta").write_text("1")
        built = self.hse.build(self.bridge, self.hse.gather(self.bridge), {"version": 0})
        self.assertFalse(built["ok"])
        self.assertIn("OC/OpenCore.efi", built["error"])

    def test_errors(self):
        with self.assertRaises(self.hse.BridgeError) as ctx:
            self.bridge.call("boom")
        self.assertIn("qualcosa non va", str(ctx.exception))
        with self.assertRaises(self.hse.BridgeError):
            self.bridge.call("exit")
        with self.assertRaises(self.hse.BridgeError):
            self.bridge.call("system.ping")


# --------------------------------------------------------------------------
# La schermata nella guida
# --------------------------------------------------------------------------

class FakeBridge:
    closed = 0

    def close(self):
        FakeBridge.closed += 1


@unittest.skipUnless(HAVE_TEXTUAL, "Textual non installato")
class Screen(Base):
    def setUp(self):
        super().setUp()
        import guide
        self.guide = guide
        hse = guide.hse
        self.hse = hse
        self.calls = {}
        guide.hmlcorrezioni.spente = lambda: True
        (self.hs.RUN / "mode").write_text("ram")
        (self.hs.RUN / "keymap").write_text("it")
        hse.update_hackmate = lambda timeout=300: True
        hse.Bridge = lambda *a, **kw: FakeBridge()
        hse.gather = lambda bridge: {"profile": {"wifi_chipset": "intel", "gpu_name": "UHD 620"},
                                     "versions": [{"name": "macOS Tahoe (26)", "version": "26"},
                                                  {"name": "macOS Sequoia (15)", "version": "15"}],
                                     "dgpu": False}

        def build(bridge, info, answers, on_event=None):
            self.calls["build"] = dict(answers)
            on_event("progress", {"pct": 40, "message": "Downloading kexts..."})
            on_event("log", {"message": "Lilu OK"})
            return {"ok": True, "efi": self.tmp / "staging/EFI", "result": {"needs_manual_ssdts": []}, "error": ""}

        def write_to(target, kind, new_efi, macos="", wifi="itlwm", day="", fix=None):
            self.calls["write_to"] = (target["part"], kind, macos, wifi)
            return {"ok": True, "error": "", "part": target["part"], "dest": "EFI",
                    "backup": "EFI.prima-di-HackMate-20261227", "identity": {"state": "kept", "new_model": "MBP15,2"},
                    "fixes": None, "kexts": ["Lilu", "VirtualSMC"], "acpi": 3, "need": 0, "free": None,
                    "kext_check": {"checked": True, "count": 2, "level": "ok", "items": [], "others": []},
                    "doctor": {"ran": True, "items": [("warn", "No USB map found", "")],
                               "counts": {"critical": 0, "warn": 1, "info": 0, "ok": 9}}}

        hse.build = build
        hse.write_to = write_to

    def _text(self, app, sel):
        return str(app.screen.query_one(sel).render())

    def test_route_choice_opens_the_screen(self):
        hs, guide = self.hs, self.guide
        hs.write(hs.HW_CACHE, json.dumps({"lang": "it", "summary": [], "checks": [], "error": ""}))
        hs.save_state({"step": 2})

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(110, 40)) as pilot:
                await pilot.pause(0.5)
                app.screen._choose_route()
                await pilot.pause(0.3)
                await pilot.press("down", "down", "down", "enter")
                await pilot.pause(0.5)
                return type(app.screen).__name__

        self.assertEqual(asyncio.run(go()), "SoloEfiScreen")

    def test_prepare_flow(self):
        guide = self.guide
        self.hse.write_targets = lambda kind, parts=None: [
            {"part": "/dev/sdb1", "fstype": "vfat", "usb": True, "esp": True, "size": 200 * 10**6,
             "model": "SanDisk Ultra", "disk_size": 31 * 10**9, "label": "EFI"}]

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(110, 40)) as pilot:
                await pilot.pause(0.3)
                app.push_screen(guide.SoloEfiScreen())
                await pilot.pause(0.3)
                await pilot.click("#primary")
                await pilot.pause(0.3)
                await pilot.press("enter")              # nella cartella principale di una chiavetta FAT32
                await pilot.pause(0.5)
                await pilot.press("enter")              # la chiavetta
                await pilot.pause(0.5)
                await pilot.press("down", "enter")      # Sequoia
                await pilot.pause(0.3)
                await pilot.press("enter")              # Wi-Fi standard
                await pilot.pause(0.3)
                await pilot.press("down", "enter")      # c'è anche Windows
                await pilot.pause(0.3)
                confirm = str(app.screen.query_one(".dialog").query(guide.Static)[1].render())
                await pilot.press("enter")              # Prepara
                await pilot.pause(1.0)
                return confirm, self._text(app, "#se-state"), self._text(app, "#se-result")

        confirm, state, result = asyncio.run(go())
        self.assertIn("macOS Sequoia (15)", confirm)
        self.assertIn("EFI.prima-di-HackMate-", confirm)
        self.assertIn("Non formatto", confirm)
        self.assertEqual(self.calls["build"], {"version": 1, "wifi": "itlwm", "dgpu": False, "dual": "windows"})
        self.assertEqual(self.calls["write_to"], ("/dev/sdb1", "efi", "macOS Sequoia (15)", "itlwm"))
        self.assertIn("La EFI è pronta su /dev/sdb1", state)
        self.assertIn("EFI.prima-di-HackMate-20261227", result)
        self.assertIn("COME PROVARLA SENZA RISCHI", result)
        self.assertIn("COME TORNARE INDIETRO", result)
        self.assertIn("No USB map found", result)
        self.assertIn("Driver (kext): 2 nella EFI", result)
        self.assertEqual(FakeBridge.closed >= 1, True)

    def test_no_stick(self):
        guide = self.guide
        self.hse.write_targets = lambda kind, parts=None: []

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(110, 40)) as pilot:
                await pilot.pause(0.3)
                app.push_screen(guide.SoloEfiScreen())
                await pilot.pause(0.3)
                await pilot.click("#primary")
                await pilot.pause(0.3)
                await pilot.press("enter")
                await pilot.pause(0.5)
                return self._text(app, "#se-state"), app.screen.query_one("#primary").disabled

        state, disabled = asyncio.run(go())
        self.assertIn("Non trovo chiavette con una partizione FAT32", state)
        self.assertFalse(disabled)

    def test_check_flow(self):
        guide = self.guide
        self.hse.check_targets = lambda parts=None: [
            {"part": "/dev/nvme0n1p1", "fstype": "vfat", "usb": False, "esp": True, "size": 209_715_200,
             "model": "Samsung SSD 970", "disk_size": 512 * 10**9, "label": "EFI"}]
        seen = []
        self.hse.check_existing = lambda part: (seen.append(part), {
            "ok": True, "error": "", "part": part, "efi": "/EFI", "opencore": True, "kexts": ["Lilu"],
            "kext_check": {"checked": True, "count": 1, "level": "warn",
                           "items": [{"any_of": ["IntelMausi"], "what": "Rete Intel", "effect": "niente rete"}],
                           "others": []},
            "doctor": {"ran": True, "items": [("critical", "OpenCore.efi is missing", "")],
                       "counts": {"critical": 1, "warn": 0, "info": 0, "ok": 4}},
            "model": "MacBookPro15,2", "other": ["Microsoft"]})[1]

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(110, 40)) as pilot:
                await pilot.pause(0.3)
                app.push_screen(guide.SoloEfiScreen())
                await pilot.pause(0.3)
                await pilot.click("#check")
                await pilot.pause(0.5)
                await pilot.press("enter")
                await pilot.pause(0.5)
                return self._text(app, "#se-state"), self._text(app, "#se-result")

        state, result = asyncio.run(go())
        self.assertEqual(seen, ["/dev/nvme0n1p1"])
        self.assertIn("ha problemi", state)
        self.assertIn("OpenCore.efi is missing", result)
        self.assertIn("manca IntelMausi", result)
        self.assertIn("Non ho scritto nulla su /dev/nvme0n1p1", result)
        self.assertIn("Microsoft", result)

    def test_english(self):
        guide = self.guide
        (self.hs.RUN / "lang").write_text("en\n")
        self.hse.write_targets = lambda kind, parts=None: []

        async def go():
            app = guide.Guide()
            async with app.run_test(size=(110, 40)) as pilot:
                await pilot.pause(0.3)
                app.push_screen(guide.SoloEfiScreen())
                await pilot.pause(0.3)
                return str(app.screen.query_one("#heading").render()), self._text(app, "#se-intro")

        heading, intro = asyncio.run(go())
        self.assertEqual(heading, "Only the OpenCore EFI folder")
        self.assertIn("I erase nothing", intro)


if __name__ == "__main__":
    unittest.main()
