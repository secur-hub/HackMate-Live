#!/usr/bin/env python3
"""Chi è davanti al Mac finto nella prova del Cestino: esegue quello che cestino.sh scrive sulla seriale, una volta per numero.
    cestino.py SERIALE QMP
HMLBN TASTI n combinazione... .   HMLBN PREMI n parola|parola .   HMLBN LEGGI n nome .
L'immagine dello schermo serve solo a leggere le parole: si cancella subito, e si scrivono solo le righe che parlano del Cestino."""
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

FOTO = "/work/cestino.ppm"
ORDINE = re.compile(r"HMLBN (TASTI|PREMI|LEGGI) (\d+) ([\w|. -]+?) \.\r*(?:\n|$)")
PARLA = re.compile(r"trash|bin\b|cestin|delet|eliminat|permanent|undo|can.t|cannot|imposs|operation|empty|svuot|cancel|annulla|error|password|HML|sicur|vuoi|sure|want|ripristin|elementi|items", re.I)


def ordini(testo: str) -> list[tuple[str, int, str]]:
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
        self.fai("human-monitor-command", **{"command-line": f"sendkey {k}"})

    def clic(self, x, y):
        sposta = [{"type": "abs", "data": {"axis": a, "value": int(v * 32767)}} for a, v in (("x", x), ("y", y))]
        self.fai("input-send-event", events=sposta)
        time.sleep(0.5)
        for giu in (True, False):
            self.fai("input-send-event", events=[{"type": "btn", "data": {"button": "left", "down": giu}}])
            time.sleep(0.15)


def parole(tsv: str) -> list[tuple[str, tuple, float, float]]:
    return [(r["text"].strip(), (r["block_num"], r["par_num"], r["line_num"]), int(r["left"]) + int(r["width"]) / 2, int(r["top"]) + int(r["height"]) / 2)
            for r in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE) if (r["text"] or "").strip() and float(r["conf"]) > 40]


def schermo(q, tutto=False):
    from PIL import Image
    q.fai("screendump", filename=FOTO)
    time.sleep(1)
    try:
        with Image.open(FOTO) as im:
            w, h = im.size
            x, y, z = (0, 0, 2) if tutto else (int(w * .33), int(h * .1), 3)      # gli avvisi stanno in mezzo: il resto rallenta
            pezzo = im if tutto else im.crop((x, y, int(w * .67), int(h * .8)))
            pezzo.convert("L").resize((pezzo.width * z, pezzo.height * z)).save(FOTO + ".pgm")
        r = subprocess.run(["tesseract", FOTO + ".pgm", "-", "-l", "eng+ita", "--psm", "11", "tsv"], capture_output=True, timeout=60,
                           env=dict(os.environ, OMP_THREAD_LIMIT="1"))
        return w, h, [(t, riga, a / z + x, b / z + y) for t, riga, a, b in parole(r.stdout.decode("utf-8", "replace"))]
    finally:
        Path(FOTO).unlink(missing_ok=True)
        Path(FOTO + ".pgm").unlink(missing_ok=True)


def righe(p) -> list[str]:
    per = {}
    for t, riga, _x, _y in p:
        per.setdefault(riga, []).append(t)
    return [r for r in (" ".join(v) for v in per.values()) if PARLA.search(r)]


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
                        time.sleep(0.35)
                    print(f"{k}: tasti {cosa}", flush=True)
                    continue
                w, h, p = schermo(q, cosa.endswith("-cestino"))
                print(f"{k}: {che.lower()} {cosa}: " + " / ".join(righe(p))[:600], flush=True)
                if che == "PREMI":
                    buone = sorted((y, x) for t, _r, x, y in p if re.fullmatch(cosa, t))      # il pulsante sta sotto la spiegazione
                    if buone:
                        q.clic(buone[-1][1] / w, buone[-1][0] / h)
                    print(f"{k}: " + ("premuto" if buone else "pulsante NON trovato"), flush=True)
            except Exception as e:
                print(f"{k}: {type(e).__name__}: {e}", flush=True)
        if "HMLBN CHIUSO" in testo:
            return


if __name__ == "__main__":
    main()
