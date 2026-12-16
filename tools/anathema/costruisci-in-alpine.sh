#!/bin/bash
# Costruisce Anathema (macOS 27 sui PC, progetto di ricerca: https://github.com/summythq/anathema)
# dentro Alpine Linux, lo stesso sistema su cui si basa HackMate-Live. Serve a dimostrare, prima di
# portarla nella live, che l'intera strada funziona senza Ubuntu, senza Arch e senza un Mac.
#
#   costruisci-in-alpine.sh strumenti   compila gli strumenti di Anathema (nessun file Apple)
#   costruisci-in-alpine.sh completa    in più scarica da Apple macOS 27.3 beta e le intestazioni
#                                       dell'SDK, costruisce il sistema, la chiavetta e lo avvia in QEMU
#
# Gira come root in un contenitore Alpine 3.25 con /work montato (almeno 100 GB per "completa").
# Variabili:
#   ANATHEMA_REV      commit del codice ufficiale (obbligatoria: la versione è sempre fissata)
#   LICENZE_APPLE     deve valere AGREE per "completa": vuol dire che chi ha avviato la prova ha letto
#                     e accettato la licenza di macOS 27.3 beta e quella dell'SDK di macOS
#   BOOT_SECS         quanto lasciare acceso QEMU nella prova di avvio (predefinito 900)
#
# Nulla di Apple esce da /work: i registri in /work/logs sono solo testo prodotto dagli script.
set -euo pipefail

FASE=${1:-strumenti}
W=/work
SRC=$W/src
T=$W/strumenti
LOGS=$W/logs
: "${ANATHEMA_REV:?serve ANATHEMA_REV (commit fissato del codice ufficiale)}"
mkdir -p "$T/bin" "$T/lib" "$LOGS"

log() { printf '\n=== [%s] %s\n' "$(date -u +%H:%M:%S)" "$*"; }
passo() {  # passo NOME comando...: esegue, registra durata ed esito in $LOGS/riepilogo.txt
	local nome=$1; shift
	local t0=$SECONDS rc=0
	log "$nome"
	"$@" >"$LOGS/$nome.log" 2>&1 || rc=$?
	tail -n 15 "$LOGS/$nome.log"
	printf '%-28s %s  %4d min\n' "$nome" "$([ $rc = 0 ] && echo OK || echo "ERRORE $rc")" $(((SECONDS - t0) / 60)) \
		| tee -a "$LOGS/riepilogo.txt"
	return $rc
}
spazio() { df -h "$W" | tail -1 | tee -a "$LOGS/spazio.txt"; }

# --------------------------------------------------------------------------- 1. pacchetti
log "Alpine $(cat /etc/alpine-release), $(nproc) processori, $(free -g | awk '/Mem:/{print $2}') GB di RAM"
passo pacchetti apk add --no-cache bash coreutils util-linux findutils grep sed gawk procps-ng \
	python3 gcc clang lld llvm git make zstd xz tar mtools dosfstools curl musl-dev openssl-dev pkgconf \
	e2fsprogs rustup file qemu-system-x86_64 qemu-img ovmf socat netpbm imagemagick
# la versione di Rust e il bersaglio UEFI li fissa il file rust-toolchain.toml del progetto
passo rust bash -c 'rustup-init -y --profile minimal --default-toolchain none && . "$HOME/.cargo/env" && cd '"$SRC"' && rustup toolchain install'
. "$HOME/.cargo/env"
log "$(cd "$SRC" && rustc --version) / $(clang --version | head -1)"

# --------------------------------------------------------------------------- 2. strumenti
cd "$SRC"
passo media-kextld cargo build --release --locked -p anathema-media -p anathema-kc
# /Brepro: niente data di creazione nell'intestazione PE, così il caricatore è identico a ogni costruzione
passo loader-uefi env RUSTFLAGS="-Clink-arg=/Brepro" cargo build --release --locked -p anathema-xboot --target x86_64-unknown-uefi
passo m27aot cargo build --release --locked --manifest-path tools/m27/aot/Cargo.toml
# Il Cargo.lock di m27src nel codice ufficiale è rimasto indietro rispetto alle dipendenze di anathema-media
# (aggiornamento automatico #80): con --locked la compilazione si ferma. Usiamo il nostro, che aggiunge solo
# le versioni già fissate nel Cargo.lock principale del progetto (vedi tools/anathema/README.md).
LOCK="$(cd "$(dirname "$0")" && pwd)/m27src-${ANATHEMA_REV:0:7}.Cargo.lock"
[ -f "$LOCK" ] && cp "$LOCK" tools/m27/r273/pipeline/portable/m27src/Cargo.lock
LZ_REV=$(sed -n 's/^LZ_REV=//p' tools/m27/r273/pipeline/05-src-portable.sh)
LZ_URL=$(sed -n 's/^LZ_URL=//p' tools/m27/r273/pipeline/05-src-portable.sh)
passo liblzraven bash -c "rm -rf $W/liblzraven && git clone -q $LZ_URL $W/liblzraven && \
	git -C $W/liblzraven -c advice.detachedHead=false checkout -q $LZ_REV && make -C $W/liblzraven CC=clang lib"
passo m27src bash -c "cd tools/m27/r273/pipeline/portable/m27src && \
	LZRAVEN_LIB_DIR=$W/liblzraven/build cargo build --release --locked"
passo libcxx bash -c "rm -rf $W/libcxx && bash tools/m27/aot/rt/sdkfree/fetch-libcxx.sh $W/libcxx"
passo runtime env M27AOT_LIBCXX_INC=$W/libcxx/v1 tools/m27/aot/target/release/m27aot --build-rt "$T/rt" --sdkfree

cp target/release/anathema-media target/release/anathema-kextld "$T/bin/"
cp tools/m27/aot/target/release/m27aot tools/m27/r273/pipeline/portable/m27src/target/release/m27src "$T/bin/"
cp target/x86_64-unknown-uefi/release/anathema-xboot.efi "$T/bin/BOOTX64.EFI"
cp "$W/liblzraven/build/liblzraven.a" "$T/lib/"
{
	echo "anathema $ANATHEMA_REV"
	echo "liblzraven $LZ_REV"
	echo "alpine $(cat /etc/alpine-release)"
	echo "$(rustc --version)"
	echo "$(clang --version | head -1)"
	(cd "$T" && find bin lib rt -type f | sort | xargs sha256sum)
} >"$T/VERSIONI.txt"
cat "$T/VERSIONI.txt"
spazio
[ "$FASE" = strumenti ] && { log "fatto: strumenti in $T"; exit 0; }

# --------------------------------------------------------------------------- 3. costruzione completa
[ "$FASE" = completa ] || { echo "fase sconosciuta: $FASE"; exit 2; }
[ "${LICENZE_APPLE:-}" = AGREE ] || { echo "per la prova completa chi la avvia deve accettare le licenze Apple (LICENZE_APPLE=AGREE)"; exit 3; }

M=$W/m27
mkdir -p "$M/tahoe" "$M/deb"
: >"$M/tahoe/.done"     # strada senza Tahoe (macOS 26): niente sostituti presi da Tahoe
OVMF_C=$(ls /usr/share/OVMF/OVMF_CODE*.fd /usr/share/ovmf/OVMF_CODE*.fd 2>/dev/null | head -1 || true)
OVMF_V=$(ls /usr/share/OVMF/OVMF_VARS*.fd /usr/share/ovmf/OVMF_VARS*.fd 2>/dev/null | head -1 || true)
cat >"$M/config.local.sh" <<EOF
export WORK=$M DEB=local DEBDIR=$M/deb KDK_DIR=$M/kdk
export M27_DMG=apple ACCEPT_APPLE_LICENSE=1
export ANATHEMA_MEDIA=$T/bin/anathema-media M27AOT=$T/bin/m27aot AOT_RT_OBJS=$T/rt
export LZRAVEN_LIB_DIR=$T/lib LOADER_EFI=$T/bin/BOOTX64.EFI
export M27_KEXT_LINUX=1 SDK=$M/sdk/MacOSX.sdk
export OVMF_CODE=$OVMF_C OVMF_VARS=$OVMF_V
EOF
cat "$M/config.local.sh"
export WORK=$M
. "$M/config.local.sh"
P=$SRC/tools/m27/r273/pipeline

passo sdk-intestazioni python3 -I "$SRC/tools/m27/kext/fetch_kernel_headers.py" --accept-license --dest "$M/sdk"
passo kdk bash -c 'dmg=$("$ANATHEMA_MEDIA" kdk fetch 26C5056a --out "$KDK_DIR") && \
	"$ANATHEMA_MEDIA" kdk extract "$dmg" "$KDK_DIR/k_26C5056a/kdk_files" && rm -f "$dmg"'
spazio
cd "$P"
passo 00-preflight ./00-preflight.sh || true          # solo informativo: segnala cosa manca
passo 05-src ./05-src-portable.sh;          rm -f "$M"/dl27/*.dmg "$M"/dl27/*.pkg; spazio
passo 20-exports ./20-exports-portable.sh;  spazio
passo 30-root ./30-root-portable.sh;        spazio
passo 40-aot ./40-aot-portable.sh;          spazio
passo 50-payload ./50-payload-portable.sh;  rm -rf "$M/root27"; spazio
passo 81-install ./81-install-host.sh
rm -f "$M"/deb/*.inst.img "$M"/deb/*.overlay.tar "$M"/deb/*.signed.tar; rm -rf "$M/payload"; spazio
passo 82-disk env DELETE_CONTAINER=1 ./82-disk-host.sh; spazio
passo 70-stick ./70-stick-portable.sh
passo 90-boot env SECS="${BOOT_SECS:-900}" ./90-boot.sh || true
# Risultato dell'avvio: quante schermate e il testo che il caricatore lascia sulla chiavetta (niente immagini).
{
	echo "schermate: $(ls "$M/shots/"*/ 2>/dev/null | wc -l)"
	ls -la "$M/shots/"*/ 2>/dev/null | tail -5
	for f in "$M"/deb/*.serial*.log "$M"/deb/*-boot.log; do [ -f "$f" ] && { echo "--- $f"; tail -n 80 "$f"; }; done
} >"$LOGS/avvio-esito.txt" 2>&1 || true
cat "$LOGS/avvio-esito.txt"
log "fine"
cat "$LOGS/riepilogo.txt"
