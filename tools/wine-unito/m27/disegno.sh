#!/bin/sh
# Il disegno dopo il cambio di misura e i blocchi in macOS 27, con il motore unito e il Direct3D di Wine; lo chiama tools/wine-finestre/m27/prova.sh.
# Chi è fuori legge le righe HMLU e guarda la finestra dopo 1 e dopo 5 secondi (guarda2.py). HMLB dice com'è finita ogni prova.
# A 32 bit anche «minimizza» con disegno.cpp: lì su AMD un programma si è fermato due volte, una con le patch e una senza (giro 52437550818).
W=/Users/Shared/hml-finestre; R=$W/registri; cd "$W" || exit 1; bit=$(cat /usr/local/hml-finestre/bit 2>/dev/null); bit=${bit:-64}
export WINEPREFIX=$W/motore-pfx WINEMSYNC=1 WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
export WINEDLLPATH_FIRST=$W/motore/lib/wine-wined3d HML_FERMO=8 HML_SUBITO=1
spegni() { "$W/motore/bin/wineserver" -k 2>/dev/null; sleep 3; pkill -9 -x wineserver 2>/dev/null; pkill -9 -f "blocco$bit.exe|disegno$bit.exe" 2>/dev/null; "$W/motore/bin/wineserver" -p60; }
pila() { # programma nome: chiede a prova.sh, che è root, dove stanno i fili del programma fermo
  pid=$(ps -axo pid=,command= | grep "$1" | grep -vE 'grep|/bin/sh|sed|tee|sudo' | awk '{print $1}' | tail -1); [ -n "$pid" ] || return
  rm -f "$W/chiedi/fatto"; echo "$pid" > "$W/chiedi/n"; mv "$W/chiedi/n" "$W/chiedi/$2.pid"; j=0; while [ ! -f "$W/chiedi/fatto" ] && [ $j -lt 40 ]; do sleep 1; j=$((j + 1)); done; }
una() { # modo casi secondi numero
  f=$R/$1-$4.txt; chiesta=
  env HML_CASI=$2 HML_MAX=$3 DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib" "$W/motore/bin/wine" "$W/blocco$bit.exe" "$1" 2> "$f.err" < /dev/null | tee "$f" | grep --line-buffered '^HMLU' & p=$!
  i=0; while kill -0 $p 2>/dev/null && [ $i -lt $(($3 + 30)) ]; do sleep 1; i=$((i + 1)); [ -n "$chiesta" ] || ! grep -q '^FERMO' "$f" || { chiesta=1; pila "blocco$bit.exe" "$1-$4"; }; done
  if grep -q '^FINE' "$f"; then e=ok; elif grep -q '^FERMO' "$f"; then e=FERMO; else e=ALTRO; fi
  [ -n "$chiesta" ] || ! kill -0 $p 2>/dev/null || pila "blocco$bit.exe" "$1-$4"
  ! grep -q 'in system thread' "$f.err" || e=$e-CADUTA
  echo "HMLB $1 $e n$4 $i s $(tr -d '\r' < "$f" | grep -E '^(TEMPI|FERMO|ERRORE)' | tail -1 | cut -c1-150)"
  [ $e = ok ] || { grep -aE 'err:|Unhandled' "$f.err" | tail -3 | cut -c1-180 | sed 's/^/HMLP /'; spegni; }; }
minimizza() { # tipo numero: trenta volte minimizzata e rimessa, un disegno a ogni WM_PAINT. Qui non si guarda lo schermo: conta che arrivi in fondo
  f=$R/minimizza-$1-$2.txt; echo '-1 x' > "$W/risposta"; : > "$f"; v=x; fermo=0; i=0
  DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib" "$W/motore/bin/wine" "$W/disegno$bit.exe" "$1" minimizzaP 0 30 "Z:$W/risposta" > "$f" 2> "$f.err" < /dev/null & p=$!
  while kill -0 $p 2>/dev/null && [ $fermo -lt 60 ]; do sleep 1; i=$((i + 1))
    n=$(tr -d '\r' < "$f" | awk '/^HMD /{n=$2} END{print n}'); [ -z "$n" ] || { echo "$n avanti" > "$W/risposta.n"; mv -f "$W/risposta.n" "$W/risposta"; }
    c=$(wc -c < "$f"); if [ "$c" = "$v" ]; then fermo=$((fermo + 1)); else fermo=0; fi; v=$c; done
  if grep -q '^HMDI finita' "$f"; then e=ok; elif [ $fermo -ge 60 ]; then e=FERMO; pila "disegno$bit.exe" "minimizza-$1-$2"; else e=ALTRO; fi
  echo "HMLB minimizza-$1 $e n$2 $i s, casi finiti $(grep -c '^HMDF' "$f") $(grep '^HMDE' "$f" | tail -1 | tr -d '\r' | cut -c1-100)"
  [ $e = ok ] || { grep -aE 'err:|Unhandled' "$f.err" | tail -3 | cut -c1-180 | sed 's/^/HMLP /'; spegni; }; }
# dopo una ventina di minuti macOS spegne lo schermo, e da fuori si conterebbe il nero
caffeinate -dimsu & sveglio=$!
echo "HMLB_BIT $bit"; spegni; una copia 240 2300 1; una misure 120 1200 1
for x in muove avvio due distrugge distrugge-subito uscite uscite-sole; do for k in 1 2 3 4 5 6 7 8 9 10; do una $x 0 170 $k; done; done
[ "$bit" = 64 ] || for k in 1 2 3; do for t in d3d11 d2d; do minimizza $t $k; done; done
"$W/motore/bin/wineserver" -k 2>/dev/null; kill $sveglio 2>/dev/null
