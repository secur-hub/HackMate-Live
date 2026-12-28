"""tabella.py NOME=righe.txt[,altro.txt] ...    una riga per prova: esito per computer e per 64/32 bit, codice e funzione.

SI = riuscita tutte le volte, NO = fallita tutte le volte, ? = una volta sì e una no, - = non arrivata. Prima quelle con un NO.
"""
import sys
nomi, dati, info = [], {}, {}
for a in sys.argv[1:]:
    nome, files = a.split("=", 1); nomi.append(nome)
    for f in files.split(","):
        for r in open(f, encoding="utf-8", errors="replace"):
            c = r.rstrip("\n").split("|")
            if len(c) < 8 or c[3] != "ESITO": continue
            bit, _, motore, _, prova, e, codice, funzione = c[:8]; k = (motore, prova)
            dati.setdefault(k, {}).setdefault((nome, bit), []).append(e)
            if e == "NO" or k not in info or info[k][3] != "NO": info[k] = (codice, funzione, "|".join(c[8:])[:90], e)
def voto(v): return "-" if not v else v[0] if len(set(v)) == 1 else "?"
col = [(n, b) for n in nomi for b in ("64", "32")]
righe = [(k, [voto(d.get(c)) for c in col]) for k, d in dati.items()]
print("motore | prova | " + " | ".join(f"{n} {b}" for n, b in col) + " | codice | funzione | particolari")
for k, v in sorted(righe, key=lambda x: (not set(x[1]) & {"NO", "?"}, 0)):
    print(" | ".join([*k, *v, *info[k][:3]]))
for i, c in enumerate(col): print(c[0], c[1], "bit:", {x: sum(v[i] == x for _, v in righe) for x in ("SI", "NO", "?", "-")})
