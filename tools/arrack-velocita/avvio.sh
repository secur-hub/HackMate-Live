#!/bin/bash
# Perché l'avvio a freddo dura tanto, e quanto pesano i servizi che partono da soli.   avvio.sh MOTORE PREFISSO CARTELLA
set -u +o pipefail
w=$1; reg=$3; mkdir -p "$reg"; export WINEPREFIX="$reg/pfx" WINEMSYNC=1 WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml=' WINEDEBUG=-all
cp -cRp "$2" "$WINEPREFIX"; spegni() { "$w/bin/wineserver" -k; "$w/bin/wineserver" -w; } 2>/dev/null
ora() { python3 -c 'import time;print(time.time())'; }
spegni; "$w/bin/wine" cmd /c ver > /dev/null 2>&1; spegni
echo "== linea del tempo: per ogni mezzo secondo, quanto scrive ogni programma e le funzioni più frequenti"
WINEDEBUG=+timestamp,+pid,+process,+module,+reg,+service,+setupapi,+ntoskrnl,+file,+plugplay "$w/bin/wine" cmd /c ver > "$reg/tempo.log" 2>&1; spegni
python3 - "$reg/tempo.log" <<'P'
import re, sys, collections
r = re.compile(rb'^\s*(\d+\.\d+):([0-9a-f]+):([0-9a-f]+):(\w+):(\w+):(\w+) ?(.*)'); s = collections.defaultdict(lambda: collections.defaultdict(collections.Counter)); nomi = {}; t0 = u = None; buchi = []
for l in open(sys.argv[1], 'rb'):
    m = r.match(l)
    if not m: continue
    t = float(m[1]); t0 = t0 or t; p = m[2].decode(); f = m[6].decode()
    if f == 'build_module' and p not in nomi and b'.exe' in m[7]: nomi[p] = re.search(rb'([\w]+\.exe)', m[7])[1].decode()
    if u and t - u > .15: buchi.append((t - u, u - t0, p, f, m[7][:110].decode('latin1')))
    u = t; s[int((t - t0) * 2)][p][f] += 1
for k in sorted(s): print(f"{k/2:5.1f} s  " + "; ".join(f"{nomi.get(p,p)[:16]} {sum(c.values())} ({', '.join(f'{a[:26]} {b}' for a, b in c.most_common(2))})" for p, c in sorted(s[k].items(), key=lambda x: -sum(x[1].values()))[:3]))
print("silenzi più lunghi (secondi, a che punto, chi parla dopo):"); [print(f"  {a:.2f} a {b:.1f}: {nomi.get(c,c)} {d} {e}") for a, b, c, d, e in sorted(buchi, reverse=True)[:12]]
P
echo "== campioni di tutti i programmi durante l'avvio (che cosa fanno i fili svegli)"
for q in 3 7; do
    "$w/bin/wine" cmd /c ver > /dev/null 2>&1 & sleep $q
    for p in $(ps -axo pid,command | awk '/\.exe|wineserver/&&!/awk/{print $1}'); do n=$(ps -o command= -p $p | sed 's/.*[\\\/]//' | cut -c1-24); ( sudo sample $p 1 2 -mayDie -file "$reg/c-$q-$p.txt" > /dev/null 2>&1; printf '%s\n' "$n" > "$reg/c-$q-$p.nome" ) & done
    sleep 6; wait; for f in "$reg"/c-$q-*.nome; do echo "-- a $q s: $(cat "$f")"; awk '/Sort by top of stack/{s=1;next} /Binary Images/{s=0} s&&NF' "${f%.nome}.txt" | grep -vE 'mach_msg|kevent|psynch|__select|ulock_wait|read  |semaphore_wait|workq_kernreturn' | sed 's/  */ /g' | cut -c1-100 | head -5; done
    spegni
done
echo "== avvio con meno servizi (secondi, 3 volte, a turno)"
S='HKLM\System\CurrentControlSet\Services'
prepara() { # nome  servizio=Start...
    local n=$1 x; shift; cp -cRp "$WINEPREFIX" "$reg/pfx-$n"; ( export WINEPREFIX="$reg/pfx-$n"; for x in "$@"; do "$w/bin/wine" reg add "$S\\${x%%=*}" /v Start /t REG_DWORD /d "${x#*=}" /f > /dev/null 2>&1 || echo "$n: $x non scritto"; done; "$w/bin/wineserver" -k; "$w/bin/wineserver" -w ); }
prepara tutti; prepara senza-eventlog EventLog=3; prepara senza-rete NDIS=3 nsiproxy=3; prepara senza-plugplay PlugPlay=3; prepara senza-usb wineusb=4 winebth=4; prepara minimo EventLog=3 NDIS=3 nsiproxy=3 PlugPlay=3 wineusb=4 winebth=4
for g in 1 2 3; do for n in tutti senza-eventlog senza-rete senza-plugplay senza-usb minimo; do
    export WINEPREFIX="$reg/pfx-$n"; spegni; a=$(ora); "$w/bin/wine" cmd /c ver > /dev/null 2>&1; b=$(ora); echo "$n $(python3 -c "print(round($b-$a,2))")"; spegni
done; done | sort | awk '{v[$1]=v[$1] " " $2} END {for (n in v) print "  " n ":" v[n]}'
exit 0
