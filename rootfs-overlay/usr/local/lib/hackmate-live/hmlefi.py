"""La partizione EFI (FAT32) di un disco con macOS 27, rovinata da un blocco: guardarla, copiarla, rimetterla.

La usa hmlanathema per la voce F9 «macOS 27 non parte?». Le regole:

* guardare non scrive niente (``look``);
* si scrive solo dove il caricatore di Anathema è riconosciuto e solo quello che è certo; nel dubbio ci si ferma;
* prima di qualunque scrittura una copia della partizione va sulla chiavetta (``save``) e viene riletta;
* anche prima di aggiornare macOS 27 (hmlaggiorna) si fa la stessa copia, intera;
* la copia si rimette con ``restore``: comando ``hml-rimetti-efi`` nella shell della live.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
import struct
import time
import zlib
from pathlib import Path

import hmlsys as hs
from hmli18n import L

SECTOR, BLOCK, MB = 512, 1 << 20, 1 << 20
END = 0x0FFFFFF8        # da qui in su: fine della catena
README = "COME-SI-RIMETTE.txt"


class _Fat:
    """Quanto basta di una FAT32: dove stanno le FAT e i pezzi (cluster), e le catene."""

    def __init__(self, f, boot: bytes):
        self.f = f
        size, self.per, self.reserved, self.fats = struct.unpack_from("<HBHB", boot, 11)
        total, self.length = struct.unpack_from("<I", boot, 32)[0], struct.unpack_from("<I", boot, 36)[0]
        self.root = struct.unpack_from("<I", boot, 44)[0]
        if boot[510:] != b"\x55\xaa" or boot[82:87] != b"FAT32" or size != SECTOR or not self.reserved \
                or self.per not in (1, 2, 4, 8, 16, 32, 64, 128) or self.fats not in (1, 2) or not 0 < self.length < 1 << 20:
            raise ValueError("non è FAT32")
        self.data = self.reserved + self.fats * self.length
        self.top = self.length * 128
        if total:
            self.top = min(self.top, (total - self.data) // self.per + 2)
        if not 2 <= self.root < self.top:
            raise ValueError("cartella principale fuori dalla partizione")

    def read(self, sector: int, count: int) -> bytes:
        self.f.seek(sector * SECTOR)
        return self.f.read(count * SECTOR)

    def fat(self, k: int) -> bytes:
        return self.read(self.reserved + k * self.length, self.length)

    def cluster(self, n: int) -> bytes:
        return self.read(self.data + (n - 2) * self.per, self.per)

    def chain(self, fat: bytes, n: int) -> tuple[list[int], bool]:
        """I pezzi da n in poi secondo quella FAT, e se la catena arriva intera alla fine."""
        out = [n]
        while len(out) < 4096:
            n = struct.unpack_from("<I", fat, n * 4)[0] & 0x0FFFFFFF
            if n >= END:
                return out, True
            if not 2 <= n < self.top or n in out:
                return out, False
            out.append(n)
        return out, False


def _names(raw: bytes) -> dict:
    """Le voci di una cartella: nome 8.3 → (attributi, primo pezzo)."""
    found = {}
    for i in range(0, len(raw) - 31, 32):
        e = raw[i:i + 32]
        if not e[0]:
            break
        if e[0] != 0xE5 and e[11] != 0x0F:
            found[e[:11]] = (e[11], struct.unpack_from("<H", e, 20)[0] << 16 | struct.unpack_from("<H", e, 26)[0])
    return found


def _ends(raw: bytes) -> bool:
    """La cartella finisce qui dentro (una voce che comincia con zero)?"""
    return any(not raw[i] for i in range(0, len(raw), 32))


def look(dev: str) -> dict:
    """Legge la partizione senza montarla. {} se non si legge. Altrimenti
    loader: c'è \\anathema\\xkernel; writes: [(posizione, byte)] da rimettere, solo cose certe; stop: è rovinata, ma non si sa
    con certezza com'era e non va toccata; head: quanti byte dall'inizio tengono settori riservati, FAT e cartella principale."""
    try:
        with open(dev, "rb") as f:
            for at in (0, 6 * SECTOR):      # il settore di avvio, o la sua copia
                f.seek(at)
                boot = f.read(SECTOR)
                try:
                    vol = _Fat(f, boot)
                except (ValueError, struct.error):
                    continue
                return _judge(vol, boot if at else b"")
    except (OSError, struct.error) as exc:
        hs.log(f"efi {dev}: {exc}")
    return {}


def _judge(vol: _Fat, boot: bytes) -> dict:
    fats = [vol.fat(k) for k in range(vol.fats)]
    roots = [vol.chain(fat, vol.root) for fat in fats]
    good = [k for k, (_c, whole) in enumerate(roots) if whole]
    writes, stop = [(0, boot)] if boot else [], False
    clusters = roots[good[0] if good else 0][0]
    if good and len(good) == len(fats):
        stop = any(c != clusters for c, _w in roots)            # le due FAT dicono cose diverse
    else:
        if good:                    # una FAT è buona: i suoi valori, per tutti i pezzi della cartella, vanno nell'altra
            values = {n: fats[good[0]][n * 4:n * 4 + 4] for n in clusters}
            stop = not _ends(vol.cluster(clusters[-1]))
        else:                       # nessuna è buona: certo solo se la cartella finisce già nel primo pezzo
            values = {vol.root: struct.pack("<I", 0x0FFFFFFF)}
            stop = any(len(c) > 1 for c, _w in roots) or not _ends(vol.cluster(vol.root))
        fixed = [bytearray(fat) for fat in fats]
        for k in range(len(fats)):
            if k in good:
                continue
            for n, value in values.items():
                if fats[k][n * 4:n * 4 + 4] != value:
                    writes.append(((vol.reserved + k * vol.length) * SECTOR + n * 4, value))
                fixed[k][n * 4:n * 4 + 4] = value
        # fsck.fat e Linux si fidano della prima FAT: se era lei quella rovinata, il resto deve essere uguale alla seconda
        stop = stop or (0 not in good and any(fat != fixed[0] for fat in fixed))
    kind, first = _names(b"".join(vol.cluster(n) for n in clusters)).get(b"ANATHEMA   ", (0, 0))
    loader = False
    if kind & 0x10 and 2 <= first < vol.top:
        for fat in (fats[k] for k in good or range(len(fats))):
            loader = loader or b"XKERNEL    " in _names(b"".join(vol.cluster(n) for n in vol.chain(fat, first)[0]))
    return {"loader": loader, "stop": stop, "writes": [] if stop else writes,
            "head": (vol.data + (max(clusters) - 1) * vol.per) * SECTOR}


def write(dev: str, writes: list[tuple[int, bytes]]) -> None:
    if not writes:
        return
    with open(dev, "r+b") as f:
        for pos, data in writes:
            f.seek(pos)
            f.write(data)
        f.flush()
        os.fsync(f.fileno())


def _size(dev: str) -> int:
    with open(dev, "rb") as f:
        return f.seek(0, os.SEEK_END)


def _pieces(f, count: int):
    while count > 0:
        piece = f.read(min(BLOCK, count))
        if not piece:
            raise OSError("la partizione finisce prima del previsto")
        count -= len(piece)
        yield piece


def _digest(path: Path) -> tuple[str, int]:
    """Impronta e misura di quello che c'è dentro una copia, decompressa."""
    h, n = hashlib.sha256(), 0
    with gzip.open(path, "rb") as f:
        while piece := f.read(BLOCK):
            h.update(piece)
            n += len(piece)
    return h.hexdigest(), n


def save(dev: str, head: int, folder: Path, about: dict | None = None) -> str:
    """La partizione dev, compressa, in folder: tutta, o se non c'è spazio solo i primi head byte (settori riservati, FAT,
    cartella principale; nel nome c'è «ridotta»). La rilegge prima di dirla buona. Restituisce il nome, "" se non ci sta o non riesce."""
    tmp = folder / "copia.tmp"
    try:
        size, free = _size(dev), shutil.disk_usage(folder).free
        count = size if free > size + 128 * MB else head        # sulla chiavetta resta posto per le installazioni
        if not 0 < count <= size or free < count + 16 * MB:
            hs.log(f"efi {dev}: niente copia, liberi {free} byte")
            return ""
        h = hashlib.sha256()
        with open(dev, "rb") as f, open(tmp, "wb") as raw:
            os.chmod(tmp, 0o600)
            with gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=1, mtime=0, filename="") as out:
                for piece in _pieces(f, count):
                    h.update(piece)
                    out.write(piece)
            raw.flush()
            os.fsync(raw.fileno())
            if hasattr(os, "posix_fadvise"):        # così la rilettura viene dalla chiavetta, non dalla memoria
                os.posix_fadvise(raw.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        if _digest(tmp) != (h.hexdigest(), count):
            raise OSError("la copia riletta è diversa")
        name = base = "efi-" + time.strftime("%Y%m%d-%H%M%S") + ("" if count == size else "-ridotta")
        n = 1
        while (folder / f"{name}.json").exists() or (folder / f"{name}.gz").exists():
            n += 1
            name = f"{base}-{n}"
        os.replace(tmp, folder / f"{name}.gz")
        info = dict(about or {}, bytes=count, size=size, whole=count == size, sha256=h.hexdigest())
        for path, text in ((folder / README, readme()), (folder / f"{name}.json", json.dumps(info, ensure_ascii=False))):
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text + "\n")
                fh.flush()
                os.fsync(fh.fileno())
        hs.log(f"efi {dev}: copia {name}, {count} byte su {size}")
        return name
    except (OSError, EOFError, zlib.error) as exc:
        hs.log(f"efi {dev}: copia non riuscita: {exc}")
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        return ""


def readme() -> str:
    return ("Copie della partizione di avvio (EFI) di macOS 27, fatte da HackMate-Live prima di ripararla o aggiornarla.\n"
            "Per rimetterne una com'era: avvia da questa chiavetta con quel disco collegato, F9 > «Apri una shell di root», e scrivi\n\n"
            "    hml-rimetti-efi\n\n"
            "Mostra le copie; poi «hml-rimetti-efi NOME» la rimette, solo sul disco da cui viene e dopo una conferma.\n"
            "Non darle ad altri: possono contenere la password del Wi-Fi e file di Apple.\n\n"
            "Copies of macOS 27's boot partition (EFI), made by HackMate-Live before repairing or updating it.\n"
            "To put one back: start from this stick with that disk connected, F9 > \"Open a root shell\", then type\n"
            "hml-rimetti-efi (lists them) and hml-rimetti-efi NAME (puts it back, only on the disk it came from, after asking).\n"
            "Do not give them away: they may hold the Wi-Fi password and Apple files.")


def copies(folder: Path) -> dict[str, dict]:
    """Le copie intere (con la loro scheda) nella cartella, dalla più vecchia."""
    out = {}
    for card in sorted(folder.glob("efi-*.json")):
        try:
            info = json.loads(card.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(info, dict) and card.with_suffix(".gz").is_file():
            out[card.stem] = info
    return out


def restore(folder: Path, name: str, dev: str, partuuid: str = "") -> tuple[bool, str]:
    """Rimette la copia name su dev, solo se è la stessa partizione (misura e codice) e la copia è intatta; poi rilegge."""
    info = copies(folder).get(name)
    if not info:
        return False, L("Quella copia non c'è.", "There is no such copy.")
    path = folder / f"{name}.gz"
    try:
        if (info.get("partuuid") or "") != partuuid or info.get("size") != _size(dev):
            return False, L("Non è la partizione da cui viene la copia: non scrivo niente.",
                            "It is not the partition the copy came from: I write nothing.")
        if any(line.split()[0] == dev for line in hs.read("/proc/mounts").splitlines() if line.split()):
            return False, L("Quella partizione è in uso: non scrivo niente.", "That partition is in use: I write nothing.")
        if _digest(path) != (info.get("sha256"), info.get("bytes")):
            return False, L("La copia è rovinata: non scrivo niente.", "The copy is damaged: I write nothing.")
        with gzip.open(path, "rb") as f, open(dev, "r+b") as out:
            while piece := f.read(BLOCK):
                out.write(piece)
            out.flush()
            os.fsync(out.fileno())
        h = hashlib.sha256()
        with open(dev, "rb") as f:
            for piece in _pieces(f, info["bytes"]):
                h.update(piece)
    except (OSError, EOFError, zlib.error) as exc:
        hs.log(f"efi {dev}: {exc}")
        return False, L("Non sono riuscito a rimettere la copia: riprova.", "I could not put the copy back: try again.")
    if h.hexdigest() != info["sha256"]:
        return False, L("Riletta, la partizione è diversa dalla copia: riprova.",
                        "Read back, the partition differs from the copy: try again.")
    return True, L("Copia rimessa: la partizione è com'era quando l'ho copiata.",
                   "Copy put back: the partition is as it was when I copied it.") + (
        "" if info.get("whole") else " " + L("(Solo settori di avvio, FAT e cartella principale: la copia era ridotta.)",
                                             "(Only boot sectors, FATs and root folder: it was a reduced copy.)"))


def main(argv: list[str]) -> int:
    import hmlanathema as hana
    with hana.stick_copies() as folder:
        if not folder:
            print(L("Non trovo la chiavetta completa di HackMate-Live con le copie.",
                    "I cannot find the complete HackMate-Live stick with the copies."))
            return 1
        found = copies(folder)
        if len(argv) != 1:
            for name, info in found.items():
                print(f"{name}  {info.get('model') or '?'}  {info.get('bytes', 0) // MB} MB")
            print(L(f"{len(found)} copie. Per rimetterne una: hml-rimetti-efi NOME",
                    f"{len(found)} copies. To put one back: hml-rimetti-efi NAME"))
            return 0
        info = found.get(argv[0]) or {}
        dev = hana.part_by_uuid(info.get("partuuid") or "", info.get("disco") or "")
        if not dev:
            print(L("Quella copia non c'è, o il disco da cui viene non è collegato (o è collegato anche un disco gemello, scritto "
                    "dalla stessa copia di macOS 27: allora lascia solo quello giusto).",
                    "There is no such copy, or the disk it came from is not connected (or a twin disk, written from the same "
                    "macOS 27 copy, is connected too: then leave only the right one)."))
            return 1
        if not info.get("seriale"):
            print(L("Attenzione: non posso distinguere quel disco da un altro uguale con macOS 27. Controlla che sia proprio lui.",
                    "Careful: I cannot tell that disk from another identical one with macOS 27. Check that it is the right one."))
        update = info.get("perche") == "aggiornamento"
        print(L(f"Rimetto {argv[0]} su {dev} ({info.get('model') or '?'}). La partizione di avvio torna "
                + ("com'era prima dell'aggiornamento. " if update else "rovinata com'era. ") + "Scrivi SI per continuare: ",
                f"I put {argv[0]} back on {dev} ({info.get('model') or '?'}). The boot partition becomes "
                + ("as it was before the update. " if update else "damaged again as it was. ") + "Type SI to go on: "),
              end="", flush=True)
        try:
            if input().strip().upper() != "SI":
                return 1
        except EOFError:
            return 1
        ok, msg = restore(folder, argv[0], dev, info["partuuid"])
        print(msg)
        return 0 if ok else 1


if __name__ == "__main__":
    import sys
    sys.exit(main(sys.argv[1:]))
