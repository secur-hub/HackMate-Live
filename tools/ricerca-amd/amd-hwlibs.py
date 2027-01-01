"""Quale HWLibs serve a quale chip AMD: personalità, nomi di simboli e di stringhe (solo nomi e conteggi).

  amd-hwlibs.py EXT_AMD CARTELLA

Per ogni kext AMD di Tahoe (plug-in compresi):
  - le personalità (IOKitPersonalities) con le chiavi di matching: IOClass, IOProviderClass, IOPCIMatch,
    IOPropertyMatch, IONameMatch, IOMatchCategory, IOProbeScore e le altre chiavi brevi (valori tagliati);
  - nelle HWLibs: quante volte compaiono i nomi in codice dei chip (navi21, sienna_cichlid, polaris10, ellesmere,
    vega10 ...) nei nomi dei simboli e nelle stringhe;
  - negli altri kext (controller, acceleratori, HWServices, framebuffer): le stringhe che nominano una HWLibs.
Scrive CARTELLA/hwlibs.json e CARTELLA/gruppi-ridotti.txt: per ogni chip delle schede degli amici un gruppo di prova con
una sola HWLibs, quella che l'HWServices sceglie per una scheda da PC (vedi SCHEDE e amd-loadplugin.py). Nessun contenuto dei file di Apple nei rapporti: solo
nomi di classi, chiavi di matching, nomi in codice e numeri.
"""
import json, os, plistlib, re, subprocess, sys
from collections import Counter

# nome in codice -> parole che lo indicano (minuscole; si contano nei nomi dei simboli e nelle stringhe)
CHIP = {
    # GCN vecchie e Polaris (X4000)
    "tahiti": ["tahiti"], "pitcairn": ["pitcairn"], "verde": ["capeverde", "cape_verde"], "oland": ["oland"],
    "bonaire": ["bonaire"], "hawaii": ["hawaii"], "tonga": ["tonga"], "iceland": ["iceland", "topaz"],
    "fiji": ["fiji"], "carrizo": ["carrizo"], "stoney": ["stoney"],
    "polaris10": ["polaris10", "ellesmere"], "polaris11": ["polaris11", "baffin"], "polaris12": ["polaris12", "lexa"],
    "vegam": ["vegam"],
    # Vega (X5000)
    "vega10": ["vega10", "greenland"], "vega12": ["vega12"], "vega20": ["vega20"], "raven": ["raven"],
    "renoir": ["renoir"], "arcturus": ["arcturus"],
    # Navi (X6000)
    "navi10": ["navi10"], "navi12": ["navi12"], "navi14": ["navi14"],
    "navi21": ["navi21", "sienna_cichlid", "siennacichlid", "sienna"], "navi22": ["navi22", "navy_flounder", "navyflounder"],
    "navi23": ["navi23", "dimgrey_cavefish", "dimgreycavefish", "dimgrey"], "navi24": ["navi24", "beige_goby", "beigegoby"],
    "vangogh": ["vangogh", "van_gogh"], "navi31": ["navi31"], "navi32": ["navi32"], "navi33": ["navi33"],
}
# i chip delle schede degli amici (e dei più comuni) -> famiglia di kext e HWLibs; il gruppo ridotto è la famiglia + una
# HWLibs. La HWLibs NON dipende dal chip: ogni HWLibs si aggancia con IOPropertyMatch {LoadPlugIn: LoadXXXX} e il valore
# lo pubblica l'HWServices (amd-loadplugin.py, run 51238225171): una tabella per le sole schede dei Mac (numero PCI con
# sottosistema Apple 106b nelle Polaris, nome del progetto nelle Vega e Navi) e altrimenti il valore predefinito della
# famiglia (getMatchProperty): Load4000, Load5000, Load6000. Per una scheda da PC quindi X4000/X5000/X6000HWLibs; le altre
# sono per le schede di Apple. I conteggi dei nomi dei chip qui sotto restano solo come informazione (non distinguono).
NAVI = ["AMDRadeonX6000", "AMDRadeonX6000Framebuffer", "AMDRadeonX6000HWServices", "AMDRadeonX6000HWLibs"]
POLARIS = ["AMD9500Controller", "AMDRadeonX4000", "AMDRadeonX4000HWServices", "AMDRadeonX4000HWLibs"]
VEGA = ["AMD10000Controller", "AMDRadeonX5000", "AMDRadeonX5000HWServices", "AMDRadeonX5000HWLibs"]
SCHEDE = {
    "navi21": ("RX 6800/6800 XT/6900 XT (73BF)", NAVI), "navi10": ("RX 5600/5700 (731F)", NAVI),
    "navi14": ("RX 5500 (7340)", NAVI), "navi23": ("RX 6600 (73FF)", NAVI),
    "polaris10": ("RX 470/480/570/580/590 (67DF)", POLARIS), "polaris11": ("RX 460/560 (67EF/67FF)", POLARIS),
    "vega10": ("Vega 56/64 (687F)", VEGA),
}
CHIAVI = ("IOClass", "IOProviderClass", "IOPCIMatch", "IOPCIPrimaryMatch", "IOPCISecondaryMatch", "IOPropertyMatch",
          "IONameMatch", "IOMatchCategory", "IOProbeScore", "IOResourceMatch", "IOParentMatch", "IOPathMatch")


def plist(d):
    for p in (os.path.join(d, "Contents/Info.plist"), os.path.join(d, "Info.plist")):
        if os.path.isfile(p):
            return plistlib.load(open(p, "rb"))
    return None


def eseguibile(d, info):
    exe = (info or {}).get("CFBundleExecutable")
    for c in ((os.path.join(d, "Contents/MacOS", exe), os.path.join(d, exe)) if exe else ()):
        if os.path.isfile(c):
            return c
    return None


def breve(v, n=140):
    if isinstance(v, (bytes, bytearray)):
        return "<%d byte>" % len(v)
    if isinstance(v, dict):
        return "{" + ", ".join("%s: %s" % (k, breve(x, 60)) for k, x in sorted(v.items())) + "}"
    if isinstance(v, list):
        return "[" + ", ".join(breve(x, 60) for x in v[:12]) + (" ..." if len(v) > 12 else "") + "]"
    s = str(v)
    return s if len(s) <= n else s[:n] + "..."


def simboli(exe):
    r = subprocess.run(["llvm-nm", "--arch=x86_64", "-j", exe], capture_output=True, text=True)
    return r.stdout.split()


def stringhe(exe, minimo=5):
    d = open(exe, "rb").read()
    return [m.group().decode() for m in re.finditer(rb"[\x20-\x7e]{%d,}" % minimo, d)]


def conta(parole_testo):
    c = Counter()
    for t in parole_testo:
        tl = t.lower()
        for chip, parole in CHIP.items():
            # «sienna» da sola è troppo generica se c'è già sienna_cichlid: si conta una volta per testo e per chip
            if any(p in tl for p in parole):
                c[chip] += 1
    return c


def main(ext, out):
    os.makedirs(out, exist_ok=True)
    kexts = []
    for d, dirs, _ in os.walk(ext):
        dirs.sort()
        if d.endswith(".kext") and os.path.basename(d).startswith(("AMD", "ATI")):
            info = plist(d)
            if info:
                kexts.append((os.path.basename(d)[:-5], d, info))
    ris = {"personalita": {}, "hwlibs": {}, "nomi_hwlibs_altrove": {}}
    print("== personalità dei kext AMD (chiavi di matching)")
    for nome, d, info in kexts:
        pers = info.get("IOKitPersonalities_x86_64") or info.get("IOKitPersonalities") or {}
        ris["personalita"][nome] = {}
        print("-- %s (%d personalità)%s" % (nome, len(pers), "" if pers else ": nessuna"))
        for pn, p in sorted(pers.items()):
            if not isinstance(p, dict):
                continue
            k = {c: breve(p[c]) for c in CHIAVI if c in p}
            altre = sorted(x for x in p if x not in CHIAVI and x not in ("CFBundleIdentifier", "CFBundleIdentifierKernel"))
            ris["personalita"][nome][pn] = dict(k, altre_chiavi=altre)
            if "HWLibs" in nome or "HWServices" in nome or len(pers) <= 6:
                print("   %s: %s" % (pn, "; ".join("%s=%s" % x for x in k.items())))
                if altre:
                    print("      altre chiavi: %s" % ", ".join(altre)[:300])
                for x in altre:   # valori brevi (numeri e nomi) delle altre chiavi delle HWLibs e degli HWServices
                    v = p[x]
                    if isinstance(v, (str, int, bool)) and len(str(v)) <= 80:
                        print("      %s = %s" % (x, v))
            else:
                print("   %s: IOClass=%s IOProviderClass=%s" % (pn, p.get("IOClass"), p.get("IOProviderClass")))
        libs = info.get("OSBundleLibraries_x86_64") or info.get("OSBundleLibraries") or {}
        hw = sorted(l for l in libs if "HWLibs" in l)
        if hw:
            print("   librerie HWLibs dichiarate: %s" % ", ".join(hw))

    print("\n== HWLibs: nomi in codice dei chip nei simboli e nelle stringhe (conteggi)")
    for nome, d, info in kexts:
        if "HWLibs" not in nome:
            continue
        exe = eseguibile(d, info)
        if not exe:
            print("-- %s: nessun eseguibile" % nome)
            continue
        cs, ct = conta(simboli(exe)), conta(stringhe(exe))
        tot = cs + ct
        ris["hwlibs"][nome] = {"simboli": dict(cs), "stringhe": dict(ct), "byte": os.path.getsize(exe),
                               "genitore": os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(d))))}
        print("-- %s (%.1f MB, dentro %s)" % (nome, os.path.getsize(exe) / 2**20, ris["hwlibs"][nome]["genitore"]))
        print("   simboli: %s" % (", ".join("%s %d" % x for x in cs.most_common(10)) or "nessun nome di chip"))
        print("   stringhe: %s" % (", ".join("%s %d" % x for x in ct.most_common(10)) or "nessun nome di chip"))
        print("   in tutto: %s" % ", ".join("%s %d" % x for x in tot.most_common(6)))

    print("\n== stringhe che nominano una HWLibs negli altri kext AMD")
    for nome, d, info in kexts:
        if "HWLibs" in nome:
            continue
        exe = eseguibile(d, info)
        if not exe:
            continue
        s = sorted({x.strip() for x in stringhe(exe, 4) if re.search(r"HWLibs|X[456][0-9]{3}HW", x)})
        s = [x[:120] for x in s][:40]
        ris["nomi_hwlibs_altrove"][nome] = s
        if s:
            print("-- %s: %d" % (nome, len(s)))
            for x in s:
                print("   " + x)

    print("\n== chip -> HWLibs per una scheda da PC (valore predefinito di LoadPlugIn) e gruppi ridotti")
    righe = []
    for chip, (desc, fam) in SCHEDE.items():
        n = ris["hwlibs"].get(fam[-1], {})
        print("   %-10s %-32s -> %s (%.1f MB; il nome del chip vi compare %d volte)" % (
            chip, desc, fam[-1], n.get("byte", 0) / 2**20, n.get("simboli", {}).get(chip, 0) + n.get("stringhe", {}).get(chip, 0)))
        righe.append("%s %s" % (chip, " ".join("com.apple.kext." + k for k in fam)))
    open(os.path.join(out, "gruppi-ridotti.txt"), "w").write("\n".join(righe) + "\n")
    json.dump(ris, open(os.path.join(out, "hwlibs.json"), "w"), indent=1)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:3])
