"""Come pilota.py chiede alla live di installare nello spazio libero di un disco (la parte di F33b).
scelta(hana, disco, extra, esito) -> (argomenti di «scrivi», variabili): quello che fa la guida dopo «Nello spazio libero».
Se la live non sa installare nello spazio libero (o il disco non lo permette, come un MBR) mette in esito["f33b"] il
messaggio che la guida mostrerebbe e ferma la prova."""
import sys


def scelta(hana, disco, extra, esito):
    esito["f33b"] = {"messaggio": "", "nota": "questa live non sa ancora installare nello spazio libero"}
    print("PILOTA questa live non sa ancora installare nello spazio libero", flush=True)
    (__import__("pathlib").Path("/mnt/pilota/esito.json")).write_text(__import__("json").dumps(esito, default=str))
    sys.exit(3)
