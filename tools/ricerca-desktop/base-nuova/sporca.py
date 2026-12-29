"""Il segno «non espulsa» di una FAT32 o di una exFAT, su una partizione di prova.

    sporca.py segna|guarda PARTIZIONE

FAT32: il bit 27 della FAT[1] a zero («non chiusa bene», in tutte le copie della FAT) e il bit 0 del byte 0x41 del settore di
avvio a uno (è quello che guarda Linux), anche nella copia di riserva. exFAT: il bit 1 di VolumeFlags (byte 0x6A), che
non entra nella somma di controllo del settore di avvio.
"""
import struct
import sys


def u16(b, i):
    return struct.unpack_from("<H", b, i)[0]


def u32(b, i):
    return struct.unpack_from("<I", b, i)[0]


def main(argv):
    if len(argv) != 2 or argv[0] not in ("segna", "guarda"):
        sys.exit(__doc__)
    segna = argv[0] == "segna"
    with open(argv[1], "r+b" if segna else "rb") as f:
        def leggi(dove):
            f.seek(dove)
            return bytearray(f.read(512))

        def scrivi(dove, dati):
            f.seek(dove)
            f.write(dati)
        s = leggi(0)
        if s[3:11] == b"EXFAT   ":
            if segna:
                for settore in (0, 12):         # il secondo è la copia di riserva
                    b = leggi(settore << s[108])
                    b[0x6A] |= 2
                    scrivi(settore << s[108], b)
                s = leggi(0)
            print("exFAT", "da controllare" if s[0x6A] & 2 else "pulita")
            return
        if s[0x52:0x5A] != b"FAT32   ":
            sys.exit("né FAT32 né exFAT")
        byte, riserva, copie, grande, seconda = u16(s, 11), u16(s, 14), s[16], u32(s, 36), u16(s, 50)
        fat = [(riserva + n * grande) * byte for n in range(copie)]
        if segna:
            for dove in fat:
                b = leggi(dove)
                struct.pack_into("<I", b, 4, u32(b, 4) & ~0x08000000)
                scrivi(dove, b)
            for dove in (0, seconda * byte):
                b = leggi(dove)
                b[0x41] |= 1
                scrivi(dove, b)
            s = leggi(0)
        print("FAT32", "da controllare" if not u32(leggi(fat[0]), 4) & 0x08000000 else "pulita",
              "(FAT),", "da controllare" if s[0x41] & 1 else "pulita", "(settore di avvio)")


if __name__ == "__main__":
    main(sys.argv[1:])
