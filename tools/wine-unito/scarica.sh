#!/bin/bash
# Prende un artifact di un altro giro, con quattro tentativi: un buco di rete non deve buttare via un lavoro.   scarica.sh GIRO NOME [CARTELLA]
set -u; dove=${3:-.}
for i in 1 2 3 4; do
    t=$(mktemp -d)
    if gh run download "$1" -R "$GITHUB_REPOSITORY" -n "$2" -D "$t"; then mkdir -p "$dove" && cp -R "$t/." "$dove/"; exit; fi
    echo "tentativo $i: $2 del giro $1 non scaricato"; [ $i = 4 ] || sleep $((i * 30))
done
echo "::error::$2 del giro $1 non si scarica"; exit 1
