#!/bin/bash
# Ripete una prova della serie Office per trovare un blocco raro (giro 52282155724: 21-sfumatura a 32 bit, una volta).
#   ripeti.sh MOTORE PROGRAMMI VOLTE PROVA...       usa GRAFICA e WINEDLLPATH_FIRST come prova.sh; se si blocca scrive dove sta ogni filo
set -u; motore=$(cd "$1" && pwd); P=$(cd "$2" && pwd); volte=$3; shift 3; T=$(mktemp -d); export WINEPREFIX="$T/pfx" WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
cp -R "$motore/template" "$WINEPREFIX"; "$motore/bin/wine" reg add 'HKCU\Software\Wine\Mac Driver' /v AllowSoftwareRendering /d y /f > /dev/null 2>&1; bloccate=0; sbagliate=0
for p in "$@"; do for b in 32 64; do
    n=0; t0=$SECONDS
    for i in $(seq "$volte"); do
        env DYLD_INSERT_LIBRARIES="$GRAFICA" "$motore/bin/wine" "$P/prove$b.exe" "$p" > "$T/o.txt" 2> "$T/e.txt" < /dev/null & w=$!
        k=0; while kill -0 $w 2>/dev/null && [ $k -lt 300 ]; do sleep 0.1; k=$((k+1)); done
        if [ $k -ge 300 ]; then
            bloccate=$((bloccate+1)); echo "BLOCCATA $p, $b bit, giro $i; ultime righe:"; tail -2 "$T/o.txt" | tr -d '\r'
            if [ $bloccate -le 4 ]; then for q in $(pgrep -f "prove$b.exe"); do sample "$q" 2 -mayDie -file "$T/s.txt" > /dev/null 2>&1; grep -E 'Thread_|\(in ' "$T/s.txt" | cut -c1-170 | head -90; done; fi
            kill -9 $w 2>/dev/null; "$motore/bin/wineserver" -k; "$motore/bin/wineserver" -w
        else wait $w && n=$((n+1)) || { sbagliate=$((sbagliate+1)); echo "SBAGLIATA $p, $b bit, giro $i"; tail -3 "$T/o.txt" | tr -d '\r'; }; fi
    done; echo "$p, $b bit: $n riuscite su $volte in $((SECONDS-t0)) s"
done; done
"$motore/bin/wineserver" -k; "$motore/bin/wineserver" -w; echo "ripetute: bloccate $bloccate, sbagliate $sbagliate"; [ $((bloccate+sbagliate)) = 0 ]
