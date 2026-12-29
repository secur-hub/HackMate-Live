#!/bin/bash
# Il driver Wi-Fi di Anathema (AnathemaWiFi, HML_RETE=anawifi) costruito dal passo 70 vero, senza file di Apple: la chiavetta
# 52465445570 si fermava lì senza dire perché. Quattro volte: con e senza la correzione di fw_pins.py (chiavetta-intel.sh)
# e con e senza la nostra patch 05. Vere sono la funzione kext_build del passo 70, portable/build.sh, il build.sh del driver,
# il firmware e il compilatore; le intestazioni di Kernel.framework (di Apple) mancano apposta: un file che si ferma lì si
# conta come «vuole Apple» e si va avanti, ogni altro errore ferma. Il collegamento finale (anathema-kextld) è finto.
#   docker run --rm -v CARTELLA:/work -v anathema:/hml:ro -v REPO:/repo:ro -e ANATHEMA_REV alpine:3.25 ... bash /repo/.../wifi-costruzione.sh
set -euo pipefail
W=/work/kci; S=$W/src; VERO=/repo/tools/ricerca-igpu/chiavetta-intel.sh; FINTO=$W/finto
mkdir -p "$W" "$FINTO/bin" "$FINTO/sdk"
pezzo() { sed -n "/$1/,/$2/p" "$3"; }
pezzo '^log "pacchetti"' '^$' "$VERO" | sed 1d > "$W/pacchetti.sh"; sh -e "$W/pacchetti.sh"
git init -q "$S"; git -C "$S" fetch -q --depth 1 https://github.com/summythq/anathema "$ANATHEMA_REV"
SDK=$FINTO/sdk/System/Library/Frameworks/Kernel.framework/Headers; mkdir -p "$SDK/IOKit"
R=$(clang -print-resource-dir)/include
for h in stdint.h stddef.h stdbool.h stdarg.h; do cp "$R/$h" "$SDK/"; done; cp "$R"/__std* "$SDK/"; cp -R /usr/include/string.h /usr/include/strings.h /usr/include/features.h /usr/include/bits "$SDK/"
mkdir -p "$SDK/i386"; echo '/* finto: xnu_trap.h di Anathema lo vuole in ogni file */' > "$SDK/i386/trap.h"
cat > "$FINTO/bin/clang" <<'FINE'
#!/bin/bash
# il compilatore vero; se manca solo un'intestazione di Apple il file si segna e si va avanti
[ "$(basename "$0")" = clang ] && cc=/usr/bin/clang || cc=/usr/bin/clang++
in= out= prev=; for a in "$@"; do case $prev in -c) in=$a ;; -o) out=$a ;; esac; prev=$a; done
e=$(mktemp); if "$cc" "$@" 2>"$e"; then cat "$e" >&2; echo "compilato: $in" >> "$REGISTRO"; exit 0; fi
if [ -n "$in" ] && [ -f "$in" ] && [ "$(grep -c 'error:' "$e")" = 1 ] && grep -q "fatal error: '.*' file not found" "$e"; then
	h=$(sed -n "s/.*fatal error: '\(.*\)' file not found.*/\1/p" "$e")
	case $h in IOKit/*|kern/*|libkern/*|sys/*|mach/*|net/*|netinet/*|pexpert/*|machine/*|i386/*) echo "vuole Apple: $in ($h)" >> "$REGISTRO"; : > "$out"; exit 0 ;; esac
fi
cat "$e" >&2; exit 1
FINE
cp "$FINTO/bin/clang" "$FINTO/bin/clang++"
printf '#!/bin/bash\nshift; o=$1; shift; for f in "$@"; do [ -f "$f" ] || { echo "manca $f" >&2; exit 1; }; done; echo "$# oggetti" > "$o"\n' > "$FINTO/bin/kextld"
chmod +x "$FINTO"/bin/*
export WORK=$W/m27; mkdir -p "$WORK/stick/ext_ana"
prova() {  # prova NOME CON_05 CON_CORREZIONE ATTESO
	git -C "$S" -c advice.detachedHead=false checkout -q -f FETCH_HEAD; sh /hml/sottomodulo.sh "$S" pulito >/dev/null
	for p in /hml/patches/"${ANATHEMA_REV:0:7}"/*.patch; do case $2:$p in no:*/05-*) ;; *) git -C "$S" apply "$p" ;; esac; done
	cd "$S"; log() { echo "  $*"; }
	if [ "$3" = si ]; then pezzo '^PINS=' '^fi$' "$VERO" > "$W/pins.sh"; [ -s "$W/pins.sh" ]; HML_RETE=anawifi; . "$W/pins.sh"; fi
	[ -f "$WORK/fw/LICENCE.iwlwifi_firmware" ] || python3 -I tools/m27/drivers/wifi/fetch_firmware.py "$WORK/fw" 2>&1 | tail -3
	pezzo '^kext_build() {' '^}' tools/m27/r273/pipeline/70-stick-portable.sh > "$W/kb.sh"; [ "$(wc -l < "$W/kb.sh")" -gt 8 ]
	export REGISTRO=$W/registro.txt; : > "$REGISTRO"; rm -rf "$WORK/stick"; mkdir -p "$WORK/stick/ext_ana"
	local rc=0 r; ( set -euo pipefail; die() { echo "  passo 70: $*"; exit 1; }
		S=$WORK/stick M27T=$PWD/tools/m27 KEXT_BUILD=portable KEXT_SDK=$FINTO/sdk; export IWL_FW_DIR=$WORK/fw KEXTLD=$FINTO/bin/kextld PATH=$FINTO/bin:$PATH; unset IWL_FW
		. "$W/kb.sh"; kext_build AnathemaWiFi ) || rc=$?
	echo "== $1: uscita $rc; compilati $(grep -c ^compilato "$REGISTRO" || true), fermi a un'intestazione di Apple $(grep -c ^vuole "$REGISTRO" || true)"
	echo "--- registro intero di AnathemaWiFi"; cat "$WORK/stick/AnathemaWiFi_build.log"; echo "---"
	[ $rc = 0 ] && [ -s "$WORK/stick/ext_ana/AnathemaWiFi.kext/Contents/MacOS/AnathemaWiFi" ] && r=riesce || r=fallisce
	[ "$r" = "$4" ] && echo "ESITO $1: $r, come atteso SI" || { echo "ESITO $1: $r, atteso $4 NO"; ko=1; }
}
ko=0
prova "senza la correzione, senza la 05" no no fallisce
prova "senza la correzione, con la 05" si no fallisce
grep -q 'FileNotFoundError.*firmware.json' "$WORK/stick/AnathemaWiFi_build.log" && echo "ESITO la causa è firmware.json SI" || { echo "ESITO la causa è firmware.json NO"; ko=1; }
prova "con la correzione, senza la 05" no si riesce
prova "con la correzione, con la 05" si si riesce
echo "== file del driver, con la correzione e la 05"; sort "$REGISTRO"
echo "== prove dei sorgenti condivisi (fw_pins, fw_check)"; cd "$S/tools/m27/kext/shared"; python3 -I fw_pins.py "$W/pins.c"; grep -c '^	{ "' "$W/pins.c"
exit $ko
