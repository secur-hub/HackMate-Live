"""risponde.py SCHERMO.ppm QMP.sock: legge la domanda in mezzo allo schermo del simulatore e preme il pulsante che dice sì,
come farebbe chi usa il PC. Stampa solo le parole lette, nessuna immagine viene conservata."""
import csv, io, json, re, socket, subprocess, sys, time
SI = re.compile(r"^(run|open|allow|continue|ok|esegui|apri|consenti|continua)\W*$", re.I)
NO = re.compile(r"^(don.?t|not|non|never|mai)$", re.I)


def leggi(ppm):
    """Le parole con la posizione sullo schermo (il centro), dalla parte centrale ingrandita tre volte."""
    _, mis, _, px = open(ppm, "rb").read().split(b"\n", 3)
    w, h = map(int, mis.split()); x0, x1, y0, y1, k = w // 4, w * 3 // 4, h // 8, h * 7 // 8, 3
    righe = []
    for y in range(y0, y1):
        r = px[(y * w + x0) * 3:(y * w + x1) * 3]
        righe.append(b"".join(bytes([(r[i] * 3 + r[i + 1] * 6 + r[i + 2]) // 10]) * k for i in range(0, len(r), 3)) * k)
    pgm = b"P5\n%d %d\n255\n" % ((x1 - x0) * k, (y1 - y0) * k) + b"".join(righe)
    t = subprocess.run(["tesseract", "-", "-", "-l", "eng+ita", "--psm", "11", "tsv"], input=pgm, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode("utf-8", "replace")
    p = [(r["text"].strip(), (r["block_num"], r["par_num"], r["line_num"]), x0 + (int(r["left"]) + int(r["width"]) / 2) / k, y0 + (int(r["top"]) + int(r["height"]) / 2) / k)
         for r in csv.DictReader(io.StringIO(t), delimiter="\t", quoting=csv.QUOTE_NONE) if (r["text"] or "").strip() and float(r["conf"]) > 30]
    return w, h, p


def scegli(p):
    """Il pulsante del sì: una parola che dice sì, non negata, in una riga corta; se sono di più, la più in basso."""
    buoni = []
    for i, (t, riga, x, y) in enumerate(p):
        altre = [q[0] for q in p if q[1] == riga]
        if SI.match(t) and len(altre) <= 4 and not (i and p[i - 1][1] == riga and NO.match(p[i - 1][0])): buoni.append((y, x, t))
    return max(buoni) if buoni else None


def premi(sock, x, y, w, h):
    s = socket.socket(socket.AF_UNIX); s.connect(sock); f = s.makefile("rw")
    def manda(c, **a): f.write(json.dumps({"execute": c, "arguments": a}) + "\n"); f.flush(); return f.readline()
    f.readline(); manda("qmp_capabilities"); pos = [{"type": "abs", "data": {"axis": a, "value": int(v)}} for a, v in (("x", x * 32767 / w), ("y", y * 32767 / h))]
    manda("input-send-event", events=pos); time.sleep(1)
    for giu in (True, False): manda("input-send-event", events=[{"type": "btn", "data": {"button": "left", "down": giu}}]); time.sleep(.3)


if __name__ == "__main__":
    w, h, p = leggi(sys.argv[1]); righe = {}
    for q in p: righe.setdefault(q[1], []).append(q)
    for r in righe.values(): print(f"  letto a {r[0][2]:.0f},{r[0][3]:.0f}: {' '.join(q[0] for q in r)[:120]}")
    b = scegli(p); print(f"premo «{b[2]}» a {b[1]:.0f},{b[0]:.0f}" if b else "nessun pulsante da premere")
    if b: premi(sys.argv[2], b[1], b[0], w, h)
