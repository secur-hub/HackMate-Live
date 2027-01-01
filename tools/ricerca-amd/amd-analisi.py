"""Kext grafici AMD di Tahoe contro macOS 27: elenco, famiglie, librerie, simboli e conflitti. Solo testo.

  amd-analisi.py elenco EXT_AMD KDK_TAHOE KDK_27 CARTELLA
      EXT_AMD    la cartella Extensions da cui si prendono i kext AMD (quella del KDK di Tahoe o dell'installer)
      KDK_TAHOE  KDK di Tahoe estratto (System/Library/...): serve solo a dire chi fornisce un simbolo che manca
      KDK_27     KDK di macOS 27 estratto
      CARTELLA   qui scrive elenco.json, gruppi.txt (un gruppo di prova per riga: nome e bundle id) e tahoe-def.json
  amd-analisi.py kc KCBUILD.LOG CARTELLA
      legge l'uscita di kcbuild e riporta i simboli non risolti dei kext AMD, con chi li fornisce in Tahoe.

Nei rapporti solo nomi di file, bundle id, versioni, numeri PCI e nomi di simboli: nessun contenuto dei file di Apple.
"""
import json, os, plistlib, re, struct, subprocess, sys
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ricerca-igpu"))
import kernel_simboli as ks  # noqa: E402  (macho_files, nm, defined: lettura dei simboli con llvm-nm)

# numeri PCI (vendor 1002) delle schede più comuni, per famiglia; solo per dire quali kext le prendono
FAMIGLIE = {
    "gcn-vecchie": ("HD 7000 / R9 (Tahiti, Pitcairn, Hawaii, Tonga, Fiji)", "6798 679a 6810 6818 67b0 6938 6939 7300"),
    "polaris": ("Polaris, RX 460/470/480/550/560/570/580/590", "67df 67ef 67ff 699f 6fdf 67e3 67c0"),
    "vega": ("Vega 56/64, Vega FE, Radeon VII, Pro Vega 20", "687f 6863 66af 69af"),
    "navi1x": ("Navi 1x, RX 5500/5600/5700", "731f 7340 7360"),
    "navi2x": ("Navi 2x, RX 6600/6650/6700/6800/6900 (e 6500/6400)", "73bf 73af 73a3 73df 73ff 73ef 73e3 743f"),
}
ENT = "__ZN12IOUserClient21copyClientEntitlementEP4taskPKc"


def usi(path, nomi):
    """Per ogni simbolo importato in `nomi`: quante volte il kext lo usa come puntatore (64 bit, di solito una casella di
    una vtable: si dice quale) e quante come chiamata diretta. Legge le rilocazioni esterne del Mach-O x86_64."""
    d = open(path, "rb").read()
    if d[:4] == b"\xca\xfe\xba\xbe":
        for i in range(struct.unpack(">I", d[4:8])[0]):
            ct, _, off, sz, _ = struct.unpack(">iiIII", d[8 + 20 * i:28 + 20 * i])
            if ct == 0x01000007:
                d = d[off:off + sz]
                break
    ncmds = struct.unpack_from("<I", d, 16)[0]
    off, sym, dy = 32, None, None
    for _ in range(ncmds):
        c, sz = struct.unpack_from("<II", d, off)
        if c == 2:
            sym = struct.unpack_from("<IIII", d, off + 8)
        elif c == 0xb:
            dy = struct.unpack_from("<18I", d, off + 8)
        off += sz
    if not sym or not dy:
        return {}
    so, ns, sto, _ = sym

    def voce(i):
        strx, ty, _, _, val = struct.unpack_from("<IBBHQ", d, so + 16 * i)
        return d[sto + strx:d.index(b"\0", sto + strx)].decode(errors="replace"), ty, val
    vtable = sorted((v, n) for n, t, v in map(voce, range(ns)) if (t & 0x0e) == 0x0e and n.startswith("__ZTV"))
    out = {}
    for i in range(dy[15]):
        ra, w = struct.unpack_from("<iI", d, dy[14] + 8 * i)
        n = voce(w & 0xffffff)[0]
        if n not in nomi:
            continue
        ty, pc = (w >> 28) & 0xf, (w >> 24) & 1
        u = out.setdefault(n, {"puntatori": 0, "chiamate": 0, "vtable": []})
        if ty == 2 and pc:
            u["chiamate"] += 1
        else:
            u["puntatori"] += 1
            prima = [x for x in vtable if x[0] <= ra]
            if prima:
                u["vtable"].append("%s+%#x" % (prima[-1][1], ra - prima[-1][0]))
    return out


def deboli(path):
    """simboli importati come riferimento debole (llvm-nm -m: «weak external»): se mancano valgono 0, non bloccano il collegamento."""
    r = subprocess.run(["llvm-nm", "--arch=x86_64", "-m", "-u", path], capture_output=True, text=True)
    return {l.split()[-1] for l in r.stdout.splitlines() if " weak " in l}


def leggi_plist(d):
    for p in (os.path.join(d, "Contents/Info.plist"), os.path.join(d, "Info.plist")):
        if os.path.isfile(p):
            try:
                return plistlib.load(open(p, "rb"))
            except Exception:
                return None
    return None


def eseguibile(d, info):
    exe = (info or {}).get("CFBundleExecutable")
    for c in ((os.path.join(d, "Contents/MacOS", exe), os.path.join(d, exe)) if exe else ()):
        if os.path.isfile(c):
            return c
    return None


def e_amd(nome, bid):
    return nome.startswith(("AMD", "ATI")) or ".AMD" in bid or ".ATI" in bid


def kext_amd(ext):
    out = []
    for d, dirs, _ in os.walk(ext):
        dirs.sort()
        if not d.endswith(".kext"):
            continue
        info = leggi_plist(d)
        if not info:
            continue
        nome, bid = os.path.basename(d)[:-5], info.get("CFBundleIdentifier", "")
        if e_amd(nome, bid):
            out.append((d, info))
    return out


def tutti_i_bid(root):
    """bundle id -> versione di tutti i kext di un KDK (plug-in compresi)."""
    out = {}
    for d, dirs, _ in os.walk(os.path.join(root, "System/Library/Extensions")):
        dirs.sort()
        if d.endswith(".kext"):
            info = leggi_plist(d)
            if info and info.get("CFBundleIdentifier"):
                out.setdefault(info["CFBundleIdentifier"], (info.get("CFBundleVersion", "?"), os.path.basename(d)[:-5]))
    return out


def pci_ids(pers):
    ids = set()
    for v in pers.values():
        if not isinstance(v, dict):
            continue
        for k in ("IOPCIMatch", "IOPCIPrimaryMatch", "IOPCISecondaryMatch"):
            s = v.get(k)
            if isinstance(s, str):
                ids.update(m.lower() for m in re.findall(r"0x([0-9a-fA-F]{4})1002", s))
    return ids


def versione(v):
    return tuple(int(x) if x.isdigit() else 0 for x in re.split(r"[.]", str(v))[:4])


def elenco(ext, tahoe, m27, out):
    os.makedirs(out, exist_ok=True)
    amd = kext_amd(ext)
    b27, b26 = tutti_i_bid(m27), tutti_i_bid(tahoe)
    print(f"== kext AMD in {ext}: {len(amd)}")
    kexts = {}
    for d, info in amd:
        bid = info.get("CFBundleIdentifier", "?")
        pers = info.get("IOKitPersonalities_x86_64") or info.get("IOKitPersonalities") or {}
        libs = info.get("OSBundleLibraries_x86_64") or info.get("OSBundleLibraries") or {}
        exe = eseguibile(d, info)
        ids = pci_ids(pers)
        classi = sorted({v.get("IOClass", "?") for v in pers.values() if isinstance(v, dict)})
        und = ks.nm(exe, "-u") if exe else None
        exp = ks.nm(exe, "-g", "--defined-only") if exe else None
        loc = ks.nm(exe, "--defined-only") if exe else None
        kexts[bid] = dict(nome=os.path.basename(d)[:-5], percorso=os.path.relpath(d, ext), eseguibile_percorso=exe,
                          versione=info.get("CFBundleVersion", "?"), eseguibile=bool(exe),
                          x86_64=und is not None, librerie=dict(libs), pci=sorted(ids), classi=classi,
                          importati=sorted(und or ()), esportati=sorted(exp or ()),
                          locali=sorted((loc or set()) - (exp or set())), deboli=sorted(deboli(exe)) if exe else [])
        print(f"  {kexts[bid]['nome']:42s} {bid:50s} {kexts[bid]['versione']:12s} "
              f"{'x86_64' if und is not None else ('senza codice' if not exe else 'NO x86_64')}  "
              f"PCI {len(ids)}  classi: {', '.join(classi)[:80]}")
    amd_bids = set(kexts)

    print("\n== famiglie: quali kext AMD le prendono (per numero PCI)")
    gruppi = {}
    for fam, (desc, idstr) in FAMIGLIE.items():
        fids = idstr.split()
        print(f"-- {fam}: {desc}")
        presi = set()
        for i in fids:
            chi = sorted(kexts[b]["nome"] for b in kexts if i in kexts[b]["pci"])
            presi.update(b for b in kexts if i in kexts[b]["pci"])
            print(f"   1002:{i}  {', '.join(chi) if chi else 'NESSUN kext'}")
        # radici del gruppo: i kext che prendono la famiglia e i plug-in che stanno dentro di loro
        radici = set(presi)
        for b in presi:
            p = kexts[b]["percorso"]
            radici.update(x for x in kexts if kexts[x]["percorso"].startswith(p + "/"))
        if radici:
            gruppi[fam] = sorted(radici)
    gruppi["tutti"] = sorted(b for b in kexts if kexts[b]["eseguibile"])
    with open(os.path.join(out, "gruppi.txt"), "w") as f:
        for g, r in gruppi.items():
            f.write(g + " " + " ".join(r) + "\n")
    for g, r in gruppi.items():
        print(f"   gruppo {g}: {', '.join(kexts[b]['nome'] for b in r)}")

    print("\n== librerie chieste dai kext AMD (OSBundleLibraries)")
    chi_lib = defaultdict(list)
    for b, k in kexts.items():
        for lib, v in k["librerie"].items():
            chi_lib[lib].append((k["nome"], v))
    libmancanti = []
    for lib in sorted(chi_lib):
        if lib in amd_bids:
            stato = "AMD (stesso insieme)"
        elif lib in b27:
            vmax = max(versione(v) for _, v in chi_lib[lib])
            stato = f"in macOS 27 ({b27[lib][0]})" + ("" if versione(b27[lib][0]) >= vmax else " PIÙ VECCHIA della richiesta")
        else:
            stato = "MANCA in macOS 27" + (f" (in Tahoe {b26[lib][0]})" if lib in b26 else "")
            libmancanti.append(lib)
        print(f"  {lib:55s} {stato:45s} chiesta da {', '.join(sorted({n for n, _ in chi_lib[lib]}))[:90]}")

    print("\n== simboli importati che macOS 27 non ha (kernel + kext del KDK 27 + kext AMD)")
    d27 = ks.defined(m27)
    d26 = ks.defined(tahoe)
    json.dump(d26, open(os.path.join(out, "tahoe-def.json"), "w"))
    esp_amd = {}
    for b, k in kexts.items():
        for s in k["esportati"]:
            esp_amd.setdefault(s, k["nome"])
    loc_amd = {}
    for b, k in kexts.items():
        for s in k["locali"]:
            loc_amd.setdefault(s, k["nome"] + " (non esportato)")
    rapporto = {}
    for b, k in kexts.items():
        if not k["x86_64"]:
            continue
        manc = defaultdict(list)
        for s in k["importati"]:
            if s not in d27 and s not in esp_amd:
                chi = d26.get(s) or loc_amd.get(s) or "?"
                manc[chi + (", debole" if s in k["deboli"] else "")].append(s)
        n = sum(len(v) for v in manc.values())
        rapporto[k["nome"]] = {"importati": len(k["importati"]), "mancanti": n,
                               "per_fornitore": {p: v for p, v in sorted(manc.items())},
                               "copyClientEntitlement": ENT in k["importati"]}
        print(f"  {k['nome']}: importa {len(k['importati'])}, mancano {n}"
              + ("; usa IOUserClient::copyClientEntitlement" if ENT in k["importati"] else ""))
        for p, v in sorted(manc.items(), key=lambda x: -len(x[1])):
            print(f"     {len(v):4d} da {p}: {' '.join(v[:12])}{' ...' if len(v) > 12 else ''}")
        if 0 < n <= 40:
            try:
                u = usi(k["eseguibile_percorso"], {x for v in manc.values() for x in v})
            except Exception as e:  # solo diagnosi: non deve fermare il rapporto
                u = {"errore": str(e)}
            rapporto[k["nome"]]["usi"] = u
            for x, y in sorted(u.items()):
                print(f"        uso di {x}: {y}")

    print("\n== conflitti")
    doppi = sorted(b for b in kexts if b in b27)
    print(f"  bundle id AMD già presenti in macOS 27: {', '.join(doppi) if doppi else 'nessuno'}")
    meta = defaultdict(list)
    for b, k in kexts.items():
        for s in k["esportati"]:
            if s.endswith("10gMetaClassE"):
                meta[s].append(k["nome"])
    dup_amd = {s: v for s, v in meta.items() if len(v) > 1}
    print(f"  classi (OSMetaClass) definite da più kext AMD: {len(dup_amd)}")
    for s, v in sorted(dup_amd.items())[:40]:
        print(f"     {s}  {', '.join(v)}")
    dup27 = sorted(s for s in meta if s in d27)
    print(f"  classi AMD che esistono già nel kernel o nei kext di macOS 27: {len(dup27)}")
    for s in dup27[:40]:
        print(f"     {s}  (27: {d27[s]})")
    pci_chi = defaultdict(list)
    for b, k in kexts.items():
        for i in k["pci"]:
            pci_chi[i].append(k["nome"])
    molti = {i: v for i, v in pci_chi.items() if len(v) > 2}
    print(f"  numeri PCI presi da più di due kext AMD: {len(molti)} (normale: controller + acceleratore + servizi)")
    json.dump(dict(kext={b: {x: y for x, y in k.items() if x not in ('importati', 'esportati', 'locali', 'eseguibile_percorso')} for b, k in kexts.items()},
                   simboli=rapporto, librerie_mancanti=libmancanti, gruppi=gruppi,
                   classi_doppie_amd=dup_amd, classi_gia_in_27=dup27),
              open(os.path.join(out, "elenco.json"), "w"), indent=1)


def kc(log, out):
    d26 = json.load(open(os.path.join(out, "tahoe-def.json")))
    el = json.load(open(os.path.join(out, "elenco.json")))
    amd = set(el["kext"])
    testo = open(log, errors="replace").read()
    righe = testo.splitlines()
    sel = [r for r in righe if r.startswith(("kexts selected", "block ", "no x86_64", "NO _kmod", "reserved vtable",
                                             "unhandled", "Traceback", "bundle "))]
    for r in sel:
        print("  " + r)
    manc = defaultdict(set)
    tot = 0
    if any(r.startswith("UNRESOLVED") for r in righe):
        i = next(n for n, r in enumerate(righe) if r.startswith("UNRESOLVED"))
        for r in righe[i + 1:]:
            m = re.match(r"^\s+(\S+) \[(.*)\]$", r)
            if not m:
                break
            tot += 1
            chi = set(re.findall(r"'([^']+)'", m.group(2)))
            for b in chi & amd:
                manc[b].add(m.group(1))
    print(f"  simboli non risolti in tutto: {tot}; nei kext AMD: {len(set().union(*manc.values())) if manc else 0}")
    for b in sorted(manc):
        per = defaultdict(list)
        for s in sorted(manc[b]):
            per[d26.get(s, "?")].append(s)
        print(f"  {el['kext'][b]['nome']}: {len(manc[b])}")
        for p, v in sorted(per.items(), key=lambda x: -len(x[1])):
            print(f"     {len(v):4d} da {p}: {' '.join(v)}")


if __name__ == "__main__":
    if len(sys.argv) >= 6 and sys.argv[1] == "elenco":
        elenco(*sys.argv[2:6])
    elif len(sys.argv) >= 4 and sys.argv[1] == "kc":
        kc(*sys.argv[2:4])
    else:
        sys.exit(__doc__)
