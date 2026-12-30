#!/bin/sh
# Costruisce il kit di Meteo (solo file nostri): HMLMetalAdattatore.dylib con il ripieghi accesi di base come nel ramo per la chiavetta (validazione, formato, memoria, compressione, uso) acceso di
# base, la sua impronta e hml-meteo.sh, in kit-meteo.zip. Uso: fai-kit.sh [CARTELLA_DI_USCITA]
set -eu
QUI=$(cd "$(dirname "$0")" && pwd); out=${1:-$QUI}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cp -R "$QUI/../HMLMetalAdattatore" "$T/a"
sed -i 's/^#define TX_PREDEFINITO ""$/#define TX_PREDEFINITO "validazione,formato,memoria,compressione,uso"/' "$T/a/texture.c"
grep -q '^#define TX_PREDEFINITO "validazione,formato,memoria,compressione,uso"$' "$T/a/texture.c"
mkdir -p "$T/kit-meteo"; sh "$T/a/build.sh" "$T/b" >/dev/null; cp "$T/b/HMLMetalAdattatore.dylib" "$T/kit-meteo/"
(cd "$T/kit-meteo" && sha256sum HMLMetalAdattatore.dylib > HMLMetalAdattatore.dylib.sha256)
cp "$QUI/hml-meteo.sh" "$QUI/LEGGIMI.txt" "$T/kit-meteo/"
rm -f "$out/kit-meteo.zip"; (cd "$T" && zip -qX -r "$out/kit-meteo.zip" kit-meteo)
cat "$T/kit-meteo/HMLMetalAdattatore.dylib.sha256"; sha256sum "$out/kit-meteo.zip"
