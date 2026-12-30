#!/bin/bash
# OpenGL accelerato Intel per macOS 27 (sperimentale), parte facoltativa del passo «Driver Intel» della live.
# Il driver OpenGL delle grafiche Intel KBL (Skylake, Kaby Lake e Coffee Lake: AppleIntelKBLGraphicsGLDriver, quello che
# l'acceleratore AppleIntelKBLGraphics chiede con IOGLBundleName) non è un kext ma un pacchetto dello spazio utente in
# /System/Library/Extensions del disco di macOS 27, quindi non va nel caricatore ma nel sistema scritto sul disco.
#   opengl-intel.sh prepara        dal programma di installazione di Tahoe 26.7.3 (25G342), scaricato a pezzi da Apple:
#                                  il pacchetto del driver (Info.plist, libigdmd.dylib già x86_64) e l'eseguibile
#                                  ricostruito dalla cache x86_64h con cache-dylib di hao (commit e impronte fissati),
#                                  senza _CodeSignature e firmato ad hoc con m27aot. Risultato in /work/m27/gl:
#                                  radice/ (percorsi come nel disco) e anathema-media (per «installa»).
#   opengl-intel.sh installa DISCO dopo la scrittura del disco (costruisci-in-alpine.sh scrivi): copia la radice nel
#                                  volume M27 con apfs-edit, in una sola transazione, root:wheel.
# Lo stesso script lo usano la live (costruisci-in-alpine.sh intel con HML_GL=1, e scrivi) e la prova nel simulatore
# (.github/workflows/prova-opengl-live.yml). Come in tools/ricerca-igpu/gl-pezzi.sh (A15, STATO-DEI-LAVORI.md § 3.3),
# senza AppleIntelGraphicsShared (il driver GL compila da sé gli shader GLSL e non carica libigc).
# Si esegue come root in alpine:3.25 con /work montato; «prepara» vuole ANATHEMA_REV e LICENZE_APPLE=AGREE (licenza
# di macOS Tahoe, di cui si usa il driver OpenGL). HML_RICERCA: la cartella con anathema-media-x86.patch (nella live
# /hml/intel). Nulla di Apple esce da /work.
set -euo pipefail
FASE=${1:-prepara}
RICERCA=${HML_RICERCA:-/ricerca}
W=/work/kgl
OUT=${HML_M27:-/work/m27}/gl   # HML_M27: un'altra cartella, solo per le prove
TAHOE=25G342
DRV=AppleIntelKBLGraphicsGLDriver
# cache-dylib di hao (github.com/lythka/hao, MIT): come metal-pezzi.sh e gl-pezzi.sh
HAO_REV=63b057bdd84307c0dba9582d0945977cafe4d1f2
HAO_SHA_CACHE_DYLIB=f6c2f712537de58134dcdfb8d8c26362988a5252defa377b8de5a63dd8439af6
HAO_SHA_DSC=724e63e109ab6aa1f3d4ad47f010c5795540ca27b49806e88ae63e7fa0e3ad77
# impronta dell'eseguibile tagliato (prima della firma) provato nel simulatore (A15, run 51303074293 e 51326392226)
SHA_TAGLIO=615e06a1fa5ad8908048b2824917faf75e5915be5bcbdebc3cb2853b777864f6
log() { echo "=== [$(date +%H:%M:%S)] $*"; }

# --------------------------------------------------------------------------- installa
if [ "$FASE" = installa ]; then
	DISCO=${2:?serve il disco con macOS 27}
	AM=$OUT/anathema-media; R=$OUT/radice
	[ -x "$AM" ] && [ -d "$R/System" ] || { echo "manca OpenGL preparato ($OUT)"; exit 2; }
	log "volume di macOS 27 su $DISCO"
	dove=
	for n in ${HML_M27_PARTE:-1 2 3 4 5}; do      # HML_M27_PARTE: macOS 27 accanto ad altri sistemi, si sa dov'è
		r=$("$AM" apfs-edit "$DISCO@p$n" 2>&1 || true)
		if printf '%s\n' "$r" | grep -q 'cleanly unmounted' && printf '%s\n' "$r" | grep -q 'volume "M27" .* editable$'; then
			dove="$DISCO@p$n"; break
		fi
	done
	[ -n "$dove" ] || { echo "nessun volume M27 modificabile su $DISCO"; exit 4; }
	echo "volume M27 in $dove"
	ops=()
	while IFS= read -r d; do
		rel=${d#"$R"}
		[ -n "$rel" ] || continue
		"$AM" apfs-edit "$dove" --volume M27 stat "$rel" >/dev/null 2>&1 || ops+=(mkdir "$rel" --mode 755 --owner 0:0)
	done < <(find "$R" -type d | sort)
	while IFS= read -r f; do
		rel=${f#"$R"}; modo=644; [ -x "$f" ] && modo=755
		ops+=(put "$rel" --from "$f" --mode "$modo" --owner 0:0)
	done < <(find "$R" -type f | sort)
	log "apfs-edit: ${#ops[@]} parole"
	"$AM" apfs-edit "$dove" --volume M27 "${ops[@]}" | tail -4
	sync
	E=/System/Library/Extensions/$DRV.bundle/Contents
	for f in "$E/MacOS/$DRV" "$E/MacOS/libigdmd.dylib" "$E/Info.plist"; do
		"$AM" apfs-edit "$dove" --volume M27 stat "$f" | grep -q 'uid 0 gid 0' || { echo "non scritto: $f"; exit 5; }
	done
	log "fatto: OpenGL accelerato Intel nel disco"
	exit 0
fi
[ "$FASE" = prepara ] || { echo "fase sconosciuta: $FASE"; exit 2; }

# --------------------------------------------------------------------------- prepara
REV=${ANATHEMA_REV:?serve ANATHEMA_REV}
[ "${LICENZE_APPLE:-}" = AGREE ] || { echo "serve LICENZE_APPLE=AGREE"; exit 3; }
mkdir -p "$W"
rm -rf "$OUT"   # un OpenGL preparato prima non vale più: si rifà tutto

log "pacchetti"
apk add -q --no-cache bash coreutils findutils grep sed python3 gcc clang lld git make musl-dev openssl-dev \
	pkgconf rustup >/dev/null

log "Anathema $REV con l'estrattore delle parti x86_64 di Tahoe"
if [ ! -d "$W/src/.git" ]; then
	git init -q "$W/src"
	git -C "$W/src" remote add origin https://github.com/summythq/anathema
fi
git -C "$W/src" fetch -q --depth 1 origin "$REV"
git -C "$W/src" -c advice.detachedHead=false checkout -q -f FETCH_HEAD
[ ! -f /hml/sottomodulo.sh ] || sh /hml/sottomodulo.sh "$W/src" pulito     # i driver di Anathema (da installer-v0.1.3 un sottomodulo)
for pt in /hml/patches/"${REV:0:7}"/*.patch "$RICERCA/anathema-media-x86.patch"; do
	[ -f "$pt" ] || continue
	git -C "$W/src" apply "$pt" && echo "patch: $(basename "$pt")"
done
command -v cargo >/dev/null || { rustup-init -y --profile minimal --default-toolchain none >/dev/null; }
. "$HOME/.cargo/env"
(cd "$W/src" && rustup toolchain install >/dev/null && cargo build -q --release --locked -p anathema-media)
AM=$W/src/target/release/anathema-media
(cd "$W/src/tools/m27/aot" && CARGO_TARGET_DIR=$W/aot-target cargo build -q --release --locked)
M27AOT=$W/aot-target/release/m27aot

log "macOS Tahoe 26.7.3 ($TAHOE): licenza e indirizzo del programma di installazione"
P=$W/src/tools/m27/r273/pipeline
python3 -I "$P/fetch_apple.py" "$TAHOE" --dest "$W/licenze" --license-only >/dev/null
URL=$(python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); import fetch_apple as f
print(f.find_product(sys.argv[2])[1])' "$P" "$TAHOE")
case $URL in http://* | https://*) ;; *) echo "indirizzo di Tahoe non trovato"; exit 4 ;; esac

log "Tahoe: pacchetto del driver OpenGL e cache x86_64h (circa 1,7 GB scaricati, 7 GB nell'area per poco)"
X=$W/tahoe/system/System/Library/Extensions
C=$W/tahoe/cryptex-x86/System/Library/dyld
if [ ! -f "$W/.fatto-tahoe" ]; then
	rm -rf "$W/tahoe" "$W/tahoe-lavoro"
	"$AM" m27-extract "$URL" --out "$W/tahoe" --work "$W/tahoe-lavoro" --parts system,cryptex-x86 \
		--filter "System/Library/Extensions/$DRV.bundle" 2>&1 | grep -vE '^\s*[0-9.]+%|files .* GB\s*$' | tail -6
	rm -rf "$W/tahoe-lavoro"
	[ -f "$X/$DRV.bundle/Contents/Info.plist" ] && [ -f "$C/dyld_shared_cache_x86_64h" ] \
		|| { echo "nel programma di installazione mancano il pacchetto o la cache x86_64h"; exit 4; }
	: >"$W/.fatto-tahoe"
fi

log "cache-dylib di hao ($HAO_REV)"
if [ ! -f "$W/hao/release/host-tools/cache-dylib/cache_dylib.py" ]; then
	rm -rf "$W/hao"; git init -q "$W/hao"
	git -C "$W/hao" remote add origin https://github.com/lythka/hao
	git -C "$W/hao" config core.sparseCheckout true
	echo release/host-tools/cache-dylib/ > "$W/hao/.git/info/sparse-checkout"
	git -C "$W/hao" fetch -q --depth 1 origin "$HAO_REV"; git -C "$W/hao" checkout -q FETCH_HEAD
fi
T=$W/hao/release/host-tools/cache-dylib
echo "$HAO_SHA_CACHE_DYLIB  $T/cache_dylib.py" | sha256sum -c - >/dev/null
echo "$HAO_SHA_DSC  $T/dsc.py" | sha256sum -c - >/dev/null

log "driver OpenGL ricostruito dalla cache"
rm -f "$W/$DRV.dylib" "$W/$DRV.json"
python3 -I "$T/cache_dylib.py" extract "$C" x86_64h \
	"/System/Library/Extensions/$DRV.bundle/Contents/MacOS/$DRV" "$W/$DRV.dylib" --report "$W/$DRV.json" | tail -2
sha=$(python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1])).get("sha256_unsigned", ""))' "$W/$DRV.json")
[ "$sha" = "$SHA_TAGLIO" ] || { echo "il driver tagliato non è quello provato ($sha)"; exit 5; }
echo "  uguale a quello provato nel simulatore"

N=$OUT.tmp; rm -rf "$N"
E=$N/radice/System/Library/Extensions; mkdir -p "$E"
cp -a "$X/$DRV.bundle" "$E/"
install -m 755 "$W/$DRV.dylib" "$E/$DRV.bundle/Contents/MacOS/$DRV"
# il taglio esce già x86_64 (sottotipo 3); se fosse x86_64h (8) dyld di macOS 27 sui processori senza AVX2 lo
# rifiuterebbe: l'etichetta si porta a 3, il controllo resta
python3 -I - "$E/$DRV.bundle/Contents/MacOS/$DRV" <<'PY'
import struct, sys
d = bytearray(open(sys.argv[1], "rb").read())
if d[:4] != b"\xcf\xfa\xed\xfe" or struct.unpack_from("<I", d, 4)[0] != 0x01000007:
    sys.exit("driver GL: non è un Mach-O x86_64 singolo")
s = struct.unpack_from("<I", d, 8)[0]
if s & 0xFFFFFF not in (3, 8):
    sys.exit(f"driver GL: sottotipo inatteso {s:#x}")
struct.pack_into("<I", d, 8, s & 0xFF000000 | 3)
open(sys.argv[1], "wb").write(d)
print(f"  sottotipo {s:#x} -> {s & 0xFF000000 | 3:#x}, {len(d)} byte")
PY
# la firma del pacchetto copre l'eseguibile di Tahoe, che non c'è più: si toglie e il nuovo si firma ad hoc
rm -rf "$E/$DRV.bundle/Contents/_CodeSignature"
ID=$(python3 -I -c 'import plistlib, sys; print(plistlib.load(open(sys.argv[1], "rb"))["CFBundleIdentifier"])' \
	"$E/$DRV.bundle/Contents/Info.plist")
[ "$ID" = "com.apple.driver.$DRV" ] || { echo "identità del pacchetto inattesa: $ID"; exit 5; }
"$M27AOT" --sign "$E/$DRV.bundle/Contents/MacOS/$DRV" --ident "$ID"
[ -f "$E/$DRV.bundle/Contents/MacOS/libigdmd.dylib" ] || { echo "manca libigdmd.dylib"; exit 5; }
install -m 755 "$AM" "$N/anathema-media"
echo "  file: $(cd "$N/radice" && find . -type f | sort | tr '\n' ' ')"
mv "$N" "$OUT"
rm -rf "$W/tahoe" "$W/.fatto-tahoe" "$W/$DRV.dylib"
log "fatto: OpenGL accelerato Intel pronto in $OUT (va nel disco quando si installa macOS 27)"
