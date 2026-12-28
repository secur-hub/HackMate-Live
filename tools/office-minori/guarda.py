# Guarda la prima pagina di un PDF già trasformata in immagine (PPM o BMP): i tre quadrati al loro posto, il testo, il bianco.
import struct, sys
d = open(sys.argv[1], 'rb').read(); grigia = sys.argv[2] == 'grigia'
if d[:2] == b'P6':
    t = d.split(None, 4); w, h = int(t[1]), int(t[2]); p = d[-w * h * 3:]; punto = lambda x, y: tuple(p[(y * w + x) * 3:(y * w + x) * 3 + 3])
else:
    o, w, h, b = struct.unpack('<I', d[10:14])[0], *struct.unpack('<ii', d[18:26]), struct.unpack('<H', d[28:30])[0]
    r = (w * b // 8 + 3) & ~3; giu, h = h < 0, abs(h)
    def punto(x, y): i = o + (y if giu else h - 1 - y) * r + x * b // 8; return d[i + 2], d[i + 1], d[i]
def vicino(a, b): return all(abs(i - j) <= 40 for i, j in zip(a, b))
rosso, verde, blu = punto(w // 4, h // 4), punto(w * 3 // 4, h // 4), punto(w * 3 // 4, h * 3 // 4)
attesi = [(76,) * 3, (150,) * 3, (29,) * 3] if grigia else [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
scuri = sum(sum(punto(x, y)) < 380 for y in range(h // 100, h // 9) for x in range(w // 10, w * 9 // 10))
ok = all(vicino(a, b) for a, b in zip((rosso, verde, blu), attesi)) and vicino(punto(w // 2, h // 2), (255,) * 3) and scuri > 30
print('ok' if ok else 'NO', 'pagina-guardata-' + sys.argv[2], '%dx%d %s %s %s, punti scuri del testo %d' % (w, h, rosso, verde, blu, scuri)); sys.exit(not ok)
