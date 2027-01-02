#!/usr/bin/env python3
"""banco.py DISCO NOME MINUTI: un avvio di macOS 27 in QEMU con il servizio di prova dentro (righe HMLBN sulla seriale), che si
spegne da solo. Scrive testo e numeri soltanto. Esce 1 se non arriva in fondo o se manca la Scrivania. Si usa anche da prova-2.py."""
import re
import subprocess
import sys
import time
from pathlib import Path

LAVORO = Path("/work")
INTEL = "GenuineIntel" in Path("/proc/cpuinfo").read_text()
CPU = "Haswell-noTSX-IBRS,stepping=3,kvm=on,+invtsc" if INTEL else "EPYC-Rome,kvm=on"


def prepara() -> None:
    subprocess.run(["docker", "build", "-q", "-t", "hml-qemu", "-"], check=True, stdout=subprocess.DEVNULL,
                   input=b"FROM alpine:3.25\nRUN apk add --no-cache qemu-system-x86_64 qemu-img ovmf\n")
    if not (LAVORO / "vars.fd").exists():
        subprocess.run(["docker", "run", "--rm", "-v", "/work:/work", "hml-qemu", "cp", "/usr/share/OVMF/OVMF_VARS.fd", "/work/vars.fd"], check=True)


def schermo() -> int:
    """Quanti colori ci sono sullo schermo: pochi il caricatore e la mela, migliaia la Scrivania. L'immagine si cancella."""
    ppm = LAVORO / "s.ppm"
    try:
        subprocess.run(["socat", "-", f"UNIX-CONNECT:{LAVORO}/mon.sock"], input=f"screendump {ppm}\n".encode(),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        time.sleep(1)
        px = ppm.read_bytes().split(b"\n", 3)[3]
        ppm.unlink()
        return len({px[i:i + 3] for i in range(0, len(px), 291)})
    except (OSError, IndexError, subprocess.SubprocessError):
        return 0


def accendi(disco, nome: str, minuti: float, fino: tuple = ("HMLBN CHIUSO",), altri: tuple = (), processori: int = 4, chiavetta: str = "") -> tuple[str, str]:
    """(come è finita, la seriale): «spento» (il computer si è spento o riavviato da solo), «messaggio» (uno dei testi fino),
    «panico», «tempo». altri: argomenti in più per QEMU. chiavetta: immagine di una
    chiavetta USB da cui partire, con il disco attaccato."""
    if chiavetta:
        altri = (*altri, "-drive", f"file={chiavetta},format=raw,if=none,id=ch", "-device", "usb-storage,drive=ch,bus=xhci.0,port=1,bootindex=0")
    log = LAVORO / f"serial-{nome}.log"
    log.unlink(missing_ok=True)
    (LAVORO / "mon.sock").unlink(missing_ok=True)
    subprocess.run(["docker", "rm", "-f", "vm"], capture_output=True)
    subprocess.run(["docker", "run", "-d", "--name", "vm", "--privileged", "--device", "/dev/kvm", "-v", "/work:/work", "hml-qemu",
                    "qemu-system-x86_64", "-machine", "q35,accel=kvm,smm=on", "-cpu", CPU, "-m", "8G",
                    "-smp", f"{processori},sockets=1" if processori < 4 else "4,sockets=1,cores=2,threads=2", "-vga", "none", "-nic", "none", "-display", "none",
                    "-global", "driver=cfi.pflash01,property=secure,value=on", "-global", "ICH9-LPC.acpi-pci-hotplug-with-bridge-support=off",
                    "-device", "pcie-root-port,id=peg,chassis=10,slot=10,addr=01.0", "-device", "VGA,bus=peg,edid=on,xres=1920,yres=1080",
                    "-drive", "if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE.fd",
                    "-drive", f"if=pflash,format=raw,file={LAVORO}/vars.fd", "-monitor", "unix:/work/mon.sock,server,nowait",
                    "-serial", f"file:{log}", "-no-reboot", "-device", "qemu-xhci,id=xhci", "-device", "usb-kbd,bus=xhci.0,port=3",
                    "-device", "usb-mouse,bus=xhci.0,port=4", "-drive", f"file={disco},format=raw,if=none,id=d2,discard=unmap",
                    "-device", f"ide-hd,drive=d2,bus=ide.2,bootindex={1 if chiavetta else 0}", *altri], check=True, stdout=subprocess.DEVNULL)
    inizio, come, detto, ultima = time.time(), "tempo", 0, 0.0
    while time.time() - inizio < minuti * 60:
        time.sleep(3)
        if subprocess.run(["docker", "inspect", "-f", "{{.State.Running}}", "vm"], capture_output=True, text=True).stdout.strip() != "true":
            come = "spento"
            break
        testo = log.read_text(errors="replace") if log.exists() else ""
        if come == "tempo" and re.search(r"^panic\(cpu", testo, re.M):
            come, ultima = "panico", time.time()
        elif come == "tempo" and any(f in testo for f in fino):
            come, ultima = "messaggio", time.time()
        # al messaggio «chiuso» segue lo spegnimento vero: il disco va lasciato finire
        if come != "tempo" and time.time() - ultima > (90 if "HMLBN CHIUSO" in testo else 8):
            break
        if (time.time() - inizio) // 180 > detto:
            detto += 1
            print(f"    {detto * 3} min: {schermo()} colori, seriale {len(testo.splitlines())} righe", flush=True)
    testo = log.read_text(errors="replace") if log.exists() else ""
    if not testo:
        r = subprocess.run(["docker", "logs", "vm"], capture_output=True, text=True)
        print("    QEMU: " + (r.stderr or r.stdout)[-600:])
    subprocess.run(["docker", "kill", "vm"], capture_output=True)
    subprocess.run(["docker", "rm", "-f", "vm"], capture_output=True)
    print(f"  [{nome}] {come} dopo {time.time() - inizio:.0f} s, seriale {len(testo.splitlines())} righe", flush=True)
    return come, testo


def racconta(testo: str) -> None:
    righe = list(dict.fromkeys(r.strip() for r in re.findall(r"HMLBN [^\n]*", testo)))
    print("\n".join("    " + r[:240] for r in righe))
    for r in testo.splitlines():
        if re.search(r"^update |going back|half removed|way back|did not start|sandbox|^panic\(cpu", r) and "HMLBN" not in r:
            print("    registro: " + r[:200])


if __name__ == "__main__":
    print(f"processore simulato {CPU}")
    prepara()
    come, testo = accendi(sys.argv[1], sys.argv[2], float(sys.argv[3]))
    racconta(testo)
    buono = "HMLBN ESITO scrivania SI" in testo and "HMLBN CHIUSO" in testo
    if not buono:
        print("    ultime righe:\n" + "\n".join("      " + r[:180] for r in testo.splitlines()[-40:]))
    print(f"ESITO {sys.argv[2]}: " + ("macOS arriva alla Scrivania e in fondo alla prova SI" if buono else f"NO ({come})"))
    sys.exit(not buono)
