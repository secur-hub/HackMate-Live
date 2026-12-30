"""macOS 27 accanto agli altri sistemi (anathema/accanto.py e le funzioni accanto_* di costruisci-in-alpine.sh).

Dischi finti in file (sgdisk, mtools, qemu-img veri): un disco con Windows (EFI, riservata, NTFS, ripristino) e spazio
libero, uno con un altro macOS (APFS) e spazio, uno con Linux dove si cancella una partizione, uno con una EFI piccola e
piena, uno senza EFI, uno MBR. Il «disco costruito» è un qcow2 fatto come quello del passo 82 (p1 EFI, p2 APFS con un
contenitore finto). Si controlla che le partizioni nuove siano dove devono, che il contenitore sia copiato byte per byte,
che il caricatore stia in \\anathema\\ senza toccare \\EFI\\Microsoft e \\EFI\\BOOT, e che le altre partizioni siano identiche
byte per byte.
"""
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

LIB = Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path.insert(0, str(LIB))
sys.path.insert(0, str(LIB / "anathema"))
import accanto  # noqa: E402

accanto.BLOCCO = False               # le prove di prima; quelle del blocco (class Blocco) lo riaccendono

SCRIPT = LIB / "anathema/costruisci-in-alpine.sh"
MIB = 2**20
SERVE = ("sgdisk", "sfdisk", "qemu-img", "mcopy", "mdir", "mdeltree", "mkfs.vfat")
MANCA = [t for t in SERVE if not shutil.which(t)]
M27_UUID = "11111111-2222-4333-8444-555555555555"
CONTENITORE = 24 * MIB


def funzioni() -> str:
    """Le funzioni accanto_*, prese dallo script così come sono."""
    text = SCRIPT.read_text(encoding="utf-8")
    start = text.index("# Accanto agli altri sistemi (HML_DOVE")
    end = text.index("\n}\n", text.index("accanto_voce() {")) + 3
    return text[start:end]


def sh(*args, **kw):
    return subprocess.run(list(args), capture_output=True, text=True, check=True, **kw)


def sgdisk(img, *args):
    return sh("sgdisk", *args, str(img))


def riempi(img: Path, inizio: int, fine: int, seme: str) -> None:
    """Byte diversi in ogni partizione (pseudocasuali da un seme): così si vede se qualcuno li tocca."""
    n = (fine - inizio + 1) * 512
    blocco = hashlib.sha256(seme.encode()).digest() * (MIB // 32)
    with open(img, "r+b") as f:
        f.seek(inizio * 512)
        while n > 0:
            f.write(blocco[:min(n, len(blocco))])
            n -= len(blocco)


def impronta_zona(img: Path, inizio: int, fine: int) -> str:
    h = hashlib.sha256()
    with open(img, "rb") as f:
        f.seek(inizio * 512)
        n = (fine - inizio + 1) * 512
        while n > 0:
            b = f.read(min(n, MIB))
            h.update(b)
            n -= len(b)
    return h.hexdigest()


def fat(img: Path, inizio: int, fine: int, file: dict) -> None:
    """Una partizione FAT32 con dei file, fatta a parte e messa al suo posto."""
    t = img.with_suffix(".fat")
    if t.exists():
        t.unlink()
    with open(t, "wb") as f:
        f.truncate((fine - inizio + 1) * 512)
    sh("mkfs.vfat", "-F", "32", "-S", "512", "-s", "1", str(t))
    env = dict(os.environ, MTOOLS_SKIP_CHECK="1")
    for nome, dati in file.items():
        parti = nome.split("/")
        for i in range(1, len(parti)):
            subprocess.run(["mmd", "-i", str(t), "::/" + "/".join(parti[:i])], env=env, capture_output=True)
        subprocess.run(["mcopy", "-o", "-i", str(t), "-", "::/" + nome], input=dati, env=env, check=True)
    with open(t, "rb") as src, open(img, "r+b") as dst:
        dst.seek(inizio * 512)
        shutil.copyfileobj(src, dst)
    t.unlink()


def leggi_fat(img: Path, inizio: int, nome: str):
    r = subprocess.run(["mcopy", "-n", "-i", f"{img}@@{inizio * 512}", "::/" + nome, "-"], capture_output=True,
                       env=dict(os.environ, MTOOLS_SKIP_CHECK="1"))
    return r.stdout if r.returncode == 0 else None


def disco(img: Path, mib: int, parti: list) -> dict:
    """parti: [(numero, inizio, fine, codice sgdisk, nome)]. Ritorna le zone per i controlli."""
    with open(img, "wb") as f:
        f.truncate(mib * MIB)
    args = ["-o"]
    for n, a, b, t, nome in parti:
        args += ["-n", f"{n}:{a}:{b}", "-t", f"{n}:{t}", "-c", f"{n}:{nome}"]
    sgdisk(img, *args)
    return {n: (a, b) for n, a, b, _t, _n in parti}


def costruito(cartella: Path) -> tuple[Path, bytes]:
    """Il disco del passo 82 in piccolo: p1 EFI a LBA 40, p2 APFS con un contenitore finto di 24 MiB."""
    raw = cartella / "costruito.raw"
    with open(raw, "wb") as f:
        f.truncate(64 * MIB)
    sgdisk(raw, "-o", "-n", "1:40:16423", "-t", "1:EF00", "-n", "2:16424:0", "-t", "2:AF0A")
    inizio = int(re.search(r"First sector: (\d+)", sgdisk(raw, "-i", "2").stdout).group(1))
    sb = bytearray(4096)
    sb[32:36] = b"NXSB"
    struct.pack_into("<IQ", sb, 36, 4096, CONTENITORE // 4096)
    corpo = bytes(sb) + hashlib.sha512(b"contenitore").digest() * ((CONTENITORE - 4096) // 64)
    with open(raw, "r+b") as f:
        f.seek(inizio * 512)
        f.write(corpo)
        f.write(b"OLTRE" * 1000)          # dopo il contenitore: non deve essere copiato
    q = cartella / "costruito.qcow2"
    sh("qemu-img", "convert", "-q", "-f", "raw", "-O", "qcow2", str(raw), str(q))
    raw.unlink()
    return q, corpo


def file_caricatore(cartella: Path) -> Path:
    """I file della EFI della chiavetta (quelli che «scrivi» copia), in piccolo."""
    esp = cartella / "esp"
    (esp / "EFI/BOOT").mkdir(parents=True)
    (esp / "anathema").mkdir()
    (esp / "EFI/BOOT/BOOTX64.EFI").write_bytes(b"MZ caricatore di anathema" * 100)
    (esp / "anathema/xkernel").write_bytes(b"kernel" * 50000)
    (esp / "anathema/xargs.txt").write_text(f"-v rd=uuid boot-uuid={M27_UUID} serial=3")
    return esp


@unittest.skipIf(MANCA, f"mancano {', '.join(MANCA)}")
class Attrezzi(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hml-accanto-"))
        self.w = self.tmp / "w"
        (self.w / "m27").mkdir(parents=True)
        (self.w / "m27/target_uuid").write_text(M27_UUID.upper())
        self.qcow, self.corpo = costruito(self.tmp)
        self.esp = file_caricatore(self.tmp)
        self.img = self.tmp / "disco.img"
        self.qui = self.tmp / "qui"
        self.copia_accanto(False)

    def copia_accanto(self, blocco: bool) -> None:
        self.qui.mkdir(exist_ok=True)
        text = (LIB / "anathema/accanto.py").read_text(encoding="utf-8")
        self.assertEqual(text.count("\nBLOCCO = True "), 1)
        (self.qui / "accanto.py").write_text(text if blocco else text.replace("\nBLOCCO = True ", "\nBLOCCO = False "), encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def scrivi(self, ambiente: dict, attesa: int = 0) -> subprocess.CompletedProcess:
        """Gli stessi passi della fase «scrivi» accanto agli altri sistemi, con le funzioni dello script."""
        prog = funzioni() + f"""
set -u
ACC_QUI={self.qui}
accanto_prepara "$DISCO" "$COSTRUITO" "$ESPDIR" || exit 11
accanto_variabili "$ESPDIR" || exit 12
accanto_tabella "$DISCO" "$W/tabelle/prima.gpt" || exit 13
accanto_partizioni "$DISCO" || exit 14
accanto_copia "$DISCO" "$COSTRUITO" || exit 15
accanto_esp "$DISCO" "$ESPDIR" || exit 16
printf 'ESP_OFF=%s\\nM27_PARTE=%s\\nESP_N=%s\\nCARICATORE=%s\\nLIBERO=%s\\n' "$ESP_OFF" "$M27_PARTE" "$ESP_N" "$CARICATORE" "$ACC_LIBERO_DOPO" >"$W/esito"
"""
        env = dict(os.environ, W=str(self.w), DISCO=str(self.img), COSTRUITO=str(self.qcow), ESPDIR=str(self.esp),
                   HML_ESP_NUOVA_MIB="40", **ambiente)
        env.setdefault("HML_DOVE_TABELLA", accanto.impronta(accanto.leggi_tabella(str(self.img))))
        r = subprocess.run(["bash", "-c", prog], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, attesa, r.stdout + r.stderr)
        return r

    def esito(self) -> dict:
        return dict(r.split("=", 1) for r in (self.w / "esito").read_text().splitlines())

    def zone(self, zone: dict) -> dict:
        return {n: impronta_zona(self.img, a, b) for n, (a, b) in zone.items()}

    def tabella(self) -> dict:
        return {p["n"]: p for p in accanto.leggi_tabella(str(self.img))["parti"]}

    def controlla_macos(self, n: int, inizio: int) -> None:
        p = self.tabella()[n]
        self.assertEqual(p["tipo"], accanto.GPT_APFS)
        self.assertEqual(p["nome"], "macOS 27")
        self.assertEqual(p["inizio"], inizio)
        self.assertEqual((p["fine"] - p["inizio"] + 1) * 512, CONTENITORE)
        self.assertEqual(impronta_zona(self.img, p["inizio"], p["fine"]), hashlib.sha256(self.corpo).hexdigest())


@unittest.skipIf(MANCA, f"mancano {', '.join(MANCA)}")
class AccantoDisco(Attrezzi):
    def test_windows_spazio_libero(self):
        zone = disco(self.img, 256, [(1, 2048, 83967, "EF00", "EFI system partition"),
                                     (2, 83968, 116735, "0C01", "Microsoft reserved"),
                                     (3, 116736, 239615, "0700", "Basic data partition"),
                                     (4, 239616, 260095, "2700", "Recovery")])
        ms = b"bootmgfw di Windows" * 500
        fat(self.img, 2048, 83967, {"EFI/Microsoft/Boot/bootmgfw.efi": ms, "EFI/BOOT/BOOTX64.EFI": b"fallback di Windows"})
        for n in (2, 3, 4):
            riempi(self.img, *zone[n], f"windows-{n}")
        prima = self.zone({n: zone[n] for n in (2, 3, 4)})
        tab_prima = self.tabella()
        libero = accanto.spazi_liberi(accanto.leggi_tabella(str(self.img)))
        self.assertEqual(len(libero), 1)
        a, b = libero[0]
        self.scrivi({"HML_DOVE": "libero", "HML_DOVE_INIZIO": str(a), "HML_DOVE_FINE": str(b)})
        e = self.esito()
        self.assertEqual((e["M27_PARTE"], e["ESP_N"], e["ESP_OFF"]), ("5", "1", str(2048 * 512)))
        self.assertEqual(e["CARICATORE"], "\\anathema\\BOOTX64.EFI")
        self.controlla_macos(5, a)
        self.assertEqual(int(e["LIBERO"]), b - (a + CONTENITORE // 512 - 1))
        # le altre: identiche byte per byte, e anche le loro voci nella tabella
        self.assertEqual(self.zone({n: zone[n] for n in (2, 3, 4)}), prima)
        dopo = self.tabella()
        for n in (1, 2, 3, 4):
            self.assertEqual(dopo[n], tab_prima[n])
        # nella EFI: Windows com'era, il caricatore in \anathema\, niente sopra \EFI\BOOT
        self.assertEqual(leggi_fat(self.img, 2048, "EFI/Microsoft/Boot/bootmgfw.efi"), ms)
        self.assertEqual(leggi_fat(self.img, 2048, "EFI/BOOT/BOOTX64.EFI"), b"fallback di Windows")
        self.assertEqual(leggi_fat(self.img, 2048, "anathema/BOOTX64.EFI"), b"MZ caricatore di anathema" * 100)
        self.assertIn(M27_UUID.encode(), leggi_fat(self.img, 2048, "anathema/xargs.txt"))
        # la copia della tabella rimette il disco com'era
        copia = self.w / "tabelle/prima.gpt"
        self.assertTrue(copia.is_file())
        sgdisk(self.img, f"--load-backup={copia}")
        self.assertEqual(self.tabella(), tab_prima)

    def test_macos_spazio_libero(self):
        zone = disco(self.img, 256, [(1, 2048, 83967, "EF00", "EFI"), (2, 83968, 247807, "AF0A", "Macintosh HD")])
        fat(self.img, 2048, 83967, {"EFI/OC/OpenCore.efi": b"opencore", "EFI/BOOT/BOOTX64.EFI": b"opencore boot"})
        riempi(self.img, *zone[2], "macos-altro")
        prima = self.zone({2: zone[2]})
        a, b = accanto.spazi_liberi(accanto.leggi_tabella(str(self.img)))[0]
        self.scrivi({"HML_DOVE": "libero", "HML_DOVE_INIZIO": str(a), "HML_DOVE_FINE": str(b)})
        self.assertEqual(self.esito()["M27_PARTE"], "3")       # mai la 2, che è l'altro macOS
        self.controlla_macos(3, a)
        self.assertEqual(self.zone({2: zone[2]}), prima)
        self.assertEqual(leggi_fat(self.img, 2048, "EFI/OC/OpenCore.efi"), b"opencore")
        self.assertEqual(leggi_fat(self.img, 2048, "EFI/BOOT/BOOTX64.EFI"), b"opencore boot")

    def test_linux_una_partizione(self):
        zone = disco(self.img, 256, [(1, 2048, 83967, "EF00", "EFI"), (2, 83968, 186367, "8300", "radice"),
                                     (3, 186368, 344063, "8300", "dati"), (4, 344064, 485375, "8300", "home")])
        fat(self.img, 2048, 83967, {"EFI/ubuntu/grubx64.efi": b"grub", "EFI/ubuntu/shimx64.efi": b"shim"})
        for n in (2, 3, 4):
            riempi(self.img, *zone[n], f"linux-{n}")
        prima = self.zone({2: zone[2], 4: zone[4]})
        self.scrivi({"HML_DOVE": "partizione", "HML_DOVE_PARTE": "3"})
        e = self.esito()
        self.assertEqual(e["M27_PARTE"], "3")                   # prende il numero della partizione cancellata
        self.controlla_macos(3, 186368)
        self.assertEqual(int(e["LIBERO"]), 344063 - (186368 + CONTENITORE // 512 - 1))
        self.assertEqual(self.zone({2: zone[2], 4: zone[4]}), prima)
        self.assertEqual(leggi_fat(self.img, 2048, "EFI/ubuntu/grubx64.efi"), b"grub")
        # lo spazio avanzato della partizione cancellata resta libero subito dopo macOS: lì si allargherà
        self.assertEqual(len([s for s in accanto.spazi_liberi(accanto.leggi_tabella(str(self.img)))
                              if s[0] > 186368 and s[1] == 344063]), 1)

    def test_efi_piccola_se_ne_fa_una_nuova(self):
        zone = disco(self.img, 256, [(1, 2048, 71679, "EF00", "EFI"), (2, 71680, 174079, "0700", "Windows")])
        # 34 MiB, quasi pieni: il caricatore non ci sta
        fat(self.img, 2048, 71679, {"EFI/Microsoft/Boot/bootmgfw.efi": b"w", "riempi.bin": b"\0" * (33 * MIB)})
        riempi(self.img, *zone[2], "win")
        prima = self.zone({1: zone[1], 2: zone[2]})
        a, b = accanto.spazi_liberi(accanto.leggi_tabella(str(self.img)))[0]
        r = self.scrivi({"HML_DOVE": "libero", "HML_DOVE_INIZIO": str(a), "HML_DOVE_FINE": str(b)})
        self.assertIn("se ne fa una nuova", r.stdout + r.stderr)
        e = self.esito()
        self.assertEqual((e["ESP_N"], e["M27_PARTE"]), ("4", "3"))
        t = self.tabella()
        self.assertEqual(t[4]["tipo"], accanto.GPT_EFI)
        self.assertEqual(t[4]["inizio"], a)
        self.assertEqual((t[4]["fine"] - t[4]["inizio"] + 1) * 512, 40 * MIB)
        self.controlla_macos(3, t[4]["fine"] + 1)
        # sul disco c'era già una EFI: niente \EFI\BOOT nella nuova, il caricatore in \anathema\
        self.assertEqual(e["CARICATORE"], "\\anathema\\BOOTX64.EFI")
        self.assertIsNone(leggi_fat(self.img, t[4]["inizio"], "EFI/BOOT/BOOTX64.EFI"))
        self.assertIsNotNone(leggi_fat(self.img, t[4]["inizio"], "anathema/xkernel"))
        self.assertEqual(self.zone({1: zone[1], 2: zone[2]}), prima)     # la EFI piccola non è stata toccata

    def test_disco_dati_senza_efi(self):
        zone = disco(self.img, 256, [(1, 2048, 104447, "0700", "dati")])
        riempi(self.img, *zone[1], "dati")
        prima = self.zone(zone)
        a, b = accanto.spazi_liberi(accanto.leggi_tabella(str(self.img)))[0]
        self.scrivi({"HML_DOVE": "libero", "HML_DOVE_INIZIO": str(a), "HML_DOVE_FINE": str(b)})
        e = self.esito()
        self.assertEqual(e["CARICATORE"], "\\EFI\\BOOT\\BOOTX64.EFI")    # l'unica EFI del disco: anche \EFI\BOOT
        t = self.tabella()
        self.assertIsNotNone(leggi_fat(self.img, t[int(e["ESP_N"])]["inizio"], "EFI/BOOT/BOOTX64.EFI"))
        self.assertEqual(self.zone(zone), prima)

    def test_mbr_non_si_puo(self):
        with open(self.img, "wb") as f:
            f.truncate(256 * MIB)
        subprocess.run(["sfdisk", "-q", str(self.img)], input="label: dos\n2048,100M,7\n", text=True, check=True,
                       capture_output=True)
        prima = impronta_zona(self.img, 0, 256 * 2048 - 1)
        tab = accanto.leggi_tabella(str(self.img))
        self.assertEqual(tab["tipo"], "mbr")
        self.assertEqual(accanto.spazi_liberi(tab), [])
        r = self.scrivi({"HML_DOVE": "libero", "HML_DOVE_INIZIO": "206848", "HML_DOVE_FINE": "524287"}, attesa=11)
        self.assertIn("GPT", r.stderr + r.stdout)
        self.assertEqual(impronta_zona(self.img, 0, 256 * 2048 - 1), prima)

    def test_tabella_cambiata_non_scrive(self):
        disco(self.img, 256, [(1, 2048, 83967, "EF00", "EFI"), (2, 83968, 116735, "0700", "Windows")])
        fat(self.img, 2048, 83967, {"EFI/Microsoft/Boot/bootmgfw.efi": b"w"})
        prima = impronta_zona(self.img, 0, 256 * 2048 - 1)
        r = self.scrivi({"HML_DOVE": "libero", "HML_DOVE_INIZIO": "116736", "HML_DOVE_FINE": "524254",
                         "HML_DOVE_TABELLA": "0123456789abcdef"}, attesa=11)
        self.assertIn("non è più quella vista nella guida", r.stderr + r.stdout)
        self.assertEqual(impronta_zona(self.img, 0, 256 * 2048 - 1), prima)

    def test_spazio_troppo_piccolo_e_efi_altrui(self):
        disco(self.img, 256, [(1, 2048, 83967, "EF00", "EFI"), (2, 83968, 471039, "0700", "Windows")])
        # un altro macOS 27 ha già il suo caricatore in questa EFI: non lo si tocca, serve una EFI nuova
        fat(self.img, 2048, 83967, {"anathema/xargs.txt": b"boot-uuid=99999999-2222-4333-8444-555555555555",
                                    "anathema/xkernel": b"k"})
        prima = impronta_zona(self.img, 0, 256 * 2048 - 1)
        a, b = accanto.spazi_liberi(accanto.leggi_tabella(str(self.img)))[0]
        r = self.scrivi({"HML_DOVE": "libero", "HML_DOVE_INIZIO": str(a), "HML_DOVE_FINE": str(b)}, attesa=11)
        self.assertIn("troppo piccolo", r.stderr + r.stdout)
        self.assertIn("un altro macOS 27", r.stderr + r.stdout)
        self.assertEqual(impronta_zona(self.img, 0, 256 * 2048 - 1), prima)

    def test_reinstallazione_stessa_efi(self):
        """Lo stesso macOS 27 riscritto: il suo \\anathema\\ di prima si sostituisce, senza file vecchi."""
        disco(self.img, 256, [(1, 2048, 83967, "EF00", "EFI"), (2, 83968, 116735, "0700", "Windows")])
        fat(self.img, 2048, 83967, {"anathema/xargs.txt": f"boot-uuid={M27_UUID}".encode(), "anathema/vecchio.txt": b"x",
                                    "EFI/Microsoft/Boot/bootmgfw.efi": b"w"})
        a, b = accanto.spazi_liberi(accanto.leggi_tabella(str(self.img)))[0]
        self.scrivi({"HML_DOVE": "libero", "HML_DOVE_INIZIO": str(a), "HML_DOVE_FINE": str(b)})
        self.assertEqual(self.esito()["ESP_N"], "1")
        self.assertIsNone(leggi_fat(self.img, 2048, "anathema/vecchio.txt"))
        self.assertEqual(leggi_fat(self.img, 2048, "EFI/Microsoft/Boot/bootmgfw.efi"), b"w")

    def test_disco_libero_si_ferma_alla_partizione_dopo(self):
        """disco_libero DISCO N (il servizio «disco intero»): lo spazio fra la partizione di macOS e quella che la segue."""
        disco(self.img, 256, [(1, 2048, 83967, "EF00", "EFI"), (2, 83968, 133119, "AF0A", "macOS 27"),
                              (3, 200704, 300000, "0700", "Windows")])
        text = SCRIPT.read_text(encoding="utf-8")
        f = text[text.index("gpt_campo() {"):text.index("volume_m27() {")]
        r = subprocess.run(["bash", "-c", f + '\ndisco_libero "$1" 2; disco_libero "$1" 3; disco_libero "$1" 1',
                            "x", str(self.img)], capture_output=True, text=True, check=True)
        ultimo = accanto.leggi_tabella(str(self.img))["ultimo"]
        self.assertEqual(r.stdout.split(), [str(200704 - 1 - 133119), str(ultimo - 300000), "0"])


@unittest.skipIf(MANCA, f"mancano {', '.join(MANCA)}")
@unittest.skipIf(MANCA, f"mancano {', '.join(MANCA)}")
class Blocco(Attrezzi):
    """Solo la partizione indicata prima: gli stessi passi di «scrivi», con il blocco acceso."""
    PARTI = [(1, 2048, 83967, "EF00", "EFI system partition"), (2, 83968, 116735, "0C01", "Microsoft reserved"),
             (3, 116736, 239615, "0700", "Basic data partition"), (4, 239616, 460799, "0700", "MACOS"), (5, 460800, 481279, "2700", "Recovery")]

    def setUp(self):
        super().setUp()
        self.copia_accanto(True)
        self.zona = disco(self.img, 256, self.PARTI)
        fat(self.img, 2048, 83967, {"EFI/Microsoft/Boot/bootmgfw.efi": b"w" * 5000, "EFI/BOOT/BOOTX64.EFI": b"b" * 5000})
        for n in (2, 3, 4, 5):
            riempi(self.img, *self.zona[n], f"p{n}")
        with open(self.img, "r+b") as f:
            f.seek(self.zona[3][0] * 512 + 3)
            f.write(b"NTFS    ")
        self.tutto = lambda: impronta_zona(self.img, 0, 256 * 2048 - 1)

    def blocca(self, n: int = 4, **altro) -> dict:
        tab = accanto.leggi_tabella(str(self.img))
        p = next(p for p in tab["parti"] if p["n"] == n)
        b = {"disco": tab["guid"], "n": n, "partuuid": p["guid"], "inizio": p["inizio"], "fine": p["fine"], "tipo": p["tipo"],
             "etichetta": "MACOS", "tabella": accanto.impronta(tab), "altre": accanto.impronte_altre(str(self.img), tab, p["inizio"], p["fine"])}
        b.update(altro)
        (self.qui / "blocco.json").write_text(json.dumps(b))
        return b

    def accanto_py(self, *a) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-I", str(self.qui / "accanto.py"), *map(str, a)], capture_output=True, text=True)

    def rifiutata(self, ambiente: dict, parola: str) -> None:
        prima = self.tutto()
        r = self.scrivi(ambiente, attesa=11)
        self.assertIn(parola, r.stderr + r.stdout)
        self.assertEqual(self.tutto(), prima, "neanche un byte")

    def test_senza_blocco_niente(self):
        self.rifiutata({"HML_DOVE": "partizione", "HML_DOVE_PARTE": "4"}, "nessuna partizione è stata indicata")

    def test_solo_quella(self):
        self.blocca()
        a, b = self.zona[4]
        self.rifiutata({"HML_DOVE": "partizione", "HML_DOVE_PARTE": "3"}, "non è permessa")
        self.rifiutata({"HML_DOVE": "partizione", "HML_DOVE_PARTE": "5"}, "non è permessa")
        self.rifiutata({"HML_DOVE": "libero", "HML_DOVE_INIZIO": "481280", "HML_DOVE_FINE": "524254"}, "lo spazio libero non è permesso")
        self.assertIn("tutto il disco non è permesso", self.accanto_py("blocco", self.img, "intero", 0).stderr)
        self.assertEqual(self.accanto_py("blocco", self.img, "partizione", 4).returncode, 0)
        prima = self.zone({n: self.zona[n] for n in (2, 3, 5)})
        self.scrivi({"HML_DOVE": "partizione", "HML_DOVE_PARTE": "4"})
        self.controlla_macos(4, a)
        self.assertEqual(self.zone({n: self.zona[n] for n in (2, 3, 5)}), prima)
        r = self.accanto_py("altre", self.img)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(leggi_fat(self.img, 2048, "EFI/Microsoft/Boot/bootmgfw.efi"), b"w" * 5000)
        # la copia può andare solo dentro la 4
        self.assertEqual(self.accanto_py("zona", self.img, a, CONTENITORE).returncode, 0)
        for inizio, byte in ((a - 8, CONTENITORE), (a, (b - a + 2) * 512), (self.zona[3][0], CONTENITORE)):
            self.assertNotEqual(self.accanto_py("zona", self.img, inizio, byte).returncode, 0)

    def test_blocco_falso_o_vecchio(self):
        for altro, parola in (({"inizio": 239624}, "non è più quella bloccata"), ({"partuuid": "0" * 36}, "non è più quella bloccata"),
                              ({"disco": "0" * 36}, "non è il disco bloccato"), ({"tabella": "0" * 16}, "è cambiata dopo il blocco"),
                              ({"altre": []}, "il blocco non si legge")):
            self.blocca(**altro)
            self.rifiutata({"HML_DOVE": "partizione", "HML_DOVE_PARTE": "4"}, parola)
        for n, parola in ((1, "partizione di avvio"), (2, "riservata di Microsoft"), (3, "è di Windows"), (5, "ripristino di Windows")):
            self.blocca(n)
            self.rifiutata({"HML_DOVE": "partizione", "HML_DOVE_PARTE": str(n)}, parola)

    def test_applica_ricontrolla(self):
        """Il blocco cambia fra il piano e sgdisk: «applica» non scrive."""
        self.blocca()
        tab = accanto.leggi_tabella(str(self.img))
        p = accanto.piano(tab, "partizione", CONTENITORE, {"n": 1, "inizio": 2048}, parte=3)
        (self.tmp / "p.json").write_text(json.dumps({"tabella": tab, "piano": p}))
        prima = self.tutto()
        r = self.accanto_py("applica", self.img, self.tmp / "p.json")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("non è permessa", r.stderr)
        self.assertEqual(self.tutto(), prima)

    def test_altre_cambiate(self):
        self.blocca()
        riempi(self.img, self.zona[3][1] - 10, self.zona[3][1] - 9, "x")
        r = self.accanto_py("altre", self.img)
        self.assertEqual(r.returncode, 1)
        self.assertIn("la partizione 3 è cambiata: coda", r.stdout)

    @unittest.skipUnless(hasattr(os, "geteuid") and os.geteuid() == 0, "serve root per montare")
    def test_efi_letta_nei_due_modi(self):
        """Montata (nella live) o con mtools (nell'Alpine della chiavetta): gli stessi file con le stesse impronte."""
        dev = sh("losetup", "-P", "--find", "--show", str(self.img)).stdout.strip()
        try:
            subprocess.run(["udevadm", "settle"])
            p = accanto.leggi_tabella(dev)["parti"][0]
            con = accanto.file_efi(dev, p)
            with mock.patch.object(accanto.shutil, "which", return_value=None):
                senza = accanto.file_efi(dev, p)
        finally:
            subprocess.run(["losetup", "-d", dev])
        self.assertEqual(con, senza)
        self.assertEqual(sorted(con), ["efi/boot/bootx64.efi", "efi/microsoft/boot/bootmgfw.efi"])

    def test_misura_del_caricatore(self):
        with open(self.tmp / "s.img", "wb") as f:
            f.truncate(200 * MIB)
        sh("mkfs.vfat", "-F", "32", "-s", "1", str(self.tmp / "s.img"))
        vuota = accanto.fat_usati(str(self.tmp / "s.img"))
        subprocess.run(["mcopy", "-i", str(self.tmp / "s.img"), "-", "::/x"], input=b"x" * (43 * MIB), check=True,
                       env=dict(os.environ, MTOOLS_SKIP_CHECK="1"))
        self.assertLess(vuota, MIB)
        self.assertEqual(accanto.fat_usati(str(self.tmp / "s.img")) - vuota, 43 * MIB)


class VoceDiAvvio(unittest.TestCase):
    def test_ordine_resta_com_era(self):
        tmp = Path(tempfile.mkdtemp(prefix="hml-voce-"))
        try:
            reg = tmp / "chiamate"
            finto = tmp / "efibootmgr"
            finto.write_text(f"""#!/bin/sh
printf '%s\\n' "$*" >>{reg}
case "$1" in
-c) echo "BootCurrent: 0001"; echo "BootOrder: 0004,0001,0002" ;;
-o) ;;
*) echo "BootCurrent: 0001"; echo "BootOrder: 0001,0002" ;;
esac
""")
            finto.chmod(0o755)
            prog = funzioni() + '\nACC_ESP_N=1 CARICATORE="\\anathema\\BOOTX64.EFI"\naccanto_voce /dev/finto\n'
            env = dict(os.environ, PATH=f"{tmp}:{os.environ['PATH']}")
            r = subprocess.run(["bash", "-c", prog], env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            righe = reg.read_text().splitlines()
            self.assertIn("-c -d /dev/finto -p 1 -L macOS 27 (Anathema) -l \\anathema\\BOOTX64.EFI", righe)
            self.assertEqual(righe[-1], "-o 0001,0002,0004")
            reg.unlink()
            subprocess.run(["bash", "-c", prog], env=dict(env, HML_AVVIO_PRIMO="1"), capture_output=True, check=True)
            self.assertFalse(any(r.startswith("-o") for r in reg.read_text().splitlines()))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class Piano(unittest.TestCase):
    """I calcoli di accanto.py, senza dischi."""
    TAB = {"tipo": "gpt", "settori": 4000000, "primo": 34, "ultimo": 3999966, "settore": 512,
           "parti": [{"n": 1, "inizio": 2048, "fine": 206847, "tipo": accanto.GPT_EFI, "guid": "a", "nome": "", "attr": 0},
                     {"n": 2, "inizio": 206848, "fine": 400000, "tipo": "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7",
                      "guid": "b", "nome": "", "attr": 0}]}

    def test_spazi_liberi_allineati(self):
        self.assertEqual(accanto.spazi_liberi(self.TAB), [(401408, 3999966)])

    def test_la_efi_non_si_cancella(self):
        with self.assertRaises(accanto.Errore):
            accanto.piano(self.TAB, "partizione", MIB, {"n": 1, "inizio": 2048}, parte=1)

    def test_spazio_occupato_rifiutato(self):
        with self.assertRaises(accanto.Errore):
            accanto.piano(self.TAB, "libero", MIB, {"n": 1, "inizio": 2048}, 300000, 3999966)

    def test_esp_nuova_prima_di_macos(self):
        p = accanto.piano(self.TAB, "libero", 100 * MIB, None, 401408, 3999966)
        self.assertEqual((p["esp_n"], p["esp_inizio"], p["apfs_n"]), (4, 401408, 3))
        self.assertEqual(p["apfs_inizio"], 401408 + 300 * 2048)
        self.assertEqual(accanto.sgdisk_argomenti(p)[:2], ["-n", f"4:401408:{401408 + 300 * 2048 - 1}"])

    def test_impronta_cambia_con_la_tabella(self):
        altra = json.loads(json.dumps(self.TAB))
        altra["parti"][1]["fine"] += 1
        self.assertNotEqual(accanto.impronta(self.TAB), accanto.impronta(altra))


@unittest.skipIf(MANCA, f"mancano {', '.join(MANCA)}")
class DallaGuida(unittest.TestCase):
    """hmlanathema.install_places: che cosa la guida offre per un disco (lsblk, mount e /sys finti)."""

    def test_windows_mbr_e_efi(self):
        import hmlanathema as hana
        hana._accanto().BLOCCO = False
        tmp = Path(tempfile.mkdtemp(prefix="hml-posti-"))
        try:
            img = tmp / "sda"
            disco(img, 256, [(1, 2048, 83967, "EF00", "EFI"), (2, 83968, 116735, "0C01", "MSR"),
                             (3, 116736, 239615, "0700", "Windows")])
            flat = [{"name": f"sda{n}", "path": f"/dev/sda{n}", "type": "part", "fstype": fs, "label": lab,
                     "mountpoint": None, "_disk": {"name": "sda"}, "size": 1}
                    for n, fs, lab in ((1, "vfat", ""), (2, "", ""), (3, "ntfs", "Windows"))]
            sysd = tmp / "sys"
            for n in (1, 2, 3):
                (sysd / f"class/block/sda{n}").mkdir(parents=True)
                (sysd / f"class/block/sda{n}/partition").write_text(str(n))
            d = {"dev": str(img), "name": "sda", "model": "SSD", "size": 256 * MIB}
            with mock.patch.object(hana, "_lsblk", return_value=flat), \
                    mock.patch.object(hana, "_esp_room", return_value=(300 * MIB, None)), \
                    mock.patch.object(hana.hs, "SYS", sysd), mock.patch.object(hana.hs, "boot_disk", return_value="sdz"), \
                    mock.patch.object(hana, "load_state", return_value={}), \
                    mock.patch.object(hana, "CONTAINER_BYTES", 24 * MIB):
                pl = hana.install_places(d)
                self.assertTrue(pl["gpt"])
                self.assertEqual(pl["esp"]["n"], 1)
                self.assertEqual(len(pl["free"]), 0)              # 140 MiB liberi: meno di 1 GiB, non si mostra
                ok = {p["n"]: p["ok"] for p in pl["parts"]}
                self.assertEqual(ok, {1: False, 2: False, 3: True})  # la EFI mai; la MSR è troppo piccola
                self.assertIn("NTFS", hana.place_text(pl["parts"][2]))
                extra = hana.place_extra(dict(d, size=256 * MIB), pl, {"kind": "partizione", "n": 3})
                self.assertEqual((extra["HML_DOVE"], extra["HML_DOVE_PARTE"], extra["HML_DOVE_TABELLA"]),
                                 ("partizione", "3", accanto.impronta(accanto.leggi_tabella(str(img)))))
                self.assertNotIn("HML_AVVIO_PRIMO", extra)
            with open(img, "wb") as f:
                f.truncate(64 * MIB)
            subprocess.run(["sfdisk", "-q", str(img)], input="label: dos\n2048,10M,7\n", text=True, check=True,
                           capture_output=True)
            with mock.patch.object(hana, "_lsblk", return_value=[]), mock.patch.object(hana, "load_state", return_value={}):
                pl = hana.install_places(d)
            self.assertFalse(pl["gpt"])
            self.assertIn("MBR", pl["why"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
