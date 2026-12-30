"""anathema/wifi-anathema.py: la rete per il driver Wi-Fi di Anathema (HML_RETE=anawifi) negli argomenti di avvio."""
import importlib.util
import os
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

SCRIPT = LIB / "anathema/wifi-anathema.py"
PATCH = LIB / "anathema/patches/070cf06/05-wifi-nome-con-spazi.patch"
spec = importlib.util.spec_from_file_location("wifi_anathema", SCRIPT)
wa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wa)
spec_r = importlib.util.spec_from_file_location("wifi_rete", LIB / "anathema/wifi-rete.py")
wr = importlib.util.module_from_spec(spec_r)
spec_r.loader.exec_module(wr)

XARGS = "-v keepsyms=1 dart=0 cpus=1 amfi=0x80"


class WifiAnathema(unittest.TestCase):
    def test_a_boot_argument_has_no_spaces(self):
        for testo in ("Casa Rossi", "100%", "caffè €", "a\tb", "&<>\"'=;", " "):
            enc = wa.codifica(testo)
            self.assertRegex(enc, r"^[\x21-\x7e]+$", testo)
            self.assertNotIn(" ", enc)
            self.assertEqual(re.sub(r"%([0-9A-F]{2})", lambda m: chr(int(m.group(1), 16)), enc).encode("latin-1")
                             .decode("utf-8"), testo, "si torna indietro")
        self.assertEqual(wa.codifica("TIM-12345678"), "TIM-12345678", "un nome normale resta com'è")
        self.assertEqual(wa.codifica("Casa Rossi"), "Casa%20Rossi")
        self.assertEqual(wa.codifica("50%"), "50%25")

    def test_the_network_goes_at_the_end(self):
        self.assertEqual(wa.con_rete(XARGS, "Casa Rossi", "parola segreta"),
                         XARGS + " anxwifi_ssid=Casa%20Rossi anxwifi_psk=parola%20segreta")
        self.assertEqual(wa.con_rete(XARGS, "Bar", ""), XARGS + " anxwifi_ssid=Bar", "rete aperta: niente password")

    def test_a_network_written_before_is_replaced(self):
        prima = wa.con_rete(XARGS, "Vecchia", "vecchia123")
        self.assertEqual(wa.con_rete(prima, "Nuova", ""), XARGS + " anxwifi_ssid=Nuova")

    def test_the_longest_network_fits_the_patched_driver(self):
        riga = wa.con_rete("", "%" * 32, "%" * 63)
        ssid, psk = (a.split("=", 1)[1] for a in riga.split())
        self.assertEqual(len(ssid), 3 * 32)
        self.assertEqual(len(psk), 3 * 63)
        text = PATCH.read_text()
        self.assertIn("char ssid[3 * kWiFiMaxSSID + 32] = {}, psk[3 * kWiFiMaxPassphrase + 32] = {};", text)
        self.assertLess(len(riga) + len(XARGS), 1024, "kernel: righe di argomenti fino a 1024 caratteri")

    def test_wrong_networks(self):
        for ssid, key in (("", ""), ("x" * 33, ""), ("Casa", "corta"), ("Casa", "y" * 64), ("a\nb", ""),
                          ("Casa", "parola\x7fsegreta")):
            with self.assertRaises(SystemExit):
                wa.con_rete(XARGS, ssid, key)
            self.assertTrue(wa.controlla(ssid, key))

    def test_same_rules_as_itlwm_and_the_guide(self):
        for ssid, key in (("Casa", "parola segreta"), ("", ""), ("x" * 33, ""), ("Casa", "corta"), ("a\nb", ""),
                          ("caffè", "")):
            self.assertEqual(bool(wa.controlla(ssid, key)), bool(wr.controlla(ssid, key)), (ssid, key))
            self.assertEqual(bool(wa.controlla(ssid, key)), bool(hana.wifi_error(ssid, key)), (ssid, key))

    def test_the_collection_check(self):
        buono = b"\0" * 100 + wa.DRIVER + b"\0" * 10 + wa.FIRMWARE_9560 + b"\0"
        self.assertEqual(wa.controlla_collezione(buono), "")
        self.assertIn("driver", wa.controlla_collezione(buono.replace(wa.DRIVER, b"x")))
        self.assertIn("9560", wa.controlla_collezione(buono.replace(wa.FIRMWARE_9560, b"x")))
        self.assertIn("grande", wa.controlla_collezione(buono + b"\0" * wa.MASSIMO))

    @unittest.skipUnless(shutil.which("cc") or shutil.which("gcc"), "serve un compilatore C")
    def test_the_driver_reads_back_what_we_write(self):
        """pctDecode della correzione al driver, compilata qui, rilegge quello che scrive codifica()."""
        plus = "\n".join(line[1:] for line in PATCH.read_text().splitlines()
                         if line.startswith("+") and not line.startswith("+++"))
        body = plus[plus.index("static int hexDigit"):]
        tmp = Path(tempfile.mkdtemp(prefix="hml-wa-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / "t.c").write_text("#include <stdio.h>\n#include <string.h>\n" + body + """
int main(int argc, char **argv) { char b[512]; strncpy(b, argv[1], sizeof b - 1); b[sizeof b - 1] = 0;
pctDecode(b); fwrite(b, 1, strlen(b), stdout); return 0; }
""")
        cc = shutil.which("cc") or shutil.which("gcc")
        subprocess.run([cc, "-Wall", "-Werror", "-o", str(tmp / "t"), str(tmp / "t.c")], check=True)
        for testo in ("Casa Rossi", "100%", "caffè €", "&<>\"'=;", "%25%20", "TIM-1"):
            out = subprocess.run([str(tmp / "t"), wa.codifica(testo)], check=True, stdout=subprocess.PIPE).stdout
            self.assertEqual(out.decode("utf-8"), testo)
        for crudo in ("a%", "a%2", "%00x", "%zz"):
            out = subprocess.run([str(tmp / "t"), crudo], check=True, stdout=subprocess.PIPE).stdout
            self.assertEqual(out.decode(), crudo, "quello che non è %XX resta com'è, %00 compreso")

    @unittest.skipUnless(shutil.which("mcopy") and shutil.which("mkfs.vfat") and hasattr(os, "memfd_create"),
                         "servono mtools e dosfstools su Linux")
    def test_on_a_disk(self):
        tmp = Path(tempfile.mkdtemp(prefix="hml-wa-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        img = tmp / "esp.img"
        subprocess.run(["truncate", "-s", "40M", str(img)], check=True)
        subprocess.run(["mkfs.vfat", "-F", "32", str(img)], check=True, stdout=subprocess.DEVNULL)
        env = dict(os.environ, MTOOLS_SKIP_CHECK="1")
        subprocess.run(["mmd", "-i", str(img), "::/anathema"], check=True, env=env)
        (tmp / "xargs.txt").write_text(XARGS)
        subprocess.run(["mcopy", "-i", str(img), str(tmp / "xargs.txt"), wa.XARGS], check=True, env=env)
        wa.disco(str(img), "Casa Rossi", "parola segreta")
        self.assertEqual(wa.leggi(str(img)), XARGS + " anxwifi_ssid=Casa%20Rossi anxwifi_psk=parola%20segreta")
        self.assertEqual(sorted(p.name for p in tmp.iterdir()), ["esp.img", "xargs.txt"], "la password non va in file")


class Scripts(unittest.TestCase):
    def test_scrivi_picks_the_script_by_the_network(self):
        s = (LIB / "anathema/costruisci-in-alpine.sh").read_text()
        self.assertIn("grep -qx 'rete=anawifi' \"$M/intel.txt\" 2>/dev/null && wifi_script=wifi-anathema.py", s)
        self.assertIn("0|1|re|alc|wifi|anawifi", s)

    def test_the_stick_script_turns_on_anathemas_wifi(self):
        s = (Path(__file__).resolve().parent.parent / "tools/ricerca-igpu/chiavetta-intel.sh").read_text()
        self.assertIn("anawifi) export M27_NET=1 M27_WIFI=intel", s)
        self.assertIn("python3 -I /hml/wifi-anathema.py controlla", s)
        self.assertIn("::/anathema/LICENCE.iwlwifi_firmware", s)
        self.assertIn("unset M27_WIFI", s, "M27_WIFI only with anawifi")
        self.assertNotIn("iwlwifi-", s.replace("LICENCE.iwlwifi_firmware", "").replace("iwlwifi-9000", ""),
                         "the firmware is downloaded by Anathema's step 70, not here")

    def test_the_patch_is_for_the_pinned_version(self):
        self.assertEqual(PATCH.parent.name, hana.ANATHEMA_REV[:7])
        self.assertIn("--- a/tools/m27/kext/AnathemaWiFi/AnathemaWiFi.cpp", PATCH.read_text())


if __name__ == "__main__":
    unittest.main()
