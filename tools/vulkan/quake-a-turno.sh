#!/bin/bash
# vkQuake a schermo intero, a turno con due motori: la partita registrata finisce sempre? E se no, si è fermata la scheda grafica (GPU Hang di Metal)?
#   quake-a-turno.sh PROGRAMMI REGISTRI GIRI NOME=MOTORE NOME=MOTORE
set -u; P=$(cd "$1" && pwd); mkdir -p "$2"; R=$(cd "$2" && pwd); G=$3; shift 3
export WINEMSYNC=1 WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml=' DXMT_LOG_PATH=none
for x in "$@"; do cp -cR "${x#*=}/template" "$PWD/pfx-q-${x%%=*}"; done
for g in $(seq "$G"); do for x in "$@"; do
    N=${x%%=*}; M=${x#*=}; export WINEPREFIX="$PWD/pfx-q-$N"; L="$R/quake-$N-$g.txt"; find "$WINEPREFIX/drive_c/users" -name qconsole.log -delete
    (cd "$P/vkquake" && exec perl -e 'alarm shift; exec @ARGV' 420 "$M/bin/wine" vkQuake.exe -condebug -nosound -fullscreen +vid_vsync 0 +timedemo demo1 > "$L" 2>&1 < /dev/null) & p=$!; i=0; f=
    until [ -n "$f" ] || ! kill -0 $p 2>/dev/null || [ $i -ge 400 ]; do sleep 2; i=$((i + 2)); f=$(find "$WINEPREFIX/drive_c/users" -name qconsole.log -exec cat {} + 2>/dev/null | tr -d '\r' | grep -aE '^[0-9]+ frames' | head -1); [ -z "$(grep -a 'GPU Hang' "$L")" ] || break; done
    h=$(grep -ac 'GPU Hang' "$L"); if [ -n "$f" ]; then e=finita; elif [ "$h" != 0 ]; then e="scheda grafica ferma"; else e="non finita"; fi
    echo "QUAKE $N giro $g: $e; ${f:-$i s}"; echo "$N|$e" >> "$R/quake.txt"; kill $p 2>/dev/null; "$M/bin/wineserver" -k; "$M/bin/wineserver" -w; wait $p 2>/dev/null; sleep 5
done; done
sort "$R/quake.txt" | uniq -c | sed 's/^/CONTA /'
