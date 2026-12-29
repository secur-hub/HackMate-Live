"""The Trash of macOS 27 on Anathema: nel-disco/cestino, a root service that makes one link (tried in macOS by cestino.sh in the simulator)."""
import os
import plistlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live/anathema/nel-disco/cestino/radice"
SCRIPT = RADICE / "usr/local/hackmate/cestino.sh"


@unittest.skipIf(os.name == "nt", "needs links and owners")
class Cestino(unittest.TestCase):
    def setUp(self):
        self.r = Path(tempfile.mkdtemp(prefix="hml-cestino-"))
        self.addCleanup(shutil.rmtree, self.r, True)
        self.data, self.real, self.u = self.r / "System/Volumes/Data", self.r / ".Trashes", str(os.getuid())
        self.data.mkdir(parents=True)
        self.false = self.data / ".Trashes"
        bin_ = self.r / "bin"
        bin_.mkdir()
        self.tool(bin_ / "mount", 'echo "/dev/disk1s1 on / (apfs, local)"; echo "/dev/disk1s4 on /System/Volumes/Data (apfs, local, journaled)"')
        self.tool(bin_ / "ioreg", """printf '+-o M27@1  <class AppleAPFSVolume, id 0x1>\\n    "BSD Name" = "disk1s1"\\n+-o %s@4  <class AppleAPFSVolume, id 0x2>\\n    "BSD Name" = "disk1s4"\\n' "${VOLUME:-AnxData}" """)
        self.tool(bin_ / "ps", 'echo "/sbin/launchd${FINDER:-}"')
        self.tool(bin_ / "sudo", 'shift 2; exec "$@"')

    def tool(self, where, text):
        where.write_text("#!/bin/sh\n" + text + "\n")
        where.chmod(0o755)

    def run_it(self, **env):
        out = subprocess.run(["sh", str(SCRIPT)], capture_output=True, text=True, env=dict(
            os.environ, HML_RADICE=str(self.r), HML_PERCORSO=str(self.r / "bin"), HML_ATTESA="0", HML_PADRONE=self.u, **env))
        log = self.r / "Library/Logs/HackMate/cestino.log"
        return out.returncode, log.read_text() if log.exists() else ""

    def old(self, *names):
        d = self.false / self.u
        d.mkdir(parents=True)
        for n in names:
            (d / n).write_text(n)

    def test_the_link_once(self):
        rc, log = self.run_it()
        self.assertEqual((rc, os.readlink(self.false), log.count("\n")), (0, "/.Trashes", 1))
        self.assertTrue(self.real.is_dir())
        self.assertEqual(self.run_it(), (0, log), "the next starts say and do nothing")

    def test_too_late_for_this_start_is_said(self):
        self.assertIn("prossimo avvio", self.run_it(FINDER="\n/System/Library/CoreServices/Finder.app/Contents/MacOS/Finder")[1])

    def test_not_on_a_real_data_volume(self):
        rc, log = self.run_it(VOLUME="Data")
        self.assertEqual(rc, 0)
        self.assertIn("niente da fare", log)
        self.assertFalse(os.path.lexists(self.false) or self.real.exists())

    def test_what_was_there_goes_back_to_its_owner_and_overwrites_nothing(self):
        self.old("a b.txt", "segreto.txt", ".DS_Store")
        (self.real / self.u).mkdir(parents=True)
        (self.real / self.u / "segreto.txt").write_text("mio")
        rc, log = self.run_it()
        self.assertEqual(rc, 0, log)
        self.assertEqual((self.real / self.u / "segreto.txt").read_text(), "mio")
        self.assertEqual(sorted(p.name for p in (self.real / self.u / "Cestino di prima 1").iterdir()), ["a b.txt", "segreto.txt"])
        self.assertIn("2 spostate, 0 lasciate", log)
        self.assertNotIn("segreto", log)

    def test_what_does_not_move_stays_and_is_said(self):
        self.old("a.txt")
        (self.real).mkdir()
        (self.real / self.u).symlink_to(self.r / "bin")      # a planted link: not followed
        rc, log = self.run_it()
        self.assertEqual(rc, 0)
        self.assertIn("0 spostate, 1 lasciate in /System/Volumes/Data/.Trashes-prima-1", log)
        self.assertEqual((self.data / ".Trashes-prima-1" / self.u / "a.txt").read_text(), "a.txt")

    def test_links_and_other_owners_are_left_alone(self):
        for which in (self.real, self.false):
            which.symlink_to(self.r / "bin")
            rc, log = self.run_it()
            self.assertEqual(rc, 1)
            self.assertIn("NON FATTO", log)
            self.assertEqual(os.readlink(which), str(self.r / "bin"))
            which.unlink()
        self.false.mkdir()
        self.tool(self.r / "bin/ls", 'echo "drwx------ 2 99999 20 64 Jan 1 00:00 x"')
        self.assertEqual(self.run_it()[0], 1)
        self.assertTrue(self.false.is_dir() and not self.false.is_symlink())

    def test_only_root(self):
        env = dict(os.environ, HML_RADICE=str(self.r), HML_PADRONE="99999")
        self.assertEqual(subprocess.run(["sh", str(SCRIPT)], capture_output=True, env=env).returncode, 1)
        self.assertFalse(os.path.lexists(self.false))


class Service(unittest.TestCase):
    def test_the_plist(self):
        p = plistlib.loads((RADICE / "Library/LaunchDaemons/org.hackmate.cestino.plist").read_bytes())
        self.assertEqual((p["Label"], p["ProgramArguments"], p["RunAtLoad"]),
                         ("org.hackmate.cestino", ["/bin/sh", "/usr/local/hackmate/cestino.sh"], True))

    def test_nothing_is_deleted_and_the_finder_is_not_touched(self):
        code = "\n".join(x for x in SCRIPT.read_text(encoding="utf-8").splitlines() if not x.lstrip().startswith("#"))
        self.assertNotRegex(code, r"\brm\b|killall|pkill|osascript|-delete")


if __name__ == "__main__":
    unittest.main()
