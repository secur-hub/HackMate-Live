#!/bin/bash
# Gira il piano, una riga per volta: WINEMAC TIPO SCENA QUANTI. Uguale in macOS 27 (simulatore) e su un Mac vero.
# WINEMAC: «o» quella originale, «50» con le patch 48-50, «r3» e «r4» la 50 con i rimedi di tools/wine-finestre/spia.c, altrimenti winemac-NOME.so. Con «w» in fondo (r4w) la wined3d.dll è quella corretta
# dell'agente «copia» (ramo prova/disegno-wined3d). Con «e» in fondo (50e, r4e) si accende il buffer intermedio di Wine, la chiave EmulateModeset.
# «v» = le patch vere: winemac-v.so e win32u-v.so insieme, senza spia.dylib.
W=${HML_W:-/Users/Shared/hml-disegno}; R=$W/registri; cd "$W" || exit 1; mkdir -p "$R"
export WINEPREFIX=$W/pfx WINEMSYNC=1 WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
D=motore/lib/wine/x86_64-unix; T0=$(date +%s); LIMITE=${HML_MINUTI:-100}
spegni() { "$W/motore/bin/wineserver" -k 2>/dev/null; sleep 2; pkill -9 -x wineserver 2>/dev/null; pkill -9 -f "disegno-$A" 2>/dev/null; sleep 1; }
A=$(cat arco.txt); caffeinate -dimsu & sveglio=$!
[ -d "$WINEPREFIX" ] || { cp -R motore/template "$WINEPREFIX"; motore/bin/wine reg add 'HKCU\Software\Wine\Mac Driver' /v AllowSoftwareRendering /d y /f >/dev/null 2>&1; }
montata=; dll=prima
wined3d() { [ "$dll" = "$1" ] && return; [ -d "wined3d-$1" ] || return; spegni; for c in x86_64:system32 i386:syswow64; do for d in "motore/lib/wine/${c%:*}-windows" "$WINEPREFIX/drive_c/windows/${c#*:}"; do
  cp "wined3d-$1/${c%:*}-windows/wined3d.dll" "$d/wined3d.n" && mv -f "$d/wined3d.n" "$d/wined3d.dll"; done; done; dll=$1; montata=; }
intermedio=N
emula() { [ "$intermedio" = "$1" ] || { motore/bin/wine reg add 'HKCU\Software\Wine\X11 Driver' /v EmulateModeset /d $1 /f >/dev/null 2>&1; intermedio=$1; spegni; motore/bin/wineserver -p60; }; }
monta() { [ "$montata" = "$1" ] || { spegni; cp "winemac-$1.so" "$D/winemac.nuovo" && mv -f "$D/winemac.nuovo" "$D/winemac.so" && montata=$1
  if [ -f win32u-v.so ]; then [ -f win32u-attuale.so ] || cp "$D/win32u.so" win32u-attuale.so; [ $1 = v ] && u=v || u=attuale; cp win32u-$u.so "$D/win32u.nuovo" && mv -f "$D/win32u.nuovo" "$D/win32u.so"; fi; motore/bin/wineserver -p60; }; }   # sempre un file nuovo: macOS ricorda la firma
while read -r m t s q x; do
  [ -n "$q" ] || continue
  [ $(( ($(date +%s) - T0) / 60 )) -lt "$LIMITE" ] || { echo "HMDX saltata $m $t $s: tempo finito"; continue; }
  case $m in *w) b=${m%w}; wined3d dopo ;; *) b=$m; wined3d prima ;; esac
  case $b in *e) b=${b%e}; e=Y ;; *) e=N ;; esac
  case $b in o) k=attuale; r=0 ;; r[0-9]) k=50; r=${b#r} ;; 50) k=50; r=0 ;; *) k=$b; r=0 ;; esac; monta $k; emula $e
  f=$R/$m-$t-$s.txt; : > "$f"; n=0; giri=0
  while [ $n -lt "$q" ] && [ $giri -lt 4 ]; do
    giri=$((giri + 1)); echo "HMDG $m $t $s $n"
    [ -f traccia.txt ] && export HMF_SPIA=1     # scrive nel registro l'ordine degli eventi: lettere di spia.c, più le righe di disegno.cpp
    [ $r = 0 ] && [ -z "${HMF_SPIA:-}" ] && lib="$W/opengl-processore.dylib" || lib="$W/opengl-processore.dylib:$W/spia.dylib"
    HMF_R=$r DYLD_INSERT_LIBRARIES="$lib" motore/bin/wine "disegno-$A.exe" $t $s $n $((q - n)) "Z:$W/risposta" 2>> "$f.err" < /dev/null | tr -u -d '\r' 2>/dev/null | tee -a "$f" & p=$!
    v=x; i=0; while kill -0 $p 2>/dev/null; do sleep 1; c=$(wc -c < "$f"); [ "$c" = "$v" ] && i=$((i + 1)) || i=0; v=$c; [ $i -lt 60 ] || { echo "HMDB $m $t $s dopo il caso $(grep -c '^HMDF' "$f")"; break; }; done
    if grep -q '^HMDI finita' "$f"; then n=$q; else
      grep '^HMDE' "$f" | tail -1 | sed "s/^/HMDB $m $t $s /"; n=$(grep '^HMDF' "$f" | tail -1 | awk '{print $2 + 2}'); n=${n:-1}; [ $i -lt 60 ] && echo "HMDB $m $t $s chiuso da solo, riparto da $n"; spegni; motore/bin/wineserver -p60; fi
  done
  [ $e = N ] || echo "HMDX $m $t $s: buffer intermedio acceso $(grep -c 'experimental framebuffer' "$f.err") volte"
  [ -z "${HMF_SPIA:-}" ] || tr -d '\r' < "$f.err" | awk -v q="HMLO $m $t" '/^CASO/{if(r)print r; r=q " " $3 " " $2 ": da " $4; z=0; n=0; next} /^(MIS|DIS|FAT|POI) /{r=r " " $1 "=" $2; next}
    /^HMLV [0-9]/{if(!r||n++>70)next; if(!z)z=$2; r=r " " int($2-z) $3 $4} END{print r}' | cut -c1-900
  grep -aE 'err:|Unhandled|in system thread' "$f.err" | sed -E 's/^[0-9a-f:]+//; s/0x[0-9a-f]+/#/g' | sort | uniq -c | sort -rn | cut -c1-160 | head -2 | sed "s/^/HMDW $m $t $s /"
done < piano.txt
spegni; kill $sveglio 2>/dev/null
