"""Come pilota.py chiede alla live di installare nello spazio libero di un disco (la parte di F33b), con le stesse funzioni
della guida: install_places (dove si può), poi place_extra (le variabili di «scrivi»).
scelta(hana, disco, extra, esito) -> (argomenti di «scrivi», variabili).
Con compito["primo"] la voce di macOS 27 va al primo posto (la scelta «macOS 27» della guida), altrimenti l'ordine di
avvio resta com'è («Quello di adesso», la scelta di base).
Se il disco non lo permette (un MBR, o niente spazio) scrive in esito["f33b"] il messaggio che la guida mostrerebbe ed esce."""
import json
import sys
from pathlib import Path


def scelta(hana, disco, extra, esito):
    if not hasattr(hana, "install_places"):
        esito["f33b"] = {"messaggio": "", "nota": "questa live non sa ancora installare nello spazio libero"}
        _fine(esito, 3)
    posti = hana.install_places(disco)
    esito["f33b"] = {"posti": posti}
    print("PILOTA posti di", disco["dev"], json.dumps(posti, default=str)[:3000], flush=True)
    if not posti.get("gpt"):
        # quello che fa la guida (whole): solo tutto il disco, con il motivo
        esito["f33b"]["messaggio"] = posti.get("why", "")
        print("PILOTA solo tutto il disco:", posti.get("why", ""), flush=True)
        _fine(esito, 3)
    if esito["compito"].get("modo") == "partizione":
        # «Una partizione che c'è già»: quella FAT32 «MACOS», e le altre non devono essere proposte se non per misura
        p = next((p for p in posti["parts"] if p["ok"] and p["label"] == "MACOS"), None)
        if not p:
            esito["f33b"]["messaggio"] = "la partizione MACOS non si può scegliere"
            _fine(esito, 5)
        choice = {"kind": "partizione", "n": p["n"], "part": p, "size": p["size"], "first": bool(esito["compito"].get("primo"))}
        esito["f33b"]["scelta"] = choice
        return (disco["dev"],), dict(extra, **hana.place_extra(disco, posti, choice))
    liberi = [f for f in posti["free"] if f["ok"]]
    if not liberi:
        esito["f33b"]["messaggio"] = "nessuno spazio libero adatto: " + "; ".join(f["why"] for f in posti["free"])
        _fine(esito, 4)
    f = max(liberi, key=lambda x: x["size"])
    choice = {"kind": "libero", "start": f["start"], "end": f["end"], "size": f["size"],
              "first": bool(esito["compito"].get("primo"))}
    esito["f33b"]["scelta"] = choice
    return (disco["dev"],), dict(extra, **hana.place_extra(disco, posti, choice))


def _fine(esito, rc):
    Path("/mnt/pilota/esito.json").write_text(json.dumps(esito, indent=1, default=str))
    sys.exit(rc)
