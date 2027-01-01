# Riassunto dei tempi di misura.sh: mediana, minimo e massimo per fase, programma e scenario, e il confronto fra «prima» e «dopo».
#   python3 riassunto.py tempi.tsv riassunto.md
import csv, statistics, sys
righe = list(csv.DictReader(open(sys.argv[1]), delimiter="\t"))
g = {}
for r in righe:
    try: v = int(r["finestra_ms"])
    except ValueError: v = None
    g.setdefault((r["programma"], r["scenario"]), {}).setdefault(r["fase"], []).append(v)
fasi = [f for f in ["prima", "dopo", "dopo-spento"] if any(f in d for d in g.values())]
def m(l):
    b = [x for x in l if x is not None]
    if not b: return "niente"
    s = f"{statistics.median(b) / 1000:.2f}"
    return s + (f" ({min(b) / 1000:.2f}–{max(b) / 1000:.2f})" if len(b) > 1 else "") + (f", {len(l) - len(b)} senza finestra" if len(b) < len(l) else "")
o = ["### Avvio dei programmi: secondi alla prima finestra (mediana, minimo–massimo)", "", "| programma | scenario | " + " | ".join(fasi) + " | dopo/prima |", "|---" * (len(fasi) + 3) + "|"]
for (p, s), d in sorted(g.items()):
    a = [x for x in d.get("prima", []) if x is not None]; b = [x for x in d.get("dopo", []) if x is not None]
    q = f"{statistics.median(b) / statistics.median(a):.2f}" if a and b else "-"
    o.append(f"| {p} | {s} | " + " | ".join(m(d[f]) if f in d else "-" for f in fasi) + f" | {q} |")
open(sys.argv[2], "w").write("\n".join(o) + "\n"); print("\n".join(o))
