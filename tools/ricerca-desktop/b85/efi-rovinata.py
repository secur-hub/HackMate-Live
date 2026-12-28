#!/usr/bin/env python3
"""Prova di C1: la partizione EFI di macOS 27 rovinata come può lasciarla un blocco, sul disco (loop) dato.

  efi-rovinata.py DISCO [grande]     (da root, con PYTHONPATH sui moduli della live)

La chiavetta completa è un disco finto con la partizione HML-MACOS27. Guasti, uno alla volta: il primo pezzo della cartella
principale segnato come libero nella prima FAT, poi in tutte e due, e il settore di avvio azzerato: Linux non monta più la
partizione, nemmeno in sola lettura, e fsck.fat da solo si ferma. Poi le funzioni vere della voce F9: cpu_damaged() la
riconosce senza scrivere, cpu_back() senza chiavetta si rifiuta, con la chiavetta salva la copia, ripara solo quella partizione
e rimette un processore. La copia si rimette con il comando hml-rimetti-efi (com'era, byte per byte) e si ripara di nuovo.
I file che c'erano devono esserci ancora, uguali. Con «grande» la cartella principale si riempie su più pezzi (solo dischi di
prova): con tutte e due le FAT rovinate non è più certo com'era, e cpu_back() non deve scrivere niente.
"""
import hashlib
import os
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import hmlanathema as h
import hmlefi
import hmlsys as hs

LIVE = Path(h.__file__).resolve().parent


def impronta(dev: str) -> str:
    with open(dev, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def monta(dev: str, come: str = "ro") -> tuple[int, str]:
    Path("/mnt/efi-prova").mkdir(parents=True, exist_ok=True)
    return hs.run(["mount", "-t", "vfat", "-o", come, dev, "/mnt/efi-prova"], timeout=30)


def contenuto(dev: str) -> dict:
    mnt = Path("/mnt/efi-prova")
    assert monta(dev)[0] == 0
    try:
        return {str(p.relative_to(mnt)): impronta(str(p)) for p in sorted(mnt.rglob("*"))
                if p.is_file() and not p.name.lower().startswith("xargs") and not p.name.upper().startswith("FSCK")}
    finally:
        hs.run(["umount", str(mnt)], timeout=30)


def cartella(dev: str) -> tuple[list[int], list[int]]:
    """(dove comincia ogni FAT, i pezzi della cartella principale secondo la prima)."""
    with open(dev, "rb") as f:
        b = f.read(512)
        assert b[82:87] == b"FAT32", "serve FAT32"
        vol = hmlefi._Fat(f, b)
        pezzi, intera = vol.chain(vol.fat(0), vol.root)
        assert intera
        return [(vol.reserved + k * vol.length) * 512 for k in range(vol.fats)], pezzi


def rovina(dev: str, come: str) -> None:
    fat, pezzi = cartella(dev)
    with open(dev, "r+b") as f:
        for inizio in {"settore di avvio": [], "prima FAT": fat[:1], "tutte e due le FAT": fat}[come]:
            f.seek(inizio + pezzi[0] * 4)
            f.write(b"\0\0\0\0")
        if come == "settore di avvio":
            f.write(b"\0" * 512)


def chiavetta() -> str:
    img = tempfile.mktemp(prefix="chiavetta-", suffix=".raw")
    for cmd in (["truncate", "-s", "2G", img], ["sgdisk", "-n", "1:0:0", "-t", "1:8300", img]):
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
    loop = subprocess.run(["losetup", "-P", "--find", "--show", img], check=True, capture_output=True, text=True).stdout.strip()
    subprocess.run(["udevadm", "settle"], check=False)
    subprocess.run(["mkfs.ext4", "-q", "-L", h.STICK_LABEL, loop + "p1"], check=True)
    subprocess.run(["udevadm", "settle"], check=False)
    os.unlink(img)
    return loop


disco, grande = sys.argv[1], "grande" in sys.argv[2:]
dev = disco + "p1"
mio = lambda trovati: [d for d in trovati if d["dev"].startswith(disco)]    # noqa: E731
if grande:
    assert monta(dev, "rw")[0] == 0
    for i in range(60):
        Path(f"/mnt/efi-prova/prova-{i:02}-con-un-nome-lungo.txt").write_text(str(i))
    hs.run(["umount", "/mnt/efi-prova"], timeout=30)
file_prima, pezzi = contenuto(dev), cartella(dev)[1]
print("cartella principale:", len(pezzi), "pezzi;", len(file_prima), "file")
assert not grande or len(pezzi) > 1
assert not h.stick_copy_part(), "qui non deve esserci già una chiavetta completa"
loop, copie = "", 0
try:
    for come in ("prima FAT", "tutte e due le FAT", "settore di avvio"):
        print("==", come)
        with open(dev, "rb") as f:
            intatta = f.read()
        rovina(dev, come)
        prima, certa = impronta(dev), come != "tutte e due le FAT" or len(pezzi) == 1
        rc, out = monta(dev)
        print("Linux la monta:", rc == 0, out.strip()[:120])
        assert rc != 0
        print("fsck.fat da solo:", hs.run(["fsck.fat", "-n", dev], timeout=120)[1].strip()[-120:])
        assert not mio(h.cpu_disks())
        look = hmlefi.look(dev)
        print("letta:", {**look, "writes": [(pos, len(b)) for pos, b in look["writes"]]})
        assert [(d["dev"], d["sure"]) for d in mio(h.cpu_damaged())] == [(dev, certa)]
        assert impronta(dev) == prima, "guardare non deve scrivere"
        if not loop:
            ok, msg = h.cpu_back(dev)
            print("senza chiavetta:", ok, msg)
            assert not ok and "non ci riesco" in msg and impronta(dev) == prima
            loop = chiavetta()
        t = time.time()
        ok, msg = h.cpu_back(dev)
        print(f"{time.time() - t:.1f} s:", ok, msg)
        if not certa:
            assert not ok and "Non ho scritto niente" in msg and impronta(dev) == prima
            with open(dev, "r+b") as f:
                f.write(intatta)
            print("non è certo com'era: non ha scritto niente, giusto così")
            continue
        assert ok
        with h.stick_copies() as cartella_copie:
            trovate = hmlefi.copies(cartella_copie)
            pesi = [(cartella_copie / f"{n}.gz").stat().st_size >> 20 for n in trovate]
        copie += 1
        nome = list(trovate)[-1]
        print("copie sulla chiavetta (MB):", dict(zip(trovate, pesi)))
        assert len(trovate) == copie and trovate[nome]["whole"] and trovate[nome]["sha256"] == prima and nome in msg
        # indietro con il comando della shell, e di nuovo la riparazione
        riparata = contenuto(dev)
        out = subprocess.run([sys.executable, str(LIVE / "hmlefi.py"), nome],
                             input="SI\n", capture_output=True, text=True)
        print("hml-rimetti-efi:", out.returncode, out.stdout.strip(), out.stderr.strip()[-300:])
        assert out.returncode == 0 and impronta(dev) == prima, "la copia deve tornare byte per byte"
        ok, msg = h.cpu_back(dev)
        copie += 1
        assert ok, msg
        assert [(d["dev"], d["cpus"]) for d in mio(h.cpu_disks())] == [(dev, "1")]
        assert not mio(h.cpu_damaged())
        assert contenuto(dev) == file_prima == riparata, "i file del caricatore devono essere quelli di prima"
finally:
    if loop:
        subprocess.run(["losetup", "-d", loop], check=False)
print("partizione EFI rovinata: riconosciuta, copiata, riparata e rimessa com'era;", len(file_prima), "file uguali a prima")
