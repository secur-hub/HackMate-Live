# Lo legge prova.sh (prove «blocco» e «blocco-finto»): che cosa fa Excel mentre non risponde? Quattro avvii: usato a mano, con la nostra
# automazione come nel giro 52568503543, di nuovo contando le chiamate a Wine, e a mano senza Direct3D (solo per misura).
secondi_di() { ps -axo time=,args= | grep -E "$1" | grep -vE 'grep|uso\.exe|pile\.exe' | awk '{n=split($1,t,":"); s=0; for(i=1;i<=n;i++) s=s*60+t[i]; k+=s} END{printf "%.2f", k+0}'; }
campiona() { while :; do echo "$(date +%s) $(secondi_di CVMCompiler) $(secondi_di 'Office16.EXCEL[.]EXE') $(secondi_di 'bin/wineserver')"; sleep 2; done; }
guarda_blocchi() { # nome: al massimo 4 campioni del Mac, mentre il blocco dura; gli indirizzi si traducono con le basi trovate da pile.exe
  local n=$1 k=0 p; while [ $k -lt 4 ]; do sleep 2; tail -1 "$R/$n-pile.txt" 2>/dev/null | grep -qE '^(BLOCCO|PILA blocco|PUNTI blocco)' || continue
    p=$(pgrep -f 'Office16.EXCEL[.]EXE' | tail -1); [ -n "$p" ] || continue; k=$((k + 1)); entro 40 sample "$p" 2 -file "$R/$n-c$k.log" > /dev/null 2>&1; sleep 20; done; }
comando() { # nome comando...: un comando di uso.exe, al massimo 20 minuti
  local n=$1; shift; echo "== $n"; TEMPO_USO=1200 usa "$@" > "$R/giri-$n.txt"; grep -v '^OPERA' "$R/giri-$n.txt"; echo "-- lavoro dei programmi in ogni giro"; riassunto giri "$R/giri-$n.txt" "$R/tempi.txt"; }
sessione() { # nome mano|automazione piano|fitto [conta]
  local n=$1 modo=$2 come=$3 conta=${4:-} pw pc pp pg ps= i=0 t="$R/$1.txt"; echo "== sessione $n: $modo, $come ${conta:+, chiamate contate}"
  rm -f "$C/fine.txt" "$C/pile-fine.txt"; : > "$C/pila.txt"; : > "$C/appunti.txt"; : > "$R/tempi.txt"; : > "$t"; printf 'scritto dal Mac' | pbcopy
  if [ -n "$conta" ]; then spegni; "$W/run/bin/wineserver" -w 2>/dev/null; ( "$W/run/bin/wineserver" -f -d1 2>&1 | perl "$Q/conta.pl" > "$R/$n-server.txt" ) & ps=$!; sleep 3; fi
  sicurezza; [ -n "${HMLFINTO:-}" ] || entro 90 wine net start ClickToRunSvc > /dev/null 2>&1
  campiona >> "$R/tempi.txt" & pc=$!; wine "$W/pile.exe" XLMAIN > "$R/$n-pile.txt" 2>/dev/null < /dev/null & pp=$!; guarda_blocchi "$n" & pg=$!
  set -- "C:\\Program Files\\Microsoft Office\\root\\Office16\\EXCEL.EXE" 'C:\prova.csv'; [ -z "${HMLFINTO:-}" ] || set -- "$1" finestra-finta XLMAIN; [ "$modo" = mano ] || set -- "$W/uso.exe" excel
  if [ -n "$conta" ]; then ( WINEDEBUG=err+all,fixme+all,+d2d,+d3d11,+d3dcompiler,+dxgi,+dwrite,+gdi,+font,+win,+system wine "$@" 2>&1 > "$t" < /dev/null | perl "$Q/conta.pl" > "$R/$n-chiamate.txt" ) & pw=$!
  else WINEDEBUG=err+all,fixme+all wine "$@" > "$t" 2> "$R/$n.log" < /dev/null & pw=$!; fi
  while [ $i -lt 600 ]; do sleep 2; i=$((i + 2)); if [ "$modo" = mano ]; then grep -q '^FILO' "$R/$n-pile.txt" && [ $i -ge 40 ] && break; else grep -q '^PRONTO' "$t" && break; fi; done
  tr -d '\r' < "$t"; echo "$n: pronto dopo $i s"; [ "$primo" = si ] || local GIRI_AVANTI=1; avanti excel; primo=no
  sleep 30; echo "-- trenta secondi senza toccare niente"; usa viva XLMAIN
  usa attiva XLMAIN; comando "$n-finestre" finestra XLMAIN $come; usa attiva XLMAIN; comando "$n-menu" menutempi 900 600 XLMAIN $come
  [ "$come" = piano ] || { usa attiva XLMAIN; comando "$n-finestre2" finestra XLMAIN $come; }
  : > "$C/pile-fine.txt"; i=0; while kill -0 $pp 2>/dev/null && [ $i -lt 40 ]; do sleep 1; i=$((i + 1)); done; kill $pg $pc 2>/dev/null; kill -9 $pp 2>/dev/null
  echo "-- blocchi di $n"; tr -d '\r' < "$R/$n-pile.txt" | grep -E '^(FILO|BLOCCHI)'; riassunto giri "$R/$n-pile.txt" "$R/tempi.txt"
  riassunto pile "$R/$n-pile.txt"; for i in 1 2 3 4; do [ -s "$R/$n-c$i.log" ] && riassunto indirizzi "$R/$n-c$i.log" "$R/$n-pile.txt"; done
  pkill -9 -f 'uso[.]exe excel'; chiudi_office; kill -9 $pw 2>/dev/null; wait $pw $pc $pp $pg 2>/dev/null
  if [ -n "$conta" ]; then spegni; sleep 5; for i in server chiamate; do echo "-- $i: $(wc -l < "$R/$n-$i.txt" | tr -d ' ') righe"; riassunto conta "$R/$n-$i.txt" "$R/$n-pile.txt" "$R/giri-$n-finestre.txt" "$R/giri-$n-menu.txt" "$R/giri-$n-finestre2.txt"; done; wait $ps 2>/dev/null; fi; }
# La d2d1 del motore e quella provata qui, sullo stesso gruppo di forme con curve uguali: tempo e superficie riempita. Al massimo 60 s per forma
curve() { local i; for i in 0 1 2; do WINEDEBUG=-all entro 60 wine "$W/curve.exe" $i > "$R/curve.txt" 2>/dev/null; tr -d '\r' < "$R/curve.txt"; [ -s "$R/curve.txt" ] && [ -n "$(tail -c1 "$R/curve.txt")" ] && echo 'non finito in 60 s'; pkill -9 -f 'curve[.]exe'; done; }
if [ -d "$W/pezzi/d2d1-prima" ]; then X=$W/run/lib/wine/x86_64-windows/d2d1.dll; echo "== d2d1 corretta"; curve; cp "$X" "$R/d2d1-nuova"; cp "$W/pezzi/d2d1-prima/x86_64-windows/d2d1.dll" "$X"; echo "== d2d1 del motore"; curve; cp "$R/d2d1-nuova" "$X"; shasum -a 256 "$X" | cut -c1-16; fi
primo=si; [ -z "${HMLFINTO:-}" ] || { primo=no; SESSIONI="mano conta"; }
for x in ${SESSIONI:-mano automazione conta senza3d}; do case $x in
  mano) sessione mano mano piano ;; automazione) sessione automazione automazione fitto ;; conta) sessione conta automazione fitto conta ;;
  senza3d) V='HKCU\Software\Microsoft\Office\16.0\Common\Graphics'; wine reg add "$V" /v DisableHardwareAcceleration /t REG_DWORD /d 1 /f > /dev/null 2>&1; sessione senza3d mano piano
    wine reg add "$V" /v DisableHardwareAcceleration /t REG_DWORD /d 0 /f > /dev/null 2>&1 ;; esac; done
