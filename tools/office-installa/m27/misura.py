"""Nel simulatore: misura.py IMMAGINE.ppm SERIALE.log. Ritaglia lo schermo sulle finestre di Office elencate prima dell'ultima
riga «MISURA» e dice colori, punti diversi e parole attese. Mai immagini: i ritagli si cancellano subito."""
import collections, os, re, subprocess, sys
r = [l.split("HMLWINE | ", 1)[-1] for l in open(sys.argv[2], encoding="utf-8", errors="replace").read().replace("\r", "").split("\n")]
fine = max(i for i, l in enumerate(r) if l.startswith("MISURA ")); nome = r[fine][7:].strip()
s = max([i for i, l in enumerate(r[:fine]) if l.startswith("finestre di Windows:")], default=0); largo = int(re.search(r"schermo (\d+)", r[s])[1])
a = max([i for i, l in enumerate(r[:s]) if re.match(r"-- ", l)], default=0)
d = open(sys.argv[1], "rb").read(); _, mis, _, px = d.split(b"\n", 3); W, H = map(int, mis.split()); k = W / largo
def leggi(x, y, w, h):
    righe = [px[(j * W + x) * 3:(j * W + x + w) * 3] for j in range(y, y + h)]
    c = collections.Counter(q[i:i + 3] for q in righe for i in range(0, len(q) - 2, 3))
    with open("ritaglio.ppm", "wb") as f:      # raddoppiato, perché tesseract legga le scritte piccole
        f.write(b"P6\n%d %d\n255\n" % (w * 2, h * 2))
        for q in righe: f.write(b"".join(q[i:i + 3] * 2 for i in range(0, len(q) - 2, 3)) * 2)
    t = subprocess.run(["tesseract", "ritaglio.ppm", "-", "-l", "ita", "--psm", "11", "tsv"], capture_output=True, text=True, errors="replace").stdout
    os.remove("ritaglio.ppm"); g = collections.OrderedDict()
    for l in t.split("\n")[1:]:
        z = l.split("\t")
        if len(z) == 12 and z[11].strip() and float(z[10]) > 30: g.setdefault(tuple(z[2:5]), []).append((int(z[6]), int(z[8]), z[11].strip()))
    return len(c), 100 - 100 * c.most_common(1)[0][1] / (w * h), list(g.values())
GRUPPI = {"schede": "file home inserisci disegno progettazione layout riferimenti lettere revisione visualizza guida formule dati transizioni animazioni presentazione registra",
          "documento": "prova hackmate documento nostro modello misura larga nome numero uno due"}
visto = False
for l in r[a:s]:
    m = re.match(r"^\s*(\S+)\.exe \[(OpusApp|XLMAIN|PPTFrameClass|NUIDialog|Notepad|MsoSplash)\].* (\d+)x(\d+) @(-?\d+),(-?\d+)$", l, re.I) \
        or re.match(r"^\s+\[((_WwG|EXCEL7|mdiClass|paneClassDC))\].* (\d+)x(\d+) @(-?\d+),(-?\d+)$", l)      # la sola zona del documento
    if not m: continue
    w, h, x, y = (int(int(v) * k) for v in m.groups()[2:]); x2, y2 = min(W, x + w), min(H, y + h); x, y = max(0, x), max(0, y)
    if x2 - x < 80 or y2 - y < 40: continue
    visto = True; n, p, g = leggi(x, y, x2 - x, y2 - y); print(f"misura {nome} {m[1]}-{m[2]}: {x2 - x}x{y2 - y}, colori {n}, punti diversi dal colore piu comune {p:.1f}%")
    testi = [" ".join(q[2] for q in z) for z in g]; parole = {q for t in testi for q in re.findall(r"\w+", t.lower())}
    if m[2] == "NUIDialog":
        for t in [t for t in testi if 2 < len(t) <= 90][:45]: print(f"  [{t}]")
    for z, t in zip(g, testi):
        if t.startswith("Modello"): print(f"  larga {(z[-1][0] + z[-1][1] - z[0][0]) / 2 / k:.0f}: {t}")
    for e, v in GRUPPI.items(): v = v.split(); q = [q for q in v if q in parole]; print(f"  {e}: {len(q)} parole su {len(v)}: {' '.join(q)}")
    print(f"  righe di testo lette: {len(testi)}")
if not visto: print(f"misura {nome}: nessuna finestra di Office nell'elenco")
