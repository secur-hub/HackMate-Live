#!/bin/sh
# Costruisce il kit della grafica Intel (solo file nostri): ripara-intel-mac.sh (da macOS, con sudo) e ripara-intel.sh
# (dalla live, riserva), ognuno un unico file con dentro HMLMetalAdattatore.dylib in base64 e la sua impronta, più
# LEGGIMI.txt, in kit-intel.zip. L'adattatore ha le regole delle texture accese di base come nel ramo per la chiavetta
# (Meteo, F41d) e la parte «filtro» (WindowServer con Suono e Telegram, F45d), accesa di base.
# Uso: fai-kit.sh [CARTELLA_DI_USCITA]
set -eu
QUI=$(cd "$(dirname "$0")" && pwd); out=${1:-$QUI}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
METEO=0494b262c5c16d4ad17117332ed79da7acef7f758b02cc24343859c32931ad7e      # l'adattatore della 1.14 e del kit di Meteo
cp -R "$QUI/../HMLMetalAdattatore" "$T/a"
sed -i 's/^#define TX_PREDEFINITO ""$/#define TX_PREDEFINITO "validazione,formato,memoria,compressione,uso,allineamento"/' "$T/a/texture.c"
grep -q '^#define TX_PREDEFINITO "validazione,formato,memoria,compressione,uso,allineamento"$' "$T/a/texture.c"
grep -q '^#include "filtro.c"' "$T/a/adattatore.c"
sh "$T/a/build.sh" "$T/b" >/dev/null
S=$(sha256sum < "$T/b/HMLMetalAdattatore.dylib" | cut -c1-64)
mkdir -p "$T/kit-intel"
for n in ripara-intel ripara-intel-mac; do
	{ sed "s/@SHA@/$S/; s/@METEO@/$METEO/" "$QUI/$n.in"; echo "__ADATTATORE__"; base64 -w 76 "$T/b/HMLMetalAdattatore.dylib"; } > "$T/kit-intel/$n.sh"
	cp "$T/kit-intel/$n.sh" "$out/$n.sh"
done
cp "$QUI/LEGGIMI.txt" "$T/kit-intel/"
touch -d 2027-01-01T00:00:00Z "$T/kit-intel" "$T/kit-intel"/*
rm -f "$out/kit-intel.zip"; (cd "$T" && zip -qX -r "$out/kit-intel.zip" kit-intel)
echo "adattatore $S"; sha256sum "$out/ripara-intel-mac.sh" "$out/ripara-intel.sh" "$out/kit-intel.zip"
