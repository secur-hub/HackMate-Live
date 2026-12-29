"""La scheda \\anathema\\hackmate-installato.json di un disco scritto dalla live, confrontata con la sua partizione EFI.
   scheda.py CARTELLA_EFI PROCESSORI REV [AGGIUNTA]     (CARTELLA_EFI: copia di EFI/ e anathema/ del disco)"""
import hashlib
import json
import sys
from pathlib import Path


def controlla(radice: Path, processori: str, rev: str, aggiunta: str = "") -> list[str]:
    """Che cosa non torna (vuoto = tutto a posto)."""
    male = []
    testo = (radice / "anathema/hackmate-installato.json").read_text(encoding="utf-8")
    d = json.loads(testo)
    riga = (radice / "anathema/xargs.txt").read_text(encoding="utf-8").split()
    if d.get("formato") != 1:
        male.append(f"formato {d.get('formato')}")
    if not d["anathema"].get("certo") or not rev.startswith(d["anathema"]["commit"][:7]):
        male.append(f"Anathema {d['anathema']}")
    if not d["anathema"].get("correzioni"):
        male.append("mancano le correzioni")
    if rev.startswith("070cf06") and d["anathema"].get("versione") != "0.1.5":
        male.append("manca la versione di Anathema")
    if "attesa_grafica" not in d or "patch" not in d["anathema"] or "patch_caricatore" not in d["anathema"]:
        male.append("mancano attesa_grafica o le patch")
    if d["scelte"].get("processori") != processori:
        male.append(f"processori {d['scelte'].get('processori')}, attesi {processori}")
    vietate = [p for p in riga if p.startswith(("boot-uuid=", "anxwifi"))]
    if any(p.split("=", 1)[-1] in testo for p in vietate if "=" in p):
        male.append("c'è un valore che non deve esserci")
    if d["argomenti"] != [p for p in riga if p in d["argomenti"]] or not d["argomenti"]:
        male.append(f"argomenti {d['argomenti']}")
    scritti = {f["file"].lower(): f for f in d["efi"]}
    veri = {p.relative_to(radice).as_posix().lower(): p for p in radice.rglob("*") if p.is_file()}
    for nome, f in scritti.items():
        if nome not in veri:
            male.append(f"nella scheda ma non sul disco: {f['file']}")
        elif not f.get("personale"):
            b = veri[nome].read_bytes()
            if (len(b), hashlib.sha256(b).hexdigest()) != (f["byte"], f["sha256"]):
                male.append(f"diverso: {f['file']}")
    if aggiunta and not any(v["pezzo"] == aggiunta and v["come"] == "messo" and v.get("sha256") for v in d["volume"]):
        male.append(f"manca l'aggiunta {aggiunta}")
    return male


if __name__ == "__main__":
    male = controlla(Path(sys.argv[1]), *sys.argv[2:])
    print("ESITO scheda del disco " + ("SI" if not male else "NO: " + "; ".join(male)))
    sys.exit(bool(male))
