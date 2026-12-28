"""risponde.py SCHERMO.ppm QMP.sock VOLTA: fa nel simulatore quello che farebbe chi usa il PC. Se in mezzo allo schermo c'è una
domanda preme il pulsante del sì; altrimenti apre «clic.command» dalla Scrivania: doppio clic, oppure un clic e Comando-O,
oppure il nome scritto sulla tastiera e Comando-O.
Stampa solo le parole lette, nessuna immagine viene conservata."""
import csv, io, json, re, socket, subprocess, sys, time
SI = re.compile(r"^(run|open|allow|continue|ok|esegui|apri|consenti|continua)\W*$", re.I)
NO = re.compile(r"^(don.?t|not|non|never|mai)$", re.I)
K = 3


def leggi(ppm):
    """Le parole con la riga e il centro sullo schermo, dall'immagine in grigio ingrandita tre volte."""
    _, mis, _, px = open(ppm, "rb").read().split(b"\n", 3)
    w, h = map(int, mis.split()); righe = []
    for y in range(h):
        r = px[y * w * 3:(y + 1) * w * 3]
        righe.append(b"".join(bytes([(r[i] * 3 + r[i + 1] * 6 + r[i + 2]) // 10]) * K for i in range(0, len(r) - 2, 3)) * K)
    pgm = b"P5\n%d %d\n255\n" % (w * K, h * K) + b"".join(righe)
    t = subprocess.run(["tesseract", "-", "-", "-l", "eng+ita", "--psm", "11", "tsv"], input=pgm, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode("utf-8", "replace")
    return w, h, [(r["text"].strip(), (r["block_num"], r["par_num"], r["line_num"]), (int(r["left"]) + int(r["width"]) / 2) / K, (int(r["top"]) + int(r["height"]) / 2) / K)
                  for r in csv.DictReader(io.StringIO(t), delimiter="\t", quoting=csv.QUOTE_NONE) if (r["text"] or "").strip() and float(r["conf"]) > 40]


def pulsante(p, w, h):
    """Una parola del sì, non negata, in una riga di una o due parole nella parte centrale; se sono di più, la più in basso."""
    buoni = []
    for i, (t, riga, x, y) in enumerate(p):
        if SI.match(t) and w * .25 < x < w * .75 and h * .15 < y < h * .85 and sum(q[1] == riga for q in p) <= 2 and not (i and p[i - 1][1] == riga and NO.match(p[i - 1][0])):
            buoni.append((y, x, t))
    return max(buoni) if buoni else None


def fai(sock, *azioni):
    s = socket.socket(socket.AF_UNIX); s.connect(sock); f = s.makefile("rw"); f.readline()
    for c, a in (("qmp_capabilities", {}),) + azioni:
        if c == "aspetta": time.sleep(a); continue
        f.write(json.dumps({"execute": c, "arguments": a}) + "\n"); f.flush(); r = f.readline()
        if "error" in r: print("  QEMU:", r[:150])


def clic(x, y, w, h, volte):
    b = [("input-send-event", {"events": [{"type": "abs", "data": {"axis": a, "value": int(v)}} for a, v in (("x", x * 32767 / w), ("y", y * 32767 / h))]}), ("aspetta", .8)]
    for _ in range(volte):
        for giu in (True, False): b += [("input-send-event", {"events": [{"type": "btn", "data": {"button": "left", "down": giu}}]}), ("aspetta", .08)]
    return b


def tasti(*k):
    return [("send-key", {"keys": [{"type": "qcode", "data": x} for x in k]}), ("aspetta", .5)]


if __name__ == "__main__":
    w, h, p = leggi(sys.argv[1]); righe = {}
    for q in p: righe.setdefault(q[1], []).append(q)
    for r in righe.values():
        if any(len(re.sub(r"\W", "", q[0])) > 3 for q in r): print(f"  letto a {r[0][2]:.0f},{r[0][3]:.0f}: {' '.join(q[0] for q in r)[:120]}")
    b = pulsante(p, w, h); e = [q for q in p if "comman" in q[0].lower() and q[2] > w / 2]
    apri = tasti("meta_l", "o"); n = int(sys.argv[3])
    if b: print(f"premo «{b[2]}» a {b[1]:.0f},{b[0]:.0f}"); fai(sys.argv[2], *clic(b[1], b[0], w, h, 1))
    elif e and n % 3:   # l'icona sta sopra il nome
        x, y = e[-1][2], e[-1][3] - 40; print(f"{'doppio clic' if n % 3 == 1 else 'clic e Comando-O'} a {x:.0f},{y:.0f}")
        fai(sys.argv[2], *clic(x, y, w, h, 2 if n % 3 == 1 else 1), *([] if n % 3 == 1 else apri))
    else:
        print("nome dalla tastiera e Comando-O"); fai(sys.argv[2], *(a for k in "clic" for a in tasti(k)[:1]), ("aspetta", 1), *apri)
