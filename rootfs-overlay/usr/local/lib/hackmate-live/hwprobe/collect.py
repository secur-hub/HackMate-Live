"""Run every probe section and assemble the facts dictionary."""

from __future__ import annotations

import os
import time

from . import upstream
from . import acpi, audio, cpu, devices, dmi, extra, firmware, inputdev, pci, storage, usb
from .i18n import F_
from .pciids import PCI_IDS_PATHS, USB_IDS_PATHS, IdDatabase
from .util import Tree, guarded

FACTS_VERSION = 1


def collect(root: str = "/", extra_pci_ids: tuple[str, ...] = ()) -> dict:
    """Collect raw hardware facts from the kernel interfaces under ``root``.

    Never raises: each section is guarded, failures are listed in
    facts["errors"] and the section keeps a neutral default.

    The result does not depend on the language in use: the explanatory
    strings in it ("reason", "source", ...) are marked ``F_()`` and
    translated only where they are shown (see i18n.localize).
    """
    tree = Tree(root)
    errors: list[dict] = []
    if not extra_pci_ids and tree.root == "/":
        # HackMate bundles pci.ids; use it when the system has none.
        extra_pci_ids = (os.path.join(upstream.get_src(), "assets", "data", "pci.ids"),)
    pci_db = IdDatabase(tree, PCI_IDS_PATHS, extra_pci_ids)
    usb_db = IdDatabase(tree, USB_IDS_PATHS)

    facts: dict = {
        "hwprobe_facts": FACTS_VERSION,
        "collected_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "root": tree.root,
        "errors": errors,
    }
    facts["cpu"] = guarded(errors, "cpu", lambda: cpu.collect_cpu(tree), {
        "vendor": "", "name": "", "candidates": [], "oc_accept": [], "flags": {}, "class": "unknown",
        "family": None, "model": None, "stepping": None, "cores": 0, "threads": 0, "microarch": "",
        "amd_zen": "", "apu": False, "signature": "", "source": "",
    })
    pci_devices = guarded(errors, "pci", lambda: pci.collect_pci(tree, pci_db), [])
    facts["pci"] = pci_devices
    facts["pci_ids_database"] = pci_db.source
    facts["dmi"] = guarded(errors, "dmi", lambda: dmi.collect_dmi(tree), {
        "form_factor": "", "chassis_type": None, "chassis_name": "", "memory_devices": [], "processors": [],
        "system_vendor": "", "product_name": "", "board_vendor": "", "board_name": "", "bios_vendor": "",
        "bios_version": "", "bios_date": "", "installed_memory_mb": 0, "product_version": "", "product_family": "",
    })
    facts["acpi"] = guarded(errors, "acpi", lambda: acpi.collect_acpi(tree), {
        "available": False, "tables": [], "dynamic_tables": [], "devices": [], "embedded_controllers": [],
        "batteries": [], "i2c_hid_devices": [], "ps2_pointing_devices": [], "has_dmar": False, "has_ivrs": False,
        "has_tpm2": False, "has_awac": False, "has_hpet": False, "has_rtc": False, "has_lid": False,
        "has_ac_adapter": False, "ssdt_count": 0, "device_count": 0,
    })
    facts["firmware"] = guarded(
        errors, "firmware", lambda: firmware.collect_firmware(tree, facts["cpu"], facts["acpi"]), {
            "boot_mode": {"value": None, "source": ""}, "secure_boot": {"value": None, "source": ""},
            "cfg_lock": {"value": None, "source": ""}, "vt_d": {"value": None, "source": ""},
            "tpm": {"value": None, "source": ""}, "virtual_machine": {"value": False, "source": ""},
        })
    facts["memory"] = guarded(errors, "memory", lambda: firmware.collect_memory(tree, facts["dmi"]),
                              {"usable_mb": None, "installed_mb": None, "modules": [], "source": ""})
    facts["power"] = guarded(errors, "power", lambda: firmware.collect_power(tree),
                             {"system_batteries": [], "has_system_battery": False, "source": ""})
    facts["gpus"] = guarded(errors, "gpus", lambda: devices.collect_gpus(pci_devices, facts["cpu"]), [])
    # NVIDIA Turing (GTX 1660 e sorelle) per NVClean in macOS 27: su quale uscita è il monitor ({} senza la scheda)
    facts["nvidia"] = guarded(errors, "nvidia", lambda: _nvidia(tree.root), {})
    facts["audio"] = guarded(errors, "audio", lambda: audio.collect_audio(tree, pci_devices),
                             {"controllers": [], "codecs": [], "onboard": None, "note": ""})
    facts["network"] = guarded(errors, "network", lambda: devices.collect_network(tree, pci_devices),
                               {"ethernet": [], "wifi": [], "interfaces": []})
    facts["storage"] = {
        "controllers": guarded(errors, "storage.controllers",
                               lambda: devices.collect_storage_controllers(pci_devices), []),
        "disks": guarded(errors, "storage.disks", lambda: storage.collect_disks(tree), []),
    }
    facts["usb"] = guarded(errors, "usb", lambda: usb.collect_usb(tree, usb_db),
                           {"root_hubs": [], "bluetooth": [], "network": [], "other_device_count": 0,
                            "available": False})
    facts["usb"]["controllers"] = guarded(errors, "usb.controllers",
                                          lambda: devices.collect_usb_controllers(pci_devices), [])
    facts["thunderbolt"] = guarded(errors, "thunderbolt", lambda: devices.collect_thunderbolt(tree, pci_devices),
                                   {"present": False, "controllers": [], "sources": []})
    facts["chipset"] = guarded(errors, "chipset", lambda: devices.collect_chipset(pci_devices),
                               {"model": "", "lpc_ids": "", "lpc_name": "", "source": ""})
    facts["input"] = guarded(errors, "input", lambda: inputdev.collect_input(tree, pci_devices, facts["acpi"]),
                             {"touchpad": None, "touchpads": [], "touchscreen": False, "ps2_keyboard": False,
                              "device_count": 0, "source": ""})
    facts["extra"] = guarded(errors, "extra", lambda: extra.collect_extra(tree), {})
    facts["oc_paths"] = guarded(errors, "oc_paths", lambda: _oc_paths(facts), {})
    facts["platform"] = guarded(errors, "platform", lambda: _platform(facts), {
        "form_factor": "", "confidence": "", "reason": "", "conflict": False})
    return facts


def _nvidia(root: str) -> dict:
    # importato qui: «python3 -m hwprobe.nvidia» (per gli script di prova) non deve trovarlo già caricato
    from . import nvidia
    return nvidia.display_output(root)


def _platform(facts: dict) -> dict:
    """laptop / desktop from the SMBIOS chassis type, cross-checked with the battery."""
    form = facts["dmi"].get("form_factor", "")
    chassis = facts["dmi"].get("chassis_name") or F_("sconosciuto")
    battery = facts["power"].get("has_system_battery", False) or bool(facts["acpi"].get("batteries"))
    battery_known = bool(facts["power"].get("system_batteries")) or facts["acpi"].get("available", False)
    namespace = facts["acpi"].get("device_count", 0) > 0
    lid = bool(facts["acpi"].get("has_lid"))
    if form == "laptop":
        if battery or lid:
            # The ACPI battery/lid devices are in the namespace whether or not
            # their drivers are loaded, so this also holds on a minimal kernel.
            if battery:
                reason = F_("tipo di chassis SMBIOS: {chassis}, batteria presente")
            else:
                reason = F_("tipo di chassis SMBIOS: {chassis}, sensore del coperchio presente")
            return {"form_factor": "laptop", "confidence": "alta", "conflict": False, "battery": battery,
                    "reason": reason.format(chassis=chassis)}
        if not namespace:
            return {"form_factor": "laptop", "confidence": "media", "conflict": False, "battery": False,
                    "reason": F_("tipo di chassis SMBIOS: {chassis} (namespace ACPI non leggibile per la "
                                 "conferma)").format(chassis=chassis)}
        # Mini PCs and all-in-ones built on laptop boards often keep the
        # "Notebook" chassis type: without battery or lid, do not insist.
        return {"form_factor": "", "confidence": "", "conflict": True, "battery": False,
                "reason": F_("chassis SMBIOS '{chassis}' ma nel namespace ACPI non ci sono né batteria né sensore "
                             "del coperchio (tipico dei mini PC)").format(chassis=chassis)}
    if form == "desktop":
        if battery:
            # Contradiction (e.g. a laptop whose firmware says "Desktop"):
            # report it and let HackMate's own guess stand.
            return {"form_factor": "", "confidence": "", "conflict": True, "battery": True,
                    "reason": F_("chassis SMBIOS '{chassis}' ma è presente una batteria di "
                                 "sistema").format(chassis=chassis)}
        return {"form_factor": "desktop", "confidence": "alta" if battery_known else "media", "conflict": False,
                "reason": F_("tipo di chassis SMBIOS: {chassis}, nessuna batteria di sistema").format(chassis=chassis),
                "battery": False}
    if battery:
        return {"form_factor": "laptop", "confidence": "media", "conflict": False, "battery": True,
                "reason": F_("chassis SMBIOS non indicativo, batteria di sistema presente")}
    return {"form_factor": "", "confidence": "", "conflict": False, "battery": False,
            "reason": F_("chassis SMBIOS non indicativo e nessuna batteria rilevata")}


def _oc_paths(facts: dict) -> dict:
    """Exact OpenCore device paths of the devices HackMate writes properties for.

    HackMate's profile stores only (device, function) and assumes bus 0; these
    are the full paths, bridges included, for patching DeviceProperties.
    """
    def paths(items) -> list[str]:
        return [i["oc_path"] for i in items if i.get("oc_path")]

    gpus = facts.get("gpus") or []
    onboard = (facts.get("audio") or {}).get("onboard") or {}
    net = facts.get("network") or {}
    ctrls = (facts.get("storage") or {}).get("controllers") or []
    return {
        "igpu": paths(g for g in gpus if g.get("role") == "igpu"),
        "dgpu": paths(g for g in gpus if g.get("role") == "dgpu"),
        "audio": [onboard["controller_oc_path"]] if onboard.get("controller_oc_path") else [],
        "ethernet": paths(e for e in net.get("ethernet") or [] if not e.get("virtual")),
        "wifi": paths(net.get("wifi") or []),
        "nvme": paths(c for c in ctrls if c.get("kind") == "nvme" and not c.get("behind_vmd")),
    }
