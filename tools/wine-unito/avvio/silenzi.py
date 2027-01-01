#!/usr/bin/env python3
"""I silenzi di una traccia di Wine (+timestamp,+pid,+process,+loaddll,+server): dove nessun processo scrive niente per più di
SOGLIA secondi, con le ultime righe prima e le prime dopo (anche quelle di wineserver, che non hanno l'ora). Lo stesso metodo di
tools/arrack-velocita/avvio.sh.   silenzi.py TRACCIA [SOGLIA]
Alla fine: quanti processi, quante librerie, quante richieste a wineserver e quali le più frequenti."""
import re, sys, collections
f = sys.argv[1]; soglia = float(sys.argv[2]) if len(sys.argv) > 2 else 0.3
ora = re.compile(rb'^\s*(\d+\.\d+):'); req = re.compile(rb'^([0-9a-f]{4}): ([a-z_0-9]+)\(')
prima = collections.deque(maxlen=12); u = t0 = None; n = dopo = 0; richieste = collections.Counter(); silenzi = []
processi = set(); librerie = 0
for l in open(f, 'rb'):
    s = l.decode('latin1').rstrip()[:200]
    m = ora.match(l); r = req.match(l)
    if r: richieste[r.group(2).decode()] += 1
    if b'Loaded L"' in l: librerie += 1
    p = re.match(rb'^\s*\d+\.\d+:([0-9a-f]{4}):', l)
    if p: processi.add(p.group(1))
    if m:
        t = float(m.group(1)); t0 = t0 if t0 is not None else t
        if u is not None and t - u > soglia:
            silenzi.append(t - u)
            if n < 12:
                n += 1; print(f"-- silenzio di {t-u:.2f} s a {u-t0:.2f} s"); [print("  " + x) for x in prima]; print("  ...."); dopo = 5
        u = t; s = f"{t - t0:7.3f} " + s
    if dopo and m: print("  " + s); dopo -= 1
    prima.append(s)
if t0 is not None:
    print(f"-- in tutto {u - t0:.2f} s di traccia, {len(processi)} processi, {librerie} librerie caricate, {sum(richieste.values())} richieste a wineserver,"
          f" silenzi sopra {soglia} s: {len(silenzi)} per {sum(silenzi):.2f} s")
    print("   richieste più frequenti: " + ', '.join(f"{k} {v}" for k, v in richieste.most_common(15)))
