#!/usr/bin/env python3
"""ytile.py NUOVO VECCHIO: mette nel HMLGraficaIntel.cpp di una versione di prima solo il pezzo di AAPL,GfxYTile di quello
nuovo (l'interruttore HML_YTILE_DI_BASE e il blocco in probe). Tutto il resto resta di quella versione."""
import sys


def pezzo(s: str, da: str, a: str) -> str:
    if s.count(da) != 1:
        raise SystemExit(f"non trovato una volta sola: {da.strip()}")
    i = s.index(da)
    return s[i:s.index(a, i) + len(a)]


def unito(nuovo: str, vecchio: str) -> str:
    if "GfxYTile" in vecchio:
        raise SystemExit("AAPL,GfxYTile c'è già")
    macro = pezzo(nuovo, "#ifndef HML_YTILE_DI_BASE\n", "#endif\n\n")
    blocco = pezzo(nuovo, "    UInt32 ytile = HML_YTILE_DI_BASE;\n", "\n    }\n")
    slot = pezzo(vecchio, '    if (!pci->getProperty("AAPL,slot-name")) {\n', "\n    }\n")
    classe = "class HMLGraficaIntel : public IOService {\n"
    pezzo(vecchio, classe, classe)
    return vecchio.replace(slot, slot + blocco).replace(classe, macro + classe)


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        n = f.read()
    with open(sys.argv[2], encoding="utf-8") as f:
        v = f.read()
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        f.write(unito(n, v))
