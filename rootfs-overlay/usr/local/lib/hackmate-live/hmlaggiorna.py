"""Aggiornare dalla chiavetta un macOS 27 già installato, senza reinstallare: solo la partizione EFI.

Cambiano i file che macOS usa per partire (collezione dei driver, kernel e simili, argomenti di avvio se servono); il volume
di macOS non si apre nemmeno. Restano com'erano: le scelte dell'installazione, i processori, usbmap.txt, il Wi-Fi, la lista
di fiducia dei programmi di quel disco, i file che non sono nostri e il caricatore (EFI/BOOT/BOOTX64.EFI).

Come va (il lavoro lo fa il caricatore di Anathema 0.1.5, crates/anathema-xboot/src/update.rs, letto e non cambiato):

* i file nuovi si scrivono accanto (X.new) e quelli di adesso si copiano in X.prev;
* anathema/update-pending dice al caricatore che cosa rimettere. Finché si scambiano i file dice tries=3: se manca la
  corrente, la partenza dopo rimette tutto com'era. A cose fatte, con un settore solo, diventa tries=2: una partenza di
  prova, e a quella dopo il caricatore torna da solo alla versione di prima;
* l'aggiornamento resta solo se poi lo si conferma da qui: update-pending diventa update-undo e i X.prev restano, così
  «torna alla versione di prima» si può sempre fare.

Si aggiornano i dischi che hanno la nostra scheda (hackmate-installato.json, dalla 1.13), con lo stesso macOS e la stessa
Anathema. Gli altri si riconoscono, si spiega perché, e non si scrive niente.

Il caricatore resta quello del disco: non ha una partenza di prova, e uno sbagliato non fa partire più niente. Se quello della
chiavetta è diverso si dice, e se la versione nuova ne ha bisogno (FACOLTATIVE) non si aggiorna.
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
LOADERS = ("EFI/BOOT/BOOTX64.EFI", "EFI/Anathema/BOOTX64.EFI")
# le porte USB: usbmap.txt può essere scritto a mano, usbseen.txt lo scrive il caricatore quando trova una porta nuova. Non si
# toccano mai, e se cambiano il disco non è «modificato»
PORTE = (A + "usbmap.txt", A + "usbseen.txt")
# Le nostre correzioni al caricatore (patches/<versione>/*.patch che toccano anathema-xboot) di cui kernel e driver nuovi NON
# hanno bisogno: con il caricatore di prima partono lo stesso. Una che non è qui vale come necessaria e ferma l'aggiornamento
FACOLTATIVE = ("07-porte-usb-ricordate.patch",)     # ricorda le porte usate; senza, le sceglie come prima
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
    """new con la lista di old: è fatta per i programmi di quel disco (update.rs, trustlist.rs carry)."""
    data = lista(old)[2]
    at, room, _ = lista(new)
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
    out: dict = {"target": [], "text": text}
    for line in text[:-4].splitlines():
        key, sep, value = line.partition("=")
        if not sep:
            return None
        if key == "target":
            out["target"].append(value)
        else:
            out[key] = value
    return out if out["target"] and str(out.get("tries", "")).isdigit() and "version" in out and "previous" in out else None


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
    known = {f["file"] for f in (_scheda(fat) or {}).get("efi", [])}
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
    {'stato', 'scheda', 'prima', 'dopo'}; stato:
      normale     nessun aggiornamento in corso
      pronta      aggiornata, la partenza di prova non c'è ancora stata
      provata     la partenza di prova c'è stata: confermare o tornare indietro
      confermata  aggiornata e confermata, si può tornare alla versione di prima
      tornata     la prova è finita ed è tornata la versione di prima
      meta        un cambio è rimasto a metà: il caricatore, o noi, rimettiamo la versione di prima
      altra       un aggiornamento fatto da un altro programma (quello di Anathema): non si tocca"""
    pending, undo, back = _pending(fat.read(PENDING)), _pending(fat.read(UNDO)), fat.read(BACK)
    out: dict = {"stato": "normale", "scheda": _scheda(fat), "prima": "", "dopo": ""}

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


def controlla_scheda(fat: Fat, live: str, commit: str) -> dict:
    """La scheda del disco se si può aggiornare con questa chiavetta, altrimenti Rifiuto con il perché."""
    data = _scheda(fat)
    if data is None:
        found = versione_dai_file(fat)
        if found == "0.1.0":
            raise _reinstalla(L("Questo macOS 27 è stato installato con Anathema 0.1.0 (HackMate-Live 1.12). Le versioni "
                                "nuove cambiano anche i file dentro macOS, non solo quelli di avvio: aggiornare solo l'avvio lo "
                                "fermerebbe.",
                                "This macOS 27 was installed with Anathema 0.1.0 (HackMate-Live 1.12). The new versions also "
                                "change files inside macOS, not only the start files: updating only those would stop it."))
        if found:
            raise _reinstalla(L("Questo macOS 27 è stato installato con una versione di prova di Anathema (d7a1104), prima della "
                                "0.1.5: i suoi file dentro macOS non vanno d'accordo con quelli di avvio nuovi.",
                                "This macOS 27 was installed with a test version of Anathema (d7a1104), before 0.1.5: its files "
                                "inside macOS do not match the new start files."))
        raise _reinstalla(L("Su questo disco non c'è la scheda di HackMate-Live, che dice con che cosa è stato installato: "
                            "non posso sapere che cosa cambiare.",
                            "This disk does not have HackMate-Live's record of what it was installed with: I cannot know what to "
                            "change."))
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
    if data["anathema"]["commit"] != commit:
        # il caricatore, il kernel e i driver di Anathema vanno insieme: cambiare anche il caricatore non si fa ancora
        raise _reinstalla(L("Su quel disco c'è un'altra versione di Anathema. Questa voce aggiorna le correzioni e i driver di "
                            "HackMate-Live, non Anathema.",
                            "That disk has another version of Anathema. This entry updates HackMate-Live's fixes and drivers, not "
                            "Anathema."))
    return data


# -- il piano ----------------------------------------------------------------------------------------------------------
@dataclass
class Piano:
    nuovi: dict[str, bytes]             # file da cambiare o aggiungere, con il contenuto nuovo
    version: str
    previous: str
    driver: list[str] = field(default_factory=list)     # che cosa cambia nei driver, letto dai file
    caricatore: bool = False            # quello della chiavetta è diverso, e sul disco resta il suo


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
            correzioni: list[Correzione] | None = None, caricatore: tuple[str, ...] = ()) -> Piano:
    """Che cosa cambiare. nuovi: i file del caricatore pronto con le stesse scelte ({percorso: byte}); metal: lo SHA-256 del
    pezzo di questa chiavetta che va in quel punto del volume, "" se non c'è; ammessi: le parole note degli argomenti
    (installato.argomenti); correzioni: quelle che la collezione nuova deve avere se il disco le ha; caricatore: le correzioni al
    caricatore senza cui i file nuovi non vanno. Rifiuto se qualcosa non torna. Non scrive."""
    correzioni = correzioni or []
    data = controlla_scheda(fat, live, commit)
    choices = data["scelte"]
    if not any(_nostro(fat.read(p)) for p in LOADERS):
        raise Rifiuto(L("Il caricatore di macOS 27 su quel disco non è il nostro o non sa tornare indietro da solo: senza, un "
                        "aggiornamento non sarebbe sicuro. Non ho scritto niente.",
                        "macOS 27's loader on that disk is not ours or cannot go back by itself: without that an update would "
                        "not be safe. I wrote nothing."))
    ours = next((d for n, d in nuovi.items() if n.lower() == LOADERS[0].lower()), b"")
    other = bool(ours) and any(d != ours for d in map(fat.read, LOADERS) if _nostro(d))
    if other and caricatore:
        raise _reinstalla(L(f"La versione nuova ha bisogno anche del caricatore nuovo ({caricatore[0]}), e questa funzione non lo "
                            "cambia: con quello di prima macOS 27 potrebbe non partire.",
                            f"The new version also needs the new loader ({caricatore[0]}), and this function does not change it: "
                            "with the old one macOS 27 might not start."))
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
    for v in data["volume"]:
        if v.get("pezzo") == "metal" and v.get("come") == "messo" and (not v.get("sha256") or metal(v["percorso"]) != v["sha256"]):
            raise _reinstalla(L("La grafica Metal dentro quel macOS 27 è diversa da quella di questa chiavetta, e deve andare "
                                "d'accordo con i driver nuovi.",
                                "The Metal graphics inside that macOS 27 differ from this stick's, and they must match the new "
                                "drivers."))
    old, extra = fat.read(XKC) or b"", _avanzi(fat)
    change: dict[str, bytes] = {}
    news: list[str] = []
    for name, new in sorted(nuovi.items()):
        if not name.startswith(A) or name.lower() in PORTE \
                or re.fullmatch(r"anathema/(xargs.*|hackmate-installato\.json)", name, re.I):
            continue                                # caricatore, argomenti e porte USB: restano quelli del disco
        now = None if name in extra else fat.read(name)      # un avanzo lo toglie _pulisci()
        if now is not None and name not in known:
            raise Rifiuto(L(f"Su quel disco c'è già un file {name} che non è nostro. Non ho scritto niente.",
                            f"That disk already has a file {name} that is not ours. I wrote nothing."))
        if name == XKC:
            try:
                new = porta_lista(old, new)
                if choices["rete"] == "wifi":
                    new = porta_rete(old, new)
                had, has = driver(old), driver(new)
            except Rifiuto as exc:
                raise _reinstalla({
                    "rete": L("Non trovo dove stanno il nome e la password del Wi-Fi nei driver di quel disco.",
                              "I cannot find where the Wi-Fi name and password are in that disk's drivers.")}.get(
                    str(exc), L("La raccolta dei driver su quel disco non è come me l'aspettavo.",
                                "The driver collection on that disk is not as I expected."))) from None
            gone = [k for k, v in had.items() if k not in has or (has[k] != v if k.startswith("com.apple.")
                                                                  else _numeri(has[k]) < _numeri(v))]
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
    if not change:
        raise Rifiuto(L("Quel macOS 27 ha già i file di avvio di questa chiavetta: non c'è niente da aggiornare.",
                        "That macOS 27 already has this stick's start files: there is nothing to update."))
    before = _nome(str(data["hackmate_live"]), data["anathema"]["commit"], str(data["anathema"].get("correzioni") or ""))
    data["hackmate_live"], data["anathema"]["correzioni"] = live, fixes
    data["anathema"]["patch"] = None                # quelle dei file nuovi la chiavetta non le dice; caricatore: resta il suo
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
    data["efi"] = [known[n] for n in sorted(known)]
    change[SCHEDA] = (json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode()
    return Piano(change, _nome(live, commit, fixes), before, news, other)


# -- scrivere ----------------------------------------------------------------------------------------------------------
def _testo(p: Piano, tries: int, phase: str) -> bytes:
    """phase è lunga cinque lettere: da «metto» a «prova» si passa riscrivendo un settore solo. La riga hackmate= il
    caricatore la ignora e la conserva."""
    return (f"version={p.version}\nprevious={p.previous}\ntries={tries}\nhackmate={phase}\n"
            + "".join(f"target={t}\n" for t in sorted(p.nuovi)) + "end\n").encode()


def _resti(fat: Fat, *more: str) -> list[str]:
    """Quello che resta di un aggiornamento finito, nell'ordine in cui si toglie: i file aggiunti e non più voluti, ciò che
    dice che cosa rimettere, poi le copie. Solo i nomi che facciamo noi."""
    names = {f["file"].lower() for f in (_scheda(fat) or {}).get("efi", [])} | {SCHEDA, XARGS, *more}
    for f in (UNDO, BACK):
        p = _pending(fat.read(f))
        names |= {t.lower() for t in (p or {}).get("target", [])} | {s.path.lower() for s in _scambi(fat.read(f))}
    extra = _avanzi(fat)
    names |= {t.lower() for t in extra}
    return extra + [BACK, UNDO] + [A + n for n in fat.names(A[:-1]) for end in (".prev-absent", ".prev", ".new")
                                   if n.lower().endswith(end) and A + n.lower()[:-len(end)] in names]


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
    gone = _resti(fat, *p.nuovi)
    old = {t: None if t in gone else fat.read(t) for t in p.nuovi}
    need = sum(fat.need(len(new)) + fat.need(len(old[t] or b"")) for t, new in p.nuovi.items()) + 64 * 1024
    room = fat.free() + sum(e.size // fat.cluster * fat.cluster for e in map(fat.find, gone) if e)
    if room < need:                     # si guarda prima di togliere le copie dell'aggiornamento precedente
        raise SenzaSpazio(f"servono {need // MB + 1} MB, liberi {room // MB}")
    _pulisci(fat, *p.nuovi)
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
    for t, new in p.nuovi.items():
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
    for t in p["target"]:
        data, want = fat.read(t), (known.get(t) or {}).get("sha256")
        if data is None or (want and hashlib.sha256(data).hexdigest() != want):
            raise Rifiuto(L(f"Il file {t} non è quello dell'aggiornamento: non confermo. Torna alla versione di prima.",
                            f"The file {t} is not the update's: I do not confirm it. Go back to the previous version."))
    for f in (UNDO, BACK):
        fat.remove(f)
    fat.create(UNDO, p["text"].encode())
    fat.remove(PENDING)


def torna(fat: Fat) -> None:
    """Rimette la versione di prima, come farebbe il caricatore: se ci si ferma a metà, finisce lui."""
    fat.prepare()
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
    for t in p["target"]:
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
            out.append({**{k: d.get(k) for k in ("dev", "model", "size", "usb")}, **st, "chi": hana.part_about(d["dev"]),
                        "installato": str(card.get("hackmate_live") or "")})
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


def _caricatore() -> tuple[str, ...]:
    """Le correzioni al caricatore di questa versione di cui i file nuovi hanno bisogno."""
    folder = hana.script_dir() / "patches" / hana.ANATHEMA_REV[:7]
    return tuple(p.name for p in sorted(folder.glob("*.patch"))
                 if p.name not in FACOLTATIVE and "\n+++ b/crates/anathema-xboot/src/" in p.read_text(encoding="utf-8"))


def _metal(path: str) -> str:
    try:
        return hashlib.sha256((hana.work_dir() / "metal/radice" / path.lstrip("/")).read_bytes()).hexdigest()
    except OSError:
        return ""


def _piano(dev: str) -> Piano:
    live, commit = hana.live_version(), hana.ANATHEMA_REV
    with Fat(dev) as fat:
        choices = controlla_scheda(fat, live, commit)["scelte"]     # prima il disco: il rifiuto più chiaro è il suo
    files = nuovi_file(choices)
    with Fat(dev) as fat:
        fat.check()
        return prepara(fat, files, live, commit, hana.patch_mark(), _metal,
                       lambda line: _di_anathema("installato").argomenti(line, ""), _correzioni(), _caricatore())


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
        text += ["", L("Cambiano driver, kernel e impostazioni di avvio. Il caricatore resta quello che c'è già su quel disco"
                       + (": quello di questa chiavetta è più nuovo, ma le sue novità arrivano solo reinstallando." if p.caricatore
                          else ", uguale a quello di questa chiavetta."),
                       "Drivers, kernel and start settings change. The loader stays the one already on that disk"
                       + (": this stick's is newer, but what is new in it only comes by reinstalling." if p.caricatore
                          else ", the same as this stick's."))]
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
