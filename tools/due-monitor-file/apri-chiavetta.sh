#!/bin/bash
# Apre la chiavetta completa con cui è stato installato il PC (artifact cifrato della nostra run, niente da Apple) e la monta
# in /work/ch. Prepara anche gli script di quella versione: /work/hml, uguale alla cartella anathema della live.
#   CHIAVE, SETTE_ZIP, GH_TOKEN, CHIAVETTA_DA; $1 = la copia di lavoro del commit di quella chiavetta
set -euo pipefail
BASE=${1:?serve la cartella con gli script della chiavetta}
mkdir -p /work/arc /work/ch
gh run download "$CHIAVETTA_DA" -R "$GITHUB_REPOSITORY" -n PERSONALE-cifrato-chiavetta-completa -D /work/arc
LC_ALL=C.UTF-8 "$SETTE_ZIP" x -y -bso0 -bsp0 -p"$CHIAVE" -o/work/arc /work/arc/hackmate-live-macos27.7z hackmate-live-macos27.img
rm -f /work/arc/*.7z
L=$(sudo losetup --find --show -P /work/arc/hackmate-live-macos27.img)
echo "$L" > /work/loop; sudo udevadm settle || true
p=
for x in "$L"p*; do [ "$(sudo blkid -p -o value -s LABEL "$x" 2>/dev/null)" != HML-MACOS27 ] || p=$x; done
[ -b "$p" ] || { echo "::error::nella chiavetta manca la partizione HML-MACOS27"; exit 1; }
sudo mount "$p" /work/ch
M=/work/ch/alpine/work/m27
sudo test -f $M/stick/stick.img && sudo test -f $M/target_uuid && sudo test -f "$M/corredo/$CARICATORE"
[ "$(sudo cat $M/corredo/anathema)" = "$ANATHEMA_REV" ] || { echo "::error::la chiavetta è di un'altra versione di Anathema"; exit 1; }
# gli script della live di quella versione (le stesse righe di chiavetta-completa.yml)
mkdir -p /work/hml /work/T
cp -R "$BASE/rootfs-overlay/usr/local/lib/hackmate-live/anathema/." /work/hml/
sed -n '/^I="\$T/,/^log "Compilo la libreria/p' "$BASE/scripts/03-configure-autostart.sh" | sed '$d' > /work/copia.sh
T=/work/T SRC=$BASE sh -eu /work/copia.sh
cp -R /work/T/usr/local/lib/hackmate-live/anathema/intel /work/hml/intel
df -h /work | tail -1
