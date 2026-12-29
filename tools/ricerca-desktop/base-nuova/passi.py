#!/usr/bin/env python3
"""Corrente tolta a ogni passo: QEMU (blklogwrites) ha registrato le scritture sul disco, qui si rifanno un settore alla volta
sulla partizione EFI (FAT32) di partenza e dopo ognuno si guarda la partizione, come se la corrente fosse mancata lì.
    passi.py REGISTRO CARTELLA SETTORE_INIZIO ATTESA     vuole root e la CARTELLA di «taglio.sh base»
ATTESA: che cosa deve dire usbseen.txt alla fine («26 3,4»). Il criterio, deciso prima di vedere l'esito:
  fallisce  se cambia o non si legge un file che non sia usbseen.txt o un registro (*.log), se due file hanno un pezzo in
            comune, se la cartella anathema non si legge, se si perde spazio di un file che non è tra quelli, se usbseen.txt
            nomina una porta sbagliata;
  si conta  lo spazio rimasto segnato come usato da nessuno che era di usbseen.txt, e lo stesso per i registri che il
            caricatore scrive già oggi a ogni avvio: dice se la correzione aggiunge un rischio nuovo o dello stesso tipo.
Lascia in CARTELLA/guasti/N.raw una partizione per ogni tipo di guasto, da accendere davvero. Limite: un disco vero può
scrivere in un altro ordine (anche perché tiene i dati nella sua memoria finché non gli si chiede di svuotarla) o rovinare
il settore in corso, e qui non si vede."""
import array
import collections
import struct
import subprocess
import sys
from pathlib import Path

MAGIC, SCARTA, SEGNO = 0x6A736677736872, 4, 8
MIO = "anathema/usbseen.txt"


def leggi(nome, inizio, quanti):
    """(settore nella partizione, dati) di ogni scrittura nella partizione, in ordine"""
    with open(nome, "rb") as f:
        magic, _, _, lato = struct.unpack("<QQQI", f.read(28))
        if not magic:      # QEMU la scrive solo quando il disco viene «svuotato» o alla chiusura: spento di colpo resta a zero
            lato = 512
        elif magic != MAGIC:
            raise SystemExit("il registro delle scritture non si legge")
        f.seek(lato)
        while len(testa := f.read(lato)) == lato:
            settore, n, segni, _ = struct.unpack_from("<QQQQ", testa)
            if not (settore or n or segni):
                break
            if segni & (SCARTA | SEGNO) or not n:
                continue
            dati = f.read(n * 512)
            if len(dati) == n * 512 and inizio <= settore and settore + n <= inizio + quanti:
                yield settore - inizio, dati


class Fat:
    def __init__(self, img):
        self.img = img
        self.per, self.ris, self.n = img[13], struct.unpack_from("<H", img, 14)[0], img[16]
        self.lunga, self.radice = struct.unpack_from("<I", img, 36)[0], struct.unpack_from("<I", img, 44)[0]
        self.dati = self.ris + self.n * self.lunga
        self.gruppi = (len(img) // 512 - self.dati) // self.per + 2

    def posto(self, k):
        return (self.dati + (k - 2) * self.per) * 512

    def catena(self, k):
        """i gruppi di un file e se la catena finisce bene"""
        out, visti = [], set()
        while 2 <= k < self.gruppi and k not in visti:
            v = self.fat[k] & 0x0FFFFFFF
            if not v:
                return out, False
            out.append(k)
            visti.add(k)
            if v >= 0x0FFFFFF8:
                return out, True
            k = v
        return out, False

    def guarda(self):
        """percorso -> (cartella?, primo gruppo, misura, gruppi, catena intera)"""
        self.fat = array.array("I", bytes(self.img[self.ris * 512:self.ris * 512 + self.gruppi * 4]))
        self.file, da_fare = {}, [("", self.radice)]
        while da_fare:
            dove, k = da_fare.pop()
            gruppi, buona = self.catena(k)
            self.file[dove or "/"] = (True, k, 0, gruppi, buona)
            lungo, fine = [], False
            for g in gruppi:
                b = self.img[self.posto(g):self.posto(g) + self.per * 512]
                for i in range(0, len(b), 32):
                    v = b[i:i + 32]
                    if v[0] == 0:
                        fine = True
                        break
                    if v[0] == 0xE5:
                        lungo = []
                    elif v[11] == 0x0F:
                        lungo.insert(0, bytes(v[1:11] + v[14:26] + v[28:32]).decode("utf-16-le", "replace").split("\0")[0])
                    else:
                        corto = v[:8].decode("latin-1").strip() + ("." + v[8:11].decode("latin-1").strip()).rstrip(".")
                        nome = ("".join(lungo) or corto).lower()
                        lungo = []
                        if v[11] & 8 or nome in (".", ".."):
                            continue
                        primo = struct.unpack_from("<H", v, 20)[0] << 16 | struct.unpack_from("<H", v, 26)[0]
                        p = f"{dove}/{nome}".lstrip("/")
                        if v[11] & 16:
                            da_fare.append((p, primo))
                        else:
                            misura = struct.unpack_from("<I", v, 28)[0]
                            gr, ok = self.catena(primo) if primo else ([], not misura)
                            self.file[p] = (False, primo, misura, gr, ok and len(gr) * self.per * 512 >= misura)
                if fine:
                    break
        return self

    def testo(self, p):
        if p not in self.file:
            return None
        _, _, misura, gr, _ = self.file[p]
        return b"".join(bytes(self.img[self.posto(g):self.posto(g) + self.per * 512]) for g in gr)[:misura]


def registro(p):
    return p == MIO or p.endswith(".log")


def main():
    nome, c, inizio, attesa = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4].encode()
    base = (c / "base.raw").read_bytes()
    f = Fat(bytearray(base)).guarda()
    prima, seen = dict(f.file), f.testo(MIO)
    di_chi = collections.defaultdict(set)      # gruppo -> i file che lo hanno avuto

    def segna():
        for p, v in f.file.items():
            for g in v[3]:
                di_chi[g].add(p)

    def persi():
        usati = {g for v in f.file.values() for g in v[3]}
        return {g for g, v in enumerate(f.fat) if g >= 2 and v & 0x0FFFFFFF and v & 0x0FFFFFFF != 0x0FFFFFF7 and g not in usati}

    segna()
    gia = persi()
    fermi = {p: v for p, v in prima.items() if not registro(p)}
    gruppi_fermi = {g for p, v in fermi.items() if not v[0] for g in v[3]}
    scritture = list(leggi(nome, inizio, len(base) // 512))
    print(f"{len(scritture)} scritture nella partizione EFI, {sum(len(d) for _, d in scritture) // 512} settori; {len(fermi)} file e cartelle da tenere d'occhio; un gruppo = {f.per * 512} byte")
    passi, storia, male = 0, [], collections.Counter()
    for i, (settore, dati) in enumerate(scritture):
        for k in range(len(dati) // 512):
            s, nuovo = settore + k, dati[k * 512:k * 512 + 512]
            passi += 1
            if f.img[s * 512:s * 512 + 512] == nuovo:
                continue      # non cambia niente: è lo stato di prima
            f.img[s * 512:s * 512 + 512] = nuovo
            g = (s - f.dati) // f.per + 2 if s >= f.dati else 0
            guai = []
            if g in gruppi_fermi and base[s * 512:s * 512 + 512] != nuovo:
                guai.append("scritto dentro un altro file: " + ", ".join(di_chi[g]))
            f.guarda()
            for p, v in fermi.items():
                w = f.file.get(p)
                if w is None or w[0] != v[0] or w[1:3] != v[1:3] or not w[4] or (w[3] != v[3] if not v[0] else w[3][:len(v[3])] != v[3]):
                    guai.append("altro file cambiato o illeggibile: " + p)
            conta = collections.Counter(g for v in f.file.values() for g in v[3])
            comuni = [g for g, n in conta.items() if n > 1]
            if comuni:
                guai.append("pezzi in comune tra " + ", ".join(sorted({p for p, v in f.file.items() if set(v[3]) & set(comuni)})))
            segna()
            ora = f.testo(MIO)
            if ora is None:
                come = "manca"
            elif not ora:
                come = "vuoto"
            elif ora == seen:
                come = "quello di prima"
            elif not ora.endswith(b"\n") or b"\0" in ora:
                come = "a metà (non vale)"
            elif ora.count(b"\n") == 1 and ora.strip().endswith(b" " + attesa):
                come = "nuovo"
            else:
                come = "SBAGLIATO"
                guai.append("usbseen.txt nomina porte sbagliate")
            rotti = tuple(sorted(p for p, v in f.file.items() if registro(p) and not v[4]))
            diverse = f.img[f.ris * 512:(f.ris + f.lunga) * 512] != f.img[(f.ris + f.lunga) * 512:(f.ris + 2 * f.lunga) * 512]
            storia.append((passi, i + 1, s, come, tuple(guai), rotti, frozenset(persi() - gia), diverse))
            male.update(x.split(":")[0].split(" tra ")[0] for x in guai)
    # di chi era lo spazio perso: ora si sa anche chi lo ha avuto dopo
    massimo, ultimo, tipi = collections.Counter(), None, {}
    for passo, scrittura, s, come, guai, rotti, via, diverse in storia:
        chi = collections.Counter(p for g in via for p in ([x for x in di_chi[g] if not registro(x)] or sorted(di_chi[g])[:1] or ["nessuno"]))
        for p, n in chi.items():
            massimo[p] = max(massimo[p], n)
            if not registro(p):
                male["spazio perso di un altro file: " + p] += 1
        tipo = (come, guai, rotti, tuple(sorted(chi)), diverse)
        if tipo != ultimo:
            print(f"passo {passo} (scrittura {scrittura}, settore {s}): usbseen.txt {come}"
                  + (f"; catena interrotta: {', '.join(rotti)}" if rotti else "") + ("; perso: " + ", ".join(f"{n} di {p}" for p, n in sorted(chi.items())) if chi else "")
                  + ("; le due FAT sono diverse" if diverse else "") + ("; GUASTO: " + " | ".join(guai) if guai else ""))
        ultimo = tipo
        # uno stato da accendere per ogni tipo che tocca usbseen.txt, più il primo di ogni guasto
        if (MIO in rotti or MIO in chi or guai or rotti or come in ("manca", "vuoto", "a metà (non vale)")) and tipo not in tipi:
            tipi[tipo] = (not (MIO in rotti or MIO in chi or guai or come in ("vuoto", "a metà (non vale)")), passo)      # prima i nostri
    (c / "guasti").mkdir(exist_ok=True)
    for x in (c / "guasti").glob("*.raw"):
        x.unlink()
    da_salvare, img, passo = {p for _, p in sorted(tipi.values())[:10]}, bytearray(base), 0
    for settore, dati in scritture:
        for k in range(len(dati) // 512):
            passo += 1
            img[(settore + k) * 512:(settore + k) * 512 + 512] = dati[k * 512:k * 512 + 512]
            if passo in da_salvare:
                (c / "guasti" / f"{passo}.raw").write_bytes(img)
                r = subprocess.run(["bash", str(Path(__file__).with_name("taglio.sh")), "stato", str(c / "guasti" / f"{passo}.raw"), str(c)], capture_output=True, text=True)
                print(f"   passo {passo}, riletto da Linux: altri file " + ("CAMBIATI" if "altri file" in r.stdout else "uguali (SHA-256)"))
                if "altri file" in r.stdout:
                    male["altri file cambiati per Linux"] += 1
                    print("      " + "\n      ".join((c / "diff.txt").read_text(errors="replace").splitlines()[:6]))
    print(f"{passi} settori scritti, {len(storia)} stati diversi guardati")
    print("usbseen.txt negli stati: " + ", ".join(f"{k} {v}" for k, v in collections.Counter(x[3] for x in storia).items()))
    for p in sorted(massimo) or []:
        print(f"PERSO al massimo da {p}: {massimo[p]} gruppi, {massimo[p] * f.per * 512} byte")
    liberi = sum(1 for g in range(2, f.gruppi) if not f.fat[g] & 0x0FFFFFFF)
    if massimo[MIO]:
        print(f"PERSO: può sommarsi, una volta per ogni interruzione proprio lì; con {liberi} gruppi liberi ne servirebbero {liberi // massimo[MIO]}")
    if not storia or storia[-1][3] != "nuovo":
        male["alla fine usbseen.txt non è quello nuovo: la scrittura non è nel registro"] += 1
    for k, v in male.items():
        print(f"::error::{k} ({v} stati)")

    def dice(s, ok):
        print(f"ESITO {s} {'SI' if ok else 'NO'}")
    dice("corrente tolta a ogni passo: nessun altro file cambiato, illeggibile o con pezzi in comune", not any("altr" in k or "comune" in k for k in male))
    dice("corrente tolta a ogni passo: usbseen.txt non dice mai una porta sbagliata", not any("sbagliate" in k for k in male))
    dice("corrente tolta a ogni passo: spazio perso solo di usbseen.txt e dei registri", not any("spazio" in k for k in male))
    return 1 if male else 0


if __name__ == "__main__":
    sys.exit(main())
