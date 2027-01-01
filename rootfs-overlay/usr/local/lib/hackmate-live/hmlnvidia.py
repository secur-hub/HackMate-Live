"""Prova di una scheda NVIDIA Turing (GTX 16, RTX 20) sotto macOS 27, dalla live e senza Internet.

Tre lavori, tutti su UN solo disco, quello di macOS 27 della prova:
  1. licenza e firmware: dal pacchetto ufficiale di NVIDIA, che il proprietario ha copiato sulla chiavetta, si mostra la
     licenza intera; solo dopo «ACCETTO» si estraggono due file e si mettono in /private/var/db/nvclean del volume M27;
  2. prova «una sola partenza»: la collezione dei driver con NVClean va in \\anathema\\xkc-try.bin, mai in xkc.bin;
  3. registri: si copiano sulla chiavetta, con un riassunto senza indirizzi né seriali.
Il programma da usare è hml-prova-nvidia (F9 lo mostra solo se la chiavetta ha i pezzi della prova).

Il pacchetto non si esegue mai: è uno script con in coda un tar compresso (zstd), e qui si legge solo quella coda. La
live non ha né il pacchetto né i due file: non vanno nel repository, in un artifact o in una cache.

Quale disco: uno USB, riconosciuto da quello che c'è dentro. Uno interno solo se il GUID della sua tabella GPT è quello
dell'immagine scritta per questa prova (sta nel manifesto della chiavetta: nasce a caso con l'immagine, quindi Windows e gli
altri macOS non possono averlo e non si aprono nemmeno in lettura), se dentro c'è quello che ci deve essere e se chi è al PC ne
scrive il nome. Finché la voce è aperta il kernel tiene TUTTI i dischi interni in sola lettura (blockdev --setro); quello
della prova si riapre solo durante ogni scrittura. Se un disco interno non si riesce a proteggere, valgono solo quelli USB.

Quale scheda: con due schede montate il firmware può accendere la schermata d'avvio su quella sbagliata, e NVClean la vuole
nella BAR1 della sua. Si confronta l'indirizzo dato dal firmware a Linux con le BAR di ogni scheda; nel dubbio non si prepara.

Perché questo ordine nella partizione EFI: il caricatore di Anathema (0.1.5, take_try) prende xkc-try.bin anche se
xargs-try.txt non c'è, e NVClean senza argomenti accende subito lo schermo della scheda. Quindi argomenti, rapporto e
guardiano prima; la collezione sotto un altro nome, riletta dal disco; il nome vero per ultimo. Per togliere: al contrario.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shlex
import subprocess
import tarfile
import time
from pathlib import Path

import hmlanathema as hana
import hmlsys as hs

# il pacchetto e i due file di NVClean 39f8921 (tools/fetch_firmware.sh di anathema-drivers): grandezza e SHA-256
PACCHETTO = ("NVIDIA-Linux-x86_64-620.70.06.run", 549_763_565, "29118e3abd08c07559bcca3d9c76238d039490af0362a2e5bcfcbe7204afd4b1")
FIRMWARE = {
    "gsp_tu10x.bin": (16_692_112, "92af243e48c22325568ce24ef2edf5fa257b9bacc10a18fd38342cddeaf83fd8"),
    "ucodes_tu10x.bin": (12_532_480, "db482009e834e26e901bfdf1f3428d1ab54b59b645ea9b987d0f6f14f4567a4f"),
}
LICENZA = "NVIDIA-Driver-License.txt"       # il nome che usa NVClean
LICENZA_MAX = 1 << 20
CARTELLE = ("NVIDIA", "Pacchetto-NVIDIA", "")               # dove si cerca il pacchetto, sulla chiavetta
NVCLEAN = "/private/var/db/nvclean"
REGISTRI_MAC = ("nvclean.state", "nvclean.prev.state", "nvclean.history", "nvclean.gpu")       # in /private/var/db

ETICHETTA_PROVA = "HML-PROVA"        # FAT32: il pacchetto (lo copia il proprietario da Windows) e i registri
ETICHETTA_PEZZI = "HML-NVIDIA"       # ext4: Alpine con anathema-media e la collezione di prova
PEZZI = "nvidia"                     # cartella in /work, con manifesto.json
FORMATO = 1

RADICE = Path("/")                   # le prove la cambiano: sotto ci sono sys/bus/pci, sys/firmware/efi e sys/kernel/boot_params
SCHEDE = range(0x1E00, 0x2200)       # Turing: TU102..TU117

GUARDIANO = 1200                     # secondi: poi macOS si riavvia SEMPRE, anche se va tutto bene (xwatchdog-try)
GUARDIANO_METAL = 2700               # solo nella fase di Metal: chi è al PC scrive i comandi a mano
MARGINE_EFI = 8 << 20
MARGINE_APFS = 64 << 20

TRY, TRY_TMP, TRIED = "xkc-try.bin", "xkc-try.tmp", "xkc-tried.bin"
ARGS_TRY, ARGS_TRIED = "xargs-try.txt", "xargs-tried.txt"
STATO = "hml-nvidia.json"
STABILI = ("xkc.bin", "xargs.txt")
REGISTRI_EFI = ("boot-try.log", "boot.log", "report.txt", "kernel-prev.log")

FASI = {
    1: ("NVClean spento", ("nvc=0",)),
    2: ("solo il processore della scheda, senza toccare lo schermo", ("nvc_gsponly=1", "nvc_sync=1")),
    3: ("lo schermo, senza Metal", ("nvc_gpuclient=0",)),
    4: ("lo schermo, da PC freddo", ("nvc_gpuclient=0",)),
    # da qui in poi serve il foglio PER-CHI-STA-AL-PC-METAL.md
    5: ("la scheda fa i primi lavori, da sola", ("nvc_gpuclient=0", "nvc_gputest=1")),
    6: ("la scheda lavora più a lungo, con un errore fatto apposta", ("nvc_gpuclient=0", "nvc_gputest=3", "nvc_gputest_fault=1")),
    7: ("Metal per i singoli programmi", ("anametal=1", "kernel_stack_pages=8", "nvc_clientlog=1")),
}
FASI_SCHERMO = 4                     # le prime, quelle del foglio PER-CHI-STA-AL-PC.md
PASSI_GPU = {5: 9, 6: 11}            # quanti passi deve avere nvclean.gpu (README di NVClean, «The GPU test»)
FASE_METAL = 7
RIUSCITA, FALLITA, NON_PARTITA, NON_CHIARA = "riuscita", "non riuscita", "non partita", "non chiara"


class Errore(Exception):
    """Un motivo da dire a chi sta al PC. Quando esce, macOS è com'era (se no il messaggio lo dice)."""


def _sha(path: Path, avanti=None) -> str:
    h, fatti = hashlib.sha256(), 0
    with open(path, "rb") as fh:
        while b := fh.read(4 << 20):
            h.update(b)
            fatti += len(b)
            if avanti:
                avanti(fatti)
    return h.hexdigest()


# --------------------------------------------------------------------------
# La scheda e i dischi (solo lettura)
# --------------------------------------------------------------------------

NOMI = {"1002": "AMD Radeon", "10de": "NVIDIA", "8086": "grafica Intel del processore"}
MEMORIA, SENZA_POSTO = 0x200, 0x20000000                    # IORESOURCE_MEM e IORESOURCE_UNSET di Linux


def schermi() -> list[dict]:
    """Le schede video del PC: {'id': «10de:2184», 'nome', 'turing', 'barre': {numero: (inizio, fine)}}."""
    out = []
    for d in sorted((RADICE / "sys/bus/pci/devices").glob("*")):
        try:
            v, p, c = (int((d / n).read_text(), 16) for n in ("vendor", "device", "class"))
        except (OSError, ValueError):
            continue
        if c >> 16 != 3:
            continue
        barre = {}
        for n, riga in enumerate(_leggi(d / "resource").splitlines()[:6]):
            try:
                da, a, tipo = (int(x, 16) for x in riga.split())
            except ValueError:
                continue
            if tipo & MEMORIA and not tipo & SENZA_POSTO and da:
                barre[n] = (da, a)
        out.append({"id": f"{v:04x}:{p:04x}", "nome": NOMI.get(f"{v:04x}", "altra scheda video"),
                    "turing": v == 0x10DE and p in SCHEDE, "barre": barre})
    return out


def schede() -> list[str]:
    """Le schede video NVIDIA Turing del PC, «10de:2184»."""
    return [s["id"] for s in schermi() if s["turing"]]


def schermata() -> dict:
    """La schermata d'avvio che il firmware ha dato a Linux (screen_info in testa a boot_params): {'dove','modo','bit'}, {} se non
    è quella di un avvio UEFI."""
    try:
        b = (RADICE / "sys/kernel/boot_params/data").read_bytes()[:0x40]
    except OSError:
        return {}
    if len(b) < 0x40 or b[0x0F] != 0x70:                    # VIDEO_TYPE_EFI
        return {}
    numero = lambda da, n: int.from_bytes(b[da:da + n], "little")       # noqa: E731
    dove = numero(0x18, 4) | (numero(0x3A, 4) << 32 if numero(0x36, 4) & 2 else 0)
    return {"dove": dove, "modo": f"{numero(0x12, 2)}x{numero(0x14, 2)}", "bit": numero(0x16, 2)} if dove else {}


def di_chi(indirizzo: int, tutte: list[dict]) -> dict | None:
    """La scheda video che ha quell'indirizzo in una sua BAR."""
    return next((s for s in tutte if any(da <= indirizzo <= a for da, a in s["barre"].values())), None)


def quadro() -> dict:
    """{'schermi','schermata','su': la scheda con la schermata d'avvio o None,'certo','perche'}; perche vuoto = si può provare."""
    tutte, b = schermi(), schermata()
    su = di_chi(b["dove"], tutte) if b else None
    q = {"schermi": tutte, "schermata": b, "su": su, "certo": bool(su), "perche": ""}
    if not any(s["turing"] for s in tutte):
        q["perche"] = "In questo PC non vedo una scheda NVIDIA GTX 16 o RTX 20."
    elif not (RADICE / "sys/firmware/efi").exists():
        q["perche"] = ("La chiavetta è partita nel modo vecchio (CSM o Legacy). Nel BIOS spegni il CSM, poi all'accensione scegli la "
                       "voce UEFI della chiavetta.")
    elif su and not su["turing"]:
        q["perche"] = spiega(su)
    elif not su:
        if len(tutte) == 1:                                 # una scheda sola: la schermata non può essere altrove
            q["su"] = tutte[0]
        else:
            q["perche"] = ("Ci sono due schede video e non riesco a capire quale ha la schermata d'avvio. A PC spento e senza spina "
                           "togli quella che non è la GTX, poi riparti dalla chiavetta.")
    return q


def spiega(altra: dict) -> str:
    return (f"La schermata d'avvio è sulla scheda {altra['nome']} ({altra['id']}), non sulla GTX: così il driver NVIDIA non può partire.\n"
            "  1. Attacca il monitor solo alla GTX. Nel BIOS metti la GTX come uscita video primaria: «Initiate Graphic Adapter» su PEG,\n"
            "     con la GTX nello slot lungo più vicino al processore. Poi riparti dalla chiavetta.\n"
            f"  2. Se non basta: a PC spento e senza spina togli la {altra['nome']}, e riprova.")


@contextlib.contextmanager
def montata(dev: str, tipo: str, scrivi: bool = False):
    """La cartella con dentro la partizione, o None se non si apre. All'uscita è tutto sul disco."""
    mnt = hs.RUN / "nvidia" / Path(dev).name
    mnt.mkdir(parents=True, exist_ok=True)
    if hana._mounted(mnt):
        hs.run(["umount", str(mnt)], timeout=60)
    rc, out = hs.run(["mount", "-t", tipo, "-o", "rw" if scrivi else "ro", dev, str(mnt)], timeout=60)
    if rc != 0:
        hs.log(f"nvidia mount {dev}: {out.strip()}")
    try:
        yield mnt if rc == 0 else None
    finally:
        if rc == 0:
            if scrivi:
                os.sync()
            rc, out = hs.run(["umount", str(mnt)], timeout=180)
            if rc != 0:
                hs.log(f"nvidia umount {dev}: {out.strip()}")


def _percorso(p: dict) -> str:
    return p.get("path") or f"/dev/{p.get('name')}"


def _leggi(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _json(path: Path) -> dict:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _uuid_avvio(args: str) -> str:
    m = re.search(r"(?:^|\s)boot-uuid=([0-9A-Fa-f-]{36})(?=\s|$)", args)
    return m.group(1).upper() if m else ""


def _guid(dev: str) -> str:
    """Il GUID della tabella GPT del disco, come lo ha già letto il sistema."""
    rc, out = hs.run(["lsblk", "-dnro", "PTUUID", dev], timeout=10)
    return out.strip().upper() if rc == 0 and re.fullmatch(r"[0-9A-Fa-f-]{36}", out.strip()) else ""


def _sola_lettura(dev: str) -> bool:
    rc, out = hs.run(["blockdev", "--getro", dev], timeout=10)
    return rc == 0 and out.strip() == "1"


def _interni() -> list[tuple[dict, list[dict]]]:
    """I dischi non USB, con le partizioni; non quello da cui è partita la live. Solo l'elenco: non si apre niente."""
    tutti, boot = hana._lsblk(), hs.boot_disk()
    return [(d, [p for p in tutti if p["_disk"].get("name") == d.get("name") and p is not d]) for d in tutti
            if d.get("type") == "disk" and (d.get("tran") or "").lower() != "usb" and d.get("name") != boot and int(d.get("size") or 0)
            and not re.match(r"(loop|ram|zram|sr|fd)\d", str(d.get("name")))]


@contextlib.contextmanager
def protetti():
    """Finché dura, il kernel rifiuta le scritture su tutti i dischi interni. Dà True se è riuscito con tutti."""
    global _confermato
    nostri, tutti = [], True
    for d, parti in _interni():
        dev = _percorso(d)
        if any(p.get("mountpoint") for p in (d, *parti)):       # in uso dalla live: non si cambia sotto i piedi
            tutti = False
        elif not _sola_lettura(dev):
            hs.run(["blockdev", "--setro", dev], timeout=10)
            if _sola_lettura(dev):
                nostri.append(dev)
            else:
                tutti = False
    try:
        yield tutti
    finally:
        _confermato = None
        for dev in nostri:                                  # la guida, dopo, deve poter installare su un disco interno
            hs.run(["blockdev", "--setrw", dev], timeout=10)


_confermato: tuple[str, str] | None = None                  # (disco, GUID) di quello interno, dopo che la persona ne ha scritto il nome


def da_confermare(d: dict) -> bool:
    return d["interno"] and _confermato != (d["disco"], d["gpt"])


def conferma(d: dict, scritto: str) -> bool:
    global _confermato
    uguale = bool(d["nome"]) and " ".join(scritto.split()).casefold() == d["nome"].casefold()
    if uguale:
        _confermato = (d["disco"], d["gpt"])
    return uguale


@contextlib.contextmanager
def scrivibile(d: dict):
    """Ogni scrittura sul disco della prova passa di qui. Quello interno si riapre solo adesso, e solo se è ancora lui."""
    if not d["interno"]:
        yield
        return
    if da_confermare(d):
        raise Errore("Il disco interno non è stato confermato. Non ho scritto niente.")
    altri = [_percorso(x) for x, _ in _interni() if _percorso(x) != d["disco"]]
    if _guid(d["disco"]) != d["gpt"] or not all(map(_sola_lettura, (d["disco"], *altri))):
        raise Errore("I dischi interni sono cambiati rispetto a prima. Torna alla guida e ricomincia. Non ho scritto niente.")
    try:
        rc, out = hs.run(["blockdev", "--setrw", d["disco"]], timeout=10)
        if rc != 0:
            raise Errore("Il disco interno non accetta scritture. Non ho scritto niente.")
        yield
    finally:
        os.sync()
        hs.run(["blockdev", "--setro", d["disco"]], timeout=10)


def _esamina(disco: dict, parti: list[dict], man: dict, interno: bool = False) -> dict:
    """Un disco che può essere quello della prova: {'disco','nome','efi','apfs','interno','gpt','perche'}; perche vuoto = è lui."""
    d = {"disco": _percorso(disco), "nome": " ".join(str(disco.get("model") or "").split()), "byte": int(disco.get("size") or 0),
         "efi": "", "apfs": "", "volume": "", "perche": "", "nostro": False, "interno": interno, "gpt": man["gpt"].upper() if interno else ""}
    tipi = [(p.get("parttype") or "").lower() for p in parti]
    efi = [p for p, t in zip(parti, tipi) if t == hana.GPT_EFI]
    apfs = [p for p, t in zip(parti, tipi) if t == hana.GPT_APFS]
    if len(efi) != 1 or len(apfs) != 1 or len(parti) != 2:
        d["perche"] = "non ha solo le due partizioni di macOS 27: può avere dati di altri"
        return d
    d["efi"], d["apfs"] = _percorso(efi[0]), _percorso(apfs[0])
    # apfs-edit non sa quanto è lunga una partizione (per Linux un dispositivo «è lungo 0»): vuole il disco e il numero, e legge la GPT
    d["volume"] = f"{d['disco']}@p{re.search(r'[0-9]+$', d['apfs']).group()}"
    with montata(d["efi"], "vfat") as m:
        if m is None:
            d["perche"] = "la sua partizione di avvio non si apre"
            return d
        a = m / "anathema"
        if not all((a / n).is_file() for n in ("xkernel", *STABILI)):
            d["perche"] = "non ha il caricatore di Anathema"
            return d
        for altro in ("EFI/Microsoft", "EFI/OC"):
            if (m / altro).exists():
                d["perche"] = "dentro c'è l'avvio di un altro sistema"
                return d
        d["nostro"] = True
        commit = (_json(a / hana.INSTALLED).get("anathema") or {}).get("commit")
        if commit != man["anathema"]:
            d["perche"] = "il suo macOS 27 non è di Anathema " + man["anathema"][:7]
        elif _uuid_avvio(_leggi(a / "xargs.txt")) != man["uuid"].upper():
            d["perche"] = "la collezione di prova è fatta per un'altra copia di macOS 27"
        elif _sha(a / "xkc.bin") not in man["stabili"]:
            d["perche"] = "la sua collezione stabile non è quella con cui è stata preparata la prova"
    if interno and not d["perche"]:                         # un altro macOS aggiunto dopo nello stesso contenitore: non si tocca
        rc, out = am("apfs-edit", d["volume"])
        volumi = re.findall(r'^\s*volume "(.*)" role (\S+)', out, re.M)      # quello di Anathema può essere senza ruolo
        if rc != 0 or [n for n, _ in volumi].count("M27") != 1 or any(r == "system" and n != "M27" for n, r in volumi):
            d["perche"] = "nel suo contenitore non c'è solo il macOS 27 della prova"
    return d


def dischi(man: dict) -> list[dict]:
    """I dischi USB, tranne quello della live, e quello interno solo se ha il GUID della prova. Gli altri interni (Windows, l'altro
    macOS) non si aprono e non si elencano."""
    tutti = hana._lsblk()
    boot, out = hs.boot_disk(), []
    for d in tutti:
        if d.get("type") != "disk" or (d.get("tran") or "").lower() != "usb" or d.get("name") == boot or not int(d.get("size") or 0):
            continue
        parti = [p for p in tutti if p.get("type") == "part" and p["_disk"].get("name") == d.get("name")]
        if any((p.get("label") or "") in (ETICHETTA_PROVA, ETICHETTA_PEZZI, hana.STICK_LABEL) for p in parti):
            continue                                        # la chiavetta stessa, quando la live non sa da dove è partita
        if any(p.get("mountpoint") for p in parti):
            continue
        out.append(_esamina(d, parti, man))
    interni = _interni() if man.get("gpt") else []
    nomi = [" ".join(str(d.get("model") or "").split()).casefold() for d in tutti if d.get("type") == "disk"]
    for d, parti in interni:
        if _guid(_percorso(d)) != man["gpt"].upper():
            continue
        nome = " ".join(str(d.get("model") or "").split())
        perche = "è in uso dalla live" if any(p.get("mountpoint") for p in (d, *parti)) else \
            "non riesco a mettere al sicuro tutti gli altri dischi interni: serve un disco USB" if not all(_sola_lettura(_percorso(x)) for x, _ in interni) else \
            "ha lo stesso nome di un altro disco: attaccalo da solo" if not nome or nomi.count(nome.casefold()) != 1 else ""
        out.append(_esamina(d, parti, man, True) if not perche else {"disco": _percorso(d), "nome": nome, "perche": perche, "interno": True})
    return out


def disco_della_prova(man: dict) -> dict:
    trovati = dischi(man)
    buoni = [d for d in trovati if not d["perche"]]
    if len(buoni) > 1:
        raise Errore("Ci sono due dischi con il macOS 27 della prova: staccane uno e riprova. Non ho scritto niente.")
    if buoni:
        return buoni[0]
    righe = [f"  - {d['nome'] or d['disco']}{' (interno)' if d['interno'] else ''}: {d['perche']}" for d in trovati]
    altri = len(_interni()) - sum(d["interno"] for d in trovati)
    raise Errore("Non trovo il disco con il macOS 27 della prova. Attaccalo e riprova. Non ho scritto niente."
                 + ("\nDischi guardati:\n" + "\n".join(righe) if righe else "")
                 + (f"\nDischi interni non aperti, perché non sono quello della prova: {altri}." if altri else ""))


def altri_interni(d: dict) -> int:
    """Quanti dischi interni ci sono oltre a quello della prova: macOS 27, quando è acceso, li vede e può aprirli."""
    return sum(_percorso(x) != d["disco"] for x, _ in _interni())


# --------------------------------------------------------------------------
# I pezzi della prova sulla chiavetta
# --------------------------------------------------------------------------

def _con_etichetta(nome: str, tipi: tuple[str, ...]) -> str:
    boot = hs.boot_disk()
    p = [p for p in hana._lsblk() if p.get("type") == "part" and (p.get("label") or "") == nome and (p.get("fstype") or "") in tipi]
    p.sort(key=lambda x: x["_disk"].get("name") != boot)
    return _percorso(p[0]) if p else ""


def partizione_prova() -> str:
    return _con_etichetta(ETICHETTA_PROVA, ("vfat",))


def disponibile() -> bool:
    """La voce di F9 c'è solo sulla chiavetta della prova."""
    return bool(partizione_prova() and _con_etichetta(ETICHETTA_PEZZI, ("ext4",)))


def pezzi() -> tuple[Path, dict]:
    """(cartella, manifesto) della collezione di prova; apre la partizione degli attrezzi."""
    dev = _con_etichetta(ETICHETTA_PEZZI, ("ext4",))
    if not dev:
        raise Errore("Su questa chiavetta non ci sono i pezzi della prova NVIDIA.")
    ok, msg = hana.open_stick_copy(dev)
    if not ok:
        raise Errore(msg)
    cartella = hana.chroot_dir() / "work" / PEZZI
    return cartella, manifesto(cartella)


def manifesto(cartella: Path) -> dict:
    """manifesto.json lo scrive tools/ricerca-nvidia/pc-1660/manifesto.py, insieme alla collezione."""
    m = _json(cartella / "manifesto.json")
    k = m.get("collezione") if isinstance(m.get("collezione"), dict) else {}
    esa = lambda s, n: isinstance(s, str) and re.fullmatch(rf"[0-9a-f]{{{n}}}", s)       # noqa: E731
    buono = (m.get("formato") == FORMATO and esa(m.get("anathema"), 40) and re.fullmatch(r"[0-9A-Fa-f-]{36}", str(m.get("uuid")))
             and re.fullmatch(r"([0-9A-Fa-f-]{36})?", str(m.get("gpt", ""))) and isinstance(m.get("stabili"), list) and m["stabili"] and all(esa(s, 64) for s in m["stabili"])
             and re.fullmatch(r"[\w.-]+", str(k.get("file"))) and isinstance(k.get("byte"), int) and esa(k.get("sha256"), 64))
    if not buono:
        raise Errore("I pezzi della prova sulla chiavetta sono incompleti: la chiavetta va rifatta.")
    if k["sha256"] in m["stabili"]:
        raise Errore("La collezione di prova è uguale a quella stabile: la chiavetta va rifatta.")
    return m


def am(*args: str, timeout: float = 600) -> tuple[int, str]:
    """anathema-media dentro l'Alpine della chiavetta."""
    return hana.in_chroot(" ".join(["/work/metal/anathema-media", *map(shlex.quote, args)]), timeout=timeout)


@contextlib.contextmanager
def in_memoria(mb: int = 96):
    """Una cartella in memoria visibile dall'Alpine della chiavetta: i file di NVIDIA non toccano mai la chiavetta."""
    dentro = "/work/nvidia-memoria"
    qui = hana.chroot_dir() / dentro[1:]
    qui.mkdir(parents=True, exist_ok=True)
    rc, out = hs.run(["mount", "-t", "tmpfs", "-o", f"size={mb}m,mode=700", "hml-nvidia", str(qui)], timeout=20)
    if rc != 0:
        raise Errore("Non c'è abbastanza memoria libera. macOS resta com'era.")
    try:
        yield qui, dentro
    finally:
        hs.run(["umount", str(qui)], timeout=30)


# --------------------------------------------------------------------------
# 1. Il pacchetto di NVIDIA: licenza e i due file
# --------------------------------------------------------------------------

@contextlib.contextmanager
def pacchetto():
    """Il file del pacchetto sulla chiavetta, aperta in sola lettura. Si guarda solo la grandezza: l'impronta la fa controlla()."""
    dev = partizione_prova()
    if not dev:
        raise Errore(f"Non trovo la parte {ETICHETTA_PROVA} della chiavetta. macOS resta com'era.")
    with montata(dev, "vfat") as m:
        if m is None:
            raise Errore(f"La parte {ETICHETTA_PROVA} della chiavetta non si apre. macOS resta com'era.")
        trovati = [f for c in CARTELLE if (m / c).is_dir() for f in sorted((m / c).glob("*.run")) if f.is_file()]
        giusti = [f for f in trovati if f.stat().st_size == PACCHETTO[1]]
        if not giusti:
            if trovati:
                raise Errore(f"Il file {trovati[0].name} non è il pacchetto giusto o è copiato a metà: serve {PACCHETTO[0]}, "
                             f"di {PACCHETTO[1]} byte. macOS resta com'era.")
            raise Errore(f"Manca il pacchetto di NVIDIA: copia {PACCHETTO[0]} nella cartella NVIDIA della parte "
                         f"{ETICHETTA_PROVA} della chiavetta. macOS resta com'era.")
        yield giusti[0]


def controlla(file: Path, avanti=None) -> None:
    try:
        giusta = _sha(file, avanti) == PACCHETTO[2]
    except OSError as exc:
        hs.log(f"nvidia pacchetto: {exc}")
        raise Errore("Il pacchetto non si legge fino in fondo: la chiavetta può essere rovinata. macOS resta com'era.") from None
    if not giusta:
        raise Errore("L'impronta del pacchetto è sbagliata: il file è rovinato o non è quello di NVIDIA. Copialo di nuovo. "
                     "macOS resta com'era.")


def _coda(fh) -> int:
    """Dove comincia il tar compresso: lo dice «skip=» nella testa dello script, che si legge e non si esegue."""
    testa = fh.read(1 << 20)
    m = re.search(rb"^skip=(\d{1,6})$", testa, re.M)
    if not m:
        raise Errore("Il pacchetto non è fatto come mi aspetto. macOS resta com'era.")
    da = 0
    for _ in range(int(m.group(1)) - 1):
        da = testa.find(b"\n", da) + 1
        if not da:
            raise Errore("Il pacchetto non è fatto come mi aspetto. macOS resta com'era.")
    if testa[da:da + 4] != b"\x28\xb5\x2f\xfd":
        raise Errore("Il pacchetto non è compresso come mi aspetto. macOS resta com'era.")
    return da


@contextlib.contextmanager
def _aperto(file: Path):
    """Il tar del pacchetto, in sequenza: zstd di Python (3.14 in poi) o il programma zstd."""
    with open(file, "rb", buffering=0) as fh:
        fh.seek(_coda(fh))
        try:
            from compression import zstd
        except ImportError:
            zstd = None
        if zstd:
            with zstd.open(fh, "rb") as z, tarfile.open(fileobj=z, mode="r|") as t:
                yield t
            return
        try:
            p = subprocess.Popen(decompressore(), stdin=fh, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError:
            raise Errore("In questa live manca zstd: il pacchetto non si può aprire. macOS resta com'era.") from None
        try:
            with tarfile.open(fileobj=p.stdout, mode="r|") as t:
                yield t
        finally:
            p.kill()
            p.stdout.close()
            p.wait()


def decompressore() -> list[str]:
    return ["zstd", "-dc"]


def _nome(m: tarfile.TarInfo) -> str:
    """Il percorso nel pacchetto, senza «./» e senza l'eventuale cartella che contiene tutto."""
    parti = [x for x in m.name.split("/") if x not in ("", ".")]
    if len(parti) > 1 and parti[0].startswith("NVIDIA-Linux-"):
        parti = parti[1:]
    return "/".join(parti)


def _prendi(file: Path, voluti: dict[str, int]) -> dict[str, bytes]:
    """{percorso: contenuto} dei soli file voluti (con la grandezza massima), tenuti in memoria."""
    out: dict[str, bytes] = {}
    try:
        with _aperto(file) as t:
            for m in t:
                n = _nome(m)
                if n not in voluti or not m.isreg():
                    continue
                if n in out or m.size > voluti[n]:
                    raise Errore(f"Nel pacchetto {n} non è come mi aspetto. macOS resta com'era.")
                out[n] = t.extractfile(m).read()
                if len(out) == len(voluti):
                    break
    except (tarfile.TarError, EOFError, OSError, ValueError) as exc:
        hs.log(f"nvidia pacchetto: {exc}")
        raise Errore("Il pacchetto non si apre fino in fondo. macOS resta com'era.") from None
    except Exception as exc:                                # compression.zstd.ZstdError: in Python vecchi non esiste
        if type(exc).__name__ != "ZstdError":
            raise
        hs.log(f"nvidia pacchetto: {exc}")
        raise Errore("Il pacchetto non si apre fino in fondo. macOS resta com'era.") from None
    mancano = sorted(set(voluti) - set(out))
    if mancano:
        raise Errore(f"Nel pacchetto manca {', '.join(mancano)}. macOS resta com'era.")
    return out


def licenza(file: Path) -> bytes:
    """Il testo intero della licenza, com'è nel pacchetto."""
    testo = _prendi(file, {"LICENSE": LICENZA_MAX})["LICENSE"]
    if b"NVIDIA" not in testo or b"\0" in testo:
        raise Errore("Nel pacchetto non trovo la licenza di NVIDIA: senza, non vado avanti. macOS resta com'era.")
    return testo


def firmware(file: Path) -> dict[str, bytes]:
    presi = _prendi(file, {f"firmware/{n}": g for n, (g, _) in FIRMWARE.items()})
    out = {}
    for n, (g, sha) in FIRMWARE.items():
        b = presi[f"firmware/{n}"]
        if len(b) != g or hashlib.sha256(b).hexdigest() != sha:
            raise Errore(f"{n} non è quello con cui è stato provato il driver (impronta sbagliata). macOS resta com'era.")
        out[n] = b
    return out


def accettata(risposta: str) -> bool:
    """Solo la parola intera, scritta da chi legge: Invio da solo, «s» o «ok» non bastano."""
    return risposta.strip().upper() == "ACCETTO"


def contenitore(d: dict) -> int:
    """Byte liberi nel contenitore APFS; Errore se non è pronto a essere scritto (macOS non spento bene)."""
    rc, out = am("apfs-edit", d["volume"])
    m = re.search(r"blocks of (\d+) bytes, (\d+) free", out)
    if rc != 0 or not m:
        hs.log(f"nvidia apfs {d['apfs']}: {out.strip()[-400:]}")
        raise Errore("Il volume di macOS 27 non si legge. Non ho scritto niente.")
    if "cleanly unmounted\n" not in out + "\n" or "  not editable" in out:
        raise Errore("macOS 27 non è stato spento bene l'ultima volta. Avvia il macOS normale, spegni dal menu Apple e "
                     "torna qui. Non ho scritto niente.")
    if not re.search(r'volume "M27" role .*(?<!not )editable$', out, re.M):
        hs.log(f"nvidia apfs {d['apfs']}: {out.strip()[-400:]}")
        raise Errore("Sul disco non c'è il volume M27 di macOS 27, o non si può scrivere. Non ho scritto niente.")
    return int(m.group(1)) * int(m.group(2))


def estrai(d: dict, percorso: str, dentro: str, qui: Path) -> bytes | None:
    """Un file del volume di macOS, letto senza montarlo. None se non c'è."""
    rc, out = am("extract", d["apfs"], percorso, "--out", f"{dentro}/letto")
    f = qui / "letto"
    try:
        return f.read_bytes() if rc == 0 else None
    except OSError:
        return None
    finally:
        f.unlink(missing_ok=True)


def firmware_pronto(d: dict) -> bool:
    """I due file nel volume di macOS sono quelli giusti, per intero."""
    with in_memoria() as (qui, dentro):
        for n, (g, sha) in FIRMWARE.items():
            b = estrai(d, f"{NVCLEAN}/{n}", dentro, qui)
            if b is None or len(b) != g or hashlib.sha256(b).hexdigest() != sha:
                return False
    return True


def metti_firmware(d: dict, testo: bytes, file: dict[str, bytes]) -> None:
    """Licenza e firmware in /private/var/db/nvclean, in una sola transazione di apfs-edit: se va via la corrente a metà, o
    ci sono tutti o non è cambiato niente. Poi si rileggono dal disco."""
    tutti = {**file, LICENZA: testo}
    serve = sum(map(len, tutti.values())) + MARGINE_APFS
    libero = contenitore(d)
    if libero < serve:
        raise Errore(f"Sul disco di macOS 27 non c'è posto: ne servono {hs.human_size(serve)}, ce ne sono "
                     f"{hs.human_size(libero)}. Non ho scritto niente.")
    with in_memoria() as (qui, dentro):
        ops = [] if am("apfs-edit", d["volume"], "--volume", "M27", "stat", NVCLEAN)[0] == 0 else \
            ["mkdir", NVCLEAN, "--mode", "755", "--owner", "0:0"]
        for n, b in tutti.items():
            (qui / n).write_bytes(b)
            ops += ["put", f"{NVCLEAN}/{n}", "--from", f"{dentro}/{n}", "--mode", "644", "--owner", "0:0"]
        with scrivibile(d):
            rc, out = am("apfs-edit", d["volume"], "--volume", "M27", *ops)
            os.sync()
        for dev in (d["disco"], d["apfs"]):                  # si rilegge dal disco, non dalla memoria
            hs.run(["blockdev", "--flushbufs", dev], timeout=60)
        if rc != 0:
            hs.log(f"nvidia firmware: {out.strip()[-600:]}")
            raise Errore("La scrittura non è riuscita. macOS resta com'era: il volume si aggiorna tutto insieme o per niente.")
        for n in tutti:
            (qui / n).unlink()
        for n, b in tutti.items():
            rc, out = am("apfs-edit", d["volume"], "--volume", "M27", "stat", f"{NVCLEAN}/{n}")
            if estrai(d, f"{NVCLEAN}/{n}", dentro, qui) != b or rc != 0 or " mode 100644 uid 0 gid 0 " not in out:
                raise Errore(f"Ho scritto {n}, ma riletto non è uguale: il disco può essere rovinato. Non fare la prova. Il "
                             "macOS normale non usa quei file.")


def togli_firmware(d: dict) -> bool:
    """Toglie i file di NVIDIA dal volume di macOS. False se non c'erano."""
    contenitore(d)
    ci_sono = [n for n in (*FIRMWARE, LICENZA) if am("apfs-edit", d["volume"], "--volume", "M27", "stat", f"{NVCLEAN}/{n}")[0] == 0]
    if not ci_sono:
        return False
    with scrivibile(d):
        rc, out = am("apfs-edit", d["volume"], "--volume", "M27", *[x for n in ci_sono for x in ("rm", f"{NVCLEAN}/{n}")])
        os.sync()
    if rc != 0:
        hs.log(f"nvidia firmware: {out.strip()[-600:]}")
        raise Errore("Non sono riuscito a togliere i file di NVIDIA. macOS normale non li usa.")
    return True


# --------------------------------------------------------------------------
# 2. La prova: una sola partenza
# --------------------------------------------------------------------------

def _scrivi(path: Path, dati: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as fh:
        fh.write(dati)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


@contextlib.contextmanager
def _efi(d: dict, scrivi: bool = False):
    with scrivibile(d) if scrivi else contextlib.nullcontext(), montata(d["efi"], "vfat", scrivi) as m:
        yield m


def _apri(m: Path | None) -> Path:
    if m is None:
        raise Errore("La partizione di avvio del disco di macOS 27 non si apre: serve l'assistenza. Non ho scritto niente.")
    return m / "anathema"


def _impronte(a: Path) -> dict[str, str]:
    return {n: _sha(a / n) for n in STABILI}


def stato(d: dict) -> dict:
    """{'prova','fase','stato','esiti', ...} dalla partizione EFI, più quello che c'è davvero."""
    with _efi(d) as m:
        a = _apri(m)
        s = _json(a / STATO)
        s.setdefault("esiti", {})
        s["in_attesa"] = (a / TRY).is_file()
        s["presa"] = (a / TRIED).is_file()
        return s


def prossima(s: dict) -> int:
    """La prima fase non ancora riuscita; dopo l'ultima = finite."""
    return next((f for f in FASI if s["esiti"].get(str(f)) != RIUSCITA), max(FASI) + 1)


def monitor() -> dict:
    """Su quale uscita della GTX è il monitor (hwprobe.nvidia, ricerca A50)."""
    from hwprobe import nvidia
    return nvidia.display_output(str(RADICE))


def domanda(doc: dict) -> dict:
    """La domanda da fare quando non è sicuro: {'text','choices','proposal'}, {} se è sicuro."""
    from hwprobe import nvidia
    return nvidia.question(doc)


def uscita(doc: dict, risposta: str = "") -> dict:
    """{'testo','piu'}: che cosa scrivere nel riassunto e che cosa aggiungere agli argomenti. Nel dubbio, come con l'HDMI."""
    from hwprobe import nvidia
    if risposta:
        return {"testo": {"hdmi": "HDMI", "dp": "DisplayPort"}.get(risposta, "non si sa") + " (detto da chi è al PC)", "piu": nvidia.answer_args(risposta)}
    return {"testo": nvidia.summary_value(doc) or "non si sa", "piu": nvidia.nvclean_args(doc or {"certain": False})}


def argomenti(stabili: str, fase: int, piu: list[str] = ()) -> str:
    """La riga di xargs.txt com'è, senza vecchi argomenti di NVClean, con quelli della fase. Via anche anfb=: il framebuffer
    generico di Anathema prenderebbe ogni scheda video, compresa una AMD rimasta nello slot. piu (nvc_60hz=1) solo con lo schermo."""
    nostri = della_fase(fase, piu)
    via = {"nvc", "anfb", "anametal", *(x.partition("=")[0] for x in nostri)}
    return " ".join([*[t for t in stabili.split() if not (t.startswith("nvc_") or "=" in t and t.partition("=")[0] in via)], *nostri])


RIPETI = "ripeti"


def della_fase(fase: int, piu: list[str] = ()) -> list[str]:
    """RIPETI: la prova della scheda si era fermata a metà. Con 1 e 3 NVClean la salterebbe; 2 e 4 sono le stesse prove, rifatte."""
    args = [re.sub(r"(?<=^nvc_gputest=)[13]$", lambda m: str(int(m[0]) + 1), x) if RIPETI in piu else x for x in FASI[fase][1]]
    return [*args, *(x for x in piu if fase >= 3 and x == "nvc_60hz=1")]


def guardiano(fase: int) -> int:
    return GUARDIANO_METAL if fase == FASE_METAL else GUARDIANO


def _schermata_mac(registro: str) -> int:
    """L'indirizzo della schermata d'avvio che il caricatore ha dato a macOS, 0 se non c'è."""
    m = re.search(r"^framebuffer: .* at 0x([0-9a-f]+) \(passed", registro, re.M)
    return int(m.group(1), 16) if m else 0


def senza_posto(q: dict) -> str:
    """Le BAR della scheda NVIDIA che servono (registri, memoria video, istanze) e non hanno un indirizzo."""
    s = next((x for x in (q["su"], *q["schermi"]) if x and x["turing"]), None)
    return ", ".join(str(n) for n in (0, 1, 3) if s and n not in s["barre"])


def _pulisci(a: Path, s: dict) -> None:
    """Toglie solo quello che la prova ha messo. La collezione per prima: senza, il resto non fa partire niente."""
    for n in (TRY, TRY_TMP):
        (a / n).unlink(missing_ok=True)
    os.sync()
    if (a / TRY).exists():
        raise Errore("Non riesco a togliere la prova dalla partizione di avvio: spegni e stacca il disco di macOS 27.")
    nostri = [TRIED, ARGS_TRY, ARGS_TRIED, "boot-try.log", "xwatchdog-try", f"{ARGS_TRY}.tmp", f"{STATO}.tmp", "xwatchdog-try.tmp"]
    if not s.get("xreport_c_era"):
        nostri += ["xreport", "xreport.tmp"]
    for n in nostri:
        (a / n).unlink(missing_ok=True)


def prepara(d: dict, fase: int, cartella: Path, man: dict, prima: dict | None = None, dove: dict | None = None) -> dict:
    """Mette la prova della fase nella partizione EFI. Restituisce lo stato scritto. prima: i registri di NVClean che ci
    sono già ({nome: impronta}), per riconoscere dopo quelli nuovi. dove: il monitor, da uscita()."""
    q = quadro()
    if q["perche"]:
        raise Errore(q["perche"] + "\nNon ho scritto niente.")
    if fase > 1 and (senza := senza_posto(q)):
        raise Errore(f"Il BIOS non ha dato posto in memoria alla scheda NVIDIA (BAR {senza}). Spegni, togli la spina per un minuto e riprova. "
                     "Se nel BIOS c'è la voce «Above 4G», accendila. Non ho scritto niente.")
    col = cartella / man["collezione"]["file"]
    byte, sha = man["collezione"]["byte"], man["collezione"]["sha256"]
    if not col.is_file() or col.stat().st_size != byte or _sha(col) != sha:
        raise Errore("La collezione di prova sulla chiavetta è rovinata: la chiavetta va rifatta. Non ho scritto niente.")
    with _efi(d) as m:
        a = _apri(m)
        s = _json(a / STATO)
        s.setdefault("esiti", {})
        if s.get("stato") == "pronta":
            raise Errore("C'è già una prova preparata: prima falla partire e leggi i registri, oppure annullala. Non ho scritto niente.")
        if s.get("stato") != "in preparazione" and any((a / n).exists() for n in (TRY, ARGS_TRY)):
            raise Errore("Nella partizione di avvio c'è già una prova di qualcun altro (per esempio «Processori»): prima va finita. "
                         "Non ho scritto niente.")
        if fase != prossima(s):
            raise Errore(f"Adesso tocca alla fase {prossima(s)}, non alla {fase}. Non ho scritto niente.")
        impronte, args = _impronte(a), _leggi(a / "xargs.txt").strip()
        if impronte["xkc.bin"] not in man["stabili"] or _uuid_avvio(args) != man["uuid"].upper():
            raise Errore("Il disco è cambiato rispetto a prima: non è più quello della prova. Non ho scritto niente.")
        if (altra := di_chi(_schermata_mac(_leggi(a / "boot.log")), q["schermi"])) and not altra["turing"]:
            raise Errore("L'ultima volta macOS 27 è partito con la schermata su un'altra scheda.\n" + spiega(altra) + "\nSe l'hai già sistemato, "
                         "fai partire una volta il macOS 27 normale, spegni dal menu Apple e riprova. Non ho scritto niente.")
    if fase > 1 and not firmware_pronto(d):
        raise Errore("Prima servono i file di NVIDIA (voce «Licenza e file di NVIDIA»). Non ho scritto niente.")
    piu, metal_prima = list((dove or {}).get("piu", ())), []
    if fase in PASSI_GPU and gpu_a_meta(d):
        piu.append(RIPETI)
    if fase == FASE_METAL:
        import nvidia_metal
        nvidia_metal.pronta(d)
        metal_prima = list(nvidia_metal.registri(d))
    riga, secondi = argomenti(args, fase, piu), guardiano(fase)

    try:
        with _efi(d, scrivi=True) as m:
            a = _apri(m)
            era = s.get("xreport_c_era") if s.get("stato") == "in preparazione" else (a / "xreport").exists()
            s = {"formato": FORMATO, "prova": int(s.get("prova") or 0) + 1, "fase": fase, "stato": "in preparazione",
                 "esiti": s["esiti"], "xreport_c_era": bool(era), "stabili": impronte, "collezione": sha, "prima": prima or {},
                 "monitor": (dove or {}).get("testo", ""), "argomenti": " ".join(della_fase(fase, piu)), "metal_prima": metal_prima}
            _scrivi(a / STATO, json.dumps(s, indent=1).encode())
            _pulisci(a, s)
            st = os.statvfs(a)
            libero, serve = st.f_bavail * st.f_frsize, 2 * byte + MARGINE_EFI
            if libero < serve:                  # il caricatore scrive xkc-tried.bin prima di togliere xkc-try.bin
                raise Errore(f"Nella partizione di avvio non c'è posto: ne servono {hs.human_size(serve)}, ce ne sono "
                             f"{hs.human_size(libero)}. Al prossimo avvio parte il macOS normale.")
            if not era:
                _scrivi(a / "xreport", b"1\n")
            _scrivi(a / "xwatchdog-try", b"%d\n" % secondi)
            _scrivi(a / ARGS_TRY, riga.encode())
            with open(col, "rb") as da, open(a / TRY_TMP, "wb") as fh:
                while b := da.read(4 << 20):
                    fh.write(b)
                fh.flush()
                os.fsync(fh.fileno())
        hs.run(["blockdev", "--flushbufs", d["efi"]], timeout=60)
        with _efi(d) as m:                      # si rilegge dal disco, non dalla memoria
            a = _apri(m)
            if _sha(a / TRY_TMP) != sha or _leggi(a / ARGS_TRY) != riga or _leggi(a / "xwatchdog-try").strip() != str(secondi) \
                    or not (a / "xreport").is_file() or _impronte(a) != impronte:
                raise Errore("Riletto, quello che ho scritto non è uguale: il disco può essere rovinato.")
        with _efi(d, scrivi=True) as m:
            a = _apri(m)
            s["stato"] = "pronta"
            _scrivi(a / STATO, json.dumps(s, indent=1).encode())
            os.sync()
            os.replace(a / TRY_TMP, a / TRY)
        with _efi(d) as m:
            a = _apri(m)
            if not (a / TRY).is_file() or (a / TRY).stat().st_size != byte or _impronte(a) != impronte:
                raise Errore("La prova non è arrivata intera nella partizione di avvio.")
    except (OSError, Errore) as exc:
        hs.log(f"nvidia prepara: {exc}")
        tolta = _annulla(d)
        motivo = str(exc) if isinstance(exc, Errore) else "La scrittura sul disco non è riuscita."
        raise Errore(motivo + (" Ho tolto tutto: parte il macOS normale." if tolta else
                               " Non sono riuscito a rimettere a posto: spegni, stacca il disco di macOS 27 e chiedi aiuto.")) from None
    return s


def _annulla(d: dict) -> bool:
    try:
        with _efi(d, scrivi=True) as m:
            a = _apri(m)
            s = _json(a / STATO)
            _pulisci(a, s)
            if s.get("stato"):
                s["stato"] = "annullata"
                _scrivi(a / STATO, json.dumps(s, indent=1).encode())
        with _efi(d) as m:
            return not (_apri(m) / TRY).exists()
    except (OSError, Errore) as exc:
        hs.log(f"nvidia annulla: {exc}")
        return False


def annulla(d: dict) -> None:
    """Torna indietro: toglie la prova, partita o no. xkc.bin e xargs.txt non sono mai cambiati."""
    if not _annulla(d):
        raise Errore("Non sono riuscito a togliere la prova. Spegni, stacca il disco di macOS 27 e chiedi aiuto.")


# --------------------------------------------------------------------------
# 3. I registri
# --------------------------------------------------------------------------

_TOGLI = (
    (re.compile(r"\b[0-9A-Fa-f]{8}-(?:[0-9A-Fa-f]{4}-){3}[0-9A-Fa-f]{12}\b"), "<codice>"),
    (re.compile(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b"), "<indirizzo di rete>"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"), "<indirizzo di rete>"),
    (re.compile(r"(?i)\b(serial(?: ?number)?|s/n|seriale|board id|edid|monitor name|vbios)\b\s*[:=]?\s*\S.*"), r"\1 <tolto>"),
    (re.compile(r"\b0x[0-9A-Fa-f]{5,}\b"), "0x<indirizzo>"),
    (re.compile(r"\b(?=[0-9A-Fa-f]*\d)[0-9A-Fa-f]{9,}\b"), "<numero>"),
    (re.compile(r"(?i)/Users/[^/\s]+"), "/Users/<utente>"),
)


def pulita(riga: str) -> str:
    """Una riga di registro che si può mostrare a tutti: niente codici, indirizzi, seriali, caratteri strani."""
    riga = "".join(c if 32 <= ord(c) < 127 or c in "àèéìòù" else " " for c in riga)
    for r, con in _TOGLI:
        riga = r.sub(con, riga)
    return " ".join(riga.split())[:200]


def campi(testo: str) -> dict:
    """La testa di nvclean.state (chiave spazio valore), più le righe utili delle tre parti."""
    out: dict = {"errori": []}
    parte = ""
    for r in testo.splitlines():
        if re.fullmatch(r"(pinned|errors|trace)[^:]*:", r.strip()):
            parte = r.strip().split()[0].rstrip(":")
        elif not parte:
            k, _, v = r.strip().partition(" ")
            if k in ("build", "result", "attempts", "stage"):
                out[k] = v.strip()
        elif parte == "errors" and r.strip():
            out["errori"].append(r.strip())
        if "bar1" not in out and (m := re.search(r"(?<!mock )BAR1 test: (PASSED|FAILED)", r)):
            out["bar1"] = m.group(1)
        if m := re.search(r"display: lit (\d{3,5}x\d{3,5})", r):
            out["acceso"] = m.group(1)
    return out


def _presa(boot_try: str, boot: str) -> tuple[bool, str]:
    """(il caricatore ha usato collezione e argomenti di prova, il motivo se li ha rifiutati)."""
    usate = [n for n in (TRY, ARGS_TRY) if re.search(rf"TEST BOOT: \S*{re.escape(n)} \(\d+ bytes\) used once", boot_try)]
    no = re.search(r"test boot: \S+ NOT used \(([^)]*)", boot_try + "\n" + boot)
    return len(usate) == 2, no.group(1) if no else ""


def giudizio(fase: int, f: dict) -> tuple[str, str]:
    """(esito, perché) da {'presa','rifiuto','nuovo','campi','scrivania','immagine'}; scrivania e immagine: True, False o None."""
    c = f["campi"] if f["nuovo"] else {}
    if not f["presa"]:
        return NON_PARTITA, f"il caricatore non ha usato i file di prova ({f['rifiuto'] or 'non lo dice il registro'})"
    if fase == 1:
        if f["nuovo"]:
            return FALLITA, "NVClean doveva restare spento e invece ha scritto il suo registro"
        if f["scrivania"]:
            return RIUSCITA, "macOS è arrivato alla Scrivania con la collezione di prova"
        return (NON_CHIARA, "non si sa se è arrivato alla Scrivania") if f["scrivania"] is None else \
            (FALLITA, "macOS non è arrivato alla Scrivania con la collezione di prova")
    if not c:
        return FALLITA, "NVClean non ha scritto il registro: macOS si è fermato prima, o il driver non ha preso la scheda"
    r = c.get("result", "")
    if r == "running":
        return FALLITA, "la partenza della scheda non è finita: l'ultimo punto è nel riassunto"
    if r == "skipped":
        return NON_CHIARA, "NVClean ha saltato la scheda per un avvio, dopo due partenze non finite: si ripete la stessa fase"
    if r == "failed":
        return FALLITA, "la scheda non è partita e NVClean ha rimesso lo schermo di avvio"
    if fase == 2:
        if r != "gsp-only":
            return FALLITA, f"NVClean ha risposto «{pulita(r)}» invece di «gsp-only»"
        if c.get("bar1") != "PASSED":
            return FALLITA, "la scheda è partita, ma la prova della sua memoria non è riuscita"
        return RIUSCITA, "il processore della scheda è partito e la prova della memoria è riuscita"
    if r != "ok" or not c.get("acceso"):
        return FALLITA, "NVClean non ha acceso lo schermo"
    if fase in PASSI_GPU or fase == FASE_METAL:
        if fase == FASE_METAL:
            import nvidia_metal
            esito, perche = nvidia_metal.giudizio(f["metal"])
        else:
            esito, perche = giudizio_gpu(fase, f["gpu"])
        if esito == RIUSCITA and f["immagine"] is False:
            return FALLITA, perche + ", ma l'immagine sul monitor non era giusta"
        return esito, perche
    if f["immagine"]:
        return RIUSCITA, "lo schermo è acceso e chi era al PC ha visto l'immagine"
    return (NON_CHIARA, "NVClean dice di aver acceso lo schermo, ma non si sa se l'immagine si vedeva") if f["immagine"] is None else \
        (FALLITA, "NVClean dice di aver acceso lo schermo, ma l'immagine non si vedeva")


def campi_gpu(testo: str) -> dict:
    """nvclean.gpu: {'tipo': 1 o 3, 'esito', 'passi': [(numero, nome, stato)]}, {} se non è quel file."""
    r = testo.splitlines()
    if len(r) < 2 or not r[0].startswith("nvclean GPU test") or not (e := re.match(r"RESULT (\w+)", r[1])):
        return {}
    t = re.search(r"\(nvc_gputest=(\d)\)", r[0])
    passi = [(int(m[1]), m[2].strip(), m[3]) for x in r[2:] if (m := re.match(r" ?(\d{1,2}) (.{18}) (PASS|FAIL|RUNNING|DIED|-)(?:\s|$)", x))]
    return {"tipo": 3 if t and t[1] in "34" else 1, "esito": e[1], "passi": passi}


def giudizio_gpu(fase: int, g: dict) -> tuple[str, str]:
    if not g:
        return NON_CHIARA, "lo schermo è acceso, ma la prova della scheda non è partita: bisogna restare accesi almeno 5 minuti"
    tutti, passi = PASSI_GPU[fase], g["passi"]
    if g["tipo"] != (3 if fase == 6 else 1):
        return FALLITA, "il registro della prova della scheda è di un'altra prova"
    fermo = next((f"{n}, {nome}" for n, nome, s in passi if s in ("RUNNING", "DIED", "FAIL")), "")
    if g["esito"] == "PASS":
        return (RIUSCITA, f"la scheda ha fatto bene tutti i lavori ({tutti} su {tutti})") if [s for *_, s in passi] == ["PASS"] * tutti else \
            (FALLITA, f"la prova della scheda dice riuscita, ma i passi giusti non sono {tutti}")
    if g["esito"] == "SKIPPED":
        return NON_CHIARA, "NVClean ha saltato la prova della scheda: si ripete la stessa fase"
    if g["esito"] == "RUNNING" or not fermo:
        return FALLITA, "il PC si è fermato o è stato spento durante la prova della scheda" + (f", al passo {fermo}" if fermo else "")
    return FALLITA, f"la scheda ha sbagliato al passo {fermo}"


def gpu_a_meta(d: dict) -> bool:
    """L'ultima prova della scheda non era finita."""
    with in_memoria() as (qui, dentro):
        g = campi_gpu((estrai(d, "/private/var/db/nvclean.gpu", dentro, qui) or b"").decode("utf-8", "replace"))
    return bool(g) and (g["esito"] == "SKIPPED" or any(s == "RUNNING" for *_, s in g["passi"]))


# le righe di A48 § 4.2: (gruppo, che cosa cercare, in parole semplici)
SEGNALI = (
    ("barre", r"has no address assigned|reads as address 0\b", "la scheda non ha ricevuto un indirizzo"),
    ("barre", r"is outside every host bridge window", "un pezzo della scheda è fuori dallo spazio dato dal BIOS"),
    ("barre", r"overlaps PCI configuration space \(MCFG\)", "un pezzo della scheda è sopra lo spazio di configurazione PCI"),
    ("barre", r"config registers say 0x[0-9a-f]+, IOKit 0x", "macOS ha spostato un pezzo della scheda"),
    ("barre", r"BARs usable:.*\bNO\b|BARs not usable, refused|Check Above 4G Decoding|BAR\d 0x[0-9a-f]+ NOT usable", "NVClean dice che lo spazio non si può usare"),
    ("barre", r"the root port forwards only \d+ MB of it", "lo slot lascia passare solo una parte della memoria video"),
    ("ciechi", r"no _CRS\b|no ACPI MCFG table found", "il BIOS non dice dove si può stare"),
    ("sopra", r"does not fit|stays \d+ MiB|graphics card \S+ is above 4 GiB", "il BIOS ha messo la scheda sopra i 4 GB: la voce «Above 4G» c'è ed è accesa"),
    ("schermata", r"no usable boot screen|the boot screen \(.*\) is not in this card's BAR1", "la schermata d'avvio non era sulla GTX: CSM acceso o uscita primaria sbagliata"),
)


def segnali(r: dict) -> dict[str, list[str]]:
    """{gruppo: [in parole semplici]} dai registri di questa prova; «buone» se NVClean ha trovato a posto tutte e tre le BAR."""
    testo = r["grezzi"].get("boot-try.log", b"").decode("utf-8", "replace") + "\n"
    if r["nuovo"]:
        testo += r["grezzi"].get("nvclean.state", b"").decode("utf-8", "replace")
    out: dict[str, list[str]] = {}
    for gruppo, che, parole in SEGNALI:
        if re.search(che, testo):
            out.setdefault(gruppo, []).append(parole)
    if "barre" not in out and re.search(r"BARs usable: BAR0 yes, BAR1 yes, BAR3 yes", testo):
        out["buone"] = []
    return out


def _in_parole(r: dict) -> list[str]:
    s = segnali(r)
    righe = []
    if "barre" in s:
        righe.append("Spazio della scheda (BAR): PROBLEMA, " + "; ".join(s["barre"]))
    elif "buone" in s:
        righe.append("Spazio della scheda (BAR): a posto. Se il PC si è riavviato da solo, la causa è un'altra")
    else:
        righe.append("Spazio della scheda (BAR): non si sa, NVClean non l'ha scritto")
    if "ciechi" in s:
        righe.append("ATTENZIONE: " + "; ".join(s["ciechi"]) + ", quindi il controllo dello spazio non è completo")
    righe += [f"Nota: {x}" for x in s.get("sopra", [])]
    dove = _schermata_mac(r["grezzi"].get("boot-try.log", b"").decode("utf-8", "replace"))
    su = di_chi(dove, schermi()) if dove else None
    if "schermata" in s or su and not su["turing"]:
        righe.append("Schermata d'avvio: PROBLEMA, " + "; ".join(s.get("schermata", [f"era sulla scheda {su['nome'] if su else ''}, non sulla GTX"])))
    elif su:
        righe.append("Schermata d'avvio: sulla scheda NVIDIA, giusto")
    return righe


def impronte_registri(d: dict) -> dict[str, str]:
    """Le impronte dei registri di NVClean che sono sul disco adesso."""
    with in_memoria() as (qui, dentro):
        letti = {n: estrai(d, f"/private/var/db/{n}", dentro, qui) for n in REGISTRI_MAC}
    return {n: hashlib.sha256(b).hexdigest() for n, b in letti.items() if b}


def raccogli(d: dict) -> dict:
    """Legge tutto senza cambiare niente: {'stato','grezzi','presa','rifiuto','nuovo','campi','gpu','metal','tornato','intatti'}."""
    with _efi(d) as m:
        a = _apri(m)
        s = _json(a / STATO)
        if s.get("stato") != "pronta":
            raise Errore("Non c'è una prova da leggere: prima preparala e falla partire.")
        if (a / TRY).is_file() and not re.search(r"test boot: \S+ NOT used", _leggi(a / "boot.log")):
            raise Errore("La prova è pronta ma non è ancora partita: avvia il PC dal disco di macOS 27, poi torna qui.")
        grezzi = {n: (a / n).read_bytes() for n in REGISTRI_EFI if (a / n).is_file()}
        intatti = _impronte(a) == s.get("stabili")
    with in_memoria() as (qui, dentro):
        for n in REGISTRI_MAC:
            if b := estrai(d, f"/private/var/db/{n}", dentro, qui):
                grezzi[n] = b
    testo = lambda n: grezzi.get(n, b"").decode("utf-8", "replace").rstrip("\0")       # noqa: E731
    presa, rifiuto = _presa(testo("boot-try.log"), testo("boot.log"))
    prima = s.get("prima") or {}
    nuovo = lambda n: n in grezzi and hashlib.sha256(grezzi[n]).hexdigest() != prima.get(n)        # noqa: E731
    metal = None
    if s["fase"] == FASE_METAL:
        import nvidia_metal
        letti = nvidia_metal.registri(d, s.get("metal_prima") or ())
        grezzi.update(letti)
        metal = nvidia_metal.leggi(letti)
    return {"stato": s, "grezzi": grezzi, "presa": presa, "rifiuto": rifiuto, "campi": campi(testo("nvclean.state")),
            "nuovo": nuovo("nvclean.state"), "gpu": campi_gpu(testo("nvclean.gpu")) if nuovo("nvclean.gpu") else {}, "metal": metal, "storia": testo("nvclean.history").splitlines()[-3:],
            # boot.log è della partenza più recente. Lo spegnimento ci aggiunge solo una riga: non basta che sia cambiato
            "tornato": not presa or "TEST BOOT" not in testo("boot.log"), "intatti": intatti}


def riassunto(r: dict, esito: str, perche: str, scheda: list[str], scrivania, immagine) -> str:
    """Il testo che si può mandare: solo fatti scelti e righe ripulite."""
    s, c = r["stato"], r["campi"] if r["nuovo"] else {}
    si = {True: "sì", False: "no", None: "non si sa"}
    righe = [
        f"Prova {s['prova']}, fase {s['fase']}: {FASI[s['fase']][0]}", f"Esito: {esito}", f"Perché: {pulita(perche)}", "",
        f"Schede video: {', '.join(scheda) or 'non viste dalla live'}", f"Monitor: {pulita(s.get('monitor') or '') or 'non guardato in questa fase'}",
        f"Argomenti della fase: {pulita(s.get('argomenti') or ' '.join(FASI[s['fase']][1]))}",
        f"Il caricatore ha usato i file di prova: {si[r['presa']]}" + (f" ({pulita(r['rifiuto'])})" if r["rifiuto"] else ""),
        f"Poi è ripartito il macOS normale: {si[r['tornato']]}", f"Collezione e argomenti stabili intatti: {si[r['intatti']]}",
        f"Chi era al PC ha visto la Scrivania: {si[scrivania]}", f"Chi era al PC ha visto bene l'immagine: {si[immagine]}", "",
    ]
    if c:
        righe += [f"NVClean {re.sub(r'[^0-9a-f]', '', c.get('build', ''))[:12]}: risultato {pulita(c.get('result', '?'))}, partenze non finite "
                  f"{pulita(c.get('attempts', '?'))}", f"Ultimo punto: {pulita(c.get('stage', '?'))}",
                  f"Prova della memoria (BAR1): {c.get('bar1', 'non fatta')}", f"Schermo acceso: {c.get('acceso', 'no')}"]
        righe += ["Errori:"] + [f"  {pulita(e)}" for e in c["errori"][:12]] if c["errori"] else ["Errori: nessuno"]
    else:
        righe.append("NVClean non ha scritto niente in questa prova.")
    if s["fase"] == 6 and c.get("errori"):
        righe.append("Nota: in questa fase un errore Xid 31 è voluto.")
    if s["fase"] in PASSI_GPU:
        g = r["gpu"]
        righe.append(f"Prova della scheda: {pulita(g['esito'])}, {sum(x == 'PASS' for *_, x in g['passi'])} passi riusciti su {PASSI_GPU[s['fase']]}" if g
                     else "Prova della scheda: nessun registro nuovo")
        righe += [f"  passo {n}, {pulita(nome)}: {x}" for n, nome, x in g.get("passi", ()) if x != "PASS"]
    if r["metal"]:
        import nvidia_metal
        righe += nvidia_metal.righe(r["metal"])
    righe += _in_parole(r) if r["presa"] else []
    if r["nuovo"] and r["storia"]:
        righe.append("Ultime partenze di NVClean: " + " / ".join(pulita(x)[:80] for x in r["storia"]))
    panico = re.search(rb"panic\([^)]*\)[^\n]{0,160}", r["grezzi"].get("report.txt", b"") + b"\n" + r["grezzi"].get("kernel-prev.log", b""))
    if panico:
        righe.append("Panic: " + pulita(panico.group(0).decode("utf-8", "replace")))
    return "\n".join(righe) + "\n"


def salva(d: dict, r: dict, testo: str, esito: str) -> str:
    """Registri e riassunto sulla chiavetta, riletti; solo dopo si toglie la prova dalla partizione EFI. Il nome della cartella."""
    dev = partizione_prova()
    s = r["stato"]
    if not dev:
        raise Errore(f"Non trovo la parte {ETICHETTA_PROVA} della chiavetta: i registri restano sul disco di macOS.")
    try:
        with montata(dev, "vfat", scrivi=True) as m:
            if m is None:
                raise Errore(f"La parte {ETICHETTA_PROVA} della chiavetta non si apre: i registri restano sul disco di macOS.")
            base, n = m / "Registri", 1
            while (cartella := base / f"prova-{int(s['prova']):02d}-fase{s['fase']}{'' if n == 1 else f'-{n}'}").exists():
                n += 1
            (cartella / "privati").mkdir(parents=True)
            for nome, b in {"riassunto.txt": testo.encode(), **{f"privati/{k}": v for k, v in r["grezzi"].items()},
                            "privati/LEGGIMI.txt": "Registri interi: hanno codici del disco e del PC. Non pubblicarli.\n".encode()}.items():
                _scrivi(cartella / nome, b)
            os.sync()
            if _leggi(cartella / "riassunto.txt") != testo or any((cartella / "privati" / k).read_bytes() != v for k, v in r["grezzi"].items()):
                raise Errore("I registri riletti dalla chiavetta non sono uguali: restano sul disco di macOS.")
    except OSError as exc:
        hs.log(f"nvidia registri: {exc}")
        raise Errore("Non riesco a scrivere sulla chiavetta (piena o protetta?): i registri restano sul disco di macOS.") from None
    with _efi(d, scrivi=True) as m:
        a = _apri(m)
        s = _json(a / STATO)
        s.setdefault("esiti", {})[str(s["fase"])] = esito
        s["stato"] = "letta"
        _pulisci(a, s)
        _scrivi(a / STATO, json.dumps(s, indent=1).encode())
    hs.log(f"nvidia: {cartella.name} salvata, {esito} ({time.strftime('%H:%M')})")
    return f"Registri/{cartella.name}"
