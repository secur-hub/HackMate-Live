#!/bin/bash
# Come tools/ricerca-igpu/chiavetta-intel.sh, ma con i kext grafici AMD di Tahoe (KDK 25G342): rifà solo la chiavetta
# di Anathema (passo 70-stick: caricatore, kernel e collezione dei driver) per una copia già costruita, con dentro un
# gruppo di kext AMD. Il sistema (il disco con macOS 27) non cambia. Si esegue come root in alpine:3.25, con:
#   /hml          rootfs-overlay/usr/local/lib/hackmate-live/anathema (le nostre patch al codice ufficiale)
#   /ricerca-amd  tools/ricerca-amd
#   /ricerca      tools/ricerca-igpu (solo collezione-anathema.py, per le copie fatte con Anathema d7a1104 in poi)
#   /work/m27     la copia aperta (costruisci-in-alpine.sh importa): stick/stick.img e target_uuid
# Variabili:
#   LICENZE_APPLE=AGREE  si scaricano i KDK e le intestazioni del kernel dall'SDK di Apple
#   HML_AMD_RADICI       bundle id dei kext AMD da mettere nella collezione (vuota: nessun kext AMD, prova di controllo)
#   HML_HWLIBS           le sole HWLibs da tenere nella copia (nomi; vuota: tutte), come in kc-con-amd.sh
#   HML_AMD_ENTITLEMENT  1: correzione dell'entitlement negli acceleratori (amd-entitlement.py)
#   HML_XARGS            argomenti di avvio in più
#   HML_RETE             re: anche la rete Realtek (AnathemaRE), come chiavetta-intel.sh; vuota: nessuna rete
#   HML_IOAUDIOHDA_KEXT  un IOAudioHDA.kext già compilato (ioaudiohda-compila.sh): anche l'audio; vuota: niente audio
# Risultato: /work/m27/stick/stick.img sostituita (la vecchia resta in stick.img.originale), /work/kcbuild-amd.log e
# /work/mappa-amd.txt (bundle id, indirizzo, grandezza: solo testo).
set -euo pipefail
REV=${ANATHEMA_REV:?serve ANATHEMA_REV}
case ${HML_RETE:-} in ""|0|re) ;; *) echo "HML_RETE con i kext AMD: vuota o re"; exit 3 ;; esac
[ -z "${HML_IOAUDIOHDA_KEXT:-}" ] || [ -f "$HML_IOAUDIOHDA_KEXT/Contents/MacOS/IOAudioHDA" ] || { echo "manca $HML_IOAUDIOHDA_KEXT"; exit 3; }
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
[ ! -f /hml/sottomodulo.sh ] || sh /hml/sottomodulo.sh "$W/src" pulito     # i driver di Anathema (da installer-v0.1.3 un sottomodulo)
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
log "KDK di macOS 27.3 ($K27) e di Tahoe (25G342)"
for b in $K27 25G342; do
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

# i kext AMD di primo livello (i plug-in stanno dentro), poi solo le HWLibs chieste e la correzione dell'entitlement
RADICI=${HML_AMD_RADICI:-}
rm -rf "$W/amd" && mkdir -p "$W/amd"
if [ -n "$RADICI" ]; then
	for d in "$W/kdk/k_25G342/kdk_files/System/Library/Extensions"/*.kext; do
		case $(basename "$d") in AMD*|ATI*) cp -R "$d" "$W/amd/" ;; esac
	done
	if [ -n "${HML_HWLIBS:-}" ]; then
		for d in "$W"/amd/*/Contents/PlugIns/*HWLibs.kext; do
			[ -d "$d" ] || continue
			case " $HML_HWLIBS " in *" $(basename "$d" .kext) "*) ;; *) rm -rf "$d" ;; esac
		done
	fi
	echo "HWLibs nella copia: $(cd "$W/amd" && ls -d */Contents/PlugIns/*HWLibs.kext 2>/dev/null | sed 's|.*/||; s|\.kext||' | tr '\n' ' ')"
	[ "${HML_AMD_ENTITLEMENT:-0}" = 1 ] && python3 -I /ricerca-amd/amd-entitlement.py "$W/amd"
	echo "radici AMD: $RADICI"
else
	echo "nessun kext AMD (prova di controllo)"
fi

log "passo 70 con i kext AMD"
M=$W/m27
mkdir -p "$M/deb"
cp /work/m27/target_uuid "$M/target_uuid"
ORIG=/work/m27/stick/stick.img
[ -f /work/m27/stick/stick.img.originale ] && ORIG=/work/m27/stick/stick.img.originale
mcopy -n -i "$ORIG" ::/EFI/BOOT/BOOTX64.EFI "$W/BOOTX64.EFI"
P=tools/m27/r273/pipeline
# Anathema dal main d7a1104 in poi (la versione della chiavetta 1.12): la collezione porta dentro la lista dei programmi
# di sistema del disco installato, e caricatore e collezione vanno in coppia. Stesse regole di
# tools/ricerca-igpu/chiavetta-intel.sh; le versioni di prima (beta1) non hanno stick_list_args e restano come prima.
NUOVA=0
grep -q 'stick_list_args' "$P/70-stick-portable.sh" && NUOVA=1
caricatore_nuovo=0; grep -aq 'anx_no_trust_list' "$W/BOOTX64.EFI" && caricatore_nuovo=1
[ $NUOVA = $caricatore_nuovo ] || { echo "il caricatore della copia non è della stessa versione di Anathema ($REV): coppia mai provata, ci si ferma"; exit 6; }
if [ $NUOVA = 1 ]; then
	log "lista dei programmi di sistema (Anathema nuovo)"
	mcopy -n -i "$ORIG" ::/anathema/xkc.bin "$W/installata.bin"
	rm -f "$M/trustcache.bin"
	python3 -I /ricerca/collezione-anathema.py lista "$W/installata.bin" "$M/trustcache.bin" \
		|| { echo "la collezione della copia non ha la lista dei programmi di sistema: ci si ferma"; exit 6; }
	"$AM" trust-cache-info "$M/trustcache.bin" --uuid "$(head -n1 "$M/target_uuid" | tr -d '[:space:]')" \
		|| { echo "la lista non è di questo disco (target_uuid): ci si ferma"; exit 6; }
	# elenco dei driver (plist del prelink): posto per 1 MB invece di 512 KB, come per portatili e Wi-Fi (F24)
	if [ -n "$RADICI" ]; then
		grep -qx '    PLIST_RESERVE = 0x80000' tools/kcbuild.py \
			&& grep -qx '    STUB_VA\[0\] = cur + PLIST_RESERVE + 0x1000 + 0x800' tools/kcbuild.py \
			|| { echo "kcbuild.py di questa versione non ha la riserva dell'elenco attesa"; exit 4; }
		sed -i 's/^    PLIST_RESERVE = 0x80000$/    PLIST_RESERVE = 0x100000/' tools/kcbuild.py
	fi
fi
if [ -n "$RADICI" ]; then
	sed -i -e 's|--ext "$S/ext_ana" --ext "$KDK273/Extensions"|--ext "$S/ext_ana" --ext "$AMD_EXT" --ext "$KDK273/Extensions"|' \
		-e "s|com.apple.AppleGraphicsDeviceControl net.summyt.anathema.accel|com.apple.AppleGraphicsDeviceControl $RADICI net.summyt.anathema.accel|" \
		"$P/70-stick-portable.sh"
	grep -q 'AMD_EXT' "$P/70-stick-portable.sh" && grep -q "$(echo "$RADICI" | awk '{print $1}')" "$P/70-stick-portable.sh" \
		|| { echo "il passo 70 di questa versione non ha la riga di kcbuild attesa"; exit 4; }
fi
# audio e rete, con le stesse righe di chiavetta-intel.sh (audio: IOAudioFamily corretta per l'entitlement, fra le radici)
if [ -n "${HML_IOAUDIOHDA_KEXT:-}" ]; then
	[ -n "$RADICI" ] || { echo "l'audio qui si aggiunge solo insieme ai kext AMD"; exit 3; }
	export TERZI_EXT=$W/terzi; rm -rf "$TERZI_EXT"; mkdir -p "$TERZI_EXT"; cp -R "$HML_IOAUDIOHDA_KEXT" "$TERZI_EXT/IOAudioHDA.kext"
	sed -i -e 's|--ext "$AMD_EXT"|--ext "$AMD_EXT" --ext "$TERZI_EXT"|' \
		-e "s|$RADICI net.summyt.anathema.accel|$RADICI com.apple.iokit.IOAudioFamily com.chris1111.IOAudioHDA net.summyt.anathema.accel|" \
		-e 's|$NET_OVR \\|$NET_OVR --override com.apple.iokit.IOAudioFamily=$S/ext_ovr/IOAudioFamily.kext \\|' "$P/70-stick-portable.sh"
	grep -q 'TERZI_EXT' "$P/70-stick-portable.sh" && grep -q 'com.chris1111.IOAudioHDA' "$P/70-stick-portable.sh" \
		&& grep -q 'IOAudioFamily=$S/ext_ovr' "$P/70-stick-portable.sh" || { echo "driver audio non messo nel passo 70"; exit 4; }
	log "audio: IOAudioHDA e IOAudioFamily nella collezione"
fi
if [ "${HML_RETE:-}" = re ]; then export M27_NET=1 M27_NET_RE=1; log "rete Ethernet Realtek accesa (M27_NET=1 M27_NET_RE=1)"; fi
export WORK=$M DEB=local DEBDIR=$M/deb KDK_DIR=$W/kdk M27_KEXT_LINUX=1 SDK=$W/sdk/MacOSX.sdk \
	LOADER_EFI=$W/BOOTX64.EFI AMD_EXT=$W/amd ANATHEMA_MEDIA=$AM
(cd "$P" && ./70-stick-portable.sh)
cp "$M/stick/kcbuild.log" /work/kcbuild-amd.log
awk '{print $1, $2, $3}' "$M/stick/xkc_raw.bin.map" > /work/mappa-amd.txt
if [ $NUOVA = 1 ]; then
	python3 -I /ricerca/collezione-anathema.py confronta "$W/installata.bin" "$M/stick/xkc.bin" \
		|| { echo "alla collezione con i kext AMD mancano kext della copia: ci si ferma"; exit 7; }
	python3 -I /ricerca/collezione-anathema.py lista "$M/stick/xkc.bin" "$W/lista-nuova.bin" >/dev/null \
		&& cmp -s "$W/lista-nuova.bin" "$M/trustcache.bin" \
		|| { echo "la lista dei programmi di sistema non è arrivata intera nella collezione nuova"; exit 7; }
	echo "la lista dei programmi di sistema della copia è nella collezione nuova"
fi
n=$(stat -c %s "$M/stick/xkc.bin")
echo "collezione: $n byte ($((n / 1048576)) MB), kext AMD nella mappa: $(grep -c -E '\.(AMD|ATI)' /work/mappa-amd.txt || true)"
python3 -I -c 'import sys
n = int(sys.argv[1]); fine = 0x2000000 + n
print("in memoria: collezione 0x2000000-%#x, %s l area dei registri 0x6000000 di %.1f MB" % (
    fine, "SOTTO" if fine <= 0x6000000 else "OLTRE", abs(0x6000000 - fine) / 2**20))
for r in open(sys.argv[2]):
    b, a, l = r.split()[:3]
    a, l = int(a, 16), int(l, 16)
    if a <= 0xffffff8005fff000 < a + l:
        print("la pagina 0x5fff000 (contatori di xmark) cade dentro %s, a +%#x" % (b, 0xffffff8005fff000 - a))' \
	"$n" /work/mappa-amd.txt
if grep -A200 '^UNRESOLVED' /work/kcbuild-amd.log | grep -E "\.(AMD|ATI)"; then
	echo "(simboli aperti nei kext AMD: attesi solo statusSMURunning e decrementInternalRefCount, caselle di vtable)"
fi
# argomenti di avvio in più per macOS
if [ -n "${HML_XARGS:-}" ]; then
	cur=$(mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt -)
	printf '%s %s' "$cur" "$HML_XARGS" > "$W/xargs.txt"
	mcopy -o -i "$M/stick/stick.img" "$W/xargs.txt" ::/anathema/xargs.txt
	echo "xargs.txt: $(mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt -)"
fi
[ -f /work/m27/stick/stick.img.originale ] || cp /work/m27/stick/stick.img /work/m27/stick/stick.img.originale
cp "$M/stick/stick.img" /work/m27/stick/stick.img
log "fatto: chiavetta con i kext AMD in /work/m27/stick/stick.img"
