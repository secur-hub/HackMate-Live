#!/bin/bash
# Perché l'avvio a freddo dura tanto: che cosa succede prima e dopo ogni silenzio, e chi aspetta che cosa.
#   avvio.sh MOTORE PREFISSO CARTELLA
set -u +o pipefail
w=$1; reg=$3; mkdir -p "$reg"; export WINEPREFIX="$reg/pfx" WINEMSYNC=1 WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml=' WINEDEBUG=-all
cp -cRp "$2" "$WINEPREFIX"; spegni() { "$w/bin/wineserver" -k; "$w/bin/wineserver" -w; } 2>/dev/null
ora() { python3 -c 'import time;print(time.time())'; }
spegni; "$w/bin/wine" cmd /c ver > /dev/null 2>&1; spegni
echo "nome del Mac: finisce per .local? $(hostname | grep -q '\.local$' && echo si || echo no); server DNS: $(scutil --dns | grep -c 'nameserver\[')"
echo "== silenzi dell'avvio: ultime righe prima e prime righe dopo"
WINEDEBUG=+timestamp,+pid,+process,+loaddll,+dnsapi,+nsi,+iphlpapi,+ndis,+winsock,+ntoskrnl,+service,+plugplay,+driver,+server "$w/bin/wine" cmd /c ver > "$reg/tempo.log" 2>&1; spegni
python3 - "$reg/tempo.log" <<'P'
import re, sys, collections
r = re.compile(rb'^\s*(\d+\.\d+):'); u = t0 = None; prima = collections.deque(maxlen=14); n = dopo = 0
for l in open(sys.argv[1], 'rb'):
    m = r.match(l)
    if not m: continue
    t = float(m[1]); t0 = t0 or t; s = f"  {t-t0:7.3f} " + l[m.end():].decode('latin1').rstrip()[:190]
    if u and t - u > .4 and n < 6: n += 1; print(f"-- silenzio di {t-u:.2f} s a {u-t0:.1f} s", *prima, "  ....", sep="\n"); dopo = 6
    if dopo: print(s); dopo -= 1
    prima.append(s); u = t
P
echo "== pile intere dei programmi mentre aspettano"
"$w/bin/wine" cmd /c ver > /dev/null 2>&1 &
for q in 1 2 3; do sleep 2.6
    for p in $(ps -axo pid,command | awk '/wineboot|winedevice/&&!/awk/{print $1}'); do n=$(ps -o command= -p $p | sed 's/.*[\\\/]//' | cut -c1-24)
        sudo sample $p 1 5 -mayDie -file "$reg/c.txt" > /dev/null 2>&1; echo "-- prova $q: $n"; awk '/^Call graph/{s=1} /^Total number/{s=0} s' "$reg/c.txt" | grep -oE '[A-Za-z_][A-Za-z0-9_$]+  \(in [^)]*\)' | grep -vE 'load address|mach_msg|_pthread_start|thread_start' | awk '!v[$0]++' | head -45 | tr '\n' ';' | sed 's/  (in / (/g'; echo; done; done; wait; spegni
echo "== avvio con il DNS che risponde subito e con quello di prima (secondi)"
s=$(networksetup -listallnetworkservices | tail -n +2 | head -1); d=$(networksetup -getdnsservers "$s" | grep -E '^[0-9]' | tr '\n' ' ')
prova() { for g in 1 2 3; do spegni; a=$(ora); "$w/bin/wine" cmd /c ver > /dev/null 2>&1; python3 -c "print('  $1', round($(ora)-$a,2))"; done; spegni; }
prova normale; sudo networksetup -setdnsservers "$s" 127.0.0.1; sleep 2; prova dns-che-rifiuta; sudo networksetup -setdnsservers "$s" ${d:-Empty}; sleep 2
h=$(hostname); sudo hostname localhost; prova nome-localhost; sudo hostname "$h"
exit 0
