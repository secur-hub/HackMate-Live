"""Synthetic sysfs/procfs trees for the hwprobe tests.

``Machine`` writes just enough of /sys, /proc and /dev into a temporary
directory for ``hwprobe.collect(root=...)`` to see a given PC, laid out the
way the kernel lays it out (nested device directories under /sys/devices,
relative symlinks from /sys/bus and /sys/class), because the probe recovers
the hardware topology from exactly that nesting.

The five ``build_*`` functions describe the reference machines; the
``hackmate_profile_*`` functions return the profile upstream HackMate's Linux
scan produces on such a machine (transcribed from reading hardware.py), which
is what ``hwprobe.reconcile`` has to correct.
"""

from __future__ import annotations

import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
LIB = os.path.join(REPO, "rootfs-overlay", "usr", "local", "lib", "hackmate-live")
if LIB not in sys.path:
    sys.path.insert(0, LIB)

EFI_GUID = "8be4df61-93ca-11d2-aa0d-00e098032b8c"

INTEL_FLAGS = ("fpu vme de pse tsc msr pae mce cx8 apic sep mtrr pge mca cmov pat pse36 clflush dts acpi mmx fxsr "
               "sse sse2 ss ht tm pbe syscall nx pdpe1gb rdtscp lm constant_tsc pni pclmulqdq dtes64 monitor ds_cpl "
               "vmx est tm2 ssse3 sdbg fma cx16 xtpr pdcm pcid sse4_1 sse4_2 x2apic movbe popcnt aes xsave avx f16c "
               "rdrand lahf_lm abm 3dnowprefetch avx2 bmi1 bmi2 erms invpcid rdseed adx smap clflushopt")
AMD_FLAGS = ("fpu vme de pse tsc msr pae mce cx8 apic sep mtrr pge mca cmov pat pse36 clflush mmx fxsr sse sse2 ht "
             "syscall nx mmxext fxsr_opt pdpe1gb rdtscp lm constant_tsc pni pclmulqdq monitor ssse3 fma cx16 sse4_1 "
             "sse4_2 movbe popcnt aes xsave avx f16c rdrand lahf_lm cmp_legacy svm extapic cr8_legacy abm sse4a "
             "avx2 bmi1 bmi2 rdseed adx smap clflushopt sha_ni")

# Device names exactly as they appear in pci.ids (hwdata), for the ids used here.
PCI_IDS = {
    0x8086: ("Intel Corporation", {
        0x5914: "Xeon E3-1200 v6/7th Gen Core Processor Host Bridge/DRAM Registers",
        0x5917: "Kaby Lake-R GT2 [UHD Graphics 620]",
        0x9d2f: "Sunrise Point-LP USB 3.0 xHCI Controller",
        0x9d23: "Sunrise Point-LP SMBus",
        0x9d4e: "Sunrise Point LPC/eSPI Controller",
        0x9d71: "Sunrise Point-LP HD Audio",
        0x9d10: "Sunrise Point-LP PCI Express Root Port #1",
        0x15d8: "Ethernet Connection (4) I219-V",
        0x24fd: "Wireless 8265 / 8275",
        0x3ec2: "8th Gen Core Processor Host Bridge/DRAM Registers",
        0x3e98: "CoffeeLake-S GT2 [UHD Graphics 630]",
        0x3e90: "CoffeeLake-S GT1 [UHD Graphics 610]",
        0x1901: "6th-10th Gen Core Processor PCIe Controller (x16)",
        0xa305: "Z390 Chipset LPC/eSPI Controller",
        0xa303: "H310 Chipset LPC/eSPI Controller",
        0xa348: "300/C240 Series Chipset Family HD Audio",
        0xa352: "300/C240 Series Chipset Family SATA Controller (AHCI)",
        0xa36d: "300/C240 Series Chipset Family USB 3.1 xHCI",
        0xa338: "300/C240 Series Chipset Family PCI Express Root Port #1",
        0x15bc: "Ethernet Connection (7) I219-V",
        0x2822: "SATA Controller (RAID 0/1/5/10) In-box Compatible ID (Desktop RST)",
        0x9a14: "Tiger Lake-UP3/H35 4 cores Host Bridge/DRAM Registers",
        0x9a49: "TigerLake-LP GT2 [Iris Xe Graphics]",
        0x9a0b: "Volume Management Device NVMe RAID Controller",
        0x9a1b: "Tiger Lake-LP Thunderbolt 4 NHI #0",
        0x9a13: "Tiger Lake-LP Thunderbolt 4 USB Controller",
        0xa082: "500 Series Chipset Family On-Package eSPI Controller",
        0xa0a3: "500 Series Chipset Family On-Package System Management Bus (SMBus)",
        0xa0c8: "500 Series Chipset Family On-Package High Definition Audio (HD Audio)",
        0xa0e8: "500 Series Chipset Family On-Package I2C Controller #0",
        0xa0ed: "500 Series Chipset Family On-Package USB 3.2 Gen 2x1 (10 Gbs) xHCI Host Controller",
        0xa0f0: "Wi-Fi 6 AX201",
        0x9b53: "Comet Lake-S 6c Host Bridge/DRAM Controller",
        0x9bc5: "CometLake-S GT2 [UHD Graphics 630]",
        0x0685: "Z490 Chipset LPC/eSPI Controller",
        0x15f3: "Ethernet Controller I225-V",
        0xf1a6: "SSD DC P4101/Pro 7600p/760p/E 6100p Series",
    }),
    0x1002: ("Advanced Micro Devices, Inc. [AMD/ATI]", {
        0x67df: "Ellesmere [Radeon RX 470/480/570/570X/580/580X/590]",
        0xaaf0: "Ellesmere HDMI Audio [Radeon RX 470/480 / 570/580/590]",
        0x1638: "Cezanne [Radeon Vega Series / Radeon Vega Mobile Series]",
    }),
    0x1022: ("Advanced Micro Devices, Inc. [AMD]", {
        0x1480: "Starship/Matisse Root Complex",
        0x1483: "Starship/Matisse GPP Bridge",
        0x1487: "Starship/Matisse HD Audio Controller",
        0x149c: "Matisse USB 3.0 Host Controller",
        0x790b: "FCH SMBus Controller",
        0x790e: "FCH LPC Bridge",
        0x7901: "FCH SATA Controller [AHCI mode]",
    }),
    0x10de: ("NVIDIA Corporation", {
        0x2504: "GA106 [GeForce RTX 3060 Lite Hash Rate]",
        0x228e: "GA106 High Definition Audio Controller",
        0x1c8c: "GP107M [GeForce GTX 1050 Ti Mobile]",
    }),
    0x10ec: ("Realtek Semiconductor Co., Ltd.", {
        0x8168: "RTL8111/8168/8211/8411 PCI Express Gigabit Ethernet Controller",
        0xc821: "RTL8821CE 802.11ac PCIe Wireless Network Adapter",
    }),
    0x144d: ("Samsung Electronics Co Ltd", {
        0xa808: "NVMe SSD Controller SM981/PM981/PM983",
        0xa809: "NVMe SSD Controller 980 (DRAM-less)",
    }),
    0x14c3: ("MEDIATEK Corp.", {
        0x7961: "MT7921 802.11ax PCIe Wireless Network Adapter [Filogic 330]",
    }),
    0x14e4: ("Broadcom Inc. and subsidiaries", {
        0x43a0: "BCM4360 802.11ac Dual Band Wireless Network Adapter",
    }),
    0x1987: ("Phison Electronics Corporation", {
        0x5012: "E12 NVMe Controller",
    }),
}


class Machine:
    """Builder for a fake machine tree rooted at ``root``."""

    def __init__(self, root: str):
        self.root = root
        self._pci_dirs: dict[str, str] = {}
        self._usb_count = 0
        self._input_blocks: list[str] = []
        os.makedirs(root, exist_ok=True)

    # -- primitives ---------------------------------------------------------
    def _abs(self, rel: str) -> str:
        return os.path.join(self.root, rel.lstrip("/"))

    def mkdir(self, rel: str) -> None:
        os.makedirs(self._abs(rel), exist_ok=True)

    def file(self, rel: str, content: str | bytes = "") -> None:
        path = self._abs(rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = content if isinstance(content, bytes) else (content + "\n").encode("utf-8")
        with open(path, "wb") as fh:
            fh.write(data)

    def link(self, rel: str, target_rel: str) -> None:
        """Relative symlink ``rel`` -> ``target_rel`` (both tree-relative)."""
        path = self._abs(rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.lexists(path):
            os.remove(path)
        os.symlink(os.path.relpath(self._abs(target_rel), os.path.dirname(path)), path)

    def driver_link(self, device_dir: str, driver: str, bus: str = "pci") -> None:
        self.mkdir(f"/sys/bus/{bus}/drivers/{driver}")
        self.link(f"{device_dir}/driver", f"/sys/bus/{bus}/drivers/{driver}")

    # -- CPU ----------------------------------------------------------------
    def cpu(self, vendor_id: str, family: int, model: int, stepping: int, name: str, cores: int, threads: int,
            flags: str | None = None, hypervisor: bool = False) -> None:
        if flags is None:
            flags = INTEL_FLAGS if "Intel" in vendor_id else AMD_FLAGS
        if hypervisor:
            flags += " hypervisor"
        blocks = []
        for n in range(threads):
            blocks.append("\n".join([
                f"processor\t: {n}",
                f"vendor_id\t: {vendor_id}",
                f"cpu family\t: {family}",
                f"model\t\t: {model}",
                f"model name\t: {name}",
                f"stepping\t: {stepping}",
                "microcode\t: 0xf4",
                "physical id\t: 0",
                f"siblings\t: {threads}",
                f"core id\t\t: {n % cores}",
                f"cpu cores\t: {cores}",
                f"flags\t\t: {flags}" if flags else "bogomips\t: 3600.00",
            ]))
        self.file("/proc/cpuinfo", "\n\n".join(blocks) + "\n")

    def meminfo(self, total_mb: int) -> None:
        self.file("/proc/meminfo", f"MemTotal:       {total_mb * 1024} kB\nMemFree:        1024 kB")

    def msr(self, cfg_lock: bool) -> None:
        """Fake /dev/cpu/0/msr: a plain file with MSR 0xE2 at offset 0xE2."""
        value = 0x1E000008 | (0x8000 if cfg_lock else 0)
        data = bytearray(0x200)
        struct.pack_into("<Q", data, 0xE2, value)
        self.file("/dev/cpu/0/msr", bytes(data))

    # -- PCI ----------------------------------------------------------------
    def pci_root(self, uid: str = "0") -> None:
        self.file("/sys/devices/pci0000:00/firmware_node/uid", uid)
        self.file("/sys/devices/pci0000:00/firmware_node/path", "\\_SB_.PCI0")

    def pci(self, addr: str, vendor: int, device: int, klass: int, parent: str | None = None, driver: str = "",
            subsys: tuple[int, int] = (0, 0), boot_vga: bool | None = None, acpi_path: str = "",
            config: bytes | None = None, revision: int = 0, container: str = "") -> str:
        """Add a PCI device.  ``klass`` is the 24-bit class (0x030000 = VGA).

        ``parent`` is the address of the bridge the device sits behind;
        ``container`` an extra path component between parent and device (the
        "pci10000:e0" root of an Intel VMD domain).
        """
        if not addr.startswith(("0000:", "10000:")):
            addr = "0000:" + addr
        base = self._pci_dirs[self._norm(parent)] if parent else "/sys/devices/pci0000:00"
        if container:
            base = f"{base}/{container}"
        d = f"{base}/{addr}"
        self._pci_dirs[addr] = d
        self.file(f"{d}/vendor", f"0x{vendor:04x}")
        self.file(f"{d}/device", f"0x{device:04x}")
        self.file(f"{d}/class", f"0x{klass:06x}")
        self.file(f"{d}/revision", f"0x{revision:02x}")
        self.file(f"{d}/subsystem_vendor", f"0x{subsys[0]:04x}")
        self.file(f"{d}/subsystem_device", f"0x{subsys[1]:04x}")
        if boot_vga is not None:
            self.file(f"{d}/boot_vga", "1" if boot_vga else "0")
        if acpi_path:
            self.file(f"{d}/firmware_node/path", acpi_path)
        if config is None:
            config = self.config_space(vendor, device, klass)
        self.file(f"{d}/config", config)
        if driver:
            self.driver_link(d, driver)
        self.link(f"/sys/bus/pci/devices/{addr}", d)
        return d

    @staticmethod
    def _norm(addr: str) -> str:
        return addr if addr.startswith(("0000:", "10000:")) else "0000:" + addr

    def pci_dir(self, addr: str) -> str:
        return self._pci_dirs[self._norm(addr)]

    @staticmethod
    def config_space(vendor: int, device: int, klass: int, rebar_size_code: int | None = None) -> bytes:
        """Minimal configuration space; optionally with a Resizable BAR capability."""
        cfg = bytearray(4096 if rebar_size_code is not None else 256)
        struct.pack_into("<HH", cfg, 0, vendor, device)
        cfg[0x09], cfg[0x0A], cfg[0x0B] = klass & 0xFF, (klass >> 8) & 0xFF, (klass >> 16) & 0xFF
        if (klass >> 8) == 0x0604:
            cfg[0x0E] = 1
        if rebar_size_code is not None:
            # ext cap header: id 0x0015, version 1, next 0
            struct.pack_into("<I", cfg, 0x100, 0x0015 | (1 << 16))
            struct.pack_into("<I", cfg, 0x104, 0x000FFFF0)             # supported sizes
            struct.pack_into("<I", cfg, 0x108, (rebar_size_code << 8))  # BAR 0, current size
        return bytes(cfg)

    def pci_ids(self, table: dict | None = None) -> None:
        lines = ["# synthetic pci.ids for tests"]
        for vid, (vname, devices) in sorted((table or PCI_IDS).items()):
            lines.append(f"{vid:04x}  {vname}")
            for did, dname in sorted(devices.items()):
                lines.append(f"\t{did:04x}  {dname}")
        self.file("/usr/share/hwdata/pci.ids", "\n".join(lines))

    # -- DMI / firmware -------------------------------------------------------
    def dmi(self, **fields: str | int) -> None:
        for key, value in fields.items():
            self.file(f"/sys/class/dmi/id/{key}", str(value))

    def dmi_table(self, data: bytes) -> None:
        self.file("/sys/firmware/dmi/tables/DMI", data)

    def efi(self, secure_boot: bool | None = False, bits: int = 64) -> None:
        self.file("/sys/firmware/efi/fw_platform_size", str(bits))
        self.mkdir("/sys/firmware/efi/efivars")
        if secure_boot is not None:
            attrs = struct.pack("<I", 6)
            self.file(f"/sys/firmware/efi/efivars/SecureBoot-{EFI_GUID}", attrs + bytes([1 if secure_boot else 0]))
            self.file(f"/sys/firmware/efi/efivars/SetupMode-{EFI_GUID}", attrs + b"\x00")

    def acpi_tables(self, *names: str, dynamic: tuple[str, ...] = ()) -> None:
        for name in names:
            self.file(f"/sys/firmware/acpi/tables/{name}", name[:4].encode("ascii") + b"\x24\x00\x00\x00" + b"\x00" * 28)
        for name in dynamic:
            self.file(f"/sys/firmware/acpi/tables/dynamic/{name}", name[:4].encode("ascii") + b"\x24\x00\x00\x00")

    def acpi_device(self, name: str, hid: str, path: str, cids: tuple[str, ...] = (), status: int | None = 15,
                    driver: str = "") -> None:
        base = f"/sys/bus/acpi/devices/{name}"
        self.file(f"{base}/hid", hid)
        self.file(f"{base}/path", path)
        self.file(f"{base}/modalias", "acpi:" + ":".join((hid,) + tuple(cids)) + ":")
        if status is not None:
            self.file(f"{base}/status", str(status))

    def battery(self, name: str = "BAT0", driver_loaded: bool = True) -> None:
        """An ACPI system battery (a laptop's).

        The ACPI device is always in the namespace; the power_supply entry
        only exists when the battery driver is loaded.
        """
        self.acpi_device("PNP0C0A:00", "PNP0C0A", "\\_SB_.PCI0.LPCB.EC__.BAT0")
        if not driver_loaded:
            return
        d = f"/sys/devices/LNXSYSTM:00/LNXSYBUS:00/PNP0C0A:00/power_supply/{name}"
        self.file(f"{d}/type", "Battery")
        self.file(f"{d}/present", "1")
        self.link(f"/sys/class/power_supply/{name}", d)

    def hid_battery(self, name: str, xhci_addr: str, scope: str = "Device") -> None:
        """Battery of a USB/Bluetooth peripheral (mouse) or of a USB UPS."""
        d = f"{self.pci_dir(xhci_addr)}/usb1/1-2/1-2:1.0/0003:046D:C52B.0003/power_supply/{name}"
        self.file(f"{d}/type", "Battery")
        self.file(f"{d}/present", "1")
        if scope:
            self.file(f"{d}/scope", scope)
        self.link(f"/sys/class/power_supply/{name}", d)

    def ac_adapter(self) -> None:
        self.acpi_device("ACPI0003:00", "ACPI0003", "\\_SB_.PCI0.LPCB.EC__.AC__")
        d = "/sys/devices/LNXSYSTM:00/LNXSYBUS:00/ACPI0003:00/power_supply/AC"
        self.file(f"{d}/type", "Mains")
        self.link("/sys/class/power_supply/AC", d)

    # -- audio ----------------------------------------------------------------
    def codec(self, card: int, addr: int, vendor_id: int, chip_name: str, vendor_name: str, controller: str,
              subsystem_id: int = 0, proc: bool = True, sysfs: bool = True) -> None:
        ctrl = self.pci_dir(controller)
        card_dir = f"{ctrl}/sound/card{card}"
        self.mkdir(card_dir)
        self.link(f"/sys/class/sound/card{card}", card_dir)
        self.link(f"{card_dir}/device", ctrl)
        if sysfs:
            hw = f"{card_dir}/hwC{card}D{addr}"
            self.file(f"{hw}/vendor_id", f"0x{vendor_id:08x}")
            self.file(f"{hw}/subsystem_id", f"0x{subsystem_id:08x}")
            self.file(f"{hw}/revision_id", "0x100002")
            self.file(f"{hw}/chip_name", chip_name)
            self.file(f"{hw}/vendor_name", vendor_name)
            self.link(f"/sys/class/sound/hwC{card}D{addr}", hw)
        if proc:
            self.file(f"/proc/asound/card{card}/codec#{addr}", "\n".join([
                f"Codec: {vendor_name} {chip_name}",
                f"Address: {addr}",
                "AFG Function Id: 0x1 (unsol 1)",
                f"Vendor Id: 0x{vendor_id:08x}",
                f"Subsystem Id: 0x{subsystem_id:08x}",
                "Revision Id: 0x100002",
                "No Modem Function Group found",
            ]))

    # -- network ----------------------------------------------------------------
    def net_iface(self, name: str, pci_addr: str, wireless: bool = False) -> None:
        d = f"{self.pci_dir(pci_addr)}/net/{name}"
        self.file(f"{d}/operstate", "up")
        self.file(f"{d}/carrier", "1")
        self.link(f"{d}/device", self.pci_dir(pci_addr))
        if wireless:
            self.mkdir(f"{d}/phy80211")
        self.link(f"/sys/class/net/{name}", d)

    # -- USB ----------------------------------------------------------------
    def usb_bluetooth(self, xhci_addr: str, vid: int, pid: int, port: str = "1-7") -> None:
        base = f"{self.pci_dir(xhci_addr)}/usb1"
        if not os.path.exists(self._abs(f"{base}/idVendor")):
            self.file(f"{base}/idVendor", "1d6b")
            self.file(f"{base}/idProduct", "0002")
            self.file(f"{base}/bDeviceClass", "09")
            self.file(f"{base}/maxchild", "12")
            self.file(f"{base}/version", " 2.00")
            self.file(f"{base}/speed", "480")
            self.link("/sys/bus/usb/devices/usb1", base)
        d = f"{base}/{port}"
        self.file(f"{d}/idVendor", f"{vid:04x}")
        self.file(f"{d}/idProduct", f"{pid:04x}")
        self.file(f"{d}/bDeviceClass", "e0")
        self.file(f"{d}/bDeviceSubClass", "01")
        self.file(f"{d}/speed", "12")
        self.link(f"/sys/bus/usb/devices/{port}", d)
        i = f"{d}/{port}:1.0"
        self.file(f"{i}/bInterfaceClass", "e0")
        self.file(f"{i}/bInterfaceSubClass", "01")
        self.file(f"{i}/bInterfaceProtocol", "01")
        self.driver_link(i, "btusb", bus="usb")
        self.link(f"/sys/bus/usb/devices/{port}:1.0", i)

    # -- storage ----------------------------------------------------------------
    def disk_nvme(self, name: str, ctrl_addr: str, model: str, size_gb: float) -> None:
        ctrl = f"{self.pci_dir(ctrl_addr)}/nvme/{name[:5]}"
        self.file(f"{ctrl}/model", model)
        self.file(f"{ctrl}/firmware_rev", "1.0")
        self._block(f"{ctrl}/{name}", name, size_gb, device_target=ctrl)

    def disk_sata(self, name: str, ctrl_addr: str, model: str, size_gb: float, rotational: bool = False) -> None:
        scsi = f"{self.pci_dir(ctrl_addr)}/ata1/host0/target0:0:0/0:0:0:0"
        self.file(f"{scsi}/model", model)
        self.file(f"{scsi}/vendor", "ATA")
        self.file(f"{scsi}/rev", "1B6Q")
        self._block(f"{scsi}/block/{name}", name, size_gb, rotational=rotational, device_target=scsi)

    def disk_usb(self, name: str, xhci_addr: str, model: str, size_gb: float, vendor: str = "SanDisk") -> None:
        scsi = f"{self.pci_dir(xhci_addr)}/usb2/2-1/2-1:1.0/host4/target4:0:0/4:0:0:0"
        self.file(f"{scsi}/model", model)
        self.file(f"{scsi}/vendor", vendor)
        self._block(f"{scsi}/block/{name}", name, size_gb, removable=True, device_target=scsi)

    def disk_emmc(self, name: str, host_addr: str, model: str, size_gb: float) -> None:
        card = f"{self.pci_dir(host_addr)}/mmc_host/mmc0/mmc0:0001"
        self.file(f"{card}/type", "MMC")
        self.file(f"{card}/name", model)
        self._block(f"{card}/block/{name}", name, size_gb, device_target=card)

    def _block(self, d: str, name: str, size_gb: float, removable: bool = False, rotational: bool = False,
               device_target: str = "") -> None:
        self.file(f"{d}/size", str(int(size_gb * 10**9 / 512)))
        self.file(f"{d}/removable", "1" if removable else "0")
        self.file(f"{d}/ro", "0")
        self.file(f"{d}/queue/rotational", "1" if rotational else "0")
        if device_target:
            self.link(f"{d}/device", device_target)
        self.link(f"/sys/block/{name}", d)

    def partition(self, disk: str, number: int, start_gb: float, size_gb: float) -> None:
        """A partition of ``disk`` as sysfs shows it: start and size in 512-byte sectors."""
        base = "/" + os.path.relpath(os.path.realpath(self._abs(f"/sys/block/{disk}")), os.path.realpath(self.root))
        name = f"{disk}p{number}" if disk[-1].isdigit() else f"{disk}{number}"
        self.file(f"{base}/{name}/partition", str(number))
        self.file(f"{base}/{name}/start", str(int(start_gb * 10**9 / 512)))
        self.file(f"{base}/{name}/size", str(int(size_gb * 10**9 / 512)))

    # -- input ----------------------------------------------------------------
    def input_device(self, bus: int, vendor: int, product: int, name: str, sysfs: str, prop: int = 0,
                     abs_bits: str = "", handlers: str = "event5") -> None:
        block = [
            f"I: Bus={bus:04x} Vendor={vendor:04x} Product={product:04x} Version=0000",
            f'N: Name="{name}"',
            "P: Phys=",
            f"S: Sysfs={sysfs}",
            "U: Uniq=",
            f"H: Handlers={handlers}",
            f"B: PROP={prop:x}",
            "B: EV=b",
        ]
        if abs_bits:
            block.append(f"B: ABS={abs_bits}")
        self._input_blocks.append("\n".join(block))
        self.file("/proc/bus/input/devices", "\n\n".join(self._input_blocks) + "\n")


# ---------------------------------------------------------------------------
# Reference machines
# ---------------------------------------------------------------------------
def build_thinkpad_t480s(root: str, battery: bool = True, cfg_lock: bool = True, secure_boot: bool = False) -> Machine:
    """Lenovo ThinkPad T480s: i5-8350U (06_8E stepping 10), UHD 620, ALC257, I219-V, Intel 8265, NVMe."""
    m = Machine(root)
    m.pci_ids()
    m.cpu("GenuineIntel", 6, 0x8E, 10, "Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz", cores=4, threads=8)
    m.meminfo(15900)
    m.msr(cfg_lock)
    m.efi(secure_boot=secure_boot)
    m.pci_root()
    m.pci("00:00.0", 0x8086, 0x5914, 0x060000)
    m.pci("00:02.0", 0x8086, 0x5917, 0x030000, driver="i915", boot_vga=True, subsys=(0x17AA, 0x2258),
          acpi_path="\\_SB_.PCI0.GFX0")
    m.pci("00:14.0", 0x8086, 0x9d2f, 0x0c0330, driver="xhci_hcd")
    m.pci("00:1c.0", 0x8086, 0x9d10, 0x060400, driver="pcieport")
    m.pci("00:1d.0", 0x8086, 0x9d10, 0x060400, driver="pcieport")
    m.pci("00:1f.0", 0x8086, 0x9d4e, 0x060100)
    m.pci("00:1f.3", 0x8086, 0x9d71, 0x040300, driver="snd_hda_intel", subsys=(0x17AA, 0x2258))
    m.pci("00:1f.4", 0x8086, 0x9d23, 0x0c0500, driver="i801_smbus")
    m.pci("00:1f.6", 0x8086, 0x15d8, 0x020000, driver="e1000e")
    m.pci("3d:00.0", 0x8086, 0x24fd, 0x028000, parent="00:1c.0", driver="iwlwifi", subsys=(0x8086, 0x0010))
    m.pci("3e:00.0", 0x144d, 0xa808, 0x010802, parent="00:1d.0", driver="nvme")
    m.net_iface("eth0", "00:1f.6")
    m.net_iface("wlan0", "3d:00.0", wireless=True)
    m.usb_bluetooth("00:14.0", 0x8087, 0x0A2B)
    # card0 = HDA Intel PCH: codec 0 is the ALC257, codec 2 the Intel HDMI
    m.codec(0, 0, 0x10EC0257, "ALC257", "Realtek", "00:1f.3", subsystem_id=0x17AA2258)
    m.codec(0, 2, 0x8086280B, "Kabylake HDMI", "Intel", "00:1f.3")
    m.disk_nvme("nvme0n1", "3e:00.0", "SAMSUNG MZVLB512HAJQ-000L7", 512)
    m.disk_usb("sda", "00:14.0", "Ultra Fit", 32)
    m.dmi(sys_vendor="LENOVO", product_name="20L7CTO1WW", product_version="ThinkPad T480s", board_vendor="LENOVO",
          board_name="20L7CTO1WW", chassis_type=10, bios_vendor="LENOVO", bios_version="N22ET75W (1.52 )",
          bios_date="03/07/2022")
    m.acpi_tables("DSDT", "FACP", "APIC", "DMAR", "SSDT1", "SSDT2", "TPM2", dynamic=("SSDT10",))
    m.acpi_device("PNP0C09:00", "PNP0C09", "\\_SB_.PCI0.LPCB.EC__")
    m.acpi_device("PNP0C0D:00", "PNP0C0D", "\\_SB_.PCI0.LPCB.EC__.LID_")
    m.acpi_device("LEN0071:00", "LEN0071", "\\_SB_.PCI0.LPCB.KBD_", cids=("PNP0303",))
    m.acpi_device("LEN0093:00", "LEN0093", "\\_SB_.PCI0.LPCB.MOU_", cids=("PNP0F13",))
    m.ac_adapter()
    m.battery("BAT0", driver_loaded=battery)
    # Synaptics touchpad driven over SMBus (RMI4): its sysfs path contains
    # "i2c-6", which is what makes HackMate call it an I2C touchpad.
    m.input_device(0x0011, 0x0001, 0x0001, "AT Translated Set 2 keyboard",
                   "/devices/platform/i8042/serio0/input/input3", handlers="sysrq kbd event3 leds")
    m.input_device(0x001D, 0x06CB, 0x0000, "Synaptics TM3276-031",
                   "/devices/pci0000:00/0000:00:1f.4/i2c-6/6-002c/rmi4-00/input/input16", prop=0x5,
                   abs_bits="6f3800001000003", handlers="mouse0 event15")
    m.input_device(0x0011, 0x0002, 0x000A, "TPPS/2 Elan TrackPoint",
                   "/devices/pci0000:00/0000:00:1f.4/i2c-6/6-002c/rmi4-00/rmi4-00.fn03/serio2/input/input17",
                   prop=0x21, handlers="mouse1 event16")
    return m


def hackmate_profile_t480s(battery: bool = True) -> dict:
    """What HackMate's Linux scan yields on the T480s above."""
    return {
        "cpu_name": "Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz", "cpu_vendor": "genuineintel",
        "cpu_codename": "Kaby Lake-R", "cpu_generation": 8, "core_count": 4, "thread_count": 8,
        "gpu_name": "Intel Corporation UHD Graphics 620", "gpu_vendor": "intel", "gpu_device_id": "8086:5917",
        "gpu_pci_device": 2, "gpu_pci_function": 0, "dgpu_name": "", "dgpu_vendor": "", "dgpu_device_id": "",
        "audio_name": "Intel Corporation Sunrise Point-LP HD Audio", "audio_codec": "Realtek ALC257",
        "audio_pci_device": 31, "audio_pci_function": 3,
        "ethernet_name": "Intel Corporation Ethernet Connection (4) I219-V", "ethernet_chipset": "i219",
        "ethernet_pci_device": 31, "ethernet_pci_function": 6,
        "wifi_name": "Intel Corporation Wireless 8265 / 8275", "wifi_chipset": "intel",
        "wifi_pci_device": 0, "wifi_pci_function": 0,          # bus 3d dropped by the address regex
        "platform": "laptop" if battery else "desktop",
        "has_touchpad": battery, "touchpad_type": "i2c" if battery else "n/a",
        "has_thunderbolt": False, "nvme_present": True, "nvme_pci_device": 0, "nvme_pci_function": 0,
        "smbios_model": "MacBookPro15,2" if battery else "iMac19,1", "oc_platform": "Kaby Lake-R",
        "resizable_bar": False, "cpu_brand": "Core", "board_vendor": "lenovo", "board_name": "20l7cto1ww",
        "chipset": "", "virtual_machine": "", "raw_pci": [],
    }


def build_desktop_z390(root: str, sata_raid: bool = False, hdmi_first: bool = True) -> Machine:
    """ASUS Z390 desktop: i9-9900K (06_9E stepping 13), UHD 630 + RX 580, I219-V, ALC1220 (S1220A)."""
    m = Machine(root)
    m.pci_ids()
    m.cpu("GenuineIntel", 6, 0x9E, 13, "Intel(R) Core(TM) i9-9900K CPU @ 3.60GHz", cores=8, threads=16)
    m.meminfo(32000)
    m.msr(cfg_lock=False)
    m.efi(secure_boot=False)
    m.pci_root()
    m.pci("00:00.0", 0x8086, 0x3ec2, 0x060000)
    m.pci("00:01.0", 0x8086, 0x1901, 0x060400, driver="pcieport")
    m.pci("00:02.0", 0x8086, 0x3e98, 0x030000, driver="i915", boot_vga=False)
    m.pci("00:14.0", 0x8086, 0xa36d, 0x0c0330, driver="xhci_hcd")
    if sata_raid:
        m.pci("00:17.0", 0x8086, 0x2822, 0x010400, driver="ahci")
    else:
        m.pci("00:17.0", 0x8086, 0xa352, 0x010601, driver="ahci")
    m.pci("00:1b.0", 0x8086, 0xa338, 0x060400, driver="pcieport")
    m.pci("00:1f.0", 0x8086, 0xa305, 0x060100)
    m.pci("00:1f.3", 0x8086, 0xa348, 0x040300, driver="snd_hda_intel", subsys=(0x1043, 0x8733))
    m.pci("00:1f.6", 0x8086, 0x15bc, 0x020000, driver="e1000e")
    m.pci("01:00.0", 0x1002, 0x67df, 0x030000, parent="00:01.0", driver="amdgpu", boot_vga=True,
          subsys=(0x1DA2, 0xE387),
          config=Machine.config_space(0x1002, 0x67df, 0x030000, rebar_size_code=13))   # 8 GB BAR
    m.pci("01:00.1", 0x1002, 0xaaf0, 0x040300, parent="00:01.0", driver="snd_hda_intel")
    m.pci("02:00.0", 0x1987, 0x5012, 0x010802, parent="00:1b.0", driver="nvme")
    m.net_iface("eth0", "00:1f.6")
    # The HDMI audio of the RX 580 registers first: it is card0, the board's
    # ALC1220 is card1 - the case HackMate's card0/codec#0 read gets wrong.
    pch, hdmi = (1, 0) if hdmi_first else (0, 1)
    m.codec(hdmi, 0, 0x1002AA01, "R6xx HDMI", "ATI", "01:00.1")
    # Linux prints this id (ASUS "S1220A") as plain "ALC1220"; AppleALC files it as ALCS1220A
    m.codec(pch, 0, 0x10EC1168, "ALC1220", "Realtek", "00:1f.3", subsystem_id=0x10438733)
    m.codec(pch, 2, 0x8086280B, "Kabylake HDMI", "Intel", "00:1f.3")
    m.disk_nvme("nvme0n1", "02:00.0", "Sabrent Rocket 1TB", 1000)
    m.disk_sata("sda", "00:17.0", "WDC WD20EZRZ-00Z5HB0", 2000, rotational=True)
    m.dmi(sys_vendor="System manufacturer", product_name="System Product Name", product_version="System Version",
          board_vendor="ASUSTeK COMPUTER INC.", board_name="ROG STRIX Z390-E GAMING", chassis_type=3,
          bios_vendor="American Megatrends Inc.", bios_version="1802", bios_date="12/01/2020")
    m.acpi_tables("DSDT", "FACP", "APIC", "SSDT1", "HPET")
    m.acpi_device("PNP0C0C:00", "PNP0C0C", "\\_SB_.PWRB")
    return m


def hackmate_profile_z390(hdmi_first: bool = True) -> dict:
    return {
        "cpu_name": "Intel(R) Core(TM) i9-9900K CPU @ 3.60GHz", "cpu_vendor": "genuineintel",
        "cpu_codename": "Coffee Lake Refresh", "cpu_generation": 9, "core_count": 8, "thread_count": 16,
        "gpu_name": "Intel Corporation CoffeeLake-S GT2 [UHD Graphics 630]", "gpu_vendor": "intel",
        "gpu_device_id": "8086:3e98", "gpu_pci_device": 2, "gpu_pci_function": 0,
        "dgpu_name": "Advanced Micro Devices, Inc. [AMD/ATI] Ellesmere [Radeon RX 470/480/570/570X/580/580X/590]",
        "dgpu_vendor": "amd", "dgpu_device_id": "1002:67df",
        "audio_name": "Intel Corporation 300/C240 Series Chipset Family HD Audio",
        "audio_codec": "ATI R6xx HDMI" if hdmi_first else "Realtek ALC1220",
        "audio_pci_device": 31, "audio_pci_function": 3,
        "ethernet_name": "Intel Corporation Ethernet Connection (7) I219-V", "ethernet_chipset": "i219",
        "ethernet_pci_device": 31, "ethernet_pci_function": 6,
        "wifi_name": "", "wifi_chipset": "", "wifi_pci_device": -1, "wifi_pci_function": -1,
        "platform": "desktop", "has_touchpad": False, "touchpad_type": "n/a", "has_thunderbolt": False,
        "nvme_present": True, "nvme_pci_device": 0, "nvme_pci_function": 0,
        "smbios_model": "iMac19,1", "oc_platform": "Coffee Lake", "resizable_bar": False, "cpu_brand": "Core",
        "board_vendor": "asustek computer inc.", "board_name": "rog strix z390-e gaming", "chipset": "Z390",
        "virtual_machine": "", "raw_pci": [],
    }


def build_desktop_ryzen(root: str, mouse_battery: bool = False, ups: bool = False) -> Machine:
    """Ryzen 5 3600 (17h/71h) on B450, RTX 3060, RTL8111, ALC892."""
    m = Machine(root)
    m.pci_ids()
    m.cpu("AuthenticAMD", 23, 0x71, 0, "AMD Ryzen 5 3600 6-Core Processor", cores=6, threads=12)
    m.meminfo(16000)
    m.efi(secure_boot=True)
    m.pci_root()
    m.pci("00:00.0", 0x1022, 0x1480, 0x060000)
    m.pci("00:01.3", 0x1022, 0x1483, 0x060400, driver="pcieport")
    m.pci("00:03.1", 0x1022, 0x1483, 0x060400, driver="pcieport")
    m.pci("00:08.1", 0x1022, 0x1483, 0x060400, driver="pcieport")
    m.pci("00:14.0", 0x1022, 0x790b, 0x0c0500, driver="piix4_smbus")
    m.pci("00:14.3", 0x1022, 0x790e, 0x060100)
    m.pci("03:00.0", 0x10ec, 0x8168, 0x020000, parent="00:01.3", driver="r8169", subsys=(0x1462, 0x7B86))
    m.pci("09:00.0", 0x10de, 0x2504, 0x030000, parent="00:03.1", driver="nouveau", boot_vga=True)
    m.pci("09:00.1", 0x10de, 0x228e, 0x040300, parent="00:03.1", driver="snd_hda_intel")
    m.pci("0b:00.3", 0x1022, 0x149c, 0x0c0330, parent="00:08.1", driver="xhci_hcd")
    m.pci("0b:00.4", 0x1022, 0x1487, 0x040300, parent="00:08.1", driver="snd_hda_intel")
    m.pci("0c:00.0", 0x1022, 0x7901, 0x010601, parent="00:08.1", driver="ahci")
    m.net_iface("eth0", "03:00.0")
    m.codec(0, 0, 0x10DE009E, "GPU 9e HDMI/DP", "Nvidia", "09:00.1")
    m.codec(1, 0, 0x10EC0892, "ALC892", "Realtek", "0b:00.4", subsystem_id=0x1462DB86)
    m.disk_sata("sda", "0c:00.0", "Samsung SSD 860 EVO 500GB", 500)
    m.dmi(sys_vendor="Micro-Star International Co., Ltd.", product_name="MS-7B86", product_version="1.0",
          board_vendor="Micro-Star International Co., Ltd.", board_name="B450-A PRO MAX (MS-7B86)", chassis_type=3,
          bios_vendor="American Megatrends Inc.", bios_version="M.J0", bios_date="11/29/2023")
    m.acpi_tables("DSDT", "FACP", "APIC", "IVRS", "SSDT1")
    if mouse_battery:
        m.hid_battery("hidpp_battery_0", "0b:00.3", scope="Device")
    if ups:
        m.hid_battery("hid-0764:0501.0004-battery", "0b:00.3", scope="System")
    return m


def hackmate_profile_ryzen(battery_seen: bool = False) -> dict:
    return {
        "cpu_name": "AMD Ryzen 5 3600 6-Core Processor", "cpu_vendor": "authenticamd", "cpu_codename": "Zen 2",
        "cpu_generation": 10, "core_count": 6, "thread_count": 12,
        "gpu_name": "NVIDIA Corporation GA106 [GeForce RTX 3060 Lite Hash Rate]", "gpu_vendor": "nvidia",
        "gpu_device_id": "10de:2504", "gpu_pci_device": 0, "gpu_pci_function": 0,
        "dgpu_name": "", "dgpu_vendor": "", "dgpu_device_id": "",
        "audio_name": "Advanced Micro Devices, Inc. [AMD] Starship/Matisse HD Audio Controller",
        "audio_codec": "Nvidia GPU 9e HDMI/DP", "audio_pci_device": 0, "audio_pci_function": 4,
        "ethernet_name": "Realtek Semiconductor Co., Ltd. RTL8111/8168/8211/8411 PCI Express Gigabit Ethernet "
                         "Controller",
        "ethernet_chipset": "rtl8111", "ethernet_pci_device": 0, "ethernet_pci_function": 0,
        "wifi_name": "", "wifi_chipset": "", "wifi_pci_device": -1, "wifi_pci_function": -1,
        "platform": "laptop" if battery_seen else "desktop", "has_touchpad": battery_seen,
        "touchpad_type": "ps2" if battery_seen else "n/a", "has_thunderbolt": False, "nvme_present": False,
        "nvme_pci_device": -1, "nvme_pci_function": -1,
        # cpu_vendor is "authenticamd", not "amd", so upstream falls through to the Intel table
        "smbios_model": "MacBookPro16,2" if battery_seen else "iMac20,1",
        "oc_platform": "Ryzen", "resizable_bar": False, "cpu_brand": "Ryzen",
        "board_vendor": "micro-star international co., ltd.", "board_name": "b450-a pro max (ms-7b86)",
        "chipset": "B450", "virtual_machine": "", "raw_pci": [],
    }


def build_laptop_tigerlake(root: str, vmd_driver: bool = True, wifi: tuple[int, int] = (0x8086, 0xa0f0)) -> Machine:
    """Tiger Lake laptop (i7-1165G7, 06_8C): Iris Xe, Intel VMD hiding the NVMe, AX201, I2C-HID touchpad."""
    m = Machine(root)
    m.pci_ids()
    m.cpu("GenuineIntel", 6, 0x8C, 1, "11th Gen Intel(R) Core(TM) i7-1165G7 @ 2.80GHz", cores=4, threads=8)
    m.meminfo(15800)
    m.msr(cfg_lock=True)
    m.efi(secure_boot=True)
    m.pci_root()
    m.pci("00:00.0", 0x8086, 0x9a14, 0x060000)
    m.pci("00:02.0", 0x8086, 0x9a49, 0x030000, driver="i915", boot_vga=True)
    m.pci("00:0d.0", 0x8086, 0x9a13, 0x0c0330, driver="xhci_hcd")
    m.pci("00:0d.2", 0x8086, 0x9a1b, 0x0c0340, driver="thunderbolt")
    m.pci("00:0e.0", 0x8086, 0x9a0b, 0x010400, driver="vmd" if vmd_driver else "")
    m.pci("00:14.0", 0x8086, 0xa0ed, 0x0c0330, driver="xhci_hcd")
    m.pci("00:14.3", wifi[0], wifi[1], 0x028000, driver="iwlwifi" if wifi[0] == 0x8086 else "")
    m.pci("00:15.0", 0x8086, 0xa0e8, 0x0c8000, driver="intel-lpss")
    m.pci("00:1f.0", 0x8086, 0xa082, 0x060100)
    m.pci("00:1f.3", 0x8086, 0xa0c8, 0x040100, driver="sof-audio-pci-intel-tgl")
    m.pci("00:1f.4", 0x8086, 0xa0a3, 0x0c0500, driver="i801_smbus")
    if vmd_driver:
        # The vmd driver exposes the hidden NVMe in a synthetic PCI domain.
        m.pci("10000:e0:06.0", 0x8086, 0x9a09, 0x060400, parent="00:0e.0", container="pci10000:e0",
              driver="pcieport")
        m.pci("10000:e1:00.0", 0x144d, 0xa809, 0x010802, parent="10000:e0:06.0", driver="nvme")
        m.disk_nvme("nvme0n1", "10000:e1:00.0", "Samsung SSD 980 1TB", 1000)
    m.net_iface("wlan0", "00:14.3", wireless=True)
    m.usb_bluetooth("00:14.0", 0x8087, 0x0026, port="1-10")
    m.dmi(sys_vendor="Dell Inc.", product_name="XPS 13 9310", product_version="", board_vendor="Dell Inc.",
          board_name="0MRT12", chassis_type=10, bios_vendor="Dell Inc.", bios_version="3.9.0",
          bios_date="06/02/2022")
    m.acpi_tables("DSDT", "FACP", "APIC", "DMAR", "SSDT1", "SSDT2", "SSDT3")
    m.acpi_device("PNP0C09:00", "PNP0C09", "\\_SB_.PC00.LPCB.ECDV")
    m.acpi_device("PNP0C0D:00", "PNP0C0D", "\\_SB_.PC00.LPCB.ECDV.LID0")
    m.acpi_device("DELL0991:00", "DELL0991", "\\_SB_.PC00.I2C1.TPD0", cids=("PNP0C50",))
    m.battery("BAT0")
    m.ac_adapter()
    m.input_device(0x0018, 0x06CB, 0xCE7E, "DELL0991:00 06CB:CE7E Touchpad",
                   "/devices/pci0000:00/0000:00:15.0/i2c_designware.1/i2c-2/i2c-DELL0991:00/0018:06CB:CE7E.0002/"
                   "input/input22", prop=0x5, abs_bits="2e0800000000003", handlers="mouse2 event9")
    return m


def hackmate_profile_tigerlake() -> dict:
    return {
        "cpu_name": "11th Gen Intel(R) Core(TM) i7-1165G7 @ 2.80GHz", "cpu_vendor": "genuineintel",
        "cpu_codename": "Tiger Lake", "cpu_generation": 11, "core_count": 4, "thread_count": 8,
        "gpu_name": "Intel Corporation TigerLake-LP GT2 [Iris Xe Graphics]", "gpu_vendor": "intel",
        "gpu_device_id": "8086:9a49", "gpu_pci_device": 2, "gpu_pci_function": 0,
        "dgpu_name": "", "dgpu_vendor": "", "dgpu_device_id": "",
        # no /proc/asound codec under the SOF driver: upstream falls back on the controller's PCI ids
        "audio_name": "Intel Corporation Tiger Lake-LP Smart Sound Technology Audio Controller",
        "audio_codec": "8086:a0c8",
        "audio_pci_device": 31, "audio_pci_function": 3,
        "ethernet_name": "", "ethernet_chipset": "", "ethernet_pci_device": -1, "ethernet_pci_function": -1,
        "wifi_name": "Intel Corporation Wi-Fi 6 AX201", "wifi_chipset": "intel",
        "wifi_pci_device": 20, "wifi_pci_function": 3,
        "platform": "laptop", "has_touchpad": True, "touchpad_type": "i2c", "has_thunderbolt": False,
        # lspci shows "10000:e1:00.0 Non-Volatile memory controller": the 5-digit domain defeats the regex
        "nvme_present": True, "nvme_pci_device": -1, "nvme_pci_function": -1,
        "smbios_model": "MacBookPro16,1", "oc_platform": "Tiger Lake", "resizable_bar": False, "cpu_brand": "Core",
        "board_vendor": "dell inc.", "board_name": "0mrt12", "chipset": "", "virtual_machine": "", "raw_pci": [],
    }


def build_desktop_pentium(root: str, chassis_type: int = 3) -> Machine:
    """Pentium Gold G5400 (06_9E stepping 10, Coffee Lake) on H310: UHD 610, RTL8111, ALC887, legacy boot."""
    m = Machine(root)
    m.pci_ids()
    m.cpu("GenuineIntel", 6, 0x9E, 10, "Intel(R) Pentium(R) Gold G5400 CPU @ 3.70GHz", cores=2, threads=4,
          flags=INTEL_FLAGS.replace(" avx2", "").replace(" avx ", " ").replace(" fma", "").replace(" bmi1", "")
          .replace(" bmi2", ""))
    m.meminfo(3800)
    m.msr(cfg_lock=True)
    # no /sys/firmware/efi: booted through CSM
    m.mkdir("/sys/firmware/acpi")
    m.pci_root()
    m.pci("00:00.0", 0x8086, 0x3ec2, 0x060000)
    m.pci("00:02.0", 0x8086, 0x3e90, 0x030000, driver="i915", boot_vga=True)
    m.pci("00:14.0", 0x8086, 0xa36d, 0x0c0330, driver="xhci_hcd")
    m.pci("00:17.0", 0x8086, 0xa352, 0x010601, driver="ahci")
    m.pci("00:1c.0", 0x8086, 0xa338, 0x060400, driver="pcieport")
    m.pci("00:1f.0", 0x8086, 0xa303, 0x060100)
    m.pci("00:1f.3", 0x8086, 0xa348, 0x040300, driver="snd_hda_intel")
    m.pci("02:00.0", 0x10ec, 0x8168, 0x020000, parent="00:1c.0", driver="r8169")
    m.net_iface("eth0", "02:00.0")
    m.codec(0, 0, 0x10EC0887, "ALC887-VD", "Realtek", "00:1f.3")
    m.disk_sata("sda", "00:17.0", "KINGSTON SA400S37240G", 240)
    m.dmi(sys_vendor="Gigabyte Technology Co., Ltd.", product_name="H310M S2H", product_version="Default string",
          board_vendor="Gigabyte Technology Co., Ltd.", board_name="H310M S2H", chassis_type=chassis_type,
          bios_vendor="American Megatrends Inc.", bios_version="F13", bios_date="07/03/2019")
    m.acpi_tables("DSDT", "FACP", "APIC", "SSDT1")
    return m


def hackmate_profile_pentium() -> dict:
    """Upstream cannot parse "Pentium Gold G5400" and 3e90 is not in its iGPU table: generation 0."""
    return {
        "cpu_name": "Intel(R) Pentium(R) Gold G5400 CPU @ 3.70GHz", "cpu_vendor": "genuineintel",
        "cpu_codename": "", "cpu_generation": 0, "core_count": 2, "thread_count": 4,
        "gpu_name": "Intel Corporation CoffeeLake-S GT1 [UHD Graphics 610]", "gpu_vendor": "intel",
        "gpu_device_id": "8086:3e90", "gpu_pci_device": 2, "gpu_pci_function": 0,
        "dgpu_name": "", "dgpu_vendor": "", "dgpu_device_id": "",
        "audio_name": "Intel Corporation 300/C240 Series Chipset Family HD Audio",
        "audio_codec": "Realtek ALC887-VD", "audio_pci_device": 31, "audio_pci_function": 3,
        "ethernet_name": "Realtek Semiconductor Co., Ltd. RTL8111/8168/8211/8411 PCI Express Gigabit Ethernet "
                         "Controller",
        "ethernet_chipset": "rtl8111", "ethernet_pci_device": 0, "ethernet_pci_function": 0,
        "wifi_name": "", "wifi_chipset": "", "wifi_pci_device": -1, "wifi_pci_function": -1,
        "platform": "desktop", "has_touchpad": False, "touchpad_type": "n/a", "has_thunderbolt": False,
        "nvme_present": False, "nvme_pci_device": -1, "nvme_pci_function": -1,
        "smbios_model": "MacBookPro15,2", "oc_platform": "Unknown", "resizable_bar": False, "cpu_brand": "Pentium",
        "board_vendor": "gigabyte technology co., ltd.", "board_name": "h310m s2h", "chipset": "H310",
        "virtual_machine": "", "raw_pci": [],
    }


# ---------------------------------------------------------------------------
# A stand-in for HackMate's hardware.py, for testing the bridge without the
# real checkout.  Same function names and the same rules as upstream's
# detect_smbios()/hardware_warnings() for the cases the tests exercise.
# ---------------------------------------------------------------------------
STUB_HARDWARE = r'''
import json
from dataclasses import dataclass, field, asdict
from pathlib import Path

SPEC_VERSION = 1
SMBIOS_MAP = {
    (8, "laptop"): "MacBookPro15,2", (8, "desktop"): "iMac19,1", (9, "desktop"): "iMac19,1",
    (10, "desktop"): "iMac20,1", (10, "laptop"): "MacBookPro16,2", (11, "laptop"): "MacBookPro16,1",
    (11, "desktop"): "MacPro7,1",
}

@dataclass
class HardwareProfile:
    cpu_name: str = ""
    cpu_vendor: str = ""
    cpu_codename: str = ""
    cpu_generation: int = 0
    core_count: int = 0
    thread_count: int = 0
    gpu_name: str = ""
    gpu_vendor: str = ""
    gpu_device_id: str = ""
    dgpu_name: str = ""
    dgpu_vendor: str = ""
    dgpu_device_id: str = ""
    audio_codec: str = ""
    wifi_chipset: str = ""
    platform: str = ""
    smbios_model: str = ""
    oc_platform: str = ""
    raw_pci: list = field(default_factory=list)

def profile_to_dict(profile):
    return asdict(profile)

def profile_from_dict(data):
    fields = HardwareProfile.__dataclass_fields__
    return HardwareProfile(**{k: v for k, v in data.items() if k in fields})

def detect_smbios(profile):
    key = (profile.cpu_generation, profile.platform)
    if profile.cpu_vendor == "amd":
        profile.smbios_model = "MacPro7,1" if profile.platform == "desktop" else "MacBookPro15,2"
    elif key in SMBIOS_MAP:
        profile.smbios_model = SMBIOS_MAP[key]
    else:
        profile.smbios_model = "MacBookPro15,2"

def hardware_warnings(profile):
    out = []
    if profile.cpu_vendor == "amd" and profile.platform == "laptop":
        out.append("AMD laptop CPUs (Ryzen mobile APUs) are not supported by the AMD Vanilla patch set - "
                   "this build will not boot.")
    if profile.wifi_chipset == "intel":
        out.append("AirportItlwm (menu-bar-integrated Intel WiFi) has no upstream build past macOS Sonoma")
    if profile.platform == "desktop" and profile.gpu_vendor == "nvidia":
        out.append("A brand new rule this wizard has never seen.")
    return out

def scan():
    return HardwareProfile(cpu_name="stub")

def save_spec(profile, path, macos_major=0):
    payload = {"hackmate_spec": SPEC_VERSION, "profile": profile_to_dict(profile), "written_by": "stub"}
    Path(path).write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
'''

STUB_KEXTS = r'''
ALC_LAYOUTS = {"ALC257": 11, "ALC256": 11, "ALC1220": 1, "ALC892": 1, "ALC887": 1}

def alc_layout_is_known(codec):
    return any(k.lower() in (codec or "").lower() for k in ALC_LAYOUTS)

def get_alc_layout(codec):
    for k, v in ALC_LAYOUTS.items():
        if k.lower() in (codec or "").lower():
            return v
    return 1
'''


def write_stub_hackmate(directory: str) -> str:
    """Create a fake HackMate ``src`` directory and return its path."""
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, "hardware.py"), "w", encoding="utf-8") as fh:
        fh.write(STUB_HARDWARE)
    with open(os.path.join(directory, "kexts.py"), "w", encoding="utf-8") as fh:
        fh.write(STUB_KEXTS)
    return directory


def real_hackmate_src() -> str:
    """Path of a real HackMate checkout for the optional integration tests, or ""."""
    for cand in (os.environ.get("HACKMATE_SRC", ""), "/opt/hackmate/src"):
        if cand and os.path.isfile(os.path.join(cand, "hardware.py")) and \
                os.path.isfile(os.path.join(cand, "config_gen.py")):
            return cand
    return ""


# ---------------------------------------------------------------------------
# Shared TestCase
# ---------------------------------------------------------------------------
import tempfile  # noqa: E402
import unittest  # noqa: E402


class ProbeCase(unittest.TestCase):
    """Temp dir per test; HackMate's sources are *not* importable unless a test asks for them."""

    def setUp(self):
        from hwprobe import upstream

        tmp = tempfile.TemporaryDirectory(prefix="hwprobe-test-")
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        previous = upstream.get_src()
        self.addCleanup(upstream.set_src, previous)
        upstream.set_src(os.path.join(self.tmp, "no-hackmate-here"))

    def root(self, name: str = "machine") -> str:
        return os.path.join(self.tmp, name)

    def use_stub_hackmate(self) -> str:
        from hwprobe import upstream

        src = write_stub_hackmate(os.path.join(self.tmp, "stub-src"))
        upstream.set_src(src)
        return src

    def use_real_hackmate(self) -> str:
        from hwprobe import upstream

        src = real_hackmate_src()
        if not src:
            self.skipTest("real HackMate checkout not available (set HACKMATE_SRC to its src directory)")
        upstream.set_src(src)
        return src

    @staticmethod
    def by_field(corrections: list[dict]) -> dict:
        return {c["field"]: c for c in corrections}

    @staticmethod
    def by_id(checks: list[dict]) -> dict:
        return {c["id"]: c for c in checks}
