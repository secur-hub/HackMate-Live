"""Copia di tools/ricerca-amd/kcbuild-tutti.py (A6), usata da E4 per l audio del Latitude 5285.
Lancia tools/kcbuild.py di Anathema così com'è, con due sole differenze fatte in memoria (il file non si tocca):
- l'elenco UNRESOLVED è intero (kcbuild ne stampa solo i primi 40);
- con HML_PLIST_RISERVA=N (byte) lo spazio riservato all'elenco dei kext (PLIST_RESERVE, 0x80000) diventa N: serve solo a
  vedere cosa succede dopo, se i kext AMD non ci stanno. La collezione così fatta non è quella di Anathema.
  kcbuild-tutti.py KCBUILD.PY ARGOMENTI_DI_KCBUILD...
"""
import os, sys

path = sys.argv[1]
src = open(path).read()
a, b = "sorted(missing.items())[:40]", "sorted(missing.items())"
if src.count(a) != 1:
    sys.exit("kcbuild.py diverso dal previsto: elenco UNRESOLVED non trovato")
src = src.replace(a, b)
ris = os.environ.get("HML_PLIST_RISERVA")
if ris:
    a = "PLIST_RESERVE = 0x80000"
    if src.count(a) != 1:
        sys.exit("kcbuild.py diverso dal previsto: PLIST_RESERVE non trovato")
    src = src.replace(a, "PLIST_RESERVE = %d" % int(ris, 0))
    print("variante: PLIST_RESERVE = %#x" % int(ris, 0))
sys.argv = [path] + sys.argv[2:]
exec(compile(src, path, "exec"), {"__name__": "__main__", "__file__": path})
