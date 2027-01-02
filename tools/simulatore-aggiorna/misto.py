#!/usr/bin/env python3
"""misto.py DISCO STICK.IMG [caricatore]: i file di avvio di una chiavetta nuova in un disco installato con una versione di prima,
a mano, senza aggiornamento: serve a sapere se il volume vecchio parte con loro. Con «caricatore» anche EFI/BOOT/BOOTX64.EFI.
Restano del disco: argomenti di avvio e volume da cui partire; la lista di fiducia è la sua più quella nuova."""
import sys
import tempfile
from pathlib import Path

RADICE = Path(__file__).resolve().parents[2] / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path[:0] = [str(RADICE), str(RADICE / "anathema")]
import hmlaggiorna as ag  # noqa: E402
import trustcache  # noqa: E402
from hmlfat import Fat  # noqa: E402

disco, stick = sys.argv[1:3]
nuovi = {n: d for n, d in ag.file_del_caricatore(Path(stick)).items()}
with Fat(disco, write=True, start=20480) as fat:
    print("sul disco: " + ", ".join(sorted(fat.names("anathema"))))
    print("nuovi:     " + ", ".join(f"{n} {len(d)}" for n, d in sorted(nuovi.items())))
    vecchia = fat.read(ag.XKC)
    at, posto, dati = ag.lista(nuovi[ag.XKC])
    u, voci = trustcache.decode(ag.lista(vecchia)[2])
    prima, aggiunte = len(voci), trustcache.decode(dati)[1]
    for c, (t, s) in aggiunte.items():
        voci[c] = (t, voci.get(c, (t, 0))[1] | s)
    unita = trustcache.encode(u, voci)
    print(f"lista: {prima} del disco, {len(aggiunte)} nuove, {len(voci)} insieme, {len(unita)} byte su {posto}")
    nuovi[ag.XKC] = nuovi[ag.XKC][:at - 4] + len(unita).to_bytes(4, "little") + unita.ljust(posto, b"\0") + nuovi[ag.XKC][at + posto:]
    a, b = ag.driver(vecchia), ag.driver(nuovi[ag.XKC])
    print("driver: " + ("; ".join(f"{k} {a.get(k, '-')} → {b.get(k, '-')}" for k in sorted({*a, *b}) if a.get(k) != b.get(k)) or "stesse versioni"))
    print("argomenti del disco: " + " ".join(w for w in (fat.read(ag.XARGS) or b"").decode().split() if not w.startswith(("boot-uuid", "anxwifi"))))
    print("argomenti nuovi:     " + " ".join(w for w in (nuovi.get(ag.XARGS) or b"").decode().split() if not w.startswith(("boot-uuid", "anxwifi"))))
    for n, d in sorted(nuovi.items()):
        if n.lower().startswith("anathema/") and "xargs" not in n.lower():
            uguale = fat.read(n) == d
            print(f"  {n}: {'uguale' if uguale else 'cambiato'}")
            if not uguale:
                fat.remove(n)
                fat.create(n, d)
    if sys.argv[3:] == ["caricatore"]:
        fat.remove(ag.LOADERS[0])
        fat.create(ag.LOADERS[0], next(d for n, d in nuovi.items() if n.lower() == ag.LOADERS[0].lower()))
        print("  caricatore: cambiato")
with Fat(disco, start=20480) as fat:
    fat.check()
