#!/usr/bin/env python3
"""La fase di Metal nel simulatore (gtx1660-metal-simulatore.yml), senza scheda NVIDIA: il livello Metal disegna sul processore (lavapipe).

  simulatore_metal.py DISCO PEZZI USCITA CHIAVETTA METAL      come root. PEZZI: manifesto.json e la collezione; CHIAVETTA: l'immagine con HML-PROVA
                                                               e la cartella metal di metal-lavapipe.sh; METAL: la cartella con anathema-media
Quattro partenze: normale, prova di Metal (installa e prova), normale con i file nel disco, poi la chiavetta li toglie, e ancora normale.
In pubblico escono solo le righe ESITO, sì/no, numeri e il riassunto ripulito che farebbe la voce 4.
"""
import contextlib
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

QUI = Path(__file__).resolve().parent
sys.path[:0] = [str(QUI), str(QUI.parents[2] / "rootfs-overlay/usr/local/lib/hackmate-live")]
import hmlnvidia as nv  # noqa: E402
import innesto  # noqa: E402
import nvidia_metal  # noqa: E402
import simulatore as sim  # noqa: E402

CHIAVETTA, AM = Path(sys.argv[4]), Path(sys.argv[5]) / "anathema-media"


def partenza(nome, minuti, chiavetta):
    """Una partenza che si spegne da sola (prova-metal-mac.sh). Torna {scritta: True/False} dalle righe ESITO.
    La chiavetta non c'è all'accensione: si infila e si toglie quando la macchina lo chiede (HMLMETAL METTI/TOGLI n)."""
    ser, qmp = sim.OUT / f"{nome}.txt", sim.OUT / "qmp"
    p, t0, finita = sim.accendi(ser, qmp), time.time(), 0.0
    testo = lambda: ser.read_text(errors="replace") if ser.exists() else ""         # noqa: E731
    n, fatti = 0, set()
    while p.poll() is None and time.time() - t0 < minuti * 60:
        time.sleep(5)
        n += 1
        for m in re.finditer(r"HMLMETAL (METTI|TOGLI) ([1-3])\b", testo()) if chiavetta else ():
            if m[0] not in fatti:
                fatti.add(m[0])
                try:
                    innesto.metti(qmp, CHIAVETTA, int(m[2])) if m[1] == "METTI" else innesto.togli(qmp, int(m[2]))
                except (OSError, ValueError, RuntimeError) as exc:
                    print(f"{m[0]}: non riuscito, {type(exc).__name__} {exc}", flush=True)
        if n % 24 == 0 and qmp.exists():
            sim.fotografa(qmp, sim.OUT / f"{nome}-{n // 24:02d}.ppm")
        if not finita and re.search(r"HMLMETAL FINE|^panic\(", testo(), re.M):
            finita = time.time()
        if finita and time.time() - finita > 240:
            break
    spento = p.poll() is not None
    if not spento:
        p.kill()
        p.wait()
    t = testo()
    esiti = {m[1]: m[2] == "SI" for m in re.finditer(r"HMLMETAL ESITO ([\w '.]{3,60}?) (SI|NO)\s*$", t, re.M)}
    print(f"\n### {nome}: {round((time.time() - t0) / 60)} minuti, {'spento da solo' if spento else 'NON spento da solo'}, panic {'SÌ' if 'panic(' in t else 'no'}", flush=True)
    for k, v in esiti.items():
        print(f"- {k}: {'sì' if v else 'NO'}")
    # nomi di dischi e di partizioni nostre, e numeri: niente altro passa
    for m in dict.fromkeys(re.findall(r"HMLMETAL NOTA ([\w ,.:=-]{3,160})", t)):
        print(f"  ({m})")
    return esiti, spento and "panic(" not in t and "HMLMETAL FINE" in t


@contextlib.contextmanager
def loop(img):
    dev = subprocess.run(["losetup", "-P", "--find", "--show", str(img)], capture_output=True, text=True, check=True).stdout.strip()
    subprocess.run(["udevadm", "settle"], check=False)
    try:
        yield dev
    finally:
        subprocess.run(["sync"], check=False)
        subprocess.run(["losetup", "-d", dev], check=True)


@contextlib.contextmanager
def in_memoria(mb=96):
    with tempfile.TemporaryDirectory() as d:
        yield Path(d), d


def togli():
    """Il codice della voce 5, sull'immagine del disco: di diverso c'è solo dove gira anathema-media."""
    def am(*a, timeout=600):
        r = subprocess.run([str(AM), *map(str, a)], capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout + r.stderr
    nv.am, nv.in_memoria = am, in_memoria
    with loop(sim.DISCO) as dev:
        d = {"disco": dev, "apfs": f"{dev}p2", "volume": f"{dev}@p2", "interno": False}
        prima = nvidia_metal.stato(d)
        try:
            lasciati, motivo = nvidia_metal.togli(d), ""
        except nv.Errore as exc:
            lasciati, motivo = None, str(exc)
        dopo = nvidia_metal.stato(d)
    print(f"\n### La chiavetta toglie Metal: prima «{prima}», dopo «{dopo}», lasciati {len(lasciati or [])} {motivo}", flush=True)
    return prima == "sì" and dopo == "no" and lasciati == []


def registri():
    """I metal-*.txt che «m» ha scritto sulla chiavetta: interi fra le cose private, in pubblico il riassunto della voce 4."""
    inizio = subprocess.run(["sgdisk", "-p", str(CHIAVETTA)], capture_output=True, text=True).stdout
    da = next(int(r.split()[1]) for r in inizio.splitlines() if r.strip().endswith("HML-PROVA")) * 512
    c = sim.OUT / "registri"
    c.mkdir()
    subprocess.run(f"mcopy -n -i '{CHIAVETTA}@@{da}' '::/metal/metal-*' '{c}/'", shell=True, check=False)
    letti = nvidia_metal.leggi({f.name: f.read_bytes() for f in sorted(c.glob("metal-*.txt"))})
    print("\n### Riassunto di Metal, come lo farebbe la voce 4\n```")
    print("\n".join(nvidia_metal.righe(letti)), "\n```", flush=True)
    # senza NVIDIA «state» ha una prova in meno (NVClean con la scheda accesa); il resto deve passare tutto
    return nvidia_metal.giudizio(letti)[0] == nv.RIUSCITA


def main():
    stabile = {n: hashlib.sha256(sim.leggi(n)).hexdigest() for n in ("xkc.bin", "xargs.txt")}
    intatta = lambda: {n: hashlib.sha256(sim.leggi(n)).hexdigest() for n in stabile} == stabile        # noqa: E731
    if stabile["xkc.bin"] not in sim.MAN["stabili"]:
        sys.exit("la collezione del disco non è quella del manifesto")
    male = []

    def vuole(nome, bene):
        if not bene:
            male.append(nome)
    e, ok = partenza("normale-1", 60, False)
    vuole("prima partenza normale", ok and e.get("scrivania") and e.get("AnathemaMetalNub acceso") is False)
    sim.metti([a for a in nv.della_fase(nv.FASE_METAL)], nv.guardiano(nv.FASE_METAL))
    e, ok = partenza("metal", nv.guardiano(nv.FASE_METAL) // 60 - 2, True)
    usata = {"xkc-tried.bin", "xargs-tried.txt"} <= sim.elenco() and not {"xkc-try.bin", "xargs-try.txt"} & sim.elenco()
    vuole("partenza di Metal", ok and usata and intatta() and e.get("scrivania") and e.get("chiavetta aperta da macOS") and e.get("installato"))
    vuole("prove di Metal sul processore", registri())
    e, ok = partenza("normale-con-metal", 35, True)
    vuole("partenza normale con i file di Metal", ok and intatta() and e.get("scrivania") and e.get("file di Metal nel disco") and e.get("nessun Metal nella partenza normale"))
    vuole("la chiavetta toglie Metal", togli())
    e, ok = partenza("normale-senza-metal", 35, False)
    vuole("partenza normale dopo", ok and intatta() and e.get("scrivania") and e.get("file di Metal nel disco") is False and e.get("elenco di Metal nel disco") is False)
    for f in sim.OUT.glob("*.fd"):
        f.unlink()
    shutil.rmtree(sim.OUT / "qmp", ignore_errors=True)
    print("\n**" + ("Tutto bene" if not male else "NON RIUSCITO: " + "; ".join(male)) + "**")
    sys.exit(1 if male else 0)


if __name__ == "__main__":
    main()
