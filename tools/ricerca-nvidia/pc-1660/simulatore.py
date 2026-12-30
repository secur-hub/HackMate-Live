#!/usr/bin/env python3
"""Le partenze di gtx1660-simulatore.yml: macOS 27 in QEMU senza scheda NVIDIA, con e senza la collezione di prova.

  simulatore.py DISCO PEZZI USCITA      PEZZI: manifesto.json e la collezione; USCITA: schermate e seriali (privati)
Sullo schermo (pubblico) escono solo nomi, sì/no e minuti. Le scritture restano nel disco: serve la seconda partenza.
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


def metti(argomenti):
    """Come hmlnvidia.prepara (che qui non può girare: vuole la live e una scheda): la collezione per ultima."""
    riga = " ".join([*leggi("xargs.txt").decode().split(), *argomenti])
    for n, b in (("xreport", b"1\n"), ("xwatchdog-try", b"1200\n"), ("xargs-try.txt", riga.encode())):
        (OUT / "t").write_bytes(b)
        m("mcopy", "-o", "-i", EFI, OUT / "t", f"::/anathema/{n}")
    (OUT / "t").unlink()
    m("mcopy", "-o", "-i", EFI, PEZZI / MAN["collezione"]["file"], "::/anathema/xkc-try.bin")


def parti(nome, minuti=25):
    """Una partenza. Finita bene quando parte loginwindow e passano due minuti senza panic."""
    intel = "GenuineIntel" in Path("/proc/cpuinfo").read_text()
    ser, qmp, var = OUT / f"{nome}.txt", OUT / "qmp", OUT / "vars.fd"
    var.write_bytes(Path("/usr/share/OVMF/OVMF_VARS_4M.fd").read_bytes())
    qmp.unlink(missing_ok=True)
    p = subprocess.Popen([
        "qemu-system-x86_64", "-machine", "q35,accel=kvm", "-cpu", "Haswell-noTSX-IBRS,stepping=3,kvm=on,+invtsc" if intel else "EPYC-Rome,kvm=on",
        "-m", "8G", "-smp", "1", "-vga", "std", "-display", "none", "-nic", "none", "-serial", f"file:{ser}", "-qmp", f"unix:{qmp},server,nowait",
        "-drive", "if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd", "-drive", f"if=pflash,format=raw,file={var}",
        "-device", "qemu-xhci,id=x", "-device", "usb-kbd,bus=x.0", "-drive", f"file={DISCO},format=raw,if=none,id=u,cache=unsafe",
        "-device", "usb-storage,bus=x.0,drive=u,bootindex=0"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    t0, visto, panico = time.time(), 0.0, False
    while p.poll() is None and time.time() - t0 < minuti * 60:
        time.sleep(5)
        t = ser.read_text(errors="replace") if ser.exists() else ""
        panico = "panic(" in t
        if not visto and re.search(r"loginwindow|WindowServer", t):
            visto = time.time()
        if panico or visto and time.time() - visto > 120:
            break
    if p.poll() is None:
        try:
            with socket.socket(socket.AF_UNIX) as s:
                s.settimeout(20)
                s.connect(str(qmp))
                f = s.makefile("rw")
                f.readline()
                for c in ({"execute": "qmp_capabilities"}, {"execute": "screendump", "arguments": {"filename": str(OUT / f"{nome}.ppm")}}):
                    f.write(json.dumps(c) + "\n")
                    f.flush()
                    f.readline()
                time.sleep(3)
        except OSError as e:
            print("schermata non presa:", type(e).__name__)
        p.send_signal(signal.SIGKILL)
        p.wait()
    return {"schermo": bool(visto), "panic": panico, "minuti": round((visto or time.time()) - t0) // 60, "seriale": ser.read_text(errors="replace")}


def main():
    import hashlib
    stabile = {n: hashlib.sha256(leggi(n)).hexdigest() for n in ("xkc.bin", "xargs.txt")}
    if stabile["xkc.bin"] not in MAN["stabili"]:
        sys.exit("la collezione del disco non è quella del manifesto")
    male = 0
    print("| partenza | schermo di macOS | panic | minuti | prova usata | stabile intatta | NVClean |\n|---|---|---|---|---|---|---|")
    for nome, arg in (("normale-1", None), ("prova-nvc0", ["nvc=0"]), ("normale-2", None), ("prova-senza-scheda", []), ("normale-3", None)):
        if arg is not None:
            metti(arg)
        r = parti(nome)
        e = elenco()
        usata = arg is None or ({"xkc-tried.bin", "xargs-tried.txt"} <= e and not {"xkc-try.bin", "xargs-try.txt"} & e)
        intatta = {n: hashlib.sha256(leggi(n)).hexdigest() for n in stabile} == stabile
        nv = "acceso lo schermo?!" if "display: lit" in r["seriale"] else "fermo"
        bene = r["schermo"] and not r["panic"] and usata and intatta and nv == "fermo"
        male += not bene
        print(f"| {nome} | {'sì' if r['schermo'] else 'NO'} | {'SÌ' if r['panic'] else 'no'} | {r['minuti']} | {'-' if arg is None else 'sì' if usata else 'NO'} | {'sì' if intatta else 'NO'} | {nv} |", flush=True)
    sys.exit(1 if male else 0)


main()
