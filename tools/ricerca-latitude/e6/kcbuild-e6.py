"""Lancia tools/kcbuild.py di Anathema così com'è (come tools/ricerca-amd/kcbuild-tutti.py), con due differenze fatte
in memoria (il file non si tocca):
- l'elenco UNRESOLVED è intero (kcbuild ne stampa solo i primi 40);
- con HML_E6_ARGOMENTI=FILE gli argomenti della chiamata si salvano in FILE (JSON), così e6-analisi.py può rifare lo
  stesso collegamento del passo 70 con altre radici (gruppi di kext in più).
  kcbuild-e6.py KCBUILD.PY ARGOMENTI_DI_KCBUILD...
"""
import json, os, sys

path = sys.argv[1]
src = open(path).read()
a, b = "sorted(missing.items())[:40]", "sorted(missing.items())"
if src.count(a) != 1:
    sys.exit("kcbuild.py diverso dal previsto: elenco UNRESOLVED non trovato")
src = src.replace(a, b)
dove = os.environ.get("HML_E6_ARGOMENTI")
if dove:
    json.dump({"kcbuild": os.path.abspath(path), "argomenti": sys.argv[2:]}, open(dove, "w"), indent=1)
sys.argv = [path] + sys.argv[2:]
exec(compile(src, path, "exec"), {"__name__": "__main__", "__file__": path})
