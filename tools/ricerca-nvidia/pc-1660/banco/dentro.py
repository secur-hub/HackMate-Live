#!/usr/bin/env python3
"""Dentro la macchina del banco: Alpine 3.25 con il kernel e i pacchetti della live, dischi USB e SATA veri per Linux.

Usa hmlnvidia.py e prova_nvidia.py come sono nella live; di finto ci sono solo le impronte del pacchetto inventato e la
schede PCI con quello che il BIOS dice della schermata d'avvio (QEMU non può fingere una 10de:2184); con OVMF, il passo
«schermata_vera» guarda invece quello che c'è davvero. La riga del kernel dice che cosa fare: prova=passo,passo,...
Ogni passo scrive «BANCO nome ok» o «BANCO nome NO motivo» sulla seriale; «SCRIVO» è il segnale per togliere la corrente.
"""
import hashlib
import json
import os
import re
import resource
import struct
import subprocess
import sys
import time
import traceback
from pathlib import Path

LIB = "/usr/local/lib/hackmate-live"
sys.path.insert(0, LIB)
import hmlnvidia as nv  # noqa: E402
import hmlsys as hs  # noqa: E402
import nvidia_metal as metal  # noqa: E402
import prova_nvidia as ui  # noqa: E402

RIGA = Path("/proc/cmdline").read_text()
FINTI = json.loads(Path("/banco/finti.json").read_text())
nv.PACCHETTO = tuple(FINTI["pacchetto"])
nv.FIRMWARE = {k: tuple(v) for k, v in FINTI["firmware"].items()}
PC = Path("/run/pc")
nv.RADICE = PC
GTX, RX = 0xC0000000, 0xE0000000
# il disco da cui gira il banco stesso (virtio, montato) nella live vera non c'è: lì il sistema sta in memoria
tutti_i_dischi = nv.hana._lsblk
nv.hana._lsblk = lambda: [d for d in tutti_i_dischi() if not str(d.get("name")).startswith("vd")]
INTERNO = ""                    # il nome del disco interno della prova: si scrive dopo ogni scelta che non sia «controlla»
hs.RUN.mkdir(parents=True, exist_ok=True)


def dico(*a):
    print(*a, flush=True, file=sys.__stdout__)              # sempre sulla seriale, anche mentre tastiera() raccoglie lo schermo


def scheda(dev="0x2184", posto="0000:01:00.0", chi="0x10de", barre=((0, 0xF6000000, 16), (1, GTX, 256), (3, 0xD0000000, 32))):
    d = PC / "sys/bus/pci/devices" / posto
    d.mkdir(parents=True, exist_ok=True)
    righe = {n: f"0x{da:016x} 0x{da + (mb << 20) - 1:016x} 0x{0x140204:016x}" for n, da, mb in barre}
    for n, v in (("vendor", chi), ("device", dev), ("class", "0x030000"), ("resource", "\n".join(righe.get(n, " ".join(["0x" + "0" * 16] * 3)) for n in range(13)))):
        (d / n).write_text(v + "\n")
    return d


def avvio(dove):
    """La testa di boot_params come la scrive Linux dopo un avvio UEFI."""
    (PC / "sys/firmware/efi").mkdir(parents=True, exist_ok=True)
    f = PC / "sys/kernel/boot_params/data"
    f.parent.mkdir(parents=True, exist_ok=True)
    b = bytearray(4096)
    b[0x0F] = 0x70
    struct.pack_into("<HHHII", b, 0x12, 1920, 1080, 32, dove, 0)
    f.write_bytes(b)


def presa(valore):
    """La GTX dice da sé su quale uscita è il monitor: 0x801 DisplayPort, 0x101 HDMI; None non si legge."""
    d = PC / "sys/bus/pci/devices/0000:01:00.0"
    (d / "resource0").unlink(missing_ok=True)
    if valore is not None:
        (d / "config").write_bytes(b"\xde\x10\x84\x21\x07\x00" + bytes(58))
        with open(d / "resource0", "wb") as fh:
            fh.truncate(0x700000)
            fh.seek(0x688300)
            fh.write(struct.pack("<I", valore))


def tastiera(*risposte):
    """prova_nvidia.main() con queste risposte; ne torna lo schermo."""
    import builtins
    import contextlib
    import io
    if INTERNO and risposte[0] != "1":
        risposte = (risposte[0], INTERNO, *risposte[1:])
    r, out = iter(risposte), io.StringIO()

    def leggi(domanda=""):
        print(domanda)
        try:
            return next(r)
        except StopIteration:
            raise EOFError from None
    vero, builtins.input = builtins.input, leggi
    try:
        with contextlib.redirect_stdout(out):
            ui.main()
    finally:
        builtins.input = vero
    return out.getvalue()


def pretendi(cond, che):
    if not cond:
        raise AssertionError(che)


def contiene(testo, *pezzi):
    for p in pezzi:
        pretendi(p in testo or p in testo.replace("\n", ""), f"manca «{p}» in:\n{testo[-1500:]}")


def disco():
    c, m = nv.pezzi()
    with nv.protetti():
        return nv.disco_della_prova(m), c, m


def efi():
    d, _, _ = disco()
    with nv._efi(d) as m:
        a = m / "anathema"
        return {f.name: (f.stat().st_size, nv._sha(f)) for f in a.iterdir() if f.is_file()}


# -- i passi
def attrezzi():
    """Quello che la live ha davvero: è la risposta alla domanda «in Alpine ci sono gli attrezzi?»."""
    from compression import zstd  # noqa: F401
    dico("BANCO python", sys.version.split()[0], "con compression.zstd; programma zstd nella live:",
         subprocess.run(["which", "zstd"], capture_output=True, text=True).stdout.strip() or "non c'è (non serve)")
    dico(subprocess.run(["lsblk", "-o", "NAME,SIZE,TYPE,TRAN,FSTYPE,LABEL,PARTTYPE"], capture_output=True, text=True).stdout)


def misura():
    """Memoria e tempo del lavoro sul pacchetto, in un processo pulito."""
    prog = f"""
import sys, time, resource
sys.path.insert(0, {LIB!r})
import hmlnvidia as nv
nv.PACCHETTO, nv.FIRMWARE = {nv.PACCHETTO!r}, {nv.FIRMWARE!r}
picco = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss >> 10
with nv.pacchetto() as f:
    print('partenza', picco(), 'MB')
    for n, x in (('impronta', nv.controlla), ('licenza', nv.licenza), ('firmware', nv.firmware)):
        t, c = time.time(), time.process_time()
        x(f)
        print(f'{{n}}: {{time.time() - t:.1f}} s, processore {{time.process_time() - c:.1f}} s, picco {{picco()}} MB')
"""
    r = subprocess.run([sys.executable, "-c", prog], capture_output=True, text=True)
    dico("BANCO misura\n" + r.stdout + r.stderr[-1500:])
    pretendi(r.returncode == 0, "misura")
    picco = max(int(x) for x in re.findall(r"picco (\d+) MB", r.stdout))
    pretendi(picco < 400, f"troppa memoria: {picco} MB")


def rifiuto():
    out = tastiera("2", *[""] * 200)
    contiene(out, "FINE DELLA LICENZA", "Licenza non accettata")
    d, _, _ = disco()
    pretendi(nv.am("fsls", d["apfs"], nv.NVCLEAN)[0] != 0, "la cartella nvclean non deve esserci")


def senza_pacchetto():
    dev = nv.partizione_prova()
    for prima, dopo, testo in (("NVIDIA", "Altro", "Manca il pacchetto"), ("Altro", "NVIDIA", "")):
        with nv.montata(dev, "vfat", scrivi=True) as m:
            (m / prima).rename(m / dopo)
        if testo:
            contiene(tastiera("2"), testo, "macOS resta com'era")


def firmware():
    n = tastiera("2", *[""] * 200).count("righe di")
    out = tastiera("2", *[""] * n, "accetto")
    contiene(out, "Accettata", "Fatto")
    firmware_giusto()


def firmware_giusto():
    d, _, _ = disco()
    pretendi(nv.firmware_pronto(d), "firmware non giusto")
    with nv.in_memoria() as (qui, dentro):
        b = nv.estrai(d, f"{nv.NVCLEAN}/{nv.LICENZA}", dentro, qui)
    pretendi(b and hashlib.sha256(b).hexdigest() == FINTI["licenza"], "licenza non giusta")


def firmware_tutto_o_niente():
    """Dopo una corrente tolta: o i tre file ci sono e sono giusti, o non c'è niente."""
    d, _, _ = disco()
    c = nv.am("apfs-edit", d["volume"])[1]
    rc, out = nv.am("fsls", d["apfs"], nv.NVCLEAN)
    if rc != 0:
        dico("BANCO dopo il taglio: niente")
    else:
        firmware_giusto()
        dico("BANCO dopo il taglio: tutto")
    pretendi("cleanly unmounted" in c or "not editable" in c, c)
    if "  not editable" in c:
        dico("BANCO il contenitore ora si rifiuta:", " ".join(c.split())[:300])


def firmware_tolto():
    d, _, _ = disco()
    nv.togli_firmware(d)


def prepara():
    s = nv.prossima(nv.stato(disco()[0]))
    out = tastiera("3", "prepara")
    contiene(out, f"Pronta: fase {s}")
    pronta()


def pronta():
    f, (_, _, m) = efi(), disco()
    pretendi(f[nv.TRY] == (m["collezione"]["byte"], m["collezione"]["sha256"]), "collezione di prova")
    pretendi({nv.ARGS_TRY, "xreport", "xwatchdog-try"} <= set(f) and nv.TRY_TMP not in f, sorted(f))


def mai_a_meta():
    """La cosa che conta dopo una corrente tolta: se il caricatore trova la collezione di prova, trova anche il resto."""
    f, (_, _, m) = efi(), disco()
    pretendi(f["xkc.bin"][1] in m["stabili"], "xkc.bin cambiato")
    if nv.TRY in f:
        pronta()
    dico("BANCO nella EFI:", " ".join(sorted(f)))


def annulla():
    contiene(tastiera("5", "TOGLI", "n"), "parte il macOS normale")
    f = efi()
    pretendi(not {nv.TRY, nv.TRY_TMP, nv.TRIED, nv.ARGS_TRY, "xreport", "xwatchdog-try"} & set(f), sorted(f))


def senza_scheda():
    prima = efi()
    scheda("0x2503")
    contiene(tastiera("3", "prepara"), "non vedo una scheda NVIDIA")
    scheda()
    pretendi(efi() == prima, "la EFI è cambiata")


def due_schede():
    """La RX 570 ancora nello slot: la prova si prepara solo se la schermata d'avvio è sulla GTX."""
    prima = efi()
    scheda("0x67df", "0000:02:00.0", "0x1002", ((0, RX, 256), (2, 0xF0000000, 2), (5, 0xF7000000, 1)))
    avvio(RX + 0x10000)
    contiene(tastiera("1"), "COSÌ LA PROVA NON SI PUÒ FARE", "AMD Radeon (1002:67df)")
    contiene(tastiera("3", "prepara"), "è sulla scheda AMD Radeon (1002:67df)", "PEG", "togli la AMD", "Non ho scritto niente")
    avvio(0x9000000)
    contiene(tastiera("3", "prepara"), "non riesco a capire", "Non ho scritto niente")
    pretendi(efi() == prima, "la EFI è cambiata")
    avvio(GTX)
    contiene(tastiera("1"), "C'è anche: AMD Radeon 1002:67df", "sulla GTX, giusto")


def schermata_vera():
    """Con OVMF e due schede video di QEMU: quello che Linux sa davvero della schermata d'avvio."""
    nv.RADICE = Path("/")
    tutte, b = nv.schermi(), nv.schermata()
    su = nv.di_chi(b["dove"], tutte) if b else None
    dico("BANCO schermi:", json.dumps(tutte), "schermata:", b, "su:", su and su["id"])
    pretendi(len(tutte) == 2 and su, "la schermata d'avvio non è in nessuna scheda")
    pretendi(Path("/sys/firmware/efi").exists() and b["bit"] == 32, "non è un avvio UEFI a 32 bit")
    dove = [d for d in Path("/sys/bus/pci/devices").glob("*") if (d / "boot_vga").exists() and (d / "boot_vga").read_text().strip() == "1"]
    pretendi(not dove or nv._leggi(dove[0] / "device").strip()[2:] == su["id"][5:], "Linux dice un'altra scheda")
    vero = nv.schermi
    for buona in (True, False):                             # la scheda accesa è la «GTX», poi è l'altra
        nv.schermi = lambda buona=buona: [{**s, "turing": (s["id"] == su["id"]) == buona} for s in vero()]
        q = nv.quadro()
        pretendi(q["certo"] and bool(q["perche"]) != buona, q)
    nv.schermi = vero


def interno():
    """Da qui in poi il disco della prova è quello interno."""
    global INTERNO
    INTERNO = "BANCO SSD-PROVA"
    dico(subprocess.run(["lsblk", "-o", "NAME,SIZE,TRAN,MODEL,PTUUID,RO"], capture_output=True, text=True).stdout)


def nome_sbagliato():
    global INTERNO
    prima, giusto = efi(), INTERNO
    for INTERNO in ("BANCO windows", " ", "sdb", "BANCO SSD"):
        contiene(tastiera("3", "prepara"), "disco INTERNO", "Il nome non è lo stesso: non ho scritto niente")
        contiene(tastiera("5", "TOGLI"), "Il nome non è lo stesso")
    INTERNO = giusto
    pretendi(efi() == prima, "la EFI è cambiata")


def _scrive(dev):
    """Il primo settore riscritto uguale a se stesso: se si potesse, non cambierebbe niente."""
    try:
        fd = os.open(dev, os.O_RDWR)
        try:
            b = os.pread(fd, 512, 0)
            os.pwrite(fd, b, 0)
            os.fsync(fd)
        finally:
            os.close(fd)
        return True
    except PermissionError:
        return False


def sola_lettura():
    """Il kernel rifiuta davvero le scritture sui dischi interni, anche sulle loro partizioni e con mount."""
    _, m = nv.pezzi()
    interni = {nv._percorso(d): [nv._percorso(p) for p in parti] for d, parti in nv._interni()}
    pretendi(len(interni) >= 2, interni)
    with nv.protetti() as tutti:
        pretendi(tutti, "protetti() dice di no")
        for d, parti in interni.items():
            for x in (d, *parti):
                pretendi(not _scrive(x), f"si scrive su {x}")
            for p in parti:                                 # mount può ripiegare da solo sulla sola lettura: conta se si scrive
                if hs.run(["mount", "-t", "vfat", "-o", "rw", p, "/mnt"], timeout=30)[0] == 0:
                    try:
                        Path("/mnt/prova.txt").write_text("x")
                        scritto = True
                    except OSError:
                        scritto = False
                    hs.run(["umount", "/mnt"], timeout=30)
                    pretendi(not scritto, f"{p} si monta in scrittura")
        if INTERNO:
            d = nv.disco_della_prova(m)
            pretendi(nv.conferma(d, INTERNO), "nome")
            with nv.scrivibile(d):
                for x in interni:
                    pretendi(_scrive(x) == (x == d["disco"]), f"mentre si scrive sulla prova: {x}")
            pretendi(not _scrive(d["disco"]), "dopo la scrittura resta aperto")
    for x in interni:
        pretendi(_scrive(x), f"{x} non è tornato com'era")


def terminale():
    """La strada della grafica nuova: il disco di macOS lasciato aperto dal terminale, e la prova aperta due volte."""
    import fcntl

    import hmlmacosdisco
    hmlmacosdisco.BASE = Path("/run/macos")                 # qui la radice è in sola lettura, nella live no
    # il volume finto non ha un sistema, e apri() lo lascerebbe chiuso: lo stesso montaggio e lo stesso stato, senza cercarlo
    d, dove, dev = hmlmacosdisco.Disco(), Path("/run/macos/prova/Sistema"), disco()[0]["apfs"]
    subprocess.run(["modprobe", "fuse"], check=False)
    ok, out = d._monta_uno({"dev": dev, "fs": "apfs"}, 0, dove)
    pretendi(ok and "/run/macos/" in Path("/proc/mounts").read_text(), f"apfs-fuse non ha aperto il disco: {out}")
    d._salva({"volumi": [{"dev": dev, "fs": "apfs", "indice": 0, "dove": str(dove)}], "scrittura": True})
    contiene(tastiera("1", "0"), "Ho chiuso il disco di macOS")
    pretendi(d.stato() == {"volumi": [], "scrittura": False}, "la scrittura è rimasta permessa")
    pretendi("/run/macos/" not in Path("/proc/mounts").read_text(), "il disco di macOS è rimasto aperto")
    with open(hs.RUN / "prova-nvidia.lock", "w", encoding="utf-8") as altra:
        fcntl.flock(altra, fcntl.LOCK_EX)
        contiene(tastiera("5", "TOGLI"), "già aperta in un'altra finestra")


def codice_diverso():
    """Un SSD uguale in tutto ma con un altro codice nella GPT: non si apre."""
    contiene(tastiera("3"), "Non trovo il disco", "Dischi interni non aperti")


def senza_disco():
    contiene(tastiera("3"), "Non trovo il disco con il macOS 27", "Dischi interni non aperti, perché non sono quello della prova: 2")


def due_dischi():
    contiene(tastiera("3"), "Ci sono due dischi con il macOS 27")


def altro_disco():
    contiene(tastiera("3"), "Non trovo il disco con il macOS 27", "dati di altri")


def mac_finito(state=b"", gpu=b""):
    """Al posto di macOS: i registri che il caricatore e NVClean lasciano (il caricatore vero lo prova il banco con OVMF)."""
    d, _, _ = disco()
    with nv.montata(d["efi"], "vfat", scrivi=True) as m:      # come farebbe macOS: senza le protezioni della live
        a = m / "anathema"
        for x, y in ((nv.TRY, nv.TRIED), (nv.ARGS_TRY, nv.ARGS_TRIED)):
            if (a / x).exists():
                (a / x).replace(a / y)
        log = "".join(f"TEST BOOT: \\anathema\\{n} (9 bytes) used once, now x\n" for n in (nv.TRY, nv.ARGS_TRY))
        (a / "boot-try.log").write_text(log)
        (a / "boot.log").write_text("anathema-xboot boot log\ncommand line: boot-uuid=11111111-2222-4333-8444-555555555555\n")
        (a / "report.txt").write_text("panic(cpu 0 caller 0xffffff8012345678): watchdog, serial C02XXXXXXXX\n")
    for n, b in (("nvclean.state", state), ("nvclean.gpu", gpu)):
        if not b:
            continue
        with nv.in_memoria() as (qui, dentro):
            (qui / "s").write_bytes(b)
            rc, out = nv.am("apfs-edit", d["volume"], "--volume", "M27", "put", f"/private/var/db/{n}", "--from", f"{dentro}/s")
            pretendi(rc == 0, out)


def gpu(tipo, esito, passi, fermo=0):
    """nvclean.gpu come lo scrive NVClean (README, «The GPU test»): 24 righe da 160, l'ultimo passo cominciato è RUNNING."""
    righe = [f"nvclean GPU test{tipo}  build e8c5e9b21160  2027-01-03 10:00:00 UTC", f"RESULT {esito}", "NVIDIA TU116 (10de:2184), 6144 MiB, compute 0xc5c0, copy 0xc5b5", ""]
    righe += [f"{n:2} {'passo numero ' + str(n):<18} " + ("RUNNING  " if n == fermo else "-" if fermo and n > fermo else f"PASS {n:6} ms  token 0x10001") for n in range(1, passi + 1)]
    return "".join(r.ljust(159) + "\n" for r in righe + [""] * (24 - len(righe))).encode()


def giro():
    """Le fasi dello schermo, della scheda e di Metal, una dopo l'altra, con un macOS che risponde quasi sempre bene."""
    s = "nvclean 2\nbuild e8c5e9b21160\nresult {}\nattempts 0\nstage {}\nboot_ms {}\npinned:\n BARs usable: BAR0 yes, BAR1 yes, BAR3 yes\n BAR1 test: PASSED: 0 of 4\n{}errors:\ntrace:\n"
    lit = " display: lit 2560x1440 on head 0, DP-1\n"
    ok = lambda ms: s.format("ok", "display up", ms, lit)           # noqa: E731
    stabile, hdmi, prima_volta = efi()["xargs.txt"], (3, 6), True
    for fase, state, prova, registro, risposte, esito, dice in (
            (1, "", b"", "", ("s",), "riuscita", []),
            (2, s.format("running", "GSP boot", 1, ""), b"", "", ("n",), "non riuscita", []),
            (2, s.format("gsp-only", "idle", 2, ""), b"", "", ("s",), "riuscita", []),
            (3, ok(3), b"", "", ("s", "s"), "riuscita", []),
            (4, ok(4), b"", "", ("s", "s"), "riuscita", []),
            (5, ok(5), gpu("", "RUNNING", 9, 7), "", ("n", "n"), "non riuscita", ["al passo 7, passo numero 7"]),       # il PC si ferma lì; poi si rifà
            (5, ok(6), gpu("", "PASS  9 of 9 steps", 9), "", ("s", "s"), "riuscita", ["9 passi riusciti su 9"]),
            (6, ok(7), gpu(" (nvc_gputest=3)", "PASS  11 of 11 steps", 11), "", ("s", "s"), "riuscita", ["11 passi riusciti su 11"]),
            (7, ok(8), b"", "errore", ("s", "s"), "non riuscita", ["render, disegno: NON RIUSCITA, 23 su 54 (sbagliate: tex)", "(Xid): 31"]),
            (7, ok(9), b"", "fermo", ("n", "n"), "non riuscita", ["nella parte «memoria, eventi, errori»", "runtime, memoria, eventi, errori: INTERROTTA"]),
            (7, ok(10), b"", "bene", ("s", "s"), "riuscita", ["NVIDIA GeForce GTX 1660 (NVK TU116), macOS 26C62", "150 prove riuscite su 150", "(Xid): nessuno"])):
        presa(None if fase < 3 else 0x101 if fase in hdmi else 0x801)
        minuti = 45 if fase == nv.FASE_METAL else 20
        contiene(tastiera("3", ""), f"Fase {fase} di {4 if fase < 5 else 7}", f"Dopo {minuti} minuti", *(["Monitor: HDMI", "1920x1080 a 60 Hz"] if fase in hdmi else
                 ["Monitor: DisplayPort"] if fase > 2 else []), *(["lascia il PC acceso 5 minuti"] if fase in (5, 6) else []))
        prepara()
        with nv._efi(disco()[0]) as m:
            args = (m / "anathema" / nv.ARGS_TRY).read_text().split()
            pretendi((m / "anathema/xwatchdog-try").read_text() == f"{minuti * 60}\n", "guardiano")
        pretendi(("nvc_60hz=1" in args) == (fase in hdmi) and efi()["xargs.txt"] == stabile, args)
        pretendi(("anametal=1" in args) == (fase == 7) and ("nvc_gpuclient=0" in args) == (3 <= fase <= 6), args)
        if fase == 5:
            pretendi(f"nvc_gputest={1 if prima_volta else 2}" in args, args)
            prima_volta = False
        contiene(tastiera("4"), "non è ancora partita")
        mac_finito(state.encode(), prova)
        if registro:                                        # l'ha scritto «m», quello vero, nel banco (metal-finto.sh)
            with nv.montata(nv.partizione_prova(), "vfat", scrivi=True) as m:
                (m / f"metal/metal-0103-1015{len(list((m / 'metal').glob('metal-*.txt'))):02}.txt").write_bytes(Path(f"/banco/registri/{registro}.txt").read_bytes())
        out = tastiera("4", *risposte)
        contiene(out, f"fase {fase}", f"Esito: {esito}\n", "a posto" if state else "non si sa", *dice)
        for segreto in ("12345678", "C02XXXX", "11111111-2222", "4242", "/Users/prova"):
            pretendi(segreto not in out, f"nel riassunto c'è {segreto}")
        if fase == nv.FASI_SCHERMO:
            contiene(tastiera("3", ""), "Le quattro fasi dello schermo sono riuscite", "foglio su METAL")
    contiene(tastiera("3"), "Tutte le fasi sono riuscite")
    dico(out)


def metal_c_e():
    pretendi(metal.stato(disco()[0]) == "sì", metal.stato(disco()[0]))
    contiene(tastiera("1"), "File di Metal in macOS 27: presenti e giusti")


def metal_a_meta():
    pretendi(metal.stato(disco()[0]) == "a metà", metal.stato(disco()[0]))


def metal_togli():
    """Dalla voce 5, come chi sta al PC."""
    contiene(tastiera("5", "TOGLI", "n", "s"), "Tolti: il disco è com'era prima di Metal")
    metal_tolto()


def metal_tolto():
    pretendi(metal.stato(disco()[0]) == "no", metal.stato(disco()[0]))
    pretendi("File di Metal" not in tastiera("1"), "la voce 1 parla ancora di Metal")


def metal_tutto_o_niente():
    """Dopo una corrente tolta mentre si toglie: o i file ci sono ancora tutti, o non ce n'è più nessuno."""
    s = metal.stato(disco()[0])
    dico("BANCO dopo il taglio:", s)
    pretendi(s in ("sì", "no"), s)


def metal_togli_se_c_e():
    if metal.stato(disco()[0]) != "no":
        metal_togli()


def taglio_metal():
    vero = nv.am

    def am(*a, **k):
        if "rm" in a:
            dico("SCRIVO")
        return vero(*a, **k)
    nv.am = am
    metal.togli(disco()[0])
    dico("FINITO")


def monitor_da_chiedere():
    """L'uscita non si capisce: la live chiede, e senza risposta fa come con l'HDMI."""
    d, _, _ = disco()
    with nv.montata(d["efi"], "vfat", scrivi=True) as m:
        (m / "anathema" / nv.STATO).write_text(json.dumps({"prova": 2, "stato": "letta", "esiti": {"1": "riuscita", "2": "riuscita"}}))
    presa(None)
    for risposta, c_e in (("2", False), ("1", True), ("", True)):
        contiene(tastiera("3", risposta, "prepara"), "HDMI o DisplayPort?", "Pronta: fase 3")
        with nv._efi(disco()[0]) as m:
            pretendi(("nvc_60hz=1" in (m / "anathema" / nv.ARGS_TRY).read_text()) == c_e, risposta)
            pretendi("nvc" not in (m / "anathema/xargs.txt").read_text(), "xargs.txt")
        annulla()


def taglio_firmware():
    vero = nv.am

    def am(*a, **k):
        if "put" in a:
            dico("SCRIVO")
        return vero(*a, **k)
    nv.am = am
    firmware()
    dico("FINITO")


def taglio_prepara():
    vero = nv._scrivi

    def scrivi(p, b):
        if p.name == nv.STATO and b"in preparazione" in b:
            dico("SCRIVO")
        vero(p, b)
    nv._scrivi = scrivi
    prepara()
    dico("FINITO")


def main():
    scheda()
    avvio(GTX)
    # la live scrive qui il disco da cui è partita; quando non lo sa resta vuoto (passo «ignoto»)
    passi = re.search(r"prova=(\S+)", RIGA).group(1).split(",")
    if "ignoto" not in passi:
        for p in nv.hana._lsblk():
            if (p.get("label") or "") == nv.ETICHETTA_PROVA:
                hs.write(hs.RUN / "bootdisk", p["_disk"]["name"])
    for nome in passi:
        if nome == "ignoto":
            continue
        t = time.time()
        try:
            globals()[nome]()
            dico(f"BANCO {nome} ok ({time.time() - t:.1f} s, picco {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss >> 10} MB)")
        except BaseException as exc:  # noqa: BLE001
            traceback.print_exc()
            dico(f"BANCO {nome} NO {type(exc).__name__}: {exc}")
            dico(Path(hs.LOG).read_text()[-3000:] if Path(hs.LOG).exists() else "")
            break
    nv.hana.close_area()
    os.sync()
    dico("BANCO fine")


main()
