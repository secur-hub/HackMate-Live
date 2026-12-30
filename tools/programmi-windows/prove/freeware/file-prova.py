#!/usr/bin/env python3
"""I file di prova nostri per i programmi freeware: testo, pagina, PDF, suono e immagine, fatti qui da zero.
   file-prova.py CARTELLA"""
import os, struct, sys, wave, math

d = sys.argv[1]
os.makedirs(d, exist_ok=True)
def scrivi(n, dati):
    with open(os.path.join(d, n), 'wb') as f:
        f.write(dati if isinstance(dati, bytes) else dati.encode('utf-8'))

scrivi('prova.txt', 'Prova di HackMate-Live\r\nRiga con accenti: è à ù ò\r\n')
scrivi('a.txt', 'uno\r\ndue\r\ntre\r\n')
scrivi('b.txt', 'uno\r\nDUE\r\ntre\r\nquattro\r\n')
scrivi('prova.html', '<!DOCTYPE html><html><head><meta charset="utf-8"><title>Prova</title></head>'
       '<body><h1>Prova di HackMate-Live</h1><p>Documento convertito in PDF.</p></body></html>')

# un PDF di una pagina, con la tabella degli oggetti calcolata
ogg = ['<< /Type /Catalog /Pages 2 0 R >>', '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
       '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
       None, '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
testo = b'BT /F1 36 Tf 72 700 Td (Prova HackMate-Live) Tj ET'
ogg[3] = '<< /Length %d >>\nstream\n%s\nendstream' % (len(testo), testo.decode())
pdf, pos = b'%PDF-1.4\n', []
for i, o in enumerate(ogg, 1):
    pos.append(len(pdf)); pdf += ('%d 0 obj\n%s\nendobj\n' % (i, o)).encode()
x = len(pdf)
pdf += ('xref\n0 %d\n0000000000 65535 f \n' % (len(ogg) + 1)).encode() + b''.join(b'%010d 00000 n \n' % p for p in pos)
pdf += ('trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(ogg) + 1, x)).encode()
scrivi('prova.pdf', pdf)

# due secondi di La a 440 Hz
with wave.open(os.path.join(d, 'prova.wav'), 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050)
    w.writeframes(b''.join(struct.pack('<h', int(8000 * math.sin(2 * math.pi * 440 * i / 22050))) for i in range(44100)))

# un'immagine BMP 64x48 a strisce
L, A = 64, 48; righe = b''
for y in range(A):
    righe += b''.join(bytes((255, 0, 255) if (x // 8) % 2 else (0, 200, 0)) for x in range(L))
scrivi('prova.bmp', b'BM' + struct.pack('<IHHI', 54 + len(righe), 0, 0, 54) +
       struct.pack('<IiiHHIIiiII', 40, L, A, 1, 24, 0, len(righe), 2835, 2835, 0, 0) + righe)
print('file di prova:', ' '.join(sorted(os.listdir(d))))
