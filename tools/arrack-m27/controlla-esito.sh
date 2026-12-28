#!/bin/bash
# controlla-esito.sh FILE UTENTE: l'esito è completo e non contiene il nome dell'utente né percorsi personali
set -u
for x in '^FINE$' '^RIASSUNTO: ' '^NUMERI ' '^riuscite:'; do grep -q "$x" "$1" || { echo "::error::nell'esito manca $x"; exit 1; }; done
if grep -nE 'Users[/\\]+' "$1" | grep -vE 'Users[/\\]+utente'; then echo "::error::percorsi personali nell'esito"; exit 1; fi
if tr A-Z a-z < "$1" | grep -nwF -- "$(printf %s "$2" | tr A-Z a-z)"; then echo "::error::c'è il nome dell'utente nell'esito"; exit 1; fi
echo "esito completo, senza nomi né percorsi personali"
