#!/bin/sh
# Mette Metal in macOS 27 e fa le prove, con «i» e «m» di NVClean nella cartella metal qui accanto. Si apre con due clic.
# Vale solo nella partenza preparata dalla chiavetta (fase 7). Per tornare indietro: TOGLI-METAL.command, o la voce 5 della chiavetta.
M=$(cd "$(dirname "$0")" && pwd)/metal
echo "Scrivi la password di macOS e premi Invio. Mentre la scrivi non si vede niente: e' giusto."
exec sudo env METAL_GPU="${METAL_GPU:-NVIDIA}" sh -c '
	M=$1; cd /
	if [ -d /private/var/db/anathema-metal/old ]; then sh "$M/i" check || { echo; echo "FERMATI: i file di Metal non sono interi. Fai una foto."; exit 1; }
	else METAL_FOR=26C62 sh "$M/i" || { echo; echo "FERMATI: Metal non e entrato in macOS. Fai una foto."; exit 1; }; fi
	echo; echo "Prima le prove brevi, poi tutte: circa 5 minuti. A un certo punto si apre una finestra per 10 secondi: guardala."
	sh "$M/m" state gate || { echo; echo "FERMATI qui: la scheda non risponde a Metal. Fai una foto."; exit 1; }
	sh "$M/m" && echo "FINITO: TUTTO BENE." || echo "FINITO: qualcosa non va."
	echo "Fai una foto, poi spegni dal menu Apple."' sh "$M"
