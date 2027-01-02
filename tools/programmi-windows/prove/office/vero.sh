#!/bin/bash
# Office di Microsoft dentro l'app, solo dal giro prova-programmi-office.yml. PARTE, un Mac per ognuna:
#   avvii        installazione in un ambiente che non c'è ancora, i tre programmi aperti dalle icone, chiusi e riaperti; Giochi; rimozione
#   documenti    installazione, documenti con il doppio clic e con «Apri con», app aggiornata, «Ripara»
#   tempi        Word ed Excel con l'app VECCHIA e poi con quella nuova, sullo stesso Mac: quanto ci mettono ad aprirsi
#   chiusura     quanto resta acceso Excel dopo la X, con l'app VECCHIA e con quella nuova a turno: conta anche quante volte è già stato aperto
#   fermo        Excel aperto centinaia di volte con i due motori e con i pezzi nuovi spenti, vedi fermo.sh
#   rete         come avvii, ma i file li scarica l'installatore: quanto spazio serve a chi non li ha già?
# OFFICE_SORGENTE: la cartella con setup.exe e i file. OFFICE_XML: la configurazione. PROVA_GENERALE=si: con il finto Office, per provare le prove.
# Le foto delle finestre di Office vanno nella cartella foto, che esce solo cifrata.
nota() { echo "--   $1" | tee -a "$R/esiti.txt"; }
risp() { rispondi "libreria=${LIBRERIA:-}" "$@"; }
rett() { sed -nE 's/.* ([0-9]+)x([0-9]+) @(-?[0-9]+),(-?[0-9]+)$/\3 \4 \1 \2/p' | awk '{x = $1 < 0 ? 0 : $1; y = $2 < 0 ? 0 : $2; print x "," y "," $3 - (x - $1) "," $4 - (y - $2)}'; }
finestra_di() { finestre_win > /dev/null; grep "\[$(classe_di "$1")\]" "$T/finestre.txt" | grep -m1 -E "${2:-.}"; }
fotografa() { mkdir -p foto; screencapture -x ${2:+-R "$2"} "foto/$1.png"; }
ora_ms() { perl -MTime::HiRes=time -e 'printf "%.1f", time'; }
passati() { echo "$1 $(ora_ms)" | awk '{printf "%.1f", $2 - $1}'; }
acceso() { pgrep -f "Office16.$(nome_di "$1").EXE" > /dev/null; }
pagina_sopra() { grep -q '\[NUIDialog\]' "$T/finestre.txt"; }
# Disegnata: dentro la finestra si leggono almeno otto scritte, fra cui una delle schede o delle voci dell'inizio
disegnata() { local x; x=$(finestra_di "$1" | rett); [ -n "$x" ] || return 1; g leggi "$x" > "$T/letto.txt"; [ "$(wc -l < "$T/letto.txt")" -ge 8 ] && grep -qiE ' (home|file|inserisci|nuovo|apri|recenti)$| home inserisci ' "$T/letto.txt"; }     # Word può riaprire l'ultimo documento, e i nomi delle schede escono su una riga sola
scritto() { local x; x=$(finestra_di "$1" "$2" | rett); [ -n "$x" ] || return 1; g leggi "$x" > "$T/letto.txt"; grep -qiE 'Hack ?Mate documento|documento nostro' "$T/letto.txt"; }
attesa() { [ "${PROVA_GENERALE:-}" = si ] && echo 25 || echo "$1"; }
# Davanti a una pagina che non è fra le tre autorizzate: foto, e non si tocca più niente
pagine() { # programma secondi: le pagine possono arrivare anche dopo un minuto
  local i=0; while [ $i -lt "$(attesa "$2")" ]; do finestre_win > /dev/null; ! pagina_sopra || break; sleep 5; i=$((i + 7)); done
  avanti "$1" > "$T/avanti.txt"; local e=$?; cat "$T/avanti.txt"; grep '^PREMUTO' "$T/avanti.txt" | while read -r i; do nota "$1: $i"; done
  [ $e != 0 ] || return 0
  fotografa "pagina-sconosciuta-$1"; grep -v explorer "$T/finestre.txt" | cut -c1-160; no "$1: una pagina non prevista, mi fermo senza premere" "$(tail -1 "$T/avanti.txt")"
  [ "${PROVA_GENERALE:-}" = si ] && { chiudi_office; return 0; }; return 1
}
apri_vero() { # programma etichetta: dalla sua icona, con i tempi
  local a=$1 t x; t=$(ora_ms); segna; open "$AV/$a.app"
  # contare le finestre accende Wine: dopo un aggiornamento si aspetta prima che l'avviatore abbia deciso
  [ "$2" != aggiornata ] || aspetta 420 dopo 'finestra di|domanda avviatore|chiuso '
  if aspetta "$(attesa 420)" finestra_di "$a"; then ok "$a, $2: si apre" "finestra dopo $(passati "$t") s"; else no "$a, $2: non si apre"; fotografa "$a-$2"; return 1; fi
  if aspetta "$(attesa 180)" disegnata "$a"; then ok "$a, $2: finestra disegnata" "dopo $(passati "$t") s"; else no "$a, $2: finestra non disegnata" "scritte lette: $(wc -l < "$T/letto.txt" | tr -d ' ')"; fi
  head -25 "$T/letto.txt" | cut -d' ' -f3- | tr '\n' '|'; echo; x=$(finestra_di "$a" | rett); [ -z "$x" ] || fotografa "$a-$2" "$x"
}
chiudi_vero() { # programma etichetta: come con la X
  local i=0 t; t=$(ora_ms); entro 40 wine_qui "$N/office/ufficio.exe" chiudi "$(classe_di "$1")" | tr -d '\r'
  while acceso "$1" && [ $i -lt 60 ]; do sleep 1; i=$((i + 1)); done
  if acceso "$1"; then nota "$1, $2: ancora acceso dopo $(passati "$t") s, chiuso di forza"; finestre_win | grep -v explorer | cut -c1-150; else ok "$1, $2: si chiude da solo" "$(passati "$t") s"; fi; chiudi_office
}

senza_scheda() { # solo per la prova: i Mac di GitHub non hanno scheda grafica, disegna il processore
  printf 'REGEDIT4\n\n[HKEY_CURRENT_USER\\Software\\Wine\\Mac Driver]\n"AllowSoftwareRendering"="y"\n' > "$T/senza-scheda.reg"; wine_qui regedit /S "Z:$T/senza-scheda.reg"; }
installa_vero() { # x: il file che si apre con l'app
  local s="$HOME/Downloads/Office" x=setup-office.exe min t uscito='' i=0 p l
  sessione "installazione"
  mv "$OFFICE_SORGENTE" "$s"; cp "$N/office/lancia.exe" "$s/$x"; printf 'setup.exe /configure prova.xml' > "$s/lancia.txt"
  l="Z:$(echo "$s" | tr / '\\')"; sed '/<!--/,/-->/d' "$OFFICE_XML" > "$T/prova.xml"
  if [ "$PARTE" = rete ]; then sed 's/ SourcePath="@QUI@"//' "$T/prova.xml"; else sed "s|@QUI@|${l//\\/\\\\}|" "$T/prova.xml"; fi > "$s/prova.xml"; grep '<Add' "$s/prova.xml"
  echo "file già sul disco: $(du -sm "$s" | cut -f1) MB; liberi: $(liberi) MB"; prova "nessun ambiente prima" test ! -e "$B/Programmi"
  : > "$D"; app; risp "ambiente=Programmi" "liberi=7000000000" "spazio=Annulla"; segna; open "$s/setup.exe"
  prova "il setup.exe di Microsoft è riconosciuto: con poco spazio lo dice" aspetta 60 dopo 'risposta spazio: Annulla'; sleep 3
  dopo "risposta spazio: Annulla" || return     # il setup sarebbe partito da solo: inutile andare avanti
  risp "ambiente=Programmi"; liberi > "$T/liberi.txt"; ( while sleep 2; do liberi >> "$T/liberi.txt"; done ) & min=$!
  segna; t=$(date +%s); open "$s/$x"
  while ! dopo "finito $x" && [ $i -lt "$([ "${PROVA_GENERALE:-}" = si ] && echo 400 || echo 4200)" ]; do
    sleep 5; i=$(($(date +%s) - t)); p=$(pgrep -f 'setup-office.exe' | head -1)
    if [ -n "$p" ]; then uscito=; elif [ -z "$uscito" ] && [ $i -gt 90 ]; then uscito=$i; echo "  $i s: l'installatore è uscito"; fi
    [ $((i % 120)) -ge 5 ] || echo "  $i s: Office $(du -sm "$F/Program Files/Microsoft Office" 2>/dev/null | cut -f1) MB, liberi $(liberi)"
  done
  if dopo "finito $x"; then ok "Office installato, e l'app dice che ha finito" "$i s in tutto; l'installatore era uscito a ${uscito:-$i} s"; else no "installazione non finita per l'app" "$i s; l'installatore $([ -n "$uscito" ] && echo "era uscito a $uscito s" || echo "è ancora acceso")"; fi
  kill $min; tail -n +$((SEGNO + 1)) "$D" | cut -c1-200
  l=$(sort -n "$T/liberi.txt" | head -1); p=$(head -1 "$T/liberi.txt")
  nota "spazio in MB: liberi prima $p, nel momento peggiore $l (quindi $((p - l)) usati al massimo), alla fine $(liberi); Office $(du -sm "$F/Program Files/Microsoft Office" | cut -f1), tutto l'ambiente $(du -sm "$B/Programmi" | cut -f1)"
  dopo "finito $x in Programmi: codice 0" && ok "codice di uscita 0" || no "codice di uscita" "$(grep -o "finito $x.*" "$D" | tail -1)"
  [ -f "$O/WINWORD.EXE" ] || { no "Office non c'è"; for l in "$B"/Registri/*office*.log; do echo "-- $(basename "$l")"; grep -vE 'fixme:' "$l" | tail -40 | cut -c1-200; done; return 1; }
  ls "$AV"; for l in Word Excel PowerPoint; do prova "icona di $l" test -d "$AV/$l.app"; prova "icona di $l presa dal programma, non generica" grep -q "icona vera per $l\$" "$D"; done
  prova "nella finestra ci sono tutti e tre" bash -c "for a in Word Excel PowerPoint; do grep -q '\"nome\" : \"'\$a'\"' '$B/Programmi/programmi.json' || exit 1; done"
  comando "foto $T/finestra.png"; ! aspetta 10 test -s "$T/finestra.png" || { mkdir -p foto; cp "$T/finestra.png" foto/finestra-app.png; }
  local n=0 m=0; for l in "$CTR"/*; do case $(basename "$l" | tr '[:upper:]' '[:lower:]') in appv*64.dll|c2r64.dll) n=$((n + 1)); cmp -s "$l" "$O/$(basename "$l")" || m=$((m + 1)) ;; esac; done; prova "librerie di ClickToRun accanto ai programmi ($n)" test $n -gt 0 -a $m = 0
  echo "accesi dopo l'installazione:"; ps -axo pid,etime,time,args | grep -iE '\.exe' | grep -v grep | cut -c1-150
  senza_scheda
}

office-vero() {
  [ -f "${OFFICE_SORGENTE:-}/setup.exe" ] && [ -f "${OFFICE_XML:-}" ] || { no "Office vero: mancano OFFICE_SORGENTE e OFFICE_XML"; return; }
  "vero_$PARTE"; sessione "alla fine"; echo "liberi: $(liberi) MB"
}
vero_rete() { installa_vero || return; chiudi_app; apri_vero Word prima; }
vero_avvii() {
  local a
  sessione "Giochi, prima"; prova "Giochi, con un gioco" installa "Installa Prova Gioco.exe" Giochi "Prova Gioco"; chiudi_app; spegni; WINEPREFIX="$B/Giochi" "$APP/Contents/Resources/motore/bin/wineserver" -w; impronte_ambiente "$B/Giochi" > "$T/giochi-prima.txt"
  installa_vero || return; prova "Office non è andato in Giochi" test ! -e "$B/Giochi/drive_c/Program Files/Microsoft Office"; chiudi_app; spegni; WINEPREFIX="$B/Giochi" "$APP/Contents/Resources/motore/bin/wineserver" -w; impronte_ambiente "$B/Giochi" > "$T/giochi-dopo.txt"; cmp -s "$T/giochi-prima.txt" "$T/giochi-dopo.txt" && ok "Giochi è identico a prima, file per file e nel registro" || { no "Giochi è cambiato"; diff "$T/giochi-prima.txt" "$T/giochi-dopo.txt" | cut -c1-200 | head -20; }
  sessione "avvio dalle icone, ad app chiusa"; chiudi_app; prova "l'app è chiusa" test -z "$(pgrep -f 'MacOS/Programmi Windows')"
  for a in Word Excel PowerPoint; do apri_vero $a prima; pagine $a "$([ $a = Word ] && echo 100 || echo 30)" || return; chiudi_vero $a prima; done
  sessione "riapertura"; for a in Word Excel PowerPoint; do apri_vero $a seconda; pagine $a 10 || return; chiudi_vero $a seconda; done
  sessione "due insieme"; apri_vero Word insieme; apri_vero Excel insieme; prova "Word ed Excel aperti insieme" eval 'acceso Word && acceso Excel'; chiudi_office
  sessione "rimozione"      # la conferma di Microsoft, se c'è, non si preme: si guarda soltanto
  app; risp "rimuovi=Rimuovi"; segna; comando "rimuovi Word"; prova "dice che se ne vanno anche gli altri due" aspetta 30 dopo 'domanda rimuovi.*Excel.*PowerPoint'
  aspetta "$(attesa 240)" eval 'dopo "rimozione di Word:" || finestre_win | grep -vE "explorer|schermo" | grep -q .'
  if dopo 'rimozione di Word: tolto'; then ok "Office rimosso"; prova "via tutte e tre le icone" test ! -e "$AV/Word.app" -a ! -e "$AV/Excel.app" -a ! -e "$AV/PowerPoint.app"
  else sleep 20; fotografa rimozione-schermo; osascript -e 'tell application "System Events" to set visible of process "Programmi Windows" to false'; sleep 2; finestre_win | cut -c1-160; a=$(finestre_win | grep -vE 'explorer|schermo' | head -1 | rett); [ -z "$a" ] || { fotografa rimozione "$a"; g leggi "$a" | cut -d' ' -f3- | head -20; }; nota "rimozione: ferma su una finestra di Microsoft, non premo niente (vedi foto)"; fi
}
# Le finestre si aspettano con orologio.m, che non passa da Wine: contarle con un programma di Windows lo accenderebbe prima del tempo
tempo_vero() { # fase scenario programma
  local o f g t; t=$(ora_ms); o=$("$T/orologio" "$(nome_di "$3")\\.EXE" "$(attesa 300)" -- /usr/bin/open "$AV/$3.app"); f=$(awk '$1 == "finestra" {print $2 / 1000}' <<< "$o"); g=$(awk '$1 == "grande" {print $2 / 1000}' <<< "$o")
  aspetta "$(attesa 180)" disegnata "$3" || no "$1, $2, $3: non disegnata"; echo "$1|$2|$3|${f:-niente}|${g:--}|$(passati "$t")" | tee -a "$R/tempi-office.txt"; sleep 3; chiudi_vero "$3" "$1, $2" > /dev/null; }
tempi_vero() { # fase
  local giro prog; sessione "tempi: $1 (fase|scenario|programma|prima finestra|finestra grande|disegnata)"
  for giro in 1 2 3; do for prog in Word Excel; do     # «a» no: la usa spegni
    chiudi_app; spegni; sleep 5; tempo_vero "$1" spento $prog; sleep 15; tempo_vero "$1" riapertura $prog
    spegni; segna; app; aspetta "$([ "$1" = nuova ] && echo 60 || echo 15)" dopo 'preavvio Programmi'; tempo_vero "$1" app-aperta $prog
  done; done; chiudi_app; }
vero_tempi() {
  local a; clang -fobjc-arc -O2 -o "$T/orologio" "$Q/pronto/orologio.m" -framework Cocoa || return
  sessione "l'app di prima"; mv "$APP" "$T/nuova.app"; hdiutil attach -quiet -nobrowse -mountpoint "$T/dmg" "$VECCHIA" && ditto "$T/dmg/Programmi Windows.app" "$APP" && hdiutil detach -quiet "$T/dmg" || { no "app di prima"; return; }; registra; cat "$APP/Contents/Resources/motore/versione.txt"
  installa_vero || return; chiudi_app
  for a in Word Excel; do apri_vero $a prima; pagine $a "$([ $a = Word ] && echo 100 || echo 30)" || return; chiudi_vero $a prima; done     # la prima volta non si conta
  tempi_vero vecchia
  sessione "l'app nuova"; spegni; mv "$APP" "$T/vecchia.app"; ditto "$T/nuova.app" "$APP"; registra; cat "$APP/Contents/Resources/motore/versione.txt"
  for a in Word Excel; do apri_vero $a aggiornata; pagine $a 10 || return; chiudi_vero $a aggiornata; done; segna; app; aspetta 120 dopo 'preavvio Programmi'; chiudi_app
  tempi_vero nuova; sessione "mediane"
  for a in vecchia nuova; do for i in 4 5 6; do awk -F'|' -v f=$a -v i=$i '$1 == f {print $3 "|" $2 "|" $i}' "$R/tempi-office.txt" | sort -t'|' -k1,2 -k3n | awk -F'|' -v f=$a -v i=$i '{k = $1 " " $2; n[k]++; v[k, n[k]] = $3} END {for (k in n) print k ", " f ", " (i == 4 ? "prima finestra" : i == 5 ? "finestra grande" : "disegnata") ": " v[k, int((n[k] + 1) / 2)] " s"}'; done; done | sort | while read -r i; do nota "$i"; done
}
chiusura_vera() { # fase programma attesa-prima-della-X: quando sparisce la finestra e quando finisce il programma. Se la X non ha effetto: foto, finestre e una seconda X
  local t f='' u='' x; "$T/orologio" "$(nome_di "$2")\\.EXE" "$(attesa 300)" -- /usr/bin/open "$AV/$2.app" > /dev/null; aspetta "$(attesa 180)" disegnata "$2"; sleep "$3"
  x() { entro 40 wine_qui "$N/office/ufficio.exe" chiudi "$(classe_di "$1")" | tr -d '\r'; }
  t=$(ora_ms); x "$2"
  while acceso "$2" && [ "$(passati "$t" | cut -d. -f1)" -lt 150 ]; do
    [ -n "$f" ] || [ -n "$(finestra_di "$2")" ] || f=$(passati "$t")
    if [ -z "$f$u" ] && [ "$(passati "$t" | cut -d. -f1)" -ge 30 ]; then u=$(passati "$t"); echo "-- $1, $2: a $u s la finestra c'è ancora"; finestre_win | grep -v 'explorer' | cut -c1-170; fotografa "non-si-chiude-$1-$(date +%H%M%S)"; x "$2"; fi; sleep 1
  done
  echo "CHIUSURA|$1|$2|X dopo $3 s|finestra via ${f:-insieme al programma}|seconda X ${u:-no}|finito $(acceso "$2" && echo no || passati "$t")" | tee -a "$R/esiti.txt"; chiudi_office; }
cambia_app() { spegni; rm -rf "$APP"; ditto "$1" "$APP"; registra; sed 's/^/motore: /' "$APP/Contents/Resources/motore/versione.txt"; : > "$D"; risp "avviatore=Chiudi"; apri_vero Excel aggiornata; grep -o 'aggiornato Programmi.*' "$D" | tail -1; pagine Excel 10; chiudi_vero Excel aggiornata; }
vero_chiusura() {
  local giro n m; clang -fobjc-arc -O2 -o "$T/orologio" "$Q/pronto/orologio.m" -framework Cocoa || return
  ditto "$APP" "$T/nuova.app"; hdiutil attach -quiet -nobrowse -mountpoint "$T/dmg" "$VECCHIA" && ditto "$T/dmg/Programmi Windows.app" "$T/vecchia.app" && hdiutil detach -quiet "$T/dmg" || { no "app di prima"; return; }
  installa_vero || return; chiudi_app; apri_vero Word prima; pagine Word 100 || return; chiudi_vero Word prima; apri_vero Excel prima; pagine Excel 30 || return; chiudi_vero Excel prima
  for giro in nuova vecchia nuova; do sessione "$giro"; [ "$giro" = nuova ] && [ ! -d "$T/gia" ] && mkdir "$T/gia" || cambia_app "$T/$giro.app"; for n in 1 2 3 4; do for m in 3 20; do chiusura_vera $giro Excel $m; sleep 5; done; done; done
}
vero_documenti() {
  local a l d x t; installa_vero || return
  di_sistema > "$T/sistema-dopo.txt"; chiudi_app
  sessione "primo avvio"; apri_vero Word prima; pagine Word 100 || return; chiudi_office
  sessione "documenti"; mkdir -p "$HOME/Documents/Lavoro d'è prova"
  for a in Word:docx Excel:xlsx PowerPoint:pptx; do
    l=${a#*:} a=${a%:*}; d="$HOME/Documents/Lavoro d'è prova/Prova di $a.$l"; cp "$N/office/documenti/Prova di $a.$l" "$d"
    prova ".$l: «Apri con» propone $a" bash -c "'$T/guarda' apri-con $l | grep -qx '$a.app'"; x=$(g predefinita $l); nota ".$l di norma si apre con: $x"
    t=$(ora_ms); if [ $a = PowerPoint ]; then x="«Apri con»"; open -a "$AV/$a.app" "$d"
    else [ "$x" = "$a.app" ] || { g imposta $l "$AV/$a.app"; sleep 2; prova ".$l: scelto $a per tutti, come nel Finder" test "$(g predefinita $l)" = "$a.app"; }; x="doppio clic"; t=$(ora_ms); open "$d"; fi
    if aspetta "$(attesa 240)" scritto $a "Prova di $a"; then ok ".$l con $x: si apre in $a e si legge" "$(passati "$t") s"; else no ".$l con $x"; cut -d' ' -f3- "$T/letto.txt" | head -30 | tr '\n' '|'; echo; fi; finestra_di $a | cut -c1-160
    x=$(finestra_di $a | rett); fotografa "documento-$l" "$x"; pagine $a 10 || return; prova ".$l non è cambiato" cmp -s "$N/office/documenti/Prova di $a.$l" "$d"; chiudi_office
  done
  sessione "app aggiornata con Office già installato"
  prova "chiuso Word, Wine resta acceso per il servizio di Office" pgrep -qf 'ClickToRun.OfficeClickToRun.exe'; local M; ditto "$APP" "$T/nuova.app"; M="$T/nuova.app/Contents/Resources/motore"; echo "$(cat "$M/versione.txt") prova-nuova" > "$M/versione.txt"; touch "$M/share/wine/wine.inf"; codesign -s - -f "$T/nuova.app"; mv "$APP" "$T/vecchia.app"; ditto "$T/nuova.app" "$APP"
  impronte "$O" | grep -v 'avvii.txt' > "$T/office-prima.txt"
  office_uguale() { impronte "$O" | grep -v 'avvii.txt' | diff "$T/office-prima.txt" - | cut -c1-140 | head -5 | tee "$T/diverso.txt"; [ ! -s "$T/diverso.txt" ]; }
  : > "$D"; risp "avviatore=Chiudi"
  apri_vero Word aggiornata; prova "l'ambiente è stato aggiornato" grep -q 'aggiornato Programmi' "$D"
  grep -E 'spengo i servizi|aggiornato Programmi|domanda' "$D"; prova "i servizi si sono spenti da soli, senza chiedere niente" bash -c "grep -q 'spengo i servizi di Programmi: spenti' '$D' && ! grep -q 'domanda avviatore' '$D'"; prova "i file di Office sono quelli di prima" office_uguale; pagine Word 10 || return; chiudi_office
  for a in Excel PowerPoint; do apri_vero $a aggiornata; pagine $a 10 || return; chiudi_office; done
  sessione "Ripara con Office installato"
  spegni; rm -f "$F/windows/system32/user32.dll"; : > "$B/Programmi/system.reg"; app; risp "ripara=Ripara" "forza=Chiudi di forza"; segna; t=$(ora_ms); comando "ripara Programmi"; aspetta 900 dopo 'elenco Programmi|guaio Programmi'
  if dopo 'riparato Programmi'; then ok "«Ripara» riesce" "$(passati "$t") s"; else no "«Ripara»"; fi; prova "il file che mancava è tornato" test -s "$F/windows/system32/user32.dll"; prova "Office è identico, file per file" office_uguale
  prova "le tre icone ci sono ancora" test -d "$AV/Word.app" -a -d "$AV/Excel.app" -a -d "$AV/PowerPoint.app"; senza_scheda; chiudi_app
  for a in Word Excel PowerPoint; do apri_vero $a riparata; pagine $a 10 || return; chiudi_office; done
}
. "$Q/office/fermo.sh"     # PARTE=fermo
[ -z "${ALTRE_PROVE:-}" ] || . "$ALTRE_PROVE"     # il gruppo «outlook», in tools/programmi-outlook
