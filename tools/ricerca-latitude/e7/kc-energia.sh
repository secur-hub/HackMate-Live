#!/bin/bash
# E7: collegamento di prova della collezione dei driver di macOS 27.3 (kcbuild di Anathema, come
# tools/ricerca-amd/kc-con-amd.sh di A6) con in più i kext di energia del KDK che chiedi (bundle id).
#   kc-energia.sh ANATHEMA KDK_SYSTEM_DIR LAVORO BUNDLE_ID...
# ANATHEMA = sorgenti di Anathema; KDK_SYSTEM_DIR = cartella che contiene System/Library del KDK di macOS 27.3.
# Stampa: esito di kcbuild, se ogni bundle id è finito nella mappa, i simboli non risolti (elenco intero).
# Nessun file di Apple resta: la collezione si cancella subito.
set -u
A=$1; K=$2/System/Library; W=$3; shift 3
rm -rf "$W" && mkdir -p "$W/ana"
G=$A/tools/m27/r273/pipeline/gen_kext_overrides.py
python3 -I "$G" "$W/ext_ovr" "$K/Extensions" "$K/Extensions" \
	IOGraphicsFamily AppleGPUWrangler AppleGraphicsDeviceControl IOAcceleratorFamily2 CoreAnalyticsFamily >/dev/null || exit 2
O=$W/ext_ovr
python3 -I "$(dirname "$0")/kcbuild-tutti.py" "$A/tools/kcbuild.py" --kernel "$K/Kernels/kernel" --ext "$W/ana" --ext "$K/Extensions" \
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
rm -rf "$W/xkc_raw.bin" "$W/ext_ovr"
echo "kcbuild: uscita $rc, collezione di $n byte ($((n / 1048576)) MB)"
for b in "$@"; do
	if grep -q "^$b " "$W/xkc_raw.bin.map" 2>/dev/null; then echo "nella mappa: $b"; else echo "NON nella mappa: $b"; fi
done
echo "== simboli non risolti (elenco intero)"
grep -A100000 '^UNRESOLVED' "$W/kcbuild.log" | head -120 || echo "(nessuno)"
echo "== ultime righe di kcbuild"
tail -15 "$W/kcbuild.log" | cut -c1-240
[ "$rc" = 0 ]
