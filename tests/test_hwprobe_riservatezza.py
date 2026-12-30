"""hwprobe: niente dati personali nel rapporto (codici 8S di Lenovo, MSDM, DMI.bin) e i dati in più per i driver
(elenco USB con bcdDevice, stato delle porte PCIe, intestazioni ACPI, rfkill, HID, inventario nel formato di Anathema)."""

from __future__ import annotations

import json
import os
import struct
import unittest

import hwprobe_fixtures as fx

import hwprobe
from hwprobe import acpi, anathema, dmi, pci, report
from hwprobe.util import clean_label

SERIAL = "8SSC20X12345L1HF00000AB"          # 8S, codice del pezzo, numero di serie (forma dei codici Lenovo)
PRODUCT_SERIAL = "5285ABC1"
UUID = bytes(range(1, 17))


def read(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read()


def smbios(stype: int, formatted: bytes, *strings: str) -> bytes:
    body = bytes([stype, 4 + len(formatted)]) + b"\x00\x00" + formatted
    tail = b"".join(s.encode() + b"\x00" for s in strings) + b"\x00" if strings else b"\x00\x00"
    return body + tail


def dmi_table() -> bytes:
    # tipo 1: produttore 1, prodotto 2, versione 3, seriale 4, UUID, wake-up, SKU 5, famiglia 6
    t1 = smbios(1, bytes([1, 2, 3, 4]) + UUID + bytes([6, 5, 6]), "Dell Inc.", "Latitude 5285", "x", PRODUCT_SERIAL,
                "07DC", "Latitude")
    t2 = smbios(2, bytes([1, 2, 3, 4, 5]), "Dell Inc.", "0RFD4K", "A00", "/ABC123/CNFOO0012345/", "Asset-77")
    t11 = smbios(11, bytes([2]), "Dell System", PRODUCT_SERIAL)
    end = smbios(127, b"")
    return t1 + t2 + t11 + end


def lenovo_camera(m: fx.Machine, xhci: str = "00:14.0") -> None:
    base = f"{m.pci_dir(xhci)}/usb1"
    d = f"{base}/1-8"
    m.file(f"{d}/idVendor", "04f2")
    m.file(f"{d}/idProduct", "b67c")
    m.file(f"{d}/bcdDevice", "0018")
    m.file(f"{d}/version", " 2.01")
    m.file(f"{d}/bDeviceClass", "ef")
    m.file(f"{d}/bDeviceSubClass", "02")
    m.file(f"{d}/bDeviceProtocol", "01")
    m.file(f"{d}/speed", "480")
    m.file(f"{d}/manufacturer", SERIAL)
    m.file(f"{d}/product", "Integrated Camera")
    m.link("/sys/bus/usb/devices/1-8", d)
    i = f"{d}/1-8:1.0"
    m.file(f"{i}/bInterfaceNumber", "00")
    m.file(f"{i}/bInterfaceClass", "0e")
    m.file(f"{i}/bInterfaceSubClass", "01")
    m.file(f"{i}/bInterfaceProtocol", "00")
    m.driver_link(i, "uvcvideo", bus="usb")
    m.link("/sys/bus/usb/devices/1-8:1.0", i)


def root_port_config(link_up: bool) -> bytes:
    cfg = bytearray(fx.Machine.config_space(0x8086, 0x9d10, 0x060400))
    cfg[0x06] |= 0x10                                   # c'è l'elenco delle capacità
    cfg[0x34] = 0x40
    cfg[0x40], cfg[0x41] = 0x10, 0x00                   # PCI Express, ultima
    struct.pack_into("<H", cfg, 0x42, (0x4 << 4) | (1 << 8))      # porta radice, con slot
    struct.pack_into("<I", cfg, 0x4C, 0x3 | (1 << 4) | (1 << 20))  # 8 GT/s x1, DLL Active Reporting
    struct.pack_into("<H", cfg, 0x52, (0x1 | (1 << 4) | (1 << 13)) if link_up else 0)
    struct.pack_into("<I", cfg, 0x54, 1 << 6)           # hot-plug
    struct.pack_into("<H", cfg, 0x5A, (1 << 6) if link_up else 0)
    return bytes(cfg)


class Riservatezza(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp(prefix="hwprobe-riserv-")
        self.addCleanup(__import__("shutil").rmtree, self.tmp, True)

    def machine(self):
        root = os.path.join(self.tmp, "pc")
        m = fx.build_thinkpad_t480s(root)
        return root, m

    def test_clean_label(self):
        self.assertEqual(clean_label(SERIAL), "(part code)")
        self.assertEqual(clean_label(SERIAL + " Integrated RGB Camera"), "(part code) Integrated RGB Camera")
        for same in ("USB Receiver", "8S", "Model 8S2000", "Kamera 8Sx", ""):
            self.assertEqual(clean_label(same), same)
        self.assertEqual(clean_label("Mouse 8c:16:45:aa:bb:cc"), "Mouse xx:xx:xx:xx:xx:xx")
        self.assertEqual(clean_label("a\x01b\nseconda riga"), "a b")
        self.assertEqual(len(clean_label("x" * 300)), 80)
        self.assertEqual(clean_label(None), "")

    def test_lenovo_camera_serial_never_saved(self):
        root, m = self.machine()
        lenovo_camera(m)
        m.acpi_tables("MSDM")
        m.dmi_table(dmi_table())
        facts = hwprobe.collect(root)
        cam = next(d for d in facts["usb"]["devices"] if d["ids"] == "04f2:b67c")
        self.assertEqual(cam["name"], "(part code) Integrated Camera")
        self.assertEqual(cam["detail"]["bcd_device"], "0018")
        self.assertEqual(cam["detail"]["interfaces"], [{"number": 0, "class": "0e/01/00", "driver": "uvcvideo"}])
        self.assertEqual(cam["controller"], "0000:00:14.0")
        out = os.path.join(self.tmp, "rapporto")
        written = hwprobe.write_report(facts, out)
        everything = b"".join(read(p) for p in written)
        self.assertNotIn(SERIAL.encode(), everything)
        self.assertNotIn("L1HF00000AB", anathema.inventory_text(facts))

    def test_usb_ports_say_what_the_firmware_says_and_nothing_of_the_device(self):
        root, m = self.machine()
        lenovo_camera(m)
        hub = f"{m.pci_dir('00:14.0')}/usb1"
        for port, kind in ((10, "not used"), (8, "hardwired"), (1, "hotplug"), (2, "")):
            m.file(f"{hub}/1-0:1.0/usb1-port{port}/connect_type", kind)
        facts = hwprobe.collect(root)
        ports = next(h for h in facts["usb"]["root_hubs"] if h["bus_port"] == "usb1")["port_list"]
        self.assertEqual([(p["port"], p["type"], p["in_use"]) for p in ports if p["port"] != 2],
                         [(1, "hotplug", False), (8, "hardwired", True), (10, "not used", False)])
        self.assertEqual(ports[1]["type"], "unknown")
        self.assertEqual({tuple(p) for p in ports}, {("port", "type", "in_use")})
        text = report.render_text(facts)
        row = next(line for line in text.splitlines() if line.startswith("  xHCI 0000:00:14.0"))
        self.assertIn("1 hotplug, 2", row)
        self.assertIn("8+ hardwired, 10 not used", row)
        self.assertRegex(row, "xHCI 0000:00:14.0 8086:[0-9a-f]{4} ")
        self.assertNotIn("Camera", row)
        self.assertIn("Porte USB (scheda madre: ", text)

    def test_msdm_slic_and_dmi_are_not_copied(self):
        root, m = self.machine()
        m.acpi_tables("MSDM", "SLIC")
        m.dmi_table(dmi_table())
        facts = hwprobe.collect(root)
        out = os.path.join(self.tmp, "rapporto")
        written = hwprobe.write_report(facts, out)
        rel = sorted(os.path.relpath(p, out) for p in written)
        self.assertNotIn("acpi/MSDM.aml", rel)
        self.assertNotIn("acpi/SLIC.aml", rel)
        self.assertIn("acpi/DSDT.aml", rel)
        self.assertFalse(any(r.startswith("dmi/") for r in rel))
        everything = b"".join(read(p) for p in written)
        for secret in (PRODUCT_SERIAL.encode(), b"CNFOO0012345", b"Asset-77", UUID):
            self.assertNotIn(secret, everything)
        with open(os.path.join(out, "rapporto-hardware.txt"), encoding="utf-8") as fh:
            self.assertIn("MSDM", fh.read())

    def test_scrub_table_odd_input(self):
        for data in (None, b"", b"\x01", b"\x01\x02\x00\x00", b"\xff" * 40, dmi_table()[:30]):
            self.assertIsInstance(dmi.scrub_table(data), bytes)

    def test_bluetooth_touchpad_name_is_not_saved(self):
        root, m = self.machine()
        m.input_device(0x05, 0x004C, 0x0265, "Anna's Magic Trackpad",
                       "/devices/virtual/misc/uhid/0005:004C:0265.0001/input/input30", prop=0x05, abs_bits="2608000 3")
        facts = hwprobe.collect(root)
        self.assertIn("(bluetooth)", [t["name"] for t in facts["input"]["touchpads"]])
        self.assertNotIn("Anna", json.dumps(facts))


class DatiInPiu(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp(prefix="hwprobe-extra-")
        self.addCleanup(__import__("shutil").rmtree, self.tmp, True)

    def test_pcie_port_link_state(self):
        up = pci.parse_config(root_port_config(True))["pcie"]
        self.assertTrue(up["dll_link_active"] and up["dll_active_reporting"] and up["hotplug_capable"])
        self.assertTrue(up["presence_detect"])
        self.assertEqual((up["link_speed_max"], up["link_width_max"]), (3, 1))
        down = pci.parse_config(root_port_config(False))["pcie"]
        self.assertFalse(down["dll_link_active"] or down["presence_detect"])

    def test_acpi_header(self):
        head = acpi.table_header(b"DSDT" + struct.pack("<I", 1234) + b"\x02\x00" + b"DELL  " + b"CBX3    "
                                 + struct.pack("<I", 0x1072009) + b"INTL" + struct.pack("<I", 0x20160527))
        self.assertEqual((head["signature"], head["oem_id"], head["oem_table_id"], head["oem_revision"],
                          head["creator_id"], head["length"]), ("DSDT", "DELL", "CBX3", "01072009", "INTL", 1234))
        self.assertIsNone(acpi.table_header(b"short"))

    def test_extra_sections(self):
        root = os.path.join(self.tmp, "pc")
        m = fx.build_thinkpad_t480s(root)
        m.file("/sys/class/rfkill/rfkill0/type", "wlan")
        m.file("/sys/class/rfkill/rfkill0/name", "phy0")
        m.file("/sys/class/rfkill/rfkill0/soft", "0")
        m.file("/sys/class/rfkill/rfkill0/hard", "1")
        m.file("/sys/power/mem_sleep", "[s2idle]")
        m.file("/sys/devices/system/clocksource/clocksource0/current_clocksource", "tsc")
        h = "/sys/bus/hid/devices/0018:06CB:76AF.0001"
        m.file(f"{h}/uevent", "DRIVER=hid-multitouch\nHID_ID=0018:000006CB:000076AF\nHID_NAME=DLL07BE:01 06CB:76AF\n"
                              "HID_PHYS=i2c-DLL07BE:01\nHID_UNIQ=8c:16:45:aa:bb:cc\nMODALIAS=hid:b0018g0004v000006CBp000076AF")
        m.file(f"{h}/report_descriptor", b"\x05\x01\x09\x02")
        m.file("/proc/asound/card0/codec#0", "Codec: Realtek ALC225\nNode 0x12 [Pin Complex] wcaps 0x40040b")
        facts = hwprobe.collect(root)
        ex = facts["extra"]
        self.assertEqual(ex["rfkill"], [{"name": "phy0", "type": "wlan", "soft_blocked": False, "hard_blocked": True}])
        self.assertEqual(ex["sleep"]["mem_sleep"], "[s2idle]")
        self.assertEqual(ex["clocksource"]["current"], "tsc")
        self.assertIn("constant_tsc", ex["cpu_flags"])
        self.assertEqual(ex["hid"][0]["driver"], "hid-multitouch")
        self.assertEqual(ex["hid"][0]["descriptor_bytes"], 4)
        self.assertNotIn("8c:16:45", json.dumps(facts))
        out = os.path.join(self.tmp, "rapporto")
        rel = sorted(os.path.relpath(p, out) for p in hwprobe.write_report(facts, out))
        for expected in ("audio/card0-codec0.txt", "hid/0018_06CB_76AF.0001.bin", anathema.INVENTORY_NAME):
            self.assertIn(expected, rel)

    def test_inventory_in_anathemas_format(self):
        root = os.path.join(self.tmp, "pc")
        m = fx.build_thinkpad_t480s(root)
        lenovo_camera(m)
        facts = hwprobe.collect(root)
        facts["acpi"]["table_headers"]["DSDT"] = {"signature": "DSDT", "length": 9, "revision": 2, "oem_id": "LENOVO",
                                                 "oem_table_id": "SKL", "oem_revision": "00000000",
                                                 "creator_id": "INTL", "creator_revision": "20160527"}
        text = anathema.inventory_text(facts)
        self.assertTrue(text.startswith("# anathema hwprobe 1\n"))
        sections = {}
        cur = None
        for line in text.splitlines():
            if line.startswith("[") and line.endswith("]"):
                cur = line[1:-1]
                sections[cur] = {}
            elif cur and "=" in line:
                key, _, value = line.partition("=")
                sections[cur][key] = value
                self.assertLessEqual(len(value), 80)
        self.assertEqual(sections["system"]["firmware"], "uefi")
        self.assertEqual(sections["pci 0000:00:14.0"]["class"], "0c0330")
        self.assertEqual(sections["usbhc 0000:00:14.0"]["kind"], "xhci")
        cam = sections["usb 1-8"]
        self.assertEqual((cam["vendor"], cam["product"], cam["bcd_device"], cam["bcd_usb"], cam["class"], cam["port"]),
                         ("04f2", "b67c", "0018", "0201", "ef", "8"))
        self.assertEqual(cam["interfaces"], "0:0e/01/00")
        self.assertEqual(cam["drivers"], "0:uvcvideo")
        self.assertEqual(sections["hda hwC0D0"]["vendor_id"], "10ec0257")
        self.assertEqual(sections["acpi DSDT"]["oem_table_id"], "SKL")
        for odd in (None, {}, {"pci": "x", "usb": {"devices": [1, {"ids": "zz"}]}, "audio": {"codecs": [None]}}):
            self.assertTrue(anathema.inventory_text(odd).startswith("# anathema hwprobe 1"))


if __name__ == "__main__":
    unittest.main()
