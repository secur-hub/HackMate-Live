#!/bin/bash
# La stessa prova della serie Office ripetuta con più motori, a turno, sullo stesso Mac.   ripeti-confronto.sh SECONDI PROVA.exe NOME_PROVA NOME=MOTORE...
# Giro 53023330787: 21-sfumatura a 64 bit sbagliata una volta su 119, mai vista prima. Qui di ogni sbaglio si scrive tutto. Serve GRAFICA.
set -u; tempo=$1 X=$2 prova=$3; shift 3; R=$(mktemp -d); export WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
usa() { m=${1#*=}; export WINEPREFIX="$R/pfx-${1%%=*}" WINEDLLPATH_FIRST="${1#*=}/lib/wine-wined3d"; }
for a in "$@"; do usa "$a"; cp -R "$m/template" "$WINEPREFIX"; "$m/bin/wineserver" -p; "$m/bin/wine" reg add 'HKCU\Software\Wine\Mac Driver' /v AllowSoftwareRendering /d y /f > /dev/null 2>&1; : > "$R/${a%%=*}.conta"; done
t0=$SECONDS; g=0
while [ $((SECONDS-t0)) -lt "$tempo" ]; do g=$((g+1)); for a in "$@"; do usa "$a"; n=${a%%=*}
    env DYLD_INSERT_LIBRARIES="$GRAFICA" perl -e 'alarm 60; exec @ARGV' "$m/bin/wine" "$X" "$prova" > "$R/o.txt" 2> "$R/e.txt" < /dev/null; u=$?; echo $u >> "$R/$n.conta"
    [ $u = 0 ] || { echo "SBAGLIATA $n, giro $g, uscita $u"; tr -d '\r' < "$R/o.txt" | tail -20; echo "-- errori"; tail -12 "$R/e.txt" | cut -c1-200; }
done; done
for a in "$@"; do usa "$a"; "$m/bin/wineserver" -k; n=${a%%=*}; echo "TOTALE $prova $n: sbagliate $(grep -vc '^0$' "$R/$n.conta") su $(wc -l < "$R/$n.conta" | tr -d ' ')"; done
