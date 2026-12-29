# Lo legge prova.sh (prove «dubbi» e «dubbi-finto»): le due domande rimaste.
#  Excel: finito il lavoro del compilatore OpenGL del Mac, finestre e menu del tasto destro vanno? E al secondo avvio?
#  PowerPoint: il salvataggio riesce subito e viene rifiutato più tardi, nello stesso avvio e in uno nuovo?
# «dubbi-finto» fa lo stesso giro con programmi nostri al posto di Office, per provare questi comandi.
secondi_di() { ps -axo time=,args= | grep -E "$1" | grep -vE 'grep|uso\.exe' | awk '{n=split($1,t,":"); s=0; for(i=1;i<=n;i++) s=s*60+t[i]; k+=s} END{printf "%.2f", k+0}'; }
cvm() { secondi_di 'CVMCompiler'; }
campiona() { while :; do echo "$(date +%s) $(cvm) $(secondi_di 'Office16.EXCEL[.]EXE')"; sleep 2; done; }   # ora, compilatore, Excel
aspetta_compilatore() { # secondi al massimo: fermo vuol dire meno di 0,2 s di lavoro ogni 5 s, per 30 s di seguito
  local s0 a b q=0; s0=$(date +%s); a=$(cvm); echo "-- compilatore OpenGL: $a s di lavoro finora"
  while [ $(( $(date +%s) - s0 )) -lt "$1" ]; do sleep 5; b=$(cvm)
    if awk -v a="$a" -v b="$b" 'BEGIN{exit !(b-a<0.2)}'; then q=$((q + 5)); else q=0; fi; a=$b
    if [ $q -ge 30 ]; then echo "COMPILATORE fermo da 30 s dopo $(( $(date +%s) - s0 )) s di attesa, $a s di lavoro in tutto"; return 0; fi; done
  echo "COMPILATORE non fermo dopo $1 s, $a s di lavoro in tutto"; return 1; }
pila() { # nome: dove sono i fili di Excel, dal Mac (nomi di funzioni) e da Wine (libreria e punto)
  local p; p=$(pgrep -f 'Office16.EXCEL[.]EXE' | tail -1); [ -n "$p" ] || { echo "pila: Excel non c'è"; return; }
  entro 40 sample "$p" 3 -file "$R/$1-campione.log" > /dev/null 2>&1; echo "-- pila $1, dal Mac"; riassunto campione "$R/$1-campione.log"
  [ "${2:-}" = corta ] && return; WINEDEBUG=-all entro 150 wine winedbg --command 'bt all' > "$R/$1-fili.log" 2>/dev/null; echo "-- pila $1, da Wine"; riassunto fili "$R/$1-fili.log"; }
prova_giri() { # nome comando...: dieci giri cronometrati. Se un'operazione dura più di 4 s, o un menu resta aperto, si guarda dove si trova Excel
  local n=$1 t="$R/giri-$1.txt" p u='' v q=0 lente=0 aperto=; shift; echo "== $n"; rm -f "$C/pila.txt"; : > "$t"
  wine "$W/uso.exe" "$@" > "$t" 2>/dev/null < /dev/null & p=$!
  while kill -0 $p 2>/dev/null; do sleep 1; v=$(tail -1 "$t")
    if [ "$v" = "$u" ]; then q=$((q + 1)); else q=0; u=$v; fi
    if [ -z "$aperto" ] && grep -q '^RESTA APERTO' "$t"; then aperto=si; finestre | grep -E '^  [A-Z]' | cut -c1-150; pila "$n-aperto"; : > "$C/pila.txt"; q=0
    elif [ $q -ge 4 ] && [ $lente -lt 2 ] && [ -z "$aperto" ]; then lente=$((lente + 1)); echo "-- lento: $(tr -d '\r' <<< "$v")"; pila "$n-lento$lente" corta; q=0; fi
    [ $q -lt 400 ] || { echo "$n: fermato, nessuna notizia da 400 s"; kill -9 $p; }; done; wait $p 2>/dev/null
  tr -d '\r' < "$t" | grep -v '^OPERA' ; echo "-- lavoro dei programmi in ogni giro"; riassunto giri "$t" "$R/tempi.txt"; }
prova_excel() { # nome attesa: si, si aspetta il compilatore; no, si comincia subito
  local n=$1 t="$R/$1.txt" pw pc i=0 s0; echo "== $n"; rm -f "$C/fine.txt" "$C/pila.txt"; : > "$C/appunti.txt"; printf 'scritto dal Mac' | pbcopy; : > "$R/tempi.txt"
  campiona >> "$R/tempi.txt" & pc=$!; s0=$(date +%s); echo "compilatore prima dell'avvio: $(cvm) s"
  WINEDEBUG=err+all,fixme+all wine "$W/uso.exe" excel > "$t" 2> "$R/$n.log" < /dev/null & pw=$!
  while ! grep -q '^PRONTO' "$t" && kill -0 $pw 2>/dev/null && [ $i -lt 900 ]; do sleep 1; i=$((i + 1)); done
  tr -d '\r' < "$t"; echo "$n: pronto dopo $(( $(date +%s) - s0 )) s, compilatore $(cvm) s"
  if grep -q '^PRONTO' "$t"; then
    if [ "$2" = si ]; then avanti excel; aspetta_compilatore "${MASSIMO:-1500}"; else GIRI_AVANTI=1 avanti excel; fi
    if usa attiva XLMAIN | tee "$R/libera.txt"; grep -q libera "$R/libera.txt"; then
      for i in 1 2; do prova_giri "$n-finestre-$i" finestra XLMAIN; usa attiva XLMAIN; prova_giri "$n-menu-$i" menutempi 900 600 XLMAIN; done
      echo "compilatore alla fine: $(cvm) s; attese di Direct3D: $(grep -c 'wined3d_cs" wait timed out' "$R/$n.log")"
    else echo "FERMO $n: la finestra principale è bloccata"; finestre | grep -E '^  [A-Z]'; fi
  fi
  kill $pc 2>/dev/null; kill -9 $pw 2>/dev/null; wait $pw $pc 2>/dev/null; pkill -9 -f 'uso[.]exe (excel|powerpoint)'; chiudi_office; }   # anche il nostro programma, che aspetterebbe ancora
prova_powerpoint() { # nome presto|tardi [canali]
  local n=$1 t="$R/$1.txt" pw i=0 visto=; echo "== $n"; WINEDEBUG=${3:-err+all,fixme+all} wine "$W/uso.exe" powerpoint-$2 > "$t" 2> "$R/$n.log" < /dev/null & pw=$!
  while ! grep -q '^FINITO' "$t" && kill -0 $pw 2>/dev/null && [ $i -lt 420 ]; do sleep 1; i=$((i + 1))
    if [ -z "$visto" ] && grep -q '^DIALOGO' "$t"; then visto=si; finestre | grep -E '^  [A-Z]' | cut -c1-150; echo "-- finestra di dialogo, solo letta:"; CLASSI=NUIDialog misura "$n-dialogo"; fi; done
  tr -d '\r' < "$t"; grep -q '^FINITO' "$t" || echo "$n: non finito"; kill -9 $pw 2>/dev/null; wait $pw 2>/dev/null
  if [ -n "${3:-}" ]; then ls -l "$R/$n.log" | awk '{print "tracce: " $5 " byte"}'; for i in "nuova presto: salva con nome" "nuova presto: PDF" "nuova tardi: salva con nome" "nuova tardi: PDF" "documento tardi: salva con nome"; do riassunto tratto "$R/$n.log" "$i"; done; fi
  pkill -9 -f 'uso[.]exe (excel|powerpoint)'; chiudi_office; }   # anche il nostro programma, che aspetterebbe ancora
[ "$PROVE" != dubbi-finto ] || export MASSIMO=90 GIRI_AVANTI=1
prova_excel excel-primo si; prova_excel excel-secondo no
TR=err+all,fixme+all,warn+all,+seh,+file,+ole
prova_powerpoint ppt-presto presto; prova_powerpoint ppt-tardi tardi; prova_powerpoint ppt-presto-tracce presto $TR; prova_powerpoint ppt-tardi-tracce tardi $TR
