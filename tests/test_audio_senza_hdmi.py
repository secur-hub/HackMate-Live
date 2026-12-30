"""H8: l'audio del monitor (HDMI/DisplayPort) di IOAudioHDA si spegne con -iahdanohdmi.

Controlli sui file, senza macOS: la correzione di IOAudioHDA, l'ordine in cui si applica, la copia nella ISO, la riga
degli argomenti di avvio che costruisci-in-alpine.sh cambia e la scelta della live (di base spento solo sui NUC8 BE).
"""
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

TOP = Path(__file__).resolve().parent.parent
RIC = TOP / "tools/ricerca-igpu"
LIB = TOP / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_audio_alc235 import hunks_ok  # noqa: E402


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class Patch(unittest.TestCase):
    def test_patch(self):
        patch = read(RIC / "ioaudiohda-senza-hdmi.patch")
        self.assertEqual(hunks_ok(patch), [])
        self.assertIn("GPL-3.0", patch.split("diff --git")[0])
        added = "\n".join(x[1:] for x in patch.split("\n") if x.startswith("+") and not x.startswith("+++"))
        self.assertIn('PE_parse_boot_argn("-iahdanohdmi"', added)
        self.assertIn("#include <pexpert/pexpert.h>", added)
        self.assertIn("off by -iahdanohdmi", added, "IOAudioHDAHDMI says why there is no HDMI")
        self.assertIn("no wait: HDMI off by -iahdanohdmi", added, "no wait for the graphics driver")
        self.assertEqual(added.count("if (hdmiTurnedOff())"), 3, "sinks, Intel display codec, graphics wait")
        diff = patch[patch.index("diff --git"):]
        removed = [x for x in diff.split("\n") if x.startswith("-") and not x.startswith("---")]
        self.assertEqual(removed, [], "only lines added: without the argument nothing changes")

    def test_order_and_iso(self):
        compila = read(RIC / "ioaudiohda-compila.sh")
        self.assertLess(compila.index('ioaudiohda-realtek-coef.patch" ]'), compila.index('ioaudiohda-senza-hdmi.patch" ]'))
        self.assertIn('[ -f "$RICERCA/ioaudiohda-senza-hdmi.patch" ]', compila)
        self.assertIn('tools/ricerca-igpu/ioaudiohda-senza-hdmi.patch"', read(TOP / "scripts/03-configure-autostart.sh"))


class BootArguments(unittest.TestCase):
    SCRIPT = LIB / "anathema/costruisci-in-alpine.sh"

    def line(self, text: str, off: str) -> str:
        src = read(self.SCRIPT)
        fn = re.search(r"^xargs_audio_hdmi\(\) \{.*?^\}", src, re.M | re.S).group(0)
        out = subprocess.run(["bash", "-c", fn + '\nxargs_audio_hdmi "$1" "$2"', "-", text, off],
                             capture_output=True, text=True, check=True)
        return out.stdout

    def test_added_once_and_removed(self):
        base = "-v keepsyms=1 dart=0 cpus=1 rd=uuid"
        self.assertEqual(self.line(base, "0"), base + " -iahdanohdmi")
        self.assertEqual(self.line(base + " -iahdanohdmi", "0"), base + " -iahdanohdmi", "only once")
        self.assertEqual(self.line(base + " -iahdanohdmi", "1"), base)
        self.assertEqual(self.line(base, "1"), base)

    def test_called_after_the_loader_and_written_in_intel_txt(self):
        src = read(self.SCRIPT)
        self.assertLess(src.index("passo intel-driver con_driver"), src.index("passo intel-audio-hdmi audio_hdmi_caricatore"))
        self.assertIn('echo "audio_hdmi=0" >>"$M/intel.txt"', src)


class Choice(unittest.TestCase):
    def test_only_the_nuc8_be(self):
        from hwprobe import igpu
        for dev in ("3ea9", "3ea5"):
            self.assertIs(igpu.tahoe_driver(dev, False).get("audio_hdmi"), False, dev)
        for dev, laptop in (("1912", False), ("5916", True)):
            self.assertNotIn("audio_hdmi", igpu.tahoe_driver(dev, laptop), dev)


if __name__ == "__main__":
    unittest.main()
