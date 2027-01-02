"""hmlanathema: area di lavoro sul disco e costruzione di Anathema dalla live.

I comandi di sistema (mount, mkfs, losetup, chroot) sono simulati: le cartelle
sono temporanee. La prova vera, con un Alpine e la compilazione, la fa la CI
(.github/workflows/anathema-prova.yml) con lo stesso script.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))
_TMP = tempfile.mkdtemp(prefix="hml-ana-")
os.environ.setdefault("HML_RUN", _TMP)

import hmlanathema as hana  # noqa: E402
import hmlefi  # noqa: E402
import hmlsys as hs  # noqa: E402

GB = 10**9
LSBLK = {"blockdevices": [
    {"name": "sda", "path": "/dev/sda", "size": 32 * GB, "type": "disk", "tran": "usb", "model": "Live",
     "children": [{"name": "sda1", "path": "/dev/sda1", "size": 32 * GB, "type": "part", "fstype": "iso9660"},
                  {"name": "sda2", "path": "/dev/sda2", "size": 4 * GB, "type": "part", "fstype": "ext4"}]},
    {"name": "nvme0n1", "path": "/dev/nvme0n1", "size": 1000 * GB, "type": "disk", "tran": "nvme",
     "model": "Samsung SSD 980",
     "children": [{"name": "nvme0n1p1", "path": "/dev/nvme0n1p1", "size": GB // 10, "type": "part", "fstype": "vfat"},
                  {"name": "nvme0n1p3", "path": "/dev/nvme0n1p3", "size": 800 * GB, "type": "part",
                   "fstype": "ntfs", "label": "Windows"},
                  {"name": "nvme0n1p4", "path": "/dev/nvme0n1p4", "size": 150 * GB, "type": "part",
                   "fstype": "ext4", "label": "dati"}]},
    {"name": "sdb", "path": "/dev/sdb", "size": 500 * GB, "type": "disk", "tran": "usb", "model": "WD Passport",
     "children": [{"name": "sdb1", "path": "/dev/sdb1", "size": 500 * GB, "type": "part", "fstype": "exfat"}]},
]}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-ana-t-"))
        self._saved = (hs.run, hs.RUN, hs.boot_disk, hana._free_bytes, hana._mounted, hs.read)
        hs.RUN = self.tmp
        hs.boot_disk = lambda: "sda"
        self.calls = []
        self.mounted = set()
        self.failing = set()
        self.busybox = False
        hs.run = self._run
        hana._mounted = lambda p: str(p) in self.mounted

    def tearDown(self):
        hs.run, hs.RUN, hs.boot_disk, hana._free_bytes, hana._mounted, hs.read = self._saved

    def _run(self, cmd, timeout=15, input_text=None):
        self.calls.append(cmd)
        name = cmd[0]
        if name in self.failing:
            return 32, "wrong fs type, bad option, bad superblock"
        if name == "lsblk":
            return 0, json.dumps(LSBLK)
        if name == "mount":
            self.mounted.add(cmd[-1])
            return 0, ""
        if name == "umount":
            self.mounted.discard(cmd[-1])
            return 0, ""
        if name == "losetup" and self.busybox and len(cmd) > 2 and cmd[1].startswith("--"):
            return 1, "losetup: unrecognized option: find\nBusyBox v1.38.0 multi-call binary."
        if name == "losetup" and "--show" in cmd:
            return 0, "/dev/loop7\n"
        if name == "losetup" and cmd[1:] == ["-f"]:
            return 0, "/dev/loop3\n"
        return 0, ""


class Requirements(Base):
    def test_memory_internet_uefi(self):
        hs.read = lambda path: "MemTotal:       16303104 kB\n" if path == "/proc/meminfo" else ""
        reqs = {r["id"]: r for r in hana.requirements(online=False)}
        self.assertTrue(reqs["ram"]["ok"])
        self.assertIn("16 GB", reqs["ram"]["text"])
        self.assertFalse(reqs["rete"]["ok"])
        hs.read = lambda path: "MemTotal:        8000000 kB\n" if path == "/proc/meminfo" else ""
        self.assertFalse({r["id"]: r for r in hana.requirements(online=True)}["ram"]["ok"])


class Candidates(Base):
    def test_which_partitions(self):
        free = {"/dev/nvme0n1p3": 300 * GB, "/dev/nvme0n1p4": 60 * GB, "/dev/sdb1": 400 * GB}
        probed = []

        def fake_free(path):
            dev = [c for c in self.calls if c[0] == "mount"][-1][-2]
            probed.append(dev)
            return free.get(dev, 0)
        hana._free_bytes = fake_free
        cands = {c["dev"]: c for c in hana.candidates()}
        self.assertEqual(set(cands), {"/dev/nvme0n1p3", "/dev/nvme0n1p4", "/dev/sdb1"})  # no vfat, no live stick
        self.assertTrue(cands["/dev/nvme0n1p3"]["ok"])
        self.assertFalse(cands["/dev/nvme0n1p4"]["ok"])
        self.assertIn("liberi", cands["/dev/nvme0n1p4"]["why"])
        self.assertTrue(cands["/dev/sdb1"]["usb"])
        mounts = [c for c in self.calls if c[0] == "mount"]
        self.assertTrue(all("ro" in c for c in mounts), "probing is read-only")
        self.assertIn(["mount", "-t", "ntfs3", "-o", "ro", "/dev/nvme0n1p3", str(self.tmp / "anathema-probe")], mounts)
        self.assertFalse(self.mounted, "everything probed is unmounted again")

    def test_windows_not_fully_shut_down(self):
        self.failing.add("mount")
        cands = {c["dev"]: c for c in hana.candidates()}
        self.assertFalse(cands["/dev/nvme0n1p3"]["ok"])
        self.assertIn("Windows", cands["/dev/nvme0n1p3"]["why"])


class Area(Base):
    def test_open_with_busybox_losetup(self):
        """The live has BusyBox losetup: no --find --show, so -f then attach."""
        hana._free_bytes = lambda p: 200 * GB
        self.busybox = True
        ok, msg = hana.open_area("/dev/nvme0n1p3", "ntfs")
        self.assertTrue(ok, msg)
        image = hana.part_mnt() / hana.AREA_DIR / hana.AREA_FILE
        loops = [c for c in self.calls if c[0] == "losetup"]
        self.assertEqual(loops[1:], [["losetup", "-f"], ["losetup", "/dev/loop3", str(image)]])
        self.assertEqual(self.calls[-1][-2:], ["/dev/loop3", str(hana.area_mnt())])
        self.assertEqual(hana.load_state()["loop"], "/dev/loop3")

    def test_open_creates_one_sparse_file(self):
        hana._free_bytes = lambda p: 200 * GB
        ok, msg = hana.open_area("/dev/nvme0n1p3", "ntfs")
        self.assertTrue(ok, msg)
        image = hana.part_mnt() / hana.AREA_DIR / hana.AREA_FILE
        self.assertEqual(image.stat().st_size, hana.AREA_BYTES)
        self.assertLess(image.stat().st_blocks * 512, 10**6, "sparse: nothing written yet")
        names = [c[0] for c in self.calls]
        self.assertEqual(names, ["mount", "mkfs.ext4", "losetup", "mount"])
        self.assertEqual(self.calls[0][:5], ["mount", "-t", "ntfs3", "-o", "rw,sparse"])   # else 110 GB of zeros
        self.assertIn(str(image), self.calls[1])
        self.assertNotIn("/dev/nvme0n1p3", self.calls[1], "the partition itself is never formatted")
        self.assertEqual(hana.load_state()["loop"], "/dev/loop7")
        # reopening reuses the file
        self.calls.clear()
        self.mounted.clear()
        self.assertTrue(hana.open_area("/dev/nvme0n1p3", "ntfs")[0])
        self.assertNotIn("mkfs.ext4", [c[0] for c in self.calls])

    def test_not_enough_space_or_windows_locked(self):
        hana._free_bytes = lambda p: 50 * GB
        ok, msg = hana.open_area("/dev/sdb1", "exfat")
        self.assertFalse(ok)
        self.assertFalse((hana.part_mnt() / hana.AREA_DIR / hana.AREA_FILE).exists())
        self.failing.add("mount")
        ok, msg = hana.open_area("/dev/nvme0n1p3", "ntfs")
        self.assertFalse(ok)
        self.assertIn("Avvio rapido", msg)
        self.assertFalse(hana.open_area("/dev/sda1", "vfat")[0])

    def test_mkfs_failure_leaves_nothing(self):
        hana._free_bytes = lambda p: 200 * GB
        self.failing.add("mkfs.ext4")
        self.assertFalse(hana.open_area("/dev/sdb1", "exfat")[0])
        self.assertFalse((hana.part_mnt() / hana.AREA_DIR / hana.AREA_FILE).exists())

    def test_close_and_remove(self):
        hana._free_bytes = lambda p: 200 * GB
        hana.open_area("/dev/sdb1", "exfat")
        self.calls.clear()
        hana.close_area()
        names = [c[0] for c in self.calls]
        self.assertIn("losetup", names)
        self.assertFalse(self.mounted)
        ok, msg = hana.remove_area("/dev/sdb1", "exfat")
        self.assertTrue(ok, msg)
        self.assertFalse((hana.part_mnt() / hana.AREA_DIR).exists())
        self.assertFalse(self.mounted)


class Build(Base):
    def setUp(self):
        super().setUp()
        self.popen = []
        self._popen = subprocess.Popen

        class FakeProc:
            pid = 999999

        def fake_popen(cmd, **kw):
            self.popen.append((cmd, kw))
            return FakeProc()
        subprocess.Popen = fake_popen
        hana.chroot_dir().mkdir(parents=True)

    def tearDown(self):
        subprocess.Popen = self._popen
        super().tearDown()

    def test_licenses_are_required(self):
        ok, msg = hana.start("completa")
        self.assertFalse(ok)
        self.assertIn("licenze", msg)
        self.assertEqual(self.popen, [])

    def test_scrivi_leaves_the_address_for_the_assistance_program(self):
        import hmlassist
        vero, hmlassist.indirizzo = hmlassist.indirizzo, lambda: "https://esempio.it/assistenza/"
        self.addCleanup(setattr, hmlassist, "indirizzo", vero)
        conf = hana.chroot_dir() / "hml/nel-disco/assistenza/radice/usr/local/hackmate/assistenza.conf"
        self.assertTrue(hana.start("scrivi", "/dev/sdz", extra={"HML_NEL_DISCO": "assistenza"})[0])
        self.assertEqual(conf.read_text(encoding="ascii"), "HML_ASSIST_URL='https://esempio.it/assistenza/'\n")
        self.assertTrue(hana.start("scrivi", "/dev/sdz")[0])
        self.assertFalse(conf.exists(), "not asked for: nothing is written")
        self.assertFalse((hana.script_dir() / "nel-disco/assistenza/radice/usr").exists())

    def test_start_runs_the_script_in_the_area(self):
        os.environ["SSL_CERT_FILE"] = "/somewhere/host-only.pem"
        os.environ["HTTPS_PROXY"] = "http://proxy:3128"
        self.addCleanup(os.environ.pop, "SSL_CERT_FILE", None)
        self.addCleanup(os.environ.pop, "HTTPS_PROXY", None)
        ok, msg = hana.start("completa", licenses=True)
        self.assertTrue(ok, msg)
        cmd, kw = self.popen[0]
        self.assertEqual(cmd, ["chroot", str(hana.chroot_dir()), "/bin/bash", "/hml/costruisci-in-alpine.sh",
                               "completa"])
        self.assertEqual(kw["env"]["LICENZE_APPLE"], "AGREE")
        self.assertEqual(kw["env"]["ANATHEMA_REV"], hana.ANATHEMA_REV)
        self.assertEqual(kw["env"]["SKIP_BOOT"], "1")
        self.assertEqual(kw["env"]["HTTPS_PROXY"], "http://proxy:3128")
        self.assertNotIn("SSL_CERT_FILE", kw["env"], "nothing from the live's environment leaks in")
        self.assertTrue(kw["start_new_session"], "the build survives the guide")
        self.assertTrue((hana.chroot_dir() / "hml/costruisci-in-alpine.sh").is_file())
        self.assertTrue((hana.chroot_dir() / "hml/patches").is_dir())
        self.assertEqual(hana.load_state()["phase"], "completa")

    def test_progress(self):
        logs = hana.work_dir() / "logs"
        logs.mkdir(parents=True)
        (logs / "riepilogo.txt").write_text("pacchetti                    OK     0 min\n"
                                            "00-preflight                 ERRORE 1     0 min\n"
                                            "05-src                       ERRORE 137     3 min\n")
        (logs / "hml-completa.log").write_text("=== [00:47:40] 05-src\nKilled\n")
        hana.save_state(phase="completa")
        p = hana.progress()
        self.assertEqual(p["failed"], "05-src", "the preflight is only informative")
        self.assertEqual(p["done"][0], ("pacchetti", "OK", 0))
        self.assertIn("Killed", p["tail"])
        self.assertFalse(p["finished"])

    def test_progress_after_resume(self):
        """A step that failed and then succeeded on resume is no longer reported as failed."""
        logs = hana.work_dir() / "logs"
        logs.mkdir(parents=True)
        (logs / "riepilogo.txt").write_text("50-payload                   OK     1 min\n"
                                            "81-install                   ERRORE 1     6 min\n"
                                            "81-install                   OK     9 min\n")
        hana.save_state(phase="completa")
        self.assertEqual(hana.progress()["failed"], "")

    def test_resume_points_in_script(self):
        text = (LIB / "anathema/costruisci-in-alpine.sh").read_text()
        for mark in ("fatto 50", "fatto 81", "fatto 82", "DELETE_TARS=1", "DELETE_CONTAINER=1"):
            self.assertIn(mark, text)
        # FERMA_DOPO=50 (copia personale nella prova su GitHub) esce prima di cancellare payload.tar
        self.assertLess(text.index('"${FERMA_DOPO:-}" = 50'), text.index('rm -f "$M/payload.tar"'))
        # il KDK si estrae una volta sola: a una ripresa «kdk extract» rifiuterebbe la cartella già piena
        self.assertIn("if fatto kdk; then", text)
        self.assertLess(text.index("segna() {"), text.index("passo kdk"))
        # installazione su un disco interno: voce «macOS 27 Golden Gate» nel menu di avvio, non per le chiavette USB
        self.assertIn('efibootmgr -c -d "$DEV" -p 1 -L "macOS 27 Golden Gate"', text)
        self.assertLess(text.index('!= usb ]'), text.index('efibootmgr -c -d "$DEV" -p 1'))
        # la prova di avvio in QEMU: l'OVMF di Alpine richiede SMM (senza, schermo nero dall'inizio)
        self.assertIn('M27_QEMU_EXTRA="-machine smm=on -global driver=cfi.pflash01,property=secure,value=on"', text)
        # programmi ricompilati della copia personale rimessi al loro posto prima del passo 40
        self.assertLess(text.index('"$W/copia/aot/list.tsv"'), text.index("passo 40-aot"))
        workflow = (Path(__file__).resolve().parent.parent / ".github/workflows/anathema-prova.yml").read_text()
        self.assertIn("secrets.CHIAVE_PERSONALE", workflow)
        self.assertIn("-pass env:CHIAVE", workflow, "the password never appears on a command line")
        for block in workflow.split("- name: ")[1:]:
            if "name: PERSONALE" in block and "upload-artifact" in block:
                self.assertIn("retention-days: 90 ", block)

    def test_install_targets_include_internal_disks(self):
        hana.save_state(dev="/dev/nvme0n1p3", fstype="ntfs")
        by = {d["dev"]: d for d in hana.install_targets()}
        self.assertFalse(by["/dev/sda"]["ok"], "never the live system's disk...")
        self.assertIn("HackMate-Live", by["/dev/sda"]["why"], "...but it is listed, with the reason")
        self.assertFalse(by["/dev/nvme0n1"]["ok"])
        self.assertIn("area di lavoro", by["/dev/nvme0n1"]["why"])
        self.assertTrue(by["/dev/nvme0n1"]["windows"])
        usb = by["/dev/sdb"]
        self.assertTrue(usb["ok"] and usb["usb"])
        self.assertEqual(usb["kind"], "usb")
        self.assertEqual(usb["contents"], ["exFAT 500 GB"])
        hana.save_state(dev="/dev/sdb1", fstype="exfat")    # area on the USB disk: the internal one is free now
        by = {d["dev"]: d for d in hana.install_targets()}
        self.assertTrue(by["/dev/nvme0n1"]["ok"])
        self.assertEqual(by["/dev/nvme0n1"]["kind"], "nvme")
        self.assertFalse(by["/dev/sdb"]["ok"])

    def test_install_targets_after_importing_a_copy(self):
        """The copy is read from a partition of a full internal disk: once imported, that disk can be chosen."""
        hana.save_state(dev="/dev/sdb1", fstype="exfat")
        cm = str(hana.copy_mnt())
        disks = json.loads(json.dumps(LSBLK))
        base_run = self._run

        def run(cmd, timeout=15, input_text=None):
            if cmd[0] == "lsblk":
                disks["blockdevices"][1]["children"][1]["mountpoint"] = cm if cm in self.mounted else None
                return 0, json.dumps(disks)
            return base_run(cmd, timeout, input_text)
        hs.run = run
        self.mounted.add(cm)                                 # left open by the import
        by = {d["dev"]: d for d in hana.install_targets()}
        self.assertNotIn(cm, self.mounted)
        self.assertTrue(by["/dev/nvme0n1"]["ok"], by["/dev/nvme0n1"]["why"])
        self.assertTrue(by["/dev/nvme0n1"]["windows"])
        # something else still open on it: offered all the same, the guide closes it after asking (release_disk)
        disks["blockdevices"][1]["children"][2]["mountpoint"] = "/mnt/dati"
        hs.run = lambda cmd, timeout=15, input_text=None: (0, json.dumps(disks)) if cmd[0] == "lsblk" \
            else base_run(cmd, timeout, input_text)
        by = {d["dev"]: d for d in hana.install_targets()}
        self.assertTrue(by["/dev/nvme0n1"]["ok"])
        self.assertEqual(by["/dev/nvme0n1"]["open"], ["/mnt/dati"])

    def test_usb_targets(self):
        hs_usb = hs.usb_disks
        self.addCleanup(setattr, hs, "usb_disks", hs_usb)
        hs.usb_disks = lambda: [{"dev": "/dev/sdb", "size": 64 * GB, "boot": False},
                                {"dev": "/dev/sdc", "size": 32 * GB, "boot": False},
                                {"dev": "/dev/sda", "size": 128 * GB, "boot": True}]
        self.assertEqual([d["dev"] for d in hana.usb_targets()], ["/dev/sdb"])


class FullStick(Base):
    """La «chiavetta completa»: la live con una partizione HML-MACOS27 dove macOS 27 è già pronto."""

    def setUp(self):
        super().setUp()
        self._bootstrap = hana.bootstrap
        hana.bootstrap = lambda: (True, "")
        disks = json.loads(json.dumps(LSBLK))
        disks["blockdevices"][0]["children"].append(
            {"name": "sda5", "path": "/dev/sda5", "size": 30 * GB, "type": "part", "fstype": "ext4",
             "label": hana.STICK_LABEL})
        disks["blockdevices"][2]["children"].append(     # un'altra chiavetta completa, non quella di avvio
            {"name": "sdb2", "path": "/dev/sdb2", "size": 30 * GB, "type": "part", "fstype": "ext4",
             "label": hana.STICK_LABEL})
        self.lsblk = json.dumps(disks)

    def tearDown(self):
        hana.bootstrap = self._bootstrap
        super().tearDown()

    def _run(self, cmd, timeout=15, input_text=None):
        if cmd[0] == "lsblk":
            self.calls.append(cmd)
            return 0, self.lsblk
        return super()._run(cmd, timeout, input_text)

    def test_found_on_the_boot_stick_first(self):
        self.assertEqual(hana.stick_copy_part(), "/dev/sda5")
        hs.boot_disk = lambda: "sdc"
        self.assertIn(hana.stick_copy_part(), ("/dev/sda5", "/dev/sdb2"))
        self.lsblk = json.dumps(LSBLK)
        self.assertEqual(hana.stick_copy_part(), "")

    def test_opens_without_internet_and_is_never_deleted(self):
        ok, why = hana.open_stick_copy()
        self.assertFalse(ok, "no Alpine on the partition: incomplete stick")
        self.assertIn("incompleta", why)
        self.assertIn(["mount", "-t", "ext4", "-o", "rw", "/dev/sda5", str(hana.area_mnt())], self.calls)
        (hana.chroot_dir() / "etc").mkdir(parents=True)
        (hana.chroot_dir() / "etc/alpine-release").write_text("3.25.0\n")
        self.assertEqual(hana.open_stick_copy(), (True, ""))
        self.assertFalse([c for c in self.calls if c[0] == "losetup"], "no work file, no loop device")
        self.assertTrue(hana.on_stick())
        self.assertEqual(hana.load_state()["dev"], "/dev/sda5")
        ok, _why = hana.remove_area("/dev/sda5", "ext4")
        self.assertFalse(ok)
        self.assertFalse([c for c in self.calls if c[0] == "umount"], "refused before closing anything")
        hana.close_area()
        self.assertFalse(hana.load_state()["stick"])
        self.assertFalse(hana.on_stick())


class PersonalCopy(Build):
    def test_names_and_version(self):
        rev = hana.ANATHEMA_REV[:7]
        self.assertEqual(hana.copy_kind(f"anathema-risultato-{rev}.tar.zst.aes"), "risultato")
        self.assertEqual(hana.copy_kind(f"anathema-programmi-ricompilati-{rev}.tar.zst.aes"), "programmi")
        self.assertEqual(hana.copy_kind("anathema-risultato-0000000.tar.zst.aes"), "", "another Anathema version")
        self.assertEqual(hana.copy_kind("PERSONALE-cifrato-anathema-risultato-finale.zip"), "risultato")
        self.assertEqual(hana.copy_kind("PERSONALE-cifrato-anathema-programmi-ricompilati (1).zip"), "programmi")
        self.assertEqual(hana.copy_kind("foto.zip"), "")

    def test_found_on_a_usb_disk_only_where_mounted(self):
        found_dir = hs.RUN / "anathema-cerca" / "Download"
        found_dir.mkdir(parents=True)
        (found_dir / "PERSONALE-cifrato-anathema-risultato-finale.zip").write_bytes(b"x" * 10)
        (found_dir / "altro.zip").write_bytes(b"y")
        run = hs.run

        def only_sdb1(cmd, timeout=15, input_text=None):
            if cmd[0] == "mount" and "/dev/sdb1" not in cmd:
                return 32, "no"
            return run(cmd, timeout, input_text)
        hs.run = only_sdb1
        copies = hana.personal_copies()
        self.assertEqual(len(copies), 1, copies)
        c = copies[0]
        self.assertEqual((c["dev"], c["fstype"], c["kind"], c["size"]), ("/dev/sdb1", "exfat", "risultato", 10))
        self.assertEqual(c["path"], "Download/PERSONALE-cifrato-anathema-risultato-finale.zip")
        mounts = [cmd for cmd in self.calls if cmd[0] == "mount" and "/dev/sdb1" in cmd]
        self.assertIn("ro", mounts[0], "searching never writes")

    def test_import_keeps_the_password_off_the_command_line(self):
        copy = {"dev": "/dev/sdb1", "fstype": "exfat", "kind": "risultato",
                "path": "Download/PERSONALE-cifrato-anathema-risultato-finale.zip"}
        ok, msg = hana.start_import(copy, "segreta-123")
        self.assertTrue(ok, msg)
        mount = [cmd for cmd in self.calls if cmd[0] == "mount"][-1]
        self.assertEqual(mount[-2:], ["/dev/sdb1", str(hana.copy_mnt())])
        self.assertIn("ro", mount)
        cmd, kw = self.popen[-1]
        self.assertEqual(cmd[-3:], ["importa", "risultato", "/copia-src/" + copy["path"]])
        self.assertNotIn("segreta-123", " ".join(cmd))
        self.assertEqual(kw["env"]["HML_CHIAVE"], "segreta-123")
        self.assertEqual(hana.load_state()["phase"], "importa")
        self.assertNotIn("segreta", json.dumps(hana.load_state()), "never written to disk")
        self.assertFalse(hana.start_import(copy, "")[0], "a password is needed")

    def test_import_from_an_address(self):
        url = "https://spazio.example/x/PERSONALE-cifrato-anathema-programmi-ricompilati.zip?dl=1"
        self.assertEqual(hana.url_kind(url), "programmi")
        self.assertEqual(hana.url_kind("https://nas.example/s/Ab12"), "")
        self.assertFalse(hana.start_import_url("ftp://x/y", "risultato", "pw")[0])
        self.assertFalse(hana.start_import_url(url, "", "pw")[0])
        ok, msg = hana.start_import_url(url, "programmi", "segreta-123")
        self.assertTrue(ok, msg)
        cmd, kw = self.popen[-1]
        self.assertEqual(cmd[-3:], ["importa", "programmi", url])
        self.assertNotIn("segreta-123", " ".join(cmd))
        self.assertEqual(kw["env"]["HML_CHIAVE"], "segreta-123")

    def test_import_finished_and_login(self):
        logs = hana.work_dir() / "logs"
        logs.mkdir(parents=True)
        (logs / "hml-importa.log").write_text("=== [10:00:00] importa-copia\n\n=== [10:04:00] fatto: copia importata "
                                              "(risultato)\n")
        hana.save_state(phase="importa")
        self.assertTrue(hana.progress()["finished"])
        creds = hana.work_dir() / "m27" / "credentials"
        creds.mkdir(parents=True)
        (creds / "user").write_text("anathema\n")
        (creds / "password").write_text("Xy7\n")
        self.assertEqual(hana.macos_login(), ("anathema", "Xy7"))
        self.assertEqual(hana.disk_login(), ("anathema", "Xy7", "copia"))
        written = hana.work_dir() / "m27/scritto.txt"
        written.write_text("disco=/dev/sdc\naccesso=base\n")
        self.assertEqual(hana.disk_login(), ("anathema", "Hackmate2026!", "base"))
        self.assertEqual(hana.macos_login(), ("anathema", "Hackmate2026!", "Xy7"), "both, for the assistance to remove")
        written.write_text("accesso=incerta-base\n")
        self.assertEqual(hana.disk_login(), ("anathema", "Hackmate2026!", "incerta"))
        written.write_text("accesso=incerta-scelta\n")
        self.assertEqual(hana.disk_login(), ("anathema", "", "incerta"))
        written.write_text("disco=/dev/sdc\naccesso=scelta\n")
        self.assertEqual(hana.disk_login(), ("anathema", "", "scelta"), "after a restart of the live nobody knows it")

    def test_macos_password_goes_to_the_script_from_stdin_only(self):
        read, write = os.pipe()
        self.addCleanup(os.close, read)
        fake = subprocess.Popen

        def popen(cmd, **kw):
            proc = fake(cmd, **kw)
            proc.stdin = os.fdopen(write, "wb")
            return proc
        subprocess.Popen = popen
        ok, msg = hana.start("scrivi", "/dev/sdc", password="Segreta 2027")
        self.assertTrue(ok, msg)
        self.assertEqual(os.read(read, 100), b"Segreta 2027\n")
        cmd, kw = self.popen[-1]
        self.assertEqual(kw["stdin"], subprocess.PIPE)
        self.assertEqual(kw["env"]["HML_ACCESSO"], "scelta")
        self.assertNotIn("Segreta", str(cmd) + str(kw["env"]))
        kept = hana.hs.RUN / "macos-password"
        self.assertEqual(kept.read_text(), "Segreta 2027")
        if os.name == "posix":
            self.assertEqual(kept.stat().st_mode & 0o777, 0o600)
        self.assertEqual([str(f) for f in hana.work_dir().rglob("*") if f.is_file() and "Segreta" in f.read_text(errors="replace")],
                         [], "nothing in the work area, which may be the stick")
        (hana.work_dir() / "m27").mkdir(parents=True, exist_ok=True)
        (hana.work_dir() / "m27/scritto.txt").write_text("accesso=scelta\n")
        self.assertEqual(hana.disk_login()[1:], ("Segreta 2027", "scelta"))
        self.assertIn("Segreta 2027", hana.macos_login(), "what the assistance removes from its texts")
        subprocess.Popen = fake
        self.assertTrue(hana.start("scrivi", "/dev/sdc", extra={"HML_ACCESSO": "base"})[0])
        self.assertEqual(self.popen[-1][1]["stdin"], subprocess.DEVNULL, "without a password nothing waits for it")
        hana.start("scrivi", "/dev/sdc")
        self.assertEqual(self.popen[-1][1]["stdin"], subprocess.DEVNULL)
        self.assertNotIn("HML_ACCESSO", self.popen[-1][1]["env"])
        self.assertFalse(kept.exists(), "it was the password of another disk")


class IntelDrivers(Build):
    PLAN = {"model": "skl", "platform": "59120000", "hdmi": "D", "name": "HD 530", "laptop": False, "simulated": True,
            "network": "1", "network_id": "8086:15b8", "wifi": "", "wifi_driver": "", "audio": "", "audio_codec": "",
            "memory": "", "needs_mb": 0,
            "stolen_mb": 64, "metal": "desktop"}

    def setUp(self):
        super().setUp()
        self.m27 = hana.work_dir() / "m27"
        for name in ("deb/pipe273.target.qcow2", "stick/stick.img"):
            (self.m27 / name).parent.mkdir(parents=True, exist_ok=True)
            (self.m27 / name).write_text("prima")
        hana._free_bytes = lambda p: 60 * GB

    def test_plan_from_the_hardware(self):
        from hwprobe import igpu
        real_avx2, hana._avx2 = hana._avx2, lambda: True
        self.addCleanup(setattr, hana, "_avx2", real_avx2)
        saved = igpu.collect, igpu.is_laptop, igpu.ethernet_anathema, hana._audio_plan, igpu.wifi_itlwm, igpu.wifi_anathema
        self.addCleanup(lambda: [setattr(igpu, k, v) for k, v in zip(("collect", "is_laptop", "ethernet_anathema"),
                                                                    saved)] + [setattr(hana, "_audio_plan", saved[3]),
                                                                               setattr(igpu, "wifi_itlwm", saved[4]),
                                                                               setattr(igpu, "wifi_anathema", saved[5])])
        igpu.wifi_itlwm = lambda root="/": ""
        igpu.wifi_anathema = lambda root="/": ""
        igpu.collect = lambda root="/", mem="/dev/mem": {"gpu": {"device": "0x1912"}, "errors": [], "hdmi_outputs": "D",
                                                         "stolen_mb": 64}
        igpu.is_laptop = lambda root="/": False
        igpu.ethernet_anathema = lambda root="/": {"driver": "em", "rete": "1", "id": "8086:15b8"}
        hana._audio_plan = lambda: {}       # the audio of this machine does not count
        self.assertEqual(hana.intel_plan(), {}, "no sources in this folder: they are added when the ISO is made")
        src = self.tmp / "script"
        (src / "intel").mkdir(parents=True)
        (src / "intel/chiavetta-intel.sh").write_text("")
        real, hana.script_dir = hana.script_dir, lambda: src
        self.addCleanup(setattr, hana, "script_dir", real)
        self.assertEqual(hana.intel_plan(), dict(self.PLAN, opengl=False), "no OpenGL script in this live")
        hana._avx2 = lambda: False
        self.assertEqual(hana.intel_plan(), dict(self.PLAN, metal="no", opengl=False))
        hana._avx2 = lambda: True
        (src / "intel/opengl-intel.sh").write_text("")
        self.assertEqual(hana.intel_plan(), dict(self.PLAN, opengl=True))
        # a Wi-Fi that only itlwm drives: "wifi" also covers the Intel Ethernet (M27_NET=1) and USB adapters
        igpu.wifi_itlwm = lambda root="/": "24fd"
        self.assertEqual(hana.intel_plan(), dict(self.PLAN, network="wifi", wifi="24fd", wifi_driver="itlwm", opengl=True))
        igpu.ethernet_anathema = lambda root="/": {"driver": "re", "rete": "re", "id": "10ec:8168"}
        self.assertEqual(hana.intel_plan()["network"], "re", "a Realtek card wins: re and wifi do not go together")
        igpu.ethernet_anathema = lambda root="/": {}
        self.assertEqual(hana.intel_plan()["network"], "wifi")
        igpu.wifi_itlwm = lambda root="/": ""
        self.assertEqual(hana.intel_plan()["network"], "")
        # a Wi-Fi that Anathema's own driver drives (the NUC8's 9560): "anawifi", with the Intel Ethernet if there is one
        igpu.wifi_anathema = lambda root="/": "9df0"
        self.assertEqual(hana.intel_plan()["network"], "anawifi")
        igpu.ethernet_anathema = lambda root="/": {"driver": "em", "rete": "1", "id": "8086:15be"}
        self.assertEqual(hana.intel_plan(), dict(self.PLAN, network="anawifi", network_id="8086:15be", wifi="9df0",
                                                 wifi_driver="anathema", opengl=True))
        igpu.ethernet_anathema = lambda root="/": {"driver": "re", "rete": "re", "id": "10ec:8168"}
        self.assertEqual(hana.intel_plan()["network"], "re", "a Realtek card wins here too")
        igpu.ethernet_anathema = lambda root="/": {}
        igpu.wifi_anathema = lambda root="/": ""
        igpu.collect = lambda root="/", mem="/dev/mem": {"gpu": {"device": "0x5912"}, "errors": ["VBT"]}
        self.assertEqual(hana.intel_plan()["hdmi"], "BCD", "BIOS table not read")
        igpu.collect = lambda root="/", mem="/dev/mem": {"gpu": {"device": "0x5916"}, "errors": [], "stolen_mb": 32}
        igpu.is_laptop = lambda root="/": True
        self.assertEqual(hana.intel_plan()["memory"], "19,9")
        self.assertEqual(hana.intel_plan()["metal"], "desktop", "HD 620 with 32 MB: the desktop is composed with Metal")
        igpu.collect = lambda root="/", mem="/dev/mem": {}
        self.assertEqual(hana.intel_plan(), {})

    def kit(self, *names: str) -> None:
        """What chiavetta-completa.yml leaves on the complete stick."""
        (self.m27 / "corredo").mkdir(exist_ok=True)
        (hana.work_dir() / "metal").mkdir(exist_ok=True)
        for path in (self.m27 / "target_uuid", self.m27 / "corredo/target_uuid"):
            path.write_text("UUID\n")
        (self.m27 / "corredo/anathema").write_text(hana.kit_mark())
        (hana.work_dir() / "metal/.pronto").write_text(hana.ANATHEMA_REV)
        for name in names:
            (self.m27 / "corredo" / name).write_text("x")

    def test_ready_loader_on_the_complete_stick(self):
        self.assertFalse(hana.intel_ready(self.PLAN))
        self.kit("skl_59120000_D_intera_rete0.img.zst")
        self.assertTrue(hana.intel_ready(self.PLAN, metal=True))
        self.assertFalse(hana.intel_ready(self.PLAN, network=True))
        self.assertFalse(hana.intel_ready(dict(self.PLAN, hdmi="B")), "another card")
        self.assertFalse(hana.intel_ready(dict(self.PLAN, needs_mb=34)))
        self.kit("skl_59120000_D_intera_retewifi.img.zst")
        self.assertTrue(hana.intel_ready(self.PLAN, network="wifi"))
        self.assertFalse(hana.intel_ready(self.PLAN, network="anawifi"))
        self.kit("skl_59120000_D_intera_reteanawifi.img.zst")
        self.assertTrue(hana.intel_ready(self.PLAN, network="anawifi"))
        (hana.work_dir() / "metal/.pronto").write_text("altra versione")
        self.assertFalse(hana.intel_ready(self.PLAN, metal=True))
        self.assertTrue(hana.intel_ready(self.PLAN))
        (self.m27 / "target_uuid").write_text("ALTRO\n")
        self.assertFalse(hana.intel_ready(self.PLAN), "another copy of macOS")

    def test_loaders_made_with_other_fixes_are_refused(self):
        """A stick made before the Realtek driver was fixed keeps the old driver: the mark has the patches in it."""
        self.kit("skl_59120000_D_intera_rete0.img.zst")
        self.assertFalse(hana.kit_outdated())
        for old in (hana.ANATHEMA_REV, hana.ANATHEMA_REV + " correzioni=0123456789abcdef"):
            (self.m27 / "corredo/anathema").write_text(old)
            self.assertFalse(hana.intel_ready(self.PLAN), old)
            self.assertTrue(hana.kit_outdated())
        (self.m27 / "corredo/anathema").unlink()
        self.assertFalse(hana.kit_outdated(), "no kit at all")

    def test_nuc_with_little_space_gets_the_drivers_without_opengl(self):
        """Seen on a NUC8: complete stick, 1.15 GB free. OpenGL does not fit, the ready drivers do."""
        plan = {"model": "cfl", "platform": "", "hdmi": "no", "memory": "", "needs_mb": None, "network": "anawifi",
                "audio": "ioaudiohda", "metal": "desktop", "opengl": True, "laptop": False}
        self.kit("cfl_base_no_intera_reteanawifi_audio-ioaudiohda.img.zst")
        hana._free_bytes = lambda p: 1_150_000_000
        args = (plan, "anawifi", True, "ioaudiohda")
        self.assertIn("OpenGL accelerato: qui non si può aggiungere", hana.opengl_space(*args))
        ok, why = hana.start_intel(plan, "anawifi", licenses=True, metal=True, audio="ioaudiohda", opengl=True)
        self.assertFalse(ok)
        self.assertEqual(hana.intel_refused(), why, "the reason stays")
        log = hana.log_file("intel").read_text(encoding="utf-8")
        self.assertIn(why, log)
        self.assertIn("rete=anawifi audio=ioaudiohda metal=1 opengl=1", log)
        self.assertEqual(self.popen, [])
        self.assertEqual(hana.start_intel(plan, "anawifi", metal=True, audio="ioaudiohda"), (True, ""))
        self.assertEqual(hana.intel_refused(), "", "started: the old reason goes away")
        hana._free_bytes = lambda p: 11 * GB
        self.assertEqual(hana.opengl_space(*args), "")

    def test_no_room_and_no_ready_loader_promises_nothing(self):
        """A complete stick without this PC's loader: 1.15 GB free, 12-22 needed. Said before any license is accepted."""
        plan = {"model": "cfl", "platform": "", "hdmi": "no", "memory": "", "needs_mb": None, "network": "anawifi",
                "audio": "ioaudiohda", "metal": "desktop", "opengl": True, "laptop": False}
        hana._free_bytes = lambda p: 1_150_000_000
        args = (plan, "anawifi", True, "ioaudiohda")
        why = hana.drivers_space(*args)
        self.assertIn("non sono fra quelli già pronti", why)
        self.assertIn("Serve una chiavetta completa aggiornata", why)
        self.assertIn("22 GB", why)
        self.assertNotIn("Gli altri driver si aggiungono lo stesso", hana.opengl_space(*args))
        self.assertEqual(hana.start_intel(plan, "anawifi", metal=True, audio="ioaudiohda"), (False, why),
                         "the reason is the space, not the missing AGREE")
        self.assertEqual(hana.intel_refused(), why)
        self.kit("cfl_base_no_intera_reteanawifi_audio-ioaudiohda.img.zst")
        self.assertEqual(hana.drivers_space(*args), "")
        self.assertIn("Gli altri driver si aggiungono lo stesso", hana.opengl_space(*args))

    def test_low_bios_memory_text(self):
        plan = {"needs_mb": 48, "stolen_mb": 32, "network": "re", "audio": ""}
        self.assertIn("Alza ad almeno 64 MB la voce DVMT Pre-Allocated", hana.intel_memory_text(plan))
        self.assertIn("La rete e l'audio da soli non si possono mettere", hana.intel_memory_text(plan))
        self.assertNotIn("La rete e l'audio", hana.intel_memory_text(dict(plan, network=False)))

    def test_what_was_written_on_the_disk(self):
        self.assertEqual(hana.written_drivers(), {})
        (self.m27 / "scritto.txt").write_text("disco=/dev/sda\nmodello=cfl\nrete=anawifi\nmetal=1\nopengl=0\n")
        self.assertEqual(hana.written_drivers()["rete"], "anawifi")

    def test_ready_loader_needs_neither_licenses_nor_space(self):
        self.kit("skl_59120000_D_intera_rete0.img.zst")
        hana._free_bytes = lambda p: GB
        seen = {}
        real, hana.start = hana.start, lambda phase, **kw: (seen.update(kw, phase=phase), (True, ""))[1]
        self.addCleanup(setattr, hana, "start", real)
        self.assertEqual(hana.start_intel(self.PLAN, metal=True), (True, ""))
        self.assertEqual((seen["phase"], seen["licenses"], seen["ready"]), ("intel", False, True))
        self.assertEqual(seen["extra"]["HML_METAL"], "1")
        self.assertFalse(hana.start_intel(self.PLAN, network=True, licenses=True)[0], "not on the stick: space needed")

    def test_the_kit_covers_every_card(self):
        """corredo_varianti() in the script against every answer of tahoe_driver()."""
        from hwprobe import igpu
        text = (LIB / "anathema/costruisci-in-alpine.sh").read_text(encoding="utf-8")
        body = re.search(r"^corredo_varianti\(\) \{(.*?)^\}", text, re.S | re.M).group(1)
        kit = set(re.search(r"printf '%s\\n' (.*)", body).group(1).replace("'", "").split())
        outputs = re.search(r"for u in ([^;]+);", body).group(1).split()
        kit |= {f"skl|59120000|{u}|" for u in outputs}
        needed = set()
        for dev in {*igpu.CFL_NUC, *igpu.CFL_DESKTOP, *igpu.KBL_DESKTOP, *igpu.KBL_LAPTOP}:
            for laptop in (True, False):
                for hdmi in ("no", "B", "C", "D", "BC", "BD", "CD", "BCD"):
                    for mb in (None, 32, 64):
                        p = igpu.tahoe_driver(dev, laptop, hdmi, mb)
                        if p and not p["needs_mb"]:
                            needed.add("|".join((p["model"], p["platform"], p["hdmi"], p["memory"])))
        self.assertEqual(kit, needed)

    def test_start_needs_licenses_a_copy_and_space(self):
        ok, msg = hana.start_intel(self.PLAN)
        self.assertFalse(ok)
        self.assertIn("licenze", msg)
        hana._free_bytes = lambda p: GB
        ok, msg = hana.start_intel(self.PLAN, licenses=True)
        self.assertFalse(ok)
        self.assertIn("liberi", msg)
        (self.m27 / "stick/stick.img").unlink()
        self.assertFalse(hana.start_intel(self.PLAN, licenses=True)[0])
        self.assertEqual(self.popen, [])

    def test_start_passes_the_variant(self):
        ok, msg = hana.start_intel(self.PLAN, network=True, licenses=True)
        self.assertTrue(ok, msg)
        cmd, kw = self.popen[0]
        self.assertEqual(cmd[-1], "intel")
        self.assertEqual({k: v for k, v in kw["env"].items() if k.startswith(("HML_", "LIC"))},
                         {"HML_MODELLO": "skl", "HML_IGPU": "59120000", "HML_HDMI": "D", "HML_RETE": "1",
                          "HML_MEMORIA": "", "HML_METAL": "0", "LICENZE_APPLE": "AGREE"},
                         "no audio and no OpenGL: HML_AUDIO and HML_GL are not passed, the script sees what it saw before")
        self.assertEqual(hana.load_state()["phase"], "intel")
        hana.start_intel(self.PLAN, licenses=True)
        hana.start_intel(self.PLAN, network="wifi", licenses=True)
        self.assertEqual([p[1]["env"]["HML_RETE"] for p in self.popen], ["1", "0", "wifi"])

    FRIEND = dict(PLAN, hdmi="CD", network="re", network_id="10ec:8168", audio="ioaudiohda",
                  audio_codec="Realtek ALC887")

    def test_plan_puts_network_and_sound_by_itself(self):
        """intel_plan(): the network driver from the PCI IDs and the sound driver from the codec, no questions."""
        from hwprobe import igpu
        saved = igpu.collect, igpu.is_laptop, igpu.ethernet_anathema, hana._audio_plan, hana._avx2, hana.script_dir
        self.addCleanup(lambda: ([setattr(igpu, k, v) for k, v in zip(("collect", "is_laptop", "ethernet_anathema"),
                                                                     saved)],
                                 setattr(hana, "_audio_plan", saved[3]), setattr(hana, "_avx2", saved[4]),
                                 setattr(hana, "script_dir", saved[5])))
        igpu.collect = lambda root="/", mem="/dev/mem": {"gpu": {"device": "0x1912"}, "errors": [], "hdmi_outputs": "CD",
                                                         "stolen_mb": 64}
        igpu.is_laptop = lambda root="/": False
        hana._avx2 = lambda: True
        src = self.tmp / "script"
        (src / "intel").mkdir(parents=True)
        (src / "intel/chiavetta-intel.sh").write_text("")
        hana.script_dir = lambda: src
        cases = (({"driver": "re", "rete": "re", "id": "10ec:8168"}, "re"),
                 ({"driver": "alc", "rete": "alc", "id": "1969:e0a1"}, "alc"),
                 ({"driver": "em", "rete": "1", "id": "8086:15b8"}, "1"),
                 ({}, ""))
        sound = {"driver": "ioaudiohda", "codec": "Realtek ALC887", "codec_id": "0x10ec0887", "controller": "8086:a2f0"}
        for net, rete in cases:
            for audio in (sound, {}):
                with self.subTest(net=net.get("id"), audio=bool(audio)):
                    igpu.ethernet_anathema = lambda root="/", n=net: dict(n)
                    hana._audio_plan = lambda a=audio: dict(a)
                    plan = hana.intel_plan()
                    self.assertEqual((plan["network"], plan["network_id"]), (rete, net.get("id", "")))
                    self.assertEqual((plan["audio"], plan["audio_codec"]),
                                     ("ioaudiohda", "Realtek ALC887") if audio else ("", ""))
                    self.assertEqual(plan["hdmi"], "CD", "the outputs still come from the BIOS table")

    def test_nuc8_plan_has_the_intel_network(self):
        """The NUC8 (8086:3EA5 with an I219-V 8086:15BE): intel_plan() reads the PCI bus and puts HML_RETE=1."""
        from hwprobe import igpu
        root = self.tmp / "nuc8"
        for slot, ids in (("0000:00:02.0", ("0x8086", "0x3ea5", "0x030000")),
                          ("0000:00:1f.6", ("0x8086", "0x15be", "0x020000"))):
            d = root / "sys/bus/pci/devices" / slot
            d.mkdir(parents=True)
            for name, value in zip(("vendor", "device", "class"), ids):
                (d / name).write_text(value + "\n")
        real_eth = igpu.ethernet_anathema
        saved = igpu.collect, igpu.is_laptop, igpu.ethernet_anathema, hana._audio_plan, hana._avx2, hana.script_dir
        self.addCleanup(lambda: ([setattr(igpu, k, v) for k, v in zip(("collect", "is_laptop", "ethernet_anathema"),
                                                                     saved)],
                                 setattr(hana, "_audio_plan", saved[3]), setattr(hana, "_avx2", saved[4]),
                                 setattr(hana, "script_dir", saved[5])))
        igpu.collect = lambda r="/", mem="/dev/mem": {"gpu": {"device": "0x3ea5"}, "errors": [], "stolen_mb": 64}
        igpu.is_laptop = lambda r="/": False
        igpu.ethernet_anathema = lambda r="/": real_eth(str(root))
        hana._audio_plan, hana._avx2 = lambda: {}, lambda: True
        src = self.tmp / "script"
        (src / "intel").mkdir(parents=True)
        (src / "intel/chiavetta-intel.sh").write_text("")
        hana.script_dir = lambda: src
        plan = hana.intel_plan()
        self.assertEqual((plan["model"], plan["network"], plan["network_id"]), ("cfl", "1", "8086:15be"))
        self.assertEqual(plan["metal"], "desktop")
        self.assertTrue(hana.start_intel(plan, plan["network"], licenses=True, metal=True)[0])
        self.assertEqual(self.popen[-1][1]["env"]["HML_RETE"], "1")

    def test_friend_pc_variant_reaches_the_script(self):
        ok, msg = hana.start_intel(self.FRIEND, self.FRIEND["network"], licenses=True, metal=True,
                                   audio=self.FRIEND["audio"])
        self.assertTrue(ok, msg)
        env = self.popen[0][1]["env"]
        self.assertEqual({k: env[k] for k in ("HML_HDMI", "HML_RETE", "HML_AUDIO", "HML_METAL")},
                         {"HML_HDMI": "CD", "HML_RETE": "re", "HML_AUDIO": "ioaudiohda", "HML_METAL": "1"})
        self.assertTrue(hana.start_intel(self.FRIEND, "alc", licenses=True)[0])
        self.assertEqual(self.popen[1][1]["env"]["HML_RETE"], "alc")
        self.assertTrue(hana.start_intel(self.FRIEND, "wifi", licenses=True)[0])
        self.assertEqual(self.popen[2][1]["env"]["HML_RETE"], "wifi")
        self.assertFalse(hana.start_intel(self.FRIEND, "wlan", licenses=True)[0], "unknown network: nothing starts")
        self.assertEqual(len(self.popen), 3)

    def test_friend_pc_loader_on_the_complete_stick(self):
        """The name of the ready loader carries network and sound: the stick never mixes them up."""
        self.kit("skl_59120000_CD_intera_rete0.img.zst", "skl_59120000_CD_intera_rete1.img.zst")
        self.assertTrue(hana.intel_ready(self.FRIEND))
        self.assertFalse(hana.intel_ready(self.FRIEND, "re", True, "ioaudiohda"))
        self.assertFalse(hana.intel_ready(self.FRIEND, "re", True))
        self.kit("skl_59120000_CD_intera_retere_audio-ioaudiohda.img.zst")
        self.assertTrue(hana.intel_ready(self.FRIEND, "re", True, "ioaudiohda"))
        self.assertFalse(hana.intel_ready(self.FRIEND, "re", True), "Realtek without sound is another loader")
        self.assertFalse(hana.intel_ready(self.FRIEND, "alc", True, "ioaudiohda"))
        self.assertFalse(hana.intel_ready(self.FRIEND, "nessuna"))

    def test_audio_one_driver_only(self):
        self.assertTrue(hana.start_intel(self.PLAN, licenses=True, audio="ioaudiohda")[0])
        self.assertTrue(hana.start_intel(self.PLAN, licenses=True, audio="1")[0])
        self.assertEqual([p[1]["env"]["HML_AUDIO"] for p in self.popen], ["ioaudiohda", "anathemahda"])
        ok, msg = hana.start_intel(self.PLAN, licenses=True, audio="ioaudiohda,anathemahda")
        self.assertFalse(ok)
        self.assertIn("IOAudioHDA", msg)
        self.assertEqual(len(self.popen), 2)

    def test_metal_needs_more_space_and_the_right_processor(self):
        self.assertTrue(hana.start_intel(self.PLAN, licenses=True, metal=True)[0])
        self.assertTrue(hana.start_intel(dict(self.PLAN, metal="no"), licenses=True, metal=True)[0])
        self.assertEqual([p[1]["env"]["HML_METAL"] for p in self.popen], ["1", "0"])
        hana._free_bytes = lambda p: 15 * GB
        self.assertFalse(hana.start_intel(self.PLAN, licenses=True, metal=True)[0])
        self.assertTrue(hana.start_intel(self.PLAN, licenses=True)[0], "enough without Metal")

    def test_an_old_metal_failure_does_not_stay(self):
        logs = hana.work_dir() / "logs"
        logs.mkdir(parents=True)
        hana.save_state(phase="scrivi")
        disk = "usb-disco OK 9 min\nusb-caricatore OK 0 min\n"
        (logs / "riepilogo.txt").write_text(disk + "usb-metal ERRORE 1 1 min\n")
        self.assertEqual(hana.progress()["failed"], "usb-metal")
        (logs / "riepilogo.txt").write_text(disk + "usb-metal ERRORE 1 1 min\n" + disk)
        p = hana.progress()
        self.assertEqual((p["failed"], [d for d in p["done"] if d[0] == "usb-metal"]), ("", []))
        (logs / "riepilogo.txt").write_text(disk + "usb-wifi ERRORE 1 0 min\n")
        self.assertEqual(hana.progress()["failed"], "usb-wifi")
        (logs / "riepilogo.txt").write_text(disk + "usb-wifi ERRORE 1 0 min\n" + disk)
        self.assertEqual(hana.progress()["failed"], "", "installed again without Wi-Fi")
        (logs / "riepilogo.txt").write_text("intel-driver OK 9 min\nmetal-pezzi ERRORE 1 1 min\nintel-driver OK 1 min\n")
        self.assertEqual(hana.progress()["failed"], "")

    def test_little_reserved_memory(self):
        laptop = dict(self.PLAN, platform="59160000", laptop=True, memory="19,9", stolen_mb=32)
        self.assertTrue(hana.start_intel(laptop, licenses=True)[0])
        self.assertEqual(self.popen[0][1]["env"]["HML_MEMORIA"], "19,9")
        ok, msg = hana.start_intel(dict(self.PLAN, needs_mb=39, stolen_mb=32), licenses=True)
        self.assertFalse(ok)
        self.assertIn("32 MB", msg)
        self.assertIn("DVMT", msg)
        self.assertEqual(len(self.popen), 1)

    def test_opengl_needs_the_script_and_more_space(self):
        hana.start_intel(self.PLAN, licenses=True, opengl=True)
        self.assertNotIn("HML_GL", self.popen[-1][1]["env"], "this live cannot add OpenGL")
        plan = dict(self.PLAN, opengl=True)
        hana._free_bytes = lambda p: hana.INTEL_FREE + GB
        ok, msg = hana.start_intel(plan, licenses=True, opengl=True)
        self.assertFalse(ok)
        self.assertIn("22 GB", msg)
        self.assertTrue(hana.start_intel(plan, licenses=True)[0], "without OpenGL the old limit holds")
        self.assertNotIn("HML_GL", self.popen[-1][1]["env"])
        hana._free_bytes = lambda p: 60 * GB
        self.assertTrue(hana.start_intel(plan, licenses=True, opengl=True)[0])
        self.assertEqual(self.popen[-1][1]["env"]["HML_GL"], "1")

    def test_opengl_on_the_complete_stick_downloads_with_the_licenses(self):
        """The loader comes from the complete stick, but OpenGL is always downloaded: AGREE is needed."""
        self.kit("skl_59120000_D_intera_rete1.img.zst")
        plan = dict(self.PLAN, opengl=True)
        self.assertTrue(hana.intel_ready(plan, "1"))
        ok, msg = hana.start_intel(plan, "1", licenses=False, opengl=True)
        self.assertFalse(ok, "no AGREE, no OpenGL")
        self.assertIn("licenze", msg)
        self.assertEqual(len(self.popen), 0)
        self.assertTrue(hana.start_intel(plan, "1", licenses=False)[0], "the drivers alone need nothing")
        self.assertTrue(hana.start_intel(plan, "1", licenses=True, opengl=True)[0])
        self.assertEqual((self.popen[-1][1]["env"]["HML_GL"], self.popen[-1][1]["env"]["LICENZE_APPLE"]), ("1", "AGREE"))

    def test_state_and_removal(self):
        self.assertEqual(hana.intel_state(), {})
        self.assertFalse(hana.remove_intel()[0], "nothing to put back")
        self.assertEqual((self.m27 / "stick/stick.img").read_text(), "prima")
        (self.m27 / "stick/stick.img.originale").write_text("originale")
        (self.m27 / "intel.txt").write_text("modello=skl\npiattaforma=59120000\nhdmi=D\nrete=1\n")
        self.assertEqual(hana.intel_state(), {"modello": "skl", "piattaforma": "59120000", "hdmi": "D", "rete": "1"})
        (self.m27 / "gl/radice").mkdir(parents=True)
        self.assertTrue(hana.remove_intel()[0])
        self.assertEqual((self.m27 / "stick/stick.img").read_text(), "originale")
        self.assertEqual(hana.intel_state(), {})
        self.assertFalse((self.m27 / "gl").exists(), "the prepared OpenGL no longer goes onto disks")


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class IntelScript(unittest.TestCase):
    """The «intel» phase, with a stand-in for tools/ricerca-igpu/chiavetta-intel.sh."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-int-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / "hml/intel").mkdir(parents=True)
        shutil.copy(LIB / "anathema/costruisci-in-alpine.sh", self.tmp / "hml")
        (self.tmp / "w/m27/stick").mkdir(parents=True)
        (self.tmp / "w/m27/stick/stick.img").write_text("prima")
        (self.tmp / "w/m27/target_uuid").write_text("UUID\n")
        (self.tmp / "w/m27/copia-rev").write_text(hana.ANATHEMA_REV[:7] + "\n")

    def run_phase(self, body: str, licenses: str = "AGREE", metal: str = "", audio: str = "", phase: str = "intel",
                  gl: str | None = None, **more: str) -> subprocess.CompletedProcess:
        (self.tmp / "hml/intel/chiavetta-intel.sh").write_bytes(("set -e\n" + body).encode())
        (self.tmp / "hml/intel/metal-pezzi.sh").write_bytes(("set -e\n" + metal).encode())
        if gl is not None:
            (self.tmp / "hml/intel/opengl-intel.sh").write_bytes(("set -e\n" + gl).encode())
        env = dict(os.environ, ANATHEMA_W="w", ANATHEMA_REV=hana.ANATHEMA_REV, LICENZE_APPLE=licenses,
                   HML_METAL="1" if metal else "0",
                   HML_MODELLO="skl", HML_IGPU="59120000", HML_HDMI="D", HML_RETE="1",
                   HML_MEMORIA="19,9", HML_AUDIO=audio, HML_GL="1" if gl is not None else "0")
        env.update(more)
        return subprocess.run(["bash", "hml/costruisci-in-alpine.sh", phase, "disco-che-non-c-e"], env=env, cwd=self.tmp,
                              capture_output=True, text=True, encoding="utf-8")

    def test_only_a_copy_of_this_anathema(self):
        """copia-rev right, different or missing: with another version nothing is built, written or changed."""
        rev = self.tmp / "w/m27/copia-rev"
        (self.tmp / "w/m27/deb").mkdir()
        (self.tmp / "w/m27/deb/pipe273.target.qcow2").write_text("disco")
        for text in (hana.ANATHEMA_REV[:7] + "\n", hana.ANATHEMA_REV + "\n"):
            rev.write_text(text)
            out = self.run_phase("echo driver\n")
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            write = self.run_phase("echo mai\n", phase="scrivi")
            self.assertEqual(write.returncode, 2, "the copy is fine, the disk is missing: " + write.stdout + write.stderr)
        (self.tmp / "w/m27/intel.txt").unlink()
        for text, it, en in (("d7a1104\n", "un'altra versione di Anathema: d7a1104", "another version of Anathema: d7a1104"),
                             ("", "Non si sa con quale versione", "is unknown"),
                             (None, "Non si sa con quale versione", "is unknown")):
            rev.unlink(missing_ok=True)
            if text is not None:
                rev.write_text(text)
            for phase, licenses in (("intel", "AGREE"), ("intel", ""), ("corredo", "AGREE"), ("scrivi", "")):
                with self.subTest(rev=text, phase=phase, licenses=licenses):
                    out = self.run_phase("echo toccato >w/toccato\n", phase=phase, licenses=licenses)
                    self.assertEqual(out.returncode, 8, out.stdout + out.stderr)
                    for words in (it, en, "rifai la copia", "build the copy again",
                                  f"anathema-risultato-{hana.ANATHEMA_REV[:7]}.tar.zst.aes"):
                        self.assertIn(words, out.stdout)
                    self.assertFalse((self.tmp / "w/toccato").exists())
                    self.assertFalse((self.tmp / "w/m27/intel.txt").exists())
                    self.assertFalse((self.tmp / "w/m27/corredo").exists())
                    self.assertEqual((self.tmp / "w/m27/stick/stick.img").read_text(), "prima")
        self.assertRegex((self.tmp / "w/logs/riepilogo.txt").read_text(), r"copia-versione +ERRORE 1")

    def test_a_build_left_by_another_anathema_is_not_resumed(self):
        m27 = self.tmp / "w/m27"
        (m27 / ".fatto-81").write_text("")
        for rev, said in (("d7a1104c9a0aab6875da7c0f14e9742f0544db77", True), (None, True), (hana.ANATHEMA_REV, False)):
            (m27 / "lavoro-rev").unlink(missing_ok=True)
            if rev:
                (m27 / "lavoro-rev").write_text(rev + "\n")
            # apk missing or failing stops the good one right after the check
            (self.tmp / "bin").mkdir(exist_ok=True)
            (self.tmp / "bin/apk").write_bytes(b"#!/bin/sh\nexit 1\n")
            (self.tmp / "bin/apk").chmod(0o755)
            out = self.run_phase("echo mai\n", phase="completa",
                                 PATH=f"{self.tmp / 'bin'}{os.pathsep}{os.environ['PATH']}")
            self.assertEqual("lasciata a metà" in out.stdout, said, out.stdout + out.stderr)
            self.assertEqual(out.returncode == 8, said, out.stdout + out.stderr)

    def test_network_driver_reaches_the_script(self):
        out = self.run_phase('echo "rete $HML_RETE"\n', HML_RETE="re")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("rete re", (self.tmp / "w/logs/intel-driver.log").read_text())
        self.assertIn("rete=re", (self.tmp / "w/m27/intel.txt").read_text().split())
        wifi = self.run_phase('echo "rete $HML_RETE"\n', HML_RETE="wifi")
        self.assertEqual(wifi.returncode, 0, wifi.stdout + wifi.stderr)
        self.assertIn("rete=wifi", (self.tmp / "w/m27/intel.txt").read_text().split())
        bad = self.run_phase("echo driver\n", HML_RETE="wlan")
        self.assertEqual(bad.returncode, 3, bad.stdout + bad.stderr)

    def test_laptop_drivers_are_written_down(self):
        """F24: with the laptop platform 59160000 chiavetta-intel.sh turns M27_LAPTOP on by itself; intel.txt says so."""
        out = self.run_phase("echo driver\n", HML_IGPU="59160000", HML_HDMI="no")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("portatile=1", (self.tmp / "w/m27/intel.txt").read_text().split())
        off = self.run_phase("echo driver\n", HML_IGPU="59160000", HML_HDMI="no", HML_PORTATILE="0")
        self.assertEqual(off.returncode, 0, off.stdout + off.stderr)
        self.assertIn("portatile=0", (self.tmp / "w/m27/intel.txt").read_text().split())
        bad = self.run_phase("echo driver\n", HML_PORTATILE="si")
        self.assertEqual(bad.returncode, 3, bad.stdout + bad.stderr)

    def marks(self) -> tuple[str, str]:
        """The kit's mark for the guide and for the script, over the same folder."""
        text = (self.tmp / "hml/costruisci-in-alpine.sh").read_text(encoding="utf-8")
        body = re.search(r"^patch_impronta\(\) \{.*?^corredo_segno\(\)[^\n]*\n", text, re.S | re.M).group(0)
        (self.tmp / "hml/segno.sh").write_bytes(("set -euo pipefail\n" + body + "corredo_segno\n").encode())
        out = subprocess.run(["bash", "hml/segno.sh"], cwd=self.tmp, env=dict(os.environ, ANATHEMA_REV=hana.ANATHEMA_REV),
                             capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(out.returncode, 0, out.stderr)
        saved, hana.script_dir = hana.script_dir, lambda: self.tmp / "hml"
        try:
            return hana.kit_mark(), out.stdout
        finally:
            hana.script_dir = saved

    def test_the_mark_follows_everything_that_changes_a_loader(self):
        """The folder of the ISO: patches, chiavetta-intel.sh, HMLGraficaIntel, memory and audio fixes."""
        hml, src = self.tmp / "hml", Path(__file__).resolve().parents[1] / "tools/ricerca-igpu"
        shutil.copytree(LIB / "anathema/patches", hml / "patches")
        shutil.copy(LIB / "anathema/wifi-rete.py", hml)
        shutil.copy(LIB / "anathema/attesa_grafica.py", hml)
        shutil.copytree(src / "HMLGraficaIntel", hml / "intel/HMLGraficaIntel")
        for f in ("chiavetta-intel.sh", "memoria-kbl.py", "ioaudiohda-compila.sh", "ioaudiohda-grafica.patch",
                  "ioaudiohda-hdmi-prima.patch", "ioaudiohda-realtek-coef.patch", "metal-pezzi.sh"):
            shutil.copy(src / f, hml / "intel")
        guide, script = self.marks()
        self.assertEqual(guide, script)
        seen = {guide}
        patch = next((hml / f"patches/{hana.ANATHEMA_REV[:7]}").glob("*.patch"))
        for f in (patch, hml / "wifi-rete.py", hml / "attesa_grafica.py", hml / "intel/chiavetta-intel.sh", hml / "intel/memoria-kbl.py",
                  hml / "intel/HMLGraficaIntel/HMLGraficaIntel.cpp", hml / "intel/HMLGraficaIntel/Info.plist",
                  hml / "intel/ioaudiohda-realtek-coef.patch"):
            f.write_bytes(f.read_bytes() + b"\n")
            guide, script = self.marks()
            self.assertEqual(guide, script, f.name)
            self.assertNotIn(guide, seen, f.name)
            seen.add(guide)
        (hml / "intel/metal-pezzi.sh").write_text("altro")
        self.assertIn(self.marks()[0], seen, "Metal's pieces are not in the loader")

    def test_friend_loader_comes_from_the_stick_without_internet(self):
        """On the complete stick the friend's loader (Realtek, sound) is taken as it is: no AGREE, no script."""
        d = self.tmp / "w/m27/corredo"
        d.mkdir()
        (d / "target_uuid").write_text("UUID\n")
        shutil.copytree(LIB / "anathema/patches", self.tmp / "hml/patches")
        (self.tmp / "hml/intel/chiavetta-intel.sh").write_bytes(b"set -e\necho mai; exit 9\n")   # the one run_phase writes
        self.assertEqual(self.marks()[0], self.marks()[1])
        (d / "anathema").write_text(self.marks()[0])
        name = "skl_59120000_CD_intera_retere_audio-ioaudiohda.img.zst"
        (self.tmp / "pronto").write_text("caricatore del corredo")
        subprocess.run(["zstd", "-q", str(self.tmp / "pronto"), "-o", str(d / name)], check=True)
        out = self.run_phase("echo mai; exit 9\n", licenses="", HML_HDMI="CD", HML_MEMORIA="", HML_RETE="re",
                             audio="ioaudiohda")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn(f"caricatore già pronto: {name}", (self.tmp / "w/logs/intel-driver.log").read_text())
        self.assertEqual((self.tmp / "w/m27/stick/stick.img").read_text(), "caricatore del corredo")
        self.assertEqual((self.tmp / "w/m27/intel.txt").read_text().split(),
                         ["modello=skl", "piattaforma=59120000", "hdmi=CD", "rete=re", "memoria=", "metal=0",
                          "audio=ioaudiohda", "opengl=0", "portatile=0", "senza_intel=0", "attesa=sconosciuta",
                          "patch=" + ",".join(p.name for p in sorted((LIB / "anathema/patches" / hana.ANATHEMA_REV[:7]).glob("*.patch")))])
        other = self.run_phase("echo mai; exit 9\n", licenses="", HML_HDMI="CD", HML_MEMORIA="", HML_RETE="re")
        self.assertEqual(other.returncode, 3, "Realtek without sound is not on the stick: it needs the licenses")
        (d / "anathema").write_text(hana.ANATHEMA_REV)
        old = self.run_phase("echo mai; exit 9\n", licenses="", HML_HDMI="CD", HML_MEMORIA="", HML_RETE="re",
                             audio="ioaudiohda")
        self.assertEqual(old.returncode, 3, "made before our fixes: not used, it needs the licenses")

    def test_complete_stick_has_the_extra_loaders(self):
        """corredo with HML_CORREDO_PIU: the usual 26 loaders (24 plus Wi-Fi for the two laptop ones; F30: two for the
        desktop UHD 630) and the friend's ones, each with its own name."""
        body = 'echo "$HML_MODELLO $HML_HDMI $HML_RETE ${HML_AUDIO:-}" >>w/fatti; cp w/m27/stick/stick.img w/m27/stick/stick.img.originale 2>/dev/null || true\n'
        (self.tmp / "hml/attesa_grafica.py").write_text("print('corretta')\n")
        stand_in = self.tmp / "bin/mcopy"       # the images here are text: the same loader in all of them
        stand_in.parent.mkdir()
        stand_in.write_bytes(b"#!/bin/sh\necho caricatore\n")
        stand_in.chmod(0o755)
        out = self.run_phase(body, phase="corredo", metal="mkdir -p \"$W/metal\"\n",
                             PATH=str(stand_in.parent) + os.pathsep + os.environ["PATH"],
                             HML_CORREDO_PIU="skl|59120000|CD||re|ioaudiohda skl|59120000|CD||re| skl|59120000|CD||0|")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        names = sorted(p.name for p in (self.tmp / "w/m27/corredo").glob("*.zst"))
        self.assertEqual(len(names), 28, names)
        self.assertIn("cfl_3e9b0007_no_intera_rete1.img.zst", names)
        self.assertIn("skl_59160000_no_19,9_retewifi.img.zst", names)
        self.assertIn("skl_59120000_CD_intera_retere_audio-ioaudiohda.img.zst", names)
        self.assertIn("skl_59120000_CD_intera_retere.img.zst", names)
        done = (self.tmp / "w/fatti").read_text().splitlines()
        self.assertIn("skl CD re ioaudiohda", done)
        self.assertEqual(done.count("skl CD 0 "), 1, "a loader already there is not redone")

    def test_a_loader_that_fails_does_not_hide_the_others(self):
        """52465445570 stopped at the 29th loader without a reason: now the rest is made, and the list says what is missing."""
        body = ('[ "$HML_RETE" != anawifi ] || { seq 1 90; echo "FileNotFoundError: firmware.json"; exit 1; }\n'
                'cp w/m27/stick/stick.img w/m27/stick/stick.img.originale 2>/dev/null || true\n')
        (self.tmp / "hml/attesa_grafica.py").write_text("print('corretta')\n")
        stand_in = self.tmp / "bin/mcopy"
        stand_in.parent.mkdir()
        stand_in.write_bytes(b"#!/bin/sh\necho caricatore\n")
        stand_in.chmod(0o755)
        (self.tmp / "bin/sleep").write_bytes(b"#!/bin/sh\n")
        (self.tmp / "bin/sleep").chmod(0o755)
        out = self.run_phase(body, phase="corredo", metal="exit 1\n", PATH=str(stand_in.parent) + os.pathsep + os.environ["PATH"],
                             HML_CORREDO_PIU="cfl||no||anawifi|ioaudiohda skl|59120000|CD||re|")
        self.assertEqual(out.returncode, 5, out.stdout + out.stderr)
        kit = self.tmp / "w/m27/corredo"
        self.assertEqual((kit / "mancanti").read_text().splitlines(),
                         ["corredo-cfl_base_no_intera_reteanawifi_audio-ioaudiohda.img.zst cfl||no||anawifi|ioaudiohda", "metal-pezzi -"])
        names = sorted(p.name for p in kit.glob("*.zst"))
        self.assertEqual(len(names), 27, names)          # 25 più le due varianti da fisso cfl_3e9b0007 (F30)
        self.assertIn("skl_59120000_CD_intera_retere.img.zst", names, "the one after the failed one")
        self.assertIn("corredo-mancante: metal-pezzi -", out.stdout)
        self.assertIn("\n12\n", out.stdout, "80 lines of the log, not 15")
        self.assertIn("FileNotFoundError", out.stdout)
        self.assertNotIn("fatto: corredo", out.stdout)

    def test_a_fix_of_the_loader_reaches_every_loader(self):
        """With a patch to anathema-xboot the loader is built once, then copied; without one the copy's is used."""
        patches = self.tmp / "hml/patches" / hana.ANATHEMA_REV[:7]
        patches.mkdir(parents=True)
        (patches / "03-x.patch").write_text("+++ b/tools/x.sh\n")
        text = (self.tmp / "hml/costruisci-in-alpine.sh").read_text(encoding="utf-8")
        body = text[text.index("patch_nomi() {"):text.index("corredo_segno() {")]
        prog = ("set -euo pipefail\nexport MSYS_NO_PATHCONV=1\nW=w T=w/strumenti ANATHEMA_REV=" + hana.ANATHEMA_REV +
                "\ntenta() { \"$@\"; }\nbash() { mkdir -p w/strumenti/bin; echo $1 $2 >>w/compilati; printf nuovo >w/strumenti/bin/BOOTX64.EFI; }\n"
                # mtools and zstd on text files: an «image» is its loader
                "mcopy() { local a=(\"$@\"); if [ \"${!#}\" = - ]; then cat \"$3\"; else cat \"$4\" >\"$3\"; fi; }\nzstd() { cat \"$2\"; }\n" + body)

        def fai(cmd):
            (self.tmp / "hml/prog.sh").write_bytes((prog + cmd + "\n").encode())
            r = subprocess.run(["bash", "hml/prog.sh"], cwd=self.tmp, capture_output=True, text=True, encoding="utf-8")
            return r.returncode, r.stdout + r.stderr
        stick, kit = self.tmp / "w/m27/stick", self.tmp / "w/m27/corredo"
        self.assertEqual(fai("caricatore_stato"), (0, "base\n"))
        self.assertEqual(fai("caricatore_aggiorna"), (0, ""), "nothing to build")
        (patches / "07-x.patch").write_text("+++ b/crates/anathema-xboot/src/main.rs\n")
        self.assertEqual(fai("caricatore_stato"), (0, "copia\n"))
        self.assertEqual(fai("caricatori_uguali")[0], 1, "the copy's loader lacks the fix")
        (stick / "stick.img.originale").write_text("prima")
        rc, out = fai("caricatore_aggiorna; caricatore_stato; caricatore_aggiorna")
        self.assertEqual((rc, out.splitlines()[-1]), (0, "corretto"), out)
        self.assertEqual(fai("patch_scritte"), (0, "patch_caricatore=07-x.patch\n"), "the copy does not say its other patches")
        (self.tmp / "w/m27/patch").write_text("03-x.patch\n")
        self.assertEqual(fai("patch_scritte")[1], "patch=03-x.patch\npatch_caricatore=07-x.patch\n")
        (self.tmp / "w/m27/intel.txt").write_text("patch=03-x.patch,07-x.patch\n")
        self.assertEqual(fai("patch_scritte")[1], "patch_caricatore=07-x.patch\n", "intel.txt already has them")
        self.assertEqual(fai("patch_nomi"), (0, "03-x.patch,07-x.patch\n"))
        self.assertEqual((self.tmp / "w/compilati").read_text().split(), ["hml/prog.sh", "caricatore"], "built once")
        self.assertEqual({p.name: p.read_text() for p in stick.iterdir()}, {"stick.img": "nuovo", "stick.img.originale": "nuovo"})
        kit.mkdir()
        (kit / "a.img.zst").write_text("nuovo")
        self.assertEqual(fai("caricatori_uguali")[0], 0)
        (kit / "b.img.zst").write_text("prima")
        rc, out = fai("caricatori_uguali")
        self.assertEqual(rc, 1)
        self.assertIn("b.img.zst: caricatore", out)
        (patches / "07-x.patch").write_text("+++ b/crates/anathema-xboot/src/usbmap.rs\n")
        self.assertEqual(fai("caricatore_stato"), (0, "copia\n"), "another fix: to be built again")
        phase = text[text.index('if [ "$FASE" = corredo ]'):text.index('if [ "$FASE" = intel ]')]
        self.assertLess(phase.index("caricatore_aggiorna || exit 9"), phase.index("corredo_fai"))
        self.assertLess(phase.index('mv -f "$M/stick/stick.img.originale"'), phase.index("caricatori_uguali || manca"))

    def test_the_tools_are_there_before_the_loader_is_touched(self):
        """52450831860: in a clean Alpine mtools came only with chiavetta-intel.sh, after the first use of mcopy."""
        text = (self.tmp / "hml/costruisci-in-alpine.sh").read_text(encoding="utf-8")
        packages = {"mcopy": "mtools", "mdir": "mtools", "mtype": "mtools", "attesa_grafica.py": "mtools", "zstd": "zstd",
                    "python3": "python3", "sgdisk": "sgdisk", "qemu-img": "qemu-img", "openssl": "openssl", "curl": "curl",
                    "git": "git", "file": "file", "tar": "tar", "gawk": "gawk"}
        users = ("caricatore_metti", "caricatore_impronta", "caricatori_uguali", "attesa_base")

        def program(code):      # without comments, quoted messages and paths
            return re.sub(r'echo "[^"]*"|(?m:(?:^|[ \t;])#.*$)', " ", code)

        def used(code):
            return {p for c, p in packages.items() if re.search(rf"(?<![\w./$-]){re.escape(c)}(?![\w-])|/{re.escape(c)}\b", program(code))}
        need = set()
        for name in users:
            need |= used(re.search(rf"^{name}\(\) \{{(?:[^\n]*\}}[ \t]*(?:#[^\n]*)?$|.*?^\}})", text, re.S | re.M).group(0))
        self.assertEqual(need, {"mtools", "zstd", "python3"})
        tools = re.search(r"^attrezzi_copia\(\) \{.*?^\}", text, re.S | re.M).group(0)
        self.assertLessEqual(need, set(re.search(r"apk add --no-cache (.*?);", tools).group(1).split()))
        self.assertIn("for t in mcopy zstd python3;", tools)
        called = re.compile(r"\b(?:" + "|".join(users + ("caricatore_aggiorna",)) + r")\b")
        found = []
        for phase, first in (("corredo", "attrezzi_copia || exit 9"), ("intel", "attrezzi_copia || log"),
                             ("scrivi", "for t in qemu-img sgdisk mcopy python3 blockdev"), ("importa", None)):
            body = text[text.index(f'if [ "$FASE" = {phase} ]; then'):]
            body = program(body[:body.index("\n\texit 0\nfi\n")])
            if called.search(body):
                found.append(phase)
                # con_driver is defined before and runs after
                where = body.index("passo intel-driver con_driver") if phase == "intel" else called.search(body).start()
                self.assertLess(body.index(first), where, phase)
        self.assertEqual(found, ["corredo", "intel", "scrivi"])
        self.assertIn("apk add --no-cache qemu-img sgdisk mtools python3", text)

    def test_success(self):
        out = self.run_phase('echo "=== [10:00:00] KDK di prova"; echo "dettaglio $HML_MODELLO"; '
                             'test -f "$HML_RICERCA/chiavetta-intel.sh"\n')
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("\n  KDK di prova\n", out.stdout, "titles reach the main log, but not as steps of ours")
        self.assertIn("fatto: driver Intel", out.stdout)
        self.assertRegex((self.tmp / "w/logs/riepilogo.txt").read_text(), r"intel-driver +OK")
        self.assertIn("dettaglio skl", (self.tmp / "w/logs/intel-driver.log").read_text())
        self.assertEqual((self.tmp / "w/m27/intel.txt").read_text().split(),
                         ["modello=skl", "piattaforma=59120000", "hdmi=D", "rete=1", "memoria=19,9", "metal=0",
                          "audio=", "opengl=0", "portatile=0", "senza_intel=0", "attesa=sconosciuta", "patch="])
        self.assertNotIn("intel-opengl", (self.tmp / "w/logs/riepilogo.txt").read_text())

    def test_audio_one_driver_only(self):
        both = self.run_phase("echo driver\n", audio="ioaudiohda,anathemahda")
        self.assertEqual(both.returncode, 3, both.stdout + both.stderr)
        self.assertIn("uno solo", both.stdout)
        one = self.run_phase('echo "audio $HML_AUDIO"\n', audio="1")
        self.assertEqual(one.returncode, 0, one.stdout + one.stderr)
        self.assertIn("audio=anathemahda", (self.tmp / "w/m27/intel.txt").read_text())

    PIECES = ('echo "== cache-dylib"; echo volta >>w/volte; mkdir -p "$W/metal/tahoe" "$W/metal/anathema" "$W/metal/radice"; '
              'echo x >"$W/metal/anathema-media"; test -f "$HML_RICERCA/chiavetta-intel.sh"\n')

    def test_metal_pieces_are_prepared_once(self):
        first, second = (self.run_phase("echo driver\n", metal=self.PIECES) for _ in range(2))
        self.assertEqual((first.returncode, second.returncode), (0, 0), first.stdout + first.stderr + second.stdout)
        self.assertIn("\n  cache-dylib\n", first.stdout, "titles reach the main log")
        self.assertEqual((self.tmp / "w/volte").read_text().split(), ["volta"], "the second time they are ready")
        self.assertIn("metal=1", (self.tmp / "w/m27/intel.txt").read_text().split())
        self.assertFalse((self.tmp / "w/metal/tahoe").exists(), "Apple's leftovers are gone")
        self.assertTrue((self.tmp / "w/metal/radice").exists())

    def test_metal_failure_keeps_the_display_drivers(self):
        out = self.run_phase("echo driver\n", metal="echo provo; false; echo mai\n")
        self.assertEqual(out.returncode, 6, out.stdout + out.stderr)
        self.assertNotIn("fatto: driver Intel", out.stdout)
        self.assertRegex((self.tmp / "w/logs/riepilogo.txt").read_text(), r"metal-pezzi +ERRORE 1")
        self.assertIn("metal=0", (self.tmp / "w/m27/intel.txt").read_text().split())
        self.assertFalse((self.tmp / "w/metal/.pronto").exists())

    def metal_disk(self, check: int, install: int = 0) -> tuple[int, list[str]]:
        """metal_disco() with stand-ins for the two tools that write the disk."""
        (self.tmp / "w/metal").mkdir(parents=True, exist_ok=True)
        for name in ("anathema-media", ".pronto"):
            (self.tmp / "w/metal" / name).write_text("#!/bin/sh\n")
            os.chmod(self.tmp / "w/metal" / name, 0o755)
        log = "import sys; open('w/chiamate', 'a').write(sys.argv[0].rsplit('/', 1)[-1] + ' ' + ' '.join(sys.argv[1:]) + '\\n')\n"
        (self.tmp / "hml/intel/metal-iop.py").write_text(log + f"sys.exit({check} if '--verifica' in sys.argv else 0)\n")
        (self.tmp / "hml/intel/metal-installa.py").write_text(log + f"sys.exit({install})\n")
        (self.tmp / "w/chiamate").write_text("")
        prog = ('set -euo pipefail; W=w; eval "$(sed -n \'/^nel_volume() {/,/^}/p;/^metal_disco() {/,/^}/p;/^adattatore_inserisci() {/,/^}/p\' hml/costruisci-in-alpine.sh)"; rc=0; '
                'metal_disco /dev/finto hml/intel || rc=$?; exit $rc')
        out = subprocess.run(["bash", "-c", prog], cwd=self.tmp, capture_output=True, text=True, encoding="utf-8")
        return out.returncode, (self.tmp / "w/chiamate").read_text().splitlines()

    def test_metal_on_the_disk(self):
        rc, calls = self.metal_disk(3)
        self.assertEqual((rc, [c.split()[0] for c in calls]), (0, ["metal-iop.py", "metal-installa.py", "metal-iop.py"]))
        self.assertTrue(all("--img /dev/finto" in c for c in calls))
        for option in ("--togli-fix39", "--togli-fix65", "--tieni-ca OCCLUSION_CULLING", "--coredisplay useIOP=YES"):
            self.assertIn(option, calls[1])
        rc, calls = self.metal_disk(1)
        self.assertEqual((rc, len(calls)), (1, 1), "an unexpected cache: nothing is written")
        rc, calls = self.metal_disk(3, install=1)
        self.assertEqual((rc, len(calls)), (1, 2), "without the driver, Anathema's own fix stays")

    def test_opengl(self):
        (self.tmp / "w/m27/gl/vecchio").mkdir(parents=True)
        out = self.run_phase("echo driver\n", gl='echo "=== [10:00:00] Tahoe"; test "$1" = prepara; '
                             'test -f "$HML_RICERCA/opengl-intel.sh"; '
                             'echo "fatto $1"\n')
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("\n  Tahoe\n", out.stdout)
        summary = (self.tmp / "w/logs/riepilogo.txt").read_text()
        self.assertRegex(summary, r"intel-driver +OK")
        self.assertRegex(summary, r"intel-opengl +OK")
        self.assertIn("fatto prepara", (self.tmp / "w/logs/intel-opengl.log").read_text())
        self.assertIn("opengl=1", (self.tmp / "w/m27/intel.txt").read_text().split())
        self.assertFalse((self.tmp / "w/m27/gl/vecchio").exists(), "an older OpenGL is never kept")

    def test_opengl_failure_keeps_the_drivers(self):
        out = self.run_phase("echo driver\n", gl="echo provo; false\n")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("OpenGL accelerato Intel non preparato", out.stdout)
        self.assertRegex((self.tmp / "w/logs/riepilogo.txt").read_text(), r"intel-opengl +ERRORE 1")
        self.assertIn("opengl=0", (self.tmp / "w/m27/intel.txt").read_text().split())
        self.assertIn("fatto: driver Intel", out.stdout)

    def test_opengl_after_failed_drivers(self):
        out = self.run_phase("false\n", gl="echo mai\n")
        self.assertEqual(out.returncode, 5)
        self.assertNotIn("intel-opengl", (self.tmp / "w/logs/riepilogo.txt").read_text())

    def test_metal_adapter_follows_the_copy(self):
        """With the trust list (copy made with Anathema d7a1104) the adapter comes with the Metal driver, not with
        DYLD_INSERT_LIBRARIES; without it, as before. The way the pieces were made is kept in metal/.adattatore."""
        metal = 'echo "nel driver: $HML_ADATTATORE_NEL_DRIVER" >>w/modo; mkdir -p "$W/metal"\n'
        out = self.run_phase("echo driver\n", metal=metal)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual((self.tmp / "w/metal/.adattatore").read_text(), "inserito")
        (self.tmp / "w/m27/trustcache.bin").write_bytes(b"ANTC")
        out = self.run_phase("echo driver\n", metal=metal)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual((self.tmp / "w/modo").read_text().split("\n")[:2], ["nel driver: 0", "nel driver: 1"],
                         "pieces made the other way are made again")
        self.assertEqual((self.tmp / "w/metal/.adattatore").read_text(), "driver")
        self.run_phase("echo driver\n", metal=metal)
        self.assertEqual(len((self.tmp / "w/modo").read_text().split("\n")), 3, "the third time they are ready")
        out = self.run_phase("echo driver\n", metal=metal, HML_ADATTATORE_NEL_DRIVER="0")
        self.assertEqual((self.tmp / "w/metal/.adattatore").read_text(), "inserito", "the switch wins")

    def test_metal_on_the_disk_with_the_adapter_in_the_driver(self):
        rc, calls = self.metal_disk(3)
        self.assertIn("--inserisci /usr/lib/HMLMetalAdattatore.dylib", calls[1], "pieces of before: inserted")
        (self.tmp / "w/metal/.adattatore").write_text("driver")
        rc, calls = self.metal_disk(3)
        self.assertEqual(rc, 0)
        self.assertNotIn("--inserisci", calls[1])
        self.assertIn("--ambiente HML_METAL_REGISTRO=/private/var/tmp/HMLMetal.log", calls[1])

    def test_failure_leaves_the_loader(self):
        out = self.run_phase("echo provo; false; echo mai\n")
        self.assertEqual(out.returncode, 5, out.stdout + out.stderr)
        self.assertRegex((self.tmp / "w/logs/riepilogo.txt").read_text(), r"intel-driver +ERRORE 1")
        self.assertFalse((self.tmp / "w/m27/intel.txt").exists())
        self.assertEqual((self.tmp / "w/m27/stick/stick.img").read_text(), "prima")

    def test_licenses(self):
        self.assertEqual(self.run_phase("echo mai\n", licenses="").returncode, 3)
        self.assertFalse((self.tmp / "w/logs/intel-driver.log").exists())

    def test_the_iso_carries_the_research_sources(self):
        repo = Path(__file__).resolve().parent.parent
        script = repo / "tools/ricerca-igpu/chiavetta-intel.sh"
        subprocess.run(["bash", "-n", script.as_posix()], check=True)
        text = script.read_text(encoding="utf-8")
        self.assertIn('cp -R "$RICERCA/HMLGraficaIntel"', text)
        self.assertLess(text.index("stick/nuova.tmp"), text.index("mv /work/m27/stick/nuova.tmp"))
        phase3 = (repo / "scripts/03-configure-autostart.sh").read_text(encoding="utf-8")
        for name in ("chiavetta-intel.sh", "HMLGraficaIntel", "HMLMetalAdattatore", "opengl-intel.sh"):
            self.assertTrue((repo / "tools/ricerca-igpu" / name).exists())
            self.assertIn(f"$SRC/tools/ricerca-igpu/{name}", phase3)
        for name in ("metal-pezzi.sh", "metal-installa.py", "metal-iop.py", "metal-plugin-generico.sh",
                     "anathema-media-x86.patch"):
            self.assertTrue((repo / "tools/ricerca-igpu" / name).is_file())
            self.assertIn(name, phase3)
        subprocess.run(["bash", "-n", (repo / "tools/ricerca-igpu/metal-pezzi.sh").as_posix()], check=True)
        # what metal-pezzi.sh takes from $RIC (in the live /hml/intel) is copied into the ISO too
        pezzi = (repo / "tools/ricerca-igpu/metal-pezzi.sh").read_text(encoding="utf-8")
        for name in set(re.findall(r"\$RIC/(\w[\w.-]*)", pezzi)):
            self.assertTrue(any((repo / d / name).exists() for d in ("tools/ricerca-igpu", "tools/attrezzo-volume")), name)
            self.assertIn(name, phase3)

    def test_opengl_script(self):
        repo = Path(__file__).resolve().parent.parent
        script = repo / "tools/ricerca-igpu/opengl-intel.sh"
        subprocess.run(["bash", "-n", script.as_posix()], check=True)
        text = script.read_text(encoding="utf-8")
        # stessi pezzi fissati della ricerca (gl-pezzi.sh, metal-pezzi.sh): hao a un commit e con le impronte
        self.assertIn("HAO_REV=63b057bdd84307c0dba9582d0945977cafe4d1f2", text)
        self.assertIn("sha256sum -c", text)
        self.assertIn('[ "$sha" = "$SHA_TAGLIO" ]', text)
        self.assertIn('rm -rf "$E/$DRV.bundle/Contents/_CodeSignature"', text)
        self.assertNotIn("AppleIntelGraphicsShared", text.split("set -euo pipefail", 1)[1])
        self.assertLess(text.index('mv "$N" "$OUT"'), text.index("fatto: OpenGL accelerato Intel pronto"),
                        "the result appears whole")
        env = dict(os.environ, HML_M27=str(self.tmp / "m27"))
        out = subprocess.run(["bash", script.as_posix(), "prepara"], env=env, capture_output=True, text=True)
        self.assertNotEqual(out.returncode, 0, "no AGREE, no ANATHEMA_REV")
        self.assertFalse((self.tmp / "m27/gl").exists())


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class OpenGLInstall(unittest.TestCase):
    """«opengl-intel.sh installa DISCO», with a stand-in for anathema-media apfs-edit."""

    FAKE = r"""#!/bin/bash
# finto anathema-media: un disco con il volume M27 nella partizione 2; registra le parole delle modifiche
[ "$1" = apfs-edit ] || exit 9
shift; img=$1; shift
echo "$img $*" >> "$LOG"
if [ $# = 0 ]; then
    case $img in *@p2) printf 'container: transaction 1
  cleanly unmounted
  volume "M27" role none %s
'                            "${STATO:-editable}" ;;
                 *) echo "error: no APFS container superblock (NXSB) at the start"; exit 1 ;; esac
    exit 0
fi
[ "$1 $2" = "--volume M27" ] || exit 8
shift 2
if [ "$1" = stat ]; then
    case $2 in /System|/System/Library|/System/Library/Extensions) echo "$2: inode 2 uid 0 gid 0"; exit 0 ;; esac
    grep -qxF "put $2" "$LOG.fatti" 2>/dev/null && { echo "$2: inode 9 mode 100755 uid 0 gid 0"; exit 0; }
    echo "error: $2: not found"; exit 1
fi
while [ $# -gt 0 ]; do
    case $1 in put|mkdir) echo "$1 $2" >> "$LOG.fatti"; shift 2 ;; *) shift ;; esac
done
echo "written: transaction 1 -> 2"
"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-gl-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.script = Path(__file__).resolve().parent.parent / "tools/ricerca-igpu/opengl-intel.sh"
        gl = self.tmp / "m27/gl"
        b = gl / "radice/System/Library/Extensions/AppleIntelKBLGraphicsGLDriver.bundle/Contents"
        (b / "MacOS").mkdir(parents=True)
        (b / "Info.plist").write_text("<plist/>")
        for name in ("AppleIntelKBLGraphicsGLDriver", "libigdmd.dylib"):
            (b / "MacOS" / name).write_text("x")
            (b / "MacOS" / name).chmod(0o755)
        (gl / "anathema-media").write_text(self.FAKE)
        (gl / "anathema-media").chmod(0o755)
        self.log = self.tmp / "apfs.log"

    def install(self, **extra) -> subprocess.CompletedProcess:
        env = dict(os.environ, HML_M27=str(self.tmp / "m27"), LOG=str(self.log), **extra)
        return subprocess.run(["bash", self.script.as_posix(), "installa", "/dev/sdz"], env=env, capture_output=True,
                              text=True)

    def test_one_transaction_as_root(self):
        out = self.install()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("volume M27 in /dev/sdz@p2", out.stdout)
        edits = [line for line in self.log.read_text().splitlines() if " put " in line or " mkdir " in line]
        self.assertEqual(len(edits), 1, "all in one apfs-edit call")
        words = edits[0].split()
        self.assertEqual(words[:3], ["/dev/sdz@p2", "--volume", "M27"])
        self.assertEqual(words.count("mkdir"), 3, "the bundle's folders, not the system's")
        self.assertEqual(words.count("put"), 3)
        self.assertEqual(words.count("--owner"), 6)
        self.assertEqual({words[i + 1] for i, w in enumerate(words) if w == "--owner"}, {"0:0"})
        drv = ("/System/Library/Extensions/AppleIntelKBLGraphicsGLDriver.bundle/Contents/MacOS/"
               "AppleIntelKBLGraphicsGLDriver")
        i = words.index(drv)
        self.assertEqual(words[i - 1:i + 1] + words[i + 3:i + 7], ["put", drv, "--mode", "755", "--owner", "0:0"])
        self.assertIn("fatto: OpenGL accelerato Intel nel disco", out.stdout)

    def test_refuses_a_volume_it_cannot_edit(self):
        out = self.install(STATO="not editable: sealed")
        self.assertEqual(out.returncode, 4, out.stdout + out.stderr)
        self.assertFalse(Path(str(self.log) + ".fatti").exists())

    def test_nothing_prepared(self):
        shutil.rmtree(self.tmp / "m27/gl/radice")
        self.assertEqual(self.install().returncode, 2)


@unittest.skipUnless(all(shutil.which(t) for t in ("openssl", "zstd")) and
                     "GNU" in subprocess.run(["tar", "--version"], capture_output=True, text=True).stdout,
                     "needs openssl, zstd and GNU tar")
class ImportScript(unittest.TestCase):
    """The script opens copies encrypted exactly as the GitHub workflow encrypts them."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-imp-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.key = "password-di-prova-123"
        workflow = (Path(__file__).resolve().parent.parent / ".github/workflows/anathema-prova.yml").read_text()
        self.assertIn("openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass env:CHIAVE", workflow)

    def encrypt(self, folder: Path, members: list[str], out: Path) -> None:
        sh = (f'tar -C "{folder}" -cf - {" ".join(members)} | zstd -q -3 | '
              'openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass env:CHIAVE -out "$OUT"')
        subprocess.run(["bash", "-o", "pipefail", "-c", sh], check=True, env=dict(os.environ, CHIAVE=self.key,
                                                                                    OUT=str(out)))

    def run_import(self, kind: str, path, key: str, extra: dict | None = None) -> subprocess.CompletedProcess:
        env = {"PATH": os.environ["PATH"], "ANATHEMA_W": str(self.tmp / "w"), "ANATHEMA_REV": hana.ANATHEMA_REV,
               "HML_CHIAVE": key, **(extra or {})}
        return subprocess.run(["bash", str(LIB / "anathema/costruisci-in-alpine.sh"), "importa", kind, str(path)],
                              env=env, capture_output=True, text=True)

    def test_final_result_from_the_github_zip(self):
        src = self.tmp / "m27"
        for rel, data in (("deb/pipe273.target.qcow2", os.urandom(200000)), ("stick/stick.img", b"stick"),
                          ("target_uuid", b"UUID-1\n"), ("credentials/user", b"anathema\n"),
                          ("credentials/password", b"Xy7\n")):
            (src / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / rel).write_bytes(data)
        aes = self.tmp / f"anathema-risultato-{hana.ANATHEMA_REV[:7]}.tar.zst.aes"
        self.encrypt(src, ["deb/pipe273.target.qcow2", "stick/stick.img", "target_uuid", "credentials/user",
                           "credentials/password"], aes)
        zipped = self.tmp / "PERSONALE-cifrato-anathema-risultato-finale.zip"
        with zipfile.ZipFile(zipped, "w", zipfile.ZIP_STORED) as z:
            z.write(aes, aes.name)
            z.writestr(aes.name + ".sha256", "x")
        bad = self.run_import("risultato", zipped, "sbagliata")
        self.assertEqual(bad.returncode, 3, bad.stdout + bad.stderr)
        self.assertFalse((self.tmp / "w/m27/deb/pipe273.target.qcow2").exists(), "nothing half-done stays")
        good = self.run_import("risultato", zipped, self.key)
        self.assertEqual(good.returncode, 0, good.stdout + good.stderr)
        out = self.tmp / "w/m27"
        self.assertEqual((out / "deb/pipe273.target.qcow2").read_bytes(), (src / "deb/pipe273.target.qcow2").read_bytes())
        self.assertEqual((out / "credentials/password").read_text(), "Xy7\n")
        self.assertEqual((out / "copia-rev").read_text(), hana.ANATHEMA_REV[:7] + "\n", "which Anathema the copy is of")
        self.assertEqual((out / "credentials/password").stat().st_mode & 0o777, 0o600)

    def test_downloaded_from_an_address(self):
        import functools
        import http.server
        import threading
        web = self.tmp / "web"
        web.mkdir()
        src = self.tmp / "m27"
        (src / "deb").mkdir(parents=True)
        (src / "stick").mkdir()
        (src / "deb/pipe273.target.qcow2").write_bytes(os.urandom(100000))
        (src / "stick/stick.img").write_bytes(b"stick")
        (src / "copia-rev").write_text(hana.ANATHEMA_REV + "\n")     # anathema-prova writes it in the copy
        self.encrypt(src, ["deb/pipe273.target.qcow2", "stick/stick.img", "copia-rev"], web / "copia.aes")
        (web / "pagina").write_text("<!DOCTYPE html><html>Accedi</html>")
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(web))
        handler.log_message = lambda *a: None
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}"
        page = self.run_import("risultato", base + "/pagina", self.key)
        self.assertEqual(page.returncode, 4)
        self.assertIn("pagina web", page.stdout)
        wrong = self.run_import("risultato", base + "/copia.aes", "sbagliata")
        self.assertEqual(wrong.returncode, 3)
        self.assertTrue((self.tmp / "w/scaricata/copia.aes.completo").exists(), "kept for the next try")
        good = self.run_import("risultato", base + "/copia.aes", self.key)
        self.assertEqual(good.returncode, 0, good.stdout + good.stderr)
        self.assertIn("già scaricata", good.stdout, "not downloaded twice")
        self.assertEqual((self.tmp / "w/m27/stick/stick.img").read_bytes(), b"stick")
        self.assertFalse((self.tmp / "w/scaricata/copia.aes").exists(), "the download is deleted once opened")
        self.assertEqual((self.tmp / "w/m27/copia-rev").read_text(), hana.ANATHEMA_REV + "\n")
        # an older copy, known from its name, and one nobody knows: refused, and the copy already there stays
        (src / "stick/stick.img").write_bytes(b"vecchia")
        for name, said in (("anathema-risultato-d7a1104.tar.zst.aes", "un'altra versione di Anathema: d7a1104"),
                           ("senza-nome.aes", "Non si sa con quale versione")):
            self.encrypt(src, ["deb/pipe273.target.qcow2", "stick/stick.img"], web / name)
            old = self.run_import("risultato", f"{base}/{name}", self.key)
            self.assertEqual(old.returncode, 8, old.stdout + old.stderr)
            self.assertIn(said, old.stdout)
            self.assertEqual((self.tmp / "w/m27/stick/stick.img").read_bytes(), b"stick")
            self.assertEqual((self.tmp / "w/m27/copia-rev").read_text(), hana.ANATHEMA_REV + "\n")
            self.assertEqual(list((self.tmp / "w/scaricata").iterdir()), [], "downloaded again the next time")

    def test_google_drive_link(self):
        import http.server
        import threading
        src = self.tmp / "m27"
        (src / "deb").mkdir(parents=True)
        (src / "stick").mkdir()
        (src / "deb/pipe273.target.qcow2").write_bytes(os.urandom(50000))
        (src / "stick/stick.img").write_bytes(b"stick")
        aes = self.tmp / "copia.aes"
        self.encrypt(src, ["deb/pipe273.target.qcow2", "stick/stick.img"], aes)
        data = aes.read_bytes()
        seen = []

        class FakeDrive(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def send(self, ctype, body):
                self.send_response(200)
                if ctype == "application/octet-stream":     # the name is only here, as on Google Drive
                    self.send_header("Content-Disposition", 'attachment; filename="anathema-risultato-'
                                     f'{hana.ANATHEMA_REV[:7]}.tar.zst.aes"')
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_HEAD(self):
                self.do_GET()

            def do_GET(self):
                seen.append(self.path)
                port = self.server.server_port
                if self.path == "/corto":
                    self.send_response(301)
                    self.send_header("Location", "https://drive.google.com/file/d/ABCDEFGHIJKL1234/view?usp=sharing")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                elif self.path.startswith("/download") and "id=PRIVATO" in self.path:
                    self.send("text/html; charset=utf-8", b"<html>Accedi</html>")
                elif self.path.startswith("/download"):   # the virus-scan warning page, as Google sends it
                    page = (f'<!DOCTYPE html><html><form id="download-form" action="http://127.0.0.1:{port}/vero" '
                            'method="get"><input type="submit" value="Scarica comunque">'
                            '<input type="hidden" name="id" value="ABCDEFGHIJKL1234">'
                            '<input type="hidden" name="export" value="download">'
                            '<input type="hidden" name="confirm" value="t">'
                            '<input type="hidden" name="uuid" value="u-1&amp;2"></form></html>')
                    self.send("text/html; charset=utf-8", page.encode())
                elif self.path.startswith("/vero?") and "uuid=u-1%262" in self.path:
                    self.send("application/octet-stream", data)
                else:
                    self.send_error(404)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeDrive)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}/download"
        os.environ["HML_DRIVE_BASE"] = base
        self.addCleanup(os.environ.pop, "HML_DRIVE_BASE", None)
        res = self.run_import("risultato", "https://drive.google.com/file/d/ABCDEFGHIJKL1234/view?usp=sharing",
                              self.key, extra={"HML_DRIVE_BASE": base})
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual((self.tmp / "w/m27/stick/stick.img").read_bytes(), b"stick")
        self.assertTrue(any(p.startswith("/vero?") for p in seen), "went past the warning page")
        self.assertEqual((self.tmp / "w/m27/copia-rev").read_text(), hana.ANATHEMA_REV[:7] + "\n", "from the site's name")
        # a shortened link (tinyurl and the like) that redirects to the Drive share link
        shutil.rmtree(self.tmp / "w", ignore_errors=True)
        short = self.run_import("risultato", f"http://127.0.0.1:{server.server_port}/corto", self.key,
                                extra={"HML_DRIVE_BASE": base})
        self.assertEqual(short.returncode, 0, short.stdout + short.stderr)
        self.assertIn("drive.google.com/file/d/ABCDEFGHIJKL1234", short.stdout)
        self.assertEqual((self.tmp / "w/m27/stick/stick.img").read_bytes(), b"stick")
        private = self.run_import("risultato", "https://drive.google.com/open?id=PRIVATO12345", self.key,
                                  extra={"HML_DRIVE_BASE": base})
        self.assertNotEqual(private.returncode, 0)
        self.assertIn("Chiunque abbia il link", private.stdout + private.stderr)

    def test_recompiled_programs(self):
        pay = self.tmp / "pay"
        (pay / "aot").mkdir(parents=True)
        (pay / "cache").mkdir()
        (pay / "aot/Dock.x86").write_bytes(b"x86")
        (pay / "aot/list.tsv").write_text("System/Dock\tDock.x86\n")
        (pay / "cache/big").write_bytes(b"c")
        subprocess.run(["tar", "-C", str(pay), "-cf", str(self.tmp / "payload.tar"), "."], check=True)
        aes = self.tmp / f"anathema-programmi-ricompilati-{hana.ANATHEMA_REV[:7]}.tar.zst.aes"
        sh = ('zstd -q -3 -c "$IN" | openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass env:CHIAVE '
              '-out "$OUT"')     # as the workflow does with payload.tar
        subprocess.run(["bash", "-o", "pipefail", "-c", sh], check=True,
                       env=dict(os.environ, CHIAVE=self.key, IN=str(self.tmp / "payload.tar"), OUT=str(aes)))
        res = self.run_import("programmi", aes, self.key)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual((self.tmp / "w/copia/aot/Dock.x86").read_bytes(), b"x86")
        self.assertFalse((self.tmp / "w/copia/cache").exists(), "only the recompiled programs are kept")


# The line step 70 of Anathema 0.1.0 (8083935) writes, with a made-up volume
ARGS70 = ("-v keepsyms=1 debug=0x14e npci=0x3000 dart=0 cpus=1 kt_fixed_zones=200 kt_var_heaps=6 rd=uuid "
          "boot-uuid=11111111-2222-3333-4444-555555555555 ipc_control_port_options=0 serial=3 anxlog=1 dk=0x8001 "
          "anxcsrint=1")
SCRIPT = LIB / "anathema/costruisci-in-alpine.sh"


def shell_fn(names: str, body: str, env: dict | None = None) -> subprocess.CompletedProcess:
    """Runs body after loading the named functions of costruisci-in-alpine.sh."""
    load = "".join(f'eval "$(sed -n \'/^{n}() {{/,/^}}/p\' {SCRIPT})"\n' for n in names.split())
    return subprocess.run(["bash", "-c", "set -euo pipefail\n" + load + body], capture_output=True, text=True,
                          env=dict(os.environ, **(env or {})))


class Processors(unittest.TestCase):
    """HML_CPUS: from hwprobe to M27_CPUS at step 70, and to xargs.txt on a disk just written."""

    def test_the_line_with_and_without_cpus(self):
        all_cpus = ARGS70.replace(" cpus=1", "")
        self.assertEqual(hana.args_cpus(ARGS70), "1")
        self.assertEqual(hana.args_with_cpus(ARGS70, "tutti"), all_cpus)
        self.assertEqual(hana.args_cpus(all_cpus), "tutti")
        self.assertEqual(hana.args_with_cpus(all_cpus, "1"), ARGS70, "back in the same place, after dart=0")
        self.assertEqual(hana.args_with_cpus(ARGS70, "4"), ARGS70.replace("cpus=1", "cpus=4"))
        self.assertEqual(hana.args_with_cpus("-v boot-uuid=X", "1"), "-v boot-uuid=X cpus=1")
        self.assertEqual(hana.args_with_cpus("-v cpus=2 cpus=1\n", "tutti"), "-v")
        self.assertEqual(hana.args_cpus("-v cpus=2 cpus=1"), "2", "the kernel takes the first one")
        self.assertEqual(hana.args_cpus("cpus=0"), "tutti")

    def test_script_and_live_change_the_line_alike(self):
        for line in (ARGS70, ARGS70.replace(" cpus=1", ""), "-v boot-uuid=X", "cpus=3 -v dart=0 cpus=1"):
            for value in ("1", "tutti", "4"):
                out = shell_fn("xargs_cpu", f'xargs_cpu "$RIGA" {value}', {"RIGA": line})
                with self.subTest(line=line, value=value):
                    self.assertEqual(out.stdout, hana.args_with_cpus(line, value), out.stderr)

    def test_values_of_the_switch(self):
        for given, expected in (("", ""), ("1", "1"), ("tutti", "tutti"), ("all", "tutti"), ("0", "tutti"),
                                ("00", "tutti"), ("4", "4"), ("08", "8")):
            out = shell_fn("cpu_valore", "cpu_valore", {"HML_CPUS": given})
            self.assertEqual((out.returncode, out.stdout.strip()), (0, expected), given)
        out = shell_fn("cpu_valore", "cpu_valore", {"HML_CPUS": "molti"})
        self.assertEqual(out.returncode, 1)
        self.assertIn("HML_CPUS sconosciuto", out.stderr)

    @unittest.skipUnless(shutil.which("mcopy") and shutil.which("mkfs.vfat"), "mtools and dosfstools needed")
    def test_loader_on_a_real_fat_partition(self):
        with tempfile.TemporaryDirectory() as w:
            fs = Path(w, "esp.img")
            subprocess.run(["mkfs.vfat", "-C", str(fs), "2048"], check=True, capture_output=True)
            Path(w, "xargs.txt").write_text(ARGS70)
            subprocess.run(["mmd", "-i", str(fs), "::/anathema"], check=True)
            subprocess.run(["mcopy", "-i", str(fs), str(Path(w, "xargs.txt")), "::/anathema/xargs.txt"], check=True)
            disk = Path(w, "disk.img")      # GPT-like: the EFI partition at LBA 40, as in step 82
            disk.write_bytes(b"\0" * 20480 + fs.read_bytes())
            fns = "cpu_valore xargs_cpu cpu_letto cpu_caricatore"
            disk_env = {"W": w, "IMG": f"{disk}@@20480"}
            self.assertEqual(shell_fn(fns, 'cpu_letto "$IMG"', disk_env).stdout.strip(), "1")
            before = 'MTOOLS_SKIP_CHECK=1 mcopy -n -i "$IMG" ::/anathema/xargs-prima.txt -'
            shell_fn(fns, 'cpu_caricatore "$IMG"', dict(disk_env, HML_CPUS="1"))
            self.assertNotEqual(shell_fn(fns, before, disk_env).returncode, 0, "one processor: nothing to save")
            read = 'MTOOLS_SKIP_CHECK=1 mcopy -n -i "$IMG" ::/anathema/xargs.txt -'
            for value, expected in (("tutti", ARGS70.replace(" cpus=1", "")), ("tutti", None), ("2", None),
                                    ("1", ARGS70)):
                out = shell_fn(fns, f'cpu_caricatore "$IMG"; echo; {read}',
                               {"HML_CPUS": value, "W": w, "IMG": f"{disk}@@20480"})
                self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
                last = out.stdout.strip().splitlines()[-1]
                if expected is None:
                    expected = hana.args_with_cpus(ARGS70, value)
                self.assertEqual(last, expected, (value, out.stdout))
                self.assertEqual(shell_fn(fns, 'cpu_letto "$IMG"', disk_env).stdout.strip(), value)
                self.assertEqual(shell_fn(fns, before, disk_env).stdout, ARGS70, "the line with one processor stays there")
            self.assertIn("processori: già 1", shell_fn(fns, 'cpu_caricatore "$IMG"',
                                                         {"HML_CPUS": "1", "W": w, "IMG": f"{disk}@@20480"}).stdout)
            self.assertEqual(shell_fn(fns, 'cpu_caricatore "$IMG"; echo niente',
                                      {"HML_CPUS": "", "W": w, "IMG": "/non/esiste"}).stdout.strip(), "niente",
                             "not set: the loader is not even read")
            self.assertEqual(shell_fn(fns, 'cpu_caricatore "$IMG"', {"HML_CPUS": "x", "W": w,
                                                                     "IMG": f"{disk}@@20480"}).returncode, 2)

    def test_wired_into_step_70_and_the_writing(self):
        text = SCRIPT.read_text()
        build = text[text.index('[ "$FASE" = completa ] ||'):]
        self.assertLess(build.index("export M27_CPUS=0"), build.index("passo 70-stick ./70-stick-portable.sh"))
        self.assertLess(build.index("passo 70-stick ./70-stick-portable.sh"), build.index("passo 70-processori"))
        write = text[text.index('if [ "$FASE" = scrivi ]'):text.index('log "fatto: disco scritto su $DEV"')]
        self.assertLess(write.index("passo usb-caricatore"), write.index('passo usb-processori cpu_caricatore "$DEV@@$ESP_OFF"'))
        self.assertIn('if [ -n "${HML_CPUS:-}" ]', write, "nothing changes unless the live asks")

    def test_hwprobe_decides(self):
        advice = hana.cpu_advice()
        self.assertEqual(hana.cpu_default(), advice["default"])
        self.assertEqual(advice["default"] == "tutti", advice["try"])
        saved = hana.cpu_advice
        self.addCleanup(setattr, hana, "cpu_advice", saved)
        for given, expected in (("tutti", "tutti"), ("4", "4"), ("molti", "1"), ("", "1")):
            hana.cpu_advice = lambda g=given: {"default": g}
            self.assertEqual(hana.cpu_default(), expected)


class ProcessorsOnTheDisk(Build):
    """«Prova con tutti i processori» on a disk where macOS 27 is already installed (mounts are simulated)."""

    def setUp(self):
        super().setUp()
        disks = json.loads(json.dumps(LSBLK))
        disks["blockdevices"].append(
            {"name": "sdc", "path": "/dev/sdc", "size": 64 * GB, "type": "disk", "tran": "usb", "model": "SanDisk Extreme",
             "children": [{"name": "sdc1", "path": "/dev/sdc1", "size": GB // 5, "type": "part", "fstype": "vfat"},
                          {"name": "sdc2", "path": "/dev/sdc2", "size": 63 * GB, "type": "part", "fstype": "apfs"}]})
        disks["blockdevices"][0]["children"].append(      # the live's own EFI partition is never looked at
            {"name": "sda3", "path": "/dev/sda3", "size": GB // 10, "type": "part", "fstype": "vfat"})
        self.lsblk = json.dumps(disks)
        for dev in ("sdc1", "sda3", "nvme0n1p1"):
            (hs.RUN / "anathema-esp" / dev).mkdir(parents=True)
        self.esp = hs.RUN / "anathema-esp/sdc1/anathema"
        self.esp.mkdir()
        (self.esp / "xargs.txt").write_text(ARGS70)
        (self.esp / "xkernel").write_bytes(b"\0")
        (hs.RUN / "anathema-esp/sda3/anathema").mkdir()
        (hs.RUN / "anathema-esp/sda3/anathema/xargs.txt").write_text(ARGS70)
        (hs.RUN / "anathema-esp/sda3/anathema/xkernel").write_bytes(b"\0")
        (hs.RUN / "anathema-esp/nvme0n1p1/EFI").mkdir()     # Windows' EFI partition: no Anathema

    def _run(self, cmd, timeout=15, input_text=None):
        if cmd[0] == "lsblk":
            self.calls.append(cmd)
            return 0, self.lsblk
        return super()._run(cmd, timeout, input_text)

    def disk(self) -> dict:
        found = hana.cpu_disks()
        self.assertEqual([d["dev"] for d in found], ["/dev/sdc1"])
        return found[0]

    def test_found_read_only_and_closed_again(self):
        d = self.disk()
        self.assertEqual((d["cpus"], d["try"], d["tried"], d["boot_try"], d["before"]), ("1", None, None, False, False))
        self.assertEqual((d["model"], d["usb"], d["size"]), ("SanDisk Extreme", True, 64 * GB))
        mounts = [c for c in self.calls if c[0] == "mount"]
        self.assertTrue(mounts and all(c[3:5] == ["-o", "ro"] for c in mounts))
        self.assertFalse([c for c in mounts if c[5] == "/dev/sda3"], "never the live's own disk")
        self.assertEqual(self.mounted, set(), "everything unmounted")

    def test_one_test_boot_then_keep_or_go_back(self):
        ok, msg = hana.cpu_try("/dev/sdc1")
        self.assertTrue(ok, msg)
        self.assertIn("una volta con tutti i processori", msg)
        self.assertEqual((self.esp / "xargs-try.txt").read_text(), ARGS70.replace(" cpus=1", ""))
        self.assertEqual((self.esp / "xargs.txt").read_text(), ARGS70, "the stable line is untouched")
        self.assertIn(["mount", "-t", "vfat", "-o", "rw", "/dev/sdc1", str(hs.RUN / "anathema-esp/sdc1")], self.calls)
        self.assertEqual(self.mounted, set())
        self.assertEqual(self.disk()["try"], "tutti")
        # the loader: copy to xargs-tried.txt, delete the try file, boot once, leave boot-try.log
        os.replace(self.esp / "xargs-try.txt", self.esp / "xargs-tried.txt")
        (self.esp / "boot-try.log").write_text("anathema-xboot boot log\n")
        d = self.disk()
        self.assertEqual((d["try"], d["tried"], d["boot_try"]), (None, "tutti", True))
        ok, msg = hana.cpu_keep("/dev/sdc1")
        self.assertTrue(ok, msg)
        self.assertEqual((self.esp / "xargs.txt").read_text(), ARGS70.replace(" cpus=1", ""))
        self.assertEqual((self.esp / "xargs-prima.txt").read_text(), ARGS70)
        self.assertEqual(self.disk()["cpus"], "tutti")
        self.assertFalse(list(self.esp.glob("*.tmp")))
        ok, msg = hana.cpu_back("/dev/sdc1")
        self.assertTrue(ok, msg)
        self.assertEqual((self.esp / "xargs.txt").read_text(), ARGS70)
        self.assertFalse((self.esp / "xargs-prima.txt").exists())
        ok, msg = hana.cpu_back("/dev/sdc1")
        self.assertEqual(((self.esp / "xargs.txt").read_text(), ok), (ARGS70, True), "twice is harmless")

    def test_the_record_on_the_disk_follows(self):
        """\\anathema\\hackmate-installato.json (anathema/installato.py) says how many processors start now."""
        record = self.esp / "hackmate-installato.json"
        self.assertTrue(hana.cpu_keep("/dev/sdc1")[0])
        self.assertFalse(record.exists(), "a disk written by an older live has none, and gets none")
        self.assertTrue(hana.cpu_back("/dev/sdc1")[0])
        text = json.dumps({"formato": 1, "scelte": {"processori": "1", "rete": "re"}, "volume": [],
                           "argomenti": ["-v", "dart=0", "cpus=1", "rd=uuid"],
                           "efi": [{"file": "anathema/xargs.txt", "personale": True},
                                   {"file": "anathema/xkernel", "byte": 1, "sha256": "x"}]}, indent=1) + "\n"
        record.write_text(text)
        self.assertTrue(hana.cpu_try("/dev/sdc1")[0])
        self.assertEqual(record.read_text(), text, "a test of one start changes nothing for good")
        self.assertTrue(hana.cpu_keep("/dev/sdc1")[0])
        now = json.loads(record.read_text())
        self.assertEqual(now["scelte"], {"processori": "tutti", "rete": "re"})
        self.assertEqual(now["argomenti"], ["-v", "dart=0", "rd=uuid"])
        self.assertEqual([f["file"] for f in now["efi"]], ["anathema/xargs-prima.txt", "anathema/xargs.txt", "anathema/xkernel"])
        self.assertTrue(hana.cpu_back("/dev/sdc1")[0])
        self.assertEqual(json.loads(record.read_text()), json.loads(text))
        record.write_text("{rotto")
        self.assertTrue(hana.cpu_keep("/dev/sdc1")[0], "a broken record does not stop the change")
        self.assertEqual((self.esp / "xargs.txt").read_text(), ARGS70.replace(" cpus=1", ""))
        self.assertFalse(list(self.esp.glob("*.tmp")))

    def test_the_fix_for_the_pauses_off_and_on_again(self):
        """wait_set(): only the limit changes, in place; the record follows; anything unexpected is not written."""
        sys.path.insert(0, str(Path(__file__).parent))
        from test_attesa_grafica import ag, collezione
        apple, sha = collezione(), lambda b: hana.hashlib.sha256(b).hexdigest()
        ours, xkc, record = ag.corretta(apple), self.esp / "xkc.bin", self.esp / "hackmate-installato.json"
        self.assertEqual(hana.wait_disks()[0]["attesa"], "sconosciuta", "no collection to look at")
        self.assertFalse(hana.wait_set("/dev/sdc1", "originale")[0])
        xkc.write_bytes(ours)
        self.assertTrue(hana.wait_set("/dev/sdc1", "originale")[0], "a disk without the record")
        self.assertFalse(record.exists())
        xkc.write_bytes(ours)
        self.assertEqual([(d["dev"], d["attesa"], d["cpus"]) for d in hana.wait_disks()], [("/dev/sdc1", "corretta", "1")])
        start = {"formato": 1, "attesa_grafica": "corretta", "scelte": {"processori": "1"}, "volume": [],
                 "efi": [{"file": "anathema/xkc.bin", "byte": len(ours), "sha256": sha(ours)}, {"file": "anathema/xkernel", "byte": 1, "sha256": "x"}]}
        record.write_text(json.dumps(start))
        ok, msg = hana.wait_set("/dev/sdc1", "originale")
        self.assertTrue(ok, msg)
        self.assertEqual(xkc.read_bytes(), apple)
        now = json.loads(record.read_text())
        self.assertEqual((now["attesa_grafica"], now["efi"][0]["sha256"], now["efi"][1]), ("originale", sha(apple), start["efi"][1]))
        ok, msg = hana.wait_set("/dev/sdc1", "originale")
        self.assertEqual((ok, "già così" in msg), (False, True))
        self.assertTrue(hana.wait_set("/dev/sdc1", "corretta")[0])
        self.assertEqual((xkc.read_bytes(), json.loads(record.read_text())), (ours, start), "back exactly as before")
        self.assertEqual((self.esp / "xargs.txt").read_text(), ARGS70)
        for strange in (b"altro", collezione(b"")):
            xkc.write_bytes(strange)
            ok, msg = hana.wait_set("/dev/sdc1", "corretta")
            self.assertEqual((ok, "non ho scritto niente" in msg, xkc.read_bytes()), (False, True, strange))
        # somebody else had changed the file: the wrong hash must go on showing it. Wi-Fi in the collection: no plain hash at all
        xkc.write_bytes(ours)
        start["efi"][0] = {"file": "anathema/xkc.bin", "byte": 1, "sha256": "non sua"}
        record.write_text(json.dumps(start))
        self.assertTrue(hana.wait_set("/dev/sdc1", "originale")[0])
        self.assertEqual(json.loads(record.read_text())["efi"][0]["sha256"], "non sua")
        start["efi"][0] = {"file": "anathema/xkc.bin", "personale": True, "sha256_senza_rete": None}
        record.write_text(json.dumps(start))
        self.assertTrue(hana.wait_set("/dev/sdc1", "corretta")[0])
        self.assertEqual(json.loads(record.read_text())["efi"][0], start["efi"][0])
        self.assertFalse(list(self.esp.glob("*.tmp")))
        self.assertEqual(self.mounted, set())

    def test_a_new_test_forgets_the_old_one_and_can_be_cancelled(self):
        (self.esp / "xargs-tried.txt").write_text(ARGS70.replace(" cpus=1", ""))
        (self.esp / "boot-try.log").write_text("old\n")
        self.assertTrue(hana.cpu_try("/dev/sdc1", "2")[0])
        self.assertEqual((self.esp / "xargs-try.txt").read_text(), ARGS70.replace("cpus=1", "cpus=2"))
        self.assertFalse((self.esp / "xargs-tried.txt").exists())
        self.assertFalse((self.esp / "boot-try.log").exists())
        ok, msg = hana.cpu_cancel("/dev/sdc1")
        self.assertTrue(ok, msg)
        self.assertFalse((self.esp / "xargs-try.txt").exists())

    def test_going_back_keeps_everything_else(self):
        """Disks of 1.12 (no xargs-prima.txt), the Wi-Fi in the line, a test not yet done."""
        line = ARGS70.replace(" cpus=1", "") + " anxwifi.ssid=Casa anxwifi.psk=segreta"
        for before in (None, ARGS70):           # saved before the Wi-Fi was added: it must not be lost
            (self.esp / "xargs.txt").write_text(line)
            (self.esp / "xargs-try.txt").write_text("-v")
            if before:
                (self.esp / "xargs-prima.txt").write_text(before)
            self.assertTrue(hana.cpu_back("/dev/sdc1")[0])
            self.assertEqual((self.esp / "xargs.txt").read_text(), ARGS70 + " anxwifi.ssid=Casa anxwifi.psk=segreta")
            self.assertEqual(sorted(p.name for p in self.esp.iterdir()), ["xargs.txt", "xkernel"])
        (self.esp / "xargs.txt").write_text("")         # lost in the hang
        self.assertFalse(hana.cpu_back("/dev/sdc1")[0])
        (self.esp / "xargs-prima.txt").write_text(ARGS70)
        self.assertTrue(hana.cpu_back("/dev/sdc1")[0])
        self.assertEqual((self.esp / "xargs.txt").read_text(), ARGS70)

    def test_going_back_right_after_a_hang(self):
        """The partition was left half-way: Linux refuses it, fsck.fat repairs that partition only, then it works."""
        (self.esp / "xargs.txt").write_text(ARGS70.replace(" cpus=1", ""))
        real, checked = hs.run, []
        self._look({"loader": True, "stop": False, "writes": [(7, b"x")], "head": 99})
        self._stick()

        def run(cmd, *a, **k):
            if cmd[0] == "fsck.fat":
                checked.extend(self.written + [cmd])
                return 1, "Dirty bit is set. Automatically removing dirty bit."
            if cmd[:3] == ["mount", "-t", "vfat"] and not checked:
                return 32, "wrong fs type, bad superblock"
            return real(cmd, *a, **k)
        hs.run = run
        ok, msg = hana.cpu_back("/dev/sdc1")
        self.assertTrue(ok, msg)
        self.assertIn("l'ho riparata", msg)
        self.assertEqual(checked, ["copy", [(7, b"x")], ["fsck.fat", "-a", "/dev/sdc1"]],
                         "the copy, then what is certain, then fsck.fat")
        self.assertIn("efi-prova", msg)
        self.assertEqual(self.saved, [("/dev/sdc1", 99, hs.RUN / "chiavetta-copie/copie-efi",
                                       hana.part_about("/dev/sdc1"))])
        self.assertEqual((self.esp / "xargs.txt").read_text(), ARGS70)
        self.assertIn("fsck.fat", hana.repair_note(), "said before, by who asks")

    def _look(self, look: dict) -> None:
        """What hmlefi.look() reads, and nothing really written."""
        saved, self.looked, self.written = (hmlefi.look, hmlefi.write), [], []
        hmlefi.look = lambda dev: (self.looked.append(dev), dict(look))[1]
        hmlefi.write = lambda dev, writes: self.written.append(writes)
        self.addCleanup(lambda: (setattr(hmlefi, "look", saved[0]), setattr(hmlefi, "write", saved[1])))

    def _stick(self, name: str = "efi-prova") -> None:
        """The complete stick is there, and the copy gets that name ("" = not made)."""
        disks = json.loads(self.lsblk)
        disks["blockdevices"][0]["children"].append({"name": "sda9", "path": "/dev/sda9", "size": 40 * GB, "type": "part",
                                                     "fstype": "ext4", "label": hana.STICK_LABEL})
        disks["blockdevices"][-1]["children"][0]["partuuid"] = "uuid-1"
        self.lsblk, self.saved, real = json.dumps(disks), [], hmlefi.save
        hmlefi.save = lambda *a: (self.saved.append(a), self.written.append("copy") if name else None, name)[2]
        self.addCleanup(setattr, hmlefi, "save", real)

    def test_no_copy_no_repair(self):
        """Without the complete stick, or without room on it: nothing is written, and it is said."""
        for stick in (False, True):
            with self.subTest(stick=stick):
                self._look({"loader": True, "stop": False, "writes": [(7, b"x")], "head": 99})
                if stick:
                    self._stick("")
                real = hs.run
                hs.run = lambda cmd, *a, **k: (32, "no") if cmd[:3] == ["mount", "-t", "vfat"] else real(cmd, *a, **k)
                ok, msg = hana.cpu_back("/dev/sdc1")
                hs.run = real
                self.assertFalse(ok)
                self.assertIn("non ci riesco", msg)
                self.assertEqual((self.written, len(self.saved) if stick else 0), ([], int(stick)))
                self.assertFalse([c for c in self.calls if c[0] == "fsck.fat"])

    def test_part_by_uuid(self):
        self._stick()
        self.assertEqual([hana.part_by_uuid(u) for u in ("uuid-1", "", "altro")], ["/dev/sdc1", "", ""])

    def test_twin_disks_are_told_apart(self):
        """Two disks written from the same copy have the same PARTUUID: serial, size and model decide, never in clear."""
        self._stick()
        disks = json.loads(self.lsblk)
        disks["blockdevices"][-1]["serial"] = "SEGRETO-1"
        self.lsblk = json.dumps(disks)
        first = hana.part_about("/dev/sdc1")
        self.assertEqual((first["partuuid"], first["model"], first["seriale"]), ("uuid-1", "SanDisk Extreme", True))
        self.assertNotIn("SEGRETO", json.dumps(first))
        twin = json.loads(json.dumps(disks["blockdevices"][-1]).replace("sdc", "sdd").replace("SEGRETO-1", "SEGRETO-2"))
        disks["blockdevices"].append(twin)
        self.lsblk = json.dumps(disks)
        self.assertEqual(hana.part_by_uuid("uuid-1"), "", "a copy made before does not say which one")
        self.assertEqual(hana.part_by_uuid("uuid-1", first["disco"]), "/dev/sdc1")
        self.assertEqual(hana.part_by_uuid("uuid-1", hana.part_about("/dev/sdd1")["disco"]), "/dev/sdd1")
        del disks["blockdevices"][-2]                   # only the twin is connected
        self.lsblk = json.dumps(disks)
        self.assertEqual(hana.part_by_uuid("uuid-1", first["disco"]), "")
        self.assertEqual(hana.part_about("/dev/manca1"), {})

    def test_nothing_is_written_when_it_is_not_certain(self):
        (self.esp / "xargs.txt").write_text(ARGS70.replace(" cpus=1", ""))
        for look in ({}, {"loader": False, "stop": False, "writes": []}, {"loader": True, "stop": True, "writes": []}):
            with self.subTest(look=look):
                self._look(look)
                self.failing.add("mount")
                ok, msg = hana.cpu_back("/dev/sdc1")
                self.failing.clear()
                self.assertFalse(ok)
                self.assertIn("Non ho scritto niente", msg)
                self.assertEqual(self.written, [])
                self.assertFalse([c for c in self.calls if c[0] == "fsck.fat"])

    def _damaged(self, look: dict, **parttypes) -> list[dict]:
        """cpu_damaged() with every EFI partition refused by mount; look is what is read without mounting it."""
        disks = json.loads(self.lsblk)
        for disk in disks["blockdevices"]:
            for part in disk.get("children", []):
                part["parttype"] = parttypes.get(part["name"], "")
        self.lsblk, real = json.dumps(disks), hs.run
        self._look(look)
        hs.run = lambda cmd, *a, **k: (32, "wrong fs type") if cmd[0] == "mount" else real(cmd, *a, **k)
        try:
            return hana.cpu_damaged()
        finally:
            hs.run = real

    def test_a_partition_that_does_not_even_open_is_still_found(self):
        efi = dict(sdc1=hana.GPT_EFI.upper(), sda3=hana.GPT_EFI, nvme0n1p1=hana.GPT_EFI)
        found = self._damaged({"loader": True, "stop": False}, **efi)
        self.assertEqual(found, [{"dev": "/dev/sdc1", "model": "SanDisk Extreme", "size": 64 * GB, "usb": True, "sure": True}])
        self.assertEqual(self.looked, ["/dev/sdc1"], "not the live's disk, not Windows' (no APFS beside it)")
        self.assertFalse([c for c in self.calls if c[0] == "fsck.fat"], "nothing is written while looking")

    def test_unreadable_is_not_sure_and_another_loader_is_not_ours(self):
        self.assertEqual([d["sure"] for d in self._damaged({}, sdc1=hana.GPT_EFI)], [False])
        self.assertEqual([d["sure"] for d in self._damaged({"loader": True, "stop": True}, sdc1=hana.GPT_EFI)], [False])
        self.assertEqual(self._damaged({"loader": False, "stop": False}, sdc1=hana.GPT_EFI), [])
        self.assertEqual(self._damaged({}, sdc1="ebd0a0a2-b9e5-4433-87c0-68b6b72699c7"), [], "not an EFI partition")

    def test_a_healthy_one_is_never_called_damaged(self):
        disks = json.loads(self.lsblk)
        disks["blockdevices"][-1]["children"][0]["parttype"] = hana.GPT_EFI
        self.lsblk = json.dumps(disks)
        self.assertEqual(hana.cpu_damaged(), [])
        self.assertFalse([c for c in self.calls if c[0] == "fsck.fat"])
        self.assertEqual(self.mounted, set())

    def test_refusals_leave_the_disk_alone(self):
        (self.esp / "xargs.txt").write_text(ARGS70.replace(" cpus=1", ""))
        ok, msg = hana.cpu_try("/dev/sdc1")
        self.assertFalse(ok)
        self.assertIn("parte già così", msg)
        self.assertFalse((self.esp / "xargs-try.txt").exists())
        self.assertEqual(self.mounted, set())
        ok, msg = hana.cpu_try("/dev/nvme0n1p1")
        self.assertFalse(ok)
        self.assertIn("non c'è il caricatore", msg)
        self.failing.add("mount")
        self.assertFalse(hana.cpu_try("/dev/sdc1")[0])
        self.failing.clear()
        hana.pid_file().write_text(str(os.getpid()))
        self.addCleanup(hana.pid_file().unlink, True)
        ok, msg = hana.cpu_try("/dev/sdc1")
        self.assertFalse(ok)
        self.assertIn("in corso", msg)

    def test_start_passes_hml_cpus_to_the_build_and_the_writing(self):
        """The copy stays on one processor; all of them are chosen on the disk, for the computer that uses it."""
        saved, hana.cpu_advice = hana.cpu_advice, lambda: {"default": "tutti"}
        self.addCleanup(setattr, hana, "cpu_advice", saved)
        for phase, args, expected in (("completa", (), "1"), ("scrivi", ("/dev/sdc",), "tutti")):
            ok, msg = hana.start(phase, *args, licenses=True)
            self.assertTrue(ok, msg)
            self.assertEqual(self.popen[-1][1]["env"]["HML_CPUS"], expected)
        hana.start("scrivi", "/dev/sdc", extra={"HML_CPUS": "1"})
        self.assertEqual(self.popen[-1][1]["env"]["HML_CPUS"], "1")
        hana.start("importa", "risultato", "/copia", secret="x")
        self.assertNotIn("HML_CPUS", self.popen[-1][1]["env"])


class Script(unittest.TestCase):
    def test_recompiler_jobs_follow_the_memory(self):
        script = LIB / "anathema/costruisci-in-alpine.sh"
        cases = {(16, 4): 4, (16, 16): 4, (32, 16): 9, (64, 8): 8, (8, 8): 1, (12, 2): 2, (4, 4): 1}
        for (gb, cpus), expected in cases.items():
            prog = (f'eval "$(sed -n \'/^lavori_aot() {{/,/^}}/p\' {script})"\n'
                    f'lavori_aot {gb * 1024 * 1024 - 300000} {cpus}')    # a little less than nominal, as /proc/meminfo
            out = subprocess.run(["bash", "-c", prog], capture_output=True, text=True)
            self.assertEqual(out.stdout.strip(), str(expected), (gb, cpus, out.stderr))
        text = script.read_text()
        self.assertIn('if [ -z "${AOT_JOBS:-}" ]; then', text, "a value set by hand is kept")
        self.assertLess(text.index("export AOT_JOBS="), text.index("passo 40-aot"))

    def test_space_report_never_stops_the_build(self):
        """spazio() runs under set -euo pipefail, also before the m27 folder exists."""
        script = LIB / "anathema/costruisci-in-alpine.sh"
        with tempfile.TemporaryDirectory() as w:
            prog = (f'set -euo pipefail; W={w}; LOGS={w}/logs; mkdir -p "$LOGS"\n'
                    f'eval "$(sed -n \'/^spazio() {{/,/^}}/p\' {script})"\n'
                    'spazio; mkdir -p "$W/m27/deb"; spazio; echo arrivato')
            out = subprocess.run(["bash", "-c", prog], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("arrivato", out.stdout)

    def test_shell_syntax_and_pins(self):
        script = LIB / "anathema/costruisci-in-alpine.sh"
        subprocess.run(["bash", "-n", str(script)], check=True)
        text = script.read_text()
        for phase in ("strumenti", "completa", "scrivi"):
            self.assertIn(phase, text)
        workflow = (Path(__file__).resolve().parent.parent / ".github/workflows/anathema-prova.yml").read_text()
        line = next(l for l in workflow.splitlines() if l.strip().startswith("ANATHEMA_REV:"))
        self.assertIn("anathema-risultato-${ANATHEMA_REV:0:7}.tar.zst.aes", workflow, "the import reads the version there")
        self.assertIn('TC="$TC copia-rev"', workflow)
        self.assertIn(f"'{hana.ANATHEMA_REV}'", line, "live and CI build the same version (unless «versione» is given)")
        self.assertTrue((LIB / f"anathema/m27src-{hana.ANATHEMA_REV[:7]}.Cargo.lock").is_file())
        self.assertTrue(list((LIB / f"anathema/patches/{hana.ANATHEMA_REV[:7]}").glob("*.patch")), "patches per version")
        for patch in (LIB / "anathema/patches").glob("*/*.patch"):
            self.assertIn("diff --git", patch.read_text())


if __name__ == "__main__":
    unittest.main()
