#!/bin/sh
# Il disegno dopo il cambio di misura e i blocchi in macOS 27, con il motore unito e il Direct3D di Wine; lo chiama tools/wine-finestre/m27/prova.sh.
# Chi è fuori legge le righe HMLU e guarda la finestra dopo 1 e dopo 5 secondi (guarda2.py). HMLB dice com'è finita ogni prova.
W=/Users/Shared/hml-finestre; R=$W/registri; cd "$W" || exit 1
export WINEPREFIX=$W/motore-pfx WINEMSYNC=1 WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
export WINEDLLPATH_FIRST=$W/motore/lib/wine-wined3d HML_FERMO=8 HML_SUBITO=1
spegni() { "$W/motore/bin/wineserver" -k 2>/dev/null; sleep 3; pkill -9 -x wineserver 2>/dev/null; "$W/motore/bin/wineserver" -p60; }
una() { # modo casi secondi numero
  f=$R/$1-$4.txt
  env HML_CASI=$2 HML_MAX=$3 DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib" "$W/motore/bin/wine" "$W/blocco.exe" "$1" 2> "$f.err" < /dev/null | tee "$f" | grep --line-buffered '^HMLU' & p=$!
  i=0; while kill -0 $p 2>/dev/null && [ $i -lt $(($3 + 30)) ]; do sleep 1; i=$((i + 1)); done
  if grep -q '^FINE' "$f"; then e=ok; elif grep -q '^FERMO' "$f"; then e=FERMO; else e=ALTRO; fi
  ! grep -q 'in system thread' "$f.err" || e=$e-CADUTA
  echo "HMLB $1 $e n$4 $i s $(tr -d '\r' < "$f" | grep -E '^(TEMPI|FERMO|ERRORE)' | tail -1 | cut -c1-150)"
  [ $e = ok ] || spegni; }
# dopo una ventina di minuti macOS spegne lo schermo, e da fuori si conterebbe il nero
caffeinate -dimsu & sveglio=$!
spegni; una copia 240 2300 1; una misure 120 1200 1
for x in muove avvio due distrugge distrugge-subito uscite uscite-sole; do for k in 1 2 3 4 5 6 7 8 9 10; do una $x 0 170 $k; done; done
"$W/motore/bin/wineserver" -k 2>/dev/null; kill $sveglio 2>/dev/null
