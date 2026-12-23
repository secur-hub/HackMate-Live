#!/bin/sh
# Come tools/ricerca-amd/kc-con-amd.sh, ma per il Bluetooth Intel (E2): costruisce la collezione dei driver del kernel
# di macOS 27 come la fa Anathema beta1 (70-stick, passo 4, stessi argomenti di kcbuild) con in più i kext chiesti
# (kext di terze parti da TERZI, oppure kext di Apple di 27 come IOBluetoothFamily). È il collegamento vero: un simbolo
# che nessuno definisce finisce sotto UNRESOLVED (elenco intero con kcbuild-tutti.py).
#   kc-con-bt.sh ANATHEMA KDK_27 TERZI CARTELLA BUNDLE_ID...
#     ANATHEMA   i sorgenti di Anathema (tools/kcbuild.py, tools/kc-roots.txt, pipeline/gen_kext_overrides.py)
#     KDK_27     KDK di macOS 27 estratto (System/Library/Kernels, System/Library/Extensions)
#     TERZI      cartella con i kext di terze parti scaricati (Lilu, BlueToolFixup, IntelBluetoothFirmware...)
#     BUNDLE_ID  le radici in più (le loro librerie vengono da sole); nessuna = la base di Anathema
# Esce con 0 se il collegamento riesce, 2 se kcbuild si ferma. Nella cartella restano solo kcbuild.log e la mappa.
set -u
A=$1; K=$2/System/Library; T=$3; W=$4; shift 4
rm -rf "$W" && mkdir -p "$W/ana"
G=$A/tools/m27/r273/pipeline/gen_kext_overrides.py
python3 -I "$G" "$W/ext_ovr" "$K/Extensions" "$K/Extensions" \
	IOGraphicsFamily AppleGPUWrangler AppleGraphicsDeviceControl IOAcceleratorFamily2 CoreAnalyticsFamily >/dev/null || exit 2
O=$W/ext_ovr
# stessi argomenti di 70-stick-portable.sh (beta1) per le personalità USB/HID, NVRAM e AMFI
python3 -I "$(dirname "$0")/kcbuild-tutti.py" "$A/tools/kcbuild.py" --kernel "$K/Kernels/kernel" --ext "$W/ana" --ext "$T" --ext "$K/Extensions" \
	--override com.apple.iokit.CoreAnalyticsFamily="$O/CoreAnalyticsFamily.kext" \
	--override com.apple.iokit.IOGraphicsFamily="$O/IOGraphicsFamily.kext" \
	--override com.apple.iokit.IOAcceleratorFamily2="$O/IOAcceleratorFamily2.kext" \
	--override com.apple.AppleGPUWrangler="$O/AppleGPUWrangler.kext" \
	--override com.apple.AppleGraphicsDeviceControl="$O/AppleGraphicsDeviceControl.kext" \
	--strip com.apple.security.AppleImage4:AppleSecurityExtension --strip com.apple.kext.CoreTrust:AppleSecurityExtension \
	--drop-personality com.apple.iokit.IOUSBHostFamily:AppleUSBHostResourcesTypeC \
	--drop-personality com.apple.iokit.IOUSBHostFamily:AppleUSBHostResourcesTypeCBPC \
	--drop-personality com.apple.driver.AppleBusPowerController:AppleBusPowerController \
	--undefer com.apple.driver.usb.IOUSBHostHIDDevice --undefer com.apple.driver.usb.IOUSBHostHIDDeviceSafeBoot \
	--undefer com.apple.iokit.IOHIDEventDriver --undefer com.apple.iokit.IOHIDEventDriverSafeBoot \
	--drop-lib com.apple.driver.AppleEFINVRAM --drop-lib com.apple.driver.AppleBusPowerController \
	--codeless com.apple.driver.AppleMobileFileIntegrity --base 0xffffff8002000000 --out "$W/xkc_raw.bin" \
	$(cat "$A/tools/kc-roots.txt") com.apple.iokit.IOSurface com.apple.iokit.IOAcceleratorFamily2 com.apple.AppleGPUWrangler \
	com.apple.AppleGraphicsDeviceControl "$@" > "$W/kcbuild.log" 2>&1
rc=$?
n=0; [ -f "$W/xkc_raw.bin" ] && n=$(stat -c %s "$W/xkc_raw.bin")
rm -rf "$W/xkc_raw.bin" "$W/ext_ovr"
echo "kcbuild: uscita $rc, collezione di $n byte ($((n / 1048576)) MB)"
[ "$rc" = 0 ] || { tail -5 "$W/kcbuild.log"; exit 2; }
grep -E '^(kexts selected|block|reserved|NO _kmod)' "$W/kcbuild.log"
for b in "$@"; do
	grep -q "^$b " "$W/xkc_raw.bin.map" 2>/dev/null && echo "nella mappa: $b" || echo "NON nella mappa: $b"
done
exit 0
