#!/bin/bash
# /work/hml: la cartella anathema com'era nella live di quella chiavetta (le stesse righe di chiavetta-completa.yml).
#   $1 = la copia di lavoro del commit della chiavetta
set -euo pipefail
BASE=${1:?serve la cartella con gli script della chiavetta}
mkdir -p /work/hml /work/T
cp -R "$BASE/rootfs-overlay/usr/local/lib/hackmate-live/anathema/." /work/hml/
sed -n '/^I="\$T/,/^log "Compilo la libreria/p' "$BASE/scripts/03-configure-autostart.sh" | sed '$d' > /work/copia.sh
T=/work/T SRC=$BASE sh -eu /work/copia.sh
cp -R /work/T/usr/local/lib/hackmate-live/anathema/intel /work/hml/intel
