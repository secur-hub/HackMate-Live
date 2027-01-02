#!/usr/bin/env python3
"""percorso.py DISCO STICK.IMG PARTE: «Aggiorna Anathema» dall'inizio alla fine su un macOS 27 vero installato con una chiavetta di
prima, con le stesse funzioni che chiama la guida (hmlaggiorna.menu e fai), il caricatore vero e la voce vera del menu della chiavetta.

    avvio     primo passo: prova dal menu della chiavetta, ritorno da solo, di nuovo, conferma, ritorno chiesto
    volume    primo passo e poi i file dentro macOS: interrotto, finito, macOS parte, i dati restano, indietro in tutti e due i passi
    tagli     la corrente manca durante l'aggiornamento, la conferma e il ritorno della partizione di avvio: il disco riparte

DISCO: /work/mac.raw di disco.sh. STICK.IMG: i file di avvio della chiavetta nuova. In /work/m27 la copia nuova e in /work/metal
l'attrezzo (solo per «volume»). Scrive solo testo e numeri."""
import hashlib
import os
import re
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RADICE = REPO / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path[:0] = [str(RADICE), str(RADICE / "anathema")]
import banco  # noqa: E402
import hmlaggiorna as ag  # noqa: E402
import aggiorna_volume as av  # noqa: E402
from hmlfat import Fat  # noqa: E402

DISCO, STICK, PARTE = sys.argv[1:4]
NUOVI = ag.file_del_caricatore(Path(STICK))
# come in ogni chiavetta vera (costruisci-in-alpine.sh): la correzione dell'attesa della grafica è già nei file di avvio
_attesa = ag._di_anathema("attesa_grafica")
if _attesa.stato(NUOVI[ag.XKC]) == "originale":
    NUOVI[ag.XKC] = _attesa.corretta(NUOVI[ag.XKC])
LAVORO, COPIE, REGISTRI = Path("/work"), Path("/work/copie"), Path("/work/registri")
ADATTATORE = "/usr/lib/HMLMetalAdattatore.dylib"
LETTERA, INIZIO = b"questa lettera e' dell'utente\n" * 300, "HMLBN inizio"
# tutto quello che non è del sistema: dopo i due passi deve essere identico
UTENTE = ("/Users", "/Applications", "/Library", "/usr/local", "/private/etc", "/private/var/root", "/opt")
esiti: list[tuple[bool, str]] = []
anello = ""                                     # /dev/loopN finché il disco è «attaccato al computer»


def esito(ok: bool, testo: str) -> bool:
    esiti.append((bool(ok), testo))
    print(("OK     " if ok else "NO     ") + testo, flush=True)
    return bool(ok)


def run(*cmd: str, **k) -> str:
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **k).stdout.strip()


@contextmanager
def attaccato():
    """Il disco visto dalla live, come /dev/loopN con le sue partizioni."""
    global anello
    anello = run("losetup", "-P", "--find", "--show", DISCO)
    try:
        for _ in range(50):
            if Path(anello + "p1").exists():
                break
            time.sleep(0.1)
        yield anello + "p1"
    finally:
        os.sync()
        run("losetup", "-d", anello)
        anello = ""


# -- la live finta: i dischi, la chiavetta e lo script che gira in Alpine -------------------------------------------------------
processo: subprocess.Popen | None = None


def start(fase: str, *args: str, **_k) -> tuple[bool, str]:
    global processo
    REGISTRI.mkdir(exist_ok=True)
    processo = subprocess.Popen(
        ["docker", "run", "--rm", "--name", "alpine-volume", "--privileged", "-v", "/dev:/dev", "-v", "/work:/work", "-v", f"{os.environ.get('HML_SCRIPT') or str(RADICE / 'anathema')}:/hml:ro",
         "-e", f"ANATHEMA_REV={ag.hana.ANATHEMA_REV}", "alpine:3.25", "sh", "-c",
         'apk add -q --no-cache bash >/dev/null && exec bash /hml/costruisci-in-alpine.sh "$@"', "x", fase, *args],
        stdout=open(REGISTRI / f"{fase}.log", "ab"), stderr=subprocess.STDOUT)
    return True, ""


@contextmanager
def stick_copies():
    COPIE.mkdir(exist_ok=True)
    yield COPIE


h = ag.hana
h.cpu_disks = lambda: [{"dev": anello + "p1", "model": "finto", "size": 64 << 30, "usb": False}]
h.part_about = lambda dev: {"disco": "finto"}
h.start, h.stick_copies, h.log_file = start, stick_copies, lambda fase: REGISTRI / f"{fase}.log"
h.running = lambda: processo is not None and processo.poll() is None
h._mounted = lambda _p: True
h.area_mnt = lambda: LAVORO
h.live_version, h.patch_mark = lambda: "9.0", lambda: "prova"
METAL = os.environ.get("METAL") == "1"          # un disco di una chiavetta completa: driver Intel (cfl) e grafica Metal
h.intel_plan = lambda: {"model": "cfl", "hdmi": "no", "network": "0"} if METAL else {}
h.work_dir = lambda: LAVORO
h.load_state, h.save_state = dict, lambda **_k: None
ag.nuovi_file = lambda _choices: dict(NUOVI)


def scegli(azione: str, buono: bool = True) -> tuple[bool, str]:
    """Come la persona davanti alla guida: il disco, il testo, la scelta."""
    with attaccato():
        d = ag.dischi()[0]
        testo, scelte = ag.menu(d)
        if azione not in dict(scelte):
            esito(False, f"«{azione}» non è fra le scelte {list(dict(scelte))}, stato {d['stato']}/{d['volume']}: {testo[:300]}")
            return False, testo
        inizio = time.time()
        ok, msg = ag.fai(azione, d, lambda t: None)
        print(f"  [{azione}] {time.time() - inizio:.0f} s: {msg.splitlines()[0][:200]}", flush=True)
        if ok != buono:
            registro = REGISTRI / "volume.log"
            print("    " + "\n    ".join((registro.read_text(errors="replace") if registro.exists() else "").splitlines()[-25:]))
        esito(ok == buono, f"{azione}: {'riesce' if buono else 'si rifiuta'}")
        return ok, msg


def stato() -> dict:
    with attaccato() as dev, Fat(dev) as fat:
        fat.check()
        return ag.riconosci(fat)


def file_efi() -> dict[str, str]:
    """I file con cui parte macOS, caricatore compreso (non i registri)."""
    with attaccato() as dev, Fat(dev) as fat:
        nomi = {ag.A + n: n.lower() for n in fat.names("anathema")}
        out = {p: p for p, n in nomi.items() if not re.search(r"\.log$|\.prev|update-|\.new$|^xmark|^early|xpanic|^hml-|\.txt$", n) or n == "xargs.txt"}
        out[ag.LOADERS[0]] = ag.LOADERS[0]
        return {p: hashlib.sha256(fat.read(p) or b"").hexdigest() for p in out}


def caricatore() -> bytes:
    with attaccato() as dev, Fat(dev) as fat:
        return fat.read(ag.LOADERS[0]) or b""


def chiavetta() -> str:
    """Una chiavetta con GRUB e la voce «Prova macOS 27 aggiornato» presa da config/grub.cfg, già scelta."""
    img, cfg = LAVORO / "chiavetta.img", LAVORO / "grub.cfg"
    if not img.exists():
        testo = (REPO / "config/grub.cfg").read_text(encoding="utf-8")
        voce = testo[testo.index("# «Aggiorna Anathema»"):testo.index('menuentry "Riavvia')]
        cfg.write_text(f"{voce}\nset default=prova\nset timeout=2\n" 'menuentry "niente da provare" --id niente { echo NIENTE; sleep 20; halt; }\n', encoding="utf-8")
        run("grub-mkstandalone", "-O", "x86_64-efi", "-o", "/work/grub.efi", "--themes=", "--fonts=", "--locales=", f"boot/grub/grub.cfg={cfg}")
        run("truncate", "-s", "64M", str(img))
        run("mformat", "-i", str(img), "-F", "::")
        run("mmd", "-i", str(img), "::/EFI", "::/EFI/BOOT")
        run("mcopy", "-i", str(img), "/work/grub.efi", "::/EFI/BOOT/BOOTX64.EFI")
    return str(img)


def scrivania(nome: str, da_chiavetta: bool = False) -> bool:
    """Una partenza intera: la Scrivania, le app della prova, e spento bene."""
    come, testo = banco.accendi(DISCO, nome, 45, chiavetta=chiavetta() if da_chiavetta else "")
    banco.racconta(testo)
    buona = "HMLBN ESITO scrivania SI" in testo and "HMLBN CHIUSO" in testo
    if not buona:
        print("    ultime righe:\n" + "\n".join("      " + r[:180] for r in testo.splitlines()[-30:]))
    return buona


def breve(nome: str, minuti: float = 12, da_chiavetta: bool = False) -> str:
    """Fino a quando macOS è partito (o il computer si è riavviato da solo)."""
    return banco.accendi(DISCO, nome, minuti, (INIZIO,), chiavetta=chiavetta() if da_chiavetta else "")[0]


def am(*args: str) -> str:
    """anathema-media sul disco (fuori dalla live: il disco non è attaccato)."""
    return run("docker", "run", "--rm", "-v", "/work:/work", "alpine:3.25", "/work/metal/anathema-media", *args)


def elenco(*cartelle: str) -> dict:
    return av.leggi_elenco(am("fsmanifest", f"{DISCO}@p2", "--snapshot", "live", "--full", "1", "--under", ",".join(cartelle)))


def dati() -> dict:
    return {p: v for p, v in elenco(*UTENTE).items() if p not in av.ALTRI and not p.startswith("/Library/Apple/System")}


# -- le parti ------------------------------------------------------------------------------------------------------------------
def avvio() -> None:
    esito(scrivania("prima"), "il disco di prima arriva alla Scrivania")
    vecchi, loader = file_efi(), caricatore()
    nuovo = NUOVI[ag.LOADERS[0]]
    print(f"caricatore: {'un altro' if loader != nuovo else 'lo stesso'}")
    _ok, testo = scegli("prova")
    print("    " + testo.replace("\n", "\n    "))
    esito(caricatore() == loader, "il caricatore del disco è ancora quello di prima")
    esito(scrivania("prova", loader != nuovo), "la partenza di prova arriva alla Scrivania")
    esito(stato()["stato"] == "provata", "dalla chiavetta si vede che la prova c'è stata")
    esito(breve("ritorno") == "spento", "senza conferma il caricatore rimette la versione di prima e riavvia")
    esito(file_efi() == vecchi, "i file di avvio sono tutti quelli di prima")
    esito(breve("dopo-ritorno") == "messaggio", "e macOS riparte")
    scegli("prova")
    esito(breve("prova-2", da_chiavetta=loader != nuovo) == "messaggio", "seconda prova: macOS parte")
    scegli("tieni")
    esito(caricatore() == nuovo, "confermata: anche il caricatore è quello nuovo")
    nuovi = file_efi()
    esito(scrivania("confermata"), "confermata: il disco da solo arriva alla Scrivania")
    esito(stato()["stato"] == "confermata" and file_efi() == nuovi, "e la versione nuova resta")
    scegli("indietro")
    esito(file_efi() == vecchi, "tornati dalla chiavetta i file di avvio di prima")
    esito(scrivania("fine"), "e macOS arriva alla Scrivania come prima")


def volume() -> None:
    lettera = LAVORO / "lettera.txt"
    lettera.write_bytes(LETTERA)
    am("apfs-edit", f"{DISCO}@p2", "--volume", "M27", "put", "/Users/Shared/lettera.txt", "--from", str(lettera), "--mode", "644", "--owner", "501:20")
    vecchi, prima, sistema = file_efi(), dati(), elenco(*av.SISTEMA)
    print(f"{len(prima)} file dell'utente, {len(sistema)} di sistema")
    with attaccato() as dev:            # la prova l'ha già fatta la parte «avvio»
        p = ag._piano(dev)
        esito(p.volume, "serve anche il secondo passo")
        with Fat(dev, write=True) as fat:
            ag.applica(fat, p, prova=False)
    # la corrente manca mentre prepara
    with attaccato():
        start("volume", "prepara", anello)
        for _ in range(900):
            time.sleep(1)
            if re.search(r"copiati \d{4} MB", (REGISTRI / "volume.log").read_text(errors="replace")) or not h.running():
                break
        subprocess.run(["docker", "kill", "alpine-volume"], capture_output=True)
        processo.wait()
    print("    " + "\n    ".join((REGISTRI / "volume.log").read_text(errors="replace").splitlines()[-6:]))
    esito(elenco(*av.SISTEMA) == sistema and dati() == prima, "interrotta la preparazione: i file di macOS e dell'utente sono identici")
    esito(scrivania("a-meta"), "e macOS arriva alla Scrivania con i file di prima e l'avvio nuovo")
    prima = dati()                      # l'avvio scrive le sue cose
    scegli("volume")
    dopo = elenco(*av.SISTEMA)
    nuovo = av.leggi_elenco(subprocess.run(["zstd", "-dqc", "/work/m27/volume.tsv.zst"], check=True, capture_output=True, text=True).stdout)
    diversi = [x for x, v in nuovo.items() if x.startswith(tuple(c + "/" for c in av.SISTEMA)) and v[0] != "d" and not (x in dopo and av.stesso(dopo[x], v))]
    if METAL:
        suoi = {"/" + x.relative_to("/work/metal/radice").as_posix() for x in Path("/work/metal/radice").rglob("*")}
        print(f"    diversi per Metal: {len(diversi)}")
        diversi = [x for x in diversi if x not in suoi and x != av.FINESTRE and not x.startswith(av.CACHE + "/")]
        esito(av.Volume.leggi(Dentro(), ADATTATORE) == Path("/work/metal/radice" + ADATTATORE).read_bytes(), "l'adattatore Metal è quello della chiavetta nuova")
        r = subprocess.run(["docker", "run", "--rm", "-v", "/work:/work", "-v", f"{os.environ['INTEL']}:/intel:ro", "alpine:3.25", "sh", "-c",
                            "apk add -q --no-cache python3 && exec python3 -I /intel/metal-iop.py --am /work/metal/anathema-media --img /work/mac.raw --verifica"],
                           capture_output=True, text=True)
        esito(r.returncode == 0, f"la cache ha la correzione per Metal ({(r.stdout + r.stderr).strip().splitlines()[-1:]})")
    esito(not diversi, f"i file di sistema sono quelli della chiavetta nuova ({len(nuovo)}; diversi {len(diversi)}: {diversi[:6]})")
    adesso = dati()
    cambiati = [x for x in {*prima, *adesso} if prima.get(x) != adesso.get(x)]
    esito(not cambiati, f"{len(prima)} file dell'utente identici ({cambiati[:6]})")
    esito(scrivania("nuovo"), "macOS aggiornato del tutto arriva alla Scrivania")
    esito((av.Volume.leggi(Dentro(), "/Users/Shared/lettera.txt")) == LETTERA, "la lettera dell'utente c'è ancora")
    prima = dati()
    scegli("volume-indietro")
    esito({x: v for x, v in elenco(*av.SISTEMA).items() if v[0] != "d"} == {x: v for x, v in sistema.items() if v[0] != "d"}, "tornati i file di sistema di prima")
    esito(dati() == prima, "e i file dell'utente sono identici")
    scegli("indietro")
    esito(file_efi() == vecchi, "tornati i file di avvio di prima")
    esito(scrivania("tornato"), "e macOS arriva alla Scrivania come prima")
    esito((av.Volume.leggi(Dentro(), "/Users/Shared/lettera.txt")) == LETTERA, "con la lettera dell'utente")


class Dentro:
    """Quanto basta a aggiorna_volume.Volume.leggi, con il programma in Alpine."""
    dove = f"{DISCO}@p2"


def _am_fuori(*args, controlla=True):
    return subprocess.run(["docker", "run", "--rm", "-v", "/work:/work", "-v", "/tmp:/tmp", "alpine:3.25", "/work/metal/anathema-media", *args],
                          capture_output=True, text=True, check=controlla)


av.am = _am_fuori


class Interrotta(Exception):
    pass


def con_taglio(fai, at: int | None) -> int:
    """fai(fat), ma prima della scrittura numero at la corrente manca. Dà quante scritture ha fatto."""
    vera, conta = Fat._write, [0]

    def scrive(fat, pos, data):
        conta[0] += 1
        if at is not None and conta[0] >= at:
            raise Interrotta
        vera(fat, pos, data)
    Fat._write = scrive
    try:
        with attaccato() as dev, Fat(dev, write=True) as fat:
            fai(fat)
    except Interrotta:
        pass
    finally:
        Fat._write = vera
    return conta[0]


def tagli() -> None:
    fine = int(re.search(r"First sector: (\d+)", run("sgdisk", "-i", "2", DISCO)).group(1)) * 512

    def foto(nome: str) -> None:
        with open(DISCO, "rb") as f:
            (LAVORO / nome).write_bytes(f.read(fine))

    def rimetti(nome: str) -> None:
        with open(DISCO, "r+b") as f:
            f.write((LAVORO / nome).read_bytes())
    vecchi = file_efi()
    foto("prima.img")
    with attaccato() as dev:
        piano = ag._piano(dev)

    def prova(nome: str, da: str, fai, quali: dict[str, dict], quanti: int) -> None:
        rimetti(da)
        totale = con_taglio(fai, None)
        punti = sorted({max(1, totale - n) for n in (0, 1, 2, 3, 4, 6, 8, 11, 15, 20, 27, 36, 50)})[-quanti:]
        buoni = 0
        for n in punti:
            rimetti(da)
            con_taglio(fai, n)
            st = stato()["stato"]
            partenze = []
            for volta in range(3):              # una partenza di ritorno riavvia; poi macOS deve partire
                come = breve(f"{nome}-{n}-{volta}", 8)
                partenze.append(come)
                if come != "spento":
                    break
            adesso = file_efi()
            quale = next((k for k, v in quali.items() if {x: adesso.get(x) for x in v} == v), "UN MISTO")
            ok = partenze[-1] == "messaggio" and quale != "UN MISTO"
            buoni += ok
            print(f"  {nome}, taglio {n} di {totale}: {st}, partenze {partenze}, sul disco {quale}", flush=True)
        esito(buoni == len(punti), f"{nome}: corrente tolta in {len(punti)} punti, macOS riparte sempre con una versione intera")

    con_taglio(lambda fat: ag.applica(fat, piano), None)
    breve("prova", 12, bool(piano.posti))
    esito(stato()["stato"] == "provata", "la prova è partita")
    foto("provata.img")
    con_taglio(ag.conferma, None)
    nuovi = file_efi()
    foto("confermata.img")
    tutti = {"la versione di prima": vecchi, "la versione nuova": nuovi}
    prova("aggiornamento", "prima.img", lambda fat: ag.applica(fat, piano), tutti, 5)
    prova("conferma", "provata.img", ag.conferma, tutti, 6)
    prova("ritorno", "confermata.img", ag.torna, tutti, 6)


if __name__ == "__main__":
    banco.prepara()
    {"avvio": avvio, "volume": volume, "tagli": tagli}[PARTE]()
    print("\n== riassunto " + PARTE)
    for bene, che in esiti:
        print(("OK     " if bene else "NO     ") + che)
    sys.exit(not all(b for b, _ in esiti))
