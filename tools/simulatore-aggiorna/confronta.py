#!/usr/bin/env python3
"""Che cosa cambia nel volume di macOS fra due copie di Anathema: confronta.py VECCHIO.tsv NUOVO.tsv (da «anathema-media
fsmanifest»). Solo percorsi, misure e quante volte; niente contenuti."""
import csv
import sys
from collections import Counter

csv.field_size_limit(1 << 24)


def leggi(f):
    with open(f, encoding="utf-8", errors="replace") as r:
        next(r)
        return {c[0]: c[1:] for c in (line.rstrip("\n").split("\t") for line in r) if len(c) >= 5}


a, b = leggi(sys.argv[1]), leggi(sys.argv[2])
MB = 1 << 20


def gruppo(p):
    parti = p.split("/")
    return "/".join(parti[:5 if parti[1:2] == ["System"] else 4])


print(f"voci: {len(a)} e {len(b)}")
cambi = {"tolti": sorted(set(a) - set(b)), "aggiunti": sorted(set(b) - set(a)),
         "contenuto": sorted(p for p in set(a) & set(b) if a[p][0] != b[p][0] or (a[p][0] != "d" and (a[p][2], a[p][3]) != (b[p][2], b[p][3]))),
         "solo permessi": sorted(p for p in set(a) & set(b) if a[p][0] == b[p][0] and a[p][1] != b[p][1] and (a[p][2], a[p][3]) == (b[p][2], b[p][3]))}
for nome, elenco in cambi.items():
    di = b if nome != "tolti" else a
    print(f"\n== {nome}: {len(elenco)}, {sum(int(di[p][2]) for p in elenco) / MB:.0f} MB")
    per, peso = Counter(map(gruppo, elenco)), Counter()
    for p in elenco:
        peso[gruppo(p)] += int(di[p][2])
    for g, n in per.most_common(60):
        print(f"  {n:6} {peso[g] / MB:9.1f} MB  {g}")
    for p in elenco[:400] if len(elenco) <= 400 else sorted(elenco, key=lambda p: -int(di[p][2]))[:60]:
        print(f"    {di[p][0]} {di[p][2]:>11} {p[:200]}")
