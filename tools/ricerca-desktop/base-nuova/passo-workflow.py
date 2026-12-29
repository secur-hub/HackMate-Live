"""I comandi di un passo di chiavetta-completa.yml, così come sono: la prova «corredo-finto» esegue quelli veri.

    passo-workflow.py WORKFLOW «inizio del nome del passo»
"""
import sys

import yaml

with open(sys.argv[1], encoding="utf-8") as f:
    passi = [p for lavoro in yaml.safe_load(f)["jobs"].values() for p in lavoro["steps"]]
trovati = [p["run"] for p in passi if p.get("name", "").startswith(sys.argv[2])]
if len(trovati) != 1:
    sys.exit(f"«{sys.argv[2]}»: {len(trovati)} passi invece di uno")
if "${{" in trovati[0]:
    sys.exit(f"«{sys.argv[2]}»: c'è un'espressione di GitHub nei comandi, qui non vale")
print(trovati[0])
