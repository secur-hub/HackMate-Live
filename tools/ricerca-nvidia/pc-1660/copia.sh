#!/bin/bash
# Prende la copia personale cifrata di macOS 27 da una prova anathema-prova e la apre in /work/m27. Non scarica da Apple.
#   copia.sh NUMERO_DELLA_PROVA      variabili: GH_TOKEN, HML_CHIAVE (segreto, mai stampato), ANATHEMA_REV
set -euo pipefail
for t in 1 2 3; do
	rm -rf /work/copia; gh run download "$1" -R "$GITHUB_REPOSITORY" -n PERSONALE-cifrato-anathema-risultato-finale -D /work/copia && break
	[ $t -lt 3 ] || { echo "::error::La copia non si scarica."; exit 1; }; sleep 20
done
f=$(ls /work/copia/*.aes)
sudo --preserve-env=HML_CHIAVE docker run --rm -e HML_CHIAVE -e ANATHEMA_REV="$ANATHEMA_REV" -v /work:/work \
	-v "$PWD/rootfs-overlay/usr/local/lib/hackmate-live/anathema:/hml:ro" alpine:3.25 \
	sh -c 'apk add -q --no-cache bash >/dev/null && exec bash /hml/costruisci-in-alpine.sh importa risultato "$0"' "$f" | tail -5
rm -rf /work/copia; sudo test -s /work/m27/target_uuid
