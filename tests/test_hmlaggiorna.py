"""Aggiornare la partizione EFI di un macOS 27 installato: a qualunque interruzione macOS parte con la versione di prima o
con quella nuova intera, e i file degli altri non cambiano. Tutto su immagini finte; il caricatore di Anathema 0.1.5 è
rifatto qui sotto da crates/anathema-xboot/src/update.rs (letto, non eseguito)."""

import hashlib
import json
import os
import plistlib
import struct
import sys
import shutil
import subprocess
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"))
os.environ.setdefault("HML_RUN", tempfile.mkdtemp(prefix="hml-agg-"))      # come le altre prove: hmlsys si carica una volta sola
import hmlaggiorna as ag  # noqa: E402
import hmlefi  # noqa: E402
import hmlfat  # noqa: E402
import hmlsys as hs  # noqa: E402
from hmlfat import Fat  # noqa: E402

REV = "070cf06ac279470e83da11e4fde85b65909a51d5"
SECTORS, RESERVED, LENGTH = 1536, 32, 12


def vuota(per: int = 1) -> bytes:
    """Una FAT32 vuota: due tabelle, FSInfo, cartella principale nel pezzo 2."""
    disk, boot = bytearray(512 * SECTORS), bytearray(512)
    struct.pack_into("<HBHB", boot, 11, 512, per, RESERVED, 2)
    struct.pack_into("<IIHHIH", boot, 32, SECTORS, LENGTH, 0, 0, 2, 1)
    boot[82:90], boot[510:] = b"FAT32   ", b"\x55\xaa"
    disk[:512] = boot
    info = bytearray(512)
    info[:4], info[484:488], info[510:] = b"RRaA", b"rrAa", b"\x55\xaa"
    struct.pack_into("<II", info, 488, 700, 3)
    disk[512:1024] = info
    for k in (0, 1):
        struct.pack_into("<III", disk, (RESERVED + k * LENGTH) * 512, 0x0FFFFFF8, 0x0FFFFFFF, 0x0FFFFFFF)
    return bytes(disk)


def corto(name: str) -> bytes:
    """Il nome 8.3 come lo scrive mtools, b"" se non ci sta."""
    stem, _, ext = name.upper().partition(".")
    ok = 0 < len(stem) <= 8 and len(ext) <= 3 and (stem + ext).replace("-", "").isalnum()
    return (stem.ljust(8) + ext.ljust(3)).encode() if ok else b""


def metti(fat: Fat, path: str, data: bytes, segni: int = 0) -> None:
    """Un file come lo lascia un altro programma: se il nome sta in 8.3 c'è solo quello, tutto maiuscolo; le minuscole sono
    due segni nella voce (mtools, Linux) o si perdono (segni=0)."""
    fat.create(path, data)
    short, e = corto(path.rpartition("/")[2]), fat.find(path)
    if short:
        for at in e.long:
            fat._change(at, [(0, b"\xe5")])
        fat._change(e.at, [(0, short), (12, bytes([segni]))])


def cartella(fat: Fat, path: str) -> None:
    """Una cartella, come la fa un altro sistema (qui non serve che regga alle interruzioni)."""
    parent, _, name = path.rpartition("/")
    fat.create(path, b"\0" * fat.cluster)
    e = fat.find(path)
    dots = [n.ljust(11) + b"\x10" + b"\0" * 8 + struct.pack("<HHHHI", f >> 16, 0, 0, f & 0xFFFF, 0)
            for n, f in ((b".", e.first), (b"..", 0 if not parent else fat._folder(parent)))]
    fat._write(fat._at(e.first), b"".join(dots))
    fat._change(e.at, [(11, b"\x10"), (28, b"\0" * 4)])


def lista(uuid: int, n: int) -> bytes:
    body = b"ANTC" + struct.pack("<I", 1) + bytes([uuid]) * 16 + struct.pack("<II", n, 0) \
        + b"".join(bytes([uuid]) + struct.pack(">I", i) + b"\0" * 15 + b"\x02\x01" for i in range(n))
    return body + hashlib.sha256(body).digest()


def rete(ssid: str, key: str, posto: str = "") -> bytes:
    more = f"<key>hml</key><string>{posto}</string>" if posto else ""
    return (f"<key>WiFiConfig</key><dict><key>WiFi_1</key><dict>{more}<key>password</key><string>{key}</string>"
            f"<key>ssid</key><string>{ssid}</string></dict></dict>").encode()


def xkc(kexts: dict, listed: bytes, room: int = 700, wifi: bytes = b"", more: bytes = ag.AMFI + b"\0" + ag.SANDBOX) -> bytes:
    info = plistlib.dumps({"_PrelinkInfoDictionary": [{"CFBundleIdentifier": k, "CFBundleVersion": v}
                                                      for k, v in kexts.items()]})
    if wifi:
        info = info.replace(b"</array>", b"<dict>" + wifi + b"</dict></array>")
    code = more + b"\0" * 9 + ag.SLOT + struct.pack("<II", room, len(listed)) + listed.ljust(room, b"\0") + b"\x90" * 1200
    return struct.pack("<8Q", 0x434B58414E41, 0, 0, len(code), len(info), 0, 0, 0) + code + info


NUOVO = b"MZ" + b"anathema-xboot: " + "\\anathema\\xkernel".encode("utf-16-le") + b"update-pending swap=" + b"L" * 900 + b"altro"
LOADER = b"MZ" + b"anathema-xboot: " + "\\anathema\\xkernel".encode("utf-16-le") + b"update-pending swap=" + b"L" * 900
KEXT = {"com.apple.iokit.IOPCIFamily": "2.9", "net.summyt.AnathemaAMFI": "0.1", "org.hackmate.HMLGraficaIntel": "1.0"}
DISCO = xkc(KEXT, lista(1, 9))                              # la lista di quel disco
CHIAVETTA = xkc({**KEXT, "org.hackmate.HMLGraficaIntel": "1.1", "org.hackmate.Nuovo": "1.0"}, lista(2, 7), more=ag.AMFI + b"NUOVO" + ag.SANDBOX)
ARGS = "-v dart=0 cpus=1 boot-uuid=AAAA-BBBB npci=0x2000"
ALTRI = {"EFI/OC/OpenCore.efi": b"MZ OpenCore" * 90, "EFI/OC/config.plist": b"<plist/>", "EFI/Microsoft/bootmgfw.efi": b"MZ W" * 500,
         "anathema/appunti di chi usa il pc.txt": b"note", "anathema/mio.prev": b"non toccare", "anathema/usbmap.txt": b"HS01\n"}


def scheda(files: dict, **scelte) -> dict:
    return {"formato": 1, "hackmate_live": "1.13",
            "anathema": {"commit": REV, "certo": True, "driver": "", "correzioni": "vecchie"},
            "macos": {"versione": "27.3", "build": "26C62"}, "scelte": {"rete": "1", "processori": "1", **scelte},
            "argomenti": ["-v", "dart=0", "npci=0x2000", "cpus=1"],
            "efi": [{"file": n, "personale": True} if "xargs" in n else
                    {"file": n, "byte": len(d), "sha256": hashlib.sha256(d).hexdigest()} for n, d in files.items()],
            "volume": []}


def nostri(collection: bytes = DISCO) -> dict:
    return {"EFI/BOOT/BOOTX64.EFI": LOADER, "anathema/xkernel": b"KERNEL" * 300, ag.XKC: collection, "anathema/xcp3.bin": b"cp" * 200,
            ag.XARGS: ARGS.encode()}


def pronto(collection: bytes = CHIAVETTA) -> dict:
    """Il caricatore della chiavetta nuova: altri driver, un file in più, un argomento in più; il suo caricatore è diverso."""
    return {**nostri(collection), "EFI/BOOT/BOOTX64.EFI": NUOVO, "anathema/xnuovo.bin": b"file nuovo" * 60,
            ag.XARGS: b"-v dart=0 cpus=1 boot-uuid=CCCC npci=0x2000 anacpi_events=1"}


AMMESSI = "-v dart npci anacpi_events".split()


def ammessi(line: str) -> list:
    return [w for w in line.split() if w.partition("=")[0] in AMMESSI]


class Registra(Fat):
    """Tiene il conto delle scritture e dei momenti in cui sono arrivate tutte sul disco."""

    def __init__(self, dev: str):
        self.passi: list = []
        super().__init__(dev, write=True)

    def _write(self, at: int, data: bytes) -> None:
        self.passi.append((at, bytes(data)))
        super()._write(at, data)

    def sync(self) -> None:
        self.passi.append(None)                 # senza fsync: qui interessa solo l'ordine


def tagli(before: bytes, steps: list):
    """L'immagine dopo ogni interruzione possibile: fino a una scrittura, a metà di una scrittura lunga, o con l'ultima
    arrivata sul disco prima delle altre non ancora assicurate."""
    disk, safe = bytearray(before), bytearray(before)
    yield bytes(disk)
    for step in steps:
        if step is None:
            safe = bytearray(disk)
            continue
        at, data = step
        if len(data) > 512:
            half = bytearray(disk)
            cut = len(data) // 1024 * 512
            half[at:at + cut] = data[:cut]
            yield bytes(half)
        if safe != disk:
            alone = bytearray(safe)
            alone[at:at + len(data)] = data
            yield bytes(alone)
        disk[at:at + len(data)] = data
        yield bytes(disk)


def accendi(fat: Fat) -> dict:
    """Una partenza: update.rs check, roll_back, half_back e take_back della 0.1.5. Dà i file con cui parte macOS."""
    for _ in range(4):
        pending = ag._pending(fat.read(ag.PENDING))
        if pending and int(pending["tries"]) < 3:
            n = int(pending["tries"]) + 1
            fat.remove(ag.PENDING)
            fat.create(ag.PENDING, pending["text"].replace(f"tries={n - 1}\n", f"tries={n}\n").encode())
            break
        if pending:
            plan = [(t, bool(fat.find(t + ".prev"))) for t in ag._posti(pending)
                    if fat.find(t + ".prev") or fat.find(t + ".prev-absent")]
            if plan:
                for t, prev in plan:
                    if prev and not fat.find(t):
                        fat.create(t, b"")
                swaps = [fat.swap(t, t + ".prev") for t, prev in plan if prev]
                fat.remove(ag.BACK)
                fat.create(ag.BACK, (f"version={pending['version']}\nprevious={pending['previous']}\n"
                                     + "".join(f"swap={s}\n" for s in swaps) + "end\n").encode())
                for t, prev in plan:
                    if not prev:
                        fat.remove(t)
                        fat.remove(t + ".prev-absent")
            fat.remove(ag.UNDO)
            fat.remove(ag.PENDING)
        try:
            left = [s for s in ag._scambi(fat.read(ag.BACK)) if fat.left(s)]
        except hmlfat.Rovinata:
            left = []
        if not left and not pending:
            break
        for s in left:
            fat.finish(s)
    return {n.lower(): fat.read("anathema/" + n) for n in fat.names("anathema")
            if n.lower() in ("xkernel", "xkc.bin", "xcp3.bin", "xargs.txt", "xnuovo.bin", "hackmate-installato.json")}


class _Disco(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.dev = self.tmp / "esp.img"
        self.disco(nostri())

    def disco(self, files: dict, card: dict | None = None, per: int = 1, **scelte) -> None:
        self.dev.write_bytes(vuota(per))
        card = card or scheda(files, **scelte)
        with Fat(str(self.dev), write=True) as fat:
            for d in ("EFI", "EFI/BOOT", "EFI/OC", "EFI/Microsoft", "anathema"):
                cartella(fat, d)
            for n, data in {**ALTRI, **files}.items():
                metti(fat, n, data)
            if card != {"senza": 1}:
                fat.create(ag.SCHEDA, json.dumps(card).encode())
        self.prima = self.dev.read_bytes()
        self.vecchi = self.apri(accendi)

    def apri(self, do):
        with Fat(str(self.dev), write=True) as fat:
            fat.sync = lambda: None
            return do(fat)

    def piano(self, files: dict | None = None, **more):
        args = {"live": "1.14", "commit": REV, "fixes": "nuove", "ammessi": ammessi, **more}
        return self.apri(lambda fat: ag.prepara(fat, files or pronto(), **args))

    def altri_intatti(self, fat: Fat) -> None:
        for n, data in ALTRI.items():
            self.assertEqual(fat.read(n), data, n)
        self.assertIn(fat.read("EFI/BOOT/BOOTX64.EFI"), (LOADER, NUOVO), "c'è sempre un caricatore intero")

    def caricatore(self) -> bytes:
        return self.apri(lambda fat: fat.read("EFI/BOOT/BOOTX64.EFI"))

    def rifiuta(self, *words: str, **more) -> None:
        with self.assertRaises(ag.Rifiuto) as got:
            self.piano(**more)
        for w in words:
            self.assertIn(w, str(got.exception))
        self.assertEqual(self.dev.read_bytes(), self.prima, "un rifiuto non scrive")

    def ogni_taglio(self, do, check) -> int:
        """Rifà do() e chiama check(fat) su ogni disco che un'interruzione può lasciare."""
        before = self.dev.read_bytes()
        with Registra(str(self.dev)) as fat:
            do(fat)
            steps = fat.passi
        after, n = self.dev.read_bytes(), 0
        for n, image in enumerate(tagli(before, steps), 1):
            self.dev.write_bytes(image)
            with self.subTest(taglio=n):
                self.apri(check)
        self.dev.write_bytes(after)
        self.assertGreater(n, 8)
        return n


    def piano_su(self, fat):
        return ag.prepara(fat, pronto(), "1.14", REV, "nuove", ammessi=ammessi)


class Aggiornamento(_Disco):
    def test_what_changes_and_what_stays(self):
        p = self.piano()
        self.assertEqual(sorted(p.nuovi), [ag.SCHEDA, ag.XARGS, ag.XKC, "anathema/xnuovo.bin"])
        self.assertEqual(p.driver, ["org.hackmate.HMLGraficaIntel 1.0 → 1.1", "+ org.hackmate.Nuovo 1.0"])
        self.assertEqual(p.nuovi[ag.XARGS].decode(), ARGS + " anacpi_events=1")
        uuid, voci = ag._di_anathema("trustcache").decode(ag.lista(p.nuovi[ag.XKC])[2])
        self.assertEqual((uuid, len(voci)), (bytes([1]) * 16, 16), "la lista del disco più la nuova, con il volume del disco")
        self.assertEqual(len(p.nuovi[ag.XKC]), len(CHIAVETTA))
        card = json.loads(p.nuovi[ag.SCHEDA])
        self.assertEqual((card["hackmate_live"], card["anathema"]["correzioni"], card["scelte"]["rete"]), ("1.14", "nuove", "1"))
        self.assertEqual({f["file"]: f.get("sha256") for f in card["efi"]}[ag.XKC], hashlib.sha256(p.nuovi[ag.XKC]).hexdigest())
        self.assertEqual(self.dev.read_bytes(), self.prima, "il piano non scrive")

    def test_one_trial_then_back_by_itself(self):
        p = self.piano()
        self.apri(lambda fat: ag.applica(fat, p))
        self.assertEqual(self.apri(ag.riconosci)["stato"], "pronta")
        with self.assertRaises(ag.Rifiuto):             # non ancora provata
            self.apri(ag.conferma)
        got = self.apri(accendi)
        self.assertEqual({k: got[k.split("/")[1]] for k in p.nuovi}, p.nuovi)
        self.assertEqual((self.caricatore(), self.apri(lambda fat: fat.read(ag.PROVA))), (LOADER, NUOVO), "quello nuovo si prova a parte")
        self.assertEqual(self.apri(ag.riconosci)["stato"], "provata")
        self.assertEqual(self.apri(accendi), self.vecchi)
        self.assertEqual(self.apri(ag.riconosci)["stato"], "tornata")
        self.apri(self.altri_intatti)

    def test_confirm_then_back(self):
        p = self.piano()
        self.apri(lambda fat: ag.applica(fat, p))
        new = self.apri(accendi)
        self.apri(ag.conferma)
        for _ in range(4):
            self.assertEqual(self.apri(accendi), new)
        self.assertEqual((self.caricatore(), self.apri(lambda fat: fat.find(ag.PROVA))), (NUOVO, None))
        st = self.apri(ag.riconosci)
        self.assertEqual((st["stato"], st["prima"]), ("confermata", "HackMate-Live 1.13 (Anathema 070cf06, vecchie)"))
        with self.assertRaisesRegex(ag.Rifiuto, "niente da aggiornare"):
            self.piano()
        self.apri(ag.torna)
        self.assertEqual(self.apri(accendi), self.vecchi)
        self.apri(self.altri_intatti)
        self.assertEqual(self.caricatore(), LOADER)
        self.assertEqual(self.apri(lambda fat: sorted(n for n in fat.names("anathema") if ".prev" in n or "update" in n or "hml-" in n)), ["mio.prev"])
        self.assertEqual(self.apri(lambda fat: fat.names("EFI/BOOT")), ["BOOTX64.EFI"])
        self.apri(lambda fat: ag.applica(fat, self.piano_su(fat), prova=False))     # di nuovo, e subito definitiva
        self.assertEqual(self.apri(accendi), new)

    def test_a_second_update_drops_the_first_copies(self):
        self.apri(lambda fat: ag.applica(fat, self.piano_su(fat), prova=False))
        middle = self.apri(accendi)
        newer = pronto(xkc({**KEXT, "org.hackmate.HMLGraficaIntel": "1.2", "org.hackmate.Nuovo": "1.0"}, lista(2, 7)))
        p = self.piano(files=newer, live="1.15", fixes="terze")
        self.assertEqual(sorted(p.nuovi), [ag.SCHEDA, ag.XKC])
        self.apri(lambda fat: ag.applica(fat, p, prova=False))
        self.apri(ag.torna)
        self.assertEqual(self.apri(accendi), middle)

    def test_changed_after_the_trial_is_not_confirmed(self):
        p = self.piano()
        self.apri(lambda fat: ag.applica(fat, p))
        self.apri(accendi)
        self.apri(lambda fat: (fat.remove(ag.XKC), fat.create(ag.XKC, b"altro")))
        with self.assertRaisesRegex(ag.Rifiuto, "xkc.bin"):
            self.apri(ag.conferma)

    def test_no_room(self):
        def fill(fat):
            for i in range(9):
                if fat.free() > 70 * 1024 + 9000:
                    fat.create(f"EFI/OC/pieno{i}", b"p" * (fat.free() - 70 * 1024 - 5000))
        self.apri(fill)
        before = self.dev.read_bytes()
        p = self.piano()
        with self.assertRaises(hmlfat.SenzaSpazio):
            self.apri(lambda fat: ag.applica(fat, p))
        self.assertEqual(self.apri(accendi), self.vecchi)
        self.assertEqual(before[1024:], self.dev.read_bytes()[1024:], "cambia solo il conto dei posti liberi")

    def test_no_room_keeps_the_way_back(self):
        """Il secondo aggiornamento non ci sta: quello di prima si può ancora togliere."""
        self.apri(lambda fat: ag.applica(fat, self.piano_su(fat), prova=False))
        big = pronto(xkc({**KEXT, "org.hackmate.HMLGraficaIntel": "1.2", "org.hackmate.Nuovo": "1.0"}, lista(2, 7),
                         more=ag.AMFI + ag.SANDBOX + b"G" * 690_000))
        p = self.piano(files=big, live="1.15", fixes="terze")
        with self.assertRaises(hmlfat.SenzaSpazio):
            self.apri(lambda fat: ag.applica(fat, p))
        self.assertEqual(self.apri(ag.riconosci)["stato"], "confermata")
        self.apri(ag.torna)
        self.assertEqual(self.apri(accendi), self.vecchi)

    def test_wifi_password_goes_along_in_memory(self):
        old = xkc(KEXT, lista(1, 9), wifi=rete("casa &amp; bottega", "segreta123"))
        new = xkc({**KEXT, "org.hackmate.HMLGraficaIntel": "1.1"}, lista(2, 7), wifi=rete("HML-nessuna-rete", "", "HML" + "-" * 200))
        files = nostri(old)
        card = scheda(files, rete="wifi")
        card["efi"] = [{"file": f["file"], "personale": True} if f["file"] == ag.XKC else f for f in card["efi"]]
        self.disco(files, card)
        p = self.piano(files=pronto(new))
        self.assertEqual(len(p.nuovi[ag.XKC]), len(new))
        self.assertIn(b"<string>casa &amp; bottega</string>", p.nuovi[ag.XKC])
        self.assertIn(b"<string>segreta123</string>", p.nuovi[ag.XKC])
        ag.driver(p.nuovi[ag.XKC])
        self.assertNotIn(b"segreta", p.nuovi[ag.SCHEDA])
        entry, = (f for f in json.loads(p.nuovi[ag.SCHEDA])["efi"] if f["file"] == ag.XKC)
        self.assertEqual(sorted(entry), ["file", "personale", "sha256_senza_rete"])
        mark = ag._di_anathema("installato").senza_rete
        self.assertEqual(entry["sha256_senza_rete"], mark(p.nuovi[ag.XKC]))
        self.assertNotEqual(entry["sha256_senza_rete"], mark(old))

    def test_a_wifi_disk_changed_by_somebody(self):
        """Con itlwm l'impronta è quella senza la rete: una password diversa non conta, un driver cambiato sì."""
        net = rete("casa", "segreta123")
        old, new = xkc(KEXT, lista(1, 9), wifi=net), xkc(KEXT, lista(2, 7), wifi=rete("HML-nessuna-rete", "", "HML" + "-" * 200), more=ag.AMFI + b"N" + ag.SANDBOX)
        files = nostri(old)
        card = scheda(files, rete="wifi")
        entry = {"file": ag.XKC, "personale": True, "sha256_senza_rete": ag._di_anathema("installato").senza_rete(old)}
        card["efi"] = [entry if f["file"] == ag.XKC else f for f in card["efi"]]
        self.disco({**files, ag.XKC: xkc(KEXT, lista(1, 9), wifi=rete("casa", "altra12345"))}, card)
        self.piano(files=pronto(new))
        self.disco({**files, ag.XKC: old.replace(b"\x90" * 9, b"\x91" * 9)}, card)
        self.rifiuta("xkc.bin", "qualcuno", files=pronto(new))


APPLE, NOSTRA = b"\x68\x10\x27\x00\x00" + b"wait", b"\x68\x32\x00\x00\x00" + b"wait"      # una correzione finta, stessa misura


def _stato(xkc: bytes) -> str:
    seen = [xkc.count(APPLE), xkc.count(NOSTRA)]
    return {(1, 0): "originale", (0, 1): "corretta"}.get(tuple(seen), "sconosciuta")


CORREZIONE = ag.Correzione(("attesa della grafica accorciata", "shorter graphics wait"), "attesa_grafica", _stato, lambda x: x.replace(NOSTRA, APPLE))


def con(piece: bytes, version: str = "1.0") -> bytes:
    return xkc({**KEXT, "org.hackmate.HMLGraficaIntel": version}, lista(1, 9), more=ag.AMFI + piece + ag.SANDBOX)


class Correzioni(_Disco):
    """Dopo un aggiornamento le correzioni che il disco aveva ci sono ancora."""

    def test_a_new_collection_without_the_correction_is_refused_by_name(self):
        self.disco(nostri(con(NOSTRA)))
        self.rifiuta("attesa della grafica accorciata", "Non ho scritto", files=pronto(con(APPLE, "1.1")), correzioni=[CORREZIONE])
        self.rifiuta("attesa della grafica", files=pronto(con(b"altro", "1.1")), correzioni=[CORREZIONE])     # nuova, non si riconosce
        self.disco(nostri(con(b"altro")))
        self.rifiuta("Non riesco a capire", "attesa della grafica", files=pronto(con(APPLE, "1.1")), correzioni=[CORREZIONE])

    def test_with_the_correction_it_goes_on(self):
        for old, new in ((NOSTRA, NOSTRA), (APPLE, NOSTRA), (APPLE, APPLE), (b"altro", NOSTRA)):
            self.disco(nostri(con(old)))
            p = self.piano(files=pronto(con(new, "1.1")), correzioni=[CORREZIONE])
            self.assertIn(new, p.nuovi[ag.XKC])
            self.assertEqual(json.loads(p.nuovi[ag.SCHEDA])["attesa_grafica"], _stato(p.nuovi[ag.XKC]))

    def test_a_correction_put_there_by_hand(self):
        """xkc.bin corretto a mano dopo l'installazione, con xkc-prima.bin accanto e usbmap.txt scritto da chi usa il PC: la
        correzione si riconosce, e quei file restano identici in ogni momento."""
        mine = {"anathema/xkc-prima.bin": con(APPLE), "anathema/usbmap.txt": b"HS03 HS04\nSS01\n"}
        for in_card in (False, True):           # usbmap.txt messo da noi e poi cambiato, oppure mai messo da noi
            files = {**nostri(con(APPLE)), **({"anathema/usbmap.txt": b"HS01\n"} if in_card else {})}
            card = scheda(files)
            self.disco({**files, ag.XKC: con(NOSTRA), **mine}, card)
            self.rifiuta("attesa della grafica", files=pronto(con(APPLE, "1.1")), correzioni=[CORREZIONE])
            p = self.piano(files={**pronto(con(NOSTRA, "1.1")), "anathema/usbmap.txt": b"di un altro PC"}, correzioni=[CORREZIONE])
            self.assertNotIn("anathema/usbmap.txt", p.nuovi)

            def intatti(fat):
                for n, data in mine.items():
                    self.assertEqual(fat.read(n), data, n)
            for step in (lambda fat: ag.applica(fat, p), accendi, ag.conferma, accendi):
                self.apri(step)
                self.apri(intatti)
            self.assertEqual(_stato(self.apri(lambda fat: fat.read(ag.XKC))), "corretta")
            self.apri(ag.torna)
            self.apri(intatti)
            self.assertEqual(self.apri(accendi), self.vecchi)
        # cambiato anche altro: non è solo la nostra correzione
        self.disco({**nostri(), ag.XKC: con(NOSTRA).replace(b"\x90" * 9, b"\x91" * 9), **mine}, scheda(nostri(con(APPLE))))
        self.rifiuta("xkc.bin", "qualcuno", files=pronto(con(NOSTRA, "1.1")), correzioni=[CORREZIONE])

    def test_the_ports_the_loader_saw(self):
        """usbseen.txt lo scrive il caricatore a ogni partenza in cui trova una porta nuova: non conta come una modifica, e
        aggiornamento, conferma e ritorno lasciano quello che c'è."""
        seen = "anathema/usbseen.txt"
        for listed in (False, True):            # anche se un giorno finisse nella scheda del disco
            files = {**nostri(), **({seen: b"1\n"} if listed else {})}
            card = scheda(files)
            self.disco({**files, seen: b"1 5\n"}, card)
            p = self.piano(files={**pronto(), seen: b"di un altro PC"})
            self.assertNotIn(seen, p.nuovi)

            def scrivi(ports):
                self.apri(lambda fat: (fat.remove(seen), fat.create(seen, ports)))
            for n, step in enumerate((lambda fat: ag.applica(fat, p), accendi, ag.conferma, accendi, ag.torna, accendi)):
                self.apri(step)
                self.assertEqual(self.apri(lambda fat: fat.read(seen)), b"1 5" + b" 9" * n + b"\n")
                scrivi(b"1 5" + b" 9" * (n + 1) + b"\n")
            self.assertEqual(self.apri(accendi), self.vecchi)
            self.assertEqual(sorted(self.piano().nuovi), sorted(p.nuovi), "si può aggiornare di nuovo")

    def test_the_real_check_is_the_one_used(self):
        """Il controllo di anathema/attesa_grafica.py su una collezione fatta come la vuole lui."""
        base = 0xFFFFFF8000200000
        wait = b"\x48\xbe" + struct.pack("<Q", 10 ** 10) + b"\x48\x89\xc7\xe8"

        def vera(piece: bytes) -> bytes:
            info = plistlib.dumps({"_PrelinkInfoDictionary": [{
                "CFBundleIdentifier": "com.apple.iokit.IOAcceleratorFamily2", "CFBundleVersion": "1",
                "_PrelinkExecutableLoadAddr": base, "_PrelinkExecutableSize": 64}]})
            code = piece.ljust(64, b"\x90")
            return struct.pack("<8Q", 0x434B58414E41, base, 0, len(code), len(info), 0, 0, 0) + code + info
        c, = ag._correzioni()
        apple, ours = vera(wait), vera(wait.replace(struct.pack("<Q", 10 ** 10), struct.pack("<Q", 10 ** 6)))
        self.assertEqual([c.stato(x) for x in (apple, ours, vera(b""), DISCO)], ["originale", "corretta", "sconosciuta", "originale"])
        self.assertEqual(c.originale(ours), apple)
        self.assertEqual([bool(ag._perse(a, b, [c])) for a, b in ((ours, apple), (ours, ours), (apple, ours), (apple, apple))],
                         [True, False, False, False])

    def test_our_drivers_do_not_go_back(self):
        self.disco(nostri(con(APPLE, "1.10")))
        self.rifiuta("HMLGraficaIntel", "più vecchio", files=pronto(con(APPLE, "1.9")))


class Interruzioni(_Disco):
    def finisce(self, fat, *allowed) -> dict:
        """Dopo un'interruzione: la partizione è sana, i file degli altri ci sono, macOS parte con una versione intera."""
        fat.check()
        self.altri_intatti(fat)
        got = accendi(fat)
        fat.check()
        self.altri_intatti(fat)
        self.assertIn(got, allowed)
        return got

    def test_every_cut_of_the_update(self):
        p = self.piano()
        new = {**self.vecchi, **{k.split("/")[1]: v for k, v in p.nuovi.items()}}
        seen = []

        def check(fat):
            seen.append(self.finisce(fat, self.vecchi, new) == new)
            self.assertEqual(accendi(fat), self.vecchi, "senza conferma la partenza dopo torna indietro")
            if len(seen) % 7 == 0:                          # e dopo un taglio si può ricominciare
                ag.applica(fat, ag.prepara(fat, pronto(), "1.14", REV, "nuove", ammessi=ammessi))
                self.assertEqual(accendi(fat), new)
        self.ogni_taglio(lambda fat: ag.applica(fat, p), check)
        self.assertEqual(sum(seen), 1, "la versione nuova parte solo dopo l'ultima scrittura")
        self.assertTrue(seen[-1])

    def test_every_cut_of_the_update_with_big_clusters(self):
        self.disco(nostri(), per=2)
        p = self.piano()
        new = {**self.vecchi, **{k.split("/")[1]: v for k, v in p.nuovi.items()}}
        self.ogni_taglio(lambda fat: ag.applica(fat, p), lambda fat: self.finisce(fat, self.vecchi, new))

    def test_every_cut_of_the_confirmation(self):
        p = self.piano()
        self.apri(lambda fat: ag.applica(fat, p))
        new = self.apri(accendi)

        def check(fat):
            state = ag.riconosci(fat)["stato"]
            self.assertIn(state, ("provata", "confermata"))
            self.assertEqual(self.finisce(fat, self.vecchi, new), new if state == "confermata" else self.vecchi)
            self.assertEqual(fat.read("EFI/BOOT/BOOTX64.EFI"), NUOVO if state == "confermata" else LOADER, "il caricatore va con i suoi file")
        self.ogni_taglio(ag.conferma, check)

    def test_every_cut_of_the_way_back(self):
        for confirmed in (False, True):
            self.disco(nostri())
            p = self.piano()
            self.apri(lambda fat: ag.applica(fat, p))
            new = self.apri(accendi)
            if confirmed:
                self.apri(ag.conferma)
            first = []

            def check(fat):
                before = ag.riconosci(fat)["stato"]
                got = self.finisce(fat, self.vecchi, {**self.vecchi, "xnuovo.bin": new["xnuovo.bin"]}, new)
                first.append(got == new)
                if got == new:
                    self.assertEqual(before, "confermata", "resta la nuova solo se non si era ancora cominciato")
            self.ogni_taglio(ag.torna, check)
            self.assertFalse(first[-1])

    def test_a_cut_way_back_is_finished_from_the_stick(self):
        for confirmed in (False, True):
            self.disco(nostri())
            p = self.piano()
            self.apri(lambda fat: ag.applica(fat, p, prova=not confirmed))

            def check(fat):
                if ag.riconosci(fat)["stato"] in ("pronta", "meta", "confermata"):
                    ag.torna(fat)
                self.assertIn(ag.riconosci(fat)["stato"], ("normale", "tornata"))
                again = self.piano_su(fat)              # si può aggiornare di nuovo, e poi tornare
                self.assertEqual(again.nuovi, p.nuovi)
                ag.applica(fat, again)
                accendi(fat)
                self.assertEqual(accendi(fat), self.vecchi)
            self.ogni_taglio(ag.torna, check)


    def test_names_with_the_lower_case_marks(self):
        with Fat(str(self.dev), write=True) as fat:
            for i, name in enumerate(("minus.bin", "minus.BIN", "MINUS2.bin", "MINUS2")):
                metti(fat, "EFI/OC/" + name if i != 1 else "EFI/Microsoft/" + name, b"x", (0x18, 0x08, 0x10, 0)[i])
            self.assertLessEqual({"minus.bin", "MINUS2.bin", "MINUS2"}, set(fat.names("EFI/OC")))
            self.assertIn("minus.BIN", fat.names("EFI/Microsoft"))


SCELTE = {"modello": "", "piattaforma": "", "hdmi": "", "memoria": "", "rete": "0", "audio": "", "metal": False, "opengl": False,
          "portatile": False, "senza_intel": False, "processori": "", "aggiunte": []}


class Dalla112(_Disco):
    """I dischi di HackMate-Live 1.11 e 1.12: un'altra Anathema e niente scheda."""

    def setUp(self):
        super().setUp()
        self.vecchia = xkc({**KEXT, "net.summyt.AnathemaAMFI": "0.3"}, lista(1, 9), more=ag.AMFI)
        self.disco(nostri(self.vecchia), {"senza": 1})

    def test_from_the_files_to_the_second_step(self):
        self.assertEqual(self.apri(lambda fat: ag.controlla_scheda(fat, "1.14", REV)), {}, "si può, con le scelte del computer")
        p = self.piano(scelte=SCELTE)
        self.assertTrue(p.volume and p.posti)
        card = json.loads(p.nuovi[ag.SCHEDA])
        self.assertEqual((card["anathema"]["commit"], card["volume_vecchio"], card["hackmate_live"]), (REV, "1.12 (d7a1104)", "1.14"))
        self.apri(lambda fat: ag.applica(fat, p))
        new = self.apri(accendi)
        with self.assertRaises(ag.Rifiuto):                 # il volume non si tocca prima della conferma
            self.apri(ag.metti_da_parte)
        self.assertEqual(self.apri(accendi), self.vecchi)
        self.assertIsNone(self.apri(lambda fat: fat.find(ag.SCHEDA)))
        self.apri(lambda fat: ag.applica(fat, self.piano_112(fat)))
        self.apri(accendi)
        self.apri(ag.conferma)
        self.assertEqual(self.apri(accendi), new)

    def piano_112(self, fat):
        return ag.prepara(fat, pronto(), "1.14", REV, "nuove", ammessi=ammessi, scelte=SCELTE)

    def test_the_old_start_files_cannot_come_back_alone(self):
        """Con il volume nuovo i file di avvio di prima non devono tornare, nemmeno se la collezione si rovina."""
        self.apri(lambda fat: ag.applica(fat, self.piano_112(fat), prova=False))
        new = self.apri(accendi)

        def check(fat):
            self.assertIn(ag.riconosci(fat)["stato"], ("confermata",))
            self.assertEqual(accendi(fat), new)
            ag.metti_da_parte(fat)                          # e si può rifare
        self.ogni_taglio(ag.metti_da_parte, check)
        st = self.apri(ag.riconosci)
        self.assertEqual((st["stato"], st["messo"], self.apri(lambda fat: fat.find(ag.UNDO))), ("confermata", True, None))
        with self.assertRaisesRegex(ag.Rifiuto, "prima vanno rimessi"):
            self.apri(ag.torna)
        self.apri(lambda fat: ag.metti_da_parte(fat, via=False))
        self.apri(ag.torna)
        self.assertEqual(self.apri(accendi), self.vecchi)
        self.assertEqual(self.caricatore(), LOADER)

    def test_the_card_follows_the_volume(self):
        self.apri(lambda fat: ag.applica(fat, self.piano_112(fat), prova=False))
        new = self.apri(accendi)
        scheda_ora = lambda: json.loads(self.apri(lambda fat: fat.read(ag.SCHEDA)))  # noqa: E731

        def check(fat):
            fat.check()
            card = json.loads(fat.read(ag.SCHEDA))
            self.assertEqual(("volume_vecchio" in card) + ("volume_prima" in card), 1)
        self.ogni_taglio(ag.volume_fatto, check)
        self.assertEqual(scheda_ora()["volume_prima"], "1.12 (d7a1104)")
        with self.assertRaisesRegex(ag.Rifiuto, "ancora da parte"):
            self.piano(files=pronto(xkc({**KEXT, "org.hackmate.HMLGraficaIntel": "2", "org.hackmate.Nuovo": "2"}, lista(2, 7))), live="1.15")
        self.apri(lambda fat: ag.volume_fatto(fat, fatto=False))
        self.assertEqual((scheda_ora()["volume_vecchio"], "volume_prima" in scheda_ora()), ("1.12 (d7a1104)", False))
        self.assertEqual({**self.apri(accendi), "hackmate-installato.json": b""}, {**new, "hackmate-installato.json": b""})

    def test_another_macos(self):
        self.disco({**nostri(self.vecchia), "anathema/xkernel": b"un altro"}, {"senza": 1})
        self.rifiuta("un'altra versione", scelte=SCELTE)

    def test_a_driver_that_would_be_lost(self):
        self.disco(nostri(xkc({**KEXT, "com.zxystd.itlwm": "2.3"}, lista(1, 9), more=ag.AMFI)), {"senza": 1})
        self.rifiuta("com.zxystd.itlwm", scelte=SCELTE)

    def test_the_choices_of_this_computer(self):
        base, intel = xkc(KEXT, lista(1, 2)), xkc({**KEXT, ag.GRAFICA: "1"}, lista(1, 2))
        plan = {"model": "skl", "platform": "59160000", "hdmi": "no", "memory": "19,9", "network": "anawifi", "audio": "ioaudiohda"}
        self.assertEqual(ag.scelte_del_computer(base, plan), SCELTE, "senza driver Intel non si aggiungono")
        self.assertEqual(ag.scelte_del_computer(intel, plan), {**SCELTE, "modello": "skl", "piattaforma": "59160000", "hdmi": "no",
                                                              "memoria": "19,9", "rete": "anawifi", "audio": "ioaudiohda", "portatile": True})
        for bad in ({}, {**plan, "clash": True}):
            with self.assertRaisesRegex(ag.Rifiuto, "un altro computer"):
                ag.scelte_del_computer(intel, bad)


class Rifiuti(_Disco):
    def test_disks_from_before(self):
        for more, listed, word in ((b"", False, "0.1.0"), (ag.AMFI + ag.SANDBOX, True, "scheda")):
            old = xkc(KEXT, lista(1, 9), more=more)
            self.disco(nostri(old if listed else old.replace(ag.SLOT, b"-" * 16)), {"senza": 1})
            self.rifiuta(word, "installare di nuovo")

    def test_other_versions(self):
        for change, word in (({"hackmate_live": "1.20"}, "più nuova"), ({"formato": 2}, "più nuova"),
                             ({"macos": {"versione": "27.4", "build": "26D10"}}, "26D10"),
                             ({"anathema": {"commit": "f" * 40, "certo": True}}, "non sa aggiornare"),
                             ({"anathema": {"commit": REV, "certo": False}}, "copia personale"), ({"efi": 3}, "rovinata")):
            with self.subTest(word):
                self.disco(nostri(), {**scheda(nostri()), **change})
                self.rifiuta(word)

    def test_files_changed_by_somebody(self):
        self.disco({**nostri(), "anathema/xkernel": b"un altro"}, scheda(nostri()))
        self.rifiuta("xkernel")
        self.disco({**nostri(), "anathema/xnuovo.bin": b"di chi usa il pc"}, scheda(nostri()))
        self.rifiuta("xnuovo.bin", "non è nostro")

    def test_another_loader(self):
        self.disco({**nostri(), "EFI/BOOT/BOOTX64.EFI": b"MZ OpenCore"}, scheda(nostri()))
        self.rifiuta("caricatore")

    def test_the_same_loader_needs_no_trial_of_its_own(self):
        p = self.piano(files={**pronto(), "EFI/BOOT/BOOTX64.EFI": LOADER})
        self.assertEqual((p.caricatore, p.posti), (b"", []))
        self.apri(lambda fat: ag.applica(fat, p))
        self.assertIsNone(self.apri(lambda fat: fat.find(ag.PROVA)))

    def test_a_list_that_is_not_whole(self):
        bad = bytearray(DISCO)
        bad[bad.index(b"ANTC") + 40] ^= 1
        self.disco(nostri(bytes(bad)))
        self.rifiuta("raccolta dei driver")
        self.disco(nostri())
        self.rifiuta("manca, o è più vecchio", files=pronto(xkc({"net.summyt.AnathemaAMFI": "0.1"}, lista(2, 7))))
        self.rifiuta("raccolta dei driver", files=pronto(xkc(KEXT, lista(2, 2), room=200)))

    def test_metal_pieces_of_another_version(self):
        card = scheda(nostri())
        card["volume"] = [{"percorso": "/usr/lib/HMLMetalAdattatore.dylib", "pezzo": "metal", "come": "messo", "sha256": "aa"}]
        self.disco(nostri(), card)
        for sha, second in (("", True), ("bb", True), ("aa", False)):
            p = self.piano(metal=lambda path: sha)
            self.assertEqual((p.volume, bool(json.loads(p.nuovi[ag.SCHEDA]).get("volume_vecchio"))), (second, second))

    def test_a_processor_test_is_waiting(self):
        self.disco({**nostri(), "anathema/xargs-try.txt": b"-v"}, scheda(nostri()))
        self.rifiuta("processori")

    def test_somebody_elses_update(self):
        p = self.piano()
        self.apri(lambda fat: fat.create(ag.PENDING, b"version=0.2\nprevious=0.1.5\ntries=1\ntarget=anathema/xkc.bin\nend\n"))
        before = self.dev.read_bytes()
        self.assertEqual(self.apri(ag.riconosci)["stato"], "altra")
        for do in (lambda fat: ag.applica(fat, p), ag.conferma, ag.torna):
            with self.assertRaises(ag.Rifiuto):
                self.apri(do)
        self.assertEqual(before[1024:], self.dev.read_bytes()[1024:])

    def test_room_kept_by_a_firmware_is_fine(self):
        with Fat(str(self.dev), write=True) as fat:
            last = fat.chain(fat.find(ag.XKC).first)[-1]
            extra = fat._take(1)[0]
            fat._set({extra: 0x0FFFFFFF, last: extra})
        p = self.piano()
        self.apri(lambda fat: ag.applica(fat, p))
        self.assertNotEqual(self.apri(accendi), self.vecchi)
        self.assertEqual(self.apri(accendi), self.vecchi)

    def test_a_partition_that_is_not_whole(self):
        p = self.piano()
        with Fat(str(self.dev), write=True) as fat:
            n = fat.chain(fat.find(ag.XKC).first)[2]
            fat._set({n: 0})
        before = self.dev.read_bytes()
        with self.assertRaises(hmlfat.Rovinata):
            self.apri(lambda fat: ag.applica(fat, p))
        self.assertEqual(before, self.dev.read_bytes())


class DallaGuida(_Disco):
    """Le funzioni che chiama la guida, con la chiavetta e il disco finti."""

    def setUp(self):
        super().setUp()
        hana, self.log, self.copie = ag.hana, [], self.tmp / "copie"
        self.copie.mkdir()
        m27 = self.tmp / "work/m27"
        (m27 / "corredo").mkdir(parents=True)
        (m27 / "stick").mkdir()
        (m27 / "corredo/anathema").write_text("segno")
        image = m27 / "stick/stick.img"
        image.write_bytes(vuota())
        with Fat(str(image), write=True) as fat:
            cartella(fat, "EFI")
            cartella(fat, "EFI/BOOT")
            cartella(fat, "anathema")
            for n, data in pronto().items():
                metti(fat, n, data)
        self.chi = {"partuuid": "u", "model": "Disco", "disco": "impronta", "seriale": True}
        for obj, name, value in (
                (hana, "running", lambda: False), (hana, "live_version", lambda: "1.14"), (hana, "patch_mark", lambda: "nuove"),
                (hana, "kit_mark", lambda: "segno"), (hana, "work_dir", lambda: self.tmp / "work"), (hana, "_mounted", lambda p: True),
                (hana, "script_dir", lambda: Path(ag.__file__).parent / "anathema"),
                (hana, "part_about", lambda dev: dict(self.chi)), (hana, "stick_copies", lambda: nullcontext(self.copie)),
                (hana, "cpu_disks", lambda: [{"dev": str(self.dev), "model": "Disco", "size": 5, "usb": False}]),
                (hs, "log", self.log.append)):
            self.addCleanup(setattr, obj, name, getattr(obj, name))
            setattr(obj, name, value)

    def disco_solo(self) -> dict:
        found = ag.dischi()
        self.assertEqual(len(found), 1)
        return found[0]

    def test_from_the_preview_to_the_way_back(self):
        d = self.disco_solo()
        self.assertEqual((d["stato"], d["installato"]), ("normale", "1.13"))
        ok, text = ag.anteprima(d)
        self.assertTrue(ok, text)
        self.assertIn("HackMate-Live 1.14 (Anathema 070cf06, nuove)", text)
        self.assertIn("HMLGraficaIntel 1.0 → 1.1", text)
        self.assertEqual(self.dev.read_bytes(), self.prima)
        ok, text = ag.aggiorna(d)
        self.assertTrue(ok, text)
        (name, info), = hmlefi.copies(self.copie).items()
        self.assertEqual((info["whole"], info["perche"], info["disco"]), (True, "aggiornamento", "impronta"))
        self.assertFalse(ag.tieni(self.disco_solo())[0], "prima la prova")
        new = self.apri(accendi)
        self.assertEqual(self.disco_solo()["stato"], "provata")
        self.assertTrue(ag.tieni(self.disco_solo())[0])
        self.assertEqual(self.apri(accendi), new)
        self.assertEqual((self.disco_solo()["stato"], self.disco_solo()["installato"]), ("confermata", "1.14"))
        self.assertTrue(ag.indietro(self.disco_solo())[0])
        self.assertEqual(self.apri(accendi), self.vecchi)
        ok, text = hmlefi.restore(self.copie, name, str(self.dev), "u")
        self.assertTrue(ok, text)
        self.assertEqual(self.dev.read_bytes(), self.prima, "la copia intera rimette tutto, byte per byte")

    def test_no_copy_no_update(self):
        d = self.disco_solo()
        for folder in (nullcontext(None), nullcontext(self.tmp / "manca")):
            ag.hana.stick_copies = lambda: folder
            ok, text = ag.aggiorna(d)
            self.assertFalse(ok)
            self.assertIn("copia intera", text)
        self.assertEqual(self.dev.read_bytes(), self.prima)

    def test_another_disk_took_its_place(self):
        d = self.disco_solo()
        self.chi["disco"] = "un gemello"
        for do in (ag.anteprima, ag.aggiorna, ag.tieni, ag.indietro):
            self.assertIn("non è più collegato", do(d)[1])
        self.assertEqual(self.dev.read_bytes(), self.prima)

    def test_a_stick_without_the_right_files(self):
        d = self.disco_solo()
        (self.tmp / "work/m27/corredo/anathema").write_text("un'altra versione")
        ok, text = ag.aggiorna(d)
        self.assertFalse(ok)
        self.assertIn("chiavetta completa", text)
        self.assertEqual(self.dev.read_bytes(), self.prima)

    def secondo_passo(self) -> list:
        """Un disco della 1.12 con il primo passo confermato, e un volume finto: dà le azioni chieste allo script."""
        self.disco(nostri(xkc({**KEXT, "net.summyt.AnathemaAMFI": "0.3"}, lista(1, 9), more=ag.AMFI)), {"senza": 1})
        self.enterContext(mock.patch.object(ag.hana, "intel_plan", lambda: {"model": "cfl", "network": "1"}))
        ok, text = ag.fai("prova", self.disco_solo())
        self.assertTrue(ok, text)
        self.apri(accendi)
        self.assertEqual(self.disco_solo()["stato"], "provata")
        self.assertTrue(ag.fai("tieni", self.disco_solo())[0])
        self.fase, self.chieste, self.cade = "normale", [], None

        def volume(action, dev, say):
            self.chieste.append(action)
            if self.cade == (action, "prima"):
                raise OSError("corrente")
            if action == "scambia":             # i file di avvio di prima non devono più poter tornare da soli
                self.assertIsNone(self.apri(lambda fat: fat.find(ag.UNDO)))
            self.fase = {"prepara": "pronto", "scambia": "scambiato", "torna": "pronto", "pulisci": "normale"}.get(action, self.fase)
            if self.cade == (action, "dopo"):
                raise OSError("corrente")
            return f"stato: {self.fase}\n"
        self.enterContext(mock.patch.object(ag, "_volume", volume))
        return self.chieste

    def test_the_second_step_and_back(self):
        asked = self.secondo_passo()
        d = self.disco_solo()
        self.assertEqual((d["stato"], d["volume"], d["messo"]), ("confermata", "serve", False))
        self.assertEqual([k for k, _n in ag.menu(d)[1]], ["volume", "indietro"])
        ok, text = ag.fai("volume", d)
        self.assertTrue(ok, text)
        self.assertEqual(asked, ["stato", "prepara", "scambia"])
        d = self.disco_solo()
        self.assertEqual([k for k, _n in ag.menu(d)[1]], ["volume-pulisci", "volume-indietro"])
        self.assertFalse(ag.fai("indietro", d)[0], "i file di avvio non tornano prima del volume")
        self.assertTrue(ag.fai("volume-indietro", d)[0])
        self.assertEqual(self.fase, "pronto")
        self.assertTrue(ag.fai("indietro", self.disco_solo())[0])
        self.assertEqual(self.apri(accendi), self.vecchi)

    def test_the_second_step_can_be_closed(self):
        self.secondo_passo()
        self.assertTrue(ag.fai("volume", self.disco_solo())[0])
        self.assertTrue(ag.fai("volume-pulisci", self.disco_solo())[0])
        d = self.disco_solo()
        self.assertEqual((d["stato"], d["volume"], d["messo"], self.fase), ("normale", "", False, "normale"))
        self.assertIn("niente da aggiornare", ag.menu(d)[0].lower() + ag.anteprima(d)[1].lower())

    def test_the_second_step_stopped_anywhere(self):
        """Dovunque si fermi, la stessa voce sa finire oppure tornare, e il volume nuovo non resta mai con l'avvio di prima."""
        for when in [(a, q) for a in ("prepara", "scambia") for q in ("prima", "dopo")]:
            for then in ("volume", "volume-indietro"):
                with self.subTest(cade=when, poi=then):
                    self.secondo_passo()
                    self.cade = when
                    self.assertFalse(ag.fai("volume", self.disco_solo())[0])
                    self.cade = None
                    d = self.disco_solo()
                    choices = [k for k, _n in ag.menu(d)[1]]
                    self.assertEqual(choices[0], "volume")
                    if then == "volume":
                        ok, text = ag.fai("volume", d)
                        self.assertTrue(ok, text)
                        self.assertEqual((self.disco_solo()["volume"], self.fase), ("fatto", "scambiato"))
                        continue
                    if choices[1] == "volume-indietro":
                        self.assertTrue(ag.fai("volume-indietro", d)[0])
                    self.assertNotEqual(self.fase, "scambiato")
                    self.assertTrue(ag.fai("indietro", self.disco_solo())[0])
                    self.assertEqual(self.apri(accendi), self.vecchi)

    def test_what_the_script_says(self):
        """_volume: rifiuti, errori e riuscita letti dal registro della fase, e la fase di prima rimessa."""
        log, state, said = self.tmp / "hml-volume.log", {"phase": "scrivi"}, []
        log.write_bytes(b"NO: una volta di prima\nFATTO: prepara\n")
        out = {"text": ""}

        def start(*args):
            self.assertEqual(args, ("volume", "prepara", "/dev/sda"))
            state["phase"] = "volume"
            log.write_bytes(log.read_bytes() + out["text"].encode())
            return True, ""
        for name, value in (("log_file", lambda p: log), ("start", start), ("load_state", lambda: dict(state)), ("save_state", lambda **k: state.update(k))):
            self.enterContext(mock.patch.object(ag.hana, name, value))
        for text, error in (("copiati 12 MB su 80\nFATTO: prepara\n", None), ("NO: manca spazio\n", ag.Rifiuto), ("ERRORE: letto male\n", OSError), ("", OSError)):
            out["text"] = text
            with self.subTest(text=text), (self.assertRaises(error) if error else nullcontext()) as got:
                self.assertIn("FATTO", ag._volume("prepara", "/dev/sda1", said.append))
            self.assertEqual(state["phase"], "scrivi")
            if "NO:" in text:
                self.assertIn("manca spazio", str(got.exception))
        self.assertEqual(said, ["Copio i file nuovi: 12 MB su 80"])

    def test_names_of_the_ready_loaders(self):
        kit = self.tmp / "work/m27/corredo"
        for choices, name in (({"modello": "cfl", "rete": "1", "hdmi": "no"}, "cfl_base_no_intera_rete1"),
                              ({"modello": "skl", "piattaforma": "59160000", "hdmi": "no", "memoria": "19,9", "rete": "wifi", "portatile": True,
                                "audio": "ioaudiohda"}, "skl_59160000_no_19,9_retewifi_audio-ioaudiohda"),
                              ({"modello": "skl", "piattaforma": "59160000", "hdmi": "no", "rete": "0", "portatile": False},
                               "skl_59160000_no_intera_rete0_portatile0")):
            self.assertEqual(ag._pronto(choices), (None, False))
            (kit / f"{name}.img.zst").write_bytes(b"z")
            self.assertEqual(ag._pronto(choices), (kit / f"{name}.img.zst", True))

    def test_the_disk_stops_answering_half_way(self):
        """Il disco si stacca o dà errore a metà: si rimette subito com'era, o ci pensa il caricatore."""
        d, real = self.disco_solo(), Fat._write
        with Registra(str(self.dev)) as fat:
            ag.applica(fat, ag.prepara(fat, pronto(), "1.14", REV, "nuove", ammessi=ammessi))
            total = sum(p is not None for p in fat.passi)
        for limit, back in ((20, True), (total - 20, True), (total - 20, False)):
            with self.subTest(limit=limit, back=back):
                self.dev.write_bytes(self.prima)
                count = [0]

                def write(fat, at, data):
                    count[0] += 1
                    if count[0] == limit or (count[0] > limit and not back):
                        raise OSError("staccato")
                    real(fat, at, data)
                Fat._write = write
                try:
                    ok, text = ag.aggiorna(d)
                finally:
                    Fat._write = real
                self.assertFalse(ok)
                self.assertIn("com'era prima" if back else "alla prossima accensione", text)
                self.assertEqual(self.apri(accendi), self.vecchi)

    def test_nothing_private_in_the_log(self):
        self.assertTrue(ag.aggiorna(self.disco_solo())[0])
        text = "\n".join(self.log)
        self.assertIn("HackMate-Live 1.14", text)
        for word in ("AAAA-BBBB", "impronta"):
            self.assertNotIn(word, text)


class Veri(unittest.TestCase):
    """Con gli strumenti veri: una partizione fatta da mkfs.fat come quella dei nostri dischi, riempita da mtools, cambiata da
    noi, riletta da mtools e guardata da fsck.fat."""

    @unittest.skipUnless(shutil.which("mkfs.fat") and shutil.which("mcopy") and shutil.which("fsck.fat"), "servono dosfstools e mtools")
    def test_fsck_finds_nothing_to_say(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        dev = str(tmp / "esp.img")
        subprocess.run(["mkfs.fat", "-F", "32", "-C", dev, str(200 * 1024)], check=True, capture_output=True)
        src = tmp / "src"
        big = xkc(KEXT, lista(1, 9), more=ag.AMFI + ag.SANDBOX + b"A" * 9_000_000)
        files = {**nostri(big), **ALTRI, "anathema/xkernel": b"K" * 5_000_001}
        files[ag.SCHEDA] = json.dumps(scheda({k: v for k, v in files.items() if k in nostri()})).encode()
        for n, data in files.items():
            (src / n).parent.mkdir(parents=True, exist_ok=True)
            (src / n).write_bytes(data)
        subprocess.run(["mcopy", "-s", "-i", dev, str(src / "EFI"), str(src / "anathema"), "::/"], check=True, capture_output=True)

        def fsck():
            r = subprocess.run(["fsck.fat", "-n", "-v", dev], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

        def mtools(name):
            return subprocess.run(["mcopy", "-n", "-i", dev, "::/" + name, "-"], check=True, capture_output=True).stdout
        fsck()
        new = {**pronto(xkc({**KEXT, "org.hackmate.HMLGraficaIntel": "1.1"}, lista(2, 7), more=ag.AMFI + ag.SANDBOX + b"B" * 9_500_000)),
               "anathema/xkernel": b"N" * 5_100_000}
        with Fat(dev, write=True) as fat:
            p = ag.prepara(fat, new, "1.14", REV, "nuove", ammessi=ammessi)
            ag.applica(fat, p)
        fsck()
        for n, data in p.nuovi.items():
            self.assertEqual(mtools(n), data, n)
        with Fat(dev, write=True) as fat:
            accendi(fat)
            ag.conferma(fat)
        fsck()
        with Fat(dev, write=True) as fat:
            ag.torna(fat)
        fsck()
        for n, data in files.items():
            self.assertEqual(mtools(n), data, n)


if __name__ == "__main__":
    unittest.main()
