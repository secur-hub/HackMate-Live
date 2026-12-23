#!/bin/sh
# Costruisce l'insieme dei driver del kernel (kext collection) di macOS 27 come lo fa Anathema (70-stick, passo 4),
# con in più i driver grafici Intel di Tahoe per Kaby Lake / Coffee Lake. È il collegamento vero, non un controllo dei
# nomi: se un simbolo manca, kcbuild lo elenca sotto UNRESOLVED.
#   kc-con-intel.sh ANATHEMA KDK_27 KDK_TAHOE CARTELLA
#     ANATHEMA   i sorgenti di Anathema (tools/kcbuild.py, tools/kc-roots.txt, pipeline/gen_kext_overrides.py)
#     KDK_27     KDK di macOS 27 estratto (System/Library/Kernels, System/Library/Extensions)
#     KDK_TAHOE  KDK di Tahoe 26.7.3 estratto
set -eu
A=$1; K=$2/System/Library; T=$3/System/Library/Extensions; W=$4
rm -rf "$W" && mkdir -p "$W/intel" "$W/ana"
cp -R "$T/AppleIntelCFLGraphicsFramebuffer.kext" "$T/AppleIntelKBLGraphics.kext" "$W/intel/"
G=$A/tools/m27/r273/pipeline/gen_kext_overrides.py
if ! grep -q "sys.argv\[4:\]" "$G"; then   # versione vecchia: un insieme fisso di driver, tre argomenti
	python3 -I "$G" "$W/ext_ovr" "$K/Extensions" "$K/Extensions" >/dev/null
else
	python3 -I "$G" "$W/ext_ovr" "$K/Extensions" "$K/Extensions" \
		IOGraphicsFamily AppleGPUWrangler AppleGraphicsDeviceControl IOAcceleratorFamily2 CoreAnalyticsFamily >/dev/null
fi
O=$W/ext_ovr
python3 -I "$A/tools/kcbuild.py" --kernel "$K/Kernels/kernel" --ext "$W/ana" --ext "$W/intel" --ext "$K/Extensions" \
	--override com.apple.iokit.CoreAnalyticsFamily="$O/CoreAnalyticsFamily.kext" \
	--override com.apple.iokit.IOGraphicsFamily="$O/IOGraphicsFamily.kext" \
	--override com.apple.iokit.IOAcceleratorFamily2="$O/IOAcceleratorFamily2.kext" \
	--override com.apple.AppleGPUWrangler="$O/AppleGPUWrangler.kext" \
	--override com.apple.AppleGraphicsDeviceControl="$O/AppleGraphicsDeviceControl.kext" \
	--strip com.apple.security.AppleImage4:AppleSecurityExtension --strip com.apple.kext.CoreTrust:AppleSecurityExtension \
	--drop-lib com.apple.driver.AppleEFINVRAM --drop-lib com.apple.driver.AppleBusPowerController \
	--codeless com.apple.driver.AppleMobileFileIntegrity --base 0xffffff8002000000 --out "$W/xkc_raw.bin" \
	$(cat "$A/tools/kc-roots.txt") com.apple.iokit.IOSurface com.apple.iokit.IOAcceleratorFamily2 com.apple.AppleGPUWrangler \
	com.apple.AppleGraphicsDeviceControl com.apple.driver.AppleIntelCFLGraphicsFramebuffer com.apple.driver.AppleIntelKBLGraphics \
	> "$W/kcbuild.log" 2>&1
cat "$W/kcbuild.log"
echo "driver Intel nella collezione: $(grep -c AppleIntel "$W/xkc_raw.bin.map")"
if grep -A100 '^UNRESOLVED' "$W/kcbuild.log" | grep -q "AppleIntel"; then
	echo "simboli non risolti nei driver Intel"; exit 1
fi
echo "nessun simbolo non risolto nei driver Intel"
