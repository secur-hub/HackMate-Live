"""Finto PC fisso con i7-4770 (Haswell, 06_3C) su una MSI B85 (MS-7817), grafica del processore spenta nel BIOS e una
Radeon RX 570: rete Realtek RTL8111, audio Realtek ALC887, quattro dischi SATA.

Usa il costruttore ``Machine`` di ``tests/hwprobe_fixtures.py``. I codici sono quelli letti da un rapporto hardware;
nomi e capacità dei dischi sono inventati, niente numeri di serie.
"""

from __future__ import annotations

import copy

import hwprobe_fixtures as fx

PCI_IDS = copy.deepcopy(fx.PCI_IDS)
PCI_IDS[0x8086][1].update({
    0x0C00: "4th Gen Core Processor DRAM Controller",
    0x0C01: "Xeon E3-1200 v3/4th Gen Core Processor PCI Express x16 Controller",
    0x8C31: "8 Series/C220 Series Chipset Family USB xHCI",
    0x8C2D: "8 Series/C220 Series Chipset Family USB EHCI #2",
    0x8C26: "8 Series/C220 Series Chipset Family USB EHCI #1",
    0x8C20: "8 Series/C220 Series Chipset High Definition Audio Controller",
    0x8C14: "8 Series/C220 Series Chipset Family PCI Express Root Port #3",
    0x8C50: "B85 Express LPC Controller",
    0x8C02: "8 Series/C220 Series Chipset Family 6-port SATA Controller 1 [AHCI mode]",
})


def build_b85(root: str, ethernet: bool = True, sound: bool = True, chassis: int = 3) -> fx.Machine:
    m = fx.Machine(root)
    m.pci_ids(PCI_IDS)
    m.cpu("GenuineIntel", 6, 0x3C, 3, "Intel(R) Core(TM) i7-4770 CPU @ 3.40GHz", cores=4, threads=8,
          flags=fx.INTEL_FLAGS + " constant_tsc nonstop_tsc")
    m.meminfo(16000)
    m.efi(secure_boot=False)
    m.pci_root()
    m.pci("00:00.0", 0x8086, 0x0C00, 0x060000)
    m.pci("00:01.0", 0x8086, 0x0C01, 0x060400, driver="pcieport")
    m.pci("00:14.0", 0x8086, 0x8C31, 0x0C0330, driver="xhci_hcd")
    m.pci("00:1a.0", 0x8086, 0x8C2D, 0x0C0320, driver="ehci-pci")
    m.pci("00:1b.0", 0x8086, 0x8C20, 0x040300, driver="snd_hda_intel", subsys=(0x1462, 0xF817))
    m.pci("00:1c.2", 0x8086, 0x8C14, 0x060400, driver="pcieport")
    m.pci("00:1d.0", 0x8086, 0x8C26, 0x0C0320, driver="ehci-pci")
    m.pci("00:1f.0", 0x8086, 0x8C50, 0x060100)
    m.pci("00:1f.2", 0x8086, 0x8C02, 0x010601, driver="ahci")
    m.pci("01:00.0", 0x1002, 0x67DF, 0x030000, parent="00:01.0", driver="amdgpu", boot_vga=True,
          subsys=(0x1043, 0x0519), revision=0xEF, acpi_path="\\_SB_.PCI0.PEG0.PEGP")
    m.pci("01:00.1", 0x1002, 0xAAF0, 0x040300, parent="00:01.0", driver="snd_hda_intel")
    if ethernet:
        m.pci("03:00.0", 0x10EC, 0x8168, 0x020000, parent="00:1c.2", driver="r8169", subsys=(0x1462, 0x7817))
        m.net_iface("eth0", "03:00.0")
    m.codec(0, 0, 0x1002AA01, "R6xx HDMI", "ATI", "01:00.1")
    if sound:
        m.codec(1, 0, 0x10EC0887, "ALC887-VD", "Realtek", "00:1b.0", subsystem_id=0x1462F817)
    for i, gb in enumerate((250, 500, 1000, 1000)):
        m.disk_sata(f"sd{'abcd'[i]}", "00:1f.2", f"Disco di prova {i + 1}", gb)
    m.dmi(sys_vendor="MSI", product_name="MS-7817", product_version="1.0", board_vendor="MSI",
          board_name="B85M-E45 (MS-7817)", chassis_type=chassis)
    return m
