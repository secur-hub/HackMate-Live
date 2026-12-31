#!/bin/bash
# Su Linux, con il Wine della distribuzione e uno schermo finto: le pagine del finto installatore si riconoscono e si premono, e Steam non c'entra.
#   prova-linux.sh NOSTRI
set -uo pipefail
N=$(cd "$1" && pwd); S=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d); export WINEPREFIX="$T/w" WINEDEBUG=-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree=d;mshtml=d'
tocca() { wine "$N/steam/tocca.exe" "$@" 2> /dev/null; }
foto_pagina() { echo "  foto $1"; }
wineboot -i > /dev/null 2>&1; . "$S/pagine.sh"; e=0
wine "$N/steam/SteamSetup-finto.exe" > /dev/null 2>&1 &
segui_pagine SteamSetup-finto.exe 120 || e=1
for _ in $(seq 15); do sleep 1; tocca finestre | tr -d '\r' > "$T/f.txt"; ! grep -qi '^steam.exe|' "$T/f.txt" || break; done; cat "$T/f.txt"
grep -qi '^steam.exe|.*HackMate prova' "$T/f.txt" || { echo "NO il programma non si è aperto da solo"; e=1; }
tocca chiudi steam.exe; sleep 3; ! tocca finestre | grep -qi '^steam.exe|' || { echo "NO non si chiude"; e=1; }
# l'app decide con il codice di «reg query»: 1 se il valore manca, 0 se c'è
C='HKCU\Software\Valve\Steam'; wine reg query "$C" /v GPUAccelWebViewsV3 > /dev/null 2>&1; r=$?; wine reg add "$C" /v GPUAccelWebViewsV3 /t REG_DWORD /d 0 /f > /dev/null 2>&1; r="$r $?"; wine reg query "$C" /v GPUAccelWebViewsV3 2> /dev/null | grep -q 0x0; r="$r $?"
echo "registro: $r"; [ "$r" = "1 0 0" ] || { echo "NO registro"; e=1; }
wineserver -k; [ $e = 0 ] && echo "PAGINE: tutto bene"; exit $e
