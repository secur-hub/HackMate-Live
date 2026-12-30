#!/usr/bin/env python3
# Controlli di catalogo.json senza rete: campi, indirizzi https di Microsoft, impronte, dipendenze, passi.
# E che nella cartella dei componenti non ci sia niente di Microsoft: solo testo nostro, indirizzi e impronte.
#   prova-catalogo.py [catalogo.json]
import json, os, re, sys
from urllib.parse import urlparse

QUI = os.path.dirname(os.path.abspath(__file__)); K = os.path.dirname(QUI)
cat = json.load(open(sys.argv[1] if len(sys.argv) > 1 else os.path.join(K, "catalogo.json"), encoding="utf-8"))
errori = []
def no(s): errori.append(s)

MICROSOFT = {"download.microsoft.com", "download.visualstudio.microsoft.com", "download.windowsupdate.com",
             "catalog.s.download.windowsupdate.com", "builds.dotnet.microsoft.com", "api.nuget.org", "globalcdn.nuget.org"}
VERBI = {"override": ["modo", "dll"], "togli_finti": ["dll", "dove"], "esegui": ["file", "argomenti", "codici_ok"], "msi": ["file", "argomenti", "codici_ok"],
         "estrai_cab": ["file", "cab", "membri", "dove"], "estrai_file": ["file", "membro", "come", "dove"], "estrai_tmp": ["file", "membri"],
         "copia_tmp": ["da", "come", "dove"], "caratteri": ["file", "registra"], "reg": ["chiave", "nome", "tipo", "dato"],
         "regsvr32": ["dove", "dll"], "togli_mono": [], "winver": ["versione"], "winver_ripristina": [], "segna": ["file"]}
WINVER = {"winxp", "win7", "win8", "win81", "win10", "win11"}
C = cat["componenti"]
for id, c in C.items():
    if not re.fullmatch(r"[a-z0-9_]+", id): no(f"{id}: id con caratteri strani")
    for k in ("nome", "descrizione", "categoria", "architetture", "licenza", "dipendenze", "conflitti", "file", "passi", "riconosci", "segni_installato"):
        if k not in c: no(f"{id}: manca {k}")
    if not c.get("descrizione", {}).get("it") or not c.get("descrizione", {}).get("en"): no(f"{id}: manca la descrizione in italiano o in inglese")
    if not set(c.get("architetture", [])) <= {"32", "64"} or not c.get("architetture"): no(f"{id}: architetture sbagliate")
    if not c["licenza"].get("url", "").startswith("https://"): no(f"{id}: la licenza non ha un indirizzo https")
    if c.get("versione_windows") not in (None, *WINVER): no(f"{id}: versione di Windows sconosciuta")
    nomi = set()
    for f in c["file"]:
        u = urlparse(f["url"])
        if u.scheme != "https": no(f"{id}/{f['nome']}: indirizzo non https")
        if u.hostname == "aka.ms": no(f"{id}/{f['nome']}: aka.ms va risolto all'indirizzo del file (url_breve può restare)")
        if u.hostname not in MICROSOFT and c.get("ufficiale", True): no(f"{id}/{f['nome']}: {u.hostname} non è un server di Microsoft")
        if not c.get("ufficiale", True) and not c.get("motivo_non_ufficiale"): no(f"{id}: non ufficiale senza motivo")
        if not re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) or set(f["sha256"]) == {"0"}: no(f"{id}/{f['nome']}: sha256 mancante o sbagliato")
        if "sha512" in f and not re.fullmatch(r"[0-9a-f]{128}", f["sha512"]): no(f"{id}/{f['nome']}: sha512 sbagliata")
        if not isinstance(f.get("dimensione"), int) or f["dimensione"] <= 0: no(f"{id}/{f['nome']}: dimensione mancante")
        if f.get("arch") not in ("32", "64", "32+64"): no(f"{id}/{f['nome']}: arch sbagliata")
        if not re.fullmatch(r"[A-Za-z0-9._+-]+", f["nome"]): no(f"{id}/{f['nome']}: nome di file strano")
        nomi.add(f["nome"])
    for d in c["dipendenze"]:
        if d not in C: no(f"{id}: dipende da {d}, che non c'è")
    for p in c["passi"]:
        v = p.get("fai")
        if v not in VERBI: no(f"{id}: passo sconosciuto {v}"); continue
        for k in VERBI[v]:
            if k not in p: no(f"{id}: al passo {v} manca {k}")
        fn = p.get("file")
        if fn and v != "segna" and not fn.startswith("tmp:") and fn not in nomi: no(f"{id}: il passo {v} usa {fn}, che non è fra i file")
        if p.get("dove") and not set([p["dove"]] if isinstance(p["dove"], str) else p["dove"]) <= {"32", "64"}: no(f"{id}: dove sbagliato")
        if v == "winver" and p["versione"] not in WINVER: no(f"{id}: winver {p['versione']}")
    if any(p["fai"] == "winver" for p in c["passi"]) and c["passi"][-1]["fai"] != "winver_ripristina": no(f"{id}: cambia la versione di Windows e non la rimette")
    if not c["segni_installato"]: no(f"{id}: nessun segno per sapere se c'è")
    for d in c["riconosci"].get("dll", []):
        if d != d.lower() or not d.endswith(".dll"): no(f"{id}: dll da riconoscere scritta male: {d}")
# niente cerchi nelle dipendenze
def giro(id, catena):
    if id in catena: no("dipendenze in cerchio: " + " > ".join(catena + [id])); return
    for d in C[id]["dipendenze"]: giro(d, catena + [id])
for id in C: giro(id, [])
for g, v in cat["gruppi"].items():
    for id in v["componenti"]:
        if id not in C: no(f"gruppo {g}: {id} non c'è")
for a, id in cat.get("alias", {}).items():
    if id not in C or a in C: no(f"alias {a} sbagliato")
# quello che è stato chiesto
for id in ("vcrun2005", "vcrun2008", "vcrun2010", "vcrun2012", "vcrun2013", "vcrun2022", "dotnet40", "dotnet48", "dotnetdesktop6", "dotnetdesktop8", "dotnetdesktop10",
           "d3dx9", "d3dcompiler_43", "d3dcompiler_47", "xact", "d3dx10", "d3dx11", "corefonts", "msxml3", "msxml6", "vb6run"):
    if id not in C: no(f"manca il componente {id}")
for dll, id in (("msvcp140.dll", "vcrun2022"), ("vcruntime140.dll", "vcrun2022"), ("d3dx9_43.dll", "d3dx9"), ("mscoree.dll", "dotnet48"),
                ("hostfxr.dll", "dotnetdesktop8"), ("hostfxr.dll", "dotnetdesktop10"), ("msvbvm60.dll", "vb6run"), ("xaudio2_7.dll", "xact"), ("d3dcompiler_47.dll", "d3dcompiler_47")):
    if dll not in C.get(id, {}).get("riconosci", {}).get("dll", []): no(f"{id} non si riconosce da {dll}")
if set(cat["gruppi"]["essenziali"]["componenti"]) != {"vcrun2005", "vcrun2008", "vcrun2010", "vcrun2012", "vcrun2013", "vcrun2022", "d3dx9", "d3dcompiler_47", "corefonts"}:
    no("il gruppo essenziali non è quello chiesto")
if not {"dotnet48", "dotnetdesktop8", "dotnetdesktop10"} <= set(cat["gruppi"]["dotnet"]["componenti"]): no("il gruppo dotnet non ha dotnet48, dotnetdesktop8 e dotnetdesktop10")
if any("sha512" not in f for f in C.get("dotnetdesktop10", {}).get("file", [])): no("dotnetdesktop10 senza la sha512 di Microsoft")
if "wine-mono" not in C["dotnet48"]["conflitti"] or not any(p["fai"] == "togli_mono" for p in C["dotnet48"]["passi"]): no("dotnet48 deve togliere Wine Mono")

# niente di Microsoft nella cartella: solo file di testo nostri, nessun programma, libreria, pacchetto o carattere
for radice, _, fs in os.walk(K):
    for n in fs:
        p = os.path.join(radice, n)
        if re.search(r"\.(dll|exe|cab|msi|msu|ttf|ttc|otf|nupkg|zip|ocx|sys|dl_)$", n, re.I): no(f"file vietato: {p}")
        b = open(p, "rb").read()
        if b[:2] == b"MZ": no(f"programma di Windows: {p}")
        try: t = b.decode("utf-8")
        except UnicodeDecodeError: no(f"non è testo: {p}"); continue
        if re.search(r"[A-Za-z0-9+/]{200,}", t): no(f"blocco lungo di dati (base64?) in {p}")

print(f"{len(C)} componenti, {sum(len(c['file']) for c in C.values())} file, {len(cat['gruppi'])} gruppi")
for e in errori: print("NO  ", e)
print("tutto a posto" if not errori else f"{len(errori)} problemi")
sys.exit(1 if errori else 0)
