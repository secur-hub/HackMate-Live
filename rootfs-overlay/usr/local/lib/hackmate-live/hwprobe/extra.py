"""Hardware facts that no decision of the probe needs yet, but that driver work on a real PC asks for.

Radios and their switches (rfkill), sleep states, the clock source and the processor's TSC flags, I2C and HID
devices, backlight, power supplies.  The list comes from what the Latitude 5285 research asked of the owner
(STATO-DEI-LAVORI.md 3.8): having it in the report saves a second trip with a shell.

Nothing here identifies the computer: no serial numbers (power_supply/serial_number is never read), no HID_UNIQ
(a Bluetooth device's address), no HID_PHYS, and every name read from a device goes through clean_label().
"""

from __future__ import annotations

from .util import Tree, clean_label

# The /proc/cpuinfo flags that say how far the TSC can be trusted, and whether the processor has HWP
TSC_FLAGS = ("tsc", "constant_tsc", "nonstop_tsc", "tsc_known_freq", "tsc_adjust", "tsc_reliable", "rdtscp",
             "hwp", "hwp_notify", "hwp_epp", "hwp_act_window")
_SUPPLY_FIELDS = ("type", "scope", "technology", "manufacturer", "model_name", "online", "present")


def _rfkill(tree: Tree) -> list[dict]:
    out = []
    for name in tree.listdir("/sys/class/rfkill"):
        base = f"/sys/class/rfkill/{name}"
        out.append({"name": clean_label(tree.read_text(f"{base}/name")), "type": tree.read_text(f"{base}/type"),
                    "soft_blocked": tree.read_text(f"{base}/soft") == "1",
                    "hard_blocked": tree.read_text(f"{base}/hard") == "1"})
    return out


def _cpu_flags(tree: Tree) -> list[str]:
    for line in tree.read_text("/proc/cpuinfo").splitlines():
        if line.startswith("flags"):
            have = set(line.partition(":")[2].split())
            return [f for f in TSC_FLAGS if f in have]
    return []


def _i2c(tree: Tree) -> list[dict]:
    out = []
    for name in tree.listdir("/sys/bus/i2c/devices"):
        base = f"/sys/bus/i2c/devices/{name}"
        if name.startswith("i2c-"):
            continue                                   # the adapters themselves
        out.append({"name": name, "device": clean_label(tree.read_text(f"{base}/name")),
                    "driver": tree.readlink_name(f"{base}/driver"),
                    "acpi_path": tree.read_text(f"{base}/firmware_node/path")})
    return out


def _hid(tree: Tree) -> list[dict]:
    out = []
    for name in tree.listdir("/sys/bus/hid/devices"):
        base = f"/sys/bus/hid/devices/{name}"
        fields = {}
        for line in tree.read_text(f"{base}/uevent").splitlines():
            key, sep, value = line.partition("=")
            if sep:
                fields[key] = value
        descriptor = tree.read_bytes(f"{base}/report_descriptor", limit=65536)
        # HID_UNIQ (a Bluetooth address or a serial number) and HID_PHYS are left out on purpose
        out.append({"name": name, "id": fields.get("HID_ID", ""), "device": clean_label(fields.get("HID_NAME", "")),
                    "driver": fields.get("DRIVER", "") or tree.readlink_name(f"{base}/driver"),
                    "descriptor_bytes": len(descriptor) if descriptor else 0})
    return out


def _backlight(tree: Tree) -> list[dict]:
    out = []
    for name in tree.listdir("/sys/class/backlight"):
        base = f"/sys/class/backlight/{name}"
        out.append({"name": name, "type": tree.read_text(f"{base}/type"),
                    "max_brightness": tree.read_int(f"{base}/max_brightness"),
                    "brightness": tree.read_int(f"{base}/brightness")})
    return out


def _supplies(tree: Tree) -> list[dict]:
    out = []
    for name in tree.listdir("/sys/class/power_supply"):
        base = f"/sys/class/power_supply/{name}"
        entry = {"name": name}
        for field in _SUPPLY_FIELDS:
            value = tree.read_text(f"{base}/{field}")
            if value:
                entry[field] = clean_label(value) if field in ("manufacturer", "model_name") else value
        out.append(entry)
    return out


def collect_extra(tree: Tree) -> dict:
    return {
        "rfkill": _rfkill(tree),
        "sleep": {"mem_sleep": tree.read_text("/sys/power/mem_sleep"), "state": tree.read_text("/sys/power/state"),
                  "acpi_pm_profile": tree.read_text("/sys/firmware/acpi/pm_profile")},
        "clocksource": {
            "current": tree.read_text("/sys/devices/system/clocksource/clocksource0/current_clocksource"),
            "available": tree.read_text("/sys/devices/system/clocksource/clocksource0/available_clocksource"),
        },
        "cpu_flags": _cpu_flags(tree),
        "i2c": _i2c(tree),
        "hid": _hid(tree),
        "backlight": _backlight(tree),
        "power_supplies": _supplies(tree),
    }


__all__ = ["TSC_FLAGS", "collect_extra"]
