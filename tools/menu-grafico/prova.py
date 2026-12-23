#!/usr/bin/env python3
"""Avvia il menu in QEMU: con il tema, senza tema e con la voce su un secondo disco.

Uso: prova.py CARTELLA_EFI CARTELLA_RESOURCES USCITA
Le voci sono copie di hml-menu-prova.efi, che scrive sulla seriale da quale file è partito. Niente da Apple.
"""
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

EFI, RISORSE, USCITA = (Path(a).resolve() for a in sys.argv[1:4])
OVMF = Path("/usr/share/OVMF")
CFG = "attesa={attesa}\nvoce=macOS|apple|\\EFI\\prova\\mac.efi\nvoce=Windows|windows|\\EFI\\Microsoft\\Boot\\bootmgfw.efi\n" \
      "voce=Manca|altro|\\EFI\\non\\esiste.efi\n"


def disco(file: Path, contenuto: dict, cartelle=()):
    subprocess.run(["truncate", "-s", "64M", file], check=True)
    subprocess.run(["mformat", "-i", file, "-F", "::"], check=True)
    fatte = set()
    for dest in list(contenuto) + [d + "/x" for _, d in cartelle]:
        parti = dest.split("/")[:-1]
        for n in range(1, len(parti) + 1):
            d = "/".join(parti[:n])
            if d not in fatte:
                subprocess.run(["mmd", "-i", file, "::" + d], check=True)
                fatte.add(d)
    for dest, src in contenuto.items():
        if isinstance(src, str):
            p = file.with_suffix(".tmp")
            p.write_text(src)
            src = p
        subprocess.run(["mcopy", "-i", file, src, "::" + dest], check=True)
    for src, dest in cartelle:
        subprocess.run(["mcopy", "-s", "-i", file, src, "::" + dest + "/"], check=True)


class Prova:
    def __init__(self, nome: str, tema: bool, attesa: int = 0):
        self.d = USCITA / nome
        self.d.mkdir(parents=True, exist_ok=True)
        menu, prova = EFI / "hml-menu.efi", EFI / "hml-menu-prova.efi"
        res = "EFI/hml-menu/Resources"
        disco(self.d / "a.img", {"EFI/BOOT/BOOTX64.EFI": menu, "EFI/hml-menu/menu.cfg": CFG.format(attesa=attesa),
                                 "EFI/prova/mac.efi": prova},
              [(RISORSE / "Image/Acidanthera/GoldenGate", res + "/Image/Acidanthera"),
               (RISORSE / "Font", res)] if tema else [])
        disco(self.d / "b.img", {"EFI/Microsoft/Boot/bootmgfw.efi": prova})
        vars_ = self.d / "vars.fd"
        vars_.write_bytes((OVMF / "OVMF_VARS_4M.fd").read_bytes())
        self.testo = ""
        self.q = subprocess.Popen(
            ["qemu-system-x86_64", "-enable-kvm", "-m", "512", "-display", "none", "-device", "VGA,xres=1920,yres=1280,edid=on",
             "-drive", f"if=pflash,format=raw,readonly=on,file={OVMF}/OVMF_CODE_4M.fd",
             "-drive", f"if=pflash,format=raw,file={vars_}", "-net", "none", "-serial", "stdio",
             "-drive", f"format=raw,file={self.d}/a.img", "-drive", f"format=raw,file={self.d}/b.img",
             "-monitor", f"unix:{self.d}/mon,server,nowait"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL)
        threading.Thread(target=self._leggi, daemon=True).start()

    def _leggi(self):
        for pezzo in iter(lambda: self.q.stdout.read1(4096), b""):
            self.testo += re.sub(r"\x1b\[[0-9;=?]*[A-Za-z]", "", pezzo.decode("utf-8", "replace"))

    def monitor(self, comando: str):
        with socket.socket(socket.AF_UNIX) as s:
            s.connect(str(self.d / "mon"))
            s.sendall(comando.encode() + b"\n")
            time.sleep(0.4)

    def foto(self, nome: str) -> Path:
        self.monitor(f"screendump {self.d}/{nome}.ppm")
        time.sleep(0.6)
        subprocess.run(["convert", self.d / f"{nome}.ppm", self.d / f"{nome}.png"], check=True)
        return self.d / f"{nome}.ppm"

    def aspetta(self, cosa: str, secondi: int = 20) -> bool:
        fine = time.time() + secondi
        while time.time() < fine:
            if cosa in self.testo:
                return True
            time.sleep(0.2)
        return False

    def chiudi(self):
        self.q.kill()
        (self.d / "seriale.txt").write_text(self.testo)
        for f in list(self.d.glob("*.img")) + list(self.d.glob("*.tmp")) + list(self.d.glob("mon")) + list(self.d.glob("*.ppm")) + list(self.d.glob("*.fd")):
            f.unlink()


def main() -> int:
    esiti = []

    def controlla(nome, ok):
        esiti.append(ok)
        print(("OK   " if ok else "NO   ") + nome, flush=True)

    p = Prova("tema", True)
    time.sleep(8)
    uno = p.foto("1-prima-voce").read_bytes()
    p.monitor("sendkey right")
    time.sleep(1)
    due = p.foto("2-seconda-voce").read_bytes()
    controlla("il menu disegna qualcosa", len(set(uno[20:])) > 50)
    controlla("la freccia sposta la scelta", uno != due)
    controlla("niente elenco di testo quando c'è il tema", "menu di avvio" not in p.testo)
    p.monitor("sendkey ret")
    controlla("Invio avvia la voce che sta sul secondo disco", p.aspetta("bootmgfw.efi", 10) and "PROVA AVVIATA" in p.testo)
    time.sleep(4)
    p.monitor("sendkey 1")
    controlla("dopo il ritorno, il numero 1 avvia la prima voce", p.aspetta("mac.efi", 10))
    time.sleep(4)
    p.monitor("sendkey 3")
    controlla("un file che non esiste viene detto", p.aspetta("NOT_FOUND", 10))
    time.sleep(5)
    controlla("e poi torna il menu", p.foto("3-ritorno").read_bytes() != b"" and p.q.poll() is None)
    p.chiudi()

    p = Prova("senza-tema", False)
    controlla("senza tema compare l'elenco di testo", p.aspetta("2. Windows"))
    p.foto("1-testo")
    p.monitor("sendkey 2")
    controlla("e avvia lo stesso", p.aspetta("PROVA AVVIATA", 10))
    p.chiudi()

    p = Prova("attesa", True, attesa=3)
    controlla("con attesa=3 parte da solo", p.aspetta("mac.efi"))
    p.chiudi()
    return 0 if all(esiti) else 1


if __name__ == "__main__":
    sys.exit(main())
