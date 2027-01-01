#!/usr/bin/env python3
"""Le partenze di gtx1660-simulatore.yml: macOS 27 in QEMU senza scheda NVIDIA, con e senza la collezione di prova.

  simulatore.py DISCO PEZZI USCITA      PEZZI: manifesto.json e la collezione; USCITA: schermate e seriali (privati)
Sullo schermo (pubblico) escono solo nomi, sì/no, numeri e quali fra le parole di SCRIVANIA e ACCESSO si leggono. Le scritture restano nel disco: serve la seconda partenza.
"""
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageOps

DISCO, PEZZI, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
MAN = json.loads((PEZZI / "manifesto.json").read_text())
EFI = f"{DISCO}@@20480"
os.environ["MTOOLS_SKIP_CHECK"] = "1"
OUT.mkdir(parents=True, exist_ok=True)


def m(*a, ok=True):
    r = subprocess.run([str(x) for x in a], capture_output=True)
    if ok and r.returncode:
        sys.exit(f"{a[0]}: {r.stderr.decode(errors='replace')[-300:]}")
    return r.stdout


def leggi(n):
    return m("mcopy", "-n", "-i", EFI, f"::/anathema/{n}", "-", ok=False)


def elenco():
    return {r.rsplit("/", 1)[1].strip().lower() for r in m("mdir", "-b", "-i", EFI, "::/anathema").decode().splitlines() if "/anathema/" in r}


def metti(argomenti, secondi=1200):
    """Come hmlnvidia.prepara (che qui non può girare: vuole la live e una scheda): la collezione per ultima."""
    riga = " ".join([*leggi("xargs.txt").decode().split(), *argomenti])
    for n, b in (("xreport", b"1\n"), ("xwatchdog-try", b"%d\n" % secondi), ("xargs-try.txt", riga.encode())):
        (OUT / "t").write_bytes(b)
        m("mcopy", "-o", "-i", EFI, OUT / "t", f"::/anathema/{n}")
    (OUT / "t").unlink()
    m("mcopy", "-o", "-i", EFI, PEZZI / MAN["collezione"]["file"], "::/anathema/xkc-try.bin")


# Le scritte che dicono dove si è arrivati, lette nella schermata: il nome WindowServer nella seriale non basta, può restare tutto nero
SCRIVANIA = {"finder", "archivio", "file", "modifica", "vista", "vai", "finestra", "aiuto", "edit", "view", "window", "help"}
ACCESSO = {"password", "inserisci", "annulla", "enter", "accedi", "login", "spegni", "riavvia"}


def fotografa(qmp, dove):
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(20)
            s.connect(str(qmp))
            f = s.makefile("rw")
            f.readline()
            for c in ({"execute": "qmp_capabilities"}, {"execute": "screendump", "arguments": {"filename": str(dove)}}):
                f.write(json.dumps(c) + "\n")
                f.flush()
                f.readline()
            time.sleep(2)
        return dove.exists()
    except OSError as e:
        print("schermata non presa:", type(e).__name__)
        return False


def guarda(foto):
    """(che cosa si vede, colori, parole riconosciute): «scrivania» con tre voci della barra dei menu, «accesso» con una della pagina di accesso."""
    im = Image.open(foto).convert("RGB")
    colori = len(im.getcolors(1 << 24) or [])
    if colori < 200:
        return "", colori, []
    # il doppio non basta: nella prova 52992116633 la pagina della password c'era in 5 schermate su 5 e ne leggeva 2
    g, t = ImageOps.autocontrast(im.convert("L").resize((im.width * 3, im.height * 3))), ""
    for v in (g, ImageOps.invert(g)):
        v.save(OUT / "grande.png")
        t += " " + subprocess.run(["tesseract", str(OUT / "grande.png"), "-", "-l", "ita+eng", "--psm", "11"], capture_output=True).stdout.decode(errors="replace")
    (OUT / "grande.png").unlink()
    lette = set(re.findall(r"[a-zà-ù]{3,}", t.lower()))
    s, a = sorted(lette & SCRIVANIA), sorted(lette & ACCESSO)
    return "scrivania" if len(s) >= 3 else "accesso" if a else "", colori, s + a


def accendi(ser, qmp, piu=()):
    """QEMU con il disco della prova; piu: altri argomenti (un'altra chiavetta)."""
    intel, var = "GenuineIntel" in Path("/proc/cpuinfo").read_text(), OUT / "vars.fd"
    var.write_bytes(Path("/usr/share/OVMF/OVMF_VARS_4M.fd").read_bytes())
    qmp.unlink(missing_ok=True)
    return subprocess.Popen([
        "qemu-system-x86_64", "-machine", "q35,accel=kvm", "-cpu", "Haswell-noTSX-IBRS,stepping=3,kvm=on,+invtsc" if intel else "EPYC-Rome,kvm=on",
        "-m", "8G", "-smp", "4,sockets=1,cores=2,threads=2", "-vga", "std", "-display", "none", "-nic", "none", "-serial", f"file:{ser}", "-qmp", f"unix:{qmp},server,nowait",
        "-drive", "if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd", "-drive", f"if=pflash,format=raw,file={var}",
        "-device", "qemu-xhci,id=x", "-device", "usb-kbd,bus=x.0", "-drive", f"file={DISCO},format=raw,if=none,id=u,cache=unsafe",
        "-device", "usb-storage,bus=x.0,drive=u,bootindex=0", *piu], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def parti(nome, minuti):
    """Una partenza. Finita bene quando nella schermata si leggono la scrivania o la pagina di accesso, e un minuto dopo ci sono ancora, senza panic."""
    ser, qmp = OUT / f"{nome}.txt", OUT / "qmp"
    p = accendi(ser, qmp)
    t0, visto, panico, che, colori, parole, tappe = time.time(), 0.0, False, "", 0, [], []
    foto = OUT / f"{nome}.ppm"
    while p.poll() is None and time.time() - t0 < minuti * 60:
        time.sleep(15)
        panico = "panic(" in (ser.read_text(errors="replace") if ser.exists() else "")
        if panico:
            break
        if qmp.exists() and fotografa(qmp, foto):
            prima = colori
            che, colori, parole = guarda(foto)
            if abs(colori - prima) > max(20, prima // 4):
                tappe.append(f"{round(time.time() - t0)}s:{colori}")
            if not che:
                visto = 0.0
            elif not visto:
                visto = time.time()
            elif time.time() - visto > 60:
                break
    vivo = p.poll() is None
    if vivo:
        p.send_signal(signal.SIGKILL)
        p.wait()
    seriale = ser.read_text(errors="replace") if ser.exists() else ""
    return {"schermo": che if vivo and visto and time.time() - visto > 60 else "", "panic": panico or "panic(" in seriale, "tappe": tappe,
            "parole": parole, "secondi": round((visto or time.time()) - t0), "seriale": seriale}


def main():
    import hashlib
    stabile = {n: hashlib.sha256(leggi(n)).hexdigest() for n in ("xkc.bin", "xargs.txt")}
    if stabile["xkc.bin"] not in MAN["stabili"]:
        sys.exit("la collezione del disco non è quella del manifesto")
    male = 0
    print("| partenza | schermata, ancora lì dopo un minuto | panic | secondi | colori nel tempo | parole lette | prova usata | stabile intatta | NVClean |\n|---|---|---|---|---|---|---|---|---|")
    for nome, arg in (("normale-1", None), ("prova-nvc0", ["nvc=0"]), ("normale-2", None), ("prova-senza-scheda", []), ("normale-3", None)):
        if arg is not None:
            metti(arg)
        # la prima partenza di un macOS appena scritto è la più lunga; quella di prova la chiude il guardiano a 20 minuti
        r = parti(nome, 19 if arg is not None else 45 if nome == "normale-1" else 35)
        e = elenco()
        usata = arg is None or ({"xkc-tried.bin", "xargs-tried.txt"} <= e and not {"xkc-try.bin", "xargs-try.txt"} & e)
        intatta = {n: hashlib.sha256(leggi(n)).hexdigest() for n in stabile} == stabile
        nv = "acceso lo schermo?!" if "display: lit" in r["seriale"] else "fermo"
        bene = bool(r["schermo"]) and not r["panic"] and usata and intatta and nv == "fermo"
        male += not bene
        print(f"| {nome} | {r['schermo'] or 'NO'} | {'SÌ' if r['panic'] else 'no'} | {r['secondi']} | {' '.join(r['tappe'][-8:]) or '-'} | {' '.join(r['parole']) or '-'} | {'-' if arg is None else 'sì' if usata else 'NO'} | {'sì' if intatta else 'NO'} | {nv} |", flush=True)
    sys.exit(1 if male else 0)


if __name__ == "__main__":
    main()
