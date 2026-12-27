"""Small filesystem helpers shared by every probe module.

Everything the probe reads goes through a :class:`Tree`, which prefixes paths
with a root directory.  On the live system the root is "/"; the tests point it
at a synthetic sysfs/procfs tree.  Missing files are the normal case on real
hardware (drivers not loaded, virtual machines, old kernels), so every reader
returns a default instead of raising.
"""

from __future__ import annotations

import os
import re


class Tree:
    """Read-only view of a filesystem tree rooted at ``root``."""

    def __init__(self, root: str = "/"):
        self.root = os.path.abspath(root or "/")
        try:
            self._real_root = os.path.realpath(self.root)
        except OSError:
            self._real_root = self.root

    # -- path helpers ------------------------------------------------------
    def path(self, rel: str) -> str:
        """Absolute host path for a tree-relative path such as "/sys/block"."""
        rel = rel.lstrip("/")
        return os.path.join(self.root, rel) if rel else self.root

    def exists(self, rel: str) -> bool:
        try:
            return os.path.exists(self.path(rel))
        except OSError:
            return False

    def isdir(self, rel: str) -> bool:
        try:
            return os.path.isdir(self.path(rel))
        except OSError:
            return False

    def listdir(self, rel: str) -> list[str]:
        try:
            return sorted(os.listdir(self.path(rel)))
        except OSError:
            return []

    def realpath(self, rel: str) -> str:
        """Resolve symlinks and return the result as a tree-relative path.

        sysfs is a forest of relative symlinks; resolving them is how the
        physical topology (which bridge a device sits behind, which PCI device
        owns a sound card or a disk) is recovered.  Returns "" when the path
        does not exist or escapes the tree.
        """
        try:
            real = os.path.realpath(self.path(rel))
        except OSError:
            return ""
        if not os.path.exists(real):
            return ""
        if self._real_root == "/":
            return real
        if real == self._real_root:
            return "/"
        prefix = self._real_root.rstrip("/") + "/"
        if real.startswith(prefix):
            return "/" + real[len(prefix):]
        return ""

    def readlink_name(self, rel: str) -> str:
        """Basename of a symlink target (e.g. the driver bound to a device)."""
        try:
            return os.path.basename(os.readlink(self.path(rel)))
        except OSError:
            return ""

    # -- readers -----------------------------------------------------------
    def read_bytes(self, rel: str, limit: int = 8 * 1024 * 1024) -> bytes | None:
        try:
            with open(self.path(rel), "rb") as fh:
                return fh.read(limit)
        except (OSError, ValueError):
            return None

    def read_text(self, rel: str, default: str = "") -> str:
        data = self.read_bytes(rel, limit=1024 * 1024)
        if data is None:
            return default
        return data.decode("utf-8", errors="replace").strip("\x00 \t\r\n")

    def read_hex(self, rel: str) -> int | None:
        """Parse a sysfs attribute holding a hex number ("0x8086", "8086")."""
        return parse_int(self.read_text(rel), 16)

    def read_int(self, rel: str) -> int | None:
        return parse_int(self.read_text(rel), 10)

    def pread(self, rel: str, length: int, offset: int) -> bytes | None:
        """Positional read, used for /dev/cpu/N/msr and /dev/cpu/N/cpuid.

        Those character devices take the register number as the file offset.
        In a fixture tree a plain file of sufficient size behaves the same.
        """
        try:
            fd = os.open(self.path(rel), os.O_RDONLY)
        except OSError:
            return None
        try:
            data = os.pread(fd, length, offset)
        except OSError:
            return None
        finally:
            os.close(fd)
        return data if len(data) == length else None


# Lenovo's cameras (and some of its other USB parts) carry their "8S" label code as the USB manufacturer string:
# 8S, the part number and the serial number in one word (same rule as Anathema's tools/hwprobe, commit 4ba3b971).
_PART_CODE_RE = re.compile(r"8S[0-9A-Z]{18,}")
_MAC_RE = re.compile(r"\b[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}\b")
_UUID_RE = re.compile(r"\b[0-9A-Fa-f]{8}-(?:[0-9A-Fa-f]{4}-){3}[0-9A-Fa-f]{12}\b")
_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")


def clean_label(text: str | None, limit: int = 80) -> str:
    """A name read from a device (USB strings, input and HID names), ready to be saved in a shareable report.

    One line, no control characters, at most ``limit`` characters, and without what a device maker may put in a
    name by mistake: Lenovo's "8S" label codes (they hold the serial number), MAC addresses and UUIDs.
    """
    lines = str(text or "").strip().splitlines()
    text = _CTRL_RE.sub(" ", lines[0] if lines else "")
    text = _PART_CODE_RE.sub("(part code)", text)
    text = _MAC_RE.sub("xx:xx:xx:xx:xx:xx", text)
    text = _UUID_RE.sub("(uuid)", text)
    return " ".join(text.split())[:limit].strip()


def parse_int(text: str | None, base: int = 10) -> int | None:
    if text is None:
        return None
    text = text.strip()
    if not text:
        return None
    try:
        if base == 16:
            return int(text, 16)
        return int(text, base)
    except ValueError:
        try:
            return int(text, 0)
        except ValueError:
            return None


def hex4(value: int | None) -> str:
    """Format a 16-bit id the way lspci and HackMate do ("8086")."""
    return "" if value is None else f"{value & 0xFFFF:04x}"


def human_size(num_bytes: int | None) -> str:
    """Decimal size like disk vendors print it (256 GB, 1 TB)."""
    if not num_bytes or num_bytes < 0:
        return "?"
    value = float(num_bytes)
    for unit in ("B", "kB", "MB", "GB", "TB"):
        if value < 1000 or unit == "TB":
            if unit in ("B", "kB"):
                return f"{value:.0f} {unit}"
            return f"{value:.0f} {unit}" if value >= 100 else f"{value:.1f} {unit}".replace(".0 ", " ")
        value /= 1000
    return "?"


def guarded(errors: list, section: str, func, default):
    """Run one probe section; record the failure instead of propagating it."""
    try:
        return func()
    except Exception as exc:  # noqa: BLE001 - a probe must never crash the wizard
        errors.append({"section": section, "error": f"{type(exc).__name__}: {exc}"})
        return default
