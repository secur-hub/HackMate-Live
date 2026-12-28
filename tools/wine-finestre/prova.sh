#!/bin/bash
# Lancia due.exe su un motore pronto e conta i punti da fuori.
#   prova.sh MOTORE BUILD REGISTRI ARCH modo...      BUILD contiene due-ARCH.exe e conta
set -u
m=$1 b=$(cd "$2" && pwd); mkdir -p "$3"; r=$(cd "$3" && pwd); a=$4; shift 4
export WINEPREFIX="$m-pfx" WINEMSYNC=1 WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
for modo in "$@"; do
    d="$r/$a-$modo"; mkdir -p "$d"
    # ogni modo ha il suo tempo: un blocco non ferma gli altri
    "$b/conta" "$d" 100 > "$d/conta.txt" 2>&1 & c=$!
    DYLD_INSERT_LIBRARIES="$b/opengl-processore.dylib" "$m/bin/wine" "$b/due-$a.exe" A "Z:$d" 0 "$modo" > "$d/due.txt" 2> "$d/wine.txt" < /dev/null & w=$!
    wait $c
    for i in 1 2 3 4 5 6 7 8 9 10; do kill -0 $w 2>/dev/null || break; sleep 1; done
    kill -0 $w 2>/dev/null && { echo "HMLR $modo bloccata" >> "$d/due.txt"; }
    "$m/bin/wineserver" -k 2>/dev/null; "$m/bin/wineserver" -w 2>/dev/null; wait $w 2>/dev/null
    echo "== $a $modo"; cat "$d/conta.txt"; grep -a HMLR "$d/due.txt"
    grep -aE 'err:|warn:wgl|Unhandled|not supported|not implemented' "$d/wine.txt" | sort | uniq -c | sort -rn | cut -c1-200 | head -6
done 2>&1 | tr -d '\r' | tee "$r/$a-riepilogo.txt"
