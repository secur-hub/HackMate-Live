#!/usr/bin/env python3
"""Verifica le fonti di fonti.json: scarica ogni file in una cartella temporanea, controlla che sia uno zip valido,
elenca i .kext che contiene con identificativo, versione, librerie richieste e architetture, calcola lo sha256; poi
chiede a GitHub lo stato dei repository (esiste, archiviato, ultima release e file allegati). Rapporto solo testo.

    verifica.py fonti.json   (con GH_TOKEN per l'API di GitHub)
"""
import hashlib
import io
import json
import os
import plistlib
import sys
import urllib.error
import urllib.request
import zipfile


def get(url, api=False):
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
    z = zipfile.ZipFile(io.BytesIO(dati))
    rotto = z.testzip()
    print(f"    zip valido: {'sì' if rotto is None else 'NO (' + rotto + ')'}; voci: {len(z.namelist())}")
    plists = [n for n in z.namelist() if n.endswith(".kext/Contents/Info.plist") and "__MACOSX" not in n]
    if not plists:
        print("    nessun .kext dentro")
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
        libs = ", ".join(sorted(k for k in info.get("OSBundleLibraries", {}) if not k.startswith("com.apple.kpi")))
        print(f"    {radice}  id={info.get('CFBundleIdentifier')}  versione={info.get('CFBundleShortVersionString') or info.get('CFBundleVersion')}"
              f"  eseguibile={arch}" + (f"  richiede={libs}" if libs else ""))


def main():
    fonti = json.load(open(sys.argv[1], encoding="utf-8"))
    print("== File")
    for f in fonti["file"]:
        print(f"\n  {f['kext']}  ({f['fonte']})\n    {f['url']}")
        try:
            st, finale, dati = get(f["url"])
        except urllib.error.HTTPError as e:
            print(f"    HTTP {e.code}: NON scaricabile")
            continue
        except Exception as e:  # noqa: BLE001
            print(f"    errore: {e}")
            continue
        print(f"    HTTP {st}, {len(dati)} byte, sha256 {hashlib.sha256(dati).hexdigest()}")
        if not dati.startswith(b"PK"):
            print(f"    NON è uno zip (inizia con {dati[:20]!r})")
            continue
        esamina_zip(dati)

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
