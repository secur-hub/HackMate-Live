# Processore usato dai processi di Wine a riposo: due fotografie di «ps -axo pid=,time=,command=» a distanza nota.
#   python3 riposo.py PRIMA.txt DOPO.txt SECONDI   ->  una riga con i secondi di processore per processo e il totale
import re, sys
def leggi(f):
    d = {}
    for r in open(f, errors="replace"):
        m = re.match(r"\s*(\d+)\s+(?:(\d+)-)?(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)\s+(.*)", r)
        if not m: continue
        pid, gg, hh, mm, ss, cmd = m.groups()
        if not re.search(r"wineserver|C:\\windows|\.exe", cmd, re.I): continue
        t = int(gg or 0) * 86400 + int(hh or 0) * 3600 + int(mm) * 60 + float(ss)
        n = re.search(r"([^\\/ ]+\.exe)", cmd, re.I); d[pid] = (t, n.group(1).lower() if n else "wineserver")
    return d
a, b, s = leggi(sys.argv[1]), leggi(sys.argv[2]), float(sys.argv[3])
per = {}
for pid, (t, n) in b.items():
    per[n] = per.get(n, 0) + t - (a[pid][0] if pid in a else 0)
tot = sum(per.values())
print(f"{tot:.2f} s di processore in {s:.0f} s ({100 * tot / s:.1f}%): " + ", ".join(f"{n} {v:.2f}" for n, v in sorted(per.items(), key=lambda x: -x[1]) if v >= 0.005))
