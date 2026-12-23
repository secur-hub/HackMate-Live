"""Which kexts (macOS drivers) the stick HackMate builds should carry.

HackMate chooses and downloads the kexts itself; when one download fails, or
when its own detection differs from the hardware, the stick is still written
and nothing tells the user that a part of the computer was left without its
driver.  ``expected()`` lists, from the low-level facts, the kexts the parts
of this computer need; the guide compares the list with the ``EFI/OC/Kexts``
folder of the finished stick (``missing()``) and only reports: it never adds
or changes anything on the stick.

The names are HackMate's own (``kexts.DB``): it stores every kext on the
stick as ``<name>.kext`` whatever the bundle is called upstream.  The rules
follow ``kexts.select_kexts()``.

``expected(facts, profile)`` returns::

    {"items": [{"id", "any_of": [names], "level", "what", "effect"}, ...],
     "hackmate": [names] | None}

``any_of``   one of these is enough (itlwm or AirportItlwm, ...)
``level``    ``warn``: macOS will not start, or cannot be installed, without
             it; ``info``: one device will not work
``hackmate`` everything HackMate itself would select for the corrected
             profile, when its sources are importable
"""

from __future__ import annotations

from . import upstream
from .i18n import _
from .reconcile import reconcile

# HackMate's ethernet_chipset key -> kext (kexts.select_kexts, eth_map)
ETHERNET = {
    "i219": "IntelMausiEthernet", "i218": "IntelMausiEthernet", "i217": "IntelMausiEthernet",
    "i225": "AppleIGC", "i226": "AppleIGC",
    "i211": "AppleIntelI210Ethernet", "i210": "AppleIntelI210Ethernet",
    "e1000e": "AppleIntelE1000e",
    "rtl8111": "RealtekRTL8111", "rtl8168": "RealtekRTL8111",
    "rtl8100": "RealtekRTL8100", "rtl8102": "RealtekRTL8100",
    "rtl8125": "LucyRTL8125Ethernet",
    "rtl8169": "RealtekR1000",
    "ar81xx": "AtherosE2200Ethernet", "ar8151": "AtherosE2200Ethernet", "ar8161": "AtherosE2200Ethernet",
    "ar8031": "AtherosL1eEthernet",
    "bcm5722": "BCM5722D",
}

# Wi-Fi and Bluetooth come as a family, and HackMate lets the user leave the
# built-in card alone: they are reported once, by the two rules below, never
# as "HackMate would also have included ...".
_WIRELESS = {"itlwm", "AirportItlwm", "IntelBluetoothFirmware", "IntelBTPatcher", "IntelBluetoothInjector",
             "BlueToolFixup", "AirportBrcmFixup", "BrcmPatchRAM", "BrcmPatchRAM2", "BrcmPatchRAM3",
             "BrcmFirmwareData", "BrcmFirmwareRepo", "BrcmBluetoothInjector", "ATH9KFixup"}
# Kexts that HackMate-Live itself may put on the stick (hmlaudio: IOAudioHDA for Tahoe), so they are
# not in HackMate's catalogue.
NOT_FROM_HACKMATE = frozenset({"IOAudioHDA"})
WIRELESS_IDS = ("kext-wifi", "kext-bluetooth")


def _item(cid: str, level: str, any_of: list[str], what: str, effect: str) -> dict:
    return {"id": f"kext-{cid}", "level": level, "any_of": any_of, "what": what, "effect": effect}


def expected(facts: dict, profile: dict | None = None) -> dict:
    """The kexts this computer needs on a HackMate stick.  Never raises."""
    facts = facts if isinstance(facts, dict) else {}
    if profile is None:
        try:
            profile, _corrections = reconcile({}, facts)
        except Exception:  # noqa: BLE001
            profile = {}
    items: list[dict] = []
    try:
        _rules(facts, profile, items)
    except Exception:  # noqa: BLE001 - a partial list is still a useful list
        pass
    return {"items": items, "hackmate": upstream.selected_kexts(profile) if profile else None}


def _rules(facts: dict, profile: dict, out: list[dict]) -> None:
    laptop = profile.get("platform") == "laptop"
    out.append(_item("lilu", "warn", ["Lilu"], _("Base di quasi tutti gli altri kext"),
                     _("senza, la maggior parte dei driver non si carica e macOS non si avvia")))
    out.append(_item("smc", "warn", ["VirtualSMC", "FakeSMC"], _("Emulazione del chip SMC dei Mac"),
                     _("senza, macOS non si avvia")))

    gpus = [g for g in facts.get("gpus") or [] if g.get("role") != "virtual"]
    if gpus:
        gpu = next((g for g in gpus if g.get("role") == "dgpu" and g.get("vendor") == "amd"), gpus[0])
        out.append(_item("grafica", "warn", ["WhateverGreen", "NootedRed", "NootRX"],
                         _("Scheda video: {name}").format(name=gpu.get("device_name") or gpu.get("name") or "?"),
                         _("senza, lo schermo può restare nero o senza accelerazione")))

    net = facts.get("network") or {}
    eth = next((e for e in net.get("ethernet") or [] if not e.get("virtual") and e.get("chipset")), None)
    chipset = (eth or {}).get("chipset") or profile.get("ethernet_chipset") or ""
    if chipset in ETHERNET:
        label = (eth or {}).get("label") or profile.get("ethernet_name") or chipset
        out.append(_item("ethernet", "warn", [ETHERNET[chipset]],
                         _("Rete cablata: {name}").format(name=label),
                         _("senza, la presa di rete non funziona e l'installazione di macOS non può scaricare "
                           "i propri file")))

    wifi = ((net.get("wifi") or [{}])[0].get("chipset")) or profile.get("wifi_chipset") or ""
    if wifi == "intel":
        out.append(_item("wifi", "info", ["itlwm", "AirportItlwm"], _("Wi-Fi Intel"),
                         _("senza, il Wi-Fi integrato non funziona in macOS")))
        out.append(_item("bluetooth", "info", ["IntelBluetoothFirmware"], _("Bluetooth Intel"),
                         _("senza, il Bluetooth integrato non funziona in macOS")))
    elif wifi == "broadcom":
        out.append(_item("wifi", "info", ["AirportBrcmFixup"], _("Wi-Fi Broadcom"),
                         _("senza, il Wi-Fi integrato può non funzionare in macOS")))
        out.append(_item("bluetooth", "info", ["BrcmPatchRAM3", "BrcmPatchRAM2", "BrcmPatchRAM"],
                         _("Bluetooth Broadcom"),
                         _("senza, il Bluetooth integrato non funziona in macOS")))

    audio = facts.get("audio") or {}
    codec = audio.get("onboard")
    if codec:
        name = profile.get("audio_codec") or f"{codec.get('vendor', '')} {codec.get('model', '')}".strip()
        # HackMate leaves AppleALC out for a codec it has no layout for.
        if upstream.alc_supported(name) is True:
            out.append(_item("audio", "info", ["AppleALC", "VoodooHDA", "IOAudioHDA"], _("Audio integrato: {name}").format(name=name),
                             _("senza, casse, cuffie e microfono del computer restano muti")))

    if laptop:
        out.append(_item("tastiera", "warn", ["VoodooPS2Controller"], _("Tastiera del portatile"),
                         _("senza, la tastiera integrata (e spesso il touchpad) non risponde: servono tastiera "
                           "e mouse USB")))
        touchpad = str(profile.get("touchpad_type") or "").lower()
        special = ["VoodooRMI"] if touchpad == "rmi" else ["VoodooI2C"] if touchpad.startswith("i2c") else []
        if special:
            out.append(_item("touchpad", "info", special, _("Touchpad del portatile"),
                             _("senza, il touchpad integrato non risponde: serve un mouse USB")))
        if int(profile.get("cpu_generation") or 0) != 1:
            out.append(_item("batteria", "info", ["SMCBatteryManager", "ACPIBatteryManager"],
                             _("Batteria del portatile"),
                             _("senza, macOS non mostra la carica della batteria")))

    if profile.get("nvme_present"):
        out.append(_item("nvme", "info", ["NVMeFix"], _("Disco NVMe"),
                         _("senza, alcuni dischi NVMe consumano di più o sono meno stabili")))
    out.append(_item("usb", "info", ["USBToolBox", "USBInjectAll"], _("Porte USB"),
                     _("senza, alcune porte USB possono non funzionare in macOS")))


def missing(expected_doc: dict, present: list[str], wireless: bool = True) -> dict:
    """Compare ``expected()`` with the kexts found on the stick.

    ``present``   names of the ``*.kext`` folders in ``EFI/OC/Kexts`` (with or
                  without the suffix, any letter case)
    ``wireless``  False when the user told HackMate to leave the built-in
                  Wi-Fi and Bluetooth alone: their kexts are then not expected

    Returns ``{"items": [...missing rules...], "others": [names], "level"}``:
    ``others`` are kexts HackMate itself selects for this computer that no
    rule above covers; ``level`` is ``warn``, ``info`` or ``ok``.
    """
    have = {str(name).lower().removesuffix(".kext") for name in present or []}
    items = []
    covered: set[str] = set(_WIRELESS)
    for item in (expected_doc or {}).get("items") or []:
        names = [str(n) for n in item.get("any_of") or []]
        covered.update(names)
        if not wireless and item.get("id") in WIRELESS_IDS:
            continue
        if names and not any(n.lower() in have for n in names):
            items.append(item)
    others = [n for n in (expected_doc or {}).get("hackmate") or []
              if n not in covered and str(n).lower() not in have]
    if any(i.get("level") == "warn" for i in items):
        level = "warn"
    elif items or others:
        level = "info"
    else:
        level = "ok"
    return {"items": items, "others": others, "level": level}
