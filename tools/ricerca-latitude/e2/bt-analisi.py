"""Bluetooth Intel (8265, USB 8087:0a2b) su macOS 27 con Anathema: analisi solo testo (nomi, versioni, conteggi).
Nessun file di Apple viene copiato o stampato: solo bundle id, versioni, nomi di simboli, conteggi di sequenze di byte.

  bt-analisi.py inventario EXT ETICHETTA
      kext e plug-in legati al Bluetooth (nome o bundle id con Bluetooth, BT, Brcm, CSR, Transport) in una cartella
      Extensions: bundle id, versione, architetture dell'eseguibile, personalità (IOClass, IOProviderClass, chiavi di
      matching), librerie.
  bt-analisi.py terzi TERZI EXT27
      kext di terze parti: per ogni libreria in OSBundleLibraries dice se macOS 27 (o un altro kext di TERZI) la
      offre e con quale versione (CFBundleVersion e OSBundleCompatibleVersion).
  bt-analisi.py simboli KERNEL EXT27
      simboli che Lilu, BlueToolFixup e IntelBTPatcher cercano mentre girano (non al collegamento): ci sono nel kernel
      di 27 (tabella dei simboli completa) e in IOUSBHostFamily?
  bt-analisi.py programmi KCBUILD_DIR BLUETOOLFIXUP_CPP FILE...
      programmi di 27 (bluetoothd, BlueTool...): architetture, quante volte compare ogni sequenza che BlueToolFixup
      cerca, e alcune stringhe. KCBUILD_DIR serve solo per macho_slice di kcbuild.
  bt-analisi.py kc LOG MAPPA
      dopo kcbuild: quali kext Bluetooth e di terze parti sono nella mappa, e i loro simboli non risolti.
"""
import os, plistlib, re, struct, sys

PAROLE = re.compile(r"bluetooth|brcm|csr|transport|\bbt|intelbt|lilu|bluetool", re.I)


def plist_di(k):
    for p in (k + "/Contents/Info.plist", k + "/Info.plist"):
        if os.path.isfile(p):
            return plistlib.load(open(p, "rb"))
    return None


def eseguibile(k, info):
    exe = info.get("CFBundleExecutable")
    for c in ((k + "/Contents/MacOS/" + exe, k + "/" + exe) if exe else ()):
        if os.path.isfile(c):
            return c
    return None


CPU = {0x01000007: "x86_64", 0x0100000c: "arm64", 7: "i386"}


def archi(path):
    d = open(path, "rb").read(4096)
    if d[:4] == b"\xca\xfe\xba\xbe":
        n = struct.unpack(">I", d[4:8])[0]
        out = []
        for i in range(n):
            ct, cs = struct.unpack(">ii", d[8 + 20 * i:16 + 20 * i])
            nome = CPU.get(ct & 0xffffffff, hex(ct))
            if nome == "arm64" and (cs & 0xff) == 2:
                nome = "arm64e"
            out.append(nome)
        return out
    if d[:4] == b"\xcf\xfa\xed\xfe":
        ct, cs = struct.unpack("<ii", d[4:12])
        nome = CPU.get(ct & 0xffffffff, hex(ct))
        return ["arm64e" if nome == "arm64" and (cs & 0xff) == 2 else nome]
    return ["non Mach-O"]


def tutti_i_kext(ext):
    for radice, dirs, _ in os.walk(ext):
        dirs.sort()
        for d in list(dirs):
            if d.endswith(".kext"):
                yield os.path.join(radice, d)


def inventario(ext, etichetta):
    print("== kext legati al Bluetooth in %s" % etichetta)
    n = 0
    for k in tutti_i_kext(ext):
        info = plist_di(k)
        if not info:
            continue
        bid = info.get("CFBundleIdentifier", "?")
        if not (PAROLE.search(os.path.basename(k)) or PAROLE.search(bid)):
            continue
        n += 1
        e = eseguibile(k, info)
        print("  %s %s  [%s]  %s" % (bid, info.get("CFBundleVersion"), ",".join(archi(e)) if e else "senza eseguibile",
                                      os.path.relpath(k, ext)))
        libs = info.get("OSBundleLibraries_x86_64") or info.get("OSBundleLibraries") or {}
        if libs:
            print("     librerie: " + ", ".join("%s %s" % (a, b) for a, b in sorted(libs.items())))
        for nome, p in sorted((info.get("IOKitPersonalities") or {}).items()):
            chiavi = {x: p[x] for x in p if x not in ("CFBundleIdentifier", "IOProviderMergeProperties", "IOClass",
                                                      "IOProviderClass") and not isinstance(p[x], (dict, list))}
            print("     personalità %s: %s su %s %s" % (nome, p.get("IOClass"), p.get("IOProviderClass"), chiavi))
    print("  (%d kext)" % n)


def versione(v):
    out = []
    for x in re.split(r"[.]", str(v or "0")):
        m = re.match(r"\d+", x)
        out.append(int(m.group()) if m else 0)
    return tuple(out + [0] * (4 - len(out)))


def offerti(*cartelle):
    out = {}
    for c in cartelle:
        for k in tutti_i_kext(c):
            info = plist_di(k)
            if info and info.get("CFBundleIdentifier"):
                out.setdefault(info["CFBundleIdentifier"], (info.get("CFBundleVersion"), info.get("OSBundleCompatibleVersion"), c))
    return out


def terzi(cartella, ext27):
    off = offerti(cartella, ext27)
    print("== kext di terze parti: librerie chieste e cosa offre macOS 27")
    for k in tutti_i_kext(cartella):
        info = plist_di(k)
        if not info:
            continue
        e = eseguibile(k, info)
        print("  %s %s [%s] OSBundleRequired=%s" % (info.get("CFBundleIdentifier"), info.get("CFBundleVersion"),
                                                    ",".join(archi(e)) if e else "senza eseguibile", info.get("OSBundleRequired")))
        libs = info.get("OSBundleLibraries_x86_64") or info.get("OSBundleLibraries") or {}
        for lib, chiesta in sorted(libs.items()):
            if lib not in off:
                print("     %-40s chiede %-8s -> MANCA" % (lib, chiesta))
                continue
            v, comp, dove = off[lib]
            ok = versione(comp or v) <= versione(chiesta) <= versione(v)
            print("     %-40s chiede %-8s -> c'è %s (compatibile da %s) %s%s" % (
                lib, chiesta, v, comp, "OK" if ok else "VERSIONE FUORI INTERVALLO",
                "" if dove == ext27 else " [da terze parti]"))


def kcbuild_mod(kcdir):
    src = open(os.path.join(kcdir, "kcbuild.py")).read()
    src = src.replace("\nmain()\n", "\n")
    g = {"__name__": "kcbuild_mod"}
    exec(compile(src, "kcbuild.py", "exec"), g)
    return g


def tutti_simboli(g, path):
    m = g["Macho"](g["macho_slice"](open(path, "rb").read()))
    so, ns, sto, sts = m.sym
    out = {}
    for i in range(ns):
        nm, t, de, v = m.sym_at(i)
        if t & 0x0e == 0x0e:
            out[nm] = "esportato" if t & 1 else "locale"
    return out


CERCATI_KERNEL = ["_cs_validate_page", "_cs_validate_range", "_PE_initialize_console", "_vn_getpath",
                  "_mac_policy_register", "__ZN6OSKext23saveLoadedKextPanicListEv", "__ZN6OSKext6unloadEv",
                  "_vm_shared_region_map_file", "_vm_shared_region_slide", "_vm_map_check_protection",
                  "_vm_map_read_user", "_vm_map_write_user", "_vm_map_switch_protect", "_current_map", "_get_map_min",
                  "_get_task_map", "_kmod_create_internal", "_task_set_main_thread_qos",
                  "__ZN12IOUserClient21copyClientEntitlementEP4taskPKc", "_gPEEFIRuntimeServices", "_gPEEFISystemTable"]
CERCATI_USB = ["__ZN15IOUSBHostDevice13deviceRequestEP9IOServiceRN11StandardUSB13DeviceRequestEPvP18IOMemoryDescriptorRjP19IOUSBHostCompletionj",
               "__ZN15IOUSBHostDevice9metaClassE", "__ZN18IOUSBHostInterface9metaClassE"]


def simboli(kernel, ext27):
    kcdir = os.environ.get("KCBUILD_DIR", "")
    g = kcbuild_mod(kcdir)
    k = tutti_simboli(g, kernel)
    print("== kernel di macOS 27: simboli che Lilu e i suoi plug-in cercano mentre girano (%d simboli definiti)" % len(k))
    for s in CERCATI_KERNEL:
        print("  %-60s %s" % (s, k.get(s, "ASSENTE")))
    usb = None
    for kx in tutti_i_kext(ext27):
        info = plist_di(kx)
        if info and info.get("CFBundleIdentifier") == "com.apple.iokit.IOUSBHostFamily":
            usb = eseguibile(kx, info)
            print("== IOUSBHostFamily %s [%s]" % (info.get("CFBundleVersion"), ",".join(archi(usb)) if usb else "senza eseguibile"))
            break
    if usb:
        u = tutti_simboli(g, usb)
        for s in CERCATI_USB:
            print("  %-60s %s" % (s[:60], u.get(s, "ASSENTE")))
        alt = sorted(n for n in u if "IOUSBHostDevice13deviceRequest" in n)
        print("  varianti di IOUSBHostDevice::deviceRequest: %d" % len(alt))
        for n in alt:
            print("     " + n)


def sequenze(cpp):
    """Le sequenze di BlueToolFixup (sorgente della versione scaricata): nome -> (byte, maschera o None)."""
    t = open(cpp).read()
    arr = {}
    for m in re.finditer(r"static const uint8_t (\w+)\[\]\s*=\s*\{(.*?)\};", t, re.S):
        corpo = re.sub(r"//[^\n]*", "", m.group(2))
        arr[m.group(1)] = bytes(int(x, 16) for x in re.findall(r"0x[0-9A-Fa-f]+", corpo))
    for m in re.finditer(r'static const uint8_t (\w+)\[\]\s*=\s*"([^"]*)";', t):
        arr[m.group(1)] = m.group(2).encode() + b"\0"
    out = {}
    for n, b in arr.items():
        if "Patched" in n or "Mask" in n:
            continue
        maschera = arr.get(n.replace("Original", "Mask")) if "Original" in n else arr.get(n.replace("NVRAMCheck", "NVRAMCheckMask"))
        out[n] = (b, maschera)
    return out


def conta(dati, seq, maschera):
    if not maschera:
        return dati.count(seq)
    fissi = [i for i, x in enumerate(maschera) if x == 0xff]
    primo = fissi[0]
    n, i = 0, dati.find(seq[primo:primo + 1])
    while i >= 0:
        s = i - primo
        if s >= 0 and s + len(seq) <= len(dati) and all(dati[s + j] & maschera[j] == seq[j] & maschera[j] for j in range(len(seq))):
            n += 1
        i = dati.find(seq[primo:primo + 1], i + 1)
    return n


STRINGHE = [b"bluetoothExternalDongleFailed", b"bluetoothInternalControllerInfo", b"SkipBluetoothAutomaticFirmwareUpdate",
            b"USB Transport", b"PCIe Transport", b"UART Transport", b"THIRD_PARTY_DONGLE", b"IOUSBHostDevice",
            b"IOUSBHostInterface", b"IOBluetoothHCIController", b"IOBluetoothHCIUserClient", b"board-id", b"Intel",
            b"Broadcom", b"0x8087", b"InternalBluetoothController"]


def programmi(kcdir, cpp, files):
    g = kcbuild_mod(kcdir)
    seq = sequenze(cpp)
    print("== programmi di macOS 27 e sequenze di BlueToolFixup (%d sequenze dal sorgente)" % len(seq))
    for f in files:
        if not os.path.isfile(f):
            print("  %s: ASSENTE" % f)
            continue
        print("  %s: %d byte, architetture %s" % (os.path.basename(f), os.path.getsize(f), ",".join(archi(f))))
        s = g["macho_slice"](open(f, "rb").read())
        if s is None:
            print("     nessuna parte x86_64: BlueToolFixup non ha niente da correggere qui")
            continue
        s = bytes(s)
        for n, (b, m) in sorted(seq.items()):
            print("     %-45s %d %s" % (n, conta(s, b, m), "(con maschera)" if m else ""))
        print("     stringhe: " + ", ".join("%s=%d" % (x.decode(), s.count(x)) for x in STRINGHE))


def kc(log, mappa):
    righe = open(log, errors="replace").read().splitlines()
    mp = {}
    if os.path.isfile(mappa):
        for r in open(mappa):
            f = r.split()
            if len(f) >= 3:
                mp[f[0]] = (f[1], int(f[2], 16))
    interessanti = [b for b in mp if PAROLE.search(b) or b.startswith(("as.", "com.zxystd")) or "USBHost" in b]
    print("== kext Bluetooth, USB e di terze parti nella collezione")
    for b in sorted(interessanti):
        print("  %-55s %s %7.1f KB" % (b, mp[b][0], mp[b][1] / 1024))
    print("  grandezza totale dei kext: %.1f MB" % (sum(x[1] for x in mp.values()) / 2**20))
    aperti, dentro = {}, False
    for r in righe:
        if r.startswith("UNRESOLVED"):
            dentro = True
            continue
        if dentro:
            m = re.match(r"\s+(\S+) \[(.*)\]", r)
            if m:
                for b in re.findall(r"'([^']+)'", m.group(2)):
                    aperti.setdefault(b, []).append(m.group(1))
    print("== simboli non risolti per kext (kcbuild li manda alla sua funzione che restituisce 0)")
    for b, s in sorted(aperti.items()):
        print("  %s: %d" % (b, len(s)))
        for x in s[:30]:
            print("     " + x)
    if not aperti:
        print("  nessuno")


if __name__ == "__main__":
    c = sys.argv[1]
    if c == "inventario":
        inventario(sys.argv[2], sys.argv[3])
    elif c == "terzi":
        terzi(sys.argv[2], sys.argv[3])
    elif c == "simboli":
        simboli(sys.argv[2], sys.argv[3])
    elif c == "programmi":
        programmi(sys.argv[2], sys.argv[3], sys.argv[4:])
    elif c == "kc":
        kc(sys.argv[2], sys.argv[3])
    else:
        sys.exit(__doc__)
