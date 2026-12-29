#!/usr/bin/env python3
"""Corrente tolta a ogni passo: QEMU (blklogwrites) ha registrato le scritture sul disco, qui si rifanno una alla volta sulla
partizione EFI di partenza e dopo ognuna si guarda la partizione, come se la corrente fosse mancata proprio lì.
    passi.py REGISTRO CARTELLA SETTORE_INIZIO [ATTESA]     vuole root e la CARTELLA di «taglio.sh base»
Una scrittura piccola (fino a 8 settori) si ferma anche dopo ogni settore, una grande anche a metà. ATTESA: che cosa deve dire
usbseen.txt alla fine («26 3,4»). Non copre un disco vero che scrive in un altro ordine o rovina il settore in corso.
Esce con 1 se in un passo la FAT non è in ordine (anche solo spazio perso), cambia un altro file o usbseen.txt mente."""
import collections
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

MAGIC, SCARTA, SEGNO = 0x6A736677736872, 4, 8
PERSO = re.compile(r"Reclaimed|Free cluster summary|Orphan|orphan|unused cluster", re.I)
NORMALE = re.compile(r"^(fsck\.fat|Leaving filesystem|Automatically|.*: \d+ files, |Checking|\s*$)|Auto-|1\) Correct|2\) Don't")


def leggi(nome, inizio, quanti):
    """(settore nella partizione, dati) di ogni scrittura nella partizione, in ordine"""
    with open(nome, "rb") as f:
        magic, _, _, lato = struct.unpack("<QQQI", f.read(28))
        if magic != MAGIC:
            raise SystemExit("il registro delle scritture non si legge")
        f.seek(lato)
        while len(testa := f.read(lato)) == lato:
            settore, n, segni, _ = struct.unpack_from("<QQQQ", testa)
            if not (settore or n or segni):
                break
            if segni & (SCARTA | SEGNO) or not n:
                continue
            dati = f.read(n * 512)
            if len(dati) == n * 512 and inizio <= settore and settore + n <= inizio + quanti:
                yield settore - inizio, dati


def usbseen(img, c):
    f = c / "seen-ora.txt"
    f.unlink(missing_ok=True)
    subprocess.run(["mcopy", "-n", "-i", str(img), "::/anathema/usbseen.txt", str(f)], capture_output=True)
    return f.read_bytes() if f.exists() else None


def main():
    registro, c, inizio = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3])
    attesa = sys.argv[4].encode() if len(sys.argv) > 4 else None
    img, taglio = c / "passo.raw", Path(__file__).with_name("taglio.sh")
    shutil.copyfile(c / "base.raw", img)
    prima = usbseen(img, c)
    scritture = list(leggi(registro, inizio, img.stat().st_size // 512))
    print(f"{len(scritture)} scritture nella partizione EFI, {sum(len(d) for _, d in scritture) // 512} settori")
    conti, ultimo, visti, passi = collections.Counter(), None, [], 0
    for i, (settore, dati) in enumerate(scritture):
        n = len(dati) // 512
        fermate = range(1, n + 1) if n <= 8 else (n // 2, n)
        fatto = 0
        for ferma in fermate:
            with open(img, "r+b") as f:
                f.seek((settore + fatto) * 512)
                f.write(dati[fatto * 512:ferma * 512])
            fatto = ferma
            passi += 1
            r = subprocess.run(["bash", str(taglio), "stato", str(img), str(c)], capture_output=True, text=True)
            testo = [x for x in (c / "fsck.txt").read_text(errors="replace").splitlines() if x.strip() and not NORMALE.search(x)]
            esito = []
            if "FAT rovinata" in r.stdout:
                esito.append("spazio perso" if testo and all(PERSO.search(x) for x in testo) else "FAT rovinata")
            if "altri file" in r.stdout:
                esito.append("altri file")
            if r.returncode and not esito:
                esito.append("controllo non riuscito: " + (r.stdout + r.stderr)[-200:])
            ora = usbseen(img, c)
            if ora is None:
                come = "manca"
            elif not ora:
                come = "vuoto"
            elif ora == prima:
                come = "quello di prima"
            elif not ora.endswith(b"\n"):
                come = "a metà (non vale)"
            elif attesa and ora.count(b"\n") == 1 and ora.strip().endswith(b" " + attesa):
                come = "nuovo"
            else:
                come = "SBAGLIATO"
                esito.append("usbseen.txt mente")
            visti.append(come)
            conti[" + ".join(esito) or "sana"] += 1
            stato = (come, tuple(esito), tuple(re.sub(r"\d+", "N", x) for x in testo[:3]))
            if stato != ultimo:
                print(f"passo {passi} (scrittura {i + 1}, settore {settore}, {ferma}/{n}): usbseen.txt {come}; "
                      f"{' + '.join(esito) or 'tutto sano'}{': ' + ' | '.join(testo[:3])[:200] if esito and testo else ''}")
                if "altri file" in esito:
                    print("   " + r.stdout.strip()[-400:].replace("\n", "\n   "))
            ultimo = stato
    print(f"{passi} passi: " + ", ".join(f"{k} {v}" for k, v in conti.items()))
    print("usbseen.txt nei passi: " + ", ".join(f"{k} {v}" for k, v in collections.Counter(visti).items()))
    male = set(conti) - {"sana"}
    if not visti or visti[-1] != "nuovo":
        print("::error::alla fine usbseen.txt non è quello nuovo: la scrittura non è nel registro")
        male.add("fine")
    dice = lambda s, ok: print(f"ESITO {s} {'SI' if ok else 'NO'}")
    dice("corrente tolta a ogni passo: gli altri file della EFI non cambiano", not any("altri file" in k for k in male))
    dice("corrente tolta a ogni passo: nessun danno alla FAT", not any("FAT rovinata" in k or "non riuscito" in k for k in male))
    dice("corrente tolta a ogni passo: nessuno spazio perso", not any("spazio perso" in k for k in male))
    dice("corrente tolta a ogni passo: usbseen.txt non dice mai una porta sbagliata", not any("mente" in k for k in male))
    return 1 if male else 0


if __name__ == "__main__":
    sys.exit(main())
