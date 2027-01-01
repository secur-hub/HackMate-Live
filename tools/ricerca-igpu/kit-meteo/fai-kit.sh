#!/bin/sh
# Costruisce il kit di Meteo (solo file nostri): ripara-meteo-mac.sh (da macOS, con sudo) e ripara-meteo.sh (dalla
# live, riserva), ognuno un unico file con dentro HMLMetalAdattatore.dylib (le regole delle texture accese di base come
# nel ramo per la chiavetta) in base64 e la sua impronta, più LEGGIMI.txt, in kit-meteo.zip.
# Uso: fai-kit.sh [CARTELLA_DI_USCITA]
set -eu
QUI=$(cd "$(dirname "$0")" && pwd); out=${1:-$QUI}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cp -R "$QUI/../HMLMetalAdattatore" "$T/a"
sed -i 's/^#define TX_PREDEFINITO ""$/#define TX_PREDEFINITO "validazione,formato,memoria,compressione,uso"/' "$T/a/texture.c"
grep -q '^#define TX_PREDEFINITO "validazione,formato,memoria,compressione,uso"$' "$T/a/texture.c"
sh "$T/a/build.sh" "$T/b" >/dev/null
S=$(sha256sum < "$T/b/HMLMetalAdattatore.dylib" | cut -c1-64)
mkdir -p "$T/kit-meteo"
for n in ripara-meteo ripara-meteo-mac; do
	{ sed "s/@SHA@/$S/" "$QUI/$n.in"; echo "__ADATTATORE__"; base64 -w 76 "$T/b/HMLMetalAdattatore.dylib"; } > "$T/kit-meteo/$n.sh"
	cp "$T/kit-meteo/$n.sh" "$out/$n.sh"
done
cp "$QUI/LEGGIMI.txt" "$T/kit-meteo/"
rm -f "$out/kit-meteo.zip"; (cd "$T" && zip -qX -r "$out/kit-meteo.zip" kit-meteo)
echo "adattatore $S"; sha256sum "$out/ripara-meteo-mac.sh" "$out/ripara-meteo.sh" "$out/kit-meteo.zip"
