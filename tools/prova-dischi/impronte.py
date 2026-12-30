"""Impronte dei dischi finti della prova del doppio avvio (F33c), prima e dopo l'installazione di macOS 27.

  impronte.py prima|dopo CARTELLA LETTERE...      stampa le impronte (una riga per tabella, partizione e file delle EFI)
  impronte.py confronta PRIMA DOPO BERSAGLIO [pN] esce con 1 se è cambiato qualcosa che non andava toccato
                                                 (pN: la partizione di macOS sul BERSAGLIO, che può cambiare: si allarga)

Ogni disco è CARTELLA/<lettera>.raw. Per ogni partizione: tipo, inizio, misura e sha256 di tutti i byte. Per le partizioni
FAT anche ogni file (sha256), perché il firmware di QEMU (OVMF) può scriverci il suo file NvVars: lì si confrontano i
file, NvVars escluso. Sul disco BERSAGLIO (quello dove va macOS) cambiano per forza la tabella delle partizioni, la EFI
(il caricatore di Anathema si aggiunge) e lo spazio libero: lì le partizioni che c'erano devono restare uguali (stessa
posizione, stessa misura, stessi byte; nella EFI gli stessi file di prima, con gli stessi byte)."""
import hashlib
import json
import os
import subprocess
import sys

IGNORA = {"NVVARS"}


def sh(*cmd, ok=True):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if ok and r.returncode:
        raise SystemExit(f"{' '.join(cmd)}: {r.stderr.strip()}")
    return r.stdout


def sha(path, start=0, size=0):
    """sha256 dei byte da start per size byte, che salta i buchi dei file sparsi: si sommano solo i blocchi da 1 MiB che non
    sono tutti zeri, con la loro posizione. Due partizioni con gli stessi byte hanno la stessa impronta (anche se una ha
    zeri scritti e l'altra buchi); un solo byte diverso la cambia."""
    h, blocco, zero, fine = hashlib.sha256(), 1 << 20, bytes(1 << 20), start + size
    h.update(size.to_bytes(8, "little"))
    fd = os.open(path, os.O_RDONLY)
    try:
        pos = start
        while pos < fine:
            try:
                dati = os.lseek(fd, pos, os.SEEK_DATA)
            except OSError:
                break                                   # solo buchi fino in fondo
            if dati >= fine:
                break
            buco = min(os.lseek(fd, dati, os.SEEK_HOLE), fine)
            pos = start + (dati - start) // blocco * blocco
            while pos < buco:
                n = min(blocco, fine - pos)
                b = os.pread(fd, n, pos)
                if b != zero[:len(b)]:
                    h.update((pos - start).to_bytes(8, "little") + b)
                pos += n
    finally:
        os.close(fd)
    return h.hexdigest()


def file_fat(img, off):
    """{percorso: sha256} di tutti i file della FAT che comincia al byte off (mtools, senza montare)."""
    env = dict(os.environ, MTOOLS_SKIP_CHECK="1")
    r = subprocess.run(["mdir", "-/", "-b", "-a", "-i", f"{img}@@{off}", "::/"], capture_output=True, text=True, env=env)
    out = {}
    for line in r.stdout.splitlines():
        p = line.strip()
        if not p.startswith("::/") or p.endswith("/") or os.path.basename(p).upper().split(".")[0] in IGNORA:
            continue
        b = subprocess.run(["mcopy", "-n", "-i", f"{img}@@{off}", p, "-"], capture_output=True, env=env).stdout
        out[p[2:]] = hashlib.sha256(b).hexdigest()
    return out


def disco(img):
    try:
        t = json.loads(sh("sfdisk", "--json", img, ok=False) or "{}").get("partitiontable") or {}
    except ValueError:
        t = {}
    righe = {"tabella": {"tipo": t.get("label", "nessuna"), "uuid": t.get("id", "")}}
    sec = t.get("sectorsize", 512)
    for n, p in enumerate(t.get("partitions") or [], 1):
        num = int(p["node"].rsplit("p", 1)[-1]) if "p" in p["node"][len(img):] else n
        off, size = p["start"] * sec, p["size"] * sec
        fs = sh("blkid", "-p", "-O", str(off), "-S", str(size), "-o", "value", "-s", "TYPE", img, ok=False).strip()
        voce = {"tipo": p.get("type", ""), "inizio": p["start"], "settori": p["size"], "fs": fs or "-",
                "nome": p.get("name", ""), "uuid": p.get("uuid", "")}
        if fs == "vfat":
            voce["file"] = file_fat(img, off)
        voce["sha256"] = sha(img, off, size)
        righe[f"p{num}"] = voce
    return righe


def stampa(cartella, lettere):
    tutto = {x: disco(os.path.join(cartella, f"{x}.raw")) for x in lettere}
    for x, d in tutto.items():
        for k, v in d.items():
            print(f"{x} {k} " + " ".join(f"{a}={b}" for a, b in v.items() if a != "file"))
            for f, h in sorted((v.get("file") or {}).items()):
                print(f"{x} {k} file {f} {h}")
    print("JSON " + json.dumps(tutto, sort_keys=True))


def leggi(path):
    for line in open(path, encoding="utf-8"):
        if line.startswith("JSON "):
            return json.loads(line[5:])
    raise SystemExit(f"{path}: niente JSON")


def confronta(prima, dopo, bersaglio, mac="", dentro=""):
    # dentro: la partizione di macOS deve stare tutta dove stava quella di prima (una partizione che c'era già)
    a, b, errori, note = leggi(prima), leggi(dopo), [], []
    for x, d in a.items():
        e = b.get(x)
        if e is None:
            errori.append(f"{x}: manca dopo")
            continue
        if x != bersaglio and d["tabella"] != e["tabella"]:
            errori.append(f"{x}: tabella delle partizioni cambiata: {d['tabella']} -> {e['tabella']}")
        for k, v in d.items():
            if k == "tabella":
                continue
            w = e.get(k)
            if x == bersaglio and k == mac and w is not None:
                note.append(f"{x} {k}: la partizione di macOS 27, da {v['settori'] * 512 >> 20} a {w['settori'] * 512 >> 20} MiB"
                            f" (stesso inizio: {v['inizio'] == w['inizio']})")
                if v["inizio"] != w["inizio"]:
                    errori.append(f"{x} {k}: la partizione di macOS 27 non comincia più dove cominciava")
                if dentro:      # diskutil prende anche lo spazio di nessuno che la segue, mai la partizione dopo
                    oltre = w["inizio"] + w["settori"] - v["inizio"] - v["settori"]
                    dopo_di_lei = min((q["inizio"] for j, q in d.items() if j != "tabella" and q["inizio"] > v["inizio"]), default=None)
                    note.append(f"{x} {k}: oltre la fine di prima: {max(oltre, 0) * 512 / 2**20:g} MiB, di spazio che non era di nessuno")
                    if dopo_di_lei and w["inizio"] + w["settori"] > dopo_di_lei:
                        errori.append(f"{x} {k}: macOS è entrato nella partizione che la segue")
                continue
            if w is None:
                errori.append(f"{x} {k}: la partizione non c'è più")
                continue
            for c in ("tipo", "inizio", "settori", "fs", "uuid"):
                if v[c] != w[c]:
                    errori.append(f"{x} {k}: {c} cambiato: {v[c]} -> {w[c]}")
            if v["fs"] == "vfat":
                for f, h in v["file"].items():
                    if w.get("file", {}).get(f) != h:
                        errori.append(f"{x} {k}: file {f} {'cambiato' if f in w.get('file', {}) else 'sparito'}")
                nuovi = sorted(set(w.get("file", {})) - set(v["file"]))
                if nuovi:
                    (note if x == bersaglio else errori).append(f"{x} {k}: file nuovi nella EFI: {', '.join(nuovi)}")
                if v["sha256"] != w["sha256"] and not nuovi:
                    note.append(f"{x} {k}: i byte della FAT sono cambiati ma i file no (NvVars del firmware o date)")
            elif v["sha256"] != w["sha256"]:
                errori.append(f"{x} {k} ({v['fs']}): i byte sono cambiati")
            else:
                note.append(f"{x} {k} ({v['fs']}, {v['settori'] * 512 >> 20} MiB): identica")
        for k in sorted(set(e) - set(d)):
            (note if x == bersaglio else errori).append(
                f"{x} {k}: partizione nuova ({e[k]['fs']}, {e[k]['settori'] * 512 >> 20} MiB, tipo {e[k]['tipo']})")
    for n in note:
        print("ok  ", n)
    for n in errori:
        print("ERR ", n)
    print(f"confronto: {len(errori)} cose cambiate che non andavano toccate")
    return 1 if errori else 0


if __name__ == "__main__":
    if sys.argv[1] in ("prima", "dopo"):
        stampa(sys.argv[2], sys.argv[3:])
    elif sys.argv[1] == "confronta":
        sys.exit(confronta(*sys.argv[2:7]))
    else:
        raise SystemExit(__doc__)
