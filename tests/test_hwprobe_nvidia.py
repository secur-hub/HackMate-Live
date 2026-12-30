"""NVIDIA Turing (GTX 1660) e NVClean: su quale uscita è il monitor e quando serve nvc_60hz=1.

Tutto con dati finti: albero sysfs finto, BAR0 finta (file rado), ROM con una DCB costruita qui (mai una VBIOS vera),
EDID inventati senza numero di serie.
"""
import contextlib
import io
import json
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIB = HERE.parent / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))
sys.path.insert(0, str(HERE))

import hwprobe  # noqa: E402
import hwprobe_fixtures as fx  # noqa: E402
import pc_b85  # noqa: E402
from hwprobe import i18n, nvidia  # noqa: E402

GTX = "01:00.0"
BAR0_SIZE = 16 * 1024 * 1024
SOR0 = 0x688300

# tipi di presa della tabella dei connettori (nouveau, conn.h)
C_DP, C_HDMI, C_DVI = 0x46, 0x61, 0x31
# tipi di uscita della DCB
O_TMDS, O_DP = 0x2, 0x6


def edid(iface=0, version=4, mode=(1920, 280, 1080, 45, 14850), hdmi=False, hdmi20=False):
    """Un EDID inventato: blocco base (1.x, ingresso digitale ``iface``), modo preferito, estensione CTA a richiesta."""
    b = bytearray(128)
    b[:8] = b"\x00\xff\xff\xff\xff\xff\xff\x00"
    b[8:10] = b"\x10\xac"
    b[18], b[19] = 1, version
    b[20] = 0x80 | 0x20 | iface
    ha, hb, va, vb, pclk = mode
    d = bytearray(18)
    struct.pack_into("<H", d, 0, pclk)
    d[2], d[3], d[4] = ha & 0xFF, hb & 0xFF, (ha >> 8) << 4 | hb >> 8
    d[5], d[6], d[7] = va & 0xFF, vb & 0xFF, (va >> 8) << 4 | vb >> 8
    b[54:72] = d
    ext = b""
    if hdmi or hdmi20:
        blocks = b""
        if hdmi:
            blocks += bytes([3 << 5 | 5, 0x03, 0x0C, 0x00, 0x10, 0x00])
        if hdmi20:
            blocks += bytes([3 << 5 | 6, 0xD8, 0x5D, 0xC4, 0x01, 120, 0x80])
        e = bytearray(128)
        e[0], e[1], e[2] = 0x02, 0x03, 4 + len(blocks)
        e[4:4 + len(blocks)] = blocks
        e[127] = -sum(e[:127]) & 0xFF
        ext = bytes(e)
        b[126] = 1
    b[127] = -sum(b[:127]) & 0xFF
    return bytes(b) + ext


def rom(connectors, outputs, prefix=0, vendor=0x10DE):
    """Una ROM finta con un'immagine PCI e una DCB 4.1: connectors = tipi di presa, outputs = (tipo, presa)."""
    img = bytearray(0x1000)
    img[0:2] = b"\x55\xaa"
    img[2] = len(img) // 512
    struct.pack_into("<H", img, 0x18, 0x1A0)
    img[0x1A0:0x1A4] = b"PCIR"
    struct.pack_into("<HH", img, 0x1A4, vendor, 0x2184)
    struct.pack_into("<H", img, 0x1B0, len(img) // 512)
    img[0x1B5] = 0x80
    dcb, conn = 0x400, 0x600
    struct.pack_into("<H", img, 0x36, dcb)
    entries = list(outputs) + [(0xE, 0)]
    img[dcb:dcb + 4] = bytes([0x41, 0x1B, len(entries), 8])
    struct.pack_into("<I", img, dcb + 6, 0x4EDCBDCB)
    struct.pack_into("<H", img, dcb + 0x14, conn)
    for n, (otype, index) in enumerate(entries):
        struct.pack_into("<II", img, dcb + 0x1B + n * 8, otype | n << 4 | 0xF << 8 | index << 12 | 1 << 24, 0)
    img[conn:conn + 5] = bytes([0x40, 5, len(connectors), 4, 0])
    for n, ctype in enumerate(connectors):
        img[conn + 5 + n * 4] = ctype
    return b"NVGI" + bytes(prefix - 4) + bytes(img) if prefix else bytes(img)


# GTX 1660 come quelle vendute di solito: DisplayPort (DP++: uscita DP e TMDS sulla stessa presa), HDMI, DVI
CARD_DVI = rom([C_DP, C_HDMI, C_DVI], [(O_DP, 0), (O_TMDS, 0), (O_TMDS, 1), (O_TMDS, 2)])
CARD_NO_DVI = rom([C_DP, C_HDMI, C_DP], [(O_DP, 0), (O_TMDS, 0), (O_TMDS, 1), (O_DP, 2), (O_TMDS, 2)])
CARD_DP_ONLY = rom([C_DP, C_DP, C_DP], [(O_DP, 0), (O_TMDS, 0), (O_DP, 1), (O_TMDS, 1), (O_DP, 2), (O_TMDS, 2)])


def sor(heads=1, protocol=1):
    return heads | protocol << 8


class Gtx(unittest.TestCase):
    """Un PC finto con la GTX 1660 (10de:2184) dietro la porta PEG."""

    def setUp(self):
        self.addCleanup(i18n.set_language, i18n.get_language())
        i18n.set_language("it")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        self.m = fx.Machine(self.root)
        self.m.pci_root()
        self.m.pci("00:01.0", 0x8086, 0x0C01, 0x060400, driver="pcieport")
        self.card(0x2184)

    def card(self, device, memory=True, boot_vga=True):
        cfg = bytearray(fx.Machine.config_space(0x10DE, device, 0x030000))
        cfg[4] = 0x07 if memory else 0x05
        self.dir = self.m.pci(GTX, 0x10DE, device, 0x030000, parent="00:01.0", subsys=(0x1458, 0x3FC8),
                              boot_vga=boot_vga, config=bytes(cfg))

    def path(self, rel):
        return os.path.join(self.root, rel.lstrip("/"))

    def bar0(self, values):
        with open(self.path(f"{self.dir}/resource0"), "wb") as fh:
            fh.truncate(BAR0_SIZE)
            for i, value in enumerate(values):
                fh.seek(SOR0 + i * 0x20)
                fh.write(struct.pack("<I", value))

    def rom(self, data):
        self.m.file(f"{self.dir}/rom", data)

    def boot_edid(self, data):
        raw = bytearray(0x140 + 128)
        raw[0x140:] = data[:128]
        self.m.file("/sys/kernel/boot_params/data", bytes(raw))

    def connector(self, name, connected, data=b""):
        self.m.link("/sys/class/drm/card0/device", self.dir)
        self.m.file(f"/sys/class/drm/card0-{name}/status", "connected" if connected else "disconnected")
        self.m.file(f"/sys/class/drm/card0-{name}/edid", data)

    def probe(self, **kw):
        return nvidia.display_output(self.root, **kw)


class Riconoscimento(Gtx):
    def test_solo_le_turing(self):
        for dev, yes in ((0x2184, True), (0x1E00, True), (0x21FF, True), (0x1F82, True), (0x1DFF, False),
                         (0x2200, False), (0x1B80, False), (0x2504, False)):
            with self.subTest(dev=hex(dev)):
                self.assertEqual(nvidia.is_turing(dev), yes)
                self.assertEqual(nvidia.is_turing(f"0x{dev:04x}"), yes)
        self.assertFalse(nvidia.is_turing("niente"))

    def test_pascal_e_amd_niente(self):
        self.card(0x1B80)
        self.assertEqual(self.probe(), {})
        m = fx.Machine(os.path.join(self.root, "b85"))
        pc_b85.build_b85(m.root)
        self.assertEqual(nvidia.display_output(m.root), {})

    def test_scheda_trovata(self):
        gpu = nvidia.find_turing(self.root)
        self.assertEqual(gpu["bdf"], "0000:01:00.0")
        self.assertEqual((gpu["device"], gpu["subsystem_vendor"], gpu["boot_vga"]), ("0x2184", "0x1458", True))


class ConDriverNativo(Gtx):
    def test_hdmi(self):
        self.connector("DP-1", False)
        self.connector("HDMI-A-1", True, edid(hdmi=True))
        self.connector("DVI-D-1", False)
        doc = self.probe()
        self.assertEqual((doc["output"], doc["source"], doc["certain"], doc["monitors"]), ("hdmi", "kms", True, 1))
        self.assertEqual(doc["nvclean"], "nvc_60hz=1")
        self.assertEqual(nvidia.nvclean_args(doc), ["nvc_60hz=1"])
        self.assertEqual(doc["preferred"], {"width": 1920, "height": 1080, "pclk_khz": 148500, "hz": 60.0})
        self.assertIsNone(doc["sors"])                     # con le prese non si leggono i registri

    def test_displayport(self):
        self.connector("DP-1", True, edid(iface=5))
        self.connector("HDMI-A-1", False)
        doc = self.probe()
        self.assertEqual((doc["output"], doc["nvclean"], doc["proposal"]), ("dp", "", "dp"))
        self.assertEqual(nvidia.nvclean_args(doc), [])
        self.assertEqual(nvidia.question(doc), {})

    def test_adattatore_displayport_hdmi(self):
        self.connector("DP-1", True, edid(hdmi=True))
        self.assertEqual(self.probe()["output"], "hdmi")

    def test_due_monitor_vince_hdmi(self):
        self.connector("DP-1", True, edid(iface=5))
        self.connector("HDMI-A-1", True, edid(iface=2))
        doc = self.probe()
        self.assertEqual((doc["output"], doc["monitors"]), ("hdmi", 2))

    def test_dvi(self):
        self.connector("DVI-D-1", True, edid(iface=1))
        self.assertEqual((self.probe()["output"], self.probe()["nvclean"]), ("dvi", ""))

    def test_nessun_monitor(self):
        self.connector("HDMI-A-1", False)
        doc = self.probe()
        self.assertEqual((doc["output"], doc["certain"], doc["nvclean"]), ("nessuno", True, ""))
        self.assertIn("collega il monitor", nvidia.summary_value(doc))

    def test_prese_di_unaltra_scheda(self):
        self.m.pci("00:02.0", 0x8086, 0x0412, 0x030000)
        self.m.link("/sys/class/drm/card1/device", self.m.pci_dir("00:02.0"))
        self.m.file("/sys/class/drm/card1-HDMI-A-1/status", "connected")
        self.assertEqual(nvidia.kms_connectors(self.root, "0000:01:00.0"), [])


class ConNomodeset(Gtx):
    """Avvio normale della live: niente prese DRM, si leggono i registri lasciati dal firmware."""

    def test_hdmi_dai_registri_scheda_senza_dvi(self):
        self.bar0([0, sor(1, 1)])
        self.rom(CARD_NO_DVI)
        doc = self.probe()
        self.assertEqual((doc["output"], doc["source"], doc["certain"]), ("hdmi", "registri", True))
        self.assertEqual(doc["sors"], [{"sor": 1, "heads": 1, "protocol": "tmds", "raw": "0x00000101"}])
        self.assertEqual(doc["dcb_kinds"], ["dp", "hdmi"])
        self.assertEqual(doc["nvclean"], "nvc_60hz=1")

    def test_displayport_dai_registri_senza_rom(self):
        self.bar0([sor(1, 8)])
        doc = self.probe()
        self.assertEqual((doc["output"], doc["source"], doc["certain"], doc["nvclean"]), ("dp", "registri", True, ""))
        self.assertEqual(doc["dcb_kinds"], [])            # con DisplayPort la ROM non serve

    def test_tmds_con_presa_dvi_e_senza_edid(self):
        self.bar0([sor(1, 2)])
        self.rom(CARD_DVI)
        doc = self.probe()
        self.assertEqual((doc["output"], doc["certain"], doc["nvclean"]), ("tmds", True, "nvc_60hz=1"))
        self.assertIn("HDMI o DVI", nvidia.summary_value(doc))

    def test_tmds_e_edid_dvi(self):
        self.bar0([sor(1, 1)])
        self.rom(CARD_DVI)
        self.boot_edid(edid(iface=1))
        doc = self.probe()
        self.assertEqual((doc["output"], doc["nvclean"]), ("dvi", ""))
        self.assertEqual(doc["dcb_kinds"], [])            # l'EDID basta: la ROM non si legge

    def test_tmds_e_edid_hdmi(self):
        self.bar0([sor(1, 1)])
        self.rom(CARD_DVI)
        self.boot_edid(edid(iface=2))
        self.assertEqual(self.probe()["output"], "hdmi")

    def test_dvi_dual_link(self):
        self.bar0([sor(1, 5)])
        self.assertEqual(self.probe()["output"], "dvi")

    def test_due_uscite(self):
        self.bar0([sor(1, 8), sor(2, 1)])
        self.rom(CARD_NO_DVI)
        doc = self.probe()
        self.assertEqual((doc["output"], doc["monitors"]), ("hdmi", 2))

    def test_valori_strani_non_si_usano(self):
        for bad in (0xBADF1100, 0xFFFFFFFF, 0x00000701, 0x01000101):
            with self.subTest(value=hex(bad)):
                self.bar0([sor(1, 8), bad])
                self.assertIsNone(nvidia.sor_states(self.root, "0000:01:00.0"))

    def test_memoria_spenta_niente_registri(self):
        self.card(0x2184, memory=False)
        self.bar0([sor(1, 8)])
        self.assertIsNone(nvidia.sor_states(self.root, "0000:01:00.0"))

    def test_bar0_corta(self):
        with open(self.path(f"{self.dir}/resource0"), "wb") as fh:
            fh.write(b"\0" * 4096)
        self.assertIsNone(nvidia.sor_states(self.root, "0000:01:00.0"))

    def test_registri_spenti(self):
        self.bar0([sor(1, 8)])
        self.assertEqual(self.probe(registers=False)["output"], "sconosciuto")

    def test_nessuna_uscita_e_scheda_non_primaria(self):
        self.card(0x2184, boot_vga=False)
        self.bar0([0, 0, 0, 0])
        doc = self.probe()
        self.assertEqual((doc["output"], doc["certain"], doc["nvclean"]), ("nessuno", True, ""))

    def test_nessuna_uscita_sulla_scheda_dellavvio_non_si_crede(self):
        self.bar0([0, 0, 0, 0])
        doc = self.probe()
        self.assertEqual(doc["sors"], [])
        self.assertEqual((doc["output"], doc["certain"], doc["nvclean"]), ("sconosciuto", False, None))


class SenzaRegistri(Gtx):
    """Né prese né registri: le prese della scheda (VBIOS) e l'EDID del firmware, poi la domanda."""

    def test_scheda_solo_displayport(self):
        self.rom(CARD_DP_ONLY)
        doc = self.probe()
        self.assertEqual((doc["output"], doc["source"], doc["certain"], doc["nvclean"]), ("dp", "dcb", False, ""))
        self.assertEqual(nvidia.nvclean_args(doc), ["nvc_60hz=1"])   # non sicuro: come HDMI, costa solo la risoluzione
        self.assertEqual(nvidia.nvclean_args(doc, unknown_as_hdmi=False), [])
        q = nvidia.question(doc)
        self.assertEqual([c[0] for c in q["choices"]], ["dp", "hdmi", "non_so"])
        self.assertEqual(q["proposal"], "dp")

    def test_edid_displayport(self):
        self.rom(CARD_DVI)
        self.boot_edid(edid(iface=5))
        doc = self.probe()
        self.assertEqual((doc["output"], doc["source"], doc["certain"]), ("dp", "edid", False))

    def test_edid_13_non_dice_niente(self):
        self.rom(CARD_DVI)
        self.boot_edid(edid(iface=5, version=3))
        doc = self.probe()
        self.assertEqual((doc["output"], doc["edid_interface"]), ("sconosciuto", ""))
        self.assertEqual(doc["preferred"]["width"], 1920)  # il modo preferito c'è lo stesso

    def test_niente_di_niente(self):
        doc = self.probe()
        self.assertEqual((doc["output"], doc["certain"], doc["nvclean"], doc["proposal"]),
                         ("sconosciuto", False, None, "hdmi"))
        self.assertEqual(nvidia.nvclean_args(doc), ["nvc_60hz=1"])
        self.assertEqual(nvidia.nvclean_args(doc, unknown_as_hdmi=False), [])
        q = nvidia.question(doc)
        self.assertEqual(q["text"], "Il monitor è collegato alla scheda NVIDIA con un cavo HDMI o DisplayPort?")
        self.assertEqual(q["choices"], [("hdmi", "HDMI"), ("dp", "DisplayPort"), ("non_so", "Non lo so")])
        self.assertEqual([nvidia.answer_args(a) for a in ("hdmi", "dp", "non_so")],
                         [["nvc_60hz=1"], [], ["nvc_60hz=1"]])
        self.assertIn("da chiedere", nvidia.summary_value(doc))

    def test_rom_finta_mai_scritta(self):
        self.m.file(f"{self.dir}/rom", b"")
        self.assertEqual(nvidia.read_rom(self.root, "0000:01:00.0"), b"")
        self.assertEqual(Path(self.path(f"{self.dir}/rom")).read_bytes(), b"")

    def test_mai_eccezioni(self):
        self.rom(b"\x55\xaa" + b"\xff" * 64)
        self.bar0([0x0F01])                                # protocollo sconosciuto
        doc = self.probe()
        self.assertEqual(doc["output"], "sconosciuto")
        self.assertEqual(nvidia.summary_value({}), "")
        self.assertEqual(nvidia.question({}), {})
        self.assertEqual(nvidia.nvclean_args({}), [])


class Tabelle(unittest.TestCase):
    def test_dcb(self):
        doc = nvidia.parse_dcb(CARD_DVI)
        self.assertEqual(doc["version"], "4.1")
        self.assertEqual(doc["kinds"], ["dp", "dvi", "hdmi"])
        self.assertEqual([o["type"] for o in doc["outputs"]], ["dp", "tmds", "tmds", "tmds"])
        self.assertEqual(nvidia.parse_dcb(CARD_DP_ONLY)["kinds"], ["dp"])

    def test_dcb_dopo_lintestazione_ifr(self):
        self.assertEqual(nvidia.parse_dcb(rom([C_HDMI], [(O_TMDS, 0)], prefix=0x1000))["kinds"], ["hdmi"])

    def test_dcb_non_leggibile(self):
        self.assertIn("error", nvidia.parse_dcb(b""))
        self.assertIn("error", nvidia.parse_dcb(rom([C_HDMI], [(O_TMDS, 0)], vendor=0x1002)))
        broken = bytearray(CARD_DVI)
        struct.pack_into("<I", broken, 0x406, 0)
        self.assertEqual(nvidia.parse_dcb(bytes(broken)), {"error": "no DCB"})
        broken = bytearray(CARD_DVI)
        struct.pack_into("<H", broken, 0x36, 0xFFF0)
        self.assertEqual(nvidia.parse_dcb(bytes(broken)), {"error": "no DCB"})

    def test_edid(self):
        info = nvidia.edid_info(edid(iface=2, hdmi=True, hdmi20=True, mode=(3840, 560, 2160, 90, 59400)))
        self.assertEqual(info["interface"], "hdmi")
        self.assertTrue(info["hdmi"] and info["hdmi20"])
        self.assertEqual(info["max_tmds_mhz"], 600)
        self.assertEqual(info["preferred"], {"width": 3840, "height": 2160, "pclk_khz": 594000, "hz": 60.0})
        self.assertEqual(nvidia.edid_info(b"\0" * 128), {})
        self.assertEqual(nvidia.edid_info(edid(iface=5))["interface"], "dp")


class Xargs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / "anathema"
        self.dir.mkdir()

    def test_riga(self):
        line = "-v npci=0x3000 nvc_60hz=0 cpus=1"
        self.assertEqual(nvidia.args_with_nvclean(line, ["nvc_60hz=1"]), "-v npci=0x3000 cpus=1 nvc_60hz=1")
        self.assertEqual(nvidia.args_with_nvclean("-v nvc_60hz=1", ["nvc_60hz=1"]), "-v nvc_60hz=1")
        self.assertEqual(nvidia.args_with_nvclean("-v  cpus=1", []), "-v cpus=1")
        self.assertEqual(nvidia.args_with_nvclean("", ["nvc_60hz=1"]), "nvc_60hz=1")

    def test_file_della_prova_da_xargs(self):
        (self.dir / "xargs.txt").write_text("-v npci=0x3000 cpus=1\n")
        line = nvidia.add_to_xargs(str(self.dir / "xargs-try.txt"), ["nvc_60hz=1"])
        self.assertEqual(line, "-v npci=0x3000 cpus=1 nvc_60hz=1")
        self.assertEqual((self.dir / "xargs-try.txt").read_text(), line + "\n")
        self.assertEqual((self.dir / "xargs.txt").read_text(), "-v npci=0x3000 cpus=1\n")
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["xargs-try.txt", "xargs.txt"])

    def test_file_della_prova_gia_pronto(self):
        (self.dir / "xargs.txt").write_text("-v\n")
        (self.dir / "xargs-try.txt").write_text("-v nvc_gsponly=1 nvc_sync=1\n")
        line = nvidia.add_to_xargs(str(self.dir / "xargs-try.txt"), ["nvc_60hz=1"])
        self.assertEqual(line, "-v nvc_gsponly=1 nvc_sync=1 nvc_60hz=1")

    def test_consigliati_da_questo_pc(self):
        g = Gtx("probe")
        g.setUp()
        self.addCleanup(g.doCleanups)
        g.bar0([sor(1, 1)])
        g.rom(CARD_NO_DVI)
        (self.dir / "xargs-try.txt").write_text("-v\n")
        self.assertEqual(nvidia.add_to_xargs(str(self.dir / "xargs-try.txt"), root=g.root), "-v nvc_60hz=1")
        g.bar0([sor(1, 8)])
        self.assertEqual(nvidia.add_to_xargs(str(self.dir / "xargs-try.txt"), root=g.root), "-v nvc_60hz=1")
        self.assertEqual(nvidia.add_to_xargs(str(self.dir / "xargs-try.txt"), ["nvc_60hz=0"], root=g.root),
                         "-v nvc_60hz=0")


class RigaDiComando(Gtx):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = nvidia.main(["--root", self.root, *argv])
        return code, out.getvalue(), err.getvalue()

    def test_json(self):
        self.bar0([sor(1, 1)])
        self.rom(CARD_NO_DVI)
        code, out, _err = self.run_cli("--json")
        doc = json.loads(out)
        self.assertEqual((code, doc["output"], doc["args"]), (0, "hdmi", ["nvc_60hz=1"]))

    def test_aggiungi(self):
        target = Path(self.root) / "esp/anathema/xargs-try.txt"
        target.parent.mkdir(parents=True)
        target.write_text("-v cpus=1\n")
        code, out, err = self.run_cli("--aggiungi", str(target))
        self.assertEqual(code, 0)
        self.assertIn("da chiedere", out)
        self.assertEqual(target.read_text(), "-v cpus=1 nvc_60hz=1\n")
        target.write_text("-v cpus=1\n")
        self.run_cli("--aggiungi", str(target), "--sconosciuto", "niente")
        self.assertEqual(target.read_text(), "-v cpus=1\n")

    def test_senza_scheda(self):
        self.card(0x1B80)
        code, out, _err = self.run_cli("--aggiungi", os.path.join(self.root, "x.txt"))
        self.assertEqual(code, 1)
        self.assertIn("Nessuna scheda NVIDIA Turing", out)
        self.assertFalse(os.path.exists(os.path.join(self.root, "x.txt")))


class Rapporto(unittest.TestCase):
    """La riga «Monitor sulla NVIDIA» nel rapporto hardware del PC B85 con la GTX 1660 al posto della RX 570."""

    def setUp(self):
        self.addCleanup(i18n.set_language, i18n.get_language())
        i18n.set_language("it")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name

    def b85(self, gtx=True):
        m = pc_b85.build_b85(self.root)
        if gtx:
            os.remove(os.path.join(self.root, m.pci_dir("01:00.0").lstrip("/"), "driver"))
            cfg = bytearray(fx.Machine.config_space(0x10DE, 0x2184, 0x030000))
            cfg[4] = 0x07
            d = m.pci("01:00.0", 0x10DE, 0x2184, 0x030000, parent="00:01.0", boot_vga=True, subsys=(0x1458, 0x3FC8),
                      config=bytes(cfg))
            m.pci("01:00.1", 0x10DE, 0x1AEB, 0x040300, parent="00:01.0")
            with open(os.path.join(self.root, d.lstrip("/"), "resource0"), "wb") as fh:
                fh.truncate(BAR0_SIZE)
                fh.seek(SOR0)
                fh.write(struct.pack("<I", sor(1, 1)))
            m.file(f"{d}/rom", CARD_NO_DVI)
        return hwprobe.collect(self.root)

    def row(self, facts):
        return dict(hwprobe.summary(facts)).get(i18n._("Monitor sulla NVIDIA"))

    def test_riga_nel_rapporto(self):
        facts = self.b85()
        self.assertEqual(facts["nvidia"]["output"], "hdmi")
        self.assertEqual(self.row(facts), "HDMI (registri della scheda, sicuro) — per NVClean: nvc_60hz=1")
        self.assertIn("Monitor sulla NVIDIA: HDMI", hwprobe.render_text(facts))
        json.dumps(facts)                                  # facts.json si scrive ancora

    def test_in_inglese(self):
        facts = self.b85()
        i18n.set_language("en")
        self.assertEqual(self.row(facts), "HDMI (card registers, certain) — for NVClean: nvc_60hz=1")

    def test_niente_riga_con_la_rx570(self):
        facts = self.b85(gtx=False)
        self.assertEqual(facts["nvidia"], {})
        self.assertIsNone(self.row(facts))

    def test_facts_vecchi_senza_nvidia(self):
        facts = self.b85(gtx=False)
        del facts["nvidia"]
        self.assertIsNone(self.row(facts))

    def test_niente_vbios_nei_facts(self):
        text = json.dumps(self.b85())
        self.assertNotIn("PCIR", text)
        self.assertNotIn("dcb_read", text)


if __name__ == "__main__":
    unittest.main()
