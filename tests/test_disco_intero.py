"""Disco intero: macOS 27 prende tutto il disco su cui la live lo scrive.

- costruisci-in-alpine.sh «scrivi» (disco_intero): il servizio di launchd nel volume M27 (con un anathema-media finto che
  registra i comandi), con lo spazio libero lasciato dopo la partizione 2 (sgdisk vero);
- disco-intero/allarga-disco.sh: il servizio che al primo avvio chiama diskutil (finto) e poi si toglie;
- hmlanathema.disk_whole() e la riga della guida dopo la scrittura.
"""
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
SCRIPT = LIB / "anathema/costruisci-in-alpine.sh"
SERVIZIO = LIB / "anathema/disco-intero/allarga-disco.sh"
PLIST = LIB / "anathema/disco-intero/org.hackmate.allarga-disco.plist"
APFS = "7C3457EF-0000-11AA-AA11-00306543ECAC"
GUID = "4D6E3B2A-1C0F-4E8D-9A7B-6C5D4E3F2A1B"
MIB = 1024 * 1024


def funzioni() -> str:
    """Le funzioni del disco intero, prese dallo script così come sono."""
    text = SCRIPT.read_text(encoding="utf-8")
    start = text.index("DISCO_MIN_LIBERO=")
    end = text.index("\n}\n", text.index("disco_intero() {")) + 3
    return text[start:end]


def sgdisk_info(img: Path) -> dict:
    out = subprocess.run(["sgdisk", "-i", "2", str(img)], capture_output=True, text=True, check=True).stdout
    get = lambda k: re.search(rf"^{k}: *(.*)$", out, re.M).group(1)
    return {"tipo": get("Partition GUID code").split()[0], "guid": get("Partition unique GUID"),
            "inizio": int(get("First sector").split()[0]), "fine": int(get("Last sector").split()[0]),
            "nome": re.search(r"^Partition name: '(.*)'$", out, re.M).group(1)}


@unittest.skipUnless(shutil.which("sgdisk") and shutil.which("bash"), "needs sgdisk and bash")
class DiscoIntero(unittest.TestCase):
    """La partizione e il servizio, come li fa «scrivi» dopo aver copiato il disco di Anathema."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-disco-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / "hml/disco-intero").mkdir(parents=True)
        shutil.copy(SCRIPT, self.tmp / "hml")
        for f in (SERVIZIO, PLIST):
            shutil.copy(f, self.tmp / "hml/disco-intero")
        (self.tmp / "w/m27").mkdir(parents=True)
        (self.tmp / "w/metal").mkdir(parents=True)
        # anathema-media finto: il volume M27 è sulla partizione 2; registra ogni apfs-edit
        am = self.tmp / "w/metal/anathema-media"
        am.write_text("#!/bin/sh\necho \"$*\" >> \"$(dirname \"$0\")/chiamate\"\n"
                      "case \"$*\" in\n"
                      "  *@p2) echo 'volume M27 (editable)' ;;\n"
                      "  *@p[0-9]) exit 1 ;;\n"
                      "  *' stat /usr/local/hackmate'|*' stat /Library/Logs/HackMate') exit 1 ;;\n"
                      "  *' stat '*) [ -f \"$(dirname \"$0\")/scritto\" ] || case \"$*\" in *allarga*) exit 1 ;; esac ;;\n"
                      "  *' put '*) : > \"$(dirname \"$0\")/scritto\"; echo 'transazione: 2 file' ;;\n"
                      "esac\nexit 0\n")
        am.chmod(0o755)

    def disco(self, gib: float) -> Path:
        """Un disco come quello del passo 82, in piccolo: GPT, EFI da 200 MiB, APFS da 300 MiB, poi lo spazio in più."""
        img = self.tmp / "disco.raw"
        img.unlink(missing_ok=True)
        with open(img, "wb") as f:
            f.truncate(600 * MIB)
        subprocess.run(["sgdisk", "-n", "1:40:409639", "-t", "1:EF00", "-c", "1:EFI",
                        "-n", "2:409640:1024039", "-t", f"2:{APFS}", "-u", f"2:{GUID}", "-c", "2:disk image",
                        str(img)], check=True, capture_output=True)
        os.truncate(img, int(gib * 1024 * MIB))
        subprocess.run(["sgdisk", "-e", str(img)], check=True, capture_output=True)
        return img

    def esegui(self, img: Path, comando: str = "disco_intero") -> subprocess.CompletedProcess:
        prog = (f'set -euo pipefail; W=w; SRC=w/src; {funzioni()}\n'
                f'blockdev() {{ :; }}; dirname() {{ echo hml; }}\n{comando} "$1"')
        return subprocess.run(["bash", "-c", prog, "x", str(img)], cwd=self.tmp, capture_output=True, text=True,
                              encoding="utf-8")

    def test_service_in_the_volume_and_free_space_left_after_the_partition(self):
        """diskutil grows the partition into the free space that follows it: the table stays as sgdisk -e left it."""
        img = self.disco(3)
        prima = sgdisk_info(img)
        out = self.esegui(img)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual(sgdisk_info(img), prima, "the partition is not stretched (diskutil -69743, run 52031791669)")
        ultimo = int(re.search(r"last usable sector is (\d+)",
                               subprocess.run(["sgdisk", "-p", str(img)], capture_output=True, text=True).stdout).group(1))
        libero = (self.tmp / "w/m27/disco-intero.txt").read_text()
        self.assertEqual(libero, f"libero={ultimo - prima['fine']}\n")
        calls = (self.tmp / "w/metal/chiamate").read_text()
        self.assertIn("put /usr/local/hackmate/allarga-disco.sh", calls)
        self.assertIn("put /Library/LaunchDaemons/org.hackmate.allarga-disco.plist", calls)
        self.assertIn("mkdir /usr/local/hackmate --mode 755 --owner 0:0", calls)
        self.assertIn(f"{img}@p2 --volume M27", calls, "the service goes into the M27 volume of partition 2")

    def test_disk_as_big_as_the_system_is_left_alone(self):
        img = self.disco(1.5)          # meno di 2 GiB in più: niente
        prima = sgdisk_info(img)
        out = self.esegui(img)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("niente da allargare", out.stdout)
        self.assertEqual(sgdisk_info(img), prima)
        self.assertFalse((self.tmp / "w/metal/chiamate").exists(), "no service either")
        self.assertFalse((self.tmp / "w/m27/disco-intero.txt").exists())

    def test_without_anathema_media_nothing_is_written(self):
        img = self.disco(3)
        (self.tmp / "w/metal/anathema-media").unlink()
        out = self.esegui(img)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("manca anathema-media", out.stdout)
        self.assertFalse((self.tmp / "w/m27/disco-intero.txt").exists())

    def test_scrivi_calls_it_after_metal_and_can_be_switched_off(self):
        text = SCRIPT.read_text(encoding="utf-8")
        scrivi = text[text.index('if [ "$FASE" = scrivi ]'):text.index("fatto: disco scritto su")]
        self.assertLess(scrivi.index("usb-metal"), scrivi.index("passo usb-disco-intero disco_intero"))
        self.assertIn('"${HML_DISCO_INTERO:-1}" != 0', scrivi)
        self.assertIn("|| echo", scrivi[scrivi.index("passo usb-disco-intero"):], "a failure does not stop the install")


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class NelDisco(unittest.TestCase):
    """HML_NEL_DISCO: a ready folder of the live copied into the installed macOS (nel_disco in «scrivi»)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-nel-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / "w/metal").mkdir(parents=True)
        (self.tmp / "vol/Library/LaunchDaemons").mkdir(parents=True)
        (self.tmp / "vol/usr/local").mkdir(parents=True)
        # fake anathema-media: the M27 volume is the folder vol; --from must be a real file, the parent folder must exist
        am = self.tmp / "w/metal/anathema-media"
        am.write_bytes(b"""#!/bin/bash
q=$(cd "$(dirname "$0")/../.." && pwd); echo "$*" >>"$q/chiamate"; shift
case $1 in *@p2) ;; *) exit 1 ;; esac
shift; [ $# -gt 0 ] || { echo "volume M27 (editable)"; exit 0; }
shift 2
while [ $# -gt 0 ]; do case $1 in
stat) [ -e "$q/vol$2" ]; exit ;;
mkdir) mkdir "$q/vol$2" || exit 1; shift 6 ;;
put) cp "$4" "$q/vol$2" || exit 1; shift 8 ;;
*) exit 9 ;;
esac; done
""")
        am.chmod(0o755)

    def put(self, path: str, text: str = "x", mode: int = 0o644, name: str = "prova") -> None:
        f = self.tmp / "hml/nel-disco" / name / "radice" / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        f.chmod(mode)

    def esegui(self, name: str = "prova") -> subprocess.CompletedProcess:
        (self.tmp / "hml").mkdir(exist_ok=True)
        (self.tmp / "hml/x.sh").write_bytes(
            f'set -euo pipefail; W=w; SRC=w/src\n{funzioni()}\nnel_disco disco "$1"\n'.encode())
        return subprocess.run(["bash", "hml/x.sh", name], cwd=self.tmp, capture_output=True, text=True, encoding="utf-8")

    def test_the_folder_goes_into_the_volume(self):
        self.put("usr/local/hackmate/assistenza/avvia.sh", "#!/bin/sh")
        self.put("usr/local/hackmate/assistenza/con spazio.txt", "ciao")
        self.put("Library/LaunchDaemons/org.hackmate.prova.plist", "<plist/>")
        self.put("Library/Application Support/HackMate Prova/dati.txt", "dati")
        out = self.esegui()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("prova: 4 file nel volume M27 (disco@p2)", out.stdout)
        vol = self.tmp / "vol"
        self.assertEqual((vol / "usr/local/hackmate/assistenza/con spazio.txt").read_text(), "ciao")
        self.assertTrue((vol / "Library/LaunchDaemons/org.hackmate.prova.plist").is_file())
        calls = (self.tmp / "chiamate").read_text()
        self.assertRegex(calls, r"put /usr/local/hackmate/assistenza/avvia\.sh --from \S+ --mode 755 --owner 0:0")
        self.assertRegex(calls, r"put /Library/LaunchDaemons/org\.hackmate\.prova\.plist --from \S+ --mode 644 --owner 0:0")
        self.assertNotIn("mkdir /Library ", calls, "folders of macOS are left as they are")
        out = self.esegui()
        self.assertNotEqual(out.returncode, 0, "what is there already is never replaced")
        self.assertIn("c'è già nel disco", out.stdout)

    def test_system_places_and_bad_names_are_refused_before_writing(self):
        for path in ("Applications/x", "Applications/Safari.app/Contents/Info.plist", "Applications/HackMate/x",
                     "System/Library/x", "Library/Preferences/x.plist", "usr/bin/x", "private/etc/x",
                     "usr/local/bin/x", "usr/local/hackmate", "Library/Application Support/Altro/x",
                     "Library/Application Support/com.apple.TCC/TCC.db", "Library/Application Support/HackMate/com.apple.x",
                     "Library/Logs/x.log", "Library/LaunchDaemons/com.apple.x.plist", "Library/LaunchDaemons/altro.plist",
                     "Library/LaunchAgents/org.hackmate.x/y.plist", "Library/LaunchDaemons/org.hackmate.x.sh",
                     "Applications/HackMate.app/Contents/com.Apple.x"):
            shutil.rmtree(self.tmp / "hml", True)
            self.put("usr/local/hackmate-ok/ok")
            self.put(path)
            out = self.esegui()
            self.assertNotEqual(out.returncode, 0, path)
            self.assertIn("non è fra le cartelle ammesse", out.stdout)
            self.assertNotIn(" put ", (self.tmp / "chiamate").read_text())
        for name in ("../prova", "", "manca"):
            self.assertNotEqual(self.esegui(name).returncode, 0, name)

    def test_a_program_of_ours_goes_into_applications_and_replaces_nothing(self):
        (self.tmp / "vol/Applications").mkdir()
        self.put("Applications/HackMate Assistenza.app/Contents/MacOS/avvia", "#!/bin/sh", name="assistenza")
        self.put("Applications/HackMate Assistenza.app/Contents/Info.plist", "<plist/>", name="assistenza")
        out = self.esegui("assistenza")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertRegex((self.tmp / "chiamate").read_text(),
                         r"put /Applications/HackMate Assistenza\.app/Contents/MacOS/avvia --from .* --mode 755 --owner 0:0")
        shutil.rmtree(self.tmp / "vol/Applications/HackMate Assistenza.app")
        (self.tmp / "vol/Applications/HackMate Assistenza.app").mkdir()
        self.assertNotEqual(self.esegui("assistenza").returncode, 0, "a program with that name is there already")
        self.assertEqual(list((self.tmp / "vol/Applications/HackMate Assistenza.app").iterdir()), [])

    def test_remote_assistance_never_starts_by_itself(self):
        for folder in ("LaunchDaemons", "LaunchAgents"):
            shutil.rmtree(self.tmp / "hml", True)
            self.put("usr/local/hackmate/assistenza/avvia.sh", name="assistenza")
            self.put(f"Library/{folder}/org.hackmate.assistenza.plist", name="assistenza")
            out = self.esegui("assistenza")
            self.assertNotEqual(out.returncode, 0, folder)
            self.assertIn("non è fra le cartelle ammesse", out.stdout)
            self.assertFalse((self.tmp / "vol/usr/local/hackmate").exists(), "nothing was written")

    def test_scrivi_adds_them_only_when_asked_and_goes_on_if_it_fails(self):
        text = SCRIPT.read_text(encoding="utf-8")
        scrivi = text[text.index('if [ "$FASE" = scrivi ]'):text.index("fatto: disco scritto su")]
        self.assertLess(scrivi.index("usb-disco-intero disco_intero"), scrivi.index("${HML_NEL_DISCO:-}"))
        self.assertIn('if passo "usb-aggiunta-$nome" nel_disco', scrivi)
        self.assertIn('echo "aggiunte=$aggiunte"', scrivi)
        self.assertIn("for nome in cestino ${HML_NEL_DISCO:-}; do", scrivi, "the Trash fix is not a choice")


@unittest.skipUnless(shutil.which("sh"), "needs sh")
class Servizio(unittest.TestCase):
    """allarga-disco.sh con un diskutil finto: allarga, riprova, si toglie."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-servizio-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "radice"
        for d in ("usr/local/hackmate", "Library/LaunchDaemons", "Library/Logs"):
            (self.root / d).mkdir(parents=True)
        shutil.copy(SERVIZIO, self.root / "usr/local/hackmate/allarga-disco.sh")
        shutil.copy(PLIST, self.root / "Library/LaunchDaemons/org.hackmate.allarga-disco.plist")
        self.bin = self.tmp / "bin"
        self.bin.mkdir()

    # what diskutil said in the run with 4 processors, while the desktop was starting: nothing had been changed yet
    GARA = """Started APFS operation
Performing fsck_apfs -n -x /dev/disk0s2
error: container /dev/rdisk3 is mounted with write access; please re-run with -l
Storage system check exit code is 65
Error: -69716: Storage system verify or repair failed"""

    def diskutil(self, resize_ok: bool, container: int = 36297465856, disk: int = 120034123776,
                 lunga: bool = False, gare: int = 0, meta: bool = False) -> None:
        """gare: how many times it fails like in GARA; meta: a failure leaves the partition already grown."""
        (self.tmp / "gare").write_text(str(gare))
        (self.tmp / "gara").write_text(self.GARA)
        (self.tmp / "partizione").write_text(str(119500000000 if lunga else container))
        tmp = self.tmp.as_posix()
        (self.tmp / "contenitore").write_text(str(container))
        (self.bin / "diskutil").write_text(f"""#!/bin/sh
echo "$*" >> {tmp}/chiamate
c=$(cat {tmp}/contenitore)
case "$*" in
"info /") echo "   Volume Name:               Macintosh HD"
          echo "   Part of Whole:             disk3"
          echo "   APFS Physical Store:       disk0s2"
          echo "   Container Total Space:     36.3 GB ($c Bytes) (exactly 1 512-Byte-Units)" ;;
"info disk0s2") echo "   Part of Whole:             disk0"
          echo "   Disk Size:                 36.3 GB ($(cat {tmp}/partizione) Bytes) (exactly 1 512-Byte-Units)" ;;
"info disk0") echo "   Disk Size:                 120.0 GB ({disk} Bytes) (exactly 234441648 512-Byte-Units)" ;;
"apfs resizeContainer disk0s2 0")
    g=$(cat {tmp}/gare); if [ "$g" -gt 0 ]; then echo $((g - 1)) > {tmp}/gare; cat {tmp}/gara; exit 1; fi
    if [ -f {tmp}/lunga ]; then echo "Error: -69743: The new size must be different than the existing size"; exit 1; fi
    {'echo 119500000000 > ' + tmp + "/partizione" if resize_ok or meta else ':'}
    {'touch ' + tmp + "/lunga" if meta else ':'}
    {'echo 119500000000 > ' + tmp + '/contenitore; echo "Finished APFS operation"' if resize_ok else 'echo "Error: -69519"; exit 1'} ;;
"apfs resizeContainer disk0s2 $c") rm -f {tmp}/lunga; echo $c > {tmp}/partizione; echo "Finished APFS operation" ;;
list*) echo "/dev/disk0 (internal, physical):" ;;
esac
""")
        (self.bin / "diskutil").chmod(0o755)
        if lunga:
            (self.tmp / "lunga").write_text("")

    def avvia(self) -> subprocess.CompletedProcess:
        env = dict(os.environ, HML_RADICE=str(self.root), HML_PERCORSO=str(self.bin), HML_ATTESA="0",
                   HML_TENTATIVI="4")
        return subprocess.run(["sh", str(self.root / "usr/local/hackmate/allarga-disco.sh")], env=env,
                              capture_output=True, text=True, encoding="utf-8", timeout=60)

    def installato(self) -> bool:
        return (self.root / "Library/LaunchDaemons/org.hackmate.allarga-disco.plist").exists()

    def registro(self) -> str:
        return (self.root / "Library/Logs/HackMate/allarga-disco.log").read_text()

    def test_grows_once_and_goes_away(self):
        self.diskutil(resize_ok=True)
        out = self.avvia()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("apfs resizeContainer disk0s2 0", (self.tmp / "chiamate").read_text())
        self.assertIn("Fatto: macOS ora usa tutto il disco", self.registro())
        self.assertIn("contenitore da 36297465856 a 119500000000 byte", self.registro())
        self.assertFalse(self.installato())
        self.assertFalse((self.root / "usr/local/hackmate/allarga-disco.sh").exists())

    def test_partition_already_long(self):
        """-69743: the partition already reaches the end; it goes back to the container size, then both grow."""
        self.diskutil(resize_ok=True, lunga=True)
        self.avvia()
        calls = (self.tmp / "chiamate").read_text().splitlines()
        self.assertEqual([c for c in calls if "resizeContainer" in c],
                         ["apfs resizeContainer disk0s2 0", "apfs resizeContainer disk0s2 36297465856",
                          "apfs resizeContainer disk0s2 0"])
        self.assertIn("Fatto: macOS ora usa tutto il disco", self.registro())
        self.assertFalse(self.installato())

    def test_retries_on_the_next_starts_then_gives_up(self):
        self.diskutil(resize_ok=False)
        for avvio in (1, 2):
            self.assertEqual(self.avvia().returncode, 0)
            self.assertTrue(self.installato(), f"still there after start {avvio}")
            self.assertIn("riprovo al prossimo avvio", self.registro())
        self.avvia()
        self.assertFalse(self.installato())
        self.assertIn("Non riuscito dopo 3 avvii", self.registro())
        self.assertEqual((self.tmp / "chiamate").read_text().count("resizeContainer"), 3 * 4)

    def test_a_race_at_the_first_start_is_tried_again_in_the_same_start(self):
        self.diskutil(resize_ok=True, gare=2)
        self.avvia()
        self.assertEqual((self.tmp / "chiamate").read_text().count("resizeContainer"), 3)
        self.assertIn("Error: -69716", self.registro())
        self.assertIn("il contenitore è come prima: riprovo", self.registro())
        self.assertIn("Fatto: macOS ora usa tutto il disco (avvio 1, tentativo 3)", self.registro())
        self.assertFalse(self.installato())

    def test_never_left_half_way(self):
        """The partition grew, the container did not: at the end the partition is as long as the container again."""
        self.diskutil(resize_ok=False, meta=True)
        self.avvia()
        self.assertIn("è più lunga del contenitore: la riporto a 36297465856 byte", self.registro())
        self.assertEqual((self.tmp / "partizione").read_text().strip(), "36297465856")
        self.assertEqual((self.tmp / "contenitore").read_text().strip(), "36297465856")
        self.assertTrue(self.installato(), "and it tries again at the next start")

    def _dopo(self, volte: int, valore: str) -> None:
        """From the reading number volte on, «diskutil info /» shows another container size ("" = it does not answer)."""
        finto = self.bin / "diskutil"
        tmp = self.tmp.as_posix()
        finto.write_text(finto.read_text().replace(f"c=$(cat {tmp}/contenitore)\n", f"""c=$(cat {tmp}/contenitore)
if [ "$*" = "info /" ]; then echo x >> {tmp}/letture; fi
if [ -f {tmp}/letture ] && [ $(wc -l < {tmp}/letture) -ge {volte} ] && [ "$*" = "info /" ]; then
    c={valore}; [ -n "$c" ] || exit 1; fi
""", 1))

    def _ristretto(self) -> bool:
        return any("resizeContainer" in c and not c.endswith(" 0")
                   for c in (self.tmp / "chiamate").read_text().splitlines())

    def test_a_container_already_grown_is_never_shrunk(self):
        """The answer of the attempt was a failure, but the container is large when read again (1: is diskutil there?, 2: the
        size at the start, 3: after -69743, before the shrink; 4: after the attempt)."""
        for volte in (3, 4, 5):
            with self.subTest(volte=volte):
                self.setUp()
                self.diskutil(resize_ok=False, lunga=volte == 3, gare=0 if volte == 3 else 9)
                self._dopo(volte, "119500000000")
                self.avvia()
                self.assertFalse(self._ristretto(), self.registro())
                self.assertIn("Fatto: macOS ora usa tutto il disco", self.registro())
                self.assertFalse(self.installato())

    def test_unreadable_container_is_not_shrunk(self):
        self.diskutil(resize_ok=False, lunga=True)
        self._dopo(3, "")
        self.avvia()
        self.assertFalse(self._ristretto(), self.registro())
        self.assertIn("non restringo niente", self.registro())
        self.assertTrue(self.installato())

    def test_already_whole(self):
        self.diskutil(resize_ok=True, container=119500000000)
        self.avvia()
        self.assertNotIn("resizeContainer", (self.tmp / "chiamate").read_text())
        self.assertIn("usa già tutto il disco", self.registro())
        self.assertFalse(self.installato())

    def test_plist_starts_the_script_once(self):
        import plistlib
        p = plistlib.loads(PLIST.read_bytes())
        self.assertEqual(p["ProgramArguments"], ["/bin/sh", "/usr/local/hackmate/allarga-disco.sh"])
        self.assertTrue(p["RunAtLoad"])
        self.assertFalse(p["KeepAlive"])


class GuidaDopoLaScrittura(unittest.TestCase):
    """hmlanathema.disk_whole() legge l'esito di «scrivi»."""

    def setUp(self):
        import hmlanathema as hana
        hana._accanto().BLOCCO = False       # il blocco è in test_accanto.py
        self.hana = hana
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-dw-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / "m27").mkdir()
        (self.tmp / "logs").mkdir()
        old = hana.work_dir
        hana.work_dir = lambda: self.tmp
        self.addCleanup(setattr, hana, "work_dir", old)

    def test_states(self):
        self.assertEqual(self.hana.disk_whole(), {"state": "", "free": 0})
        (self.tmp / "m27/disco-intero.txt").write_text("libero=167772160\n")
        (self.tmp / "logs/riepilogo.txt").write_text("usb-disco                    OK     3 min\n"
                                                     "usb-disco-intero             OK     0 min\n")
        self.assertEqual(self.hana.disk_whole(), {"state": "ok", "free": 167772160 * 512})
        (self.tmp / "m27/disco-intero.txt").unlink()
        (self.tmp / "logs/riepilogo.txt").write_text("usb-disco-intero             ERRORE 1     0 min\n")
        self.assertEqual(self.hana.disk_whole()["state"], "failed")


if __name__ == "__main__":
    unittest.main()
