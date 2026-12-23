#!/usr/bin/env python3
"""Scarica i kext storici di config/kext-extra.json in una cartella, controllando lo sha256 di ognuno, e scrive
LEGGIMI.txt / README.txt. Un file che non arriva o ha un'impronta diversa viene saltato: la build continua.

    kext-extra.py ELENCO.json CARTELLA
"""
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
import zipfile
import io
from pathlib import Path


def scarica(url):
    for n in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "hackmate-live-build"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or n == 3:
                raise
        except (urllib.error.URLError, TimeoutError):
            if n == 3:
                raise
        time.sleep(15 * (n + 1))


LEGGIMI = """KEXT EXTRA — HackMate-Live

ITALIANO
Kext vecchi che HackMate non riesce più a scaricare, perché le loro fonti
originali sono sparite (per esempio i download di RehabMan su Bitbucket).
Sono stati recuperati da archivi e raccolte affidabili e controllati uno per
uno (zip valido, kext a 64 bit, impronta sha256).

- HackMate NON li usa da solo: servono solo se il tuo hardware li richiede.
- Per usarne uno: estrai lo zip, copia il .kext (la versione "Release" se ce
  ne sono due) nella cartella EFI/OC/Kexts della chiavetta o del disco, e
  aggiungilo al config.plist (per esempio con ProperTree, "OC Snapshot").
- Sono progetti non più aggiornati: per molti c'è un sostituto moderno,
  indicato qui sotto. Usali a tuo rischio.

ENGLISH
Old kexts HackMate can no longer download, because their original sources
are gone. They were recovered from reliable archives and collections and
checked one by one (valid zip, 64-bit kext, sha256).
HackMate does NOT use them by itself. To use one, unzip it, copy the .kext
(the "Release" build if there are two) to EFI/OC/Kexts and add it to
config.plist (for example with ProperTree, "OC Snapshot"). Use at your own risk.

"""


def main():
    elenco = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["kext"]
    dest = Path(sys.argv[2])
    dest.mkdir(parents=True, exist_ok=True)
    righe, ok, dati_elenco = [], 0, []
    for k in elenco:
        try:
            dati = scarica(k["url"])
        except Exception as e:  # noqa: BLE001
            print(f"  kext extra non scaricato: {k['nome']} ({e})")
            continue
        imp = hashlib.sha256(dati).hexdigest()
        if imp != k["sha256"]:
            print(f"  kext extra scartato: {k['nome']} (impronta {imp[:16]}… diversa da quella attesa)")
            continue
        (dest / k["file"]).write_bytes(dati)
        ok += 1
        try:
            nomi = {n.split("/")[i][:-5] for n in zipfile.ZipFile(io.BytesIO(dati)).namelist()
                    for i, parte in enumerate(n.split("/")) if parte.endswith(".kext") and "__MACOSX" not in n}
        except zipfile.BadZipFile:
            nomi = set()
        # NootRX arriva come zip di zip: i nomi si leggono da quelli interni
        if not nomi:
            z = zipfile.ZipFile(io.BytesIO(dati))
            for interno in [n for n in z.namelist() if n.endswith(".zip")]:
                zi = zipfile.ZipFile(io.BytesIO(z.read(interno)))
                nomi |= {parte[:-5] for n in zi.namelist() for parte in n.split("/") if parte.endswith(".kext")}
        dati_elenco.append({"file": k["file"], "nome": k["nome"], "versione": k["versione"], "kexts": sorted(nomi)})
        righe.append(f"{k['file']}\n  {k['nome']} {k['versione']} — {k['autore']} — licenza: {k['licenza']}\n"
                     f"  uso: {k['uso']}\n  fonte: {k['url']}\n  sha256: {k['sha256']}\n")
    testo = LEGGIMI + "\n".join(righe)
    (dest / "LEGGIMI.txt").write_text(testo, encoding="utf-8")
    (dest / "README.txt").write_text(testo, encoding="utf-8")
    # Per la guida: quale zip contiene quale kext.
    (dest / "elenco.json").write_text(json.dumps(dati_elenco, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  kext extra: {ok} su {len(elenco)} in {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
