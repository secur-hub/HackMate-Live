#!/bin/bash
# Office dentro l'app: lo carica prove/prova.sh, da cui vengono le funzioni comuni. Due gruppi con le stesse prove:
#   office        con un finto Office, fatto di programmi nostri
#   office-vero   con quello di Microsoft. Non parte da solo: servono OFFICE_SORGENTE (la cartella con setup.exe e i suoi file) e OFFICE_XML
#                 (la configurazione, che contiene il sì del proprietario alla licenza d'uso e per questo non sta nel repository).
# Licenza, privacy e accesso non si preimpostano mai. Nelle finestre di Office si premono solo i pulsanti di «avanti», qui sotto, e solo in queste prove.
F="$B/Programmi/drive_c"; O="$F/Program Files/Microsoft Office/root/Office16"; CTR="$F/Program Files/Common Files/microsoft shared/ClickToRun"
wine_qui() { WINEPREFIX="$B/Programmi" WINEMSYNC=1 WINEDEBUG=-all WINEDLLOVERRIDES='winemenubuilder.exe=d' WINEDLLPATH_FIRST="$APP/Contents/Resources/motore/lib/wine-wined3d" "$APP/Contents/Resources/motore/bin/wine" "$@" 2> /dev/null < /dev/null; }
entro() { local t=$1 p j=0; shift; "$@" & p=$!; while kill -0 $p 2>/dev/null && [ $j -lt "$t" ]; do sleep 1; j=$((j + 1)); done; kill -9 $p 2>/dev/null; wait $p 2>/dev/null; }
finestre_win() { entro 40 wine_qui "$N/office/ufficio.exe" finestre | tr -d '\r' > "$T/finestre.txt"; cat "$T/finestre.txt"; }
impronte() { (cd "$1" && find . -type f -exec shasum {} + 2>/dev/null | LC_ALL=C sort -k2); }
di_sistema() { impronte "$F/windows" | grep -E '/(system32|syswow64)/[^/]*$'; }
liberi() { df -k "$HOME" | awk 'END{print int($4 / 1024)}'; }
nome_di() { case $1 in Word) echo WINWORD ;; Excel) echo EXCEL ;; *) echo POWERPNT ;; esac; }
classe_di() { case $1 in Word) echo OpusApp ;; Excel) echo XLMAIN ;; *) echo PPTFrameClass ;; esac; }
colore_di() { case $1 in Word) echo 0000ff ;; Excel) echo 00ff00 ;; *) echo ff0000 ;; esac; }

# Le tre pagine del primo avvio, riconosciute dal titolo, e per ognuna il solo pulsante autorizzato. Davanti a qualunque altra finestra
# di dialogo non si preme niente e la prova si ferma. Copiato da tools/office-installa, ramo prova/office-installa.
avanti() { # programma
  local i k q v x punto
  for i in 1 2 3 4; do
    finestre_win > /dev/null; q=$(grep -m1 '\[NUIDialog\]' "$T/finestre.txt" | cut -c1-150); [ -n "$q" ] || { echo "-- $1: nessuna finestra di dialogo"; return 0; }
    case "$q" in *"'Microsoft rispetta la tua privacy"*) v='avanti' ;; *"'Come migliorare assieme'"*) v='non inviare dati facoltativi' ;; *"'Ottimizzazione delle esperienze'"*) v='fatto' ;;
      *) echo "FERMO $1: finestra che non conosco, non premo niente: $q"; return 1 ;; esac
    x=$(echo "$q" | sed -nE 's/.* ([0-9]+)x([0-9]+) @(-?[0-9]+),(-?[0-9]+)$/\3,\4,\1,\2/p'); punto=
    for k in 1 2 3 4 5 6 7 8 9 10; do   # la pagina può non essere ancora disegnata
      entro 30 wine_qui "$N/office/ufficio.exe" attiva NUIDialog > /dev/null; g leggi "$x" > "$T/pagina.txt"
      punto=$(tr '[:upper:]' '[:lower:]' < "$T/pagina.txt" | sed -nE "s/^(-?[0-9]+ -?[0-9]+) $v\$/\\1/p" | tail -1); [ -z "$punto" ] || break; sleep 6
    done
    echo "-- $1, letta $k volte: $q"; [ -n "$punto" ] || { cut -d' ' -f3- "$T/pagina.txt" | cut -c1-90; echo "FERMO $1: «${v}» non si trova, non premo niente"; return 1; }
    # shellcheck disable=SC2086
    entro 30 wine_qui "$N/office/ufficio.exe" clicca $punto; echo "PREMUTO «${v}»"; sleep 8
  done
  echo "FERMO $1: la finestra di dialogo c'è ancora"; return 1
}
aperto() { # programma: la sua finestra c'è ed è disegnata. Nella foto entra anche la pagina che le sta sopra
  if [ "$MODO" = finto ]; then vede "$(colore_di "$1")" 25; else finestre_win | grep -q "\[$(classe_di "$1")\]"; fi; }
apri_office() { segna; open "$AV/$1.app"; aspetta "${2:-300}" aperto "$1"; }
scritto() { # programma documento: il nome del file nel titolo e la nostra frase sullo schermo
  finestre_win > /dev/null; local q x; q=$(grep "\[$(classe_di "$1")\]" "$T/finestre.txt" | grep -m1 "$2"); [ -n "$q" ] || return 1
  x=$(echo "$q" | sed -nE 's/.* ([0-9]+)x([0-9]+) @(-?[0-9]+),(-?[0-9]+)$/\3,\4,\1,\2/p'); g leggi "$x" | grep -qi 'HackMate documento nostro'; }
chiudi_office() { local e; for e in WINWORD EXCEL POWERPNT; do pkill -9 -f "Office16.$e.EXE"; done; sleep 4; [ "$MODO" = finto ] || find "$F/users" -name '~$*.dotm' -type f -delete 2>/dev/null; }

office() { MODO=finto; prova_office; }
office-vero() {
  MODO=vero; [ -f "${OFFICE_SORGENTE:-}/setup.exe" ] && [ -f "${OFFICE_XML:-}" ] || { no "Office vero: manca il via (OFFICE_SORGENTE e OFFICE_XML)"; return; }
  [ -z "${LIBRERIA:-}" ] || SEMPRE=("libreria=$LIBRERIA"); prova_office; }
SEMPRE=(); risp() { rispondi "${SEMPRE[@]+"${SEMPRE[@]}"}" "$@"; }

prova_office() {
  local a s x t0 min l d
  sessione "prima di Office"
  prova "Giochi, con un gioco" installa "Installa Prova Gioco.exe" Giochi "Prova Gioco"; prova "Programmi, con un programma" installa "Installa Prova Programma.exe" Programmi "Prova Programma"
  chiudi_app; spegni; WINEPREFIX="$B/Giochi" "$APP/Contents/Resources/motore/bin/wineserver" -w; impronte "$B/Giochi" > "$T/giochi-prima.txt"; di_sistema > "$T/sistema-prima.txt"; echo "Giochi: $(wc -l < "$T/giochi-prima.txt" | tr -d ' ') file"
  if [ "$MODO" = vero ]; then   # solo per la prova: senza scheda grafica disegna il processore
    printf 'REGEDIT4\n\n[HKEY_CURRENT_USER\\Software\\Wine\\Mac Driver]\n"AllowSoftwareRendering"="y"\n' > "$T/senza-scheda.reg"; wine_qui regedit /S "Z:$T/senza-scheda.reg"
    s="$HOME/Downloads/Office"; mv "$OFFICE_SORGENTE" "$s"; cp "$OFFICE_XML" "$s/prova.xml"; cp "$N/office/lancia.exe" "$s/Installa Office.exe"; printf 'setup.exe /configure prova.xml' > "$s/lancia.txt"; x="Installa Office.exe"
  else s="$HOME/Downloads/Office"; cp -R "$N/office" "$s"; x="setup.exe"; fi
  : > "$D"; app; risp "ambiente=Programmi" "liberi=9000000000" "spazio=Annulla"; segna; open "$s/setup.exe"
  prova "con poco spazio lo dice prima di cominciare" aspetta 60 dopo 'risposta spazio: Annulla'; sleep 3; prova "e se si annulla non parte niente" bash -c "! tail -n +$((SEGNO + 1)) '$D' | grep -q '^[0-9]* wine '"
  risp "ambiente=Programmi" "spazio=Continua"; prova "un altro programma è aperto durante l'installazione" apri "Prova Programma" ff00ff

  sessione "installazione"
  liberi > "$T/liberi.txt"; ( while sleep 2; do liberi >> "$T/liberi.txt"; done ) & min=$!
  segna; t0=$(date +%s); open "$s/$x"; prova "Office si installa con le funzioni dell'app" aspetta "$([ "$MODO" = finto ] && echo 240 || echo 3600)" dopo "finito $x"; kill $min; echo "  installazione: $(($(date +%s) - t0)) s"
  l=$(sort -n "$T/liberi.txt" | head -1); echo "  spazio in MB: prima $(head -1 "$T/liberi.txt"), nel momento peggiore $l (quindi $(($(head -1 "$T/liberi.txt") - l)) in più), alla fine $(liberi); Office $(du -sm "$F/Program Files/Microsoft Office" | cut -f1)"
  dopo "finito $x in Programmi: codice 0" && ok "codice di uscita 0" || no "codice di uscita"; vede ff00ff 40 && ok "il programma aperto prima c'è ancora"
  ls "$AV"; for a in Word Excel PowerPoint; do
    prova "icona di $a" test -d "$AV/$a.app"; prova "presa dal programma, non generica" grep -q "icona vera per $a\$" "$D"; echo "  $a: $(g icona "$AV/$a.app/Contents/Resources/icona.icns")"; done
  prova "tre icone diverse fra loro" test "$(shasum "$AV/Word.app/Contents/Resources/icona.icns" "$AV/Excel.app/Contents/Resources/icona.icns" "$AV/PowerPoint.app/Contents/Resources/icona.icns" | cut -d' ' -f1 | sort -u | wc -l | tr -d ' ')" = 3
  prova "nella finestra ci sono tutti e tre" bash -c "for a in Word Excel PowerPoint; do grep -q '\"nome\" : \"'\$a'\"' '$B/Programmi/programmi.json' || exit 1; done"
  [ "$MODO" = vero ] || { comando "foto $T/finestra.png"; aspetta 10 test -s "$T/finestra.png"; mkdir -p foto; cp "$T/finestra.png" foto/con-office-finto.png; }   # con quello vero niente foto: ci sono le sue icone
  prova "ci sono le librerie di ClickToRun da copiare" bash -c "ls '$CTR' | grep -qiE '^(appv.*64|c2r64)\.dll$'"
  librerie() { local f n=0; for f in "$CTR"/*; do case $(basename "$f" | tr '[:upper:]' '[:lower:]') in appv*64.dll|c2r64.dll) n=$((n + 1)); cmp -s "$f" "$O/$(basename "$f")" || return 1 ;; esac; done; [ $n -gt 0 ]; }
  prova "e sono accanto ai programmi" librerie; [ "$MODO" = vero ] || prova "e solo quelle" test ! -e "$O/C2RUI.it-it.dll"
  di_sistema > "$T/sistema-dopo.txt"; diff "$T/sistema-prima.txt" "$T/sistema-dopo.txt" | sed -nE 's/^> [0-9a-f]+ +//p' > "$T/di-office.txt"; echo "  file di Windows messi o cambiati dall'installazione: $(wc -l < "$T/di-office.txt" | tr -d ' ')"; head -40 "$T/di-office.txt" | sed 's/^/    /'
  prova "Office non è andato in Giochi" test ! -e "$B/Giochi/drive_c/Program Files/Microsoft Office"

  sessione "avvio dalle icone, ad app chiusa"
  chiudi_app; pkill -f 'Prova Programma.programma.exe'; sleep 6; prova "l'app è chiusa" test -z "$(pgrep -f 'MacOS/Programmi Windows')"
  for a in Word Excel PowerPoint; do
    prova "$a si apre" apri_office "$a"; [ "$MODO" = finto ] || sleep 45
    avanti "$a" > "$T/avanti.txt"; d=$?; cat "$T/avanti.txt"
    if [ "$MODO" = finto ] && [ "$a" = Excel ]; then prova "davanti a una pagina sconosciuta la prova si ferma" test $d = 1; prova "e non ha premuto niente" test "$(cat "$O/pagine-altre.txt")" = mostrata
    elif [ $d != 0 ]; then no "pagine di $a"; return; fi
    chiudi_office
  done
  [ "$MODO" = vero ] || prova "nelle pagine conosciute ha premuto solo quello che poteva" test "$(tr '\n' '|' < "$O/pagine-privacy.txt")" = "mostrata|Avanti|Non inviare dati facoltativi|Fatto|"

  sessione "documenti con Apri con"
  mkdir -p "$HOME/Documents/Lavoro d'è prova"; for a in Word:docx Excel:xlsx PowerPoint:pptx; do
    l=${a#*:} a=${a%:*}; d="$HOME/Documents/Lavoro d'è prova/Prova di $a.$l"; cp "$N/office/documenti/Prova di $a.$l" "$d"
    prova ".$l: «Apri con» propone $a" bash -c "'$T/guarda' apri-con $l | grep -qx '$a.app'"; open -a "$AV/$a.app" "$d"
    if [ "$MODO" = finto ]; then prova ".$l arriva a $a" aspetta 60 grep -q "$(nome_di "$a").EXE.*Prova di $a.$l.*ultimo argomento trovato" "$O/avvii.txt"
    else prova ".$l si apre in $a e si legge" aspetta 300 scritto "$a" "Prova di $a"; fi; prova ".$l non è cambiato" cmp -s "$N/office/documenti/Prova di $a.$l" "$d"; chiudi_office; done

  sessione "app aggiornata con Office già installato"
  spegni; local M; ditto "$APP" "$T/nuova.app"; M="$T/nuova.app/Contents/Resources/motore"; echo "$(cat "$M/versione.txt") prova-nuova" > "$M/versione.txt"; touch "$M/share/wine/wine.inf"; codesign -s - -f "$T/nuova.app"; mv "$APP" "$T/vecchia.app"; ditto "$T/nuova.app" "$APP"
  impronte "$F/Program Files/Microsoft Office/root/Office16" | grep -v 'avvii.txt' > "$T/office-prima.txt"
  intatto() { local f n=0; impronte "$F/Program Files/Microsoft Office/root/Office16" | grep -v 'avvii.txt' | cmp -s - "$T/office-prima.txt" || { echo "  cambiato qualcosa in Office16"; return 1; }
    di_sistema > "$T/sistema-ora.txt"; while read -r f; do [ "$(grep -F " $f" "$T/sistema-dopo.txt" | head -1)" = "$(grep -F " $f" "$T/sistema-ora.txt" | head -1)" ] || { echo "  tornato indietro o cambiato: $f"; n=1; }; done < "$T/di-office.txt"; return $n; }
  : > "$D"; risp "avviatore=Chiudi"; prova "Word si apre con l'app nuova" apri_office Word 420; prova "l'ambiente è stato aggiornato" grep -q 'aggiornato Programmi' "$D"; prova "i file di Office sono quelli di prima" intatto; chiudi_office
  if [ "$MODO" = finto ]; then   # Office si aggiorna da solo: le sue librerie nuove devono arrivare accanto ai programmi
    sleep 1; printf 'MZ c2r due, nuova' > "$CTR/C2R64.dll"; prova "Office si apre dopo un suo aggiornamento" apri_office PowerPoint; prova "con le librerie nuove" librerie; chiudi_office; impronte "$F/Program Files/Microsoft Office/root/Office16" | grep -v 'avvii.txt' > "$T/office-prima.txt"; fi

  sessione "Ripara con Office installato"
  spegni; rm -f "$F/windows/system32/user32.dll"; : > "$B/Programmi/system.reg"; app; risp "ripara=Ripara" "forza=Chiudi di forza"; segna; comando "ripara Programmi"; aspetta 900 dopo 'elenco Programmi|guaio Programmi'
  prova "«Ripara» riesce" dopo 'riparato Programmi'; prova "il file che mancava è tornato" test -s "$F/windows/system32/user32.dll"; prova "e non ha rimesso vecchi file sopra quelli di Office" intatto
  prova "le tre icone ci sono ancora" test -d "$AV/Word.app" -a -d "$AV/Excel.app" -a -d "$AV/PowerPoint.app"; chiudi_app
  for a in Word Excel PowerPoint; do prova "$a si apre dopo «Ripara»" apri_office "$a"; chiudi_office; done

  sessione "Giochi"
  spegni; impronte "$B/Giochi" > "$T/giochi-dopo.txt"; prova "Giochi è identico a prima, file per file" cmp "$T/giochi-prima.txt" "$T/giochi-dopo.txt"; diff "$T/giochi-prima.txt" "$T/giochi-dopo.txt" | cut -c1-160 | head -10

  [ "$MODO" = vero ] || { sessione "rimozione"; : > "$D"; app; risp "rimuovi=Rimuovi"; segna; comando "rimuovi Word"; prova "dice che se ne vanno anche gli altri due" aspetta 30 dopo 'domanda rimuovi.*Excel, PowerPoint'
    prova "Office rimosso" aspetta 120 dopo 'rimozione di Word: tolto'; prova "via tutte e tre le icone" test ! -e "$AV/Word.app" -a ! -e "$AV/Excel.app" -a ! -e "$AV/PowerPoint.app"; prova "il programma di prima resta" apri "Prova Programma" ff00ff; }
}
