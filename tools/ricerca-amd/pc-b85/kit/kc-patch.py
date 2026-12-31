"""La correzione della collezione AMD del «PC B85», calcolata sulla collezione vera (xkc-amd.bin del disco USB di C).

kc-patch.py analizza XKC-AMD.BIN                   nomi dei kext AMD e delle loro personalità (solo nomi, niente valori)
kc-patch.py calcola XKC-AMD.BIN VARIANTE USCITA    scrive le righe della correzione (posizione, byte di prima, byte dopo)
kc-patch.py applica XKC-AMD.BIN CORREZIONE USCITA  la applica (per provarla qui come farà il kit sul PC)

La collezione è quella di tools/kcbuild.py di Anathema: 64 byte di intestazione («ANAXKC», base, grandezza del blocco,
posizione e lunghezza dell'elenco XML dei kext), poi il blocco. L'elenco XML è scritto da kcbuild, senza ID/IDREF.
Si cambiano solo pochi byte DENTRO l'elenco, a parità di lunghezza: il resto del file non si tocca.

Varianti:
  senza-acc  l'acceleratore AMD (com.apple.kext.AMDRadeonX4000) non si aggancia più alla scheda: nelle sue personalità
             IOProviderClass «IOPCIDevice» diventa «IOPCIDevicX», che non esiste. Restano controller, framebuffer e
             servizi della scheda: macOS disegna la scrivania senza Metal, come nell'avvio normale, ma sulle uscite AMD.
Nel file della correzione ci sono solo posizioni e poche lettere (nomi di classi), nessun pezzo di codice di Apple.
"""
import hashlib
import re
import struct
import sys

MAGIC = 0x434B58414E41
ACC = "com.apple.kext.AMDRadeonX4000"


def leggi(p):
    d = open(p, "rb").read()
    m, base, total, poff, plen = struct.unpack_from("<QQQQQ", d, 0)
    if m != MAGIC:
        sys.exit("non è una collezione di Anathema (intestazione)")
    a = 64 + poff
    xml = d[a:a + plen]
    if not xml.startswith(b"<?xml") or b"</plist>" not in xml[-16:]:
        sys.exit("elenco dei kext non trovato dove dice l'intestazione")
    return d, a, xml


def dizionari_kext(xml):
    """(inizio, fine, bundle id) di ogni dizionario di primo livello dentro _PrelinkInfoDictionary."""
    i = xml.index(b"<key>_PrelinkInfoDictionary</key>")
    i = xml.index(b"<array>", i) + 7
    out, prof, st = [], 0, None
    for t in re.finditer(rb"<dict>|</dict>|<dict/>|</array>", xml[i:]):
        k = t.group()
        if k == b"<dict>":
            if prof == 0:
                st = i + t.start()
            prof += 1
        elif k == b"</dict>":
            prof -= 1
            if prof == 0:
                blk = xml[st:i + t.end()]
                b = re.search(rb"<key>CFBundleIdentifier</key>\s*<string>([^<]*)</string>", blk)
                out.append((st, i + t.end(), b.group(1).decode() if b else "?"))
        elif k == b"</array>" and prof == 0:
            break
    return out


def personalita(blk):
    """(nome, inizio, fine) delle personalità nel dizionario di un kext (posizioni relative a blk)."""
    m = re.search(rb"<key>IOKitPersonalities</key>\s*<dict>", blk)
    if not m:
        return []
    i, prof, out, nome, st = m.end(), 1, [], None, None
    for t in re.finditer(rb"<key>([^<]*)</key>|<dict>|</dict>", blk[i:]):
        if t.group(1) is not None:
            if prof == 1:
                nome = t.group(1).decode()
            continue
        if t.group() == b"<dict>":
            if prof == 1:
                st = i + t.start()
            prof += 1
        else:
            prof -= 1
            if prof == 1:
                out.append((nome, st, i + t.end()))
            if prof == 0:
                break
    return out


def analizza(p):
    d, a, xml = leggi(p)
    ks = dizionari_kext(xml)
    print("collezione %d byte, sha256 %s, elenco a %d (%d byte), %d kext" % (len(d), hashlib.sha256(d).hexdigest(), a, len(xml), len(ks)))
    for st, en, bid in ks:
        if "AMD" not in bid and "ATI" not in bid:
            continue
        blk = xml[st:en]
        print("kext", bid)
        for nome, s, e in personalita(blk):
            pb = blk[s:e]
            cl = re.search(rb"<key>IOClass</key>\s*<string>([^<]*)</string>", pb)
            pr = re.search(rb"<key>IOProviderClass</key>\s*<string>([^<]*)</string>", pb)
            chiavi = sorted(set(k.decode() for k in re.findall(rb"<key>([^<]*)</key>", pb)))
            print("   personalità %s: IOClass %s, IOProviderClass %s, chiavi: %s" % (
                nome, cl.group(1).decode() if cl else "-", pr.group(1).decode() if pr else "-", " ".join(chiavi)[:400]))
    # argomenti d'avvio che i driver AMD potrebbero leggere (solo se ci sono o no)
    for s in (b"amd_no_dgpu_accel", b"-amd_no_dgpu_accel", b"radvesa", b"agdpmod", b"connector-priority", b"ATY,bin_image",
              b"CFG_USE_AGDC", b"aty_config", b"aty_properties", b"ATY,ConnectorInfo", b"CAIL_DisableAcceleration"):
        print("testo %-26s %d volte" % (s.decode(), d.count(s)))


def calcola(p, variante, uscita):
    d, a, xml = leggi(p)
    righe = []
    if variante != "senza-acc":
        sys.exit("varianti: senza-acc")
    ks = [k for k in dizionari_kext(xml) if k[2] == ACC]
    if len(ks) != 1:
        sys.exit("kext %s trovato %d volte" % (ACC, len(ks)))
    st, en, _ = ks[0]
    blk = xml[st:en]
    vecchio, nuovo = b"<string>IOPCIDevice</string>", b"<string>IOPCIDevicX</string>"
    for nome, s, e in personalita(blk):
        pb = blk[s:e]
        for m in re.finditer(rb"<key>IOProviderClass</key>\s*" + re.escape(vecchio), pb):
            q = a + st + s + m.end() - len(vecchio)
            assert d[q:q + len(vecchio)] == vecchio
            # cambia solo la lettera finale: «e» -> «X»
            pos = q + len(b"<string>IOPCIDevic")
            righe.append((pos, d[pos:pos + 1].hex(), b"X".hex(), nome))
    if not righe:
        sys.exit("nessuna personalità dell'acceleratore si aggancia a IOPCIDevice: correzione non calcolata")
    nd = bytearray(d)
    for pos, _, n, _ in righe:
        nd[pos:pos + 1] = bytes.fromhex(n)
    with open(uscita, "w") as f:
        f.write("# variante %s: %d cambi\n" % (variante, len(righe)))
        f.write("prima %s %d\n" % (hashlib.sha256(d).hexdigest(), len(d)))
        f.write("dopo %s %d\n" % (hashlib.sha256(nd).hexdigest(), len(nd)))
        for pos, o, n, nome in righe:
            f.write("cambia %d %s %s %s\n" % (pos, o, n, nome))
    print(open(uscita).read(), end="")


def applica(p, corr, uscita):
    d = bytearray(open(p, "rb").read())
    prima = dopo = None
    for r in open(corr):
        c = r.split()
        if not c or c[0].startswith("#"):
            continue
        if c[0] == "prima":
            prima = c[1]
        elif c[0] == "dopo":
            dopo = c[1]
        elif c[0] == "cambia":
            pos, o, n = int(c[1]), bytes.fromhex(c[2]), bytes.fromhex(c[3])
            if d[pos:pos + len(o)] != o:
                sys.exit("byte diversi da quelli attesi a %d" % pos)
            d[pos:pos + len(o)] = n
    if hashlib.sha256(open(p, "rb").read()).hexdigest() != prima:
        sys.exit("la collezione di partenza non è quella attesa")
    if hashlib.sha256(d).hexdigest() != dopo:
        sys.exit("dopo la correzione l'impronta non torna")
    open(uscita, "wb").write(d)
    print("correzione applicata, impronta giusta")


if __name__ == "__main__":
    c = sys.argv[1:]
    if c[:1] == ["analizza"] and len(c) == 2:
        analizza(c[1])
    elif c[:1] == ["calcola"] and len(c) == 4:
        calcola(c[1], c[2], c[3])
    elif c[:1] == ["applica"] and len(c) == 4:
        applica(c[1], c[2], c[3])
    else:
        sys.exit(__doc__)
