"""La foto della finestra rossa su fondo verde: la metà attesa è rossa e l'altra verde?   forma.py FOTO.bmp sinistra|destra|alto|basso"""
import struct, sys
d = open(sys.argv[1], "rb").read(); inizio = struct.unpack_from("<I", d, 10)[0]; l, h, _, bit = struct.unpack_from("<iiHH", d, 18)
passo = (l * bit // 8 + 3) & ~3
def colore(x, y):
    x, y = x * l // 400, y * abs(h) // 300; r = y if h < 0 else h - 1 - y; b, g, o = d[inizio + r * passo + x * bit // 8:][:3]
    return "rosso" if o > 140 and g < 110 else "verde" if g > 140 and o < 140 else "altro"
dentro = {"sinistra": lambda x, y: x < 200, "destra": lambda x, y: x >= 200, "alto": lambda x, y: y < 150, "basso": lambda x, y: y >= 150}[sys.argv[2]]
male = [(x, y, colore(x, y)) for x in range(15, 400, 37) for y in range(15, 300, 27) if abs(x - 200) > 6 and abs(y - 150) > 6
        and colore(x, y) != ("rosso" if dentro(x, y) else "verde")]
if male: print("  forma", sys.argv[2], "sbagliata in", len(male), "punti:", male[:4])
sys.exit(bool(male))
