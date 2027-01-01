#!/bin/sh
# Come tools/ricerca-amd/kc-con-amd.sh, ma per il Wi-Fi Intel 8265 del Latitude 5285: costruisce la collezione dei
# driver di macOS 27.3 (KDK 26C60) con il kcbuild di Anathema, con la rete di Apple come la mette il passo 70 con
# M27_NET=1 (IONetworkingFamily con la correzione dell'entitlement di gen_kext_overrides.py) e in più un kext di
# terze parti (itlwm o AirportItlwm, scaricati dalle release ufficiali). È il collegamento vero: i simboli che mancano
# escono sotto UNRESOLVED.
#   kc-con-itlwm.sh ANATHEMA KDK_27 CARTELLA_KEXT CARTELLA RADICE...
#     ANATHEMA       sorgenti di Anathema (tools/kcbuild.py, tools/kc-roots.txt, pipeline/gen_kext_overrides.py)
#     KDK_27         KDK di macOS 27 estratto (System/Library/Kernels, System/Library/Extensions)
#     CARTELLA_KEXT  cartella con il kext di terze parti (vuota: solo la base)
#     RADICE         bundle id da mettere nella collezione oltre alla base (le librerie vengono da sole)
# Esce con 0 se il collegamento riesce e nessun simbolo del kext di terze parti resta aperto, 1 se ne restano, 2 se
# kcbuild si ferma. Nella cartella restano solo kcbuild.log e la mappa; la collezione si cancella.
set -u
A=$1; K=$2/System/Library; T=$3; W=$4; shift 4
rm -rf "$W" && mkdir -p "$W/ana"
G=$A/tools/m27/r273/pipeline/gen_kext_overrides.py
python3 -I "$G" "$W/ext_ovr" "$K/Extensions" "$K/Extensions" \
	IOGraphicsFamily AppleGPUWrangler AppleGraphicsDeviceControl IOAcceleratorFamily2 CoreAnalyticsFamily IONetworkingFamily >/dev/null || exit 2
O=$W/ext_ovr
# la rete di Apple come in 70-stick-portable.sh con M27_NET=1 (senza AnathemaEM, che qui non si compila)
NET="com.apple.iokit.IONetworkingFamily com.apple.driver.AppleEthernetRL com.apple.driver.usb.cdc.ecm com.apple.driver.usb.ethernet.asix com.apple.driver.AppleEthernetAquantiaAqtion com.apple.iokit.AppleBCM5701Ethernet com.apple.driver.AppleVirtIO"
python3 -I "$(dirname "$0")/kcbuild-tutti.py" "$A/tools/kcbuild.py" --kernel "$K/Kernels/kernel" --ext "$W/ana" --ext "$T" --ext "$K/Extensions" \
	--override com.apple.iokit.CoreAnalyticsFamily="$O/CoreAnalyticsFamily.kext" \
	--override com.apple.iokit.IOGraphicsFamily="$O/IOGraphicsFamily.kext" \
	--override com.apple.iokit.IOAcceleratorFamily2="$O/IOAcceleratorFamily2.kext" \
	--override com.apple.AppleGPUWrangler="$O/AppleGPUWrangler.kext" \
	--override com.apple.AppleGraphicsDeviceControl="$O/AppleGraphicsDeviceControl.kext" \
	--override com.apple.iokit.IONetworkingFamily="$O/IONetworkingFamily.kext" \
	--undefer com.apple.driver.usb.cdc --undefer com.apple.driver.usb.cdc.ecm \
	--strip com.apple.security.AppleImage4:AppleSecurityExtension --strip com.apple.kext.CoreTrust:AppleSecurityExtension \
	--drop-lib com.apple.driver.AppleEFINVRAM --drop-lib com.apple.driver.AppleBusPowerController \
	--codeless com.apple.driver.AppleMobileFileIntegrity --base 0xffffff8002000000 --out "$W/xkc_raw.bin" \
	$(cat "$A/tools/kc-roots.txt") com.apple.iokit.IOSurface com.apple.iokit.IOAcceleratorFamily2 com.apple.AppleGPUWrangler \
	com.apple.AppleGraphicsDeviceControl $NET "$@" > "$W/kcbuild.log" 2>&1
rc=$?
n=0; [ -f "$W/xkc_raw.bin" ] && n=$(stat -c %s "$W/xkc_raw.bin")
rm -rf "$W/xkc_raw.bin" "$W/ext_ovr"
echo "kcbuild: uscita $rc, collezione di $n byte ($((n / 1048576)) MB); fine in memoria $(printf '%#x' $((0x2000000 + n))) (area dei registri a 0x6000000)"
[ "$rc" = 0 ] || { tail -15 "$W/kcbuild.log"; exit 2; }
grep -E "^reserved vtable|^NO _kmod" "$W/kcbuild.log" || true
for b in "$@"; do
	r=$(grep "^$b " "$W/xkc_raw.bin.map" 2>/dev/null | head -1)
	if [ -n "$r" ]; then set -- $r; echo "nella mappa: $1 a $2, $(( $3 / 1024 )) KB"; else echo "NON nella mappa: $b"; fi
done
echo "simboli aperti (tutti; la base ha i suoi di AppleMobileFileIntegrity):"
grep -A100000 '^UNRESOLVED' "$W/kcbuild.log" | tail -n +2 | sed 's/^/   /'
if grep -A100000 '^UNRESOLVED' "$W/kcbuild.log" | grep -q -E "'com\.zxystd"; then
	echo "simboli non risolti nel kext di terze parti: $(grep -A100000 '^UNRESOLVED' "$W/kcbuild.log" | grep -c -E "'com\.zxystd")"; exit 1
fi
echo "nessun simbolo non risolto nel kext di terze parti"
