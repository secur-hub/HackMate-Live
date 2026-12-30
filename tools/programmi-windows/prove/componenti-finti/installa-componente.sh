#!/bin/bash
# FINTO, per le prove: stessa interfaccia di componenti/installa-componente.sh, ma non scarica niente da nessuna parte.
#   installa-componente.sh CARTELLA_AMBIENTE ID [--accetto-licenza]     codici: 0 ok, 2 licenza non accettata, 3 download, 5 installazione
# Ogni chiamata resta scritta in chiamate.txt accanto allo script: le prove controllano che senza «Accetto» non si arrivi qui.
set -u
Q=$(cd "$(dirname "$0")" && pwd); A=${1:?cartella}; ID=${2:?id}
echo "$(date +%s) $ID ${3:-senza-licenza}" >> "$Q/chiamate.txt"
[ "${3:-}" = "--accetto-licenza" ] || { echo "licenza non accettata: non scarico niente"; exit 2; }
grep -q "\"id\": \"$ID\"" "$Q/catalogo.json" || { echo "componente sconosciuto: $ID"; exit 5; }
[ -d "$A/drive_c/windows/system32" ] || { echo "ambiente non trovato: $A"; exit 5; }
echo "scaricamento finto di $ID"; sleep 1; echo "50%"; sleep 1
[ "$ID" != finto-rotto ] || { echo "scaricamento non riuscito"; exit 3; }
[ "$ID" != finto-vc ] || cp "$Q/hmlfinta.dll" "$A/drive_c/windows/system32/hmlfinta.dll" || exit 5
mkdir -p "$A/componenti-finti" && date > "$A/componenti-finti/$ID" || exit 5
echo "installato $ID"
