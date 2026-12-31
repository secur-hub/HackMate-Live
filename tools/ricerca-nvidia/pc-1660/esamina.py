#!/usr/bin/env python3
"""Rilegge le schermate e le seriali di una prova del simulatore. Stampa solo numeri, nomi di processi e parole di un elenco nostro.

  esamina.py CARTELLA
"""
import collections
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageOps

C = Path(sys.argv[1])
NOTE = {"finder", "archivio", "modifica", "vista", "vai", "finestra", "aiuto", "password", "inserisci", "annulla", "accedi", "spegni", "riavvia", "stop",
        "italia", "lingua", "paese", "continua", "wifi", "utente", "ospite", "aggiornamento", "installazione", "minuti", "rimanenti", "tastiera", "mouse",
        "collega", "connetti", "bluetooth", "problema", "errore", "riavviato", "accessibilità", "anathema", "kernel", "panic", "gennaio", "dicembre", "giovedì", "mercoledì"}
foto = {}
for f in sorted(C.rglob("*.ppm")):
    im = Image.open(f).convert("RGB")
    foto[f.stem] = im
    cc = sorted(im.getcolors(1 << 24), reverse=True)
    g = im.convert("L")
    fondo = cc[0][1]
    box = ImageChops.difference(im, Image.new("RGB", im.size, fondo)).convert("L").point(lambda v: 255 if v > 24 else 0).getbbox()
    print(f"== {f.stem}: {im.size[0]}x{im.size[1]}, colori {len(cc)}, fondo {fondo} {100 * cc[0][0] // (im.width * im.height)}%, diverso dal fondo in {box}")
    q = g.resize((16, 9), Image.Resampling.BOX)
    print("   luce 16x9:", " ".join("".join(f"{q.getpixel((x, y)) // 26:x}" for x in range(16)) for y in range(9)))
    for nome, v in (("x2", g.resize((im.width * 2, im.height * 2))), ("x3 contrasto", ImageOps.autocontrast(g.resize((im.width * 3, im.height * 3)))),
                    ("x3 rovescio", ImageOps.invert(ImageOps.autocontrast(g.resize((im.width * 3, im.height * 3)))))):
        v.save(C / "v.png")
        for psm in ("11", "6"):
            t = subprocess.run(["tesseract", str(C / "v.png"), "-", "-l", "ita+eng", "--psm", psm], capture_output=True).stdout.decode(errors="replace").lower()
            w = re.findall(r"[a-zà-ù]{3,}", t)
            print(f"   {nome} psm {psm}: {len(w)} parole, note: {' '.join(sorted(set(w) & NOTE)) or '-'}")
nomi = list(foto)
for i, a in enumerate(nomi):
    for b in nomi[i + 1:]:
        if foto[a].size == foto[b].size:
            d = ImageChops.difference(foto[a], foto[b]).convert("L").point(lambda v: 255 if v > 24 else 0)
            print(f"-- {a} / {b}: diversi {100 * d.histogram()[255] / (d.width * d.height):.2f}% in {d.getbbox()}")
for f in sorted(C.rglob("*.txt")):
    t = f.read_text(errors="replace")
    r = t.splitlines()
    n = collections.Counter(re.findall(r"WindowServer|loginwindow|launchd|opendirectoryd|securityd|diskarbitrationd|kernelmanagerd|Setup Assistant|watchdog|SIGSEGV|SIGKILL|SIGABRT|jetsam|I/O error|timeout|panic", t))
    print(f"== {f.stem}: {len(r)} righe, {dict(n)}")
    for x in sorted({y[:120] for y in re.findall(r"(?:process|service|task) ?[\w.\[\] -]{1,40}(?:exited|crashed|killed)[\w :().-]{0,50}", t)})[:12]:
        print("   ", x)
    for x in [y for y in r if re.search(r"anathema|xwatchdog|nvclean", y, re.I)][-8:]:
        print("   >", re.sub(r"[^\w .,:=/()\[\]%+-]", "", x)[:150])
