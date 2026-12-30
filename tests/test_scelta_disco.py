"""Scelta del disco per macOS 27 e per l'area di lavoro: tutti i dischi devono comparire.

Segnalazione di un utente: alla scelta del disco non comparivano i dischi formattati da poco, quelli senza
partizioni e forse quelli con macOS, mentre quelli con Windows sì. Qui ci sono i casi, con uscite di
«lsblk -J -b» finte ma scritte come le stampa util-linux (dimensioni in byte, «mountpoint» null, «tran» null per i
dischi senza trasporto). Niente si scrive: mount, umount e swapoff sono simulati.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

import test_hmlanathema as tha

LIB = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))
import hmlanathema as hana  # noqa: E402
hana._accanto().BLOCCO = False       # qui si prova il resto; il blocco è in test_accanto.py
import hmlsys as hs  # noqa: E402

GB = 10**9
EFI = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
MSR = "e3c9e316-0b5c-4db8-817d-f92df00215ae"
APFS = "7c3457ef-0000-11aa-aa11-00306543ecac"
BASIC = "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7"


def part(name, size, fs=None, label=None, ptype=BASIC, mp=None, children=None):
    d = {"name": name, "path": f"/dev/{name}", "size": size, "type": "part", "fstype": fs, "label": label,
         "mountpoint": mp, "tran": None, "model": None, "parttype": ptype}
    if children:
        d["children"] = children
    return d


def disk(name, size, *parts, tran="sata", model=None, fs=None, label=None, mp=None, children=None):
    d = {"name": name, "path": f"/dev/{name}", "size": size, "type": "disk", "fstype": fs, "label": label,
         "mountpoint": mp, "tran": tran, "model": model or f"Disco {name}", "parttype": None}
    kids = list(parts) + list(children or [])
    if kids:
        d["children"] = kids
    return d


# Il computer di prova: la chiavetta della live più un disco per ogni caso
COMPUTER = {"blockdevices": [
    disk("sda", 32 * GB, part("sda1", 32 * GB, "iso9660", "HACKMATE"), tran="usb", model="Live"),
    # vuoto, mai inizializzato
    disk("sdb", 500 * GB, model="Nuovo"),
    # inizializzato GPT da Windows («Inizializza disco») ma senza partizioni: per lsblk è uguale
    disk("sdc", 1000 * GB, model="Inizializzato"),
    # formattato da poco: exFAT su una partizione (chiavetta o disco USB)
    disk("sdd", 128 * GB, part("sdd1", 128 * GB, "exfat", "DATI"), tran="usb", model="Chiavetta exFAT"),
    # exFAT sul disco intero, senza tabella delle partizioni
    disk("sde", 256 * GB, tran="usb", model="Superfloppy", fs="exfat", label="TUTTO"),
    # NTFS appena formattato da Windows
    disk("sdf", 500 * GB, part("sdf1", 16 * 10**6, None, None, MSR), part("sdf2", 500 * GB, "ntfs", "Nuovo volume")),
    # FAT32 da un Mac (Utility Disco, MS-DOS FAT, GPT): EFI da 200 MB + FAT32
    disk("sdg", 64 * GB, part("sdg1", 200 * 10**6, "vfat", "EFI", EFI), part("sdg2", 63 * GB, "vfat", "MACFAT"),
         tran="usb", model="Mac FAT32"),
    # ext4 di Linux
    disk("sdh", 240 * GB, part("sdh1", 240 * GB, "ext4", "linux")),
    # un Mac: EFI + contenitore APFS (blkid lo riconosce come apfs)
    disk("nvme1n1", 512 * GB, part("nvme1n1p1", 300 * 10**6, "vfat", "EFI", EFI),
         part("nvme1n1p2", 511 * GB, "apfs", None, APFS), tran="nvme", model="APPLE SSD"),
    # disco di un Mac con HFS+ (Time Machine vecchia)
    disk("sdi", 2000 * GB, part("sdi1", 200 * 10**6, "vfat", "EFI", EFI), part("sdi2", 1999 * GB, "hfsplus", "Backup"),
         tran="usb", model="Time Machine"),
    # Windows con BitLocker: EFI, MSR, C: cifrato, ripristino
    disk("nvme0n1", 1000 * GB, part("nvme0n1p1", 100 * 10**6, "vfat", None, EFI),
         part("nvme0n1p2", 16 * 10**6, None, None, MSR), part("nvme0n1p3", 998 * GB, "BitLocker"),
         part("nvme0n1p4", GB // 2, "ntfs", "Ripristino"), tran="nvme", model="Samsung SSD 980"),
    # NVMe senza «tran» (lsblk vecchi)
    disk("nvme2n1", 256 * GB, tran=None, model="NVMe senza trasporto"),
    # eMMC di un portatile economico, con le sue parti di servizio
    disk("mmcblk0", 64 * GB, part("mmcblk0p1", 64 * GB, "ntfs"), tran=None, model=None),
    disk("mmcblk0boot0", 4 * 10**6, tran=None),
    disk("mmcblk0boot1", 4 * 10**6, tran=None),
    # lettore di schede senza scheda
    disk("sdj", 0, tran="usb", model="Card Reader"),
    # RAID Intel RST (due dischi con la firma; mdadm non c'è nella live, quindi il RAID non si apre)
    disk("sdk", 1000 * GB, fs="isw_raid_member", model="RAID A"),
    disk("sdl", 1000 * GB, fs="isw_raid_member", model="RAID B"),
    # troppo piccolo
    disk("sdm", 32 * GB, part("sdm1", 32 * GB, "vfat", "PICCOLA"), tran="usb", model="Chiavetta 32"),
    # aperto a mano (montato) e con la swap accesa
    disk("sdn", 500 * GB, part("sdn1", 8 * GB, "swap", ptype="0657fd6d-a4ab-43c4-84e5-0933c84b4f4f", mp="[SWAP]"),
         part("sdn2", 492 * GB, "ext4", "casa", mp="/mnt/casa")),
    # LVM di Linux con un volume montato dentro la partizione
    disk("sdo", 500 * GB, part("sdo1", 500 * GB, "LVM2_member", children=[
        {"name": "vg-root", "path": "/dev/mapper/vg-root", "size": 500 * GB, "type": "lvm", "fstype": "ext4",
         "label": None, "mountpoint": "/mnt/lvm", "tran": None, "model": None, "parttype": None}])),
    # una EFI rimasta montata da un nostro sguardo (sola lettura) interrotto
    disk("sdp", 500 * GB, part("sdp1", 200 * 10**6, "vfat", "EFI", EFI, mp="@RUN@/anathema-guarda/sdp1"),
         part("sdp2", 499 * GB, "ntfs")),
]}


class Computer(tha.Base):
    def setUp(self):
        super().setUp()
        self.lsblk = json.loads(json.dumps(COMPUTER).replace("@RUN@", str(self.tmp)))
        self.mounted.add(str(self.tmp / "anathema-guarda/sdp1"))

    def _run(self, cmd, timeout=15, input_text=None):
        self.calls.append(cmd)
        if cmd[0] == "lsblk":
            return 0, json.dumps(self.lsblk)
        if cmd[0] == "umount" and cmd[-1] in self.failing:
            return 32, "target is busy"
        if cmd[0] in ("umount", "swapoff"):
            self._unmount(cmd[-1])
        return super()._run(cmd, timeout, input_text)

    def _unmount(self, what):
        """Dopo umount o swapoff lsblk non mostra più il montaggio."""
        def walk(items):
            for d in items:
                if d.get("mountpoint") == what or (what == d.get("path") and d.get("mountpoint") == "[SWAP]"):
                    d["mountpoint"] = None
                walk(d.get("children") or [])
        walk(self.lsblk["blockdevices"])

    def targets(self):
        return {d["name"]: d for d in hana.install_targets()}


class Targets(Computer):

    def test_every_disk_is_listed(self):
        by = self.targets()
        self.assertEqual(set(by), {"sda", "sdb", "sdc", "sdd", "sde", "sdf", "sdg", "sdh", "nvme1n1", "sdi", "nvme0n1",
                                   "nvme2n1", "mmcblk0", "sdk", "sdl", "sdm", "sdn", "sdo", "sdp"},
                         "only the eMMC service parts and the empty card reader are not disks")

    def test_usable_ones(self):
        by = self.targets()
        for name in ("sdb", "sdc", "sdd", "sde", "sdf", "sdg", "sdh", "nvme1n1", "sdi", "nvme0n1", "nvme2n1",
                     "mmcblk0", "sdn", "sdo", "sdp"):
            self.assertTrue(by[name]["ok"], f"{name}: {by[name]['why']}")
        order = [d["ok"] for d in hana.install_targets()]
        self.assertEqual(order, sorted(order, reverse=True), "the usable disks come first")

    def test_empty_and_freshly_formatted(self):
        by = self.targets()
        self.assertTrue(by["sdb"]["empty"] and by["sdc"]["empty"])
        self.assertEqual(by["sdb"]["contents"], [])
        self.assertEqual(by["sdd"]["contents"], ["exFAT DATI 128 GB"])
        self.assertFalse(by["sde"]["empty"])
        self.assertEqual(by["sde"]["contents"], ["exFAT TUTTO 256 GB (senza partizioni)"])
        self.assertTrue(by["sdf"]["windows"])
        self.assertIn("FAT32 MACFAT 63 GB", by["sdg"]["contents"])
        self.assertEqual(by["sdh"]["contents"], ["Linux ext4 linux 240 GB"])

    def test_disks_of_a_mac(self):
        by = self.targets()
        for name in ("nvme1n1", "sdi"):
            self.assertTrue(by[name]["macos"], name)
            self.assertIn("macOS", by[name]["boots"])
            self.assertFalse(by[name]["windows"])
        self.assertIn("APFS (macOS) 511 GB", by["nvme1n1"]["contents"])
        self.assertIn("HFS+ (Mac) Backup 2.0 TB".replace(".", ","), by["sdi"]["contents"])

    def test_windows_with_bitlocker(self):
        d = self.targets()["nvme0n1"]
        self.assertTrue(d["ok"] and d["windows"])
        self.assertIn("BitLocker (Windows) 998 GB", d["contents"])
        self.assertEqual(d["kind"], "nvme")

    def test_kinds(self):
        by = self.targets()
        self.assertEqual(by["nvme2n1"]["kind"], "nvme", "an NVMe disk without TRAN")
        self.assertEqual(by["mmcblk0"]["kind"], "mmc")
        self.assertEqual(by["sdb"]["kind"], "sata")
        self.assertEqual((by["sdd"]["kind"], by["sdd"]["usb"]), ("usb", True))

    def test_not_usable_ones_have_a_reason(self):
        by = self.targets()
        self.assertIn("HackMate-Live", by["sda"]["why"])
        self.assertIn("troppo piccolo", by["sdm"]["why"])
        for name in ("sdk", "sdl"):
            self.assertFalse(by[name]["ok"])
            self.assertIn("RAID (Intel RST)", by[name]["why"])
            self.assertIn("AHCI", by[name]["why"])
            self.assertEqual(by[name]["contents"], ["pezzo di un RAID (Intel RST)"])

    def test_work_area_disk(self):
        hana.save_state(dev="/dev/sdh1", fstype="ext4")
        d = self.targets()["sdh"]
        self.assertFalse(d["ok"])
        self.assertIn("area di lavoro", d["why"])
        hana.save_state(dev="/dev/sde", fstype="exfat")     # l'area su un disco intero senza partizioni
        self.assertIn("area di lavoro", self.targets()["sde"]["why"])

    def test_open_partitions_do_not_hide_the_disk(self):
        by = self.targets()
        self.assertEqual(by["sdn"]["open"], ["[SWAP]", "/mnt/casa"])
        self.assertEqual(by["sdo"]["open"], ["/mnt/lvm"], "a volume inside the partition counts too")
        self.assertEqual(by["sdp"]["open"], [], "our own read-only look is closed by itself")
        self.assertIn(["umount", str(self.tmp / "anathema-guarda/sdp1")], self.calls)
        self.assertEqual(by["sdb"]["open"], [])

    def test_release_disk(self):
        by = self.targets()
        self.assertEqual(hana.release_disk(by["sdn"]), (True, ""))
        self.assertIn(["swapoff", "/dev/sdn1"], self.calls)
        self.assertIn(["umount", "/mnt/casa"], self.calls)
        self.assertEqual(self.targets()["sdn"]["open"], [])
        self.assertEqual(hana.release_disk(by["sdo"]), (True, ""))
        self.assertIn(["umount", "/mnt/lvm"], self.calls)
        writes = [c for c in self.calls if c[0] not in ("lsblk", "umount", "swapoff", "mount")]
        self.assertEqual(writes, [], "nothing but closing: no write to any disk")

    def test_release_disk_busy(self):
        self.failing.add("/mnt/casa")
        ok, why = hana.release_disk(self.targets()["sdn"])
        self.assertFalse(ok)
        self.assertIn("/mnt/casa", why)

    def test_release_never_the_live_or_the_area(self):
        by = self.targets()
        self.assertFalse(hana.release_disk(by["sda"])[0])
        hana.save_state(dev="/dev/sdn2", fstype="ext4")
        self.assertFalse(hana.release_disk(by["sdn"])[0])
        self.assertNotIn(["umount", "/mnt/casa"], self.calls)

    def test_esp_looks_wait_for_each_other(self):
        """install_targets() guarda le EFI con lo stesso lucchetto di cpu_disks(): una EFI montata un momento da
        un altro filo non fa sembrare il disco «aperto»."""
        seen = []
        real = hana._install_targets
        hana._install_targets = lambda: (seen.append(hana._ESP_LOCK._is_owned()), real())[1]
        self.addCleanup(setattr, hana, "_install_targets", real)
        hana.install_targets()
        self.assertEqual(seen, [True])


class BootDisk(unittest.TestCase):
    """Con il sistema in memoria la chiavetta si può togliere: un disco collegato dopo con lo stesso nome non è lei."""

    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-boot-"))
        self._saved = (hs.RUN, hs.SYS)
        hs.RUN, hs.SYS = self.tmp / "run", self.tmp / "sys"
        (hs.RUN).mkdir()
        (hs.RUN / "bootdisk").write_text("sdb\n")

    def tearDown(self):
        hs.RUN, hs.SYS = self._saved

    def seq(self, value):
        (hs.SYS / "class/block/sdb").mkdir(parents=True, exist_ok=True)
        (hs.SYS / "class/block/sdb/diskseq").write_text(value + "\n")

    def test_without_diskseq_as_before(self):
        self.assertEqual(hs.boot_disk(), "sdb")

    def test_same_disk(self):
        (hs.RUN / "bootdiskseq").write_text("7\n")
        self.seq("7")
        self.assertEqual(hs.boot_disk(), "sdb")

    def test_stick_removed_and_another_disk_got_its_name(self):
        (hs.RUN / "bootdiskseq").write_text("7\n")
        self.seq("12")
        self.assertEqual(hs.boot_disk(), "")

    def test_stick_removed(self):
        (hs.RUN / "bootdiskseq").write_text("7\n")
        self.assertEqual(hs.boot_disk(), "")

    def test_initramfs_writes_it(self):
        init = (LIB.parents[4] / "config/initramfs-init").read_text()
        self.assertIn('cat "/sys/class/block/$bootdisk/diskseq" >/run/hml/bootdiskseq', init)


class AreaCandidates(Computer):
    """Anche per l'area di lavoro si vede tutto: le partizioni che non vanno compaiono con il motivo."""

    def test_unusable_ones_are_listed(self):
        tha.hana._free_bytes = lambda p: 300 * GB
        cands = {c["dev"]: c for c in hana.candidates()}
        for dev in ("/dev/sdd1", "/dev/sde", "/dev/sdf2", "/dev/sdh1", "/dev/mmcblk0p1", "/dev/sdp2"):
            self.assertIn(dev, cands)
        self.assertTrue(cands["/dev/sdd1"]["ok"])
        why = {dev: c["why"] for dev, c in cands.items() if not c["ok"]}
        self.assertIn("disco vuoto", why["/dev/sdb"])
        self.assertIn("disco vuoto", why["/dev/sdc"])
        self.assertIn("FAT32", why["/dev/sdg2"])
        self.assertIn("Mac", why["/dev/nvme1n1p2"])
        self.assertIn("Mac", why["/dev/sdi2"])
        self.assertIn("BitLocker", why["/dev/nvme0n1p3"])
        self.assertIn("RAID", why["/dev/sdk"])
        self.assertTrue(cands["/dev/sde"]["ok"], "exFAT on the whole disk, without partitions, is fine for the area")
        for dev in ("/dev/sdg1", "/dev/nvme0n1p1", "/dev/nvme0n1p2", "/dev/sdf1", "/dev/sda", "/dev/sda1",
                    "/dev/mmcblk0boot0", "/dev/sdj"):
            self.assertNotIn(dev, cands, "EFI, MSR, small partitions and the live are not worth a line")
        self.assertFalse(any(c["has_area"] for dev, c in cands.items() if not c["ok"] and dev in why
                             and c["free"] == 0))


if __name__ == "__main__":
    unittest.main()
