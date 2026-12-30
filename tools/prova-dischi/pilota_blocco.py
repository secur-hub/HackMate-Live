"""Le prove del blocco sul disco G (come un Latitude 5285), dentro la live 1.13 con i file di carica-accanto.sh.
  rifiuti(...)    prima e dopo «blocca»: tutto il disco, lo spazio libero, Windows, EFI, riservata e ripristino, dalla guida e
                  chiamando lo script a mano. Ogni tentativo deve fallire, e il disco non deve ricevere nemmeno una scrittura
                  (i contatori del kernel; l'impronta di tutto il disco la confronta poi chi lancia la prova)
  prepara(...)    blocca + salva-prima, poi la guida vera lancia l'installazione
  interrompi(...) durante la copia: cade l'assistenza (il suo programma e i suoi comandi), poi muore anche la guida"""
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import hmlanathema as hana
import hmlcomandi as hc

CARICA = "/root/carica-accanto.sh"
LIB = "/usr/local/lib/hackmate-live"
P = Path("/mnt/pilota")
AGENTE = """
import sys; sys.path.insert(0, "/usr/local/lib/hackmate-live")
import hmlcomandi as hc
print("agente", hc.esegui("sh /root/carica-accanto.sh stato; while :; do date >/run/hml/agente-vivo; sleep 1; done", lambda: ""))
"""


def scritture(nome):
    """(scritture, settori scritti, scarti, settori scartati) dall'accensione."""
    v = [int(x) for x in Path(f"/sys/block/{nome}/stat").read_text().split()]
    return v[4], v[6], v[11], v[13]


def carica(*a):
    r = subprocess.run(["sh", CARICA, *a], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=900)
    return r.returncode, (r.stdout + r.stderr).strip()


def guida(fai, dev):
    r = subprocess.run([sys.executable, str(P / "pilota_guida.py"), fai, dev], capture_output=True, text=True, timeout=400, cwd="/")
    riga = next((x[6:] for x in r.stdout.splitlines() if x.startswith("GUIDA ")), "")
    if not riga:
        return {"errore": (r.stdout + r.stderr)[-1500:]}
    return json.loads(riga)


def a_mano(dev, **v):
    """costruisci-in-alpine.sh scrivi, lanciato a mano come farebbe una persona da root."""
    env = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "HOME": "/root", "ANATHEMA_REV": hana.ANATHEMA_REV, **v}
    r = subprocess.run(["chroot", str(hana.chroot_dir()), "/bin/bash", "/hml/costruisci-in-alpine.sh", "scrivi", dev],
                       capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, timeout=900)
    return r.returncode, (r.stdout + r.stderr).strip()


def rifiuti(disco, dici, esito):
    nome, dev, male = disco["name"], disco["dev"], []
    os.sync()
    time.sleep(3)
    zero = scritture(nome)
    dici("RIFIUTI scritture sul disco all'inizio:", zero)
    acc = hana._accanto()

    def prova(che, rc, testo):
        ora = scritture(nome)
        bene = rc != 0 and ora == zero
        dici("RIFIUTO", "OK" if bene else "MALE", "|", che, "| uscita", rc, "| scritture", "nessuna" if ora == zero else f"{zero} -> {ora}", "|",
             " / ".join(x.strip() for x in testo.splitlines() if x.strip())[-260:])
        if not bene:
            male.append(che)

    def tutti(quando, tab):
        liberi = {"HML_DOVE_TABELLA": tab, "HML_DOVE_INIZIO": "2048", "HML_DOVE_FINE": "500118158"}
        prova(f"{quando}: a mano, tutto il disco", *a_mano(dev))
        prova(f"{quando}: a mano, tutto il disco (HML_DOVE=intero)", *a_mano(dev, HML_DOVE="intero"))
        prova(f"{quando}: a mano, spazio libero", *a_mano(dev, HML_DOVE="libero", **liberi))
        for n, che in ((1, "EFI"), (2, "riservata"), (3, "Windows"), (5, "ripristino")) + (((4, "MACOS"),) if quando != "col blocco" else ()):
            prova(f"{quando}: a mano, partizione {n} ({che})", *a_mano(dev, HML_DOVE="partizione", HML_DOVE_PARTE=str(n), HML_DOVE_TABELLA=tab))
        for che, extra in (("tutto il disco", {}), ("spazio libero", dict(liberi, HML_DOVE="libero")),
                           ("Windows", {"HML_DOVE": "partizione", "HML_DOVE_PARTE": "3", "HML_DOVE_TABELLA": tab})):
            ok, why = hana.start("scrivi", dev, extra=dict(hana.disk_identity(disco), **extra))
            if ok:
                time.sleep(20)
            prova(f"{quando}: hana.start, {che}", 0 if ok else 1, why)

    tab = acc.impronta(acc.leggi_tabella(dev))
    hana.sync_scripts()
    g = guida("guarda", dev)
    dici("GUIDA senza blocco:", json.dumps(g, ensure_ascii=False)[-2500:])
    prova("senza blocco: la guida non fa scegliere nessun disco", 1 if g.get("dischi") == {} and "BLOCCATO" in " ".join(g["testi"]) else 0, "")
    tutti("senza blocco", tab)
    for n, che in ((1, "EFI"), (2, "riservata"), (3, "Windows"), (5, "ripristino")):
        prova(f"blocca la {n} ({che})", *carica("blocca", f"{dev}{n}", {3: "Windows", 5: "Ripristino"}.get(n, "ESP")))
    prova("blocca la 4 con l'etichetta sbagliata", *carica("blocca", f"{dev}4", "Windows"))
    prova("blocca la 4 senza etichetta", *carica("blocca", f"{dev}4"))
    subprocess.run(["mkdir", "-p", "/root/m4"])
    subprocess.run(["mount", "-t", "vfat", "-o", "ro", f"{dev}4", "/root/m4"])
    prova("blocca la 4 mentre è aperta", *carica("blocca", f"{dev}4", "MACOS"))
    subprocess.run(["umount", "/root/m4"])
    # dischi finti in memoria: una FAT32 con la cartella Windows si rifiuta, una exFAT vuota, una APFS e una vuota si riconoscono
    # (si fermano solo per l'etichetta sbagliata)
    for che, prepara, atteso in (("FAT32 con Windows", "mkfs.vfat -F 32 $L >/dev/null; mount -t vfat $L /root/m4; mkdir /root/m4/WINDOWS; umount /root/m4", "di Windows"),
                                 ("BitLocker", "printf '\\353\\130\\220-FVE-FS-' | dd of=$L conv=notrunc 2>/dev/null", "BitLocker"),
                                 ("ext4", "mke2fs -q -t ext4 -E lazy_itable_init=1,nodiscard $L", "non riconosco"),
                                 ("APFS", "printf NXSB | dd of=$L bs=1 seek=32 conv=notrunc 2>/dev/null", "non è l'etichetta"),
                                 ("vuota", ":", "non è l'etichetta")):
        r = subprocess.run(["sh", "-c", f"rm -f /root/finto.img; truncate -s 60G /root/finto.img; sgdisk -n 1:0:0 -t 1:0700 -c 1:PROVA /root/finto.img >/dev/null; "
                            f"D=$(losetup -f); losetup -P $D /root/finto.img; partprobe $D; sleep 1; L=${{D}}p1; {prepara}; sync; echo $D"],
                           capture_output=True, text=True)
        d = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
        rc, testo = carica("blocca", f"{d}p1", "sbagliata")
        prova(f"disco finto, {che}", rc if atteso in testo else 0, testo + " " + r.stderr)
        subprocess.run(["losetup", "-d", d])
    subprocess.run(["rm", "-f", "/root/finto.img"])
    prova("salva-prima senza blocco", *carica("salva-prima", "/root"))

    rc, testo = carica("blocca", f"{dev}4", "MACOS")
    dici("BLOCCA uscita", rc, "\n" + testo)
    if rc or scritture(nome) != zero:
        male.append("blocca della 4")
    hana.sync_scripts()
    prova("salva-prima in memoria", *carica("salva-prima", "/root"))
    rc, testo = carica("salva-prima", "chiavetta")
    dici("SALVA-PRIMA uscita", rc, "\n" + testo)
    if rc:
        male.append("salva-prima")
    g = guida("guarda", dev)
    solo = list(g.get("dischi") or {}) == [dev] and list(g.get("posti") or {}) == ["partizione"] and list(g.get("partizioni") or {}) == ["4"]
    dici("GUIDA col blocco:", json.dumps({k: g.get(k) for k in ("dischi", "posti", "partizioni", "errore")}, ensure_ascii=False))
    dici("GUIDA testi:", "\n".join(g.get("testi") or []))
    prova("col blocco: la guida offre solo la partizione 4", 1 if solo else 0, "")
    tutti("col blocco", tab)
    prova("col blocco: a mano, la 4 ma con un'altra tabella", *a_mano(dev, HML_DOVE="partizione", HML_DOVE_PARTE="4", HML_DOVE_TABELLA="0123456789abcdef"))
    # un blocco falsificato verso Windows: lo ferma quello che c'è dentro la partizione
    f = Path(acc.FILE_BLOCCO)
    vero = f.read_text()
    b, t = json.loads(vero), acc.leggi_tabella(dev)
    for che, campi in (("falso verso Windows", {"n": 3}), ("con un inizio diverso", {"inizio": b["inizio"] + 8}), ("con un altro codice", {"partuuid": "0" * 36})):
        x = dict(b, **campi)
        if x["n"] == 3:
            q = next(q for q in t["parti"] if q["n"] == 3)
            x.update(partuuid=q["guid"], inizio=q["inizio"], fine=q["fine"], tipo=q["tipo"])
        for dove in (f, hana.chroot_dir() / "hml/blocco.json"):
            dove.write_text(json.dumps(x))
        prova(f"blocco {che}: a mano", *a_mano(dev, HML_DOVE="partizione", HML_DOVE_PARTE=str(x["n"]), HML_DOVE_TABELLA=tab))
    f.write_text(vero)
    (hana.chroot_dir() / "hml/blocco.json").write_text(vero)
    rc, testo = carica("confronta")
    dici("CONFRONTA uscita", rc, testo)
    if rc or scritture(nome) != zero:
        male.append("confronta")
    esito["rifiuti"] = {"male": male, "scritture": [zero, scritture(nome)]}
    dici("RIFIUTI FINITI:", "tutti respinti, nessuna scrittura sul disco" if not male else f"MALE: {male}")


def lancia(disco, dici):
    """La guida vera, in un processo a parte che resta aperto: (partita?, processo)."""
    uscita = open("/run/guida-pilota.txt", "w+")
    p = subprocess.Popen([sys.executable, str(P / "pilota_guida.py"), "installa", disco["dev"]], stdout=uscita, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, start_new_session=True, cwd="/")
    for _ in range(300):
        time.sleep(1)
        testo = Path("/run/guida-pilota.txt").read_text()
        if "GUIDA {" in testo or p.poll() is not None:
            break
    riga = next((x[6:] for x in testo.splitlines() if x.startswith("GUIDA ")), "")
    g = json.loads(riga) if riga else {"errore": testo[-1500:]}
    dici("GUIDA:", json.dumps({k: g.get(k) for k in ("dischi", "posti", "partizioni", "lanciata", "errore")}, ensure_ascii=False))
    dici("GUIDA testi:", "\n".join(g.get("testi") or []))
    return bool(g.get("lanciata")), p


def prepara(disco, dici, esito):
    for a in (("blocca", f"{disco['dev']}4", "MACOS"), ("salva-prima", "chiavetta")):
        rc, testo = carica(*a)
        dici(*a, "uscita", rc, "\n" + testo)
        if rc:
            return False, f"{a[0]} non riuscito", None
    ok, p = lancia(disco, dici)
    return ok, "" if ok else "la guida non ha lanciato l'installazione", p


def alla_copia(secondi=900):
    """Aspetta che stia copiando il contenitore (usb-disco) da qualche secondo."""
    for _ in range(secondi):
        if hana.progress().get("current") == "usb-disco":
            time.sleep(25)                      # il registro continua quello di prima: deve esserci ancora fra un po'
            if hana.running() and hana.progress().get("current") == "usb-disco":
                return True
        time.sleep(1)
    return False


def interrompi(guida_p, dici, esito):
    """Cade l'assistenza (kill -9 al suo programma, poi spegne tutti i comandi come fa quando si chiude), poi muore la guida."""
    agente = subprocess.Popen([sys.executable, "-c", AGENTE], start_new_session=True, stdout=subprocess.DEVNULL)
    durante = alla_copia()
    vivo = Path("/run/hml/agente-vivo").exists()
    pid = int(hana.pid_file().read_text())
    rc, testo = carica("applica")
    dici("applica durante la copia: uscita", rc, testo.splitlines()[-1] if testo else "")
    agente.send_signal(signal.SIGKILL)
    agente.wait()
    fermati = hc.spegni_tutto()
    time.sleep(3)
    dopo_agente = hana.running()
    guida_p.send_signal(signal.SIGKILL)
    guida_p.wait()
    time.sleep(5)
    dopo_guida = hana.running() and int(hana.pid_file().read_text()) == pid
    a = hana.progress().get("current")
    esito["interruzione"] = {"durante_la_copia": durante, "comando_acceso": vivo, "processi_fermati": fermati, "applica_rifiutato": rc != 0,
                             "viva_dopo_assistenza": dopo_agente, "viva_dopo_guida": dopo_guida}
    bene = durante and vivo and fermati > 0 and rc != 0 and dopo_agente and dopo_guida
    dici("INTERRUZIONE ASSISTENZA", "OK: la copia prosegue" if bene else "MALE", json.dumps(esito["interruzione"]), "passo", a)


def spezza(guida_p, dici, esito):
    """L'installazione stessa si ferma a metà copia (come se mancasse la corrente al programma); poi rimetti-tabella."""
    durante = alla_copia()
    os.killpg(int(hana.pid_file().read_text()), signal.SIGKILL)
    guida_p.send_signal(signal.SIGKILL)
    guida_p.wait()
    subprocess.run(["pkill", "-9", "qemu-img"])
    time.sleep(5)
    dici("INSTALLAZIONE SPEZZATA durante la copia:", durante, "ancora in corso:", hana.running())
    r = {}
    for a in ("stato", "confronta", "rimetti-tabella", "confronta"):
        r[a], testo = carica(a)
        dici(a, "uscita", r[a], "\n" + testo)
    esito["spezzata"] = {"durante_la_copia": durante, **r}
    ok, p = lancia(guida_p.disco, dici)
    dici("SPEZZATA E RIPRESA", "OK: rilanciata dalla guida" if ok and durante and not any(r.values()) else "MALE")
    return ok, p
