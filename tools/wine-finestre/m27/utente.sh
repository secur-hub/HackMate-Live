#!/bin/sh
# Le prove come utente normale: il blocco di OpenGL secondo giro.txt (MODO:RIMEDIO:VOLTE), poi le fasi delle finestre.
W=/Users/Shared/hml-finestre; R=$W/registri; cd "$W" || exit 1
export WINEPREFIX=$W/motore-pfx WINEMSYNC=1 WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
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
metti() { for l in win32u winemac; do cp "$W/$l-$1.so" "$W/motore/$D/$l.nuovo" && mv -f "$W/motore/$D/$l.nuovo" "$W/motore/$D/$l.so"; done; }   # sempre un file nuovo: macOS ricorda la firma di quello di prima
blocco() { # modo rimedio numero
  q='HML_MAX=170 HML_SUBITO=1'; [ -z "$CONTA" ] || q=HML_MAX=60
  n=$1-$2-$3; f=$R/blocco-$n.txt; x=$2; [ $x != o ] || x=0
  if [ $1 = vista ]; then e="s/^HMLF/HML-r$2 HMLF/"; else e='s/^HMLF/-/'; fi
  env HMF_MAC=$x ${CONTA:+HMF_CONTA=1} HML_FERMO=8 $q DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib" "$W/motore/bin/wine" "$W/blocco.exe" $1 2> "$f.err" < /dev/null | tee "$f" | sed -l "$e" | grep --line-buffered '^HML-' & p=$!
  i=0; chiesta=; while kill -0 $p 2>/dev/null && [ $i -lt 200 ]; do sleep 1; i=$((i + 1))
    if [ -z "$chiesta" ] && [ -n "$CONTA" ] && grep -q '^FERMO' "$f"; then chiesta=1; q=$(ps -axo pid=,command= | grep 'blocco.exe' | grep -vE 'grep|/bin/sh|sed|tee|sudo' | awk '{print $1}' | tail -1); echo "$q" > "$W/chiedi/n"; mv "$W/chiedi/n" "$W/chiedi/$n.pid"; fi; done
  if grep -q '^FINE' "$f"; then e=ok; elif grep -q '^FERMO' "$f"; then e=FERMO; else e=ALTRO; fi
  echo "HMLB $1 $2 $e $i s $(tr -d '\r' < "$f" | grep -E '^(TEMPI|FERMO|ERRORE)' | tail -1 | cut -c1-150)"; echo "$1 $2 $e" >> "$R/blocco.txt"
  [ -z "$CONTA" ] || grep '^HMF' "$f.err" | tail -12 | sed 's/^/HMLP /'
  [ $e = ok ] || { spegni; [ -z "$CONTA" ] || while pgrep -x sample >/dev/null; do sleep 1; done; }
}
D=lib/wine/x86_64-unix; metti nuovo; "$W/motore/bin/wineserver" -p60
for v in $(cat "$W/giro.txt"); do
  IFS=: read -r m r q c <<X
$v
X
  CONTA=$c; [ $r != o ] || { cp "$W/winemac-attuale.so" "$W/motore/$D/winemac.nuovo"; mv -f "$W/motore/$D/winemac.nuovo" "$W/motore/$D/winemac.so"; }
  j=0; while [ $j -lt $q ]; do j=$((j + 1)); blocco $m $r $j; done
  [ $r != o ] || { spegni; metti nuovo; }
done
sort "$R/blocco.txt" | uniq -c | sed 's/^/HMLB TOTALE/'; spegni
export HMF_MAC=$(cat "$W/rimedio.txt")
for m in nuovo; do
  metti $m; L="gdi gdi-bitblt gdi-nipote gl d3d11 d3d11-nipote"
  for x in $L; do prova $m $x; done
done
DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib" "$W/motore/bin/wine" "$W/due-x86_64.exe" V x 2>/dev/null | tr -d '\r'
spegni
kill $sveglio 2>/dev/null
