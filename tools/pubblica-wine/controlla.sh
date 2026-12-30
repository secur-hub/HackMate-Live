#!/bin/bash
# Su un Mac: controlla l'app pronta prima di pubblicarla.   controlla.sh CARTELLA_CON_ZIP_E_DMG
# Niente di Microsoft o di Apple dentro: ogni libreria Windows fuori da Wine Mono e Wine Gecko porta la firma di Wine,
# nessun programma del Mac è firmato da Apple, nessun file con nomi di prodotti chiusi; poi le misure.
set -euo pipefail
U=$(cd "$1" && pwd); T=$(mktemp -d); male=0; sbaglio() { echo "::error::$*"; male=1; }
Z=$(ls "$U"/Programmi-Windows-*.zip); ditto -x -k "$Z" "$T"; A="$T/Programmi Windows.app"; M="$A/Contents/Resources/motore"
[ -d "$A" ] || { echo "::error::nel .zip non c'è l'app"; exit 1; }
echo "== che cosa c'è dentro"; du -sh "$A" "$M" "$M"/{bin,lib,share} "$M/share/wine/"{mono,gecko} 2>/dev/null || true
echo "file: $(find "$A" -type f | wc -l | tr -d ' '); correzioni di Wine nelle licenze: $(ls "$A/Contents/Resources/Licenze/correzioni" | wc -l | tr -d ' ')"
cat "$M/versione.txt"

echo "== librerie e programmi Windows"
fuori=0; dentro=0; dati=0
while IFS= read -r -d '' f; do
    [ "$(head -c 2 "$f")" = MZ ] || continue
    case "$f" in "$M/share/wine/mono/"*|"$M/share/wine/gecko/"*) dentro=$((dentro + 1)); continue;; "$A/Contents/Resources/strumento.exe") continue;; esac
    case "${f##*.}" in
        dll|exe|drv|sys|ocx|cpl|acm|ax|ds|vxd|com|tlb|msstyles|*16)   # *16: i moduli a 16 bit di Wine (krnl386.exe16...)
            fuori=$((fuori + 1)); [ "$(dd if="$f" bs=1 skip=64 count=16 2>/dev/null)" = 'Wine builtin DLL' ] || sbaglio "senza la firma di Wine: ${f#"$A"/}";;
        fon|winmd)   # caratteri bitmap e metadati che Wine costruisce dal suo sorgente (fonts/*.fon, winmd da widl)
            case "$f" in "$M/share/wine/fonts/"*|"$M/share/wine/winmd/"*) dati=$((dati + 1));; *) sbaglio "file Windows fuori posto: ${f#"$A"/}";; esac;;
        *) sbaglio "file Windows sconosciuto: ${f#"$A"/}";;
    esac
done < <(find "$A" -type f -print0)
echo "$fuori librerie e programmi di Wine e DXMT, tutti con la firma di Wine; $dati caratteri e metadati di Wine; $dentro file di Wine Mono e Wine Gecko"
# Firme digitali di Microsoft (Authenticode, DSIG dei caratteri): ammesse solo dove sono software libero già pubblicato così dal
# progetto Wine: le librerie .NET libere (MIT) dentro Wine Mono e i caratteri Selawik (OFL) di Wine. Altrove è un errore.
firmati=$(grep -rlaE 'Microsoft Code Signing PCA|Microsoft Windows Production PCA|Microsoft Corporation Third Party Marketplace' "$A" || true)
liberi=$(printf '%s\n' "$firmati" | grep -E "/share/wine/mono/|/share/wine/fonts/selawk[a-z]*\.ttf$" || true)
altri=$(printf '%s\n' "$firmati" | grep -vE "/share/wine/mono/|/share/wine/fonts/selawk[a-z]*\.ttf$" | grep . || true)
[ -z "$altri" ] || { printf '%s\n' "$altri"; sbaglio "file firmati da Microsoft fuori da Wine Mono"; }
echo "firmati da Microsoft ma liberi, come li pubblica il progetto Wine: $(printf '%s\n' "$liberi" | grep -c . || true)"
printf '%s\n' "$liberi" | grep . | sed "s#^$A/##" | sed 's/^/   /' || true
if find "$A" -type f \( -iname 'calibri*' -o -iname 'cambria*' -o -iname 'segoe*' -o -iname 'consola*' -o -iname 'aptos*' -o -iname 'arial*.ttf' -o -iname 'times.ttf' \
    -o -iname 'verdana*.ttf' -o -iname 'winword*' -o -iname 'excel.exe' -o -iname 'powerpnt*' -o -iname 'outlook.exe' \
    -o -iname '*.msi' -o -iname '*.cab' -o -iname '*.msu' -o -iname '*steamclient*' \) ! -path "$M/share/wine/mono/*/support/winemono-support.*" | grep .; then sbaglio "file con nomi di Microsoft o di Steam"; fi
# winemono-support.msi/.cab: il pacchetto di supporto di Wine Mono, fatto e pubblicato dal progetto Wine Mono

echo "== programmi del Mac"
n=0
while IFS= read -r -d '' f; do
    file -b "$f" | grep -q Mach-O || continue; n=$((n + 1))
    if codesign -dvv "$f" 2>&1 | grep -qE 'Authority=(Software Signing$|Apple Mac OS Application Signing)'; then sbaglio "firmato da Apple: ${f#"$A"/}"; fi
done < <(find "$A" -type f -print0)
echo "$n file del Mac, nessuno firmato da Apple"
if find "$A" \( -name '*.framework' -o -name '*.kext' -o -name '*.bundle' \) ! -path "$M/lib/GStreamer.framework" ! -path "$M/lib/GStreamer.framework/*" | grep .; then sbaglio "framework, kext o bundle dentro l'app: da guardare"; fi
# GStreamer.framework viene con il Wine per Mac di Gcenx (LGPL; i plugin hanno ognuno la sua licenza): che cosa c'è
G="$M/lib/GStreamer.framework"
if [ -d "$G" ]; then
    echo "GStreamer.framework: $(du -sh "$G" | cut -f1), versione $(/usr/libexec/PlistBuddy -c 'Print CFBundleShortVersionString' "$G/Versions/Current/Resources/Info.plist" 2>/dev/null || ls "$G/Versions" | tr '\n' ' ')"
    echo "plugin: $(find "$G" -path '*gstreamer-1.0/*' -name 'libgst*.dylib' -o -path '*gstreamer-1.0/*' -name 'libgst*.so' | sed 's#.*/libgst##; s#\.[a-z]*$##' | sort | tr '\n' ' ')"
    echo "librerie con licenza GPL o con brevetti, da guardare: $(find "$G" \( -iname '*x264*' -o -iname '*x265*' -o -iname '*faac*' -o -iname '*lame*' -o -iname '*mpeg2*' -o -iname '*a52*' -o -iname '*dvdread*' -o -iname '*fdk*' \) | sed 's#.*/##' | sort | tr '\n' ' ')"
    find "$G" -iname 'COPYING*' -o -iname 'LICENSE*' | head -5
fi
codesign --verify --strict "$A" && echo "firma ad hoc dell'app intera: buona"

echo "== misure (al massimo 2 GB per file nella release)"
for f in "$U"/*; do s=$(stat -f %z "$f"); printf '%12s  %s\n' "$s" "$(basename "$f")"; [ "$s" -lt 2000000000 ] || sbaglio "$(basename "$f") supera 2 GB"; done
[ $male = 0 ]
