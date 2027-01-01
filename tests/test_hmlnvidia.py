"""Prova NVIDIA (hmlnvidia.py, prova_nvidia.py): dischi, montaggi e anathema-media sono finti, il pacchetto è inventato.

Con anathema-media, dischi USB e caricatore veri la stessa strada la fa tools/ricerca-nvidia/pc-1660/banco (GitHub Linux).
"""
import contextlib
import hashlib
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

LIB = Path(__file__).resolve().parents[1] / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))
import hmlanathema as hana  # noqa: E402
import hmlnvidia as nv  # noqa: E402
import hmlsys as hs  # noqa: E402
import nvidia_metal as metal  # noqa: E402
import prova_nvidia as ui  # noqa: E402

UUID = "11111111-2222-4333-8444-555555555555"
GPT, ALTRA_GPT = "AAAAAAAA-0000-4000-8000-000000000001", "BBBBBBBB-0000-4000-8000-000000000002"
GTX, RX = 0xC0000000, 0xE0000000            # le BAR della memoria video, come le darebbe il BIOS
ARGS = f"-v keepsyms=1 cpus=1 rd=uuid boot-uuid={UUID} serial=3 anxlog=1"
STABILE, NVCLEAN_KC = b"stabile" * 5000, b"collezione con nvclean" * 4000
sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
FW = {"gsp_tu10x.bin": b"finto gsp" * 999, "ucodes_tu10x.bin": b"finti ucode" * 777}
LICENZA = b"NVIDIA licence, invented for the test\n" + b"\n".join(b"line %d" % i for i in range(200)) + b"\nthe end\n"
MAN = {"formato": 1, "anathema": hana.ANATHEMA_REV, "uuid": UUID, "gpt": GPT, "stabili": [sha(STABILE)],
       "collezione": {"file": "xkc-nvclean.bin", "byte": len(NVCLEAN_KC), "sha256": sha(NVCLEAN_KC)}}
PRESA = ("TEST BOOT: \\anathema\\xkc-try.bin (88000 bytes) used once, now \\anathema\\xkc-tried.bin; the next boot is back\n"
         "TEST BOOT: \\anathema\\xargs-try.txt (99 bytes) used once, now \\anathema\\xargs-tried.txt; the next boot\n")
STATO_OK = """nvclean 2
build e8c5e9b21160
result {}
attempts 0
stage display up
boot_ms 9000
pinned:
 BAR1 test: {}: 0 of 4 words wrong, at CPU 0xe0123456 (BAR1+0x1000), video memory 0x2000
 display: lit 1920x1080 on head 0, DP-1
errors:
 gpu 0x7fffdeadbeef serial 1234567890123
trace:
 x
"""


def pacchetto(file=None, licenza=LICENZA, cima="./") -> bytes:
    """Come quello di NVIDIA: uno script, «skip=», poi il tar. Al posto di zstd, il suo numero magico e il tar com'è."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as t:
        for n, b in {"firmware/altro.bin": b"no", **{f"firmware/{k}": v for k, v in (FW if file is None else file).items()},
                     **({"LICENSE": licenza} if licenza else {}), "supported-gpus/LICENSE": b"NVIDIA altra licenza"}.items():
            i = tarfile.TarInfo(cima + n)
            i.size = len(b)
            t.addfile(i, io.BytesIO(b))
    return b"#!/bin/sh\nskip=5\necho non eseguirmi\nexit 1\n" + b"\x28\xb5\x2f\xfd" + buf.getvalue()


SENZA_MAGICO = [sys.executable, "-c", "import sys, shutil; sys.stdin.buffer.read(4); shutil.copyfileobj(sys.stdin.buffer, sys.stdout.buffer)"]


class Mondo(unittest.TestCase):
    """Un PC finto: la chiavetta della live, il disco USB della prova, i dischi interni con Windows e con l'altro macOS."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.efi, self.prova, self.pezzi = self.dir / "efi", self.dir / "prova", self.dir / "pezzi"
        a = self.efi / "anathema"
        for d in (a, self.efi / "EFI/BOOT", self.prova / "NVIDIA", self.pezzi, self.dir / "pc/sys/firmware/efi"):
            d.mkdir(parents=True)
        self.a = a
        (a / "xkc.bin").write_bytes(STABILE)
        (a / "xargs.txt").write_text(ARGS)
        (a / "xkernel").write_bytes(b"k")
        (a / hana.INSTALLED).write_text(json.dumps({"anathema": {"commit": hana.ANATHEMA_REV}}))
        (self.pezzi / "xkc-nvclean.bin").write_bytes(NVCLEAN_KC)
        (self.pezzi / "manifesto.json").write_text(json.dumps(MAN))
        self.scheda("0000_01_00.0", 0x10DE, 0x2184, {0: 0xF6000000, 1: GTX, 3: 0xD0000000})
        self.avvio(GTX)
        self.interno, self.guid, self.ro, self.setro_rotto = False, {"nvme0n1": ALTRA_GPT, "sdb": ALTRA_GPT[:-1] + "3"}, set(), set()
        self.modelli, self.sistemi, self.comandi = {}, ["M27"], []
        self.run = self.prova / "NVIDIA" / nv.PACCHETTO[0]
        self.volume, self.modi, self.pulito, self.libero = {}, {}, True, 10**9
        self.montaggi, self.edit_rotto, self.stacca = [], False, None
        self.cartelle, self.collegamenti = set(), {}
        self.uuid, self.parti_in_piu, self.altri = UUID, [], []
        self.metti(pacchetto())
        for ogg, nome, val in ((nv, "montata", self._montata), (nv, "am", self._am), (nv, "in_memoria", self._in_memoria),
                               (nv, "RADICE", self.dir / "pc"), (nv, "FIRMWARE", {k: (len(v), sha(v)) for k, v in FW.items()}),
                               (nv, "decompressore", lambda: SENZA_MAGICO), (nv, "MARGINE_EFI", 1000),
                               (hana, "_lsblk", self._lsblk), (hs, "boot_disk", lambda: "sda"), (hs, "log", lambda m: None),
                               (hs, "run", self._run), (nv, "_confermato", None), (hana, "running", lambda: False)):
            p = mock.patch.object(ogg, nome, val)
            p.start()
            self.addCleanup(p.stop)
        self.spazio = 10**9
        for nome, val in (("statvfs", lambda p: types.SimpleNamespace(f_bavail=self.spazio, f_frsize=1)), ("sync", lambda: None)):
            p = mock.patch.object(os, nome, val, create=True)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.dict(sys.modules, {"compression": None})         # anche con Python 3.14: il finto zstd è un programma
        p.start()
        self.addCleanup(p.stop)

    def metti(self, b: bytes, impronta: str = "") -> None:
        self.run.write_bytes(b)
        p = mock.patch.object(nv, "PACCHETTO", (nv.PACCHETTO[0], len(b), impronta or sha(b)))
        p.start()
        self.addCleanup(p.stop)

    # -- il PC finto
    def scheda(self, bdf, v, p, barre, classe=0x030000) -> Path:
        d = self.dir / "pc/sys/bus/pci/devices" / bdf
        d.mkdir(parents=True, exist_ok=True)
        for n, x in (("vendor", f"0x{v:04x}"), ("device", f"0x{p:04x}"), ("class", f"0x{classe:06x}")):
            (d / n).write_text(x + "\n")
        grandi = {0: 16 << 20, 1: 256 << 20, 3: 32 << 20}
        (d / "resource").write_text("".join(f"0x{barre.get(n, 0):016x} 0x{barre[n] + grandi.get(n, 1 << 20) - 1 if n in barre else 0:016x} "
                                            f"0x{0x140204 if n in barre else 0:016x}\n" for n in range(13)))
        return d

    def rx570(self):
        self.scheda("0000_02_00.0", 0x1002, 0x67DF, {0: RX, 2: 0xF0000000, 5: 0xF7000000})
        self.scheda("0000_02_00.1", 0x1002, 0xAAF0, {0: 0xF7100000}, 0x040300)

    def avvio(self, dove, tipo=0x70):
        b = bytearray(0x1000)
        b[0x0F] = tipo
        struct.pack_into("<HHHII", b, 0x12, 1920, 1080, 32, dove & 0xFFFFFFFF, 0)
        struct.pack_into("<II", b, 0x36, 2, dove >> 32)
        f = self.dir / "pc/sys/kernel/boot_params/data"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b)

    def uscita_accesa(self, valore):
        """Il registro del motore video che dice DisplayPort (0x801) o TMDS (0x101): vedi hwprobe.nvidia."""
        d = self.dir / "pc/sys/bus/pci/devices/0000_01_00.0"
        (d / "config").write_bytes(b"\xde\x10\x84\x21\x07\x00" + bytes(58))
        with open(d / "resource0", "wb") as fh:
            fh.truncate(0x700000)
            fh.seek(0x688300)
            fh.write(struct.pack("<I", valore))

    def _run(self, c, **k):
        nome = Path(c[-1]).name
        self.comandi.append(c)
        if c[0] == "lsblk" and "PTUUID" in c:
            return 0, self.guid.get(nome, "") .lower() + "\n"
        if c[0] == "blockdev" and c[1] == "--getro":
            return 0, f"{int(nome in self.ro)}\n"
        if c[0] == "blockdev" and c[1] in ("--setro", "--setrw"):
            if nome not in self.setro_rotto:
                (self.ro.add if c[1] == "--setro" else self.ro.discard)(nome)
            return 0, ""
        return 0, ""

    def _lsblk(self):
        def disco(nome, tran, parti, modello="Finto"):
            d = {"name": nome, "path": f"/dev/{nome}", "type": "disk", "tran": tran, "size": 64 * 10**9, "model": self.modelli.get(nome, modello + " " + nome)}
            d["_disk"] = d
            return [d, *[{"name": f"{nome}{i}", "path": f"/dev/{nome}{i}", "type": "part", "size": 10**8, "_disk": d, **p}
                         for i, p in enumerate(parti, 1)]]
        mac = [{"parttype": hana.GPT_EFI, "fstype": "vfat"}, {"parttype": hana.GPT_APFS.upper(), "fstype": "apfs"}]
        self.mac = mac
        out = disco("sda", "usb", [{"label": "HML-PROVA", "fstype": "vfat"}, {"label": "HML-NVIDIA", "fstype": "ext4"}])
        out += disco("nvme0n1", "nvme", [mac[0], {"fstype": "ntfs"}]) + disco("sdb", "sata", mac)      # Windows e l'altro macOS
        if self.interno is not None:
            out += disco("sdc", "sata" if self.interno else "usb", mac + self.parti_in_piu, "Disco  prova")
        for n in self.altri:
            out += disco(n, "usb", mac)
        return out

    @contextlib.contextmanager
    def _montata(self, dev, tipo, scrivi=False):
        self.montaggi.append((dev, scrivi))
        nome = Path(dev).name
        self.assertIn(nome, ("sda1", "sdc1", *[f"{n}1" for n in self.altri]), "questo disco non si deve aprire mai")
        if scrivi and nome == "sdc1" and self.interno:
            self.assertNotIn("sdc", self.ro)
            self.assertTrue({"nvme0n1", "sdb"} <= self.ro, "mentre si scrive su un disco interno, gli altri sono in sola lettura")
        yield self.prova if nome == "sda1" else self.efi

    @contextlib.contextmanager
    def _in_memoria(self, mb=96):
        d = self.dir / "mem"
        d.mkdir(exist_ok=True)
        try:
            yield d, "/mem"
        finally:
            shutil.rmtree(d)                    # quella vera è un tmpfs: smontata, sparisce

    def _am(self, cosa, dev, *r, timeout=0):
        self.assertEqual(dev, "/dev/sdc2" if cosa == "extract" else "/dev/sdc@p2", "si tocca solo il volume del disco della prova")
        r = list(r)
        if cosa == "extract":
            if r[0] not in self.volume:
                return 1, "not found"
            (self.dir / "mem" / Path(r[2]).name).write_bytes(self.volume[r[0]])
            return 0, ""
        if not r:
            stato = "  cleanly unmounted" if self.pulito else "  not editable: the container was not cleanly unmounted (block 0)"
            return 0, f'container: transaction 9, 100 blocks of 1 bytes, {self.libero} free\n{stato}\n  volume "Preboot" role preboot editable\n' \
                      + "".join(f'  volume "{n}" role {"none" if n == "M27" else "system"} editable\n' for n in self.sistemi).rstrip("\n")
        self.assertEqual(r[:2], ["--volume", "M27"])
        r, nuovo, cartelle, coll = r[2:], dict(self.volume), set(self.cartelle), dict(self.collegamenti)

        def figli(c):
            return {x[len(c) + 1:].split("/")[0] for x in (*nuovo, *cartelle, *coll) if x.startswith(c + "/")}
        while r:
            op, p = r.pop(0), r.pop(0)
            if op == "stat":
                return (0, f"{p}: inode 1 parent 2 private 1 mode {self.modi.get(p, '100644')} uid 0 gid 0 nlink 1") if p in self.volume else (1, "")
            if op == "ls":
                if p not in cartelle and not figli(p):
                    return 1, f"Error: {p}: not found"
                return 0, "\n".join(f"{'l' if f'{p}/{n}' in coll else '-' if f'{p}/{n}' in nuovo else 'd'} {7:>10} {n}" for n in sorted(figli(p)))
            if op == "rm":
                self.assertFalse(figli(p), f"{p} non è vuota")
                for dove in (nuovo, coll):
                    dove.pop(p, None)
                cartelle.discard(p)
                continue
            if op == "put":
                self.assertEqual(r.pop(0), "--from")
                nuovo[p] = (self.dir / "mem" / Path(r.pop(0)).name).read_bytes()
            else:
                self.assertEqual(op, "mkdir")
                nuovo[p] = b""
            self.assertEqual(r[:4], ["--mode", "755" if op == "mkdir" or "/Vulkan/lib/" in p or "/MacOS/" in p else "644", "--owner", "0:0"])
            r = r[4:]
        if self.edit_rotto or "sdc" in self.ro:
            return 1, "error: write"
        self.volume, self.cartelle, self.collegamenti = nuovo, cartelle, coll
        return 0, "written"

    # -- comodità
    def disco(self):
        return nv.disco_della_prova(MAN)

    def firmware(self):
        with nv.pacchetto() as f:
            nv.controlla(f)
            nv.metti_firmware(self.disco(), nv.licenza(f), nv.firmware(f))

    def prepara(self, fase=1):
        return nv.prepara(self.disco(), fase, self.pezzi, MAN, nv.impronte_registri(self.disco()), nv.uscita(nv.monitor()) if fase > 2 else None)

    def caricatore(self, log=PRESA, state=b""):
        """Quello che fa take_try, poi una partenza del macOS normale."""
        for a, b in ((nv.TRY, nv.TRIED), (nv.ARGS_TRY, nv.ARGS_TRIED)):
            (self.a / b).write_bytes((self.a / a).read_bytes())
            (self.a / a).unlink()
        (self.a / "boot-try.log").write_text(log)
        (self.a / "boot.log").write_text("stabile")
        if state:
            self.volume["/private/var/db/nvclean.state"] = state

    def passate(self, *fasi):
        (self.a / nv.STATO).write_text(json.dumps({"prova": len(fasi), "stato": "letta", "esiti": {str(f): nv.RIUSCITA for f in fasi}}))

    def rifiuta(self, pezzo, f, *k):
        with self.assertRaises(nv.Errore) as c:
            f(*k)
        self.assertIn(pezzo, str(c.exception))
        return str(c.exception)

    def parla(self, *risposte):
        """prova_nvidia.main con queste risposte da tastiera; il testo sullo schermo."""
        r, out = iter(risposte), io.StringIO()

        def leggi(domanda=""):
            print(domanda)
            try:
                return next(r)
            except StopIteration:
                raise EOFError from None
        with mock.patch.object(nv, "pezzi", lambda: (self.pezzi, nv.manifesto(self.pezzi))), mock.patch("builtins.input", leggi), \
                contextlib.redirect_stdout(out):
            self.assertEqual(ui.main(), 0)
        return out.getvalue()


class Terminale(Mondo):
    def test_closes_the_macos_disk_left_open(self):
        aperto = mock.Mock(stato=lambda: {"volumi": [{"dev": "/dev/sdb2"}], "scrittura": True})
        with mock.patch.object(ui.hmlmacosdisco, "Disco", lambda: aperto):
            self.assertIn("Ho chiuso il disco di macOS", self.parla("0"))
        aperto.chiudi.assert_called_once_with()

    @unittest.skipIf(sys.platform == "win32", "flock")
    def test_only_one_window(self):
        import fcntl
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        with mock.patch.object(nv.hs, "RUN", Path(t.name)), open(nv.hs.RUN / "prova-nvidia.lock", "w", encoding="utf-8") as altra, contextlib.redirect_stdout(io.StringIO()) as out:
            fcntl.flock(altra, fcntl.LOCK_EX)
            self.assertEqual(ui.main(), 1)
        self.assertIn("già aperta", out.getvalue())


class Licenza(Mondo):
    def test_accepted_only_by_the_whole_word(self):
        self.assertTrue(nv.accettata(" accetto "))
        for r in ("", "s", "si", "ok", "y", "ACCETTO TUTTO", "non accetto"):
            self.assertFalse(nv.accettata(r), r)

    def test_whole_licence_then_two_files_and_licence(self):
        out = self.parla("2", *[""] * 20)               # tutte le pagine, poi Invio da solo: rifiutata
        self.assertIn("non accettata", out)
        self.assertIn("the end", out)
        self.assertEqual(self.volume, {})
        pagine = out.count("righe di")
        self.assertGreater(pagine, 3)
        out = self.parla("2", *[""] * pagine, "ACCETTO", "0")
        self.assertIn("Fatto", out)
        self.assertEqual({k.rsplit("/", 1)[1]: v for k, v in self.volume.items() if v},
                         {**FW, "NVIDIA-Driver-License.txt": LICENZA})
        for r in LICENZA.decode().splitlines():
            self.assertIn(r, out)

    def test_leaving_the_licence_before_the_end_is_a_no(self):
        self.assertIn("non accettata", self.parla("2", "q", "ACCETTO", "0"))
        self.assertEqual(self.volume, {})

    def test_no_licence_in_the_package(self):
        self.metti(pacchetto(licenza=b""))
        self.assertIn("macOS resta com'era", self.parla("2", "0"))
        self.assertEqual(self.volume, {})

    def test_package_missing_truncated_or_changed(self):
        self.run.unlink()
        self.rifiuta("Manca il pacchetto", self.firmware)
        b = pacchetto()
        self.run.write_bytes(b[:-100])
        self.rifiuta("copiato a metà", self.firmware)
        self.run.write_bytes(b[:-1] + b"x")
        self.rifiuta("impronta del pacchetto è sbagliata", self.firmware)
        self.assertEqual(self.volume, {})

    def test_wrong_firmware_in_a_package_that_looks_right(self):
        for f, testo in (({**FW, "gsp_tu10x.bin": b"finto GSP" * 999}, "impronta sbagliata"), ({**FW, "gsp_tu10x.bin": b"corto"}, "impronta sbagliata"),
                         ({**FW, "gsp_tu10x.bin": b"x" * 10**6}, "non è come mi aspetto"), ({"gsp_tu10x.bin": FW["gsp_tu10x.bin"]}, "manca")):
            self.metti(pacchetto(f))
            self.rifiuta(testo, self.firmware)
            self.assertEqual(self.volume, {})

    def test_not_the_package_we_know(self):
        for b in (b"#!/bin/sh\nciao\n" * 50, b"skip=9999\n", b"skip=2\n\nniente zstd"):
            self.metti(b)
            self.rifiuta("come mi aspetto", self.firmware)

    def test_links_and_folder_names_in_the_package(self):
        self.metti(pacchetto(cima="NVIDIA-Linux-x86_64-620.70.06/"))
        self.firmware()
        self.assertTrue(nv.firmware_pronto(self.disco()))
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as t:
            i = tarfile.TarInfo("LICENSE")
            i.type, i.linkname = tarfile.SYMTYPE, "/etc/passwd"
            t.addfile(i)
        self.metti(b"skip=2\n\x28\xb5\x2f\xfd" + buf.getvalue())
        self.rifiuta("manca LICENSE", self.firmware)

    def test_no_space_or_macos_not_shut_down(self):
        self.libero = 1000
        self.rifiuta("non c'è posto", self.firmware)
        self.libero, self.pulito = 10**9, False
        self.rifiuta("non è stato spento bene", self.firmware)
        self.assertEqual(self.volume, {})

    def test_write_that_fails_or_reads_back_wrong(self):
        self.edit_rotto = True
        self.rifiuta("macOS resta com'era", self.firmware)
        self.assertFalse(nv.firmware_pronto(self.disco()))
        self.edit_rotto, self.modi = False, {f"{nv.NVCLEAN}/gsp_tu10x.bin": "100600"}
        self.rifiuta("riletto non è uguale", self.firmware)

    def test_twice_and_removed(self):
        self.firmware()
        self.firmware()
        self.assertTrue(nv.firmware_pronto(self.disco()))
        self.assertTrue(nv.togli_firmware(self.disco()))
        self.assertFalse(nv.firmware_pronto(self.disco()))
        self.assertFalse(nv.togli_firmware(self.disco()))


class Dischi(Mondo):
    def test_only_the_usb_disk_of_the_test(self):
        self.assertEqual(self.disco()["efi"], "/dev/sdc1")
        self.assertEqual({d for d, _ in self.montaggi}, {"/dev/sdc1"})      # Windows, l'altro macOS e la live: mai aperti
        self.assertFalse(any(w for _, w in self.montaggi))

    def test_refused_disks(self):
        self.altri = ["sdd"]
        self.rifiuta("due dischi", self.disco)
        self.altri, self.parti_in_piu = [], [{"fstype": "ntfs", "parttype": "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7"}]
        self.montaggi.clear()
        self.rifiuta("può avere dati di altri", self.disco)
        self.assertEqual(self.montaggi, [])
        self.parti_in_piu = []
        for altro in ("EFI/Microsoft", "EFI/OC"):
            (self.efi / altro).mkdir()
            self.rifiuta("altro sistema", self.disco)
            (self.efi / altro).rmdir()

    def test_another_macos_27(self):
        (self.a / "xargs.txt").write_text(ARGS.replace("1111", "9999"))
        self.rifiuta("un'altra copia", self.disco)
        (self.a / "xargs.txt").write_text(ARGS)
        (self.a / "xkc.bin").write_bytes(b"altra")
        self.rifiuta("collezione stabile non è quella", self.disco)
        (self.a / "xkc.bin").write_bytes(STABILE)
        (self.a / hana.INSTALLED).write_text("{}")
        self.rifiuta("non è di Anathema", self.disco)
        (self.a / "xkernel").unlink()
        self.rifiuta("non ha il caricatore", self.disco)

    def test_menu_entry_only_on_the_test_stick(self):
        self.assertTrue(nv.disponibile())
        with mock.patch.object(hana, "_lsblk", lambda: []):
            self.assertFalse(nv.disponibile())

    def test_manifest(self):
        for c in ({"formato": 2}, {"uuid": "x"}, {"stabili": []}, {"stabili": [MAN["collezione"]["sha256"]]}, {"collezione": None},
                  {"collezione": {**MAN["collezione"], "file": "../xkc.bin"}}, {"gpt": "x"}, {"gpt": None}):
            (self.pezzi / "manifesto.json").write_text(json.dumps({**MAN, **c}))
            self.rifiuta("va rifatta", nv.manifesto, self.pezzi)


class UnaSolaPartenza(Mondo):
    def setUp(self):
        super().setUp()
        self.prima = {n: (self.a / n).read_bytes() for n in nv.STABILI}

    def tearDown(self):
        self.assertEqual({n: (self.a / n).read_bytes() for n in nv.STABILI}, self.prima, "xkc.bin e xargs.txt non cambiano mai")

    def file(self):
        return {f.name for f in self.a.iterdir()} - {*nv.STABILI, "xkernel", hana.INSTALLED}

    def test_what_is_on_the_disk(self):
        self.prepara()
        self.assertEqual(self.file(), {nv.TRY, nv.ARGS_TRY, "xreport", "xwatchdog-try", nv.STATO})
        self.assertEqual((self.a / nv.TRY).read_bytes(), NVCLEAN_KC)
        self.assertEqual((self.a / nv.ARGS_TRY).read_text(), ARGS + " nvc=0")
        self.assertEqual((self.a / "xwatchdog-try").read_text(), "1200\n")
        self.rifiuta("già una prova preparata", self.prepara)

    def test_arguments_of_every_phase(self):
        for f, piu in ((1, "nvc=0"), (2, "nvc_gsponly=1 nvc_sync=1"), (3, "nvc_gpuclient=0"), (4, "nvc_gpuclient=0")):
            self.assertEqual(nv.argomenti(ARGS + " nvc=0 nvc_force=1 anfb=1", f), f"{ARGS} {piu}")
            self.assertEqual(nv.argomenti(ARGS, f, ["nvc_60hz=1", "altro=1"]), f"{ARGS} {piu}" + (" nvc_60hz=1" if f > 2 else ""))

    def test_the_collection_gets_its_name_last(self):
        """In qualunque momento vada via la corrente, o non c'è la collezione di prova o c'è anche tutto il resto."""
        vero, visti = os.replace, []

        def replace(da, a):
            vero(da, a)
            if (self.a / nv.TRY).exists():
                visti.append(Path(a).name)
                self.assertTrue({nv.ARGS_TRY, "xreport", "xwatchdog-try"} <= self.file())
                self.assertEqual((self.a / nv.TRY).read_bytes(), NVCLEAN_KC)
        with mock.patch.object(os, "replace", replace):
            self.prepara()
        self.assertEqual(visti, [nv.TRY])

    def test_power_cut_at_every_write_then_again(self):
        """La corrente va via a ogni scrittura: la volta dopo si riparte, e niente resta in giro."""
        class Buio(BaseException):
            pass
        vero, n = os.replace, 0
        while True:
            n += 1
            conta = [0]

            def replace(da, a, conta=conta, ferma=n):
                conta[0] += 1
                if conta[0] == ferma:
                    raise Buio
                vero(da, a)
            try:
                with mock.patch.object(os, "replace", replace):
                    self.prepara()
                break
            except Buio:
                self.assertFalse((self.a / nv.TRY).exists())
                s = nv.stato(self.disco())
                if s.get("stato") == "pronta":          # l'ultimo cambio di nome: detto pronta, ma la collezione non c'è
                    nv.annulla(self.disco())
                    self.assertEqual(self.file(), {nv.STATO})
        self.assertGreater(n, 5)
        self.assertEqual(self.file(), {nv.TRY, nv.ARGS_TRY, "xreport", "xwatchdog-try", nv.STATO})

    def test_refusals_write_nothing(self):
        def no(pezzo, fase=1):
            prima = self.file()
            self.montaggi.clear()
            self.rifiuta(pezzo, self.prepara, fase)
            self.assertEqual(self.file(), prima)
            self.assertFalse(any(w for _, w in self.montaggi))
        no("Adesso tocca alla fase 1", 2)
        self.passate(1)
        no("Prima servono i file di NVIDIA", 2)
        (self.a / nv.STATO).unlink()
        (self.a / nv.ARGS_TRY).write_text(ARGS + " cpus=4")
        no("prova di qualcun altro")
        (self.a / nv.ARGS_TRY).unlink()
        (self.pezzi / "xkc-nvclean.bin").write_bytes(NVCLEAN_KC[:-1])
        no("rovinata")
        (self.pezzi / "xkc-nvclean.bin").write_bytes(NVCLEAN_KC)
        for v, p in ((0x1002, 0x67DF), (0x10DE, 0x2503)):
            self.scheda("0000_01_00.0", v, p, {1: GTX})
            no("non vedo una scheda NVIDIA")

    def test_no_space_in_the_boot_partition(self):
        self.spazio = 2 * len(NVCLEAN_KC)
        self.assertIn("parte il macOS normale", self.rifiuta("non c'è posto", self.prepara))
        self.assertEqual(self.file(), {nv.STATO})

    def test_what_is_written_reads_back_different(self):
        vero = nv._sha
        with mock.patch.object(nv, "_sha", lambda p, *k: "0" * 64 if p.name == nv.TRY_TMP else vero(p, *k)):
            self.assertIn("Ho tolto tutto", self.rifiuta("non è uguale", self.prepara))
        self.assertEqual(self.file(), {nv.STATO})

    def test_a_report_file_that_was_already_there_stays(self):
        (self.a / "xreport").write_text("suo")
        self.prepara()
        nv.annulla(self.disco())
        self.assertEqual((self.a / "xreport").read_text(), "suo")

    def test_undo(self):
        self.prepara()
        out = self.parla("5", "", "5", "togli", "n", "0")
        self.assertIn("Non ho cambiato niente", out)
        self.assertEqual(self.file(), {nv.STATO})
        self.prepara()


class DueSchede(Mondo):
    """La RX 570 rimasta nello slot: conta solo quale scheda ha la schermata d'avvio."""

    def test_boot_screen_on_the_gtx(self):
        self.rx570()
        self.assertEqual(nv.quadro()["perche"], "")
        self.prepara()
        out = self.parla("1", "0")
        self.assertIn("C'è anche: AMD Radeon 1002:67df", out)
        self.assertIn("Schermata d'avvio: sulla GTX, giusto (1920x1080, 32 bit)", out)
        self.assertIn("non è obbligatoria", out)

    def test_boot_screen_on_the_rx570(self):
        self.rx570()
        self.avvio(RX + 0x1000)
        t = self.rifiuta("è sulla scheda AMD Radeon (1002:67df)", self.prepara)
        for pezzo in ("PEG", "togli la AMD Radeon", "Non ho scritto niente"):
            self.assertIn(pezzo, t)
        self.assertFalse((self.a / nv.TRY).exists() or (self.a / nv.STATO).exists())
        self.assertIn("COSÌ LA PROVA NON SI PUÒ FARE", self.parla("1", "0"))

    def test_unknown_with_two_cards_is_a_no_with_one_is_a_yes(self):
        self.avvio(0x12340000)
        self.assertEqual((nv.quadro()["perche"], nv.quadro()["certo"]), ("", False))
        self.rx570()
        self.rifiuta("non riesco a capire", self.prepara)
        (self.dir / "pc/sys/kernel/boot_params/data").unlink()
        self.rifiuta("non riesco a capire", self.prepara)

    def test_above_4_gb_is_fine_too(self):
        self.scheda("0000_01_00.0", 0x10DE, 0x2184, {0: 0xF6000000, 1: 0x4000000000, 3: 0x4010000000})
        self.rx570()
        self.avvio(0x4000000000)
        self.assertTrue(nv.quadro()["certo"])
        self.prepara()

    def test_started_in_the_old_way(self):
        (self.dir / "pc/sys/firmware/efi").rmdir()
        self.rifiuta("CSM", self.prepara)

    def test_card_without_an_address(self):
        self.scheda("0000_01_00.0", 0x10DE, 0x2184, {0: 0xF6000000, 1: GTX})
        self.prepara()                              # con nvc=0 il driver non la tocca
        nv.annulla(self.disco())
        self.firmware()
        self.passate(1)
        self.rifiuta("(BAR 3)", self.prepara, 2)

    def test_where_macos_really_drew_the_last_time(self):
        self.rx570()
        (self.a / "boot.log").write_text(f"framebuffer: 1920x1080 stride 1920 at {RX:#x} (passed to kernel)\n")
        self.rifiuta("L'ultima volta macOS 27 è partito con la schermata su un'altra scheda", self.prepara)
        (self.a / "boot.log").write_text(f"framebuffer: 1920x1080 stride 1920 at {GTX:#x} (passed to kernel)\n")
        self.prepara()

    def test_who_takes_the_cards(self):
        """chi_prende.py: gli elenchi dei driver sono inventati."""
        import plistlib
        def kext(nome, **p):
            d = self.dir / f"{nome}.kext"
            d.mkdir(exist_ok=True)
            (d / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": f"net.summyt.anathema.{nome}", "IOKitPersonalities": {"x": p}}))
            return str(d)
        nostro = kext("nvclean", IOProviderClass="IOPCIDevice", IOPCIMatch="0x000010de&0x0000ffff", IOPCIClassMatch="0x03000000&0xff000000")
        prog = str(LIB.parents[4] / "tools/ricerca-nvidia/pc-1660/chi_prende.py")
        for piu, rc in ((dict(IOProviderClass="IOResources"), 0), (dict(IOProviderClass="IOPCIDevice", IOPCIMatch="0x11111234"), 0),
                        (dict(IOProviderClass="IOPCIDevice"), 1), (dict(IOProviderClass="IOPCIDevice", IOPCIMatch="0x1234 0x67df1002&0xfff0ffff"), 1),
                        (dict(IOProviderClass="IOPCIDevice", IOPCIClassMatch="0x04030000&0xffff0000"), 1),
                        (dict(IOProviderClass="IOPCIDevice", IOPCIPrimaryMatch="0x00001002&0xffff"), 1),
                        (dict(IOProviderClass="IOPCIDevice", IONameMatch=["pci1002,67df"]), 1)):
            r = subprocess.run([sys.executable, prog, nostro, kext("altro", **piu)], capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, rc, f"{piu} {r.stdout}{r.stderr}")
        self.assertEqual(subprocess.run([sys.executable, prog, kext("altro", IOProviderClass="IOResources")], capture_output=True).returncode, 1)


class Uscita(Mondo):
    """HDMI o DisplayPort: nvc_60hz=1 solo nella riga di prova, mai in xargs.txt."""

    def riga(self):
        return (self.a / nv.ARGS_TRY).read_text()

    def pronto(self):
        self.firmware()
        self.passate(1, 2)

    def test_displayport_and_hdmi_from_the_card(self):
        self.pronto()
        for valore, piu, nome in ((0x801, "", "DisplayPort"), (0x101, " nvc_60hz=1", "HDMI")):
            self.uscita_accesa(valore)
            out = self.parla("3", "PREPARA", "0")
            self.assertIn(f"Monitor: {nome}", out)
            self.assertEqual(self.riga(), f"{ARGS} nvc_gpuclient=0{piu}")
            self.assertEqual((self.a / "xargs.txt").read_text(), ARGS)
            self.assertIn(nome, nv.stato(self.disco())["monitor"])
            nv.annulla(self.disco())

    def test_asks_when_not_sure(self):
        self.pronto()
        for risposta, piu in (("1", " nvc_60hz=1"), ("2", ""), ("3", " nvc_60hz=1"), ("", " nvc_60hz=1"), ("9", " nvc_60hz=1")):
            out = self.parla("3", risposta, "PREPARA", "0")
            self.assertIn("HDMI o DisplayPort?", out)
            self.assertEqual(self.riga(), f"{ARGS} nvc_gpuclient=0{piu}", risposta)
            self.assertEqual((self.a / "xargs.txt").read_text(), ARGS)
            nv.annulla(self.disco())

    def test_not_asked_before_the_screen_phases(self):
        self.assertNotIn("DisplayPort", self.parla("3", "PREPARA", "0"))
        self.assertEqual(self.riga(), ARGS + " nvc=0")

    def test_in_the_summary(self):
        self.pronto()
        self.uscita_accesa(0x101)
        self.parla("3", "PREPARA", "0")
        self.caricatore(state=STATO_OK.format("ok", "PASSED").encode())
        out = self.parla("4", "s", "s", "0")
        self.assertIn("Argomenti della fase: nvc_gpuclient=0 nvc_60hz=1", out)
        self.assertIn("Monitor: HDMI", out)


class DiscoInterno(Mondo):
    """L'SSD con macOS 27 dentro il PC, accanto a Windows e all'altro macOS."""

    def setUp(self):
        super().setUp()
        self.interno, self.guid["sdc"] = True, GPT

    def test_only_with_its_name(self):
        out = self.parla("3", "un altro nome", "3", "", "3", "disco prova SDC", "PREPARA", "0")
        self.assertEqual(out.count("Il nome non è lo stesso"), 2)
        self.assertIn("disco INTERNO: Disco prova sdc", out)
        self.assertIn("altri dischi interni (2)", out)
        self.assertIn("Pronta: fase 1", out)
        self.assertTrue((self.a / nv.TRY).exists())
        self.assertEqual({d for d, _ in self.montaggi}, {"/dev/sdc1"})      # Windows e l'altro macOS mai aperti
        self.assertEqual(self.ro, set())            # tornando alla guida tutto è com'era

    def test_firmware_and_undo_go_through_the_same_door(self):
        with nv.protetti() as tutti:
            self.assertTrue(tutti)
            d = self.disco()
            self.rifiuta("non è stato confermato", nv.prepara, d, 1, self.pezzi, MAN)
            self.rifiuta("non è stato confermato", self.firmware)
            self.assertEqual(self.volume, {})
            self.assertTrue(nv.conferma(d, "Disco prova sdc"))
            self.firmware()
            self.assertTrue(nv.togli_firmware(d))
            self.assertEqual(self.ro, {"nvme0n1", "sdb", "sdc"})            # dopo ogni scrittura si richiude
        self.assertTrue(nv.da_confermare(d))        # la conferma vale finché si resta nella voce

    def test_other_code_or_no_code_in_the_manifest(self):
        with nv.protetti():
            self.assertEqual(self.disco()["disco"], "/dev/sdc")
            self.guid["sdc"] = ALTRA_GPT
            self.montaggi.clear()
            t = self.rifiuta("Non trovo il disco", self.disco)
            self.assertIn("Dischi interni non aperti, perché non sono quello della prova: 3", t)
            self.guid["sdc"] = GPT
            self.rifiuta("Non trovo il disco", nv.disco_della_prova, {k: v for k, v in MAN.items() if k != "gpt"})
            self.assertEqual(self.montaggi, [])

    def test_a_disk_that_cannot_be_protected(self):
        self.setro_rotto.add("nvme0n1")
        out = self.parla("3", "0")
        self.assertIn("solo con un disco USB", out)
        self.assertIn("serve un disco USB", out)
        self.assertEqual(self.montaggi, [])

    def test_same_name_as_another_disk(self):
        for altro, nome in (("sdb", "Disco prova sdc"), ("sdc", "")):
            self.modelli = {altro: nome}
            with nv.protetti():
                self.rifiuta("stesso nome di un altro disco", self.disco)
        self.assertEqual(self.montaggi, [])

    def test_changed_after_the_name_was_written(self):
        with nv.protetti():
            d = self.disco()
            nv.conferma(d, d["nome"])
            self.guid["sdc"] = ALTRA_GPT
            self.rifiuta("sono cambiati", nv.prepara, d, 1, self.pezzi, MAN)
            self.guid["sdc"] = GPT
            self.ro.discard("nvme0n1")
            self.rifiuta("sono cambiati", nv.prepara, d, 1, self.pezzi, MAN)
        self.assertFalse((self.a / nv.TRY).exists())
        self.assertFalse(any(w for _, w in self.montaggi))

    def test_another_macos_in_the_same_container(self):
        self.sistemi = ["M27", "Macintosh HD"]
        with nv.protetti():
            self.rifiuta("non c'è solo il macOS 27", self.disco)
            self.sistemi = ["Macintosh HD"]
            self.rifiuta("non c'è solo il macOS 27", self.disco)
            self.sistemi = ["M27"]
            self.assertTrue(self.disco()["interno"])

    def test_the_same_disk_twice(self):
        self.altri = ["sdd"]
        with nv.protetti():
            self.rifiuta("due dischi", self.disco)

    def test_a_disk_already_read_only_stays_so(self):
        self.interno, self.ro = False, {"sdb"}
        with nv.protetti():
            self.assertEqual(self.ro, {"sdb", "nvme0n1"})
        self.assertEqual(self.ro, {"sdb"})


class Registri(Mondo):
    def test_first_phase_then_second(self):
        self.firmware()
        self.prepara()
        self.rifiuta("non è ancora partita", nv.raccogli, self.disco())
        self.caricatore()
        out = self.parla("1", "4", "s", "1", "0")
        self.assertIn("Esito: riuscita", out)
        self.assertEqual({f.name for f in self.a.iterdir()}, {*nv.STABILI, "xkernel", "boot.log", hana.INSTALLED, nv.STATO})
        self.assertTrue((self.prova / "Registri/prova-01-fase1/riassunto.txt").is_file())
        self.assertEqual((self.prova / "Registri/prova-01-fase1/privati/boot-try.log").read_text(), PRESA)
        self.rifiuta("Non c'è una prova da leggere", nv.raccogli, self.disco())
        self.assertIn("Fase 2 di 4", self.parla("3", "", "0"))

    def test_second_phase(self):
        self.firmware()
        self.passate(1)
        self.volume["/private/var/db/nvclean.state"] = STATO_OK.format("ok", "PASSED").encode()      # di una volta prima
        self.prepara(2)
        self.caricatore()
        r = nv.raccogli(self.disco())
        self.assertFalse(r["nuovo"])
        self.assertEqual(nv.giudizio(2, {**r, "scrivania": True, "immagine": None})[0], nv.FALLITA)
        for res, bar, esito in (("gsp-only", "PASSED", nv.RIUSCITA), ("gsp-only", "FAILED", nv.FALLITA), ("running", "PASSED", nv.FALLITA),
                                ("skipped", "", nv.NON_CHIARA), ("failed", "", nv.FALLITA), ("ok", "PASSED", nv.FALLITA)):
            self.volume["/private/var/db/nvclean.state"] = STATO_OK.format(res, bar).encode()
            r = nv.raccogli(self.disco())
            self.assertEqual(nv.giudizio(2, {**r, "scrivania": True, "immagine": None})[0], esito, res)

    def test_the_picture_needs_a_person(self):
        self.firmware()
        self.passate(1, 2)
        self.prepara(3)
        self.caricatore(state=STATO_OK.format("ok", "PASSED").encode())
        r = nv.raccogli(self.disco())
        for im, esito in ((True, nv.RIUSCITA), (False, nv.FALLITA), (None, nv.NON_CHIARA)):
            self.assertEqual(nv.giudizio(3, {**r, "scrivania": True, "immagine": im})[0], esito)
        out = self.parla("4", "s", "s", "0")
        self.assertIn("Schermo acceso: 1920x1080", out)
        for segreto in ("deadbeef", "1234567890123", "0xe0123456"):
            self.assertNotIn(segreto, (self.prova / "Registri/prova-03-fase3/riassunto.txt").read_text(encoding="utf-8"))

    def test_loader_that_refuses_the_test(self):
        self.prepara()
        (self.a / "boot.log").write_text("test boot: \\anathema\\xkc-try.bin NOT used (cannot write the tried copy (ESP full?)), stable\n")
        out = self.parla("4", "s", "s", "0")
        self.assertIn("Esito: non partita", out)
        self.assertFalse((self.a / nv.TRY).exists())
        self.assertEqual(nv.stato(self.disco())["esiti"]["1"], nv.NON_PARTITA)

    def test_not_yet_back_on_the_normal_macos(self):
        self.prepara()
        self.caricatore()
        (self.a / "boot.log").write_text(PRESA + "previous run was a shutdown: powering off\n")       # spento dal menu Apple
        self.assertIn("avvia il macOS normale", self.parla("4", "n", "0"))
        self.assertTrue((self.a / nv.TRIED).exists())

    def test_stick_full_keeps_the_logs_on_the_disk(self):
        self.prepara()
        self.caricatore()
        r = nv.raccogli(self.disco())
        with mock.patch.object(nv, "_scrivi", side_effect=OSError(28, "pieno")):
            self.rifiuta("restano sul disco", nv.salva, self.disco(), r, "x", nv.RIUSCITA)
        self.assertTrue((self.a / "boot-try.log").exists())

    def test_what_the_logs_say_about_the_card_space(self):
        """Le righe di A48 § 4.2, com'è scritte nei sorgenti di NVClean e del caricatore."""
        def parole(stato="", prova="", nuovo=True):
            return "\n".join(nv._in_parole({"grezzi": {"nvclean.state": stato.encode(), "boot-try.log": prova.encode()}, "nuovo": nuovo}))
        for riga in ("01:00.0: BAR1 has no address assigned: leaving the card", "BAR3 reads as address 0: leaving", "BAR1 0xc0000000-0xcfffffff is outside every host bridge window",
                     "BAR3 0xf0000000-0xf1ffffff overlaps PCI configuration space (MCFG)", "BAR1: config registers say 0xc0000000, IOKit 0xd0000000: using",
                     "BARs usable: BAR0 yes, BAR1 NO, BAR3 yes", "nvc_gpu_start: BARs not usable, refused", "Check Above 4G Decoding.",
                     "BAR1 0xc0000000 +256 MB: the root port forwards only 64 MB of it"):
            self.assertIn("(BAR): PROBLEMA", parole(riga), riga)
            self.assertIn("(BAR): non si sa", parole(riga, nuovo=False), riga)
        self.assertIn("(BAR): a posto", parole("pinned:\n BARs usable: BAR0 yes, BAR1 yes, BAR3 yes"))
        self.assertIn("non è completo", parole("host bridge PCI0: no _CRS\nBARs usable: BAR0 yes, BAR1 yes, BAR3 yes"))
        for riga in ("no usable boot screen (no linear", "the boot screen (0xe0000000, 32 bpp) is not in this card's BAR1: not taking it"):
            self.assertIn("Schermata d'avvio: PROBLEMA", parole(riga))
        for riga in ("pci64: graphics card 01:00.0 is above 4 GiB and needs 288 MiB in one piece, largest free piece below 0x1-0x2: does not fit, a -> b", "rebar: stays 8192 MiB"):
            self.assertIn("«Above 4G» c'è ed è accesa", parole(prova=riga))
        bene = parole(prova="pci64: no graphics card above 4 GiB, boot line left alone\nrebar 01:00.0 10de:2184: BAR1 256 MiB, small enough for macOS, left alone\n"
                      f"framebuffer: 1920x1080 stride 1920 at {GTX:#x} (passed to kernel)\n")
        self.assertNotIn("PROBLEMA", bene)
        self.assertNotIn("Above", bene)
        self.assertIn("sulla scheda NVIDIA, giusto", bene)
        self.rx570()
        self.assertIn("PROBLEMA, era sulla scheda AMD Radeon", parole(prova=f"framebuffer: 1x1 stride 1 at {RX:#x} (passed to kernel)"))

    def test_nothing_private_in_a_clean_line(self):
        for r in ("GPU-1a2b3c4d-1111-2222-3333-444455556666", "mac 00:11:22:aa:bb:cc", "at 0xffffff8012345678", "Serial Number: C02ABC",
                  "ip 192.168.1.7", "/Users/tizio/x", "id 0123456789abcdef"):
            p = nv.pulita(r)
            for pezzo in ("1a2b3c4d", "aa:bb", "12345678", "C02ABC", "192.168", "tizio", "0123456789"):
                self.assertNotIn(pezzo, p)
        self.assertEqual(nv.pulita("stage: head 0, 0x1f, link up"), "stage: head 0, 0x1f, link up")


GPU = """nvclean GPU test{}  build e8c5e9b21160  2027-01-03 10:00:00 UTC
RESULT {}
NVIDIA TU116 (10de:2184), 6144 MiB, compute 0xc5c0, copy 0xc5b5

"""
NOMI_GPU = ("open the GPU", "memory", "channel", "semaphore", "copy RAM-RAM", "copy RAM-VRAM-RAM", "compute inline", "compute program", "clean up", "first test again", "fault")


def registro_gpu(tipo="", esito="PASS  9 of 9 steps", passi=9, fermo=("", 0)) -> bytes:
    righe = [f"{n:2} {NOMI_GPU[n - 1]:<18} {fermo[0]}  " if n == fermo[1] else f"{n:2} {NOMI_GPU[n - 1]:<18} -" if fermo[1] and n > fermo[1]
             else f"{n:2} {NOMI_GPU[n - 1]:<18} PASS {1:6} ms  token 0x10001" for n in range(1, passi + 1)]
    return "\n".join(x.ljust(160) for x in (GPU.format(tipo, esito) + "\n".join(righe)).split("\n")).encode()


def registro_metal(male=None, fino="desktop", fine=True) -> bytes:
    """Come lo scrive NVClean/tools/metal/run.sh. male: {parte: «3 passed, 1 failed: nomi»}; fino: l'ultima parte cominciata."""
    t = ["", "Metal on NVK on NVClean, 2027-01-03 10:00:00 UTC, macOS 26C62, as the logged-in user", "driver: 7 ok build e8c5e9b21160", "files: 0123456789ab libanametal.dylib"]
    for p, (_, n) in metal.PARTI.items():
        t += ["", f"===== {p}: RUNNING", "uno: ok   PASS /Users/tizio/x"]
        if p == fino and not fine:
            return "\n".join(t).encode()
        if male and p in male:
            t += [f"===== {p}: FAIL  {male[p]}", "nvclean: NVRM: Xid (PCI:0000:01:00): 31, pid=123, name=tizio, at 0xffffff8012345678"]
        else:
            t.append(f"===== {p}: PASS  {n} passed, 0 failed" + (" (NVIDIA GeForce GTX 1660 (NVK TU116))" if p == "gate" else ""))
    return "\n".join([*t, "", f"RESULT {'FAIL' if male else 'PASS'}", "state    PASS  4 passed, 0 failed"]).encode()


class ProvaDellaScheda(Mondo):
    """Le fasi 5 e 6: nvc_gputest."""

    def setUp(self):
        super().setUp()
        self.firmware()
        self.passate(1, 2, 3, 4)

    def gira(self, fase, gpu):
        self.prepara(fase)
        self.caricatore(state=STATO_OK.format("ok", "PASSED").encode() + b" %d" % len(gpu))
        self.volume["/private/var/db/nvclean.gpu"] = gpu
        r = nv.raccogli(self.disco())
        return r, nv.giudizio(fase, {**r, "scrivania": True, "immagine": True})

    def riga(self):
        return (self.a / nv.ARGS_TRY).read_text().split()[len(ARGS.split()):]

    def test_the_other_sheet_is_announced(self):
        out = self.parla("3", "", "0")
        self.assertIn("foglio su METAL", out)
        self.assertIn("Fase 5 di 7", out)

    def test_passed_then_the_longer_one(self):
        self.prepara(5)
        self.assertEqual(self.riga(), ["nvc_gpuclient=0", "nvc_gputest=1", "nvc_60hz=1"])
        self.assertEqual((self.a / "xwatchdog-try").read_text(), "1200\n")
        self.caricatore(state=STATO_OK.format("ok", "PASSED").encode())
        self.volume["/private/var/db/nvclean.gpu"] = registro_gpu()
        out = self.parla("4", "s", "s", "0")
        self.assertIn("Esito: riuscita", out)
        self.assertIn("Prova della scheda: PASS, 9 passi riusciti su 9", out)
        self.prepara(6)
        self.assertEqual(self.riga(), ["nvc_gpuclient=0", "nvc_gputest=3", "nvc_gputest_fault=1", "nvc_60hz=1"])
        self.caricatore(state=STATO_OK.format("ok", "PASSED").encode() + b" 2")
        self.assertEqual(nv.raccogli(self.disco())["gpu"], {}, "il registro della fase 5 non vale per la 6")
        self.volume["/private/var/db/nvclean.gpu"] = registro_gpu(" (nvc_gputest=3)", "PASS  11 of 11 steps", 11)
        out = self.parla("4", "s", "s", "0")
        self.assertIn("su 11", out)
        self.assertIn("Xid 31 è voluto", out)
        self.assertEqual(nv.prossima(nv.stato(self.disco())), 7)

    def test_wrong_step_stuck_step_and_nothing(self):
        r, (esito, perche) = self.gira(5, registro_gpu("", "FAIL  at step 5 of 9, copy RAM-RAM", 9, ("FAIL", 5)))
        self.assertEqual(esito, nv.FALLITA)
        self.assertIn("passo 5, copy RAM-RAM", perche)
        for gpu, esito in ((registro_gpu("", "PASS  8 of 8 steps", 8), nv.FALLITA), (registro_gpu(" (nvc_gputest=3)", "PASS  11 of 11 steps", 11), nv.FALLITA),
                           (b"", nv.NON_CHIARA), (registro_gpu("", "SKIPPED  the PC went down in this test", 9, ("DIED", 8)), nv.NON_CHIARA),
                           (registro_gpu("", "RUNNING", 9, ("RUNNING", 8)), nv.FALLITA), (registro_gpu("", "RUNNING  starts 40 s after the display came up", 0), nv.FALLITA)):
            self.assertEqual(nv.giudizio(5, {**r, "gpu": nv.campi_gpu(gpu.decode()), "scrivania": True, "immagine": True})[0], esito, gpu[:200])
        self.assertEqual(nv.giudizio(5, {**r, "gpu": nv.campi_gpu(registro_gpu().decode()), "scrivania": True, "immagine": False})[0], nv.FALLITA)

    def test_a_test_that_stopped_the_pc_is_asked_again_by_its_other_name(self):
        """Con nvc_gputest=1 NVClean salterebbe la prova in cui il PC si è fermato; 2 la rifà."""
        self.gira(5, registro_gpu("", "RUNNING", 9, ("RUNNING", 8)))
        self.parla("4", "s", "s", "0")
        self.prepara(5)
        self.assertIn("nvc_gputest=2", self.riga())
        self.assertIn("nvc_gputest=2", nv.stato(self.disco())["argomenti"])
        self.assertEqual(nv.della_fase(6, [nv.RIPETI])[1:], ["nvc_gputest=4", "nvc_gputest_fault=1"])

    def test_closed_until_the_phase_before_passed(self):
        for fatte, no in (((1, 2, 3), 5), ((1, 2, 3, 4), 6), ((1, 2, 3, 4, 5), 7)):
            self.passate(*fatte)
            self.rifiuta("Adesso tocca alla fase", self.prepara, no)


class Metal(Mondo):
    """La fase 7 e i file di Metal nel disco di macOS 27."""
    FILE = {t: b"finto " + t.encode() * 50 for t in (
        "/Library/Anathema/Vulkan/lib/libvulkan.1.4.363.dylib", "/Library/Anathema/Vulkan/lib/libvulkan_nouveau.dylib",
        "/usr/local/share/vulkan/icd.d/anathema_nvk_icd.x86_64.json", "/System/Library/Extensions/AnathemaMetal.bundle/Contents/Info.plist",
        "/System/Library/Extensions/AnathemaMetal.bundle/Contents/MacOS/AnathemaMetal")}
    NUOVE = ("/Library/Anathema", "/Library/Anathema/Vulkan", "/Library/Anathema/Vulkan/lib", "/usr/local/share/vulkan", "/usr/local/share/vulkan/icd.d",
             "/System/Library/Extensions/AnathemaMetal.bundle", "/System/Library/Extensions/AnathemaMetal.bundle/Contents", "/System/Library/Extensions/AnathemaMetal.bundle/Contents/MacOS")

    def setUp(self):
        super().setUp()
        self.firmware()
        self.passate(1, 2, 3, 4, 5, 6)
        c = self.prova / "metal"
        (c / "files").mkdir(parents=True)
        for n, b in (("i", b"installa"), ("m", b"prova"), ("sums", b"x"), ("files/libanametal.dylib", b"lib" * 999)):
            (c / n).write_bytes(b)
        (c / "SHA256").write_text("".join(f"{sha((c / n).read_bytes())}  ./{n}\n" for n in ("files/libanametal.dylib", "i", "m", "sums")))
        self.volume.update({"/Library/altro.txt": b"di macOS", "/System/Library/Extensions/Altro.kext/Contents/Info.plist": b"di macOS", "/usr/local/share/man/x": b"di macOS"})
        self.cartelle |= {"/private/var/root"}

    def foto(self):
        return dict(self.volume), set(self.cartelle), dict(self.collegamenti)

    def installa(self, fino=99, prima=None, link=""):
        """Quello che fa install.sh, fermato dopo «fino» file. prima: file che c'erano già."""
        self.volume.update(prima or {})
        K = metal.K
        self.cartelle |= {K, f"{K}/old"}
        self.volume.update({f"{K}/sums": "".join(f"{sha(b)}  files/x {t}\n" for t, b in self.FILE.items()).encode(), f"{K}/i": b"installa", f"{K}/link": link.encode(),
                            **{f"{K}/old/{t.replace('/', '_')}": b for t, b in (prima or {}).items()}})
        for t, b in list(self.FILE.items())[:fino]:
            self.volume[t] = b
        fatte = [c for c in self.NUOVE if any(t.startswith(c + "/") for t in list(self.FILE)[:fino + 1])]
        self.cartelle |= set(fatte)
        self.volume[f"{K}/dirs"] = "".join(c + "\n" for c in fatte).encode()
        if fino >= len(self.FILE):
            self.collegamenti[metal.COLLEGAMENTO] = metal.NOSTRO
        elif fino:
            self.volume[list(self.FILE)[fino] + ".new"] = b"a met"

    def test_phase_seven(self):
        self.prepara(7)
        self.assertEqual((self.a / nv.ARGS_TRY).read_text(), ARGS + " anametal=1 kernel_stack_pages=8 nvc_clientlog=1 nvc_60hz=1")
        self.assertEqual((self.a / "xwatchdog-try").read_text(), "2700\n")
        self.assertNotIn("nvc_60hz", nv.argomenti(ARGS + " anametal=1 kernel_stack_pages=4", 7))
        self.assertEqual(nv.argomenti(ARGS + " anametal=1 kernel_stack_pages=4", 7), ARGS + " anametal=1 kernel_stack_pages=8 nvc_clientlog=1")
        self.assertEqual(nv.argomenti(ARGS + " anametal=1", 3), ARGS + " nvc_gpuclient=0", "Metal resta spento nelle altre fasi")

    def test_needs_the_whole_folder_and_room(self):
        prima = self.foto(), {f.name for f in self.a.iterdir()}
        (self.prova / "metal/m").write_bytes(b"prov4")
        self.rifiuta("rovinata o copiata a metà", self.prepara, 7)
        (self.prova / "metal/m").unlink()
        self.rifiuta("rovinata o copiata a metà", self.prepara, 7)
        (self.prova / "metal/SHA256").write_text(f"{'0' * 64}  ../../etc/x\n")
        self.rifiuta("rovinata o copiata a metà", self.prepara, 7)
        (self.prova / "metal/SHA256").unlink()
        self.rifiuta("serve la chiavetta con Metal", self.prepara, 7)
        self.assertEqual((self.foto(), {f.name for f in self.a.iterdir()}), prima)

    def test_no_room(self):
        self.libero = nv.MARGINE_APFS
        self.rifiuta("non c'è posto per Metal", self.prepara, 7)

    def test_logs_in_the_summary(self):
        (self.prova / "metal/metal-0101-000000.txt").write_bytes(registro_metal({"state": "1 passed, 3 failed: bootline service files"}))
        self.prepara(7)
        self.caricatore(state=STATO_OK.format("ok", "PASSED").encode())
        r = nv.raccogli(self.disco())
        self.assertEqual(nv.giudizio(7, {**r, "scrivania": True, "immagine": True})[0], nv.NON_CHIARA, "il registro vecchio non conta")
        (self.prova / "metal/metal-0103-101500.txt").write_bytes(registro_metal())
        out = self.parla("4", "s", "s", "0")
        for pezzo in ("Esito: riuscita", "NVIDIA GeForce GTX 1660 (NVK TU116), macOS 26C62", "render, disegno: riuscita, 54 su 54", "150 prove riuscite su 150", "(Xid): nessuno"):
            self.assertIn(pezzo, out)
        c = self.prova / "Registri/prova-07-fase7"
        self.assertEqual((c / "privati/metal-0103-101500.txt").read_bytes(), registro_metal())
        self.assertFalse((c / "privati/metal-0101-000000.txt").exists())

    def test_wrong_stopped_and_written_in_macos(self):
        self.prepara(7)
        self.caricatore(state=STATO_OK.format("ok", "PASSED").encode())
        self.volume["/private/var/root/metal-0103-101500.txt"] = registro_metal({"render": "52 passed, 2 failed: tex linked; STOPPED: tex: the card reported an error (Xid)"})
        r = nv.raccogli(self.disco())
        esito, perche = nv.giudizio(7, {**r, "scrivania": True, "immagine": True})
        testo = nv.riassunto(r, esito, perche, [], True, True)
        self.assertEqual(esito, nv.FALLITA)
        self.assertIn("render, disegno: NON RIUSCITA, 52 su 54 (sbagliate: tex linked)", testo)
        self.assertIn("(Xid): 31", testo)
        for segreto in ("tizio", "12345678", "pid"):
            self.assertNotIn(segreto, testo)
        fermo = metal.leggi({"a": registro_metal(), "b": registro_metal(fino="render", fine=False)})
        self.assertEqual((fermo["morta"], metal.giudizio(fermo)[0]), ("render", nv.FALLITA))
        self.assertIn("«disegno»", metal.giudizio(fermo)[1])
        self.assertEqual(metal.giudizio(metal.leggi({"a": registro_metal(fino="render", fine=False), "b": registro_metal()}))[0], nv.RIUSCITA)
        solo = metal.leggi({"a": b"\n===== state: RUNNING\n===== state: PASS  4 passed, 0 failed\nRESULT PASS\n"})
        self.assertEqual(metal.giudizio(solo)[0], nv.NON_CHIARA)

    def test_taken_back_from_the_stick(self):
        for fino in (*range(len(self.FILE)), 99):
            with self.subTest(fino=fino):
                prima = self.foto()
                self.installa(fino)
                self.assertEqual(metal.stato(self.disco()), "sì" if fino == 99 else "a metà")
                self.assertEqual(metal.togli(self.disco()), [])
                self.assertEqual(self.foto(), prima)
        self.assertIsNone(metal.togli(self.disco()))
        self.assertEqual(metal.stato(self.disco()), "no")

    def test_what_was_there_before_comes_back(self):
        vecchi = {t: b"vecchio " + t.encode() for t in list(self.FILE)[:2]}
        self.installa(prima=vecchi)
        self.volume.update({f"{metal.K}/dirs": b"/usr/local/share/vulkan\n/usr/local/share/vulkan/icd.d\n"})
        self.assertEqual(metal.togli(self.disco()), [])
        self.assertEqual({t: self.volume.get(t) for t in self.FILE}, {**dict.fromkeys(self.FILE), **vecchi})
        self.assertIn("/Library/Anathema/Vulkan/lib", self.cartelle)
        self.assertNotIn("/usr/local/share/vulkan", self.cartelle)

    def test_changed_by_somebody_else(self):
        self.installa()
        mio = "/usr/local/share/vulkan/icd.d/anathema_nvk_icd.x86_64.json"
        self.volume[mio] = b"cambiato dopo"
        self.assertEqual(metal.stato(self.disco()), "cambiati")
        out = self.parla("5", "TOGLI", "n", "s", "0")
        self.assertIn("Tolti, tranne questi", out)
        self.assertEqual(self.volume[mio], b"cambiato dopo")
        self.assertFalse([p for p in self.volume if p.startswith((metal.K, "/Library/Anathema", "/System/Library/Extensions/AnathemaMetal"))])

    def test_interrupted_before_and_after_the_work(self):
        prima = self.foto()
        self.cartelle |= {metal.K, f"{metal.K}/part"}                # ucciso mentre faceva le copie: niente era cambiato
        self.volume[f"{metal.K}/sums"] = b"a met"
        self.assertEqual(metal.stato(self.disco()), "a metà")
        self.assertEqual(metal.togli(self.disco()), [])
        self.assertEqual(self.foto(), prima)
        self.cartelle |= {metal.K, f"{metal.K}/old"}                 # ucciso mentre cancellava la sua cartella, a lavoro finito
        self.assertEqual(metal.togli(self.disco()), [])
        self.assertEqual(self.foto(), prima)

    def test_refuses_and_changes_nothing(self):
        self.installa()
        prima = self.foto()
        self.pulito = False
        self.rifiuta("non è stato spento bene", metal.togli, self.disco())
        self.pulito, self.edit_rotto = True, True
        self.rifiuta("rimasto com'era", metal.togli, self.disco())
        self.edit_rotto = False
        for brutto in (f"{'0' * 64}  files/x /System/Library/CoreServices/boot.efi\n", f"{'0' * 64}  files/x /Library/Anathema/Vulkan/../../x\n", "x\n"):
            self.volume[f"{metal.K}/sums"] = brutto.encode()
            self.rifiuta("non è quello che mi aspetto", metal.togli, self.disco())
        self.volume[f"{metal.K}/sums"] = prima[0][f"{metal.K}/sums"]
        self.volume[f"{metal.K}/link"] = b"libvulkan.altro.dylib\n"
        self.rifiuta("un altro Vulkan", metal.togli, self.disco())
        self.volume[f"{metal.K}/link"] = b""
        self.assertEqual(self.foto(), prima)


if __name__ == "__main__":
    unittest.main()
