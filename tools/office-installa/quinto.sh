# Lo legge prova.sh (prove «quinto» e «quinto-finto»): l'ultimo giro con Office, un Mac per domanda. PARTE = licenza | aspetto | menu
# Provato prima con i programmi finti: 52686433825 e 52691146573.
#   licenza: PowerPoint non salva per la licenza o per la nostra d2d1? Quattro partenze: nuova, vecchia, vecchia, nuova
#   aspetto: la finestra di Excel è disegnata uguale con le due librerie? Si confrontano solo foto con la stessa misura e gli stessi avvisi
#   menu:    il menu del tasto destro di Excel, partenza dopo partenza, sempre con chiusure pulite e senza automazione
# I programmi si chiudono come con la X e si aspetta che escano da soli: di forza solo dopo 120 s, e allora la partenza dopo lo dice.
marca= fermo= visti=' '; finto() { [ -n "${HMLFINTO:-}" ]; }
accesi() { pgrep -f "Office16.$1[.]EXE" > /dev/null; }
metti_d2d1() { local a; for a in x86_64 i386; do cp "$W/pezzi/$1/$a-windows/d2d1.dll" "$W/run/lib/wine/$a-windows/d2d1.dll.n" && mv -f "$W/run/lib/wine/$a-windows/d2d1.dll.n" "$W/run/lib/wine/$a-windows/d2d1.dll"; done; echo "montata $1: $(shasum -a 256 "$W/run/lib/wine/x86_64-windows/d2d1.dll" | cut -c1-16)"; }
# Quale d2d1 ha aperto davvero il programma? Il numero del file aperto deve essere quello del file montato
caricata() { local p=$(pgrep -f "Office16.$1[.]EXE" | tail -1) a b; a=$(ls -i "$W/run/lib/wine/x86_64-windows/d2d1.dll" | awk '{print $1}'); b=$(entro 30 lsof -p "${p:-0}" 2>/dev/null | grep -i 'd2d1[.]dll' | awk '{print $8}' | sort -u | tr '\n' ' '); echo "d2d1 montata: file $a; aperta da $1: ${b:-non si vede}"; }
fermati() { fermo=si; : > "$C/ferma.txt"; echo "FERMO TUTTO in $1: c'è una pagina che non conosco, da qui non si preme più niente"; }
# La finestra è libera? Se è comparsa una pagina della privacy si risponde come sempre; davanti a un'altra ci si ferma
libera() { # programma nome
  [ -z "$fermo" ] || return 1; finestre > /dev/null; grep -q '\[NUIDialog\]' "$R/finestre.txt" || return 0
  GIRI_AVANTI=1 avanti "$1" || { fermati "$2"; return 1; }; }
parti() { # eseguibile classe documento nome
  local e=$1 cl=$2 d=$3 n=$4 i=0 da; [ -z "$fermo" ] || return 1; echo "== PARTENZA $n${marca:+, $marca}"; marca=
  accesi $e && { echo "$n: $e era già acceso, non parto"; return 1; }
  sicurezza; finto || entro 90 wine net start ClickToRunSvc > /dev/null 2>&1; da=$(date +%s)
  if finto; then wine "C:\\Program Files\\Microsoft Office\\root\\Office16\\$e.EXE" finestra-finta $cl > "$R/quinto-$n.log" 2>&1 < /dev/null &
  else wine "C:\\Program Files\\Microsoft Office\\root\\Office16\\$e.EXE" "$d" > "$R/quinto-$n.log" 2>&1 < /dev/null & fi
  while ! usa viva $cl | grep -q presente && [ $i -lt 90 ]; do sleep 2; i=$((i + 1)); done; echo "$n: finestra comparsa dopo $(( $(date +%s) - da )) s"; accesi $e || { echo "$n: $e non è acceso"; return 1; }
  # la prima volta le pagine della privacy arrivano anche dopo un minuto; poi basta un'occhiata
  case $visti in *" $e "*) i=4 ;; *) i=24 ;; esac; ! finto || i=1; visti="$visti$e "; GIRI_AVANTI=$i avanti $e || { fermati "$n"; return 1; }
  sleep ${CALMA:-40}; libera $e "$n" || return 1; echo "$n: $(usa titolo $cl)"; caricata $e; }
esce() { # eseguibile classe nome: chiude con la X (classe «-»: l'ha già chiesto l'automazione) e aspetta che il programma esca da solo
  local e=$1 cl=$2 n=$3 da=$(date +%s) i=0; accesi $e || { echo "USCITA $n: $e era già uscito"; return 0; }
  [ "$cl" = - ] || TEMPO_USO=90 usa chiudi $cl | sed "s/^/$n: /"
  while accesi $e && [ $i -lt 120 ]; do sleep 1; i=$((i + 1)); done
  if accesi $e; then echo "USCITA $n: $e ancora acceso dopo $i s, chiuso di FORZA alle $(date +%s)"; finestre | grep -iE "$e|NUIDialog" | cut -c1-150; chiudi_office; marca='dopo chiusura forzata'
  else echo "USCITA $n: $e uscito da solo $(( $(date +%s) - da )) s dopo la richiesta, alle $(date +%s)"; fi
  processi | grep -iE 'office16' | cut -c1-120; caduta "quinto-$n"; }
# Che cosa c'è attorno al documento: finestre, fascia di avviso con le sue parole (sono dell'avviso, non del documento)
FIRMA=; avvisi() { # nome classe
  local s q; finestre > /dev/null; usa firma $2 > "$R/firma.txt"; FIRMA=$(grep '^FIRMA' "$R/firma.txt" | tail -1); echo "$1: ${FIRMA:-FIRMA non letta}"; grep -E '^  [^ ]' "$R/finestre.txt" | grep -viE 'uso[.]exe|finestre[.]exe' | cut -c1-150
  q=$(sed -n 's/^FASCIA //p' "$R/firma.txt" | tail -1); [ -n "$q" ] || return 0
  s=$(sed -nE 's/^finestre di Windows: .*schermo ([0-9]+)$/\1/p' "$R/finestre.txt"); screencapture -x "$R/fascia.png" 2>&1 | head -2; [ ! -s "$R/fascia.png" ] || entro 60 "$W/misura" "$R/fascia.png" "$s" NUIDialog-fascia $q | grep '^  \[' | sed "s/^/$1, nella fascia:/"; rm -f "$R/fascia.png"; }

# --- A. PowerPoint
licenza() { # numero libreria
  local k=$1 t="$R/licenza-$1.txt" pw i=0; [ -z "$fermo" ] || return 0; echo "== PARTENZA $k di PowerPoint con $2${marca:+, $marca}"; marca=; metti_d2d1 $2; sicurezza; finto || entro 90 wine net start ClickToRunSvc > /dev/null 2>&1; rm -f "$C/ferma.txt"
  WINEDEBUG=err+all,fixme+all wine "$W/uso.exe" powerpoint-licenza ${DURATA:-180} $k > "$t" 2> "$R/quinto-licenza-$k.log" < /dev/null & pw=$!
  while kill -0 $pw 2>/dev/null && [ $i -lt 90 ]; do sleep 6; i=$((i + 1)); libera powerpoint "partenza $k"; [ $i != 6 ] || caricata POWERPNT; [ $i != 10 ] && [ $i != 18 ] || avvisi "partenza $k" PPTFrameClass; done
  kill -0 $pw 2>/dev/null && { echo "partenza $k: la prova non è finita dopo $((i * 6)) s, la fermo"; pkill -9 -f 'uso[.]exe powerpoint-licenza'; }; wait $pw 2>/dev/null
  tr -d '\r' < "$t" | sed "s/^/$k $2: /"; esce POWERPNT - "partenza $k"; }
# Word e PowerPoint aperti e chiusi come farebbe una persona: escono da soli?
semplice() { parti $1 $2 "$3" "$4" || return 0; sleep 20; libera $1 "$4" || return 0; esce $1 $2 "$4"; }

# --- B. aspetto di Excel
F="$W/foto"; AX=10 AY=40 AW=1000 AH=640
posa() { local i r; for i in 1 2 3 4; do r=$(usa metti XLMAIN $AX $AY $AW $AH); case $r in *'a posto: si'*) return 0 ;; esac; echo "$1: ${r:-senza risposta}, riprovo"; sleep 6; done; return 1; }
serie() { # nome libreria: cinque foto; se una ha la finestra fuori posto si butta la serie e si rifà la partenza, al massimo tre volte
  local s=$1 g k buona a; for g in 1 2 3; do [ -z "$fermo" ] || return 0; buona=si; metti_d2d1 $2; parti EXCEL XLMAIN 'C:\prova.csv' "$s-volta$g" || return 0; rm -f "$F/$s"-*
    for k in 1 2 3 4 5; do sleep ${PAUSA:-20}; libera EXCEL "$s" || return 0; posa "$s foto $k" || { buona=no; break; }; sleep 8; avvisi "$s foto $k" XLMAIN; a=$FIRMA
      case $a in *" ${AW}x$AH @$AX,$AY,"*) ;; *) echo "$s foto $k: scartata prima di farla, finestra fuori posto"; buona=no; break ;; esac
      screencapture -x "$F/$s-$k.png" 2>&1 | head -2; FIRMA=$(usa firma XLMAIN | grep '^FIRMA'); [ "$a" = "$FIRMA" ] || { echo "$s foto $k: SCARTATA, durante la foto è cambiata: $FIRMA"; rm -f "$F/$s-$k.png"; case $FIRMA in *" ${AW}x$AH @$AX,$AY,"*) continue ;; *) buona=no; break ;; esac; }; echo "$a" > "$F/$s-$k.firma"; done
    esce EXCEL XLMAIN "$s-volta$g"; [ $buona = no ] || { echo "SERIE $s: buona, foto tenute $(ls "$F/$s"-*.png 2>/dev/null | wc -l | tr -d ' ')"; return 0; }; echo "SERIE $s: BUTTATA (volta $g), si rifà"; rm -f "$F/$s"-*; done; echo "SERIE $s: non riuscita in tre volte"; }
coppia() { # serie serie: per ogni stato degli avvisi che hanno in comune, le ultime due foto
  local i j l fatte=' ' h n=0; l=$(sed -nE 's/^finestre di Windows: .*schermo ([0-9]+)$/\1/p' "$R/finestre.txt"); for i in 5 4 3 2 1; do for j in 5 4 3 2 1; do [ "$1" != "$2" ] || [ $j -lt $i ] || continue; [ -s "$F/$1-$i.firma" ] && [ -s "$F/$2-$j.firma" ] && cmp -s "$F/$1-$i.firma" "$F/$2-$j.firma" || continue
    h=$(cksum < "$F/$1-$i.firma" | cut -d' ' -f1); case $fatte in *" $h "*) continue ;; esac; fatte="$fatte$h "; n=1; echo "CONFRONTO $1 foto $i e $2 foto $j, $(cat "$F/$1-$i.firma")"; entro 60 "$W/misura" "$F/$1-$i.png" "$l" "confronta:$F/$2-$j.png" $AX $AY $AW $AH; done; done; [ $n = 1 ] || echo "CONFRONTO $1 e $2: nessuna foto con gli stessi avvisi, non si confronta"; }

# --- C. menu di Excel
prova_menu() { usa menuprova 900 600 XLMAIN "$@"; }
con_finestre() { # nome come: il menu resta com'è 12 secondi e intanto si leggono le finestre di dentro
  usa menuprova 900 600 XLMAIN $2 tieni > "$R/tieni.txt" & local p=$!; sleep 5; entro 40 wine "$W/finestre.exe" tutte 2>/dev/null | tr -d '\r' > "$R/figlie-$1.txt"; wait $p 2>/dev/null; cat "$R/tieni.txt"; echo "$1: finestre lette $(grep -c '\[' "$R/figlie-$1.txt")"; }
menu() { # numero, con|senza prove della finestra
  local k=$1 n=partenza$1 t="$R/menu-$1.txt" x; parti EXCEL XLMAIN 'C:\prova.csv' $n || return 0; avvisi "$n prima" XLMAIN; : > "$C/pila.txt"
  if [ $2 = con ]; then usa attiva XLMAIN; TEMPO_USO=600 usa finestra XLMAIN piano | grep -vE '^OPERA'; libera EXCEL $n || return 0; avvisi "$n dopo le prove della finestra" XLMAIN; fi
  usa attiva XLMAIN; TEMPO_USO=400 usa menutempi 900 600 XLMAIN > "$t"; grep -v '^OPERA' "$t"; libera EXCEL $n || return 0; avvisi "$n dopo i menu" XLMAIN
  if grep -q 'USO menu aperto: si' "$t"; then echo "MENU $n: bene"; con_finestre $n nessuno; [ -s "$R/figlie-buone.txt" ] || { cp "$R/figlie-$n.txt" "$R/figlie-buone.txt"; echo "-- finestre di dentro quando il menu funziona ($n)"; cat "$R/figlie-buone.txt"; }
  else echo "MENU $n: NON si apre sempre"; con_finestre $n nessuno; echo "-- finestre di dentro quando il menu non si apre ($n)"; cat "$R/figlie-$n.txt"; [ ! -s "$R/figlie-buone.txt" ] || { echo "-- che cosa cambia rispetto a quando funziona"; diff "$R/figlie-buone.txt" "$R/figlie-$n.txt"; }
    for x in nessuno esc nessuno clic nessuno nessuno clic esc nessuno; do libera EXCEL $n || return 0; prova_menu $x; done; avvisi "$n dopo Esc e clic" XLMAIN; fi
  echo "$n: $(usa titolo XLMAIN)"; esce EXCEL XLMAIN $n; }

mkdir -p "$F"; rm -f "$C/ferma.txt" "$C/partenze.txt"; ! finto || { export HMLQUINTO=1 HMLFINTO=40; CALMA=5 PAUSA=8 DURATA=70; }
echo "d2d1 del motore: $(shasum -a 256 "$W/run/lib/wine/x86_64-windows/d2d1.dll" "$W/run/lib/wine/i386-windows/d2d1.dll" | cut -c1-64 | tr '\n' ' ')"
case ${PARTE:-} in
licenza) licenza 1 d2d1; licenza 2 d2d1-prima; licenza 3 d2d1-prima; licenza 4 d2d1
  metti_d2d1 d2d1; for k in 1 2; do semplice WINWORD OpusApp 'C:\prova.rtf' "word$k"; semplice POWERPNT PPTFrameClass 'C:\scaletta.rtf' "powerpoint$k"; done
  echo "== in breve"; for k in 1 2 3 4; do [ -s "$R/licenza-$k.txt" ] && tr -d '\r' < "$R/licenza-$k.txt" | grep '^CONTO' | sed "s/^/partenza $k: /"; done ;;
aspetto)      # una partenza prima, che non conta: porta via le pagine della privacy e le novità della prima volta
  metti_d2d1 d2d1; parti EXCEL XLMAIN 'C:\prova.csv' preparazione && { avvisi preparazione XLMAIN; esce EXCEL XLMAIN preparazione; }
  serie nuova1 d2d1; serie vecchia2 d2d1-prima; serie vecchia3 d2d1-prima; serie nuova4 d2d1
  echo "== quanto cambia da sola, dentro la stessa partenza"; for s in nuova1 vecchia2 vecchia3 nuova4; do coppia $s $s; done
  echo "== quanto cambia da sola, fra due partenze con la stessa libreria"; coppia vecchia2 vecchia3; coppia nuova1 nuova4
  echo "== libreria vecchia e libreria nuova"; coppia vecchia2 nuova1; coppia vecchia3 nuova4; coppia vecchia2 nuova4; coppia vecchia3 nuova1 ;;
menu) for k in 1 2 3 4; do menu $k con; done; for k in 5 6; do menu $k senza; done      # le ultime due senza spostare la finestra prima
  if [ -z "$fermo" ]; then echo "== PARTENZA con l'automazione che lascia tutti i riferimenti${marca:+, $marca}"; marca=; : > "$C/appunti.txt"; : > "$C/fine.txt"; printf 'scritto dal Mac' | pbcopy
    TEMPO_USO=600 usa excel; esce EXCEL - automazione; fi ;;
*) echo "PARTE sconosciuta" ;; esac
rm -f "$F"/*.png "$F"/*.firma; echo "foto rimaste: $(ls "$F" | wc -l | tr -d ' ')"
for k in "$R"/quinto-*.log; do [ -s "$k" ] && echo "-- $(basename "$k"): attese di Direct3D $(grep -c 'wined3d_cs" wait timed out' "$k"), cadute $(grep -c 'Unhandled exception' "$k")"; done
finestre > /dev/null; accesi EXCEL || accesi WINWORD || accesi POWERPNT || echo "nessun programma di Office acceso alla fine"
