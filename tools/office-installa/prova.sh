#!/bin/bash
# Su un Mac Intel: installa e avvia Microsoft 365 nel nostro Wine. prova.sh win11|win10 [avvio|uso|blocco|quinto]
# Niente account, chiavi o attivazione: Office resta non attivato. Licenza d'uso accettata dal proprietario solo per questa prova.
set -uo pipefail
Q=$(cd "$(dirname "$0")" && pwd); W=${LAVORO:?}; R=$W/registri; mkdir -p "$R"; cd "$W" || exit 1
WIN=$1; PROVE=${2:-avvio}; export WINEPREFIX=$W/pfx WINEMSYNC=${MSYNC:-1} WINEDLLOVERRIDES='winemenubuilder.exe=d' WINEDEBUG=err+all,fixme+all
# Direct3D di Wine invece di DXMT, per l'installazione e per ogni avvio
export WINEDLLPATH_FIRST=$W/run/lib/wine-wined3d
TRACCIA=err+all,fixme+all,+timestamp,+tid,+process
C="$WINEPREFIX/drive_c"
# I Mac di GitHub non hanno scheda grafica: opengl-processore fa disegnare il processore
LIB="$W/run/lib/winbridge.dylib"; G="$W/pezzi/solo-senza-scheda-grafica/opengl-processore.dylib"; [ -f "$G" ] && LIB="$LIB:$G"
wine() { DYLD_INSERT_LIBRARIES="$LIB" "$W/run/bin/wine" "$@"; }
# In macOS 27 python3 non c'è (e chiamarlo farebbe scaricare gli strumenti di Apple): i registri si leggono fuori
riassunto() { [ -n "${SENZA_PYTHON:-}" ] || python3 -I "$Q/riassunto.py" "$@"; }
spegni() { "$W/run/bin/wineserver" -k 2>/dev/null; sleep 2; }
processi() { ps -axo pid,stat,time,args | grep -i -E '\.exe' | grep -v grep | cut -c1-170; }
# passo NOME SECONDI comando...: con un tempo massimo, e fermato prima se per 6 minuti non cambia niente
passo() {
  local n=$1 t=$2 i=0 fermo=0 prima='' ora rc s0; shift 2; s0=$(date +%s)
  ( "$@" ) > "$R/$n.log" 2>&1 < /dev/null & local pid=$!
  while kill -0 $pid 2>/dev/null; do
    sleep 5; i=$((i + 5)); [ $((i % 60)) = 0 ] || continue
    ora="$(du -sm "$C/Program Files/Microsoft Office" 2>/dev/null | cut -f1)/$(du -sk "$C/registri" "$C/users" "$C/windows/temp" 2>/dev/null | awk '{s+=$1}END{print s}')"
    if [ "$ora" = "$prima" ]; then fermo=$((fermo + 60)); else fermo=0; fi; prima=$ora
    [ $((i % 180)) = 0 ] && echo "  $n: $i s, Office $ora (MB/KB dei registri), fermo da $fermo s"
    if [ $i -ge "$t" ] || [ $fermo -ge "${FERMO:-360}" ]; then
      echo "  $n fermato dopo $i s; programmi:"; processi; finestre; tracce; kill -9 $pid 2>/dev/null; break
    fi
  done
  wait $pid; rc=$?; echo "PASSO $n: uscita $rc, $(( $(date +%s) - s0 )) s"; return $rc
}
entro() { local t=$1 p j=0; shift; "$@" & p=$!; while kill -0 $p 2>/dev/null && [ $j -lt "$t" ]; do sleep 1; j=$((j + 1)); done; kill -9 $p 2>/dev/null; wait $p 2>/dev/null; }
finestre() { entro 40 wine "$W/finestre.exe" > "$R/finestre.log" 2>/dev/null; tr -d '\r' < "$R/finestre.log" > "$R/finestre.txt"; head -45 "$R/finestre.txt"; }
# Dove sono fermi i programmi di Office: libreria e punto di ogni filo (winedbg elenca tutti i programmi, si tengono quelli)
tracce() { [ -z "${SENZA_PYTHON:-}" ] || return 0; WINEDEBUG=-all entro 150 wine winedbg --command 'bt all' > "$R/bt" 2>/dev/null; echo "-- fili fermi"; riassunto fili "$R/bt"; }
# Le finestre sono disegnate davvero? Una foto dello schermo letta qui e cancellata subito: escono solo numeri e parole corte.
# In macOS 27 la foto la fa il simulatore, da fuori, quando legge «MISURA».
misura() {
  if [ -n "${SENZA_PYTHON:-}" ]; then echo "MISURA $1"; sleep 45; return; fi
  local l s f="$R/schermo.png"; s=$(sed -nE 's/^finestre di Windows: .*schermo ([0-9]+)$/\1/p' "$R/finestre.txt")
  screencapture -x "$f" 2>&1 | head -2; [ -s "$f" ] || { echo "misura: foto dello schermo non riuscita"; return; }
  grep -E "^  [A-Za-z0-9_]+\.(EXE|exe) \\[(${CLASSI:-OpusApp|XLMAIN|PPTFrameClass|NUIDialog|Notepad|MsoSplash})\\]" "$R/finestre.txt" | sed -nE 's/^  ([A-Za-z0-9_]+)\.(EXE|exe) \[([^]]*)\].* ([0-9]+)x([0-9]+) @(-?[0-9]+),(-?[0-9]+)$/\1-\3|\6 \7 \4 \5/p' | tr ' ' '~' | tr '|' ' ' | while read -r l q; do
    entro 60 "$W/misura" "$f" "$s" "${2:-$l}" ${q//\~/ }; done
  rm -f "$f"
}
sicurezza() { entro 40 wine net start SamSs > /dev/null 2>&1; }
echo "== Windows: $WIN"; sw_vers | tr '\n' ' '; sysctl -n machdep.cpu.brand_string hw.ncpu | tr '\n' ' '; df -h . | tail -1
# Le cartelle personali di Windows dell'utente: ci sono, e dove portano? Mai il nome dell'utente
cartelle() { local io=$(id -un) d k; echo "== cartelle dell'utente"; echo "utenti nel modello: $(ls "$W/run/template/drive_c/users" | sed "s/^$io\$/lo stesso di adesso/" | tr '\n' ' ')"
  for d in Desktop Documents Downloads Music Pictures Videos Favorites AppData/Roaming AppData/Local AppData/Local/Temp; do k="$C/users/$io/$d"
    echo "  $d: $([ -L "$k" ] && echo 'collegamento, '; [ -d "$k" ] && echo "c'è" || echo manca); nel Mac: $([ -d "$HOME/$d" ] && echo "c'è" || echo manca)" | tr -s '\n' ' '; echo; done; }
cp -cR "$W/run/template" "$WINEPREFIX"
# Il modello ha solo le cartelle dell'utente che l'ha fatto: a un altro le deve creare il motore al primo avvio, da solo
cartelle
passo versione 240 wine winecfg -v "$WIN"; cartelle; passo ver 120 wine cmd /c ver; tr -d '\r' < "$R/ver.log" | grep -i windows
for a in x86_64 x86; do passo "gecko-$a" 240 wine msiexec /i "Z:$W/wine-gecko-2.47.4-$a.msi" /qn; done
# Diagnostica e esperienze connesse spente (criteri documentati da Microsoft), disegno affidato a Direct3D: spento, Word non crea nemmeno le immagini delle finestre e restano vuote
cat > "$W/scelte.reg" <<'X'
REGEDIT4

[HKEY_CURRENT_USER\Software\Policies\Microsoft\office\common\clienttelemetry]
"SendTelemetry"=dword:00000003
[HKEY_CURRENT_USER\Software\Policies\Microsoft\office\16.0\common\privacy]
"disconnectedstate"=dword:00000002
"usercontentdisabled"=dword:00000002
"downloadcontentdisabled"=dword:00000002
"controllerconnectedservicesenabled"=dword:00000002
; La riched20 che Office porta con sé viene prima di quella di Wine, più piccola: senza, PowerPoint non parte
[HKEY_CURRENT_USER\Software\Wine\DllOverrides]
"riched20"="native,builtin"
; Se un programma cade, il rapporto va in un file invece che in una finestra che aspetta un clic
[HKEY_CURRENT_USER\Software\Wine\WineDbg]
"ShowCrashDialog"=dword:00000000
[HKEY_LOCAL_MACHINE\Software\Microsoft\Windows NT\CurrentVersion\AeDebug]
"Debugger"="cmd /c winedbg --auto %ld %ld > C:\\caduta.txt 2>&1"
"Auto"="1"
[HKEY_CURRENT_USER\Software\Wine\Mac Driver]
"AllowSoftwareRendering"="y"
[HKEY_CURRENT_USER\Software\Microsoft\Office\16.0\Common\Graphics]
"DisableHardwareAcceleration"=dword:00000000
X
passo scelte-motore 120 wine regedit /S "Z:$W/pezzi/office.reg"; passo scelte 120 wine regedit /S "Z:$W/scelte.reg"
spegni; "$W/run/bin/wineserver" -w 2>/dev/null   # il servizio di sicurezza parte per primo dal prossimo avvio
for s in RpcSs SamSs Schedule; do passo "servizio-$s" 60 wine net start $s; done
O="$C/Program Files/Microsoft Office/root/Office16"; T="$C/Program Files/Common Files/microsoft shared/ClickToRun"
mkdir -p "$C/registri"
if [ "${PROVE%-finto}" != "$PROVE" ]; then   # nessun Office: due programmi nostri con gli stessi nomi, e un finto compilatore che lavora 40 s
  mkdir -p "$O"; for e in WINWORD EXCEL POWERPNT; do cp "$W/uso.exe" "$O/$e.EXE"; done; export HMLFINTO=60; "$W/CVMCompiler" & finto=$!
else
mv "$W/sorgente" "$C/office"
cat > "$C/office/prova.xml" <<X
<Configuration>
  <Add SourcePath="C:\\office" OfficeClientEdition="64" Channel="Current" Version="$OFFICE_VERSIONE">
    <Product ID="O365ProPlusRetail"><Language ID="it-it" />
      <ExcludeApp ID="Access" /><ExcludeApp ID="Bing" /><ExcludeApp ID="Groove" /><ExcludeApp ID="Lync" /><ExcludeApp ID="OneDrive" />
      <ExcludeApp ID="OneNote" /><ExcludeApp ID="Outlook" /><ExcludeApp ID="OutlookForWindows" /><ExcludeApp ID="Publisher" /><ExcludeApp ID="Teams" />
    </Product>
  </Add>
  <Updates Enabled="FALSE" /><Display Level="None" AcceptEULA="TRUE" /><Property Name="AUTOACTIVATE" Value="0" />
  <Logging Level="Standard" Path="C:\\registri" />
</Configuration>
X
echo "== installazione"
cd "$C/office"; WINEDEBUG=$TRACCIA; passo installa "${TEMPO:-3000}" wine 'C:\office\setup.exe' /configure 'C:\office\prova.xml'; esito=$?; cd "$W"; WINEDEBUG=err+all,fixme+all
echo "== programmi rimasti"; processi
echo "== registro di Wine"; riassunto wine "$R/installa.log"
riassunto guasti "$R/installa.log"
echo "== registri di Office"; riassunto office "$C/registri" "$C/users" "$C/windows/temp"
echo "== installato"; du -sh "$C/Program Files/Microsoft Office" 2>/dev/null; echo "ClickToRun: $(ls "$T" 2>/dev/null | wc -l) file"
for e in WINWORD EXCEL POWERPNT; do [ -f "$O/$e.EXE" ] && echo "c'e $e.EXE, $(wc -c < "$O/$e.EXE") byte" || echo "manca $e.EXE"; done
wine reg query 'HKLM\Software\Microsoft\Office\ClickToRun\Configuration' 2>/dev/null | tr -d '\r' | grep -E 'VersionToReport|Virtualiz|ProductReleaseIds|InstallationPath'
wine reg query 'HKLM\Software\Microsoft\Office' /s 2>/dev/null | grep -c '^HKEY' | sed 's/^/chiavi di Office nel registro: /'
ls -l "$C/Program Files/Microsoft Office/root/vreg" 2>/dev/null | awk 'NR>1{print $5, $9}' | sort -rn | head -20 | tr '\n' ';'; echo
(cd "$C/Program Files" && find . -iname "riched20.dll" -exec ls -l {} \; | awk '{print "riched20 di Office:", $5, $9, $10, $11, $12, $13}')
echo "RISULTATO $WIN: installazione uscita $esito"
fi
[ -f "$O/WINWORD.EXE" ] || { spegni; exit 1; }
if [ "$PROVE" = finestre ]; then . "$Q/dopo-office.sh"; spegni; exit 0; fi
spegni; sicurezza; entro 90 wine net start ClickToRunSvc 2>/dev/null | tr -d '\r' | tail -3
for f in "$T"/Appv*64.dll "$T"/C2R64.dll; do [ -f "$f" ] && [ ! -e "$O/$(basename "$f")" ] && cp "$f" "$O/"; done
# Il nostro documento: la stessa frase con dieci caratteri diversi (la cifra dice quale), per confrontarne la larghezza
K=(Calibri Carlito 'Calibri Light' Cambria Aptos 'Open Sans' 'Segoe UI Semilight' Consolas 'Arial Narrow' 'Carattere Inesistente')
{ printf '{\\rtf1\\ansi\\deff10\\margt400\\margl1000{\\fonttbl'; for i in ${!K[@]}; do printf '{\\f%s\\fnil %s;}' $i "${K[$i]}"; done; printf '{\\f10\\fswiss Arial;}}\\pard\\f10\\fs32 Prova di HackMate: documento nostro\\par'
  for i in ${!K[@]}; do printf '\\f%s\\fs32 Modello %s misura larga quanto basta per contare bene\\par' $i $i; done; printf '}'; } > "$C/prova.rtf"
printf '{\\rtf1\\ansi Prova di HackMate: documento nostro\\par}' > "$C/scaletta.rtf"; printf 'nome;numero\nuno;1\ndue;2\n' > "$C/prova.csv"
# Il rapporto di un programma caduto: errore, filo, moduli e scostamenti. Mai pila, registri del processore o codice
caduta() { local f="$C/caduta.txt" a=-1 b i=0; [ -f "$f" ] || return 0
  while b=$(wc -c < "$f"); [ "$a" != "$b" ] && [ $i -lt 12 ]; do a=$b; sleep 10; i=$((i + 1)); done
  echo "-- $1: programma caduto"; tr -d '\r' < "$f" | LC_ALL=C awk '/^Unhandled exception/{print "  " substr($0,1,160)} /^Backtrace/{q=1;n=0;next} /^Modules/{q=2;next} /^Threads/{q=3;next}
    q==1&&/^ *(=>)? *[0-9]+ 0x/{if(n++<45){sub(/ *\(0x.*/,""); print "  " substr($0,1,150)};next} q==1&&/^0x/{q=0} q==2&&/^(PE|ELF|Mach-O)/{m=m " " $NF} END{print "  moduli:" substr(m,1,3000)}'
  grep -a -m3 'in system thread' "$R/$1.log" | cut -c1-200; rm -f "$f"; }
fili_fermi() { # nome programma. Prima: sta lavorando il compilatore OpenGL del Mac? Se il suo tempo cresce, il programma forse aspetta lui e poi riparte
  local z; for z in 1 2 3 4 5 6; do echo "  tempo di processore: $(ps -axo time=,comm= | grep -E 'CVMCompiler|[Oo]ffice16' | awk '{n=split($0,a,/[\/\\]/); print $1, a[n]}' | tr '\n' ';')"; sleep 10; done
  local n=$1 q=$(pgrep -f "Office16.$2.EXE" | tail -1); entro 60 sample "$q" 4 -file "$R/$n-campione.log" > /dev/null 2>&1; sleep 10; entro 60 sample "$q" 4 -file "$R/$n-campione2.log" > /dev/null 2>&1; WINEDEBUG=-all entro 150 wine winedbg --command 'bt all' > "$R/$n-fili.log" 2>/dev/null
  riassunto campione "$R/$n-campione.log"; echo "-- dopo 10 s"; riassunto campione "$R/$n-campione2.log"; riassunto fili "$R/$n-fili.log"; }
apri() { # nome programma [documento]; ATTESE = secondi, e dopo ogni attesa oltre i 90 si misura di nuovo
  local n=$1 e=$2 s t=0; shift 2; echo "== avvio $n"; rm -f "$C/caduta.txt"
  if [ "$e" = notepad ]; then wine notepad.exe "$@" > "$R/$n.log" 2>&1 < /dev/null &
  else wine "C:\\Program Files\\Microsoft Office\\root\\Office16\\$e.EXE" "$@" > "$R/$n.log" 2>&1 < /dev/null & fi; local pid=$!
  for s in ${ATTESE:-20 25 45 120}; do
    sleep $s; t=$((t + s)); echo "-- dopo $t s: $(kill -0 $pid 2>/dev/null && echo acceso || echo chiuso)"; finestre; [ $t -lt 90 ] && [ "$e" != notepad ] || misura "$n-$t"; done
  # la finestra della privacy copre tutto: si sposta di lato, senza rispondere, e si misura quello che c'è sotto
  if grep -q 'NUIDialog' "$R/finestre.txt"; then entro 40 wine "$W/finestre.exe" scosta 2>/dev/null | tr -d '\r'; sleep 8; echo "-- finestra della privacy spostata"; finestre; misura "$n-sotto"; fi
  # Direct3D fermo: dove si trovano i fili, visti dal Mac (solo nomi di funzioni) e da Wine
  if grep -q 'wined3d_cs" wait timed out' "$R/$n.log" || grep -q MsoSplash "$R/finestre.txt"; then echo "-- $n: fermo, attese di Direct3D $(grep -c 'wined3d_cs" wait timed out' "$R/$n.log"), schermata iniziale $(grep -c MsoSplash "$R/finestre.txt")"
    fili_fermi "$n" "$e"; fi
  caduta "$n"; processi | grep -i -E 'office16|clicktorun' | cut -c1-120
  kill -0 $pid 2>/dev/null && echo "AVVIO $n: acceso dopo $t s" || { wait $pid; echo "AVVIO $n: chiuso, uscita $?"; }
  riassunto wine "$R/$n.log" 25; pkill -9 -f "$e.EXE"; pkill -9 -f "$e.exe"; pkill -9 -f winedbg; sleep 3   # anche l'avviso di un programma caduto, che resterebbe sopra alle finestre dopo
}
echo "== caratteri installati da Office"; F="$C/Program Files/Microsoft Office/root/vfs/Fonts/private"
echo "nella cartella di Office: $(ls "$F" 2>/dev/null | wc -l | tr -d ' ')"; ls "$F" 2>/dev/null | tr '\n' ' '; echo
wine reg query 'HKLM\Software\Microsoft\Windows NT\CurrentVersion\Fonts' 2>/dev/null | tr -d '\r' | grep -iE '^ *(calibri|cambria|aptos|segoe|consolas)' | sed 's/^ */nel registro: /'
echo "file ttf e ttc in tutto Windows:"; (cd "$C" && find . -path ./office -prune -o -type f \( -iname 'calibri*' -o -iname 'cambria*' -o -iname 'aptos*' -o -iname 'segoe*' -o -iname 'consola*' \) -iname '*.tt[fc]' -print) | cut -c1-160 | head -60
usa() { entro "${TEMPO_USO:-60}" wine "$W/uso.exe" "$@" 2>/dev/null | tr -d '\r'; }
dov() { CLASSI=$1 misura dove "dove:$2" | grep -E '^-?[0-9]+ -?[0-9]+ -?[0-9]+$' | head -1; }   # tipo di finestra, parola: x y inizio della riga
# La finestra «Microsoft rispetta la tua privacy»: il proprietario ha detto di premere «Avanti», solo in queste prove. Alla pagina dopo si
# risponde «Non inviare dati facoltativi»; la terza, «Ottimizzazione delle esperienze», è solo da leggere e si chiude con «Fatto» (anche questo
# l'ha detto il proprietario). Davanti a qualunque altra finestra non si preme niente. Nel motore e in office.reg non cambia
# nulla: agli utenti la finestra compare e la scelta resta loro.
avanti() { # programma
  local i k p q v b
  for i in $(seq 1 ${GIRI_AVANTI:-24}); do finestre > /dev/null; grep -q '\[NUIDialog\]' "$R/finestre.txt" && break; sleep 5; done
  for i in 1 2 3 4; do
    q=$(grep -m1 '\[NUIDialog\]' "$R/finestre.txt" | cut -c1-150); [ -n "$q" ] || { echo "-- $1: nessuna finestra di dialogo di Office"; return 0; }
    case "$q" in *"'Microsoft rispetta la tua privacy"*) v='^avanti' b='Avanti' ;; *"'Come migliorare assieme'"*) v='^non inviare' b='Non inviare dati facoltativi' ;; *"'Ottimizzazione delle esperienze'"*) v='^fatto' b='Fatto' ;;
      *) CLASSI=NUIDialog misura > "$R/pagina.txt"; echo "-- $1: pagina $i:$q"; grep '^  \[' "$R/pagina.txt"; echo "FERMO $1: finestra diversa, non premo niente:$q"; return 1 ;; esac
    # nel giro 52624155561 la terza pagina è stata letta prima che fosse disegnata, ed è rimasta aperta: si aspetta che il pulsante si legga
    for k in 1 2 3 4 5 6 7 8 9 10; do CLASSI=NUIDialog misura > "$R/pagina.txt"; grep -qi "^  \[${v#^}" "$R/pagina.txt" && break; sleep 6; done; echo "-- $1: pagina $i, letta $k volte:$q"; grep '^  \[' "$R/pagina.txt"
    grep -qi "^  \[${v#^}" "$R/pagina.txt" && p=$(dov NUIDialog "$v") && [ -n "$p" ] || { echo "FERMO $1: «${b}» non si trova, non premo niente"; return 1; }
    usa attiva NUIDialog > /dev/null; usa clicca ${p% *}; echo "PREMUTO «${b}» a ${p% *} nella finestra:$q alle $(date +%s)"; sleep 8; finestre > /dev/null
  done
  echo "FERMO $1: la finestra della privacy c'è ancora"; return 1
}
# Memoria e processore dei programmi di un tipo, in un minuto
consumo() { local a b m; a=$(ps -axo time,args | grep -i "$1" | grep -v grep | awk '{n=split($1,t,":"); s=0; for(i=1;i<=n;i++) s=s*60+t[i]; k+=s}END{print k+0}'); sleep 60
  b=$(ps -axo time,args | grep -i "$1" | grep -v grep | awk '{n=split($1,t,":"); s=0; for(i=1;i<=n;i++) s=s*60+t[i]; k+=s}END{print k+0}'); m=$(ps -axo rss,args | grep -i "$1" | grep -v grep | awk '{k+=$1}END{printf "%.0f", k/1024}')
  echo "CONSUMO $2: memoria $m MB, processore $(awk -v a="$a" -v b="$b" 'BEGIN{printf "%.0f", (b-a)/0.6}')% di uno"; }
# Word chiuso di forza lascia il segno «modello in uso» (~$Normal.dotm) e all'avvio dopo fa una domanda: si toglie
chiudi_office() { pkill -9 -f 'WINWORD.EXE'; pkill -9 -f 'EXCEL.EXE'; pkill -9 -f 'POWERPNT.EXE'; sleep 4; find "$C/users" -name '~$*.dotm' -type f -print -delete 2>/dev/null | sed 's/.*/segno di modello in uso tolto/'; }
printf '{\\rtf1\\ansi Secondo documento di prova\\par}' > "$C/secondo.rtf"; printf 'mese;incasso\nuno;3\n' > "$C/secondo.csv"
if [ "${PROVE%-finto}" = quinto ]; then . "$Q/quinto.sh"; [ -z "${finto:-}" ] || kill $finto; spegni; exit 0; fi
if [ "${PROVE%-finto}" = blocco ]; then . "$Q/blocco.sh"; [ "${PARTE:-}" != altri ] || . "$Q/finale.sh"; [ -z "${finto:-}" ] || kill $finto; spegni; exit 0; fi
if [ "${PROVE%-finto}" = dubbi ]; then . "$Q/dubbi.sh"; [ -z "${finto:-}" ] || kill $finto; spegni; exit 0; fi
if [ "$PROVE" = stabile ]; then
  for x in 'WINWORD OpusApp C:\prova.rtf' 'EXCEL XLMAIN C:\prova.csv' 'POWERPNT PPTFrameClass C:\scaletta.rtf'; do set -- $x; echo "== quindici minuti: $1"
    wine "C:\\Program Files\\Microsoft Office\\root\\Office16\\$1.EXE" "$3" > "$R/stabile-$1.log" 2>&1 < /dev/null & pid=$!; sleep 90; consumo "Office16.$1" "$1 all'inizio"; consumo 'bin/wineserver' "wineserver con $1 all'inizio"
    sleep 600; consumo "Office16.$1" "$1 alla fine"; consumo 'bin/wineserver' "wineserver con $1 alla fine"; finestre | head -12; usa viva "$2"; misura "$1-fine"
    kill -0 $pid 2>/dev/null && echo "STABILE $1: acceso dopo quindici minuti" || { wait $pid; echo "STABILE $1: chiuso, uscita $?"; }
    riassunto wine "$R/stabile-$1.log" 12; chiudi_office; done
  spegni; exit 0
fi
if [ "$PROVE" = uso ]; then
  printf '{\\rtf1\\ansi Secondo documento di prova\\par}' > "$C/secondo.rtf"; printf 'mese;incasso\nuno;3\n' > "$C/secondo.csv"
  # I Mac di GitHub non hanno stampanti: deve bastare quella di riserva del motore, «PDF (Wine)»
  lpstat -p 2>&1 | cut -c1-80; wine reg query 'HKCU\Software\Microsoft\Windows NT\CurrentVersion\Windows' /v Device 2>/dev/null | grep REG_SZ
  prova_uso() { # programma tipo_di_finestra testo_copiato: documenti con l'automazione, poi finestre, menu e accesso con il mouse
    local prog=$1 cl=$2 t="$R/uso-$1.txt" p s pw; echo "== uso: $prog"; rm -f "$C/appunti.txt" "$C/fine.txt"
    printf 'scritto dal Mac' | pbcopy; WINEDEBUG=${CANALI:-err+all,fixme+all,+loaddll} wine "$W/uso.exe" $prog > "$t" 2> "$R/uso-$prog.log" < /dev/null & pw=$!
    attesa() { local i=0; while ! grep -q "$1" "$t" && kill -0 $pw 2>/dev/null && [ $i -lt "$2" ]; do sleep 1; i=$((i + 1)); done; grep -q "$1" "$t"; }
    if attesa 'APPUNTI copiato' 700; then sleep 4; pbpaste | grep -q "$3" && echo "USO copia da $prog verso il Mac: si" || echo "USO copia da $prog verso il Mac: no"; printf 'scritto dal Mac' | pbcopy; sleep 4; : > "$C/appunti.txt"; fi
    if attesa '^PRONTO' 300; then
      finestre; misura uso-pronto; avanti $prog; finestre; SCRITTE=cornice misura uso-dopo-avanti
      echo "-- finestre dieci volte"; TEMPO_USO=600 usa finestra $cl | tee "$R/dieci.txt"
      if grep -q 'risponde dopo ogni giro: no' "$R/dieci.txt"; then sleep 65; echo "-- $prog non risponde, attese di Direct3D: $(grep -c 'wined3d_cs" wait timed out' "$R/uso-$prog.log")"
        grep 'wined3d_cs" wait timed out' "$R/uso-$prog.log" | head -3 | cut -c1-230; case $prog in word) p=WINWORD ;; excel) p=EXCEL ;; *) p=POWERPNT ;; esac; fili_fermi "uso-$prog" $p; fi
      if usa attiva $cl | tee "$R/libera.txt"; grep -q libera "$R/libera.txt"; then
        echo "-- menu del tasto destro"; TEMPO_USO=120 usa menu 900 600
        echo "-- menu File"; usa attiva $cl; finestre > /dev/null; p=$(dov $cl '^file'); echo "scritta «File» a: ${p:-non trovata, uso la tastiera}"; if [ -n "$p" ]; then usa clicca ${p% *}; else usa file; fi; sleep 12; finestre | head -8; SCRITTE=cornice misura uso-file; usa esc; sleep 4; finestre > /dev/null; misura uso-file-chiuso
        # La pagina di accesso di Microsoft: si apre e si guarda. Non si scrive niente e non si conferma niente
        echo "== accesso: $prog"; usa attiva $cl; finestre > /dev/null; p=$(dov $cl accedi); echo "scritta «Accedi» a: ${p:-non trovata}"
        if [ -z "$p" ]; then p=$(dov $cl '^file'); if [ -n "$p" ]; then usa clicca ${p% *}; else usa file; fi; sleep 12; finestre > /dev/null; p=$(dov $cl 'account'); echo "scritta «Account» a: ${p:-non trovata}"
          if [ -n "$p" ]; then usa clicca ${p% *}; echo "PREMUTO «Account» nel menu File di $prog"; sleep 10; finestre > /dev/null; SCRITTE=cornice misura uso-file-account; p=$(dov $cl '^accedi'); echo "scritta «Accedi» a: ${p:-non trovata}"; fi; fi
        if [ -n "$p" ]; then usa clicca ${p% *}; echo "PREMUTO «Accedi» nella finestra principale di $prog"; for s in 15 30 45; do sleep $s; echo "-- dopo altri $s s"; finestre; SCRITTE=tutte CLASSI='[^]]*' misura accesso | grep -v '^misura: '; done; fi
      else echo "FERMO $prog: la finestra principale è bloccata da un'altra, menu e accesso non provati"; finestre | grep -E '^  [A-Z]'; fi
      processi | cut -c1-150
    fi
    : > "$C/fine.txt"; attesa 'USO chiusura' 240; echo "-- tutto quello che ha detto"; sed 's/\r$//' "$t"; kill -9 $pw 2>/dev/null; wait $pw 2>/dev/null
    echo "-- componenti caricati per le pagine"; grep -oiE '(mshtml|ieframe|webview2loader|embeddedbrowserwebview|msedgewebview2|webauth[a-z]*|aad[a-z]*|oneauth|msoidcli[a-z]*|msal[a-z]*|windows\.security\.authentication[a-z.]*)\.(dll|exe)' "$R/uso-$prog.log" | tr A-Z a-z | sort | uniq -c | sort -rn | head -20
    echo "-- pagine web"; grep -iE 'mshtml|webview|urlmon|ieframe|WebAuthenticationCore|OnlineId' "$R/uso-$prog.log" | sed -E 's/^([0-9a-f]{4}:)*//; s/https?:[^ "]*/indirizzo/g; s/(0x)?[0-9a-fA-F]{8,16}/#/g' | cut -c1-190 | sort | uniq -c | sort -rn | head -25
    riassunto wine "$R/uso-$prog.log" 12 | grep -v wintypes; chiudi_office
  }
  prova_uso excel XLMAIN incasso
  prova_uso word OpusApp 'Secondo documento'
  # Senza tracce pesanti: così i primi salvataggi arrivano prima che Office consideri scaduta la licenza, come succede a Word dopo un minuto
  prova_uso powerpoint PPTFrameClass "Secondo documento"
  spegni
  # Che cosa manca a Direct2D quando Office disegna senza Direct3D: solo le chiamate agli effetti, mai testo né contenuto di file
  V='HKCU\Software\Microsoft\Office\16.0\Common\Graphics'; wine reg add "$V" /v DisableHardwareAcceleration /t REG_DWORD /d 1 /f > /dev/null 2>&1
  WINEDEBUG=err+all,fixme+all,+d2d ATTESE='20 25 45' apri word-uno WINWORD 'C:\prova.rtf' | grep -vE '^    trace:|^ +[0-9]+ trace:' | cut -c1-230
  LC_ALL=C grep -aE 'd2d_effect_|d2d_transform_graph_|d2d_effect_context_|d2d_blend_transform_|DrawImage|CreateEffect|GetImageLocalBounds|GetImageWorldBounds|PushAxisAlignedClip|(fixme|warn|err):d2d' "$R/word-uno.log" | grep -avE 'RegisterEffectFromStr' | cut -c1-260 > "$R/effetti.txt"
  echo "== effetti di Direct2D: prime 300 righe di $(wc -l < "$R/effetti.txt" | tr -d ' ')"; head -300 "$R/effetti.txt"
  echo "== effetti di Direct2D, contati"; perl -pe 's/^([0-9a-f]{4}:)+//; s/\{[0-9a-f-]{36}\}(*SKIP)(*F)|0x[0-9a-f]+|\b[0-9a-f]{8,16}\b|(?<![\w#])-?\d+(\.\d+)?(e[-+]?\d+)?\b/#/gi' "$R/effetti.txt" | LC_ALL=C sort | uniq -c | sort -rn | head -400
  wine reg add "$V" /v DisableHardwareAcceleration /t REG_DWORD /d 0 /f > /dev/null 2>&1
  spegni; exit 0
fi
# Il rapporto delle cadute funziona? Un programma nostro che cade apposta
rm -f "$C/caduta.txt"; entro 60 wine "$W/uso.exe" cade > "$R/cade.log" 2>&1 < /dev/null; sleep 5; [ -f "$C/caduta.txt" ] && caduta cade || echo "cade: nessun rapporto"
# Il controllo: testo disegnato con GDI. Se la misura non lo legge, a sbagliare è la misura
printf 'Prova di HackMate documento nostro\r\nuno due\r\n' > "$C/controllo.txt"
ATTESE=20 apri controllo notepad 'C:\controllo.txt'
# In macOS 27: Excel apre il nostro file in C:\, e uno sulla Scrivania del Mac, che per macOS è una cartella protetta?
perche() {
  local io=$(id -un) f n; echo "== documenti"; entro 20 cp "$C/prova.csv" "$HOME/Desktop/prova2.csv"; [ -f "$HOME/Desktop/prova2.csv" ] && echo "copia sulla Scrivania del Mac: si" || echo "copia sulla Scrivania del Mac: no"
  for f in 'C:\prova.csv' "C:\\users\\$io\\Desktop\\prova2.csv"; do n=${f##*\\}; n=${n%.csv}; usa guarda "$f" | sed "s/$io/utente/g" | head -5
    WINEDEBUG=err+all,fixme+all,+file,+seh,+loaddll,warn+all wine 'C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE' "$f" > "$R/perche-$n.log" 2>&1 < /dev/null & sleep 60
    echo "-- $n"; finestre | grep -E '^  EXCEL[.]EXE \[(XLMAIN|NUIDialog)' | cut -c1-130; pkill -9 -f EXCEL.EXE; sleep 4; done; rm -f "$HOME/Desktop/prova2.csv"
}
[ -z "${SENZA_PYTHON:-}" ] || perche
for g in 1 2; do
  WINEDEBUG=err+all,fixme+all,warn+d2d,warn+dwrite,warn+dxgi,warn+d3d11 apri word-$g WINWORD 'C:\prova.rtf'; riassunto disegno "$R/word-$g.log"
  apri excel-$g EXCEL 'C:\prova.csv'; if [ $g = 1 ]; then apri powerpoint-1 POWERPNT /B; else WINEDEBUG=err+all,fixme+all,warn+all,+seh,+file,+loaddll apri powerpoint-2 POWERPNT 'C:\scaletta.rtf'; fi   # senza documento c'è solo la pagina iniziale, senza schede
done
# Il confronto: con 1 Office disegna senza Direct3D (patch 51-54 di Direct2D)
V='HKCU\Software\Microsoft\Office\16.0\Common\Graphics'; wine reg add "$V" /v DisableHardwareAcceleration /t REG_DWORD /d 1 /f > /dev/null 2>&1
WINEDEBUG=err+all,fixme+all,warn+d2d,warn+dwrite,warn+dxgi,warn+d3d11,+dcomp ATTESE='20 25 45' apri word-uno WINWORD 'C:\prova.rtf'; riassunto disegno "$R/word-uno.log"
wine reg add "$V" /v DisableHardwareAcceleration /t REG_DWORD /d 0 /f > /dev/null 2>&1
riassunto office "$C/users" "$C/windows/temp" | tail -40; spegni
