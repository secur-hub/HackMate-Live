"""ACPI: firmware tables and the device namespace as the kernel parsed it.

/sys/firmware/acpi/tables holds the tables exactly as the firmware handed them
over (the cleanest possible ACPI dump: nothing has patched them yet).
/sys/bus/acpi/devices lists every device object with its hardware id (_HID),
compatible ids (_CID, via modalias), namespace path and _STA status.
"""

from __future__ import annotations

from .util import Tree

TABLES_DIR = "/sys/firmware/acpi/tables"
DEVICES_DIR = "/sys/bus/acpi/devices"

# _HID / _CID values of interest
HID_EC = "PNP0C09"
HID_BATTERY = "PNP0C0A"
HID_AC = "ACPI0003"
HID_LID = "PNP0C0D"
HID_AWAC = "ACPI000E"
HID_HPET = "PNP0103"
HID_RTC = ("PNP0B00", "PNP0B01", "PNP0B02")
CID_I2C_HID = ("PNP0C50", "ACPI0C50")
PS2_MOUSE_IDS = ("PNP0F03", "PNP0F0B", "PNP0F0E", "PNP0F12", "PNP0F13", "PNP0F19", "PNP0F1C")
PS2_KEYBOARD_IDS = ("PNP0303", "PNP030B", "PNP0320")


def _status_present(status: str) -> bool | None:
    """_STA bit 0 (present).  None when the device has no _STA (= present)."""
    if not status:
        return None
    try:
        return bool(int(status, 0) & 0x1)
    except ValueError:
        return None


def table_header(data: bytes | None) -> dict | None:
    """The 36-byte header every ACPI table starts with (ACPI 6.5, 5.2.6): it names the firmware without the table."""
    if not data or len(data) < 36 or not data[:4].isalnum():
        return None

    def text(a: int, b: int) -> str:
        return "".join(chr(c) for c in data[a:b] if 32 <= c < 127).rstrip()

    return {"signature": text(0, 4), "length": int.from_bytes(data[4:8], "little"), "revision": data[8],
            "oem_id": text(10, 16), "oem_table_id": text(16, 24),
            "oem_revision": f"{int.from_bytes(data[24:28], 'little'):08x}", "creator_id": text(28, 32),
            "creator_revision": f"{int.from_bytes(data[32:36], 'little'):08x}"}


def collect_acpi(tree: Tree) -> dict:
    tables = []
    for name in tree.listdir(TABLES_DIR):
        if name in ("dynamic", "data"):
            continue
        tables.append(name)
    dynamic = tree.listdir(f"{TABLES_DIR}/dynamic")

    def has_table(*prefixes: str) -> bool:
        return any(t.startswith(prefixes) for t in tables)

    devices = []
    for name in tree.listdir(DEVICES_DIR):
        base = f"{DEVICES_DIR}/{name}"
        hid = tree.read_text(f"{base}/hid")
        if not hid:
            continue
        modalias = tree.read_text(f"{base}/modalias")
        ids = [p for p in modalias.split(":")[1:] if p] if modalias.startswith("acpi:") else []
        if hid not in ids:
            ids.insert(0, hid)
        status = tree.read_text(f"{base}/status")
        devices.append({
            "name": name,
            "hid": hid,
            "ids": ids,
            "path": tree.read_text(f"{base}/path"),
            "uid": tree.read_text(f"{base}/uid"),
            "status": status,
            "present": _status_present(status),
            "driver": tree.readlink_name(f"{base}/physical_node/driver"),
        })

    def with_id(*wanted: str, present_only: bool = True) -> list[dict]:
        out = []
        for dev in devices:
            if present_only and dev["present"] is False:
                continue
            if any(w in dev["ids"] for w in wanted):
                out.append(dev)
        return out

    ecs = with_id(HID_EC)
    batteries = with_id(HID_BATTERY)
    i2c_hid = with_id(*CID_I2C_HID)
    ps2_mice = with_id(*PS2_MOUSE_IDS)
    headers = {}
    for name in tables:
        head = table_header(tree.read_bytes(f"{TABLES_DIR}/{name}", limit=36))
        if head:
            headers[name] = head
    return {
        "available": bool(tables) or bool(devices),
        "table_headers": headers,
        "tables": sorted(tables),
        "dynamic_tables": sorted(dynamic),
        "has_dmar": has_table("DMAR"),
        "has_ivrs": has_table("IVRS"),
        "has_tpm2": has_table("TPM2", "TCPA"),
        "ssdt_count": sum(1 for t in tables if t.startswith("SSDT")),
        "device_count": len(devices),
        "embedded_controllers": [{"path": d["path"], "name": d["path"].rsplit(".", 1)[-1].rstrip("_")} for d in ecs],
        "batteries": [{"path": d["path"], "status": d["status"]} for d in batteries],
        "has_ac_adapter": bool(with_id(HID_AC)),
        "has_lid": bool(with_id(HID_LID)),
        "has_awac": bool(with_id(HID_AWAC)),
        "has_hpet": bool(with_id(HID_HPET)),
        "has_rtc": bool(with_id(*HID_RTC)),
        "i2c_hid_devices": [{"hid": d["hid"], "path": d["path"], "ids": d["ids"]} for d in i2c_hid],
        "ps2_pointing_devices": [{"hid": d["hid"], "path": d["path"], "ids": d["ids"]} for d in ps2_mice],
        "devices": devices,
    }
