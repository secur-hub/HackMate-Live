#!/usr/bin/env python3
"""aggiorna_volume.py su due volumi APFS finti (niente file di Apple): prepara, scambia, torna, pulisci, interrotti a caso con
SIGKILL, e ogni volta si rilegge tutto. Vuole ANATHEMA_MEDIA (tools/attrezzo-volume), sgdisk e qemu-nbd; gira da root o no."""
import json
import os
import random
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

QUI = Path(__file__).resolve()
PROG = QUI.parents[2] / "rootfs-overlay/usr/local/lib/hackmate-live/anathema/aggiorna_volume.py"
sys.path.insert(0, str(PROG.parent))
os.environ["HML_MARGINE_MB"] = "50"          # i volumi finti sono piccoli
import aggiorna_volume as av  # noqa: E402

AM = os.environ["ANATHEMA_MEDIA"]
T = Path(tempfile.mkdtemp(prefix="hml-volume-"))
CASO = random.Random(20270102)


def ok(x, testo):
    print(("OK     " if x else "NO     ") + testo, flush=True)
    if not x:
        sys.exit(1)


def albero(cart, nuovo):
    """Un macOS in miniatura: quello che cambia, quello che no, e i dati dell'utente."""
    r = random.Random(1)
    for i in range(1500):
        p = cart / ["System/Library/CoreServices", "System/Library/PrivateFrameworks/A.framework/Versions/A", "usr/lib", "usr/libexec"][i % 4] / f"f{i}"
        p.parent.mkdir(parents=True, exist_ok=True)
        dati = r.randbytes(r.choice((0, 10, 5000, 40000)))
        p.write_bytes(dati[::-1] + b"x" if nuovo and i % 7 == 0 else dati)
    (cart / "System/Library/dyld").mkdir()
    (cart / "System/Library/dyld/cache").write_bytes(random.Random(2 + nuovo).randbytes(80 << 20))
    for d in ("Users/mario", "private/var/db", "private/var/root/Library", "Library/Preferences", "usr/local", "bin", "Applications"):
        (cart / d).mkdir(parents=True, exist_ok=True)
    (cart / "etc").symlink_to("private/etc")
    (cart / "usr/lib/legame").symlink_to("f2" if nuovo else "f6")
    (cart / "bin/sh").write_bytes(b"sh")
    if nuovo:
        (cart / "System/Library/Nuovo.framework/Dentro").mkdir(parents=True)
        (cart / "System/Library/Nuovo.framework/Dentro/uno").write_bytes(b"1" * 9000)
        (cart / "usr/libexec/aggiunto").write_bytes(b"agg")
        for p in av.ALTRI:
            (cart / p[1:]).parent.mkdir(parents=True, exist_ok=True)
            (cart / p[1:]).write_bytes(b"impostazione")
        os.chmod(cart / "bin/sh", 0o555)
    else:
        (cart / "System/Library/LaunchDaemons").mkdir()
        (cart / av.VECCHI[1][1:]).write_bytes(b"v" * 5000)
        (cart / "Users/mario/lettera.txt").write_bytes(b"cara mamma")
        (cart / "Library/Preferences/mie.plist").write_bytes(b"mie")
        (cart / "System/Library/mio-in-piu").write_bytes(b"messo da altri")


def am(*a):
    return subprocess.run([AM, *map(str, a)], capture_output=True, text=True, check=True).stdout


def disco(nome, nuovo, mib):
    d = T / nome
    albero(d, nuovo)
    parte, img = T / f"{nome}.apfs", T / f"{nome}.img"
    am("apfs-mkfs", parte, "--blocks", mib * 256, "--name", "M27", "--preboot", "no", "--from-dir", d, "--owner", "0:0")
    inizio = 20 << 20
    with open(img, "wb") as f:
        f.truncate(inizio + (mib << 20) + (2 << 20))
    subprocess.run(["sgdisk", "-n", "1:2048:+4M", "-t", "1:ef00", "-n", f"2:{inizio // 512}:+{mib}M", "-t", "2:af0a", img], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["dd", f"if={parte}", f"of={img}", "bs=1M", "seek=20", "conv=notrunc,sparse", "status=none"], check=True)
    parte.unlink()
    shutil.rmtree(d)
    return f"{img}@p2"


def foto(dove, *via):
    """Tutto il volume, tranne il deposito."""
    e = av.leggi_elenco(am("fsmanifest", dove, "--snapshot", "live", "--full", "1"))
    return {p: x for p, x in e.items() if not p.startswith(av.DEPOSITO) and p not in via}


def comando(*a, muori=None):
    """aggiorna_volume.py; muori: dopo quanti secondi lo si uccide, con i suoi figli."""
    p = subprocess.Popen([sys.executable, str(PROG), *a], start_new_session=True, stdout=subprocess.PIPE, text=True)
    if muori is not None:
        time.sleep(muori)
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    testo = p.communicate()[0]
    return p.returncode, testo


def main():
    vecchio, nuovo = disco("vecchio", False, 700), disco("nuovo", True, 700)
    elenco = T / "elenco.tsv"
    elenco.write_text(am("fsmanifest", nuovo, "--snapshot", "live", "--full", "1"), encoding="utf-8")
    sock = T / "s"
    nbd = subprocess.Popen(["qemu-nbd", "-r", "-t", "-e", "8", "-k", str(sock), "-f", "raw", nuovo.split("@")[0]])
    while not sock.exists():
        time.sleep(0.1)
    img = vecchio.split("@")[0]
    ferma = Path(img + ".prima")
    subprocess.run(["cp", "--sparse=always", img, ferma], check=True)
    prepara = ("prepara", vecchio, "--elenco", str(elenco), "--sorgente", f"nbd:{sock}@{20 << 20}")
    try:
        # il contenitore comincia a 20 MiB in tutti e due; «copy» e «fsmanifest» lo trovano anche dalla tabella
        prima, di_la = foto(vecchio), foto(nuovo)
        t = time.time()
        rc, testo = comando(*prepara)
        durata = time.time() - t
        print(testo)
        ok(rc == 0, f"prepara ({durata:.1f} s)")
        ok(subprocess.run([sys.executable, str(PROG), *prepara], env=dict(os.environ, HML_MARGINE_MB="9000"), capture_output=True).returncode == 3,
           "senza abbastanza spazio libero si rifiuta")
        ok(foto(vecchio) == prima, "dopo «prepara» macOS è identico: cambia solo il deposito")
        ok(comando("stato", vecchio)[1].strip() == "stato: pronto", "stato pronto")
        rc, testo = comando("scambia", vecchio)
        ok(rc == 0, "scambia: " + testo.strip())
        dopo = foto(vecchio)
        sistema = {p for p in di_la if p.startswith(tuple(c + "/" for c in av.SISTEMA))}
        ok(all(av.stesso(dopo[p], di_la[p]) for p in sistema if di_la[p][0] != "d"), f"i {len(sistema)} nomi di sistema sono quelli nuovi")
        ok(all(p in dopo for p in av.ALTRI) and av.VECCHI[1] in prima and av.VECCHI[1] not in dopo, "aggiunti e tolti i file previsti")
        altri = {p for p in prima if p not in av.VECCHI and p not in di_la or not p.startswith(tuple(c + "/" for c in av.SISTEMA))}
        ok(all(dopo.get(p) == prima[p] for p in altri), f"{len(altri)} file dell'utente o messi da altri: come prima")
        ok(comando("scambia", vecchio)[1].strip() == "già fatto" and foto(vecchio) == dopo, "scambia due volte non fa niente")
        ok(comando(*prepara)[0] == 3, "con uno scambio da confermare non si prepara di nuovo")
        ok(comando("torna", vecchio)[0] == 0 and foto(vecchio) == prima, "torna: tutto com'era")
        ok(comando("scambia", vecchio)[0] == 0 and foto(vecchio) == dopo, "e di nuovo avanti")
        ok(comando("pulisci", vecchio)[0] == 0 and foto(vecchio) == dopo, "pulisci: restano i file nuovi")
        ok(av.Volume(vecchio).c_e(av.DEPOSITO) is False, "il deposito non c'è più")
        rc, testo = comando(*prepara)
        ok(rc == 0 and "è già quello" in testo and not av.Volume(vecchio).c_e(av.DEPOSITO), "un disco già aggiornato non ha niente da cambiare")
        # interrotto a caso: o il macOS di prima o quello nuovo, mai un misto, e si riprende
        stati = []
        for giro in range(int(os.environ.get("GIRI", "25"))):
            subprocess.run(["cp", "--sparse=always", ferma, img], check=True)
            for _ in range(CASO.randint(1, 3)):
                comando(*prepara, muori=CASO.uniform(0.05, durata * 1.1))
                if "not cleanly" in subprocess.run([AM, "apfs-edit", vecchio], capture_output=True, text=True).stdout:
                    stati.append("chiusura")
                    break
                ok(foto(vecchio) == prima, f"giro {giro}: interrotta la preparazione, macOS identico") if giro < 3 else None
                assert foto(vecchio) == prima
            else:
                rc, testo = comando(*prepara)
                assert rc == 0, testo
                comando("scambia", vecchio, muori=CASO.uniform(0.0, 1.5))
                adesso = foto(vecchio)
                stato = comando("stato", vecchio)[1].strip().removeprefix("stato: ")
                assert (adesso, stato) in ((prima, "pronto"), (dopo, "scambiato")), stato
                stati.append(stato)
                if stato == "scambiato":
                    comando("torna", vecchio, muori=CASO.uniform(0.0, 1.5))
                    adesso, stato = foto(vecchio), comando("stato", vecchio)[1].strip().removeprefix("stato: ")
                    assert (adesso, stato) in ((prima, "pronto"), (dopo, "scambiato")), stato
                    stati.append("torna:" + stato)
        ok(True, f"interruzioni a caso: {json.dumps({s: stati.count(s) for s in sorted(set(stati))})}")
    finally:
        nbd.kill()
        shutil.rmtree(T, ignore_errors=True)


if __name__ == "__main__":
    main()
