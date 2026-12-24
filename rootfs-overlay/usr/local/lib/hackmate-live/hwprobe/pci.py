"""PCI enumeration straight from sysfs.

Every device under /sys/bus/pci/devices is read as numbers: vendor, device,
subsystem, class code, revision, plus the raw configuration space when it is
readable.  The physical topology (which bridges lead to a device) comes from
the sysfs directory nesting and gives the OpenCore device path
(PciRoot(0x0)/Pci(0x1C,0x0)/Pci(0x0,0x0)) without any text scraping.
"""

from __future__ import annotations

import re
import struct

from .i18n import F_
from .pciids import IdDatabase
from .util import Tree

_ADDR_RE = re.compile(r"^([0-9a-fA-F]{4,}):([0-9a-fA-F]{2}):([0-9a-fA-F]{2})\.([0-7])$")
_ROOT_RE = re.compile(r"^pci([0-9a-fA-F]{4,}):([0-9a-fA-F]{2})$")

# class codes (base << 8 | sub)
CLASS_SATA_AHCI = 0x0106
CLASS_RAID = 0x0104
CLASS_NVM = 0x0108
CLASS_ETHERNET = 0x0200
CLASS_NETWORK_OTHER = 0x0280
CLASS_VGA = 0x0300
CLASS_3D = 0x0302
CLASS_DISPLAY_OTHER = 0x0380
CLASS_AUDIO = 0x0401
CLASS_HDA = 0x0403
CLASS_HOST_BRIDGE = 0x0600
CLASS_ISA_BRIDGE = 0x0601
CLASS_PCI_BRIDGE = 0x0604
CLASS_USB = 0x0C03
CLASS_SMBUS = 0x0C05

PCIE_PORT_TYPES = {
    0x0: "endpoint", 0x1: "legacy endpoint", 0x4: "root port", 0x5: "upstream port",
    0x6: "downstream port", 0x7: "pcie-to-pci bridge", 0x8: "pci-to-pcie bridge",
    0x9: "root complex integrated endpoint", 0xA: "root complex event collector",
}


def parse_address(addr: str) -> tuple[int, int, int, int] | None:
    m = _ADDR_RE.match(addr)
    if not m:
        return None
    return int(m.group(1), 16), int(m.group(2), 16), int(m.group(3), 16), int(m.group(4), 16)


def parse_config(config: bytes | None) -> dict:
    """Walk the capability lists of a raw PCI configuration space dump.

    Unprivileged reads return only the first 64 bytes; the extended space
    (>= 0x100) is only there for root.  Whatever is missing is simply absent
    from the result.
    """
    caps: dict = {}
    if not config or len(config) < 0x40:
        return caps
    header_type = config[0x0E] & 0x7F
    caps["header_type"] = header_type
    if header_type == 1 and len(config) > 0x1A:
        caps["secondary_bus"] = config[0x19]
        caps["subordinate_bus"] = config[0x1A]
    status = struct.unpack_from("<H", config, 0x06)[0]
    ids: list[int] = []
    if status & 0x10 and len(config) >= 0x100:
        ptr = config[0x34] & 0xFC
        seen = set()
        while ptr >= 0x40 and ptr not in seen and ptr + 1 < len(config):
            seen.add(ptr)
            cap_id = config[ptr]
            ids.append(cap_id)
            if cap_id == 0x10 and ptr + 0x14 <= len(config):  # PCI Express
                flags = struct.unpack_from("<H", config, ptr + 2)[0]
                link_status = struct.unpack_from("<H", config, ptr + 0x12)[0]
                caps["pcie"] = {
                    "port_type": PCIE_PORT_TYPES.get((flags >> 4) & 0xF, "unknown"),
                    "link_speed": link_status & 0xF,
                    "link_width": (link_status >> 4) & 0x3F,
                }
                # On ports: is the link really up?  IOPCIFamily marks a port "nolink" when Data Link Layer Link
                # Active stays off (STATO 3.8, E8); hot-plug and presence say whether a card is expected behind it.
                if (flags >> 4) & 0xF in (0x4, 0x6) and ptr + 0x1C <= len(config):
                    link_cap = struct.unpack_from("<I", config, ptr + 0x0C)[0]
                    pcie = caps["pcie"]
                    pcie["link_speed_max"] = link_cap & 0xF
                    pcie["link_width_max"] = (link_cap >> 4) & 0x3F
                    pcie["dll_active_reporting"] = bool(link_cap & (1 << 20))
                    pcie["dll_link_active"] = bool(link_status & (1 << 13))
                    if flags & (1 << 8):                    # slot implemented
                        slot_cap = struct.unpack_from("<I", config, ptr + 0x14)[0]
                        slot_status = struct.unpack_from("<H", config, ptr + 0x1A)[0]
                        pcie["hotplug_capable"] = bool(slot_cap & (1 << 6))
                        pcie["presence_detect"] = bool(slot_status & (1 << 6))
            ptr = config[ptr + 1] & 0xFC
    caps["capabilities"] = ids
    ext: list[int] = []
    if len(config) >= 0x104:
        off = 0x100
        seen = set()
        while 0x100 <= off <= len(config) - 4 and off not in seen:
            seen.add(off)
            header = struct.unpack_from("<I", config, off)[0]
            if header in (0, 0xFFFFFFFF):
                break
            cap_id = header & 0xFFFF
            ext.append(cap_id)
            if cap_id == 0x0015 and off + 12 <= len(config):  # Resizable BAR
                cap_reg, ctrl = struct.unpack_from("<II", config, off + 4)
                size_code = (ctrl >> 8) & 0x3F
                caps["rebar"] = {
                    "supported_sizes_mask": cap_reg >> 4,
                    "bar_index": ctrl & 0x7,
                    "current_size_mb": 1 << size_code,  # 2^(code+20) bytes
                }
            off = (header >> 20) & 0xFFC
            if off == 0:
                break
    caps["extended_capabilities"] = ext
    return caps


def collect_pci(tree: Tree, ids: IdDatabase) -> list[dict]:
    devices: list[dict] = []
    base = "/sys/bus/pci/devices"
    for name in tree.listdir(base):
        parsed = parse_address(name)
        if not parsed:
            continue
        domain, bus, dev, fn = parsed
        d = f"{base}/{name}"
        vendor = tree.read_hex(f"{d}/vendor")
        device = tree.read_hex(f"{d}/device")
        klass = tree.read_hex(f"{d}/class")
        if vendor is None or device is None:
            continue
        klass = klass if klass is not None else 0
        config = tree.read_bytes(f"{d}/config", limit=4096)
        caps = parse_config(config)
        real = tree.realpath(d)
        chain = [c for c in real.split("/") if _ADDR_RE.match(c)] if real else []
        root_uid = None
        root_bus = None
        if real:
            for comp in real.split("/"):
                m = _ROOT_RE.match(comp)
                if m:
                    root_bus = int(m.group(2), 16)
                    root_dir = real.split(comp)[0] + comp
                    root_uid = tree.read_text(f"{root_dir}/firmware_node/uid") or None
                    break
        acpi_path = tree.read_text(f"{d}/firmware_node/path")
        entry = {
            "address": name.lower(),
            "domain": domain,
            "bus": bus,
            "device": dev,
            "function": fn,
            "vendor_id": f"{vendor:04x}",
            "device_id": f"{device:04x}",
            "subsystem_vendor_id": _hex4(tree.read_hex(f"{d}/subsystem_vendor")),
            "subsystem_device_id": _hex4(tree.read_hex(f"{d}/subsystem_device")),
            "class": f"{klass & 0xFFFFFF:06x}",
            "class_code": (klass >> 8) & 0xFFFF,
            "prog_if": klass & 0xFF,
            "revision": _hex2(tree.read_hex(f"{d}/revision")),
            "driver": tree.readlink_name(f"{d}/driver"),
            "acpi_path": acpi_path,
            "vendor_name": ids.vendor(vendor),
            "device_name": ids.device(vendor, device),
            "boot_vga": tree.read_text(f"{d}/boot_vga") == "1",
            "chain": [c.lower() for c in chain],
            "parent": chain[-2].lower() if len(chain) >= 2 else "",
            "root_bus": root_bus,
            "root_uid": root_uid,
            "caps": caps,
            "config_bytes_read": len(config) if config else 0,
        }
        devices.append(entry)

    by_addr = {d["address"]: d for d in devices}
    # Fallback topology for trees without directory nesting: match the bus
    # number against the secondary bus of each bridge.
    for d in devices:
        if d["chain"] and d["root_bus"] is not None:
            continue  # real sysfs nesting, rooted at a pciDDDD:BB directory
        chain = [d["address"]]
        current = d
        guard = 0
        while current["bus"] != 0 and guard < 16:
            guard += 1
            parent = None
            for cand in devices:
                if cand["domain"] != current["domain"] or cand is current:
                    continue
                sec = cand["caps"].get("secondary_bus")
                if sec is None:
                    sec = tree.read_int(f"{base}/{cand['address']}/secondary_bus_number")
                if sec is not None and sec == current["bus"] and cand["class_code"] == CLASS_PCI_BRIDGE:
                    parent = cand
                    break
            if not parent:
                chain = []
                break
            chain.insert(0, parent["address"])
            current = parent
        d["chain"] = chain
        d["parent"] = chain[-2] if len(chain) >= 2 else ""
        if chain and d["root_bus"] is None:
            d["root_bus"] = by_addr[chain[0]]["bus"] if chain[0] in by_addr else None

    for d in devices:
        d["oc_path"], d["oc_path_note"] = _oc_path(d, by_addr)
    return devices


def _oc_path(dev: dict, by_addr: dict) -> tuple[str, str]:
    """OpenCore/UEFI device path, e.g. PciRoot(0x0)/Pci(0x1F,0x3)."""
    chain = dev.get("chain") or []
    if not chain:
        return "", F_("topologia non ricostruibile")
    note = ""
    uid = dev.get("root_uid")
    root_num: int | None = None
    if uid is not None:
        try:
            root_num = int(uid, 0)
        except ValueError:
            root_num = None
    if root_num is None:
        if dev["domain"] == 0 and (dev.get("root_bus") in (0, None)):
            root_num = 0
            note = F_("PciRoot(0x0) assunto (bus radice 0)")
        else:
            return "", F_("UID del root bridge ACPI non disponibile")
    parts = [f"PciRoot(0x{root_num:X})"]
    for addr in chain:
        parsed = parse_address(addr)
        if not parsed:
            return "", F_("indirizzo non valido nella catena")
        parts.append(f"Pci(0x{parsed[2]:X},0x{parsed[3]:X})")
    return "/".join(parts), note


def on_root_bus(dev: dict) -> bool:
    """True when (device, function) alone identify the device under PciRoot(0x0).

    HackMate's profile stores only device and function numbers and builds
    PciRoot(0x0)/Pci(dev,fn) from them, which is only correct for devices that
    sit directly on bus 0 of domain 0.
    """
    return dev["domain"] == 0 and dev["bus"] == 0 and len(dev.get("chain") or [dev["address"]]) <= 1


def find(devices: list[dict], class_code: int | None = None, vendor: int | None = None) -> list[dict]:
    out = []
    for d in devices:
        if class_code is not None and d["class_code"] != class_code:
            continue
        if vendor is not None and int(d["vendor_id"], 16) != vendor:
            continue
        out.append(d)
    return out


def display_name(dev: dict) -> str:
    """"Vendor Device" as lspci prints it, falling back to numeric ids."""
    vendor = dev.get("vendor_name") or f"Vendor {dev['vendor_id']}"
    device = dev.get("device_name") or f"Device {dev['device_id']}"
    return f"{vendor} {device}"


def _hex4(value: int | None) -> str:
    return "" if value is None else f"{value & 0xFFFF:04x}"


def _hex2(value: int | None) -> str:
    return "" if value is None else f"{value & 0xFF:02x}"
