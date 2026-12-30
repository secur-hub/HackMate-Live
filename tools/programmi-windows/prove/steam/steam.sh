#!/bin/bash
# Steam per Windows dentro l'app: lo carica prove/prova.sh con ALTRE_PROVE, gruppo «steam_app». STEAM_SETUP: l'installatore, scaricato da Valve nella
# stessa corsa. PARTE: com-e (l'app così com'è) | corretta (l'app con i sorgenti di adesso, Mac in italiano) |
# opzioni, motore (solo Steam avviato in modi diversi, per capire che cosa lo ferma; «motore» con la kernelbase di kernelbase.sh).
# Ci si ferma alla pagina di accesso: nessun account, nessuna casella riempita. Di Steam non esce niente: numeri, nomi e foto cifrate.
S="$(dirname "${BASH_SOURCE[0]}")"; GI="$B/Giochi"; ST="$GI/drive_c/Program Files (x86)/Steam"; W='C:\Program Files (x86)\Steam\steam.exe'
giochi_qui() { WINEPREFIX="$GI" WINEMSYNC=1 WINEDEBUG=-all WINEDLLOVERRIDES='winemenubuilder.exe=d' "$APP/Contents/Resources/motore/bin/wine" "$@" 2> /dev/null < /dev/null; }
tocca() { entro 30 giochi_qui "$N/steam/tocca.exe" "$@"; }
v() { "$T/vista" "$@"; }
di_steam() { ps -axww -o pid=,time=,args= | grep -iE 'steam(webhelper|service|errorreporter)?(64)?\.exe' | grep -vE 'grep|SteamSetup|tocca\.exe|MacOS/avvia'; }
tipo() { awk '{r = tolower($0); if (!match(r, /steam[a-z0-9]*\.exe/)) next; n = substr(r, RSTART, RLENGTH - 4); t = "principale"; for (i = 3; i <= NF; i++) if ($i ~ /^--type=/) t = substr($i, 8); print $1, $2, n ":" t}'; }   # pid tempo programma:tipo
pidi() { di_steam | awk '{printf "%s%s", s, $1; s = ","}'; }
finestre_steam() { local p; p=$(pidi); [ -z "$p" ] || v finestre "$p"; }
secondi() { awk '{n = split($2, a, ":"); t = 0; for (i = 1; i <= n; i++) t = t * 60 + a[i]; s += t} END {printf "%.1f", s}'; }
foto_pagina() { mkdir -p foto; screencapture -x "foto/$PARTE-$1.png"; }
# La finestra più grande di steamwebhelper, misurata e fotografata. Disegnata: non di un colore solo, con contorni, e ci si leggono almeno quattro scritte
misura() { # nome della foto
  local w; w=$(finestre_steam | sort -t' ' -k3 | awk '{split($3, a, "x"); if (a[1] * a[2] > m) {m = a[1] * a[2]; r = $0}} END {print r}'); [ -n "$w" ] || { MIS="nessuna finestra"; return 1; }
  mkdir -p foto; MIS="$(echo "$w" | cut -d' ' -f3) $(v misura "${w%% *}" "foto/$PARTE-$1.png")"; v leggi "foto/$PARTE-$1.png" > "$T/letto.txt" 2>/dev/null; SCRITTE=$(wc -l < "$T/letto.txt" | tr -d ' ')
  PAROLE=$(grep -oiE 'sign in|account name|password|remember me|QR|create|accedi|nome account|ricordami|crea|steam' "$T/letto.txt" | tr '[:upper:]' '[:lower:]' | sort -u | tr '\n' ',')
  MIS="$MIS scritte=$SCRITTE (${PAROLE%,})"; echo "$MIS" | awk '{for (i = 1; i <= NF; i++) {split($i, a, "="); x[a[1]] = a[2]}} END {exit !(x["colori"] >= 12 && x["comune"] < 97 && x["bordi"] > 0.2)}' && [ "$SCRITTE" -ge 4 ]; }
accesso() { grep -qiE 'password|account name|nome account|\bQR\b' "$T/letto.txt"; }
# Segue Steam finché mostra la pagina di accesso disegnata. Ogni cambiamento di finestre o di processi è una riga
fino_accesso() { # nome secondi
  local t0 prima='' ora i=0 pids="$T/pid-$1.txt"; t0=$(date +%s); : > "$pids"; PRIMA_FINESTRA=''
  while i=$(($(date +%s) - t0)); [ $i -lt "$2" ]; do
    di_steam | tipo >> "$pids"; ora=$(finestre_steam | awk '{print $3, $5, $6}' | sort | tr '\n' ';'); [ -z "$ora" ] || [ -n "$PRIMA_FINESTRA" ] || PRIMA_FINESTRA=$i
    [ "$ora" = "$prima" ] || echo "  $i s: finestre: ${ora:-nessuna} processi: $(di_steam | tipo | cut -d' ' -f3 | sort | uniq -c | awk '{printf "%s x%s ", $2, $1}') Steam $(du -sm "$ST" 2>/dev/null | cut -f1) MB"; prima=$ora
    if [ -d "$ST/logs" ] && misura "$1" && accesso; then QUANDO=$i; echo "  $i s: pagina di accesso: $MIS"; return 0; fi; sleep 3
  done; QUANDO=$i; echo "  $i s: niente pagina di accesso; ultima misura: $MIS"; tocca finestre | grep -v 'tocca' | cut -c1-150; return 1; }
opzioni() { di_steam | grep -i steamwebhelper | grep -v -- '--type=' | head -1 | grep -oE -- ' --?[a-zA-Z][a-zA-Z-]+' | sort -u | tr -d '\n'; echo; }
veglia() { # nome secondi: resta aperta: quanti processi muoiono, quanto processore usa, la finestra resta disegnata?
  local c0 c1 t0 i; di_steam | tipo | sort > "$T/a.txt"; c0=$(di_steam | tipo | secondi); t0=$(date +%s)
  while i=$(($(date +%s) - t0)); [ $i -lt "$2" ]; do sleep 5; di_steam | tipo >> "$T/pid-$1.txt"; done; c1=$(di_steam | tipo | secondi); di_steam | tipo | sort > "$T/b.txt"
  local morti nuovi; morti=$(comm -23 <(cut -d' ' -f1,3 "$T/a.txt" | sort) <(cut -d' ' -f1,3 "$T/b.txt" | sort) | wc -l | tr -d ' '); nuovi=$(comm -13 <(cut -d' ' -f1,3 "$T/a.txt" | sort) <(cut -d' ' -f1,3 "$T/b.txt" | sort) | wc -l | tr -d ' ')
  c0=$(echo "$c0 $c1 $i" | awk '{printf "%.0f", ($2 - $1) * 100 / $3}')
  nota "$1, aperta $i s: processi spariti $morti, nuovi $nuovi; processore $c0% di un core; processi visti dall'avvio: $(awk '{print $1, $3}' "$T/pid-$1.txt" | sort -u | cut -d' ' -f2 | sort | uniq -c | awk '{printf "%s %s, ", $1, $2}')"
  if misura "$1-dopo"; then ok "$1: dopo $i s la finestra è ancora disegnata" "$MIS"; else no "$1: dopo $i s la finestra non è disegnata" "$MIS"; fi; }
registri_steam() { # solo gli errori di Chromium e i conti, senza indirizzi né identificativi
  local f; for f in "$ST"/logs/cef_log.txt "$ST"/logs/webhelper*.txt "$ST"/logs/bootstrap_log.txt; do [ -f "$f" ] || continue; echo "-- $(basename "$f"): $(wc -l < "$f" | tr -d ' ') righe"
    LC_ALL=C grep -aiE 'error|fatal|gpu|crash|fail|exit|unexpected' "$f" | sed -E 's/[0-9]{1,3}(\.[0-9]{1,3}){3}(:[0-9]+)?/IP/g; s#https?://[^ "]*#URL#g; s/^\[?[0-9: .\/-]+\]? *//; s/\[[0-9]+[:.\/0-9]*:/[/; s/0x[0-9a-fA-F]+/0x/g; s/[0-9]{5,}/N/g' | cut -c1-210 | sort | uniq -c | sort -rn | head -"${1:-14}"; done
  [ -z "$(ls "$ST/dumps" 2>/dev/null)" ] || echo "-- cadute registrate: $(find "$ST/dumps" -name '*.dmp' | wc -l | tr -d ' ')"; }
chiudi_steam() { # con la X, e quanto ci mette
  local t i=0; t=$(ora_ms); { tocca chiudi steamwebhelper.exe; tocca chiudi steam.exe; } | tr -d '\r' | tr '\n' ' '; while [ -n "$(pidi)" ] && [ $i -lt 60 ]; do sleep 1; i=$((i + 1)); done
  if [ -z "$(pidi)" ]; then ok "$1: con la X Steam si chiude del tutto" "$(passati "$t") s"; else nota "$1: 60 s dopo la X restano: $(di_steam | tipo | cut -d' ' -f3 | sort | uniq -c | tr '\n' ' ')"; return 1; fi; }
ferma_giochi() { WINEPREFIX="$GI" "$APP/Contents/Resources/motore/bin/wineserver" -k; WINEPREFIX="$GI" "$APP/Contents/Resources/motore/bin/wineserver" -w; pkill -f 'Steam.app/Contents/MacOS/avvia'; sleep 2; }
steam_qui() { # variante: le stesse variabili dell'app in Giochi, più opzioni e registri
  WINEPREFIX="$GI" WINEMSYNC="${MS:-1}" WINEDLLOVERRIDES='winemenubuilder.exe=d' WINEDEBUG="${DB:--all}" HML_STEAMWEBHELPER="${WH:-}" DYLD_INSERT_LIBRARIES="$APP/Contents/Resources/motore/lib/winbridge.dylib" DXMT_LOG_PATH="${DX:-none}" ARRACK_CPUS=0 "$APP/Contents/Resources/motore/bin/wine" "$W" "$@" > "$T/variante.log" 2>&1 < /dev/null & }
dove_ferma() { # che cosa fanno i processi di Steam: i fili e le funzioni in cui stanno
  local p t _; di_steam | tipo | while read -r p _ t; do sample "$p" 2 -file "$T/s.txt" > /dev/null 2>&1; echo "-- $t: $(grep -cE '^ +[0-9]+ Thread_' "$T/s.txt") fili"; sed -n '/Sort by top of stack/,/^$/p' "$T/s.txt" | sed 1d | awk 'NF' | cut -c1-110 | head -8; done; echo "-- Wine"; righe_wine; }
righe_wine() { grep -aE 'err:|fixme:|warn:' "$T/variante.log" | sed -E 's/0x[0-9a-fA-F]+/0x/g; s/[0-9A-F]{8,}/N/g' | cut -c1-190 | sort | uniq -c | sort -rn | head -"${1:-14}"; }
prova_varianti() { # lo stesso Steam avviato in modi diversi, ognuno da zero
  segui_pagine_steam || return; sleep 25; ferma_giochi; chiudi_app; echo "impostazioni di Steam nel registro:"; giochi_qui reg query 'HKCU\Software\Valve\Steam' | tr -d '\r' | grep REG_ | awk '{print $1, $2, ($2 == "REG_DWORD" ? $3 : "")}' | tr '\n' ';'; echo
  DB=err+all,fixme-all
  if [ "$PARTE" = opzioni ]; then
    GUARDA=1 variante di-serie; MS=0 GUARDA=1 variante senza-msync; variante due-opzioni -cef-disable-gpu -cef-disable-gpu-compositing
    giochi_qui reg add 'HKCU\Software\Valve\Steam' /v GPUAccelWebViewsV3 /t REG_DWORD /d 0 /f > /dev/null; GUARDA=1 variante registro; variante registro-ancora; giochi_qui reg delete 'HKCU\Software\Valve\Steam' /v GPUAccelWebViewsV3 /f > /dev/null; variante due-opzioni-ancora -cef-disable-gpu -cef-disable-gpu-compositing
  else
    WH=--disable-stack-profiler GUARDA=1 variante senza-profilo; WH=--in-process-gpu GUARDA=1 variante gpu-dentro; WH='--disable-gpu --disable-gpu-compositing' variante senza-gpu
    WH='--no-sandbox --in-process-gpu --disable-gpu --disable-stack-profiler' variante ricetta; WH=--disable-stack-profiler variante senza-profilo-ancora; WH='--disable-gpu --disable-gpu-compositing --disable-stack-profiler' variante senza-gpu-senza-profilo
  fi; }
segui_pagine_steam() { # l'installazione, senza misure: serve alle varianti
  mv "$STEAM_SETUP" "$HOME/Downloads/SteamSetup.exe"; : > "$D"; app; rispondi "ambiente=Giochi"; segna; open "$HOME/Downloads/SteamSetup.exe"; aspetta 420 dopo 'finestra di SteamSetup.exe'
  segui_pagine SteamSetup.exe 420 | grep -vE '^(spenta|accesa)\|'; [ "${PIPESTATUS[0]}" = 0 ] || { no "installatore"; return 1; }
  aspetta 600 eval "di_steam | grep -q -- '--type=gpu-process'" || { no "Steam non arriva al suo browser"; return 1; }; ok "Steam installato e aggiornato"; }
variante() { # nome opzioni...: un avvio, le opzioni che arrivano a steamwebhelper, disegnata sì o no, processore
  local n=$1; shift; sessione "variante: $n"; rm -f "$ST"/logs/cef_log.txt "$ST"/logs/webhelper*.txt; steam_qui "$@"
  if fino_accesso "$n" 150; then nota "variante $n: disegnata dopo $QUANDO s, $MIS"; veglia "$n" 40; else nota "variante $n: NON disegnata in $QUANDO s, $MIS"; [ -z "${GUARDA:-}" ] || dove_ferma; fi
  echo "  opzioni di steamwebhelper: $(opzioni)"; registri_steam 6; chiudi_steam "$n" || true; ferma_giochi; }

app_nuova() { # i sorgenti di questo ramo dentro la stessa app, con lo stesso motore
  local q; q=$(cd "$Q/../app" && pwd); swiftc -O -swift-version 5 -target x86_64-apple-macos15.0 -emit-library -module-name Programmi -o "$T/libProgrammi.dylib" -Xlinker -install_name -Xlinker @rpath/libProgrammi.dylib -framework AppKit "$q"/{Nucleo,Motore,Avviatori,Attivita,Avviatore,Finestra}.swift || return 1
  cp "$T/libProgrammi.dylib" "$APP/Contents/Frameworks/"; codesign -s - -f "$APP/Contents/Frameworks/libProgrammi.dylib" 2>/dev/null; codesign -s - -f "$APP" 2>/dev/null; codesign --verify --strict "$APP"; }

steam_app() {
  local t i a t_inst x=SteamSetup.exe
  clang -arch x86_64 -fobjc-arc -O2 -Wno-deprecated-declarations -o "$T/vista" "$S/vista.m" -framework Cocoa -framework Metal -framework Vision || { no "vista"; return; }; . "$S/pagine.sh"
  nota "schede con Metal di questo Mac: $(v metal x | tr '\n' ' ')"; echo "schermo: $(system_profiler SPDisplaysDataType 2>/dev/null | grep -E 'Resolution|Chipset' | tr -s ' ' | tr '\n' ' ')"
  if [ "$PARTE" = motore ]; then for i in x86_64 i386; do cp "$N/kernelbase/$i.dll" "$APP/Contents/Resources/motore/lib/wine/$i-windows/kernelbase.dll"; done; codesign -s - -f "$APP" 2>/dev/null; fi
  case "$PARTE" in opzioni|motore) prova_varianti; return ;; esac
  if [ "$PARTE" = corretta ]; then
    defaults write -g AppleLanguages -array it-IT; defaults write -g AppleLocale it_IT; prova "app con i sorgenti di adesso" app_nuova
    sessione "un installatore nostro che alla fine apre il programma"; prova "l'app dice che ha finito, con il programma aperto" installa "Installa Prova Aperta.exe" Giochi "Prova Aperta" 240; prova "e il programma è rimasto aperto" vede ff00ff; ferma_giochi; chiudi_app
  fi
  sessione "installazione, come la fa l'utente"; mv "$STEAM_SETUP" "$HOME/Downloads/$x"; ls -l "$HOME/Downloads/$x" | awk '{print $5, "byte"}'; i=$(liberi); : > "$D"; app; rispondi "ambiente=Giochi"; segna; t=$(date +%s); open "$HOME/Downloads/$x"
  if aspetta 420 dopo "finestra di $x"; then ok "l'installatore di Steam si apre in Giochi" "$(($(date +%s) - t)) s dal doppio clic, con l'ambiente da creare: $([ "$PARTE" = corretta ] && echo no || echo sì)"; else no "l'installatore non si apre"; foto_pagina installatore-assente; return; fi
  segui_pagine $x 420 > "$T/pagine.txt"; a=$?; cat "$T/pagine.txt"; [ $a = 0 ] || { no "installatore" "$(tail -1 "$T/pagine.txt")"; foto_pagina fermo; tocca finestre | cut -c1-150; return; }
  t_inst=$T_FINE; ok "installatore arrivato in fondo" "$((t_inst - t)) s in tutto, $(du -sm "$ST" | cut -f1) MB, $(tr '\n' ' ' < "$T/pagine.txt" | grep -o 'casella|.*Steam|a[^ ]*' || true)"

  sessione "primo avvio, fatto partire dall'installatore"
  ( i=0; while [ $i -lt 1500 ]; do if grep -q "finito $x" "$D"; then echo $(($(date +%s) - t_inst)) > "$T/finito.txt"; break; fi; sleep 1; i=$((i + 1)); done ) &
  if fino_accesso primo 900; then ok "Steam arriva alla pagina di accesso, disegnata" "$QUANDO s dopo Fine, aggiornamento compreso; $MIS"; else no "Steam: niente pagina di accesso disegnata" "$QUANDO s; $MIS"; fi
  nota "Steam occupa $(du -sm "$ST" | cut -f1) MB, tutto l'ambiente $(du -sm "$GI" | cut -f1); prima finestra dopo ${PRIMA_FINESTRA:-?} s"; echo "  opzioni di steamwebhelper: $(opzioni)"; foto_pagina primo-schermo; veglia primo 120; registri_steam
  if [ -s "$T/finito.txt" ]; then ok "l'app ha capito che l'installazione è finita" "$(cat "$T/finito.txt") s dopo Fine"; else no "per l'app l'installazione è ancora in corso, con Steam aperto" "$(($(date +%s) - t_inst)) s dopo Fine"; fi
  comando "foto $T/finestra.png"; ! aspetta 10 test -s "$T/finestra.png" || cp "$T/finestra.png" "foto/$PARTE-app.png"
  sessione "icona"; ls "$AV"; prova "icona di Steam" test -d "$AV/Steam.app"; prova "icona vera, non generica" grep -q 'icona vera per Steam$' "$D"; nota "icone: $(ls "$AV" | tr '\n' ',')"
  [ -d "$AV/Steam.app" ] || return
  sessione "clic sull'icona con Steam già aperto"; segna; a=$(di_steam | tipo | grep -c 'steam:principale'); open "$AV/Steam.app"; sleep 25; nota "Steam aperti prima $a, dopo $(di_steam | tipo | grep -c 'steam:principale'); $(tail -n +$((SEGNO + 1)) "$D" | cut -d' ' -f2- | grep -iE 'steam' | cut -c1-110 | tr '\n' ';')"; misura clic-aperto && ok "la finestra è ancora lì, disegnata" "$MIS" || no "dopo il secondo clic la finestra non è disegnata" "$MIS"
  prova "nessun messaggio di errore" bash -c "! tail -n +$((SEGNO + 1)) '$D' | grep -q 'domanda avviatore'"
  chiudi_steam primo || ferma_giochi
  [ -s "$T/finito.txt" ] || { aspetta 90 test -s "$T/finito.txt"; nota "chiuso Steam, l'app dice finito: $([ -s "$T/finito.txt" ] && echo sì || echo no)"; }

  sessione "riapertura dall'icona, ad app chiusa"; chiudi_app; sleep 3; rm -f "$ST"/logs/cef_log.txt; segna; open "$AV/Steam.app"
  if fino_accesso seconda 240; then ok "riaperto dall'icona, pagina di accesso disegnata" "$QUANDO s; $MIS"; else no "riaperto: niente pagina di accesso disegnata" "$QUANDO s; $MIS"; registri_steam; fi; tail -n +$((SEGNO + 1)) "$D" | cut -d' ' -f2- | cut -c1-110; veglia seconda 60
  sessione "Chiudi tutto dell'app"; app; rispondi "chiudi=Chiudi tutto" "forza=Aspetta"; segna; t=$(ora_ms); comando "chiudi Giochi"; aspetta 90 dopo 'chiusura di Giochi'; a=$(grep -o 'chiusura di Giochi.*' "$D" | tail -1)
  if dopo 'tutto chiuso' && [ -z "$(pidi)" ]; then ok "«Chiudi tutto» chiude Steam" "$(passati "$t") s"; else nota "«Chiudi tutto» senza forzare: $a, dopo $(passati "$t") s"; rispondi "chiudi=Chiudi tutto" "forza=Chiudi di forza"; segna; comando "chiudi Giochi"; aspetta 90 dopo 'tutto chiuso'; prova "con «Chiudi di forza» si chiude" test -z "$(pidi)"; fi
  sleep 4; prova "senza falsi errori dell'avviatore" bash -c "! tail -n +$((SEGNO + 1)) '$D' | grep -q 'domanda avviatore'"; chiudi_app; ferma_giochi

  [ "$PARTE" = corretta ] || { DB=err+all,fixme-all DX="$T/dxmt" ; mkdir -p "$T/dxmt"; variante diagnosi; echo "-- Wine"; grep -aE 'err:|fixme:' "$T/variante.log" | sed -E 's/^[0-9a-f.:]+//; s/0x[0-9a-fA-F]+/0x/g; s/[0-9]{5,}/N/g' | cut -c1-170 | sort | uniq -c | sort -rn | head -25
    echo "-- DXMT"; find "$T/dxmt" -type f | while read -r i; do echo "$(basename "$i")"; grep -aE 'err|warn' "$i" | sort | uniq -c | head -6; done; return; }
  variante gpu-spenta -cef-disable-gpu
  printf 'REGEDIT4\n\n[HKEY_CURRENT_USER\\Software\\Wine\\AppDefaults\\steamwebhelper.exe\\DllOverrides]\n"d3d11"=""\n' > "$T/senza-d3d11.reg"; giochi_qui regedit /S "Z:$T/senza-d3d11.reg"; variante senza-d3d11
}
