"""Dentro la live (QEMU, shell di root sulla porta seriale con hml.serial): fa quello che fa la guida con «Installa su un
disco», senza persona. Legge /mnt/pilota/compito.json, scrive /mnt/pilota/esito.json e righe «PILOTA ...» sulla seriale.

compito.json: {"bersaglio": "C", "modo": "libero"|"intero"|"", "finestre": true}
  bersaglio: la lettera del disco (il modello QEMU è «HMLDISCO-<lettera>»); vuoto = solo l'elenco
  modo: «libero» = nello spazio libero, lasciando le altre partizioni (F33b); «intero» = tutto il disco (come prima)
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
# quello che F33b sa dire dello spazio libero e delle partizioni di ogni disco (se c'è)
for nome in ("install_spaces", "free_spaces", "install_places", "install_options", "partial_targets"):
    f = getattr(hana, nome, None)
    if callable(f):
        esito.setdefault("posti", {})
        for d in elenco:
            try:
                arg = d if inspect.signature(f).parameters else None
                esito["posti"][f"{nome} {d['dev']}"] = f(d) if arg is not None else f()
            except Exception as exc:            # noqa: BLE001 - nel registro, non deve fermare la prova
                esito["posti"][f"{nome} {d['dev']}"] = f"errore: {exc!r}"
            if arg is None:
                break
        dici("posti", nome, json.dumps({k: v for k, v in esito["posti"].items() if k.startswith(nome)}, default=str)[:3000])
salva()

b = compito.get("bersaglio") or ""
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
dici("efibootmgr prima:\n" + esito["efibootmgr_prima"])

# 3. la voce di avvio di «Windows» (il bootmgfw.efi finto del disco C), come se ci fosse già da prima
if compito.get("finestre"):
    c = next((d for d in elenco if lettera(d) == "C"), None)
    if c:
        dici("voce di Windows:", efi("-c", "-d", c["dev"], "-p", "1", "-L", "Windows Boot Manager",
                                     "-l", "\\EFI\\Microsoft\\Boot\\bootmgfw.efi")[-600:])

# 4. «Installa su un disco», come _ask_disk/_write: identità del disco scelto, niente password nuova (resta quella della
#    copia: l'accesso automatico della prova la conosce)
extra = dict(hana.disk_identity(disco))
modo = compito.get("modo") or "intero"
if modo == "libero":
    import pilota_f33b                                  # come F33b chiede lo spazio libero: in un file a parte
    args, extra = pilota_f33b.scelta(hana, disco, extra, esito)
else:
    args = (disco["dev"],)
dici("scrivi", modo, args, json.dumps(extra))
ok, why = hana.start("scrivi", *args, extra=extra)
dici("avviata:", ok, why)
t0 = time.time()
while ok and hana.running() and time.time() - t0 < 3 * 3600:
    time.sleep(20)
    pr = hana.progress()
    if int(time.time() - t0) % 120 < 20:
        dici("in corso", int(time.time() - t0), "s:", pr.get("current"))
pr = hana.progress()
esito["progresso"] = pr
w = hana.work_dir()
for nome in ("m27/scritto.txt", "logs/riepilogo.txt", "m27/disco-intero.txt"):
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
# la prossima accensione parte da «Windows» (BootNext), una volta sola: così si vede che la sua voce va ancora; dopo
# vale di nuovo l'ordine (BootOrder), con macOS 27 per primo
import re  # noqa: E402
w_voce = re.search(r"^Boot([0-9A-Fa-f]{4})\*? Windows Boot Manager", efi("-v"), re.M)
if w_voce and compito.get("finestre"):
    dici("BootNext verso Windows:", efi("-n", w_voce.group(1))[-300:])
esito["efibootmgr_dopo"] = efi("-v")
dici("efibootmgr dopo:\n" + esito["efibootmgr_dopo"])
esito["lsblk_dopo"] = cmd("lsblk", "-o", "NAME,SIZE,TYPE,FSTYPE,LABEL,PARTTYPE,MOUNTPOINT,TRAN,MODEL")
esito["sgdisk_dopo"] = cmd("sgdisk", "-p", disco["dev"])
dici("tabella dopo:\n" + esito["sgdisk_dopo"])
# l'elenco di nuovo: il disco appena scritto deve esserci ancora, con macOS
esito["elenco_dopo"] = [dict(pulito(d), lettera=lettera(d)) for d in hana.install_targets()]
salva()
dici("fine")
