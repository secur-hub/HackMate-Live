#!/usr/bin/env python3
"""Il manifesto dei pezzi della prova, che hmlnvidia.py pretende (manifesto()).

  manifesto.py collezione XKC ANATHEMA UUID       la parte che si sa quando si fa la collezione
  manifesto.py finale COLLEZIONE.json XKC_STABILE...   più le impronte delle collezioni stabili con cui la prova può partire
Scrive sullo standard output.
"""
import hashlib
import json
import sys
from pathlib import Path


def sha(p: str) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


if sys.argv[1] == "collezione":
    _, _, xkc, rev, uuid = sys.argv
    doc = {"formato": 1, "anathema": rev, "uuid": uuid.upper(), "stabili": [],
           "nvclean": {"commit": "39f8921173cf5e5e60e53fce853c6b78a28577e0", "build": "e8c5e9b21160", "firmware": False},
           "collezione": {"file": Path(xkc).name, "byte": Path(xkc).stat().st_size, "sha256": sha(xkc)}}
elif sys.argv[1] == "finale":
    doc = json.loads(Path(sys.argv[2]).read_text())
    doc["stabili"] = sorted({sha(p) for p in sys.argv[3:]})
    if not doc["stabili"] or doc["collezione"]["sha256"] in doc["stabili"]:
        sys.exit("le collezioni stabili mancano o sono uguali a quella di prova")
else:
    sys.exit(__doc__)
print(json.dumps(doc, indent=1))
