#!/usr/bin/env python3
"""Mette nella live una copia di itlwm con l'impronta controllata, per le correzioni automatiche (hmlcorrezioni.py).

Uso: scorta-itlwm.py <cartella con hmlcorrezioni.py> <cartella di destinazione>

Versione, indirizzo e impronta sono quelli scritti in hmlcorrezioni.py. Se il file non arriva la build continua:
la guida proverà a scaricarlo all'uso.
"""
import hashlib
import sys
import time
import urllib.request
from pathlib import Path


def main() -> int:
    sys.path.insert(0, sys.argv[1])
    import hmlcorrezioni as C  # noqa: E402
    dest = Path(sys.argv[2])
    for n in range(4):
        try:
            req = urllib.request.Request(C.ITLWM_URL, headers={"User-Agent": "hackmate-live-build"})
            with urllib.request.urlopen(req, timeout=60) as r:
                dati = r.read()
            break
        except OSError as e:
            print(f"  itlwm: {e}")
            time.sleep(10 * (n + 1))
    else:
        return 1
    if hashlib.sha256(dati).hexdigest() != C.ITLWM_SHA256:
        print("  itlwm scartato: impronta diversa da quella attesa")
        return 1
    dest.mkdir(parents=True, exist_ok=True)
    (dest / C.ITLWM_FILE).write_bytes(dati)
    print(f"  {C.ITLWM_FILE} in {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
