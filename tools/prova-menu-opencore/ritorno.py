#!/usr/bin/env python3
"""Perché, scelta la voce «dmg», si torna a un menu senza la chiavetta? Prova i casi possibili in QEMU.

Uso: ritorno.py <cartella di lavoro di prepara.py> <caso>
La chiavetta è quella vera (menu di testo, registro su file) con un dmg FINTO: niente da Apple.
Casi:  senza-dmg   si sceglie «HACKINTOSH (external)», cioè OpenCore stesso
       dmg         si sceglie il dmg, che non è valido
       tolta-menu  si toglie la chiavetta mentre il menu è fermo, poi si sceglie il dmg
       tolta-carica  si toglie la chiavetta mentre il dmg si sta leggendo
       errore-lettura  la chiavetta resta collegata ma un settore del dmg non si legge
       interno     il recovery sta sul disco interno e non sulla chiavetta: la voce compare? si legge?
"""
import os, plistlib, shutil, socket, subprocess, sys, time
from pathlib import Path

W, caso = Path(sys.argv[1]), sys.argv[2]
D = W / "ritorno" / caso
D.mkdir(parents=True, exist_ok=True)
OFF = 2048 * 512


def x(*a, **k):
    return subprocess.run([str(i) for i in a], check=True, **k)


def disco(nome, mega, etichetta, roba):
    img = D / nome
    with open(img, "wb") as fh:
        fh.truncate(mega << 20)
    x("sgdisk", "-n", "1:2048:0", "-t", "1:EF00", "-c", f"1:{etichetta}", img, stdout=subprocess.DEVNULL)
    x("mkfs.vfat", "-F", "32", "-n", etichetta, "--offset", "2048", img, ((mega << 20) - OFF - 34 * 512) // 1024, stdout=subprocess.DEVNULL)
    for r in roba:
        x("mcopy", "-s", "-i", f"{img}@@{OFF}", r, "::/", env={**os.environ, "MTOOLS_SKIP_CHECK": "1"})
    return img


st = D / "st"
shutil.copytree(W / "chiavetta" / "EFI", st / "EFI")
p = st / "EFI/OC/config.plist"
c = plistlib.loads(p.read_bytes())
c["Misc"]["Boot"].update(PickerMode="Builtin", Timeout=0)      # come adesso sulla chiavetta vera
p.write_bytes(plistlib.dumps(c))
r = st / "com.apple.recovery.boot"
r.mkdir()
with open(r / "BaseSystem.dmg", "wb") as fh:
    fh.truncate(400 << 20)
(r / "BaseSystem.chunklist").write_bytes(bytes(3352))
win = D / "win" / "EFI/Microsoft/Boot"
win.mkdir(parents=True)
shutil.copy(st / "EFI/BOOT/BOOTx64.efi", win / "bootmgfw.efi")
sul_disco = caso == "interno"
stick = disco("stick.img", 1024, "HACKINTOSH", [st / "EFI"] + ([] if sul_disco else [r]))
interno = disco("interno.img", 1024, "MACOS", [D / "win" / "EFI"] + ([r] if sul_disco else []))
unita = f"driver=raw,file={stick}"
if caso == "errore-lettura":
    unita = f"driver=raw,file.driver=blkdebug,file.image.driver=file,file.image.filename={stick}"
    for k, v in dict(event="none", iotype="read", sector=OFF // 512 + (300 << 11), errno=5).items():
        unita += f",file.inject-error.0.{k}={v}"
shutil.copy("/usr/share/OVMF/OVMF_VARS_4M.fd", D / "vars.fd")
mon = D / "mon"
q = subprocess.Popen(["qemu-system-x86_64", "-machine", "q35,accel=kvm", "-cpu", "host", "-smp", "1", "-m", "3072", "-nic", "none", "-display", "none",
    "-drive", "if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd", "-drive", f"if=pflash,format=raw,file={D}/vars.fd",
    "-vga", "none", "-device", "VGA,edid=on,xres=1280,yres=800,vgamem_mb=64", "-device", "qemu-xhci", "-device", "usb-kbd",
    "-drive", f"if=none,id=u,{unita},throttling.bps-read=41943040", "-device", "usb-storage,id=stick,drive=u,removable=on,bootindex=0",
    "-drive", f"if=none,id=i,format=raw,file={interno}", "-device", "ide-hd,drive=i,bus=ide.0",
    "-serial", f"file:{D}/seriale.log", "-monitor", f"unix:{mon},server,nowait"])
t0 = time.time()


def di(cmd):
    s = socket.socket(socket.AF_UNIX)
    s.connect(str(mon))
    s.settimeout(1)
    s.sendall((cmd + "\n").encode())
    try:
        while s.recv(4096):
            pass
    except OSError:
        pass
    s.close()


def foto(nome):
    di(f"screendump {D}/s.ppm")
    subprocess.run(["convert", str(D / "s.ppm"), str(D / f"{nome}.png")])
    print(f"{time.time() - t0:5.1f}s foto {nome}", flush=True)


time.sleep(22)
foto("1-menu")
if caso == "tolta-menu":
    di("device_del stick")
    print("chiavetta tolta", flush=True)
    time.sleep(2)
di("sendkey " + ("1" if caso == "senza-dmg" else "2"))
if caso == "tolta-carica":
    time.sleep(3)
    di("device_del stick")
    print("chiavetta tolta durante la lettura", flush=True)
for n in range(2, 8):
    time.sleep(6)
    foto(f"{n}-dopo")
di("quit")
q.wait(20)
env = {**os.environ, "MTOOLS_SKIP_CHECK": "1"}
subprocess.run(f"mcopy -n -i '{stick}@@{OFF}' '::/opencore-*.txt' '{D}/'", shell=True, env=env)
for n in ("stick.img", "interno.img", "vars.fd", "s.ppm"):
    (D / n).unlink(missing_ok=True)
for n in ("st", "win"):
    shutil.rmtree(D / n)
