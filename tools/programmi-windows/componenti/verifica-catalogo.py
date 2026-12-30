#!/usr/bin/env python3
# Controlla che ogni file del catalogo si scarichi oggi dall'indirizzo scritto, con la dimensione e l'impronta sha256 scritte.
# Ogni file si scarica in una cartella temporanea, si misura e si cancella subito: non resta niente e non si carica niente.
#   verifica-catalogo.py catalogo.json [--elenca] [--scopri indirizzi.txt] [--esito esito.json]
#     --elenca   con bsdtar elenca i nomi dei file dentro i pacchetti (solo i nomi), per controllare le ricette
#     --scopri   per ogni indirizzo del file (uno per riga) scrive dove porta, dimensione e impronta: serve a scrivere il catalogo
# Uscita: 0 tutto uguale, 1 qualcosa è diverso o non si scarica.
import hashlib, json, os, subprocess, sys, tempfile, shutil, fnmatch

def scarica(url, cartella):
    dest = os.path.join(cartella, "file")
    r = subprocess.run(["curl", "-fsSL", "--retry", "4", "--retry-delay", "10", "--connect-timeout", "30", "-o", dest,
                        "-w", "%{url_effective}", url], capture_output=True, text=True)
    if r.returncode != 0:
        return None, None, None, f"curl {r.returncode}: {r.stderr.strip()[:200]}"
    h = hashlib.sha256()
    with open(dest, "rb") as f:
        for blocco in iter(lambda: f.read(1 << 20), b""):
            h.update(blocco)
    return dest, os.path.getsize(dest), h.hexdigest(), r.stdout.strip()

def nomi(percorso, filtro=None):
    if not shutil.which("bsdtar"):
        return ["(bsdtar non c'è)"]
    r = subprocess.run(["bsdtar", "-tf", percorso], capture_output=True, text=True)
    if r.returncode != 0:
        return [f"(bsdtar non lo legge: {r.stderr.strip()[:160]})"]
    n = r.stdout.split("\n")
    return [x for x in n if x and (filtro is None or fnmatch.fnmatch(x.lower(), filtro))]

def elenca(percorso, nome, comp):
    tutti = nomi(percorso)
    print(f"    dentro {nome}: {len(tutti)} nomi; i primi: {', '.join(tutti[:12])}")
    # le ricette che estraggono pacchetti dentro il pacchetto: si guarda dentro i primi che servono
    for c in comp:
        for p in c.get("passi", []):
            if p.get("fai") == "estrai_cab" and p.get("file") == nome:
                trovati = [x for x in tutti if fnmatch.fnmatch(x.lower(), p["cab"].lower())]
                print(f"    {p['cab']}: {', '.join(trovati) or 'NIENTE'}")
                if trovati:
                    with tempfile.TemporaryDirectory() as t:
                        subprocess.run(["bsdtar", "-xf", percorso, "-C", t, trovati[0]], capture_output=True)
                        dentro = nomi(os.path.join(t, trovati[0]))
                        ok = [x for x in dentro if any(fnmatch.fnmatch(x.lower(), m.lower()) for m in p["membri"])]
                        print(f"      in {trovati[0]}: {', '.join(dentro)} -> presi: {', '.join(ok) or 'NIENTE'}")
            if p.get("fai") in ("estrai_file", "estrai_tmp") and p.get("file") == nome:
                voluti = [p["membro"]] if "membro" in p else p["membri"]
                for v in voluti:
                    print(f"    {v}: {'c è' if any(x.lower() == v.lower() for x in tutti) else 'NON TROVATO'}")

def main():
    a = sys.argv[1:]
    catalogo = json.load(open(a[0], encoding="utf-8"))
    vuoi_elenco = "--elenca" in a
    esito_file = a[a.index("--esito") + 1] if "--esito" in a else None
    file = {}
    for cid, c in catalogo["componenti"].items():
        for f in c["file"]:
            file.setdefault(f["url"], (f, []))[1].append(cid)
    esito, errori = [], 0
    for url, (f, chi) in file.items():
        with tempfile.TemporaryDirectory() as t:
            dest, dim, sha, dove = scarica(url, t)
            r = {"url": url, "componenti": chi, "nome": f["nome"], "dimensione": dim, "sha256": sha, "arriva_da": dove}
            if dest is None:
                r["esito"] = "non si scarica"; errori += 1
            elif sha != f["sha256"] or dim != f.get("dimensione"):
                r["esito"] = "diverso"; errori += 1
                r["atteso"] = {"sha256": f["sha256"], "dimensione": f.get("dimensione")}
            else:
                r["esito"] = "uguale"
            print(f"{r['esito']:15} {f['nome']:48} {dim} {sha} <- {dove}")
            if dest and vuoi_elenco:
                elenca(dest, f["nome"], [catalogo["componenti"][x] for x in chi])
            esito.append(r)
    # le pagine delle licenze devono aprirsi
    for cid, c in catalogo["componenti"].items():
        u = c["licenza"]["url"]
        r = subprocess.run(["curl", "-sL", "-o", "/dev/null", "-w", "%{http_code}", "--retry", "2", "--max-time", "60", "-A", "Mozilla/5.0", u], capture_output=True, text=True)
        print(f"licenza {cid:16} {r.stdout} {u}")
        esito.append({"licenza": cid, "url": u, "http": r.stdout})
    if "--scopri" in a:
        for url in open(a[a.index("--scopri") + 1]).read().split():
            with tempfile.TemporaryDirectory() as t:
                dest, dim, sha, dove = scarica(url, t)
                print(f"scopri {url}\n   -> {dove}\n   {dim} {sha}")
                if dest and vuoi_elenco:
                    print("   dentro: " + ", ".join(nomi(dest)[:40]))
                esito.append({"scopri": url, "arriva_da": dove, "dimensione": dim, "sha256": sha})
    if esito_file:
        json.dump(esito, open(esito_file, "w"), indent=1)
    print(f"file: {len(file)}, diversi o mancanti: {errori}")
    return 1 if errori else 0

if __name__ == "__main__":
    sys.exit(main())
