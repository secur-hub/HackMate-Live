"""Aggiornare la partizione EFI di un macOS 27 installato: a qualunque interruzione macOS parte con la versione di prima o
con quella nuova intera, e i file degli altri non cambiano. Tutto su immagini finte; il caricatore di Anathema 0.1.5 è
rifatto qui sotto da crates/anathema-xboot/src/update.rs (letto, non eseguito)."""

import hashlib
import json
import plistlib
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"))
import hmlaggiorna as ag  # noqa: E402
import hmlfat  # noqa: E402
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
    return {**nostri(collection), "EFI/BOOT/BOOTX64.EFI": LOADER + b"altro", "anathema/xnuovo.bin": b"file nuovo" * 60,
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
            plan = [(t, bool(fat.find(t + ".prev"))) for t in pending["target"]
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
            if n in ("xkernel", "xkc.bin", "xcp3.bin", "xargs.txt", "xnuovo.bin", "hackmate-installato.json")}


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
                fat.create(n, data)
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
        for n, data in {**ALTRI, "EFI/BOOT/BOOTX64.EFI": LOADER}.items():
            self.assertEqual(fat.read(n), data, n)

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
        self.assertEqual(ag.lista(p.nuovi[ag.XKC])[2], lista(1, 9), "la lista resta quella del disco")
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
        st = self.apri(ag.riconosci)
        self.assertEqual((st["stato"], st["prima"]), ("confermata", "HackMate-Live 1.13 (Anathema 070cf06, vecchie)"))
        with self.assertRaisesRegex(ag.Rifiuto, "niente da aggiornare"):
            self.piano()
        self.apri(ag.torna)
        self.assertEqual(self.apri(accendi), self.vecchi)
        self.apri(self.altri_intatti)
        self.assertEqual(self.apri(lambda fat: sorted(n for n in fat.names("anathema") if ".prev" in n or "update" in n)), ["mio.prev"])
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
        self.assertIn({"file": ag.XKC, "personale": True}, json.loads(p.nuovi[ag.SCHEDA])["efi"])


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


class Rifiuti(_Disco):
    def test_disks_from_before(self):
        for more, listed, word in ((b"", False, "0.1.0"), (ag.AMFI, True, "d7a1104"), (ag.AMFI + ag.SANDBOX, True, "scheda")):
            old = xkc(KEXT, lista(1, 9), more=more)
            self.disco(nostri(old if listed else old.replace(ag.SLOT, b"-" * 16)), {"senza": 1})
            self.rifiuta(word, "installare di nuovo")

    def test_other_versions(self):
        for change, word in (({"hackmate_live": "1.20"}, "più nuova"), ({"formato": 2}, "più nuova"),
                             ({"macos": {"versione": "27.4", "build": "26D10"}}, "26D10"),
                             ({"anathema": {"commit": "f" * 40, "certo": True}}, "Anathema"),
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

    def test_a_list_that_is_not_whole(self):
        bad = bytearray(DISCO)
        bad[bad.index(b"ANTC") + 40] ^= 1
        self.disco(nostri(bytes(bad)))
        self.rifiuta("raccolta dei driver")
        self.disco(nostri())
        self.rifiuta("manca un driver", files=pronto(xkc({"net.summyt.AnathemaAMFI": "0.1"}, lista(2, 7))))
        self.rifiuta("raccolta dei driver", files=pronto(xkc(KEXT, lista(2, 2), room=200)))

    def test_metal_pieces_of_another_version(self):
        card = scheda(nostri())
        card["volume"] = [{"percorso": "/usr/lib/HMLMetalAdattatore.dylib", "pezzo": "metal", "come": "messo", "sha256": "aa"}]
        self.disco(nostri(), card)
        self.rifiuta("Metal")
        self.rifiuta("Metal", metal=lambda path: "bb")
        self.assertTrue(self.piano(metal=lambda path: "aa").nuovi)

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

    def test_a_partition_that_is_not_whole(self):
        p = self.piano()
        with Fat(str(self.dev), write=True) as fat:
            n = fat.chain(fat.find(ag.XKC).first)[2]
            fat._set({n: 0})
        before = self.dev.read_bytes()
        with self.assertRaises(hmlfat.Rovinata):
            self.apri(lambda fat: ag.applica(fat, p))
        self.assertEqual(before, self.dev.read_bytes())


if __name__ == "__main__":
    unittest.main()
