#!/usr/bin/env python3
"""Metal, prova metal=si-iop: toglie fix40 di Anathema dalla cache dyld x86_64 di macOS 27 già scritta nel disco della
copia. fix40 (gen_cache.py) fa tornare sempre falso CoreDisplay::UseIOPresentment(): i primi tre byte della funzione,
803d16, diventano 31c0c3. Qui tornano quelli di prima. Solo per le prove.

    metal-iop.py --am ANATHEMA_MEDIA --img DISCO.raw [--verifica]
    metal-iop.py --cartella CARTELLA [--verifica]
    (--dove CARTELLA_NEL_VOLUME: la cache non è in /System/Library/dyld/, ma nella copia che prepara «Aggiorna Anathema»)

--am, --img  il disco: anathema-media apfs-edit dice (stat, sola lettura) in quali blocchi sta ogni file della cache, e
             i byte si cambiano lì. Il file system non cambia: stessi blocchi, stessa grandezza (APFS non ha somme di
             controllo sui dati dei file). Il disco non deve essere montato né in uso
--cartella   invece del disco, una cartella con i file dyld_shared_cache_x86_64* (per le prove)
--verifica   non scrive niente: dice se fix40 c'è e controlla la firma di tutte le pagine
             (uscita 0: fix40 tolta; 3: fix40 presente; 1: qualcosa non torna)

La firma. Ogni file della cache finisce con una firma ad hoc: una «code directory» con lo SHA-256 di ogni pagina da
4 KiB. Il kernel confronta la pagina con quell'impronta quando la carica, quindi insieme ai tre byte si riscrive
l'impronta della loro pagina (32 byte). Cambia così anche il cdhash (l'impronta della code directory), che però non è
scritto da nessuna parte: su Anathema AMFI e la trust cache non ci sono e gen_cache.py stesso lo cambia a ogni
correzione. Grandezza della firma e intestazione restano uguali, quindi nient'altro va rifatto.

Prima di scrivere si controlla tutto: i tre byte, la forma del resto della funzione, l'impronta che la pagina ha adesso.
Se qualcosa non è come atteso si ferma senza toccare niente. Solo testo: nomi, distanze, numeri.
"""
import argparse
import hashlib
import os
import re
import struct
import subprocess
import sys
import uuid

BASE = "dyld_shared_cache_x86_64"
NEL_DISCO = "/System/Library/dyld/"
CD = "/System/Library/Frameworks/CoreDisplay.framework/Versions/A/CoreDisplay"
FUNZIONE = "__ZN11CoreDisplay16UseIOPresentmentEv"
CON_FIX40, SENZA_FIX40 = bytes.fromhex("31c0c3"), bytes.fromhex("803d16")
LUNGA = 12                              # byte della funzione guardati
# la cache che Anathema conosce (26C62): lì la distanza nel file è pubblica (payload.rs, PORT-26C62.md)
UUID_NOTA, DISTANZA_NOTA = "2faf0e8b-2109-3e8d-a587-e0885e369d8f", 127225696
IMPRONTE = {1: ("sha1", 20), 2: ("sha256", 32), 3: ("sha256", 20), 4: ("sha384", 48)}


def parti_m27():
    """Le partizioni dove cercare il volume M27: quella detta dalla live (HML_M27_PARTE, macOS 27 accanto ad altri
    sistemi: mai cercarlo nelle loro) o, di base, le prime cinque."""
    n = os.environ.get("HML_M27_PARTE", "")
    return [int(n)] if n.isdigit() and 1 <= int(n) <= 128 else range(1, 6)


def ferma(testo):
    sys.exit(f"metal-iop: FERMO, {testo}")


# --- da dove si leggono i file della cache -------------------------------------------------------------------------

class Zona:
    """Un file della cache come pezzi di un file vero: [(inizio nel file, lunghezza, posizione in `f`)]."""

    def __init__(self, nome, f, pezzi, grande):
        self.nome, self.f, self.pezzi, self.grande = nome, f, sorted(pezzi), grande
        atteso = 0
        for inizio, lungo, _dove in self.pezzi:
            if inizio != atteso:
                ferma(f"{nome}: nei blocchi del file manca un pezzo a {atteso}")
            atteso = inizio + lungo
        if atteso < grande:
            ferma(f"{nome}: i blocchi coprono {atteso} byte su {grande}")

    def _tratti(self, da, quanti):
        if da < 0 or da + quanti > self.grande:
            ferma(f"{self.nome}: {da}+{quanti} è fuori dal file ({self.grande} byte)")
        for inizio, lungo, dove in self.pezzi:
            a, b = max(da, inizio), min(da + quanti, inizio + lungo)
            if a < b:
                yield dove + a - inizio, a - da, b - a

    def leggi(self, da, quanti):
        out = bytearray(quanti)
        for dove, qui, n in self._tratti(da, quanti):
            self.f.seek(dove)
            d = self.f.read(n)
            if len(d) != n:
                ferma(f"{self.nome}: lettura corta a {da + qui}")
            out[qui:qui + n] = d
        return bytes(out)

    def scrivi(self, da, dati):
        for dove, qui, n in self._tratti(da, len(dati)):
            self.f.seek(dove)
            self.f.write(dati[qui:qui + n])
        self.f.flush()
        os.fsync(self.f.fileno())


def dalla_cartella(cartella, scrive):
    zone = {}
    for nome in sorted(os.listdir(cartella)):
        if re.fullmatch(re.escape(BASE) + r"(\.\d\d)?", nome):
            p = os.path.join(cartella, nome)
            n = os.path.getsize(p)
            zone[nome] = Zona(nome, open(p, "r+b" if scrive else "rb"), [(0, n, 0)], n)
    return zone


def ae(am, dove, *args):
    return subprocess.run([am, "apfs-edit", dove, *args], capture_output=True, text=True)


def inizio_partizione(f, n):
    """Byte in cui comincia la partizione GPT n (settori da 512 byte, come apfs-edit) e grandezza dei blocchi APFS."""
    f.seek(512)
    h = f.read(512)
    if h[:8] != b"EFI PART":
        ferma("il disco non ha una tabella GPT")
    tabella, quante, lunga = struct.unpack_from("<QII", h, 72)
    if not 1 <= n <= quante:
        ferma(f"la partizione {n} non c'è")
    f.seek(tabella * 512 + (n - 1) * lunga)
    inizio = struct.unpack_from("<Q", f.read(lunga), 32)[0] * 512
    f.seek(inizio)
    nx = f.read(40)
    if nx[32:36] != b"NXSB":
        ferma(f"la partizione {n} non comincia con un contenitore APFS")
    return inizio, struct.unpack_from("<I", nx, 36)[0]


def dal_disco(am, img, scrive):
    for n in parti_m27():
        r = ae(am, f"{img}@p{n}")
        if r.returncode == 0 and re.search(r'volume "M27" .*(?<!not )editable', r.stdout):
            break
    else:
        ferma("nessun volume M27 modificabile nel disco")
    dove = f"{img}@p{n}"
    r = ae(am, dove, "--volume", "M27", "ls", NEL_DISCO.rstrip("/"))
    if r.returncode:
        ferma(f"apfs-edit ls: {(r.stderr or r.stdout).strip()[:300]}")
    nomi = sorted(set(re.findall(r"(?m)\s(" + re.escape(BASE) + r"(?:\.\d\d)?)$", r.stdout)))
    f = open(img, "r+b" if scrive else "rb")
    base, blocco = inizio_partizione(f, n)
    print(f"  partizione {n}, volume M27: {len(nomi)} file della cache")
    zone = {}
    for nome in nomi:
        r = ae(am, dove, "--volume", "M27", "stat", NEL_DISCO + nome)
        if r.returncode:
            ferma(f"apfs-edit stat {nome}: {(r.stderr or r.stdout).strip()[:300]}")
        grande = re.search(r"(?m)^\s*dstream size (\d+) ", r.stdout)
        pezzi = [tuple(map(int, x)) for x in re.findall(r"(?m)^\s*extent @(\d+) len (\d+) block (\d+)$", r.stdout)]
        if not grande or not pezzi:
            ferma(f"{nome}: apfs-edit non dice in quali blocchi sta (file compresso?)")
        if any(b == 0 for _a, _l, b in pezzi):
            ferma(f"{nome}: il file ha dei buchi")
        zone[nome] = Zona(nome, f, [(a, lungo, base + b * blocco) for a, lungo, b in pezzi], int(grande.group(1)))
    return zone


# --- la cache --------------------------------------------------------------------------------------------------------

class Cache:
    """La cache divisa in più file: indirizzi, immagini, segmenti e simboli (come la classe Cache di gen_cache.py)."""

    def __init__(self, zone):
        if BASE not in zone:
            ferma(f"manca il file principale {BASE}")
        self.zone, self.mappe = zone, []        # (indirizzo, grandezza, distanza nel file, zona)
        for nome, z in zone.items():
            testa = z.leggi(0, 0x200)
            if not re.fullmatch(rb"dyld_v1 +x86_64\0+", testa[:16]):
                ferma(f"{nome}: non comincia come una cache dyld x86_64")
            tabella, n = struct.unpack_from("<II", testa, 0x10)
            for i in range(n):
                va, grande, da = struct.unpack("<QQQ", z.leggi(tabella + 32 * i, 24))
                self.mappe.append((va, grande, da, z))
        self.prima = zone[BASE]
        testa = self.prima.leggi(0, 0x200)
        self.uuid = str(uuid.UUID(bytes=testa[0x58:0x68]))
        tabella, n = struct.unpack_from("<II", testa, 0x1C0)
        elenco = self.prima.leggi(tabella, 32 * n)
        self.immagini = {}
        for i in range(n):
            va, _t, _i, nome = struct.unpack_from("<QQQI", elenco, 32 * i)
            self.immagini[self.prima.leggi(nome, min(512, self.prima.grande - nome)).split(b"\0")[0].decode()] = va

    def dove(self, va):
        for base, grande, da, z in self.mappe:
            if base <= va < base + grande:
                return z, da + va - base
        ferma(f"l'indirizzo {va:#x} non è nella cache")

    def leggi(self, va, n):
        z, da = self.dove(va)
        return z.leggi(da, n)

    def comandi(self, immagine):
        if immagine not in self.immagini:
            ferma(f"{immagine} non è nella cache")
        va = self.immagini[immagine]
        n, grande = struct.unpack("<II", self.leggi(va + 16, 8))
        lc, p = self.leggi(va + 32, grande), 0
        for _ in range(n):
            cmd, grande = struct.unpack_from("<II", lc, p)
            yield cmd, lc[p:p + grande]
            p += grande

    def segmenti(self, immagine):
        """[(nome, indirizzo, grandezza, distanza nel file)]"""
        return [(c[8:24].rstrip(b"\0").decode(), *struct.unpack_from("<QQQ", c, 24))
                for cmd, c in self.comandi(immagine) if cmd == 0x19]

    def simbolo(self, immagine, nome):
        """L'indirizzo del simbolo, None se non c'è."""
        le = next((s for s in self.segmenti(immagine) if s[0] == "__LINKEDIT"), None)
        tab = next((struct.unpack_from("<IIII", c, 8) for cmd, c in self.comandi(immagine) if cmd == 2), None)
        if not le or not tab:
            return None
        symoff, quanti, stroff, _ = tab
        z, da = self.dove(le[1] + stroff - le[3])
        cerca, trovati = nome.encode() + b"\0", set()
        for strx, tipo, _s, _d, valore in struct.iter_unpack("<IBBHQ", self.leggi(le[1] + symoff - le[3], 16 * quanti)):
            if tipo & 0xEE == 0x0E and da + strx + len(cerca) <= z.grande and z.leggi(da + strx, len(cerca)) == cerca:
                trovati.add(valore)
        if len(trovati) > 1:
            ferma(f"{len(trovati)} simboli diversi con il nome {nome}")
        return trovati.pop() if trovati else None

    def per_byte(self, immagine):
        """Senza simboli: l'unico punto del codice con i tre byte (cambiati o no) e il seguito di UseIOPresentment."""
        testo = next(s for s in self.segmenti(immagine) if s[0] == "__TEXT")
        forma = re.compile(rb"(?:\x31\xc0\xc3|\x80\x3d\x16)[\s\S]{3}[\x00\x01][\x74\x75][\s\S]\x48\x83\x3d")
        punti = [testo[1] + m.start() for m in forma.finditer(self.leggi(testo[1], testo[2]))]
        punti = [va for va in punti if self.interruttore(immagine, va)]
        if len(punti) != 1:
            ferma(f"{FUNZIONE} non ha un simbolo e i byte vicini danno {len(punti)} punti invece di uno")
        return punti[0]

    def interruttore(self, immagine, va):
        """La funzione comincia confrontando un byte dei dati di CoreDisplay con un numero: il segmento di quel byte
        (i tre byte di fix40 coprono solo il primo della distanza, gli altri ci sono ancora). None se non torna."""
        dist = struct.unpack("<i", SENZA_FIX40[2:] + self.leggi(va + 3, 3))[0]
        dato = va + 7 + dist
        for nome, base, grande, _ in self.segmenti(immagine):
            if base <= dato < base + grande and nome.startswith("__DATA"):
                return f"{nome}+{dato - base:#x}"
        return None


# --- la firma -------------------------------------------------------------------------------------------------------

class Firma:
    """La firma in fondo a un file della cache: le code directory e le impronte delle pagine."""

    def __init__(self, z):
        self.z = z
        self.da, self.lunga = struct.unpack("<QQ", z.leggi(0x28, 16))
        magia, _n, quanti = struct.unpack(">III", z.leggi(self.da, 12))
        if magia != 0xFADE0CC0 or quanti > 64:
            ferma(f"{z.nome}: la firma non è dove dice l'intestazione")
        self.cd = []                    # (posizione nel file, lunghezza, distanza impronte, quante, limite, tipo, pagina)
        for i in range(quanti):
            _posto, dist = struct.unpack(">II", z.leggi(self.da + 12 + 8 * i, 8))
            magia, lunga = struct.unpack(">II", z.leggi(self.da + dist, 8))
            if magia != 0xFADE0C02:
                continue
            t = z.leggi(self.da + dist, 96)
            versione, _f, impronte, _id, _sp, quante, limite, grande, tipo, _p, pagina = struct.unpack_from(
                ">IIIIIIIBBBB", t, 8)
            if tipo not in IMPRONTE or IMPRONTE[tipo][1] != grande:
                ferma(f"{z.nome}: tipo di impronta {tipo} ({grande} byte) non previsto")
            if limite != self.da or quante != -(-limite >> pagina):
                ferma(f"{z.nome}: la firma copre {limite} byte in {quante} pagine, attesi {self.da}")
            # versioni 0x20500 in poi: un secondo elenco di impronte (qui non c'è mai)
            if versione >= 0x20500 and struct.unpack_from(">I", t, 92)[0]:
                ferma(f"{z.nome}: la firma ha un secondo elenco di impronte")
            self.cd.append((self.da + dist, lunga, impronte, quante, limite, tipo, 1 << pagina))
        if not self.cd:
            ferma(f"{z.nome}: nessuna code directory nella firma")

    @staticmethod
    def impronta(tipo, dati):
        nome, n = IMPRONTE[tipo]
        return hashlib.new(nome, dati).digest()[:n]

    def pagina(self, cd, da):
        """(posizione dell'impronta, impronta scritta, inizio della pagina, pagina) della pagina che contiene `da`."""
        pos, _l, impronte, _q, limite, tipo, grande = cd
        n = da // grande
        lunga = IMPRONTE[tipo][1]
        dove = pos + impronte + n * lunga
        return dove, self.z.leggi(dove, lunga), n * grande, self.z.leggi(n * grande, min(grande, limite - n * grande))

    def cdhash(self, cd):
        return self.impronta(cd[5], self.z.leggi(cd[0], cd[1]))[:20].hex()

    def tutte(self):
        """Quante pagine non corrispondono alla loro impronta (tutto il file)."""
        male = []
        for pos, _l, impronte, quante, limite, tipo, grande in self.cd:
            n = IMPRONTE[tipo][1]
            scritte = self.z.leggi(pos + impronte, quante * n)
            passo = max(1, (4 << 20) // grande)
            for i in range(0, quante, passo):
                pezzo = self.z.leggi(i * grande, min(passo * grande, limite - i * grande))
                for j in range(0, len(pezzo), grande):
                    k = i + j // grande
                    if self.impronta(tipo, pezzo[j:j + grande]) != scritte[k * n:k * n + n]:
                        male.append(k)
        return male


def lavora(zone, verifica):
    c = Cache(zone)
    nota = c.uuid == UUID_NOTA
    print(f"  cache {c.uuid}" + (" (26C62, quella di Anathema)" if nota else ": NON è quella che Anathema conosce"))
    va = c.simbolo(CD, FUNZIONE)
    come = "simbolo"
    if va is None:
        va, come = c.per_byte(CD), "byte vicini (il simbolo non c'è)"
    z, da = c.dove(va)
    print(f"  CoreDisplay::UseIOPresentment(): {z.nome}+{da}, trovata per {come}")
    if nota and (z.nome, da) != (BASE, DISTANZA_NOTA):
        ferma(f"in questa cache la funzione deve essere a {BASE}+{DISTANZA_NOTA}")
    ora = z.leggi(da, LUNGA)
    if ora[:3] not in (CON_FIX40, SENZA_FIX40):
        ferma(f"i primi tre byte sono {ora[:3].hex()}, attesi {CON_FIX40.hex()} (con fix40) o {SENZA_FIX40.hex()} "
              "(senza): non è la funzione che fix40 conosce; niente è stato scritto")
    dato = c.interruttore(CD, va)
    if not dato or ora[9:12] != bytes.fromhex("48833d"):
        ferma("il seguito della funzione non è quello atteso: niente è stato scritto")
    presente = ora[:3] == CON_FIX40
    print(f"  fix40: {'presente' if presente else 'già tolta'} ({ora[:3].hex()}); l'interruttore della funzione sta in "
          f"{dato}, confrontato con {ora[6]}")

    firma = Firma(z)
    scritture = []                      # impronte da rifare: (posizione, nuova)
    for cd in firma.cd:
        dove, scritta, inizio, pagina = firma.pagina(cd, da)
        if da + 3 > inizio + len(pagina):
            ferma("i tre byte stanno a cavallo di due pagine: caso non previsto")
        q = da - inizio
        con, senza = (firma.impronta(cd[5], pagina[:q] + b + pagina[q + 3:]) for b in (CON_FIX40, SENZA_FIX40))
        # «con» quando i byte sono già a posto: una scrittura interrotta a metà, si finisce
        if scritta not in ((con,) if presente else (con, senza)):
            ferma(f"la pagina {inizio // cd[6]} non corrisponde alla sua impronta già prima: niente è stato scritto")
        if scritta != senza:
            scritture.append((dove, senza))
        print(f"  firma: pagina {inizio // cd[6]} da {cd[6]} byte, impronta a {z.nome}+{dove}, cdhash {firma.cdhash(cd)}")

    if not verifica and (presente or scritture):
        if presente:
            z.scrivi(da, SENZA_FIX40)
        for dove, nuova in scritture:
            z.scrivi(dove, nuova)
        if z.leggi(da, 3) != SENZA_FIX40:
            ferma("i byte riletti non sono quelli scritti")
        presente = False
        print(f"  SCRITTO: {CON_FIX40.hex()} -> {SENZA_FIX40.hex()} e {len(scritture)} impronta/e; "
              f"cdhash {', '.join(firma.cdhash(cd) for cd in firma.cd)}")

    male = firma.tutte()
    if male:
        ferma(f"{len(male)} pagine non corrispondono alla firma (la prima: {male[0]})")
    print(f"  firma: tutte le pagine corrispondono ({sum(cd[3] for cd in firma.cd)})")
    print("  esito: " + ("fix40 PRESENTE, UseIOPresentment() risponde sempre no" if presente else
                         "fix40 TOLTA, UseIOPresentment() decide da sola"))
    return 3 if presente else 0


def main():
    global NEL_DISCO
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--am")
    ap.add_argument("--img")
    ap.add_argument("--cartella")
    ap.add_argument("--verifica", action="store_true")
    ap.add_argument("--dove", default=NEL_DISCO)
    A = ap.parse_args()
    NEL_DISCO = A.dove.rstrip("/") + "/"
    if bool(A.cartella) == bool(A.am and A.img):
        ap.error("servono --am e --img, oppure --cartella")
    print("== Metal: fix40 (IOPresentment) nella cache dyld x86_64" + (", sola verifica" if A.verifica else ""))
    zone = dalla_cartella(A.cartella, not A.verifica) if A.cartella else dal_disco(A.am, A.img, not A.verifica)
    try:
        return lavora(zone, A.verifica)
    finally:
        for z in zone.values():
            z.f.close()


if __name__ == "__main__":
    sys.exit(main())
