#!/usr/bin/env python3
"""Confronta due collezioni di driver di Anathema (\\anathema\\xkc.bin) e ne sposta un driver dall'una all'altra.

  collezione.py confronta A B [--solo ID,ID... | --dettagli]
        dice in quali driver A e B sono diverse. Con --solo, uscita 5 se sono diverse fuori da quei driver;
        con --dettagli, per ogni driver in quali sezioni e in quanti tratti.
  collezione.py trapianta INSTALLATA COSTRUITA USCITA ID [ID...]
        USCITA = INSTALLATA, byte per byte, con dentro i soli driver ID di COSTRUITA. Un driver collegato vale solo agli
        indirizzi per cui è stato collegato: tutte e due le collezioni devono avere gli stessi driver negli stessi posti, e
        quelli da cui ID dipende devono essere identici. Altrimenti non si scrive niente (uscita 5).

Solo nomi, numeri e impronte: niente contenuto dei driver.
"""
import hashlib
import plistlib
import struct
import sys

MAGIC, TESTA = 0x434B58414E41, 64       # «ANAXKC», come in Anathema (tools/kcbuild.py)


class NonVa(Exception):
    pass


class Collezione:
    def __init__(self, dati: bytes):
        self.dati = dati
        try:
            magic, self.base, self.blocco, self.dove, self.lungo, _, _, self.tutto = struct.unpack_from("<8Q", dati)
            if magic != MAGIC or len(dati) != TESTA + self.tutto:
                raise ValueError
            self.elenco = dati[TESTA + self.dove:TESTA + self.dove + self.lungo]
            info = plistlib.loads(self.elenco.rstrip(b"\0"))["_PrelinkInfoDictionary"]
            self.kext = {}
            self.posti = {}                     # driver -> (inizio, fine) nel file
            for k in info:
                bid = k["CFBundleIdentifier"]
                if bid in self.kext:
                    raise ValueError
                self.kext[bid] = k
                if "_PrelinkExecutableLoadAddr" in k:
                    i = TESTA + k["_PrelinkExecutableLoadAddr"] - self.base
                    f = i + k["_PrelinkExecutableSize"]
                    if not TESTA <= i < f <= TESTA + self.blocco:
                        raise ValueError
                    self.posti[bid] = (i, f)
        except Exception:
            raise NonVa("collezione non riconosciuta") from None

    def driver(self, bid: str) -> bytes:
        i, f = self.posti[bid]
        return self.dati[i:f]

    def dipendenze(self, bid: str) -> set:
        """Tutti i driver da cui bid dipende, anche attraverso altri."""
        visti, da_fare = set(), [bid]
        while da_fare:
            k = self.kext.get(da_fare.pop(), {})
            for lib in k.get("OSBundleLibraries_x86_64", k.get("OSBundleLibraries", {})):
                if lib in self.kext and lib not in visti:
                    visti.add(lib)
                    da_fare.append(lib)
        return visti - {bid}


def diversi(a: bytes, b: bytes) -> int:
    return sum(x != y for x, y in zip(a, b)) + abs(len(a) - len(b))


def confronto(a: Collezione, b: Collezione) -> tuple[bool, dict]:
    """(stessi driver negli stessi posti, {dove: byte diversi})."""
    if a.posti != b.posti or a.base != b.base:
        fuori = {k: 0 for k in set(a.posti) ^ set(b.posti)}
        for k in set(a.posti) & set(b.posti):
            if a.posti[k][1] - a.posti[k][0] != b.posti[k][1] - b.posti[k][0]:
                fuori[k] = (b.posti[k][1] - b.posti[k][0]) - (a.posti[k][1] - a.posti[k][0])
        return False, fuori
    out = {}
    for bid in a.posti:
        x, y = a.driver(bid), b.driver(bid)
        if x != y:
            out[bid] = diversi(x, y)
    # quello che non è un driver: intestazione, spazi, elenco dei driver, riserva
    x, y = bytearray(a.dati), bytearray(b.dati)
    for i, f in a.posti.values():
        x[i:f] = y[i:f] = bytes(f - i)
    if x != y:
        out["(fuori dai driver)"] = diversi(bytes(x), bytes(y))
    return True, out


def sezioni(k: bytes, base: int) -> list:
    """[(inizio, fine, nome)] nel driver, più i comandi Mach-O (l'UUID è quello che cambia più spesso)."""
    out, p = [(0, 32, "intestazione")], 32
    for _ in range(struct.unpack_from("<I", k, 16)[0]):
        cmd, n = struct.unpack_from("<II", k, p)
        if n < 8 or p + n > len(k):
            break
        out.append((p, p + n, "UUID" if cmd == 0x1B else f"comando {cmd:#x}"))
        if cmd == 0x19:
            for i in range(struct.unpack_from("<I", k, p + 64)[0]):
                s = p + 72 + i * 80
                va, lungo = struct.unpack_from("<QQ", k, s + 32)
                nome = k[s + 16:s + 32].rstrip(b"\0").decode() + "," + k[s:s + 16].rstrip(b"\0").decode()
                out.append((va - base, va - base + lungo, nome))
        p += n
    return out


def dettagli(a: Collezione, b: Collezione, bid: str) -> str:
    x, y, i = a.driver(bid), b.driver(bid), a.posti[bid][0]
    try:
        dove = sezioni(x, a.base + i - TESTA)
    except (struct.error, UnicodeDecodeError):
        dove = []
    conta, tratti, prima = {}, 0, -2
    for n in range(len(x)):
        if x[n] != y[n]:
            tratti += n != prima + 1
            prima = n
            nome = next((s for da, fino, s in dove if da <= n < fino), "altro")
            conta[nome] = conta.get(nome, 0) + 1
    return f"{tratti} tratti; " + ", ".join(f"{s} {q}" for s, q in conta.items())


def trapianta(inst: Collezione, cost: Collezione, bids: list) -> bytes:
    stessi, dove = confronto(inst, cost)
    if not stessi:
        raise NonVa("i driver non stanno negli stessi posti: " + ", ".join(f"{k} ({v:+d})" for k, v in sorted(dove.items())))
    out = bytearray(inst.dati)
    for bid in bids:
        if bid not in inst.posti:
            raise NonVa(f"{bid} non c'è")
        if inst.kext[bid] != cost.kext[bid]:
            raise NonVa(f"{bid}: la descrizione (Info.plist) è diversa")
        cambiate = sorted(d for d in inst.dipendenze(bid) | cost.dipendenze(bid) if d in dove and d not in bids)
        if cambiate:
            raise NonVa(f"{bid} dipende da driver diversi: " + ", ".join(cambiate))
        i, f = inst.posti[bid]
        out[i:f] = cost.driver(bid)
    return bytes(out)


def leggi(p: str) -> Collezione:
    with open(p, "rb") as f:
        return Collezione(f.read())


def main(a: list) -> int:
    try:
        if a[:1] == ["confronta"] and (len(a) == 3 or (len(a) == 5 and a[3] == "--solo") or a[3:] == ["--dettagli"]):
            uno, due = leggi(a[1]), leggi(a[2])
            stessi, dove = confronto(uno, due)
            if not stessi:
                print("driver in posti diversi:", ", ".join(f"{k} ({v:+d} byte)" for k, v in sorted(dove.items())) or "solo spostati")
                return 5
            for k, v in sorted(dove.items()):
                print(f"diverso: {k}, {v} byte" + (f" ({dettagli(uno, due, k)})" if a[3:] == ["--dettagli"] and k in uno.posti else ""))
            if not dove:
                print("identiche")
            if len(a) == 5 and set(dove) - set(a[4].split(",")):
                print("DIFFERENZE FUORI DA QUELLO CHE SI VOLEVA")
                return 5
            return 0
        if a[:1] == ["trapianta"] and len(a) >= 5:
            nuova = trapianta(leggi(a[1]), leggi(a[2]), a[4:])
            Collezione(nuova)
            with open(a[3], "wb") as f:
                f.write(nuova)
            with open(a[3], "rb") as f:
                if f.read() != nuova:
                    raise OSError("riletta diversa")
            print(f"scritta: {len(nuova)} byte, sha256 {hashlib.sha256(nuova).hexdigest()}")
            return 0
    except NonVa as e:
        print(f"collezione: {e}")
        return 5
    except OSError as e:
        print(f"collezione: {e}", file=sys.stderr)
        return 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
