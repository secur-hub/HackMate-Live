#!/bin/sh
# Le prove come utente normale: il blocco di OpenGL secondo giro.txt (MODO:RIMEDIO:VOLTE), poi le fasi delle finestre.
W=/Users/Shared/hml-finestre; R=$W/registri; cd "$W" || exit 1
export HMF_R=$(cat "$W/r.txt") HML_CASI=$(cat "$W/casi.txt")     # rimedio di spia.c e numero di casi della prova «singolo»
export WINEPREFIX=$W/motore-pfx WINEMSYNC=1 WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
spegni() { "$W/motore/bin/wineserver" -k 2>/dev/null; sleep 3; pkill -9 -x wineserver 2>/dev/null; }
prova() { # motore modo
  mkdir -p "$R/$1-$2"
  DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib:$W/spia.dylib" "$W/motore/bin/wine" "$W/due-x86_64.exe" A "Z:$R/$1-$2" 8 "$2" 2> "$R/$1-$2/wine.txt" < /dev/null | sed -l "s/^HML/HML-$1 HML/" & p=$!
  i=0; while kill -0 $p 2>/dev/null && [ $i -lt 170 ]; do sleep 1; i=$((i + 1)); done
  [ $i -lt 170 ] || echo "HML-$1 HMLR $2 bloccata"
  spegni
  grep -aE 'err:|Unhandled' "$R/$1-$2/wine.txt" | sort | uniq -c | sort -rn | cut -c1-180 | head -4
}
# dopo una ventina di minuti macOS spegne lo schermo, e da fuori si conterebbe il nero
caffeinate -dimsu & sveglio=$!
metti() { for l in win32u winemac; do cp "$W/$l-$1.so" "$W/motore/$D/$l.nuovo" && mv -f "$W/motore/$D/$l.nuovo" "$W/motore/$D/$l.so"; done; }   # sempre un file nuovo: macOS ricorda la firma di quello di prima
blocco() { # modo rimedio numero
  tempi='HML_MAX=170 HML_SUBITO=1'; [ -z "$CONTA" ] || tempi=HML_MAX=60; tetto=200
  case $1 in singolo|copia|misure) false ;; esac || { tempi='HML_MAX=4000 HML_SUBITO=1 HMF_SPIA=1'; tetto=4100; }
  n=$1-$2-$3; f=$R/blocco-$n.txt; x=$2; [ $x != o ] || x=0; rm -f "$W/chiedi/fatto"
  if [ $1 = vista ]; then e="s/^HMLF/HML-r$2 HMLF/"; else e='s/^HMLF/-/;s/^HMLU/HML-s HMLU/'; fi
  env HMF_MAC=$x ${CONTA:+HMF_CONTA=1} HML_FERMO=8 $tempi DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib:$W/spia.dylib" "$W/motore/bin/wine" "$W/blocco.exe" $1 2> "$f.err" < /dev/null | tee "$f" | sed -l "$e" | grep --line-buffered '^HML-' & p=$!
  i=0; chiesta=; while kill -0 $p 2>/dev/null && [ $i -lt $tetto ]; do sleep 1; i=$((i + 1))
    if [ -z "$chiesta" ] && [ -n "$CONTA" ] && grep -q '^FERMO' "$f"; then chiesta=1; pid=$(ps -axo pid=,command= | grep 'blocco.exe' | grep -vE 'grep|/bin/sh|sed|tee|sudo' | awk '{print $1}' | tail -1); echo "$pid" > "$W/chiedi/n"; mv "$W/chiedi/n" "$W/chiedi/$n.pid"; fi; done
  if grep -q '^FINE' "$f"; then e=ok; elif grep -q '^FERMO' "$f"; then e=FERMO; else e=ALTRO; fi
  ! grep -q 'in system thread' "$f.err" || e="$e-CADUTA"
  echo "HMLB $1 $2 $e n$3 $i s $(tr -d '\r' < "$f" | grep -E '^(TEMPI|FERMO|ERRORE)' | tail -1 | cut -c1-150)"; echo "$1 $2 $e" >> "$R/blocco.txt"
  # l'ordine degli eventi di ogni caso, in una riga: millesimi dal primo, lettera, filo (p principale, d disegno)
  case $1 in singolo|copia|misure) false ;; esac || { tr -d '\r' < "$f.err" | awk '/^CASO/{if(r)print r; r="HMLO " $2 " " $3 ":"; t=0; n=0; next} /^HMLV [0-9]/{if(!r||n++>70)next; if(!t)t=$2; r=r " " int($2-t) $3 $4} END{print r}'; grep '^HMLV [mp]' "$f.err" | head -60; }
  grep -c "experimental framebuffer" "$f.err" | sed 's/^/HMLP buffer intermedi /'
  [ -z "$CONTA" ] || grep '^HMF' "$f.err" | tail -12 | sed 's/^/HMLP /'
  [ $e = ok ] || { spegni; [ -z "$CONTA" ] || while [ -n "$chiesta" ] && [ ! -f "$W/chiedi/fatto" ]; do sleep 1; done; }
}
# winemac: «o» quello di Wine com'e', «48», «49» e «50» quelli di tools/office-patch, ognuno con le patch fino a quel numero, «riaggancio» la 50 con la nostra patch, un numero il nostro con quel rimedio
winemac() { case $1 in o) l=attuale ;; 4[89]|50|riaggancio*) l=$1 ;; *) l=nuovo ;; esac; cp "$W/winemac-$l.so" "$W/motore/$D/winemac.nuovo"; mv -f "$W/motore/$D/winemac.nuovo" "$W/motore/$D/winemac.so"
  [ -f "$W/win32u-$l.so" ] || l=nuovo; cp "$W/win32u-$l.so" "$W/motore/$D/win32u.nuovo"; mv -f "$W/motore/$D/win32u.nuovo" "$W/motore/$D/win32u.so"; }
[ -d "$WINEPREFIX" ] || { cp -R "$W/motore/template" "$WINEPREFIX"; "$W/motore/bin/wine" reg add 'HKCU\Software\Wine\Mac Driver' /v AllowSoftwareRendering /d y /f >/dev/null 2>&1; }
# «buffer» in reg.txt: Wine disegna in un buffer suo e lo copia nella finestra a ogni scambio (EmulateModeset, già in Wine 11.23)
if [ "$(cat "$W/reg.txt" 2>/dev/null)" = buffer ]; then "$W/motore/bin/wine" reg add 'HKCU\Software\Wine\X11 Driver' /v EmulateModeset /d Y /f >/dev/null 2>&1; "$W/motore/bin/wine" reg query 'HKCU\Software\Wine\X11 Driver' /v EmulateModeset 2>/dev/null | tr -d '\r' | grep Emul | sed 's/^/HMLP registro/'; fi
D=lib/wine/x86_64-unix; spegni; metti nuovo; "$W/motore/bin/wineserver" -p60
for v in $(cat "$W/giro.txt"); do
  IFS=: read -r m r q c <<X
$v
X
  CONTA=$c; case $r in o|4[89]|50|riaggancio*) k=$r ;; *) k=n ;; esac; [ "$k" = "$prima" ] || { spegni; winemac $r; prima=$k; "$W/motore/bin/wineserver" -p60; }
  j=0; while [ $j -lt $q ]; do j=$((j + 1)); blocco $m $r $j; done
done
sort "$R/blocco.txt" | uniq -c | sed 's/^/HMLB TOTALE/'; spegni
for v in $(cat "$W/rimedio.txt"); do
  m=r$v; winemac $v; export HMF_MAC=$v; L="gdi gdi-bitblt gdi-nipote gl d3d11 d3d11-nipote"
  for x in $L; do prova $m $x; done
done
DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib" "$W/motore/bin/wine" "$W/due-x86_64.exe" V x 2>/dev/null | tr -d '\r'
spegni
kill $sveglio 2>/dev/null
