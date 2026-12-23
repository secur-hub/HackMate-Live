"""Disks from /sys/block.

No serial numbers are collected: the report is meant to be shareable.
"""

from __future__ import annotations

import re

from . import tables
from .util import Tree, human_size

_SKIP_RE = re.compile(r"^(loop|ram|zram|dm-|md|sr|fd|nbd|pmem|mtdblock)")


def _transport(name: str, real: str, tree: Tree) -> str:
    if name.startswith("nvme"):
        return "nvme"
    if name.startswith("mmcblk"):
        mmc_type = tree.read_text(f"/sys/block/{name}/device/type").upper()
        return "emmc" if mmc_type == "MMC" else "sd"
    if name.startswith("vd") or "/virtio" in real:
        return "virtio"
    if "/usb" in real:
        return "usb"
    if "/ata" in real:
        return "sata"
    if name.startswith("sd"):
        return "scsi"
    return "other"


_ALIGN = 2048          # partitions start on 1 MiB boundaries (512-byte sectors)
_GPT_TAIL = 33         # backup GPT at the end of the disk


def _layout(tree: Tree, name: str, sectors: int) -> tuple[int, int | None]:
    """(number of partitions, largest unallocated run in bytes).

    The second value is None when a partition's position cannot be read.  A
    disk without partitions counts as entirely unallocated.  Sizes in sysfs
    are always in 512-byte units, whatever the disk's sector size.
    """
    base = f"/sys/block/{name}"
    spans = []
    for entry in tree.listdir(base):
        if not entry.startswith(name) or not tree.exists(f"{base}/{entry}/partition"):
            continue
        start = tree.read_int(f"{base}/{entry}/start")
        size = tree.read_int(f"{base}/{entry}/size")
        if start is None or size is None:
            return len(spans) + 1, None
        spans.append((start, start + size))
    spans.sort()
    largest, cursor = 0, _ALIGN
    for start, end in spans:
        largest = max(largest, start - cursor)
        cursor = max(cursor, end)
    largest = max(largest, sectors - _GPT_TAIL - cursor)
    return len(spans), max(largest, 0) * 512


def collect_disks(tree: Tree) -> list[dict]:
    disks = []
    for name in tree.listdir("/sys/block"):
        if _SKIP_RE.match(name):
            continue
        base = f"/sys/block/{name}"
        sectors = tree.read_int(f"{base}/size") or 0
        if sectors == 0:
            continue  # empty card reader slot, absent media
        real = tree.realpath(base) or tree.realpath(f"{base}/device")
        transport = _transport(name, real, tree)
        model = tree.read_text(f"{base}/device/model")
        vendor = tree.read_text(f"{base}/device/vendor")
        firmware = tree.read_text(f"{base}/device/firmware_rev") or tree.read_text(f"{base}/device/rev")
        if transport in ("emmc", "sd"):
            model = model or tree.read_text(f"{base}/device/name")
        removable = tree.read_text(f"{base}/removable") == "1"
        rotational = tree.read_text(f"{base}/queue/rotational") == "1"
        size_bytes = sectors * 512
        partitions, unallocated = _layout(tree, name, sectors)
        # NVMe namespaces behind Intel VMD live in a synthetic PCI domain
        behind_vmd = bool(re.search(r"/pci1[0-9a-f]{4}:", real)) or "/vmd" in real
        internal = transport in ("nvme", "sata", "emmc", "scsi", "virtio") and not removable
        problem = None
        if transport == "nvme":
            haystack = f"{vendor} {model}".upper()
            for needle, level, text in tables.PROBLEM_NVME:
                if needle in haystack:
                    problem = {"level": level, "note": text}
                    break
        disks.append({
            "name": name,
            "model": " ".join(f"{vendor} {model}".split()) if vendor and vendor.upper() != "ATA" and not vendor.startswith("0x") else model,
            "firmware": firmware,
            "size_bytes": size_bytes,
            "size": human_size(size_bytes),
            "transport": transport,
            "removable": removable,
            "rotational": rotational,
            "internal": internal,
            "behind_vmd": behind_vmd,
            "read_only": tree.read_text(f"{base}/ro") == "1",
            "partitions": partitions,
            "unallocated_bytes": unallocated,
            "problem": problem,
        })
    return disks
