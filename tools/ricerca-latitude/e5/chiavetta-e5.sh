#!/bin/bash
# E5 (input del Latitude 5285): copia adattata di tools/ricerca-amd/chiavetta-amd.sh. Rifà solo la chiavetta di
# Anathema (passo 70-stick: caricatore, kernel e collezione dei driver) per una copia già costruita, con i driver per
# portatili di Anathema (M27_LAPTOP=1: AnathemaPS2, AnathemaPlatform, AnathemaI2CHID, AnathemaAMDGPIO, e
# anacpi_events=1). Il sistema (il disco con macOS 27) non cambia. Poi, a parte, un secondo collegamento solo di prova
# (la collezione si butta) con dentro anche VoodooI2C, VoodooI2CHID, VoodooGPIO, VoodooI2CServices, VoodooInput e
# VoodooPS2Controller, per avere l'elenco intero dei simboli non risolti e delle librerie mancanti.
# Si esegue come root in alpine:3.25, con:
#   /hml          rootfs-overlay/usr/local/lib/hackmate-live/anathema (le nostre patch al codice ufficiale)
#   /e5           tools/ricerca-latitude/e5
#   /work/m27     la copia aperta (costruisci-in-alpine.sh importa): stick/stick.img e target_uuid
#   /work/voodoo  i kext di terze parti già scaricati e controllati (sha256) dal workflow
# Variabili:
#   LICENZE_APPLE=AGREE  si scaricano il KDK di macOS 27 e le intestazioni del kernel dall'SDK di Apple
#   HML_VOODOO=si        mette anche VoodooI2C (con i suoi plug-in) e VoodooI2CHID nella chiavetta da avviare
#   HML_XARGS            argomenti di avvio in più
# Risultato: /work/m27/stick/stick.img sostituita (la vecchia resta in stick.img.originale), /work/kcbuild-e5.log
# (chiavetta), /work/kcbuild-voodoo.log (collegamento di prova), /work/kdk-input.txt (cosa c'è nel KDK di 27 per
# l'input), /work/mappa-e5.txt: solo testo.
set -euo pipefail
REV=${ANATHEMA_REV:?serve ANATHEMA_REV}
[ "${LICENZE_APPLE:-}" = AGREE ] || { echo "serve LICENZE_APPLE=AGREE"; exit 3; }
W=/work/kce5
log() { echo "=== [$(date +%H:%M:%S)] $*"; }
mkdir -p "$W"

log "pacchetti"
apk add -q --no-cache bash coreutils util-linux findutils grep sed gawk python3 gcc clang lld llvm git make \
	zstd xz tar mtools dosfstools curl musl-dev openssl-dev pkgconf rustup file >/dev/null

log "Anathema $REV"
if [ ! -d "$W/src/.git" ]; then
	git init -q "$W/src"
	git -C "$W/src" remote add origin https://github.com/summythq/anathema
fi
git -C "$W/src" fetch -q --depth 1 origin "$REV"
git -C "$W/src" -c advice.detachedHead=false checkout -q -f FETCH_HEAD
for pt in /hml/patches/"${REV:0:7}"/*.patch; do
	[ -f "$pt" ] || continue
	git -C "$W/src" apply "$pt" && echo "patch: $(basename "$pt")"
done
cd "$W/src"
# kcbuild elenca solo i primi 40 simboli non risolti: qui (copia di lavoro, non il repository) li elenca tutti
sed -i 's/sorted(missing.items())\[:40\]/sorted(missing.items())/' tools/kcbuild.py
grep -q 'sorted(missing.items())\[:40\]' tools/kcbuild.py && echo "nota: elenco UNRESOLVED di kcbuild non cambiato (solo 40)"

log "Rust"
command -v cargo >/dev/null || { rustup-init -y --profile minimal --default-toolchain none >/dev/null; }
. "$HOME/.cargo/env"
rustup toolchain install >/dev/null
cargo build -q --release --locked -p anathema-media -p anathema-kc
AM=$W/src/target/release/anathema-media

log "intestazioni del kernel (SDK di Apple)"
[ -d "$W/sdk/MacOSX.sdk" ] || python3 -I tools/m27/kext/fetch_kernel_headers.py --accept-license --dest "$W/sdk"

K27=$(sed -n 's/^M27_KDK_BUILD=//p' tools/m27/r273/pipeline/builds.conf)
log "KDK di macOS 27.3 ($K27)"
if [ ! -d "$W/kdk/k_$K27/kdk_files/System" ]; then
	for t in 1 2 3; do
		"$AM" kdk fetch "$K27" --out "$W/kdk" | tail -1 && break
		echo "KDK $K27: tentativo $t fallito"; rm -f "$W/kdk"/*"_$K27.dmg"; sleep 30
	done
	dmg=$(ls "$W/kdk"/*"_$K27.dmg")
	rm -rf "$W/kdk/k_$K27/kdk_files"
	"$AM" kdk extract "$dmg" "$W/kdk/k_$K27/kdk_files" | tail -1
	rm -f "$dmg"
fi
KL=$W/kdk/k_$K27/kdk_files/System/Library

# i kext di terze parti (VoodooI2C e i suoi plug-in, VoodooI2CHID; VoodooPS2Controller solo nel collegamento di prova)
VI=$W/voodoo-i2c; VP=$W/voodoo-tutti
rm -rf "$VI" "$VP" && mkdir -p "$VI" "$VP"
cp -R /work/voodoo/VoodooI2C.kext /work/voodoo/VoodooI2CHID.kext "$VI/"
cp -R /work/voodoo/VoodooI2C.kext /work/voodoo/VoodooI2CHID.kext /work/voodoo/VoodooPS2Controller.kext "$VP/"
# VoodooPS2Controller porta con sé un'altra copia di VoodooInput (stesso bundle id del plug-in di VoodooI2C): nel
# collegamento di prova ne resta una sola, quella di VoodooI2C
rm -rf "$VP/VoodooPS2Controller.kext/Contents/PlugIns/VoodooInput.kext"
VOODOO_I2C_ROOTS="com.alexandred.VoodooI2C com.alexandred.VoodooI2CHID org.coolstar.VoodooGPIO com.alexandred.VoodooI2CServices me.kishorprins.VoodooInput"
VOODOO_PS2_ROOTS="as.acidanthera.voodoo.driver.PS2Controller as.acidanthera.voodoo.driver.PS2Keyboard as.acidanthera.voodoo.driver.PS2Mouse as.acidanthera.voodoo.driver.PS2Trackpad"

log "passo 70 con i driver per portatili di Anathema (M27_LAPTOP=1)$([ "${HML_VOODOO:-no}" = si ] && echo ' e VoodooI2C')"
M=$W/m27
mkdir -p "$M/deb"
cp /work/m27/target_uuid "$M/target_uuid"
mcopy -n -i /work/m27/stick/stick.img ::/EFI/BOOT/BOOTX64.EFI "$W/BOOTX64.EFI"
P=tools/m27/r273/pipeline
if [ "${HML_VOODOO:-no}" = si ]; then
	# HMLAcpiPath (nostro, solo probe): mette "acpi-path" sui controller I2C PCI, che VoodooI2C cerca e
	# AnathemaACPIPlatform non mette. Si compila qui come i kext di Anathema (portable/build.sh, LLVM e anathema-kextld)
	rm -rf "$W/HMLAcpiPath" && cp -R /e5/HMLAcpiPath "$W/HMLAcpiPath"
	if SDK=$W/sdk/MacOSX.sdk KEXTLD=$W/src/target/release/anathema-kextld bash tools/m27/kext/portable/build.sh "$W/HMLAcpiPath" > "$W/acpipath-build.log" 2>&1; then
		cp -R "$W/HMLAcpiPath/HMLAcpiPath.kext" "$VI/"; VOODOO_I2C_ROOTS="$VOODOO_I2C_ROOTS org.hackmate.acpipath"
		echo "HMLAcpiPath compilato"
	else
		echo "HMLAcpiPath NON compilato:"; tail -20 "$W/acpipath-build.log"
	fi
	# VoodooI2CHID cerca i dispositivi con IOPropertyMatch compatible = "PNP0C50": con AnathemaACPIPlatform
	# "compatible" è _HID più _CID ("QEMU0050\0PNP0C50\0"), che non è uguale a "PNP0C50". Nella copia di lavoro
	# (solo Info.plist, l'eseguibile non cambia) diventa IONameMatch PNP0C50, che guarda ogni nome della lista.
	python3 -I - "$VI/VoodooI2CHID.kext/Contents/Info.plist" <<'PY'
import plistlib, sys
p = plistlib.load(open(sys.argv[1], "rb"))
d = p["IOKitPersonalities"]["VoodooI2CHIDDevice"]
d.pop("IOPropertyMatch", None); d["IONameMatch"] = "PNP0C50"
plistlib.dump(p, open(sys.argv[1], "wb"))
print("VoodooI2CHID: personalità VoodooI2CHIDDevice con IONameMatch PNP0C50")
PY
	sed -i -e 's|--ext "$S/ext_ana" --ext "$KDK273/Extensions"|--ext "$S/ext_ana" --ext "$VOODOO_EXT" --ext "$KDK273/Extensions"|' \
		-e "s|com.apple.AppleGraphicsDeviceControl net.summyt.anathema.accel|com.apple.AppleGraphicsDeviceControl $VOODOO_I2C_ROOTS net.summyt.anathema.accel|" \
		"$P/70-stick-portable.sh"
	grep -q 'VOODOO_EXT' "$P/70-stick-portable.sh" && grep -q 'com.alexandred.VoodooI2C ' "$P/70-stick-portable.sh" \
		|| { echo "il passo 70 di questa versione non ha la riga di kcbuild attesa"; exit 4; }
fi
export WORK=$M DEB=local DEBDIR=$M/deb KDK_DIR=$W/kdk M27_KEXT_LINUX=1 SDK=$W/sdk/MacOSX.sdk \
	LOADER_EFI=$W/BOOTX64.EFI VOODOO_EXT=$VI ANATHEMA_MEDIA=$AM M27_LAPTOP=1
(cd "$P" && ./70-stick-portable.sh)
cp "$M/stick/kcbuild.log" /work/kcbuild-e5.log
awk '{print $1, $2, $3}' "$M/stick/xkc_raw.bin.map" > /work/mappa-e5.txt
n=$(stat -c %s "$M/stick/xkc.bin")
echo "collezione: $n byte ($((n / 1048576)) MB)"
for b in net.summyt.anathema.acpi net.summyt.anathema.ps2 net.summyt.anathema.platform net.summyt.anathema.i2chid \
	net.summyt.anathema.amdgpio com.apple.driver.usb.IOUSBHostHIDDevice com.apple.iokit.IOHIDEventDriver $VOODOO_I2C_ROOTS; do
	grep -q "^$b " /work/mappa-e5.txt && echo "   nella collezione: $b" || echo "   NON nella collezione: $b"
done
echo "argomenti di avvio: $(mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt -)"
python3 -I -c 'import sys
n = int(sys.argv[1]); fine = 0x2000000 + n
print("in memoria: collezione 0x2000000-%#x, %s l area dei registri 0x6000000 di %.1f MB" % (
    fine, "SOTTO" if fine <= 0x6000000 else "OLTRE", abs(0x6000000 - fine) / 2**20))' "$n"

log "KDK di 27: kext e personalità che riguardano l'input del Latitude, librerie dei kext extra (solo nomi)"
python3 -I /e5/kdk-input.py "$KL/Extensions" "$VP" "$M/stick/ext_ana" > /work/kdk-input.txt 2>&1 || echo "kdk-input.py: errore (vedi il file)"
wc -l < /work/kdk-input.txt

log "collegamento di prova (la collezione si butta): driver di Anathema + VoodooI2C, VoodooI2CHID, VoodooPS2Controller"
S=$M/stick
python3 -I "$P/gen_kext_overrides.py" "$W/ext_ovr" "$KL/Extensions" "$KL/Extensions" CoreAnalyticsFamily >/dev/null
set +e
python3 tools/kcbuild.py --kernel "$KL/Kernels/kernel" --ext "$S/ext_ana" --ext "$VP" --ext "$KL/Extensions" \
	--override com.apple.iokit.CoreAnalyticsFamily="$W/ext_ovr/CoreAnalyticsFamily.kext" \
	--strip com.apple.security.AppleImage4:AppleSecurityExtension --strip com.apple.kext.CoreTrust:AppleSecurityExtension \
	--drop-lib com.apple.driver.AppleEFINVRAM --drop-lib com.apple.driver.AppleBusPowerController \
	--undefer com.apple.driver.usb.IOUSBHostHIDDevice --undefer com.apple.iokit.IOHIDEventDriver \
	--codeless com.apple.driver.AppleMobileFileIntegrity --base 0xffffff8002000000 --out "$W/xkc_prova.bin" \
	$(cat tools/kc-roots.txt) com.apple.iokit.IOACPIFamily net.summyt.anathema.acpi net.summyt.anathema.ps2 \
	net.summyt.anathema.platform net.summyt.anathema.i2chid $VOODOO_I2C_ROOTS $VOODOO_PS2_ROOTS > /work/kcbuild-voodoo.log 2>&1
rc=$?
set -e
echo "kcbuild di prova: uscita $rc"
for b in $VOODOO_I2C_ROOTS $VOODOO_PS2_ROOTS; do
	grep -q "^$b " "$W/xkc_prova.bin.map" 2>/dev/null && echo "   collegato: $b" || echo "   NON collegato: $b"
done
rm -f "$W/xkc_prova.bin"
[ -f /work/m27/stick/stick.img.originale ] || cp /work/m27/stick/stick.img /work/m27/stick/stick.img.originale
# argomenti di avvio in più per macOS
if [ -n "${HML_XARGS:-}" ]; then
	cur=$(mcopy -n -i "$S/stick.img" ::/anathema/xargs.txt -)
	printf '%s %s' "$cur" "$HML_XARGS" > "$W/xargs.txt"
	mcopy -o -i "$S/stick.img" "$W/xargs.txt" ::/anathema/xargs.txt
	echo "xargs.txt: $(mcopy -n -i "$S/stick.img" ::/anathema/xargs.txt -)"
fi
cp "$S/stick.img" /work/m27/stick/stick.img
log "fatto: chiavetta con i driver per portatili in /work/m27/stick/stick.img"
