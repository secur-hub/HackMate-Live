"""Il disegno dopo il cambio di misura e i blocchi, su un Mac: blocco.exe di tools/wine-finestre visto da fuori.

disegno.py NOME MOTORE PROVE REGISTRI VOCE...    VOCE = modo:bit:quante; per «copia» e «misure» quante sono i casi, per gli altri modi le volte

MOTORE è quello di motore.sh, con la sua cartella Windows accanto (MOTORE-pfx). Ogni caso è un solo disegno subito dopo il cambio di misura:
si guarda la finestra dopo 1 e dopo 5 secondi, come guarda2.py in macOS 27. Esce con 1 se un disegno si perde o un programma si ferma.
"""
import collections
import os
import re
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
nome, motore, prove, registri, *voci = sys.argv[1:]
motore, prove = os.path.abspath(motore), os.path.abspath(prove)
os.makedirs(registri, exist_ok=True)
CASO = re.compile(rb"HMLU (\d+) (\w+) (\d+) (\d+) (\w+)\s*\n")
COLORI = ["magenta", "blu", "giallo", "verde"]
TETTO = 170     # secondi per una prova senza casi
ambiente = dict(os.environ, WINEPREFIX=motore + "-pfx", WINEMSYNC="1", WINEDEBUG="err+all,fixme-all", WINEDLLOVERRIDES="winemenubuilder.exe=d;mscoree,mshtml=",
                WINEDLLPATH_FIRST=motore + "/lib/wine-wined3d", HML_FERMO="8", HML_SUBITO="1")


def server(*cosa):
    try:
        subprocess.run([motore + "/bin/wineserver", *cosa], env=ambiente, stderr=subprocess.DEVNULL, timeout=30)
    except subprocess.TimeoutExpired:
        print(f"wineserver {cosa} non risponde", flush=True)


def guarda(w, h, colore):
    r = subprocess.run([prove + "/disegno-conta", w, h], capture_output=True, text=True, timeout=30).stdout.split()
    return 100 * int(r[2 + COLORI.index(colore)]) // int(r[1]) if r[:1] == ["PUNTI"] else -1


def lancia(modo, bit, casi, n):
    """fa partire una prova e guarda i suoi casi; dà come è finita e gli esiti"""
    f = f"{registri}/{nome}-{modo}-{bit}-{n}"
    tetto = casi * 9 + 120 if casi else TETTO
    esiti = collections.Counter()
    with open(f + ".txt", "wb") as fuori, open(f + ".err", "wb") as errori:
        p = subprocess.Popen([motore + "/bin/wine", f"{prove}/blocco{bit}.exe", modo], stdin=subprocess.DEVNULL, stdout=fuori, stderr=errori,
                             env=dict(ambiente, HML_CASI=str(casi), HML_MAX=str(tetto), DYLD_INSERT_LIBRARIES=prove + "/opengl-processore.dylib"))
        inizio, visti = time.time(), 0
        while p.poll() is None and time.time() - inizio < tetto + 30:
            time.sleep(0.05)
            trovati = CASO.findall(open(f + ".txt", "rb").read()) if casi else []
            if len(trovati) == visti:
                continue
            visti, t0 = len(trovati), time.time()       # se siamo in ritardo vale solo l'ultimo
            g, genere, w, h, colore = (x.decode() for x in trovati[-1])
            punti = []
            for dopo in (1, 5):
                time.sleep(max(0, t0 + dopo - 0.2 - time.time()))
                try:
                    punti.append(guarda(w, h, colore))
                except (subprocess.TimeoutExpired, ValueError, IndexError):
                    punti.append(-1)
            esito = "NIENTE" if min(punti) < 0 else "SI" if min(punti) >= 99 else "TARDI" if punti[1] >= 99 else "PARZIALE" if punti[1] >= 50 else "PERSO"
            esiti[esito] += 1
            if esito != "SI":
                print(f"  {esito} {nome} {modo} {bit} bit, caso {g} {genere} {w}x{h} {colore}: dopo 1 s {punti[0]}%, dopo 5 s {punti[1]}%", flush=True)
        if p.poll() is None:
            p.kill()
            p.wait()
    testo = open(f + ".txt", encoding="utf-8", errors="replace").read()
    fine = "ok" if re.search(r"^FINE ", testo, re.M) else "FERMO" if "FERMO" in testo else "ALTRO"
    if "in system thread" in open(f + ".err", encoding="utf-8", errors="replace").read():
        fine += "-CADUTA"
    if fine != "ok":
        print(f"  {fine} {nome} {modo} {bit} bit, volta {n}:", " | ".join(testo.splitlines()[-2:])[:300], flush=True)
        server("-k")
        server("-p60")
    return fine, esiti


male = 0
server("-k")
server("-p60")
for v in voci:
    modo, bit, quante = v.split(":")
    quante, t0 = int(quante), time.time()
    if modo in ("copia", "misure"):
        fine, e = lancia(modo, bit, quante, 1)
        bene = fine == "ok" and e["SI"] + e["TARDI"] == quante and e["TARDI"] * 50 <= quante      # al più uno in ritardo ogni 50
        testo = ", ".join(f"{k} {e[k]}" for k in ("SI", "TARDI", "PARZIALE", "PERSO", "NIENTE") if e[k]) + f" su {quante}, fine {fine}"
    else:
        c = collections.Counter(lancia(modo, bit, 0, n + 1)[0] for n in range(quante))
        bene = c["ok"] == quante
        testo = ", ".join(f"{k} {c[k]}" for k in sorted(c)) + f" su {quante}"
    male += not bene
    print(f"{'ok' if bene else 'NO'} {nome} {modo} {bit} bit: {testo} ({time.time() - t0:.0f} s)", flush=True)
server("-k")
sys.exit(male > 0)
