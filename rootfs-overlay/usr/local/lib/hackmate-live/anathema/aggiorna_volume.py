#!/usr/bin/env python3
"""«Aggiorna Anathema», il volume di macOS: i file di sistema di un macOS 27 già installato diventano quelli di questa chiavetta,
in un colpo solo, e si può tornare indietro. I dati dell'utente (cartella Utenti, programmi aggiunti, preferenze) non si toccano.

    aggiorna_volume.py stato     DISCO
    aggiorna_volume.py prepara   DISCO --elenco ELENCO.tsv[.zst] --sorgente nbd:SOCKET@BYTE [--metal CARTELLA --intel CARTELLA]
    aggiorna_volume.py scambia   DISCO
    aggiorna_volume.py torna     DISCO
    aggiorna_volume.py pulisci   DISCO
    aggiorna_volume.py dove      DISCO         DISCO@pN: la partizione con macOS 27
    aggiorna_volume.py cartelle                le cartelle da mettere nell'elenco

DISCO: il disco intero (la partizione con macOS 27 si cerca fra quelle APFS) oppure DISCO@pN. ELENCO: «anathema-media fsmanifest --full 1» del macOS di questa chiavetta, fatto quando è stata costruita. ANATHEMA_MEDIA: il
programma (con «copy», «mv» ed «exchange»: tools/attrezzo-volume).

Come resta sicuro se manca la corrente:
* prepara scrive solo in DEPOSITO, una cartella che macOS non guarda: il macOS che c'è continua a partire. Se si ferma a metà si
  rilancia e riprende da dove era;
* scambia è UNA transazione di apfs-edit: tutti i nomi passano ai file nuovi, oppure nessuno. I file di prima finiscono nel deposito;
* torna è la stessa transazione al contrario;
* in che punto si è lo dice DEPOSITO/stato, scritto dentro la stessa transazione: non può dire una cosa diversa dal vero.
Solo testo in uscita. Esce 0 se è fatto, 3 se ha rifiutato prima di cambiare qualcosa, 1 per un errore."""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

DEPOSITO = "/private/var/db/hackmate-aggiorna"
NUOVI, TOLTI, STATO, LISTA = (DEPOSITO + x for x in ("/nuovi", "/tolti", "/stato", "/lista"))
# le cartelle che sono solo del sistema. Il resto (/Users, /Applications, /Library, /usr/local, /private/var, /opt) è di chi usa il PC
SISTEMA = ("/System", "/Library/Apple/System", "/usr/bin", "/usr/lib", "/usr/libexec", "/usr/sbin", "/usr/share", "/usr/standalone", "/bin", "/sbin")
# quello che Anathema 0.1.5 mette fuori da lì (confronto dei volumi veri, prova 53299892890): si aggiunge solo se manca
ALTRI = ("/Library/Preferences/FeatureFlags/Domain/GenerativeLearningPlatform.plist",
         "/private/var/root/Library/Preferences/com.apple.duetactivityscheduler.plist")
# quello che la versione nuova non ha più (stessa prova). Un file in più che non è qui non si toglie mai: può essere di altri
VECCHI = ("/System/Library/LaunchAgents/com.apple.siriactionsd.plist.off",
          "/System/Library/LaunchDaemons/com.apple.mobileassetd.plist.off")
CACHE = "/System/Library/dyld"
FINESTRE = "/System/Library/LaunchDaemons/com.apple.WindowServer.plist"
MB = 1 << 20
BLOCCO = 256 * MB                   # quanto si copia in una transazione
MARGINE = int(os.environ.get("HML_MARGINE_MB", "2048")) * MB      # spazio che deve restare libero nel contenitore di macOS


class Rifiuto(Exception):
    """Non si fa, e il testo dice perché. Il macOS del disco è come prima."""


def programma():
    return os.environ.get("ANATHEMA_MEDIA", "/work/metal/anathema-media")


def am(*args, controlla=True):
    r = subprocess.run([programma(), *args], capture_output=True, text=True, errors="replace")
    if controlla and r.returncode:
        raise OSError(f"{' '.join(args[:1])}: {(r.stderr or r.stdout).strip()[-400:]}")
    return r


def partizioni_apfs(disco):
    """I numeri delle partizioni APFS, dalla tabella GPT."""
    with open(disco, "rb") as f:
        f.seek(512)
        h = f.read(512)
        if h[:8] != b"EFI PART":
            raise Rifiuto("quel disco non ha una tabella GPT")
        dove, quante, lunga = int.from_bytes(h[72:80], "little"), int.from_bytes(h[80:84], "little"), int.from_bytes(h[84:88], "little")
        f.seek(dove * 512)
        t = f.read(min(quante, 128) * lunga)
    apfs = bytes.fromhex("ef57347c0000aa11aa1100306543ecac")
    return [i + 1 for i in range(len(t) // lunga) if t[i * lunga:i * lunga + 16] == apfs]


def trova(disco):
    """DISCO@pN del volume M27. Se non ce n'è uno solo non si indovina."""
    if re.search(r"@p?\d+$", disco):
        return disco
    buoni = [d for d in (f"{disco}@p{n}" for n in partizioni_apfs(disco))
             if 'volume "M27"' in am("apfs-edit", d, controlla=False).stdout]
    if len(buoni) != 1:
        raise Rifiuto("su quel disco non trovo il volume di macOS 27." if not buoni else "su quel disco ci sono due macOS 27: non so quale cambiare.")
    return buoni[0]


class Volume:
    """Il volume M27 dentro DISCO@pN."""

    def __init__(self, dove):
        self.dove = dove

    def fai(self, ops, *opzioni):
        """Una transazione con tutte le operazioni (liste di parole)."""
        if not ops:
            return ""
        with tempfile.NamedTemporaryFile("w", suffix=".ops", encoding="utf-8", newline="\n") as f:
            f.write("\n".join("\t".join(o) for o in ops) + "\n")
            f.flush()
            return am("apfs-edit", self.dove, "--volume", "M27", *opzioni, "--batch", f.name).stdout

    def c_e(self, path):
        return am("apfs-edit", self.dove, "--volume", "M27", "stat", path, controlla=False).returncode == 0

    def leggi(self, path):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "x")
            r = am("apfs-edit", self.dove, "--volume", "M27", "get", path, "--out", str(f), controlla=False)
            return f.read_bytes() if r.returncode == 0 else None

    def libero(self):
        t = am("apfs-edit", self.dove).stdout
        if "not editable" in t.split("volume")[0]:
            raise Rifiuto("macOS 27 su quel disco non è stato spento bene: fallo partire, scegli Spegni dal menu Apple e riprova.")
        m = re.search(r"of (\d+) bytes, (\d+) free", t)
        v = re.search(r'volume "M27" role \S+ (.*)', t)
        if not m or not v:
            raise Rifiuto("su quel disco non trovo il volume di macOS 27.")
        if v.group(1) != "editable":
            raise Rifiuto(f"il volume di macOS 27 non si può cambiare: {v.group(1)}")
        return int(m.group(1)) * int(m.group(2))

    def stato(self):
        d = self.leggi(STATO)
        try:
            return json.loads(d) if d else {"fase": "normale"}
        except ValueError:
            raise Rifiuto("il segno lasciato da un aggiornamento di prima non si legge") from None


# -- gli elenchi --------------------------------------------------------------------------------------------------------
def leggi_elenco(testo):
    """{percorso: (tipo, permessi, grandezza, impronta o bersaglio, resto)}; resto = proprietario, segni, nomi e attributi."""
    out = {}
    for riga in testo.splitlines()[1:]:
        c = riga.split("\t")
        if len(c) >= 5 and not any(x in c[0] for x in ("\r", "\n")):
            out[c[0]] = (c[1], c[2], int(c[3]), c[4], tuple(c[5:]))
    return out


def elenco_del_volume(v, *cartelle):
    """L'elenco di quelle cartelle, com'è adesso sul disco."""
    return leggi_elenco(am("fsmanifest", v.dove, "--snapshot", "live", "--full", "1", "--under", ",".join(cartelle)).stdout)


def stesso(a, b):
    """Stesso file per macOS: tipo, permessi, contenuto, proprietario, segni e attributi. Il numero di nomi non conta."""
    ra, rb = a[4], b[4]
    return a[:2] == b[:2] and (a[0] == "d" or a[2:4] == b[2:4]) and ra[:2] == rb[:2] and ra[3:] == rb[3:]


def piano(disco, nuovo, togli=()):
    """Che cosa fare, in ordine: [(azione, percorso)] con azione scambia, aggiungi, togli. Di una cartella nuova basta il nome:
    quello che c'è dentro va con lei."""
    out, cartelle = [], []
    for p in sorted(nuovo):
        if any(p.startswith(c + "/") for c in cartelle):
            continue
        n, d = nuovo[p], disco.get(p)
        if d is None:
            out.append(("aggiungi", p))
            if n[0] == "d":
                cartelle.append(p)
        elif n[0] == "d" and d[0] == "d":
            continue                        # una cartella che c'è già: proprietario e permessi restano i suoi
        elif n[0] == "d" or d[0] == "d":
            raise Rifiuto(f"{p} sul disco è di un altro tipo")
        elif n[:4] != d[:4]:                # il contenuto; gli attributi li può aver aggiunti macOS, e da soli non contano
            out.append(("scambia", p))
    return out + [("togli", p) for p in togli if p in disco]


def dentro(p, nuovo):
    """p e tutto quello che c'è sotto, le cartelle prima."""
    return [x for x in sorted(nuovo) if x == p or x.startswith(p + "/")]


def cartelle_sopra(path):
    """Le cartelle che portano a path, dalla prima."""
    parti = path.strip("/").split("/")[:-1]
    return ["/" + "/".join(parti[:i + 1]) for i in range(len(parti))]


# -- i passi ------------------------------------------------------------------------------------------------------------
def prepara(v, elenco, sorgente, metal=None, intel=None):
    libero, s = v.libero(), v.stato()
    if s["fase"] not in ("normale", "preparo", "pronto"):
        raise Rifiuto("su quel disco c'è già un aggiornamento da confermare o da togliere")
    nuovo = {p: x for p, x in elenco.items() if p.startswith(tuple(c + "/" for c in SISTEMA))}
    print("confronto i file di sistema del disco con quelli della chiavetta...", flush=True)
    disco = elenco_del_volume(v, *SISTEMA)
    if len(disco) < len(nuovo) // 2:
        raise Rifiuto("i file di sistema di quel disco non sono quelli che mi aspettavo")
    cartella = ("d", "755", 0, "", ("0:0", "0", "1", ""))
    # l'elenco ha quello che c'è dentro, non le cartelle da cui parte
    for c in {c for s in SISTEMA for c in [s, *cartelle_sopra(s)]}:
        if v.c_e(c):
            disco[c] = cartella
    for p in ALTRI:
        if p in elenco:
            nuovo[p] = elenco[p]
            nuovo.update(dict.fromkeys(cartelle_sopra(p), cartella))
            disco.update({q: cartella if q != p else elenco[p] for q in [*cartelle_sopra(p), p] if v.c_e(q)})
    fare = piano(disco, nuovo)
    if metal:                               # questi li cambiano gli attrezzi di Metal: servono nuovi, anche se sono uguali
        fare = sorted({*fare, *(("scambia", p) for p in nuovo if p == FINESTRE or p.startswith(CACHE + "/"))})
    serve = [x for a, p in fare for x in (dentro(p, nuovo) if a == "aggiungi" else [p])]
    gia = {p[len(NUOVI):]: x for p, x in elenco_del_volume(v, NUOVI).items()} if v.c_e(NUOVI) else {}
    buoni = {p for p in serve if p in gia and stesso(gia[p], nuovo[p])}
    peso = sum(nuovo[p][2] for p in serve if p not in buoni)
    print(f"da cambiare: {sum(a == 'scambia' for a, _ in fare)} file, da aggiungere {sum(a == 'aggiungi' for a, _ in fare)}, "
          f"da togliere {sum(p in disco for p in VECCHI)}; da copiare {peso / MB:.0f} MB, liberi {libero / MB:.0f} MB", flush=True)
    if peso + MARGINE > libero:
        raise Rifiuto(f"su quel disco servono {(peso + MARGINE) / 1e9:.1f} GB liberi, ce ne sono {libero / 1e9:.1f}")
    if s["fase"] != "preparo":
        v.fai(([] if v.c_e(DEPOSITO) else [["mkdir", DEPOSITO, "--mode", "700", "--owner", "0:0"]]) + scrivi_file(STATO, {"fase": "preparo"}))
    # le cartelle che servono; quello che una preparazione di prima ha lasciato e non serve più se ne va
    cartelle = {c for p in serve for c in cartelle_sopra(p)}
    via = sorted((p for p in gia if p not in buoni and p not in cartelle), key=lambda p: (-p.count("/"), p))
    ops, fatte = [["rm", NUOVI + p] for p in via], set(gia) - set(via)
    if not v.c_e(NUOVI):
        ops.append(["mkdir", NUOVI, "--mode", "755", "--owner", "0:0"])
    somma = copiati = 0
    for p in serve:
        for c in [*cartelle_sopra(p), p]:
            if c not in fatte:
                fatte.add(c)
                ops.append(["copy", c, NUOVI + c])
                somma += nuovo[c][2] if c in nuovo else 0
        if somma >= BLOCCO or len(ops) >= 2000:
            v.fai(ops, "--source", sorgente)
            copiati, somma, ops = copiati + somma, 0, []
            print(f"copiati {copiati / MB:.0f} MB su {peso / MB:.0f}", flush=True)
    v.fai(ops, "--source", sorgente)
    # quello che si è scritto davvero, riletto dal disco
    ora = {p[len(NUOVI):]: x for p, x in elenco_del_volume(v, NUOVI).items()}
    male = [p for p in serve if p not in ora or not stesso(ora[p], nuovo[p])]
    if male:
        raise OSError(f"riletti dal disco, {len(male)} file non sono quelli della chiavetta: {male[0]}")
    if metal:
        metti_metal(v, metal, intel)
        ora = {p[len(NUOVI):]: x for p, x in elenco_del_volume(v, NUOVI).items()}
    # il piano vero: quello che c'è nel deposito, rispetto al disco
    fare = piano(disco, ora, VECCHI)
    if not fare:
        print("il volume di macOS è già quello di questa chiavetta")
        pulisci(v)
        return
    v.fai(scambi(fare) + scrivi_file(STATO, {"fase": "scambiato"}), "--dry-run")      # si può fare? si sa adesso, non dopo
    v.fai(scrivi_file(LISTA, [list(x) for x in fare]) + scrivi_file(STATO, {"fase": "pronto"}))
    print(f"pronto: {len(fare)} nomi da cambiare", flush=True)


_TMP = []


def scrivi_file(path, dati):
    """L'operazione che scrive un nostro file di testo nel deposito."""
    f = tempfile.NamedTemporaryFile("w", delete=False, encoding="utf-8", newline="\n")
    json.dump(dati, f, ensure_ascii=False)
    f.close()
    _TMP.append(f.name)
    return [["put", path, "--from", f.name, "--mode", "600", "--owner", "0:0"]]


def metti_metal(v, metal, intel):
    """La grafica Metal Intel sopra i file nuovi, con gli stessi attrezzi e le stesse opzioni di metal_disco()
    (costruisci-in-alpine.sh), ma nel deposito. Le preferenze di CoreDisplay sul disco ci sono già."""
    disco, _, parte = v.dove.rpartition("@p")
    metal, env = Path(metal), dict(os.environ, HML_M27_PARTE=parte)
    dati = metal / ".adattatore"
    inserito = [] if dati.is_file() and dati.read_text().strip() == "driver" else ["--inserisci", "/usr/lib/HMLMetalAdattatore.dylib"]
    comune = ["--am", programma(), "--img", disco]
    cache = ["--dove", NUOVI + CACHE]
    for passo, buoni in (
            (["metal-iop.py", *comune, *cache, "--verifica"], (0, 3)),
            (["metal-installa.py", *comune, "--radice", str(metal / "radice"), "--base", NUOVI, "--togli-fix65", "--tieni-ca",
              "OCCLUSION_CULLING", *inserito, "--ambiente", "HML_METAL_TRACCIA=1",
              "--ambiente", "HML_METAL_REGISTRO=/private/var/tmp/HMLMetal.log"], (0,)),
            (["metal-iop.py", *comune, *cache], (0,))):
        r = subprocess.run([sys.executable, "-I", str(Path(intel, passo[0])), *passo[1:]], capture_output=True, text=True, errors="replace", env=env)
        if r.returncode not in buoni:
            raise OSError(f"{passo[0]}: {(r.stderr.strip() or r.stdout.strip())[-400:]}")
    print("messa la grafica Metal nei file nuovi", flush=True)


def scambi(fare):
    """Le operazioni che mettono i file nuovi al posto di quelli di prima."""
    ops, fatte = [], set()
    for azione, p in fare:
        if azione == "scambia":
            ops.append(["exchange", NUOVI + p, p])
        elif azione == "aggiungi":
            ops.append(["mv", NUOVI + p, p])
        else:
            for c in ["", *cartelle_sopra(p)]:
                if c not in fatte:
                    fatte.add(c)
                    ops.append(["mkdir", TOLTI + c, "--mode", "755", "--owner", "0:0"])
            ops.append(["mv", p, TOLTI + p])
    return ops


def al_contrario(fare):
    """Il contrario di scambi(), nell'ordine inverso."""
    ops, fatte = [], []
    for azione, p in reversed(fare):
        ops.append({"scambia": ["exchange", NUOVI + p, p], "aggiungi": ["mv", p, NUOVI + p], "togli": ["mv", TOLTI + p, p]}[azione])
        if azione == "togli":
            fatte += [c for c in ["", *cartelle_sopra(p)] if c not in fatte]
    return ops + [["rm", TOLTI + c] for c in sorted(fatte, key=lambda c: -len(c))]


def lista(v):
    d = v.leggi(LISTA)
    if not d:
        raise Rifiuto("manca l'elenco dei file preparati")
    return [tuple(x) for x in json.loads(d)]


def scambia(v):
    v.libero()
    fase = v.stato()["fase"]
    if fase == "scambiato":
        print("già fatto")
        return
    if fase != "pronto":
        raise Rifiuto("prima va preparato")
    v.fai(scambi(lista(v)) + scrivi_file(STATO, {"fase": "scambiato"}))
    print("fatto: macOS usa i file nuovi, quelli di prima sono nel deposito")


def torna(v):
    v.libero()
    fase = v.stato()["fase"]
    if fase != "scambiato":
        print("il volume ha già i file di prima")
        return
    v.fai(al_contrario(lista(v)) + scrivi_file(STATO, {"fase": "pronto"}))
    print("fatto: macOS usa di nuovo i file di prima")


def pulisci(v):
    """Toglie il deposito: dopo uno scambio non si può più tornare indietro."""
    v.libero()
    if not v.c_e(DEPOSITO):
        print("niente da togliere")
        return
    # per primo il segno: se ci si ferma a metà restano solo file che nessuno guarda, e si rilancia
    fase = v.stato()["fase"]
    if fase != "tolgo":
        v.fai(scrivi_file(STATO, {"fase": "tolgo", "prima": fase}))
    tutto = sorted((p for p in elenco_del_volume(v, DEPOSITO) if p != STATO), key=lambda p: (-p.count("/"), p))
    for i in range(0, len(tutto), 1500):
        v.fai([["rm", p] for p in tutto[i:i + 1500]])
    v.fai([["rm", STATO], ["rm", DEPOSITO]])
    print(f"tolti {len(tutto)} file dal deposito")


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("comando", choices=("stato", "prepara", "scambia", "torna", "pulisci", "dove", "cartelle"))
    ap.add_argument("dove", nargs="?", default="")
    for o in ("--elenco", "--sorgente", "--metal", "--intel"):
        ap.add_argument(o)
    a = ap.parse_args(argv)
    if a.comando == "cartelle":
        print(",".join([*SISTEMA, *sorted({x.rpartition("/")[0] for x in ALTRI})]))
        return 0
    try:
        v = Volume(trova(a.dove))
        if a.comando == "dove":
            print(v.dove)
        elif a.comando == "stato":
            print("stato: " + v.stato()["fase"])
        elif a.comando == "prepara":
            d = Path(a.elenco).read_bytes()
            if a.elenco.endswith(".zst"):
                d = subprocess.run(["zstd", "-dqc"], input=d, capture_output=True, check=True).stdout
            prepara(v, leggi_elenco(d.decode("utf-8", "replace")), a.sorgente, a.metal, a.intel)
        else:
            {"scambia": scambia, "torna": torna, "pulisci": pulisci}[a.comando](v)
        return 0
    except Rifiuto as exc:
        print(f"NO: {exc}")
        return 3
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"ERRORE: {exc}")
        return 1
    finally:
        for f in _TMP:
            Path(f).unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
