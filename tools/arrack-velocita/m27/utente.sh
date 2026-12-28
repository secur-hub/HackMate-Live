#!/bin/sh
# Le prove dentro macOS 27, come utente normale; le chiama tools/arrack-m27/prova.sh: testo, pezzi, finestre.
W=/Users/Shared/hml-wine; R=$W/registri; cd "$W" || exit 1
d() { echo "HMLWINE $*"; }
p() { while IFS= read -r l; do printf 'HMLWINE %s %.230s\n' "$1" "$l"; done; }
export WINEPREFIX=$W/pfx WINEMSYNC=1 WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
wine() { DYLD_INSERT_LIBRARIES="$W/run/lib/winbridge.dylib" exec "$W/run/bin/wine" "$@"; }
spegni() { "$W/run/bin/wineserver" -k 2>/dev/null; i=0; while pgrep -x wineserver >/dev/null && [ $i -lt 20 ]; do sleep 1; i=$((i + 1)); done; pkill -9 -x wineserver 2>/dev/null; }
esito() { # nome secondi comando...
  n=$1; t=$2; shift 2; t0=$(date +%s); f=
  ( "$@" ) > "$R/$n.log" 2>&1 < /dev/null & pid=$!; i=0
  while kill -0 $pid 2>/dev/null; do sleep 1; i=$((i + 1)); [ $i -lt "$t" ] || { f=" (fermato)"; sample $pid 2 -file "$R/$n.sample" >/dev/null 2>&1; kill -9 $pid 2>/dev/null; break; }; done
  wait $pid 2>/dev/null; rc=$?; [ $rc = 0 ] && e=RIUSCITA || e="NO (uscita $rc)"
  d "ESITO $n $e$f, $(( $(date +%s) - t0 )) s"; tr -d '\r' < "$R/$n.log" | grep -v '^$' | tail -${RIGHE:-3} | p "$n"
}
# Sempre un file nuovo (cp e poi mv): se si sovrascrive, macOS tiene in memoria la firma di quello di prima e rifiuta il nuovo.
motore() { ( cd "$W/motori/$1" && find . -type f ) | while read -r x; do cp "$W/motori/$1/$x" "$W/run/$x.nuovo" && mv -f "$W/run/$x.nuovo" "$W/run/$x"; done; }
adesso() { perl -MTime::HiRes=time -e 'printf "%.0f\n", time*1e9'; }
giro() { # motore giro
  spegni; motore $1; f=$R/mis-$2-$1.txt; a=$(adesso); ( wine cmd /c ver ) >/dev/null 2>&1; b=$(adesso); echo "MIS avvio-a-freddo $((b - a))" > "$f"
  ( wine misure.exe tieni 600 ) >/dev/null 2>&1 & sleep 2
  a=$(adesso); for k in 1 2 3; do ( wine cmd /c ver ) >/dev/null 2>&1; done; b=$(adesso); echo "MIS avvio-a-caldo $(((b - a) / 3))" >> "$f"
  ( WINEDEBUG=-all; export WINEDEBUG; wine misure.exe sinc processi file memoria sistema messaggi registro gdi ) 2>/dev/null | tr -d '\r' >> "$f" & q=$!
  i=0; while kill -0 $q 2>/dev/null; do sleep 1; i=$((i + 1)); [ $i -lt 300 ] || { kill -9 $q; d "ESITO misure-$1-$2 NO (ferme)"; break; }; done
  d "misure $1 giro $2: $(grep -c '^MIS' "$f") in $i s"; }
case $1 in
testo)
  sysctl hw.optional.avx2_0 | p sistema; rm -rf "$W/pfx"; cp -R "$W/run/template" "$W/pfx"
  for m in originale arrack nostro; do spegni; motore $m
    esito "$m-avvio64" 240 wine cmd /c ver; esito "$m-avvio32" 180 wine 'C:\windows\syswow64\cmd.exe' /c ver
    [ $m = originale ] || { esito "$m-sync" 240 wine sync.exe; WINEMSYNC=0; export WINEMSYNC; spegni; esito "$m-sync-senza-msync" 240 wine sync.exe; WINEMSYNC=1; export WINEMSYNC; }
  done ;;
pezzi) ;;
finestre)  # con la scrivania accesa e ferma, così i giri si somigliano
  giro nostro 0; for g in 1 3 5; do giro originale $g; giro arrack $g; giro nostro $g; h=$((g + 1)); [ $h -gt ${GIRI:-4} ] || { giro nostro $h; giro arrack $h; giro originale $h; }; done; rm -f "$R"/mis-0-*
  spegni; motore nostro
  for b in 64 32; do ( sleep 25; "$W/finestre" ) > "$R/elenco-$b.log" 2>&1 & esito "finestra$b" 180 wine "finestra$b.exe"; p "elenco$b" < "$R/elenco-$b.log"; done
  for m in originale arrack nostro; do spegni; motore $m; rm -rf "$W/pfx-nuovo"; WINEPREFIX=$W/pfx-nuovo; export WINEPREFIX; esito "windows-nuovo-$m" 420 wine wineboot --init; spegni; done ;;
esac
