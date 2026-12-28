"""La partizione EFI (FAT32) di un disco con macOS 27, rovinata da un blocco: guardarla e correggere quello che è certo.

La usa hmlanathema per la voce F9 «macOS 27 non parte?». Le regole:

* guardare non scrive niente (``look``);
* si scrive solo dove il caricatore di Anathema è riconosciuto e solo quello che è certo; nel dubbio ci si ferma.
"""

from __future__ import annotations

import os
import struct

import hmlsys as hs

SECTOR = 512
END = 0x0FFFFFF8        # da qui in su: fine della catena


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
