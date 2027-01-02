#!/usr/bin/env python3
"""Aggiornare un macOS 27 installato e tornare indietro, nel simulatore, con il caricatore vero di Anathema.

    prova.py DISCO - - CPU                            solo se QEMU accetta questa macchina, con un disco vuoto
    prova.py DISCO CARICATORE VERSIONE_ANATHEMA CPU   (dal lavoro «aggiorna» di anathema-avvio-usb.yml, come root)

DISCO: immagine scritta dalla live con «scrivi» (EFI a 20480); CARICATORE: lo stick.img della stessa copia. Dalla copia si fa un
caricatore «nuovo» cambiando una lettera in un messaggio che un driver scrive nel registro del kernel: così dalla porta
seriale si vede quale delle due collezioni è partita, senza ricostruire niente e senza scaricare niente da Apple.
Si scrivono solo testo e numeri: niente schermate, password, reti, seriali o file di Apple."""

import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

RADICE = Path(__file__).resolve().parents[2] / "rootfs-overlay/usr/local/lib/hackmate-live"
sys.path[:0] = [str(RADICE), str(RADICE / "anathema")]
import hmlaggiorna as ag  # noqa: E402
import attesa_grafica  # noqa: E402
import installato  # noqa: E402
from hmlfat import Fat  # noqa: E402

EFI, LAVORO, MINUTI = 20480, Path("/work"), 35
DISCO, CARICATORE, REV, CPU = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
VARS = LAVORO / "vars.fd"
# fermo qui per 4 minuti: il kernel non parte con questo processore simulato, inutile aspettare la fine
FERMO = "kernel copied, jumping"
esiti: list[tuple[bool, str]] = []


def esito(ok: bool, testo: str) -> bool:
    esiti.append((ok, testo))
    print(("OK     " if ok else "NO     ") + testo, flush=True)
    return ok


def efi(write: bool = False) -> Fat:
    return Fat(str(DISCO), write=write, start=EFI)


def impronta(inizio: int, fine: int | None = None) -> str:
    h = hashlib.sha256()
    with open(DISCO, "rb") as f:
        f.seek(inizio)
        while fine is None or f.tell() < fine:
            piece = f.read(min(1 << 24, (fine or 1 << 62) - f.tell()))
            if not piece:
                break
            h.update(piece)
    return h.hexdigest()


def file_efi() -> dict:
    """Impronte dei file con cui parte macOS (non i registri del caricatore)."""
    with efi() as fat:
        fat.check()
        return {n.lower(): hashlib.sha256(fat.read(ag.A + n) or b"").hexdigest() for n in fat.names("anathema")
                if not re.search(r"\.log$|\.prev|update-|\.new$|^xmark|^early|xpanic|\.txt$", n.lower()) or n.lower() == "xargs.txt"}


def schermo() -> int:
    """Quanti colori ci sono sullo schermo: 1-16 il caricatore e la mela, migliaia la schermata di accesso o la scrivania."""
    ppm = LAVORO / "s.ppm"
    subprocess.run(["socat", "-", f"UNIX-CONNECT:{LAVORO}/mon.sock"], input=f"screendump {ppm}\n".encode(),
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
    time.sleep(1)
    try:
        d = ppm.read_bytes()
        _p, size, _m, px = d.split(b"\n", 3)
        return len({px[i:i + 3] for i in range(0, len(px), 291)}) if size else 0
    except (OSError, ValueError):
        return 0


def accendi(nome: str, minuti: float, fino: tuple = ()) -> tuple[str, str]:
    """Una partenza: ("riavvio" se il computer si è riavviato da solo, "scrivania" se macOS è arrivato alla parte grafica,
    "messaggio" se si è visto uno dei testi fino e basta quello, "" altrimenti; che cosa ha scritto sulla seriale). -no-reboot: al riavvio QEMU esce."""
    log = LAVORO / f"serial-{nome}.log"
    log.unlink(missing_ok=True)
    (LAVORO / "mon.sock").unlink(missing_ok=True)
    subprocess.run(["docker", "run", "-d", "--name", "vm", "--privileged", "--device", "/dev/kvm", "-v", "/work:/work", "hml-qemu",
                    "qemu-system-x86_64", "-machine", "q35,accel=kvm,smm=on", "-cpu", CPU, "-m", "8G", "-smp", "1", "-vga", "none", "-nic", "none",
                    "-display", "none", "-global", "driver=cfi.pflash01,property=secure,value=on",
                    # come prova-base-nuova.yml, che arriva alla scrivania: scheda video dietro una porta PCIe, disco SATA
                    "-global", "ICH9-LPC.acpi-pci-hotplug-with-bridge-support=off",
                    "-device", "pcie-root-port,id=peg,chassis=10,slot=10,addr=01.0",
                    "-device", "VGA,bus=peg,edid=on,xres=1920,yres=1080",
                    "-drive", "if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE.fd",
                    "-drive", f"if=pflash,format=raw,file={VARS}", "-monitor", "unix:/work/mon.sock,server,nowait",
                    "-serial", f"file:{log}", "-no-reboot", "-device", "qemu-xhci,id=xhci", "-device", "usb-kbd,bus=xhci.0,port=3",
                    "-device", "usb-mouse,bus=xhci.0,port=4", "-drive", f"file={DISCO},format=raw,if=none,id=d2,cache=unsafe",
                    "-device", "ide-hd,drive=d2,bus=ide.2,bootindex=0"], check=True, stdout=subprocess.DEVNULL)
    start, come, colori = time.time(), "", 0
    passati = 0
    while time.time() - start < minuti * 60:
        time.sleep(8)
        state = subprocess.run(["docker", "inspect", "-f", "{{.State.Running}}", "vm"], capture_output=True, text=True).stdout.strip()
        if state != "true":
            come = "riavvio"
            break
        testo = log.read_text(errors="replace") if log.exists() else ""
        if any(f in testo for f in fino):
            time.sleep(10)
            come = "messaggio"
            break
        if time.time() - start > 240 and FERMO in testo[-400:]:
            print("    il kernel non è partito", flush=True)
            break
        colori = schermo()
        if (time.time() - start) // 120 > passati:
            passati += 1
            print(f"    {passati * 2} min: {colori} colori, seriale {len(testo.splitlines())} righe", flush=True)
        if colori > 1000:                   # ancora un po', per vedere che regge
            time.sleep(45)
            colori = schermo()
            if colori > 1000:
                come = "scrivania"
                break
    text = log.read_text(errors="replace") if log.exists() else ""
    print(f"  [{nome}] {time.time() - start:.0f} s, seriale {len(text.splitlines())} righe, "
          + ("si è riavviato da solo" if come == "riavvio" else f"{colori} colori sullo schermo"), flush=True)
    if come == "riavvio" and not text:
        out = subprocess.run(["docker", "logs", "vm"], capture_output=True, text=True)
        print("    QEMU: " + (out.stderr or out.stdout).strip()[-600:], flush=True)
    subprocess.run(["docker", "kill", "vm"], capture_output=True)
    subprocess.run(["docker", "rm", "-f", "vm"], capture_output=True)
    for line in text.splitlines():
        if re.search(r"^update |going back|half removed|way back|did not start", line):
            print("    caricatore: " + line[:160], flush=True)
    if not come:
        print("    ultime righe della seriale:\n" + "\n".join("      " + line[:160] for line in text.splitlines()[-15:]), flush=True)
    return come, text


def cambia(xkc: bytes, serial: str) -> tuple[bytes, str, str]:
    """xkc con una lettera cambiata in un messaggio dei driver di Anathema che la partenza di prima ha scritto davvero."""
    for m in re.finditer(rb"Anathema[A-Za-z]+: [ -$&-~]{10,70}", xkc):
        text = m.group().decode()
        if xkc.count(m.group()) != 1 or text not in serial or m.group() in ag.AMFI or m.group().startswith((ag.AMFI, ag.SANDBOX)):
            continue
        spot = next((i for i in range(len(text) - 1, text.index(": ") + 2, -1) if text[i].islower()), 0)
        if spot:
            new = text[:spot] + text[spot].upper() + text[spot + 1:]
            return xkc[:m.start()] + new.encode() + xkc[m.end():], text, new
    print("righe dei driver nella seriale:\n" + "\n".join("  " + r[:160] for r in serial.splitlines() if "Anathema" in r)[:3000])
    raise SystemExit("nessun messaggio dei driver adatto nella seriale")


def fat_nuovo(fat: Fat, data: bytes) -> str:
    """data in un file accanto a xkc.bin, da scambiare con lui."""
    fat.create(ag.XKC + ".new", data)
    return ag.XKC + ".new"


class Interrotta(Exception):
    """La corrente manca qui."""


def con_taglio(do, at: int | None) -> int:
    """Fa do(fat) e si ferma prima della scrittura numero at. Dà quante scritture ha fatto."""
    real, count = Fat._write, [0]

    def write(fat, pos, data):
        count[0] += 1
        if at is not None and count[0] >= at:
            raise Interrotta
        real(fat, pos, data)
    Fat._write = write
    try:
        with efi(True) as fat:
            do(fat)
    except Interrotta:
        pass
    finally:
        Fat._write = real
    return count[0]


def main() -> int:
    part = subprocess.run(["sgdisk", "-i", "2", str(DISCO)], capture_output=True, text=True).stdout
    p2 = int(re.search(r"First sector: (\d+)", part).group(1)) * 512
    with efi() as fat:
        card = json.loads(fat.read(ag.SCHEDA) or b"{}")
    esito(bool(card.get("anathema", {}).get("certo")), f"scheda sul disco: Anathema {card.get('anathema', {}).get('commit', '?')[:7]}")
    print(f"processore {CPU}; EFI: {', '.join(sorted(file_efi()))}")

    # 1. il disco com'è: arriva a macOS, e quali messaggi scrivono i driver
    come, serial = accendi("vecchia", MINUTI)
    esito(come == "scrivania", "partenza con la versione di prima: macOS arriva alla sessione grafica")
    vecchi = file_efi()

    # 2. il caricatore «nuovo»
    files = ag.file_del_caricatore(CARICATORE)
    files[ag.XKC], prima, dopo = cambia(files[ag.XKC], serial)
    print(f"messaggio cambiato: «{prima}» → «{dopo}»")
    live = "9.0"

    correzioni = ag._correzioni()

    def piano(fat, commit=REV):
        return ag.prepara(fat, files, live, commit, "prova", ammessi=lambda line: installato.argomenti(line, ""), correzioni=correzioni)

    # 3. rifiuti: non cambia un byte del disco
    fine = p2
    intera = impronta(0, fine)
    volume = impronta(p2)
    for come, commit in (("un'altra Anathema", "f" * 40),):
        try:
            with efi() as fat:
                piano(fat, commit)
            esito(False, f"rifiuto con {come}")
        except ag.Rifiuto as exc:
            esito(impronta(0, fine) == intera, f"rifiuto con {come}, EFI identica: {str(exc)[:90]}…")
    copia = LAVORO / "efi-prima.img"
    with open(DISCO, "rb") as f, open(copia, "wb") as out:
        out.write(f.read(fine))
    with efi(True) as fat:
        fat.remove(ag.SCHEDA)
    senza = impronta(0, fine)
    try:
        with efi() as fat:
            tipo = ag.versione_dai_file(fat)
            piano(fat)
        esito(False, "rifiuto di un disco senza scheda")
    except ag.Rifiuto as exc:
        esito(impronta(0, fine) == senza, f"rifiuto di un disco senza scheda (riconosciuto: «{tipo or 'no'}»), EFI identica: {str(exc)[:80]}…")

    def rimetti() -> None:
        with open(copia, "rb") as f, open(DISCO, "r+b") as out:
            out.write(f.read())
    rimetti()

    # la correzione dell'attesa della grafica messa a mano sul disco, su collezioni vere (si guarda soltanto, non si avvia)
    c, buoni = correzioni[0], files[ag.XKC]
    with efi() as fat:
        print(f"{c.nome[0]}: disco {c.stato(fat.read(ag.XKC))}, chiavetta {c.stato(buoni)}")
    try:
        with efi(True) as fat:
            mano = attesa_grafica.corretta(fat.read(ag.XKC))
            fat.finish(fat.swap(ag.XKC, fat_nuovo(fat, mano)))
        messa = impronta(0, fine)
        files[ag.XKC] = attesa_grafica.originale(buoni)
        try:
            with efi() as fat:
                piano(fat)
            esito(False, "rifiuto se la collezione nuova perde la correzione")
        except ag.Rifiuto as exc:
            esito(c.nome[0] in str(exc) and impronta(0, fine) == messa, f"rifiuto se la collezione nuova perde la correzione: {str(exc)[:110]}…")
        files[ag.XKC] = attesa_grafica.corretta(buoni)
        with efi() as fat:
            esito(c.stato(piano(fat).nuovi[ag.XKC]) == "corretta", "con la correzione anche nella nuova l'aggiornamento si può fare")
    except (ValueError, ag.Rifiuto) as exc:
        esito(False, f"correzione messa a mano: {str(exc)[:160]}")
    files[ag.XKC] = buoni
    rimetti()

    # 4. una partenza di prova, poi da solo alla versione di prima
    def aggiorna(fat):
        ag.applica(fat, piano(fat))
    scritture = con_taglio(aggiorna, None)
    print(f"aggiornamento: {scritture} scritture")
    nuovi = file_efi()
    esito(nuovi != vecchi and impronta(p2) == volume, "aggiornata la EFI, il volume di macOS non è cambiato di un byte")
    come, serial = accendi("prova", MINUTI)
    esito(dopo in serial and prima not in serial and come == "scrivania", "la prova parte con i driver nuovi e arriva alla sessione grafica")
    with efi() as fat:
        esito(ag.riconosci(fat)["stato"] == "provata", "dalla chiavetta: aggiornamento provato, da confermare")
    come, _s = accendi("ritorno", 4)
    esito(come == "riavvio" and file_efi() == vecchi, "senza conferma il caricatore rimette la versione di prima e riavvia")
    come, serial = accendi("dopo-ritorno", 10, (prima, dopo))
    esito(prima in serial and dopo not in serial, "e macOS riparte con i driver di prima")

    # 5. la corrente manca durante l'aggiornamento: il caricatore vero rimette tutto
    ok = 0
    punti = sorted({max(2, scritture - n) for n in (2, 6, 10, 14, 18, 22, 26, 30, 40, 60)})
    for n in punti:
        rimetti()
        con_taglio(aggiorna, n)
        with efi() as fat:
            fat.check()
            stato = ag.riconosci(fat)["stato"]
        if stato == "meta":
            come, _s = accendi(f"taglio-{n}", 4)
            good = come == "riavvio" and file_efi() == vecchi
        else:                               # non ancora cominciato: i file di prima sono al loro posto
            good = {k: v for k, v in file_efi().items() if k in vecchi} == vecchi
        ok += good
        print(f"  corrente tolta alla scrittura {n} di {scritture}: {stato}, {'tornata intera' if good else 'NON TORNATA'}")
    esito(ok == len(punti), f"corrente tolta in {len(punti)} punti dell'aggiornamento: sempre la versione di prima")

    # 6. confermata: resta; poi si torna indietro dalla chiavetta
    rimetti()
    con_taglio(aggiorna, None)
    come, serial = accendi("prova-2", 10, (prima, dopo))
    esito(dopo in serial, "seconda prova: driver nuovi")
    with efi(True) as fat:
        ag.conferma(fat)
    for n in (1, 2):
        come, serial = accendi(f"confermata-{n}", *((10, (prima, dopo)) if n == 1 else (MINUTI,)))
        esito(dopo in serial and come == ("messaggio" if n == 1 else "scrivania"), f"confermata, partenza {n}: resta la versione nuova")
    ok = 0
    foto = LAVORO / "efi-confermata.img"
    with open(DISCO, "rb") as f:
        foto.write_bytes(f.read(fine))
    totale = con_taglio(ag.torna, None)
    for n in range(4, totale, max(1, totale // 8)):
        with open(DISCO, "r+b") as out:
            out.write(foto.read_bytes())
        con_taglio(ag.torna, n)
        with efi() as fat:
            stato = ag.riconosci(fat)["stato"]
        if stato == "meta":
            accendi(f"indietro-{n}", 4)
        now = {k: v for k, v in file_efi().items() if k in vecchi}
        good = now == vecchi or (stato == "confermata" and file_efi() == nuovi)
        ok += good
        print(f"  corrente tolta tornando indietro, scrittura {n} di {totale}: {stato}, {'intera' if good else 'ROTTA'}")
    esito(ok == len(range(4, totale, max(1, totale // 8))), "corrente tolta tornando indietro dalla chiavetta: sempre una versione intera")
    with open(DISCO, "r+b") as out:
        out.write(foto.read_bytes())
    con_taglio(ag.torna, None)
    esito(file_efi() == vecchi, "tornata la versione di prima dalla chiavetta")
    come, serial = accendi("fine", MINUTI)
    esito(prima in serial and dopo not in serial and come == "scrivania", "e macOS parte con i driver di prima")

    print("\n== riassunto")
    for good, text in esiti:
        print(("OK     " if good else "NO     ") + text)
    return 0 if all(g for g, _ in esiti) else 1


if __name__ == "__main__":
    if sys.argv[3] == "-":
        come, _s = accendi("controllo", 0.4)
        sys.exit(come == "riavvio")
    sys.exit(main())
