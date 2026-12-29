"""Un testo da stdin nei nomi dei tasti di QEMU (sendkey), uno per riga: tastiera americana, o italiana con «it»."""
import sys
SEGNI = {" ": "spc", ".": "dot", ",": "comma", "!": "shift-1", "$": "shift-4", "%": "shift-5"}
ITALIANI = {"-": "slash", "_": "shift-slash", "@": "alt_r-semicolon", "#": "alt_r-apostrophe", ":": "shift-dot", ";": "shift-comma"}


def tasto(c):
    if c.isascii() and c.isalnum():
        return f"shift-{c.lower()}" if c.isupper() else c
    return (dict(SEGNI, **ITALIANI) if sys.argv[1:] == ["it"] else SEGNI)[c]


if __name__ == "__main__":
    print("\n".join(map(tasto, sys.stdin.read())))
