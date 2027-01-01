"""E6 (Latitude 5285: batteria, luminosità, tasti, sensori): analisi a tavolino per macOS 27 sotto Anathema.
Stampa solo testo: nomi, bundle id, versioni, nomi di classi e di simboli. Nessun file di Apple viene copiato.

  e6-analisi.py inventario KDK_SYSLIB
      i kext del KDK di macOS 27 che c'entrano con SMC, batteria, ACPI, luminosità, sensori, tasti (versione, se hanno
      la parte x86_64, personalità)
  e6-analisi.py librerie KDK_SYSLIB DIR_KEXT...
      per ogni kext di terze parti in DIR_KEXT: le OSBundleLibraries ci sono in macOS 27? con versione compatibile?
  e6-analisi.py gruppi ARGOMENTI.json DIR_KEXT CARTELLA
      rifà il collegamento del passo 70 (gli argomenti salvati da kcbuild-e6.py) con ogni gruppo di kext in più e
      dice: simboli non risolti nuovi per kext, kext rimasti fuori, classi C++ definite due volte nella collezione
"""
import json, os, plistlib, re, struct, subprocess, sys

QUI = os.path.dirname(os.path.abspath(__file__))

# ------------------------------------------------------------------------------------------------ Mach-O minimo

def fetta_x86_64(d):
    if d[:4] == b"\xca\xfe\xba\xbe":
        n = struct.unpack(">I", d[4:8])[0]
        for i in range(n):
            ct, cs, off, sz, al = struct.unpack(">iiIII", d[8 + 20 * i:28 + 20 * i])
            if ct == 0x01000007:
                return d[off:off + sz]
        return None
    if d[:4] == b"\xcf\xfa\xed\xfe" and struct.unpack_from("<i", d, 4)[0] == 0x01000007:
        return d
    return None


def simboli_definiti(d):
    """nomi dei simboli esterni definiti (N_SECT|N_EXT) di una fetta x86_64"""
    nc = struct.unpack_from("<I", d, 16)[0]
    off = 32
    out = set()
    for _ in range(nc):
        c, s = struct.unpack_from("<II", d, off)
        if c == 2:
            so, ns, sto, sts = struct.unpack_from("<IIII", d, off + 8)
            for i in range(ns):
                strx, ty, sect, desc, val = struct.unpack_from("<IBBHQ", d, so + 16 * i)
                if (ty & 0x0e) == 0x0e and (ty & 0x01) and not (ty & 0xe0):
                    e = d.index(b"\0", sto + strx)
                    out.add(d[sto + strx:e].decode("latin-1"))
        off += s
    return out


META = re.compile(r"^__ZN(\d+)(\w+?)10gMetaClassE$")


def classi(eseguibile):
    """le classi C++ di IOKit che il kext definisce (dai simboli <Classe>::gMetaClass)"""
    try:
        d = fetta_x86_64(open(eseguibile, "rb").read())
    except OSError:
        return set()
    if d is None:
        return set()
    out = set()
    for n in simboli_definiti(d):
        m = re.match(r"^__ZN(\d+)", n)
        if m and n.endswith("10gMetaClassE"):
            k = int(m.group(1))
            nome = n[len(m.group(0)):len(m.group(0)) + k]
            if n == "__ZN%d%s10gMetaClassE" % (k, nome):
                out.add(nome)
    return out

# ------------------------------------------------------------------------------------------------ pacchetti

def pacchetti(radici):
    """come find_bundles di kcbuild: bundle id -> (cartella, Info.plist letto)"""
    trovati = {}
    for r in radici:
        for dp, dn, fn in os.walk(r):
            dn.sort()
            if not dp.endswith(".kext"):
                continue
            for p in (os.path.join(dp, "Contents", "Info.plist"), os.path.join(dp, "Info.plist")):
                if os.path.exists(p):
                    try:
                        info = plistlib.load(open(p, "rb"))
                    except Exception:
                        break
                    b = info.get("CFBundleIdentifier")
                    if b and b not in trovati:
                        trovati[b] = (dp, info)
                    break
    return trovati


def eseguibile(cartella, info):
    exe = info.get("CFBundleExecutable")
    if not exe:
        return None
    for c in (os.path.join(cartella, "Contents", "MacOS", exe), os.path.join(cartella, exe)):
        if os.path.exists(c):
            return c
    return None


def ha_x86_64(cartella, info):
    e = eseguibile(cartella, info)
    if not e:
        return "senza eseguibile"
    try:
        return "x86_64" if fetta_x86_64(open(e, "rb").read()) is not None else "NON x86_64"
    except OSError:
        return "illeggibile"


def versione(v):
    """versione di un kext come tupla confrontabile (1.2.3d4 -> (1, 2, 3))"""
    out = []
    for p in re.split(r"[.]", str(v or "0")):
        m = re.match(r"(\d+)", p)
        out.append(int(m.group(1)) if m else 0)
    return tuple(out + [0] * (4 - len(out)))[:4]


def librerie_di(info):
    libs = info.get("OSBundleLibraries_x86_64")
    return libs if libs is not None else (info.get("OSBundleLibraries") or {})


def personalita(info):
    out = []
    for nome, p in sorted((info.get("IOKitPersonalities") or {}).items()):
        chiavi = []
        for k in ("IOClass", "IOProviderClass", "IONameMatch", "IOPCIMatch", "IOPCIPrimaryMatch", "IOPCIClassMatch",
                  "IOPropertyMatch", "IOResourceMatch", "IOProbeScore", "IOMatchCategory"):
            if k in p:
                v = p[k]
                if isinstance(v, (dict, list)):
                    v = json.dumps(v, default=str)[:80]
                chiavi.append("%s=%s" % (k, v))
        out.append("%s: %s" % (nome, ", ".join(chiavi)))
    return out

# ------------------------------------------------------------------------------------------------ comandi

INTERESSANTI = re.compile(r"SMC|Batter|SMBus|ACPI|Backlight|Brightness|LMU|ALS|Ambient|Light|Sensor|Lid|Clamshell|Thermal|"
                          r"PlatformPlugin|CPUPower|Fan|Accel|Motion|Orient|Rotation|Keyboard|HotKey|Hotkey|PowerSource|"
                          r"IOPMPower|AppleHPM|TopCase|Embedded|ISH|IntelLpss|I2C|HIDEvent|AppleHIDKeyboard|AppleEC", re.I)

ATTESI = [
    "com.apple.driver.AppleSMC", "com.apple.driver.AppleSmartBatteryManager", "com.apple.iokit.IOSMBusFamily",
    "com.apple.driver.AppleSMBusController", "com.apple.driver.AppleSMBusPCI", "com.apple.driver.AppleACPIPlatform",
    "com.apple.driver.AppleACPIEC", "com.apple.driver.AppleACPIButtons", "com.apple.driver.AppleSMCLMU",
    "com.apple.driver.AppleLMUController", "com.apple.driver.AppleBacklight", "com.apple.driver.AppleBacklightExpert",
    "com.apple.iokit.IOPlatformPluginFamily", "com.apple.driver.X86PlatformPlugin", "com.apple.driver.AppleIntelCPUPowerManagement",
    "com.apple.driver.AppleHIDKeyboard", "com.apple.iokit.IOHIDFamily", "com.apple.driver.AppleIntelLpssI2C",
    "com.apple.driver.AppleIntelLpssI2CController", "com.apple.driver.AppleHPM", "com.apple.driver.AppleSMCRTC",
    "com.apple.driver.AppleSMCPDRC", "com.apple.iokit.IOACPIFamily", "com.apple.driver.AppleHIDALSService",
    "com.apple.driver.AppleALSColorSensor", "com.apple.driver.AppleTopCaseHIDEventDriver", "com.apple.driver.AppleThunderboltNHI",
]


def inventario(kdk):
    ext = os.path.join(kdk, "Extensions")
    tutti = pacchetti([ext])
    print("== kext del KDK di macOS 27 attesi (o cercati) per batteria, SMC, luminosità, sensori, tasti")
    for b in ATTESI:
        if b in tutti:
            c, info = tutti[b]
            print("  %-52s c'è, versione %s, %s" % (b, info.get("CFBundleVersion"), ha_x86_64(c, info)))
        else:
            print("  %-52s NON c'è" % b)
    print("== altri kext del KDK con nomi che c'entrano (bundle id, versione, architettura)")
    for b in sorted(tutti):
        c, info = tutti[b]
        if b in ATTESI or not INTERESSANTI.search(b + " " + os.path.basename(c)):
            continue
        print("  %-60s %s %s" % (b, info.get("CFBundleVersion"), ha_x86_64(c, info)))
    print("== personalità (come si agganciano) dei kext trovati qui sopra, solo quelli con la parte x86_64")
    for b in sorted(tutti):
        c, info = tutti[b]
        if not (b in ATTESI or INTERESSANTI.search(b + " " + os.path.basename(c))):
            continue
        if ha_x86_64(c, info) not in ("x86_64", "senza eseguibile"):
            continue
        p = personalita(info)
        if p:
            print("  %s (librerie: %s)" % (b, ", ".join(sorted(librerie_di(info)))))
            for r in p:
                print("     " + r)
    print("== kext del KDK che definiscono classi che c'entrano (AppleSmartBattery, AppleSMC, IOSMBus, Backlight)")
    for b in sorted(tutti):
        c, info = tutti[b]
        e = eseguibile(c, info)
        if not e:
            continue
        k = sorted(x for x in classi(e) if re.search(r"SmartBattery|AppleSMC|SMBus|Backlight|LMU|PowerSource|Clamshell", x))
        if k:
            print("  %-52s %s" % (b, " ".join(k)))


def librerie(kdk, dirs):
    apple = pacchetti([os.path.join(kdk, "Extensions")])
    terzi = pacchetti(dirs)
    for b in sorted(terzi):
        c, info = terzi[b]
        print("== %s %s (%s)" % (b, info.get("CFBundleVersion"), ha_x86_64(c, info)))
        for lib, v in sorted(librerie_di(info).items()):
            if lib in terzi:
                print("   %-40s richiesta %-8s -> di terze parti (%s)" % (lib, v, terzi[lib][1].get("CFBundleVersion")))
                continue
            if lib not in apple:
                print("   %-40s richiesta %-8s -> MANCA in macOS 27" % (lib, v))
                continue
            ai = apple[lib][1]
            ver, compat = ai.get("CFBundleVersion"), ai.get("OSBundleCompatibleVersion")
            ok = versione(ver) >= versione(v) and (compat is None or versione(compat) <= versione(v))
            print("   %-40s richiesta %-8s -> 27 ha %s (compatibile da %s): %s" % (lib, v, ver, compat, "ok" if ok else "VERSIONE NON COMPATIBILE"))
        for r in personalita(info):
            print("   personalità " + r)
        e = eseguibile(c, info)
        if e:
            print("   classi: " + " ".join(sorted(classi(e))))


GRUPPI = [
    ("lilu", ["as.vit9696.Lilu"]),
    ("vsmc", ["as.vit9696.Lilu", "as.vit9696.VirtualSMC"]),
    # tutti i plug-in insieme: i simboli non risolti si dicono comunque kext per kext
    ("vsmc-tutti", ["as.vit9696.Lilu", "as.vit9696.VirtualSMC", "ru.usrsse2.SMCBatteryManager", "as.vit9696.SMCProcessor",
                    "ru.usrsse2.SMCLightSensor", "as.lvs1974.SMCDellSensors", "ru.joedm.SMCSuperIO"]),
    # la strada di Apple per la batteria: SMCBatteryManager fa da SMBus, AppleSmartBatteryManager (se c'è in 27) sopra
    ("vsmc-batteria-apple", ["as.vit9696.Lilu", "as.vit9696.VirtualSMC", "ru.usrsse2.SMCBatteryManager",
                             "com.apple.driver.AppleSmartBatteryManager"]),
    # solo il kext di Apple, accanto ad AnathemaPlatform (che ha una sua classe AppleSmartBattery)
    ("solo-batteria-apple", ["com.apple.driver.AppleSmartBatteryManager"]),
]


def non_risolti(log):
    out, dentro = {}, False
    for r in open(log, errors="replace"):
        if r.startswith("UNRESOLVED"):
            dentro = True
            continue
        if dentro:
            m = re.match(r"^\s+(\S+) \[(.*)\]\s*$", r)
            if not m:
                continue
            for b in re.findall(r"'([^']+)'", m.group(2)):
                out.setdefault(b, set()).add(m.group(1))
    return out


def gruppi(argfile, dir_terzi, cartella):
    cfg = json.load(open(argfile))
    kcb, args = cfg["kcbuild"], list(cfg["argomenti"])
    # le --ext e le --override del passo 70: servono per sapere dove sta ogni kext della collezione
    ext, over = [], {}
    for i, a in enumerate(args):
        if a == "--ext":
            ext.append(args[i + 1])
        elif a == "--override":
            b, p = args[i + 1].split("=", 1)
            over[b] = p
    j = args.index("--out")
    os.makedirs(cartella, exist_ok=True)
    tutti = pacchetti([dir_terzi] + ext)
    base_nr = None
    risultati = []
    for nome, radici in [("base", [])] + GRUPPI:
        w = os.path.join(cartella, nome)
        os.makedirs(w, exist_ok=True)
        a = list(args)
        a[j + 1] = os.path.join(w, "kc.bin")
        a = ["--ext", dir_terzi] + a + radici
        log = os.path.join(w, "kcbuild.log")
        mancanti = [r for r in radici if r not in tutti]
        with open(log, "w") as f:
            rc = subprocess.call([sys.executable, "-I", os.path.join(QUI, "kcbuild-e6.py"), kcb] + a, stdout=f, stderr=subprocess.STDOUT)
        mappa = os.path.join(w, "kc.bin.map")
        dentro = [r.split()[0] for r in open(mappa)] if os.path.exists(mappa) else []
        try:
            os.remove(os.path.join(w, "kc.bin"))
        except OSError:
            pass
        nr = non_risolti(log)
        if nome == "base":
            base_nr = nr
        print("=================== gruppo %s: %s" % (nome, " ".join(radici) or "(la collezione del passo 70, laptop compreso)"))
        print("kcbuild: uscita %d, kext nella mappa %d" % (rc, len(dentro)))
        if rc != 0:
            print("".join(open(log, errors="replace").readlines()[-12:]))
        for r in mancanti:
            print("NON TROVATO (né in macOS 27 né tra i kext di terze parti): %s" % r)
        for r in radici:
            if r in tutti and r not in dentro and rc == 0:
                print("NON nella mappa: %s" % r)
        nuovi = 0
        for b in sorted(nr):
            extra = sorted(nr[b] - (base_nr or {}).get(b, set())) if nome != "base" else sorted(nr[b])
            if extra:
                nuovi += len(extra)
                print("  simboli non risolti di %s (%d): %s" % (b, len(extra), " ".join(extra[:30]) + (" ..." if len(extra) > 30 else "")))
        if nome != "base" and not nuovi:
            print("  nessun simbolo non risolto in più rispetto alla base")
        # classi definite due volte tra i kext della collezione
        chi = {}
        for b in dentro:
            p = over.get(b)
            if p:
                info = plistlib.load(open(os.path.join(p, "Contents", "Info.plist"), "rb"))
                c = p
            elif b in tutti:
                c, info = tutti[b]
            else:
                continue
            e = eseguibile(c, info)
            if e:
                for k in classi(e):
                    chi.setdefault(k, []).append(b)
        doppie = {k: v for k, v in chi.items() if len(v) > 1}
        for k in sorted(doppie):
            print("  CLASSE DOPPIA %s: %s" % (k, " ".join(doppie[k])))
        if not doppie:
            print("  nessuna classe C++ definita due volte")
        risultati.append((nome, rc, nuovi, len(doppie)))
    print("=================== riepilogo")
    for nome, rc, nuovi, doppie in risultati:
        print("  %-22s kcbuild %s, simboli non risolti in più %d, classi doppie %d" % (nome, "ok" if rc == 0 else "FERMO", nuovi, doppie))


if __name__ == "__main__":
    c = sys.argv[1] if len(sys.argv) > 1 else ""
    if c == "inventario":
        inventario(sys.argv[2])
    elif c == "librerie":
        librerie(sys.argv[2], sys.argv[3:])
    elif c == "gruppi":
        gruppi(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        sys.exit(__doc__)
