#!/bin/bash
# G2 (tastiera e touchpad dei portatili nell'Anathema nuovo): copia adattata di tools/ricerca-latitude/e5/chiavetta-e5.sh.
# Rifà solo la chiavetta di Anathema (passo 70-stick: caricatore, kernel e collezione dei driver) per la copia beta1
# già costruita, ma con i driver d'input del loro main (NUOVO_REV, d7a1104): AnathemaI2CHID, AnathemaPS2,
# AnathemaAMDGPIO e kext/shared (input_watch.h), compilati dai sorgenti con LLVM come fa il passo 70.
# Il passo 70 della beta1 viene ritoccato (solo nella copia di lavoro) perché si comporti come quello del main
# (c71f7212): i tre driver d'input entrano senza AnathemaPlatform e senza anacpi_events=1, cioè come con il main senza
# M27_LAPTOP. Il sistema (il disco con macOS 27) non cambia.
# Si esegue come root in alpine:3.25, con:
#   /hml          rootfs-overlay/usr/local/lib/hackmate-live/anathema (le nostre patch al codice ufficiale)
#   /work/m27     la copia aperta (costruisci-in-alpine.sh importa): stick/stick.img e target_uuid
# Variabili:
#   ANATHEMA_REV         la versione della copia (beta1)
#   NUOVO_REV            da dove prendere i driver d'input (main d7a1104)
#   LICENZE_APPLE=AGREE  si scaricano il KDK di macOS 27 e le intestazioni del kernel dall'SDK di Apple
#   HML_XARGS            argomenti di avvio in più
# Risultato: /work/m27/stick/stick.img sostituita, /work/kcbuild-g2.log, /work/mappa-g2.txt, /work/test-g2.txt.
set -euo pipefail
REV=${ANATHEMA_REV:?serve ANATHEMA_REV}
NUOVO=${NUOVO_REV:?serve NUOVO_REV}
[ "${LICENZE_APPLE:-}" = AGREE ] || { echo "serve LICENZE_APPLE=AGREE"; exit 3; }
W=/work/kcg2
log() { echo "=== [$(date +%H:%M:%S)] $*"; }
mkdir -p "$W"

log "pacchetti"
apk add -q --no-cache bash coreutils util-linux findutils grep sed gawk python3 gcc g++ clang lld llvm git make \
	zstd xz tar mtools dosfstools curl musl-dev openssl-dev pkgconf rustup file >/dev/null

log "Anathema $REV (copia) e driver d'input da $NUOVO"
if [ ! -d "$W/src/.git" ]; then
	git init -q "$W/src"
	git -C "$W/src" remote add origin https://github.com/summythq/anathema
fi
git -C "$W/src" fetch -q --depth 1 origin "$NUOVO"
NUOVO_SHA=$(git -C "$W/src" rev-parse FETCH_HEAD)
git -C "$W/src" fetch -q --depth 1 origin "$REV"
git -C "$W/src" -c advice.detachedHead=false checkout -q -f FETCH_HEAD
for pt in /hml/patches/"${REV:0:7}"/*.patch; do
	[ -f "$pt" ] || continue
	git -C "$W/src" apply "$pt" && echo "patch: $(basename "$pt")"
done
K=tools/m27/kext
git -C "$W/src" checkout "$NUOVO_SHA" -- $K/AnathemaI2CHID $K/AnathemaPS2 $K/AnathemaAMDGPIO $K/shared
echo "driver d'input presi da $NUOVO_SHA"
grep -A12 'Intel ACPI' "$W/src/$K/AnathemaI2CHID/Info.plist" | grep -o 'INT34[0-9A-F]*' | tr '\n' ' '; echo
cd "$W/src"

log "prove unitarie dei driver d'input del main (come la loro CI, c71f7212)"
: > /work/test-g2.txt
for t in AnathemaI2CHID/test.cpp AnathemaPS2/test.cpp AnathemaAMDGPIO/test.cpp; do
	[ -f "$K/$t" ] || { echo "$t: non c'è" | tee -a /work/test-g2.txt; continue; }
	if (cd $K && clang++ -std=gnu++17 -Wall -Werror "$t" -o "$W/input-test" && "$W/input-test") >> /work/test-g2.txt 2>&1; then
		echo "$t: riuscita" | tee -a /work/test-g2.txt
	else
		echo "$t: FALLITA" | tee -a /work/test-g2.txt
	fi
done

log "passo 70 della beta1 ritoccato come quello del main (driver d'input senza AnathemaPlatform)"
P=tools/m27/r273/pipeline
F=$P/70-stick-portable.sh
# kext/shared accanto alle copie dei kext, come c09019c3 (i driver nuovi includono ../shared/input_watch.h)
sed -i 's|^  rm -rf "$src"; cp -R "$M27T/kext/$1" "$src"$|&; cp -R "$M27T/kext/shared" "$S/"|' "$F"
# M27_LAPTOP=1 qui vuol dire solo «driver d'input», come M27_INPUT=1 (predefinito) nel main
sed -i -e 's|for k in AnathemaPS2 AnathemaPlatform AnathemaI2CHID AnathemaAMDGPIO; do|for k in AnathemaPS2 AnathemaI2CHID AnathemaAMDGPIO; do|' \
	-e 's|LAPTOP_ROOTS="net.summyt.anathema.ps2 net.summyt.anathema.platform net.summyt.anathema.i2chid net.summyt.anathema.amdgpio"; LAPTOP_ARGS=" anacpi_events=1"|LAPTOP_ROOTS="net.summyt.anathema.ps2 net.summyt.anathema.i2chid net.summyt.anathema.amdgpio"; LAPTOP_ARGS=|' "$F"
grep -q 'cp -R "$M27T/kext/shared" "$S/"' "$F" && grep -q 'for k in AnathemaPS2 AnathemaI2CHID AnathemaAMDGPIO; do' "$F" \
	&& grep -q 'LAPTOP_ARGS=$' "$F" || { echo "il passo 70 di questa versione non ha le righe attese"; exit 4; }

log "Rust"
command -v cargo >/dev/null || { rustup-init -y --profile minimal --default-toolchain none >/dev/null; }
. "$HOME/.cargo/env"
rustup toolchain install >/dev/null
cargo build -q --release --locked -p anathema-media -p anathema-kc
AM=$W/src/target/release/anathema-media

log "intestazioni del kernel (SDK di Apple)"
[ -d "$W/sdk/MacOSX.sdk" ] || python3 -I tools/m27/kext/fetch_kernel_headers.py --accept-license --dest "$W/sdk"

K27=$(sed -n 's/^M27_KDK_BUILD=//p' $P/builds.conf)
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

log "passo 70"
M=$W/m27
mkdir -p "$M/deb"
cp /work/m27/target_uuid "$M/target_uuid"
mcopy -n -i /work/m27/stick/stick.img ::/EFI/BOOT/BOOTX64.EFI "$W/BOOTX64.EFI"
export WORK=$M DEB=local DEBDIR=$M/deb KDK_DIR=$W/kdk M27_KEXT_LINUX=1 SDK=$W/sdk/MacOSX.sdk \
	LOADER_EFI=$W/BOOTX64.EFI ANATHEMA_MEDIA=$AM M27_LAPTOP=1
(cd "$P" && ./70-stick-portable.sh)
S=$M/stick
cp "$S/kcbuild.log" /work/kcbuild-g2.log
awk '{print $1, $2, $3}' "$S/xkc_raw.bin.map" > /work/mappa-g2.txt
n=$(stat -c %s "$S/xkc.bin")
echo "collezione: $n byte ($((n / 1048576)) MB)"
for b in net.summyt.anathema.acpi net.summyt.anathema.ps2 net.summyt.anathema.i2chid net.summyt.anathema.amdgpio \
	net.summyt.anathema.platform com.apple.driver.usb.IOUSBHostHIDDevice com.apple.iokit.IOHIDEventDriver; do
	grep -q "^$b " /work/mappa-g2.txt && echo "   nella collezione: $b" || echo "   NON nella collezione: $b"
done
echo "simboli non risolti:"; grep -A20 '^UNRESOLVED' /work/kcbuild-g2.log | head -20 || echo "   (nessuno)"
python3 -I -c 'import sys
n = int(sys.argv[1]); fine = 0x2000000 + n
print("in memoria: collezione 0x2000000-%#x, %s l area dei registri 0x6000000 di %.1f MB" % (
    fine, "SOTTO" if fine <= 0x6000000 else "OLTRE", abs(0x6000000 - fine) / 2**20))' "$n"
# argomenti di avvio in più per macOS
if [ -n "${HML_XARGS:-}" ]; then
	cur=$(mcopy -n -i "$S/stick.img" ::/anathema/xargs.txt -)
	printf '%s %s' "$cur" "$HML_XARGS" > "$W/xargs.txt"
	mcopy -o -i "$S/stick.img" "$W/xargs.txt" ::/anathema/xargs.txt
fi
echo "xargs.txt: $(mcopy -n -i "$S/stick.img" ::/anathema/xargs.txt -)"
[ -f /work/m27/stick/stick.img.originale ] || cp /work/m27/stick/stick.img /work/m27/stick/stick.img.originale
cp "$S/stick.img" /work/m27/stick/stick.img
log "fatto: chiavetta con i driver d'input del main in /work/m27/stick/stick.img"
