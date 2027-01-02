"""Aggiornare dalla chiavetta un macOS 27 già installato, senza reinstallare. Due passi, ognuno con la sua strada per tornare.

Primo passo, qui: la partizione EFI. Cambiano i file che macOS usa per partire (caricatore, collezione dei driver, kernel e simili,
argomenti di avvio se servono). Restano com'erano: le scelte dell'installazione, i processori, usbmap.txt, il Wi-Fi e i file che non
sono nostri. La lista di fiducia dei programmi diventa quella del disco più quella nuova: partono i programmi di prima e quelli
del secondo passo.

Come va (il lavoro lo fa il caricatore di Anathema, crates/anathema-xboot/src/update.rs, letto e non cambiato; è lo stesso in
d7a1104 e nella 0.1.5):

* i file nuovi si scrivono accanto (X.new) e quelli di adesso si copiano in X.prev;
* anathema/update-pending dice al caricatore che cosa rimettere. Finché si scambiano i file dice tries=3: se manca la
  corrente, la partenza dopo rimette tutto com'era. A cose fatte, con un settore solo, diventa tries=2: una partenza di
  prova, e a quella dopo il caricatore torna da solo alla versione di prima;
* l'aggiornamento resta solo se poi lo si conferma da qui: update-pending diventa update-undo e i X.prev restano, così
  «torna alla versione di prima» si può sempre fare.

Il caricatore: se quello della chiavetta è diverso, nella prova parte da un file a parte (PROVA, dal menu della chiavetta) e quello
del disco resta al suo posto. Così, se il nuovo su quel computer non va, il disco parte ancora col vecchio, che rimette tutto. Solo
con la conferma prende il suo posto.

Secondo passo, volume_*(): i file di sistema dentro macOS (anathema/aggiorna_volume.py), solo dopo la conferma del primo. I file di
avvio nuovi vanno d'accordo con i file di macOS vecchi e con quelli nuovi; quelli vecchi no: perciò prima di cambiare il volume il
ritorno automatico della EFI si mette da parte (MESSO), e si torna indietro nell'ordine contrario.

Si aggiornano i dischi con la nostra scheda (hackmate-installato.json, dalla 1.13) e quelli di HackMate-Live 1.11 e 1.12, che non
l'hanno: la scheda si ricava dai file e dal computer. Gli altri si riconoscono, si spiega perché, e non si scrive niente.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import plistlib
import re
import struct
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape as xml

import hmlanathema as hana
import hmlefi
import hmlsys as hs
from hmlfat import Fat, Rovinata, Scambio, SenzaSpazio
from hmli18n import L

A = "anathema/"
PENDING, UNDO, BACK = A + "update-pending", A + "update-undo", A + "update-rolled-back"
SCHEDA, XKC, XARGS = A + "hackmate-installato.json", A + "xkc.bin", A + "xargs.txt"
# il terzo è quello di «accanto ad altri sistemi» (dalla 1.14)
LOADERS = ("EFI/BOOT/BOOTX64.EFI", "EFI/Anathema/BOOTX64.EFI", A + "BOOTX64.EFI")
PROVA = A + "hml-prova.efi"         # il caricatore nuovo, per la sola partenza di prova: lo fa partire il menu della chiavetta (grub.cfg)
MESSO = A + "hml-undo"              # update-undo messo da parte: con il volume nuovo i file di avvio di prima non devono tornare
D7 = "d7a1104c9a0aab6875da7c0f14e9742f0544db77"     # l'Anathema di HackMate-Live 1.11 e 1.12
# le porte USB: usbmap.txt può essere scritto a mano, usbseen.txt lo scrive il caricatore quando trova una porta nuova. Non si
# toccano mai, e se cambiano il disco non è «modificato»
PORTE = (A + "usbmap.txt", A + "usbseen.txt")
MAX_TRIES = 3                       # update.rs: a 3 il caricatore rimette i file di prima
FORMATO, BUILD = 1, "26C62"         # come in anathema/installato.py
MB = 1 << 20
SLOT = b"AnathemaTCSlot1\0"
AMFI, SANDBOX = b"AnathemaAMFI: takes over the AMFI interface", b"AnathemaSandbox: policy"

# Che cosa porta ogni versione di HackMate-Live a un macOS 27 già installato: (italiano, inglese). Si riempie quando si
# prepara la versione; quello che cambia davvero nei driver lo dice comunque Piano.driver, letto dai file.
NOVITA: dict[str, tuple[str, str]] = {}


class Rifiuto(Exception):
    """Non si aggiorna, e il testo dice perché. Non è stato scritto niente."""


# -- la collezione dei driver ------------------------------------------------------------------------------------------
def lista(xkc: bytes) -> tuple[int, int, bytes]:
    """La lista di fiducia dentro xkc.bin: (dove comincia, posto che ha, lista). Rifiuto se non è intera e una sola."""
    at = xkc.find(SLOT)
    if at < 0 or xkc.find(SLOT, at + 1) >= 0 or len(xkc) < at + 24:
        raise Rifiuto("lista")
    room, size = struct.unpack_from("<II", xkc, at + 16)
    at += 24
    data = xkc[at:at + size]
    if not 64 <= size <= room or len(xkc) < at + room or data[:4] != b"ANTC" \
            or struct.unpack_from("<I", data, 4)[0] != 1 or size != 64 + 22 * struct.unpack_from("<I", data, 24)[0] \
            or hashlib.sha256(data[:-32]).digest() != data[-32:]:
        raise Rifiuto("lista")
    return at, room, data


def porta_lista(old: bytes, new: bytes) -> bytes:
    """new con la lista di old più la sua: i programmi che quel disco ha adesso e quelli di questa chiavetta. Il volume scritto
    nella lista resta quello del disco."""
    tc = _di_anathema("trustcache")
    at, room, data = lista(new)
    try:
        uuid, voci = tc.decode(lista(old)[2])
        for c, (kind, flags) in tc.decode(data)[1].items():
            if c in voci and voci[c][0] != kind:
                raise ValueError("lo stesso programma con due tipi di impronta")
            voci[c] = (kind, voci.get(c, (kind, 0))[1] | flags)
    except ValueError as exc:
        raise Rifiuto("lista") from exc
    data = tc.encode(uuid, voci)
    if len(data) > room:
        raise Rifiuto("lista")
    return new[:at - 4] + struct.pack("<I", len(data)) + data.ljust(room, b"\0") + new[at + room:]


_RETE = re.compile(rb"<key>WiFiConfig</key>\s*<dict>\s*<key>WiFi_1</key>\s*<dict>.*?</dict>\s*</dict>", re.S)
_POSTO = b"HML---"                  # il posto vuoto di anathema/wifi-rete.py


def porta_rete(old: bytes, new: bytes) -> bytes:
    """Con itlwm nome e password del Wi-Fi stanno nella collezione: passano dalla vecchia alla nuova, solo in memoria.
    Se il disco era stato scritto senza rete resta il posto vuoto."""
    there, here = _RETE.findall(old), list(_RETE.finditer(new))
    if len(there) != 1 or len(here) != 1 or _POSTO not in here[0].group():
        raise Rifiuto("rete")
    if _POSTO in there[0]:
        return new
    try:
        net = plistlib.loads(b"<plist><dict>" + there[0] + b"</dict></plist>")["WiFiConfig"]["WiFi_1"]
        text = ("<key>WiFiConfig</key><dict><key>WiFi_1</key><dict>"
                f"<key>ssid</key><string>{xml(net['ssid'])}</string>"
                f"<key>password</key><string>{xml(net['password'])}</string></dict></dict>").encode()
    except (ValueError, KeyError, TypeError, AttributeError, plistlib.InvalidFileException):
        raise Rifiuto("rete") from None
    size = here[0].end() - here[0].start()
    if len(text) > size:
        raise Rifiuto("rete")
    return new[:here[0].start()] + text.ljust(size) + new[here[0].end():]


def driver(xkc: bytes) -> dict[str, str]:
    """Identificativo e versione di ogni driver della collezione, dall'elenco che c'è dentro."""
    try:
        head = struct.unpack_from("<8Q", xkc, 0)
        if head[0] != 0x434B58414E41:
            raise ValueError
        info = plistlib.loads(xkc[64 + head[3]:64 + head[3] + head[4]].rstrip(b"\0"))["_PrelinkInfoDictionary"]
        return {i["CFBundleIdentifier"]: str(i.get("CFBundleVersion", "")) for i in info if "CFBundleIdentifier" in i}
    except (struct.error, ValueError, KeyError, TypeError, plistlib.InvalidFileException):
        raise Rifiuto("collezione") from None


# -- le correzioni che il disco ha già --------------------------------------------------------------------------------
@dataclass(frozen=True)
class Correzione:
    """Una correzione nostra a un driver di Apple, che si vede solo guardando i byte della collezione finita."""
    nome: tuple[str, str]                       # italiano, inglese
    chiave: str                                 # dove la scheda del disco ne scrive lo stato
    stato: Callable[[bytes], str]               # "corretta", "originale" o "sconosciuta"
    originale: Callable[[bytes], bytes] | None = None   # la stessa collezione senza la correzione


def _perse(old: bytes, new: bytes, fixes: list[Correzione]) -> list[tuple[str, bool]]:
    """Le correzioni che aggiornando si perderebbero: (nome, si è sicuri che il disco le ha)."""
    states = [(L(*c.nome), c.stato(old), c.stato(new)) for c in fixes]
    return [(name, had == "corretta") for name, had, has in states if had != "originale" and has != "corretta"]


def _come_allora(name: str, now: bytes | None, card: dict, fixes: list[Correzione]) -> bool:
    """Il file è ancora quello della scheda? xkc.bin può averne in più solo una correzione nostra messa a mano dopo. Con la
    rete Wi-Fi dentro si confronta l'impronta fatta senza; dove non c'è un'impronta non si può dire, e si va avanti."""
    if card.get("personale"):
        if name != XKC or not card.get("sha256_senza_rete"):
            return True
        want, mark = card["sha256_senza_rete"], _di_anathema("installato").senza_rete
    else:
        want, mark = card.get("sha256"), lambda data: hashlib.sha256(data).hexdigest()
    if now is None or mark(now) == want:
        return now is not None
    for c in fixes if name == XKC else ():
        if c.originale and c.stato(now) == "corretta":
            now = c.originale(now)
            if mark(now) == want:
                return True
    return False


# -- riconoscere il disco ----------------------------------------------------------------------------------------------
def _pending(raw: bytes | None) -> dict | None:
    """update-pending o update-undo come li legge il caricatore: None se manca o non è intero."""
    text = (raw or b"").decode("utf-8", "replace")
    if not text.endswith("end\n"):
        return None
    out: dict = {"target": [], "loader": [], "text": text}
    for line in text[:-4].splitlines():
        key, sep, value = line.partition("=")
        if not sep:
            return None
        if key in ("target", "loader"):
            out[key].append(value)
        else:
            out[key] = value
    return out if out["target"] and str(out.get("tries", "")).isdigit() and "version" in out and "previous" in out else None


def _posti(p: dict) -> list[str]:
    """I file di un update-pending con il loro nome vero: «EFI/BOOT/BOOTX64.EFI» vuol dire il caricatore, e le righe loader= dicono
    dove sta (update.rs). Il caricatore per ultimo."""
    rest = [t for t in p["target"] if t not in LOADERS]
    here = [t for t in p["target"] if t in LOADERS[2:]]
    if LOADERS[0] in p["target"]:
        here += p["loader"] or [LOADERS[0]]
    return rest + here


def _scambi(raw: bytes | None) -> list[Scambio]:
    text = (raw or b"").decode("utf-8", "replace")
    if not text.endswith("\nend\n"):
        return []
    try:
        return [Scambio.da(line[5:]) for line in text.splitlines() if line.startswith("swap=")]
    except ValueError:
        return []


def _avanzi(fat: Fat) -> list[str]:
    """I file che l'aggiornamento aveva aggiunto e che, tornando indietro, sono da togliere (righe assente= di torna())."""
    text = (fat.read(BACK) or b"").decode("utf-8", "replace")
    names = [line[8:] for line in text.splitlines() if line.startswith("assente=" + A)] if text.endswith("\nend\n") else []
    # se anche la scheda l'aveva aggiunta l'aggiornamento (dischi della 1.12), quella che c'è è la sua e non vale
    known = set() if SCHEDA in names else {f["file"] for f in (_scheda(fat) or {}).get("efi", [])}
    return [n for n in names if n not in known]


def _nostro(data: bytes | None) -> bool:
    """Un caricatore di Anathema che sa tornare indietro anche se manca la corrente (dalla 0.1.4 circa)."""
    return bool(data) and data[:2] == b"MZ" and all(
        s in data for s in (b"anathema-xboot: ", "\\anathema\\xkernel".encode("utf-16-le"), b"update-pending", b"swap="))


def _scheda(fat: Fat) -> dict | None:
    raw = fat.read(SCHEDA)
    if raw is None:
        return None
    try:
        data = json.loads(raw.decode("utf-8"))
        if isinstance(data, dict) and isinstance(data["formato"], int):
            if data["formato"] == FORMATO:
                data["anathema"]["commit"], data["macos"]["build"], data["scelte"]["rete"], data["hackmate_live"]
                {f["file"]: 0 for f in data["efi"]}, {v["percorso"]: 0 for v in data["volume"]}
            return data
    except (ValueError, KeyError, TypeError):
        pass
    return {}


def riconosci(fat: Fat) -> dict:
    """Che cosa c'è in quella partizione EFI. Legge soltanto.
    {'stato', 'scheda', 'prima', 'dopo', 'messo': il ritorno è messo da parte, perché il volume è (o stava per essere) cambiato}; stato:
      normale     nessun aggiornamento in corso
      pronta      aggiornata, la partenza di prova non c'è ancora stata
      provata     la partenza di prova c'è stata: confermare o tornare indietro
      confermata  aggiornata e confermata, si può tornare alla versione di prima
      tornata     la prova è finita ed è tornata la versione di prima
      meta        un cambio è rimasto a metà: il caricatore, o noi, rimettiamo la versione di prima
      altra       un aggiornamento fatto da un altro programma (quello di Anathema): non si tocca"""
    pending, undo, back = _pending(fat.read(PENDING)), _pending(fat.read(UNDO)), fat.read(BACK)
    aside = _pending(fat.read(MESSO))
    undo = undo or aside
    out: dict = {"stato": "normale", "scheda": _scheda(fat), "prima": "", "dopo": "", "messo": bool(aside)}

    def names(p: dict) -> None:
        out.update(prima=p.get("previous", ""), dopo=p.get("version", ""))
    if pending:
        names(pending)
        started = int(pending["tries"]) >= MAX_TRIES
        out["stato"] = {"metto": "meta", "prova": "provata" if started else "pronta"}.get(pending.get("hackmate"), "altra")
    elif back is not None:
        names(dict(line.partition("=")[::2] for line in back.decode("utf-8", "replace").splitlines() if "=" in line))
        out["stato"] = "tornata"
        for s in _scambi(back):
            try:
                if fat.left(s):
                    out["stato"] = "meta"
            except Rovinata:                # cambiati dopo: il caricatore non li tocca, e nemmeno noi
                break
    elif undo and "hackmate" in undo and any(fat.find(t + ".prev") for t in undo["target"]):
        names(undo)
        out["stato"] = "confermata"
    return out


def versione_dai_file(fat: Fat) -> str:
    """Per i dischi senza scheda: "0.1.0" (8083935 o prima), "d7a1104" (HackMate-Live 1.11 e 1.12) o "" se non si riconosce."""
    xkc = fat.read(XKC) or b""
    if not xkc or not fat.find(A + "xkernel"):
        return ""
    if AMFI not in xkc:
        return "0.1.0"
    return "" if SANDBOX in xkc or SLOT not in xkc else "d7a1104"


def _numeri(version: str) -> list[int]:
    return [int(n) for n in re.findall(r"\d+", version)]


def _reinstalla(why: str) -> Rifiuto:
    return Rifiuto(why + " " + L("Per avere le novità serve installare di nuovo macOS 27. Su quel disco non ho scritto niente.",
                                 "To get what is new, macOS 27 has to be installed again. I wrote nothing on that disk."))


def scheda_ricavata(fat: Fat, files: dict[str, bytes], choices: dict) -> dict:
    """La scheda di un disco di HackMate-Live 1.11 o 1.12, che non l'ha. files: i file di avvio nuovi; choices: le scelte per il
    computer. Che macOS sia lo stesso lo dice il kernel, uguale byte per byte."""
    line = (fat.read(XARGS) or b"").decode("utf-8", "replace")
    names = {n.lower() for n in files if n.startswith(A)} | {XKC, XARGS, PORTE[0]}
    same = fat.read(A + "xkernel") == next((d for n, d in files.items() if n.lower() == A + "xkernel"), None)
    return {"formato": FORMATO, "hackmate_live": "1.12", "ricavata": True,
            "anathema": {"commit": D7, "certo": True, "versione": "", "driver": "", "correzioni": "", "patch": None,
                         "patch_caricatore": None},
            "attesa_grafica": "sconosciuta", "caricatore": "", "macos": {"versione": "27.3", "build": BUILD if same else "?"},
            "scelte": choices, "argomenti": _di_anathema("installato").argomenti(line, ""),
            "efi": [{"file": n, "personale": True} if re.fullmatch(r"anathema/(xargs.*|xkc\.bin)", n) else
                    {"file": n, "byte": len(d), "sha256": hashlib.sha256(d).hexdigest()}
                    for n in sorted(names) for d in [fat.read(n)] if d is not None], "volume": []}


def controlla_scheda(fat: Fat, live: str, commit: str, ricavata: dict | None = None) -> dict:
    """La scheda del disco se si può aggiornare con questa chiavetta, altrimenti Rifiuto con il perché. ricavata: quella da usare
    per un disco della 1.11 o 1.12, che non ce l'ha (senza, basta sapere che si può)."""
    data = _scheda(fat)
    if data is None:
        found = versione_dai_file(fat)
        if found == "0.1.0":
            raise _reinstalla(L("Questo macOS 27 è stato installato con Anathema 0.1.0 (HackMate-Live 1.10 o prima): da così "
                                "indietro non si aggiorna.",
                                "This macOS 27 was installed with Anathema 0.1.0 (HackMate-Live 1.10 or earlier): it is too old "
                                "to update."))
        if not found:
            raise _reinstalla(L("Su questo disco non c'è la scheda di HackMate-Live, che dice con che cosa è stato installato: "
                                "non posso sapere che cosa cambiare.",
                                "This disk does not have HackMate-Live's record of what it was installed with: I cannot know what to "
                                "change."))
        if ricavata is None:
            return {}
        data = ricavata
    if data.get("formato", 0) > FORMATO or (data and _numeri(str(data["hackmate_live"])) > _numeri(live)):
        raise Rifiuto(L("Questo macOS 27 viene da una HackMate-Live più nuova di questa chiavetta: serve una chiavetta "
                        "aggiornata. Non ho scritto niente.",
                        "This macOS 27 comes from a newer HackMate-Live than this stick: an updated stick is needed. I wrote "
                        "nothing."))
    if data.get("formato") != FORMATO:
        raise _reinstalla(L("La scheda di HackMate-Live su questo disco è rovinata.",
                            "HackMate-Live's record on this disk is damaged."))
    if not data["anathema"].get("certo"):
        raise _reinstalla(L("Questo macOS 27 viene da una copia personale, e non è certo con quale Anathema è fatta.",
                            "This macOS 27 comes from a personal copy, and it is not certain which Anathema made it."))
    if data["macos"]["build"] != BUILD:
        raise _reinstalla(L(f"Il macOS su questo disco è un'altra versione (build {data['macos']['build']}, qui {BUILD}).",
                            f"The macOS on this disk is another version (build {data['macos']['build']}, here {BUILD})."))
    if data["anathema"]["commit"] not in (commit, D7):
        raise _reinstalla(L("Su quel disco c'è una versione di Anathema che questa chiavetta non sa aggiornare.",
                            "That disk has a version of Anathema that this stick cannot update."))
    return data


# -- il piano ----------------------------------------------------------------------------------------------------------
@dataclass
class Piano:
    nuovi: dict[str, bytes]             # file da cambiare o aggiungere, con il contenuto nuovo
    version: str
    previous: str
    driver: list[str] = field(default_factory=list)     # che cosa cambia nei driver, letto dai file
    caricatore: bytes = b""             # quello nuovo, se è diverso da quello del disco
    posti: list[str] = field(default_factory=list)      # dove va: i caricatori nostri che ci sono sul disco
    volume: bool = False                # i file dentro macOS sono di un'altra versione: serve anche il secondo passo


def _nome(live: str, commit: str, fixes: str) -> str:
    return f"HackMate-Live {live or '?'} (Anathema {commit[:7]}, {fixes or '?'})"


def _argomenti(line: str, before: list[str], after: list[str]) -> str:
    """La riga del disco con le differenze fra gli argomenti di allora e quelli di adesso. Il resto (boot-uuid, Wi-Fi, cpus=,
    parole aggiunte a mano) non si tocca, nemmeno gli spazi: se non cambia niente è la stessa riga."""
    skip = ("cpus=", "anxwifi")
    gone = [w for w in before if w not in after and not w.startswith(skip)]
    come = [w for w in after if w not in before and not w.startswith(skip)]
    if not gone and not come:
        return line
    head, sep, wifi = line.partition(" anxwifi")            # una password con spazi può imitare un argomento
    words = [w for w in head.split() if w not in gone]
    return " ".join(words + [w for w in come if w not in words]) + sep + wifi


def prepara(fat: Fat, nuovi: dict[str, bytes], live: str, commit: str, fixes: str,
            metal: Callable[[str], str] = lambda _path: "", ammessi: Callable[[str], list] | None = None,
            correzioni: list[Correzione] | None = None, scelte: dict | None = None) -> Piano:
    """Che cosa cambiare. nuovi: i file del caricatore pronto con le stesse scelte ({percorso: byte}); metal: lo SHA-256 del
    pezzo di questa chiavetta che va in quel punto del volume, "" se non c'è; ammessi: le parole note degli argomenti
    (installato.argomenti); correzioni: quelle che la collezione nuova deve avere se il disco le ha; scelte: quelle per il
    computer, per un disco senza scheda. Rifiuto se qualcosa non torna. Non scrive."""
    correzioni = correzioni or []
    data = controlla_scheda(fat, live, commit, None if scelte is None else scheda_ricavata(fat, nuovi, scelte))
    if not data:
        raise ValueError("scelte")
    choices, old_commit = data["scelte"], data["anathema"]["commit"]
    if not any(_nostro(fat.read(p)) for p in LOADERS):
        raise Rifiuto(L("Il caricatore di macOS 27 su quel disco non è il nostro o non sa tornare indietro da solo: senza, un "
                        "aggiornamento non sarebbe sicuro. Non ho scritto niente.",
                        "macOS 27's loader on that disk is not ours or cannot go back by itself: without that an update would "
                        "not be safe. I wrote nothing."))
    ours = next((d for n, d in nuovi.items() if n.lower() == LOADERS[0].lower()), b"")
    places = [p for p in LOADERS for d in [fat.read(p)] if _nostro(d) and d != ours] if _nostro(ours) else []
    if not places and old_commit != commit and not any(fat.read(p) == ours for p in LOADERS):
        raise Rifiuto(L("Su questa chiavetta manca il caricatore nuovo, che serve per quell'aggiornamento. Non ho scritto niente.",
                        "This stick lacks the new loader, which that update needs. I wrote nothing."))
    if fat.find(A + "xargs-try.txt"):
        raise Rifiuto(L("C'è già una prova dei processori pronta su quel disco: falla, o toglila da «Processori», poi riprova.",
                        "A processor test is already waiting on that disk: do it, or remove it from \"Processors\", then try "
                        "again."))
    known = {f["file"]: f for f in data["efi"]}
    # su FAT maiuscole e minuscole non contano, e un nome corto può tornare tutto maiuscolo: valgono i nomi della scheda
    canon = {n.lower(): n for n in (*known, XKC, XARGS)}
    nuovi = {canon.get(n.lower(), n.lower()): d for n, d in nuovi.items()}
    for name, f in known.items():                   # i nostri file sono ancora quelli che avevamo messo?
        if not name.startswith(A) or name.lower() in PORTE:
            continue
        now = fat.read(name)
        if not _come_allora(name, now, f, correzioni):
            raise Rifiuto(L(f"Il file {name} su quel disco non è più quello messo da HackMate-Live: qualcuno l'ha cambiato, e "
                            "aggiornando andrebbe perso. Non ho scritto niente.",
                            f"The file {name} on that disk is no longer the one HackMate-Live put there: somebody changed it, "
                            "and updating would lose it. I wrote nothing."))
    # i file dentro macOS: un'altra Anathema, o la grafica Metal di un'altra versione, che il secondo passo rifà
    volume = old_commit != commit or bool(data.get("volume_vecchio")) or any(v.get("pezzo") == "metal" and v.get("come") == "messo"
                                         and (not v.get("sha256") or metal(v["percorso"]) != v["sha256"]) for v in data["volume"])
    old, extra = fat.read(XKC) or b"", _avanzi(fat)
    change: dict[str, bytes] = {}
    news: list[str] = []
    for name, new in sorted(nuovi.items()):
        if not name.startswith(A) or name.lower() in PORTE \
                or re.fullmatch(r"anathema/(xargs.*|hackmate-installato\.json|bootx64\.efi)", name, re.I):
            continue                                # il caricatore va a parte; argomenti e porte USB restano quelli del disco
        now = None if name in extra else fat.read(name)      # un avanzo lo toglie _pulisci()
        if now is not None and name not in known:
            raise Rifiuto(L(f"Su quel disco c'è già un file {name} che non è nostro. Non ho scritto niente.",
                            f"That disk already has a file {name} that is not ours. I wrote nothing."))
        if name == XKC:
            try:
                new = porta_lista(old, new)
                if choices["rete"] == "wifi" and not (data.get("ricavata") and not _RETE.search(old)):
                    new = porta_rete(old, new)
                had, has = driver(old), driver(new)
            except Rifiuto as exc:
                raise _reinstalla({
                    "rete": L("Non trovo dove stanno il nome e la password del Wi-Fi nei driver di quel disco.",
                              "I cannot find where the Wi-Fi name and password are in that disk's drivers.")}.get(
                    str(exc), L("La raccolta dei driver su quel disco non è come me l'aspettavo.",
                                "The driver collection on that disk is not as I expected."))) from None
            # con un'altra Anathema i numeri non si confrontano: i driver suoi li cambia anche all'indietro
            gone = [k for k, v in had.items() if k not in has or old_commit == commit and (
                has[k] != v if k.startswith("com.apple.") else _numeri(has[k]) < _numeri(v))]
            if gone:
                raise _reinstalla(L(f"Nella versione nuova manca, o è più vecchio, un driver che quel macOS 27 usa: {gone[0]}.",
                                    f"The new version lacks, or has an older copy of, a driver that macOS 27 uses: {gone[0]}."))
            lost = _perse(old, new, correzioni)
            if lost and not lost[0][1]:
                raise Rifiuto(L(f"Non riesco a capire se quel macOS 27 ha già una correzione che i file di questa chiavetta non "
                                f"hanno: {lost[0][0]}. Nel dubbio non aggiorno. Non ho scritto niente.",
                                f"I cannot tell whether that macOS 27 already has a correction that this stick's files do not "
                                f"have: {lost[0][0]}. When in doubt I do not update. I wrote nothing."))
            if lost:
                raise Rifiuto(L(f"Quel macOS 27 ha già una correzione che i file di questa chiavetta non hanno: {lost[0][0]}. "
                                "Aggiornando andrebbe persa. Non ho scritto niente.",
                                f"That macOS 27 already has a correction that this stick's files do not have: {lost[0][0]}. "
                                "Updating would lose it. I wrote nothing."))
            news = [f"{k} {had[k]} → {v}" if k in had else f"+ {k} {v}" for k, v in sorted(has.items()) if had.get(k) != v]
        if new != now:
            change[name] = new
    line = (fat.read(XARGS) or b"").decode("utf-8", "surrogateescape")
    if not line.strip():
        raise Rifiuto(L("Gli argomenti di avvio di quel disco sono vuoti: usa prima F9 → «macOS 27 non parte?».",
                        "That disk's start arguments are empty: first use F9 → \"macOS 27 does not start?\"."))
    base = nuovi.get(XARGS, b"").decode("utf-8", "replace")
    words = ammessi(base) if ammessi and base.strip() else data.get("argomenti")
    if isinstance(data.get("argomenti"), list) and words is not None:
        new_line = _argomenti(line, data["argomenti"], words)
        if new_line != line:
            change[XARGS] = new_line.encode("utf-8", "surrogateescape")
    if not change and not places:
        raise Rifiuto(L("Quel macOS 27 ha già i file di avvio di questa chiavetta: non c'è niente da aggiornare.",
                        "That macOS 27 already has this stick's start files: there is nothing to update."))
    if data.get("volume_prima") or fat.find(MESSO):
        raise Rifiuto(L("Su quel disco ci sono ancora da parte i file di macOS dell'aggiornamento di prima: toglili da questa voce, poi "
                        "aggiorna. Non ho scritto niente.",
                        "That disk still keeps the macOS files from before the last update: remove them from this entry, then update. I "
                        "wrote nothing."))
    before = _nome(str(data["hackmate_live"]), old_commit, str(data["anathema"].get("correzioni") or ""))
    if volume and not data.get("volume_vecchio"):   # fino al secondo passo
        data["volume_vecchio"] = f"{data['hackmate_live']} ({old_commit[:7]})"
    data["hackmate_live"], data["anathema"]["correzioni"] = live, fixes
    data["anathema"].update(commit=commit, versione=_di_anathema("installato").VERSIONI.get(commit, ""))
    data["anathema"]["patch"] = None                # quelle dei file nuovi la chiavetta non le dice
    if places:
        data["anathema"]["patch_caricatore"] = None
    if XKC in change:
        data.update({c.chiave: c.stato(change[XKC]) for c in correzioni})
    if XARGS in change:
        data["argomenti"] = [w for w in words if not w.startswith("cpus=")] \
            + [w for w in data["argomenti"] if w.startswith("cpus=")]
    for name, new in change.items():
        entry = {"file": name, "personale": True} if (known.get(name) or {}).get("personale") else \
            {"file": name, "byte": len(new), "sha256": hashlib.sha256(new).hexdigest()}
        if name == XKC and entry.get("personale"):
            entry["sha256_senza_rete"] = _di_anathema("installato").senza_rete(new)
        known[name] = entry
    for p in places:
        known[p] = {"file": p, "byte": len(ours), "sha256": hashlib.sha256(ours).hexdigest()}
    data["efi"] = [known[n] for n in sorted(known)]
    change[SCHEDA] = (json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode()
    return Piano(change, _nome(live, commit, fixes), before, news, ours if places else b"", places, volume)


# -- scrivere ----------------------------------------------------------------------------------------------------------
def _testo(p: Piano, tries: int, phase: str) -> bytes:
    """phase è lunga cinque lettere: da «metto» a «prova» si passa riscrivendo un settore solo. La riga hackmate= il
    caricatore la ignora e la conserva."""
    return (f"version={p.version}\nprevious={p.previous}\ntries={tries}\nhackmate={phase}\n"
            + "".join(f"target={t}\n" for t in sorted({*p.nuovi, *(LOADERS[0] if x in LOADERS[:2] else x for x in p.posti)}))
            + "".join(f"loader={x}\n" for x in p.posti if x in LOADERS[:2]) + "end\n").encode()


def _resti(fat: Fat, *more: str) -> list[str]:
    """Quello che resta di un aggiornamento finito, nell'ordine in cui si toglie: i file aggiunti e non più voluti, ciò che
    dice che cosa rimettere, poi le copie. Solo i nomi che facciamo noi."""
    names = {f["file"].lower() for f in (_scheda(fat) or {}).get("efi", [])} | {SCHEDA, XARGS, *more}
    for f in (UNDO, MESSO, BACK):
        p = _pending(fat.read(f))
        names |= {t.lower() for t in (_posti(p) if p else [])} | {s.path.lower() for s in _scambi(fat.read(f))}
    extra = _avanzi(fat)
    names |= {t.lower() for t in extra}
    return extra + [BACK, UNDO, MESSO] + [A + n for n in fat.names(A[:-1]) for end in (".prev-absent", ".prev", ".new")
                                          if n.lower().endswith(end) and A + n.lower()[:-len(end)] in names] \
        + [x + end for x in LOADERS[:2] if x.lower() in names for end in (".prev", ".new") if fat.find(x + end)] + [PROVA]


def _pulisci(fat: Fat, *more: str) -> None:
    for t in _resti(fat, *more):
        fat.remove(t)


def applica(fat: Fat, p: Piano, prova: bool = True) -> None:
    """Mette i file del piano. Con prova, una partenza sola: poi il caricatore torna da solo alla versione di prima, se non si
    chiama conferma(). SenzaSpazio e Rovinata: non è cambiato niente per macOS."""
    fat.prepare()
    if riconosci(fat)["stato"] not in ("normale", "tornata", "confermata"):
        raise Rifiuto(L("Su quel disco c'è già un aggiornamento da confermare o da togliere.",
                        "That disk already has an update to confirm or to remove."))
    gone = _resti(fat, *p.nuovi, *p.posti)
    old = {t: None if t in gone else fat.read(t) for t in p.nuovi}
    need = sum(fat.need(len(new)) + fat.need(len(old[t] or b"")) for t, new in p.nuovi.items()) + 64 * 1024
    # il caricatore: per la prova, la copia di prima e, alla conferma, quello nuovo accanto
    need += sum(fat.need(len(p.caricatore)) + fat.need(len(fat.read(x) or b"")) for x in p.posti) + (fat.need(len(p.caricatore)) if p.posti else 0)
    room = fat.free() + sum(e.size // fat.cluster * fat.cluster for e in map(fat.find, gone) if e)
    if room < need:                     # si guarda prima di togliere le copie dell'aggiornamento precedente
        raise SenzaSpazio(f"servono {need // MB + 1} MB, liberi {room // MB}")
    _pulisci(fat, *p.nuovi, *p.posti)
    if p.posti:
        fat.create(PROVA, p.caricatore)
        for x in p.posti:
            fat.create(x + ".prev", fat.read(x) or b"")
    for t, new in p.nuovi.items():
        if old[t] is not None:
            fat.create(t + ".new", new)
    for t, data in old.items():
        if data is None:
            fat.create(t + ".prev-absent", b"")
        else:
            fat.create(t + ".prev", data)
    fat.create(PENDING, _testo(p, MAX_TRIES, "metto"))      # da qui, se ci si ferma, la partenza dopo rimette tutto
    for t, new in p.nuovi.items():
        if old[t] is None:
            fat.create(t, new)
        else:
            fat.finish(fat.swap(t, t + ".new"))
            fat.remove(t + ".new")
    for t, new in {**p.nuovi, **({PROVA: p.caricatore} if p.posti else {})}.items():
        if fat.read(t) != new:
            raise OSError(f"{t} riletto diverso")
    fat.check()
    fat.rewrite(PENDING, _testo(p, MAX_TRIES - 1, "prova"))
    if not prova:
        conferma(fat, subito=True)


def conferma(fat: Fat, subito: bool = False) -> None:
    """L'aggiornamento resta. Prima si controlla che i file siano ancora quelli messi."""
    fat.prepare()
    p = _pending(fat.read(PENDING))
    if not p or p.get("hackmate") != "prova" or not (subito or int(p["tries"]) >= MAX_TRIES):
        raise Rifiuto(L("Su quel disco non c'è un aggiornamento provato da confermare.",
                        "There is no tested update to confirm on that disk."))
    known = {f["file"]: f for f in (_scheda(fat) or {}).get("efi", [])}
    places = [x for x in _posti(p) if x in LOADERS]
    for t in _posti(p):
        data, want = fat.read(PROVA if t in LOADERS else t), (known.get(t) or {}).get("sha256")
        if data is None or (want and hashlib.sha256(data).hexdigest() != want):
            raise Rifiuto(L(f"Il file {t} non è quello dell'aggiornamento: non confermo. Torna alla versione di prima.",
                            f"The file {t} is not the update's: I do not confirm it. Go back to the previous version."))
    # il caricatore nuovo al suo posto, con un settore solo. Se ci si ferma prima di togliere update-pending, alla partenza dopo
    # quello che c'è, vecchio o nuovo, rimette tutto: se stesso compreso
    for x in places:
        new = fat.read(PROVA)
        if fat.read(x) != new:
            fat.remove(x + ".new")
            fat.create(x + ".new", new)
            fat.finish(fat.swap(x, x + ".new"))
        fat.remove(x + ".new")
    for f in (UNDO, MESSO, BACK):
        fat.remove(f)
    fat.create(UNDO, p["text"].encode())
    fat.remove(PENDING)
    fat.remove(PROVA)


def metti_da_parte(fat: Fat, via: bool = True) -> None:
    """Prima di cambiare il volume: il caricatore non deve più poter rimettere da solo i file di avvio di prima, che con il volume
    nuovo non vanno. Le copie restano. via=False: il contrario, quando il volume è tornato quello di prima."""
    fat.prepare()
    if riconosci(fat)["stato"] not in ("normale", "confermata"):
        raise Rifiuto(L("Prima finisci il primo passo: la partenza di prova e la conferma.",
                        "First finish the first step: the test start and the confirmation."))
    here, there = (UNDO, MESSO) if via else (MESSO, UNDO)
    raw = fat.read(here)
    if raw and _pending(raw):
        fat.remove(there)
        fat.create(there, raw)
        fat.remove(here)


def volume_fatto(fat: Fat, metal: Callable[[str], str] = lambda _path: "", fatto: bool = True, prima: str = "") -> None:
    """Scrive nella scheda che i file dentro macOS sono quelli nuovi (o, fatto=False, di nuovo quelli di prima)."""
    data = _scheda(fat)
    if not data or data.get("formato") != FORMATO or bool(data.get("volume_vecchio")) != fatto:
        return
    if fatto:
        data["volume_prima"] = data.pop("volume_vecchio")
        for v in data["volume"]:
            if v.get("pezzo") == "metal" and v.get("come") == "messo" and metal(v["percorso"]):
                v["sha256"] = metal(v["percorso"])
    else:
        data["volume_vecchio"] = data.pop("volume_prima", "") or prima or "?"
    fat.create(SCHEDA + ".new", (json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode())
    fat.finish(fat.swap(SCHEDA, SCHEDA + ".new"))
    fat.remove(SCHEDA + ".new")


def torna(fat: Fat) -> None:
    """Rimette la versione di prima, come farebbe il caricatore: se ci si ferma a metà, finisce lui."""
    fat.prepare()
    if _pending(fat.read(MESSO)):
        raise Rifiuto(L("I file dentro macOS sono quelli nuovi: prima vanno rimessi quelli di prima.",
                        "The files inside macOS are the new ones: the previous ones have to be put back first."))
    swaps: list[Scambio] = []
    raw = fat.read(PENDING) if _pending(fat.read(PENDING)) else fat.read(UNDO)
    p = _pending(raw)
    if p and "hackmate" not in p:
        raise Rifiuto(L("Quell'aggiornamento non l'ha fatto HackMate-Live: lo toglie il suo programma.",
                        "HackMate-Live did not make that update: its own program removes it."))
    if not p:
        for s in _scambi(fat.read(BACK)):
            fat.finish(s)
        _pulisci(fat)
        return
    absent = []
    for t in _posti(p):
        if fat.find(t + ".prev"):
            if not fat.find(t):
                fat.create(t, b"")
            swaps.append(fat.swap(t, t + ".prev"))
        elif fat.find(t + ".prev-absent"):
            absent.append(t)
    if not swaps:
        raise Rifiuto(L("Le copie della versione di prima non ci sono più: non cambio niente.",
                        "The copies of the previous version are gone: I change nothing."))
    fat.remove(BACK)
    fat.create(BACK, (f"version={p['version']}\nprevious={p['previous']}\n" + "".join(f"swap={s}\n" for s in swaps)
                      + "".join(f"assente={t}\n" for t in absent) + "end\n").encode())
    for f in (UNDO, PENDING):
        fat.remove(f)
    for s in swaps:
        fat.finish(s)
    fat.check()
    _pulisci(fat)


def file_del_caricatore(image: Path) -> dict[str, bytes]:
    """I file di un caricatore pronto (stick.img, una FAT32 intera)."""
    with Fat(str(image)) as fat:
        out = {}
        for folder in ("EFI/BOOT", "anathema"):
            for name in fat.names(folder):
                out[f"{folder}/{name}"] = fat.read(f"{folder}/{name}") or b""
        return out


# -- dalla guida -------------------------------------------------------------------------------------------------------
def dischi() -> list[dict]:
    """I dischi con macOS 27 collegati, con quello che riconosci() ne dice: {'dev', 'model', 'size', 'usb', 'chi' (part_about),
    'stato', 'prima', 'dopo', 'installato': versione di HackMate-Live o ""}. Legge soltanto."""
    out = []
    with hana._ESP_LOCK:
        for d in hana.cpu_disks():
            try:
                with Fat(d["dev"]) as fat:
                    st = riconosci(fat)
            except (OSError, Rovinata) as exc:
                hs.log(f"aggiorna {d['dev']}: {exc}")
                continue
            card = st.pop("scheda") or {}
            # il secondo passo: "serve", "fatto" (si può tornare), "" se non c'entra; quello che c'è nel volume lo dice volume_stato()
            volume = "serve" if card.get("volume_vecchio") else "fatto" if st["messo"] or card.get("volume_prima") else ""
            out.append({**{k: d.get(k) for k in ("dev", "model", "size", "usb")}, **st, "chi": hana.part_about(d["dev"]),
                        "installato": str(card.get("hackmate_live") or ""), "volume": volume})
    return out


def _pronto(choices: dict) -> tuple[Path | None, bool]:
    """Il caricatore di questa chiavetta fatto con le stesse scelte: (file, è compresso). None se non c'è."""
    m27 = hana.work_dir() / "m27"
    if hs.read(str(m27 / "corredo/anathema")).strip() != hana.kit_mark():
        return None, False
    if not choices.get("modello"):                  # senza driver Intel: quello di base
        found = [m27 / "stick/stick.img.originale"] + ([] if hana.intel_state() else [m27 / "stick/stick.img"])
        return next((p for p in found if p.is_file()), None), False
    auto = "1" if choices.get("piattaforma") == "59160000" else "0"
    lap = "1" if choices.get("portatile") else "0"
    name = (f"{choices['modello']}_{choices.get('piattaforma') or 'base'}_{choices.get('hdmi') or 'no'}_"
            f"{choices.get('memoria') or 'intera'}_rete{choices.get('rete') or '0'}"
            + (f"_audio-{choices['audio']}" if choices.get("audio") else "") + (f"_portatile{lap}" if lap != auto else ""))
    if (m27 / "corredo" / f"{name}.img.zst").is_file():
        return m27 / "corredo" / f"{name}.img.zst", True
    ready = hana.intel_state()                      # preparato a mano da «Driver Intel» con le stesse scelte
    same = ready and all((ready.get(k) or "") == (choices.get(k) or "") for k in ("modello", "piattaforma", "hdmi", "rete", "memoria",
                                                                                  "audio")) and (ready.get("portatile") or "0") == lap
    img = m27 / "stick/stick.img"
    return (img, False) if same and img.is_file() else (None, False)


def nuovi_file(choices: dict) -> dict[str, bytes]:
    """I file di avvio di questa chiavetta per quelle scelte. Rifiuto se la chiavetta non li ha."""
    if not hana._mounted(hana.area_mnt()):
        ok, msg = hana.open_stick_copy()
        if not ok:
            raise Rifiuto(msg)
    path, packed = _pronto(choices)
    if not path:
        raise Rifiuto(L("Su questa chiavetta non ci sono i file di avvio per le scelte di quel disco (grafica, rete, audio): serve la "
                        "chiavetta completa dell'ultima versione. Se ce l'hai già, prepara prima «Driver Intel» con le stesse "
                        "scelte. Non ho scritto niente.",
                        "This stick does not have the start files for that disk's choices (graphics, network, sound): the complete "
                        "stick of the latest version is needed. If this is it, first prepare \"Intel drivers\" with the same "
                        "choices. I wrote nothing."))
    if not packed:
        return file_del_caricatore(path)
    image = hs.RUN / "aggiorna.img"
    try:
        with open(image, "wb") as out:
            done = subprocess.run(["chroot", str(hana.chroot_dir()), "zstd", "-dqcf",
                                   "/" + path.relative_to(hana.chroot_dir()).as_posix()], stdout=out,
                                  stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, env=hana._clean_env(), timeout=600)
        if done.returncode:
            raise OSError(done.stderr.decode("utf-8", "replace").strip()[-200:])
        return file_del_caricatore(image)
    finally:
        image.unlink(missing_ok=True)


def _di_anathema(name: str):
    """Un modulo della cartella anathema/: le regole stanno in un posto solo."""
    path = str(hana.script_dir())
    if path not in sys.path:
        sys.path.append(path)
    return importlib.import_module(name)


def _correzioni() -> list[Correzione]:
    """Le correzioni ai driver di Apple da non perdere. Quando se ne aggiunge una alla collezione va messa anche qui."""
    m = _di_anathema("attesa_grafica")

    def stato(xkc: bytes) -> str:               # senza quel driver non c'è niente da correggere
        return m.stato(xkc) if m.KEXT in driver(xkc) else "originale"
    return [Correzione(("attesa della grafica accorciata (blocchi dello schermo di 10 secondi)",
                        "shorter graphics wait (10-second screen freezes)"), "attesa_grafica", stato, m.originale)]


def _metal(path: str) -> str:
    try:
        return hashlib.sha256((hana.work_dir() / "metal/radice" / path.lstrip("/")).read_bytes()).hexdigest()
    except OSError:
        return ""


GRAFICA = "com.apple.driver.AppleIntelKBLGraphics"     # c'è in ogni caricatore con i driver Intel, in nessuno di quelli di base


def scelte_del_computer(xkc: bytes, plan: dict) -> dict:
    """Le scelte per un disco senza scheda: quelle che la live farebbe installando adesso su questo computer. plan: intel_plan(). Se il
    disco non ha i driver Intel non li aggiungiamo noi. Che non si perda nessun driver lo controlla prepara()."""
    none = {"modello": "", "piattaforma": "", "hdmi": "", "memoria": "", "rete": "0", "audio": "", "metal": False, "opengl": False,
            "portatile": False, "senza_intel": False, "processori": "", "aggiunte": []}
    had = driver(xkc)
    if not any(k.startswith(GRAFICA) for k in had):
        return none
    if not plan or plan.get("clash") or plan.get("needs_mb"):
        raise Rifiuto(L("Quel macOS 27 ha i driver per un altro computer: aggiornalo collegato al computer che lo usa. Non ho scritto "
                        "niente.",
                        "That macOS 27 has the drivers for another computer: update it while connected to the computer that uses it. I "
                        "wrote nothing."))
    return {**none, "modello": plan["model"], "piattaforma": plan.get("platform") or "", "hdmi": plan.get("hdmi") or "no",
            "memoria": plan.get("memory") or "", "rete": str(plan.get("network") or "0"), "audio": plan.get("audio") or "",
            "portatile": plan.get("platform") == "59160000", "senza_intel": bool(plan.get("without_intel"))}


def _piano(dev: str) -> Piano:
    live, commit, mine = hana.live_version(), hana.ANATHEMA_REV, None
    with Fat(dev) as fat:
        card = controlla_scheda(fat, live, commit)      # prima il disco: il rifiuto più chiaro è il suo
        xkc = b"" if card else fat.read(XKC) or b""
    if not card:
        try:
            mine = scelte_del_computer(xkc, hana.intel_plan())
        except Rifiuto as exc:
            raise exc if str(exc) != "collezione" else _reinstalla(
                L("La raccolta dei driver su quel disco non è come me l'aspettavo.",
                  "The driver collection on that disk is not as I expected.")) from None
    files = nuovi_file(mine or card["scelte"])
    with Fat(dev) as fat:
        fat.check()
        return prepara(fat, files, live, commit, hana.patch_mark(), _metal,
                       lambda line: _di_anathema("installato").argomenti(line, ""), _correzioni(), mine)


@contextmanager
def _scrivi(dev: str):
    """La partizione aperta per scrivere. Se si trova rovinata a questo punto può essere già cambiato qualcosa: è un errore di
    scrittura, e che cosa è rimasto lo dice _dopo_errore()."""
    try:
        with Fat(dev, write=True) as fat:
            yield fat
    except Rovinata as exc:
        raise OSError(str(exc)) from exc


def _fai(d: dict, do) -> tuple[bool, str]:
    """Chiama do(dev) se il disco è ancora quello scelto e nessuno ci lavora; gli errori diventano una frase."""
    dev = d["dev"]
    if hana.running():
        return False, L("Una costruzione o un'installazione è in corso: aspetta che finisca.",
                        "A build or an installation is running: wait until it is done.")
    with hana._ESP_LOCK:
        if not d.get("chi") or hana.part_about(dev) != d["chi"]:
            return False, L("Quel disco non è più collegato, o è cambiato: torna indietro e scegli di nuovo. Non ho scritto niente.",
                            "That disk is no longer connected, or it changed: go back and choose again. I wrote nothing.")
        try:
            return True, do(dev)
        except Rifiuto as exc:
            return False, str(exc)
        except SenzaSpazio as exc:
            hs.log(f"aggiorna {dev}: {exc}")
            return False, L("Nella partizione di avvio (EFI) di quel disco non c'è abbastanza spazio libero per tenere insieme la "
                            "versione vecchia e la nuova: macOS 27 resta com'era.",
                            "That disk's boot partition (EFI) does not have enough free space to hold the old and the new "
                            "version together: macOS 27 stays as it was.")
        except Rovinata as exc:
            hs.log(f"aggiorna {dev}: {exc}")
            return False, L("La partizione di avvio (EFI) di quel disco non è a posto: non la cambio e non ho scritto niente. "
                            "Fai partire una volta macOS 27 (il suo caricatore ne sistema una parte) e riprova; se resta così, F9 → "
                            "Modalità assistita.",
                            "That disk's boot partition (EFI) is not in order: I do not change it and I wrote nothing. "
                            "Start macOS 27 once (its loader puts part of it right) and try again; if it stays like this, F9 → "
                            "Assisted mode.")
        except (OSError, subprocess.SubprocessError, ImportError) as exc:
            hs.log(f"aggiorna {dev}: {exc}")
            return False, L("Qualcosa è andato storto leggendo o scrivendo.", "Something went wrong while reading or writing.") + " " \
                + _dopo_errore(dev)


def _dopo_errore(dev: str) -> str:
    try:
        with Fat(dev) as fat:
            state = riconosci(fat)["stato"]
        if state == "meta":
            with Fat(dev, write=True) as fat:
                torna(fat)
            state = "normale"
        if state in ("normale", "tornata"):
            return L("macOS 27 su quel disco è com'era prima.", "macOS 27 on that disk is as it was before.")
        if state == "confermata":
            return L("Su quel disco resta la versione aggiornata.", "The updated version stays on that disk.")
    except (OSError, Rovinata, SenzaSpazio, Rifiuto) as exc:
        hs.log(f"aggiorna {dev}: {exc}")
    return L("Se il cambio era cominciato, alla prossima accensione il caricatore rimette da solo la versione di prima. Se macOS "
             "non parte, la copia della partizione fatta prima è sulla chiavetta (comando hml-rimetti-efi nella shell).",
             "If the change had begun, at the next start the loader puts the previous version back by itself. If macOS does not "
             "start, the copy of the partition made before is on the stick (command hml-rimetti-efi in the shell).")


def anteprima(d: dict) -> tuple[bool, str]:
    """Si può aggiornare? Il testo dice che cosa cambia, oppure perché no. Non scrive su quel disco."""
    def do(dev: str) -> str:
        p = _piano(dev)
        news = NOVITA.get(hana.live_version())
        text = [L(f"Adesso: {p.previous}", f"Now: {p.previous}"), L(f"Dopo: {p.version}", f"After: {p.version}")]
        if news:
            text += ["", L(*news)]
        if p.driver:
            text += ["", L("Driver che cambiano:", "Drivers that change:"), *("  " + x for x in p.driver[:12])]
            if len(p.driver) > 12:
                text.append(L(f"  e altri {len(p.driver) - 12}", f"  and {len(p.driver) - 12} more"))
        text += ["", L("Cambiano driver, kernel e impostazioni di avvio" + (", e il caricatore." if p.posti else ". Il caricatore è già questo."),
                       "Drivers, kernel and start settings change" + (", and the loader." if p.posti else ". The loader is already this one."))]
        if p.volume:
            text.append(L("Sono due passi: prima questi file di avvio, con una prova; poi, quando va bene, i file di sistema dentro macOS "
                          "(servono circa 8 GB liberi su quel disco).",
                          "There are two steps: first these start files, with a test; then, once it works, the system files inside macOS "
                          "(about 8 GB free are needed on that disk)."))
        return "\n".join(text)
    return _fai(d, do)


def aggiorna(d: dict, prova: bool = True) -> tuple[bool, str]:
    """Copia la partizione sulla chiavetta, poi mette i file nuovi. Senza la copia non si scrive."""
    def do(dev: str) -> str:
        p = _piano(dev)
        with hana.stick_copies() as folder:
            saved = hmlefi.save(dev, 0, folder, dict(hana.part_about(dev), perche="aggiornamento")) if folder else ""
        if not saved:
            raise Rifiuto(L("Prima di aggiornare salvo una copia intera di quella partizione sulla chiavetta, e non ci riesco: serve la "
                            "chiavetta completa di HackMate-Live (quella con macOS 27 dentro) con circa 350 MB liberi. Non ho "
                            "scritto niente su quel disco.",
                            "Before updating I save a whole copy of that partition on the stick, and I cannot: the complete "
                            "HackMate-Live stick is needed (the one with macOS 27 inside) with about 350 MB free. I wrote nothing on "
                            "that disk."))
        with _scrivi(dev) as fat:
            applica(fat, p, prova)
        hs.log(f"aggiorna {dev}: {p.previous} → {p.version}, {len(p.nuovi)} file, prova={prova}, copia {saved}")
        if not prova:
            return L("Fatto: macOS 27 è aggiornato. Se dà problemi, da qui torni alla versione di prima.",
                     "Done: macOS 27 is updated. If it gives trouble, from here you can go back to the previous version.")
        if p.posti:
            return L("Pronto per la prova. Riavvia, lascia attaccata la chiavetta e falla partire: nel suo menu scegli "
                     "«Prova macOS 27 aggiornato». macOS parte UNA volta con la versione nuova. Poi, da macOS, scegli Riavvia, parti di "
                     "nuovo da questa chiavetta e torna qui per dire se va bene. Se non lo fai, o se macOS si blocca, alla partenza "
                     "dopo dal disco torna da solo alla versione di prima.",
                     "Ready for the test. Restart, leave the stick connected and start from it: in its menu choose \"Test the "
                     "updated macOS 27\". macOS starts ONCE with the new version. Then, in macOS, choose Restart, start from this stick "
                     "again and come back here to say whether it works. If you do not, or if macOS hangs, at the next start from the "
                     "disk it goes back to the previous version by itself.")
        return L("Pronto per la prova. Riavvia e fai partire macOS 27 da quel disco: parte UNA volta con la versione nuova. Poi, "
                 "da macOS, scegli Riavvia, parti di nuovo da questa chiavetta e torna qui per dire se va bene. Se non lo fai, "
                 "o se macOS si blocca, alla partenza dopo torna da solo alla versione di prima.",
                 "Ready for the test. Restart and start macOS 27 from that disk: it starts ONCE with the new version. Then, in "
                 "macOS, choose Restart, start from this stick again and come back here to say whether it works. If you do not, "
                 "or if macOS hangs, at the start after that it goes back to the previous version by itself.")
    return _fai(d, do)


def tieni(d: dict) -> tuple[bool, str]:
    def do(dev: str) -> str:
        with _scrivi(dev) as fat:
            conferma(fat)
        hs.log(f"aggiorna {dev}: confermata")
        return L("Fatto: la versione nuova resta. Se più avanti dà problemi, da qui torni a quella di prima.",
                 "Done: the new version stays. If it gives trouble later, from here you can go back to the previous one.")
    return _fai(d, do)


def indietro(d: dict) -> tuple[bool, str]:
    def do(dev: str) -> str:
        with _scrivi(dev) as fat:
            cpus = [hana.args_cpus((fat.read(XARGS) or b"").decode("utf-8", "replace"))]
            torna(fat)
            cpus.append(hana.args_cpus((fat.read(XARGS) or b"").decode("utf-8", "replace")))
        hs.log(f"aggiorna {dev}: tornata la versione di prima")
        return L("Fatto: macOS 27 è tornato alla versione di prima.", "Done: macOS 27 is back to the previous version.") + (
            "" if cpus[0] == cpus[1] else " " + L("Anche i processori sono quelli di allora: controlla «Processori».",
                                                  "The processors are those of then too: check \"Processors\"."))
    return _fai(d, do)


# -- il secondo passo: i file dentro macOS ------------------------------------------------------------------------------
def _disco_di(dev: str) -> str:
    """Il disco intero di una partizione (/dev/sda1 → /dev/sda, /dev/nvme0n1p1 → /dev/nvme0n1)."""
    return re.sub(r"(?<=\d)p\d+$|(?<=[a-z])\d+$", "", dev)


def _volume(action: str, dev: str, say: Callable[[str], None]) -> str:
    """Lancia «volume ACTION DISCO» di costruisci-in-alpine.sh e aspetta. Dà le righe di aggiorna_volume.py; Rifiuto se ha rifiutato."""
    # il registro è uno solo per tutte le volte: si leggono solo le righe di questa
    log = hana.log_file("volume")
    start = log.stat().st_size if log.exists() else 0
    phase = hana.load_state().get("phase", "")      # le altre schermate guardano l'ultima fase: questa non le riguarda
    ok, why = hana.start("volume", action, _disco_di(dev))
    if not ok:
        raise Rifiuto(why)
    shown = ""
    while True:
        alive = hana.running()
        try:
            with open(log, "rb") as f:
                f.seek(start)
                text = f.read().decode("utf-8", "replace")
        except OSError:
            text = ""
        last = re.findall(r"copiati (\d+) MB su (\d+)", text)
        now = L(f"Copio i file nuovi: {last[-1][0]} MB su {last[-1][1]}", f"Copying the new files: {last[-1][0]} MB of {last[-1][1]}") if last else ""
        if now and now != shown:
            shown = now
            say(now)
        if not alive:
            break
        time.sleep(1)
    hana.save_state(phase=phase)
    refused = re.findall(r"^NO: (.+)$", text, re.M)
    if refused:
        raise Rifiuto(L("I file dentro macOS non si possono cambiare: ", "The files inside macOS cannot be changed: ") + refused[-1])
    if not re.search(rf"^FATTO: {action}$", text, re.M):
        hs.log(f"aggiorna, volume {action}: " + " / ".join(text.strip().splitlines()[-4:]))
        raise OSError((re.findall(r"^ERRORE: (.+)$", text, re.M) or ["?"])[-1])
    return text


def volume_stato(dev: str) -> str:
    """normale, preparo, pronto, scambiato o tolgo: lo dice il volume stesso."""
    return (re.findall(r"^stato: (\w+)$", _volume("stato", dev, lambda _t: None), re.M) or ["normale"])[-1]


def _fai_volume(d: dict, do, say) -> tuple[bool, str]:
    """Come _fai(), ma senza tenere ferma la partizione EFI per tutto il tempo: do(dev) la apre quando serve."""
    dev = d["dev"]
    if hana.running():
        return False, L("Una costruzione o un'installazione è in corso: aspetta che finisca.",
                        "A build or an installation is running: wait until it is done.")
    if not d.get("chi") or hana.part_about(dev) != d["chi"]:
        return False, L("Quel disco non è più collegato, o è cambiato: torna indietro e scegli di nuovo. Non ho scritto niente.",
                        "That disk is no longer connected, or it changed: go back and choose again. I wrote nothing.")
    try:
        return True, do(dev)
    except Rifiuto as exc:
        return False, str(exc)
    except (OSError, Rovinata, SenzaSpazio, subprocess.SubprocessError) as exc:
        hs.log(f"aggiorna volume {dev}: {exc}")
        return False, L("Qualcosa è andato storto. I file dentro macOS si cambiano tutti insieme o per niente: macOS 27 parte lo stesso. "
                        "Rilancia questa voce: riprende da dove era.",
                        "Something went wrong. The files inside macOS change all together or not at all: macOS 27 still starts. Run "
                        "this entry again: it goes on from where it was.")


def _efi(dev: str, do) -> None:
    with hana._ESP_LOCK, _scrivi(dev) as fat:
        do(fat)


def volume_aggiorna(d: dict, say: Callable[[str], None] = lambda _t: None) -> tuple[bool, str]:
    """Il secondo passo: prepara i file nuovi nel disco (macOS non li guarda ancora), poi li scambia tutti insieme."""
    def do(dev: str) -> str:
        with Fat(dev) as fat:
            st = riconosci(fat)
            if st["stato"] not in ("normale", "confermata") or not ((st["scheda"] or {}).get("volume_vecchio")):
                raise Rifiuto(L("Prima finisci il primo passo: la partenza di prova e la conferma.",
                                "First finish the first step: the test start and the confirmation."))
        ok, msg = (True, "") if hana._mounted(hana.area_mnt()) else hana.open_stick_copy()
        if not ok:
            raise Rifiuto(msg)
        if volume_stato(dev) != "scambiato":        # scambiato: ci si era fermati subito dopo, resta da scriverlo nella scheda
            say(L("Confronto i file di macOS…", "Comparing the macOS files…"))
            text = _volume("prepara", dev, say)
            if "è già quello di questa chiavetta" not in text:
                # da qui i file di avvio di prima non possono più tornare da soli: con il volume nuovo non partirebbero
                _efi(dev, metti_da_parte)
                say(L("Metto i file nuovi al loro posto…", "Putting the new files in their place…"))
                _volume("scambia", dev, say)
        _efi(dev, lambda fat: volume_fatto(fat, _metal))
        hs.log(f"aggiorna {dev}: cambiati i file dentro macOS")
        return L("Fatto: anche i file dentro macOS sono quelli nuovi. I tuoi file e i programmi non sono cambiati. Riavvia, togli la chiavetta e "
                 "usa macOS 27. I file di prima restano da parte: se qualcosa non va, da qui torni indietro; se dopo qualche giorno "
                 "va tutto bene, da qui li togli e liberi circa 6 GB.",
                 "Done: the files inside macOS are the new ones too. Your files and programs did not change. Restart, unplug the stick and use "
                 "macOS 27. The previous files are kept aside: if something is wrong, from here you go back; if after a few days all "
                 "is well, from here you remove them and free about 6 GB.")
    return _fai_volume(d, do, say)


def volume_indietro(d: dict, say: Callable[[str], None] = lambda _t: None) -> tuple[bool, str]:
    """I file dentro macOS di prima. I file di avvio restano quelli nuovi, che vanno d'accordo con tutti e due."""
    def do(dev: str) -> str:
        if volume_stato(dev) == "scambiato":
            say(L("Rimetto i file di prima…", "Putting the previous files back…"))
            _volume("torna", dev, say)
        _efi(dev, lambda fat: (volume_fatto(fat, fatto=False), metti_da_parte(fat, via=False)))
        hs.log(f"aggiorna {dev}: tornati i file di prima dentro macOS")
        return L("Fatto: i file dentro macOS sono quelli di prima. I file di avvio sono ancora quelli nuovi, che funzionano anche così; se vuoi "
                 "togliere anche quelli, torna in questa voce.",
                 "Done: the files inside macOS are the previous ones. The start files are still the new ones, which work this way too; if you want "
                 "to remove those as well, come back to this entry.")
    return _fai_volume(d, do, say)


def volume_pulisci(d: dict, say: Callable[[str], None] = lambda _t: None) -> tuple[bool, str]:
    """Toglie i file di prima messi da parte: poi non si torna più indietro."""
    def do(dev: str) -> str:
        _volume("pulisci", dev, say)

        def via(fat: Fat) -> None:
            fat.prepare()
            data = _scheda(fat) or {}
            if not data.get("volume_vecchio"):          # con il volume nuovo le copie dei file di avvio di prima non servono più
                _pulisci(fat)
            if data.pop("volume_prima", ""):
                fat.create(SCHEDA + ".new", (json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode())
                fat.finish(fat.swap(SCHEDA, SCHEDA + ".new"))
                fat.remove(SCHEDA + ".new")
        _efi(dev, via)
        return L("Fatto: tolti i file di prima, lo spazio è di nuovo libero.", "Done: the previous files are gone and the space is free again.")
    return _fai_volume(d, do, say)


# -- le domande, uguali nella guida e nell'installatore grafico ------------------------------------------------------------
def menu(d: dict) -> tuple[str, list[tuple[str, str]]]:
    """Che cosa dire di quel disco e che cosa si può fare: (testo, [(azione, nome)]), la prima è quella consigliata. Può metterci
    un minuto (anteprima). Le azioni sono quelle di fai()."""
    back = ("indietro", L("Torna alla versione di prima", "Go back to the previous version"))
    new, old, state, volume = d.get("dopo") or "?", d.get("prima") or "?", d["stato"], d.get("volume") or ""
    if state == "altra":
        return L("Su quel disco c'è un aggiornamento in corso fatto da un altro programma: non lo tocco.",
                 "An update made by another program is under way on that disk: I leave it alone."), []
    if state == "meta":
        return L("Un aggiornamento è rimasto a metà. Si può rimettere tutto com'era prima; se non fai niente ci pensa il caricatore "
                 "alla prossima accensione.",
                 "An update was left half done. Everything can be put back as it was; if you do nothing the loader does it at the next "
                 "start."), [back]
    if state == "pronta":
        return L(f"L'aggiornamento a {new} è pronto, ma la prova non è ancora stata fatta: riavvia dalla chiavetta e nel suo menu scegli "
                 "«Prova macOS 27 aggiornato». Se quella voce non c'è, fai partire macOS 27 da quel disco.",
                 f"The update to {new} is ready, but the test has not been done yet: restart from the stick and in its menu choose \"Test "
                 "the updated macOS 27\". If that entry is not there, start macOS 27 from that disk."), \
            [("indietro", L("Togli l'aggiornamento", "Remove the update"))]
    if state == "provata":
        return L(f"La partenza di prova con {new} c'è stata. macOS 27 è arrivato alla scrivania, e grafica, rete e audio andavano bene? Se "
                 f"non scegli niente, alla prossima partenza torna {old}.",
                 f"The test start with {new} was done. Did macOS 27 reach the desktop, and did graphics, network and sound work? If you "
                 f"choose nothing, {old} comes back at the next start."), \
            [("tieni", L("Sì, tieni la versione nuova", "Yes, keep the new version")), back]
    if volume == "fatto":
        return L("Questo macOS 27 è aggiornato del tutto. I file di prima sono ancora da parte sul disco (circa 6 GB). Se qualcosa non va "
                 "puoi tornare indietro; se va tutto bene puoi toglierli, e poi indietro non si torna più.",
                 "This macOS 27 is fully updated. The previous files are still kept aside on the disk (about 6 GB). If something is wrong "
                 "you can go back; if all is well you can remove them, and then there is no way back."), \
            [("volume-pulisci", L("Va tutto bene: libera lo spazio", "All is well: free the space")),
             ("volume-indietro", L("Rimetti i file di prima dentro macOS", "Put the previous files back inside macOS"))]
    if volume == "serve" and d.get("installato") == hana.live_version():
        return L("Il primo passo è fatto: i file di avvio sono quelli nuovi. Manca il secondo: i file di sistema dentro macOS. I tuoi file, "
                 "i programmi e le impostazioni restano. Servono circa 8 GB liberi su quel disco e 5-20 minuti. Se la corrente manca, macOS "
                 "27 parte lo stesso e si riprende da qui. Dopo puoi tornare indietro.",
                 "The first step is done: the start files are the new ones. The second is missing: the system files inside macOS. Your "
                 "files, programs and settings stay. About 8 GB free are needed on that disk, and 5-20 minutes. If the power goes, macOS 27 "
                 "still starts and it goes on from here. Afterwards you can go back."), \
            [("volume", L("Aggiorna i file dentro macOS", "Update the files inside macOS")),
             *([("volume-indietro" if d.get("messo") else "indietro", back[1])] if state == "confermata" else [])]
    ok, text = anteprima(d)
    choices = []
    if ok:
        choices.append(("prova", L("Aggiorna, con una partenza di prova", "Update, with one test start")))
        if state == "tornata":
            choices.append(("subito", L("La prova era già andata bene: aggiorna e tieni", "The test already went well: update and keep")))
        text += "\n\n" + L(
            "I tuoi file, i programmi, le scelte e il Wi-Fi restano. Prima salvo una copia sulla chiavetta; se la corrente manca, macOS 27 "
            "torna com'era.",
            "Your files, programs, choices and Wi-Fi stay. First I save a copy on the stick; if the power goes, macOS 27 goes back to how it "
            "was.")
    if state == "confermata":
        choices.append((back[0], back[1] + f": {old}"))
    return text, choices


def fai(action: str, d: dict, say: Callable[[str], None] = lambda _t: None) -> tuple[bool, str]:
    """Una delle azioni di menu(). say: che cosa sta succedendo, per quelle lunghe."""
    do = {"prova": aggiorna, "subito": lambda disk: aggiorna(disk, prova=False), "tieni": tieni, "indietro": indietro,
          "volume": lambda disk: volume_aggiorna(disk, say), "volume-indietro": lambda disk: volume_indietro(disk, say),
          "volume-pulisci": lambda disk: volume_pulisci(disk, say)}
    return do[action](d)


class Lavoro:
    """Una cosa alla volta in un altro filo, per chi non può aspettare (l'installatore grafico chiede ogni tanto a che punto è)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._now: dict = {"corso": False, "testo": "", "fine": None}

    def stato(self) -> dict:
        with self._lock:
            return dict(self._now)

    def avvia(self, do: Callable[[Callable[[str], None]], dict]) -> bool:
        with self._lock:
            if self._now["corso"]:
                return False
            self._now = {"corso": True, "testo": "", "fine": None}

        def say(text: str) -> None:
            with self._lock:
                self._now["testo"] = text

        def run() -> None:
            try:
                end = do(say)
            except Exception as exc:            # noqa: BLE001 - la pagina deve sempre sapere che è finita
                hs.log(f"aggiorna: {exc!r}")
                end = {"ok": False, "testo": L("Qualcosa è andato storto: guarda i registri.", "Something went wrong: see the logs."), "scelte": []}
            with self._lock:
                self._now = {"corso": False, "testo": "", "fine": end}
        threading.Thread(target=run, daemon=True).start()
        return True
