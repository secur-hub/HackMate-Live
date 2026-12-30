#!/bin/bash
# Apre una chiavetta completa (artifact cifrato di una nostra run, niente da Apple) e la monta in /work/ch.
#   $1 = numero della run; CHIAVE, SETTE_ZIP, GH_TOKEN
set -euo pipefail
RUN=${1:?serve il numero della run}
mkdir -p /work/arc /work/ch
gh run download "$RUN" -R "$GITHUB_REPOSITORY" -n PERSONALE-cifrato-chiavetta-completa -D /work/arc
LC_ALL=C.UTF-8 "$SETTE_ZIP" x -y -bso0 -bsp0 -p"$CHIAVE" -o/work/arc /work/arc/hackmate-live-macos27.7z hackmate-live-macos27.img
rm -f /work/arc/*.7z
L=$(sudo losetup --find --show -P /work/arc/hackmate-live-macos27.img)
echo "$L" > /work/loop; sudo udevadm settle || true
p=
for x in "$L"p*; do [ "$(sudo blkid -p -o value -s LABEL "$x" 2>/dev/null)" != HML-MACOS27 ] || p=$x; done
[ -b "$p" ] || { echo "::error::nella chiavetta manca la partizione HML-MACOS27"; exit 1; }
sudo mount "$p" /work/ch
M=/work/ch/alpine/work/m27
sudo test -f $M/stick/stick.img && sudo test -f $M/target_uuid
[ "$(sudo cat $M/corredo/anathema)" = "$ANATHEMA_REV" ] || { echo "::error::la chiavetta $RUN è di un'altra versione di Anathema"; exit 1; }
df -h /work | tail -1
