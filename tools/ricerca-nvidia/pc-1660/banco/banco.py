#!/usr/bin/env python3
"""Il banco della prova NVIDIA su GitHub Linux: chiavetta e dischi finti ma interi, in QEMU, con il codice della live.

  sudo -E banco.py CARTELLA      dopo attrezzi.sh (CARTELLA/uscita) e finti.py (CARTELLA/finti)

Che cosa c'è di vero: Alpine 3.25 con il kernel e i pacchetti della live, dischi USB e SATA, anathema-media e il caricatore di
Anathema 0.1.5 (con OVMF), la corrente tolta (QEMU ucciso) mentre si scrive. Di finto: macOS, le collezioni e il pacchetto.
Niente di Apple, niente di NVIDIA. Che una scheda vera parta, da qui non si vede.
"""
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

GPT = "16601660-AAAA-4BBB-8CCC-166016601660"       # come in finti.py
QUI = Path(__file__).resolve().parent
RADICE = QUI.parents[3]
W = Path(sys.argv[1]).resolve()
F, U = W / "finti", W / "uscita"
ESP = 20480
MB = 1 << 20
ESITI: list[tuple[str, bool, str]] = []


def sh(*a, ok=True, **k):
    r = subprocess.run([str(x) for x in a], capture_output=True, text=True, **k)
    if ok and r.returncode:
        sys.exit(f"{a[0]} {r.returncode}: {(r.stdout + r.stderr)[-1500:]}")
    return r.stdout + r.stderr


def sha(p):
    with open(p, "rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def copia(da, a):
    sh("cp", "--sparse=always", da, a)
    return a


def esito(nome, bene, nota=""):
    ESITI.append((nome, bool(bene), nota))
    print(f"{'BENE' if bene else 'MALE'}  {nome}  {nota}", flush=True)


# -- le immagini
def macchina():
    """La radice della macchina: Alpine 3.25 con i pacchetti di config/packages.txt (senza i firmware di rete) e la live."""
    r = W / "vm"
    pac = [x.split("#")[0].strip() for x in (RADICE / "config/packages.txt").read_text().splitlines()]
    pac = [x for x in pac if x and not x.startswith("linux-firmware")] + ["linux-firmware-none"]
    d = W / "docker"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir()
    shutil.copytree(RADICE / "rootfs-overlay/usr/local", d / "local")
    shutil.copytree(QUI, d / "banco")
    shutil.copy(F / "finti.json", d / "banco/")
    shutil.copytree(F / "registri", d / "banco/registri")
    (d / "Dockerfile").write_text(
        "FROM alpine:3.25\nRUN apk add --no-cache " + " ".join(pac) + "\nCOPY local /usr/local\nCOPY banco /banco\n"
        "RUN chmod +x /banco/*.sh && mkinitfs -F 'base ext4 virtio' -o /boot/banco.img $(ls /lib/modules)\n")
    sh("docker", "build", "-q", "-t", "banco-vm", d)
    c = sh("docker", "create", "banco-vm", "true").strip()
    r.mkdir()
    subprocess.run(f"docker export {c} | tar -x -C {r}", shell=True, check=True)
    print("pacchetti nella macchina:", sh("docker", "run", "--rm", "banco-vm", "sh", "-c", "apk info -v python3 busybox linux-lts util-linux-misc; du -sh /usr | cut -f1").split())
    shutil.copy(r / "boot/vmlinuz-lts", W / "vmlinuz")
    shutil.copy(r / "boot/banco.img", W / "initrd")
    sh("truncate", "-s", "3G", W / "vm.img")
    sh("mkfs.ext4", "-q", "-F", "-d", r, W / "vm.img")


def chiavetta():
    """Con lo script della chiavetta vera; al posto della ISO un piccolo disco GPT."""
    dati = W / "dati"
    (dati / "alpine").mkdir(parents=True)
    c = sh("docker", "create", "banco-attrezzi", "true").strip()
    subprocess.run(f"docker export {c} | tar -x -C {dati}/alpine", shell=True, check=True)
    for d in ("metal", "nvidia"):
        (dati / "alpine/work" / d).mkdir(parents=True)
    shutil.copy(U / "anathema-media", dati / "alpine/work/metal/")
    for n in ("manifesto.json", "xkc-nvclean.bin"):
        shutil.copy(F / n, dati / "alpine/work/nvidia/")
    iso, foglio = W / "finta.iso", W / "foglio"
    foglio.mkdir()
    shutil.copy(QUI.parent / "PER-CHI-STA-AL-PC.md", foglio / "LEGGIMI-PROVA.txt")
    shutil.copytree(F / "metal", foglio / "metal")
    sh("truncate", "-s", "20M", iso)
    sh("sgdisk", "-n", "1:2048:20000", "-t", "1:ef00", iso)
    print(sh("sh", QUI.parent / "chiavetta-prova.sh", iso, dati, foglio, W / "chiavetta.img"))
    # il controllo che ferma i file di NVIDIA
    (dati / "alpine/work/nvidia/gsp_tu10x.bin").write_bytes(b"x")
    r = subprocess.run(["sh", QUI.parent / "chiavetta-prova.sh", iso, dati, foglio, W / "no.img"], capture_output=True, text=True)
    esito("la chiavetta non si fa se fra i pezzi c'è un file di NVIDIA", r.returncode == 3 and not (W / "no.img").exists())
    (dati / "alpine/work/nvidia/gsp_tu10x.bin").unlink()
    # quello che fa il proprietario da Windows: copia il pacchetto nella cartella NVIDIA
    off = parte(W / "chiavetta.img", 2)
    sh("mcopy", "-i", f"{W}/chiavetta.img@@{off}", F / "pacchetto.run", f"::/NVIDIA/{json.loads((F / 'finti.json').read_text())['pacchetto'][0]}")
    print("HML-PROVA con il pacchetto e la cartella metal:", sh("mdir", "-i", f"{W}/chiavetta.img@@{off}", "::/").strip().splitlines()[-1].strip())


def chiavetta_da_consegnata():
    """chiavetta-metal.sh: dalla chiavetta senza Metal, già consegnata, a quella con Metal, senza rifare il disco di macOS."""
    vecchia, senza = W / "consegnata.img", W / "foglio-senza"
    senza.mkdir()
    sh("sh", QUI.parent / "chiavetta-prova.sh", W / "finta.iso", W / "dati", senza, vecchia)
    sh("bash", QUI.parent / "chiavetta-metal.sh", vecchia, W / "finta.iso", F / "metal", senza, W / "nuova.img")
    a, b = (sh("debugfs", "-R", "cat /alpine/work/nvidia/manifesto.json", f"{W}/{x}?offset={parte(W / x, 3)}").rpartition("}")[0] for x in ("consegnata.img", "nuova.img"))
    off = parte(W / "nuova.img", 2)
    esito("dalla chiavetta consegnata a quella con Metal: stesso manifesto, cartella metal intera", a == b and '"gpt"' in a and
          sh("mcopy", "-n", "-i", f"{W}/nuova.img@@{off}", "::/metal/SHA256", "-") == (F / "metal/SHA256").read_text() and
          "metal/i" in sh("mcopy", "-n", "-i", f"{W}/nuova.img@@{off}", "::/TOGLI-METAL.command", "-").replace('M/i', 'metal/i') and not sh("losetup", "-j", vecchia).strip())
    (F / "metal/m").rename(F / "m.via")
    r = subprocess.run(["bash", QUI.parent / "chiavetta-metal.sh", vecchia, W / "finta.iso", F / "metal", senza, W / "no.img"], capture_output=True, text=True)
    esito("  e non si fa se alla cartella metal manca un file", r.returncode == 2 and not (W / "no.img").exists())
    (F / "m.via").rename(F / "metal/m")
    for x in (vecchia, W / "nuova.img"):
        x.unlink()


def parte(img, n):
    return int(re.search(rf"First sector: (\d+)", sh("sgdisk", "-i", str(n), img)).group(1)) * 512


def metal_finto(*che, mac=None):
    """«i» e «m» veri di NVClean in un contenitore; mac: l'albero di macOS su cui lavorano."""
    dove = [x for n in ("System", "Library", "private", "usr/local/share") for x in ("-v", f"{mac}/{n}:/{n}")] if mac else []
    return sh("docker", "run", "--rm", *dove, "-v", f"{F}/metal:/Volumes/HML-PROVA/metal:ro", "-v", f"{QUI}:/b:ro", "-v", f"{QUI.parent}/comandi-metal:/comandi:ro", "-v", f"{F}/registri:/registri", "ubuntu:24.04",
              "bash", "/b/metal-finto.sh", *che)


def albero(img):
    """{percorso: tipo, permessi, grandezza, impronta} di tutto il volume, come lo legge anathema-media."""
    f = W / "parte.img"
    sh("dd", f"if={img}", f"of={f}", "bs=4M", f"skip={202 * MB}", f"count={900 * MB}", "iflag=skip_bytes,count_bytes", "conv=sparse")
    return {r.split("\t", 1)[0]: r.split("\t", 1)[1] for r in sh("docker", "run", "--rm", "-v", f"{W}:/w", "banco-attrezzi", "/w/uscita/anathema-media", "fsmanifest", "/w/parte.img").splitlines()[1:]}


def disco_mac(mac="mac", nome="mac.img"):
    apfs, img = W / "apfs.img", W / nome
    apfs.unlink(missing_ok=True)
    img.unlink(missing_ok=True)
    print(sh("docker", "run", "--rm", "-v", f"{W}:/w", "banco-attrezzi", "/w/uscita/anathema-media", "apfs-mkfs", "/w/apfs.img",
             "--blocks", str(900 * MB // 4096), "--name", "M27", "--from-dir", f"/w/finti/{mac}").strip())
    sh("truncate", "-s", str(1104 * MB), img)
    sh("sgdisk", "-U", GPT, "-a", "8", "-n", f"1:40:{40 + 200 * 2048 - 1}", "-t", "1:ef00", "-n", f"2:{202 * 2048}:{202 * 2048 + 900 * 2048 - 1}", "-t", "2:af0a", img)
    esp = W / "esp.img"
    sh("truncate", "-s", str(200 * MB), esp)
    sh("mkfs.vfat", "-F", "32", "-n", "ANATHEMA", esp)
    sh("mmd", "-i", esp, "::/EFI", "::/EFI/BOOT", "::/anathema")
    sh("mcopy", "-i", esp, U / "BOOTX64.EFI", "::/EFI/BOOT/BOOTX64.EFI")
    (F / "xkernel").write_bytes(b"questo non e' un kernel\n" * 1000)
    for n in ("xkc.bin", "xargs.txt", "xkernel", "hackmate-installato.json"):
        sh("mcopy", "-i", esp, F / n, f"::/anathema/{n}")
    for da, seek in ((esp, ESP), (apfs, 202 * MB)):
        sh("dd", f"if={da}", f"of={img}", "bs=4M", f"seek={seek}", "oflag=seek_bytes", "conv=notrunc,sparse")


def disco_windows():
    img = W / "windows.img"
    sh("truncate", "-s", "600M", img)
    sh("sgdisk", "-n", "1:2048:+100M", "-t", "1:ef00", "-n", "2:0:+16M", "-t", "2:0c01", "-n", "3:0:0", "-t", "3:0700", img)
    for n, crea in ((1, ["mkfs.vfat", "-F", "32"]), (3, ["mkfs.ntfs", "-q", "-F", "-L", "Windows"])):
        f, off = W / "p.img", parte(img, n)
        grande = int(re.search(r"Partition size: (\d+)", sh("sgdisk", "-i", str(n), img)).group(1)) * 512
        f.unlink(missing_ok=True)
        sh("truncate", "-s", str(grande), f)
        sh(*crea, f)
        if n == 1:
            sh("mmd", "-i", f, "::/EFI", "::/EFI/Microsoft")
        sh("dd", f"if={f}", f"of={img}", "bs=4M", f"seek={off}", "oflag=seek_bytes", "conv=notrunc,sparse")


# -- le macchine
def qemu(*disco, seriale, piu=(), lento=0):
    """disco: (file, 'usb' o 'sata', eventuale nome del modello); lento: byte al secondo in scrittura sul disco della prova."""
    seriale.write_text("")
    c = ["qemu-system-x86_64", "-machine", "q35,accel=kvm", "-cpu", "host", "-display", "none", "-nic", "none", "-no-reboot",
         "-serial", f"file:{seriale}", "-device", "qemu-xhci,id=x", *piu]
    for i, (f, come, *nome) in enumerate(disco):
        freno = f",throttling.bps-write={lento}" if lento and not re.search("chiavetta|windows|altro", Path(f).name) else ""
        nome = nome[0] if nome else f"BANCO {Path(f).stem}"
        c += ["-drive", f"file={f},format=raw,if=none,id=d{i},cache=writeback{freno}",
              "-device", f"usb-storage,bus=x.0,drive=d{i}" if come == "usb" else f"ide-hd,bus=ide.{i},drive=d{i},model={nome}"]
    return subprocess.Popen(c, stdout=subprocess.DEVNULL, stderr=open(W / "qemu.err", "w"))


def live(passi, *disco, taglio=None, lento=0, fermo=420, video=()):
    """Accende la live finta con questi passi. taglio: secondi dopo «SCRIVO» in cui va via la corrente. Torna il testo.
    video: con OVMF e queste schede video, per vedere una schermata d'avvio vera."""
    ser = W / "seriale.txt"
    uefi = []
    if video:
        vars_ = copia("/usr/share/OVMF/OVMF_VARS_4M.fd", W / "vars-live.fd")
        uefi = ["-drive", "if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd", "-drive", f"if=pflash,format=raw,file={vars_}",
                "-vga", "none", *[x for v in video for x in ("-device", v)]]
    p = qemu(*disco, seriale=ser, lento=lento, piu=[*uefi,
        "-smp", "2", "-m", "2048", "-kernel", str(W / "vmlinuz"), "-initrd", str(W / "initrd"),
        "-append", f"console=ttyS0 quiet root=/dev/vda rootfstype=ext4 rw modules=ext4,virtio_blk init=/banco/init.sh panic=5 prova={passi}",
        "-drive", f"file={W}/vm.img,format=raw,if=virtio,snapshot=on"])
    t0 = time.time()
    testo = lambda: ser.read_text(errors="replace")       # noqa: E731
    while p.poll() is None and time.time() - t0 < fermo:
        if taglio is not None and "SCRIVO" in testo():
            time.sleep(taglio)
            p.send_signal(signal.SIGKILL)
            p.wait()
            return testo()
        time.sleep(0.02 if taglio is not None else 0.3)
    if p.poll() is None:
        p.kill()
        p.wait()
    return testo()


def bene(testo, passi):
    return "BANCO fine" in testo and all(f"BANCO {x} ok" in testo for x in passi.split(",") if x != "ignoto")


def passo(nome, passi, *disco, **k):
    t = live(passi, *disco, **k)
    ok = bene(t, passi)
    righe = [r.strip() for r in t.splitlines() if r.startswith("BANCO")]
    esito(nome, ok, "" if ok else " / ".join(righe[-3:]))
    if not ok:
        print(t[-5000:], (W / "qemu.err").read_text()[-500:])
    return t


def efi(img):
    out = sh("mdir", "-b", "-i", f"{img}@@{ESP}", "::/anathema", ok=False)
    return {r.rsplit("/", 1)[1].strip().lower() for r in out.splitlines() if "/anathema/" in r}


def leggi(img, nome):
    f = W / "letto"
    f.unlink(missing_ok=True)
    sh("mcopy", "-n", "-i", f"{img}@@{ESP}", f"::/anathema/{nome}", f, ok=False)
    return sha(f) if f.exists() else ""


def stabile(img):
    return leggi(img, "xkc.bin") == sha(F / "xkc.bin") and leggi(img, "xargs.txt") == sha(F / "xargs.txt")


def apfs_sano(img):
    """apfsck sul contenitore: 0 = sano."""
    loop = sh("losetup", "--find", "--show", "-r", "-o", str(202 * MB), "--sizelimit", str(900 * MB), img).strip()
    r = subprocess.run([W / "apfsprogs/apfsck/apfsck", loop], capture_output=True, text=True)
    sh("losetup", "-d", loop)
    return r.returncode == 0, (r.stdout + r.stderr).strip()[-200:]


def caricatore(img, fino, massimo=150, lento=0, come="usb"):
    """Il caricatore vero di Anathema con OVMF, dal disco della prova, finché fino() è vera (o il tempo finisce). Poi via la corrente."""
    vars_ = copia("/usr/share/OVMF/OVMF_VARS_4M.fd", W / "vars.fd")
    p = qemu((img, come), seriale=W / "caricatore.txt", lento=lento, piu=[
        "-m", "4096", "-drive", "if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd", "-drive", f"if=pflash,format=raw,file={vars_}"])
    t0, visto = time.time(), False
    while time.time() - t0 < massimo and p.poll() is None and not visto:
        visto = fino()
        time.sleep(0.2)
    if visto and not lento:
        time.sleep(3)
    p.kill()
    p.wait()
    return visto


def testo_seriale():
    return (W / "caricatore.txt").read_text(errors="replace")


# -- le prove
def main():
    # Alpine degli attrezzi, come nella chiavetta vera
    sh("docker", "build", "-q", "-t", "banco-attrezzi", "-", input="FROM alpine:3.25\nRUN apk add --no-cache alpine-base bash mtools python3 util-linux libgcc\n")
    (F / "registri").mkdir()
    print(metal_finto("registri", "/registri"))
    macchina(), chiavetta(), disco_mac(), disco_windows()
    chiavetta_da_consegnata()
    chi, win = (W / "chiavetta.img", "usb"), (W / "windows.img", "sata")
    altro = (copia(W / "mac.img", W / "altro-macos.img"), "sata")        # l'altro macOS, uguale in tutto ma non nel codice GPT: il caso più difficile
    sh("sgdisk", "-U", "R", altro[0])
    interni = {f: sha(f) for f, _ in (win, altro)}
    vergine = W / "mac.img"

    a = copia(vergine, W / "a.img")
    t = passo("licenza rifiutata e pacchetto assente", "attrezzi,misura,senza_pacchetto,rifiuto", chi, (a, "usb"), win, altro)
    print("\n".join(r for r in t.splitlines() if re.match(r"BANCO (python|misura)|(impronta|licenza|firmware|partenza)\b", r)))
    esito("dopo il rifiuto il disco è identico a prima", sha(a) == sha(vergine))
    passo("licenza accettata, firmware, scheda assente, prova pronta", "firmware,firmware,senza_scheda,prepara", chi, (a, "usb"), win, altro)
    s, nota = apfs_sano(a)
    esito("il volume dopo la scrittura è sano (apfsck)", s, nota)
    con_prova = copia(a, W / "con-prova.img")
    passo("la live non sa da che disco è partita", "ignoto,mai_a_meta", chi, (a, "usb"), win, altro)

    # il caricatore vero: la prova vale per una partenza
    esito("caricatore: la prima partenza usa la prova e la toglie", caricatore(a, lambda: {"xkc-tried.bin", "xargs-tried.txt"} <= efi(a) and not {"xkc-try.bin", "xargs-try.txt"} & efi(a)),
          " ".join(sorted(efi(a))))
    esito("caricatore: xkc.bin e xargs.txt intatti", stabile(a))
    esito("caricatore: la copia usata è quella di prova", leggi(a, "xkc-tried.bin") == sha(F / "xkc-nvclean.bin"))
    prima = leggi(a, "xkc-tried.bin")
    t0 = time.time()
    caricatore(a, lambda: time.time() - t0 > 60)
    esito("caricatore: la seconda partenza è quella normale", stabile(a) and "xkc-try.bin" not in efi(a) and leggi(a, "xkc-tried.bin") == prima)
    esito("caricatore: è quello con le porte USB ricordate", "usbseen.txt".encode("utf-16-le") in (U / "BOOTX64.EFI").read_bytes())
    print("caricatore, schermata:", sh("mcopy", "-n", "-i", f"{a}@@{ESP}", "::/anathema/boot.log", "-", ok=False).split("framebuffer:")[-1][:80])
    print("caricatore, ultime righe:", [r for r in testo_seriale().splitlines() if r.strip()][-4:])

    # posto finito nella EFI fra la preparazione e la partenza
    b = copia(con_prova, W / "b.img")
    (W / "pieno").write_bytes(bytes(200 * MB))
    libero = int(re.sub(r"\D", "", re.search(r"([\d ]+) bytes free", sh("mdir", "-i", f"{b}@@{ESP}", "::/")).group(1)))
    os.truncate(W / "pieno", libero - 20 * MB)
    sh("mcopy", "-i", f"{b}@@{ESP}", W / "pieno", "::/pieno.bin")
    t0 = time.time()
    caricatore(b, lambda: time.time() - t0 > 75)
    # solo 20 MB liberi: la copia «tried» della collezione non ci sta, e il caricatore deve lasciare stare la prova
    esito("caricatore: con la EFI piena resta la collezione stabile", stabile(b) and "xkc-try.bin" in efi(b), " ".join(sorted(efi(b))))

    # la corrente va via mentre il caricatore rinomina
    c = copia(con_prova, W / "c.img")
    visto = caricatore(c, lambda: "xkc-tried.bin" in efi(c), lento=8 * MB)
    dopo = efi(c)
    ok = visto and stabile(c)
    caricatore(c, lambda: "xkc-tried.bin" in efi(c) and not {"xkc-try.bin", "xargs-try.txt"} & efi(c))
    esito("caricatore: corrente tolta mentre prende la prova, poi riparte", ok and stabile(c) and not {"xkc-try.bin", "xargs-try.txt"} & efi(c), " ".join(sorted(dopo & {"xkc-try.bin", "xkc-tried.bin", "xargs-try.txt"})))

    # le quattro fasi con i registri, e quello che resta sulla chiavetta
    g = copia(con_prova, W / "g.img")
    ch2 = (copia(chi[0], W / "chiavetta2.img"), "usb")
    passo("le sette fasi, tre non riuscite, i registri salvati", "annulla,giro", ch2, (g, "usb"), win, altro)
    print(sh("mdir", "-/", "-b", "-i", f"{ch2[0]}@@{parte(ch2[0], 2)}", "::/Registri"))
    s, nota = apfs_sano(g)
    esito("dopo il giro il volume è sano e la collezione stabile è intatta", s and stabile(g), nota)
    passo("i file di NVIDIA si tolgono", "firmware_tolto", ch2, (g, "usb"))

    # il livello Metal: lo mette «i», quello vero; lo toglie la chiavetta, e il volume torna quello di prima
    pulito = albero(vergine)
    for nome, che in (("installato", []), *((f"installazione uccisa alla mossa {n}", [str(n)]) for n in (1, 2, 3, 7, 11, 12)), ("sopra dei file che c'erano già", ["prima"])):
        mac = F / "mac-metal"
        sh("rm", "-rf", mac)
        sh("cp", "-a", F / "mac", mac)
        atteso = pulito
        if che == ["prima"]:
            che = []
            for f in ("Library/Anathema/Vulkan/lib/libvulkan_nouveau.dylib", "System/Library/Extensions/AnathemaMetal.bundle/Contents/Info.plist"):
                (mac / f).parent.mkdir(parents=True)
                (mac / f).write_bytes(f.encode() * 999)
                os.chmod(mac / f, 0o755 if f.endswith("dylib") else 0o644)
            disco_mac("mac-metal", "x.img")
            atteso = albero(W / "x.img")
        print(metal_finto("installa", *che, mac=mac).strip())
        disco_mac("mac-metal", "metal.img")
        x = W / "metal.img"
        con = albero(x)
        e = {n: leggi(x, n) for n in efi(x)}
        passo(f"Metal {nome}: la chiavetta lo toglie", ("metal_a_meta," if che else "metal_c_e,") + "metal_togli", chi, (x, "usb"), win, altro)
        dopo, (s, nota) = albero(x), apfs_sano(x)
        diversi = sorted(p for p in {*dopo, *atteso} if dopo.get(p) != atteso.get(p))
        esito(f"  e il disco è quello di prima ({len(con) - len(atteso)} voci in più tolte), sano, con la stessa partizione di avvio",
              not diversi and s and {n: leggi(x, n) for n in efi(x)} == e, f"{diversi[:5]} {nota}")
        if not che and atteso is pulito:
            sh("rm", "-rf", F / "mac-undo")
            sh("cp", "-a", mac, F / "mac-undo")
            print(metal_finto("togli", mac=F / "mac-undo").strip())
            disco_mac("mac-undo", "x.img")
            esito("  e «i undo», in macOS, avrebbe dato lo stesso disco", albero(W / "x.img") == dopo)
            disco_mac("mac-metal", "col-metal.img")
    print("con Metal installato occupa", sum(int(v.split("\t")[2]) for v in albero(W / "col-metal.img").values()) - sum(int(v.split("\t")[2]) for v in pulito.values()), "byte in più")
    passo("Metal installato: la prova dello schermo si prepara lo stesso", "metal_c_e,firmware,prepara,annulla,metal_togli", chi, (copia(W / "col-metal.img", W / "m2.img"), "usb"))

    # due schede, e l'uscita del monitor
    k = copia(con_prova, W / "k.img")
    passo("RX 570 nello slot: schermata sulla scheda sbagliata, non si sa, poi giusta", "annulla,due_schede,prepara", chi, (k, "usb"), win, altro)
    passo("HDMI o DisplayPort quando la scheda non lo dice", "annulla,monitor_da_chiedere", chi, (k, "usb"))
    esito("xkc.bin e xargs.txt intatti anche dopo HDMI e DisplayPort", stabile(k))
    for nome, video in (("la prima delle due", ("VGA,addr=2", "ati-vga,addr=3")), ("la seconda delle due", ("ati-vga,addr=2", "VGA,addr=3")),
                        ("due schede accese dal firmware", ("VGA,addr=2", "qxl,addr=3"))):
        t = passo(f"schermata d'avvio vera (OVMF): {nome}", "schermata_vera", chi, video=video)
        print("  ", *[r for r in t.splitlines() if r.startswith("BANCO schermi")])

    # l'SSD della prova dentro il PC, accanto a Windows e all'altro macOS
    si = (copia(vergine, W / "interno.img"), "sata", "BANCO SSD-PROVA")
    t = passo("SSD interno: nome sbagliato, sola lettura del kernel", "interno,nome_sbagliato,sola_lettura", chi, win, altro, si)
    print("\n".join(r for r in t.splitlines() if re.match(r"(NAME|sd[a-z]) ", r)))
    esito("SSD interno: dopo il nome sbagliato è identico a prima", sha(si[0]) == sha(vergine))
    passo("SSD interno: firmware, prova pronta", "interno,firmware,prepara", chi, win, altro, si)
    s, nota = apfs_sano(si[0])
    esito("SSD interno: volume sano e collezione stabile intatta", s and stabile(si[0]), nota)
    pronto_int = copia(si[0], W / "interno-pronto.img")
    esito("SSD interno: il caricatore dal disco SATA usa la prova una volta", caricatore(si[0], lambda: "xkc-tried.bin" in efi(si[0]) and not {"xkc-try.bin", "xargs-try.txt"} & efi(si[0]), come="sata") and stabile(si[0]))
    passo("SSD interno: le sette fasi", "interno,annulla,giro", (copia(chi[0], W / "chiavetta3.img"), "usb"), (pronto_int, *si[1:]), win, altro)
    esito("SSD interno: collezione stabile intatta dopo il giro", stabile(pronto_int))
    diverso = (copia(vergine, W / "diverso.img"), *si[1:])
    sh("sgdisk", "-U", "R", diverso[0])
    imp = sha(diverso[0])
    passo("dal terminale della grafica: disco di macOS lasciato aperto, prova aperta due volte", "terminale", chi, win, altro, (copia(vergine, W / "terminale.img"), "usb"))
    passo("SSD interno con un altro codice: non si apre", "codice_diverso", chi, win, diverso)
    esito("  e resta identico", sha(diverso[0]) == imp)
    passo("lo stesso disco due volte, uno USB e uno interno", "due_dischi", chi, (copia(vergine, W / "x1.img"), "usb"), (copia(vergine, W / "x2.img"), "sata"))

    # dischi sbagliati
    passo("nessun disco della prova: Windows e l'altro macOS, interni, non si guardano", "senza_disco", chi, win, altro)
    passo("due dischi uguali", "due_dischi", chi, (copia(vergine, W / "x1.img"), "usb"), (copia(vergine, W / "x2.img"), "usb"))
    wusb = (copia(win[0], W / "winusb.img"), "usb")
    imp = sha(wusb[0])
    passo("un disco USB con Windows", "altro_disco", chi, wusb)
    esito("il disco USB con Windows è identico a prima", sha(wusb[0]) == imp)

    # la corrente tolta mentre si scrive, su un disco lento come una chiavetta
    pronto = copia(vergine, W / "pronto.img")
    passo("(preparo il disco con il firmware)", "firmware", chi, (pronto, "usb"))
    # un taglio vale solo se c'è stato: SCRIVO visto e FINITO no. Si contano, e quelli a metà devono essere quasi tutti
    tagli = {"preparazione": [], "firmware": []}
    for t in (0.0, 0.1, 0.3, 0.8, 1.5, 2.5, 4.0, 5.5, 7.0):
        d = copia(pronto, W / "d.img")
        out = live("taglio_prepara", chi, (d, "usb"), taglio=t, lento=10 * MB)
        tagli["preparazione"].append("SCRIVO" in out and "FINITO" not in out)
        e = efi(d)
        passo(f"corrente tolta {t} s dopo l'inizio della preparazione", "mai_a_meta,annulla,prepara", chi, (d, "usb"))
        print("   nella EFI dopo il taglio:", " ".join(sorted(e & {"xkc-try.bin", "xkc-try.tmp", "xargs-try.txt", "xreport", "xwatchdog-try", "hml-nvidia.json"})), "FINITO" if "FINITO" in out else "")
        esito(f"  e la collezione stabile è intatta ({t} s)", stabile(d))
    for t in (0.0, 0.05, 0.3, 1.0, 2.0, 2.8, 3.5, 4.5):
        d = copia(vergine, W / "d.img")
        out = live("taglio_firmware", chi, (d, "usb"), taglio=t, lento=10 * MB)
        tagli["firmware"].append("SCRIVO" in out and "FINITO" not in out)
        s, nota = apfs_sano(d)
        v = passo(f"corrente tolta {t} s dopo l'inizio della scrittura del firmware", "firmware_tutto_o_niente,firmware", chi, (d, "usb"))
        print("  ", [r for r in v.splitlines() if r.startswith("BANCO dopo") or r.startswith("BANCO il cont")], "FINITO" if "FINITO" in out else "")
        esito(f"  e il volume è sano per apfsck ({t} s)", s, nota)

    tagli["Metal tolto"] = []
    for t in (0.0, 0.03, 0.06, 0.1, 0.15, 0.6):          # è una scrittura breve: da 0,3 s in poi è già finita
        d = copia(W / "col-metal.img", W / "d.img")
        out = live("taglio_metal", chi, (d, "usb"), taglio=t, lento=MB // 2)
        tagli["Metal tolto"].append("SCRIVO" in out and "FINITO" not in out)
        s, nota = apfs_sano(d)
        v = passo(f"corrente tolta {t} s dopo l'inizio del ritorno indietro di Metal", "metal_tutto_o_niente,metal_togli_se_c_e", chi, (d, "usb"))
        print("  ", [r for r in v.splitlines() if r.startswith("BANCO dopo")], "FINITO" if "FINITO" in out else "")
        esito(f"  e il volume è sano, e alla fine è quello di prima ({t} s)", s and stabile(d) and albero(d) == pulito, nota)

    # e sull'SSD interno
    pronto = copia(vergine, W / "interno-p.img")
    passo("(preparo l'SSD interno con il firmware)", "interno,firmware", chi, win, altro, (pronto, *si[1:]))
    tagli["SSD interno"] = []
    for che, t in (("taglio_prepara", 0.1), ("taglio_prepara", 1.5), ("taglio_prepara", 4.0), ("taglio_firmware", 0.3), ("taglio_firmware", 2.0)):
        d = (copia(pronto if "prepara" in che else vergine, W / "interno-d.img"), *si[1:])
        out = live(f"interno,{che}", chi, win, altro, d, taglio=t, lento=10 * MB)
        tagli["SSD interno"].append("SCRIVO" in out and "FINITO" not in out)
        s, nota = apfs_sano(d[0])
        passo(f"SSD interno, corrente tolta {t} s dopo ({che[7:]})", "interno,mai_a_meta,annulla,prepara" if "prepara" in che else "interno,firmware_tutto_o_niente,firmware", chi, win, altro, d)
        esito(f"  e sono sani volume e collezione stabile ({che[7:]}, {t} s)", s and stabile(d[0]), nota)

    for che, m in tagli.items():
        esito(f"tagli davvero a metà della scrittura ({che}): {sum(m)} su {len(m)}", sum(m) >= len(m) - 2)
    esito("Windows e l'altro macOS sono identici a prima, bit per bit", {f: sha(f) for f in interni} == interni)
    male = [n for n, b, _ in ESITI if not b]
    righe = ["| esito | prova |", "|---|---|", *[f"| {'bene' if b else 'MALE'} | {n} |" for n, b, _ in ESITI]]
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text("\n".join(righe) + "\n")
    print(f"\n{len(ESITI) - len(male)} su {len(ESITI)} bene")
    sys.exit(1 if male else 0)


main()
