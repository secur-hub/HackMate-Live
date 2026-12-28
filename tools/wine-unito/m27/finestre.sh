#!/bin/sh
# Finestre di altri processi in macOS 27, con il motore unito e il Direct3D di Wine; lo chiama tools/wine-finestre/m27/prova.sh.
# Prima i sei modi con il motore unito, poi d3d11 altre dieci volte, a turno con il motore che ha le sole finestre («finestre»):
# nei giri 52254367402 e 52268809764 la figlia d3d11 chiusa si vedeva ancora, circa una volta su tre con tutti e due i motori, mentre
# dentro Wine era già sparita. «finestre» non ha mac-ultimo-disegno.patch: se sbaglia solo lui, la causa era quella.
W=/Users/Shared/hml-finestre; R=$W/registri; cd "$W" || exit 1
export WINEMSYNC=1 WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
scegli() { # nome del motore
  n=$1; M=$W/motore; [ $n = unito ] || M=$W/finestre; WINEPREFIX=$M-pfx; WINEDLLPATH_FIRST=$M/lib/wine-wined3d; export WINEPREFIX WINEDLLPATH_FIRST; }
spegni() { "$M/bin/wineserver" -k 2>/dev/null; sleep 3; pkill -9 -x wineserver 2>/dev/null; }
una() { # modo cartella
  mkdir -p "$R/$n-$2"
  DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib" "$M/bin/wine" "$W/due-x86_64.exe" A "Z:$R/$n-$2" 8 "$1" 2> "$R/$n-$2/wine.txt" < /dev/null | sed -l "s/^HML/HML-$n HML/" & p=$!
  i=0; while kill -0 $p 2>/dev/null && [ $i -lt 170 ]; do sleep 1; i=$((i + 1)); done
  [ $i -lt 170 ] || echo "HML-$n HMLR $1 bloccata"
  spegni; grep -aE 'err:|Unhandled' "$R/$n-$2/wine.txt" | sort | uniq -c | sort -rn | cut -c1-180 | head -4; }
# dopo una ventina di minuti macOS spegne lo schermo, e da fuori si conterebbe il nero
caffeinate -dimsu & sveglio=$!
scegli unito; for x in gdi gdi-bitblt gdi-nipote gl d3d11 d3d11-nipote; do una $x $x; done
for k in 1 2 3 4 5 6 7 8 9 10; do for m in unito finestre; do scegli $m; una d3d11 d3d11-$k; done; done
scegli unito; DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib" "$M/bin/wine" "$W/due-x86_64.exe" V x 2>/dev/null | tr -d '\r'
spegni; kill $sveglio 2>/dev/null
