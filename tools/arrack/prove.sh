#!/bin/bash
# Lancia le prove di Arrack su un motore già pronto (engine/run) e scrive un riepilogo.
#   prove.sh CARTELLA_ARRACK NOME      NOME: «originale» o «corretto», solo per i registri
# Le prove che hanno bisogno di Steam non si fanno: qui Steam non c'è, si usa il finto Steam di Arrack.
set -u
cd "$1" || exit 1; nome=$2; reg="$PWD/registri/$nome"; mkdir -p "$reg"; : > "$reg/riepilogo.txt"
esito() { # nome secondi comando...
    local n=$1 s=$2 p k rc; shift 2
    "$@" > "$reg/$n.log" 2>&1 < /dev/null & p=$!
    ( sleep "$s"; kill $p 2>/dev/null ) > /dev/null 2>&1 & k=$!
    disown $k; wait $p; rc=$?; kill $k 2>/dev/null
    printf '%-28s %s\n' "$n" "$([ $rc = 0 ] && echo RIUSCITA || echo "NO (uscita $rc)")" | tee -a "$reg/riepilogo.txt"
    grep -E '^(ok|FAIL|PASS|cpus=|adapter|centre|== |[0-9]+/[0-9]+ checks)|FAIL' "$reg/$n.log" | cut -c1-200 | head -25 | sed 's/^/     /'
}
export WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
export WINEPREFIX="$PWD/build/testpfx"
rm -rf "$PWD/build/testpfx"; cp -R engine/run/template "$PWD/build/testpfx"
wine() { DYLD_INSERT_LIBRARIES="$PWD/build/winbridge.dylib" engine/run/bin/wine "$@"; }

esito avvio-wine 60 wine cmd /c ver
# WINEMSYNC lo legge wineserver quando nasce: fra una prova e l'altra va spento, se no vale quello di prima.
spegni() { engine/run/bin/wineserver -k 2>/dev/null; engine/run/bin/wineserver -w 2>/dev/null; }
for v in 0 1; do
    export WINEMSYNC=$v; spegni; esito "sync-msync$v" 90 wine build/sync.exe
    # Il file condiviso di msync è già cancellato, ma wineserver lo tiene aperto: dice se la correzione lavora davvero.
    echo "     msync$v, file condiviso aperto: $(lsof -c wineserver 2>/dev/null | grep -c darwin_msync)"
    for g in 2 3; do spegni; esito "velocita-msync$v-$g" 60 wine build/sync.exe speed; done
done
spegni
esito display 60 wine build/displays.exe 15 4
esito ponte-steam-finto 90 make test-bridge
esito script-di-installazione 150 make test-setup
esito tasto-gioca 180 make test-play
if [ "${GPU:-0}" = 1 ]; then
    esito d3d11 100 make test-gpu
    for t in clear cbuffer uploads rebind loops; do esito "d3d11-$t" 90 wine build/$t.exe; done
    esito d3d11-tess 120 wine build/tess.exe
fi
engine/run/bin/wineserver -k 2>/dev/null
echo "== $nome"; cat "$reg/riepilogo.txt"
