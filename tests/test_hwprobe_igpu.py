"""Grafica Intel nel rapporto per Anathema: OpRegion, tabella video del BIOS (VBT), convertitore LSPCON."""
import base64
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))

from hwprobe import i18n, igpu  # noqa: E402

ASLS = 0x7A000000


def child(dtype, dvo_port, aux, lspcon=False, hdmi=False, dp=False, size=38):
    c = bytearray(size)
    struct.pack_into("<HH", c, 0, 0x100 + dvo_port, dtype)
    c[16] = dvo_port
    c[19] = 0x05
    c[23] = 4 if lspcon else 0
    c[24] = (1 if hdmi else 0) | (2 if dp else 0)
    c[25] = aux
    return bytes(c)


def vbt(children, version=221):
    """Una VBT come quelle vere: intestazione $VBT, BDB con un blocco qualsiasi e poi il blocco 2."""
    csize = len(children[0])
    gen = bytes([0x02, 0, 0, 0, csize]) + b"".join(children)
    blocks = bytes([1]) + struct.pack("<H", 4) + b"\x00" * 4          # blocco 1, da saltare
    blocks += bytes([2]) + struct.pack("<H", len(gen)) + gen
    bdb = b"BIOS_DATA_BLOCK " + struct.pack("<HHH", version, 22, 22 + len(blocks)) + blocks
    head = bytearray(48)
    head[:20] = b"$VBT KABYLAKE      "[:20].ljust(20, b" ")
    struct.pack_into("<HHH", head, 20, 100, 48, 48 + len(bdb))
    struct.pack_into("<I", head, 28, 48)
    return bytes(head) + bdb


def opregion(vbt_bytes, rvda=0, rvds=0, major=2, minor=1):
    op = bytearray(8192)
    op[:16] = b"IntelGraphicsMem"
    struct.pack_into("<I", op, 16, 8)
    op[22], op[23] = minor, major
    struct.pack_into("<QI", op, 0x300 + 186, rvda, rvds)
    if not rvda:
        op[0x400:0x400 + len(vbt_bytes)] = vbt_bytes
    return bytes(op)


NUC8 = [child(0x60D6, 1, 0x10, lspcon=True, hdmi=True, dp=True),     # HDMI B con LSPCON
        child(0x68C6, 8, 0x20, dp=True)]                              # DisplayPort C (USB-C)


class Fixture(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="hml-igpu-t-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        i18n.set_language("it")

    def machine(self, op: bytes, extra: dict | None = None, asls: int = ASLS):
        dev = self.root / "sys/bus/pci/devices/0000:00:02.0"
        dev.mkdir(parents=True)
        for k, v in {"vendor": "0x8086", "device": "0x3ea5", "class": "0x030000", "subsystem_vendor": "0x8086",
                     "subsystem_device": "0x2074", "revision": "0x01"}.items():
            (dev / k).write_text(v + "\n")
        cfg = bytearray(256)
        struct.pack_into("<I", cfg, 0xFC, asls)
        (dev / "config").write_bytes(bytes(cfg))
        mem = self.root / "dev/mem"
        mem.parent.mkdir(parents=True)
        with open(mem, "wb") as fh:                      # file sparso: solo le zone scritte occupano spazio
            fh.seek(asls)
            fh.write(op)
            for addr, data in (extra or {}).items():
                fh.seek(addr)
                fh.write(data)
        return str(mem)


class Parse(Fixture):
    def test_nuc8_ports_and_lspcon(self):
        out = igpu.parse_vbt(vbt(NUC8))
        self.assertEqual(out["version"], 221)
        hdmi, dp = out["children"]
        self.assertEqual((hdmi["port"], hdmi["aux"], hdmi["lspcon"], hdmi["hdmi"], hdmi["dp"]), ("HDMI B", "B", True, True, True))
        self.assertEqual((dp["port"], dp["aux"], dp["lspcon"], dp["hdmi"]), ("DP C", "C", False, False))

    def test_support_bits_empty_like_the_real_nuc8(self):
        """Nella VBT vera dei NUC8 (BIOS 0087, versione 228) i bit di supporto sono vuoti: conta il tipo 0x60D6."""
        real = [child(0x60D6, 7, 0x10, lspcon=True), child(0x60D6, 8, 0x20)]
        b, c = igpu.parse_vbt(vbt(real, version=228))["children"]
        self.assertEqual((b["port"], b["hdmi"], b["dp"], b["lspcon"], b["aux"]), ("DP B", True, True, True, "B"))
        self.assertEqual((c["hdmi"], c["dp"], c["lspcon"]), (True, True, False))

    def test_old_vbt_has_no_lspcon_bit(self):
        out = igpu.parse_vbt(vbt(NUC8, version=180))
        self.assertFalse(out["children"][0]["lspcon"], "the LSPCON bit exists only from version 192")

    def test_garbage_is_an_error_not_an_exception(self):
        self.assertIn("error", igpu.parse_vbt(b"x" * 100))
        self.assertIn("error", igpu.parse_vbt(b"$VBT" + b"\0" * 60))


class HdmiOutputs(Fixture):
    """Quali uscite dichiarare HDMI nel driver dello schermo KBL (Skylake): la live le ricava dalla tabella del BIOS."""

    def test_skylake_board_with_hdmi_on_d(self):
        board = [child(0x60D6, 7, 0x10, hdmi=True, dp=True),        # DisplayPort B (DP++)
                 child(0x60D2, 3, 0x30, hdmi=True)]                 # presa HDMI sull'uscita D
        self.assertEqual(igpu.hdmi_outputs(igpu.parse_vbt(vbt(board, version=200))), "D")

    def test_two_hdmi_sockets(self):
        board = [child(0x60D2, 2, 0x20, hdmi=True), child(0x60D2, 3, 0x30, hdmi=True)]
        self.assertEqual(igpu.hdmi_outputs(igpu.parse_vbt(vbt(board))), "CD")

    def test_nuc8_has_no_native_hdmi(self):
        """L'HDMI dei NUC8 passa dal convertitore LSPCON: resta DisplayPort (lo porta in PCON HMLGraficaIntel)."""
        self.assertEqual(igpu.hdmi_outputs(igpu.parse_vbt(vbt(NUC8))), "no")

    def test_unreadable_table_means_all(self):
        self.assertEqual(igpu.hdmi_outputs({}), "BCD")
        self.assertEqual(igpu.hdmi_outputs(igpu.parse_vbt(b"x" * 100)), "BCD")

    def test_in_the_report(self):
        board = [child(0x60D2, 1, 0x10, hdmi=True), child(0x68C6, 8, 0x20, dp=True)]
        doc = {"gpu": {"device": "0x1912", "subsystem_vendor": "0x1458", "subsystem_device": "0xd000",
                       "revision": "0x06"}, "vbt": igpu.parse_vbt(vbt(board))}
        doc["hdmi_outputs"] = igpu.hdmi_outputs(doc["vbt"])
        self.assertIn("Uscite da dichiarare HDMI per i driver di Apple (Skylake/Kaby Lake): B", igpu.render_text(doc))


def edid(serial=b"ABC123456"):
    e = bytearray(128)
    e[:8] = igpu.EDID_HEADER
    e[8:12] = b"\x30\xe4\x01\x02"
    struct.pack_into("<I", e, 12, 0xDEADBEEF)
    e[54:72] = b"\0\0\0\xff\0" + serial.ljust(13, b" ")
    e[72:90] = b"\0\0\0\xfe\0" + b"LP123WQ1".ljust(13, b" ")
    e[126] = 1
    e[127] = -sum(e[:127]) & 0xFF
    return bytes(e)


class RawData(unittest.TestCase):
    """Quello che serve al simulatore: memoria riservata, EDID, registri e tabella video identica."""

    def test_stolen_memory(self):
        for gms, mb in ((0x01, 32), (0x02, 64), (0x10, 512), (0xF0, 4), (0xF7, 32), (0xFE, 60)):
            cfg = bytearray(256)
            struct.pack_into("<H", cfg, 0x50, gms << 8 | 0xC1)
            self.assertEqual(igpu.stolen_memory(bytes(cfg))["stolen_mb"], mb, hex(gms))
        self.assertEqual(igpu.stolen_memory(b"\0" * 64), {})             # senza permessi se ne leggono solo 64

    def test_low_memory_is_a_warning(self):
        i18n.set_language("it")
        doc = {"gpu": dict.fromkeys(("device", "subsystem_vendor", "subsystem_device", "revision"), "0x5916"),
               "errors": ["ASLS"], "ggc": "0x01c1", "stolen_mb": 32}
        self.assertIn("ATTENZIONE", igpu.render_text(doc))
        self.assertNotIn("ATTENZIONE", igpu.render_text(dict(doc, stolen_mb=64)))

    def test_edid_loses_its_serial_number(self):
        clean = igpu.edid_without_serial(edid())
        self.assertNotIn(b"ABC123456", clean)
        self.assertEqual(clean[12:16], bytes(4))
        self.assertIn(b"LP123WQ1", clean)
        self.assertEqual(sum(clean) & 0xFF, 0)
        self.assertEqual(igpu.edid_without_serial(clean), clean)
        self.assertEqual(igpu.edid_without_serial(bytes(128)), b"")

    def test_panel_registers(self):
        root = Path(tempfile.mkdtemp(prefix="hml-igpu-t-"))
        self.addCleanup(shutil.rmtree, root, True)
        dev = root / "sys/bus/pci/devices/gpu"
        dev.mkdir(parents=True)
        area = bytearray(0x1000000 // 16)
        struct.pack_into("<I", area, 0xC7204, 0x67)
        (dev / "resource0").write_bytes(area)
        on, off = b"\x86\x80\x16\x59\x07\x04", b"\x86\x80\x16\x59\x00\x00"
        self.assertEqual(igpu.panel_registers(str(root), "gpu", on)["PP_CONTROL 0xC7204"], "0x00000067")
        self.assertEqual(igpu.panel_registers(str(root), "gpu", off), {})
        (dev / "power_state").write_text("D3hot\n")
        self.assertEqual(igpu.panel_registers(str(root), "gpu", on), {})


class Collect(Fixture):
    def test_everything_for_the_simulator(self):
        table = vbt(NUC8)
        mem = self.machine(opregion(table))
        dev = self.root / "sys/bus/pci/devices/0000:00:02.0"
        cfg = bytearray((dev / "config").read_bytes())
        cfg[4], cfg[0x51] = 7, 2
        (dev / "config").write_bytes(bytes(cfg))
        (dev / "resource0").write_bytes(bytes(igpu.REGISTERS_SIZE))
        params = self.root / "sys/kernel/boot_params"
        params.mkdir(parents=True)
        (params / "data").write_bytes(bytes(0x140) + edid() + bytes(4096 - 0x140 - 128))
        doc = igpu.collect(str(self.root), mem)
        self.assertEqual((doc["stolen_mb"], doc["errors"]), (64, []))
        igpu.write_files(doc, str(self.root / "out"))
        text = (self.root / "out/grafica-intel.txt").read_text(encoding="utf-8")
        body = text.split("-----BEGIN VBT-----\n")[1].split("\n-----END VBT-----")[0]
        self.assertEqual(base64.b64decode(body), table)
        self.assertIn(f"{len(table)} byte, sha256 {hashlib.sha256(table).hexdigest()}", text)
        self.assertIn("PP_STATUS 0xC7200 = 0x00000000", text)
        self.assertIn("BEGIN EDID", text)

    def test_reserved_memory_of_the_nuc8_uhd620(self):
        """8086:3EA9: the memory reserved by the BIOS is read as for the 3EA5 (IGD Minimum Memory 64 MB)."""
        mem = self.machine(opregion(vbt(NUC8)))
        dev = self.root / "sys/bus/pci/devices/0000:00:02.0"
        (dev / "device").write_text("0x3ea9\n")
        cfg = bytearray((dev / "config").read_bytes())
        cfg[0x51] = 2
        (dev / "config").write_bytes(bytes(cfg))
        doc = igpu.collect(str(self.root), mem)
        self.assertEqual((doc["gpu"]["device"], doc["stolen_mb"]), ("0x3ea9", 64))
        self.assertEqual(igpu.tahoe_driver(doc["gpu"]["device"], False, doc["hdmi_outputs"], doc["stolen_mb"])["model"],
                         "cfl")

    def test_mailbox4(self):
        mem = self.machine(opregion(vbt(NUC8), major=2, minor=0))
        doc = igpu.collect(str(self.root), mem)
        self.assertEqual(doc["vbt_source"], "mailbox 4")
        self.assertEqual(doc["gpu"]["device"], "0x3ea5")
        self.assertTrue(doc["vbt"]["children"][0]["lspcon"])
        text = igpu.render_text(doc)
        self.assertIn("HDMI B: HDMI/DisplayPort (canale AUX B, convertitore LSPCON", text)
        self.assertIn("ha bisogno di una correzione", text)

    def test_rvda_relative_from_opregion_2_1(self):
        big = vbt(NUC8)
        mem = self.machine(opregion(big, rvda=0x10000, rvds=len(big)), extra={ASLS + 0x10000: big})
        doc = igpu.collect(str(self.root), mem)
        self.assertEqual(doc["vbt_source"], "RVDA")
        self.assertEqual(len(doc["vbt"]["children"]), 2)

    def test_no_opregion(self):
        mem = self.machine(b"\0" * 8192)
        doc = igpu.collect(str(self.root), mem)
        self.assertEqual(doc["errors"], ["OpRegion"])
        self.assertIn("non letta: OpRegion", igpu.render_text(doc))

    def test_no_intel_gpu(self):
        self.assertEqual(igpu.collect(str(self.root), "/nonexistent"), {})

    def test_files(self):
        doc = igpu.collect(str(self.root), self.machine(opregion(vbt(NUC8))))
        out = self.root / "out"
        files = igpu.write_files(doc, str(out))
        self.assertEqual(sorted(os.path.basename(f) for f in files), ["grafica-intel.json", "grafica-intel.txt", "vbt.bin"])
        self.assertEqual((out / "vbt.bin").read_bytes()[:4], b"$VBT")
        self.assertNotIn("vbt_b64", json.loads((out / "grafica-intel.json").read_text()))

    def test_in_the_anathema_report(self):
        self.machine(opregion(vbt(NUC8)))
        out = self.root / "rapporto"
        env = dict(os.environ, PYTHONPATH=str(LIB), HML_LANG="it")
        proc = subprocess.run([sys.executable, "-m", "hwprobe", "--root", str(self.root), "--anathema", "--json",
                               "--anathema-out", str(out)], capture_output=True, text=True, env=env, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        rep = json.loads(proc.stdout)
        self.assertIn("GRAFICA INTEL", rep["text"])
        self.assertTrue(rep["igpu"]["vbt"]["children"][0]["lspcon"])
        self.assertIn(str(out / "vbt.bin"), rep["files"])


# F30: un PC fisso Coffee Lake (come un mini PC per ufficio): due DisplayPort (DP++) sulle uscite B e C, una porta
# «flex» con la presa HDMI sull'uscita D
DESKTOP = [child(0x60D6, 7, 0x10, hdmi=True, dp=True), child(0x60D6, 8, 0x20, hdmi=True, dp=True),
           child(0x60D2, 3, 0x00, hdmi=True)]


class DesktopUhd630(Fixture):
    """F30: la UHD 630 dei PC fissi Coffee Lake (3E92, 3E98, 3E91) con la piattaforma da fisso 0x3E9B0007."""

    def test_every_desktop_id_gets_the_desktop_platform(self):
        for dev in ("0x3e92", "3E98", "3e91"):
            plan = igpu.tahoe_driver(dev, False, "D", 64)
            self.assertEqual((plan["model"], plan["platform"], plan["hdmi"], plan["name"], plan["needs_mb"]),
                             ("cfl", "3e9b0007", "no", "UHD 630", 0), dev)
            self.assertEqual(plan["hdmi_native"], "D", "the HDMI socket is only reported: Tahoe's CFL driver skips it")

    def test_no_identity_change(self):
        """3E92, 3E98 e 3E91 sono già nell'elenco dei driver di Tahoe: HMLGraficaIntel si attacca senza hml-device-id,
        e le voci dei NUC8 restano come sono (3EA5 senza identità, 3EA9 come 3E9B, LSPCON in PCON)."""
        import plistlib
        plist = Path(__file__).resolve().parent.parent / "tools/ricerca-igpu/HMLGraficaIntel/Info.plist"
        pers = plistlib.loads(plist.read_bytes())["IOKitPersonalities"]
        desk = pers["UHD630-fisso"]
        self.assertEqual(desk["IOPCIMatch"].split(), ["0x3E928086", "0x3E988086", "0x3E918086"])
        for key in ("hml-device-id", "hml-lspcon-pcon", "hml-ig-platform-id"):
            self.assertNotIn(key, desk)
        self.assertEqual(pers["NUC8"].get("hml-lspcon-pcon"), 1)
        self.assertEqual(pers["NUC8-UHD620"].get("hml-device-id"), 0x3E9B)

    def test_nuc8_keeps_the_drivers_platform(self):
        for dev in ("3ea5", "3ea9"):
            self.assertEqual(igpu.tahoe_driver(dev, False, "BCD", 64)["platform"], "", dev)

    def test_reserved_memory(self):
        self.assertEqual(igpu.PLATFORM_MB["3e9b0007"], 58)
        self.assertEqual(igpu.tahoe_driver("3e92", False, "no", 32)["needs_mb"], 58, "32 MB of DVMT: raise it to 64")
        self.assertEqual(igpu.tahoe_driver("3e92", False, "no", 64)["needs_mb"], 0)

    def test_hdmi_sockets_from_the_table(self):
        self.assertEqual(igpu.tahoe_driver("3e92", False, "no")["hdmi_native"], "", "only DisplayPort: nothing to say")
        self.assertEqual(igpu.tahoe_driver("3e92", False, "")["hdmi_native"], "BCD", "unreadable table")
        self.assertEqual(igpu.hdmi_outputs(igpu.parse_vbt(vbt(DESKTOP))), "D")

    def test_not_on_laptops(self):
        self.assertEqual(igpu.tahoe_driver("3e92", True, "no"), {}, "laptops need a platform with the eDP panel")

    def test_collect_reads_the_reserved_memory(self):
        mem = self.machine(opregion(vbt(DESKTOP)))
        dev = self.root / "sys/bus/pci/devices/0000:00:02.0"
        (dev / "device").write_text("0x3e92\n")
        cfg = bytearray((dev / "config").read_bytes())
        cfg[0x51] = 2
        (dev / "config").write_bytes(bytes(cfg))
        doc = igpu.collect(str(self.root), mem)
        self.assertEqual((doc["gpu"]["device"], doc["stolen_mb"], doc["hdmi_outputs"]), ("0x3e92", 64, "D"))
        plan = igpu.tahoe_driver(doc["gpu"]["device"], False, doc["hdmi_outputs"], doc["stolen_mb"])
        self.assertEqual((plan["platform"], plan["hdmi_native"]), ("3e9b0007", "D"))

    def test_chiavetta_changes_the_default_platform(self):
        """chiavetta-intel.sh: getPlatformID del driver CFL di Tahoe («mov eax, 0x3ea50000») diventa 0x3E9B0007 con
        HML_IGPU=3e9b0007 (provato su un file finto con la sola istruzione)."""
        text = (Path(__file__).resolve().parent.parent / "tools/ricerca-igpu/chiavetta-intel.sh").read_text(encoding="utf-8")
        i = text.index('if [ -n "${HML_IGPU:-}" ] && [ "$MODELLO" = cfl ]; then')
        code = text[text.index("<<'PYEND'\n", i) + 10:text.index("\nPYEND", i)]
        tmp = self.root / "fb"
        tmp.write_bytes(b"\x90" * 16 + bytes.fromhex("b80000a53ee960ffffff") + b"\x90" * 16)
        out = subprocess.run([sys.executable, "-I", "-c", code, str(tmp), "3e9b0007"], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn(bytes.fromhex("b807009b3ee960ffffff"), tmp.read_bytes())


class TahoeDriver(unittest.TestCase):
    """La variante dei driver Intel di Tahoe per macOS 27 (tools/ricerca-igpu)."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="hml-igpu-"))
        self.addCleanup(shutil.rmtree, self.root, True)

    def put(self, path, text):
        f = self.root / "sys" / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text + "\n")

    def test_simulated_models(self):
        nuc = igpu.tahoe_driver("0x3ea5", False, "no")
        self.assertEqual((nuc["model"], nuc["platform"], nuc["simulated"]), ("cfl", "", True))
        hd530 = igpu.tahoe_driver("0x1912", False, "D")
        self.assertEqual((hd530["model"], hd530["platform"], hd530["hdmi"], hd530["simulated"]),
                         ("skl", "59120000", "D", True))
        self.assertEqual(igpu.tahoe_driver("1912", False, "")["hdmi"], "BCD", "unreadable table: every output")

    def test_nuc8_with_uhd620_uses_the_nuc8_variant(self):
        """NUC8 of the BE series with the UHD 620 (8086:3EA9, mini PC): the same variant (and the same ready-made loader
        of the kit) as the Iris Plus 655, with the same reserved memory."""
        uhd, iris = igpu.tahoe_driver("0x3ea9", False, "BCD", 64), igpu.tahoe_driver("3ea5", False, "BCD", 64)
        self.assertEqual((uhd["model"], uhd["platform"], uhd["hdmi"], uhd["memory"], uhd["needs_mb"], uhd["name"]),
                         ("cfl", "", "no", "", 0, "UHD 620"))
        self.assertEqual({k: v for k, v in uhd.items() if k != "name"}, {k: v for k, v in iris.items() if k != "name"})
        self.assertEqual(igpu.tahoe_driver("3ea9", False, "B", 32)["needs_mb"], 58, "the BIOS minimum must be 64 MB")
        self.assertEqual(igpu.tahoe_driver("3ea9", True, "B"), {}, "not on laptops: no eDP panel in this variant")

    def test_metal_says_how_far_it_was_tested(self):
        self.assertEqual(igpu.tahoe_driver("3ea5", False)["metal"], "desktop")
        self.assertEqual(igpu.tahoe_driver("3ea9", False)["metal"], "desktop", "UHD 620 of the NUC8 as 3E9B")
        self.assertEqual(igpu.tahoe_driver("1912", False)["metal"], "desktop")
        self.assertEqual(igpu.tahoe_driver("3e92", False)["metal"], "desktop", "desktop UHD 630, DisplayPort monitor")
        self.assertEqual(igpu.tahoe_driver("3e98", False)["metal"], "never", "same driver, never tried")
        self.assertEqual(igpu.tahoe_driver("5916", True)["metal"], "desktop")
        self.assertEqual(igpu.tahoe_driver("5916", True, "no", 32)["metal"], "desktop", "32 MB: driver corrected")
        for dev, laptop in (("5912", False), ("1916", True), ("191b", True)):
            self.assertEqual(igpu.tahoe_driver(dev, laptop)["metal"], "never", dev)

    def test_laptops(self):
        for dev in igpu.KBL_LAPTOP:
            plan = igpu.tahoe_driver(dev, True, "B")
            self.assertEqual((plan["model"], plan["platform"], plan["hdmi"]), ("skl", "59160000", "no"), dev)
            self.assertEqual(plan["simulated"], dev == "5916", dev)

    def test_reserved_memory(self):
        def mem(dev, laptop, mb):
            plan = igpu.tahoe_driver(dev, laptop, "B", mb)
            return plan["memory"], plan["needs_mb"], plan["stolen_mb"]
        self.assertEqual(mem("5916", True, 32), ("19,9", 0, 32), "Dell Latitude 5285: 32 MB, no BIOS option")
        self.assertEqual(mem("1916", True, 32), ("19,9", 0, 32))
        self.assertEqual(mem("5916", True, 64), ("", 0, 64))
        self.assertEqual(mem("5916", True, 35), ("", 0, 35))
        self.assertEqual(mem("5916", True, 28), ("", 35, 28), "not even with the smaller request")
        self.assertEqual(mem("5916", True, 0), ("", 35, 0))
        self.assertEqual(mem("5916", True, None), ("", 0, None), "unknown: the driver stays as it is")
        self.assertEqual(mem("1912", False, 32), ("", 39, 32), "the fix knows one platform only")
        self.assertEqual(mem("1912", False, 64), ("", 0, 64))
        self.assertEqual(mem("3ea5", False, 32), ("", 58, 32))
        self.assertEqual(mem("3ea5", False, 64), ("", 0, 64))

    def test_the_iso_has_every_file_the_script_uses(self):
        import re
        top = Path(__file__).resolve().parent.parent
        script = (top / "tools/ricerca-igpu/chiavetta-intel.sh").read_text(encoding="utf-8")
        copied = (top / "scripts/03-configure-autostart.sh").read_text(encoding="utf-8")
        used = set(re.findall(r"\$RICERCA/([\w.-]+)", script))
        self.assertEqual(used, {"HMLGraficaIntel", "memoria-kbl.py", "ioaudiohda-compila.sh", "audio-hdmi.py",
                                "collezione-anathema.py"})
        self.assertNotIn("/ricerca/", script.replace("tools/ricerca-igpu", ""), "in the live the folder is another one")
        for name in used:
            self.assertIn(f"tools/ricerca-igpu/{name}\"", copied)
            self.assertTrue((top / "tools/ricerca-igpu" / name).exists(), name)

    def test_the_script_runs_without_audio(self):
        """The live does not pass HML_AUDIO when there is no audio: the script must not stop on an unset variable
        (set -u). HML_RETE wrong on purpose: it stops at the check right after the audio one, before touching /work."""
        import os
        import subprocess
        top = Path(__file__).resolve().parent.parent
        env = {k: v for k, v in os.environ.items() if not k.startswith(("HML_", "M27_"))}
        env.update(ANATHEMA_REV="0" * 40, LICENZE_APPLE="AGREE", HML_RETE="prova")
        out = subprocess.run(["bash", str(top / "tools/ricerca-igpu/chiavetta-intel.sh")], env=env,
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 3, out.stderr)
        self.assertIn("HML_RETE sconosciuto", out.stdout)
        self.assertNotIn("unbound", out.stderr)

    def test_nothing_for_the_others(self):
        # Coffee Lake portatile o dei Mac mini, Iris Xe, Haswell; e chi non è nella forma prevista (mini PC con HD 620,
        # 3EA5 portatile, UHD 630 da fisso in un portatile)
        for dev, laptop in (("3e9b", False), ("3e92", True), ("9a49", True), ("0412", False), ("5916", False), ("3ea5", True),
                            ("1912", True), ("", False)):
            self.assertEqual(igpu.tahoe_driver(dev, laptop, "B"), {}, (dev, laptop))

    def test_skylake_ids_are_those_of_our_kext(self):
        import plistlib
        plist = Path(__file__).resolve().parent.parent / "tools/ricerca-igpu/HMLGraficaIntel/Info.plist"
        kext = {m[2:6].lower() for p in plistlib.loads(plist.read_bytes())["IOKitPersonalities"].values()
                for m in p["IOPCIMatch"].split()}
        native = {"5916", "5912"}                                      # già nell'elenco del driver di Tahoe
        self.assertEqual(kext, (set(igpu.CFL_NUC) | set(igpu.CFL_DESKTOP) | set(igpu.KBL_LAPTOP)
                                | set(igpu.KBL_DESKTOP)) - native)

    def test_nuc8_uhd620_is_presented_as_a_mac_mini_gt2(self):
        """3EA9 (UHD 620, GT2, 24 EU) becomes 3E9B (UHD 630 GT2 of the Mac mini 2018), never 3EA5 (GT3), and its HDMI
        goes through the same LSPCON as the other NUC8 of the BE series."""
        import plistlib
        plist = Path(__file__).resolve().parent.parent / "tools/ricerca-igpu/HMLGraficaIntel/Info.plist"
        pers = {p["IOPCIMatch"]: p for p in plistlib.loads(plist.read_bytes())["IOKitPersonalities"].values()}
        uhd = pers["0x3EA98086"]
        self.assertEqual((uhd["hml-device-id"], uhd["hml-lspcon-pcon"]), (0x3E9B, 1))
        self.assertNotIn("hml-ig-platform-id", uhd, "the driver's default platform, as for the 3EA5")
        self.assertNotIn("hml-device-id", pers["0x3EA58086"], "3EA5 is in Tahoe's list")

    def test_laptop_from_the_chassis_or_the_battery(self):
        self.assertFalse(igpu.is_laptop(str(self.root)))
        self.put("class/dmi/id/chassis_type", "10")
        self.assertTrue(igpu.is_laptop(str(self.root)))
        self.put("class/dmi/id/chassis_type", "35")                    # mini PC
        self.put("class/power_supply/BAT0/type", "Battery")
        self.assertFalse(igpu.is_laptop(str(self.root)))
        self.put("class/dmi/id/chassis_type", "2")                     # sconosciuto: decide la batteria
        self.assertTrue(igpu.is_laptop(str(self.root)))

    def test_ethernet(self):
        def card(name, vendor, device, klass):
            for k, v in (("vendor", vendor), ("device", device), ("class", klass)):
                self.put(f"bus/pci/devices/{name}/{k}", v)
        self.assertEqual(igpu.ethernet_em(str(self.root)), "")
        card("a", "0x10ec", "0x8168", "0x020000")                       # Realtek
        card("b", "0x8086", "0x15f3", "0x020000")                       # I225: un altro driver, non quello di M27_NET
        card("c", "0x8086", "0x2723", "0x028000")                       # Wi-Fi
        self.assertEqual(igpu.ethernet_em(str(self.root)), "")
        card("d", "0x8086", "0x15b8", "0x020000")                       # I219-V
        self.assertEqual(igpu.ethernet_em(str(self.root)), "15b8")
        self.assertEqual(igpu.wifi_itlwm(str(self.root)), "", "AX200: Anathema's own driver, not itlwm")
        self.assertEqual(igpu.wifi_anathema(str(self.root)), "2723")
        card("e", "0x8086", "0x24fd", "0x028000")                       # 8265, quella del Latitude 5285
        self.assertEqual(igpu.wifi_itlwm(str(self.root)), "24fd")
        self.assertEqual(igpu.wifi_anathema(str(self.root)), "2723", "the 8265 is itlwm's, not Anathema's")

    def test_wifi_for_anathemas_driver(self):
        def card(name, vendor, device, klass):
            for k, v in (("vendor", vendor), ("device", device), ("class", klass)):
                self.put(f"bus/pci/devices/{name}/{k}", v)
        self.assertEqual(igpu.wifi_anathema(str(self.root)), "")
        card("00:14.3", "0x8086", "0x9df0", "0x040300")                 # the right ID with the wrong class
        self.assertEqual(igpu.wifi_anathema(str(self.root)), "")
        card("00:14.3", "0x8086", "0x9df0", "0x028000")                 # 9560 CNVi, the NUC8's
        self.assertEqual(igpu.wifi_anathema(str(self.root)), "9df0")
        self.assertEqual(igpu.wifi_itlwm(str(self.root)), "")
        self.assertFalse(igpu.WIFI_ANATHEMA & igpu.WIFI_ITLWM, "one card, one road")
        self.assertTrue({"9df0", "a370", "2526", "2723", "2725", "06f0", "51f0"} <= igpu.WIFI_ANATHEMA)


    def test_ethernet_driver_chosen_from_the_pci_ids(self):
        """ethernet_anathema(): the network goes with the Intel drivers by itself, with the switch the card needs."""
        def card(name, vendor, device, klass="0x020000"):
            for k, v in (("vendor", vendor), ("device", device), ("class", klass)):
                self.put(f"bus/pci/devices/{name}/{k}", v)
        self.assertEqual(igpu.ethernet_anathema(str(self.root)), {}, "no network card")
        card("0000:00:14.3", "0x8086", "0x2723", "0x028000")             # Wi-Fi: non conta
        card("0000:01:00.0", "0x8086", "0x15f3")                         # I225: un altro driver, non c'è
        self.assertEqual(igpu.ethernet_anathema(str(self.root)), {})
        card("0000:03:00.0", "0x10ec", "0x8168")                         # Realtek RTL8111 (il PC di un amico, Z270)
        self.assertEqual(igpu.ethernet_anathema(str(self.root)), {"driver": "re", "rete": "re", "id": "10ec:8168"})
        card("0000:02:00.0", "0x1969", "0xe0a1")                         # Killer E2400, prima per indirizzo
        self.assertEqual(igpu.ethernet_anathema(str(self.root)), {"driver": "alc", "rete": "alc", "id": "1969:e0a1"})
        card("0000:00:1f.6", "0x8086", "0x15b8")                         # I219-V: l'Intel vince
        self.assertEqual(igpu.ethernet_anathema(str(self.root)), {"driver": "em", "rete": "1", "id": "8086:15b8"})
        self.assertEqual(igpu.ethernet_em(str(self.root)), "15b8")

    def test_nuc8_ethernet_goes_with_the_intel_drivers(self):
        """NUC8 (Iris Plus 655, 8086:3EA5): its I219-V (15BE, or 15BC on other boards of the series) is AnathemaEM's,
        so the Intel drivers take the network by themselves (HML_RETE=1)."""
        for k, v in (("vendor", "0x8086"), ("device", "0x3ea5"), ("class", "0x030000")):
            self.put(f"bus/pci/devices/0000:00:02.0/{k}", v)
        self.assertEqual(igpu.tahoe_driver("3ea5", False, "no")["model"], "cfl")
        for dev in ("15be", "15bc"):
            with self.subTest(dev=dev):
                for k, v in (("vendor", "0x8086"), ("device", f"0x{dev}"), ("class", "0x020000")):
                    self.put(f"bus/pci/devices/0000:00:1f.6/{k}", v)
                self.assertEqual(igpu.ethernet_anathema(str(self.root)), {"driver": "em", "rete": "1", "id": f"8086:{dev}"})
                self.assertEqual(igpu.ethernet_em(str(self.root)), dev)

    def test_ethernet_ids_are_those_of_anathema(self):
        """The lists match the IOPCIMatch of AnathemaRE and AnathemaALC at the pinned version (when the source is here)."""
        import plistlib
        import re
        sys.path.insert(0, str(LIB))
        import hmlanathema
        src = Path("/home/user/summythq/anathema")
        if not (src / ".git").exists():
            self.skipTest("no Anathema source here")
        for kext, ids in (("AnathemaRE", igpu.ETHERNET_RE), ("AnathemaALC", igpu.ETHERNET_ALC)):
            out = subprocess.run(["git", "-C", str(src), "show", f"{hmlanathema.ANATHEMA_REV}:tools/m27/kext/{kext}/Info.plist"],
                                 capture_output=True)
            if out.returncode:
                self.skipTest("this version is not in the local source")
            pers = plistlib.loads(out.stdout)["IOKitPersonalities"].values()
            match = {f"{m[6:10]}:{m[2:6]}".lower() for p in pers for m in re.findall(r"0x[0-9a-fA-F]{8}", p["IOPCIMatch"])}
            self.assertEqual(match, set(ids), kext)


if __name__ == "__main__":
    unittest.main()
