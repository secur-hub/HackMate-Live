#!/bin/bash
# Gira il piano, una riga per volta: WINEMAC TIPO SCENA QUANTI. Uguale in macOS 27 (simulatore) e su un Mac vero.
# WINEMAC: «o» quella originale, «50» con le patch 48-50, «r3» e «r4» la 50 con i rimedi di tools/wine-finestre/spia.c, altrimenti winemac-NOME.so.
W=${HML_W:-/Users/Shared/hml-disegno}; R=$W/registri; cd "$W" || exit 1; mkdir -p "$R"
export WINEPREFIX=$W/pfx WINEMSYNC=1 WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
D=motore/lib/wine/x86_64-unix; T0=$(date +%s); LIMITE=${HML_MINUTI:-100}
spegni() { "$W/motore/bin/wineserver" -k 2>/dev/null; sleep 2; pkill -9 -x wineserver 2>/dev/null; pkill -9 -f "disegno-$A" 2>/dev/null; sleep 1; }
A=$(cat arco.txt); caffeinate -dimsu & sveglio=$!
[ -d "$WINEPREFIX" ] || { cp -R motore/template "$WINEPREFIX"; motore/bin/wine reg add 'HKCU\Software\Wine\Mac Driver' /v AllowSoftwareRendering /d y /f >/dev/null 2>&1; }
montata=
monta() { [ "$montata" = "$1" ] || { spegni; cp "winemac-$1.so" "$D/winemac.nuovo" && mv -f "$D/winemac.nuovo" "$D/winemac.so" && montata=$1; motore/bin/wineserver -p60; }; }   # sempre un file nuovo: macOS ricorda la firma
while read -r m t s q x; do
  [ -n "$q" ] || continue
  [ $(( ($(date +%s) - T0) / 60 )) -lt "$LIMITE" ] || { echo "HMDX saltata $m $t $s: tempo finito"; continue; }
  case $m in o) k=attuale; r=0 ;; r[0-9]) k=50; r=${m#r} ;; 50) k=50; r=0 ;; *) k=$m; r=0 ;; esac; monta $k
  f=$R/$m-$t-$s.txt; : > "$f"; n=0; giri=0
  while [ $n -lt "$q" ] && [ $giri -lt 4 ]; do
    giri=$((giri + 1)); echo "HMDG $m $t $s $n"
    [ $r = 0 ] && lib="$W/opengl-processore.dylib" || lib="$W/opengl-processore.dylib:$W/spia.dylib"
    HMF_R=$r DYLD_INSERT_LIBRARIES="$lib" motore/bin/wine "disegno-$A.exe" $t $s $n $((q - n)) "Z:$W/risposta" 2>> "$f.err" < /dev/null | tr -u -d '\r' 2>/dev/null | tee -a "$f" & p=$!
    v=x; i=0; while kill -0 $p 2>/dev/null; do sleep 1; c=$(wc -c < "$f"); [ "$c" = "$v" ] && i=$((i + 1)) || i=0; v=$c; [ $i -lt 60 ] || { echo "HMDB $m $t $s dopo il caso $(grep -c '^HMDF' "$f")"; break; }; done
    if grep -q '^HMDI finita' "$f"; then n=$q; else
      grep '^HMDE' "$f" | tail -1 | sed "s/^/HMDB $m $t $s /"; n=$(grep '^HMDF' "$f" | tail -1 | awk '{print $2 + 2}'); n=${n:-1}; [ $i -lt 60 ] && echo "HMDB $m $t $s chiuso da solo, riparto da $n"; spegni; motore/bin/wineserver -p60; fi
  done
  grep -aE 'err:|Unhandled|in system thread' "$f.err" | sed -E 's/^[0-9a-f:]+//; s/0x[0-9a-f]+/#/g' | sort | uniq -c | sort -rn | cut -c1-160 | head -2 | sed "s/^/HMDW $m $t $s /"
done < piano.txt
spegni; kill $sveglio 2>/dev/null
