"""USB devices from /sys/bus/usb/devices: root hubs, Bluetooth, network.

Bluetooth radios are USB devices on practically every PC (also when the Wi-Fi
half of the card is PCI), so this is where they are found.
"""

from __future__ import annotations

import re

from . import pci
from .pciids import IdDatabase
from .util import Tree, clean_label

_DEV_RE = re.compile(r"^(usb\d+|\d+-[\d.]+)$")
_IFACE_RE = re.compile(r"^\d+-[\d.]+:\d+\.\d+$|^usb\d+:\d+\.\d+$")

BT_VENDORS = {
    0x8087: "Intel",
    0x0A5C: "Broadcom",
    0x0CF3: "Qualcomm Atheros",
    0x0BDA: "Realtek",
    0x0489: "Foxconn / Hon Hai",
    0x13D3: "IMC Networks (AzureWave)",
    0x04CA: "Lite-On",
    0x0E8D: "MediaTek",
    0x0930: "Toshiba",
    0x05AC: "Apple",
    0x0A12: "Cambridge Silicon Radio",
    0x413C: "Dell",
}


def _controller(tree: Tree, rel: str) -> str:
    """PCI address of the USB controller a device or root hub sits under ("" if not on PCI)."""
    last = ""
    for comp in (tree.realpath(rel) or "").split("/"):
        if pci.parse_address(comp):
            last = comp.lower()
    return last


def _hex(tree: Tree, rel: str, width: int = 2) -> str:
    value = tree.read_hex(rel)
    return "" if value is None else f"{value:0{width}x}"


def _ports(tree: Tree, base: str, hub: str, names: list[str]) -> list[dict]:
    """The ports of a root hub: number, what the firmware says (connect_type) and if something is plugged in.

    Nothing about the device itself. Linux runs the ACPI tables, so "not used" is the firmware's own word."""
    out = []
    bus = hub[3:]
    for name in tree.listdir(f"{base}/{hub}/{bus}-0:1.0"):
        m = re.fullmatch(rf"{hub}-port(\d+)", name)
        if m:
            kind = tree.read_text(f"{base}/{hub}/{bus}-0:1.0/{name}/connect_type").strip()
            out.append({"port": int(m[1]), "type": kind if kind in ("hotplug", "hardwired", "not used") else "unknown",
                        "in_use": f"{bus}-{m[1]}" in names})
    return sorted(out, key=lambda p: p["port"])


def collect_usb(tree: Tree, usb_ids: IdDatabase) -> dict:
    base = "/sys/bus/usb/devices"
    names = tree.listdir(base)
    root_hubs, bluetooth, network, devices, all_devices = [], [], [], [], []
    for name in names:
        if not _DEV_RE.match(name):
            continue
        d = f"{base}/{name}"
        vid = tree.read_hex(f"{d}/idVendor")
        pid = tree.read_hex(f"{d}/idProduct")
        if vid is None or pid is None:
            continue
        dev_class = tree.read_hex(f"{d}/bDeviceClass") or 0
        ifaces, iface_text = [], []
        for iname in names:
            if _IFACE_RE.match(iname) and iname.startswith(name + ":"):
                i = f"{base}/{iname}"
                ifaces.append((
                    tree.read_hex(f"{i}/bInterfaceClass") or 0,
                    tree.read_hex(f"{i}/bInterfaceSubClass") or 0,
                    tree.read_hex(f"{i}/bInterfaceProtocol") or 0,
                    tree.readlink_name(f"{i}/driver"),
                ))
                c, sc, pr, drv = ifaces[-1]
                num = tree.read_hex(f"{i}/bInterfaceNumber")
                iface_text.append({"number": num if num is not None else int(iname.rsplit(".", 1)[-1]),
                                   "class": f"{c:02x}/{sc:02x}/{pr:02x}", "driver": drv})
        # The strings come from the device itself: clean_label() drops serial numbers hidden in them (Lenovo "8S")
        product = clean_label(tree.read_text(f"{d}/product")) or usb_ids.device(vid, pid)
        manufacturer = clean_label(tree.read_text(f"{d}/manufacturer")) or usb_ids.vendor(vid)
        entry = {
            "bus_port": name,
            "ids": f"{vid:04x}:{pid:04x}",
            "name": " ".join(f"{manufacturer} {product}".split()),
            "speed_mbps": tree.read_text(f"{d}/speed"),
            "controller": _controller(tree, d),
        }
        if name.startswith("usb"):
            entry["ports"] = tree.read_int(f"{d}/maxchild") or 0
            entry["usb_version"] = tree.read_text(f"{d}/version").strip()
            entry["port_list"] = _ports(tree, base, name, names)
            root_hubs.append(entry)
            continue
        # Everything a driver's personality can match on (Apple's USB matching uses bcdDevice too)
        entry["detail"] = {
            "bcd_device": _hex(tree, f"{d}/bcdDevice", 4),
            "usb_version": tree.read_text(f"{d}/version").strip(),
            "class": f"{dev_class:02x}/{_hex(tree, f'{d}/bDeviceSubClass') or '00'}/"
                     f"{_hex(tree, f'{d}/bDeviceProtocol') or '00'}",
            "interfaces": iface_text,
        }
        all_devices.append(entry)
        is_bt = (dev_class == 0xE0 and (tree.read_hex(f"{d}/bDeviceSubClass") or 0) == 0x01) or any(
            c == 0xE0 and s == 0x01 and p == 0x01 for c, s, p, _ in ifaces
        )
        is_net = any(c == 0x02 and s in (0x06, 0x0D) for c, s, _, _ in ifaces) or any(
            drv in ("r8152", "ax88179_178a", "asix", "cdc_ether", "cdc_ncm", "rndis_host", "smsc95xx", "lan78xx",
                    "aqc111") for _, _, _, drv in ifaces
        )
        if is_bt:
            entry["vendor_label"] = BT_VENDORS.get(vid, manufacturer or f"vendor {vid:04x}")
            entry["driver"] = next((drv for _, _, _, drv in ifaces if drv), "")
            bluetooth.append(entry)
        elif is_net:
            entry["driver"] = next((drv for _, _, _, drv in ifaces if drv), "")
            network.append(entry)
        else:
            devices.append(entry)
    return {
        "root_hubs": root_hubs,
        "bluetooth": bluetooth,
        "network": network,
        "other_device_count": len(devices),
        "devices": all_devices,
        "available": bool(names),
    }
