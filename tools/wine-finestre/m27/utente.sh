#!/bin/sh
# Le prove come utente normale: prima con il motore di oggi, poi con la correzione.
W=/Users/Shared/hml-finestre; R=$W/registri; cd "$W" || exit 1
export WINEPREFIX=$W/motore-pfx WINEMSYNC=1 WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
F=lib/wine/x86_64-unix/win32u.so
spegni() { "$W/motore/bin/wineserver" -k 2>/dev/null; sleep 3; pkill -9 -x wineserver 2>/dev/null; }
prova() { # motore modo
  mkdir -p "$R/$1-$2"
  DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib" "$W/motore/bin/wine" "$W/due-x86_64.exe" A "Z:$R/$1-$2" 8 "$2" 2> "$R/$1-$2/wine.txt" < /dev/null | sed -l "s/^HML/HML-$1 HML/" & p=$!
  i=0; while kill -0 $p 2>/dev/null && [ $i -lt 170 ]; do sleep 1; i=$((i + 1)); done
  [ $i -lt 170 ] || echo "HML-$1 HMLR $2 bloccata"
  spegni
  grep -aE 'err:|Unhandled' "$R/$1-$2/wine.txt" | sort | uniq -c | sort -rn | cut -c1-180 | head -4
}
# dopo una ventina di minuti macOS spegne lo schermo, e da fuori si conterebbe il nero
caffeinate -dimsu & sveglio=$!
for m in attuale nuovo; do
  # sempre un file nuovo: macOS ricorda la firma di quello di prima
  cp "$W/win32u-$m.so" "$W/motore/$F.nuovo" && mv -f "$W/motore/$F.nuovo" "$W/motore/$F"
  if [ $m = attuale ]; then L="gdi gl d3d11"; else L="gdi gdi-bitblt gdi-nipote gl d3d11 d3d11-nipote"; fi
  for x in $L; do prova $m $x; done
done
DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib" "$W/motore/bin/wine" "$W/due-x86_64.exe" V x 2>/dev/null | tr -d '\r'
spegni
kill $sveglio 2>/dev/null
