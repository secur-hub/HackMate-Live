#!/bin/bash
# Al posto di tools/ricerca-igpu/metal-pezzi.sh nella prova «corredo-finto»: i pezzi già fatti della chiavetta 1.12
# (/work/metal-gia-fatto), così la scrittura di Metal sul disco nuovo si prova davvero senza scaricare niente.
set -euo pipefail
mkdir -p "$W/metal"; rm -rf "$W/metal/radice"; cp -a /work/metal-gia-fatto/radice /work/metal-gia-fatto/anathema-media "$W/metal/"
echo "== pezzi Metal della chiavetta 1.12: $(find "$W/metal/radice" -type f | wc -l) file"
