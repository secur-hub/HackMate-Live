"""Nel simulatore: misura.py IMMAGINE.ppm TESTO.txt NOME. Colori, punti diversi e parole che ci aspettiamo, mai immagini."""
import collections, re, sys
d = open(sys.argv[1], "rb").read()
_, mis, _, px = d.split(b"\n", 3)
w, h = map(int, mis.split())
n = collections.Counter(px[i:i + 3] for i in range(0, w * h * 3 - 2, 3))
print(f"MISURA {sys.argv[3]}: schermo {w}x{h}, colori {len(n)}, punti diversi dal colore più comune {100 - 100 * n.most_common(1)[0][1] / (w * h):.1f}%")
t = open(sys.argv[2], encoding="utf-8", errors="replace").read()
c = "File Home Inserisci Layout Disegno Riferimenti Formule Presentazione Revisione Visualizza Guida licenza privacy HackMate documento nome numero uno due Avanti Chiudi Accetta Microsoft".split()
print("  parole lette:", " ".join(p for p in c if re.search(rf"\b{p}\b", t, re.I)) or "nessuna di quelle attese", "| parole in tutto:", len(t.split()))
