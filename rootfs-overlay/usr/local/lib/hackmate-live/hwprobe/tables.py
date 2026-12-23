"""Numeric id tables.

Sources are noted per table.  Entries are limited to ids the author could
attribute with confidence; an id that is missing here simply yields "unknown"
(and HackMate's own value is left alone), which is the safe direction.
"""

from __future__ import annotations

from .i18n import F_

# --- PCI vendors -----------------------------------------------------------
VENDOR_INTEL = 0x8086
VENDOR_AMD = 0x1022
VENDOR_ATI = 0x1002
VENDOR_NVIDIA = 0x10DE
VENDOR_REALTEK = 0x10EC
VENDOR_BROADCOM = 0x14E4
VENDOR_ATHEROS = 0x168C
VENDOR_QUALCOMM = 0x17CB
VENDOR_MEDIATEK = 0x14C3
VENDOR_RALINK = 0x1814
VENDOR_KILLER = 0x1969       # Qualcomm Atheros / Attansic ethernet
VENDOR_AQUANTIA = 0x1D6A
VENDOR_MARVELL = 0x11AB

# Emulated / paravirtual hardware (QEMU, VMware, VirtualBox, Hyper-V, virtio)
VIRTUAL_VENDORS = {0x1234, 0x1AF4, 0x1B36, 0x15AD, 0x80EE, 0x1414, 0x1AB8, 0x5853}

# --- Ethernet --------------------------------------------------------------
# value = (HackMate ethernet_chipset key, display label)
# Keys are the ones consumed by HackMate's kext selection (kexts.py eth_map).
# Intel ids: Linux e1000e (hw.h), igb (e1000_hw.h), igc (igc_hw.h).
_I219 = {
    0x156F, 0x1570, 0x15B7, 0x15B8, 0x15B9, 0x15D7, 0x15D8, 0x15E3, 0x15D6,
    0x15BD, 0x15BE, 0x15BB, 0x15BC, 0x15DF, 0x15E0, 0x15E1, 0x15E2,
    0x0D4E, 0x0D4F, 0x0D4C, 0x0D4D, 0x0D53, 0x0D55,
    0x15FB, 0x15FC, 0x15F9, 0x15FA, 0x15F4, 0x15F5,
    0x1A1E, 0x1A1F, 0x1A1C, 0x1A1D,
    0x550A, 0x550B, 0x550C, 0x550D,
}
_I218 = {0x155A, 0x1559, 0x15A0, 0x15A1, 0x15A2, 0x15A3}
_I217 = {0x153A, 0x153B}
_82579 = {0x1502, 0x1503}
_I210 = {0x1533, 0x1536, 0x1537, 0x1538, 0x157B, 0x157C}
_I211 = {0x1539}
_I225 = {0x15F2, 0x15F3, 0x0D9F, 0x3101, 0x5502}
_I226 = {0x125B, 0x125C, 0x125D, 0x3102, 0x5503}

ETHERNET_IDS: dict[tuple[int, int], tuple[str, str]] = {}
for _id in _I219:
    ETHERNET_IDS[(VENDOR_INTEL, _id)] = ("i219", "Intel I219")
for _id in _I218:
    ETHERNET_IDS[(VENDOR_INTEL, _id)] = ("i218", "Intel I218")
for _id in _I217:
    ETHERNET_IDS[(VENDOR_INTEL, _id)] = ("i217", "Intel I217")
for _id in _82579:
    # Same macOS driver (IntelMausi) as I217/I218/I219; HackMate has no
    # dedicated key, "i217" selects that driver.
    ETHERNET_IDS[(VENDOR_INTEL, _id)] = ("i217", "Intel 82579")
for _id in _I210:
    ETHERNET_IDS[(VENDOR_INTEL, _id)] = ("i210", "Intel I210")
for _id in _I211:
    ETHERNET_IDS[(VENDOR_INTEL, _id)] = ("i211", "Intel I211")
for _id in _I225:
    ETHERNET_IDS[(VENDOR_INTEL, _id)] = ("i225", "Intel I225 (2.5GbE)")
for _id in _I226:
    ETHERNET_IDS[(VENDOR_INTEL, _id)] = ("i226", "Intel I226 (2.5GbE)")
ETHERNET_IDS[(VENDOR_INTEL, 0x10D3)] = ("e1000e", "Intel 82574L")

# Realtek ids: Linux r8169 (rtl8169_pci_tbl)
ETHERNET_IDS.update({
    (VENDOR_REALTEK, 0x8168): ("rtl8111", "Realtek RTL8111/8168"),
    (VENDOR_REALTEK, 0x8161): ("rtl8111", "Realtek RTL8111/8168"),
    (VENDOR_REALTEK, 0x2600): ("rtl8111", "Killer E2600 (Realtek RTL8168)"),
    (VENDOR_REALTEK, 0x8136): ("rtl8100", "Realtek RTL810x Fast Ethernet"),
    (VENDOR_REALTEK, 0x8169): ("rtl8169", "Realtek RTL8169"),
    (VENDOR_REALTEK, 0x8167): ("rtl8169", "Realtek RTL8169SC"),
    (VENDOR_REALTEK, 0x8125): ("rtl8125", "Realtek RTL8125 (2.5GbE)"),
    (VENDOR_REALTEK, 0x3000): ("rtl8125", "Killer E3000 (Realtek RTL8125)"),
    # no HackMate key: reported, profile left as HackMate set it
    (VENDOR_REALTEK, 0x8126): ("", "Realtek RTL8126 (5GbE)"),
    (VENDOR_REALTEK, 0x5000): ("", "Killer E5000 (Realtek RTL8126)"),
})
# Qualcomm Atheros "alx" family (Linux alx driver ids) -> AtherosE2200Ethernet
ETHERNET_IDS.update({
    (VENDOR_KILLER, 0x1091): ("ar81xx", "Atheros AR8161"),
    (VENDOR_KILLER, 0x1090): ("ar81xx", "Atheros AR8162"),
    (VENDOR_KILLER, 0x10A1): ("ar81xx", "Atheros AR8171"),
    (VENDOR_KILLER, 0x10A0): ("ar81xx", "Atheros AR8172"),
    (VENDOR_KILLER, 0xE091): ("ar81xx", "Killer E2200"),
    (VENDOR_KILLER, 0xE0A1): ("ar81xx", "Killer E2400"),
    (VENDOR_KILLER, 0xE0B1): ("ar81xx", "Killer E2500"),
})
ETHERNET_IDS[(VENDOR_BROADCOM, 0x165A)] = ("bcm5722", "Broadcom BCM5722")

# Vendors for which a missing id still tells the family (label only)
ETHERNET_VENDOR_LABEL = {
    VENDOR_INTEL: "Intel",
    VENDOR_REALTEK: "Realtek",
    VENDOR_BROADCOM: "Broadcom",
    VENDOR_KILLER: "Qualcomm Atheros / Killer",
    VENDOR_AQUANTIA: "Aquantia / Marvell AQtion",
    VENDOR_MARVELL: "Marvell",
}

# --- Wi-Fi -----------------------------------------------------------------
# vendor -> (HackMate wifi_chipset value or "", display vendor)
WIFI_VENDORS: dict[int, tuple[str, str]] = {
    VENDOR_INTEL: ("intel", "Intel"),
    VENDOR_BROADCOM: ("broadcom", "Broadcom"),
    VENDOR_ATHEROS: ("atheros", "Qualcomm Atheros"),
    VENDOR_REALTEK: ("realtek", "Realtek"),
    # No HackMate vocabulary for these; none of them has a macOS driver.
    VENDOR_QUALCOMM: ("", "Qualcomm"),
    VENDOR_MEDIATEK: ("", "MediaTek"),
    VENDOR_RALINK: ("", "Ralink / MediaTek"),
}
# Broadcom cards that macOS drives natively up to Monterey (Dortania wireless
# buyers guide); later systems need the root patches HackMate warns about.
BROADCOM_NATIVE = {
    0x43A0: "BCM4360",
    0x43B1: "BCM4352",
    0x43BA: "BCM43602",
    0x4331: "BCM4331",
    0x4353: "BCM43224",
}

# --- Thunderbolt controllers: NHI and bridge ids (Linux thunderbolt/nhi.h,
# include/linux/pci_ids.h).  Presence of any of them means Thunderbolt hardware.
THUNDERBOLT_IDS = {
    0x1513, 0x151A, 0x151B,                      # Light Ridge, Eagle Ridge, Light Peak
    0x1547, 0x1548, 0x1549,                      # Cactus Ridge, Port Ridge
    0x1566, 0x1567, 0x1568, 0x1569,              # Redwood Ridge
    0x156A, 0x156B, 0x156C, 0x156D,              # Falcon Ridge
    0x157D, 0x157E,                              # Win Ridge
    0x1575, 0x1576, 0x1577, 0x1578,              # Alpine Ridge
    0x15BF, 0x15C0, 0x15D2, 0x15D3, 0x15D9, 0x15DA,  # Alpine Ridge LP/C
    0x15E7, 0x15E8, 0x15EA, 0x15EB, 0x15EF,      # Titan Ridge
    0x8A0D, 0x8A17,                              # Ice Lake
    0x9A1B, 0x9A1D, 0x9A1F, 0x9A21,              # Tiger Lake
    0x463E, 0x466D,                              # Alder Lake
    0xA73E, 0xA76D,                              # Raptor Lake
    0x7EC2, 0x7EC3,                              # Meteor Lake / Arrow Lake
}

# --- Intel Volume Management Device (names from pci.ids) -------------------
INTEL_VMD = {0x201D, 0x28C0, 0x467F, 0x4C3D, 0x9A0B, 0xA77F, 0x7D0B, 0xAD0B, 0x09AB}

# --- AMD integrated graphics (APU) device ids (names from pci.ids) ---------
AMD_APU_GPU = {
    0x15D8,  # Picasso / Raven 2
    0x15DD,  # Raven Ridge
    0x1636,  # Renoir
    0x1638,  # Cezanne
    0x164C,  # Lucienne
    0x15E7,  # Barcelo
    0x1681,  # Rembrandt
    0x15BF,  # Phoenix1
    0x15C8,  # Phoenix2
    0x164E,  # Raphael
    0x1506,  # Mendocino
    0x13C0,  # Granite Ridge
    0x150E,  # Strix
    0x1114,  # Krackan
    0x1900,  # HawkPoint1
    0x1901,  # HawkPoint2
    0x9874,  # Wani (Carrizo/Bristol Ridge)
    0x98E4,  # Stoney
}

# --- HD Audio --------------------------------------------------------------
# Codec vendors (upper 16 bits of the codec vendor id) that only make digital
# display audio (HDMI/DP) codecs, never the analog onboard one.
HDA_DISPLAY_AUDIO_VENDORS = {0x8086, 0x10DE, 0x1002, 0x1022}
HDA_VENDOR_NAMES = {
    0x10EC: "Realtek",
    0x14F1: "Conexant",
    0x111D: "IDT",
    0x8384: "SigmaTel",
    0x1013: "Cirrus Logic",
    0x1106: "VIA",
    0x11D4: "Analog Devices",
    0x1102: "Creative",
    0x19E5: "Huawei",
    0x1AF4: "QEMU",
    0x8086: "Intel",
    0x10DE: "NVIDIA",
    0x1002: "ATI/AMD",
}
# Realtek codec ids whose model number is not simply the hex id.  From the
# Linux snd-hda-codec-realtek id table (same ids AppleALC keys on).
REALTEK_CODEC_NAMES = {
    0x0899: "ALC898",
    0x0900: "ALC1150",
    0x0867: "ALC891",
    0x0B00: "ALCS1200A",
    0x1168: "ALCS1220A",
}

# --- Storage ---------------------------------------------------------------
# NVMe drives with long-documented macOS problems (Dortania "Anti hardware
# buyers guide").  Matched against the model string the drive reports.
# value = (severity, note)
PROBLEM_NVME = (
    ("PM981", "warn", F_("Samsung PM981/PM981a: noto per causare kernel panic con macOS")),
    ("PM991", "warn", F_("Samsung PM991: noto per causare kernel panic con macOS")),
    ("MZVLB", "warn", F_("Samsung PM981/PM981a (MZVLB…): noto per causare kernel panic con macOS")),
    ("MZALQ", "warn", F_("Samsung PM991 (MZALQ…): noto per causare kernel panic con macOS")),
    ("2200S", "warn", F_("Micron 2200S: noto per causare kernel panic con macOS")),
    ("MTFDHBA", "info", F_("SSD Micron OEM: alcuni modelli (2200S) danno kernel panic con macOS")),
    ("SSDPEKKW", "info", F_("Intel 600p: avvio possibile ma instabile con macOS")),
    ("PC601", "info", F_("SK Hynix PC601: problemi di TRIM segnalati con macOS")),
    ("PC611", "info", F_("SK Hynix PC611: problemi di TRIM segnalati con macOS")),
)

# --- SMBIOS chassis types (DSP0134, table "System Enclosure or Chassis Types")
CHASSIS_NAMES = {
    1: "Other", 2: "Unknown", 3: "Desktop", 4: "Low Profile Desktop", 5: "Pizza Box",
    6: "Mini Tower", 7: "Tower", 8: "Portable", 9: "Laptop", 10: "Notebook",
    11: "Hand Held", 12: "Docking Station", 13: "All in One", 14: "Sub Notebook",
    15: "Space-saving", 16: "Lunch Box", 17: "Main Server Chassis", 18: "Expansion Chassis",
    19: "SubChassis", 20: "Bus Expansion Chassis", 21: "Peripheral Chassis", 22: "RAID Chassis",
    23: "Rack Mount Chassis", 24: "Sealed-case PC", 25: "Multi-system chassis", 26: "Compact PCI",
    27: "Advanced TCA", 28: "Blade", 29: "Blade Enclosure", 30: "Tablet", 31: "Convertible",
    32: "Detachable", 33: "IoT Gateway", 34: "Embedded PC", 35: "Mini PC", 36: "Stick PC",
}
CHASSIS_LAPTOP = {8, 9, 10, 11, 14, 30, 31, 32}
CHASSIS_DESKTOP = {3, 4, 5, 6, 7, 13, 15, 16, 17, 23, 24, 35, 36}

MEMORY_TYPES = {
    0x12: "DDR", 0x13: "DDR2", 0x18: "DDR3", 0x1A: "DDR4", 0x1B: "LPDDR", 0x1C: "LPDDR2",
    0x1D: "LPDDR3", 0x1E: "LPDDR4", 0x22: "DDR5", 0x23: "LPDDR5",
}
