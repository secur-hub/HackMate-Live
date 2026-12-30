"""Italian language, time zone and keyboard on the disk just written (anathema/italiano-macos.py), with a stand-in for apfs-edit."""
import importlib.util
import io
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "rootfs-overlay/usr/local/lib/hackmate-live"
SCRIPT = LIB / "anathema/italiano-macos.py"
spec = importlib.util.spec_from_file_location("italiano_macos", SCRIPT)
im = importlib.util.module_from_spec(spec)
spec.loader.exec_module(im)
sys.path.insert(0, str(LIB))
os.environ.setdefault("HML_RUN", tempfile.mkdtemp(prefix="hml-test-"))      # as the other tests: hmlsys reads it once
import hmlanathema as hana  # noqa: E402
hana._accanto().BLOCCO = False       # qui si prova il resto; il blocco è in test_accanto.py

# anathema-media: the volume is a folder; all the operations of one call or none, as the real one
FINTO = r'''
import json, os, shutil, sys
qui = os.path.dirname(os.path.abspath(__file__)); vol = os.path.join(qui, "vol")
a = sys.argv[1:]
if len(a) == 2:
    print('  volume "M27" role - ' + ("editable" if a[1].endswith("@p2") else "no")); sys.exit()
guasto = open(os.path.join(qui, "guasto")).read() if os.path.exists(os.path.join(qui, "guasto")) else ""
a = a[4:]; fare = []
dove = lambda p: os.path.join(vol, p.lstrip("/"))
if a[0] == "ls":
    if not os.path.isdir(dove(a[1])): sys.exit("Error: %s: not found" % a[1])
    for n in sorted(os.listdir(dove(a[1]))): print("d %10d %s" % (20, n))
    sys.exit()
if a[0] == "get":
    shutil.copy(dove(a[1]), a[3]); sys.exit()
nuove = set()
while a:
    op, p = a[0], a[1]; a = a[2:]; o = {}
    while a and a[0].startswith("--"): o[a[0]] = a[1]; a = a[2:]
    su = os.path.dirname(p)
    if not os.path.isdir(dove(su)) and su not in nuove: sys.exit("Error: %s: not found" % su)
    if op == "mkdir":
        if os.path.exists(dove(p)): sys.exit("Error: %s: exists" % p)
        nuove.add(p)
    elif op != "put": sys.exit("Error: op " + op)
    fare.append((op, p, o))
if guasto == "niente": sys.exit("Error: injected")
for op, p, o in fare:
    if op == "mkdir": os.mkdir(dove(p))
    elif guasto == "altro": open(dove(p), "wb").write(b"altro")
    else: shutil.copyfile(o["--from"], dove(p))
json.dump([(op, p, o.get("--mode"), o.get("--owner")) for op, p, o in fare], open(os.path.join(qui, "fatto"), "w"))
'''


class Volume(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-ita-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / "am.py").write_text(FINTO, encoding="utf-8")
        self.vol = self.tmp / "vol"
        for d in ("usr", "Library/Preferences", "Library/LaunchDaemons"):
            (self.vol / d).mkdir(parents=True)

    def put(self, name, data):
        (self.vol / "Library/Preferences" / name).write_bytes(plistlib.dumps(data))

    def read(self, name):
        return plistlib.loads((self.vol / "Library/Preferences" / name).read_bytes())

    def metti(self, lingua="it", tastiera="it", guasto=""):
        (self.tmp / "guasto").write_text(guasto)
        passa = self.tmp / "passa"
        shutil.rmtree(passa, True)
        passa.mkdir()
        real = im.Volume

        def volume(*a):
            v = real(*a)
            v.base = [sys.executable, "-I", str(self.tmp / "am.py"), "apfs-edit", "disco@p2", "--volume", "M27"]
            return v
        im.Volume = volume
        out = io.StringIO()
        try:
            with redirect_stdout(out):
                rc = im.main(["am", "disco@p2", str(passa), lingua, tastiera, str(self.tmp / "elenco")])
        finally:
            im.Volume = real
        return rc, out.getvalue()


class Preferenze(Volume):
    def test_everything_on_an_empty_system(self):
        rc, out = self.metti()
        self.assertEqual(rc, 0, out)
        k = self.read("com.apple.HIToolbox.plist")
        self.assertEqual(k["AppleCurrentKeyboardLayoutInputSourceID"], "com.apple.keylayout.Italian-Pro")
        self.assertEqual([x["KeyboardLayout Name"] for x in k["AppleEnabledInputSources"]], ["Italian - Pro", "ABC"])
        self.assertEqual([x["KeyboardLayout ID"] for x in k["AppleSelectedInputSources"]], [223])
        self.assertIs(self.read("com.apple.loginwindow.plist")["showInputMenu"], True)
        g = self.read(".GlobalPreferences.plist")
        self.assertEqual((g["AppleLocale"], g["AppleLanguages"], g["Country"]), ("it_IT", ["it-IT"], "IT"))
        done = json.loads((self.tmp / "fatto").read_text())
        self.assertTrue(all(owner == "0:0" for _op, _p, _m, owner in done), "all new, all root's")
        self.assertIn(["put", "/usr/local/hackmate/fuso-orario.sh", "755", "0:0"], done)
        self.assertIn(["put", "/Library/LaunchDaemons/org.hackmate.fuso-orario.plist", "644", "0:0"], done)
        self.assertIn("messo\t/Library/Preferences/.GlobalPreferences.plist\n", (self.tmp / "elenco").read_text())

    def test_what_is_there_stays(self):
        self.put("com.apple.HIToolbox.plist", {"AppleFnUsageType": 1, "AppleEnabledInputSources": [
            im.ABC, im.tasti(0, "U.S."), {"InputSourceKind": "Input Mode"}]})
        self.put("com.apple.loginwindow.plist", {"lastUserName": "x"})
        self.put(".GlobalPreferences.plist", {"Altro": 7, "AppleLanguages": ["en-US", "it-CH"]})
        self.assertEqual(self.metti()[0], 0)
        k = self.read("com.apple.HIToolbox.plist")
        self.assertEqual(k["AppleFnUsageType"], 1)
        self.assertEqual(k["AppleEnabledInputSources"], [im.ITALIANA, im.ABC, im.tasti(0, "U.S."), {"InputSourceKind": "Input Mode"}])
        self.assertEqual(self.read("com.apple.loginwindow.plist"), {"lastUserName": "x", "showInputMenu": True})
        g = self.read(".GlobalPreferences.plist")
        self.assertEqual((g["Altro"], g["AppleLanguages"]), (7, ["it-IT", "en-US"]))
        kept = [d for d in json.loads((self.tmp / "fatto").read_text()) if d[1].endswith("HIToolbox.plist")]
        self.assertEqual(kept, [["put", "/Library/Preferences/com.apple.HIToolbox.plist", None, None]], "its own permissions")
        self.assertIn("cambiato\t/Library/Preferences/com.apple.HIToolbox.plist\n", (self.tmp / "elenco").read_text())

    def test_twice_is_the_same(self):
        self.metti()
        first = {f.name: f.read_bytes() for f in (self.vol / "Library/Preferences").iterdir()}
        self.assertEqual(self.metti()[0], 0)
        self.assertEqual({f.name: f.read_bytes() for f in (self.vol / "Library/Preferences").iterdir()}, first)

    def test_only_one_of_the_two(self):
        self.assertEqual(self.metti(tastiera="no")[0], 0)
        self.assertEqual([f.name for f in (self.vol / "Library/Preferences").iterdir()], [".GlobalPreferences.plist"])
        (self.vol / "Library/Preferences/.GlobalPreferences.plist").unlink()
        shutil.rmtree(self.vol / "usr/local")
        self.assertEqual(self.metti(lingua="no")[0], 0)
        self.assertFalse((self.vol / "Library/Preferences/.GlobalPreferences.plist").exists())
        self.assertFalse((self.vol / "usr/local").exists(), "no time zone without the language")
        self.assertEqual(self.metti("no", "no")[0], 2)

    def test_a_failure_is_said(self):
        for guasto in ("niente", "altro"):
            (self.tmp / "elenco").unlink(missing_ok=True)
            rc, out = self.metti(guasto=guasto)
            self.assertEqual(rc, 1, guasto)
            self.assertIn("non messe", out)
            self.assertFalse((self.tmp / "elenco").exists())
        (self.tmp / "guasto").write_text("")
        (self.vol / "Library/Preferences/com.apple.HIToolbox.plist").write_bytes(b"rovinato")
        self.assertEqual(self.metti()[0], 1, "never over something it cannot read")
        self.assertEqual((self.vol / "Library/Preferences/com.apple.HIToolbox.plist").read_bytes(), b"rovinato")


@unittest.skipUnless(os.name == "posix", "needs symlinks")
class Fuso(unittest.TestCase):
    def setUp(self):
        self.r = Path(tempfile.mkdtemp(prefix="hml-fuso-"))
        self.addCleanup(shutil.rmtree, self.r, True)
        for d in ("private/etc", "Library/LaunchDaemons", "usr/local/hackmate"):
            (self.r / d).mkdir(parents=True)
        (self.r / "Library/LaunchDaemons/org.hackmate.fuso-orario.plist").write_text("x")
        shutil.copy(LIB / "anathema/italiano/fuso-orario.sh", self.r / "usr/local/hackmate/fuso-orario.sh")

    def run_it(self):
        subprocess.run(["sh", str(self.r / "usr/local/hackmate/fuso-orario.sh")], check=True,
                       env={"HML_RADICE": str(self.r), "HML_ATTESA": "0"})
        self.assertEqual(list((self.r / "Library/LaunchDaemons").iterdir()), [])
        self.assertFalse((self.r / "usr/local/hackmate").exists(), "it removes itself")
        return (self.r / "Library/Logs/HackMate/fuso-orario.log").read_text()

    def test_the_link(self):
        (self.r / "var/db/timezone/zoneinfo/Europe").mkdir(parents=True)
        (self.r / "var/db/timezone/zoneinfo/Europe/Rome").write_text("x")
        os.symlink("/var/db/timezone/zoneinfo/US/Pacific", self.r / "private/etc/localtime")
        self.assertIn("fuso orario Europe/Rome", self.run_it())
        self.assertEqual(os.readlink(self.r / "private/etc/localtime"), "/var/db/timezone/zoneinfo/Europe/Rome")

    def test_without_the_zones_nothing_changes(self):
        os.symlink("/var/db/timezone/zoneinfo/US/Pacific", self.r / "private/etc/localtime")
        self.assertIn("non messo", self.run_it())
        self.assertEqual(os.readlink(self.r / "private/etc/localtime"), "/var/db/timezone/zoneinfo/US/Pacific")


class Guida(unittest.TestCase):
    def choose(self, lang, keymap):
        old = hana.get_lang, hana.hs.current_keymap
        self.addCleanup(lambda: (setattr(hana, "get_lang", old[0]), setattr(hana.hs, "current_keymap", old[1])))
        hana.get_lang, hana.hs.current_keymap = lambda: lang, lambda: keymap
        return tuple(hana.macos_italian().values())

    def test_italian_unless_english_is_chosen(self):
        self.assertEqual(self.choose("it", "it"), ("it", "it"))
        self.assertEqual(self.choose("it", "us"), ("it", "no"))
        self.assertEqual(self.choose("en", "it"), ("no", "no"))

    def test_keys_that_may_be_elsewhere(self):
        self.assertEqual(hana.login_moving_keys("Prova-2026_@#", True), "")
        self.assertEqual(hana.login_moving_keys("Prova<2026\\", True), "<\\")
        self.assertEqual(hana.login_moving_keys(hana.LOGIN_BASE, True), "")


class Script(unittest.TestCase):
    def setUp(self):
        self.text = (LIB / "anathema/costruisci-in-alpine.sh").read_text(encoding="utf-8")

    def test_italian_is_the_default_and_a_failure_does_not_stop(self):
        w = self.text[self.text.index('if [ "$FASE" = scrivi ]'):self.text.index("fatto: disco scritto su")]
        self.assertIn("lingua=${HML_MACOS_LINGUA:-it} tastiera=${HML_MACOS_TASTIERA:-it}", w)
        self.assertLess(w.index("passo usb-password"), w.index("passo usb-italiano"))
        self.assertLess(w.index("passo usb-italiano"), w.index("passo usb-installato"))
        self.assertIn('echo "lingua=$lingua"; echo "tastiera=$tastiera"', w)

    @unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "needs Linux")
    def test_from_the_shell(self):
        tmp = Path(tempfile.mkdtemp(prefix="hml-ish-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / "am.py").write_text(FINTO, encoding="utf-8")
        for d in ("vol/usr", "vol/Library/Preferences", "vol/Library/LaunchDaemons", "w/metal", "w/m27"):
            (tmp / d).mkdir(parents=True)
        shutil.copytree(LIB / "anathema", tmp / "hml")
        tool = tmp / "w/metal/anathema-media"
        tool.write_text(f'#!/bin/sh\nexec {sys.executable} -I {tmp / "am.py"} "$@"\n')
        tool.chmod(0o755)
        body = "".join(re.search(rf"^{n}\(\) \{{.*?^\}}\n", self.text, re.S | re.M)[0]
                       for n in ("nel_volume", "volume_m27", "italiano_disco"))
        (tmp / "hml/prova.sh").write_text(f"set -euo pipefail\nW=$1 SRC=/non/c-e\n{body}italiano_disco disco it it\n", encoding="utf-8")
        out = subprocess.run(["bash", str(tmp / "hml/prova.sh"), str(tmp / "w")], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        listed = (tmp / "w/m27/nel-volume.txt").read_text()
        self.assertIn("italiano\tmesso\t\t/Library/Preferences/com.apple.HIToolbox.plist\n", listed)
        self.assertEqual(len(listed.splitlines()), 6)
        self.assertEqual(sorted(p.name for p in (tmp / "w").iterdir()), ["m27", "metal"], "nothing left behind")


if __name__ == "__main__":
    unittest.main()
