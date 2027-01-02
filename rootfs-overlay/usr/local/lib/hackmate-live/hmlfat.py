"""Scrivere nella partizione EFI (FAT32) di un macOS 27 installato senza che un'interruzione la rovini.

Linux, quando cambia nome a un file su FAT, fa più scritture e toglie il nome vecchio prima che il nuovo sia a posto: se la
corrente manca lì in mezzo il file non ha più un nome. Qui si scrive direttamente, a partizione smontata, in quest'ordine:
prima il contenuto in posti liberi, poi la tabella dei posti, per ultima la voce della cartella, che sta in un settore solo
(o è scritto o non lo è). Due file si scambiano il contenuto come fa il caricatore di Anathema (crates/anathema-fat, 070cf06):
tre settori, uno alla volta, e a ogni punto chi riprende sa che cosa manca.

Se la partizione non è sana da cima a fondo non si scrive niente: ripararla è compito di hmlefi. La usa hmlaggiorna.
"""

from __future__ import annotations

import os
import struct
import time
from array import array
from dataclasses import dataclass, field

SECTOR, CHUNK = 512, 1 << 20
END, FREE = 0x0FFFFFF8, 0
DIR, LABEL, LONG = 0x10, 0x08, 0x0F


class Rovinata(Exception):
    """La partizione non è una FAT32 sana, o non è più quella di prima: non si scrive."""


class SenzaSpazio(Exception):
    """Non c'è abbastanza spazio libero nella partizione."""


@dataclass
class Voce:
    at: int                 # dove sta la voce, in byte
    name: str
    short: bytes
    dir: bool
    first: int              # primo pezzo e grandezza, come sono scritti
    size: int
    long: list[int] = field(default_factory=list)

    @property
    def place(self) -> tuple[int, int]:
        return self.first, self.size


NOWHERE = (0, 0)


@dataclass
class Scambio:
    """path prende il contenuto di other, e other quello di path: dove stavano tutti e due prima di cominciare.
    Il testo è quello delle righe swap= del caricatore."""
    path: str
    other: str
    comes: tuple[int, int]
    goes: tuple[int, int]

    def __str__(self) -> str:
        return "%s %s %08x %08x %08x %08x" % (self.path, self.other, *self.comes, *self.goes)

    @classmethod
    def da(cls, text: str) -> "Scambio":
        path, other, *n = text.split(" ")
        a, b, c, d = (int(x, 16) for x in n)
        return cls(path, other, (a, b), (c, d))


class Fat:
    """La partizione dev (dispositivo o immagine). start: dove comincia, per provare su un'immagine di disco intero."""

    def __init__(self, dev: str, write: bool = False, start: int = 0):
        flags = (os.O_RDWR if write else os.O_RDONLY) | getattr(os, "O_BINARY", 0)
        if write and hasattr(os, "O_EXCL") and str(dev).startswith("/dev/"):
            flags |= os.O_EXCL              # su un dispositivo: rifiuta se è montato o in uso
        self.fd, self.start = os.open(dev, flags), start
        try:
            self._open()
        except BaseException:
            os.close(self.fd)
            raise

    def __enter__(self) -> "Fat":
        return self

    def __exit__(self, *_exc) -> None:
        os.close(self.fd)

    # -- settori ------------------------------------------------------------------------------------------------------
    def _read(self, at: int, count: int) -> bytes:
        os.lseek(self.fd, self.start + at, os.SEEK_SET)
        out = b""
        while len(out) < count:
            piece = os.read(self.fd, count - len(out))
            if not piece:
                raise Rovinata("la partizione finisce prima del previsto")
            out += piece
        return out

    def _write(self, at: int, data: bytes) -> None:
        os.lseek(self.fd, self.start + at, os.SEEK_SET)
        view = memoryview(data)
        while view:
            view = view[os.write(self.fd, view):]

    def sync(self) -> None:
        """Torna quando tutto quello che è stato scritto è davvero sul disco; le letture dopo vengono da lì."""
        os.fsync(self.fd)
        if hasattr(os, "posix_fadvise"):
            os.posix_fadvise(self.fd, 0, 0, os.POSIX_FADV_DONTNEED)

    def _open(self) -> None:
        b = self._read(0, SECTOR)
        size, self.per, reserved, fats, roots = struct.unpack_from("<HBHBH", b, 11)
        total, self.length = struct.unpack_from("<II", b, 32)
        self.root, self.info = struct.unpack_from("<IH", b, 44)
        if b[510:] != b"\x55\xaa" or b[82:87] != b"FAT32" or size != SECTOR or not reserved or roots or fats not in (1, 2) \
                or self.per not in (1, 2, 4, 8, 16, 32, 64, 128) or not 0 < self.length < 1 << 20 or not total \
                or struct.unpack_from("<H", b, 40)[0] & 0x80:           # una sola tabella attiva: mai vista, non si tocca
            raise Rovinata("non è una FAT32 che so cambiare")
        self.tables = [(reserved + k * self.length) * SECTOR for k in range(fats)]
        self.data = (reserved + fats * self.length) * SECTOR
        self.cluster = self.per * SECTOR
        self.top = min(self.length * 128, (total - self.data // SECTOR) // self.per + 2)
        self.fat = self._table(0)

    def _table(self, k: int) -> array:
        out = array("I")
        out.frombytes(self._read(self.tables[k], self.length * SECTOR))
        return out

    def _at(self, n: int) -> int:
        return self.data + (n - 2) * self.cluster

    def _next(self, n: int) -> int:
        return self.fat[n] & 0x0FFFFFFF

    def chain(self, n: int) -> list[int]:
        out, seen = [], set()
        while True:
            if not 2 <= n < self.top or n in seen:
                raise Rovinata("un file o una cartella è interrotto a metà")
            out.append(n)
            seen.add(n)
            n = self._next(n)
            if n >= END:
                return out

    # -- cartelle -----------------------------------------------------------------------------------------------------
    def _slots(self, folder: int) -> list[tuple[int, bytes]]:
        """Tutti i posti da 32 byte di una cartella: (dove, contenuto)."""
        out = []
        for n in self.chain(folder):
            raw = self._read(self._at(n), self.cluster)
            out += [(self._at(n) + i, raw[i:i + 32]) for i in range(0, self.cluster, 32)]
        return out

    def entries(self, folder: int) -> list[Voce]:
        out, long, parts = [], b"", []
        for at, e in self._slots(folder):
            if not e[0]:
                break
            if e[0] == 0xE5:
                long, parts = b"", []
            elif e[11] & 0x3F == LONG:
                if e[0] & 0x40:             # qui comincia un nome: quello che c'era prima è un avanzo
                    long, parts = b"", []
                long, parts = e[1:11] + e[14:26] + e[28:32] + long, parts + [at]
            else:
                name = long.decode("utf-16-le", "replace").split("\0")[0] if long else _short(e)
                if not e[11] & LABEL:
                    first = struct.unpack_from("<H", e, 20)[0] << 16 | struct.unpack_from("<H", e, 26)[0]
                    out.append(Voce(at, name, e[:11], bool(e[11] & DIR), first, struct.unpack_from("<I", e, 28)[0], parts))
                long, parts = b"", []
        return out

    def _folder(self, path: str) -> int | None:
        """Il primo pezzo della cartella path ("" = la principale), None se non c'è."""
        n = self.root
        for part in [p for p in path.split("/") if p]:
            hit = next((e for e in self.entries(n) if e.dir and _same(e, part)), None)
            if not hit:
                return None
            n = hit.first
        return n

    def find(self, path: str) -> Voce | None:
        """Il file path, con le «/» e senza badare a maiuscole e minuscole. None se non c'è."""
        parent, _, name = path.rpartition("/")
        folder = self._folder(parent)
        return None if folder is None else next((e for e in self.entries(folder) if not e.dir and _same(e, name)), None)

    def _contents(self, first: int, size: int) -> bytes:
        if not size:
            return b""
        chain, out, need = self.chain(first), [], -(-size // self.cluster)
        if len(chain) < need:
            raise Rovinata("un file è più corto di quanto dice la sua voce")
        for a, n in _runs(chain[:need]):        # un firmware può tenere da parte più posto di quello che serve
            for k in range(0, n * self.cluster, CHUNK):
                out.append(self._read(self._at(a) + k, min(CHUNK, n * self.cluster - k)))
        return b"".join(out)[:size]

    def read(self, path: str) -> bytes | None:
        e = self.find(path)
        return None if e is None else self._contents(e.first, e.size)

    def names(self, path: str) -> list[str]:
        folder = self._folder(path)
        return [] if folder is None else [e.name for e in self.entries(folder) if not e.dir]

    def check(self) -> set[int]:
        """Guarda tutto l'albero: ogni file e cartella intero, nessun pezzo in due posti. Dà i pezzi in uso."""
        used: set[int] = set()

        def take(first: int, size: int | None) -> None:
            chain = self.chain(first)
            if used.intersection(chain):
                raise Rovinata("due file usano lo stesso posto")
            if size is not None and len(chain) < -(-size // self.cluster):
                raise Rovinata("un file è più corto di quanto dice la sua voce")
            used.update(chain)

        take(self.root, None)
        todo = [self.root]
        while todo:
            for e in self.entries(todo.pop()):
                if e.name in (".", ".."):
                    continue
                if e.dir:
                    take(e.first, None)
                    todo.append(e.first)
                elif e.first or e.size:
                    take(e.first, e.size)
        return used

    def free(self) -> int:
        """Byte liberi."""
        return self.fat[2:self.top].count(FREE) * self.cluster

    def need(self, size: int) -> int:
        """Quanto posto prende davvero un file lungo size (più una cartella che si allunga)."""
        return (-(-size // self.cluster) + 1) * self.cluster

    # -- scritture ----------------------------------------------------------------------------------------------------
    def prepare(self) -> None:
        """Prima di scrivere: tutto sano secondo la prima tabella, quella che usano caricatore, Linux e firmware. Se la
        seconda è diversa (un'interruzione prima di questa) torna uguale. Il conto dei posti liberi si dice «sconosciuto»."""
        self.check()
        for k in range(1, len(self.tables)):
            other = self._table(k)
            if other != self.fat:
                self._sectors([k], [i for i in range(self.length) if other[i * 128:i * 128 + 128] != self.fat[i * 128:i * 128 + 128]])
        at = self.info * SECTOR
        if 0 < at < self.tables[0]:
            raw = bytearray(self._read(at, SECTOR))
            if raw[:4] == b"RRaA" and raw[484:488] == b"rrAa" and raw[488:496] != b"\xff" * 8:
                raw[488:496] = b"\xff" * 8
                self._write(at, bytes(raw))
        self.sync()

    def _sectors(self, tables: list[int], sectors: list[int]) -> None:
        for k in tables:
            for a, n in _runs(sorted(sectors)):
                self._write(self.tables[k] + a * SECTOR, self.fat[a * 128:(a + n) * 128].tobytes())

    def _set(self, values: dict[int, int]) -> None:
        """Cambia la tabella: prima la copia, per ultima quella che comanda."""
        for n, v in values.items():
            self.fat[n] = self.fat[n] & 0xF0000000 | v
        sectors = sorted({n // 128 for n in values})
        for k in reversed(range(len(self.tables))):
            self._sectors([k], sectors)
            self.sync()

    def _take(self, count: int) -> list[int]:
        out, n = [], 2
        while len(out) < count:
            try:
                n = self.fat.index(FREE, n, self.top)
            except ValueError:
                raise SenzaSpazio("la partizione EFI è piena") from None
            out.append(n)
            n += 1
        return out

    def _change(self, at: int, pieces: list[tuple[int, bytes]]) -> None:
        """Un settore solo, riletto e riscritto."""
        start = at // SECTOR * SECTOR
        raw = bytearray(self._read(start, SECTOR))
        for i, data in pieces:
            i += at - start
            if i + len(data) > SECTOR:
                raise ValueError("oltre il settore")
            raw[i:i + len(data)] = data
        self._write(start, bytes(raw))
        self.sync()

    def _point(self, e: Voce, to: tuple[int, int]) -> None:
        first, size = to
        self._change(e.at, [(20, struct.pack("<H", first >> 16)), (26, struct.pack("<HI", first & 0xFFFF, size))])

    def _room(self, folder: int, count: int) -> list[int]:
        """count posti liberi di fila in una cartella; se non ci sono la cartella si allunga. Prima si liberano i pezzi di
        nome rimasti senza la loro voce (un'interruzione mentre si toglieva un file): il caricatore li attaccherebbe al nome
        che viene dopo."""
        loose: list[int] = []
        for at, e in self._slots(folder):
            if e[0] not in (0, 0xE5) and e[11] & 0x3F == LONG:
                loose.append(at)
                continue
            if e[0] in (0, 0xE5):
                for n in loose:
                    self._change(n, [(0, b"\xe5")])
            loose = []
            if not e[0]:
                break
        while True:
            row, ended = [], False
            for at, e in self._slots(folder):
                if ended and e[0]:                  # un resto dopo la fine: con una voce nuova prima tornerebbe visibile
                    self._change(at, [(0, b"\0" * 32)])
                ended = ended or not e[0]           # dopo una voce che comincia con zero non c'è più niente
                if len(row) < count:
                    row = row + [at] if ended or e[0] == 0xE5 else []
            if len(row) == count:
                return row
            new = self._take(1)[0]
            last = self.chain(folder)[-1]
            self._write(self._at(new), b"\0" * self.cluster)
            self.sync()
            self._set({new: 0x0FFFFFFF})
            self._set({last: new})

    def create(self, path: str, data: bytes) -> None:
        """Un file nuovo. Il nome compare per ultimo, quando il contenuto c'è già tutto."""
        parent, _, name = path.rpartition("/")
        folder = self._folder(parent)
        if folder is None or self.find(path):
            raise Rovinata(f"{path}: la cartella non c'è, o il file c'è già")
        slots = _entries(name, {e.short for e in self.entries(folder)})
        chain = self._take(-(-len(data) // self.cluster))
        padded = memoryview(data)
        done = 0
        for a, n in _runs(chain):
            for k in range(0, n * self.cluster, CHUNK):
                piece = bytes(padded[done:done + min(CHUNK, n * self.cluster - k)])
                done += len(piece)
                self._write(self._at(a) + k, piece + b"\0" * (-len(piece) % SECTOR))
        self.sync()
        if chain:
            self._set(dict(zip(chain, chain[1:] + [0x0FFFFFFF])))
        first = chain[0] if chain else 0
        slots[-1] = slots[-1][:20] + struct.pack("<H", first >> 16) + slots[-1][22:26] \
            + struct.pack("<HI", first & 0xFFFF, len(data))
        room = self._room(folder, len(slots))
        sectors: dict[int, list[tuple[int, bytes]]] = {}
        for at, slot in zip(room, slots):
            sectors.setdefault(at // SECTOR * SECTOR, []).append((at % SECTOR, slot))
        for at, pieces in sectors.items():          # se sono due settori, quello con la voce vera è l'ultimo
            self._change(at, pieces)
        if self.read(path) != data:
            raise OSError(f"{path} riletto diverso")

    def remove(self, path: str) -> bool:
        """Prima il nome, poi il posto. Falso se non c'era."""
        e = self.find(path)
        if not e:
            return False
        for at in [e.at, *e.long]:                  # la voce vera per prima: senza, i pezzi del nome non valgono
            self._change(at, [(0, b"\xe5")])
        if e.first:
            self._set(dict.fromkeys(self.chain(e.first), FREE))
        return True

    def rewrite(self, path: str, data: bytes) -> None:
        """Cambia sul posto un file piccolo che resta lungo uguale: una scrittura sola."""
        e = self.find(path)
        if not e or e.size != len(data) or not 0 < len(data) <= SECTOR:
            raise ValueError(f"{path}: non si cambia in un settore")
        self._change(self._at(e.first), [(0, data)])
        if self.read(path) != data:
            raise OSError(f"{path} riletto diverso")

    # -- scambi -------------------------------------------------------------------------------------------------------
    def swap(self, path: str, other: str) -> Scambio:
        """Che cosa farà finish() per dare a path il contenuto di other. Non scrive."""
        old, new = self.find(path), self.find(other)
        if not old or not new or not new.size or old.first == new.first:
            raise Rovinata(f"{path} e {other} non si possono scambiare")
        return Scambio(path, other, new.place, old.place)

    def left(self, s: Scambio) -> list[tuple[Voce, tuple[int, int]]]:
        """Quello che resta da fare di uno scambio; Rovinata se i file non sono più quelli."""
        path, other = self.find(s.path), self.find(s.other)
        if path and other:
            now = path.place, other.place
            if now == (s.comes, s.goes):
                return []
            if now == (s.comes, NOWHERE):
                return [(other, s.goes)]
            if now == (s.goes, NOWHERE):
                return [(path, s.comes), (other, s.goes)]
            if now == (s.goes, s.comes):
                return [(other, NOWHERE), (path, s.comes), (other, s.goes)]
        raise Rovinata(f"{s.path} non è più il file di prima")

    def finish(self, s: Scambio) -> None:
        """Fa lo scambio, o quello che ne resta dopo un'interruzione."""
        for e, to in self.left(s):
            self.sync()
            self._point(e, to)
        if self.left(s):
            raise OSError(f"{s.path} non è cambiato")


def _same(e: Voce, name: str) -> bool:
    return name.upper() in (e.name.upper(), _short(e.short).upper())


def _short(e: bytes) -> str:
    name, ext = (e[a:b].decode("latin-1").rstrip() for a, b in ((0, 8), (8, 11)))
    if len(e) == 32:                    # «xkc.bin» si scrive XKC.BIN più due segni: nome minuscolo, estensione minuscola
        name, ext = name.lower() if e[12] & 0x08 else name, ext.lower() if e[12] & 0x10 else ext
    return f"{name}.{ext}" if ext else name


def _runs(numbers) -> list[tuple[int, int]]:
    """I numeri raggruppati in serie di fila: (primo, quanti)."""
    out: list[list[int]] = []
    for n in numbers:
        if out and n == out[-1][0] + out[-1][1]:
            out[-1][1] += 1
        else:
            out.append([n, 1])
    return [(a, n) for a, n in out]


def _entries(name: str, taken: set[bytes]) -> list[bytes]:
    """Le voci di un file nuovo: i pezzi del nome lungo, dall'ultimo, e la voce vera con un nome corto non ancora usato."""
    stem, dot, ext = name.upper().rpartition(".")
    if not dot:
        stem, ext = ext, ""
    clean = ["".join(c for c in part if c.isascii() and c.isalnum()) for part in (stem, ext)]
    for n in range(1, 1000):
        tail = f"~{n}"
        short = ((clean[0][:8 - len(tail)] + tail).ljust(8) + clean[1][:3].ljust(3)).encode()
        if short not in taken:
            break
    else:
        raise Rovinata("troppi nomi uguali")
    total = 0
    for b in short:
        total = ((total & 1) << 7 | total >> 1) + b & 0xFF
    raw = name.encode("utf-16-le")
    if len(raw) % 26:
        raw = (raw + b"\0\0").ljust(-(-(len(raw) + 2) // 26) * 26, b"\xff")
    parts = [raw[i:i + 26] for i in range(0, len(raw), 26)]
    out = [bytes([i + 1 | (0x40 if i + 1 == len(parts) else 0)]) + p[:10] + bytes([LONG, 0, total]) + p[10:22] + b"\0\0" + p[22:]
           for i, p in reversed(list(enumerate(parts)))]
    t = time.localtime()
    day = max(t.tm_year - 1980, 0) << 9 | t.tm_mon << 5 | t.tm_mday
    clock = t.tm_hour << 11 | t.tm_min << 5 | t.tm_sec // 2
    return out + [short + struct.pack("<BBBHHHHHHHI", 0x20, 0, 0, clock, day, day, 0, clock, day, 0, 0)]
