#!/usr/bin/env python3
"""Prova di C1: la partizione EFI di macOS 27 rovinata come può lasciarla un blocco, sul disco (loop) dato.

  efi-rovinata.py DISCO     (da root, con PYTHONPATH sui moduli della live)

Due guasti, uno alla volta: il primo pezzo della cartella principale segnato come libero nelle due FAT (FAT32), e il settore
di avvio azzerato. In tutti e due Linux non monta più la partizione, nemmeno in sola lettura, e fsck.fat da solo si ferma.
Poi le funzioni vere della voce F9: cpu_disks() non la vede, cpu_damaged() la riconosce senza scrivere niente, cpu_back()
la ripara, solo quella, e rimette un processore. I file che c'erano devono esserci ancora, uguali.
"""
import hashlib
import struct
import sys
from pathlib import Path

import hmlanathema as h
import hmlsys as hs


def impronta(dev: str) -> str:
    with open(dev, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def contenuto(dev: str) -> dict:
    mnt = Path("/mnt/efi-prova")
    mnt.mkdir(parents=True, exist_ok=True)
    assert hs.run(["mount", "-t", "vfat", "-o", "ro", dev, str(mnt)], timeout=30)[0] == 0
    try:
        return {str(p.relative_to(mnt)): impronta(str(p)) for p in sorted(mnt.rglob("*"))
                if p.is_file() and not p.name.lower().startswith("xargs") and not p.name.upper().startswith("FSCK")}
    finally:
        hs.run(["umount", str(mnt)], timeout=30)


def rovina(dev: str, come: str) -> None:
    with open(dev, "r+b") as f:
        b = f.read(512)
        assert b[82:87] == b"FAT32", "serve FAT32"
        riservati, fat, radice = (struct.unpack_from("<H", b, 14)[0], *(struct.unpack_from("<I", b, x)[0] for x in (36, 44)))
        if come == "settore di avvio":
            f.seek(0)
            f.write(b"\0" * 512)
            return
        for n in range(b[16]):
            f.seek((riservati + n * fat) * 512 + radice * 4)
            f.write(b"\0\0\0\0")


disco = sys.argv[1]
dev = disco + "p1"
mio = lambda trovati: [d for d in trovati if d["dev"].startswith(disco)]    # noqa: E731
file_prima = contenuto(dev)
for come in ("cartella principale", "settore di avvio"):
    print("==", come)
    rovina(dev, come)
    prima = impronta(dev)
    rc, out = hs.run(["mount", "-t", "vfat", "-o", "ro", dev, "/mnt/efi-prova"], timeout=30)
    print("Linux la monta:", rc == 0, out.strip()[:120])
    assert rc != 0
    print("fsck.fat da solo:", hs.run(["fsck.fat", "-n", dev], timeout=120)[1].strip()[-120:])
    assert not mio(h.cpu_disks())
    trovate = mio(h.cpu_damaged())
    print("rovinate:", [(d["dev"], d["sure"]) for d in trovate], h._esp_look(dev))
    assert [(d["dev"], d["sure"]) for d in trovate] == [(dev, True)]
    assert impronta(dev) == prima, "guardare non deve scrivere"
    ok, msg = h.cpu_back(dev)
    print(ok, msg)
    assert ok
    assert [(d["dev"], d["cpus"]) for d in mio(h.cpu_disks())] == [(dev, "1")]
    assert not mio(h.cpu_damaged())
    assert contenuto(dev) == file_prima, "i file del caricatore devono essere quelli di prima"
print("partizione EFI rovinata: riconosciuta e riparata,", len(file_prima), "file uguali a prima")
