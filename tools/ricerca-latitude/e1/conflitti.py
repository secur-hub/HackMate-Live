#!/usr/bin/env python3
"""Conflitti di un kext di terze parti con macOS 27 e con Anathema: bundle id già usati, classi IOKit (OSMetaClass)
definite due volte, e chi altro si aggancia allo stesso dispositivo PCI. Solo nomi e numeri.
   conflitti.py KCBUILD_PY KEXT_TERZI KERNEL EXT_27 SORGENTI_ANATHEMA ID_PCI...
     KEXT_TERZI  la cartella del kext (per esempio itlwm.kext)
     ID_PCI      dispositivi da controllare, come 0x24fd8086 (device, vendor)"""
import glob, os, plistlib, re, sys

_src = open(sys.argv[1]).read()
if not _src.rstrip().endswith("\nmain()"):
    sys.exit("kcbuild.py diverso dal previsto")
kc = type(sys)("kcbuild")
exec(compile(_src.rstrip()[:-len("main()")], sys.argv[1], "exec"), kc.__dict__)
kext, kernel, ext27, ana = sys.argv[2:6]
ids = [int(x, 16) for x in sys.argv[6:]]


def info(path):
    for p in (os.path.join(path, "Contents", "Info.plist"), os.path.join(path, "Info.plist")):
        if os.path.isfile(p):
            return plistlib.load(open(p, "rb"))
    return {}


def eseguibile(path, inf):
    e = inf.get("CFBundleExecutable")
    for c in ((os.path.join(path, "Contents", "MacOS", e), os.path.join(path, e)) if e else ()):
        if os.path.isfile(c):
            return c
    return None


def classi(exe):
    try:
        m = kc.Macho(kc.macho_slice(open(exe, "rb").read()))
    except Exception:
        return set()
    out = set()
    so, ns, sto, sts = m.sym
    for i in range(ns):
        nm, t, de, v = m.sym_at(i)
        if (t & 0x0e) == 0x0e and nm.endswith("10gMetaClassE"):
            mm = re.match(r"__ZN(\d+)", nm)
            if mm:
                out.add(nm[mm.end():mm.end() + int(mm.group(1))])
    return out


mio = info(kext)
mio_id = mio.get("CFBundleIdentifier")
mie = classi(eseguibile(kext, mio))
print("kext %s %s: %d classi IOKit" % (mio_id, mio.get("CFBundleVersion"), len(mie)))
altri = {}   # bundle id -> (percorso, info)
for d, dirs, _ in os.walk(ext27):
    dirs.sort()
    if d.endswith(".kext"):
        i = info(d)
        if i.get("CFBundleIdentifier"):
            altri.setdefault(i["CFBundleIdentifier"], (d, i, "macOS 27"))
for p in sorted(glob.glob(os.path.join(ana, "tools/m27/kext/*/Info.plist"))):
    i = plistlib.load(open(p, "rb"))
    altri.setdefault(i.get("CFBundleIdentifier", p), (os.path.dirname(p), i, "Anathema (sorgente)"))
print("bundle id già usato: %s" % ("SÌ, da " + altri[mio_id][2] if mio_id in altri else "no"))
# classi: kernel e kext di macOS 27 (le classi dei kext di Anathema si vedono solo compilati: si cercano per nome nei
# sorgenti, OSDefineMetaClassAndStructors)
doppie = {}
for c in sorted(classi(kernel) & mie):
    doppie.setdefault(c, []).append("kernel")
for bid, (d, i, chi) in altri.items():
    if chi != "macOS 27":
        continue
    e = eseguibile(d, i)
    if e:
        for c in classi(e) & mie:
            doppie.setdefault(c, []).append(bid)
for p in glob.glob(os.path.join(ana, "tools/m27/kext/**/*.cpp"), recursive=True):
    t = open(p, errors="replace").read()
    for c in re.findall(r"OSDefine(?:Abstract)?MetaClassAndStructors\(\s*(\w+)", t):
        if c in mie:
            doppie.setdefault(c, []).append("Anathema " + os.path.relpath(p, ana))
print("classi definite due volte: %s" % (", ".join("%s (%s)" % (c, ", ".join(w)) for c, w in sorted(doppie.items())) or "nessuna"))


def prende(pers, dev):
    """vero se la personalità (IOPCIMatch / IOPCIPrimaryMatch, con le maschere) prende il numero dev (device<<16|vendor)"""
    for k in ("IOPCIMatch", "IOPCIPrimaryMatch"):
        v = pers.get(k)
        if not isinstance(v, str):
            continue
        for tok in v.split():
            val, _, mask = tok.partition("&")
            try:
                val = int(val, 16); mask = int(mask, 16) if mask else 0xffffffff
            except ValueError:
                continue
            if (dev & mask) == (val & mask):
                return True
    return False


tutti = dict(altri); tutti[mio_id] = (kext, mio, "questo kext")
for dev in ids:
    print("chi si aggancia a %04x:%04x (vendor:device):" % (dev & 0xffff, dev >> 16))
    for bid, (d, i, chi) in sorted(tutti.items()):
        for n, p in (i.get("IOKitPersonalities") or {}).items():
            if isinstance(p, dict) and p.get("IOProviderClass") in ("IOPCIDevice", "IOPCIEDeviceWrapper") and prende(p, dev):
                print("   %-40s %-28s %-20s punteggio %s" % (bid, n, chi, p.get("IOProbeScore", 0)))
