#!/bin/bash
# Avvia un programma con il Direct3D di Wine invece di DXMT: è la strada per Office. I giochi non lo usano.
#   office.sh MOTORE PREFISSO PROGRAMMA [ARGOMENTI...]
set -eu
motore=$(cd "$1" && pwd); mkdir -p "$2"; WINEPREFIX=$(cd "$2" && pwd); export WINEPREFIX; shift 2
export WINEDLLPATH_FIRST="$motore/lib/wine-wined3d" WINEMSYNC="${WINEMSYNC:-1}"
exec "$motore/bin/wine" "$@"
