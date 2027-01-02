#!/usr/bin/env python3
"""Rilegge seriali e schermate di gtx1660-metal-simulatore: solo le nostre righe, conteggi e parole di un elenco nostro.   esamina_metal.py CARTELLA"""
import collections
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageOps

C = Path(sys.argv[1])
NOTE = {"hml-prova", "chiavetta", "disco", "disk", "leggibile", "inizializza", "ignora", "espelli", "espulso", "password", "finder", "archivio", "finestra", "terminale"}
PAROLE = r"IOUSBMassStorage\w*|IOMedia|IOSCSI\w*|msdos|fskit\w*|lifs|ejected|eject|unsupported|I/O error|diskarbitrationd|HML-PROVA|QEMU|disk\d+s\d+|disk\d+"
for f in sorted(C.rglob("*.txt")):
    if f.parent.name == "registri":
        continue
    t = f.read_text(errors="replace")
    print(f"== {f.stem}: {len(t.splitlines())} righe, {dict(collections.Counter(re.findall(PAROLE, t)).most_common(30))}")
    for r in [x for x in t.splitlines() if x.startswith("HMLMETAL")][:60]:
        print("  ", re.sub(r"[^\w .,:=/()\[\]%+'-]", "", r)[:170])
for f in sorted(C.rglob("*.ppm")):
    im = Image.open(f).convert("RGB")
    g, w = ImageOps.autocontrast(im.convert("L").resize((im.width * 3, im.height * 3))), set()
    for v in (g, ImageOps.invert(g)):
        v.save(C / "v.png")
        w |= set(re.findall(r"[a-zà-ù-]{3,}", subprocess.run(["tesseract", str(C / "v.png"), "-", "-l", "ita+eng", "--psm", "11"], capture_output=True).stdout.decode(errors="replace").lower()))
    print(f"-- {f.stem}: colori {len(im.getcolors(1 << 24))}, parole note: {' '.join(sorted(w & NOTE)) or '-'}")
# che cosa dice macOS della chiavetta: frasi uguali contate una volta, senza numeri, codici e indirizzi
for nome in ("metal", "normale-con-metal"):
    t = next(C.rglob(f"{nome}.txt")).read_text(errors="replace").splitlines()
    n, prima = collections.Counter(), {}
    for i, r in enumerate(t):
        if re.search(r"disk2|msdos|HML-PROVA|lifs|diskarbitrationd|eject", r):
            k = re.sub(r"0x[0-9a-fA-F]+|[0-9A-Fa-f]{8}-[0-9A-Fa-f-]{20,}|(?<![a-z0-9])\d{2,}", "N", re.sub(r"[^\w .,:=/()\[\]%+'<>-]", "", r))[:210]
            n[k] += 1
            prima.setdefault(k, i)
    print(f"== {nome}, {len(n)} frasi diverse")
    for k in sorted(prima, key=prima.get)[:110]:
        print(f"  {prima[k]:6} x{n[k]:<5}{k}")
