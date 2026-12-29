#!/bin/bash
# Al posto di tools/ricerca-igpu/metal-pezzi.sh nella prova «corredo-finto»: gli attrezzi e l'adattatore veri di questa
# versione (metal-pezzi.sh con HML_SOLO_STRUMENTI=1, niente file di Apple) e i pezzi già fatti della chiavetta 1.12
# (/work/metal-gia-fatto), così la scrittura di Metal sul disco nuovo si prova davvero senza scaricare niente da Apple.
set -euo pipefail
V=/work/metal-gia-fatto
# gli stessi pacchetti che nella costruzione vera ha già messo chiavetta-intel.sh
sed -n '/^log "pacchetti"/,/^$/p' "$V/vero/chiavetta-intel.sh" | sed 1d > /tmp/pacchetti.sh; sh -e /tmp/pacchetti.sh
HML_SOLO_STRUMENTI=1 bash "$V/vero/metal-pezzi.sh"
rm -rf "$W/metal/radice"; cp -a "$V/radice" "$W/metal/"
cp "$W/metal/solo-strumenti/HMLMetalAdattatore.dylib" "$W/metal/radice/usr/lib/HMLMetalAdattatore.dylib"
echo "== diritti dei pezzi e AnathemaAMFI ($ANATHEMA_REV)"
HML_DIRITTI_SEVERO=1 bash "$HML_RICERCA/diritti-amfi/controlla.sh" "$W/metal/anathema" "$W/metal/radice"
echo "== pezzi Metal della chiavetta 1.12: $(find "$W/metal/radice" -type f | wc -l) file; anathema-media di questa versione"
