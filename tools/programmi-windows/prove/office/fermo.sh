#!/bin/bash
# Excel che ogni tanto restava su «Avvio in corso…»: due fili fermi sulle serrature delle finestre, vedi tools/wine-unito/serrature-finestre.patch.
# Lo carica vero.sh, PARTE=fermo-1, fermo-2...: aperture a turno sullo stesso Mac, con Wine già acceso come quando lo tiene pronto l'app.
#   vecchia   il motore dell'app VECCHIA (qui quella con lo stesso motore, senza la correzione)
#   nuova     il motore nuovo
# Il blocco si cerca apposta in tools/serrature: questa prova dice solo come va con Excel vero.
con() { # variante programma argomenti: nell'ambiente e con il motore di quella variante, e con le variabili che mette l'app
  local v=$1; shift
  ( m="$T/$v.app/Contents/Resources/motore"
    export WINEPREFIX="$T/pfx-$v" WINEMSYNC=1 WINEDLLOVERRIDES='winemenubuilder.exe=d' WINEDEBUG=fixme-all DOTNET_DISABLE_GUI_ERRORS=1 HML_AMBIENTE=Programmi WINEDLLPATH_FIRST="$m/lib/wine-wined3d"
    export WINE_SERVIZI_DOPO=1 WINE_CACHE_CARATTERI=1 WINE_CACHE_CERTIFICATI=1; [ -z "${LIBRERIA:-}" ] || export DYLD_INSERT_LIBRARIES="$LIBRERIA"
    cd "$WINEPREFIX" && exec "$m/bin/$1" "${@:2}" ); }
con_entro() { # secondi variante programma argomenti: se non finisce in tempo lo lascia perdere
  local s=$1 p i=0; shift; con "$@" & p=$!; while kill -0 $p 2>/dev/null && [ $i -lt "$s" ]; do sleep 1; i=$((i + 1)); done; kill -9 $p 2>/dev/null; wait $p 2>/dev/null; }
finestre_con() { con_entro 40 "$1" wine "$N/office/ufficio.exe" finestre 2> /dev/null < /dev/null | tr -d '\r' > "$T/finestre.txt"; }
excel_pid() { pgrep -f 'Office16.EXCEL.EXE' | head -1; }
campione() { # file: le pile dei fili, al più un minuto
  rm -f "$1"; sample "$(excel_pid)" 2 -file "$1" > /dev/null 2>&1 & local p=$! i=0; while kill -0 $p 2>/dev/null && [ $i -lt 60 ]; do sleep 1; i=$((i + 1)); done; kill -9 $p 2>/dev/null; }
dove_fermo() { # variante numero
  echo "== FERMO $1, apertura $2"; cut -c1-170 "$T/finestre.txt"; fotografa "fermo-$1-$2"; campione "$T/campione.txt"
  echo "  fili fermi sulla serratura delle finestre o su quella di winemac: $(grep -c _pthread_mutex_firstfit_lock_slow "$T/campione.txt")"
  sed -n '/^Call graph/,/^Total number/p' "$T/campione.txt" | grep -E 'Thread_|\(in (win32u|winemac|libsystem_pthread)' | sed -E 's/load address 0x[0-9a-f]+ *//; s/  \[0x[0-9a-f,x]*\]//g; s/^[ +!:|]+//' | cut -c1-110 | grep -B8 -A1 mutex_firstfit_lock_slow | head -60; }
pulita() { rm -rf "$T/pfx-$1"; cp -cR "$T/pulita-$1" "$T/pfx-$1"; }
spegni_con() { con_entro 30 "$1" wineserver -k; con_entro 60 "$1" wineserver -w; }
apri_con() { # variante: lascia in x come è finita (aperto, fermo, domanda, pagina, uscito) e in i i secondi
  local t; con "$1" wineserver -p600 2> /dev/null; con "$1" wine 'C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE' > "$T/excel.log" 2>&1 < /dev/null &
  t=$(ora_ms); x=
  while i=$(passati "$t" | cut -d. -f1); [ "$i" -lt 100 ]; do finestre_con "$1"
    if grep -q '\[NUIDialog\]' "$T/finestre.txt"; then x=pagina; break; fi
    if grep -q "EXCEL.*\[#32770\]" "$T/finestre.txt"; then x=domanda; break; fi     # «la schermata Start è stata chiusa in modo imprevisto»: nasce perché qui Excel si chiude di forza
    if grep -q '\[XLMAIN\]' "$T/finestre.txt" && ! grep -q '\[MsoSplash\]' "$T/finestre.txt"; then x=aperto; break; fi; sleep 1; done
  i=$(passati "$t"); [ -n "$x" ] || { [ -n "$(excel_pid)" ] && x=fermo || x=uscito; }; }
resta_acceso() { # variante: dopo la X la finestra sparisce subito e il processo no: che cosa fa intanto?
  local t s x i w; apri_con "$1"; sleep 20; t=$(ora_ms); con_entro 40 "$1" wine "$N/office/ufficio.exe" chiudi XLMAIN 2> /dev/null < /dev/null | tr -d '\r'
  for s in 10 25; do while [ -n "$(excel_pid)" ] && [ "$(passati "$t" | cut -d. -f1)" -lt $s ]; do sleep 1; done; [ -n "$(excel_pid)" ] || break
    echo "== $1, $(passati "$t") s dopo la X"; ps -o pid=,stat=,time=,%cpu= -p "$(excel_pid)"; campione "$T/campione.txt"; sed -n '/Sort by top of stack/,/^$/p' "$T/campione.txt" | head -9; lsof -nP -a -i -p "$(excel_pid)" 2>/dev/null | awk 'NR > 1 {print $8, $NF}' | sort | uniq -c | head -5
    if [ $s = 10 ]; then w=$(con_entro 40 "$1" wine winedbg --command 'info proc' 2> /dev/null < /dev/null | tr -d '\r' | grep -i excel | awk '{print $1}' | tr -d '=>' | head -1)
      con_entro 90 "$1" wine winedbg --command 'bt all' "0x$w" 2> /dev/null < /dev/null | tr -d '\r' | awk '/^Backtracing/ {n = 0; s = /EXCEL/; if (s) print; next} s && /^ *=?>?[0-9]+ / {if (n++ < 14) print}' | sed -E 's/0x[0-9a-f]{12,} //; s/\(0x[0-9a-f]+\)$//' | cut -c1-110 | head -420; fi; done
  while [ -n "$(excel_pid)" ] && [ "$(passati "$t" | cut -d. -f1)" -lt 150 ]; do sleep 1; done; nota "$1: Excel finito $(passati "$t") s dopo la X"; pkill -9 -f 'Office16.EXCEL.EXE'; spegni_con "$1"; pulita "$1"; }
vero_fermo() {
  local v n=0 t0 i x visti=0; ditto "$APP" "$T/nuova.app"; hdiutil attach -quiet -nobrowse -mountpoint "$T/dmg" "$VECCHIA" && ditto "$T/dmg/Programmi Windows.app" "$T/vecchia.app" && hdiutil detach -quiet "$T/dmg" || { no "app di prima"; return; }
  installa_vero || return; chiudi_app; apri_vero Word prima; pagine Word 100 || return; chiudi_vero Word prima; apri_vero Excel prima; pagine Excel 30 || return; chiudi_vero Excel prima; spegni; WINEPREFIX="$B/Programmi" "$APP/Contents/Resources/motore/bin/wineserver" -w
  sessione "due ambienti uguali"; for v in nuova vecchia; do cp -cR "$B/Programmi" "$T/pfx-$v"; con $v wine wineboot -u > /dev/null 2>&1; spegni_con $v; cp -cR "$T/pfx-$v" "$T/pulita-$v"; done
  shasum -a 256 "$T"/{vecchia,nuova}.app/Contents/Resources/motore/lib/wine/x86_64-unix/win32u.so | cut -c1-20
  [ "$PARTE" != fermo-1 ] || { resta_acceso nuova; resta_acceso vecchia; }
  sessione "aperture a turno"; : > "$T/conta.txt"; t0=$(date +%s)
  while [ $(($(date +%s) - t0)) -lt "${SECONDI_FERMO:-4800}" ]; do n=$((n + 1)); for v in $([ $((n % 2)) = 1 ] && echo vecchia nuova || echo nuova vecchia); do
    apri_con $v; echo "$v $x $i" >> "$T/conta.txt"
    case $x in fermo) visti=$((visti + 1)); [ $visti -gt 3 ] && echo "== FERMO $v, apertura $n" || dove_fermo $v $n ;; aperto) ;; *) echo "== $v, apertura $n: $x"; cut -c1-150 "$T/finestre.txt"; [ $x != pagina ] || fotografa "pagina-$v-$n" ;; esac
    sleep 2; pkill -9 -f 'Office16.EXCEL.EXE'; sleep 1; [ $x = aperto ] || { spegni_con $v; pulita $v; }
  done; [ $((n % 10)) != 0 ] || echo "  giro $n: $(awk '{k[$1 " " $2]++} END {for (i in k) printf "%s=%d; ", i, k[i]}' "$T/conta.txt")"; done
  for v in vecchia nuova; do nota "CONTA $v: $(awk -v v=$v '$1 == v {k[$2]++; n++} END {printf "aperture %d", n; for (i in k) printf ", %s %d", i, k[i]}' "$T/conta.txt"); tempo mediano $(awk -v v=$v '$1 == v && $2 == "aperto" {print $3}' "$T/conta.txt" | sort -n | awk '{a[NR] = $1} END {print a[int((NR + 1) / 2)]}') s"; done
  if grep -qE '^nuova (fermo|uscito)' "$T/conta.txt"; then no "il motore nuovo si è fermato"; else ok "il motore nuovo non si è mai fermato"; fi; spegni_con vecchia; spegni_con nuova
}
vero_fermo-1() { vero_fermo; }; vero_fermo-2() { vero_fermo; }; vero_fermo-3() { vero_fermo; }; vero_fermo-4() { vero_fermo; }
