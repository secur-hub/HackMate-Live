"""Un .dmg compresso (UDZO, zlib) da un'immagine grezza di un volume, per le prove: senza hdiutil e senza niente di Apple.

    fai-dmg.py IMMAGINE USCITA.dmg

Il formato è quello che scrive «hdiutil create -layout NONE»: i pezzi compressi, la tabella «mish» in un plist, la coda «koly»
con le somme CRC32. 7-Zip lo legge e controlla.
"""
import plistlib
import struct
import sys
import uuid
import zlib

SETTORE, PEZZO = 512, 512 * 512         # 256 KiB per pezzo, come hdiutil


def somma(valore):
    return struct.pack(">III", 2, 32, valore) + bytes(124)


def fai(grezza):
    grezza += bytes(-len(grezza) % SETTORE)
    dati, tratti = b"", b""
    for i in range(0, len(grezza), PEZZO):
        pezzo = grezza[i:i + PEZZO]
        if pezzo.strip(b"\0"):
            z, tipo = zlib.compress(pezzo, 9), 0x80000005
        else:
            z, tipo = b"", 0            # zeri: solo quanti (il tipo 2 sarebbe fuori dalla somma)
        tratti += struct.pack(">IIQQQQ", tipo, 0, i // SETTORE, len(pezzo) // SETTORE, len(dati), len(z))
        dati += z
    settori = len(grezza) // SETTORE
    tratti += struct.pack(">IIQQQQ", 0xFFFFFFFF, 0, settori, 0, len(dati), 0)
    crc = zlib.crc32(grezza)
    mish = struct.pack(">4sIQQQII24x", b"mish", 1, 0, settori, 0, 520, 0) + somma(crc) \
        + struct.pack(">I", len(tratti) // 40) + tratti
    nome = "whole disk (unknown partition : 0)"
    xml = plistlib.dumps({"resource-fork": {"blkx": [
        {"Attributes": "0x0050", "CFName": nome, "Data": mish, "ID": "0", "Name": nome}]}})
    coda = struct.pack(">4sIIIQQQQQII16s", b"koly", 4, 512, 1, 0, 0, len(dati), 0, 0, 1, 1, uuid.uuid4().bytes) \
        + somma(zlib.crc32(dati)) + struct.pack(">QQ120x", len(dati), len(xml)) \
        + somma(zlib.crc32(struct.pack(">I", crc))) + struct.pack(">IQ12x", 1, settori)
    assert len(coda) == 512
    return dati + xml + coda


if __name__ == "__main__":
    with open(sys.argv[1], "rb") as f:
        fatto = fai(f.read())
    with open(sys.argv[2], "wb") as f:
        f.write(fatto)
