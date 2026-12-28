#!/usr/bin/env python3
"""dati.py CARTELLA_REGISTRI > dati.json: i file mis-GIRO-MOTORE.txt scritti da utente.sh, nel formato di banco.py."""
import glob, json, os, re, sys
d = {}
for f in sorted(glob.glob(sys.argv[1] + "/**/mis-*.txt", recursive=True)):
    g, m = re.match(r"mis-(\d+)-(\w+)\.txt", os.path.basename(f)).groups()
    d.setdefault(m, {})[int(g)] = {r[1]: float(r[2]) for r in re.finditer(r"^MIS (\S+) ([\d.]+)", open(f, errors="replace").read(), re.M)}
giri = sorted(set.intersection(*(set(v) for v in d.values()))) if d else []
json.dump({m: [d[m][g] for g in giri] for m in ("originale", "arrack", "nostro") if m in d}, sys.stdout)
