#!/bin/bash
# Copia adattata di tools/ricerca-amd/chiavetta-amd.sh (A7) per il Wi-Fi del Latitude 5285 (E1): rifà solo la chiavetta
# di Anathema (passo 70-stick-portable: caricatore, kernel e collezione dei driver) per una copia già costruita, con
# la rete di Anathema (M27_NET=1: IONetworkingFamily e AnathemaEM) e in più un kext di terze parti (itlwm). Il sistema
# (il disco con macOS 27) non cambia. Si esegue come root in alpine:3.25, con:
#   /hml          rootfs-overlay/usr/local/lib/hackmate-live/anathema (le nostre patch al codice ufficiale)
#   /work/m27     la copia aperta (costruisci-in-alpine.sh importa): stick/stick.img e target_uuid
#   /work/terzi   i kext di terze parti già scaricati e controllati (sha256) dal workflow
# Variabili:
#   LICENZE_APPLE=AGREE  si scaricano il KDK di macOS 27 e le intestazioni del kernel dall'SDK di Apple
#   HML_TERZI_RADICI     bundle id dei kext di terze parti da mettere nella collezione (vuota: prova di controllo)
#   HML_XARGS            argomenti di avvio in più
# Risultato: /work/m27/stick/stick.img sostituita (la vecchia resta in stick.img.originale), /work/kcbuild-e1.log e
# /work/mappa-e1.txt (bundle id, indirizzo, grandezza: solo testo).
set -euo pipefail
REV=${ANATHEMA_REV:?serve ANATHEMA_REV}
[ "${LICENZE_APPLE:-}" = AGREE ] || { echo "serve LICENZE_APPLE=AGREE"; exit 3; }
W=/work/kce1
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

log "intestazioni del kernel (SDK di Apple)"
[ -d "$W/sdk/MacOSX.sdk" ] || python3 -I tools/m27/kext/fetch_kernel_headers.py --accept-license --dest "$W/sdk"

K27=$(sed -n 's/^M27_KDK_BUILD=//p' tools/m27/r273/pipeline/builds.conf)
log "KDK di macOS 27.3 ($K27)"
for b in $K27; do
	if [ ! -d "$W/kdk/k_$b/kdk_files/System" ]; then
		for t in 1 2 3; do
			"$AM" kdk fetch "$b" --out "$W/kdk" | tail -1 && break
			echo "KDK $b: tentativo $t fallito"; rm -f "$W/kdk"/*"_$b.dmg"; sleep 30
		done
		dmg=$(ls "$W/kdk"/*"_$b.dmg")
		rm -rf "$W/kdk/k_$b/kdk_files"
		"$AM" kdk extract "$dmg" "$W/kdk/k_$b/kdk_files" | tail -1
		rm -f "$dmg"
	fi
done

RADICI=${HML_TERZI_RADICI:-}
if [ -n "$RADICI" ]; then
	echo "kext di terze parti: $(ls /work/terzi); radici: $RADICI"
else
	echo "nessun kext di terze parti (prova di controllo)"
fi

log "passo 70 (M27_NET=1) con i kext di terze parti"
M=$W/m27
mkdir -p "$M/deb"
cp /work/m27/target_uuid "$M/target_uuid"
mcopy -n -i /work/m27/stick/stick.img ::/EFI/BOOT/BOOTX64.EFI "$W/BOOTX64.EFI"
P=tools/m27/r273/pipeline
if [ -n "$RADICI" ]; then
	sed -i -e 's|--ext "$S/ext_ana" --ext "$KDK273/Extensions"|--ext "$S/ext_ana" --ext "$TERZI_EXT" --ext "$KDK273/Extensions"|' \
		-e "s|com.apple.AppleGraphicsDeviceControl net.summyt.anathema.accel|com.apple.AppleGraphicsDeviceControl $RADICI net.summyt.anathema.accel|" \
		"$P/70-stick-portable.sh"
	grep -q 'TERZI_EXT' "$P/70-stick-portable.sh" && grep -q "$(echo "$RADICI" | awk '{print $1}')" "$P/70-stick-portable.sh" \
		|| { echo "il passo 70 di questa versione non ha la riga di kcbuild attesa"; exit 4; }
fi
export WORK=$M DEB=local DEBDIR=$M/deb KDK_DIR=$W/kdk M27_KEXT_LINUX=1 SDK=$W/sdk/MacOSX.sdk \
	LOADER_EFI=$W/BOOTX64.EFI TERZI_EXT=/work/terzi ANATHEMA_MEDIA=$AM M27_NET=1
(cd "$P" && ./70-stick-portable.sh)
cp "$M/stick/kcbuild.log" /work/kcbuild-e1.log
awk '{print $1, $2, $3}' "$M/stick/xkc_raw.bin.map" > /work/mappa-e1.txt
n=$(stat -c %s "$M/stick/xkc.bin")
echo "collezione: $n byte ($((n / 1048576)) MB), fine in memoria $(printf '%#x' $((0x2000000 + n))) (area dei registri a 0x6000000)"
for b in $RADICI net.summyt.anathema.em com.apple.iokit.IONetworkingFamily; do
	grep "^$b " /work/mappa-e1.txt || echo "NON nella mappa: $b"
done
echo "simboli aperti:"; grep -A200 '^UNRESOLVED' /work/kcbuild-e1.log || echo "   nessuno"
# argomenti di avvio in più per macOS
if [ -n "${HML_XARGS:-}" ]; then
	cur=$(mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt -)
	printf '%s %s' "$cur" "$HML_XARGS" > "$W/xargs.txt"
	mcopy -o -i "$M/stick/stick.img" "$W/xargs.txt" ::/anathema/xargs.txt
	echo "xargs.txt: $(mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt -)"
fi
[ -f /work/m27/stick/stick.img.originale ] || cp /work/m27/stick/stick.img /work/m27/stick/stick.img.originale
cp "$M/stick/stick.img" /work/m27/stick/stick.img
log "fatto: chiavetta con la rete e i kext di terze parti in /work/m27/stick/stick.img"
