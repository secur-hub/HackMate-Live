#!/bin/bash
# Le prove dei difetti minori su un motore.   prova-minori.sh MOTORE PROGRAMMI REGISTRI NOME [solo-altre]
set -u
motore=$(cd "$1" && pwd); prog=$(cd "$2" && pwd); mkdir -p "$3"; reg=$(cd "$3" && pwd); nome=$4; solo=${5:-}
w="$motore/bin/wine"; [ -x "$w" ] || w="$motore/bin/wine64"; ws="$motore/bin/wineserver"
export WINEPREFIX="$reg/pfx-$nome" WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
if [ -d "$motore/template" ]; then cp -R "$motore/template" "$WINEPREFIX"; else mkdir -p "$WINEPREFIX"; fi
"$w" wineboot -u > "$reg/$nome-avvio.log" 2>&1 < /dev/null; "$w" reg add 'HKCU\Software\Wine\WineDbg' /v ShowCrashDialog /t REG_DWORD /d 0 /f > /dev/null 2>&1 < /dev/null; "$ws" -w
r="$reg/$nome.txt"; : > "$r"
gira() { echo "== $nome: $*" >> "$r"; "$w" "$prog/$@" >> "$r" 2>> "$reg/$nome.log" < /dev/null; }
( WINEDEBUG=err+all,fixme+all; export WINEDEBUG; gira prova-minori64.exe altre ); gira prova-minori32.exe altre
if [ -z "$solo" ]; then
    "$ws" -w; export WINEDEBUG=err+all,fixme-all,+schedsvc
    gira prova-minori64.exe prima 'C:\attivita.txt'
    # Finita l'ultima finestra Wine si deve spegnere: il servizio non lo tiene acceso.
    t=$(date +%s); "$ws" -w & a=$!; ( sleep 40; "$ws" -k ) > /dev/null 2>&1 & k=$!; wait $a; t=$(( $(date +%s) - t )); kill $k 2> /dev/null
    if [ $t -lt 30 ]; then echo "ok wine-si-spegne                dopo $t s" >> "$r"; else echo "NO wine-si-spegne                ancora acceso dopo $t s" >> "$r"; fi
    sleep $(( t < 25 ? 25 - t : 1 ))      # qui passa l'orario delle due attività da perdere
    gira prova-minori64.exe dopo 'C:\attivita.txt'
    cp "$WINEPREFIX/drive_c/attivita.txt" "$reg/$nome-attivita.txt"
fi
"$ws" -k; "$ws" -w; tr -d '\r' < "$r" > "$r.n"; mv "$r.n" "$r"; cat "$r"
[ -n "$solo" ] || { [ "$(grep -c 'prove riuscite, 0 no' "$r")" = 4 ] && ! grep -q '^NO ' "$r"; }
