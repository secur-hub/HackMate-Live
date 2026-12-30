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
fuori=0; dentro=0
while IFS= read -r -d '' f; do
    [ "$(head -c 2 "$f")" = MZ ] || continue
    case "$f" in "$M/share/wine/mono/"*|"$M/share/wine/gecko/"*) dentro=$((dentro + 1)); continue;; "$A/Contents/Resources/strumento.exe") continue;; esac
    fuori=$((fuori + 1)); [ "$(dd if="$f" bs=1 skip=64 count=16 2>/dev/null)" = 'Wine builtin DLL' ] || sbaglio "senza la firma di Wine: ${f#"$A"/}"
done < <(find "$A" -type f -print0)
echo "$fuori file Windows di Wine e DXMT, tutti con la firma di Wine; $dentro di Wine Mono e Wine Gecko (software libero)"
# nessuna firma digitale di Microsoft (Authenticode) in nessun file Windows
if grep -rlaE 'Microsoft Code Signing PCA|Microsoft Windows Production PCA' "$A" | grep .; then sbaglio "file firmati da Microsoft"; fi
if find "$A" -type f \( -iname 'calibri*' -o -iname 'cambria*' -o -iname 'segoe*' -o -iname 'consola*' -o -iname 'aptos*' -o -iname 'arial*' -o -iname 'times*.ttf' \
    -o -iname 'msvcp1*' -o -iname 'vcruntime*' -o -iname 'mscoree.dll.ms' -o -iname 'd3dcompiler_47.dll' -o -iname 'd3dx9_*' -o -iname 'xaudio2_*' -o -iname 'winword*' -o -iname 'excel.exe' \
    -o -iname '*.msi' -o -iname '*.cab' -o -iname '*.msu' -o -iname '*steamclient*' \) | grep .; then sbaglio "file con nomi di Microsoft o di Steam"; fi

echo "== programmi del Mac"
n=0
while IFS= read -r -d '' f; do
    file -b "$f" | grep -q Mach-O || continue; n=$((n + 1))
    if codesign -dvv "$f" 2>&1 | grep -qE 'Authority=(Software Signing$|Apple Mac OS Application Signing)'; then sbaglio "firmato da Apple: ${f#"$A"/}"; fi
done < <(find "$A" -type f -print0)
echo "$n file del Mac, nessuno firmato da Apple"
if find "$A" \( -name '*.framework' -o -name '*.kext' -o -name '*.bundle' \) | grep .; then sbaglio "framework, kext o bundle dentro l'app: da guardare"; fi
codesign --verify --strict "$A" && echo "firma ad hoc dell'app intera: buona"

echo "== misure (al massimo 2 GB per file nella release)"
for f in "$U"/*; do s=$(stat -f %z "$f"); printf '%12s  %s\n' "$s" "$(basename "$f")"; [ "$s" -lt 2000000000 ] || sbaglio "$(basename "$f") supera 2 GB"; done
[ $male = 0 ]
