# Lo legge prova.sh (prove «blocco» e «blocco-finto»): che cosa fa Excel mentre non risponde? Quattro avvii: usato a mano, con la nostra
# automazione come nel giro 52568503543, di nuovo contando le chiamate a Wine, e a mano senza Direct3D (solo per misura).
secondi_di() { ps -axo time=,args= | grep -E "$1" | grep -vE 'grep|uso\.exe|pile\.exe' | awk '{n=split($1,t,":"); s=0; for(i=1;i<=n;i++) s=s*60+t[i]; k+=s} END{printf "%.2f", k+0}'; }
campiona() { while :; do echo "$(date +%s) $(secondi_di CVMCompiler) $(secondi_di 'Office16.EXCEL[.]EXE') $(secondi_di 'bin/wineserver')"; sleep 2; done; }
guarda_blocchi() { # nome: al massimo 4 campioni del Mac, mentre il blocco dura; gli indirizzi si traducono con le basi trovate da pile.exe
  local n=$1 k=0 p; while [ $k -lt 4 ]; do sleep 2; tail -1 "$R/$n-pile.txt" 2>/dev/null | grep -qE '^(BLOCCO|PILA blocco|PUNTI blocco)' || continue
    p=$(pgrep -f 'Office16.EXCEL[.]EXE' | tail -1); [ -n "$p" ] || continue; k=$((k + 1)); entro 40 sample "$p" 2 -file "$R/$n-c$k.log" > /dev/null 2>&1; sleep 20; done; }
comando() { # nome comando...: un comando di uso.exe, al massimo 20 minuti
  [ -z "${scarta:-}" ] || return 0
  local n=$1; shift; echo "== $n"; TEMPO_USO=1200 usa "$@" > "$R/giri-$n.txt"; grep -v '^OPERA' "$R/giri-$n.txt"; echo "-- lavoro dei programmi in ogni giro"; riassunto giri "$R/giri-$n.txt" "$R/tempi.txt"; }
sessione() { # nome mano|automazione piano|fitto [conta]; con MINUTI le prove si ripetono finché sono passati
  local s0=$(date +%s) giro=2 n=$1 modo=$2 come=$3 conta=${4:-} pw pc pp pg ps= i=0 t="$R/$1.txt"; echo "== sessione $n: $modo, $come ${conta:+, chiamate contate}"
  rm -f "$C/fine.txt" "$C/pile-fine.txt" "$C/forme.txt"; : > "$C/pila.txt"; : > "$C/appunti.txt"; : > "$R/tempi.txt"; : > "$t"; printf 'scritto dal Mac' | pbcopy
  if [ -n "$conta" ]; then spegni; "$W/run/bin/wineserver" -w 2>/dev/null; ( "$W/run/bin/wineserver" -f -d1 2>&1 | perl "$Q/conta.pl" > "$R/$n-server.txt" ) & ps=$!; sleep 3; fi
  sicurezza; [ -n "${HMLFINTO:-}" ] || entro 90 wine net start ClickToRunSvc > /dev/null 2>&1
  campiona >> "$R/tempi.txt" & pc=$!; wine "$W/pile.exe" XLMAIN > "$R/$n-pile.txt" 2>/dev/null < /dev/null & pp=$!; guarda_blocchi "$n" & pg=$!
  set -- "C:\\Program Files\\Microsoft Office\\root\\Office16\\EXCEL.EXE" 'C:\prova.csv'; [ -z "${HMLFINTO:-}" ] || set -- "$1" finestra-finta XLMAIN; [ "$modo" = mano ] || set -- "$W/uso.exe" excel
  if [ -n "$conta" ]; then ( WINEDEBUG=err+all,fixme+all,+d2d,+d3d11,+d3dcompiler,+dxgi,+dwrite,+gdi,+font,+win,+system wine "$@" 2>&1 > "$t" < /dev/null | perl "$Q/conta.pl" > "$R/$n-chiamate.txt" ) & pw=$!
  else WINEDEBUG=err+all,fixme+all wine "$@" > "$t" 2> "$R/$n.log" < /dev/null & pw=$!; fi
  while [ $i -lt 600 ]; do sleep 2; i=$((i + 2)); if [ "$modo" = mano ]; then grep -q '^FILO' "$R/$n-pile.txt" && [ $i -ge 40 ] && break; else grep -q '^PRONTO' "$t" && break; fi; done
  tr -d '\r' < "$t"; echo "$n: pronto dopo $i s"; [ "$primo" = si ] || local GIRI_AVANTI=1; avanti excel; primo=no
  sleep 30; echo "-- trenta secondi senza toccare niente"; usa viva XLMAIN
  if usa attiva XLMAIN | grep -q bloccata; then echo "-- la finestra della privacy è comparsa dopo"; GIRI_AVANTI=4 avanti excel; fi
  if [ -n "${LIBRERIA:-}" ]; then i=$(usa attiva XLMAIN); echo "VERIFICA $n alle $(date +%s): $i"; case $i in *libera*) ;; *) scarta=si; echo "SCARTATO $n: la finestra di Excel non è libera, il risultato non vale e non si continua" ;; esac; fi
  [ -z "${PARTE:-}" ] || { echo "ALL'INIZIO di $n: $(usa titolo XLMAIN)"; }
  usa attiva XLMAIN; comando "$n-finestre" finestra XLMAIN $come; usa attiva XLMAIN; comando "$n-menu" menutempi 900 600 XLMAIN $come
  [ "$come" = piano ] || { usa attiva XLMAIN; comando "$n-finestre2" finestra XLMAIN $come; }
  while [ -z "${scarta:-}" ] && [ $(( $(date +%s) - s0 )) -lt $(( ${MINUTI:-0} * 60 )) ]; do giro=$((giro + 1)); usa attiva XLMAIN; comando "$n-finestre$giro" finestra XLMAIN $come; usa attiva XLMAIN; comando "$n-menu$giro" menutempi 900 600 XLMAIN $come; done
  echo "$n: osservato per $(( $(date +%s) - s0 )) s"
  [ -z "${PARTE:-}" ] || { echo "ALLA FINE di $n: $(usa titolo XLMAIN)"; usa stato-excel; }
  : > "$C/pile-fine.txt"; i=0; while kill -0 $pp 2>/dev/null && [ $i -lt 40 ]; do sleep 1; i=$((i + 1)); done; kill $pg $pc 2>/dev/null; kill -9 $pp 2>/dev/null
  echo "-- blocchi di $n"; tr -d '\r' < "$R/$n-pile.txt" | grep -E '^(FILO|BLOCCHI|BLOCCO [0-9]+ comincia)'; riassunto giri "$R/$n-pile.txt" "$R/tempi.txt"
  riassunto pile "$R/$n-pile.txt"; for i in 1 2 3 4; do [ -s "$R/$n-c$i.log" ] && riassunto indirizzi "$R/$n-c$i.log" "$R/$n-pile.txt"; done
  cp "$C/forme.txt" "$R/$n-forme.txt" 2>/dev/null
  if [ -n "${LIBRERIA:-}" ]; then echo "-- forme di $n, $LIBRERIA"; riassunto registro "$R/$n-forme.txt" "$R/$n-pile.txt"; elif [ -z "${PARTE:-}" ]; then echo "-- forme di $n"; riassunto forme "$R/$n-forme.txt"; fi
  if [ "${PARTE:-}" = excel ]; then   # si chiude come farebbe una persona: la terza partenza cambia per la chiusura di forza delle prime due?
    if [ "$modo" = mano ]; then echo "$n: $(TEMPO_USO=90 usa chiudi XLMAIN)"; else : > "$C/fine.txt"; i=0; while ! grep -q 'USO chiusura' "$t" && kill -0 $pw 2>/dev/null && [ $i -lt 90 ]; do sleep 1; i=$((i + 1)); done; grep 'USO chiusura' "$t" | tr -d '\r'; fi
    i=0; while pgrep -f 'EXCEL[.]EXE' > /dev/null && [ $i -lt 60 ]; do sleep 1; i=$((i + 1)); done; pgrep -f 'EXCEL[.]EXE' > /dev/null && echo "$n: Excel ancora acceso dopo $i s, chiuso di FORZA" || echo "$n: Excel uscito da solo dopo $i s"; fi
  pkill -9 -f 'uso[.]exe excel'; chiudi_office; kill -9 $pw 2>/dev/null; wait $pw $pc $pp $pg 2>/dev/null
  if [ -n "$conta" ]; then spegni; sleep 5; for i in server chiamate; do echo "-- $i: $(wc -l < "$R/$n-$i.txt" | tr -d ' ') righe"; riassunto conta "$R/$n-$i.txt" "$R/$n-pile.txt" "$R/giri-$n-finestre.txt" "$R/giri-$n-menu.txt" "$R/giri-$n-finestre2.txt"; done; wait $ps 2>/dev/null; fi; }
# Le forme di curve.cpp con la d2d1 corretta e, nella prova senza Office, anche con quella del motore: tempo e superficie, a 64 e 32 bit
metti_d2d1() { local a; for a in x86_64 i386; do cp "$W/pezzi/$1/$a-windows/d2d1.dll" "$W/run/lib/wine/$a-windows/d2d1.dll.n" && mv -f "$W/run/lib/wine/$a-windows/d2d1.dll.n" "$W/run/lib/wine/$a-windows/d2d1.dll"; done; echo "montata $1: $(shasum -a 256 "$W/run/lib/wine/x86_64-windows/d2d1.dll" | cut -c1-16)"; }
curve() { local i e; for e in curve curve32; do for i in 0 1 2 3 4 5 6 7 8 9 10 11; do WINEDEBUG=-all entro 25 wine "$W/$e.exe" $i > "$R/curve.txt" 2>/dev/null; tr -d '\r' < "$R/curve.txt"; [ -s "$R/curve.txt" ] && [ -n "$(tail -c1 "$R/curve.txt")" ] && { echo 'non finito in 25 s'; pkill -9 -f "$e[.]exe"; }; done; done; }
if [ -n "${LIBRERIA:-}" ]; then   # confronto delle forme: una sola libreria per Mac, che registra ogni forma con curve prima di calcolarla
  metti_d2d1 "$LIBRERIA"; rm -f "$C/forme.txt"; scarta=
  if [ -n "${HMLFINTO:-}" ]; then for i in 0 1 2 9 11; do entro 30 wine "$W/curve.exe" $i 2>/dev/null | tr -d '\r'; echo; pkill -9 -f 'curve[.]exe'; done; riassunto registro "$C/forme.txt" /dev/null; fi; rm -f "$C/forme.txt"
elif [ -n "${PARTE:-}" ]; then   # giro finale: il motore com'è, senza sostituire niente
  echo "d2d1 del motore: $(shasum -a 256 "$W/run/lib/wine/x86_64-windows/d2d1.dll" "$W/run/lib/wine/i386-windows/d2d1.dll" | cut -c1-64 | tr '\n' ' ')"
  [ "$PARTE" != excel ] || { echo "== forme con la d2d1 del motore"; curve; }
elif [ -d "$W/pezzi/d2d1" ]; then
  echo "== forme con la d2d1 corretta"; metti_d2d1 d2d1; curve
  # nella prova 52607130729 questo caso a 32 bit una volta non è finito in 25 s: calcolava o era fermo?
  echo "== lo stesso cerchio al contrario, a 32 bit, più volte"; for i in 1 2 3 4 5 6; do rm -f "$R/curva7.txt"; (WINEDEBUG=-all entro 90 wine "$W/curve32.exe" 7 > "$R/curva7.txt" 2>/dev/null) & p7=$!; sleep 20
    kill -0 $p7 2>/dev/null && { echo "volta $i, dopo 20 s ancora in corso, processore usato: $(ps -axo time=,command= | grep 'curve32[.]exe' | awk '{print $1}' | tr '\n' ' ')"; }
    wait $p7 2>/dev/null; echo "volta $i: $(tr -d '\r' < "$R/curva7.txt" | tail -1)"; pkill -9 -f 'curve32[.]exe'; done
  [ -z "${HMLFINTO:-}" ] || { echo "== forme con la d2d1 del motore"; metti_d2d1 d2d1-prima; curve; }
  [ ! -d "$W/pezzi/d2d1-misura" ] || metti_d2d1 d2d1-misura; [ -z "${FINALE:-}" ] || metti_d2d1 d2d1; rm -f "$C/forme.txt"; [ -z "${HMLFINTO:-}" ] || [ -n "${FINALE:-}" ] || { echo "== forme con la d2d1 di misura"; curve; sleep 25; riassunto forme "$C/forme.txt"; rm -f "$C/forme.txt"; }
fi
primo=si; [ -z "${HMLFINTO:-}" ] || { primo=no; SESSIONI="mano conta"; MINUTI=0; }
case ${PARTE:-} in excel) SESSIONI="mano automazione terza" ;; altri) SESSIONI=niente ;; esac
[ -z "${LIBRERIA:-}" ] || [ -n "${HMLFINTO:-}" ] || SESSIONI="mano automazione mano2"
for x in ${SESSIONI:-mano automazione conta senza3d mano2}; do [ -z "${scarta:-}" ] || break; case $x in
  prima) metti_d2d1 d2d1-prima; MINUTI=${MINUTI:-12} sessione prima mano piano; metti_d2d1 d2d1 ;;   # il confronto: stessa macchina, libreria del motore di adesso
  terza) MINUTI=0 sessione terza mano piano ;;   # le prime due sono state chiuse normalmente
  mano|mano2) MINUTI=${MINUTI:-12} sessione $x mano piano ;; automazione) sessione automazione automazione fitto ;; conta) sessione conta automazione fitto conta ;;
  senza3d) V='HKCU\Software\Microsoft\Office\16.0\Common\Graphics'; wine reg add "$V" /v DisableHardwareAcceleration /t REG_DWORD /d 1 /f > /dev/null 2>&1; sessione senza3d mano piano
    wine reg add "$V" /v DisableHardwareAcceleration /t REG_DWORD /d 0 /f > /dev/null 2>&1 ;; esac; done
