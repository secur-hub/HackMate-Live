#!/bin/sh
# Come tools/ricerca-igpu/kc-con-intel.sh, ma con i kext grafici AMD di Tahoe: costruisce l'insieme dei driver del
# kernel (kext collection) di macOS 27 come lo fa Anathema (70-stick, passo 4) con dentro un gruppo di kext AMD.
# È il collegamento vero: se un simbolo manca, kcbuild lo elenca sotto UNRESOLVED.
#   kc-con-amd.sh ANATHEMA KDK_27 EXT_AMD CARTELLA BUNDLE_ID...
#     ANATHEMA   i sorgenti di Anathema (tools/kcbuild.py, tools/kc-roots.txt, pipeline/gen_kext_overrides.py)
#     KDK_27     KDK di macOS 27 estratto (System/Library/Kernels, System/Library/Extensions)
#     EXT_AMD    cartella Extensions di Tahoe da cui copiare i kext AMD (KDK o installer)
#     BUNDLE_ID  i kext AMD da mettere nella collezione (le loro librerie vengono da sole)
# HML_HWLIBS="AMDRadeonX...HWLibs ...": tiene solo queste HWLibs (le altre si tolgono dalla copia);
# HML_AMD_ENTITLEMENT=1: correzione dell'entitlement negli acceleratori (amd-entitlement.py);
# HML_AMD_VCE=1: interruzione del codificatore video in AMDSupport (polaris-correzioni.py vce); se non si può fare si
# esce con 2, senza collegare.
# Esce con 0 se il collegamento riesce e nessun simbolo dei kext AMD resta aperto, 1 se ne restano, 2 se kcbuild si
# ferma. Usa kcbuild-tutti.py (kcbuild di Anathema con l'elenco UNRESOLVED intero; HML_PLIST_RISERVA, vedi lì).
# Nella cartella resta solo il registro (kcbuild.log, la mappa .map); la collezione si cancella.
set -u
A=$1; K=$2/System/Library; T=$3; W=$4; shift 4
rm -rf "$W" && mkdir -p "$W/amd" "$W/ana"
# solo i kext AMD di primo livello (i plug-in stanno dentro)
for d in "$T"/*.kext; do
	case $(basename "$d") in AMD*|ATI*) cp -R "$d" "$W/amd/" ;; esac
done
# HML_HWLIBS: le sole HWLibs da tenere (nomi, per esempio AMDRadeonX6810HWLibs); le altre si tolgono dalla copia, così
# nessuna può entrare nella collezione nemmeno per errore. Vuota: tutte.
if [ -n "${HML_HWLIBS:-}" ]; then
	for d in "$W"/amd/*/Contents/PlugIns/*HWLibs.kext; do
		[ -d "$d" ] || continue
		case " $HML_HWLIBS " in *" $(basename "$d" .kext) "*) ;; *) rm -rf "$d" ;; esac
	done
	echo "HWLibs tenute: $(cd "$W/amd" && ls -d */Contents/PlugIns/*HWLibs.kext 2>/dev/null | sed 's|.*/||; s|\.kext||' | tr '\n' ' ')"
fi
# HML_AMD_ENTITLEMENT=1: negli acceleratori copyClientEntitlement diventa OSBoolean::withBoolean (amd-entitlement.py)
[ "${HML_AMD_ENTITLEMENT:-0}" = 1 ] && python3 -I "$(dirname "$0")/amd-entitlement.py" "$W/amd"
if [ "${HML_AMD_VCE:-0}" = 1 ]; then
	python3 -I "$(dirname "$0")/polaris-correzioni.py" vce "$W/amd" || exit 2
fi
G=$A/tools/m27/r273/pipeline/gen_kext_overrides.py
python3 -I "$G" "$W/ext_ovr" "$K/Extensions" "$K/Extensions" \
	IOGraphicsFamily AppleGPUWrangler AppleGraphicsDeviceControl IOAcceleratorFamily2 CoreAnalyticsFamily >/dev/null || exit 2
O=$W/ext_ovr
python3 -I "$(dirname "$0")/kcbuild-tutti.py" "$A/tools/kcbuild.py" --kernel "$K/Kernels/kernel" --ext "$W/ana" --ext "$W/amd" --ext "$K/Extensions" \
	--override com.apple.iokit.CoreAnalyticsFamily="$O/CoreAnalyticsFamily.kext" \
	--override com.apple.iokit.IOGraphicsFamily="$O/IOGraphicsFamily.kext" \
	--override com.apple.iokit.IOAcceleratorFamily2="$O/IOAcceleratorFamily2.kext" \
	--override com.apple.AppleGPUWrangler="$O/AppleGPUWrangler.kext" \
	--override com.apple.AppleGraphicsDeviceControl="$O/AppleGraphicsDeviceControl.kext" \
	--strip com.apple.security.AppleImage4:AppleSecurityExtension --strip com.apple.kext.CoreTrust:AppleSecurityExtension \
	--drop-lib com.apple.driver.AppleEFINVRAM --drop-lib com.apple.driver.AppleBusPowerController \
	--codeless com.apple.driver.AppleMobileFileIntegrity --base 0xffffff8002000000 --out "$W/xkc_raw.bin" \
	$(cat "$A/tools/kc-roots.txt") com.apple.iokit.IOSurface com.apple.iokit.IOAcceleratorFamily2 com.apple.AppleGPUWrangler \
	com.apple.AppleGraphicsDeviceControl "$@" > "$W/kcbuild.log" 2>&1
rc=$?
n=0; [ -f "$W/xkc_raw.bin" ] && n=$(stat -c %s "$W/xkc_raw.bin")
rm -rf "$W/xkc_raw.bin" "$W/amd" "$W/ext_ovr"
echo "kcbuild: uscita $rc, collezione di $n byte"
# il caricatore di Anathema beta1 mette la collezione a 0x2000000 (32 MB) di memoria fisica e l'area dei registri
# (ANXLOG01) a 0x6000000; se la collezione arriva oltre, la spegne ("LOG AREA OFF"). Le caselle di xmark scrivono
# comunque nella pagina 0x5fff000 (LOG_PA): si dice quale kext ci sta sopra.
[ "$n" -gt 0 ] && python3 -I -c 'import sys
n = int(sys.argv[1]); fine = 0x2000000 + n
print("in memoria: collezione 0x2000000-%#x (%.1f MB), %s l area dei registri 0x6000000 (%s di %.1f MB)" % (
    fine, n / 2**20, "SOTTO" if fine <= 0x6000000 else "OLTRE", "margine" if fine <= 0x6000000 else "sfora",
    abs(0x6000000 - fine) / 2**20))
if fine > 0x5fff000:
    va = 0xffffff8000000000 + 0x5fff000
    for r in open(sys.argv[2]):
        f = r.split()
        try:
            a, l = int(f[1], 16), int(f[2], 16)
        except (IndexError, ValueError):
            continue
        if a <= va < a + l:
            print("   la pagina 0x5fff000 (contatori di xmark) cade dentro %s, a +%#x" % (f[0], va - a))' "$n" "$W/xkc_raw.bin.map"
[ "$rc" = 0 ] || exit 2
echo "kext AMD nella mappa: $(grep -c -E '^[^ ]*\.(AMD|ATI)' "$W/xkc_raw.bin.map" 2>/dev/null)"
python3 -I -c 'import re, sys
t = 0
for r in open(sys.argv[1]):
    b, _, n = r.split()[:3]
    if re.search(r"\.(AMD|ATI)", b):
        t += int(n, 16); print("   %-48s %6.1f MB" % (b, int(n, 16) / 2**20))
print("   kext AMD in tutto: %.1f MB" % (t / 2**20))' "$W/xkc_raw.bin.map"
for b in "$@"; do
	grep -q "^$b " "$W/xkc_raw.bin.map" 2>/dev/null || echo "NON nella mappa: $b"
done
if grep -A100000 '^UNRESOLVED' "$W/kcbuild.log" | grep -q -E "'[^']*\.(AMD|ATI)[^']*'"; then
	echo "simboli non risolti nei kext AMD"; exit 1
fi
echo "nessun simbolo non risolto nei kext AMD"
