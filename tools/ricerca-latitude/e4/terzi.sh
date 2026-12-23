#!/bin/bash
# E4: scarica i driver audio di terze parti dalle release ufficiali su GitHub, controlla lo sha256 e mette i .kext in
# CARTELLA. Niente di tutto questo va nel repository: si scarica a ogni prova.
#   terzi.sh CARTELLA
# VoodooHDA: Release368 (18/09/2026), l'ultima non «alpha»; lo sha256 è quello che l'API delle release di GitHub dà per il
# file (run 51275105002). C'è anche v3.7.1-alpha (VoodooHDA-v3.7.1-RELEASE-alpha-d9e642d.zip,
# 1182eb3039268a36525d6eb64d906f0e03cba50a6246d2b0557aaf20fb5b0fa4).
set -euo pipefail
D=$1; mkdir -p "$D"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT

# nome|url|sha256|licenza
cat > "$T/elenco" <<'EOF'
Lilu 1.7.2|https://github.com/acidanthera/Lilu/releases/download/1.7.2/Lilu-1.7.2-RELEASE.zip|53967d7dcfaab01023a33df2e969a89522f13d6654a6a56ac4711b62dabf3ab8|BSD-3-Clause
AppleALC 1.9.8|https://github.com/acidanthera/AppleALC/releases/download/1.9.8/AppleALC-1.9.8-RELEASE.zip|d4d36cd2da7863cf7cbfcb0892d45c08457f4f4ddd065a073dd010e46bd63bcb|BSD-3-Clause
IOAudioHDA 2.0.0|https://github.com/chris1111/IOAudioHDA/releases/download/v2.0.0/IOAudioHDA-2.0.0.zip|8b131a9c53f44f063df39ca77e2dd34bb199a40d3241b40b8627eea9a309647c|GPL-3.0 (con IOAudioFamily di Apple, APSL)
VoodooHDA 368|https://github.com/CloverHackyColor/VoodooHDA/releases/download/Release368/VoodooHDA.kext-368.zip|9aaa01b245f4827b2de5edfdc028700b9bc8823f03bfb1daf280b8571f88adb0|BSD-2-Clause
EOF

prendi() {  # prendi NOME URL SHA256
	local n=$1 u=$2 s=$3 f
	f="$T/$(basename "$u")"
	curl -sfL --retry 3 -o "$f" "$u" || { echo "$n: scaricamento fallito ($u)"; return 1; }
	local h; h=$(sha256sum "$f" | cut -d' ' -f1)
	[ "$h" = "$s" ] || { echo "$n: sha256 diverso ($h, atteso $s): scartato"; return 1; }
	rm -rf "$T/x"; mkdir "$T/x"
	case $f in
		*.zip) (cd "$T/x" && unzip -qo "$f") ;;
		*) echo "$n: formato non gestito ($f)"; return 1 ;;
	esac
	find "$T/x" -name '*.kext' -prune -type d | while read -r k; do
		case $(basename "$k") in *U.kext|*.dSYM) continue ;; esac     # AppleALCU è la variante senza Lilu per i Mac veri
		rm -rf "$D/$(basename "$k")"; cp -R "$k" "$D/"
		echo "$n: $(basename "$k") (sha256 dello zip $h)"
	done
}

while IFS='|' read -r n u s l; do
	prendi "$n" "$u" "$s" && echo "   licenza: $l" || true
done < "$T/elenco"

ls "$D"
