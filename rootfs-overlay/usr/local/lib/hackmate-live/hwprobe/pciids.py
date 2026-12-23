"""Lookup of human-readable names in pci.ids / usb.ids.

Names are used for display and, in one narrowly scoped case (the Intel
LPC/eSPI controller name carrying the chipset model), as data.  They are never
used to classify a device: classification is always done on class codes and
numeric ids.
"""

from __future__ import annotations

from .util import Tree

# Preference order: the distribution database (hwdata, refreshed with the
# image) first, then the copy HackMate ships with its sources.
PCI_IDS_PATHS = (
    "/usr/share/hwdata/pci.ids",
    "/usr/share/misc/pci.ids",
    "/usr/share/pci.ids",
    "/opt/hackmate/src/assets/data/pci.ids",
)
USB_IDS_PATHS = (
    "/usr/share/hwdata/usb.ids",
    "/usr/share/misc/usb.ids",
    "/usr/share/usb.ids",
    "/opt/hackmate/src/assets/data/usb.ids",
)


class IdDatabase:
    """Lazy parser for the pci.ids / usb.ids text format (vendor + device)."""

    def __init__(self, tree: Tree, candidates: tuple[str, ...], extra_paths: tuple[str, ...] = ()):
        self._tree = tree
        self._candidates = candidates
        self._extra = extra_paths
        self._vendors: dict[int, tuple[str, dict[int, str]]] | None = None
        self.source = ""

    def _load(self) -> None:
        self._vendors = {}
        import os

        paths: list[str] = [self._tree.path(c) for c in self._candidates]
        # Host-absolute fallbacks (e.g. the upstream checkout given on the CLI)
        paths.extend(self._extra)
        for path in paths:
            if not os.path.isfile(path):
                continue
            parsed = _parse(path)
            if parsed:
                self._vendors = parsed
                self.source = path
                return

    def vendor(self, vendor_id: int | None) -> str:
        if vendor_id is None:
            return ""
        if self._vendors is None:
            self._load()
        entry = self._vendors.get(vendor_id)
        return entry[0] if entry else ""

    def device(self, vendor_id: int | None, device_id: int | None) -> str:
        if vendor_id is None or device_id is None:
            return ""
        if self._vendors is None:
            self._load()
        entry = self._vendors.get(vendor_id)
        return entry[1].get(device_id, "") if entry else ""


def _parse(path: str) -> dict[int, tuple[str, dict[int, str]]]:
    vendors: dict[int, tuple[str, dict[int, str]]] = {}
    current: dict[int, str] | None = None
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if not line.strip() or line.startswith("#"):
                    continue
                if line.startswith("C ") or line.startswith("AT ") or line.startswith("HID "):
                    break  # class / usage tables follow the vendor list
                if line.startswith("\t\t"):
                    continue  # subsystem (pci) or interface (usb) lines
                if line.startswith("\t"):
                    if current is None:
                        continue
                    parts = line.strip().split("  ", 1)
                    if len(parts) == 2:
                        try:
                            current[int(parts[0], 16)] = parts[1].strip()
                        except ValueError:
                            pass
                    continue
                parts = line.rstrip("\n").split("  ", 1)
                if len(parts) != 2:
                    current = None
                    continue
                try:
                    vid = int(parts[0], 16)
                except ValueError:
                    current = None
                    continue
                current = {}
                vendors[vid] = (parts[1].strip(), current)
    except OSError:
        return {}
    return vendors
