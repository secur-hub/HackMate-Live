"""I programmi caduti (righe «m27aot-crash[NOME:…») in due registri seriali, a confronto.
   caduti.py PRIMA ADESSO     uscita 3 se adesso ne cade uno che prima non cadeva"""
import re
import sys
from collections import Counter


def caduti(percorso: str) -> Counter:
    with open(percorso, "rb") as f:
        return Counter(n.decode("utf-8", "replace") for n in re.findall(rb"m27aot-crash\[([^:\]]{1,80}):", f.read()))


if __name__ == "__main__":
    prima, adesso = map(caduti, sys.argv[1:3])
    for nome in sorted(prima | adesso):
        print(f"{nome}: prima {prima[nome]}, adesso {adesso[nome]}" + ("   NUOVO" if not prima[nome] else ""))
    nuovi = sorted(set(adesso) - set(prima))
    print(f"ESITO programmi caduti: prima {len(prima)}, adesso {len(adesso)}, nuovi {len(nuovi)}" + (f" ({', '.join(nuovi)})" if nuovi else ""))
    sys.exit(3 if nuovi else 0)
