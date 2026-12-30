# Lo legge prova.sh dopo blocco.sh, solo nel giro finale: Word e PowerPoint con la d2d1 definitiva, e poi l'aspetto delle finestre con quella e
# con quella di prima. Dalle foto dello schermo escono solo numeri, e le foto si cancellano qui.
documenti() { # programma classe eseguibile parola: documenti, PDF, salvataggio, appunti, finestre e menu
  local prog=$1 cl=$2 t="$R/uso-$1.txt" pw i=0; echo "== uso: $prog"; rm -f "$C/appunti.txt" "$C/fine.txt"; printf 'scritto dal Mac' | pbcopy
  WINEDEBUG=err+all,fixme+all wine "$W/uso.exe" $prog > "$t" 2> "$R/uso-$prog.log" < /dev/null & pw=$!
  while ! grep -q 'APPUNTI copiato' "$t" && kill -0 $pw 2>/dev/null && [ $i -lt 600 ]; do sleep 1; i=$((i + 1)); done; : > "$C/appunti.txt"
  while ! grep -q '^PRONTO' "$t" && kill -0 $pw 2>/dev/null && [ $i -lt 700 ]; do sleep 1; i=$((i + 1)); done
  finestre > /dev/null; [ "$PROVE" = blocco-finto ] || { misura "$prog-pronto"; avanti $prog; GIRI_AVANTI=4; finestre > /dev/null; misura "$prog-dopo-avanti"; }
  usa attiva $cl; TEMPO_USO=600 usa finestra $cl; usa attiva $cl; TEMPO_USO=600 usa menutempi 900 600 $cl
  : > "$C/fine.txt"; i=0; while ! grep -q 'USO chiusura' "$t" && kill -0 $pw 2>/dev/null && [ $i -lt 200 ]; do sleep 1; i=$((i + 1)); done
  echo "-- tutto quello che ha detto"; tr -d '\r' < "$t"; echo "attese di Direct3D: $(grep -c 'wined3d_cs" wait timed out' "$R/uso-$prog.log")"; kill -9 $pw 2>/dev/null; wait $pw 2>/dev/null
  riassunto wine "$R/uso-$prog.log" 8 | grep -v wintypes; caduta "uso-$prog"; pkill -9 -f 'uso[.]exe (word|powerpoint)'; chiudi_office; }
# La stessa finestra, nello stesso punto e dopo gli stessi secondi, con due librerie. Due volte con quella di prima: dice quanto cambia da sola
F="$W/foto"; mkdir -p "$F"; AX=10 AY=40 AW=1000 AH=640
foto() { # nome della serie, libreria
  local s=$1 x k; spegni; "$W/run/bin/wineserver" -w 2>/dev/null; metti_d2d1 $2; sicurezza; [ -n "${HMLFINTO:-}" ] || entro 90 wine net start ClickToRunSvc > /dev/null 2>&1
  for x in 'WINWORD OpusApp C:\prova.rtf' 'EXCEL XLMAIN C:\prova.csv' 'POWERPNT PPTFrameClass C:\scaletta.rtf'; do set -- $x; [ -z "${HMLFINTO:-}" ] || set -- $1 $2 finestra-finta $2
    if [ -n "${HMLFINTO:-}" ]; then wine "C:\\Program Files\\Microsoft Office\\root\\Office16\\$1.EXE" "$3" "$4" > "$R/foto-$1.log" 2>&1 < /dev/null &
    else wine "C:\\Program Files\\Microsoft Office\\root\\Office16\\$1.EXE" "$3" > "$R/foto-$1.log" 2>&1 < /dev/null & fi
    for k in 1 2; do sleep ${ATTESA:-45}; usa attiva $2 > /dev/null; echo "$s $1 $k: $(usa metti $2 $AX $AY $AW $AH)"; sleep 12; finestre > /dev/null
      grep -E '\[(NUIDialog)\]' "$R/finestre.txt" | cut -c1-120; screencapture -x "$F/$s-$1-$k.png" 2>&1 | head -2
      [ -n "${HMLFINTO:-}" ] || CLASSI=$2 misura "$s-$1-$k" | grep -v '^  \[' ; done
    chiudi_office; done; }
confronta() { # serie serie
  local e k l; l=$(sed -nE 's/^finestre di Windows: .*schermo ([0-9]+)$/\1/p' "$R/finestre.txt"); for e in WINWORD EXCEL POWERPNT; do for k in 1 2; do [ -s "$F/$1-$e-$k.png" ] && [ -s "$F/$2-$e-$k.png" ] || { echo "$1 e $2, $e $k: manca una foto"; continue; }
    echo "$1 e $2, $e, foto $k"; entro 60 "$W/misura" "$F/$1-$e-$k.png" "$l" "confronta:$F/$2-$e-$k.png" $AX $AY $AW $AH; done; done; }
documenti word OpusApp; documenti powerpoint PPTFrameClass
echo "== aspetto delle finestre"; [ -z "${HMLFINTO:-}" ] || ATTESA=6
foto nuova d2d1; foto prima d2d1-prima; foto ancora d2d1-prima
echo "== quanto cambia da sola, con la stessa libreria di prima"; confronta prima ancora
echo "== libreria di prima e libreria nuova"; confronta prima nuova
rm -rf "$F"; echo "foto rimaste: $(ls "$F" 2>/dev/null | wc -l | tr -d ' ')"
