#!/bin/bash
# E3 (sessione E, Latitude 5285): copia di tools/ricerca-amd/chiavetta-amd.sh adattata alla rete via USB. Rifà solo la
# chiavetta di Anathema (passo 70-stick: caricatore, kernel e collezione dei driver) per una copia già costruita, con la
# rete accesa. Il sistema (il disco con macOS 27) non cambia. Si esegue come root in alpine:3.25, con:
#   /hml   rootfs-overlay/usr/local/lib/hackmate-live/anathema (le nostre patch al codice ufficiale)
#   /e3    tools/ricerca-latitude/e3
#   /work/m27  la copia aperta (costruisci-in-alpine.sh importa): stick/stick.img e target_uuid
# Variabili:
#   LICENZE_APPLE=AGREE  si scaricano il KDK di macOS 27.3 e le intestazioni del kernel dall'SDK di Apple
#   HML_RETE_USB         elenco di interruttori di Anathema, per esempio "M27_NET=1 M27_NET_URE=1 M27_NET_AXEN=1"
#                        (vuoto: collezione rifatta senza rete, prova di controllo)
#   HML_XARGS            argomenti di avvio in più
# Risultato: /work/m27/stick/stick.img sostituita (la vecchia resta in stick.img.originale), /work/kcbuild-e3.log,
# /work/mappa-e3.txt (bundle id, indirizzo, grandezza) e /work/kdk-rete-usb.txt (personalità USB dei driver di rete
# di macOS 27: solo nomi e numeri).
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
cp "$AM" /work/anathema-media   # per apfs-edit nei passi dopo (il servizio di prova nel disco)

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

log "passo 70 con la rete: ${HML_RETE_USB:-nessuna}"
M=$W/m27
mkdir -p "$M/deb"
cp /work/m27/target_uuid "$M/target_uuid"
mcopy -n -i /work/m27/stick/stick.img ::/EFI/BOOT/BOOTX64.EFI "$W/BOOTX64.EFI"
P=tools/m27/r273/pipeline
for v in ${HML_RETE_USB:-}; do
	case $v in M27_NET*=[01]) export "$v"; echo "  $v" ;; *) echo "interruttore non ammesso: $v"; exit 4 ;; esac
done
export WORK=$M DEB=local DEBDIR=$M/deb KDK_DIR=$W/kdk M27_KEXT_LINUX=1 SDK=$W/sdk/MacOSX.sdk \
	LOADER_EFI=$W/BOOTX64.EFI ANATHEMA_MEDIA=$AM
(cd "$P" && ./70-stick-portable.sh)
cp "$M/stick/kcbuild.log" /work/kcbuild-e3.log
awk '{print $1, $2, $3}' "$M/stick/xkc_raw.bin.map" > /work/mappa-e3.txt
n=$(stat -c %s "$M/stick/xkc.bin")
echo "collezione: $n byte ($((n / 1048576)) MB), kext: $(wc -l < /work/mappa-e3.txt)"

log "personalità USB dei driver di rete di macOS 27 (KDK $K27)"
EXT=$(find "$W/kdk/k_$K27/kdk_files" -maxdepth 4 -type d -name Extensions -path '*System/Library/Extensions' | head -1)
echo "cartella: ${EXT#$W/kdk/}"
python3 -I /e3/rete-usb.py kdk "$EXT" /work/mappa-e3.txt > /work/kdk-rete-usb.txt
echo "  $(tail -1 /work/kdk-rete-usb.txt)"
echo "  kext di rete e USB nella collezione:"
grep -iE 'network|ethernet|cdc|ncm|ecm|realtek|asix|axen|usb' /work/mappa-e3.txt | awk '{print "   ", $1}'

# argomenti di avvio in più per macOS
if [ -n "${HML_XARGS:-}" ]; then
	cur=$(mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt -)
	printf '%s %s' "$cur" "$HML_XARGS" > "$W/xargs.txt"
	mcopy -o -i "$M/stick/stick.img" "$W/xargs.txt" ::/anathema/xargs.txt
	echo "xargs.txt: $(mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt -)"
fi
[ -f /work/m27/stick/stick.img.originale ] || cp /work/m27/stick/stick.img /work/m27/stick/stick.img.originale
cp "$M/stick/stick.img" /work/m27/stick/stick.img
log "fatto: chiavetta con la rete in /work/m27/stick/stick.img"
