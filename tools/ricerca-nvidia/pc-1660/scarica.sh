#!/bin/bash
# Un artifact di un'altra prova, con qualche tentativo.   scarica.sh PROVA NOME CARTELLA      (GH_TOKEN, GITHUB_REPOSITORY)
set -euo pipefail
for t in 1 2 3 4; do
	rm -rf "${3:?}"; gh run download "$1" -R "$GITHUB_REPOSITORY" -n "$2" -D "$3" && exit 0; [ $t = 4 ] || sleep $((t * 20))
done
echo "::error::$2 della prova $1 non si scarica."; exit 1
