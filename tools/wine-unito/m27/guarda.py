"""Segue la porta seriale del simulatore; a ogni fase della prova fotografa lo schermo di QEMU e conta i colori.

guarda.py SERIALE MONITOR CARTELLA    stampa solo numeri, la fotografia si sovrascrive e alla fine si cancella

Copia di tools/wine-finestre/m27/guarda.py (ramo prova/wine-finestre). In più, quando una fase è sbagliata guarda di nuovo due volte e lo scrive
sotto: serve a capire, il conto non cambia e la fase resta sbagliata.
"""
import os
import re
import socket
import sys
import time

seriale, monitor, cartella = sys.argv[1:4]
foto = os.path.join(cartella, "f.ppm")
FASE = re.compile(rb"HML-(\w+) HMLF (\d+) (\S+) (\S+) (\d+) (\d+) (\d+) (\d+) (\d+)\s*\n")


def comanda(testo):
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(5)
    s.connect(monitor)
    time.sleep(0.2)
    s.sendall(testo.encode() + b"\n")
    time.sleep(0.8)
    s.close()


def conta(w, h):
    x0, y0 = (60, 60) if w == 800 else (90, 80)
    dati = open(foto, "rb").read()
    _, misura, _, px = dati.split(b"\n", 3)
    lw, lh = map(int, misura.split())
    k = dict.fromkeys(("magenta", "blu", "giallo", "verde", "altro"), 0)
    for y in range(y0, min(lh, y0 + h)):
        riga = px[(y * lw + x0) * 3:(y * lw + min(lw, x0 + w)) * 3]
        for i in range(0, len(riga) - 2, 3):
            r, g, b = riga[i] > 170, riga[i + 1] > 120, riga[i + 2] > 170
            k["magenta" if r and b and not g else "blu" if b and not r and not g else "giallo" if r and g and not b
              else "verde" if g and not r and not b else "altro"] += 1
    return k, f"{lw}x{lh}"


fatte, visto = 0, {}
while True:
    time.sleep(0.4)
    try:
        testo = open(seriale, "rb").read()
    except OSError:
        continue
    fasi = FASE.findall(testo)
    if len(fasi) > fatte:
        fatte = len(fasi)      # se siamo in ritardo vale solo l'ultima
        motore, _, modo, nome, w, h, *attesi = (f.decode() for f in fasi[-1])
        time.sleep(2.5)
        try:
            comanda("screendump " + foto)
            k, schermo = conta(int(w), int(h))
        except (OSError, ValueError) as e:
            print(f"?? {motore} {modo} {nome}: {e}", flush=True)
            continue
        ok = all(abs(k[c] - int(a)) <= int(a) // 100 + 50 for c, a in zip(("magenta", "blu", "giallo"), attesi)) and k["verde"] + k["magenta"] + k["blu"] > 1000
        n = visto.setdefault(motore, [0, 0])
        n[not ok] += 1
        print(f"{'SI' if ok else 'NO'} {motore:8} {modo:12} {nome:12} magenta {k['magenta']}/{attesi[0]} blu {k['blu']}/{attesi[1]} "
              f"giallo {k['giallo']}/{attesi[2]} verde {k['verde']} altro {k['altro']} schermo {schermo}", flush=True)
        for volta in range(0 if ok else 2):
            time.sleep(1)
            try:
                comanda("screendump " + foto)
                print("  dopo altri", 2 * (volta + 1), "secondi:", conta(int(w), int(h))[0], "stessa fase" if len(FASE.findall(open(seriale, "rb").read())) == fatte else "fase dopo", flush=True)
            except (OSError, ValueError) as e:
                print("  dopo:", e, flush=True)
    if b"HMLX SPENGERE" in testo:
        break
for m, (si, no) in visto.items():
    print(f"CONTA {m}: giuste {si} sbagliate {no}", flush=True)
if os.path.exists(foto):
    os.remove(foto)
time.sleep(10)
comanda("quit")
