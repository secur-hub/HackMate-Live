"""E7 (sessione E, Latitude 5285): sospensione e gestione dell'energia sotto macOS 27 / Anathema.

Solo nomi e numeri nei rapporti: nessun file di Apple, nessun pezzo di codice.

  energia.py kdk EXTENSIONS KERNEL KC-ROOTS.TXT
      kext del KDK che riguardano energia, sospensione, processore, RTC, SMC, ACPI: id, versione, eseguibile x86_64 sì/no,
      personalità (IOClass / IOProviderClass / chiavi di match), librerie; se sono radici della collezione di Anathema.
      Poi i simboli del kernel che riguardano XCPM, la gestione del processore, la sospensione e l'ibernazione
      (con llvm-nm, solo i nomi).
  energia.py collezione XKC.BIN
      i bundle id che stanno davvero nella collezione della chiavetta (dal __PRELINK_INFO, testo).
  energia.py radice CARTELLA
      lo script di prova per macOS e il suo servizio di launchd (Library/LaunchDaemons): scrive sulla console sysctl,
      pmset, root domain, poi due sospensioni (pmset sleepnow; la seconda con sveglia RTC a 60 s).
  energia.py rapporto SERIAL.LOG STATI.TXT
      riassunto di una fase: caricatore (processore, correzioni xcpm, sleep/s3), righe HMLE7, kernel (sospensione,
      risveglio, motivi, panic), stati di QEMU.
"""
import os
import plistlib
import re
import struct
import subprocess
import sys

NOMI = re.compile(r"Platform|Power|CPU|PM|RTC|SMC|ACPI|Hibernat|Thermal|Sleep|Energy|LPC|HPET|Clamshell|Battery|"
                  r"Intel(?!.*Graphics)|X86|EFI|NVRAM|Watchdog", re.I)


def arch(path):
    try:
        d = open(path, "rb").read(4096)
    except OSError:
        return "nessun eseguibile"
    if len(d) < 8:
        return "vuoto"
    m = struct.unpack_from("<I", d, 0)[0]
    if m == 0xFEEDFACF:
        t = struct.unpack_from("<I", d, 4)[0]
        return {0x01000007: "x86_64", 0x0100000C: "arm64"}.get(t, "cputype %#x" % t)
    if struct.unpack_from(">I", d, 0)[0] in (0xCAFEBABE, 0xCAFEBABF):
        n = struct.unpack_from(">I", d, 4)[0]
        out = []
        for i in range(min(n, 8)):
            t = struct.unpack_from(">I", d, 8 + 20 * i)[0]
            out.append({0x01000007: "x86_64", 0x0100000C: "arm64"}.get(t, "%#x" % t))
        return "fat: " + "+".join(out)
    return "formato %#x" % m


def kext_info(k):
    ip = os.path.join(k, "Contents", "Info.plist")
    if not os.path.exists(ip):
        ip = os.path.join(k, "Info.plist")
    try:
        p = plistlib.load(open(ip, "rb"))
    except Exception as e:  # noqa: BLE001
        return None, "Info.plist illeggibile (%s)" % e
    exe = p.get("CFBundleExecutable")
    a = arch(os.path.join(k, "Contents", "MacOS", exe)) if exe else "senza codice"
    pers = []
    for nome, v in sorted((p.get("IOKitPersonalities") or {}).items()):
        if not isinstance(v, dict):
            continue
        chiavi = [x for x in ("IONameMatch", "IOPropertyMatch", "IOResourceMatch", "IOPCIMatch", "IOPCIClassMatch",
                              "board-id", "IOPlatformPluginMatch") if x in v]
        extra = ""
        if "IONameMatch" in v:
            extra += " IONameMatch=%s" % (v["IONameMatch"] if isinstance(v["IONameMatch"], str) else ",".join(map(str, v["IONameMatch"]))[:120])
        if "IOPropertyMatch" in v:
            extra += " IOPropertyMatch=%s" % str(v["IOPropertyMatch"])[:120]
        if "IOResourceMatch" in v:
            extra += " IOResourceMatch=%s" % v["IOResourceMatch"]
        pers.append("%s: %s su %s%s%s" % (nome, v.get("IOClass", "?"), v.get("IOProviderClass", "?"), extra,
                                           "" if chiavi else ""))
    libs = sorted((p.get("OSBundleLibraries") or {}).keys())
    return p, (a, pers, libs)


def kdk(argv):
    ext, kernel, roots_f = argv
    roots = set(x.strip() for x in open(roots_f) if x.strip() and not x.startswith("#"))
    trovati = []
    for d, sub, _ in os.walk(ext):
        for s in list(sub):
            if s.endswith(".kext"):
                k = os.path.join(d, s)
                rel = os.path.relpath(k, ext)
                if NOMI.search(s):
                    trovati.append((rel, k))
    print("== kext del KDK su energia, processore, sospensione, RTC, SMC, ACPI, EFI: %d" % len(trovati))
    for rel, k in sorted(trovati):
        p, info = kext_info(k)
        if p is None:
            print("   %s: %s" % (rel, info))
            continue
        a, pers, libs = info
        bid = p.get("CFBundleIdentifier", "?")
        print("   %s  [%s %s]  %s%s" % (rel, bid, p.get("CFBundleVersion", "?"), a,
                                      "  RADICE di kc-roots.txt" if bid in roots else ""))
        for x in pers[:12]:
            print("      personalità %s" % x[:260])
        if len(pers) > 12:
            print("      ... altre %d personalità" % (len(pers) - 12))
        if libs:
            print("      librerie: %s" % " ".join(libs)[:400])
    cerca = ["X86PlatformPlugin", "X86PlatformShim", "IOPlatformPluginFamily", "AppleIntelCPUPowerManagement",
             "AppleIntelCPUPowerManagementClient", "ACPI_SMC_PlatformPlugin", "AppleACPIPlatform", "AppleRTC",
             "AppleSMC", "AppleSMCLMU", "AppleLPC", "AppleHPET", "AppleEFIRuntime", "AppleEFINVRAM", "IOPlatformPluginLegacy",
             "AppleThermalPlugin", "AppleIntelPCHPMC", "AppleIntelSlowAdaptiveClocking", "AppleSmartBatteryManager",
             "AppleACPIEC", "AppleACPIButtons", "IOPMPowerSource", "AppleSMBusController", "AppleSMBIOS"]
    tutti = {}
    for d, sub, _ in os.walk(ext):
        for s in sub:
            if s.endswith(".kext"):
                tutti.setdefault(s[:-5], os.path.relpath(os.path.join(d, s), ext))
    print("== nomi cercati apposta")
    for c in cerca:
        print("   %-38s %s" % (c, tutti.get(c, "NON c'è nel KDK")))
    # simboli del kernel
    try:
        out = subprocess.run(["llvm-nm", "-j", kernel], capture_output=True, text=True, check=True).stdout.split()
    except Exception as e:  # noqa: BLE001
        print("== llvm-nm non riuscito: %s" % e)
        return 0
    s = set(out)
    print("== kernel: %d simboli" % len(s))
    gruppi = [
        ("XCPM (gestione del processore nel kernel)", r"^_xcpm_"),
        ("registrazione di un kext di energia (pmKextRegister e simili)", r"^_pmKextRegister$|^_pmCPU|^_pmDispatch|^_pmsCPU|^_pmUnRegister|^_pmTimer"),
        ("stati C / idle", r"^_machine_idle$|^_cpu_idle|^_mwait|^_acpi_idle|idle_kernel"),
        ("sospensione ACPI", r"^_acpi_sleep|^_acpi_wake|^_IOCPUSleepKernel|^_hibernate_|^_IOHibernate"),
        ("frequenza / HWP / turbo / RAPL (nomi)", r"hwp|turbo|rapl|pstate|p_state|energy_perf|epp", ),
    ]
    for titolo, rx in gruppi:
        r = re.compile(rx, re.I)
        v = sorted(x for x in s if r.search(x))
        print("   %s: %d" % (titolo, len(v)))
        for x in v[:60]:
            print("      %s" % x)
        if len(v) > 60:
            print("      ... altri %d" % (len(v) - 60))
    return 0


def collezione(argv):
    f, = argv
    d = open(f, "rb").read()
    ids = sorted(set(m.decode() for m in re.findall(rb"<key>CFBundleIdentifier</key>\s*<string>([^<]+)</string>", d)))
    print("== collezione %s: %d byte, %d bundle id nel __PRELINK_INFO" % (os.path.basename(f), len(d), len(ids)))
    for b in ids:
        print("   " + b)
    return 0


CARTELLA = "usr/local/hml-e7"
SCRIPT = r"""#!/bin/sh
# HackMate, ricerca E7 (tools/ricerca-latitude/e7/energia.py): energia e sospensione. Tutto sulla console.
exec >/dev/console 2>&1
p() { while IFS= read -r l; do echo "HMLE7 $1 $l"; done; }
t() { echo "HMLE7 tempo $(/bin/date +%s) $*"; }
t inizio pid $$
/usr/sbin/sysctl kern.osversion kern.bootargs hw.ncpu hw.physicalcpu hw.logicalcpu hw.activecpu hw.cpufrequency hw.cpufrequency_max hw.cpufrequency_min hw.busfrequency hw.tbfrequency machdep.tsc.frequency 2>&1 | p sysctl
/usr/sbin/sysctl machdep.cpu.brand_string machdep.cpu.family machdep.cpu.model machdep.cpu.vendor 2>&1 | p sysctl
/usr/sbin/sysctl machdep.cpu.thermal 2>&1 | p sysctl
/usr/sbin/sysctl machdep.xcpm 2>&1 | p xcpm
/usr/sbin/sysctl -a 2>/dev/null | /usr/bin/grep -iE 'xcpm|hwp|pstate|cstate|turbo|plimit|power|hibern|sleep|wake' | /usr/bin/head -80 | p sysctl-a
sleep 200
t dopo-attesa
/usr/bin/pmset -g 2>&1 | p pmset
/usr/bin/pmset -g cap 2>&1 | p cap
/usr/bin/pmset -g assertions 2>&1 | /usr/bin/head -40 | p assert
/usr/sbin/ioreg -r -c IOPMrootDomain -w0 -l 2>&1 | /usr/bin/grep -E 'Sleep|Supported|Clamshell|Hibernat|Wake|Capabil|Standby' | /usr/bin/head -60 | p rootdomain
/usr/sbin/ioreg -r -c IOPMrootDomain -w0 2>&1 | /usr/bin/head -5 | p rootdomain
/bin/ls -l /private/var/vm 2>&1 | p vm
for giro in 1 2; do
  if [ $giro = 2 ]; then /usr/bin/pmset relative wake 60 2>&1 | p relwake; /usr/bin/pmset -g sched 2>&1 | p sched; fi
  t SLEEPNOW $giro
  /usr/bin/pmset sleepnow 2>&1 | p sleepnow
  sleep 20
  t dopo-20s $giro
  sleep 160
  t RISVEGLIO-VISTO $giro
  /usr/bin/pmset -g log 2>&1 | /usr/bin/grep -E ' Sleep  | Wake  |DarkWake|Failure|preventer|Sleep Service|Assertions|Kernel Idle|Notification|Wake Requests|Wake reason' | /usr/bin/tail -30 | p log
  /usr/bin/pmset -g assertions 2>&1 | /usr/bin/grep -iE 'Prevent|Display|NoIdle|Sleep' | /usr/bin/head -20 | p assert
  /usr/sbin/sysctl kern.sleeptime kern.waketime kern.wakereason 2>&1 | p sysctl
done
t FINE
"""


def radice(argv):
    r, = argv
    c = os.path.join(r, CARTELLA)
    os.makedirs(c, exist_ok=True)
    with open(os.path.join(c, "prova.sh"), "w") as f:
        f.write(SCRIPT)
    os.chmod(os.path.join(c, "prova.sh"), 0o755)
    base = os.path.join(r, "Library", "LaunchDaemons")
    os.makedirs(base, exist_ok=True)
    with open(os.path.join(base, "org.hackmate.e7.plist"), "wb") as f:
        plistlib.dump({"Label": "org.hackmate.e7", "ProgramArguments": ["/bin/sh", "/" + CARTELLA + "/prova.sh"],
                       "RunAtLoad": True, "KeepAlive": False,
                       "StandardOutPath": "/dev/console", "StandardErrorPath": "/dev/console"}, f, fmt=plistlib.FMT_XML)
    for d, _, fs in os.walk(r):
        for x in sorted(fs):
            print("   " + os.path.relpath(os.path.join(d, x), r))
    return 0


def rapporto(argv):
    s, stati = argv
    righe = [x.rstrip("\n") for x in open(s, encoding="utf-8", errors="replace")]
    print("== righe della seriale: %d" % len(righe))
    print("== caricatore: processore, correzioni xcpm/msr, sospensione")
    rx = re.compile(r"cpu: family|spoof|amd cpu|patched .*(xcpm|msr|tsc)|patch skipped.*(xcpm|msr)|^tsc:|apic timer|"
                    r"^sleep:|^s3:|hypervisor|jumping|LOG AREA", re.I)
    vista = set()
    for x in righe:
        y = x.strip()
        if rx.search(y) and y not in vista and "HMLE7" not in y:
            vista.add(y)
            print("   " + y[:220])
    print("== righe HMLE7")
    vista = set()
    for x in righe:
        if "HMLE7" in x:
            y = x[x.index("HMLE7"):]
            if y not in vista:
                vista.add(y)
                print("   " + y[:260])
    print("== kernel: sospensione e risveglio")
    rx = re.compile(r"AnathemaACPI|PMRD|System Sleep|System Wake|Wake reason|Wake Type|DarkWake|sleep preventer|"
                    r"Display_boot|IOHibernate|hibernat|Spurious|acpi_sleep|_PTS|_WAK|Sleep:|Wake:|SleepService|"
                    r"Clamshell|kIOPM|IOCPUSleep|haltCPU|S3|S0|low power|standby|setPowerState|timed out", re.I)
    vista = set()
    n = 0
    for x in righe:
        y = x.strip()
        if "HMLE7" in y:
            continue
        if rx.search(y) and y not in vista:
            vista.add(y)
            n += 1
            if n <= 160:
                print("   " + y[:240])
    if n > 160:
        print("   ... altre %d righe" % (n - 160))
    print("== kernel: errori")
    vista = set()
    for x in righe:
        y = x.strip()
        if re.search(r"panic|page fault|double fault|triple|Debugger", y, re.I) and y not in vista:
            vista.add(y)
            print("   " + y[:240])
            if len(vista) > 30:
                break
    for i, x in enumerate(righe):
        if "panic(cpu" in x:
            print("== panic (motivo e pila)")
            for y in righe[i:i + 30]:
                print("   " + y[:220])
            break
    print("== stati di QEMU (monitor) e azioni")
    try:
        for x in open(stati, encoding="utf-8", errors="replace"):
            print("   " + x.rstrip()[:200])
    except OSError:
        print("   (nessuno)")
    print("== ultime righe della seriale")
    for x in righe[-25:]:
        print("   " + x[:200])
    return 0


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd, argv = sys.argv[1], sys.argv[2:]
    return {"kdk": kdk, "collezione": collezione, "radice": radice, "rapporto": rapporto}[cmd](argv)


if __name__ == "__main__":
    sys.exit(main())
