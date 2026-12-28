"""Un testo da stdin nei nomi dei tasti di QEMU (sendkey), uno per riga, con la tastiera americana."""
import sys
SEGNI = {" ": "spc", ".": "dot", ",": "comma", "!": "shift-1", "$": "shift-4", "%": "shift-5"}


def tasto(c):
    if c.isascii() and c.isalnum():
        return f"shift-{c.lower()}" if c.isupper() else c
    return SEGNI[c]


if __name__ == "__main__":
    print("\n".join(map(tasto, sys.stdin.read())))
