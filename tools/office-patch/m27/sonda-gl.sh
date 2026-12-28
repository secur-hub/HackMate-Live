#!/bin/bash
# Perché il primo uso di OpenGL aspetta 10-26 s sui Mac di GitHub: si misura fuori da Wine e dentro, da soli e con un altro
# programma che tiene aperto OpenGL (così il servizio di Apple non si spegne fra una prova e l'altra).
#   sonda-gl.sh CARTELLA     CARTELLA contiene sonda-gl, motore/, prove64.exe, prove32.exe, opengl-processore.dylib, winemac-N.so
set -u
W=$(cd "$1" && pwd); export WINEPREFIX="$W/pfx" WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml=' WINEDEBUG=-all
ms() { perl -MTime::HiRes=time -e 'printf "%d", time*1000'; }
# del servizio solo numero, età, tempo di processore e quante volte è partito
servizio() { ps -axo pid=,etime=,time=,comm= | awk '/CVM/{n=$4; sub(".*/","",n); printf "[%s %s eta %s cpu %s] ", n, $1, $2, $3}'
             sudo launchctl print system/com.apple.cvmsServ 2>/dev/null | awk '/^\t(runs|state|minimum runtime|last exit code) = /{gsub("\t",""); printf "%s; ", $0}'; }
sonde() { local i; for i in $(seq "$2"); do echo "SONDA $1 $i: $("$W/sonda-gl") | $(servizio)"; sleep "$3"; done; }
una() { local a b; a=$(ms); DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib" "$W/motore/bin/wine" "$W/$2" "$3" > "$W/una.txt" 2>/dev/null < /dev/null; e=$?; b=$(ms)
        echo "WINE $1 $2 $3: $((b - a)) ms, uscita $e | $(servizio)"; }
tieni() { "$W/sonda-gl" tieni > "$W/tieni.txt" & T=$!; for _ in $(seq 90); do [ -s "$W/tieni.txt" ] && break; sleep 1; done; echo "TIENE processo $T: $(cat "$W/tieni.txt")"; }
lascia() { kill "$T"; wait "$T" 2>/dev/null; }
wine() { local i; for i in 1 2 3 4 5 6; do una "$1" prove64.exe 15-lista; una "$1" prove32.exe 15-lista; done; }

echo "prima di tutto: $(servizio)"
sonde sola 10 0
sonde pausa-15 6 15
tieni; sonde tenuta 10 0; lascia
sleep 2; sonde di-nuovo-sola 6 0
[ -d "$WINEPREFIX" ] || cp -R "$W/motore/template" "$WINEPREFIX"
"$W/motore/bin/wine" reg add 'HKCU\Software\Wine\Mac Driver' /v AllowSoftwareRendering /d y /f > /dev/null 2>&1
"$W/motore/bin/wineserver" -p900; una calda prove64.exe 15-lista; una calda prove32.exe 15-lista
wine sola
tieni; wine tenuta; lascia
sleep 2; wine di-nuovo-sola
"$W/motore/bin/wineserver" -k
echo "SONDA FINITA"
