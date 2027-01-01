#!/bin/bash
# E4 (audio del Latitude 5285). Copia adattata di tools/ricerca-amd/chiavetta-amd.sh: rifà solo la chiavetta di
# Anathema (passo 70-stick-portable: caricatore, kernel e collezione dei driver) per una copia già costruita, con
# l'audio scelto. Il sistema (il disco con macOS 27) non cambia. Prima fa le prove di collegamento (kc-audio.sh).
# Si esegue come root in alpine:3.25, con:
#   /hml       rootfs-overlay/usr/local/lib/hackmate-live/anathema (le nostre patch al codice ufficiale)
#   /e4        tools/ricerca-latitude/e4
#   /work/m27  la copia aperta (costruisci-in-alpine.sh importa): stick/stick.img e target_uuid
#   /work/terzi  i kext di terze parti già scaricati e controllati con sha256 (dal workflow)
# Variabili:
#   LICENZE_APPLE=AGREE  si scaricano il KDK di macOS 27.3 e le intestazioni del kernel dall'SDK di Apple
#   HML_HDA=1            AnathemaHDA di Anathema nella collezione (M27_HDA=1 del passo 70)
#   HML_TERZI_RADICI     bundle id di kext di terze parti (da /work/terzi) da mettere nella collezione, con IOAudioFamily
#                        corretta come per AnathemaHDA (entitlement di IOAudioEngineUserClient)
#   HML_XARGS            argomenti di avvio in più
# Risultato: /work/m27/stick/stick.img sostituita (la vecchia resta in stick.img.originale), /work/kcbuild-e4.log,
# /work/mappa-e4.txt (bundle id, indirizzo, grandezza), /work/kc-audio/ (registri dei gruppi): solo testo.
set -euo pipefail
REV=${ANATHEMA_REV:?serve ANATHEMA_REV}
[ "${LICENZE_APPLE:-}" = AGREE ] || { echo "serve LICENZE_APPLE=AGREE"; exit 3; }
W=/work/kce4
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

log "AnathemaHDA: cosa ne fa il codice dei codec (azalia) di un codec registrato (test/run.sh, solo l'ALC1220 di Anathema)"
bash tools/m27/kext/AnathemaHDA/test/run.sh 2>&1 | tail -3 || true

log "prove di collegamento dei driver audio di terze parti"
mkdir -p /work/terzi
sh /e4/kc-audio.sh "$W/src" "$W/kdk/k_$K27/kdk_files" /work/terzi /work/kc-audio 2>&1 | tee /work/kc-audio.txt | cut -c1-400

log "passo 70 (HDA=${HML_HDA:-0}, terzi: ${HML_TERZI_RADICI:-nessuno})"
M=$W/m27
rm -rf "$M"; mkdir -p "$M/deb"
cp /work/m27/target_uuid "$M/target_uuid"
mcopy -n -i /work/m27/stick/stick.img ::/EFI/BOOT/BOOTX64.EFI "$W/BOOTX64.EFI"
P=tools/m27/r273/pipeline
TERZI_EXT=$W/terzi-scelti
rm -rf "$TERZI_EXT"; mkdir -p "$TERZI_EXT"
if [ -n "${HML_TERZI_RADICI:-}" ]; then
	for x in /work/terzi/*.kext; do
		b=$(python3 -I -c 'import plistlib,sys; print(plistlib.load(open(sys.argv[1],"rb"))["CFBundleIdentifier"])' "$x/Contents/Info.plist")
		case " $HML_TERZI_RADICI " in *" $b "*) cp -R "$x" "$TERZI_EXT/" ;; esac
	done
	echo "kext di terze parti nella collezione: $(ls "$TERZI_EXT" | tr '\n' ' ')"
	# la riga di kcbuild del passo 70: una cartella in più, le radici e IOAudioFamily corretta (se M27_HDA non la mette già).
	# IOAudioFamily va anche fra le radici: IOAudioHDA non la chiede in OSBundleLibraries e la aspetta in memoria (run
	# 51279079500: «waiting for macOS IOAudioFamily» per 25 minuti, la richiesta di caricarla fallisce sotto Anathema)
	OVR='--override com.apple.iokit.IOAudioFamily=$S/ext_ovr/IOAudioFamily.kext'
	[ "${HML_HDA:-0}" = 1 ] && OVR=
	sed -i -e 's|--ext "$S/ext_ana" --ext "$KDK273/Extensions"|--ext "$S/ext_ana" --ext "$TERZI_EXT" --ext "$KDK273/Extensions"|' \
		-e "s|com.apple.AppleGraphicsDeviceControl net.summyt.anathema.accel|com.apple.AppleGraphicsDeviceControl com.apple.iokit.IOAudioFamily $HML_TERZI_RADICI net.summyt.anathema.accel|" \
		-e "s|\$NET_OVR \\\\|\$NET_OVR $OVR \\\\|" \
		"$P/70-stick-portable.sh"
	grep -q 'TERZI_EXT' "$P/70-stick-portable.sh" && grep -q "$(echo "$HML_TERZI_RADICI" | awk '{print $1}')" "$P/70-stick-portable.sh" \
		|| { echo "il passo 70 di questa versione non ha la riga di kcbuild attesa"; exit 4; }
	[ -z "$OVR" ] || grep -q 'IOAudioFamily=$S/ext_ovr' "$P/70-stick-portable.sh" || { echo "override di IOAudioFamily non messo"; exit 4; }
fi
export WORK=$M DEB=local DEBDIR=$M/deb KDK_DIR=$W/kdk M27_KEXT_LINUX=1 SDK=$W/sdk/MacOSX.sdk \
	LOADER_EFI=$W/BOOTX64.EFI ANATHEMA_MEDIA=$AM TERZI_EXT=$TERZI_EXT
[ "${HML_HDA:-0}" = 1 ] && export M27_HDA=1
(cd "$P" && ./70-stick-portable.sh)
cp "$M/stick/kcbuild.log" /work/kcbuild-e4.log
awk '{print $1, $2, $3}' "$M/stick/xkc_raw.bin.map" > /work/mappa-e4.txt
n=$(stat -c %s "$M/stick/xkc.bin")
echo "collezione: $n byte ($((n / 1048576)) MB); kext audio nella mappa:"
grep -i -E 'audio|hda|lilu|alc' /work/mappa-e4.txt | sed 's/^/   /' || true
echo "simboli non risolti nella collezione della chiavetta:"
grep -A60 '^UNRESOLVED' /work/kcbuild-e4.log | cut -c1-300 | sed 's/^/   /' || echo "   nessuno"
[ -f "$M/stick/AnathemaHDA_build.log" ] && { echo "costruzione di AnathemaHDA (ultime righe):"; tail -5 "$M/stick/AnathemaHDA_build.log"; } || true
# argomenti di avvio in più per macOS
if [ -n "${HML_XARGS:-}" ]; then
	cur=$(mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt -)
	printf '%s %s' "$cur" "$HML_XARGS" > "$W/xargs.txt"
	mcopy -o -i "$M/stick/stick.img" "$W/xargs.txt" ::/anathema/xargs.txt
fi
echo "xargs.txt: $(mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt -)"
[ -f /work/m27/stick/stick.img.originale ] || cp /work/m27/stick/stick.img /work/m27/stick/stick.img.originale
cp "$M/stick/stick.img" /work/m27/stick/stick.img
log "fatto: chiavetta in /work/m27/stick/stick.img"
