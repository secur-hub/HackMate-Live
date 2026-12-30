#!/bin/bash
# La collezione di prova: i driver della copia personale più NVClean e AnathemaMetalNub. Si esegue come root in alpine:3.25:
#   /hml       rootfs-overlay/usr/local/lib/hackmate-live/anathema    /pc-1660   questa cartella    /ricerca  tools/ricerca-igpu
#   /work/m27  la copia aperta (costruisci-in-alpine.sh importa)       /work/nv/ext  i due .kext di nvclean.sh
# Variabili: ANATHEMA_REV, LICENZE_APPLE=AGREE (si scaricano il KDK di macOS 27.3 e le intestazioni del kernel dell'SDK).
# La copia non cambia. Risultato: /work/nvidia/{xkc-nvclean.bin,collezione.json}, /work/kcbuild-nvidia.log e mappa-nvidia.txt.
# Stesso metodo di tools/ricerca-amd/chiavetta-amd.sh, provato sul PC B85 con la RX 570 e nel simulatore.
set -euo pipefail
REV=${ANATHEMA_REV:?}; [ "${LICENZE_APPLE:-}" = AGREE ] || { echo "serve LICENZE_APPLE=AGREE"; exit 3; }
W=/work/kcn; M=$W/m27; mkdir -p "$W" "$M/deb" /work/nvidia
log() { echo "=== [$(date +%H:%M:%S)] $*"; }
[ -f /work/nv/ext/NVClean.kext/Contents/MacOS/NVClean ] || { echo "manca NVClean"; exit 2; }
log "pacchetti e strumenti"
apk add -q --no-cache bash coreutils util-linux findutils grep sed gawk python3 gcc clang lld llvm git make zstd xz tar mtools dosfstools curl \
	musl-dev openssl-dev pkgconf rustup file >/dev/null
git init -q "$W/src"; cd "$W/src"; git remote add origin https://github.com/summythq/anathema; git fetch -q --depth 1 origin "$REV"; git checkout -q FETCH_HEAD
sh /hml/sottomodulo.sh "$W/src" pulito
for pt in /hml/patches/"${REV:0:7}"/*.patch; do git apply "$pt"; done
rustup-init -y --profile minimal --default-toolchain none >/dev/null; . "$HOME/.cargo/env"; rustup toolchain install >/dev/null
cargo build -q --release --locked -p anathema-media -p anathema-kc
AM=$W/src/target/release/anathema-media
log "da Apple: intestazioni del kernel (SDK) e KDK di macOS 27.3"
python3 -I tools/m27/kext/fetch_kernel_headers.py --accept-license --dest "$W/sdk"
K27=$(sed -n 's/^M27_KDK_BUILD=//p' tools/m27/r273/pipeline/builds.conf)
for t in 1 2 3; do "$AM" kdk fetch "$K27" --out "$W/kdk" | tail -1 && break; rm -f "$W/kdk"/*.dmg; [ $t -lt 3 ]; sleep 30; done
dmg=$(ls "$W/kdk"/*"_$K27.dmg"); echo "KDK: $(stat -c %s "$dmg") byte"
"$AM" kdk extract "$dmg" "$W/kdk/k_$K27/kdk_files" | tail -1; rm -f "$dmg"

log "passo 70"
ORIG=/work/m27/stick/stick.img; export MTOOLS_SKIP_CHECK=1
UUID=$(head -n1 /work/m27/target_uuid | tr -d '[:space:]'); echo "$UUID" >"$M/target_uuid"
mcopy -n -i "$ORIG" ::/EFI/BOOT/BOOTX64.EFI "$W/BOOTX64.EFI"; mcopy -n -i "$ORIG" ::/anathema/xkc.bin "$W/installata.bin"
# la lista dei programmi di sistema è legata a questa copia: si prende dalla sua collezione, com'è
python3 -I /ricerca/collezione-anathema.py lista "$W/installata.bin" "$M/trustcache.bin"
"$AM" trust-cache-info "$M/trustcache.bin" --uuid "$UUID"
bash /pc-1660/passo70-nvidia.sh "$W/src"
export WORK=$M DEB=local DEBDIR=$M/deb KDK_DIR=$W/kdk M27_KEXT_LINUX=1 SDK=$W/sdk/MacOSX.sdk LOADER_EFI=$W/BOOTX64.EFI NVIDIA_EXT=/work/nv/ext ANATHEMA_MEDIA=$AM
(cd tools/m27/r273/pipeline && ./70-stick-portable.sh)
cp "$M/stick/kcbuild.log" /work/kcbuild-nvidia.log; awk '{print $1, $2, $3}' "$M/stick/xkc_raw.bin.map" >/work/mappa-nvidia.txt

log "controlli"
for k in nvclean metalnub accel; do grep -q "^net.summyt.anathema.$k " /work/mappa-nvidia.txt || { echo "nella collezione manca $k"; exit 7; }; done
python3 -I /ricerca/collezione-anathema.py confronta "$W/installata.bin" "$M/stick/xkc.bin"
python3 -I /ricerca/collezione-anathema.py lista "$M/stick/xkc.bin" "$W/lista-nuova.bin" >/dev/null; cmp "$W/lista-nuova.bin" "$M/trustcache.bin"
# il resto del caricatore resta quello della copia: deve essere lo stesso con cui la collezione è stata fatta
for f in xkernel xcp.bin xcp2.bin xcp3.bin xmark.bin; do
	[ "$(mcopy -n -i "$ORIG" ::/anathema/$f - | sha256sum)" = "$(mcopy -n -i "$M/stick/stick.img" ::/anathema/$f - | sha256sum)" ] || { echo "$f diverso da quello della copia"; exit 7; }; done
! grep -A200 '^UNRESOLVED' /work/kcbuild-nvidia.log | grep "net\.summyt\." || { echo "simboli aperti nei nostri kext"; exit 7; }
# con la RX 570 ancora nello slot: nessun driver di Anathema la deve prendere
python3 -I /pc-1660/chi_prende.py "$M/stick/xkc.bin"
# la stessa correzione dell'attesa della grafica che riceve la collezione stabile quando si scrive il disco
python3 -I /hml/attesa_grafica.py immagine metti "$M/stick/stick.img"
mcopy -o -n -i "$M/stick/stick.img" ::/anathema/xkc.bin /work/nvidia/xkc-nvclean.bin
n=$(stat -c %s /work/nvidia/xkc-nvclean.bin)
[ $((0x2000000 + n)) -le $((0x6000000)) ] || { echo "collezione troppo grande: $n byte"; exit 7; }
python3 -I /pc-1660/manifesto.py collezione /work/nvidia/xkc-nvclean.bin "$REV" "$UUID" >/work/nvidia/collezione.json
log "fatto: $n byte"
