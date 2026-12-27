#!/usr/bin/env python3
"""Converte le immagini PPM (P6) del simulatore in PNG, solo con la libreria standard (zlib).

Uso: ppm-in-png.py CARTELLA
Per ogni file .ppm nella cartella scrive un .png accanto con lo stesso nome e cancella il .ppm.
Stampa solo nomi e misure, mai il contenuto. Serve a prova-igpu-macos con salva_schermo=si (F17): le immagini
restano sulla macchina della run e finiscono solo dentro lo zip cifrato.
"""
import os
import struct
import sys
import zlib


def leggi_ppm(percorso):
    with open(percorso, "rb") as f:
        dati = f.read()
    # intestazione: P6, larghezza, altezza, massimo (255), separati da spazi; poi un solo spazio e i punti
    campi, pos = [], 0
    while len(campi) < 4:
        while dati[pos:pos + 1].isspace():
            pos += 1
        if dati[pos:pos + 1] == b"#":
            pos = dati.index(b"\n", pos) + 1
            continue
        inizio = pos
        while not dati[pos:pos + 1].isspace():
            pos += 1
        campi.append(dati[inizio:pos])
    pos += 1
    if campi[0] != b"P6" or int(campi[3]) != 255:
        raise ValueError("non è un PPM P6 a 8 bit")
    w, h = int(campi[1]), int(campi[2])
    punti = dati[pos:pos + w * h * 3]
    if len(punti) != w * h * 3:
        raise ValueError("PPM troncato")
    return w, h, punti


def blocco(tipo, contenuto):
    return (struct.pack(">I", len(contenuto)) + tipo + contenuto
            + struct.pack(">I", zlib.crc32(tipo + contenuto) & 0xFFFFFFFF))


def scrivi_png(percorso, w, h, punti):
    riga = w * 3
    grezzo = b"".join(b"\x00" + punti[y * riga:(y + 1) * riga] for y in range(h))
    png = (b"\x89PNG\r\n\x1a\n"
           + blocco(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + blocco(b"IDAT", zlib.compress(grezzo, 6))
           + blocco(b"IEND", b""))
    with open(percorso, "wb") as f:
        f.write(png)
    return len(png)


def main():
    cartella = sys.argv[1]
    fatti = 0
    for nome in sorted(os.listdir(cartella)):
        if not nome.endswith(".ppm"):
            continue
        sorgente = os.path.join(cartella, nome)
        destinazione = sorgente[:-4] + ".png"
        try:
            w, h, punti = leggi_ppm(sorgente)
            n = scrivi_png(destinazione, w, h, punti)
        except (ValueError, OSError) as e:
            print(f"{nome}: non convertito ({e})")
            continue
        os.remove(sorgente)
        fatti += 1
        print(f"{nome} -> {os.path.basename(destinazione)} ({w}x{h}, {n} byte)")
    print(f"convertite {fatti} immagini")


if __name__ == "__main__":
    main()
