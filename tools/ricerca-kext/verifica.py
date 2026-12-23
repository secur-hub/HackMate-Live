#!/usr/bin/env python3
"""Verifica le fonti di fonti.json: scarica ogni file in una cartella temporanea, controlla che sia uno zip valido,
elenca i .kext che contiene con identificativo, versione, librerie richieste e architetture, calcola lo sha256; poi
chiede a GitHub lo stato dei repository (esiste, archiviato, ultima release e file allegati). Rapporto solo testo.

    verifica.py fonti.json [--salva CARTELLA]   (con GH_TOKEN per l'API di GitHub)

Con --salva, ogni zip valido che contiene almeno un .kext non di Apple viene copiato in CARTELLA; con
--salva-apple CARTELLA2 quelli che contengono solo driver di Apple vanno in CARTELLA2, che il workflow cifra. Le voci "wayback"
cercano nell'Internet Archive le copie degli zip che RehabMan pubblicava su Bitbucket (oggi cancellati).
"""
import hashlib
import re
import io
import json
import os
import plistlib
import sys
import urllib.error
import urllib.request
import zipfile


def get(url, api=False, tentativi=3):
    import time
    for n in range(tentativi):
        try:
            return _get(url, api)
        except urllib.error.HTTPError as e:
            if e.code not in (502, 503, 504, 429) or n == tentativi - 1:
                raise
            time.sleep(10 * (n + 1))


def _get(url, api=False):
    h = {"User-Agent": "hml-verifica-kext"}
    if api:
        h["Accept"] = "application/vnd.github+json"
        if os.environ.get("GH_TOKEN"):
            h["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=60) as r:
        return r.status, r.geturl(), r.read()


def archi(dati):
    """Architetture di un eseguibile Mach-O (sottile o universale)."""
    nomi = {0x01000007: "x86_64", 0x0100000C: "arm64", 7: "i386"}
    if len(dati) < 8:
        return "vuoto"
    m = int.from_bytes(dati[:4], "big")
    if m in (0xCAFEBABE, 0xCAFEBABF):
        n = int.from_bytes(dati[4:8], "big")
        passo = 20 if m == 0xCAFEBABE else 32
        return "+".join(nomi.get(int.from_bytes(dati[8 + i * passo:12 + i * passo], "big"), "?") for i in range(n))
    if int.from_bytes(dati[:4], "little") in (0xFEEDFACF, 0xFEEDFACE):
        return nomi.get(int.from_bytes(dati[4:8], "little"), "?")
    return "non Mach-O"


def esamina_zip(dati):
    """Stampa i .kext dello zip; restituisce (ce n'è uno non di Apple, ce n'è uno di Apple)."""
    z = zipfile.ZipFile(io.BytesIO(dati))
    rotto = z.testzip()
    print(f"    zip valido: {'sì' if rotto is None else 'NO (' + rotto + ')'}; voci: {len(z.namelist())}")
    plists = [n for n in z.namelist() if n.endswith(".kext/Contents/Info.plist") and "__MACOSX" not in n]
    if not plists:
        print("    nessun .kext dentro")
    buoni = apple = False
    for p in plists:
        radice = p[: -len("Contents/Info.plist")]
        try:
            info = plistlib.loads(z.read(p))
        except Exception as e:  # noqa: BLE001
            print(f"    {radice}: Info.plist illeggibile ({e})")
            continue
        exe = info.get("CFBundleExecutable")
        arch = "senza eseguibile (injector)"
        if exe and radice + "Contents/MacOS/" + exe in z.namelist():
            arch = archi(z.read(radice + "Contents/MacOS/" + exe))
        if str(info.get("CFBundleIdentifier", "")).startswith("com.apple."):
            print(f"    {radice}: driver di Apple (versione {info.get('CFBundleShortVersionString')}), solo nel pacchetto cifrato")
            apple = True
            continue
        buoni = True
        libs = ", ".join(sorted(k for k in info.get("OSBundleLibraries", {}) if not k.startswith("com.apple.kpi")))
        print(f"    {radice}  id={info.get('CFBundleIdentifier')}  versione={info.get('CFBundleShortVersionString') or info.get('CFBundleVersion')}"
              f"  eseguibile={arch}" + (f"  richiede={libs}" if libs else ""))
    return buoni, apple


SALVA = None
SALVA_APPLE = None


def prova_file(etichetta, url, nome_salvato):
    try:
        st, finale, dati = get(url)
    except urllib.error.HTTPError as e:
        print(f"    HTTP {e.code}: NON scaricabile")
        return False
    except Exception as e:  # noqa: BLE001
        print(f"    errore: {e}")
        return False
    print(f"    HTTP {st}, {len(dati)} byte, sha256 {hashlib.sha256(dati).hexdigest()}")
    if not dati.startswith(b"PK"):
        tipo = "una pagina web (serve l'accesso al sito?)" if b"<html" in dati[:2000].lower() else repr(dati[:20])
        print(f"    NON è uno zip: {tipo}")
        return False
    try:
        buoni, apple = esamina_zip(dati)
        if not (buoni or apple):
            # Zip dentro lo zip (per esempio gli Artifacts.zip di ChefKiss): si guardano anche quelli.
            z = zipfile.ZipFile(io.BytesIO(dati))
            for interno in [n for n in z.namelist() if n.lower().endswith(".zip")]:
                print(f"    zip interno: {interno}")
                b2, a2 = esamina_zip(z.read(interno))
                buoni, apple = buoni or b2, apple or a2
    except zipfile.BadZipFile as e:
        print(f"    zip rotto: {e}")
        return False
    if buoni and SALVA:
        os.makedirs(SALVA, exist_ok=True)
        with open(os.path.join(SALVA, nome_salvato), "wb") as f:
            f.write(dati)
        print(f"    salvato come {nome_salvato}")
    elif apple and SALVA_APPLE:
        os.makedirs(SALVA_APPLE, exist_ok=True)
        with open(os.path.join(SALVA_APPLE, nome_salvato), "wb") as f:
            f.write(dati)
        print(f"    salvato (Apple, da cifrare) come {nome_salvato}")
    return buoni or apple


def wayback(voce):
    """Le copie degli zip di una pagina Downloads di Bitbucket nell'Internet Archive: per ogni nome di file la cattura
    più recente che dà un file vero."""
    progetto = voce["bitbucket"]
    cdx = ("https://web.archive.org/cdx/search/cdx?output=json&collapse=digest&url="
           + urllib.request.quote(f"bitbucket.org/{progetto}/downloads/*"))
    try:
        _, _, d = get(cdx)
        righe = json.loads(d or b"[]")
    except Exception as e:  # noqa: BLE001
        print(f"    indice dell'Internet Archive non raggiungibile: {e}")
        return
    righe = [dict(zip(righe[0], r)) for r in righe[1:]] if righe else []
    zip_ = {}
    for r in righe:
        orig = r["original"].split("?")[0]
        if orig.lower().endswith(".zip"):
            zip_.setdefault(orig.rsplit("/", 1)[-1], []).append(r)
    if not zip_:
        print(f"    nessuno zip catturato ({len(righe)} catture della pagina)")
        return
    nomi = sorted(zip_, key=lambda n: re.sub(r"\D", "", n), reverse=True)
    print(f"    zip catturati: {len(nomi)} (" + ", ".join(nomi[:6]) + (" ..." if len(nomi) > 6 else "") + ")")
    for nome in nomi[:2]:
        for r in sorted(zip_[nome], key=lambda r: r["timestamp"], reverse=True)[:3]:
            url = f"https://web.archive.org/web/{r['timestamp']}id_/{r['original']}"
            print(f"\n  {voce['kext']}: {nome} (cattura {r['timestamp'][:8]}, stato {r['statuscode']})\n    {url}")
            if prova_file(voce["kext"], url, "wayback-" + nome):
                break


def main():
    global SALVA, SALVA_APPLE
    if "--salva" in sys.argv:
        SALVA = sys.argv[sys.argv.index("--salva") + 1]
    if "--salva-apple" in sys.argv:
        SALVA_APPLE = sys.argv[sys.argv.index("--salva-apple") + 1]
    fonti = json.load(open(sys.argv[1], encoding="utf-8"))
    print("== File")
    for f in fonti["file"]:
        print(f"\n  {f['kext']}  ({f['fonte']})\n    {f['url']}")
        nome = f["url"].rstrip("/").rsplit("/", 1)[-1]
        if not nome.lower().endswith(".zip"):
            nome = f["kext"] + ".zip"
        prova_file(f["kext"], f["url"], nome)

    print("\n== Internet Archive (zip di RehabMan cancellati da Bitbucket)")
    for v in fonti.get("wayback", []):
        print(f"\n  {v['kext']}: bitbucket.org/{v['bitbucket']}/downloads")
        wayback(v)

    print("\n== Repository su GitHub")
    for repo in fonti["release"]:
        try:
            _, _, d = get(f"https://api.github.com/repos/{repo}", api=True)
            r = json.loads(d)
            stato = ("archiviato" if r.get("archived") else "attivo") + f", ultimo push {r.get('pushed_at', '')[:10]}"
            if r.get("full_name", "").lower() != repo.lower():
                stato += f", ora si chiama {r['full_name']}"
        except urllib.error.HTTPError as e:
            print(f"  {repo}: HTTP {e.code} (non esiste o non è pubblico)")
            continue
        try:
            _, _, d = get(f"https://api.github.com/repos/{repo}/releases?per_page=3", api=True)
            rel = json.loads(d)
        except urllib.error.HTTPError:
            rel = []
        if not rel:
            print(f"  {repo}: {stato}; nessuna release")
            continue
        for x in rel[:2]:
            file_ = ", ".join(a["name"] for a in x.get("assets", [])) or "nessun file allegato"
            print(f"  {repo}: {stato}; release {x.get('tag_name')} ({(x.get('published_at') or '')[:10]}): {file_}")


if __name__ == "__main__":
    main()
