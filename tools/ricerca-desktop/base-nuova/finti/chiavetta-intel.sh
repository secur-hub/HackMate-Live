#!/bin/bash
# Al posto di tools/ricerca-igpu/chiavetta-intel.sh nella prova «corredo-finto»: nessun driver, niente di Apple e niente
# rete. Fa solo quello che gli altri passi si aspettano: un'immagine valida, diversa per ogni scheda, con il caricatore e
# l'attesa della copia. Non installa pacchetti apposta: quello che manca deve mancare qui, non nella costruzione vera.
set -euo pipefail
# parte «corredo-rotto»: la rete scritta in /work/finto-rotto non si costruisce, come AnathemaWiFi nella 52465445570
if [ -f /work/finto-rotto ] && [ "${HML_RETE:-0}" = "$(cat /work/finto-rotto)" ]; then
	echo "--- ultime 80 righe di Finto_build.log"; seq -f 'riga %g' 1 79; echo "causa finta: manca un file"; echo "---"; exit 1
fi
export MTOOLS_SKIP_CHECK=1; S=/work/m27/stick; O=$S/stick.img; [ ! -f "$O.originale" ] || O=$O.originale
cp "$O" "$S/finta.tmp"
printf '%s\n' "${HML_MODELLO:-cfl} ${HML_IGPU:-} ${HML_HDMI:-} ${HML_MEMORIA:-} ${HML_RETE:-0} ${HML_AUDIO:-}" > /tmp/finto.txt
mcopy -o -i "$S/finta.tmp" /tmp/finto.txt ::/anathema/finto.txt
[ "${HML_ATTESA_OBBLIGATORIA:-0}" != 1 ] || python3 -I /hml/attesa_grafica.py immagine metti "$S/finta.tmp"
[ -f "$S/stick.img.originale" ] || { cp "$S/stick.img" "$S/originale.tmp"; mv "$S/originale.tmp" "$S/stick.img.originale"; }
mv "$S/finta.tmp" "$S/stick.img"
echo "=== caricatore FINTO: $(cat /tmp/finto.txt)"
