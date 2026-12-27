"""Built-in pointing device: PS/2, I2C-HID, native I2C or SMBus.

HackMate decides "i2c" as soon as the string "i2c" appears anywhere in the
kernel log or in /proc/bus/input/devices.  That is also true for an I2C touch
screen next to a PS/2 touchpad, and for Synaptics/Elan touchpads that Linux
drives over SMBus (their sysfs path contains "i2c-N" because SMBus adapters
are I2C adapters in Linux) - machines on which macOS needs the PS/2 driver.

Here the touchpad is identified by its input properties (INPUT_PROP_POINTER,
not a pointing stick, not a direct-touch screen), and the bus is taken from
the input id and the sysfs ancestry: an ACPI-enumerated I2C client is real
I2C, a numeric client on the chipset's SMBus controller is not.
"""

from __future__ import annotations

import re

from . import pci
from .i18n import F_
from .util import Tree, clean_label, parse_int

BUS_USB = 0x03
BUS_BLUETOOTH = 0x05
BUS_I8042 = 0x11
BUS_I2C = 0x18
BUS_RMI = 0x1D

PROP_POINTER = 0x01
PROP_DIRECT = 0x02
PROP_BUTTONPAD = 0x04
PROP_POINTING_STICK = 0x20

_ACPI_I2C_RE = re.compile(r"/i2c-([A-Z0-9]{4,10}:[0-9A-Fa-f]{2})(?:/|$)")
_HID_NODE_RE = re.compile(r"/0018:[0-9A-Fa-f]{4}:[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}(?:/|$)")
_TOUCHPAD_NAME_RE = re.compile(r"touch\s?pad|track\s?pad|clickpad|glidepoint|synaptics|elantech", re.I)
_NOT_TOUCHPAD_NAME_RE = re.compile(r"trackpoint|pointing stick|mouse|keyboard|stylus|pen\b|touchscreen", re.I)

# ACPI id prefixes used by touchpad vendors (for the driver-less fallback)
_TOUCHPAD_HID_PREFIXES = ("ELAN", "SYNA", "ALPS", "ALP0", "MSFT", "CUST", "FTE", "FTCS", "PIXA", "BLTP", "DELL", "DLL",
                          "CRQ", "STM0", "TOSH", "SAMS", "LEN")


def parse_input_devices(text: str) -> list[dict]:
    """Parse /proc/bus/input/devices into one dict per device."""
    out, cur = [], {}
    for line in text.splitlines() + [""]:
        if not line.strip():
            if cur:
                out.append(cur)
                cur = {}
            continue
        tag, _, rest = line.partition(": ")
        if tag == "I":
            for part in rest.split():
                key, _, value = part.partition("=")
                cur[key.lower()] = parse_int(value, 16)
        elif tag == "N":
            cur["name"] = rest.partition("=")[2].strip().strip('"')
        elif tag == "P":
            cur["phys"] = rest.partition("=")[2].strip()
        elif tag == "S":
            cur["sysfs"] = rest.partition("=")[2].strip()
        elif tag == "H":
            cur["handlers"] = rest.partition("=")[2].split()
        elif tag == "B":
            key, _, value = rest.partition("=")
            cur.setdefault("bits", {})[key.strip().upper()] = value.strip()
    return out


def _prop(dev: dict) -> int | None:
    raw = dev.get("bits", {}).get("PROP")
    if raw is None:
        return None
    # multi-word bitmaps are printed most significant word first
    return parse_int(raw.split()[-1], 16)


def _is_touchpad(dev: dict) -> bool:
    name = dev.get("name", "")
    prop = _prop(dev)
    has_abs = "ABS" in dev.get("bits", {})
    if prop is not None and (prop & PROP_POINTING_STICK or prop & PROP_DIRECT):
        return False
    if _NOT_TOUCHPAD_NAME_RE.search(name) and not _TOUCHPAD_NAME_RE.search(name):
        return False
    if prop is not None and prop & PROP_POINTER and has_abs:
        return True
    return bool(_TOUCHPAD_NAME_RE.search(name)) and has_abs


def _is_touchscreen(dev: dict) -> bool:
    prop = _prop(dev)
    return bool(prop is not None and prop & PROP_DIRECT and "ABS" in dev.get("bits", {}))


def collect_input(tree: Tree, pci_devices: list[dict], acpi: dict) -> dict:
    by_addr = {d["address"]: d for d in pci_devices}
    acpi_by_name = {d["name"].upper(): d for d in acpi.get("devices", [])}
    devices = parse_input_devices(tree.read_text("/proc/bus/input/devices"))

    touchpads = []
    for dev in devices:
        if not _is_touchpad(dev):
            continue
        bus = dev.get("bus")
        sysfs = dev.get("sysfs", "")
        # A Bluetooth device's name is often given by its owner ("Anna's Magic Trackpad"): not saved
        name = "(bluetooth)" if bus == BUS_BLUETOOTH else clean_label(dev.get("name", ""))
        entry = {"name": name, "bus": f"0x{bus:04x}" if bus is not None else "", "sysfs": sysfs,
                 "acpi_hid": "", "type": "", "detail": "", "confidence": ""}
        last_pci = ""
        for comp in sysfs.split("/"):
            if pci.parse_address(comp):
                last_pci = comp.lower()
        host = by_addr.get(last_pci)
        acpi_match = _ACPI_I2C_RE.search(sysfs)
        if bus == BUS_I8042:
            entry.update(type="ps2", detail=F_("PS/2 (controller i8042)"), confidence="alta")
        elif bus == BUS_RMI:
            if host and host["class_code"] == pci.CLASS_SMBUS:
                entry.update(type="ps2", detail=F_("Synaptics RMI su SMBus (per macOS: touchpad PS/2/SMBus)"),
                             confidence="alta")
            elif acpi_match:
                entry.update(type="i2c", detail=F_("Synaptics RMI su I2C-HID"), confidence="alta")
            else:
                entry.update(type="ps2", detail="Synaptics RMI", confidence="media")
        elif bus == BUS_I2C:
            if acpi_match:
                acpi_name = acpi_match.group(1).upper()
                acpi_dev = acpi_by_name.get(acpi_name, {})
                hid = acpi_dev.get("hid") or acpi_name.split(":")[0]
                ids = acpi_dev.get("ids", [])
                entry["acpi_hid"] = hid
                is_hid = bool(_HID_NODE_RE.search(sysfs)) or any(i in ("PNP0C50", "ACPI0C50") for i in ids)
                if is_hid:
                    entry.update(type="i2c", detail=f"I2C-HID ({hid})", confidence="alta")
                elif hid.startswith("ELAN"):
                    entry.update(type="i2c_elan", detail=F_("ELAN I2C nativo, non HID ({hid})").format(hid=hid),
                                 confidence="media")
                else:
                    entry.update(type="i2c", detail=F_("I2C nativo ({hid})").format(hid=hid), confidence="media")
            elif host and host["class_code"] == pci.CLASS_SMBUS:
                entry.update(type="ps2", detail=F_("touchpad su SMBus (per macOS: PS/2/SMBus)"),
                             confidence="alta")
            else:
                entry.update(type="i2c", detail="I2C", confidence="media")
        elif bus in (BUS_USB, BUS_BLUETOOTH):
            entry.update(type="", detail=F_("touchpad USB/Bluetooth (esterno)"), confidence="")
        touchpads.append(entry)

    builtin = [t for t in touchpads if t["type"]]
    # A real I2C touchpad beats a PS/2 node: many I2C touchpads also expose a
    # legacy PS/2 personality that the firmware keeps alive.
    builtin.sort(key=lambda t: (not t["type"].startswith("i2c"), t["confidence"] != "alta"))
    chosen = builtin[0] if builtin else None
    source = "/proc/bus/input/devices + sysfs"

    if chosen is None:
        # No driver bound: fall back on the ACPI namespace alone.
        for dev in acpi.get("i2c_hid_devices", []):
            leaf = dev["path"].rsplit(".", 1)[-1].upper()
            hid = dev["hid"].upper()
            is_screen = leaf.startswith(("TPL", "TSC", "TCS", "TSP", "TPNL"))
            looks_tp = not is_screen and (
                leaf.startswith(("TPD", "TPAD", "ETPD", "TP0", "TP1", "PTP"))
                or hid.startswith(_TOUCHPAD_HID_PREFIXES)
            )
            if looks_tp:
                chosen = {"name": dev["hid"], "bus": "", "sysfs": "", "acpi_hid": dev["hid"], "type": "i2c",
                          "detail": F_("dispositivo ACPI I2C-HID {hid} ({path}), nessun driver "
                                       "caricato").format(hid=dev["hid"], path=dev["path"]),
                          "confidence": "media"}
                source = F_("namespace ACPI (_HID/_CID)")
                break
    if chosen is None and acpi.get("ps2_pointing_devices"):
        dev = acpi["ps2_pointing_devices"][0]
        chosen = {"name": dev["hid"], "bus": "", "sysfs": "", "acpi_hid": dev["hid"], "type": "ps2",
                  "detail": F_("dispositivo ACPI PS/2 {hid} ({path}), nessun driver "
                               "caricato").format(hid=dev["hid"], path=dev["path"]),
                  "confidence": "media"}
        source = F_("namespace ACPI (_HID/_CID)")

    return {
        "touchpad": chosen,
        "touchpads": touchpads,
        "touchscreen": any(_is_touchscreen(d) for d in devices),
        "ps2_keyboard": any(d.get("bus") == BUS_I8042 and "keyboard" in d.get("name", "").lower() for d in devices),
        "device_count": len(devices),
        "source": source,
    }
