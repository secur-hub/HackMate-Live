#!/bin/bash
# Le prove dei difetti minori su un motore.   prova-minori.sh MOTORE PROGRAMMI REGISTRI NOME [solo-altre|attivita|prima]
#   attivita: soltanto le attività pianificate; prima: soltanto la prima delle due sessioni, con il costo del controllo di rete
set -u
motore=$(cd "$1" && pwd); prog=$(cd "$2" && pwd); mkdir -p "$3"; reg=$(cd "$3" && pwd); nome=$4; solo=${5:-}
w="$motore/bin/wine"; [ -x "$w" ] || w="$motore/bin/wine64"; ws="$motore/bin/wineserver"
export WINEPREFIX="$reg/pfx-$nome" WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
if [ -d "$motore/template" ]; then cp -R "$motore/template" "$WINEPREFIX"; else mkdir -p "$WINEPREFIX"; fi
"$w" wineboot -u > "$reg/$nome-avvio.log" 2>&1 < /dev/null; "$w" reg add 'HKCU\Software\Wine\WineDbg' /v ShowCrashDialog /t REG_DWORD /d 0 /f > /dev/null 2>&1 < /dev/null; "$ws" -w
r="$reg/$nome.txt"; : > "$r"
carico() { { echo "-- $1: $(uptime | sed 's/.*load/load/')"; if [ "$(uname)" = Darwin ]; then ps -Aco pcpu,comm -r; else ps -Ao pcpu,comm --sort=-pcpu; fi | sed -n 2,6p; } >> "$r"; }
gira() { echo "== $nome: $*" >> "$r"; "$w" "$prog/$@" >> "$r" 2>> "$reg/$nome.log" < /dev/null; }
carico 'appena creato il prefisso'
case $solo in
    ''|solo-altre) ( WINEDEBUG=err+all,fixme+all; export WINEDEBUG; gira prova-minori64.exe altre ); gira prova-minori32.exe altre;;
    *) for i in 1 2; do gira prova-minori64.exe costo $i; "$ws" -k; "$ws" -w; done;;
esac
if [ "$solo" != solo-altre ]; then
    "$ws" -w; export WINEDEBUG=err+all,fixme-all,+schedsvc,+timestamp
    gira prova-minori64.exe prima 'C:\attivita.txt'
if [ "$solo" != prima ]; then
    # Finita l'ultima finestra Wine si deve spegnere: il servizio non lo tiene acceso.
    t=$(date +%s); "$ws" -w & a=$!; ( sleep 40; "$ws" -k ) > /dev/null 2>&1 & k=$!; wait $a; t=$(( $(date +%s) - t )); kill $k 2> /dev/null
    if [ $t -lt 30 ]; then echo "ok wine-si-spegne                dopo $t s" >> "$r"; else echo "NO wine-si-spegne                ancora acceso dopo $t s" >> "$r"; fi
    sleep $(( t < 25 ? 25 - t : 1 ))      # qui passa l'orario delle due attività da perdere
    gira prova-minori64.exe dopo 'C:\attivita.txt'
    cp "$WINEPREFIX/drive_c/attivita.txt" "$reg/$nome-attivita.txt"
    cp "$reg/$nome.log" "$reg/$nome-attivita.log"; carico 'alla fine'
fi
if [ -z "$solo" ]; then
    gira prova-minori32.exe foto 8; gira prova-minori64.exe foto 8
    if [ "$(uname)" = Linux ] && unshare -rn true 2> /dev/null; then        # una sessione di Wine in un posto senza rete
        "$ws" -k; "$ws" -w; export w prog ws; echo "== $nome: senza rete" >> "$r"
        unshare -rn bash -c '"$w" "$prog/prova-minori64.exe" rete "C:\rete.txt"; "$ws" -k; "$ws" -w' >> "$r" 2>> "$reg/$nome.log" < /dev/null
    fi
fi
fi
"$ws" -k; "$ws" -w; tr -d '\r' < "$r" > "$r.n"; mv "$r.n" "$r"; cat "$r"
[ "$solo" = solo-altre ] || { [ "$(grep -c 'prove riuscite, 0 no' "$r")" = "$(grep -c '^== ' "$r")" ] && ! grep -q '^NO ' "$r"; }
