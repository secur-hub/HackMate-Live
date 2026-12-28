#!/bin/bash
# Perché il primo uso di OpenGL aspetta 10-26 s sui Mac di GitHub: si misura quanto lavora il compilatore di Apple dopo una prova
# e quanto aspetta chi apre OpenGL subito dopo oppure dopo una pausa. Il giro 52404353638 ha già escluso Wine, 32 bit e servizio che riparte.
#   sonda-gl.sh CARTELLA     CARTELLA contiene sonda-gl, motore/, prove64.exe, prove32.exe, opengl-processore.dylib, winemac-N.so
set -u
W=$(cd "$1" && pwd); export WINEPREFIX="$W/pfx" WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml=' WINEDEBUG=-all
ms() { perl -MTime::HiRes=time -e 'printf "%d", time*1000'; }
# Il compilatore di Apple (CVMCompiler) lavora ancora dopo che il programma e' uscito? E chi arriva dopo aspetta che finisca?
cpu() { ps -axo time=,comm= | awk '/CVMCompiler$/{split($1,a,":"); s+=a[1]*60+a[2]} END{printf "%.1f", s}'; }
sonda() { local a b r; a=$(cpu); r=$("$W/sonda-gl"); b=$(cpu); echo "SONDA $1: ${r%% (*} | compilatore da $a a $b s"; }
prova() { local a b t0 t1; a=$(cpu); t0=$(ms); DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib" "$W/motore/bin/wine" "$W/$2" "$3" > /dev/null 2>&1 < /dev/null; t1=$(ms); b=$(cpu); durata=$((t1 - t0)); echo "WINE $1 $2 $3: $durata ms | compilatore da $a a $b s"; }
riposo() { local i r=; for i in $(seq 12); do r="$r $(cpu)"; sleep 3; done; echo "RIPOSO $1, compilatore ogni 3 s:$r"; }

[ -d "$WINEPREFIX" ] || cp -R "$W/motore/template" "$WINEPREFIX"
"$W/motore/bin/wine" reg add 'HKCU\Software\Wine\Mac Driver' /v AllowSoftwareRendering /d y /f > /dev/null 2>&1
"$W/motore/bin/wineserver" -p900
# le prime prove sono svelte: si va avanti finche' non comincia l'attesa
for i in $(seq 12); do prova "avvio $i" prove64.exe 15-lista; [ $i -lt 3 ] || [ "$durata" -lt 8000 ] || break; done
riposo avvio
for i in 1 2 3 4 5; do
    prova "a $i" prove64.exe 15-lista; sonda "subito $i"; riposo "a $i"
    prova "b $i" prove64.exe 15-lista; riposo "b $i"; sonda "dopo la pausa $i"
done
# una prova che non usa OpenGL per disegnare lascia lavoro?
for i in 1 2 3; do prova "altra $i" prove64.exe 07-certificati; sonda "dopo altra $i"; done
"$W/motore/bin/wineserver" -k
echo "SONDA FINITA"
