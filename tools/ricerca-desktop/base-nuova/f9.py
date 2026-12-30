"""La voce F9 «processori» sul disco (loop) dato, con le funzioni vere della guida.
   f9.py DISCO uno|tutti|togli|rimetti     (da root, con PYTHONPATH sui moduli della live)"""
import sys

import hmlanathema as h

dev = sys.argv[1] + "p1"
if sys.argv[2] in ("togli", "rimetti"):      # la correzione delle pause dello schermo
    def com() -> list:
        return [d["attesa"] for d in h.wait_disks() if d["dev"] == dev]
    vuole, altra = ("originale", "corretta") if sys.argv[2] == "togli" else ("corretta", "originale")
    assert com() == [altra], com()
    print(*h.wait_set(dev, vuole))
    assert com() == [vuole], com()
    assert not h.wait_set(dev, vuole)[0], "la seconda volta non deve scrivere"
    print(f"ESITO F9 pause da {altra} a {vuole} SI")
    sys.exit()
vuole = {"uno": "1", "tutti": "tutti"}[sys.argv[2]]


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
