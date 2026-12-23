"""Firmware and platform state: boot mode, Secure Boot, CFG Lock, IOMMU, RAM.

Every value is returned as {"value": ..., "source": ...} so the report can say
where it came from, and "value": None always means "could not be determined",
never "off".
"""

from __future__ import annotations

import struct

from .i18n import F_
from .util import Tree

EFI_GLOBAL_GUID = "8be4df61-93ca-11d2-aa0d-00e098032b8c"
MSR_PKG_CST_CONFIG_CONTROL = 0xE2
CFG_LOCK_BIT = 1 << 15


def _efi_var_byte(tree: Tree, name: str) -> int | None:
    """Value of a one-byte EFI variable read through efivarfs.

    efivarfs prefixes the payload with the 4-byte attribute mask.
    """
    data = tree.read_bytes(f"/sys/firmware/efi/efivars/{name}-{EFI_GLOBAL_GUID}", limit=64)
    if data is None or len(data) < 5:
        return None
    return data[4]


def read_cfg_lock(tree: Tree, cpu: dict) -> dict:
    """CFG Lock = bit 15 of MSR 0xE2 (MSR_PKG_CST_CONFIG_CONTROL), Intel only.

    The read is a plain pread() on /dev/cpu/0/msr: nothing is written.  It
    needs root and the `msr` kernel module.
    """
    if cpu.get("vendor") != "intel":
        return {"value": None, "source": F_("non applicabile (CPU non Intel)")}
    if cpu.get("flags", {}).get("hypervisor"):
        return {"value": None, "source": F_("non letto: macchina virtuale")}
    if not tree.exists("/dev/cpu/0/msr"):
        return {"value": None, "source": F_("/dev/cpu/0/msr assente (modulo msr non caricato)")}
    data = tree.pread("/dev/cpu/0/msr", 8, MSR_PKG_CST_CONFIG_CONTROL)
    if data is None:
        return {"value": None, "source": F_("lettura di MSR 0xE2 non riuscita")}
    value = struct.unpack("<Q", data)[0]
    return {"value": bool(value & CFG_LOCK_BIT), "source": "MSR 0xE2 bit 15", "raw": f"0x{value:x}"}


def collect_firmware(tree: Tree, cpu: dict, acpi: dict) -> dict:
    efi = tree.isdir("/sys/firmware/efi")
    fw: dict = {
        "boot_mode": {
            "value": "uefi" if efi else "legacy",
            "source": F_("/sys/firmware/efi presente") if efi else F_("/sys/firmware/efi assente"),
        },
        "efi_bits": tree.read_int("/sys/firmware/efi/fw_platform_size"),
    }
    if not tree.isdir("/sys/firmware") and not tree.exists("/proc/cpuinfo"):
        # Nothing to look at (empty tree): do not claim "legacy".
        fw["boot_mode"] = {"value": None, "source": F_("/sys/firmware assente")}

    if efi:
        sb = _efi_var_byte(tree, "SecureBoot")
        setup = _efi_var_byte(tree, "SetupMode")
        if sb is None:
            has_vars = bool(tree.listdir("/sys/firmware/efi/efivars"))
            fw["secure_boot"] = {
                "value": None,
                "source": F_("variabile SecureBoot assente") if has_vars else F_("efivarfs non montato"),
            }
        else:
            fw["secure_boot"] = {"value": sb == 1, "source": F_("variabile EFI SecureBoot")}
        fw["setup_mode"] = {"value": None if setup is None else setup == 1, "source": F_("variabile EFI SetupMode")}
    else:
        fw["secure_boot"] = {"value": False if fw["boot_mode"]["value"] == "legacy" else None,
                             "source": F_("avvio Legacy: Secure Boot non attivo")}

    fw["cfg_lock"] = read_cfg_lock(tree, cpu)

    iommu_groups = tree.listdir("/sys/kernel/iommu_groups")
    if acpi.get("has_dmar"):
        fw["vt_d"] = {"value": True, "source": F_("tabella ACPI DMAR presente")}
    elif acpi.get("has_ivrs"):
        fw["vt_d"] = {"value": True, "source": F_("tabella ACPI IVRS presente (AMD-Vi)")}
    elif iommu_groups:
        fw["vt_d"] = {"value": True, "source": "/sys/kernel/iommu_groups"}
    elif acpi.get("tables"):
        fw["vt_d"] = {"value": False, "source": F_("nessuna tabella DMAR/IVRS")}
    else:
        fw["vt_d"] = {"value": None, "source": F_("tabelle ACPI non leggibili")}

    tpm = bool(tree.listdir("/sys/class/tpm")) or bool(acpi.get("has_tpm2"))
    fw["tpm"] = {"value": tpm, "source": F_("/sys/class/tpm o tabella ACPI TPM2")}

    virt = ""
    if cpu.get("flags", {}).get("hypervisor"):
        virt = "hypervisor"
    fw["virtual_machine"] = {"value": bool(virt), "source": F_("flag CPUID hypervisor")}
    return fw


def collect_memory(tree: Tree, dmi: dict) -> dict:
    total_kb = None
    for line in tree.read_text("/proc/meminfo").splitlines():
        if line.startswith("MemTotal:"):
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                total_kb = int(parts[1])
            break
    installed = dmi.get("installed_memory_mb") or 0
    return {
        "usable_mb": total_kb // 1024 if total_kb else None,
        "installed_mb": installed or None,
        "modules": [m for m in dmi.get("memory_devices", []) if m.get("populated")],
        "source": F_("/proc/meminfo + SMBIOS tipo 17") if installed else "/proc/meminfo",
    }


def collect_power(tree: Tree) -> dict:
    """System batteries (not the battery of a wireless mouse or of a USB UPS)."""
    batteries = []
    for name in tree.listdir("/sys/class/power_supply"):
        base = f"/sys/class/power_supply/{name}"
        if tree.read_text(f"{base}/type").lower() != "battery":
            continue
        scope = tree.read_text(f"{base}/scope").lower()
        real = tree.realpath(base)
        if "/usb" in real or "/bluetooth" in real or name.lower().startswith("hid-"):
            origin = "usb"  # HID battery: mouse, keyboard, headset, UPS
        elif "PNP0C0A" in real or "/LNXSYSTM" in real:
            origin = "acpi"
        else:
            origin = "other"
        present = tree.read_text(f"{base}/present")
        batteries.append({
            "name": name,
            "present": present != "0",
            "origin": origin,
            "system": scope != "device" and origin != "usb",
        })
    return {
        "system_batteries": [b for b in batteries if b["system"]],
        "peripheral_batteries": [b for b in batteries if not b["system"]],
        "has_system_battery": any(b["present"] and b["system"] for b in batteries),
        "source": F_("/sys/class/power_supply (type=Battery, esclusi dispositivi HID/USB)"),
    }
