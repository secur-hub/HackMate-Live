"""Guarda da fuori se l'unico disegno di disegno.exe è arrivato sullo schermo, e risponde al programma quando andare avanti.

guarda.py qemu SERIALE QMP DISCO CARTELLA     simulatore: fotografa lo schermo di QEMU, risponde scrivendo nel disco USB a 3900 MiB
guarda.py mac REGISTRO RISPOSTA CARTELLA      Mac vero: fotografa con screencapture, risponde in un file

Un caso è: giusto (il colore nuovo su almeno il 97% dei punti), vecchio (il colore di prima), vuoto (nessuno dei due), parziale (nuovo ma non ovunque).
Stampa solo parole e numeri. La fotografia si sovrascrive ogni volta e alla fine si cancella.
"""
import collections
import json
import os
import re
import socket
import subprocess
import sys
import time

COLORI = {"rosso": (1, 0, 0), "verde": (0, 1, 0), "blu": (0, 0, 1), "giallo": (1, 1, 0), "magenta": (1, 0, 1), "ciano": (0, 1, 1)}
ALTRI = {(0, 0, 0): "nero", (1, 1, 1): "bianco"}
RIGA = re.compile(rb"HMD (\d+) (\w+) (-?\d+) (-?\d+) (\d+) (\d+) (\w+) (\w+)\s*\n|HMDG (\S+) (\S+) (\S+) (\d+)\s*\n|HMDR (\d+)\s*\n|HMDF (\d+) paint (\d+) mosso (\d+) clic (\d+) misure (\d+)")
SCOSSE = 5     # per quanti casi persi di ogni prova si cerca di far tornare la finestra


class Qemu:
    def __init__(self, seriale, qmp, disco, cartella):
        self.registro, self.disco, self.foto = seriale, disco, os.path.join(cartella, "f.ppm")
        self.s = None
        self.via = qmp

    def comando(self, nome, **arg):
        if not self.s:
            self.s = socket.socket(socket.AF_UNIX)
            self.s.settimeout(20)
            self.s.connect(self.via)
            self.f = self.s.makefile("rb")
            self.f.readline()
            self.comando("qmp_capabilities")
        self.s.sendall(json.dumps({"execute": nome, "arguments": arg}).encode() + b"\n")
        while True:
            r = json.loads(self.f.readline())
            if "return" in r or "error" in r:
                return r

    def scatta(self):
        self.comando("screendump", filename=self.foto)
        _, misura, _, px = open(self.foto, "rb").read().split(b"\n", 3)
        w, h = map(int, misura.split())
        self.w, self.h = w, h
        return w, h, px, 3, 0

    def rispondi(self, testo):
        fd = os.open(self.disco, os.O_WRONLY)
        os.pwrite(fd, testo.encode().ljust(512, b"\0"), 3900 << 20)
        os.close(fd)

    def punta(self, x, y):
        self.comando("input-send-event", events=[{"type": "abs", "data": {"axis": a, "value": int(v * 32767 / m)}} for a, v, m in (("x", x, self.w), ("y", y, self.h))])

    def premi(self):
        for giu in (True, False):
            self.comando("input-send-event", events=[{"type": "btn", "data": {"down": giu, "button": "left"}}])
            time.sleep(0.08)

    def fine(self):
        self.comando("quit")


class Mac:
    w, h = 1, 1

    def __init__(self, registro, risposta, cartella):
        self.registro, self.risposta, self.foto = registro, risposta, os.path.join(cartella, "f")

    def scatta(self):
        subprocess.run(["screencapture", "-x", "-C", self.foto + ".png"], check=True, timeout=20)
        subprocess.run(["sips", "-s", "format", "bmp", self.foto + ".png", "--out", self.foto], check=True, timeout=20, stdout=subprocess.DEVNULL)
        d = open(self.foto, "rb").read()
        os.remove(self.foto + ".png")
        off, w, h, bit = int.from_bytes(d[10:14], "little"), int.from_bytes(d[18:22], "little"), int.from_bytes(d[22:26], "little", signed=True), d[28]
        passo = (w * bit // 8 + 3) & ~3
        righe = [d[off + i * passo:off + (i + 1) * passo] for i in range(abs(h))]
        if h > 0:
            righe.reverse()
        return w, abs(h), b"".join(righe), bit // 8, passo

    def rispondi(self, testo):
        with open(self.risposta + ".n", "w") as f:
            f.write(testo)
        os.replace(self.risposta + ".n", self.risposta)

    def punta(self, x, y):
        pass

    premi = fine = lambda self: None


def guarda(g, x, y, w, h, nuovo, vecchio):
    lw, lh, px, n, passo = g.scatta()
    passo = passo or lw * n
    ordine = (2, 1, 0) if isinstance(g, Mac) else (0, 1, 2)     # BMP: blu, verde, rosso
    visti = collections.Counter()
    a, b, c, d = 1 << 30, 1 << 30, -1, -1
    atteso = COLORI[nuovo]
    for Y in range(max(0, y + 6), min(lh, y + h - 6), 5):
        for X in range(max(0, x + 6), min(lw, x + w - 6), 5):
            q = Y * passo + X * n
            v = [px[q + o] for o in ordine]
            k = tuple(int(i > 127) for i in v)
            if max(v) - min(v) < 40 and 20 < max(v) < 235:
                k = "grigio"
            visti[k] += 1
            if k != atteso:
                a, b, c, d = min(a, X - x), min(b, Y - y), max(c, X - x), max(d, Y - y)
    tutti = sum(visti.values()) or 1
    buoni = 100 * visti[atteso] / tutti
    k, m = visti.most_common(1)[0] if visti else ("fuori", 0)
    nome = next((i for i, j in COLORI.items() if j == k), ALTRI.get(k, k))
    if buoni >= 97:
        return "giusto", ""
    dove = f"{nome}{100 * m // tutti}"
    if buoni >= 20:
        return "parziale", f"giusto {buoni:.0f}%, resto in {a},{b}-{c},{d} di {w}x{h}"
    return ("vecchio" if nome == vecchio else "vuoto"), dove


g = Qemu(*sys.argv[2:]) if sys.argv[1] == "qemu" else Mac(*sys.argv[2:])
conta = collections.defaultdict(collections.Counter)
scosse, prova, letto, coda, eventi = collections.Counter(), "?", 0, b"", []


def leggi():
    """Le righe nuove del registro, in ordine, dentro «eventi». Vero quando le prove sono finite."""
    global letto, coda
    try:
        with open(g.registro, "rb") as f:
            f.seek(letto)
            pezzo = f.read()
    except OSError:
        return False
    letto += len(pezzo)
    coda += pezzo
    fine = coda.rfind(b"\n") + 1
    intere, coda = coda[:fine], coda[fine:]
    eventi.extend(RIGA.finditer(intere))
    return b"HMDX SPENGERE" in intere


def attendi(prova_evento, secondi):
    t = time.time()
    while time.time() - t < secondi:
        leggi()
        for i, m in enumerate(eventi):
            if prova_evento(m):
                return eventi.pop(i)
        time.sleep(0.03)


def caso(m):
    n, scena, x, y, w, h, nuovo, vecchio = (i.decode() for i in m.groups()[:8])
    t0 = time.time()
    k = (prova, scena)
    r = lambda: guarda(g, int(x), int(y), int(w), int(h), nuovo, vecchio)
    time.sleep(1)
    uno, come1 = r()
    cinque, come5 = uno, come1
    if uno != "giusto" or int(n) % 4 == 0:
        time.sleep(max(0, t0 + 5 - time.time()))
        cinque, come5 = r()
    esito = {("giusto", "giusto"): "giusto"}.get((uno, cinque)) or ("tardi" if cinque == "giusto" else "sparito" if uno == "giusto" else cinque)
    conta[k][esito] += 1
    torna = ""
    if esito not in ("giusto", "tardi") and scosse[k] < SCOSSE:
        scosse[k] += 1
        torna = "mai"
        for nome in ("movimento", "clic", "ridisegno"):
            if isinstance(g, Mac) and nome != "ridisegno":
                continue
            if nome == "movimento":
                for i in range(5):
                    g.punta(int(x) + int(w) // 2 + 9 * i, int(y) + int(h) // 2 + 7 * i)
                    time.sleep(0.04)
            elif nome == "clic":
                g.premi()
            else:
                g.rispondi(n + " ridisegna")
                attendi(lambda e: e.group(13) == n.encode(), 6)
            time.sleep(1)
            if r()[0] == "giusto":
                torna = nome
                break
        g.punta(g.w - 3, g.h // 2)
        conta[k]["torna-" + torna] += 1
    g.rispondi(n + " avanti")
    f = attendi(lambda e: e.group(14) == n.encode(), 8)
    if f:
        paint, mosso, clic, misure = (int(i) for i in f.groups()[14:18])
        if esito not in ("giusto", "tardi"):
            conta[k]["persi-con-WM_PAINT" if paint else "persi-senza-WM_PAINT"] += 1
            if misure:
                conta[k]["persi-con-WM_SIZE-dopo"] += 1
        if torna:
            torna += f", visti dal programma: {mosso} movimenti {clic} clic"
    if esito != "giusto":
        print(f"{esito} {prova} {scena} caso {n} {w}x{h} {nuovo} dopo {vecchio}: 1 s {uno} {come1}, 5 s {cinque} {come5}" + (f"; torna: {torna}" if torna else ""), flush=True)


finite = False
while not finite or eventi:
    finite = leggi() or finite
    if not eventi:
        time.sleep(0.03)
        continue
    m = eventi.pop(0)
    if m.group(9):
        prova = " ".join(i.decode() for i in m.groups()[8:10])
    elif m.group(1):
        try:
            caso(m)
        except (OSError, ValueError, IndexError, subprocess.SubprocessError) as e:
            print("ERRORE", prova, type(e).__name__, str(e)[:120], flush=True)
            g.s = None
            g.rispondi(m.group(1).decode() + " avanti")
for (p, s), c in sorted(conta.items()):
    casi = sum(v for e, v in c.items() if not e.startswith(("torna", "persi")))
    print(f"CONTA {p} {s}: {casi} casi, " + ", ".join(f"{e} {v}" for e, v in sorted(c.items())), flush=True)
for f in (g.foto, g.foto + ".png"):
    if os.path.exists(f):
        os.remove(f)
time.sleep(10)
g.fine()
