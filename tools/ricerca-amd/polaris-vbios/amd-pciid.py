"""Aggiunge numeri PCI alle personalità dei kext AMD di Tahoe, in una COPIA (come amd-entitlement.py): per le schede che
Tahoe non prende per numero ma che hanno lo stesso chip, per esempio la RX 580 2048SP (1002:6FDF, Polaris 20 come la
67DF). Sotto Anathema le device-properties EFI non arrivano ai dispositivi PCI (manca AppleACPIPlatform, STATO § 3.3),
quindi lo spoof di device-id che si fa con OpenCore non c'è: si allarga invece IOPCIMatch nella copia che va nella collezione.

  amd-pciid.py CARTELLA_COPIA MODELLO NUOVO [NUOVO...]

Per ogni personalità (anche nei plug-in) la cui IOPCIMatch contiene MODELLO (per esempio 0x67DF1002) aggiunge i NUOVI
(per esempio 0x6FDF1002), una volta sola; stampa kext, personalità e classe. Tocca solo Info.plist, nessun eseguibile.
Note (A33, a tavolino): la HWLibs X4000 conosce già 6FDF (scelta del firmware SMC, PowerPlay); AMD9500Controller invece
rilegge il numero del chip dall'hardware in ASIC_INFO__BAFFIN::populateDeviceInfo e 6FDF non è nella sua lista: da
vedere sulla scheda vera se basta.
"""
import os
import plistlib
import sys


def main(cartella, modello, nuovi):
    modello = modello.lower()
    nuovi = [n.lower() for n in nuovi]
    cambiati = 0
    for d, dirs, files in os.walk(cartella):
        dirs.sort()
        if not d.endswith(".kext") or not os.path.isfile(os.path.join(d, "Contents/Info.plist")):
            continue
        p = os.path.join(d, "Contents/Info.plist")
        info = plistlib.load(open(p, "rb"))
        tocco = False
        for nome, pers in sorted(info.get("IOKitPersonalities", {}).items()):
            m = pers.get("IOPCIMatch")
            if not isinstance(m, str):
                continue
            ids = m.split()
            if modello not in (i.lower() for i in ids):
                continue
            aggiunti = [n for n in nuovi if n not in (i.lower() for i in ids)]
            if not aggiunti:
                print("%s | %s: già presenti" % (os.path.basename(d), nome))
                continue
            pers["IOPCIMatch"] = " ".join(ids + ["0x" + n[2:].upper() for n in aggiunti])
            print("%s | %s | %s: + %s" % (os.path.basename(d), nome, pers.get("IOClass"), " ".join(aggiunti)))
            tocco = True
            cambiati += 1
        if tocco:
            plistlib.dump(info, open(p, "wb"))
    print("personalità cambiate: %d" % cambiati)
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3:]))
