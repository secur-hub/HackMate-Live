"""Classification of PCI devices into the roles HackMate cares about.

Everything here works on class codes and numeric ids from pci.collect_pci();
device names are carried along for display only.
"""

from __future__ import annotations

from . import pci, tables
from .i18n import F_
from .util import Tree


def _vid(dev: dict) -> int:
    return int(dev["vendor_id"], 16)


def _did(dev: dict) -> int:
    return int(dev["device_id"], 16)


def _brief(dev: dict) -> dict:
    return {
        "address": dev["address"],
        "ids": f"{dev['vendor_id']}:{dev['device_id']}",
        "subsystem": f"{dev['subsystem_vendor_id']}:{dev['subsystem_device_id']}".strip(":"),
        "name": pci.display_name(dev),
        "vendor_name": dev.get("vendor_name", ""),
        "device_name": dev.get("device_name", ""),
        "driver": dev.get("driver", ""),
        "acpi_path": dev.get("acpi_path", ""),
        "oc_path": dev.get("oc_path", ""),
        "on_root_bus": pci.on_root_bus(dev),
        "pci_device": dev["device"],
        "pci_function": dev["function"],
    }


# --------------------------------------------------------------------------
# Graphics
# --------------------------------------------------------------------------
def collect_gpus(devices: list[dict], cpu: dict) -> list[dict]:
    gpus = []
    for dev in devices:
        if dev["class_code"] not in (pci.CLASS_VGA, pci.CLASS_3D, pci.CLASS_DISPLAY_OTHER):
            continue
        vid, did = _vid(dev), _did(dev)
        entry = _brief(dev)
        entry["boot_vga"] = dev.get("boot_vga", False)
        rebar = dev["caps"].get("rebar")
        entry["rebar"] = rebar
        if vid == tables.VENDOR_INTEL:
            entry["vendor"] = "intel"
            if dev["domain"] == 0 and dev["bus"] == 0 and dev["device"] == 2 and dev["function"] == 0:
                entry["role"], entry["role_reason"] = "igpu", F_("Intel a 00:02.0 (grafica integrata del processore)")
            else:
                entry["role"], entry["role_reason"] = "dgpu", F_("Intel dietro un bridge PCIe (scheda dedicata Arc/DG)")
        elif vid == tables.VENDOR_NVIDIA:
            entry["vendor"] = "nvidia"
            entry["role"], entry["role_reason"] = "dgpu", F_("NVIDIA: sempre scheda dedicata")
        elif vid == tables.VENDOR_ATI:
            entry["vendor"] = "amd"
            if did in tables.AMD_APU_GPU:
                entry["role"], entry["role_reason"] = "igpu", F_("id PCI di una grafica integrata AMD (APU)")
            elif cpu.get("vendor") == "intel":
                entry["role"], entry["role_reason"] = "dgpu", F_("scheda AMD in un sistema con CPU Intel")
            elif cpu.get("vendor") == "amd" and cpu.get("amd_zen") not in ("", "pre-zen") and not cpu.get("apu"):
                entry["role"], entry["role_reason"] = "dgpu", F_("CPU AMD senza grafica integrata")
            else:
                entry["role"], entry["role_reason"] = "unknown", F_("id non in tabella: integrata o dedicata non "
                                                                    "determinabile")
        elif vid in tables.VIRTUAL_VENDORS:
            entry["vendor"] = "virtual"
            entry["role"], entry["role_reason"] = "virtual", F_("scheda video emulata (macchina virtuale)")
        else:
            entry["vendor"] = "other"
            entry["role"], entry["role_reason"] = "unknown", F_("produttore non gestito")
        gpus.append(entry)
    return gpus


# --------------------------------------------------------------------------
# Network
# --------------------------------------------------------------------------
def collect_network(tree: Tree, devices: list[dict]) -> dict:
    ethernet, wifi = [], []
    wifi_ifaces = _wireless_pci_addresses(tree)
    for dev in devices:
        vid, did = _vid(dev), _did(dev)
        if dev["class_code"] == pci.CLASS_ETHERNET and dev["address"] not in wifi_ifaces:
            entry = _brief(dev)
            key, label = tables.ETHERNET_IDS.get((vid, did), ("", ""))
            entry["chipset"] = key
            entry["label"] = label or (tables.ETHERNET_VENDOR_LABEL.get(vid, "") or entry["name"])
            entry["known_id"] = (vid, did) in tables.ETHERNET_IDS
            entry["virtual"] = vid in tables.VIRTUAL_VENDORS
            ethernet.append(entry)
        elif dev["class_code"] == pci.CLASS_NETWORK_OTHER or dev["address"] in wifi_ifaces:
            entry = _brief(dev)
            key, vendor_label = tables.WIFI_VENDORS.get(vid, ("", ""))
            entry["chipset"] = key
            entry["vendor_label"] = vendor_label or (dev.get("vendor_name") or f"vendor {dev['vendor_id']}")
            entry["known_vendor"] = vid in tables.WIFI_VENDORS
            entry["driver_confirms_wifi"] = dev["address"] in wifi_ifaces
            entry["broadcom_native"] = tables.BROADCOM_NATIVE.get(did, "") if vid == tables.VENDOR_BROADCOM else ""
            wifi.append(entry)

    # Supported chips first, then devices directly on the root bus (onboard
    # NICs of the PCH), then by address: a stable, explainable order.
    ethernet.sort(key=lambda e: (e["virtual"], not e["chipset"], not e["on_root_bus"], e["address"]))
    wifi.sort(key=lambda e: (not e["chipset"], e["address"]))
    return {"ethernet": ethernet, "wifi": wifi, "interfaces": _interfaces(tree)}


def _wireless_pci_addresses(tree: Tree) -> set[str]:
    """PCI addresses of devices whose bound driver registered a wireless PHY."""
    out: set[str] = set()
    for iface in tree.listdir("/sys/class/net"):
        base = f"/sys/class/net/{iface}"
        if not (tree.exists(f"{base}/phy80211") or tree.exists(f"{base}/wireless")):
            continue
        real = tree.realpath(f"{base}/device")
        if real:
            leaf = real.rsplit("/", 1)[-1].lower()
            if pci.parse_address(leaf):
                out.add(leaf)
    return out


def _interfaces(tree: Tree) -> list[dict]:
    out = []
    for iface in tree.listdir("/sys/class/net"):
        if iface == "lo":
            continue
        base = f"/sys/class/net/{iface}"
        real = tree.realpath(f"{base}/device")
        bus = ""
        if real:
            if "/usb" in real:
                bus = "usb"
            elif pci.parse_address(real.rsplit("/", 1)[-1]):
                bus = "pci"
            elif "/virtio" in real:
                bus = "virtio"
        out.append({
            "name": iface,
            "wireless": tree.exists(f"{base}/phy80211") or tree.exists(f"{base}/wireless"),
            "bus": bus,
            "driver": tree.readlink_name(f"{base}/device/driver"),
            "operstate": tree.read_text(f"{base}/operstate"),
            "carrier": tree.read_text(f"{base}/carrier") == "1",
        })
    return out


# --------------------------------------------------------------------------
# Storage controllers
# --------------------------------------------------------------------------
def collect_storage_controllers(devices: list[dict]) -> list[dict]:
    out = []
    for dev in devices:
        base_class = dev["class_code"] >> 8
        if base_class != 0x01:
            continue
        vid, did = _vid(dev), _did(dev)
        entry = _brief(dev)
        entry["domain"] = dev["domain"]
        is_vmd = (vid == tables.VENDOR_INTEL and did in tables.INTEL_VMD) or dev.get("driver") == "vmd"
        if is_vmd:
            kind = "vmd"
        elif dev["class_code"] == pci.CLASS_NVM:
            kind = "nvme"
        elif dev["class_code"] == pci.CLASS_SATA_AHCI:
            kind = "ahci"
        elif dev["class_code"] == pci.CLASS_RAID:
            kind = "raid"
        elif dev["class_code"] == 0x0101:
            kind = "ide"
        elif dev["class_code"] == 0x0107:
            kind = "sas"
        elif dev["class_code"] == 0x0109:
            kind = "ufs"
        else:
            kind = "other"
        entry["kind"] = kind
        entry["intel_rst"] = kind == "raid" and vid == tables.VENDOR_INTEL
        entry["behind_vmd"] = dev["domain"] != 0
        out.append(entry)
    return out


# --------------------------------------------------------------------------
# USB controllers, Thunderbolt, chipset
# --------------------------------------------------------------------------
_USB_PROGIF = {0x00: "UHCI", 0x10: "OHCI", 0x20: "EHCI", 0x30: "xHCI", 0x40: "USB4", 0xFE: "device"}


def collect_usb_controllers(devices: list[dict]) -> list[dict]:
    out = []
    for dev in devices:
        if dev["class_code"] != pci.CLASS_USB:
            continue
        entry = _brief(dev)
        entry["type"] = _USB_PROGIF.get(dev["prog_if"], f"prog-if {dev['prog_if']:#04x}")
        out.append(entry)
    return out


def collect_thunderbolt(tree: Tree, devices: list[dict]) -> dict:
    sources = []
    controllers = []
    for dev in devices:
        vid, did = _vid(dev), _did(dev)
        if vid == tables.VENDOR_INTEL and did in tables.THUNDERBOLT_IDS:
            controllers.append(_brief(dev))
            sources.append(F_("id PCI {vendor}:{device}").format(vendor=dev["vendor_id"], device=dev["device_id"]))
        elif dev["class_code"] == pci.CLASS_USB and dev["prog_if"] == 0x40:
            controllers.append(_brief(dev))
            sources.append(F_("classe PCI USB4 ({address})").format(address=dev["address"]))
    domains = [n for n in tree.listdir("/sys/bus/thunderbolt/devices") if n.startswith("domain")]
    if domains:
        sources.append("/sys/bus/thunderbolt")
    return {"present": bool(controllers or domains), "controllers": controllers, "sources": sorted(set(sources))}


def collect_chipset(devices: list[dict]) -> dict:
    """Intel PCH model from the LPC/eSPI bridge at 00:1f.0.

    The bridge's PCI device id is unique per chipset SKU; pci.ids spells the
    SKU out ("Z390 Chipset LPC/eSPI Controller"), which is far more reliable
    than hoping the motherboard name contains it.
    """
    import re

    for dev in devices:
        if dev["class_code"] != pci.CLASS_ISA_BRIDGE or _vid(dev) != tables.VENDOR_INTEL:
            continue
        if not (dev["domain"] == 0 and dev["bus"] == 0 and dev["device"] == 0x1F and dev["function"] == 0):
            continue
        name = dev.get("device_name", "")
        m = re.match(
            r"^(?:Upgraded )?((?:HM|QM|WM|CM|[ZHBQWCX])\d{2,3})(?: Express)?(?: Chipset)? (?:LPC|eSPI|LPC/eSPI)\b",
            name,
        )
        return {
            "lpc_ids": f"{dev['vendor_id']}:{dev['device_id']}",
            "lpc_name": name,
            "model": m.group(1).upper() if m else "",
            "source": F_("id PCI del controller LPC/eSPI (00:1f.0) + pci.ids") if m else "",
        }
    return {"lpc_ids": "", "lpc_name": "", "model": "", "source": ""}
