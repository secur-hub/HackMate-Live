"""hml-salva-vbios: la VBIOS di una scheda AMD salvata solo cifrata, nella cartella indicata, senza rete.

Un /sys finto con tre schede AMD finte e ROM scritte da zero (solo intestazioni: 0x55AA, PCIR, «ATOM», un numero di parte
inventato): nessun byte di una VBIOS vera.
  0000:01:00.0  1002:67DF rev E7 (come una RX 580): file rom leggibile
  0000:02:00.0  1002:67DF rev EF (come una RX 570): senza file rom, la VBIOS solo nella tabella VFCT finta
  0000:03:00.0  1002:6FDF rev EF (come una 2048SP): rom con somma sbagliata, copia di amdgpu in debugfs
"""
import hashlib
import os
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "rootfs-overlay/usr/local/bin/hml-salva-vbios"
INFO = ROOT / "rootfs-overlay/usr/local/lib/hackmate-live/vbios-info.py"
KEY = "chiave-di-prova-finta-123"


def rom(dev: int, somma_giusta: bool = True) -> bytes:
    leg = bytearray(0x76 * 512)                    # prima immagine, x86
    leg[0:3] = b"\x55\xaa\x76"
    leg[3] = 0xCB
    struct.pack_into("<H", leg, 0x18, 0x180)       # puntatore alla PCIR
    struct.pack_into("<H", leg, 0x48, 0x200)       # puntatore all'intestazione ATOM
    leg[0x80:0x8F] = b"113-FINTO-PROVA"
    p = 0x180
    leg[p:p + 4] = b"PCIR"
    struct.pack_into("<HHHHBBBBHHBB", leg, p + 4, 0x1002, dev, 0, 0x18, 0, 0, 0, 3, 0x76, 1, 0, 0)
    leg[0x204:0x208] = b"ATOM"
    leg[-1] = (-sum(leg[:-1])) & 0xFF
    if not somma_giusta:
        leg[-1] ^= 0x5A
    efi = bytearray(0x40 * 512)                    # seconda immagine, EFI, ultima
    efi[0:2] = b"\x55\xaa"
    struct.pack_into("<H", efi, 0x18, 0x40)
    efi[0x40:0x44] = b"PCIR"
    struct.pack_into("<HHHHBBBBHHBB", efi, 0x44, 0x1002, dev, 0, 0x18, 0, 0, 0, 3, 0x40, 1, 3, 0x80)
    r = bytes(leg + efi)
    return r + b"\xff" * (0x20000 - len(r))


@unittest.skipUnless(shutil.which("openssl") and shutil.which("sh"), "serve openssl")
class SalvaVbios(unittest.TestCase):
    def setUp(self):
        self.w = Path(tempfile.mkdtemp(prefix="hml-vbios-"))
        self.addCleanup(shutil.rmtree, self.w, True)
        self.card("0000:01:00.0", 0x67DF, 0xE7, 0x1DA2, 0xE366, rom(0x67DF))
        self.card("0000:02:00.0", 0x67DF, 0xEF, 0x1458, 0x22FC)
        self.card("0000:03:00.0", 0x6FDF, 0xEF, 0x1682, 0x9570, rom(0x6FDF, somma_giusta=False))
        intel = self.w / "sys/bus/pci/devices/0000:00:02.0"
        intel.mkdir(parents=True)
        for n, v in (("vendor", "0x8086"), ("device", "0x1912"), ("class", "0x030000")):
            (intel / n).write_text(v + "\n")
        img = rom(0x67DF)[:0x76 * 512 + 0x40 * 512]
        h = struct.pack("<IIIHHHHII", 2, 0, 0, 0x1002, 0x67DF, 0x1458, 0x22FC, 0xEF, len(img))
        corpo = bytearray(0x4C) + h + img
        corpo[0:4] = b"VFCT"
        struct.pack_into("<I", corpo, 4, len(corpo))
        struct.pack_into("<I", corpo, 0x34, 0x4C)
        (self.w / "sys/firmware/acpi/tables").mkdir(parents=True)
        (self.w / "sys/firmware/acpi/tables/VFCT").write_bytes(bytes(corpo))
        (self.w / "dbg/dri/1").mkdir(parents=True)
        (self.w / "dbg/dri/1/name").write_text("amdgpu dev=0000:03:00.0 unique=0000:03:00.0\n")
        (self.w / "dbg/dri/1/amdgpu_vbios").write_bytes(rom(0x6FDF)[:0x76 * 512 + 0x40 * 512])

    def card(self, bdf, dev, rev, ssv, ssd, r=None):
        d = self.w / "sys/bus/pci/devices" / bdf
        d.mkdir(parents=True)
        for n, v in (("vendor", "0x1002"), ("device", "0x%04x" % dev), ("class", "0x030000"),
                     ("revision", "0x%02x" % rev), ("subsystem_vendor", "0x%04x" % ssv),
                     ("subsystem_device", "0x%04x" % ssd)):
            (d / n).write_text(v + "\n")
        if r is not None:
            (d / "rom").write_bytes(r)

    def run_tool(self, *args, key=KEY):
        env = dict(os.environ, HML_SYSFS=str(self.w / "sys"), HML_DEBUGFS=str(self.w / "dbg"),
                   HML_VBIOS_INFO=str(INFO), HML_CHIAVE=key)
        return subprocess.run(["sh", str(TOOL), *args], env=env, stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, encoding="utf-8")

    @staticmethod
    def decrypt(path: Path, key: str) -> subprocess.CompletedProcess:
        return subprocess.run(["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-pass",
                               "env:HML_CHIAVE", "-in", str(path)], env=dict(os.environ, HML_CHIAVE=key),
                              capture_output=True)

    def test_no_folder_no_save(self):
        out = self.run_tool()
        self.assertEqual(out.returncode, 2)
        self.assertIn("indica con -o", out.stdout)

    def test_short_key_refused(self):
        out = self.run_tool("-o", str(self.w / "out"), key="corta")
        self.assertEqual(out.returncode, 2)
        self.assertIn("troppo corta", out.stdout)
        self.assertFalse(list((self.w / "out").glob("*")))

    def test_every_card_saved_encrypted(self):
        shm = set(os.listdir("/dev/shm")) if os.path.isdir("/dev/shm") else set()
        out = self.run_tool("-o", str(self.w / "out"))
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        names = sorted(p.name for p in (self.w / "out").iterdir())
        self.assertEqual(names, ["PERSONALE-cifrato-vbios-1002-67df-e7-1da2-e366-rom.rom.aes",
                                 "PERSONALE-cifrato-vbios-1002-67df-ef-1458-22fc-vfct.rom.aes",
                                 "PERSONALE-cifrato-vbios-1002-6fdf-ef-1682-9570-rom.rom.aes"])
        self.assertNotIn("1912", out.stdout, "the Intel graphics is skipped")
        self.assertIn("la accetta", out.stdout)
        self.assertIn("la RIFIUTA", out.stdout)
        self.assertIn("113-FINTO-PROVA", out.stdout)
        self.assertIn("non pubblicarlo", out.stdout)
        for p in (self.w / "out").iterdir():
            self.assertNotIn(b"ATOM", p.read_bytes(), "nothing in clear in the output folder")
        if shm:
            self.assertFalse({n for n in os.listdir("/dev/shm") if n.startswith("hml-vbios")} - shm)
        first = self.w / "out" / names[0]
        clear = self.decrypt(first, KEY)
        self.assertEqual(clear.returncode, 0)
        self.assertEqual(hashlib.sha256(clear.stdout).hexdigest(),
                         hashlib.sha256((self.w / "sys/bus/pci/devices/0000:01:00.0/rom").read_bytes()).hexdigest())
        self.assertNotEqual(self.decrypt(first, "chiave-sbagliata-456789").returncode, 0)

    def test_one_card_from_debugfs(self):
        out = self.run_tool("-o", str(self.w / "out2"), "-f", "debugfs", "0000:03:00.0")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertTrue((self.w / "out2/PERSONALE-cifrato-vbios-1002-6fdf-ef-1682-9570-debugfs.rom.aes").is_file())
        self.assertIn("la accetta", out.stdout)
        self.assertNotIn("ATTENZIONE", out.stdout)

    def test_no_network_in_the_tool(self):
        text = TOOL.read_text(encoding="utf-8")
        for word in ("curl", "wget", "http://", "https://", "scp ", "ssh ", "apk "):
            self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
