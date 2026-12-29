#!/bin/bash
# Prova piccola, senza Office: con il motore unito montato sulla nostra base un programma semplice apre la sua finestra? Se no, quale pezzo lo impedisce?
# Tre situazioni, ognuna con tre accensioni di Wine: prefisso pulito; con un servizio che parte da solo e apre un programma sul desktop (come
# Click-to-Run); con attività pianificate all'accesso (come quelle di Office). Se il motore nuovo sbaglia, si rimette un pezzo vecchio alla volta.
#   prova-finestre.sh CARTELLA      con dentro base.tar.gz, nuovo/ e vecchio/ (wine-unito), nostre/*.exe, opengl-processore.dylib
set -uo pipefail
D=$1; cd "$D" || exit 1; mkdir -p registri base; tar xzf base.tar.gz -C base
export WINEMSYNC=1 WINEDLLOVERRIDES='winemenubuilder.exe=d'
MUTO=err+all,fixme+all TRACCIA=err+all,+timestamp,+pid,+explorer,+winstation,+process,+service,+wineboot,+module
usa_motore() { W=$D/$1; export WINEPREFIX=$W/pfx WINEDLLPATH_FIRST=$W/run/lib/wine-wined3d; LIB="$W/run/lib/winbridge.dylib:$D/opengl-processore.dylib"; }
wine() { DYLD_INSERT_LIBRARIES="$LIB" "$W/run/bin/wine" "$@"; }
spegni() { "$W/run/bin/wineserver" -k 2>/dev/null; "$W/run/bin/wineserver" -w 2>/dev/null; sleep 1; }
entro() { local t=$1 p j=0; shift; "$@" & p=$!; while kill -0 $p 2>/dev/null && [ $j -lt "$t" ]; do sleep 1; j=$((j + 1)); done; kill -9 $p 2>/dev/null; wait $p 2>/dev/null; }
monta() { usa_motore "$1"; mkdir -p "$W"; cp -cR base/run "$W/run"; bash "$2/monta.sh" "$W/run" | tail -1; }
rimetti() { # sorgente file...: rimette nel motore e nel modello la versione di prima
  local da=$1 f; shift; for f in "$@"; do [ -f "$da/$f" ] || { echo "  manca $f"; continue; }; rm -f "$W/run/$f"; cp "$da/$f" "$W/run/$f"
    case $f in lib/wine/x86_64-windows/*) rm -f "$W/run/template/drive_c/windows/system32/${f##*/}"; cp "$da/$f" "$W/run/template/drive_c/windows/system32/";; esac; done; }
prepara() { rm -rf "$WINEPREFIX"; cp -cR "$W/run/template" "$WINEPREFIX"; export WINEDEBUG=$MUTO; spegni
  { entro 200 wine winecfg -v win11; entro 100 wine regedit /S "Z:$D/nuovo/office.reg"; entro 60 wine reg add 'HKCU\Software\Wine\Mac Driver' /v AllowSoftwareRendering /d y /f; cp nostre/*.exe "$WINEPREFIX/drive_c/"; spegni; } > "registri/$1-prepara.log" 2>&1 < /dev/null; }
servizio() { { entro 60 wine sc create provafinestre binPath= 'C:\uso.exe servizio' start= auto; spegni; } > "registri/servizio.log" 2>&1 < /dev/null; }
attivita() { local n; for n in true false; do cat > "$WINEPREFIX/drive_c/att-$n.xml" <<X
<?xml version="1.0" encoding="UTF-8"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task"><RegistrationInfo/><Triggers><LogonTrigger><Enabled>true</Enabled></LogonTrigger></Triggers>
<Settings><StartWhenAvailable>true</StartWhenAvailable><RunOnlyIfNetworkAvailable>$n</RunOnlyIfNetworkAvailable><Enabled>true</Enabled></Settings>
<Actions><Exec><Command>C:\uso.exe</Command><Arguments>mostra 20</Arguments></Exec></Actions></Task>
X
  entro 60 wine schtasks /create /tn "prova-$n" /xml "C:\\att-$n.xml"; done > registri/attivita.log 2>&1 < /dev/null; tr -d '\r' < registri/attivita.log | grep -viE 'fixme' | tail -4; spegni; }
# Tre accensioni: come nella prova di Office, prima il servizio di sicurezza e poi un programma con la sua finestra
accendi() { local n=$1 i l e c no=0; export WINEDEBUG=$TRACCIA
  for i in 1 2 3; do l=registri/$n-$i.log; { entro 40 wine net start SamSs; } > "$l" 2>&1 < /dev/null
    wine 'C:\uso.exe' mostra 25 > "registri/$n-$i.txt" 2>> "$l" < /dev/null & sleep 18
    e=$(WINEDEBUG=$MUTO entro 30 wine 'C:\finestre.exe' 2>> "$l" < /dev/null | tr -d '\r' | tail -1); c=$(ps -axo args | grep -ci '[e]xplorer.exe /desktop'); spegni
    echo "ESITO $n accensione $i: $(tr -d '\r' < "registri/$n-$i.txt" | tr '\n' ' '); $e; explorer accesi $c; «no driver» $(grep -c 'no driver could be loaded' "$l")"
    grep -q 'finestra aperta' "registri/$n-$i.txt" && ! grep -q 'no driver could be loaded' "$l" || { no=$((no + 1)); [ $no = 1 ] && guasto=$l; }; done
  spegni; return $no; }
perche() { echo "-- chi ha fatto partire explorer ($1)"; LC_ALL=C grep -aE 'starting explorer|started explorer|display guid|loading graphics|desktop message loop|nodrv|boot event|timed out|wineboot.*(Operation|configuration)|CreateProcessInternal.*app|starting .*in ' "$1" | cut -c1-230 | head -90
  echo "-- explorer, le sue ultime righe"; p=$(LC_ALL=C grep -aE 'trace:explorer' "$1" | head -1 | sed -E 's/^[0-9.]+:([0-9a-f]{4}):.*/\1/'); [ -n "$p" ] && LC_ALL=C grep -aE "^[0-9.]+:$p:" "$1" | cut -c1-200 | tail -40; }
giro() { local n=$1 f male=''; prepara "$n"; accendi "$n-pulito" || male=pulito; servizio; accendi "$n-servizio" || male="$male servizio"; attivita; accendi "$n-attivita" || male="$male attivita"; echo "RISULTATO $n: ${male:-tutto bene}"; [ -z "$male" ]; }
sw_vers | tr '\n' ' '; echo; cp nuovo/office.reg . 2>/dev/null
guasto=''; monta vecchio vecchio; giro vecchio; guasto=''; monta nuovo nuovo
if giro nuovo; then echo "NON RIPRODOTTO: con il motore nuovo le finestre si aprono anche con servizio e attività"; perche registri/nuovo-servizio-1.log; exit 0; fi
perche "$guasto"
V=vecchio/motore X=lib/wine/x86_64-windows
monta senza-wineboot nuovo; rimetti base/run $X/wineboot.exe; giro senza-wineboot
monta senza-dnsapi nuovo; rimetti base/run $X/dnsapi.dll lib/wine/x86_64-unix/dnsapi.so; rimetti $V $X/schedsvc.dll; giro senza-dnsapi
monta senza-mac nuovo; rimetti $V lib/wine/x86_64-unix/winemac.so lib/wine/x86_64-unix/win32u.so; giro senza-mac
monta senza-disegno nuovo; rimetti $V $X/d2d1.dll lib/wine-wined3d/x86_64-windows/wined3d.dll; giro senza-disegno
exit 0
