#!/bin/bash
# Copia adattata di tools/ricerca-amd/chiavetta-amd.sh (E2, Bluetooth Intel): rifà solo la chiavetta di Anathema
# (passo 70-stick-portable: caricatore, kernel e collezione dei driver) per la copia personale già costruita, con dentro
# kext di terze parti (Lilu, BlueToolFixup, IntelBluetoothFirmware, IntelBTPatcher) e IOBluetoothFamily di macOS 27.
# Il sistema (il disco con macOS 27) non cambia. Si esegue come root in alpine:3.25, con:
#   /hml        rootfs-overlay/usr/local/lib/hackmate-live/anathema (le nostre patch al codice ufficiale)
#   /terzi      i kext di terze parti già scaricati e controllati (sha256) dal workflow
#   /work/m27   la copia aperta (costruisci-in-alpine.sh importa): stick/stick.img e target_uuid
# Variabili:
#   LICENZE_APPLE=AGREE  si scaricano il KDK di macOS 27 e le intestazioni del kernel dall'SDK di Apple
#   HML_BT_RADICI        bundle id da aggiungere alla collezione (vuota: nessuno, prova di controllo)
#   HML_XARGS            argomenti di avvio in più
# Risultato: /work/m27/stick/stick.img sostituita (la vecchia resta in stick.img.originale), /work/kcbuild-bt.log,
# /work/mappa-bt.txt (solo testo) e il kernel del KDK in /work/kernel-kdk (per metterlo sul disco, se chiesto).
set -euo pipefail
REV=${ANATHEMA_REV:?serve ANATHEMA_REV}
[ "${LICENZE_APPLE:-}" = AGREE ] || { echo "serve LICENZE_APPLE=AGREE"; exit 3; }
W=/work/kca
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

log "Rust"
command -v cargo >/dev/null || { rustup-init -y --profile minimal --default-toolchain none >/dev/null; }
. "$HOME/.cargo/env"
rustup toolchain install >/dev/null
cargo build -q --release --locked -p anathema-media -p anathema-kc
AM=$W/src/target/release/anathema-media
cp "$AM" /work/anathema-media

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
cp "$W/kdk/k_$K27/kdk_files/System/Library/Kernels/kernel" /work/kernel-kdk

RADICI=${HML_BT_RADICI:-}
rm -rf "$W/terzi" && mkdir -p "$W/terzi"
cp -R /terzi/. "$W/terzi/"
echo "kext di terze parti: $(ls "$W/terzi" | tr '\n' ' ')"
echo "radici in più: ${RADICI:-nessuna (controllo)}"

log "passo 70 con i kext del Bluetooth"
M=$W/m27
mkdir -p "$M/deb"
cp /work/m27/target_uuid "$M/target_uuid"
mcopy -n -i /work/m27/stick/stick.img ::/EFI/BOOT/BOOTX64.EFI "$W/BOOTX64.EFI"
P=tools/m27/r273/pipeline
if [ -n "$RADICI" ]; then
	sed -i -e 's|--ext "$S/ext_ana" --ext "$KDK273/Extensions"|--ext "$S/ext_ana" --ext "$BT_EXT" --ext "$KDK273/Extensions"|' \
		-e "s|com.apple.AppleGraphicsDeviceControl net.summyt.anathema.accel|com.apple.AppleGraphicsDeviceControl $RADICI net.summyt.anathema.accel|" \
		"$P/70-stick-portable.sh"
	grep -q 'BT_EXT' "$P/70-stick-portable.sh" && grep -q "$(echo "$RADICI" | awk '{print $1}')" "$P/70-stick-portable.sh" \
		|| { echo "il passo 70 di questa versione non ha la riga di kcbuild attesa"; exit 4; }
fi
export WORK=$M DEB=local DEBDIR=$M/deb KDK_DIR=$W/kdk M27_KEXT_LINUX=1 SDK=$W/sdk/MacOSX.sdk \
	LOADER_EFI=$W/BOOTX64.EFI BT_EXT=$W/terzi ANATHEMA_MEDIA=$AM
(cd "$P" && ./70-stick-portable.sh)
cp "$M/stick/kcbuild.log" /work/kcbuild-bt.log
awk '{print $1, $2, $3}' "$M/stick/xkc_raw.bin.map" > /work/mappa-bt.txt
n=$(stat -c %s "$M/stick/xkc.bin")
echo "collezione: $n byte ($((n / 1048576)) MB)"
for b in $RADICI; do grep -q "^$b " /work/mappa-bt.txt && echo "nella mappa: $b" || echo "NON nella mappa: $b"; done
grep -A60 '^UNRESOLVED' /work/kcbuild-bt.log || echo "nessun simbolo non risolto"
if [ -n "${HML_XARGS:-}" ]; then
	cur=$(mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt -)
	printf '%s %s' "$cur" "$HML_XARGS" > "$W/xargs.txt"
	mcopy -o -i "$M/stick/stick.img" "$W/xargs.txt" ::/anathema/xargs.txt
	echo "xargs.txt: $(mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt -)"
fi
[ -f /work/m27/stick/stick.img.originale ] || cp /work/m27/stick/stick.img /work/m27/stick/stick.img.originale
cp "$M/stick/stick.img" /work/m27/stick/stick.img
log "fatto: chiavetta con i kext del Bluetooth in /work/m27/stick/stick.img"
