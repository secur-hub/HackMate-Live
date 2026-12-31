#!/bin/bash
# Quanto processore usano Wine e i suoi servizi quando nessuno lavora: secondi di processore di ogni processo in 30 s
# di riposo, e i campioni del più impegnato. Poi lo stesso con il bus SDL di winebus spento («Enable SDL»=0).
#   riposo.sh CARTELLA_WINE PREFISSO CARTELLA_REGISTRI [programma.exe da tenere aperto]
set -u
W=$1; export WINEPREFIX=$2 WINEMSYNC=1 WINEDEBUG=-all; R=$3; P=${4:-}; mkdir -p "$R"; qui=$(cd "$(dirname "$0")" && pwd)
cpu() { ps -axo pid=,time=,command= | python3 -c '
import sys, re
for l in sys.stdin:
    p = l.split(None, 2)
    if len(p) < 3 or not re.search(r"wineserver|[A-Za-z]:\\|\.exe", p[2]) or re.search(r"riposo|sample|python3", p[2]): continue
    s = 0.0
    for x in p[1].split(":"): s = s * 60 + float(x)
    print(p[0], "%.2f" % s, p[2].strip()[:120])'; }
giro() { # nome
    "$W/bin/wineserver" -k 2>/dev/null; "$W/bin/wineserver" -w 2>/dev/null
    "$W/bin/wine" cmd /c ver > /dev/null 2>&1; "$W/bin/wineserver" -p 120
    [ -z "$P" ] || { "$W/bin/wine" "$P" > /dev/null 2>&1 & }
    sleep 15; cpu > "$R/prima-$1.txt"; sleep 30; cpu > "$R/dopo-$1.txt"
    echo "-- $1: secondi di processore in 30 s di riposo"
    awk 'NR==FNR {a[$1]=$2; next} {d=$2-(($1 in a)?a[$1]:0); if (d>=0.01) {c=$0; sub(/^[0-9]+ [0-9.]+ /,"",c); printf "   %6.2f  %s\n", d, substr(c,1,90)}}' "$R/prima-$1.txt" "$R/dopo-$1.txt" | sort -rn | head -12
    q=$(awk 'NR==FNR {a[$1]=$2; next} {d=$2-(($1 in a)?a[$1]:0); print d, $1}' "$R/prima-$1.txt" "$R/dopo-$1.txt" | sort -rn | awk '$1>=0.2 && NR==1 {print $2}')
    if [ -n "$q" ]; then sudo -n sample "$q" 5 1 -mayDie -file "$R/campioni-$1.txt" > /dev/null 2>&1
        echo "   campioni del più impegnato ($(ps -o command= -p "$q" | cut -c1-60)):"
        awk '/Sort by top of stack/{s=1;next} /Binary Images/{s=0} s&&NF' "$R/campioni-$1.txt" | sed 's/  */ /g' | cut -c1-110 | head -12 | sed 's/^/   /'
        python3 "$qui/profilo.py" "$R/campioni-$1.txt" - "$W" 2>/dev/null | head -25 | sed 's/^/   /'
    fi
    "$W/bin/wineserver" -k 2>/dev/null; "$W/bin/wineserver" -w 2>/dev/null; }
giro normale
"$W/bin/wine" reg add 'HKLM\System\CurrentControlSet\Services\winebus' /v 'Enable SDL' /t REG_DWORD /d 0 /f > /dev/null 2>&1
giro senza-sdl
"$W/bin/wine" reg delete 'HKLM\System\CurrentControlSet\Services\winebus' /v 'Enable SDL' /f > /dev/null 2>&1; "$W/bin/wineserver" -w
