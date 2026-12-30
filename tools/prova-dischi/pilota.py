"""Dentro la live (QEMU, shell di root sulla porta seriale con hml.serial): fa quello che fa la guida con «Installa su un
disco», senza persona. Legge /mnt/pilota/compito.json, scrive /mnt/pilota/esito.json e righe «PILOTA ...» sulla seriale.

compito.json: {"bersaglio": "C", "modo": "libero"|"intero"|"", "finestre": true}
  bersaglio: la lettera del disco (il modello QEMU è «HMLDISCO-<lettera>»); vuoto = solo l'elenco
  modo: «libero» = nello spazio libero, lasciando le altre partizioni (F33b); «intero» = tutto il disco (come prima)
  primo: con «libero», macOS 27 al primo posto nell'ordine di avvio (di base resta l'ordine di prima)
  finestre: prima di installare, una voce «Windows Boot Manager» nel firmware verso il bootmgfw.efi finto del disco C,
            per vedere che dopo c'è ancora
Usa le funzioni vere della live (hmlanathema), con i file di questo ramo copiati sopra quelli della ISO."""
import inspect
import json
import subprocess
import sys
import time
from pathlib import Path

LIB = "/usr/local/lib/hackmate-live"
sys.path.insert(0, LIB)
import hmlanathema as hana  # noqa: E402
import hmlsys as hs  # noqa: E402

P = Path("/mnt/pilota")
compito = json.loads((P / "compito.json").read_text())
esito = {"compito": compito, "passi": []}


def dici(*parole):
    riga = " ".join(str(p) for p in parole)
    print("PILOTA " + riga, flush=True)
    esito["passi"].append(riga)


def salva():
    (P / "esito.json").write_text(json.dumps(esito, indent=1, default=str))
    subprocess.run(["sync"])


def cmd(*c, timeout=120):
    r = subprocess.run(c, capture_output=True, text=True, timeout=timeout)
    return (r.stdout + r.stderr).strip()


def efi(*a):
    """efibootmgr della chiavetta (la live non lo ha: c'è nell'Alpine della partizione HML-MACOS27, con /sys collegato)."""
    return cmd("chroot", str(hana.chroot_dir()), "efibootmgr", *a)


def lettera(d):
    m = " ".join(str(d.get("model") or "").split())
    return m[len("HMLDISCO-"):] if m.startswith("HMLDISCO-") else ""


def pulito(d):
    return {k: v for k, v in d.items() if not k.startswith("_")}


dici("inizio, live", hana.live_version(), "disco della live:", hs.boot_disk())
esito["lsblk_prima"] = cmd("lsblk", "-o", "NAME,SIZE,TYPE,FSTYPE,LABEL,PARTTYPE,MOUNTPOINT,TRAN,MODEL")

# 1. l'elenco della guida (_ask_disk), con tutto quello che dice di ogni disco
elenco = hana.install_targets()
esito["elenco"] = [dict(pulito(d), lettera=lettera(d)) for d in elenco]
for d in esito["elenco"]:
    dici("elenco", d["lettera"] or "-", d["dev"], "ok" if d["ok"] else "NO", d.get("why", ""), "|", "; ".join(d.get("contents") or []),
         "|", {k: v for k, v in d.items() if k not in ("dev", "name", "model", "size", "kind", "contents", "why", "ok", "lettera", "usb")})
salva()

import pilota_blocco  # noqa: E402

b = compito.get("bersaglio") or ""
modo = compito.get("modo") or "intero"
if not b:
    dici("fine: solo l'elenco")
    salva()
    sys.exit(0)
disco = next((d for d in elenco if lettera(d) == b), None)
if not disco:
    dici("ERRORE: il disco", b, "non è nell'elenco")
    esito["errore"] = "bersaglio non nell'elenco"
    salva()
    sys.exit(1)

# 2. la chiavetta completa come area di lavoro (la guida lo fa da sola quando la trova)
ok, why = hana.open_stick_copy()
dici("chiavetta aperta:", ok, why)
if not ok:
    esito["errore"] = why
    salva()
    sys.exit(1)
esito["efibootmgr_prima"] = efi("-v")
if hasattr(hana, "install_places"):
    esito["posti"] = {}
    for d in elenco:
        if d["ok"]:
            try:
                esito["posti"][d["dev"]] = hana.install_places(d)
            except Exception as exc:            # noqa: BLE001 - nel registro, non deve fermare la prova
                esito["posti"][d["dev"]] = f"errore: {exc!r}"
            p = esito["posti"][d["dev"]]
            dici("posti", lettera(d) or "-", d["dev"], (p.get("why") or "GPT", [f"{x['size'] >> 30} GiB {'ok' if x['ok'] else x['why']}" for x in p.get("free", [])],
                 "EFI:", p.get("esp"), [f"{x['n']} {x['what']} {'ok' if x['ok'] else x['why']}" for x in p.get("parts", [])]) if isinstance(p, dict) else p)
    salva()
dici("efibootmgr prima:\n" + esito["efibootmgr_prima"])
if modo == "rifiuti":
    pilota_blocco.rifiuti(disco, dici, esito)
    salva()
    sys.exit(0)

# 3. la voce di avvio di «Windows» (il bootmgfw.efi finto del disco C), come se ci fosse già da prima
if compito.get("finestre"):
    c = next((d for d in elenco if lettera(d) == ("G" if b == "G" else "C")), None)
    if c:
        dici("voce di Windows:", efi("-c", "-d", c["dev"], "-p", "1", "-L", "Windows Boot Manager",
                                     "-l", "\\EFI\\Microsoft\\Boot\\bootmgfw.efi")[-600:])

# 4. «Installa su un disco», come _ask_disk/_write: identità del disco scelto, niente password nuova (resta quella della
#    copia: l'accesso automatico della prova la conosce)
if modo in ("partizione", "interrotta"):                # il blocco, salva-prima, e la guida vera che lancia l'installazione
    t0 = time.time()
    ok, why, guida = pilota_blocco.prepara(disco, dici, esito)
    if ok and modo == "interrotta":
        guida.disco = disco
        ok, guida = pilota_blocco.spezza(guida, dici, esito)
    if ok:
        pilota_blocco.interrompi(guida, dici, esito)
else:
    extra = dict(hana.disk_identity(disco))
    if modo == "libero":
        import pilota_f33b                              # come F33b chiede lo spazio libero: in un file a parte
        args, extra = pilota_f33b.scelta(hana, disco, extra, esito)
    else:
        args = (disco["dev"],)
    dici("scrivi", modo, args, json.dumps(extra))
    t0 = time.time()
    ok, why = hana.start("scrivi", *args, extra=extra)
dici("avviata:", ok, why)
while ok and hana.running() and time.time() - t0 < 3 * 3600:
    time.sleep(20)
    pr = hana.progress()
    if int(time.time() - t0) % 120 < 20:
        dici("in corso", int(time.time() - t0), "s:", pr.get("current"))
pr = hana.progress()
esito["progresso"] = pr
w = hana.work_dir()
for nome in ("m27/scritto.txt", "logs/riepilogo.txt", "m27/disco-intero.txt", "m27/accanto.txt"):
    esito[nome] = hs.read(str(w / nome))
esito["registro_scrivi"] = "\n".join(hs.read(str(hana.log_file("scrivi"))).splitlines()[-250:])
esito["finito"] = bool(pr.get("finished")) and not pr.get("failed")
dici("scrivi finito:", esito["finito"], "fallito:", pr.get("failed"), "in", int(time.time() - t0), "s")
dici("riepilogo:\n" + esito["logs/riepilogo.txt"][-3000:])
dici("ultime righe:\n" + "\n".join(esito["registro_scrivi"].splitlines()[-60:]))
try:
    esito["scritti"] = hana.written_drivers()
except Exception as exc:        # noqa: BLE001
    esito["scritti"] = repr(exc)
if hasattr(hana, "side_written"):
    esito["accanto"] = hana.side_written()
    dici("accanto:", esito["accanto"])
if modo in ("partizione", "interrotta"):
    esito["confronta"], testo = pilota_blocco.carica("confronta")
    dici("CONFRONTA uscita", esito["confronta"], testo)
    dici("dischi dopo:", json.dumps(pilota_blocco.guida("guarda", disco["dev"]).get("dischi")))
# gli avvii dopo la live, tutti dalle voci del firmware: quello che NON è primo nell'ordine si sceglie una volta con
# BootNext (come dal menu F11), poi parte l'altro da solo (BootOrder). Così si provano tutte e due le voci.
import re  # noqa: E402
nv = efi("-v")
ordine = (re.search(r"^BootOrder: (\S+)", nv, re.M) or re.search("()", "")).group(1).split(",")
voci = {v: k for k, v in re.findall(r"^Boot([0-9A-Fa-f]{4})\*? (macOS 27 \(Anathema\)|Windows Boot Manager)", nv, re.M)}
mac, win = voci.get("macOS 27 (Anathema)"), voci.get("Windows Boot Manager")
if mac and win:
    esito["avvii"] = ["win", "mac"] if ordine and ordine[0] == mac else ["mac", "win"]
    prossimo = win if esito["avvii"][0] == "win" else mac
    if ordine and ordine[0] == prossimo:
        prossimo = None
elif mac:
    esito["avvii"], prossimo = ["mac"], (None if ordine and ordine[0] == mac else mac)
else:
    esito["avvii"], prossimo = [], None
if prossimo:
    dici("BootNext:", prossimo, efi("-n", prossimo).splitlines()[:2])
esito["bootnext"] = prossimo or ""
dici("avvii dopo la live:", esito["avvii"], "BootNext", prossimo, "ordine", ordine)
esito["efibootmgr_dopo"] = efi("-v")
dici("efibootmgr dopo:\n" + esito["efibootmgr_dopo"])
esito["lsblk_dopo"] = cmd("lsblk", "-o", "NAME,SIZE,TYPE,FSTYPE,LABEL,PARTTYPE,MOUNTPOINT,TRAN,MODEL")
esito["sgdisk_dopo"] = cmd("sgdisk", "-p", disco["dev"])
dici("tabella dopo:\n" + esito["sgdisk_dopo"])
# l'elenco di nuovo: il disco appena scritto deve esserci ancora, con macOS
esito["elenco_dopo"] = [dict(pulito(d), lettera=lettera(d)) for d in hana.install_targets()]
salva()
dici("fine")
