#!/usr/bin/env python3
"""Prova di C1: la partizione EFI di macOS 27 rovinata come può lasciarla un blocco, sul disco (loop) dato.

  efi-rovinata.py DISCO     (da root, con PYTHONPATH sui moduli della live)

Libera nelle due FAT il primo pezzo della cartella principale (FAT32): Linux non monta più la partizione, nemmeno in sola
lettura. Poi le funzioni vere della voce F9: cpu_disks() non la vede, cpu_damaged() la riconosce senza scrivere niente,
cpu_back() la ripara, solo quella, e rimette un processore.
"""
import hashlib
import struct
import sys

import hmlanathema as h
import hmlsys as hs


def impronta(dev: str) -> str:
    with open(dev, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def rovina(dev: str) -> None:
    with open(dev, "r+b") as f:
        b = f.read(512)
        assert b[82:87] == b"FAT32", "serve FAT32"
        byte, riservati = struct.unpack_from("<HxH", b, 11)
        fat, radice = struct.unpack_from("<I", b, 36)[0], struct.unpack_from("<I", b, 44)[0]
        for n in range(b[16]):
            f.seek((riservati + n * fat) * byte + radice * 4)
            f.write(b"\0\0\0\0")


disco = sys.argv[1]
dev = disco + "p1"
rovina(dev)
prima = impronta(dev)
rc, out = hs.run(["mount", "-t", "vfat", "-o", "ro", dev, "/mnt"], timeout=30)
print("Linux la monta:", rc == 0, out.strip()[:120])
assert rc != 0
assert dev not in [d["dev"] for d in h.cpu_disks()]
print("disco:", [(p.get("name"), p.get("type"), p.get("fstype"), p.get("parttype")) for p in h._lsblk() if disco.endswith(p["_disk"]["name"])],
      "disco della live:", hs.boot_disk())
print("fsck.fat -n -l:", hs.run(["fsck.fat", "-n", "-l", dev], timeout=120))
trovate = [d for d in h.cpu_damaged() if d["dev"].startswith(disco)]
print("rovinate:", [(d["dev"], d["sure"]) for d in trovate])
assert [(d["dev"], d["sure"]) for d in trovate] == [(dev, True)]
assert impronta(dev) == prima, "guardare non deve scrivere"
ok, msg = h.cpu_back(dev)
print(ok, msg)
assert ok
assert [(d["dev"], d["cpus"]) for d in h.cpu_disks() if d["dev"].startswith(disco)] == [(dev, "1")]
assert not [d for d in h.cpu_damaged() if d["dev"].startswith(disco)]
