#!/bin/sh
# Prova a tavolino (solo collegamento, nessun avvio, nessuna scheda): NVClean.kext e AnathemaMetalNub.kext entrano nella
# collezione dei driver del kernel di macOS 27.3 come la costruisce Anathema 0.1.5 (tools/kcbuild.py, passo 70)?
# Stesso metodo di tools/ricerca-amd/kc-con-amd.sh. Se un simbolo manca, kcbuild lo elenca sotto UNRESOLVED.
#   kc-con-nvclean.sh ANATHEMA KDK_27 EXT CARTELLA BUNDLE_ID...
#     ANATHEMA   i sorgenti di Anathema alla versione fissata (tools/kcbuild.py, tools/kc-roots.txt, gen_kext_overrides.py)
#     KDK_27     KDK di macOS 27.3 estratto (System/Library/Kernels, System/Library/Extensions)
#     EXT        cartella con NVClean.kext (e AnathemaMetalNub.kext) costruiti con NVC_NO_FIRMWARE=1
#     BUNDLE_ID  i kext da mettere fra le radici (per esempio net.summyt.anathema.nvclean)
# Esce con 0 se il collegamento riesce e nessun simbolo dei nostri kext resta aperto, 1 se ne restano, 2 se kcbuild si
# ferma. Nella cartella resta solo il registro (kcbuild.log, la mappa .map); la collezione si cancella. Niente file di
# Apple nel registro: solo nomi di bundle, nomi di simboli e numeri.
set -u
A=$1; K=$2/System/Library; E=$3; W=$4; shift 4
rm -rf "$W" && mkdir -p "$W"
G=$A/tools/m27/r273/pipeline/gen_kext_overrides.py
python3 -I "$G" "$W/ext_ovr" "$K/Extensions" "$K/Extensions" \
	IOGraphicsFamily AppleGPUWrangler AppleGraphicsDeviceControl IOAcceleratorFamily2 CoreAnalyticsFamily >/dev/null || exit 2
O=$W/ext_ovr
# come il passo 70 di 0.1.5 (righe 442-459), senza i kext di Anathema (non servono al collegamento di NVClean) e senza
# la lista di fiducia (vale solo per i programmi, non per i kext)
python3 -I "$A/tools/kcbuild.py" --kernel "$K/Kernels/kernel" --ext "$E" --ext "$K/Extensions" \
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
echo "kcbuild: uscita $rc, collezione (senza i kext di Anathema) di $n byte"
[ "$rc" = 0 ] || { tail -20 "$W/kcbuild.log"; exit 2; }
python3 -I -c 'import sys
t = 0
for r in open(sys.argv[1]):
    f = r.split()
    if len(f) >= 3 and f[0].startswith("net.summyt."):
        t += int(f[2], 16); print("   %-40s %7.1f MB" % (f[0], int(f[2], 16) / 2**20))
print("   nostri kext in tutto: %.1f MB (la collezione intera deve finire sotto 0x6000000, cioè 64 MB da 0x2000000)" % (t / 2**20))' "$W/xkc_raw.bin.map"
for b in "$@"; do
	grep -q "^$b " "$W/xkc_raw.bin.map" 2>/dev/null || echo "NON nella mappa: $b"
done
grep -A100000 '^non-KPI imports' "$W/kcbuild.log" | grep -B1 -A30 'summyt' | head -40 || true
if grep -A100000 '^UNRESOLVED' "$W/kcbuild.log" | grep -q "net\.summyt\."; then
	echo "simboli non risolti nei nostri kext:"; grep -A100000 '^UNRESOLVED' "$W/kcbuild.log" | grep "net\.summyt\." | head -40
	exit 1
fi
echo "nessun simbolo non risolto in NVClean e AnathemaMetalNub"
