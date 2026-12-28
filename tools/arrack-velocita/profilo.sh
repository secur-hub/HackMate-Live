#!/bin/bash
# Dove va il tempo: giri verso wineserver, linea del tempo dell'avvio, campioni dei programmi mentre lavorano.
#   profilo.sh MOTORE PREFISSO misure.exe CARTELLA_REGISTRI      Stampa solo nomi di funzioni e numeri.
set -u +o pipefail
w=$1; exe=$3; reg=$4; mkdir -p "$reg"; export WINEPREFIX="$reg/pfx" WINEMSYNC=1 WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
cp -cR "$2" "$WINEPREFIX"; spegni() { "$w/bin/wineserver" -k; "$w/bin/wineserver" -w; } 2>/dev/null
conta() { grep -aoE '[0-9a-f]{4}: [a-z_0-9]+\(' "$1" | awk '{print $2}' | sort | uniq -c | sort -rn; }
spegni; WINEDEBUG=-all "$w/bin/wine" cmd /c ver >/dev/null 2>&1; spegni
echo "== avvio a freddo: richieste a wineserver"
WINEDEBUG=+server,+timestamp,+pid "$w/bin/wine" cmd /c ver > "$reg/freddo.log" 2>&1; "$w/bin/wineserver" -w
conta "$reg/freddo.log" > "$reg/freddo.txt"; awk '{s+=$1} END {print "  in tutto", s}' "$reg/freddo.txt"; head -25 "$reg/freddo.txt"
echo "== avvio a freddo: chi parte e quando (secondi, programma)"
spegni; WINEDEBUG=+timestamp,+pid,+process "$w/bin/wine" cmd /c ver 2>&1 | grep -aE 'CreateProcessInternalW.*(app|cmd)|Started process|exited|ExitProcess' | cut -c1-170 | head -50; "$w/bin/wineserver" -w
echo "== avvio a caldo: richieste"
WINEDEBUG=-all "$w/bin/wine" "$exe" tieni 60 >/dev/null 2>&1 & sleep 5
WINEDEBUG=+server "$w/bin/wine" cmd /c ver > "$reg/caldo.log" 2>&1; conta "$reg/caldo.log" > "$reg/caldo.txt"; awk '{s+=$1} END {print "  in tutto", s}' "$reg/caldo.txt"; head -12 "$reg/caldo.txt"
WINEDEBUG=+timestamp,+loaddll "$w/bin/wine" cmd /c ver 2>&1 | grep -aE 'Loaded|ver|Windows' | cut -c1-120 | sed -n '1,4p;$p'
spegni
campiona() { # nome secondi pid
    sudo sample "$3" "$2" 1 -mayDie -file "$reg/$1.txt" >/dev/null 2>&1
    echo "-- $1"; awk '/Sort by top of stack/{s=1;next} /Binary Images/{s=0} s&&NF' "$reg/$1.txt" | sed 's/  */ /g' | cut -c1-110 | head -14
}
export WINEDEBUG=-all
for g in sinc processi file memoria messaggi gdi registro; do
    "$w/bin/wine" "$exe" $g > "$reg/mis-$g.txt" 2>/dev/null & sleep 2.2
    p=$(pgrep -n -f 'misure.exe'); s=$(pgrep -n wineserver)
    echo "== campione durante «${g}» (programma $p, wineserver $s)"
    [ -n "$p" ] && campiona "$g-programma" 3 "$p" & [ -n "$s" ] && campiona "$g-wineserver" 3 "$s" & wait %2 %3 2>/dev/null; wait
done
spegni
echo "== chiamate di sistema (dtruss, se il Mac lo permette)"
"$w/bin/wine" "$exe" sistema messaggi > /dev/null 2>&1 & sleep 1.5; sudo -n timeout 5 dtruss -c -p "$(pgrep -n wineserver)" 2>&1 | grep -v '^SYSCALL' | sort -k2 -rn 2>/dev/null | head -12; wait
spegni; exit 0
