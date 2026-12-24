"""Finto PC fisso con i7-6700K (Skylake, 06_5E), scheda madre Z170, HD 530 e una
Radeon RX 580/570/590 o RX 580 2048SP, per i test di hwprobe (A30, 24/12).

Usa il costruttore ``Machine`` di ``tests/hwprobe_fixtures.py``.  I nomi dei
dispositivi sono quelli di pci.ids.  Nessun dato di un PC vero: modello della
scheda madre, sottosistemi e dischi sono inventati ma plausibili.
"""

from __future__ import annotations

import copy
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
TESTS = os.path.join(REPO, "tests")
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

import hwprobe_fixtures as fx  # noqa: E402

PCI_IDS = copy.deepcopy(fx.PCI_IDS)
PCI_IDS[0x8086][1].update({
    0x191F: "Xeon E3-1200 v5/E3-1500 v5/6th Gen Core Processor Host Bridge/DRAM Registers",
    0x1912: "HD Graphics 530",
    0xA12F: "100 Series/C230 Series Chipset Family USB 3.0 xHCI Controller",
    0xA102: "Q170/Q150/B150/H170/H110/Z170/CM236 Chipset SATA Controller [AHCI Mode]",
    0xA145: "Z170 Chipset LPC/eSPI Controller",
    0xA144: "H170 Chipset LPC/eSPI Controller",
    0xA170: "100 Series/C230 Series Chipset Family HD Audio Controller",
    0xA110: "100 Series/C230 Series Chipset Family PCI Express Root Port #1",
    0x15B8: "Ethernet Connection (2) I219-V",
})
PCI_IDS[0x1002][1].update({
    0x6FDF: "Polaris 20 XL [Radeon RX 580 2048SP]",
})

# (device id, revision, sottosistema, BAR in MB) delle schede provate.
# Revisioni da pci.ids/Linux: E7 = RX 580, EF = RX 570 (e 580 2048SP), E1 = RX 590.
CARDS = {
    "rx580-8gb": (0x67DF, 0xE7, (0x1DA2, 0xE366), 256),   # Sapphire Nitro+ RX 580 8 GB
    "rx580-4gb": (0x67DF, 0xE7, (0x1462, 0x3418), 256),   # MSI Armor RX 580 4 GB
    "rx570-4gb": (0x67DF, 0xEF, (0x1DA2, 0xE343), 256),   # Sapphire Pulse RX 570 4 GB
    "rx570-8gb": (0x67DF, 0xEF, (0x1458, 0x22FC), 256),   # Gigabyte RX 570 8 GB
    "rx590":     (0x67DF, 0xE1, (0x1DA2, 0xE366), 256),   # RX 590 (Polaris 30)
    "rx580-2048sp": (0x6FDF, 0xEF, (0x1DA2, 0xE387), 256),  # RX 580 2048SP (Polaris 20 XL)
}


def build_desktop_z170(root: str, card: str = "rx580-8gb", igpu: bool = True, chipset: int = 0xA145,
                       codec: tuple[int, str] = (0x10EC0900, "ALC1150"), cfg_lock: bool = True,
                       ram_mb: int = 16000) -> fx.Machine:
    """i7-6700K su Z170 (o H170 con ``chipset=0xA144``), HD 530 (spenta nel BIOS con ``igpu=False``),
    RX 580/570 nello slot x16, I219-V, ALC1150, un SSD SATA."""
    did, rev, subsys, _bar = CARDS[card]
    m = fx.Machine(root)
    m.pci_ids(PCI_IDS)
    m.cpu("GenuineIntel", 6, 0x5E, 3, "Intel(R) Core(TM) i7-6700K CPU @ 4.00GHz", cores=4, threads=8)
    m.meminfo(ram_mb)
    m.msr(cfg_lock=cfg_lock)
    m.efi(secure_boot=False)
    m.pci_root()
    m.pci("00:00.0", 0x8086, 0x191F, 0x060000)
    m.pci("00:01.0", 0x8086, 0x1901, 0x060400, driver="pcieport")
    if igpu:
        # Monitor sulla RX: la HD 530 c'è (multi-monitor dell'iGPU attivo) ma non è la scheda d'avvio.
        m.pci("00:02.0", 0x8086, 0x1912, 0x030000, driver="i915", boot_vga=False, revision=0x06)
    m.pci("00:14.0", 0x8086, 0xA12F, 0x0C0330, driver="xhci_hcd")
    m.pci("00:17.0", 0x8086, 0xA102, 0x010601, driver="ahci")
    m.pci("00:1c.0", 0x8086, 0xA110, 0x060400, driver="pcieport")
    m.pci("00:1f.0", 0x8086, chipset, 0x060100)
    m.pci("00:1f.3", 0x8086, 0xA170, 0x040300, driver="snd_hda_intel", subsys=(0x1043, 0x8698))
    m.pci("00:1f.6", 0x8086, 0x15B8, 0x020000, driver="e1000e")
    m.pci("01:00.0", 0x1002, did, 0x030000, parent="00:01.0", driver="amdgpu", boot_vga=True,
          subsys=subsys, revision=rev, acpi_path="\\_SB_.PCI0.PEG0.PEGP")
    m.pci("01:00.1", 0x1002, 0xAAF0, 0x040300, parent="00:01.0", driver="snd_hda_intel")
    m.net_iface("eth0", "00:1f.6")
    # L'audio HDMI della RX si registra per primo (card0), come nel fisso Z390 dei test.
    m.codec(0, 0, 0x1002AA01, "R6xx HDMI", "ATI", "01:00.1")
    m.codec(1, 0, codec[0], codec[1], "Realtek", "00:1f.3", subsystem_id=0x10438698)
    if igpu:
        m.codec(1, 2, 0x80862809, "Skylake HDMI", "Intel", "00:1f.3")
    m.disk_sata("sda", "00:17.0", "Samsung SSD 850 EVO 250GB", 250)
    m.dmi(sys_vendor="System manufacturer", product_name="System Product Name", product_version="System Version",
          board_vendor="ASUSTeK COMPUTER INC.", board_name="Z170-A", chassis_type=3,
          bios_vendor="American Megatrends Inc.", bios_version="3802", bios_date="03/15/2018")
    m.acpi_tables("DSDT", "FACP", "APIC", "SSDT1", "HPET")
    m.acpi_device("PNP0C0C:00", "PNP0C0C", "\\_SB_.PWRB")
    return m


def hackmate_profile_z170(card: str = "rx580-8gb", igpu: bool = True) -> dict:
    """Il profilo che la scansione Linux di HackMate (hardware.py, letto il 24/12) dà su questo PC.

    * 1912 non è in INTEL_GENERATIONS: la generazione viene dal nome (``i7-6700K`` → 6, «Skylake»);
      ``oc_platform`` lo riempie ``_oc_platform_for`` (Skylake).
    * lspci: la RX ha «Radeon RX» nel nome, quindi è la dGPU AMD accanto alla HD 530.
    * audio: legge card0/codec#0, cioè l'HDMI della RX (lo corregge reconcile).
    """
    did = CARDS[card][0]
    amd_name = ("Advanced Micro Devices, Inc. [AMD/ATI] " +
                PCI_IDS[0x1002][1][did])
    p = {
        "cpu_name": "Intel(R) Core(TM) i7-6700K CPU @ 4.00GHz", "cpu_vendor": "genuineintel",
        "cpu_codename": "Skylake", "cpu_generation": 6, "core_count": 4, "thread_count": 8,
        "gpu_name": "Intel Corporation HD Graphics 530", "gpu_vendor": "intel",
        "gpu_device_id": "8086:1912", "gpu_pci_device": 2, "gpu_pci_function": 0,
        "dgpu_name": amd_name, "dgpu_vendor": "amd", "dgpu_device_id": f"1002:{did:04x}",
        "audio_name": "Intel Corporation 100 Series/C230 Series Chipset Family HD Audio Controller",
        "audio_codec": "ATI R6xx HDMI", "audio_pci_device": 31, "audio_pci_function": 3,
        "ethernet_name": "Intel Corporation Ethernet Connection (2) I219-V", "ethernet_chipset": "i219",
        "ethernet_pci_device": 31, "ethernet_pci_function": 6,
        "wifi_name": "", "wifi_chipset": "", "wifi_pci_device": -1, "wifi_pci_function": -1,
        "platform": "desktop", "has_touchpad": False, "touchpad_type": "n/a", "has_thunderbolt": False,
        "nvme_present": False, "nvme_pci_device": -1, "nvme_pci_function": -1,
        "smbios_model": "iMac17,1", "oc_platform": "Skylake", "resizable_bar": False, "cpu_brand": "Core",
        "board_vendor": "asustek computer inc.", "board_name": "z170-a", "chipset": "Z170",
        "virtual_machine": "", "raw_pci": [],
    }
    if not igpu:
        # HD 530 spenta nel BIOS: per HackMate la RX diventa la scheda principale.
        p.update(gpu_name=amd_name, gpu_vendor="amd", gpu_device_id=f"1002:{did:04x}",
                 gpu_pci_device=-1, gpu_pci_function=-1, dgpu_name="", dgpu_vendor="", dgpu_device_id="")
    return p
