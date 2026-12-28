#!/usr/bin/env python3
"""Confronta più motori Wine sullo stesso computer, a turno: A B C ... poi al contrario, così il rumore tocca tutti.

  banco.py misura CARTELLA --exe misure.exe --prefisso PRONTO --giri 7 nome=cartella_wine [nome=...]  > dati.json
  banco.py tabella dati.json [altri.json] --base arrack [--tutte]

Ogni misura è il tempo di un'operazione: più basso è meglio. Il guadagno si calcola giro per giro contro la base
dello stesso giro. «Chiaro» = la mediana migliora almeno del 5%, migliorano almeno 6 giri su 7 e i quarti stanno dalla stessa parte.
"""
import argparse, json, os, re, shutil, statistics as st, subprocess, sys, time

AMB = dict(WINEDEBUG="-all", WINEMSYNC="1", WINEDLLOVERRIDES="winemenubuilder.exe=d;mscoree,mshtml=")

def ambiente(pfx): return {**os.environ, **AMB, "WINEPREFIX": pfx}

def spegni(w, pfx):
    for o in ("-k", "-w"):
        try: subprocess.run([w + "/bin/wineserver", o], env=ambiente(pfx), timeout=30, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except subprocess.TimeoutExpired: pass

def lancia(w, pfx, *arg, tempo=180):
    t = time.perf_counter()
    try: r = subprocess.run([w + "/bin/wine", *arg], env=ambiente(pfx), timeout=tempo, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except subprocess.TimeoutExpired: return None, ""
    return (time.perf_counter() - t) * 1e9 if r.returncode == 0 else None, r.stdout.decode("utf-8", "replace")

def misura(a):
    motori = dict(x.split("=", 1) for x in a.motori); dati = {n: [] for n in motori}
    for n in motori:
        shutil.rmtree(f"{a.cartella}/pfx-{n}", ignore_errors=True)
        subprocess.run(["cp", "-cR", a.prefisso, f"{a.cartella}/pfx-{n}"], check=True)
    for giro in range(-1, a.giri):            # il giro -1 riempie le memorie del Mac e non conta
        ordine = list(motori) if giro % 2 else list(motori)[::-1]
        for n in ordine:
            w, pfx, m = motori[n], f"{a.cartella}/pfx-{n}", {}
            spegni(w, pfx)
            m["avvio-a-freddo"], _ = lancia(w, pfx, "cmd", "/c", "ver")
            if giro < 0: lancia(w, pfx, a.exe, "sistema"); spegni(w, pfx); continue
            tieni = subprocess.Popen([w + "/bin/wine", a.exe, "tieni", "300"], env=ambiente(pfx), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            tieni.stdout.readline(); time.sleep(1)
            v = [lancia(w, pfx, "cmd", "/c", "ver")[0] for _ in range(5)]
            v = [x for x in v if x]; m["avvio-a-caldo"] = st.median(v) if v else None
            _, testo = lancia(w, pfx, a.exe, *a.gruppi)
            for r in re.finditer(r"^MIS (\S+) ([\d.]+)", testo, re.M): m[r[1]] = float(r[2])
            if "MISURE FINITE" not in testo: print(f"::warning::{n}, giro {giro}: misure non finite, ultima riga: {testo.strip().splitlines()[-1:]}", file=sys.stderr)
            spegni(w, pfx); tieni.wait(timeout=30); dati[n].append(m)
        print(f"giro {giro} fatto alle {time.strftime('%H:%M:%S')}", file=sys.stderr, flush=True)
    json.dump(dati, sys.stdout)

def umano(ns): return f"{ns:.0f} ns" if ns < 1e4 else f"{ns/1e3:.1f} µs" if ns < 1e7 else f"{ns/1e6:.1f} ms" if ns < 1e10 else f"{ns/1e9:.2f} s"

def tabella(a):
    dati = {}
    for f in a.file:
        for n, g in json.load(open(f)).items(): dati.setdefault(n, []).extend(g)
    base = dati[a.base]; nomi = list(dict.fromkeys(k for g in base for k in g))
    print(f"{'misura':26} {'base ' + a.base:>12}" + "".join(f" {n[:17]:>17}" for n in dati if n != a.base))
    riass = {n: [] for n in dati}
    for k in nomi:
        b = [g.get(k) for g in base]; vb = [x for x in b if x]
        if not vb: continue
        r = f"{k:26} {umano(st.median(vb)):>12}"
        for n, giri in dati.items():
            if n == a.base: continue
            rap = [y[k] / x for x, y in zip(b, giri) if x and y.get(k)]
            if len(rap) < 3: r += f" {'—':>17}"; continue
            q = st.quantiles(rap, n=4); med = st.median(rap); meglio = sum(x < 1 for x in rap); peggio = sum(x > 1 for x in rap); soglia = len(rap) * 6 / 7 - .01
            segno = "+" if med <= .95 and meglio >= soglia and q[2] < 1 else "-" if med >= 1.05 and peggio >= soglia and q[0] > 1 else " "
            r += f" {segno}x{1/med:5.2f} {1/q[2]:4.2f}-{1/q[0]:4.2f}"[:18].rjust(18); riass[n].append(segno)
        print(r)
    print("\nx2.00 = due volte più veloce della base (mediana dei giri, poi i quarti); + guadagno chiaro, - perdita chiara")
    for n, s in riass.items():
        if n != a.base: print(f"  {n}: {s.count('+')} guadagni chiari, {s.count('-')} perdite chiare, {s.count(' ')} nel rumore")
    if a.tutte:
        print("\nmisura | motore | mediana | minimo | massimo | dispersione (quarti su mediana) | giri")
        for k in nomi:
            for n, giri in dati.items():
                v = sorted(g[k] for g in giri if g.get(k))
                if len(v) > 2: q = st.quantiles(v, n=4); print(f"{k} | {n} | {umano(st.median(v))} | {umano(v[0])} | {umano(v[-1])} | {100*(q[2]-q[0])/st.median(v):.0f}% | {len(v)}")

p = argparse.ArgumentParser(); s = p.add_subparsers(dest="c", required=True)
m = s.add_parser("misura"); m.add_argument("cartella"); m.add_argument("motori", nargs="+"); m.add_argument("--exe", required=True); m.add_argument("--prefisso", required=True); m.add_argument("--giri", type=int, default=7); m.add_argument("--gruppi", nargs="*", default=[])
t = s.add_parser("tabella"); t.add_argument("file", nargs="+"); t.add_argument("--base", default="arrack"); t.add_argument("--tutte", action="store_true")
a = p.parse_args(); {"misura": misura, "tabella": tabella}[a.c](a)
