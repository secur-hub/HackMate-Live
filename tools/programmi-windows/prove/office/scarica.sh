#!/bin/bash
# scarica.sh CARTELLA: l'ultima versione di Microsoft 365 (canale corrente, 64 bit, italiano), solo dal sito di Microsoft.
set -euo pipefail
V=${OFFICE_VERSIONE:?}; mkdir -p "$1/Office/Data/$V"; cd "$1"
C=https://officecdn.microsoft.com/pr/492350F6-3A01-4F97-B9C0-C7C6DDF67D60/Office/Data
p() { curl -fsSL --retry 5 --retry-delay 5 -o "$2" "$1" || { echo "non scaricato: ${1##*/}"; return 1; }; }
# I file grandi a pezzi, in parallelo: in una volta sola ci vogliono venti minuti
g() {
  local n i t=$((64 * 1024 * 1024)); n=$(curl -fsSI --retry 5 "$1" | tr -d '\r' | awk 'tolower($1)=="content-length:"{print $2}')
  for ((i = 0; i * t < n; i++)); do echo "$i $((i * t))-$(((i + 1) * t < n ? (i + 1) * t - 1 : n - 1))"; done |
    xargs -P 10 -L 1 bash -c 'curl -fsS --retry 8 --retry-delay 3 -r "$3" -o "$1.$(printf %05d "$2")" "$0"' "$1" "$2"
  cat "$2".[0-9][0-9][0-9][0-9][0-9] > "$2"; rm -f "$2".[0-9][0-9][0-9][0-9][0-9]
  [ "$(wc -c < "$2" | tr -d ' ')" = "$n" ] || { echo "incompleto: ${1##*/}"; return 1; }
}
p https://officecdn.microsoft.com/pr/wsus/setup.exe setup.exe
p "$C/v64_$V.cab" "Office/Data/v64_$V.cab"; cp "Office/Data/v64_$V.cab" Office/Data/v64.cab
for f in i640.cab i640.cab.cat i641040.cab s640.cab s641040.cab sp641040.cab i320.cab i321040.cab \
  stream.x64.it-it.dat.cat stream.x64.x-none.dat.cat; do p "$C/$V/$f" "Office/Data/$V/$f"; done
for f in stream.x64.it-it.dat stream.x64.x-none.dat; do g "$C/$V/$f" "Office/Data/$V/$f"; done
find . -type f | sort | while read -r f; do echo "$(wc -c < "$f" | tr -d ' ') $f"; done
# Le impronte dei due file grandi, confrontate con quelle viste il 28/12/2026 (gli altri hanno la firma di Microsoft)
if [ "$V" = 16.0.20729.20116 ]; then
  s() { if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -c1-64; }
  [ "$(s "Office/Data/$V/stream.x64.it-it.dat")" = f4922e306f089e79d55fd116f1705ff64fe85eb5a606ab4c60d6cd190b98031d ]
  [ "$(s "Office/Data/$V/stream.x64.x-none.dat")" = b0fafff8956a8cad5d835f6f29e6ee5c882216267b9e0e3489ef4f9f954b0354 ]; echo "impronte uguali"
fi
