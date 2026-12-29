#!/bin/bash
# I disegnatori Direct2D creati e buttati, a 64 e 32 bit: disegno, memoria, chiusura e più fili.   durata.sh CARTELLA REGISTRI "varianti"
set -u
W=$(cd "$1" && pwd); mkdir -p "$2"; R=$(cd "$2" && pwd); M="$W/motore"; male=0
export WINEPREFIX="$W/pfx-durata" WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml=' WINEDEBUG=err+all,fixme-all WINEMSYNC=1 WINEDLLPATH_FIRST="$M/lib/wine-wined3d"
[ -d "$WINEPREFIX" ] || cp -R "$M/template" "$WINEPREFIX"
"$M/bin/wine" reg add 'HKCU\Software\Wine\Mac Driver' /v AllowSoftwareRendering /d y /f > /dev/null 2>&1; "$M/bin/wineserver" -p900
for v in $3; do
    while IFS=: read -r a s x; do for d in "$M/lib/wine/$a-windows" "$WINEPREFIX/drive_c/windows/$s"; do cp "$W/d2d1-$v$x.dll" "$d/d2d1.nuovo" && mv -f "$d/d2d1.nuovo" "$d/d2d1.dll" || male=1; done; done <<< $'x86_64:system32:\ni386:syswow64:-32'
    for b in 64 32; do for q in "butta 240" "chiudi 30" "suo 40" "fili 8" "insieme 20"; do
        read -r m n <<< "$q"; f="$R/durata-$v-$b-$m.txt"; echo "== d2d1 $v, $b bit, $m $n"; da=$SECONDS
        DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib" "$M/bin/wine" "$W/durata$b.exe" $m $n > "$f" 2> "${f%.txt}.log" < /dev/null & p=$!; visti=0
        while kill -0 $p 2>/dev/null; do      # la memoria vista dal Mac, a ogni punto segnato dal programma
            k=$(grep -c '^PUNTO' "$f"); [ "$k" = $visti ] || { visti=$k; echo "   $(grep '^PUNTO' "$f" | tail -1 | tr -d '\r') | dal Mac $(ps -axo rss=,command= | awk -v e="durata$b.exe" 'index($0,e)&&!/awk/{if($1>m)m=$1} END{printf "%.0f",m/1024}') MB"; }
            [ $((SECONDS - da)) -lt 900 ] || { echo "NO fermo da 15 minuti"; "$M/bin/wineserver" -k; "$M/bin/wineserver" -p900; }; sleep 0.2; done
        wait $p; u=$?; grep -vE '^PUNTO' "$f" | tr -d '\r' | sed 's/^/   /'; echo "   uscita $u, $((SECONDS - da)) s"; [ $u = 0 ] || { male=1; grep -aE 'err:' "${f%.txt}.log" | sort | uniq -c | sort -rn | head -5 | cut -c1-200; }
    done; done
done
"$M/bin/wineserver" -k; echo "DURATA FINITA, male=$male"; exit $male
