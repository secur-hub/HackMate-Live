#!/bin/bash
# E4: scarica i driver audio di terze parti dalle release ufficiali su GitHub, controlla lo sha256 e mette i .kext in
# CARTELLA. Niente di tutto questo va nel repository: si scarica a ogni prova.
#   terzi.sh CARTELLA
# VoodooHDA non ha ancora uno sha256 fissato qui (la pagina delle release non era leggibile da dove è stato scritto
# lo script): si prende il file dell'ultima release dall'API di GitHub, lo si accetta solo se il suo sha256 è uguale
# a quello che l'API stessa dichiara (campo digest) e lo si stampa, per fissarlo qui dopo la prima prova
# (VOODOO_SHA256). Con VOODOO_SHA256 già scritto si accetta solo quello.
set -euo pipefail
D=$1; mkdir -p "$D"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT

# nome|url|sha256|licenza
cat > "$T/elenco" <<'EOF'
Lilu 1.7.2|https://github.com/acidanthera/Lilu/releases/download/1.7.2/Lilu-1.7.2-RELEASE.zip|53967d7dcfaab01023a33df2e969a89522f13d6654a6a56ac4711b62dabf3ab8|BSD-3-Clause
AppleALC 1.9.8|https://github.com/acidanthera/AppleALC/releases/download/1.9.8/AppleALC-1.9.8-RELEASE.zip|d4d36cd2da7863cf7cbfcb0892d45c08457f4f4ddd065a073dd010e46bd63bcb|BSD-3-Clause
IOAudioHDA 2.0.0|https://github.com/chris1111/IOAudioHDA/releases/download/v2.0.0/IOAudioHDA-2.0.0.zip|8b131a9c53f44f063df39ca77e2dd34bb199a40d3241b40b8627eea9a309647c|GPL-3.0 (con IOAudioFamily di Apple, APSL)
EOF
VOODOO_SHA256=${VOODOO_SHA256:-}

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

# VoodooHDA (CloverHackyColor, BSD-2-Clause): ultima release con un file .zip
echo "VoodooHDA: release su GitHub"
gh api "repos/CloverHackyColor/VoodooHDA/releases?per_page=6" --jq '.[] | "\(.tag_name) \(.published_at) \([.assets[] | "\(.name)=\(.digest // "")"] | join(" "))"' \
	| tee "$T/voodoo-rel" | cut -c1-300 | sed 's/^/   /' || { echo "   API non raggiungibile"; exit 0; }
riga=$(grep -m1 -i -E 'VoodooHDA[^ =]*\.zip=' "$T/voodoo-rel" || true)
[ -n "$riga" ] || { echo "   nessuna release con un .zip di VoodooHDA"; exit 0; }
tag=$(echo "$riga" | cut -d' ' -f1)
nome=$(echo "$riga" | grep -o -i -E 'VoodooHDA[^ =]*\.zip' | head -1)
dig=$(echo "$riga" | grep -o -E "$nome=sha256:[0-9a-f]{64}" | sed 's/.*sha256://')
atteso=${VOODOO_SHA256:-$dig}
[ -n "$atteso" ] || { echo "   VoodooHDA $tag/$nome: l'API non dà lo sha256 e non ce n'è uno fissato: non si usa"; exit 0; }
echo "   VoodooHDA $tag, $nome: sha256 ${VOODOO_SHA256:+fissato}${VOODOO_SHA256:-dichiarato dall'API} $atteso"
prendi "VoodooHDA $tag" "https://github.com/CloverHackyColor/VoodooHDA/releases/download/$tag/$nome" "$atteso" && echo "   licenza: BSD-2-Clause" || true
ls "$D"
