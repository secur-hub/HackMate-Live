#!/bin/sh
# Le prove, come utente normale. utente.sh testo | finestre
W=/Users/Shared/hml-wine; R=$W/registri; cd "$W" || exit 1
d() { echo "HMLWINE $*"; }
p() { while IFS= read -r l; do printf 'HMLWINE %s %.230s\n' "$1" "$l"; done; }
export WINEPREFIX=$W/pfx WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
wine() { DYLD_INSERT_LIBRARIES="$W/run/lib/winbridge.dylib" exec "$W/run/bin/wine" "$@"; }
spegni() { "$W/run/bin/wineserver" -k 2>/dev/null; sleep 3; pkill -9 -x wineserver 2>/dev/null; }
esito() { # nome secondi comando...
  n=$1; t=$2; shift 2; t0=$(date +%s); f=
  ( "$@" ) > "$R/$n.log" 2>&1 < /dev/null & pid=$!; i=0
  while kill -0 $pid 2>/dev/null; do
    sleep 1; i=$((i + 1))
    if [ $i -ge "$t" ]; then
      f=" (fermato)"; ps -axo pid,stat,time,comm | grep -i -E 'wine|\.exe' | grep -v grep | p "$n-processi"
      sample $pid 2 -file "$R/$n.sample" >/dev/null 2>&1; kill -9 $pid 2>/dev/null; break
    fi
  done
  wait $pid 2>/dev/null; rc=$?
  [ $rc = 0 ] && e=RIUSCITA || e="NO (uscita $rc)"
  d "ESITO $n $e$f, $(( $(date +%s) - t0 )) s"
  tr -d '\r' < "$R/$n.log" | grep -v '^$' | tail -${RIGHE:-12} | p "$n"
}
# Sempre un file nuovo (cp e poi mv): se si sovrascrive, macOS tiene in memoria la firma di quello di prima e rifiuta il nuovo.
motore() {
  for x in lib/wine/x86_64-unix/ntdll.so lib/wine/x86_64-unix/win32u.so bin/wineserver; do
    cp "$W/$1/$x" "$W/run/$x.nuovo" && mv -f "$W/run/$x.nuovo" "$W/run/$x"; done; d "motore $1"; }
case $1 in
testo)
  d "utente $(id -un), $(id -u)"
  esito dyld-wine 60 "$W/run/bin/wine" --version
  rm -rf "$W/pfx"; cp -R "$W/run/template" "$W/pfx"
  for m in originale corretto; do
    spegni; motore $m
    for v in 0 1; do
      [ $m$v = originale1 ] && continue
      export WINEMSYNC=$v; spegni
      esito "$m-msync$v-avvio64" 240 wine cmd /c ver
      grep -q 'Microsoft Windows' "$R/$m-msync$v-avvio64.log" || {
        # non parte: si riprova chiedendo a Wine e a dyld che cosa fanno
        spegni; RIGHE=45; export RIGHE
        ( WINEDEBUG=+process,+module,+seh,+virtual DYLD_PRINT_LIBRARIES=1; export WINEDEBUG DYLD_PRINT_LIBRARIES; esito "$m-msync$v-diagnosi" 120 wine cmd /c ver )
        unset RIGHE; continue; }
      esito "$m-msync$v-avvio32" 180 wine 'C:\windows\syswow64\cmd.exe' /c ver
      esito "$m-msync$v-sync" 180 wine sync.exe
    done
  done ;;
pezzi)
  "$W/carica" -s "$W/funzioni.txt" > "$R/funzioni.log" 2>&1; grep -v '^MANCA' "$R/funzioni.log" | p funzioni; grep '^MANCA' "$R/funzioni.log" | head -60 | p funzioni
  "$W/carica" "$W"/run/lib/wine/x86_64-unix/*.so > "$R/pezzi.log" 2>&1; grep -c '^ok' "$R/pezzi.log" | p pezzi-ok; grep '^NO' "$R/pezzi.log" | p pezzi
  "$W/carica" "$W"/originale/lib/wine/x86_64-unix/*.so 2>&1 | p pezzi-originale
  export WINEMSYNC=1; spegni
  ( WINEDEBUG=warn+all,+module; export WINEDEBUG; esito finestra-traccia 90 wine finestra64.exe ) | grep ESITO
  grep -n -i -E 'win32u|winemac|dlopen|unix' "$R/finestra-traccia.log" | head -50 | p traccia
  spegni; rm -rf "$W/pfx-nuovo"
  ( WINEPREFIX=$W/pfx-nuovo; WINEDEBUG=+module,+seh,+virtual; export WINEPREFIX WINEDEBUG; esito nuovo-traccia 120 wine wineboot --init ) | grep ESITO
  head -c 30000000 "$R/nuovo-traccia.log" > "$R/n" && mv "$R/n" "$R/nuovo-traccia.log"
  grep -n -m1 -B45 -A25 -E 'code=c0000005' "$R/nuovo-traccia.log" | p nuovo
  WINEPREFIX=$W/pfx-nuovo spegni ;;
finestre)
  export WINEMSYNC=1
  for m in originale corretto; do spegni; motore $m; RIGHE=3; esito "schermi-$m" 120 wine displays.exe 15 4; unset RIGHE
    n=$(grep -c 'odd result' "$R/schermi-$m.log"); [ "$n" = 0 ] || d "ESITO schermi-$m NO davvero: $n risposte sbagliate"; head -c 20000 "$R/schermi-$m.log" > "$R/n"; mv "$R/n" "$R/schermi-$m.log"; done
  for b in 64 32; do
    ( sleep 25; "$W/finestre" ) > "$R/elenco-$b.log" 2>&1 &
    esito "finestra$b" 180 wine "finestra$b.exe"
    p "elenco$b" < "$R/elenco-$b.log"
  done
  "$W/metal" 2>&1 | p metal
  spegni; rm -rf "$W/pfx-nuovo"; WINEPREFIX=$W/pfx-nuovo; export WINEPREFIX
  esito windows-nuovo 420 wine wineboot --init
  spegni ;;
esac
