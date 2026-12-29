"""Guarda lo schermo di macOS 27 da fuori: fuori.py SERIALE MONITOR CARTELLA. Solo numeri: ogni foto si cancella subito.

Fra «VEDI n colore nome» e «BASTA n» conta quanta parte dello schermo ha i colori delle prove (la finestra è circa il 31%).
Esce, spegnendo il simulatore, quando legge CHIUSO. Codice d'uscita sempre 0: il giudizio è nelle righe SCHERMO.
"""
import os
import re
import socket
import sys
import time
seriale, monitor, cartella = sys.argv[1:]
COLORI = {"ff00ff": (1, 0, 1), "0000ff": (0, 0, 1), "ffff00": (1, 1, 0), "00ff00": (0, 1, 0)}


def di(riga):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(5)
        s.connect(monitor)
        time.sleep(.2)
        s.sendall(riga.encode() + b"\n")
        time.sleep(1)


def quanto():
    f = os.path.join(cartella, "f.ppm")
    try:
        di("screendump " + f)
        d = open(f, "rb").read()
        os.remove(f)
        _, mis, _, px = d.split(b"\n", 3)
    except (OSError, ValueError):
        return None
    w, h = map(int, mis.split())
    if len(px) < w * h * 3:
        return None
    c = [tuple(1 if b > 190 else 0 if b < 90 else 2 for b in px[i:i + 3]) for i in range(0, w * h * 3 - 2, 33)]
    return {n: 100 * c.count(v) / len(c) for n, v in COLORI.items()}


fatti = {}
while True:
    time.sleep(2)
    try:
        t = open(seriale, "rb").read().decode("utf-8", "replace")
    except OSError:
        continue
    for n, colore, nome in re.findall(r"HMLPW VEDI (\d+) (\w+) ([^\r\n]*)", t):
        if n in fatti and fatti[n][3]:
            continue
        massimo = fatti.setdefault(n, [colore, nome, {}, False])
        if re.search(rf"BASTA {n}\b|VEDI {int(n) + 1}\b|HMLPW CHIUSO", t):
            m = massimo[2]
            giusto = bool(m) and (all(v < 3 for v in m.values()) if colore == "niente" else m[colore] >= 15)
            print("SCHERMO", "ok" if giusto else "NO", nome, colore, " ".join(f"{k}={v:.1f}%" for k, v in m.items()), flush=True)
            massimo[3] = True
        else:
            for k, v in (quanto() or {}).items():
                massimo[2][k] = max(v, massimo[2].get(k, 0))
    if "HMLPW CHIUSO" in t:
        time.sleep(10)
        di("quit")
        break
