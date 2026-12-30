"""Che cosa c'è sullo schermo del simulatore, solo numeri: misura, luminosità, colori, parte magenta (la finestra di prova)."""
import sys
d = open(sys.argv[1], "rb").read()
_, mis, _, px = d.split(b"\n", 3)
w, h = map(int, mis.split())
passo = 3 * 7
c = [px[i:i + 3] for i in range(0, w * h * 3 - 2, passo)]
mag = sum(1 for p in c if p[0] > 170 and p[2] > 170 and p[1] < 110)
print(f"schermo {w}x{h}, luminosità {sum(map(sum, c)) / max(1, len(c)) / 765:.2f}, colori {len(set(c))}, magenta {100 * mag / max(1, len(c)):.1f}%")
