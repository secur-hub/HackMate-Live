#!/usr/bin/env python3
"""Dentro la macchina del banco: Alpine 3.25 con il kernel e i pacchetti della live, dischi USB e SATA veri per Linux.

Usa hmlnvidia.py e prova_nvidia.py come sono nella live; di finto ci sono solo le impronte del pacchetto inventato e la
scheda PCI (QEMU non può fingere una 10de:2184). La riga del kernel dice che cosa fare: prova=passo,passo,...
Ogni passo scrive «BANCO nome ok» o «BANCO nome NO motivo» sulla seriale; «SCRIVO» è il segnale per togliere la corrente.
"""
import hashlib
import json
import os
import re
import resource
import subprocess
import sys
import time
import traceback
from pathlib import Path

LIB = "/usr/local/lib/hackmate-live"
sys.path.insert(0, LIB)
import hmlnvidia as nv  # noqa: E402
import hmlsys as hs  # noqa: E402
import prova_nvidia as ui  # noqa: E402

RIGA = Path("/proc/cmdline").read_text()
FINTI = json.loads(Path("/banco/finti.json").read_text())
nv.PACCHETTO = tuple(FINTI["pacchetto"])
nv.FIRMWARE = {k: tuple(v) for k, v in FINTI["firmware"].items()}
PCI = Path("/run/pci")
nv.SYS_PCI = PCI
hs.RUN.mkdir(parents=True, exist_ok=True)


def dico(*a):
    print(*a, flush=True, file=sys.__stdout__)              # sempre sulla seriale, anche mentre tastiera() raccoglie lo schermo


def scheda(dev="0x2184"):
    d = PCI / "0000:01:00.0"
    d.mkdir(parents=True, exist_ok=True)
    for n, v in (("vendor", "0x10de"), ("device", dev), ("class", "0x030000")):
        (d / n).write_text(v)


def tastiera(*risposte):
    """prova_nvidia.main() con queste risposte; ne torna lo schermo."""
    import builtins
    import contextlib
    import io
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
        pretendi(p in testo, f"manca «{p}» in:\n{testo[-1500:]}")


def disco():
    c, m = nv.pezzi()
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


def senza_disco():
    contiene(tastiera("3"), "Non trovo il disco USB")


def due_dischi():
    contiene(tastiera("3"), "due dischi USB")


def altro_disco():
    contiene(tastiera("3"), "Non trovo il disco USB", "dati di altri")


def mac_finito(state=b"", presa=True):
    """Al posto di macOS: i registri che il caricatore e NVClean lasciano (il caricatore vero lo prova il banco con OVMF)."""
    d, _, _ = disco()
    with nv._efi(d, scrivi=True) as m:
        a = m / "anathema"
        for x, y in ((nv.TRY, nv.TRIED), (nv.ARGS_TRY, nv.ARGS_TRIED)):
            if (a / x).exists():
                (a / x).replace(a / y)
        log = "".join(f"TEST BOOT: \\anathema\\{n} (9 bytes) used once, now x\n" for n in (nv.TRY, nv.ARGS_TRY))
        (a / "boot-try.log").write_text(log)
        (a / "boot.log").write_text("anathema-xboot boot log\ncommand line: boot-uuid=11111111-2222-4333-8444-555555555555\n")
        (a / "report.txt").write_text("panic(cpu 0 caller 0xffffff8012345678): watchdog, serial C02XXXXXXXX\n")
    if state:
        with nv.in_memoria() as (qui, dentro):
            (qui / "s").write_bytes(state)
            rc, out = nv.am("apfs-edit", d["volume"], "--volume", "M27", "put", "/private/var/db/nvclean.state", "--from", f"{dentro}/s")
            pretendi(rc == 0, out)


def giro():
    """Le quattro fasi, una dopo l'altra, con un macOS che risponde sempre bene; in mezzo una che non finisce."""
    s = "nvclean 2\nbuild e8c5e9b21160\nresult {}\nattempts 0\nstage {}\nboot_ms {}\npinned:\n BAR1 test: PASSED: 0 of 4\n{}errors:\ntrace:\n"
    lit = " display: lit 2560x1440 on head 0, DP-1\n"
    for fase, state, risposte, esito in ((1, "", ("s",), "riuscita"), (2, s.format("running", "GSP boot", 1, ""), ("n",), "non riuscita"),
                                         (2, s.format("gsp-only", "idle", 2, ""), ("s",), "riuscita"), (3, s.format("ok", "display up", 3, lit), ("s", "s"), "riuscita"),
                                         (4, s.format("ok", "display up", 4, lit), ("s", "s"), "riuscita")):
        contiene(tastiera("3", ""), f"Fase {fase} di 4")
        prepara()
        contiene(tastiera("4"), "non è ancora partita")
        mac_finito(state.encode())
        out = tastiera("4", *risposte)
        contiene(out, f"fase {fase}", f"Esito: {esito}\n")
        for segreto in ("12345678", "C02XXXX", "11111111-2222"):
            pretendi(segreto not in out, f"nel riassunto c'è {segreto}")
    contiene(tastiera("3"), "Le quattro fasi sono riuscite")
    dico(out)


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
