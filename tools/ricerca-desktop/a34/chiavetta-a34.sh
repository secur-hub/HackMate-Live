#!/bin/bash
# A34 (sessione A, PC fisso Skylake i7-6700K con chipset Z170/H170): copia di tools/ricerca-latitude/e3/chiavetta-e3.sh
# (E3, a sua volta da tools/ricerca-amd/chiavetta-amd.sh). Rifà solo la chiavetta di Anathema (passo 70-stick:
# caricatore, kernel e collezione dei driver) per una copia già costruita, con gli interruttori che servono a un PC fisso.
# Il sistema (il disco con macOS 27) non cambia. Si esegue come root in alpine:3.25, con:
#   /hml   rootfs-overlay/usr/local/lib/hackmate-live/anathema (le nostre patch al codice ufficiale)
#   /work/m27  la copia aperta (costruisci-in-alpine.sh importa): stick/stick.img e target_uuid
# Variabili:
#   LICENZE_APPLE=AGREE  si scaricano il KDK di macOS 27.3 e le intestazioni del kernel dall'SDK di Apple
#   HML_INTERRUTTORI     interruttori di Anathema, per esempio "M27_NET=1 M27_NET_ALC=1 M27_NET_RE=1 M27_HDA=1"
#                        (ammessi solo M27_NET*, M27_HDA e M27_CPUS con valore 0 o 1; vuoto: prova di controllo)
#   HML_XARGS            argomenti di avvio in più
# Risultato: /work/m27/stick/stick.img sostituita (la vecchia resta in stick.img.originale), /work/kcbuild-a34.log,
# /work/mappa-a34.txt (bundle id, indirizzo, grandezza), /work/xargs-a34.txt (argomenti di avvio della chiavetta).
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

log "passo 70 con: ${HML_INTERRUTTORI:-nessun interruttore}"
M=$W/m27
mkdir -p "$M/deb"
cp /work/m27/target_uuid "$M/target_uuid"
mcopy -n -i /work/m27/stick/stick.img ::/EFI/BOOT/BOOTX64.EFI "$W/BOOTX64.EFI"
P=tools/m27/r273/pipeline
for v in ${HML_INTERRUTTORI:-}; do
	case $v in M27_NET*=[01]|M27_HDA=[01]|M27_CPUS=[01]) export "$v"; echo "  $v" ;; *) echo "interruttore non ammesso: $v"; exit 4 ;; esac
done
export WORK=$M DEB=local DEBDIR=$M/deb KDK_DIR=$W/kdk M27_KEXT_LINUX=1 SDK=$W/sdk/MacOSX.sdk \
	LOADER_EFI=$W/BOOTX64.EFI ANATHEMA_MEDIA=$AM
(cd "$P" && ./70-stick-portable.sh)
cp "$M/stick/kcbuild.log" /work/kcbuild-a34.log
awk '{print $1, $2, $3}' "$M/stick/xkc_raw.bin.map" > /work/mappa-a34.txt
n=$(stat -c %s "$M/stick/xkc.bin")
echo "collezione: $n byte ($((n / 1048576)) MB), kext: $(wc -l < /work/mappa-a34.txt)"
echo "kext che interessano un PC fisso (USB, dischi, rete, audio, processore) nella collezione:"
grep -iE 'usb|xhci|ahci|nvme|storage|network|ethernet|anathema|hda|audio|cpu|acpi|smbus|lpc' /work/mappa-a34.txt | awk '{print "   ", $1}'

# argomenti di avvio in più per macOS
if [ -n "${HML_XARGS:-}" ]; then
	cur=$(mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt -)
	printf '%s %s' "$cur" "$HML_XARGS" > "$W/xargs.txt"
	mcopy -o -i "$M/stick/stick.img" "$W/xargs.txt" ::/anathema/xargs.txt
fi
mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt - > /work/xargs-a34.txt
echo "xargs.txt: $(cat /work/xargs-a34.txt)"
[ -f /work/m27/stick/stick.img.originale ] || cp /work/m27/stick/stick.img /work/m27/stick/stick.img.originale
cp "$M/stick/stick.img" /work/m27/stick/stick.img
log "fatto: chiavetta in /work/m27/stick/stick.img"
