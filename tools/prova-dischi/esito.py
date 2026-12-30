"""Legge l'esito.json di pilota.py e stampa le righe ESITO della prova del doppio avvio (F33c).
  esito.py ESITO.JSON DISCO MODO        esce con 1 se qualcosa che si deve vedere non c'è"""
import json
import re
import sys

e = json.load(open(sys.argv[1], encoding="utf-8"))
disco, modo = sys.argv[2], sys.argv[3]
lettere = "".join(sys.argv[4].split()) if len(sys.argv) > 4 else "ABCDEF"
err = []


def esito(*parole):
    print("ESITO", *parole)


print("== passi del pilota")
for p in e.get("passi", []):
    print("  " + p.replace("\n", "\n    ")[:4000])
print("== elenco della guida (install_targets)")
visti = {d.get("lettera"): d for d in e.get("elenco", []) if d.get("lettera")}
for x in lettere:
    d = visti.get(x)
    if not d:
        esito(f"elenco {x}: NON c'è")
        err.append(f"il disco {x} non è nell'elenco")
        continue
    esito(f"elenco {x}: {'sì' if d['ok'] else 'NO'} {d['dev']} {d.get('why', '')} | {'; '.join(d.get('contents') or [])}")
    if not d["ok"] and "BLOCCATO" not in d.get("why", ""):
        err.append(f"il disco {x} è nell'elenco ma non si può scegliere: {d.get('why')}")
altri = [d for d in e.get("elenco", []) if not d.get("lettera")]
for d in altri:
    esito(f"elenco altro: {d['dev']} {d.get('model')} {'sì' if d['ok'] else 'NO'} {d.get('why', '')}")
if e.get("posti"):
    print("== spazio libero e partizioni (F33b)")
    for k, v in e["posti"].items():
        print(f"  {k}: {json.dumps(v, default=str)[:1500]}")
if "f33b" in e:
    print("== scelta del posto (F33b)")
    print(json.dumps(e["f33b"], indent=1, default=str)[:4000])
if modo == "rifiuti":
    r = e.get("rifiuti") or {"male": ["la prova non è finita"]}
    esito("blocco:", "ogni tentativo respinto, nessuna scrittura" if not r["male"] else f"MALE {r['male']}")
    err += r["male"]
elif modo in ("partizione", "interrotta"):
    i, x = e.get("interruzione") or {}, e.get("spezzata") or {}
    esito("assistenza e guida cadute durante la copia:", "l'installazione prosegue" if i and all(i.values()) else f"MALE {i}")
    esito("«confronta» alla fine, le altre partizioni:", "identiche" if e.get("confronta") == 0 else "CAMBIATE")
    if not i or not all(i.values()) or e.get("confronta") != 0:
        err.append("interruzione dell'assistenza o confronto")
    if modo == "interrotta":
        bene = x.get("durante_la_copia") and not any(v for k, v in x.items() if k != "durante_la_copia")
        esito("installazione spezzata a metà copia, tabella rimessa e ripresa:", "sì" if bene else f"MALE {x}")
        err += [] if bene else ["ripresa dopo l'interruzione"]
if e.get("compito", {}).get("bersaglio") and modo != "rifiuti":
    if disco == "F" and modo == "libero":
        msg = (e.get("f33b") or {}).get("messaggio", "")
        esito(f"F (MBR): messaggio: {msg or 'NESSUNO'}")
        if not msg:
            err.append("per il disco MBR nessun messaggio")
    else:
        esito(f"installazione su {disco} ({modo}): {'riuscita' if e.get('finito') else 'NON riuscita'}"
              f"{'' if e.get('finito') else ', passo fallito: ' + str((e.get('progresso') or {}).get('failed'))}")
        if not e.get("finito"):
            err.append("installazione non riuscita")
            print("\n".join(str(e.get("registro_scrivi", "")).splitlines()[-80:]))
        print("== scritto.txt\n" + str(e.get("m27/scritto.txt", "")))
        print("== disco-intero.txt\n" + str(e.get("m27/disco-intero.txt", "")))
        print("== tabella del disco dopo\n" + str(e.get("sgdisk_dopo", "")))
        nv = str(e.get("efibootmgr_dopo", ""))
        print("== NVRAM dopo (efibootmgr -v)\n" + nv)
        order = re.search(r"^BootOrder: (\S+)", nv, re.M)
        voci = dict(re.findall(r"^Boot([0-9A-F]{4})\*? (.+?)(?:\t|  |$)", nv, re.M | re.I))
        mac = [k for k, v in voci.items() if v.startswith("macOS 27 (Anathema)")]
        win = [k for k, v in voci.items() if v.startswith("Windows Boot Manager")]
        primo = order.group(1).split(",")[0] if order else ""
        esito(f"voce «macOS 27 (Anathema)»: {'sì' if mac else 'NO'}{', prima in BootOrder' if mac and primo in mac else ''}")
        esito(f"voce «Windows Boot Manager» ancora: {'sì' if win else 'NO'}")
        if not mac:
            err.append("voce di avvio di macOS non aggiunta")
        if not win:
            err.append("la voce di Windows è sparita")
        dopo = {d.get("lettera"): d for d in e.get("elenco_dopo", []) if d.get("lettera")}
        if disco in dopo:
            esito(f"elenco dopo, {disco}: {'; '.join(dopo[disco].get('contents') or [])}")
for x in err:
    print("ERR", x)
sys.exit(1 if err else 0)
