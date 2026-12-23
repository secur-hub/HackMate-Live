"""SMBIOS / DMI: sysfs id files plus a parser for the raw structure table.

The raw table (/sys/firmware/dmi/tables/DMI, root only) is decoded for the
structure types that matter here: 0 BIOS, 1 System, 2 Baseboard, 3 Chassis,
4 Processor, 17 Memory Device.  Layouts follow the DMTF SMBIOS reference
specification (DSP0134).  Serial numbers and UUIDs are deliberately not
extracted.
"""

from __future__ import annotations

import struct

from . import tables
from .i18n import F_
from .util import Tree

_ID_FILES = (
    "sys_vendor", "product_name", "product_version", "product_family", "product_sku",
    "board_vendor", "board_name", "board_version",
    "bios_vendor", "bios_version", "bios_date", "bios_release",
    "chassis_vendor", "chassis_type",
)
# Strings OEMs leave in unpopulated fields
_FILLERS = {
    "", "to be filled by o.e.m.", "to be filled by o.e.m", "default string", "system product name",
    "system manufacturer", "not specified", "not applicable", "none", "unknown", "o.e.m.", "oem",
    "system version", "type1productconfigid", "invalid", "n/a", "default", "empty",
}


def clean(value: str) -> str:
    value = (value or "").strip()
    return "" if value.lower() in _FILLERS else value


def parse_table(data: bytes | None) -> list[dict]:
    """Split a raw SMBIOS structure table into {type, handle, data, strings}."""
    out: list[dict] = []
    if not data:
        return out
    pos, size = 0, len(data)
    while pos + 4 <= size:
        stype, length, handle = struct.unpack_from("<BBH", data, pos)
        if length < 4 or pos + length > size:
            break
        formatted = data[pos:pos + length]
        # the string set follows, terminated by a double NUL
        spos = pos + length
        end = data.find(b"\x00\x00", spos)
        if end < 0:
            end = size - 2 if size >= 2 else size
        raw = data[spos:end]
        strings = [s.decode("utf-8", errors="replace").strip() for s in raw.split(b"\x00")] if raw else []
        out.append({"type": stype, "handle": handle, "data": formatted, "strings": strings})
        pos = end + 2
        if stype == 127:
            break
    return out


def _s(struct_: dict, offset: int) -> str:
    data = struct_["data"]
    if offset >= len(data):
        return ""
    idx = data[offset]
    if idx == 0 or idx > len(struct_["strings"]):
        return ""
    return struct_["strings"][idx - 1]


def _memory_device(st: dict) -> dict | None:
    d = st["data"]
    if len(d) < 0x15:
        return None
    size = struct.unpack_from("<H", d, 0x0C)[0]
    if size in (0, 0xFFFF):
        return {"locator": _s(st, 0x10), "size_mb": 0, "populated": False}
    if size == 0x7FFF and len(d) >= 0x20:
        size_mb = struct.unpack_from("<I", d, 0x1C)[0] & 0x7FFFFFFF
    elif size & 0x8000:
        size_mb = (size & 0x7FFF) // 1024
    else:
        size_mb = size
    speed = struct.unpack_from("<H", d, 0x15)[0] if len(d) >= 0x17 else 0
    return {
        "locator": _s(st, 0x10),
        "size_mb": size_mb,
        "populated": True,
        "type": tables.MEMORY_TYPES.get(d[0x12], F_("tipo {code}").format(code=f"{d[0x12]:#04x}")),
        "speed_mhz": speed if speed not in (0, 0xFFFF) else 0,
        "manufacturer": clean(_s(st, 0x17)) if len(d) > 0x17 else "",
        "part_number": clean(_s(st, 0x1A)) if len(d) > 0x1A else "",
    }


def collect_dmi(tree: Tree) -> dict:
    ids = {name: clean(tree.read_text(f"/sys/class/dmi/id/{name}")) for name in _ID_FILES}
    chassis_type = None
    chassis_source = ""
    raw_type = tree.read_text("/sys/class/dmi/id/chassis_type")
    if raw_type.isdigit():
        chassis_type = int(raw_type) & 0x7F  # bit 7 = chassis lock present
        chassis_source = "/sys/class/dmi/id/chassis_type"

    dmi: dict = {
        "system_vendor": ids["sys_vendor"],
        "product_name": ids["product_name"],
        "product_version": ids["product_version"],
        "product_family": ids["product_family"],
        "board_vendor": ids["board_vendor"],
        "board_name": ids["board_name"],
        "bios_vendor": ids["bios_vendor"],
        "bios_version": ids["bios_version"],
        "bios_date": ids["bios_date"],
        "memory_devices": [],
        "processors": [],
        "raw_table": False,
    }

    table = parse_table(tree.read_bytes("/sys/firmware/dmi/tables/DMI"))
    if table:
        dmi["raw_table"] = True
        for st in table:
            d = st["data"]
            if st["type"] == 0:
                dmi["bios_vendor"] = dmi["bios_vendor"] or clean(_s(st, 0x04))
                dmi["bios_version"] = dmi["bios_version"] or clean(_s(st, 0x05))
                dmi["bios_date"] = dmi["bios_date"] or clean(_s(st, 0x08))
                if len(d) > 0x13:
                    dmi["bios_uefi_capable"] = bool(d[0x13] & 0x08)
            elif st["type"] == 1:
                dmi["system_vendor"] = dmi["system_vendor"] or clean(_s(st, 0x04))
                dmi["product_name"] = dmi["product_name"] or clean(_s(st, 0x05))
                dmi["product_version"] = dmi["product_version"] or clean(_s(st, 0x06))
                if len(d) > 0x1A:
                    dmi["product_family"] = dmi["product_family"] or clean(_s(st, 0x1A))
            elif st["type"] == 2:
                dmi["board_vendor"] = dmi["board_vendor"] or clean(_s(st, 0x04))
                dmi["board_name"] = dmi["board_name"] or clean(_s(st, 0x05))
            elif st["type"] == 3 and len(d) > 0x05 and chassis_type is None:
                chassis_type = d[0x05] & 0x7F
                chassis_source = F_("tabella SMBIOS tipo 3")
            elif st["type"] == 4 and len(d) >= 0x10:
                eax = struct.unpack_from("<I", d, 0x08)[0]
                proc = {
                    "socket": _s(st, 0x04),
                    "version": clean(_s(st, 0x10)) if len(d) > 0x10 else "",
                    "cpuid_eax": f"0x{eax:08x}" if eax else "",
                    "populated": bool(d[0x18] & 0x40) if len(d) > 0x18 else True,
                }
                if len(d) > 0x25:
                    proc["cores"], proc["threads"] = d[0x23], d[0x25]
                dmi["processors"].append(proc)
            elif st["type"] == 17:
                mem = _memory_device(st)
                if mem:
                    dmi["memory_devices"].append(mem)

    dmi["chassis_type"] = chassis_type
    dmi["chassis_name"] = tables.CHASSIS_NAMES.get(chassis_type, "") if chassis_type is not None else ""
    dmi["chassis_source"] = chassis_source
    if chassis_type in tables.CHASSIS_LAPTOP:
        dmi["form_factor"] = "laptop"
    elif chassis_type in tables.CHASSIS_DESKTOP:
        dmi["form_factor"] = "desktop"
    else:
        dmi["form_factor"] = ""  # Other / Unknown / exotic: not decisive
    dmi["installed_memory_mb"] = sum(m["size_mb"] for m in dmi["memory_devices"] if m.get("populated"))
    return dmi
