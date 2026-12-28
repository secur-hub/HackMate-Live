#!/bin/bash
# scarica.sh CARTELLA: l'ultima versione di Microsoft 365 (canale corrente, 64 bit, italiano), solo dal sito di Microsoft.
set -euo pipefail
V=${OFFICE_VERSIONE:?}; mkdir -p "$1/Office/Data/$V"; cd "$1"
C=https://officecdn.microsoft.com/pr/492350F6-3A01-4F97-B9C0-C7C6DDF67D60/Office/Data
p() { curl -fsSL --retry 5 --retry-delay 5 -o "$2" "$1" || { echo "non scaricato: ${1##*/}"; return 1; }; }
p https://officecdn.microsoft.com/pr/wsus/setup.exe setup.exe
p "$C/v64_$V.cab" "Office/Data/v64_$V.cab"; cp "Office/Data/v64_$V.cab" Office/Data/v64.cab
for f in i640.cab i640.cab.cat i641040.cab s640.cab s641040.cab sp641040.cab i320.cab i321040.cab \
  stream.x64.it-it.dat stream.x64.it-it.dat.cat stream.x64.x-none.dat.cat stream.x64.x-none.dat; do p "$C/$V/$f" "Office/Data/$V/$f"; done
find . -type f | sort | while read -r f; do echo "$(wc -c < "$f" | tr -d ' ') $f"; done
