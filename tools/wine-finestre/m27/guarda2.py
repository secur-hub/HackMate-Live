"""Un solo disegno subito dopo il cambio di misura: guarda la finestra da fuori dopo 1 e dopo 5 secondi.

guarda2.py SERIALE MONITOR CARTELLA    stampa solo numeri, la fotografia si sovrascrive e alla fine si cancella
"""
import collections
import os
import re
import socket
import sys
import time

seriale, monitor, cartella = sys.argv[1:4]
foto = os.path.join(cartella, "f.ppm")
CASO = re.compile(rb"HMLU (\d+) (\w+) (\d+) (\d+) (\w+)\s*\n")
COLORI = {"magenta": (1, 0, 1), "blu": (0, 0, 1), "giallo": (1, 1, 0), "verde": (0, 1, 0)}


def scatta():
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(5)
    s.connect(monitor)
    time.sleep(0.1)
    s.sendall(b"screendump " + foto.encode() + b"\n")
    time.sleep(0.35)
    s.close()


def guarda(w, h, colore):
    scatta()
    dati = open(foto, "rb").read()
    _, misura, _, px = dati.split(b"\n", 3)
    lw = int(misura.split()[0])
    visti, media, bordo = collections.Counter(), [0, 0, 0, 0], [9999, 9999, -1, -1]
    for y in range(62, 58 + h, 5):
        riga = px[(y * lw + 62) * 3:(y * lw + 58 + w) * 3]
        for i in range(0, len(riga) - 2, 15):
            k = riga[i] >> 6, riga[i + 1] >> 6, riga[i + 2] >> 6
            visti[k] += 1
            if tuple(int(c > 1) for c in k) != COLORI[colore]:     # dove manca il colore giusto e che cosa c'è al suo posto
                x = 2 + i // 3
                bordo = [min(bordo[0], x), min(bordo[1], y - 60), max(bordo[2], x), max(bordo[3], y - 60)]
                for j in range(3):
                    media[j] += riga[i + j]
                media[3] += 1
    giusti = sum(n for k, n in visti.items() if tuple(int(c > 1) for c in k) == COLORI[colore])
    primo, n = visti.most_common(1)[0]
    tutti = sum(visti.values())
    nome = next((c for c, v in COLORI.items() if v == tuple(int(x > 1) for x in primo)), "nero" if max(primo) == 0 else "altro")
    manca = "" if not media[3] or giusti * 2 < tutti else " manca {}-{},{}-{} rgb {}".format(bordo[0], bordo[2], bordo[1], bordo[3], "/".join(str(v // media[3]) for v in media[:3]))
    return 100 * giusti // tutti, f"{nome}{100 * n // tutti}{manca}"


fatti, conta = 0, collections.Counter()
while True:
    time.sleep(0.05)
    try:
        testo = open(seriale, "rb").read()
    except OSError:
        continue
    casi = CASO.findall(testo)
    if len(casi) > fatti:
        t0, fatti = time.time(), len(casi)
        n, genere, w, h, colore = (x.decode() for x in casi[-1])
        esiti = []
        for dopo in (1, 5):
            time.sleep(max(0, t0 + dopo - 0.1 - time.time()))
            try:
                esiti.append(guarda(int(w), int(h), colore))
            except (OSError, ValueError, IndexError) as e:
                esiti.append((-1, type(e).__name__))
        esito = "??" if esiti[0][0] < 0 or esiti[1][0] < 0 else "SI" if min(e[0] for e in esiti) >= 99 else "TARDI" if esiti[1][0] >= 99 else "PARZIALE" if esiti[1][0] >= 50 else "PERSO"
        conta[genere, esito] += 1
        print(f"{esito} caso {n} {genere} {w}x{h} {colore}: dopo 1 s {esiti[0][1]}, dopo 5 s {esiti[1][1]}", flush=True)
    if b"HMLX SPENGERE" in testo:
        break
for (g, e), n in sorted(conta.items()):
    print(f"CONTA {g} {e} {n}", flush=True)
if os.path.exists(foto):
    os.remove(foto)
time.sleep(10)
s = socket.socket(socket.AF_UNIX)
s.connect(monitor)
time.sleep(0.2)
s.sendall(b"quit\n")
