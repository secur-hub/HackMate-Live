"""La voce F9 «processori» sul disco (loop) dato, con le funzioni vere della guida.
   f9.py DISCO uno|tutti     (da root, con PYTHONPATH sui moduli della live)"""
import sys

import hmlanathema as h

dev, vuole = sys.argv[1] + "p1", {"uno": "1", "tutti": "tutti"}[sys.argv[2]]


def stato() -> dict:
    trovati = [d for d in h.cpu_disks() if d["dev"] == dev]
    assert len(trovati) == 1, trovati
    return trovati[0]


def senza_cpus(d: dict) -> list:
    return [p for p in d["args"].split() if not p.startswith("cpus=")]


prima = stato()
print("prima:", {k: prima[k] for k in ("cpus", "try", "tried", "boot_try", "before")})
assert prima["cpus"] != vuole
ok, testo = h.cpu_back(dev) if vuole == "1" else h.cpu_keep(dev)
print(ok, testo)
dopo = stato()
assert ok and dopo["cpus"] == vuole and senza_cpus(prima) == senza_cpus(dopo), "è cambiato altro negli argomenti"
print(f"ESITO F9 da {prima['cpus']} a {vuole} SI")
