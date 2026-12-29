# Un'icona di un colore solo, a 32 e 256 punti: icona.py RRGGBB uscita.ico
import struct, sys, zlib
c = bytes.fromhex(sys.argv[1]) + b"\xff"
def png(n):
    def p(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + p(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0)) + p(b"IDAT", zlib.compress((b"\0" + c * n) * n)) + p(b"IEND", b"")
def bmp(n): return struct.pack("<IiiHHIIiiII", 40, n, n * 2, 1, 32, 0, 0, 0, 0, 0, 0) + (c[2::-1] + b"\xff") * n * n + b"\0" * (((n + 31) // 32 * 4) * n)
d = [(32, bmp(32)), (256, png(256))]; o = 6 + 16 * len(d); t = struct.pack("<HHH", 0, 1, len(d)); z = b""
for n, b in d: t += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(b), o + len(z)); z += b
open(sys.argv[2], "wb").write(t + z)
