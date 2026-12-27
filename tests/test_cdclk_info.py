"""hml-cdclk-info: CDCLK e memoria riservata della grafica Intel letti in sola lettura (qui da un /sys finto)."""
import os
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/bin/hml-cdclk-info"


class CdclkInfo(unittest.TestCase):
    def fake(self, ctl: int, ggc: int, dpll1: int = 0x2 << 1) -> Path:
        root = Path(tempfile.mkdtemp(prefix="hml-cdclk-"))
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(root)]))
        d = root / "bus/pci/devices/0000:00:02.0"
        d.mkdir(parents=True)
        (d / "vendor").write_text("0x8086\n")
        (d / "device").write_text("0x5912\n")
        cfg = bytearray(256)
        struct.pack_into("<H", cfg, 0x50, ggc)
        struct.pack_into("<I", cfg, 0x5C, 0x7B800001)
        (d / "config").write_bytes(bytes(cfg))
        bar = bytearray(0x80000)
        struct.pack_into("<I", bar, 0x46000, ctl)
        struct.pack_into("<I", bar, 0x46010, 1 << 31)          # DPLL0 accesa
        struct.pack_into("<I", bar, 0x6C058, dpll1)
        (d / "resource0").write_bytes(bytes(bar))
        return root

    def run_tool(self, root: Path) -> str:
        out = subprocess.run(["sh", str(TOOL)], env=dict(os.environ, HML_SYSFS=str(root)), capture_output=True,
                             text=True, encoding="utf-8")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        return out.stdout

    def test_bios_at_450_mhz_is_not_enough_for_4k60(self):
        text = self.run_tool(self.fake(ctl=(1 << 26) | 0x382, ggc=0x0200))   # 450 MHz, 64 MB
        self.assertIn("450000 kHz", text)
        self.assertIn("NON basta", text)
        self.assertIn("hml-cdclk=1", text)
        self.assertIn("64 MB per la grafica", text)
        self.assertIn("VCO 8100", text)

    def test_675_mhz_is_enough(self):
        text = self.run_tool(self.fake(ctl=(3 << 26) | 0x544, ggc=0x0100))   # 675 MHz, 32 MB
        self.assertIn("675000 kHz", text)
        self.assertIn("4K a 60 Hz (594000 kHz): basta", text)
        self.assertIn("32 MB per la grafica", text)

    def test_not_intel(self):
        root = self.fake(ctl=0, ggc=0)
        (root / "bus/pci/devices/0000:00:02.0/vendor").write_text("0x1002\n")
        out = subprocess.run(["sh", str(TOOL)], env=dict(os.environ, HML_SYSFS=str(root)), capture_output=True,
                             text=True, encoding="utf-8")
        self.assertEqual(out.returncode, 1)
        self.assertIn("non è una grafica Intel", out.stdout)


if __name__ == "__main__":
    unittest.main()
