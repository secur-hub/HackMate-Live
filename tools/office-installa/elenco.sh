#!/bin/bash
# elenco.sh ARCHIVIO: tipo, permessi e impronta di ogni file del motore; l'impronta comprende la firma, che sta dentro i file
set -euo pipefail
t=$(mktemp -d); tar xzf "$1" -C "$t"; cd "$t"
find run pezzi -type l | LC_ALL=C sort | while read -r f; do echo "collegamento $f -> $(readlink "$f")"; done
find run pezzi -type f -print0 | xargs -0 stat -f 'permessi %Lp %N' | LC_ALL=C sort -k3
find run pezzi -type f -print0 | xargs -0 shasum -a 256 | LC_ALL=C sort -k2
find run pezzi -type f \( -name '*.so' -o -name '*.dylib' -o -path '*/bin/*' \) -print0 | while IFS= read -r -d '' f; do codesign --verify "$f" 2>/dev/null && echo "firma valida $f" || echo "firma no $f"; done | LC_ALL=C sort
rm -rf "$t"
