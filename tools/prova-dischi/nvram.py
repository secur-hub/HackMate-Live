"""Le voci di avvio nel file delle variabili di OVMF (NVRAM), con virt-fw-vars (pacchetto virt-firmware). Solo testo.
  nvram.py stampa VARS                   BootOrder, BootNext e ogni Boot#### (nome, partizione, file)
  nvram.py prossimo VARS USCITA NUM      una copia di VARS con BootNext = NUM (come scegliere una voce dal menu F11)"""
import json
import os
import subprocess
import sys
import tempfile

GLOBALE = "8be4df61-93ca-11d2-aa0d-00e098032b8c"


def variabili(path):
    with tempfile.TemporaryDirectory() as t:
        j = os.path.join(t, "v.json")
        subprocess.run(["virt-fw-vars", "-i", path, "--output-json", j], check=True, capture_output=True)
        return json.load(open(j))


def voce(data):
    b = bytes.fromhex(data)
    fplen = int.from_bytes(b[4:6], "little")
    i = 6
    while b[i:i + 2] != b"\0\0":
        i += 2
    nome = b[6:i].decode("utf-16-le")
    dp, pos, parti = b[i + 2:i + 2 + fplen], 0, []
    while pos + 4 <= len(dp):
        t, st, n = dp[pos], dp[pos + 1], int.from_bytes(dp[pos + 2:pos + 4], "little")
        if n < 4 or t == 0x7F:
            break
        x = dp[pos + 4:pos + n]
        if t == 4 and st == 1:
            parti.append(f"HD({int.from_bytes(x[0:4], 'little')})")
        elif t == 4 and st == 4:
            parti.append(x.decode("utf-16-le").rstrip("\0"))
        elif t == 3 and st == 18:
            parti.append(f"Sata({int.from_bytes(x[0:2], 'little')})")
        elif t == 1 and st == 1:
            parti.append(f"Pci({x[1]:x},{x[0]:x})")
        elif t == 4 and st == 6:
            parti.append("Fv")
        pos += n
    return nome, "/".join(parti)


def stampa(path):
    tutte = variabili(path)["variables"]
    v = {x["name"]: x for x in tutte if x.get("guid", "").lower() == GLOBALE}
    print(f"variabili lette: {len(tutte)}, globali: {len(v)}")
    for k in ("BootOrder", "BootNext", "BootCurrent"):
        if k in v:
            b = bytes.fromhex(v[k]["data"])
            print(f"{k}: " + ",".join(f"{int.from_bytes(b[i:i + 2], 'little'):04X}" for i in range(0, len(b), 2)))
    for k in sorted(x for x in v if len(x) == 8 and x.startswith("Boot") and x[4:].isalnum() and x not in ("BootNext",)):
        try:
            n, p = voce(v[k]["data"])
            print(f"{k} {n}  {p}")
        except (ValueError, IndexError):
            pass


def prossimo(path, uscita, num):
    tutto = variabili(path)
    modello = next(x for x in tutto["variables"] if x["name"] == "BootOrder" and x["guid"].lower() == GLOBALE)
    nuova = dict(modello, name="BootNext", data=int(num, 16).to_bytes(2, "little").hex())
    with tempfile.TemporaryDirectory() as t:
        j = os.path.join(t, "n.json")
        json.dump(dict(tutto, variables=[nuova]), open(j, "w"))
        subprocess.run(["virt-fw-vars", "-i", path, "-o", uscita, "--set-json", j], check=True, capture_output=True)
    print(f"BootNext = {num} in {uscita}")


if __name__ == "__main__":
    if sys.argv[1] == "stampa":
        stampa(sys.argv[2])
    elif sys.argv[1] == "prossimo":
        prossimo(*sys.argv[2:5])
    else:
        raise SystemExit(__doc__)
