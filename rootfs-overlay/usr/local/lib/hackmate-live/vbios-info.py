"""Aiuto di hml-salva-vbios: legge una VBIOS AMD e stampa SOLO identità, grandezze e somme di controllo (mai il contenuto).

  vbios-info.py info ROM VENDOR DEVICE FONTE          esce con 0 se è una VBIOS ATOM della scheda, 3 se no
  vbios-info.py vfct TABELLA VENDOR DEVICE BDF USCITA  estrae dalla tabella ACPI VFCT l'immagine della scheda in USCITA

Che cosa guarda (strutture pubbliche: specifica PCI della ROM d'espansione, atombios.h di amdgpu):
  - le immagini della ROM (0x55AA, struttura PCIR: numeri PCI, tipo di codice 0 = x86 «legacy», 3 = EFI, lunghezza);
  - l'intestazione ATOM (puntatore a 0x48, firma «ATOM») e il numero di parte AMD («113-...») se c'è;
  - cosa ne farebbe macOS: AMD9500Controller (AMDSupport, AtomBiosProxy) prende al massimo 64 KB, o dalla proprietà
    ATY,bin_image del dispositivo PCI o dal BAR della ROM (registro 0x30); dal BAR la accetta solo se la prima immagine
    dichiara al byte 2 da 1 a 128 blocchi da 512 byte (al massimo 64 KB) e la somma dei suoi byte fa 0. Acceleratore
    (AMDRadeonX4000) e HWLibs prendono poi ATY,bin_image fino a 128 KB.
Nessun byte della VBIOS esce da qui: solo numeri, il numero di parte e gli sha256.
"""
import hashlib
import struct
import sys

PIENO = 0x10000      # quanto copia AtomBiosProxy (buffer di 64 KB)


def u16(d, o):
    return struct.unpack_from("<H", d, o)[0] if o + 2 <= len(d) else None


def immagini(d):
    out, off = [], 0
    while off + 0x1A <= len(d) and d[off:off + 2] == b"\x55\xaa":
        p = u16(d, off + 0x18)
        if p is None or off + p + 0x18 > len(d) or d[off + p:off + p + 4] != b"PCIR":
            out.append(dict(off=off, pcir=False))
            break
        q = off + p
        ven, dev = struct.unpack_from("<HH", d, q + 4)
        lung = u16(d, q + 0x10) * 512
        tipo, ultimo = d[q + 0x14], d[q + 0x15] & 0x80
        out.append(dict(off=off, pcir=True, ven=ven, dev=dev, lung=lung, tipo=tipo))
        if ultimo or lung == 0:
            break
        off += lung
    return out


def numero_di_parte(d):
    i = d.find(b"113-", 0, 0x2000)
    if i < 0:
        return None
    j = i
    while j < len(d) and j - i < 40 and 0x20 < d[j] < 0x7f:
        j += 1
    return d[i:j].decode("ascii")


def info(rom, ven, dev, fonte):
    d = open(rom, "rb").read()
    ven, dev = int(ven, 16), int(dev, 16)
    print("  fonte %s: %d byte (%d KB), sha256 %s" % (fonte, len(d), len(d) // 1024, hashlib.sha256(d).hexdigest()))
    if d[:2] != b"\x55\xaa":
        print("  non inizia con 55 AA")
        return 3
    imm = immagini(d)
    tipi = {0: "x86", 1: "Open Firmware", 2: "PA-RISC", 3: "EFI"}
    for n, i in enumerate(imm):
        if not i["pcir"]:
            print("  immagine %d a 0x%x: senza struttura PCIR" % (n, i["off"]))
            continue
        print("  immagine %d a 0x%x: %04x:%04x, codice %s, %d byte" % (
            n, i["off"], i["ven"], i["dev"], tipi.get(i["tipo"], "tipo %d" % i["tipo"]), i["lung"]))
    prima = imm[0] if imm and imm[0]["pcir"] else None
    h = u16(d, 0x48)
    atom = h is not None and d[h + 4:h + 8] == b"ATOM"
    print("  intestazione ATOM: %s" % ("a 0x%x" % h if atom else "assente"))
    pn = numero_di_parte(d)
    print("  numero di parte: %s" % (pn or "non trovato"))
    if prima and (prima["ven"], prima["dev"]) != (ven, dev):
        print("  ATTENZIONE: la VBIOS dice %04x:%04x, la scheda %04x:%04x (VBIOS di un altro modello?)" % (
            prima["ven"], prima["dev"], ven, dev))
    # cosa farebbe macOS (AtomBiosProxy::validateAtomBiosImage, readPciAtomBiosImage)
    blocchi = d[2] if len(d) > 2 else 0
    legacy = blocchi * 512
    somma = sum(d[:legacy]) & 0xFF if 0 < legacy <= len(d) else None
    ok_bar = 0 < blocchi <= 0x80 and somma == 0
    print("  prima immagine: %d byte (byte 2 = 0x%02x), somma dei byte %s, sha256 %s" % (
        legacy, blocchi, "0 (giusta)" if somma == 0 else "SBAGLIATA" if somma is not None else "non calcolabile",
        hashlib.sha256(d[:legacy]).hexdigest() if 0 < legacy <= len(d) else "-"))
    print("  macOS dal BAR della ROM (AMDSupport): %s" % (
        "la accetta (prima immagine entro 64 KB, somma giusta)" if ok_bar else
        "la RIFIUTA (prima immagine oltre 64 KB o somma sbagliata): servirebbe ATY,bin_image"))
    if len(d) > 0x20000:
        print("  nota: letti %d KB, il BAR della ROM di macOS ne copia 64, acceleratore e HWLibs al massimo 128" % (len(d) // 1024))
    buona = atom and prima is not None and prima["ven"] == 0x1002
    return 0 if buona else 3


def vfct(tab, ven, dev, bdf, out):
    d = open(tab, "rb").read()
    ven, dev = int(ven, 16), int(dev, 16)
    if d[:4] != b"VFCT" or len(d) < 0x4C:
        print("  vfct: tabella rotta")
        return 3
    lung = struct.unpack_from("<I", d, 4)[0]
    off = struct.unpack_from("<I", d, 0x34)[0]
    bus, devfn = int(bdf.split(":")[1], 16), bdf.split(":")[2]
    slot, fn = int(devfn.split(".")[0], 16), int(devfn.split(".")[1])
    trovate, solo_id = [], None
    while off + 28 <= min(lung, len(d)):
        b, s, f, v, i, ssv, ssd, rev, n = struct.unpack_from("<IIIHHHHII", d, off)
        img = off + 28
        if n == 0 or img + n > len(d):
            break
        trovate.append("%02x:%02x.%d %04x:%04x %d byte" % (b, s, f, v, i, n))
        if (v, i) == (ven, dev):
            if (b, s, f) == (bus, slot, fn):
                open(out, "wb").write(d[img:img + n])
                print("  vfct: immagine della scheda %s, %d byte" % (bdf, n))
                return 0
            solo_id = solo_id or (img, n, b, s, f)
        off = img + n
    if solo_id:
        # il firmware numera i bus a modo suo (amdgpu confronta con il bus secondario del ponte): basta lo stesso numero PCI
        img, n, b, s, f = solo_id
        open(out, "wb").write(d[img:img + n])
        print("  vfct: immagine %04x:%04x al bus del firmware %02x:%02x.%d (per Linux %s), %d byte" % (ven, dev, b, s, f, bdf, n))
        return 0
    print("  vfct: nessuna immagine per %04x:%04x (ci sono: %s)" % (ven, dev, ", ".join(trovate) or "nessuna"))
    return 3


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 5 and a[0] == "info":
        sys.exit(info(*a[1:]))
    if len(a) == 6 and a[0] == "vfct":
        sys.exit(vfct(*a[1:]))
    sys.exit(__doc__)
