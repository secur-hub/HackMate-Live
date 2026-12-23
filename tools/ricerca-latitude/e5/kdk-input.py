"""E5: cosa c'è nel KDK di macOS 27 per l'input del Latitude 5285, solo nomi (nessun file di Apple viene copiato).
  kdk-input.py EXTENSIONS_27 [CARTELLA_KEXT_EXTRA...]
1. i kext di 27 con nomi che riguardano l'input (HID, multitouch, I2C, GPIO, PS/2, ACPI, pulsanti);
2. le personalità di 27 che prenderebbero i dispositivi del Latitude (controller I2C 8086:9d60-9d65 in PCI o in ACPI,
   GPIO INT344B, I2C-HID PNP0C50, intel-hid INT33D5, intel-vbtn INT33D6, PS/2 PNP0303/PNP0F13, pulsanti ACPI) e tutte
   quelle con IOProviderClass IOACPIPlatformDevice;
3. dove stanno le classi che VoodooI2C e VoodooInput nominano (AppleMultitouchTrackpadHIDEventDriver, MultitouchHID);
4. per ogni kext delle cartelle extra (plug-in compresi): ogni libreria di OSBundleLibraries, se c'è in 27 (o tra gli
   extra) e se la versione va bene (CFBundleVersion >= richiesta >= OSBundleCompatibleVersion). kcbuild salta in
   silenzio le librerie che non trova: qui si vede.
"""
import os
import plistlib
import re
import sys

NOMI = re.compile(r"HID|Multitouch|TopCase|Lpss|GPIO|I2C|ACPI|PS2|Keyboard|Trackpad|Button|Digitizer|Wacom|Sensor|"
                  r"Platform|SMC|Input|Pointing|Mouse|Lid|Clamshell", re.I)
ID_LATITUDE = re.compile(r"9d6[0-5]|INT344[2-7B]|INT33D[0356]|PNP0C50|ACPI0C50|PNP0303|PNP030B|PNP0F13|PNP0C0[CDE]|"
                         r"ACPI0007|INT33C[23]|INT343[23]", re.I)


def kexts(root):
    out = {}
    for dp, dn, fn in os.walk(root):
        dn.sort()
        if not dp.endswith(".kext"):
            continue
        for p in (os.path.join(dp, "Contents", "Info.plist"), os.path.join(dp, "Info.plist")):
            if os.path.exists(p):
                try:
                    info = plistlib.load(open(p, "rb"))
                except Exception:
                    break
                bid = info.get("CFBundleIdentifier")
                if bid and bid not in out:
                    out[bid] = (os.path.relpath(dp, root), info)
                break
    return out


def versione(v):
    """'1.0.0d1' -> (1, 0, 0, -1): una lettera dopo i numeri vale meno della versione finita"""
    m = re.match(r"^(\d+)(?:\.(\d+))?(?:\.(\d+))?([a-z]+\d*)?", str(v or "0").strip())
    if not m:
        return (0, 0, 0, 0)
    return (int(m.group(1)), int(m.group(2) or 0), int(m.group(3) or 0), -1 if m.group(4) else 0)


def matching(pers):
    pezzi = []
    for k in ("IOPCIMatch", "IOPCIPrimaryMatch", "IONameMatch", "IOPropertyMatch", "IOResourceMatch"):
        if k in pers:
            pezzi.append("%s=%s" % (k, pers[k]))
    return " ".join(pezzi)


def main():
    ext = sys.argv[1]
    extra = sys.argv[2:]
    k27 = kexts(ext)
    print("== 1. kext di macOS 27 (KDK) con nomi che riguardano l'input: %d su %d" % (
        sum(1 for b, (p, i) in k27.items() if NOMI.search(b) or NOMI.search(p)), len(k27)))
    for b, (p, info) in sorted(k27.items()):
        if NOMI.search(b) or NOMI.search(p):
            print("   %-60s %-10s %s" % (b, info.get("CFBundleVersion", "?"), p))

    print("== 2. personalità di 27 che riguardano i dispositivi del Latitude")
    acpi = []
    for b, (p, info) in sorted(k27.items()):
        for nome, pers in sorted((info.get("IOKitPersonalities") or {}).items()):
            if not isinstance(pers, dict):
                continue
            m = matching(pers)
            if ID_LATITUDE.search(m):
                print("   %s / %s: classe %s su %s, %s" % (b, nome, pers.get("IOClass"), pers.get("IOProviderClass"), m[:300]))
            if pers.get("IOProviderClass") == "IOACPIPlatformDevice":
                acpi.append("   %s / %s: %s %s" % (b, nome, pers.get("IOClass"), m[:200]))
    print("== 2b. tutte le personalità di 27 su IOACPIPlatformDevice: %d" % len(acpi))
    print("\n".join(acpi))

    print("== 3. classi nominate da VoodooI2C/VoodooInput (multitouch Apple)")
    for classe in ("AppleMultitouchTrackpadHIDEventDriver", "AppleMultitouchDriver", "AppleTopCaseHIDEventDriver",
                   "AppleHSSPIHIDDriver", "AppleIntelLpssI2C", "AppleIntelLpssI2CController", "AppleIntelLpssGspi",
                   "AppleACPIButton", "AppleACPIEC", "IOHIDEventDriver", "IOHIDSystem"):
        dove = [b for b, (p, info) in k27.items()
                if any(isinstance(v, dict) and v.get("IOClass") == classe for v in (info.get("IOKitPersonalities") or {}).values())]
        print("   %-40s %s" % (classe, ", ".join(sorted(dove)) or "nessuna personalità in 27"))
    for d in ("AppleMultitouchDriver.kext", "AppleTopCaseDriverV2.kext", "AppleTopCase.kext"):
        print("   cartella %s in 27: %s" % (d, "sì" if os.path.isdir(os.path.join(ext, d)) else "no"))

    if not extra:
        return 0
    ke = {}
    for r in extra:
        for b, v in kexts(r).items():
            ke.setdefault(b, v)
    print("== 4. librerie dei kext extra (OSBundleLibraries) in 27")
    for b, (p, info) in sorted(ke.items()):
        libs = info.get("OSBundleLibraries_x86_64") or info.get("OSBundleLibraries") or {}
        print("   %s %s (%s)" % (b, info.get("CFBundleVersion"), p))
        for lib, req in sorted(libs.items()):
            src = "27" if lib in k27 else ("extra" if lib in ke else None)
            if src is None:
                print("      %-45s chiede %-8s MANCA" % (lib, req))
                continue
            li = (k27.get(lib) or ke.get(lib))[1]
            ver, compat = li.get("CFBundleVersion", "?"), li.get("OSBundleCompatibleVersion")
            ok = versione(ver) >= versione(req) and (compat is None or versione(compat) <= versione(req))
            print("      %-45s chiede %-8s c'è %-10s (compatibile da %s, %s) %s" % (
                lib, req, ver, compat, src, "ok" if ok else "VERSIONE NON ADATTA"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
