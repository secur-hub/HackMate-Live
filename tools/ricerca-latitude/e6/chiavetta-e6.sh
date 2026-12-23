#!/bin/bash
# E6 (Latitude 5285: batteria, luminosità, tasti Fn, sensori). Copiato da tools/ricerca-amd/chiavetta-amd.sh e adattato:
# rifà solo la chiavetta di Anathema (passo 70-stick-portable: caricatore, kernel e collezione dei driver) per una copia
# già costruita, con dentro i driver «da portatile» di Anathema (M27_LAPTOP=1: AnathemaPlatform con batteria, AC,
# coperchio, luminosità ed embedded controller; AnathemaPS2, AnathemaI2CHID, AnathemaAMDGPIO) e, a richiesta, kext di
# terze parti (Lilu, VirtualSMC e i suoi plug-in). Il sistema (il disco con macOS 27) non cambia.
# Si esegue come root in alpine:3.25, con:
#   /hml          rootfs-overlay/usr/local/lib/hackmate-live/anathema (le nostre patch al codice ufficiale)
#   /e6           tools/ricerca-latitude/e6
#   /work/m27     la copia aperta (costruisci-in-alpine.sh importa): stick/stick.img e target_uuid
# Variabili:
#   LICENZE_APPLE=AGREE  si scaricano il KDK e le intestazioni del kernel dall'SDK di Apple
#   HML_LAPTOP           1 (predefinito): M27_LAPTOP=1 nel passo 70; 0: come la copia (prova di controllo)
#   HML_E6_EXT           cartella con kext di terze parti già scaricati e controllati (sha256 nel workflow)
#   HML_E6_RADICI        bundle id di quei kext da mettere nella collezione (vuota: nessuno)
#   HML_XARGS            argomenti di avvio in più
# Risultato: /work/m27/stick/stick.img sostituita (la vecchia resta in stick.img.originale), /work/kcbuild-e6.log,
# /work/mappa-e6.txt (bundle id, indirizzo, grandezza: solo testo) e /work/kcbuild-e6-argomenti.json (per e6-analisi.py).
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

# il SSDT del portatile finto per QEMU (batteria 3000/4000 mAh, AC, coperchio, EC): lo scrive lo script di Anathema
python3 -I tools/m27/kext/AnathemaPlatform/fake_ssdt.py /work/finto-portatile.aml
python3 -I tools/m27/kext/AnathemaPlatform/fake_ssdt.py /work/finto-portatile-ec.aml --ec
ls -l /work/finto-portatile*.aml

log "passo 70 (laptop: ${HML_LAPTOP:-1}; kext di terze parti: ${HML_E6_RADICI:-nessuno})"
M=$W/m27
mkdir -p "$M/deb"
cp /work/m27/target_uuid "$M/target_uuid"
mcopy -n -i /work/m27/stick/stick.img ::/EFI/BOOT/BOOTX64.EFI "$W/BOOTX64.EFI"
P=tools/m27/r273/pipeline
# kcbuild con l'elenco UNRESOLVED intero e gli argomenti salvati (kcbuild-e6.py); i kext di terze parti in una --ext
# dopo quelli di Anathema e prima del KDK, le loro radici in fondo
sed -i -e 's|^python3 "$REPO/tools/kcbuild.py" |python3 /e6/kcbuild-e6.py "$REPO/tools/kcbuild.py" |' "$P/70-stick-portable.sh"
grep -q 'kcbuild-e6.py' "$P/70-stick-portable.sh" || { echo "il passo 70 di questa versione non ha la riga di kcbuild attesa"; exit 4; }
if [ -n "${HML_E6_RADICI:-}" ]; then
	sed -i -e 's|--ext "$S/ext_ana" --ext "$KDK273/Extensions"|--ext "$S/ext_ana" --ext "$E6_EXT" --ext "$KDK273/Extensions"|' \
		-e 's|$NET_ROOTS $LAPTOP_ROOTS >"$S/kcbuild.log"|$NET_ROOTS $LAPTOP_ROOTS $E6_RADICI >"$S/kcbuild.log"|' "$P/70-stick-portable.sh"
	grep -q 'E6_EXT' "$P/70-stick-portable.sh" && grep -q 'E6_RADICI' "$P/70-stick-portable.sh" \
		|| { echo "il passo 70 di questa versione non ha la riga di kcbuild attesa"; exit 4; }
fi
export WORK=$M DEB=local DEBDIR=$M/deb KDK_DIR=$W/kdk M27_KEXT_LINUX=1 SDK=$W/sdk/MacOSX.sdk \
	LOADER_EFI=$W/BOOTX64.EFI ANATHEMA_MEDIA=$AM M27_LAPTOP=${HML_LAPTOP:-1} \
	E6_EXT=${HML_E6_EXT:-/nessuna} E6_RADICI="${HML_E6_RADICI:-}" HML_E6_ARGOMENTI=/work/kcbuild-e6-argomenti.json
(cd "$P" && ./70-stick-portable.sh)
cp "$M/stick/kcbuild.log" /work/kcbuild-e6.log
awk '{print $1, $2, $3}' "$M/stick/xkc_raw.bin.map" > /work/mappa-e6.txt
n=$(stat -c %s "$M/stick/xkc.bin")
echo "collezione: $n byte ($((n / 1048576)) MB)"
echo "kext da portatile e di terze parti nella mappa:"
grep -E 'net\.summyt\.anathema\.(platform|ps2|i2chid|amdgpio|acpi)|vit9696|usrsse2|lvs1974|joedm|AppleSMC|SmartBattery' /work/mappa-e6.txt || true
python3 -I -c 'import sys
n = int(sys.argv[1]); fine = 0x2000000 + n
print("in memoria: collezione 0x2000000-%#x, %s l area dei registri 0x6000000 di %.1f MB" % (
    fine, "SOTTO" if fine <= 0x6000000 else "OLTRE", abs(0x6000000 - fine) / 2**20))' "$n"
echo "xargs.txt del passo 70: $(mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt -)"
# argomenti di avvio in più per macOS
if [ -n "${HML_XARGS:-}" ]; then
	cur=$(mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt -)
	printf '%s %s' "$cur" "$HML_XARGS" > "$W/xargs.txt"
	mcopy -o -i "$M/stick/stick.img" "$W/xargs.txt" ::/anathema/xargs.txt
	echo "xargs.txt: $(mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt -)"
fi
[ -f /work/m27/stick/stick.img.originale ] || cp /work/m27/stick/stick.img /work/m27/stick/stick.img.originale
cp "$M/stick/stick.img" /work/m27/stick/stick.img
chmod -R a+rX "$W/kdk" "$W/src/tools" "$M/stick" 2>/dev/null || true
log "fatto: chiavetta in /work/m27/stick/stick.img"
