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
            "problem": problem,
        })
    return disks
