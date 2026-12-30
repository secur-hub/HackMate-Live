"""Chiavette che non comparivano: «Salva rapporto», il rapporto per Anathema e il passo «Chiavetta».

Segnalazione di un utente: salvando il rapporto hardware la chiavetta non si vedeva, e forse nemmeno come
destinazione di HackMate. Qui ci sono i casi, con uscite di «lsblk -J -b» finte scritte come le stampa util-linux
(dimensioni in byte, «tran» null per i dischi senza trasporto). Niente si scrive: mount, cp e umount sono simulati.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))
os.environ.setdefault("HML_RUN", tempfile.mkdtemp(prefix="hml-run-"))
import hmlsys as hs  # noqa: E402

GB = 10**9


def part(name, size, fs=None, label=None):
    return {"name": name, "size": size, "type": "part", "tran": None, "vendor": None, "model": None,
            "label": label, "fstype": fs}


def disk(name, size, *parts, tran="usb", model="Chiavetta", fs=None, label=None):
    d = {"name": name, "size": size, "type": "disk", "tran": tran, "vendor": None, "model": model,
         "label": label, "fstype": fs}
    if parts:
        d["children"] = list(parts)
    return d


# La chiavetta della live scritta con dd (grub-mkrescue): ISO sul disco intero, la ISO e la sua piccola EFI
LIVE_DD = disk("sda", 16 * GB, part("sda1", 400 * 10**6, "iso9660", "HACKMATE_LIVE"),
               part("sda2", 5 * 10**6, "vfat"), model="Live", fs="iso9660", label="HACKMATE_LIVE")
# La chiavetta della live scritta con Rufus in modalità «ISO»: una FAT32 con l'etichetta accorciata
LIVE_RUFUS = disk("sda", 32 * GB, part("sda1", 32 * GB, "vfat", "HACKMATE_LI"), model="Live Rufus")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-chiavette-"))
        self._saved = (hs.RUN, hs.SYS, hs.run, hs._mount_info)
        hs.RUN, hs.SYS = self.tmp / "run", self.tmp / "sys"
        hs.RUN.mkdir()
        (hs.SYS / "class/block").mkdir(parents=True)
        self.devices: list[dict] = []
        self.mounted: dict[str, tuple[str, str]] = {}
        self.calls: list[list[str]] = []
        self.mount_fails: set[str] = set()
        hs.run = self.fake_run
        hs._mount_info = lambda: dict(self.mounted)

    def tearDown(self):
        hs.RUN, hs.SYS, hs.run, hs._mount_info = self._saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fake_run(self, cmd, timeout=15, input_text=None):
        self.calls.append(list(cmd))
        if cmd[0] == "lsblk":
            return 0, json.dumps({"blockdevices": self.devices})
        if cmd[0] == "mount":
            if cmd[2] in self.mount_fails:
                return 32, "mount: wrong fs type"
            Path(cmd[-1]).mkdir(parents=True, exist_ok=True)
            return 0, ""
        if cmd[0] == "cp":
            src, dest = Path(cmd[-2].rstrip(".")), Path(cmd[-1])
            dest.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, dest, dirs_exist_ok=True)
            else:
                shutil.copy(src, dest)
            return 0, ""
        return 0, ""

    def boot(self, name, seq="7", now="7", mode="ram", bootdev=""):
        (hs.RUN / "bootdisk").write_text(name + "\n")
        (hs.RUN / "bootdiskseq").write_text(seq + "\n")
        (hs.RUN / "mode").write_text(mode + "\n")
        (hs.RUN / "bootdev").write_text((bootdev or f"/dev/{name}") + "\n")
        if now:
            (hs.SYS / "class/block" / name).mkdir(parents=True, exist_ok=True)
            (hs.SYS / "class/block" / name / "diskseq").write_text(now + "\n")

    def sd_card(self, name):
        (hs.SYS / "class/block" / name / "device").mkdir(parents=True, exist_ok=True)
        (hs.SYS / "class/block" / name / "device/type").write_text("SD\n")

    def cands(self):
        return {(t["part"] or "/dev/" + t["disk"]): t for t in hs.save_candidates()}


class StickSwapped(Base):
    """Con la live in memoria si toglie la chiavetta e se ne mette un'altra: prende lo stesso nome (sdb)."""

    def test_same_name_is_not_the_live_any_more(self):
        self.boot("sdb", seq="7", now="12")           # diskseq diverso: è un disco nuovo
        self.devices = [disk("sdb", 32 * GB, part("sdb1", 32 * GB, "vfat", "DATI"), model="Kingston")]
        d = hs.usb_disks()[0]
        self.assertFalse(d["boot"])
        self.assertFalse(d["live"])
        self.assertTrue(self.cands()["/dev/sdb1"]["ok"])
        self.assertNotIn("HackMate-Live", hs.describe_contents(d))

    def test_before_the_fix_it_was_hidden(self):
        """Senza il diskseq (initramfs vecchio) il nome basta: lo stesso caso di prima, per confronto."""
        (hs.RUN / "bootdisk").write_text("sdb\n")
        self.devices = [disk("sdb", 32 * GB, part("sdb1", 32 * GB, "vfat", "DATI"), model="Kingston")]
        t = self.cands()["/dev/sdb1"]
        # creduta la chiavetta della live (prima spariva): ora la sua FAT32 grande si offre comunque, come spazio dati
        self.assertTrue(t["live"])
        self.assertTrue(t["ok"])


class FileSystems(Base):
    def setUp(self):
        super().setUp()
        self.boot("sda")
        self.devices = [
            LIVE_DD,
            disk("sdb", 32 * GB, model="Superfloppy FAT32", fs="vfat", label="TUTTO"),
            disk("sdc", 64 * GB, model="exFAT intero", fs="exfat"),
            disk("sdd", 500 * GB, part("sdd1", 16 * 10**6), part("sdd2", 500 * GB, "ntfs", "Nuovo volume"),
                 model="Disco NTFS"),
            disk("sde", 16 * GB, model="Nuova"),                              # mai formattata
            disk("sdf", 64 * GB, part("sdf1", 64 * GB, "ext4", "linux"), model="Linux"),
            disk("sdg", 128 * GB, part("sdg1", 128 * GB, "BitLocker"), model="Cifrata"),
            disk("sdh", 64 * GB, part("sdh1", 200 * 10**6, "vfat", "EFI"), part("sdh2", 30 * GB, "exfat", "A"),
                 part("sdh3", 33 * GB, "ntfs", "B"), model="Tre parti"),
            disk("sdi", 2000 * GB, part("sdi1", 200 * 10**6, "vfat", "EFI"), part("sdi2", 1999 * GB, "hfsplus", "TM"),
                 model="Time Machine"),
        ]

    def test_every_stick_is_listed(self):
        c = self.cands()
        for key in ("/dev/sda", "/dev/sdb", "/dev/sdc", "/dev/sdd2", "/dev/sde", "/dev/sdf", "/dev/sdg",
                    "/dev/sdh1", "/dev/sdh2", "/dev/sdh3", "/dev/sdi1"):
            self.assertIn(key, c)

    def test_usable(self):
        c = self.cands()
        self.assertEqual((c["/dev/sdb"]["fstype"], c["/dev/sdb"]["ok"]), ("vfat", True))     # FAT32 sul disco intero
        self.assertEqual((c["/dev/sdc"]["fstype"], c["/dev/sdc"]["ok"]), ("exfat", True))
        self.assertEqual((c["/dev/sdd2"]["fstype"], c["/dev/sdd2"]["ok"]), ("ntfs", True))   # NTFS
        self.assertNotIn("/dev/sdd1", c)                                                     # la MSR, senza fs
        self.assertTrue(all(c[k]["ok"] for k in ("/dev/sdh1", "/dev/sdh2", "/dev/sdh3")))     # più partizioni

    def test_not_usable_with_the_reason(self):
        c = self.cands()
        self.assertIn("vuota", c["/dev/sde"]["why"])
        self.assertIn("non lo faccio io", c["/dev/sde"]["todo"])          # niente formattazione da qui
        self.assertIn("Linux", c["/dev/sdf"]["why"])
        self.assertIn("BitLocker", c["/dev/sdg"]["why"])
        self.assertIn("HackMate-Live", c["/dev/sda"]["why"])              # la live scritta con dd: niente spazio dati
        self.assertFalse(c["/dev/sda"]["ok"])
        self.assertTrue(c["/dev/sdi1"]["ok"])                               # la EFI di un disco Mac è FAT32

    def test_usable_first(self):
        oks = [t["ok"] for t in hs.save_candidates()]
        self.assertEqual(oks, sorted(oks, reverse=True))
        self.assertEqual([t["part"] for t in hs.save_targets()][:2], ["/dev/sdb", "/dev/sdc"])

    def test_describe_whole_disk(self):
        d = {x["name"]: x for x in hs.usb_disks()}
        self.assertIn("su tutto il disco", hs.describe_contents(d["sdb"]))
        self.assertIn("FAT32", hs.describe_contents(d["sdb"]))
        self.assertIn("vuota", hs.describe_contents(d["sde"]))
        self.assertIn("BitLocker", hs.describe_contents(d["sdg"]))


class Readers(Base):
    def test_sd_card_in_the_internal_reader(self):
        self.sd_card("mmcblk0")
        self.devices = [disk("mmcblk0", 32 * GB, part("mmcblk0p1", 32 * GB, "exfat", "SD"), tran=None, model=None)]
        d = hs.usb_disks()[0]
        self.assertEqual((d["kind"], d["usb"]), ("sd", False))
        self.assertEqual(d["model"], "Scheda SD")
        self.assertTrue(self.cands()["/dev/mmcblk0p1"]["ok"])              # per il rapporto va bene

    def test_mmc_reported_as_mmc(self):
        self.sd_card("mmcblk1")
        self.devices = [disk("mmcblk1", 32 * GB, part("mmcblk1p1", 32 * GB, "vfat"), tran="mmc", model=None)]
        self.assertEqual(hs.usb_disks()[0]["kind"], "sd")

    def test_emmc_of_the_computer_is_not_a_stick(self):
        (hs.SYS / "class/block/mmcblk0/device").mkdir(parents=True)
        (hs.SYS / "class/block/mmcblk0/device/type").write_text("MMC\n")
        self.devices = [disk("mmcblk0", 64 * GB, part("mmcblk0p1", 100 * 10**6, "vfat"), tran=None),
                        disk("mmcblk0boot0", 4 * 10**6, tran=None)]
        self.assertEqual(hs.usb_disks(), [])

    def test_empty_reader(self):
        self.devices = [disk("sdb", 0, model="Card Reader")]
        self.assertEqual(hs.usb_disks(), [])

    def test_usb_disk_seen_as_sata(self):
        """Un adattatore USB che lsblk non riconosce: il percorso in /sys passa da un controller USB."""
        real = self.tmp / "sys/devices/pci0000:00/0000:00:14.0/usb2/2-1/host6/block/sdb"
        real.mkdir(parents=True)
        os.symlink(real, hs.SYS / "class/block/sdb")
        self.devices = [disk("sdb", 1000 * GB, part("sdb1", 1000 * GB, "ntfs"), tran="sata", model="SSD esterno"),
                        disk("sda", 500 * GB, part("sda1", 500 * GB, "ntfs"), tran="sata", model="Interno")]
        self.assertEqual([d["name"] for d in hs.usb_disks()], ["sdb"])


class LiveStick(Base):
    def test_rufus_stick_in_memory_offers_its_data_partition(self):
        self.boot("sda", bootdev="/dev/sda1", mode="ram")
        self.devices = [LIVE_RUFUS]
        t = self.cands()["/dev/sda1"]
        self.assertTrue(t["ok"])
        self.assertTrue(t["live"])

    def test_rufus_stick_running_from_it_is_not_written(self):
        self.boot("sda", bootdev="/dev/sda1", mode="media")
        self.mounted["sda1"] = ("/run/live/media", "ro,relatime")
        self.devices = [LIVE_RUFUS]
        t = self.cands()["/dev/sda"]
        self.assertFalse(t["ok"])
        self.assertIn("sta leggendo", t["why"])

    def test_live_stick_after_the_others(self):
        self.boot("sda", bootdev="/dev/sda1", mode="ram")
        self.devices = [LIVE_RUFUS, disk("sdb", 16 * GB, part("sdb1", 16 * GB, "vfat"))]
        self.assertEqual([t["part"] for t in hs.save_targets()], ["/dev/sdb1", "/dev/sda1"])

    def test_dd_stick_never_its_boot_part(self):
        self.boot("sda", mode="ram")
        self.devices = [LIVE_DD]
        self.assertEqual(hs.save_targets(), [])

    def test_another_copy_of_the_live_is_recognised(self):
        self.boot("sda", seq="7", now="")                # la chiavetta di avvio è stata tolta
        self.devices = [dict(LIVE_DD, name="sdc")]
        d = hs.usb_disks()[0]
        self.assertFalse(d["boot"])
        self.assertTrue(d["live"])
        self.assertIn("un'altra copia", hs.describe_contents(d))


class Mounted(Base):
    def setUp(self):
        super().setUp()
        self.src = self.tmp / "rapporto"
        self.src.mkdir()
        (self.src / "a.txt").write_text("x")

    def test_mounted_rw_is_used_where_it_is(self):
        where = self.tmp / "aperta"
        where.mkdir()
        self.mounted["sdb1"] = (str(where), "rw,relatime")
        ok, msg = hs.copy_files_to_partition("/dev/sdb1", [str(self.src / "a.txt")], "Anathema-Rapporto", "vfat")
        self.assertTrue(ok, msg)
        self.assertTrue((where / "Anathema-Rapporto/a.txt").is_file())
        self.assertNotIn("mount", [c[0] for c in self.calls])
        self.assertNotIn("umount", [c[0] for c in self.calls])          # non la chiudo: non l'ho aperta io

    def test_mounted_ro_is_listed_with_the_reason(self):
        self.devices = [disk("sdb", 16 * GB, part("sdb1", 16 * GB, "vfat"))]
        self.mounted["sdb1"] = ("/media/x", "ro")
        t = self.cands()["/dev/sdb"]
        self.assertFalse(t["ok"])
        self.assertIn("sola lettura", t["why"])

    def test_ntfs_uses_ntfs3(self):
        ok, msg = hs.copy_files_to_partition("/dev/sdb1", [str(self.src / "a.txt")], "R", "ntfs")
        self.assertTrue(ok, msg)
        self.assertEqual(self.calls[0][:5], ["mount", "-t", "ntfs3", "-o", "rw"])

    def test_ntfs_not_closed_by_windows(self):
        self.mount_fails = {"ntfs3", "ntfs-3g"}
        ok, msg = hs.copy_files_to_partition("/dev/sdb1", [str(self.src / "a.txt")], "R", "ntfs")
        self.assertFalse(ok)
        self.assertIn("Rimozione sicura", msg)

    def test_report_on_any_stick(self):
        ok, msg = hs.copy_report_to_stick(self.src, "/dev/sdc", "exfat")      # exFAT sul disco intero
        self.assertTrue(ok, msg)
        self.assertEqual(self.calls[0][:3], ["mount", "-t", "exfat"])
        self.assertTrue((hs.RUN / "mnt-report/HackMate-Live-Rapporto/a.txt").is_file())

    def test_report_on_the_hackintosh_stick_as_before(self):
        hs_find = hs.find_partition_by_label
        self.addCleanup(setattr, hs, "find_partition_by_label", hs_find)
        hs.find_partition_by_label = lambda label: "/dev/sdb1" if label == "HACKINTOSH" else ""
        ok, msg = hs.copy_report_to_stick(self.src)
        self.assertTrue(ok, msg)
        self.assertEqual(self.calls[0][:5], ["mount", "-t", "vfat", "-o", "rw,utf8"])


if __name__ == "__main__":
    unittest.main()
