#!/bin/bash
# Quanto dura creare un Windows nuovo, a turno fra i motori.   nuovo.sh GIRI nome=wine...   (dentro la cartella arrack)
set -u; giri=$1; shift; export WINEDEBUG=-all WINEMSYNC=1 WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
d=$(mktemp -d); for g in $(seq "$giri"); do
    [ $((g % 2)) = 1 ] && m=("$@") || m=($(printf '%s\n' "$@" | tail -r))
    for x in "${m[@]}"; do w=${x#*=}; export WINEPREFIX="$d/$g-${x%%=*}"; t=$(python3 -c 'import time;print(time.time())')
        "$w/bin/wine" wineboot --init > /dev/null 2>&1; "$w/bin/wineserver" -w; echo "${x%%=*} $(python3 -c "import time;print(round(time.time()-$t,1))")"; done
done | sort | awk '{v[$1]=v[$1] " " $2} END {for (n in v) print "Windows nuovo, secondi, " n ":" v[n]}'
