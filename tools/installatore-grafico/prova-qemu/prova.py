#!/usr/bin/env python3
"""Avvia la ISO in QEMU con l'installatore grafico in modalità di prova e fotografa lo schermo.

    prova.py FILE.iso CARTELLA_DISCHI CARTELLA_ESITO [LARGHEZZAxALTEZZA] [--breve] [--terminale]

Il kernel e l'initramfs si prendono dalla ISO e si avviano con «-kernel», con le opzioni della voce «Installa macOS 27
(grafico)» del menu più hml.installatore=auto: scrittura finta (installatore_prova.py) e la pagina che avanza da sola
(installatore_autopilota.js). Dischi finti: dischi-finti.sh. Le immagini (qemu-NN-SECONDI.png) cambiano solo quando cambia
lo schermo. In più, a metà, mouse e tastiera veri (QMP) per vedere che arrivano alla pagina.
Con --terminale (F36d) il pilota prova solo Strumenti → Terminale di root (hml.pilota=terminale), e se c'è mac.img fra i
dischi finti (una partizione di tipo APFS, senza niente di Apple) la si collega come secondo disco NVMe.
Solo libreria standard di Python, più QEMU, OVMF e sudo per aprire la ISO.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def ovmf() -> str:
    for f in ("/usr/share/OVMF/OVMF_CODE_4M.fd", "/usr/share/OVMF/OVMF_CODE.fd", "/usr/share/ovmf/OVMF.fd"):
        if os.path.isfile(f):
            return f
    sys.exit("OVMF non trovato")


def from_iso(iso: str, work: Path) -> tuple[Path, Path, str]:
    mnt = work / "iso"
    mnt.mkdir(parents=True, exist_ok=True)
    subprocess.run(["sudo", "mount", "-o", "loop,ro", iso, str(mnt)], check=True)
    try:
        kernel, initrd = work / "vmlinuz", work / "initramfs"
        shutil.copy(mnt / "boot/vmlinuz", kernel)
        shutil.copy(mnt / "boot/initramfs", initrd)
        cfg = (mnt / "boot/grub/grub.cfg").read_text(errors="replace")
        label = re.search(r"--label\s+(\S+)", cfg).group(1)
        kbd = (re.search(r"hml\.kbd=(\S+)", cfg) or [None, "it"])[1]
        entry = re.search(r'menuentry "Installazione grafica[^{]*\{\s*linux\s+\S+\s+([^\n]*)', cfg)
        print("voce del menu:", entry.group(0).splitlines()[0] if entry else "NON TROVATA")
    finally:
        subprocess.run(["sudo", "umount", str(mnt)], check=False)
    return kernel, initrd, f"hml.label={label} hml.kbd={kbd}"


class QMP:
    def __init__(self, path: str):
        for _ in range(100):
            try:
                self.s = socket.socket(socket.AF_UNIX)
                self.s.connect(path)
                break
            except OSError:
                time.sleep(0.1)
        self.f = self.s.makefile("rwb")
        self._read()
        self.cmd("qmp_capabilities")

    def _read(self) -> dict:
        while True:
            msg = json.loads(self.f.readline())
            if "event" not in msg:
                return msg

    def cmd(self, name: str, **args) -> dict:
        self.f.write(json.dumps({"execute": name, "arguments": args}).encode() + b"\n")
        self.f.flush()
        return self._read()

    def shot(self, path: Path) -> bool:
        r = self.cmd("screendump", filename=str(path), format="png")
        return "error" not in r

    def mouse(self, x: int, y: int, w: int, h: int, click: bool = False) -> None:
        ev = [{"type": "abs", "data": {"axis": "x", "value": int(x * 32767 / w)}},
              {"type": "abs", "data": {"axis": "y", "value": int(y * 32767 / h)}}]
        self.cmd("input-send-event", events=ev)
        if click:
            for down in (True, False):
                self.cmd("input-send-event", events=[{"type": "btn", "data": {"down": down, "button": "left"}}])
                time.sleep(0.05)

    def keys(self, *names: str) -> None:
        self.cmd("send-key", keys=[{"type": "qcode", "data": n} for n in names])


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    short = "--breve" in sys.argv
    terminal = "--terminale" in sys.argv
    iso, disks, out = args[0], Path(args[1]), Path(args[2])
    w, h = (int(x) for x in (args[3] if len(args) > 3 else "1280x800").split("x"))
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="hml-qemu-"))
    kernel, initrd, base = from_iso(iso, work)
    qmp_path = str(work / "qmp.sock")
    # hml.prova_pc=nuc8: la macchina virtuale non ha una grafica Intel; la modalità di prova fa finta di quella di un NUC8
    # (installatore_prova.PROVA_PC) perché il percorso automatico arrivi fino a «Impostazioni installazione»
    append = f"{base} log_buf_len=4M quiet loglevel=3 nomodeset hml.installatore=auto hml.prova_pc=nuc8 hml.lang=it"
    if terminal:
        append += " hml.pilota=terminale"
    cmd = ["qemu-system-x86_64", "-machine", "q35,accel=kvm", "-cpu", "host", "-m", "6144", "-smp", "4",
           "-drive", f"if=pflash,format=raw,readonly=on,file={ovmf()}",
           "-vga", "none", "-device", f"bochs-display,xres={w},yres={h}",
           "-kernel", str(kernel), "-initrd", str(initrd), "-append", append,
           "-cdrom", iso,
           "-device", "qemu-xhci,id=xhci", "-device", "usb-kbd", "-device", "usb-tablet",
           "-drive", f"file={disks / 'nvme.img'},format=raw,if=none,id=nv",
           "-device", "nvme,drive=nv,serial=FINTO0001",
           "-drive", f"file={disks / 'sata.img'},format=raw,if=none,id=sa", "-device", "ide-hd,drive=sa,bus=ide.1",
           "-drive", f"file={disks / 'usb.img'},format=raw,if=none,id=us",
           "-device", "usb-storage,drive=us,removable=on",
           "-drive", f"file={disks / 'piccola.img'},format=raw,if=none,id=pi",
           "-device", "usb-storage,drive=pi,removable=on",
           *(["-drive", f"file={disks / 'mac.img'},format=raw,if=none,id=mac", "-device", "nvme,drive=mac,serial=FINTOMAC1"]
             if terminal and (disks / "mac.img").exists() else []),
           "-netdev", "user,id=n0", "-device", "e1000e,netdev=n0",
           "-qmp", f"unix:{qmp_path},server=on,wait=off", "-display", "none",
           "-serial", f"file:{out / 'seriale.txt'}"]
    print(" ".join(cmd))
    vm = subprocess.Popen(cmd)
    q = QMP(qmp_path)
    total = 300 if short or terminal else 720
    start, last, n = time.time(), "", 0
    tmp = work / "s.png"
    did_input = False
    try:
        while time.time() - start < total and vm.poll() is None:
            time.sleep(2)
            if not q.shot(tmp) or not tmp.exists():
                continue
            digest = hashlib.sha256(tmp.read_bytes()).hexdigest()
            if digest != last:
                last = digest
                n += 1
                t = int(time.time() - start)
                shutil.copy(tmp, out / f"qemu-{n:02d}-{t:04d}s.png")
            # mouse e tastiera veri: il puntatore si muove sopra la pagina, e Tab sposta l'attenzione
            if not did_input and not terminal and time.time() - start > (100 if short else 150):
                did_input = True
                for i in range(10):
                    q.mouse(w // 4 + i * w // 20, h // 3 + i * h // 40, w, h)
                    time.sleep(0.1)
                q.keys("tab")
    finally:
        q.cmd("quit")
        try:
            vm.wait(20)
        except subprocess.TimeoutExpired:
            vm.kill()
    print(f"{n} immagini in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
