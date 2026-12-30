#!/usr/bin/env python3
# Controlla che ogni file del catalogo si scarichi oggi dall'indirizzo scritto, con la dimensione e l'impronta sha256 scritte
# (e la sha512, se il catalogo la scrive: per .NET è quella pubblicata da Microsoft nel suo releases.json).
# Ogni file si scarica in una cartella temporanea, si misura e si cancella subito: non resta niente e non si carica niente.
#   verifica-catalogo.py catalogo.json [--elenca] [--scopri indirizzi.txt] [--esito esito.json] [--rilasci a.json,b.json]
#     --elenca   con bsdtar elenca i nomi dei file dentro i pacchetti (solo i nomi), per controllare le ricette
#     --scopri   per ogni indirizzo del file (uno per riga) scrive dove porta, dimensione e impronta: serve a scrivere il catalogo
#     --rilasci  i releases.json di .NET (builds.dotnet.microsoft.com/dotnet/release-metadata/N.0/releases.json): ogni file
#                del catalogo che compare lì deve avere la sha512 scritta da Microsoft
# Uscita: 0 tutto uguale, 1 qualcosa è diverso o non si scarica.
import hashlib, json, os, subprocess, sys, tempfile, shutil, fnmatch

def scarica(url, cartella):
    dest = os.path.join(cartella, "file")
    r = subprocess.run(["curl", "-fsSL", "--retry", "4", "--retry-delay", "10", "--connect-timeout", "30", "-o", dest,
                        "-w", "%{url_effective}", url], capture_output=True, text=True)
    if r.returncode != 0:
        return None, None, None, f"curl {r.returncode}: {r.stderr.strip()[:200]}"
    h, h5 = hashlib.sha256(), hashlib.sha512()
    with open(dest, "rb") as f:
        for blocco in iter(lambda: f.read(1 << 20), b""):
            h.update(blocco); h5.update(blocco)
    sha512[dest] = h5.hexdigest()
    return dest, os.path.getsize(dest), h.hexdigest(), r.stdout.strip()

sha512 = {}   # file scaricato -> sha512 (per non cambiare quello che torna scarica)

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
            r = {"url": url, "componenti": chi, "nome": f["nome"], "dimensione": dim, "sha256": sha, "sha512": sha512.get(dest), "arriva_da": dove}
            if dest is None:
                r["esito"] = "non si scarica"; errori += 1
            elif sha != f["sha256"] or dim != f.get("dimensione") or ("sha512" in f and sha512[dest] != f["sha512"]):
                r["esito"] = "diverso"; errori += 1
                r["atteso"] = {"sha256": f["sha256"], "dimensione": f.get("dimensione"), "sha512": f.get("sha512")}
            else:
                r["esito"] = "uguale"
            print(f"{r['esito']:15} {f['nome']:48} {dim} {sha} <- {dove}")
            if "sha512" in f: print(f"{'':15} sha512 {'uguale' if sha512.get(dest) == f['sha512'] else 'DIVERSA'}: {sha512.get(dest)}")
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
                print(f"scopri {url}\n   -> {dove}\n   {dim} {sha}\n   sha512 {sha512.get(dest)}")
                if dest and vuoi_elenco:
                    print("   dentro: " + ", ".join(nomi(dest)[:40]))
                esito.append({"scopri": url, "arriva_da": dove, "dimensione": dim, "sha256": sha, "sha512": sha512.get(dest)})
    # le impronte sha512 di .NET scritte nel catalogo devono essere quelle pubblicate da Microsoft
    if "--rilasci" in a:
        pubblicate = {}
        for nome in a[a.index("--rilasci") + 1].split(","):
            for rel in json.load(open(nome, encoding="utf-8")).get("releases", []):
                for parte in ("windowsdesktop", "runtime", "aspnetcore-runtime", "sdk"):
                    for x in (rel.get(parte) or {}).get("files", []):
                        if x.get("url") and x.get("hash"): pubblicate[x["url"]] = x["hash"].lower()
        for url, (f, chi) in file.items():
            if url not in pubblicate: continue
            ok = f.get("sha512") == pubblicate[url]
            print(f"microsoft       {f['nome']:48} sha512 {'come nel releases.json' if ok else 'DIVERSA o mancante nel catalogo'}")
            if not ok: errori += 1
            esito.append({"rilascio": url, "sha512_microsoft": pubblicate[url], "sha512_catalogo": f.get("sha512"), "uguale": ok})
    if esito_file:
        json.dump(esito, open(esito_file, "w"), indent=1)
    print(f"file: {len(file)}, diversi o mancanti: {errori}")
    return 1 if errori else 0

if __name__ == "__main__":
    sys.exit(main())
