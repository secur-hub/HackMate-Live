"""La partizione EFI rovinata da un blocco: si scrive solo quello che è certo."""

import json
import os
import struct
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"))
import hmlefi  # noqa: E402
import hmlsys as hs  # noqa: E402

RESERVED, LENGTH, END = 32, 4, 0x0FFFFFFF
DATA = RESERVED + 2 * LENGTH


def fat32(root=(2,), file: bytes = b"XKERNEL    ", folder: bytes = b"ANATHEMA   ", sectors: int = 128) -> bytearray:
    """A tiny FAT32: two FATs of 4 sectors, clusters of one sector (16 entries). The root folder is in the clusters given,
    with ours in the last one; ours takes clusters 3 and 4, the loader's name is in the second."""
    def entry(name, attr, first):
        return name + bytes([attr]) + b"\0" * 8 + struct.pack("<HHHHI", 0, 0, 0, first, 0)
    disk = bytearray(512 * sectors)
    boot = bytearray(512)
    struct.pack_into("<HBHB", boot, 11, 512, 1, RESERVED, 2)
    struct.pack_into("<III", boot, 32, sectors, LENGTH, 0)
    struct.pack_into("<I", boot, 44, root[0])
    boot[82:90], boot[510:] = b"FAT32   ", b"\x55\xaa"
    disk[0:512] = disk[3072:3584] = boot
    chain = {0: 0x0FFFFFF8, 1: END, 3: 4, 4: END, **dict(zip(root, root[1:])), root[-1]: END}
    for n in (0, 1):
        for cluster, value in chain.items():
            struct.pack_into("<I", disk, where(n, cluster), value)
    many = [entry(b"ALTRO%03d   " % n, 0x20, 0) for n in range(16 * (len(root) - 1))] \
        + [entry(b"\xe5ECCHIA    ", 0x10, 9), entry(folder, 0x10, 3)]
    for i, cluster in enumerate(root):
        put(disk, cluster, b"".join(many[16 * i:16 * i + 16]))
    put(disk, 3, entry(b".          ", 0x10, 3) + entry(b"ALTRO      ", 0x20, 0) * 15)
    put(disk, 4, entry(file, 0x20, 0))
    return disk


def where(fat: int, cluster: int) -> int:
    return (RESERVED + fat * LENGTH) * 512 + cluster * 4


def put(disk: bytearray, cluster: int, raw: bytes) -> None:
    at = (DATA + cluster - 2) * 512
    disk[at:at + len(raw)] = raw


def value(disk: bytearray, fat: int, cluster: int, new: int) -> None:
    struct.pack_into("<I", disk, where(fat, cluster), new)


class _Esp(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.dev = self.tmp / "esp.img"
        saved, hs.log = hs.log, lambda msg: None
        self.addCleanup(setattr, hs, "log", saved)


class Damaged(_Esp):
    def look(self, disk) -> dict:
        self.dev.write_bytes(disk)
        got = hmlefi.look(str(self.dev))
        self.assertEqual(self.dev.read_bytes(), bytes(disk), "looking does not write")
        return got

    def mended(self, disk) -> bytes:
        got = self.look(disk)
        self.assertTrue(got["loader"])
        self.assertFalse(got["stop"])
        hmlefi.write(str(self.dev), got["writes"])
        return self.dev.read_bytes()

    def test_healthy(self):
        for root in ((2,), (2, 5), (2, 9, 6)):
            got = self.look(fat32(root))
            self.assertEqual((got["loader"], got["stop"], got["writes"]), (True, False, []))
            self.assertEqual(got["head"], (DATA + max(root) - 1) * 512, "up to the end of the root folder")

    def test_one_good_fat_gives_its_values_to_the_other(self):
        """The root folder in 1, 2 and 3 clusters, every link of its chain broken, in the first FAT and in the second."""
        for root in ((2,), (2, 5), (2, 9, 6)):
            for bad in (0, 1):
                for cluster in root:
                    for new in (0, 1, 0x0FFFFFF7, 0x00ABCDEF):
                        with self.subTest(root=root, bad=bad, cluster=cluster, new=new):
                            good = fat32(root)
                            disk = bytearray(good)
                            value(disk, bad, cluster, new)
                            self.assertEqual(self.mended(disk), bytes(good), "nothing lost, the good FAT as it was")

    def test_the_whole_chain_lost_in_one_fat(self):
        for bad in (0, 1):
            good = fat32((2, 9, 6))
            disk = bytearray(good)
            for cluster in (2, 9, 6):
                value(disk, bad, cluster, 0)
            self.assertEqual(self.mended(disk), bytes(good))

    def test_no_good_fat(self):
        """Certain only if the folder ends inside its first cluster; otherwise nothing is touched."""
        good = fat32((2,))
        disk = bytearray(good)
        for n in (0, 1):
            value(disk, n, 2, 0)
        self.assertEqual(self.mended(disk), bytes(good))
        for root, lost in (((2, 5), 2), ((2, 5), 5), ((2, 9, 6), 9)):
            with self.subTest(root=root, lost=lost):
                disk = fat32(root)
                for n in (0, 1):
                    value(disk, n, lost, 0)
                got = self.look(disk)
                self.assertEqual((got["stop"], got["writes"]), (True, []))

    def test_fats_that_do_not_agree_are_left_alone(self):
        disk = fat32((2, 5))
        value(disk, 0, 2, END)          # both whole, but one says the folder is shorter
        self.assertEqual((self.look(disk)["stop"], self.look(disk)["writes"]), (True, []))
        for bad, stop in ((0, True), (1, False)):       # fsck.fat then goes by the first one: it must be right elsewhere too
            disk = fat32((2, 5))
            value(disk, bad, 2, 0)
            value(disk, bad, 20, END)
            self.assertIs(self.look(disk)["stop"], stop, bad)

    def test_a_good_chain_that_does_not_reach_the_end_of_the_folder(self):
        disk = fat32((2, 5))
        value(disk, 0, 2, END)          # the first says one cluster, all full; the second is lost
        value(disk, 1, 2, 0)
        self.assertEqual((self.look(disk)["stop"], self.look(disk)["writes"]), (True, []))

    def test_boot_sector(self):
        good = fat32((2, 5))
        disk = bytearray(good)
        disk[:512] = b"\0" * 512
        self.assertEqual(self.mended(disk), bytes(good))

    def test_only_where_the_loader_is(self):
        for disk in (fat32(file=b"ALTRO      "), fat32(folder=b"ALTRA      ")):
            for n in (0, 1):
                value(disk, n, 2, 0)
            self.assertFalse(self.look(disk)["loader"])
        self.assertEqual(self.look(bytes(65536)), {})
        self.assertEqual(hmlefi.look("/non/esiste"), {})


class Copies(_Esp):
    """The copy on the stick: made before any writing, read again, put back byte by byte."""

    def setUp(self):
        super().setUp()
        self.stick = self.tmp / "copie-efi"
        self.stick.mkdir()
        self.disk = fat32((2, 9, 6), sectors=4096)          # 2 MB
        self.disk[1 << 20:(1 << 20) + 4096] = os.urandom(4096)
        value(self.disk, 0, 9, 0)
        self.dev.write_bytes(self.disk)
        self.head = hmlefi.look(str(self.dev))["head"]

    def free(self, size: int) -> None:
        saved, hmlefi.shutil = hmlefi.shutil, types.SimpleNamespace(disk_usage=lambda p: types.SimpleNamespace(free=size))
        self.addCleanup(setattr, hmlefi, "shutil", saved)

    def save(self) -> str:
        return hmlefi.save(str(self.dev), self.head, self.stick, {"partuuid": "abc", "model": "Disco"})

    def spoil(self) -> None:
        raw = bytearray(self.disk)
        raw[:200000] = b"\xaa" * 200000
        raw[-4096:] = b"\xbb" * 4096
        self.dev.write_bytes(raw)

    def test_whole_copy_goes_back_identical(self):
        self.free(1 << 30)
        name = self.save()
        self.assertEqual(self.dev.read_bytes(), bytes(self.disk), "copying does not write on the disk")
        self.assertEqual(sorted(p.name for p in self.stick.iterdir()),
                         sorted([hmlefi.README, f"{name}.gz", f"{name}.json"]))
        self.assertIn("hml-rimetti-efi", (self.stick / hmlefi.README).read_text(encoding="utf-8"))
        self.assertTrue(hmlefi.copies(self.stick)[name]["whole"])
        self.spoil()
        ok, msg = hmlefi.restore(self.stick, name, str(self.dev), "abc")
        self.assertTrue(ok, msg)
        self.assertEqual(self.dev.read_bytes(), bytes(self.disk))
        self.assertNotEqual(self.save(), name, "a second copy does not replace the first")
        self.assertEqual(len(hmlefi.copies(self.stick)), 2)

    def test_little_room_keeps_reserved_sectors_fats_and_root_folder(self):
        self.free(40 << 20)
        name = self.save()
        self.assertTrue(name.endswith("-ridotta"), name)
        info = hmlefi.copies(self.stick)[name]
        self.assertEqual((info["whole"], info["bytes"]), (False, (DATA + 9 - 1) * 512))
        raw = bytearray(self.disk)
        raw[:self.head] = b"\0" * self.head
        self.dev.write_bytes(raw)
        ok, msg = hmlefi.restore(self.stick, name, str(self.dev), "abc")
        self.assertTrue(ok, msg)
        self.assertIn("ridotta", msg)
        self.assertEqual(self.dev.read_bytes(), bytes(self.disk))

    def test_no_room_no_copy(self):
        self.free(1 << 20)
        self.assertEqual(self.save(), "")
        self.assertEqual(list(self.stick.iterdir()), [])
        self.assertEqual(hmlefi.save(str(self.dev), self.head, self.stick / "manca"), "")

    def test_a_copy_that_reads_back_different_is_not_a_copy(self):
        self.free(1 << 30)
        saved, hmlefi._digest = hmlefi._digest, lambda path: ("altro", 1)
        self.addCleanup(setattr, hmlefi, "_digest", saved)
        self.assertEqual(self.save(), "")
        self.assertEqual(list(self.stick.iterdir()), [])

    def test_never_put_back_elsewhere_or_from_a_bad_copy(self):
        self.free(1 << 30)
        name = self.save()
        self.spoil()
        before = self.dev.read_bytes()
        gz = self.stick / f"{name}.gz"
        self.assertFalse(hmlefi.restore(self.stick, name, str(self.dev), "un'altra")[0])
        self.assertFalse(hmlefi.restore(self.stick, "efi-mai", str(self.dev), "abc")[0])
        good = gz.read_bytes()
        for bad in (good[:-2000], good[:3000] + bytes(255 - b for b in good[3000:3004]) + good[3004:]):
            gz.write_bytes(bad)
            self.assertFalse(hmlefi.restore(self.stick, name, str(self.dev), "abc")[0])
        gz.write_bytes(good)
        card = self.stick / f"{name}.json"
        card.write_text(json.dumps(dict(json.loads(card.read_text(encoding="utf-8")), size=5)), encoding="utf-8")
        self.assertFalse(hmlefi.restore(self.stick, name, str(self.dev), "abc")[0])
        self.assertEqual(self.dev.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
