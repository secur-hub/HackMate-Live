"""Che cosa è cambiato in un disco finto della prova: settori, a che cosa appartengono, contenuto prima e dopo.
   confronta.py PRIMA DOPO      (dischi creati dalla prova, con dentro solo file finti)"""
import os
import sys

EFI = 2048 * 512            # la prima partizione comincia qui (FAT32), lunga 200 MiB
FINE = EFI + 200 * 1024 * 1024


def dove(off, fat):
    if off < EFI:
        return "tabella delle partizioni"
    if off >= FINE:
        return "seconda partizione (NTFS) o coda del disco"
    s = (off - EFI) // 512
    ris, nfat, lung, spc = (int.from_bytes(fat[a:b], "little") for a, b in ((14, 16), (16, 17), (36, 40), (13, 14)))
    if s < ris:
        return f"EFI: settore riservato {s}" + {0: " (avvio)", 1: " (FSInfo)"}.get(s, "")
    if s < ris + nfat * lung:
        n = s - ris
        return f"EFI: FAT {n // lung + 1}, settore {n % lung}"
    return f"EFI: cluster {(s - ris - nfat * lung) // (spc or 1) + 2}"


def main(prima, dopo):
    if os.path.getsize(prima) != os.path.getsize(dopo):
        print("la dimensione è cambiata")
    n = 0
    with open(prima, "rb") as a, open(dopo, "rb") as b:
        a.seek(EFI)
        fat = a.read(512)
        a.seek(0)
        base = 0
        while True:
            x, y = a.read(1 << 20), b.read(1 << 20)
            if not x and not y:
                break
            if x != y:
                for i in range(0, max(len(x), len(y)), 512):
                    if x[i:i + 512] != y[i:i + 512]:
                        n += 1
                        if n <= 25:
                            p, q = x[i:i + 512], y[i:i + 512]
                            d = [k for k in range(min(len(p), len(q))) if p[k] != q[k]]
                            k = d[0] & ~15
                            print(f"  byte {base + i}: {dove(base + i, fat)}; {len(d)} byte diversi da {d[0]:#x} a {d[-1]:#x}")
                            print(f"     prima {p[k:k + 32].hex()}\n     dopo  {q[k:k + 32].hex()} {bytes(c if 32 <= c < 127 else 46 for c in q[k:k + 32]).decode()}")
            base += len(x)
    print(f"{os.path.basename(dopo)}: {'IDENTICO' if not n else f'{n} settori cambiati'}")
    return 1 if n else 0


sys.exit(main(sys.argv[1], sys.argv[2]))
