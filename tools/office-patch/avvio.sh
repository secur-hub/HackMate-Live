#!/bin/bash
# Quanto ci mette Wine a partire da spento, con e senza le patch 55 e 56.
#   avvio.sh CON SENZA PREFISSI     due motori uguali, tranne dnsapi.dll e wineboot.exe
# Di questo computer si scrive solo se il nome ha un punto e quanto ci mette macOS a cercarlo, mai il nome.
# HOSTS=1, solo su un Mac usa e getta: alla fine aggiunge il nome a /etc/hosts e riprova quello senza patch, per la controprova.
set -u
con=$(cd "$1" && pwd); senza=$(cd "$2" && pwd); mkdir -p "$3"; P=$(cd "$3" && pwd); export WINEDEBUG=-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
ms() { perl -MTime::HiRes=time -e 'printf "%d", time*1000'; }
cerca() { python3 -c 'import socket,time
n=socket.gethostname(); t=time.time()
try: socket.getaddrinfo(n,None,flags=socket.AI_CANONNAME); e="trovato"
except OSError: e="non trovato"
print("NOME punto:", "." in n, "|", e, "in", round((time.time()-t)*1000), "ms")'; }
una() { local m=$2 a b; export WINEPREFIX="$P/$1"; [ -d "$WINEPREFIX" ] || { cp -R "$m/template" "$WINEPREFIX"; "$m/bin/wine" cmd.exe /c exit > /dev/null 2>&1 < /dev/null; }
    "$m/bin/wineserver" -k; "$m/bin/wineserver" -w; sleep 1
    a=$(ms); "$m/bin/wine" cmd.exe /c exit > /dev/null 2>&1 < /dev/null; e=$?; b=$(ms); echo "AVVIO $3 $((b - a)) ms, uscita $e"; "$m/bin/wineserver" -k; "$m/bin/wineserver" -w; }
cerca; cerca
for i in 1 2 3 4 5 6; do una senza "$senza" "senza"; una con "$con" "con"; done
if [ "${HOSTS:-}" = 1 ]; then
    sudo cp /etc/hosts /etc/hosts.prima; n=$(hostname); printf '127.0.0.1 %s\n::1 %s\n' "$n" "$n" | sudo tee -a /etc/hosts > /dev/null; sudo dscacheutil -flushcache; sudo killall -HUP mDNSResponder; sleep 2; cerca
    for i in 1 2 3; do una senza "$senza" "senza, nome in hosts"; una con "$con" "con, nome in hosts"; done
    sudo cp /etc/hosts.prima /etc/hosts; sudo dscacheutil -flushcache; sudo killall -HUP mDNSResponder; sleep 2; cerca     # com'era, per le prove che seguono
fi
echo "AVVIO FINITO"
