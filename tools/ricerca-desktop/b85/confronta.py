"""Gli altri dischi del PC finto sono rimasti com'erano? Il riferimento è il disco dopo un giro del firmware da solo.
   confronta.py ORIGINALE RIFERIMENTO [DOPO]      (dischi creati dalla prova, con dentro solo file finti)

Il firmware di QEMU (OVMF) scrive il file NvVars nella prima partizione FAT che trova, anche senza macOS, e lo riscrive a
ogni avvio con un contenuto diverso. Quindi NvVars può cambiare solo se il firmware da solo l'ha già creato in quel disco,
e solo lui: i suoi blocchi (liberi, prima), le sue voci di cartella e della FAT, i contatori dello spazio libero. Tutto il
resto, in qualunque settore, è un errore: uscita 1.
Senza DOPO: che cosa ha fatto il firmware da solo (deve stare nella stessa regola)."""
import os
import sys

EFI = 2048 * 512            # la prima partizione comincia qui (FAT32)
NV = b"NVVARS     "


def somma(corto):
    s = 0
    for c in corto:
        s = (((s & 1) << 7) + (s >> 1) + c) & 255
    return s


class Fat:
    """Quanto basta di una FAT32: la FAT, la cartella principale e il file NvVars."""

    def __init__(self, f):
        def leggi(off, n):
            f.seek(EFI + off)
            return f.read(n)
        b = leggi(0, 512)

        def num(x, y):
            return int.from_bytes(b[x:y], "little")
        self.ris, self.nfat, self.lung, self.spc = num(14, 16), b[16], num(36, 40), b[13] or 1
        self.fine = EFI + num(32, 36) * 512
        self.dati = self.ris + self.nfat * self.lung
        self.fat = leggi(self.ris * 512, self.lung * 512)
        self.radice = self.catena(num(44, 48))
        self.voci, self.nv, self.blocchi_nv = {}, set(), set()      # posizione (settore, voce) -> 32 byte
        ordine = []
        for c in self.radice:
            dati = leggi((self.dati + (c - 2) * self.spc) * 512, self.spc * 512)
            for i in range(0, len(dati), 32):
                posto = (self.dati + (c - 2) * self.spc + i // 512, i % 512 // 32)
                self.voci[posto] = dati[i:i + 32]
                ordine.append(posto)
        for k, posto in enumerate(ordine):
            v = self.voci[posto]
            if v[:11] != NV or v[11] & 0x18:
                continue
            self.nv.add(posto)
            while k and self.voci[ordine[k - 1]][11] == 0x0F and self.voci[ordine[k - 1]][13] == somma(NV) \
                    and self.voci[ordine[k - 1]][0] != 0xE5:        # il nome lungo sta nelle voci prima
                k -= 1
                self.nv.add(ordine[k])
            self.blocchi_nv |= set(self.catena(int.from_bytes(v[26:28] + v[20:22], "little")))

    def voce(self, c):
        return int.from_bytes(self.fat[c * 4:c * 4 + 4], "little") & 0x0FFFFFFF

    def catena(self, c):
        visti = []
        while 2 <= c < 0x0FFFFFF0 and c * 4 < len(self.fat) and c not in visti:
            visti.append(c)
            c = self.voce(c)
        return visti


def motivo(off, x, y, p, d):
    """Perché questo settore può essere diverso ('' = non può). p, d: le Fat prima e dopo; None se NvVars non c'entra."""
    if p is None or not EFI <= off < p.fine:
        return ""
    s = (off - EFI) // 512
    diversi = [k for k in range(512) if x[k:k + 1] != y[k:k + 1]]
    if s in (1, 7):
        return "contatori dello spazio libero" if all(488 <= k < 496 for k in diversi) else ""
    if s < p.ris:
        return ""
    nostri = p.blocchi_nv | d.blocchi_nv
    if s < p.dati:
        primo = (s - p.ris) % p.lung * 128
        return "FAT, solo blocchi di NvVars" if all(primo + k // 4 in nostri for k in diversi) else ""
    c = (s - p.dati) // p.spc + 2
    if c in p.radice:
        return "cartella principale, solo le voci di NvVars" if all(
            (s, k // 32) in p.nv or ((s, k // 32) in d.nv and x[k // 32 * 32] in (0, 0xE5)) for k in diversi) else ""
    if c in nostri and (c in p.blocchi_nv or p.voce(c) == 0):
        return "contenuto di NvVars"
    return ""


def confronta(prima, dopo, nvvars):
    """(settori vietati, settori di NvVars); scrive quali."""
    vietati = suoi = 0
    with open(prima, "rb") as a, open(dopo, "rb") as b:
        p, d = (Fat(a), Fat(b)) if nvvars else (None, None)
        a.seek(0)
        b.seek(0)
        base = 0
        while True:
            x, y = a.read(1 << 20), b.read(1 << 20)
            if not x and not y:
                break
            if x != y:
                for i in range(0, max(len(x), len(y)), 512):
                    u, v = x[i:i + 512], y[i:i + 512]
                    if u == v:
                        continue
                    perche = motivo(base + i, u, v, p, d) if len(u) == len(v) == 512 else ""
                    suoi, vietati = suoi + bool(perche), vietati + (not perche)
                    if vietati + suoi <= 40 or not perche and vietati <= 25:
                        print(f"  byte {base + i}: {perche or 'VIETATO'}")
            base += max(len(x), len(y))
    return vietati, suoi


def main(originale, riferimento, dopo=""):
    with open(originale, "rb") as f, open(riferimento, "rb") as g:
        creato = bool(Fat(g).nv) and not Fat(f).nv          # il firmware da solo ha creato NvVars in questo disco?
    if os.path.getsize(riferimento) != os.path.getsize(dopo or originale):
        print("la dimensione è cambiata")
        return 1
    vietati, suoi = confronta(*((riferimento, dopo) if dopo else (originale, riferimento)), creato)
    print(f"{os.path.basename(dopo or riferimento)}: " + (f"ROSSO, {vietati} settori cambiati" if vietati else
          f"cambiato solo NvVars del firmware ({suoi} settori)" if suoi else "IDENTICO"))
    return 1 if vietati else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
