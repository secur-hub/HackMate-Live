#!/bin/sh
# Raccolta dei dati del processore per «più processori sotto macOS 27 (Anathema)» (STATO-DEI-LAVORI.md § 3, A37).
# Si lancia dalla live HackMate-Live, nella shell di root:
#   sh raccogli-cpu.sh            (archivio in /root)
#   sh raccogli-cpu.sh /percorso  (archivio nella cartella indicata, per esempio una chiavetta già montata)
# oppure
#   curl -fsSL https://raw.githubusercontent.com/secur-hub/HackMate-Live/prova/a37/tools/ricerca-cpu/a37/raccogli-cpu.sh | sh
#
# SOLA LETTURA: non scrive nessun registro del processore, non tocca dischi, BIOS o firmware. Carica soltanto i moduli
# del kernel «msr» e «cpuid» (servono per leggere) e legge /proc, /sys, dmesg e la tabella ACPI MADT (APIC), che viene
# contata in memoria e non salvata. Niente numeri di serie, UUID o indirizzi MAC.
# Il RIASSUNTO stampato alla fine si può pubblicare. L'ARCHIVIO non va pubblicato (resta fra noi): ha /proc/cpuinfo
# intero e le righe di dmesg sul processore.
set -u
export LC_ALL=C
ORA=$(date +%Y%m%d-%H%M%S)
NOME=cpu-dati-$ORA
W=/tmp/$NOME
DEST=${1:-/root}
rm -rf "$W" && mkdir -p "$W" || exit 1

[ "$(id -u)" = 0 ] || echo "ATTENZIONE: non sei root, i registri del processore e la MADT non si potranno leggere."
modprobe msr 2>/dev/null
modprobe cpuid 2>/dev/null

# testi grezzi per l'archivio (niente DMI completo: solo modello di scheda e versione del BIOS)
cat /proc/cpuinfo > "$W/cpuinfo.txt" 2>&1
dmesg 2>/dev/null | grep -v -i -E '^\[[ 0-9.]*\] DMI:' \
	| grep -i -E 'tsc|clocksource|hpet|smpboot|smp:|x2apic|apic|madt|brought up|cpu[0-9 ]*(is|was|failed|didn|not)|microcode|intel_idle|intel_pstate|hwp|firmware bug|mwait|c-state|cstate|acpi: (ssdt|_cst|_pss)|lapic|nmi watchdog|cpuidle' \
	| sed -E 's/([0-9a-f]{2}:){5}[0-9a-f]{2}/(mac tolto)/Ig' > "$W/dmesg-cpu.txt"
for f in board_vendor board_name bios_vendor bios_version bios_date sys_vendor product_name; do
	printf '%s: %s\n' "$f" "$(cat /sys/class/dmi/id/$f 2>/dev/null)"
done > "$W/dmi-modello.txt"
{
	for f in /sys/devices/system/cpu/online /sys/devices/system/cpu/present /sys/devices/system/cpu/possible \
		/sys/devices/system/cpu/smt/control /sys/devices/system/cpu/smt/active \
		/sys/devices/system/clocksource/clocksource0/current_clocksource \
		/sys/devices/system/clocksource/clocksource0/available_clocksource \
		/sys/devices/system/cpu/intel_pstate/status /sys/devices/system/cpu/intel_pstate/no_turbo \
		/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_min_freq /sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq \
		/sys/devices/system/cpu/cpu0/cpufreq/base_frequency /sys/devices/system/cpu/cpu0/cpufreq/scaling_driver \
		/sys/devices/system/cpu/cpuidle/current_driver /sys/power/mem_sleep /sys/module/msr/parameters/allow_writes; do
		[ -r "$f" ] && printf '%s: %s\n' "$f" "$(cat "$f" 2>/dev/null)"
	done
	for s in /sys/devices/system/cpu/cpu0/cpuidle/state*; do
		[ -d "$s" ] && printf '%s: %s (%s) latenza %s us, disattivato=%s\n' "$(basename "$s")" "$(cat "$s/name")" \
			"$(cat "$s/desc" 2>/dev/null)" "$(cat "$s/latency" 2>/dev/null)" "$(cat "$s/disable" 2>/dev/null)"
	done
} > "$W/sys-cpu.txt" 2>&1

# lettura dei registri, della CPUID e della MADT; scrive il riassunto
if command -v python3 >/dev/null 2>&1; then
	A37_W=$W python3 -I - > "$W/riassunto.txt" 2> "$W/errori-python.txt" <<'EOF'
import glob, os, re, struct

W = os.environ["A37_W"]
out = []
def say(s=""):
    out.append(s)

def rd(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None

def msr(cpu, reg):
    try:
        fd = os.open("/dev/cpu/%d/msr" % cpu, os.O_RDONLY)
        try:
            return struct.unpack("<Q", os.pread(fd, 8, reg))[0]
        finally:
            os.close(fd)
    except OSError:
        return None

def cpuid(leaf, sub=0, cpu=0):
    try:
        fd = os.open("/dev/cpu/%d/cpuid" % cpu, os.O_RDONLY)
        try:
            return struct.unpack("<4I", os.pread(fd, 16, leaf | (sub << 32)))
        finally:
            os.close(fd)
    except OSError:
        return None

def signed(v):
    return v - (1 << 64) if v is not None and v >= 1 << 63 else v

# ---- /proc/cpuinfo ----
cpuinfo = rd("/proc/cpuinfo") or ""
blocks = [b for b in cpuinfo.split("\n\n") if b.strip()]
procs = []
for b in blocks:
    d = {}
    for line in b.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            d[k.strip()] = v.strip()
    procs.append(d)
p0 = procs[0] if procs else {}
flags = set(p0.get("flags", "").split())
fam = int(p0.get("cpu family", "0") or 0)
mod = int(p0.get("model", "0") or 0)
step = int(p0.get("stepping", "0") or 0)
say("== Processore")
say("modello: %s" % p0.get("model name", "?"))
say("famiglia/modello/stepping: %#x/%#x/%#x   microcode: %s" % (fam, mod, step, p0.get("microcode", "?")))
say("processori logici visti da Linux: %d   core per pacchetto: %s   thread per pacchetto: %s"
    % (len(procs), p0.get("cpu cores", "?"), p0.get("siblings", "?")))
pk = sorted(set(d.get("physical id", "0") for d in procs))
cores = sorted(set((d.get("physical id", "0"), d.get("core id", "?")) for d in procs))
say("pacchetti: %d   core distinti: %d   Hyper-Threading attivo: %s"
    % (len(pk), len(cores), "sì" if len(procs) > len(cores) else "no"))
want = ["constant_tsc", "nonstop_tsc", "tsc_adjust", "tsc_known_freq", "tsc_deadline_timer", "tsc_reliable",
        "rdtscp", "arat", "x2apic", "ht", "hwp", "hwp_epp", "hwp_notify", "est", "ida", "monitor", "hypervisor"]
say("flag: " + "  ".join("%s=%s" % (f, "sì" if f in flags else "no") for f in want))
known = {0x4e: "Skylake U/Y", 0x5e: "Skylake desktop/H", 0x8e: "Kaby/Amber/Whiskey/Coffee Lake U",
         0x9e: "Kaby/Coffee Lake desktop/H", 0xa5: "Comet Lake desktop/H", 0xa6: "Comet Lake U"}
kernel_models = [0x17, 0x1a, 0x1e, 0x1f, 0x2e, 0x25, 0x2c, 0x2f, 0x2a, 0x2d, 0x3a, 0x3e, 0x3c, 0x3f, 0x45, 0x46,
                 0x3d, 0x47, 0x4e, 0x55, 0x5e, 0x7d, 0x7e, 0x9f, 0x8e, 0x9e, 0xa5]
intel = p0.get("vendor_id") == "GenuineIntel"
if intel and fam == 6:
    say("famiglia per il kernel di macOS: %s; modello %s dal kernel 27 (KERNEL_INTEL_MODELS di Anathema)"
        % (known.get(mod, "altro"), "conosciuto" if mod in kernel_models else "NON conosciuto (finta Haswell)"))

# ---- CPUID ----
say()
say("== CPUID (cpu 0)")
c0 = cpuid(0)
expected_tsc = None
if c0 is None:
    say("non letta (/dev/cpu/0/cpuid manca: modprobe cpuid)")
else:
    maxleaf = c0[0]
    l1 = cpuid(1)
    l6 = cpuid(6) if maxleaf >= 6 else None
    l7 = cpuid(7) if maxleaf >= 7 else None
    e7 = cpuid(0x80000007) if (cpuid(0x80000000) or (0,))[0] >= 0x80000007 else None
    say("TSC invariante (80000007 EDX bit 8): %s   TSC_ADJUST (7 EBX bit 1): %s   TSC-deadline (1 ECX bit 24): %s"
        % ("sì" if e7 and e7[3] >> 8 & 1 else "no", "sì" if l7 and l7[1] >> 1 & 1 else "no",
           "sì" if l1 and l1[2] >> 24 & 1 else "no"))
    if l6:
        say("foglia 6 EAX=%#x: ARAT %s, HWP (Speed Shift) %s, HWP_EPP %s"
            % (l6[0], "sì" if l6[0] >> 2 & 1 else "no", "sì" if l6[0] >> 7 & 1 else "no", "sì" if l6[0] >> 10 & 1 else "no"))
    if maxleaf >= 0x15:
        a, b, c, d = cpuid(0x15)
        crystal = c
        why = "dalla CPUID"
        if c == 0 and intel and fam == 6 and mod in (0x4e, 0x5e, 0x8e, 0x9e, 0xa5, 0xa6):
            crystal, why = 24000000, "24 MHz, quello che assume XNU (BASE_ART_CLOCK_SOURCE)"
        say("foglia 0x15: denominatore %d, numeratore %d, cristallo %d Hz (%s)" % (a, b, crystal, why))
        if a and b and crystal:
            expected_tsc = crystal * b // a
            say("=> TSC atteso sotto macOS (tsc_init, ramo Skylake/Kaby Lake): %d Hz (%.3f MHz)"
                % (expected_tsc, expected_tsc / 1e6))
    if maxleaf >= 0x16:
        a, b, c, d = cpuid(0x16)
        say("foglia 0x16: base %d MHz, massima %d MHz, bus %d MHz" % (a, b, c))
    if maxleaf >= 0xb:
        a, b, c, d = cpuid(0xb, 0)
        say("foglia 0xB: bit dei thread nell'APIC ID = %d, APIC ID (x2APIC) di cpu 0 = %d" % (a & 0x1f, d))

# ---- registri (MSR) ----
say()
say("== Registri del processore (MSR)")
cpus = sorted(int(m.group(1)) for m in (re.search(r"/cpu/(\d+)/msr$", p) for p in glob.glob("/dev/cpu/*/msr")) if m)
if not cpus:
    say("non letti (/dev/cpu/*/msr manca: modprobe msr, serve root)")
else:
    adj = {c: signed(msr(c, 0x3b)) for c in cpus}
    vals = sorted(set(v for v in adj.values() if v is not None))
    say("IA32_TSC_ADJUST (0x3B) per cpu: " + "  ".join("%d:%s" % (c, "?" if adj[c] is None else adj[c]) for c in cpus))
    if not vals:
        say("  non leggibile")
    elif len(vals) == 1 and vals[0] == 0:
        say("  tutti 0 ADESSO (Linux può averli già corretti: guarda le righe «TSC ADJUST» di dmesg più sotto)")
    else:
        say("  NON tutti 0 o diversi fra loro: il firmware (o Linux) ha spostato dei contatori")
    v35 = msr(0, 0x35)
    if v35 is not None:
        say("MSR_CORE_THREAD_COUNT (0x35): %d core, %d thread  (sono i numeri che usa macOS)" % (v35 >> 16 & 0xffff, v35 & 0xffff))
    e2 = msr(0, 0xe2)
    if e2 is not None:
        say("MSR_PKG_CST_CONFIG_CONTROL (0xE2) = %#x: CFG Lock (bit 15) %s, limite C-state pacchetto (bit 2:0) %d"
            % (e2, "SÌ, bloccato" if e2 >> 15 & 1 else "no, libero", e2 & 7))
    ce = msr(0, 0xce)
    if ce is not None:
        say("MSR_PLATFORM_INFO (0xCE): rapporto massimo senza turbo %d (%d MHz con bus 100), minimo %d"
            % (ce >> 8 & 0xff, (ce >> 8 & 0xff) * 100, ce >> 40 & 0xff))
    m1a0 = msr(0, 0x1a0)
    if m1a0 is not None:
        say("IA32_MISC_ENABLE (0x1A0): SpeedStep (bit 16) %s, turbo spento (bit 38) %s"
            % ("acceso" if m1a0 >> 16 & 1 else "spento", "sì" if m1a0 >> 38 & 1 else "no"))
    pc = msr(0, 0x1fc)
    if pc is not None:
        say("MSR_POWER_CTL (0x1FC): C1E (bit 1) %s" % ("acceso" if pc >> 1 & 1 else "spento"))
    pl = msr(0, 0x610)
    if pl is not None:
        say("MSR_PKG_POWER_LIMIT (0x610): bloccato (bit 63) %s" % ("sì" if pl >> 63 & 1 else "no"))
    pm = msr(0, 0x770)
    if pm is not None:
        say("IA32_PM_ENABLE (0x770): HWP %s (se sì, l'ha acceso Linux/intel_pstate, non il BIOS)" % ("acceso" if pm & 1 else "spento"))
    ab = msr(0, 0x1b)
    if ab is not None:
        say("IA32_APIC_BASE (0x1B): modo x2APIC ADESSO %s (Linux può averlo acceso lui: vedi dmesg «x2apic»)"
            % ("sì" if ab >> 10 & 1 else "no"))

# ---- MADT (contata in memoria, non salvata) ----
say()
say("== Tabella MADT (APIC)")
bsp = int(p0.get("apicid", "-1"))
madt = None
try:
    with open("/sys/firmware/acpi/tables/APIC", "rb") as f:
        madt = f.read()
except OSError as e:
    say("non letta (%s)" % e.strerror)
if madt and len(madt) >= 44 and madt[:4] == b"APIC":
    on, off, capable, x2on, x2off, ioapic, order, seen, dup = 0, 0, 0, 0, 0, 0, [], set(), 0
    i = 44
    while i + 2 <= len(madt):
        t, ln = madt[i], madt[i + 1]
        if ln < 2 or i + ln > len(madt):
            break
        if t == 0 and ln >= 8:
            aid, fl = madt[i + 3], struct.unpack_from("<I", madt, i + 4)[0]
            if fl & 1:
                on += 1
                dup += aid in seen
                seen.add(aid); order.append(aid)
            else:
                off += 1
                capable += fl >> 1 & 1
        elif t == 9 and ln >= 16:
            aid, fl = struct.unpack_from("<II", madt, i + 4)
            if fl & 1:
                x2on += 1
                dup += aid in seen
                seen.add(aid); order.append(aid)
            else:
                x2off += 1
                capable += fl >> 1 & 1
        elif t == 1:
            ioapic += 1
        i += ln
    say("revisione %d, lunghezza %d byte, OEM %s" % (madt[8], len(madt), madt[10:16].decode("ascii", "replace").strip()))
    say("processori: %d accesi (tipo 0) + %d accesi (x2APIC, tipo 9); %d spenti (tipo 0) + %d spenti (tipo 9), "
        "di cui %d «online capable»; I/O APIC: %d" % (on, x2on, off, x2off, capable, ioapic))
    say("APIC ID accesi, nell'ordine della tabella: %s   (cpu di avvio: %d; XNU li riordina per APIC ID, cpus=N prende i più bassi)"
        % (" ".join(str(a) for a in order), bsp))
    if dup:
        say("ATTENZIONE: %d APIC ID ripetuti (stesso processore in una voce tipo 0 e in una tipo 9?). AnathemaACPIPlatform "
            "li conterebbe due volte" % dup)
    if any(a >= 255 for a in order):
        say("ATTENZIONE: APIC ID >= 255: AnathemaACPIPlatform li salta")
    enabled = on + x2on
    if cpus:
        v35 = msr(0, 0x35)
        if v35 is not None:
            thr = v35 & 0xffff
            if enabled == thr:
                say("=> voci accese (%d) = thread del processore (%d): il controllo di XNU x86_validate_topology passa" % (enabled, thr))
            else:
                say("=> voci accese (%d) DIVERSE dai thread del processore (%d): XNU va in panic «x86_validate_topology() ... "
                    "registered from MADT» (anche con cpus=1)" % (enabled, thr))
    online = rd("/sys/devices/system/cpu/online")
    say("processori accesi da Linux: %s (%d)" % (online, len(procs)))
    if "ht" in flags and len(procs) > len(cores):
        say("nota: con Hyper-Threading acceso NON usare \\anathema\\xnosmt su Intel (secondo il codice di XNU va in panic in "
            "x86_validate_topology); per un thread per core spegnere l'Hyper-Threading nel BIOS")

# ---- stato di Linux ----
say()
say("== Linux")
for name, path in [("clocksource in uso", "/sys/devices/system/clocksource/clocksource0/current_clocksource"),
                   ("clocksource disponibili", "/sys/devices/system/clocksource/clocksource0/available_clocksource"),
                   ("intel_pstate", "/sys/devices/system/cpu/intel_pstate/status"),
                   ("cpufreq min/max kHz", None), ("cpuidle", "/sys/devices/system/cpu/cpuidle/current_driver"),
                   ("sospensione", "/sys/power/mem_sleep")]:
    if path is None:
        v = "%s / %s" % (rd("/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_min_freq"), rd("/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq"))
    else:
        v = rd(path)
    say("%s: %s" % (name, v))
states = []
for s in sorted(glob.glob("/sys/devices/system/cpu/cpu0/cpuidle/state*")):
    states.append(rd(s + "/name") or "?")
say("stati C permessi dal firmware (cpuidle): %s" % (" ".join(states) or "nessuno"))
dm = rd(os.path.join(W, "dmesg-cpu.txt")) or ""
lines = dm.splitlines()
pats = [r"TSC ADJUST", r"Marking TSC unstable", r"TSC warp", r"tsc: Detected", r"tsc: Refined", r"tsc: Fast TSC",
        r"clocksource: Switched", r"x2apic", r"smpboot: (Allowing|Total of|CPU.*fail)", r"[Bb]rought up",
        r"failed to (boot|wake)", r"microcode: (updated|Current|sig)", r"intel_pstate", r"Firmware Bug"]
pick = [l for l in lines if any(re.search(p, l) for p in pats)]
say("righe di dmesg (%d su %d):" % (min(len(pick), 40), len(lines)))
for l in pick[:40]:
    say("  " + re.sub(r"^\[\s*[0-9.]+\]\s*", "", l))
det = re.search(r"tsc: Detected ([0-9.]+) MHz", dm)
ref = re.search(r"Refined TSC clocksource calibration: ([0-9.]+) MHz", dm)
if expected_tsc:
    measured = float(ref.group(1)) if ref else float(det.group(1)) if det else None
    if measured:
        diff = (measured * 1e6 - expected_tsc) / expected_tsc * 100
        say("TSC misurato da Linux %.3f MHz contro atteso da macOS %.3f MHz: scarto %+.3f %%%s"
            % (measured, expected_tsc / 1e6, diff,
               "  <- OLTRE 0,05 %: l'orologio di macOS sbaglierebbe (bus/BCLK non a 100 MHz?)" if abs(diff) > 0.05 else ""))
        if not ref and "tsc_known_freq" in flags:
            say("  (Linux si è fidato della CPUID e non ha rimisurato: il confronto non dice niente)")
dmi = rd(os.path.join(W, "dmi-modello.txt")) or ""
say()
say("== Modello")
for l in dmi.splitlines():
    say(l)
print("\n".join(out))
EOF
else
	{
		echo "python3 non c'è: riassunto ridotto"
		grep -m1 'model name' /proc/cpuinfo
		grep -m1 -E '^(cpu family|model|stepping|microcode)' /proc/cpuinfo
		echo "processori: $(grep -c ^processor /proc/cpuinfo)"
		for f in constant_tsc nonstop_tsc tsc_adjust tsc_known_freq tsc_deadline_timer ht hwp; do
			grep -q -w "$f" /proc/cpuinfo && echo "flag $f: sì" || echo "flag $f: no"
		done
		command -v rdmsr >/dev/null 2>&1 && { echo "TSC_ADJUST:"; rdmsr -a -d 0x3b; echo "0xE2:"; rdmsr -0 0xe2; }
		[ -r /sys/firmware/acpi/tables/APIC ] && od -An -tu1 -v /sys/firmware/acpi/tables/APIC | tr -s ' ' '\n' | awk '
			NF { b[n++] = $1 }
			END { i = 44; on = 0; off = 0
				while (i + 1 < n && b[i+1] >= 2) {
					if (b[i] == 0) { if (b[i+4] % 2) on++; else off++ }
					if (b[i] == 9) { if (b[i+8] % 2) on++; else off++ }
					i += b[i+1] }
				print "MADT: " on " processori accesi, " off " spenti" }'
		grep -i -E 'TSC ADJUST|tsc: (Detected|Refined)|x2apic|Marking TSC unstable' "$W/dmesg-cpu.txt"
	} > "$W/riassunto.txt" 2>&1
fi

cat > "$W/LEGGIMI.txt" <<'EOF'
Dati del processore raccolti in sola lettura dalla live HackMate-Live (tools/ricerca-cpu/a37/raccogli-cpu.sh).
Contiene: /proc/cpuinfo, righe di dmesg su processore e orologio, modello della scheda e versione del BIOS, riassunto.
Non contiene: tabelle ACPI (la MADT è solo contata), numeri di serie, UUID, indirizzi MAC.
Non pubblicare l'archivio; il riassunto sì.
EOF
mkdir -p "$DEST" 2>/dev/null
ARC=$DEST/$NOME.tar.gz
tar -czf "$ARC" -C /tmp "$NOME" 2>/dev/null || ARC="(archivio non creato in $DEST)"

echo "================ RIASSUNTO (si può pubblicare) ================"
cat "$W/riassunto.txt"
[ -s "$W/errori-python.txt" ] && { echo "--- errori:"; cat "$W/errori-python.txt"; }
echo "==============================================================="
echo "Archivio (da NON pubblicare): $ARC"
echo "Se è in /root si perde allo spegnimento: copialo su una chiavetta, oppure rilancia con una cartella:"
echo "  sh raccogli-cpu.sh /media/chiavetta"
