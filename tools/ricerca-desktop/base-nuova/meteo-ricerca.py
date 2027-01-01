#!/usr/bin/env python3
"""F45e: chi sta davanti al Mac finto mentre ricerca.sh prova la ricerca delle città in Meteo.

    meteo-ricerca.py SERIALE QMP

Esegue, una volta per numero, quello che ricerca.sh scrive sulla seriale:
    HMLBN TASTI n tasto tasto ... .   i tasti (nomi di sendkey di QEMU) sulla tastiera USB finta
    HMLBN PREMI n regex .             legge le parole dello schermo e fa clic sulla più in basso uguale a regex (tavoletta USB)
    HMLBN LEGGI n nome .              scrive le righe di parole che legge sullo schermo
    HMLBN CLIC n x y .                clic in x/10000, y/10000 dello schermo (posizione calcolata dentro macOS)
    HMLBN SINISTRA n k .              clic sulla k-esima riga di parole della parte sinistra dello schermo (la barra laterale
                                      di Meteo con l'elenco delle località), dall'alto, sotto la barra dei menu
L'immagine dello schermo serve solo a leggere le parole (tesseract) e si cancella subito: qui escono solo parole.
"""
import csv
import io
import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

FOTO = "/work/ricerca.ppm"
ORDINE = re.compile(r"HMLBN (TASTI|PREMI|LEGGI|SINISTRA|CLIC) (\d+) ([\w|. -]+?) \.\r*(?:\n|$)")


def ordini(testo):
    """Gli ordini scritti finora, uno per numero, in ordine."""
    visti = {}
    for che, k, cosa in ORDINE.findall(testo):
        visti.setdefault(int(k), (che, int(k), cosa))
    return [visti[k] for k in sorted(visti)]


class Qmp:
    def __init__(self, dove):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.connect(dove)
        self.f = self.s.makefile("rw")
        self.f.readline()
        self.fai("qmp_capabilities")

    def fai(self, che, **args):
        self.f.write(json.dumps({"execute": che, "arguments": args}) + "\n")
        self.f.flush()
        while True:
            r = json.loads(self.f.readline())
            if "return" in r or "error" in r:
                return r

    def tasto(self, k):
        return self.fai("human-monitor-command", **{"command-line": f"sendkey {k}"})

    def clic(self, x, y):
        sposta = [{"type": "abs", "data": {"axis": a, "value": int(v * 32767)}} for a, v in (("x", x), ("y", y))]
        self.fai("input-send-event", events=sposta)
        time.sleep(0.6)
        for giu in (True, False):
            self.fai("input-send-event", events=[{"type": "btn", "data": {"button": "left", "down": giu}}])
            time.sleep(0.15)


def schermo(q):
    """Larghezza, altezza e parole dello schermo intero: (testo, riga, x, y)."""
    from PIL import Image
    r = q.fai("screendump", filename=FOTO)
    if "error" in r:
        raise RuntimeError(f"screendump: {r['error'].get('desc', r['error'])}")
    time.sleep(1)
    try:
        with Image.open(FOTO) as im:
            w, h = im.size
            im.convert("L").resize((w * 2, h * 2)).save(FOTO + ".pgm")
        r = subprocess.run(["tesseract", FOTO + ".pgm", "-", "-l", "eng+ita", "--psm", "11", "tsv"], capture_output=True, timeout=120,
                           env=dict(os.environ, OMP_THREAD_LIMIT="1"))
        p = []
        for c in csv.DictReader(io.StringIO(r.stdout.decode("utf-8", "replace")), delimiter="\t", quoting=csv.QUOTE_NONE):
            t = (c.get("text") or "").strip()
            if t and float(c.get("conf") or -1) > 40:
                p.append((t, (c["block_num"], c["par_num"], c["line_num"]), (int(c["left"]) + int(c["width"]) / 2) / 2, (int(c["top"]) + int(c["height"]) / 2) / 2))
        return w, h, p
    finally:
        Path(FOTO).unlink(missing_ok=True)
        Path(FOTO + ".pgm").unlink(missing_ok=True)


def righe(p):
    per = {}
    for t, riga, _x, y in p:
        per.setdefault(riga, [y, []])[1].append(t)
    return [" ".join(v) for _y, v in sorted(per.values(), key=lambda e: e[0])]


def main():
    seriale, q, fatti = Path(sys.argv[1]), None, set()
    while True:
        time.sleep(1)
        testo = seriale.read_text(encoding="utf-8", errors="replace") if seriale.exists() else ""
        for che, k, cosa in ordini(testo):
            if k in fatti:
                continue
            fatti.add(k)
            try:
                q = q or Qmp(sys.argv[2])
                if che == "TASTI":
                    for t in cosa.split():
                        q.tasto(t)
                        time.sleep(0.3)
                    print(f"{k}: tasti {cosa}", flush=True)
                    continue
                if che == "CLIC":
                    x, y = (int(v) for v in cosa.split()[:2])
                    q.clic(x / 10000, y / 10000)
                    print(f"{k}: clic a {x / 100:.1f}% {y / 100:.1f}%", flush=True)
                    continue
                w, h, p = schermo(q)
                print(f"{k}: {che.lower()} {cosa} ({w}x{h}, {len(p)} parole): " + " / ".join(righe(p))[:900], flush=True)
                if che == "PREMI":
                    e = re.compile(cosa, re.I)
                    buone = sorted((y, x, t) for t, _r, x, y in p if e.fullmatch(t.strip(".,:;…")))
                    if buone:
                        y, x, t = buone[-1]
                        q.clic(x / w, y / h)
                    print(f"{k}: " + (f"clic su «{t}» a {x:.0f},{y:.0f}" if buone else "NON trovato"), flush=True)
                if che == "SINISTRA":
                    per = {}
                    for t, riga, x, y in p:
                        if x < w * 0.45 and y > h * 0.06:
                            e = per.setdefault(riga, [y, x, []])
                            e[2].append(t)
                    lista = sorted(per.values())
                    n = int(cosa.split()[0])
                    if 0 < n <= len(lista):
                        y, x, t = lista[n - 1]
                        q.clic(x / w, y / h)
                        print(f"{k}: clic sulla riga {n} a sinistra «{' '.join(t)[:80]}» a {x:.0f},{y:.0f}", flush=True)
                    else:
                        print(f"{k}: riga {n} a sinistra NON trovata ({len(lista)} righe)", flush=True)
            except Exception as e:  # noqa: BLE001
                print(f"{k}: {type(e).__name__}: {e}", flush=True)
        if "HMLBN CHIUSO" in testo:
            return


if __name__ == "__main__":
    main()
