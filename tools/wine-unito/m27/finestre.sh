#!/bin/sh
# Finestre di altri processi in macOS 27, con il motore unito e il Direct3D di Wine; lo chiama tools/wine-finestre/m27/prova.sh.
W=/Users/Shared/hml-finestre; R=$W/registri; cd "$W" || exit 1
export WINEPREFIX=$W/motore-pfx WINEMSYNC=1 WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml=' WINEDLLPATH_FIRST=$W/motore/lib/wine-wined3d
spegni() { "$W/motore/bin/wineserver" -k 2>/dev/null; sleep 3; pkill -9 -x wineserver 2>/dev/null; }
# dopo una ventina di minuti macOS spegne lo schermo, e da fuori si conterebbe il nero
caffeinate -dimsu & sveglio=$!
for x in gdi gdi-bitblt gdi-nipote gl d3d11 d3d11-nipote; do
  mkdir -p "$R/unito-$x"
  DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib" "$W/motore/bin/wine" "$W/due-x86_64.exe" A "Z:$R/unito-$x" 8 "$x" 2> "$R/unito-$x/wine.txt" < /dev/null | sed -l "s/^HML/HML-unito HML/" & p=$!
  i=0; while kill -0 $p 2>/dev/null && [ $i -lt 170 ]; do sleep 1; i=$((i + 1)); done
  [ $i -lt 170 ] || echo "HML-unito HMLR $x bloccata"
  spegni; grep -aE 'err:|Unhandled' "$R/unito-$x/wine.txt" | sort | uniq -c | sort -rn | cut -c1-180 | head -4
done
DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib" "$W/motore/bin/wine" "$W/due-x86_64.exe" V x 2>/dev/null | tr -d '\r'
spegni; kill $sveglio 2>/dev/null
