# HackMate (F45e): Meteo e la ricerca delle città, letto da prova.sh (modo suono, parti -ricerca). Sul NUC8 BE vero Meteo
# mostra il meteo per circa un minuto e si chiude circa 27 secondi dopo che si comincia a scrivere nel campo di ricerca:
# SIGSEGV a 0xfffffffffffffff9, coda com.apple.weather.localSearch, OpaqueExistentialBox<1>::initializeWithCopy.
# Qui: la rete verso i servizi di mappe di Apple, Meteo aperto, il clic nel campo «Cerca», poi alcune città scritte piano,
# 60 secondi dopo ognuna, la scelta di un risultato; chi cade (Weather, WeatherIntents) e i rapporti in testo.
# Tasti e clic li dà l'host (meteo-ricerca.py, tastiera e tavoletta USB finte): righe «HMLBN TASTI|PREMI|LEGGI n ... .»
# sulla console, una volta per numero. Solo testo: niente immagini, niente file di Apple, niente indirizzi MAC.
k=100
ordina() { k=$((k + 1)); echo "HMLBN $1 $k $2 ."; }
conta() { /bin/ls /Users/*/Library/Logs/DiagnosticReports /Library/Logs/DiagnosticReports 2>/dev/null | grep -c "^$1-.*\.ips\$"; }
apri() { fermo 90 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/open -a Weather 2>&1 | p Meteo; }
davanti() { /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/lsappinfo info -only name "$(/bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/lsappinfo front 2>/dev/null)" 2>/dev/null | tr -d '"' | sed 's/.*=//'; }
# le righe di Meteo che contano: List, Search, Geocode di com.apple.weather, GeoServices e MapKit
reg_meteo() { fermo 150 /usr/bin/log show --last "$1" --style compact --predicate '(process BEGINSWITH "Weather") AND (subsystem BEGINSWITH "com.apple.weather" OR subsystem BEGINSWITH "com.apple.GeoServices" OR subsystem BEGINSWITH "com.apple.MapKit" OR category CONTAINS[c] "search" OR category CONTAINS[c] "geocode" OR eventMessage CONTAINS "SearchViewModel" OR eventMessage CONTAINS[c] "network")' 2>/dev/null \
  | cut -c25- | sed -E 's/0x[0-9a-f]{8,}/N/g' | awk '!v[$0]++' | tail -"$2" | p "$3"; }
cercato() { fermo 60 /usr/bin/log show --last "$1" --style compact --predicate 'process == "Weather" AND (eventMessage CONTAINS "Search module" OR eventMessage CONTAINS "SearchViewModel")' 2>/dev/null | grep -c 'Search'; }
finestra() { fermo 60 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/osascript -l JavaScript $Q/meteo-finestra.js 2>&1 | tail -1; }
# clic_fin NOME DX DY: clic a DX punti dal bordo sinistro e DY punti dal bordo alto della finestra di Meteo
clic_fin() { set -- "$1" "$2" "$3" $(finestra); echo "HMLBN finestra $1: ${4:-} ${5:-} ${6:-} ${7:-} ${8:-} ${9:-} ${10:-} ${11:-}"
  if [ "${7:-}" = finestra ]; then ordina CLIC "$(( (${8} + $2) * 10000 / $5 )) $(( (${9} + $3) * 10000 / $6 ))"; else echo "HMLBN ESITO ricerca clic $1: finestra di Meteo NON trovata"; fi; }
riapri; u=$(/usr/bin/stat -f %Su /dev/console); n=$(/usr/bin/id -u "$u" 2>/dev/null)
if [ "$u" = root ] || [ -z "$n" ]; then echo "HMLBN ESITO ricerca: nessuno alla scrivania"
else
  # la rete: interfacce (senza indirizzi MAC), strada e DNS, e se i servizi di mappe e meteo di Apple rispondono
  /sbin/ifconfig -a 2>/dev/null | grep -E '^[a-z]|inet |status' | grep -v ether | sed 's/^[[:space:]]*//' | head -30 | p rete
  /sbin/route -n get default 2>&1 | grep -E 'gateway|interface' | p rete; /usr/sbin/scutil --dns 2>/dev/null | grep -m3 nameserver | sed 's/^ *//' | p rete
  ok=0
  for h in gsp-ssl.ls.apple.com gspe1-ssl.ls.apple.com gsp64-ssl.ls.apple.com gspe35-ssl.ls.apple.com configuration.ls.apple.com weatherkit.apple.com www.apple.com; do
    r=$(fermo 40 /usr/bin/curl -s -o /dev/null -m 25 -w '%{http_code} %{time_total}s' "https://$h/" 2>/dev/null | tail -1)
    case $r in ""|000*) ;; *) ok=$((ok + 1)) ;; esac; echo "https://$h/ -> ${r:-nessuna risposta}" | p rete; done
  echo "HMLBN ESITO ricerca rete verso Apple: $([ $ok -gt 0 ] && echo SI || echo NO) ($ok siti su 7 rispondono)"
  /usr/bin/sudo -u "$u" /usr/bin/defaults read -g AppleLocale 2>&1 | p lingua; /usr/bin/sudo -u "$u" /usr/bin/defaults read -g AppleLanguages 2>&1 | tr -d ' \n' | p lingua; echo
  /usr/sbin/systemsetup -gettimezone 2>&1 | p lingua
  # la posizione: sul NUC vero Meteo ha il permesso e trova dove si trova; qui nessun Wi-Fi. Si prova a dare il permesso a Meteo
  # (solo in questo disco di prova) per vedere se la ricerca parte da sola come sul NUC
  /usr/bin/csrutil status 2>&1 | p posizione
  C=/var/db/locationd/clients.plist; /bin/ls -l $C 2>&1 | p posizione
  if [ -f $C ]; then /usr/bin/plutil -convert xml1 -o /tmp/hml-cl.plist $C 2>&1 | p posizione; grep -o '<key>[^<]*weather[^<]*</key>' /tmp/hml-cl.plist 2>/dev/null | head -5 | p posizione; fi
  k0="com.apple.weather"; /usr/libexec/PlistBuddy -c "Add :$k0 dict" $C 2>&1 | p posizione
  for kv in "Authorization integer 2" "Registered string /System/Applications/Weather.app" "BundleId string com.apple.weather" "SupportedAuthorizationMask integer 3" "AuthorizationUpgradeAvailable bool false"; do
    set -- $kv; /usr/libexec/PlistBuddy -c "Add :$k0:$1 $2 $3" $C >/dev/null 2>&1 || /usr/libexec/PlistBuddy -c "Set :$k0:$1 $3" $C 2>&1 | p posizione; done
  /usr/libexec/PlistBuddy -c "Print :$k0" $C 2>&1 | head -8 | p posizione; /usr/bin/killall locationd 2>&1 | p posizione; sleep 10
  /usr/bin/defaults read /var/db/locationd/Library/Preferences/ByHost/com.apple.locationd LocationServicesEnabled 2>&1 | sed 's/^/servizi di localizzazione: /' | p posizione
  w0=$(conta Weather); i0=$(conta WeatherIntents); t0=$(dall)
  echo "HMLBN ricerca: rapporti di prima Weather $w0, WeatherIntents $i0"
  # 1) come sul NUC vero (che cade senza scrivere: il campo di ricerca prende il fuoco da solo a 23 s e la coda localSearch
  #    parte da sola): Meteo aperto e niente tocchi per 3 minuti; se cade, una seconda volta
  for g in 1 2; do riapri
    a=$(conta Weather); b=$(conta WeatherIntents); t=$(dall); apri; pid=; i=0
    while [ $i -lt 180 ]; do sleep 3; i=$((i + 3)); qq=$(/usr/bin/pgrep -x Weather); [ -n "$pid" ] || pid=$qq; [ -z "$pid" ] || [ "$qq" = "$pid" ] || break; done
    if [ -z "$pid" ] || [ "$(/usr/bin/pgrep -x Weather)" != "$pid" ] || [ "$(conta Weather)" -gt "$a" ]; then m="caduto SI (dopo circa $(($(dall) - t)) s)"; else m="caduto NO"; fi
    [ "$g" = 2 ] || ordina LEGGI "fermo-3-minuti"; sleep 30
    echo "HMLBN ESITO ricerca fermo 3 minuti, volta $g: Meteo $m, rapporti nuovi Weather $(($(conta Weather) - a)), WeatherIntents $(($(conta WeatherIntents) - b)), righe di ricerca $(cercato 5m), davanti: $(davanti)"
    reg_meteo 5m 60 "fermo-$g"
    case $m in *NO) break ;; esac
  done
  # 2) senza scrivere: un eventuale avviso, poi clic sulle righe della barra laterale (l'elenco delle località), 60 s ognuna
  vivo Weather || { apri; sleep 60; }
  ordina PREMI 'Consenti|Allow|Continua|Continue'; sleep 30      # un eventuale avviso (posizione, benvenuto)
  apri; sleep 10; ordina LEGGI meteo-aperto; sleep 40
  echo "HMLBN ESITO ricerca Meteo aperto: $(vivo Weather && echo SI || echo NO), davanti: $(davanti)"
  reg_meteo 4m 80 meteo-avvio
  for r in 1 2 3 4; do riapri
    vivo Weather || { apri; sleep 60; }
    pid=$(/usr/bin/pgrep -x Weather); a=$(conta Weather); b=$(conta WeatherIntents); t=$(dall)
    ordina SINISTRA "$r"; sleep 20; clic_fin "barra laterale $r" 120 $((60 + r * 75)); i=0; while [ $i -lt 60 ]; do sleep 5; i=$((i + 5)); [ "$(/usr/bin/pgrep -x Weather)" = "$pid" ] || break; done
    if [ "$(/usr/bin/pgrep -x Weather)" != "$pid" ] || [ "$(conta Weather)" -gt "$a" ]; then m="caduto SI (dopo circa $(($(dall) - t)) s)"; else m="caduto NO"; fi
    echo "HMLBN ESITO ricerca clic a sinistra riga $r: Meteo $m, rapporti nuovi WeatherIntents $(($(conta WeatherIntents) - b)), righe di ricerca $(cercato 2m)"
    reg_meteo 2m 20 "sinistra-$r"
  done
  ordina TASTI esc; sleep 5
  # il campo di ricerca: il clic come la persona, se no Cmd-F
  apri; sleep 5; ordina PREMI 'Cerca|Search'; sleep 30; clic_fin "campo di ricerca" 120 60; sleep 20
  if [ "$(cercato 2m)" = 0 ]; then ordina TASTI meta_l-f; sleep 25; fi
  echo "HMLBN ESITO ricerca campo aperto: $([ "$(cercato 4m)" != 0 ] && echo SI || echo NO)"
  for c in R Roma Milano Napoli Palermo; do riapri
    if ! vivo Weather; then apri; sleep 60; ordina PREMI 'Cerca|Search'; sleep 40; fi
    pid=$(/usr/bin/pgrep -x Weather); a=$(conta Weather); b=$(conta WeatherIntents); t=$(dall)
    ordina TASTI 'meta_l-a backspace'; sleep 6
    for x in $(echo "$c" | sed 's/./& /g'); do      # piano: un tasto ogni due secondi
      case $x in [ABCDEFGHIJKLMNOPQRSTUVWXYZ]) ordina TASTI "shift-$(echo "$x" | tr A-Z a-z)" ;; *) ordina TASTI "$x" ;; esac; sleep 2; done
    i=0; while [ $i -lt 60 ]; do sleep 5; i=$((i + 5)); [ "$(/usr/bin/pgrep -x Weather)" = "$pid" ] || break; done
    ordina LEGGI "ricerca-$c"; sleep 30
    if [ "$(/usr/bin/pgrep -x Weather)" != "$pid" ] || [ "$(conta Weather)" -gt "$a" ]; then m="caduto SI (dopo circa $(($(dall) - t)) s dalla prima lettera)"; else m="caduto NO"; fi
    echo "HMLBN ESITO ricerca "$c": Meteo $m, rapporti nuovi Weather $(($(conta Weather) - a)), WeatherIntents $(($(conta WeatherIntents) - b)), righe di ricerca $(cercato 2m)"
    reg_meteo 2m 25 "ricerca-$c"
    if [ "$c" != R ] && [ "$(/usr/bin/pgrep -x Weather)" = "$pid" ]; then      # un risultato: il più in basso con quel nome, poi via
      ordina PREMI "$c"; sleep 30; clic_fin "risultato $c" 120 140; sleep 30; ordina LEGGI "scelta-$c"; sleep 20
      if [ "$(/usr/bin/pgrep -x Weather)" != "$pid" ] || [ "$(conta Weather)" -gt "$a" ]; then m="caduto SI"; else m="caduto NO"; fi
      echo "HMLBN ESITO ricerca scelta "$c": Meteo $m, rapporti nuovi WeatherIntents $(($(conta WeatherIntents) - b))"
      ordina TASTI esc; sleep 4; ordina TASTI esc; sleep 4; ordina PREMI 'Cerca|Search'; sleep 30; ordina TASTI meta_l-f; sleep 5
    fi
  done
  sleep 30; reg_meteo 30m 150 meteo-fine
  echo "HMLBN ESITO ricerca: Meteo alla fine $(vivo Weather && echo acceso || echo spento), rapporti nuovi Weather $(($(conta Weather) - w0)), WeatherIntents $(($(conta WeatherIntents) - i0)), in $(($(dall) - t0)) s"
  /usr/bin/pkill -x Weather; sleep 10
  # F45f: siriactionsd (spento in d7a1104, fix273sa) e i tre controlli di Centro di Controllo che senza di lui cadono
  echo "HMLBN ESITO siriactionsd: $(/usr/bin/pgrep -x siriactionsd >/dev/null && echo acceso || echo spento); rapporti DisplayControls $(conta DisplayControls), ScreenshotControls $(conta ScreenshotControls), WindowManagerControlsExtension $(conta WindowManagerControlsExtension), WeatherIntents $(conta WeatherIntents), Weather $(conta Weather)"
  # i rapporti di Meteo e dei suoi pezzi, in testo (eccezione, coda, cornici con gli offset)
  for f in /Users/*/Library/Logs/DiagnosticReports/Weather*.ips /Library/Logs/DiagnosticReports/Weather*.ips; do [ -f "$f" ] || continue
    echo "HMLBN rapporto-meteo ${f##*/}" | sed -E 's/-[0-9]{4}-[0-9-]{11,}/-DATA/'
    fermo 60 /usr/bin/osascript -l JavaScript $Q/meteo-arresto.js "$f" 2>&1 | head -90 | p meteo-arresto; done
  # la posizione: che cosa dice locationd di Meteo (solo se ha il permesso, niente coordinate)
  fermo 60 /usr/bin/log show --last 40m --style compact --predicate 'process == "locationd" AND eventMessage CONTAINS[c] "weather"' 2>/dev/null | cut -c25- | sed -E 's/[-+]?[0-9]+\.[0-9]{3,}/N/g' | awk '!v[$0]++' | tail -12 | p posizione
fi
