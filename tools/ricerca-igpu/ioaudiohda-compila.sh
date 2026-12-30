#!/bin/bash
# A25 (seguito di A22, audio HDMI): compila IOAudioHDA 2.0.0 dal sorgente, con la correzione
# ioaudiohda-grafica.patch (trova la grafica Intel anche mentre il suo driver sta ancora partendo), senza un Mac:
# clang di LLVM con le intestazioni Kernel.framework dell'SDK di Apple e anathema-kextld per il collegamento, come i kext
# di Anathema (tools/m27/kext/portable). Al posto di libkmod.a e libkmodc++.a dell'SDK c'è kmod_glue.c di Anathema (MIT).
#
# IOAudioHDA: https://github.com/chris1111/IOAudioHDA, GPL-3.0, commit fissato qui sotto (tag v2.0.0). Il sorgente si
# scarica durante la prova e non va nel repository; il kext costruito non si pubblica.
#
# Si esegue come root in alpine:3.25, con /hml (rootfs-overlay/usr/local/lib/hackmate-live/anathema), /ricerca
# (tools/ricerca-igpu; HML_RICERCA: un'altra cartella con ioaudiohda-grafica.patch, nella live è /hml/intel) e /work.
# Usa la stessa cartella di chiavetta-intel.sh (/work/kci: Anathema, SDK), che lo chiama con HML_AUDIO=ioaudiohda: se
# Anathema è già pronto a quel commit non lo rifà. LICENZE_APPLE=AGREE: si scaricano le intestazioni del kernel dall'SDK.
# Risultato: /work/terzi/IOAudioHDA.kext (dove chiavetta-intel.sh lo prende) e /work/ioaudiohda-compila.log.
set -euo pipefail
REV=${ANATHEMA_REV:?serve ANATHEMA_REV}
[ "${LICENZE_APPLE:-}" = AGREE ] || { echo "serve LICENZE_APPLE=AGREE"; exit 3; }
IOAUDIOHDA_URL=https://github.com/chris1111/IOAudioHDA
IOAUDIOHDA_REV=69160c3aa4c743876c5d6f269b6e6291faa6c43b   # v2.0.0
W=/work/kci
OUT=/work/terzi
RICERCA=${HML_RICERCA:-/ricerca}
log() { echo "=== [$(date +%H:%M:%S)] $*"; }
mkdir -p "$W" "$OUT"

log "pacchetti"
[ -f "$RICERCA/ioaudiohda-grafica.patch" ] || { echo "manca $RICERCA/ioaudiohda-grafica.patch"; exit 4; }
apk add -q --no-cache bash coreutils util-linux findutils grep sed gawk python3 gcc clang lld llvm git make \
	zstd xz tar mtools dosfstools curl musl-dev openssl-dev pkgconf rustup file >/dev/null

KEXTLD=$W/src/target/release/anathema-kextld
if [ -x "$KEXTLD" ] && [ "$(git -C "$W/src" rev-parse HEAD 2>/dev/null)" = "$REV" ]; then
	log "Anathema $REV già pronto (anathema-kextld)"
	cd "$W/src"
else
log "Anathema $REV (anathema-kextld, intestazioni)"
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
command -v cargo >/dev/null || { rustup-init -y --profile minimal --default-toolchain none >/dev/null; }
. "$HOME/.cargo/env"
rustup toolchain install >/dev/null
cargo build -q --release --locked -p anathema-media -p anathema-kc
fi
[ -x "$KEXTLD" ] || { echo "manca anathema-kextld"; exit 4; }
[ -d "$W/sdk/MacOSX.sdk" ] || python3 -I tools/m27/kext/fetch_kernel_headers.py --accept-license --dest "$W/sdk"
KH=$W/sdk/MacOSX.sdk/System/Library/Frameworks/Kernel.framework/Headers
TRAP=$W/src/tools/m27/kext/portable/xnu_trap.h
GLUE=$W/src/tools/m27/kext/AnathemaALC/kmod_glue.c
for f in "$KH/IOKit/IOService.h" "$TRAP" "$GLUE"; do [ -f "$f" ] || { echo "manca $f"; exit 4; }; done

log "IOAudioHDA ${IOAUDIOHDA_REV:0:7} (v2.0.0) con la correzione della grafica"
B=$W/ioaudiohda
rm -rf "$B" && git init -q "$B"
git -C "$B" fetch -q --depth 1 "$IOAUDIOHDA_URL" "$IOAUDIOHDA_REV"
git -C "$B" -c advice.detachedHead=false checkout -q FETCH_HEAD
[ "$(git -C "$B" rev-parse HEAD)" = "$IOAUDIOHDA_REV" ] || { echo "commit di IOAudioHDA diverso"; exit 4; }
git -C "$B" apply "$RICERCA/ioaudiohda-grafica.patch" && echo "patch: ioaudiohda-grafica.patch"
# H3: le uscite HDMI/DP prima delle altre prese analogiche (con quattro flussi di uscita e un Realtek a sei prese l'HDMI
# restava senza flusso); se manca la si salta (prove con la sola correzione di A25)
if [ -f "$RICERCA/ioaudiohda-hdmi-prima.patch" ]; then
	git -C "$B" apply "$RICERCA/ioaudiohda-hdmi-prima.patch" && echo "patch: ioaudiohda-hdmi-prima.patch"
fi
# F22: l'EAPD dell'ALC235 del NUC8 (coefficiente 0x10 bit 9, solo per quel codec); se manca la si salta
if [ -f "$RICERCA/ioaudiohda-realtek-coef.patch" ]; then
	git -C "$B" apply "$RICERCA/ioaudiohda-realtek-coef.patch" && echo "patch: ioaudiohda-realtek-coef.patch"
fi
# H8: -iahdanohdmi fra gli argomenti di avvio spegne l'audio HDMI/DisplayPort (solo le prese analogiche); se manca la si salta
if [ -f "$RICERCA/ioaudiohda-senza-hdmi.patch" ]; then
	git -C "$B" apply "$RICERCA/ioaudiohda-senza-hdmi.patch" && echo "patch: ioaudiohda-senza-hdmi.patch"
fi
grep -q isIntelDisplayController "$B/IOAudioHDA/IOAudioHDAHDMI.cpp" || { echo "correzione non applicata"; exit 4; }

# le opzioni di build.tool (Xcode), con -target al posto di xcrun; xnu_trap.h e i distruttori statici in __mod_term_func
# come fa portable/clang di Anathema
RES=$(clang -print-resource-dir)/include
COMMON=(-target x86_64-apple-macos11.0 -mkernel -nostdinc -isystem "$KH" -isystem "$RES" -include "$TRAP"
	-DKERNEL -DKERNEL_PRIVATE -DDRIVER_PRIVATE -DAPPLE -DNeXT -O2)
AUDIO=(-DIOAUDIOFAMILY_SELF_BUILD -I"$B/IOAudioFamily" -I"$B/IOAudioFamily/PCMBlitterLib" -Wno-deprecated-declarations)
CXX=(-mllvm -disable-atexit-based-global-dtor-lowering -fapple-kext -std=gnu++17 -fno-exceptions -fno-rtti
	-include "$B/IOAudioHDA/IOAudioFamilyCompat.h")
O=$B/obj; mkdir -p "$O"
# Due differenze dal clang e dal linker di Apple:
# - IODeleteData dell'SDK controlla il tipo del puntatore con __builtin_xnu_types_compatible, che c'è solo nel clang di
#   Apple: con LLVM il controllo (solo un _Static_assert) si toglie, il resto della macro resta quello dell'SDK;
# - os_log in un kext vuole __dso_handle (l'intestazione Mach-O del kext stesso), che ld64 crea e anathema-kextld no:
#   i messaggi di debug di IOAudioFamily via os_log si tolgono (gli errori vanno comunque con IOLog), il resto uguale
cat > "$O/llvm-compat.h" <<'EOT'
#include <IOKit/IOLib.h>
#include <os/log.h>
#if defined(__has_builtin) && !__has_builtin(__builtin_xnu_types_compatible)
#undef IOKIT_TYPE_ASSERT_COMPATIBLE_POINTER
#define IOKIT_TYPE_ASSERT_COMPATIBLE_POINTER(ptr, type) ((void)0)
#endif
#undef os_log
#define os_log(log, ...) do { } while (0)
#undef os_log_error
#define os_log_error(log, ...) do { } while (0)
EOT
CXX+=(-include "$O/llvm-compat.h")
L=/work/ioaudiohda-compila.log; : > "$L"
male=
fail() {   # al più 6 errori per file
	echo "IOAudioHDA NON compilato ($1):"
	{ grep -E "error|anathema-kextld" "$L" || tail -20 "$L"; } | cut -c1-300 | awk -F: '{ n[$1]++ } n[$1] <= 6' | awk 'NR <= 100'
	exit 5
}
# tutti i file anche dopo un errore, così il registro li mostra tutti in una volta
for f in "$B"/IOAudioFamily/*.cpp "$B"/IOAudioFamily/PCMBlitterLib/*.cpp; do
	clang++ "${COMMON[@]}" "${AUDIO[@]}" "${CXX[@]}" -w -c "$f" -o "$O/family_$(basename "${f%.cpp}").o" >> "$L" 2>&1 \
		|| male="$male $(basename "$f")"
done
for f in "$B"/IOAudioHDA/*.cpp; do
	clang++ "${COMMON[@]}" "${AUDIO[@]}" "${CXX[@]}" -Wall -Wno-unused-parameter -Wno-inconsistent-missing-override \
		-Wno-#warnings -c "$f" -o "$O/hda_$(basename "${f%.cpp}").o" >> "$L" 2>&1 || male="$male $(basename "$f")"
done
clang "${COMMON[@]}" -std=gnu11 -c "$B/IOAudioHDA/kmod_info.c" -o "$O/kmod_info.o" >> "$L" 2>&1 || male="$male kmod_info.c"
clang "${COMMON[@]}" -std=gnu11 -c "$GLUE" -o "$O/kmod_glue.o" >> "$L" 2>&1 || male="$male kmod_glue.c"
[ -z "$male" ] || fail "${male# }"
K=$OUT/IOAudioHDA.kext
rm -rf "$K" && mkdir -p "$K/Contents/MacOS"
"$KEXTLD" -o "$K/Contents/MacOS/IOAudioHDA" "$O"/family_*.o "$O"/hda_*.o "$O/kmod_info.o" "$O/kmod_glue.o" >> "$L" 2>&1 \
	|| fail "collegamento"
cp "$B/IOAudioHDA/Info.plist" "$K/Contents/Info.plist"
{ grep -E "anathema-kextld:|warning:" "$L" || true; } | cut -c1-300 | awk "NR <= 20"
file "$OUT/IOAudioHDA.kext/Contents/MacOS/IOAudioHDA"
llvm-nm -u "$OUT/IOAudioHDA.kext/Contents/MacOS/IOAudioHDA" | wc -l | sed 's/^/simboli importati: /'
log "IOAudioHDA compilato: $OUT/IOAudioHDA.kext"
