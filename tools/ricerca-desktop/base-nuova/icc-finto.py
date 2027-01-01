"""F45a: profili ICC finti per il monitor (classe «mntr», RGB, PCS XYZ, versione 2.1), scritti da zero.

    python3 -I icc-finto.py CARTELLA

Scrive due profili che non sono l'identità, per far lavorare il colore dello schermo in WindowServer:
  hml-matrice.icc  primari larghi (come Adobe RGB, adattati a D50) e curve diverse per canale (gamma 2.4 / 1.8 / 2.2)
  hml-nuc.icc      primari vicini a sRGB un po' spostati (come un monitor economico) e curve a tabella di 256 punti,
                   con il nero alzato e una spalla nelle luci
Niente di Apple: solo numeri scelti qui.
"""
import struct
import sys
from pathlib import Path


def s15(x):
    return struct.pack(">i", round(x * 65536))


def xyz(v):
    return b"XYZ " + b"\0" * 4 + b"".join(s15(c) for c in v)


def curva_gamma(g):
    return b"curv" + b"\0" * 4 + struct.pack(">I", 1) + struct.pack(">H", round(g * 256)) + b"\0\0"


def curva_tabella(valori):
    return b"curv" + b"\0" * 4 + struct.pack(">I", len(valori)) + b"".join(struct.pack(">H", v) for v in valori)


def testo_desc(s):
    a = s.encode("ascii") + b"\0"
    corpo = b"desc" + b"\0" * 4 + struct.pack(">I", len(a)) + a + struct.pack(">II", 0, 0) + struct.pack(">HB", 0, 0) + b"\0" * 67
    return corpo


def testo(s):
    return b"text" + b"\0" * 4 + s.encode("ascii") + b"\0"


def profilo(nome, r, g, b, curve):
    tag = [(b"desc", testo_desc(nome)), (b"cprt", testo("Nessun diritto: profilo di prova")),
           (b"wtpt", xyz((0.9642, 1.0, 0.8249))), (b"rXYZ", xyz(r)), (b"gXYZ", xyz(g)), (b"bXYZ", xyz(b)),
           (b"rTRC", curve[0]), (b"gTRC", curve[1]), (b"bTRC", curve[2])]
    testa_tag = 4 + 12 * len(tag)
    at, tabella, dati = 128 + testa_tag, b"", b""
    for firma, corpo in tag:
        while (at + len(dati)) % 4:
            dati += b"\0"
        tabella += firma + struct.pack(">II", at + len(dati), len(corpo))
        dati += corpo
    while len(dati) % 4:
        dati += b"\0"
    lung = 128 + testa_tag + len(dati)
    testa = (struct.pack(">I", lung) + b"none" + struct.pack(">I", 0x02100000) + b"mntrRGB XYZ " +
             struct.pack(">6H", 2027, 1, 1, 0, 0, 0) + b"acsp" + b"APPL" + struct.pack(">I", 0) + b"none" + b"none" +
             struct.pack(">Q", 0) + struct.pack(">I", 0) + s15(0.9642) + s15(1.0) + s15(0.8249) + b"none")
    testa = testa.ljust(128, b"\0")
    return testa + struct.pack(">I", len(tag)) + tabella + dati


def main(cartella):
    c = Path(cartella)
    c.mkdir(parents=True, exist_ok=True)
    largo = profilo("HML matrice larga", (0.6097, 0.3111, 0.0195), (0.2053, 0.6257, 0.0609), (0.1492, 0.0632, 0.7446),
                    [curva_gamma(2.4), curva_gamma(1.8), curva_gamma(2.2)])
    tab = []
    for canale, (nero, g, spalla) in enumerate(((0.03, 2.3, 0.96), (0.02, 2.1, 0.98), (0.05, 2.5, 0.93))):
        tab.append(curva_tabella([round(65535 * min(1.0, nero + (spalla - nero) * (i / 255) ** g + (0.04 if i > 240 else 0))) for i in range(256)]))
    nuc = profilo("HML monitor del NUC", (0.4500, 0.2300, 0.0160), (0.3700, 0.7050, 0.1000), (0.1442, 0.0650, 0.7089), tab)
    (c / "hml-matrice.icc").write_bytes(largo)
    (c / "hml-nuc.icc").write_bytes(nuc)
    print(f"hml-matrice.icc {len(largo)} byte, hml-nuc.icc {len(nuc)} byte")


if __name__ == "__main__":
    main(sys.argv[1])
