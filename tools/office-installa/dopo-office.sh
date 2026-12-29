# Lo legge prova.sh (prova «finestre») con Office installato e mai aperto: dopo un riavvio di Wine un programma nostro apre la sua finestra?
# Se no: chi parte e in che ordine, explorer è vivo, il driver è registrato? Poi si rimettono i pezzi di prima, uno alla volta, sullo stesso prefisso.
TRACCE=err+all,fixme-all,+timestamp,+pid,+explorer,+system,+win,+winstation,+process,+service,+wineboot,+loaddll
ordine() { # registro: chi avvia chi, con le ore; che cosa carica wineboot; che cosa fa explorer
  local l=$1 p; echo "-- ordine degli avvii"
  LC_ALL=C grep -aE 'CreateProcessInternalW (app|started)|service_start|starting explorer|started explorer|failed to start|display guid|load_graphics_driver|nodrv|Operation done|boot event|timed out|1722' "$l" | sed "s/$(id -un)/utente/g" | cut -c1-210 | head -120
  for p in wineboot explorer services; do echo "-- $p: librerie caricate, con le ore"
    LC_ALL=C grep -aiE "build_module Loaded .*\\\\$p\.exe" "$l" | head -2 | cut -c1-140
    p=$(LC_ALL=C grep -aiE "build_module Loaded .*\\\\$p\.exe" "$l" | head -1 | cut -d: -f2); [ -n "$p" ] && LC_ALL=C grep -aE "^[0-9.]+:$p:.*build_module Loaded" "$l" | grep -oiE '^[0-9.]+|[^\\"]+\.(dll|drv|exe|so)"' | tr -d '"' | tr '\n' ' ' | cut -c1-1800; echo; done
  echo "-- finestre Desktop create"; LC_ALL=C grep -aE 'WIN_CreateWindowEx|NtUserCreateWindowEx|create_window_handle' "$l" | grep -aE '#32769|#8001|Message' | cut -c1-200 | head -12; }
riaccendi() { # nome quante: come nel giro vero, prima la sicurezza, poi Click-to-Run, poi il programma
  local n=$1 i l e t male=0; for i in $(seq 1 "$2"); do spegni; "$W/run/bin/wineserver" -w 2>/dev/null; [ -z "${SENZA_CARTELLE:-}" ] || togli_cartelle; l=$R/$n-$i.log; t=$R/$n-$i.txt; export WINEDEBUG=$TRACCE
    entro 40 wine net start SamSs > "$l" 2>&1 < /dev/null; entro 90 wine net start ClickToRunSvc >> "$l" 2>&1 < /dev/null
    wine 'C:\uso.exe' mostra 25 > "$t" 2>> "$l" < /dev/null & sleep 18
    e=$(WINEDEBUG=err+all entro 30 wine "$W/finestre.exe" 2>> "$l" < /dev/null | tr -d '\r' | tail -1)
    echo "ESITO $n accensione $i: $(tr -d '\r' < "$t" | tr '\n' ' '); $e; «no driver» $(grep -c 'no driver could be loaded' "$l")"
    if grep -q 'no driver could be loaded' "$l" || ! grep -q 'finestra aperta' "$t"; then male=$((male + 1)); fi
    if [ $i = 1 ]; then echo "-- programmi accesi"; processi | cut -c1-130
      echo "-- driver registrati"; WINEDEBUG=-all entro 30 wine reg query 'HKLM\System\CurrentControlSet\Control\Video' /s 2>/dev/null | tr -d '\r' | grep -E 'Video|Driver' | head -8
      if grep -q 'no driver could be loaded' "$l"; then e=$(pgrep -f 'explorer.exe /desktop' | head -1); [ -z "$e" ] || { entro 60 sample "$e" 3 -file "$R/$n-explorer.log" > /dev/null 2>&1; riassunto campione "$R/$n-explorer.log" | head -60; }; fi
      spegni; ordine "$l"; fi; done; spegni; export WINEDEBUG=err+all,fixme+all; echo "RISULTATO $n: $male su $2 senza finestre"; return $male; }
# Come al primo avvio di un utente diverso da quello del modello (macOS 27): la sua cartella non c'è. I collegamenti alle cartelle del Mac
# si tolgono come collegamenti: quello che c'è dentro non si tocca
togli_cartelle() { local u="$C/users/$(id -un)"; [ -d "$u" ] && [ ! -L "$u" ] || return 0; find "$u" -type l -delete; rm -rf "$u"; }
rimetti() { local da=$1 f; shift; spegni; for f in "$@"; do [ -f "$da/$f" ] || { echo "  manca $f"; continue; }; echo "  rimesso ${f##*/}"; rm -f "$W/run/$f"; cp "$da/$f" "$W/run/$f"
  case $f in lib/wine/x86_64-windows/*) rm -f "$C/windows/system32/${f##*/}"; cp "$da/$f" "$C/windows/system32/";; esac; done; }
cp "$W/uso.exe" "$C/uso.exe"; echo "== Office installato e mai aperto, Wine riacceso"
echo "servizi automatici: $(wine reg query 'HKLM\System\CurrentControlSet\Services\ClickToRunSvc' /v Start 2>/dev/null | tr -d '\r' | grep Start)"
if [ -f "$W/pezzi/wineboot-corretto.exe" ]; then   # la correzione della 77: con le cartelle dell'utente già presenti e al primo avvio, quando mancano
  X=lib/wine/x86_64-windows; mkdir -p "$W/w/$X"; cp "$W/pezzi/wineboot-corretto.exe" "$W/w/$X/wineboot.exe"; rimetti "$W/w" $X/wineboot.exe
  riaccendi corretto-presenti 5; SENZA_CARTELLE=1 riaccendi corretto-mancanti 5; cartelle; ls "$C/users/$(id -un)/AppData/Local" 2>/dev/null | grep -x Temp
elif riaccendi intero 3; then echo "Le finestre si aprono"; else
  mkdir -p "$W/nuovi"; cp -R "$W/run/lib" "$W/nuovi/"; X=lib/wine/x86_64-windows; V=$W/pezzi/prima
  for v in tutte solo72 solo77 base; do [ -f "$W/pezzi/wineboot-$v.exe" ] || continue; echo "== wineboot: $v"; mkdir -p "$W/w/$X"; cp "$W/pezzi/wineboot-$v.exe" "$W/w/$X/wineboot.exe"; rimetti "$W/w" $X/wineboot.exe; riaccendi "wineboot-$v" 2; done
  rimetti "$W/nuovi" $X/wineboot.exe
  echo "== dnsapi e attività di prima"; rimetti "$V" $X/dnsapi.dll lib/wine/x86_64-unix/dnsapi.so $X/schedsvc.dll; riaccendi dnsapi 2; rimetti "$W/nuovi" $X/dnsapi.dll lib/wine/x86_64-unix/dnsapi.so $X/schedsvc.dll
  echo "== driver del Mac di prima"; rimetti "$V" lib/wine/x86_64-unix/winemac.so lib/wine/x86_64-unix/win32u.so; riaccendi mac 2
fi
