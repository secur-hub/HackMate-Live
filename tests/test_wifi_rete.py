"""anathema/wifi-rete.py: itlwm's network inside the kext collection."""
import importlib.util
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))
import hmlanathema as hana  # noqa: E402
hana._accanto().BLOCCO = False       # qui si prova il resto; il blocco è in test_accanto.py
import hmlcorrezioni  # noqa: E402

SCRIPT = LIB / "anathema/wifi-rete.py"
spec = importlib.util.spec_from_file_location("wifi_rete", SCRIPT)
wr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wr)


def record(d: dict) -> bytes:
    """A plist the way Anathema's kcbuild writes it."""
    return plistlib.dumps(d, sort_keys=False)


class WifiRete(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-wr-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.kext = self.tmp / "itlwm.kext"
        (self.kext / "Contents/MacOS").mkdir(parents=True)
        (self.kext / "Contents/MacOS/itlwm").write_bytes(b"x")
        self.write_info({"WiFi_1": {"ssid": "ssdt", "password": "autori123"}, "WiFi_2": {"ssid": "x", "password": ""}})

    def write_info(self, networks: dict) -> None:
        (self.kext / "Contents/Info.plist").write_bytes(plistlib.dumps({
            "CFBundleIdentifier": wr.ITLWM,
            "IOKitPersonalities": {"itlwm": {"IOClass": "itlwm", "WiFiConfig": networks}}}))

    def collection(self) -> bytes:
        wr.prepara(self.kext)
        return b"\0" * 5000 + record(plistlib.loads((self.kext / "Contents/Info.plist").read_bytes())) + b"\0" * 3000

    def networks(self, data: bytes) -> dict:
        xml = data[data.index(b"<?xml"):data.index(b"</plist>") + 8]
        return plistlib.loads(xml)["IOKitPersonalities"]["itlwm"]["WiFiConfig"]

    def test_the_authors_networks_are_gone(self):
        nets = self.networks(self.collection())
        self.assertEqual(list(nets), ["WiFi_1"])
        self.assertEqual((nets["WiFi_1"]["ssid"], nets["WiFi_1"]["password"]), (wr.NESSUNA, ""))

    def test_the_network_takes_the_empty_place(self):
        data = self.collection()
        for ssid, key in (("Casa", "parola segreta"), ("Bar <&> caffè", ""), ("&" * 32, "&" * 63)):
            new = wr.con_rete(data, ssid, key)
            self.assertEqual(len(new), len(data), "same size, same addresses")
            self.assertEqual(self.networks(new), {"WiFi_1": {"ssid": ssid, "password": key}})
            self.assertEqual((new[:5000], new[-3000:]), (data[:5000], data[-3000:]))
        with self.assertRaises(SystemExit):
            wr.con_rete(new, "Casa", "")                      # the place is already taken

    def test_wrong_networks(self):
        for ssid, key in (("", ""), ("x" * 33, ""), ("è" * 17, ""), ("Casa", "corta"), ("Casa", "x" * 64), ("a\nb", "")):
            self.assertTrue(wr.controlla(ssid, key), (ssid, key))
            self.assertTrue(hana.wifi_error(ssid, key), (ssid, key))
            with self.assertRaises(SystemExit):
                wr.con_rete(self.collection(), ssid, key)
        for ssid, key in (("Casa", ""), ("è" * 16, "x" * 8), ("a", "x" * 63)):
            self.assertEqual((wr.controlla(ssid, key), hana.wifi_error(ssid, key)), ("", ""))

    def test_not_itlwm(self):
        (self.kext / "Contents/Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": "altro"}))
        with self.assertRaises(SystemExit):
            wr.prepara(self.kext)

    def test_same_itlwm_as_the_other_road(self):
        text = (LIB.parents[4] / "tools/ricerca-igpu/chiavetta-intel.sh").read_text(encoding="utf-8")
        self.assertIn(hmlcorrezioni.ITLWM_SHA256, text)
        self.assertIn(hmlcorrezioni.ITLWM_URL, re.sub(r"\\\n\s*", "", text))

    @unittest.skipUnless(shutil.which("mcopy") and hasattr(os, "memfd_create"), "needs mtools on Linux")
    def test_on_a_disk(self):
        img, xkc = self.tmp / "disco.img", self.tmp / "xkc.bin"
        data = self.collection()
        xkc.write_bytes(data)
        with open(img, "wb") as f:
            f.truncate(20480 + (40 << 20))
        where = f"{img}@@20480"
        subprocess.run(["mformat", "-i", where, "-F", "-T", str((40 << 20) // 512), "-h", "64", "-s", "32", "::"], check=True)
        subprocess.run(["mmd", "-i", where, "::/anathema"], check=True)
        subprocess.run(["mcopy", "-i", where, str(xkc), wr.XKC], check=True)
        out = subprocess.run([sys.executable, "-I", str(SCRIPT), "disco", where], capture_output=True, text=True,
                             env=dict(os.environ, HML_WIFI_SSID="Casa", HML_WIFI_CHIAVE="parola segreta"))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertNotIn("parola", out.stdout + out.stderr)
        self.assertEqual(self.networks(wr.leggi(where)), {"WiFi_1": {"ssid": "Casa", "password": "parola segreta"}})


if __name__ == "__main__":
    unittest.main()
