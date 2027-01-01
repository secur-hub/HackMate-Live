#!/bin/bash
# Una partita registrata di vkQuake (dati liberi di LibreQuake) fotografata ogni 8 secondi mentre si gioca: la scena si deve vedere.   partita.sh MOTORE PROGRAMMI FOTO
set -u; M=$(cd "$1" && pwd); P=$(cd "$2" && pwd); mkdir -p "$3"; F=$(cd "$3" && pwd); q=$(cd "$(dirname "$0")" && pwd); K=$(mktemp -d); e=0
clang -arch x86_64 -fobjc-arc -O2 -Wno-deprecated-declarations -o "$K/colori" "$q/colori.m" -framework Cocoa || exit 1
export WINEPREFIX="$K/pfx" WINEMSYNC=1 WINEDEBUG=-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml=' DXMT_LOG_PATH=none; cp -R "$M/template" "$WINEPREFIX"; cd "$P/vkquake" || exit 1
for modo in "-window -width 800 -height 600" "-fullscreen"; do
    # shellcheck disable=SC2086
    DYLD_INSERT_LIBRARIES="$M/lib/winbridge.dylib" "$M/bin/wine" vkQuake.exe -condebug -nosound $modo +vid_vsync 0 +timedemo demo1 > /dev/null 2>&1 < /dev/null & p=$!; buone=0
    for i in 1 2 3 4 5 6; do sleep 8; find "$WINEPREFIX/drive_c/users" -name qconsole.log -exec cat {} + | grep -aqE 'frames .*seconds .*fps' && { echo "  finita prima della foto $i"; break; }
        v=$("$K/colori" "$F" "partita${modo%% *}-$i" | grep -a vkQuake | head -1); echo "  ${modo%% *}, $((i * 8)) s: $v"; echo "$v" | awk '{split($3, b, "="); split($6, d, "="); exit !(b[2] < 50 && d[2] >= 25)}' && buone=$((buone + 1)); done
    if [ $buone -ge 3 ]; then echo "ok  partita ${modo%% *}: $buone foto con una scena"; else echo "NO  partita ${modo%% *}: $buone foto con una scena"; e=1; fi
    kill $p 2>/dev/null; "$M/bin/wineserver" -k; "$M/bin/wineserver" -w; wait $p 2>/dev/null; find "$WINEPREFIX/drive_c/users" -name qconsole.log -delete
done
exit $e
