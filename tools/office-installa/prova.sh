#!/bin/bash
# Su un Mac Intel: installa e avvia Microsoft 365 nel nostro Wine. prova.sh win11|win10
# Niente account, chiavi o attivazione: Office resta non attivato. Licenza d'uso accettata dal proprietario solo per questa prova.
set -uo pipefail
Q=$(cd "$(dirname "$0")" && pwd); W=${LAVORO:?}; R=$W/registri; mkdir -p "$R"; cd "$W" || exit 1
WIN=$1; export WINEPREFIX=$W/pfx WINEMSYNC=${MSYNC:-1} WINEDLLOVERRIDES='winemenubuilder.exe=d' WINEDEBUG=err+all,fixme+all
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
  grep -E '^  [A-Za-z]+\.(EXE|exe) \[(OpusApp|XLMAIN|PPTFrameClass|NUIDialog|Notepad)\]' "$R/finestre.txt" | while read -r l; do
    entro 60 "$W/misura" "$f" "$s" $(echo "$l" | sed -nE 's/^([A-Za-z]+)\.(EXE|exe) \[([A-Za-z]+)\].* ([0-9]+)x([0-9]+) @(-?[0-9]+),(-?[0-9]+)$/\1-\3 \6 \7 \4 \5/p'); done
  rm -f "$f"
}
sicurezza() { entro 40 wine net start SamSs > /dev/null 2>&1; }
echo "== Windows: $WIN"; sw_vers | tr '\n' ' '; sysctl -n machdep.cpu.brand_string hw.ncpu | tr '\n' ' '; df -h . | tail -1
cp -cR "$W/run/template" "$WINEPREFIX"
passo versione 240 wine winecfg -v "$WIN"; passo ver 120 wine cmd /c ver; tr -d '\r' < "$R/ver.log" | grep -i windows
for a in x86_64 x86; do passo "gecko-$a" 240 wine msiexec /i "Z:$W/wine-gecko-2.47.4-$a.msi" /qn; done
# Diagnostica e esperienze connesse spente (criteri documentati da Microsoft), disegno senza scheda grafica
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
[HKEY_CURRENT_USER\Software\Wine\Mac Driver]
"AllowSoftwareRendering"="y"
[HKEY_CURRENT_USER\Software\Microsoft\Office\16.0\Common\Graphics]
"DisableHardwareAcceleration"=dword:00000001
X
passo scelte 120 wine regedit /S "Z:$W/scelte.reg"
if [ -f "$W/pezzi/office.reg" ]; then passo scelte-motore 120 wine regedit /S "Z:$W/pezzi/office.reg"; fi
for s in RpcSs SamSs Schedule; do passo "servizio-$s" 60 wine net start $s; done
mkdir -p "$C/registri"; mv "$W/sorgente" "$C/office"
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
O="$C/Program Files/Microsoft Office/root/Office16"; T="$C/Program Files/Common Files/microsoft shared/ClickToRun"
echo "== installato"; du -sh "$C/Program Files/Microsoft Office" 2>/dev/null; echo "ClickToRun: $(ls "$T" 2>/dev/null | wc -l) file"
for e in WINWORD EXCEL POWERPNT; do [ -f "$O/$e.EXE" ] && echo "c'e $e.EXE, $(wc -c < "$O/$e.EXE") byte" || echo "manca $e.EXE"; done
wine reg query 'HKLM\Software\Microsoft\Office\ClickToRun\Configuration' 2>/dev/null | tr -d '\r' | grep -E 'VersionToReport|Virtualiz|ProductReleaseIds|InstallationPath'
wine reg query 'HKLM\Software\Microsoft\Office' /s 2>/dev/null | grep -c '^HKEY' | sed 's/^/chiavi di Office nel registro: /'
ls -l "$C/Program Files/Microsoft Office/root/vreg" 2>/dev/null | awk 'NR>1{print $5, $9}' | sort -rn | head -20 | tr '\n' ';'; echo
(cd "$C/Program Files" && find . -iname "riched20.dll" -exec ls -l {} \; | awk '{print "riched20 di Office:", $5, $9, $10, $11, $12, $13}')
echo "RISULTATO $WIN: installazione uscita $esito"
[ -f "$O/WINWORD.EXE" ] || { spegni; exit 1; }
spegni; sicurezza; entro 90 wine net start ClickToRunSvc 2>/dev/null | tr -d '\r' | tail -3
for f in "$T"/Appv*64.dll "$T"/C2R64.dll; do [ -f "$f" ] && [ ! -e "$O/$(basename "$f")" ] && cp "$f" "$O/"; done
printf '{\\rtf1\\ansi Prova di HackMate: documento nostro.\\par Seconda riga.}' > "$C/prova.rtf"; printf 'nome;numero\nuno;1\ndue;2\n' > "$C/prova.csv"
TRACCIATO=
apri() { # nome programma [documento]; ATTESE = secondi, e dopo ogni attesa oltre i 90 si misura di nuovo
  local n=$1 e=$2 s t=0; shift 2; echo "== avvio $n"
  if [ "$e" = notepad ]; then wine notepad.exe "$@" > "$R/$n.log" 2>&1 < /dev/null &
  else wine "C:\\Program Files\\Microsoft Office\\root\\Office16\\$e.EXE" "$@" > "$R/$n.log" 2>&1 < /dev/null & fi; local pid=$!
  for s in ${ATTESE:-20 25 45}; do
    sleep $s; t=$((t + s)); echo "-- dopo $t s: $(kill -0 $pid 2>/dev/null && echo acceso || echo chiuso)"; finestre; [ $t -lt 90 ] && [ "$e" != notepad ] || misura "$n-$t"; done
  processi | grep -i -E 'office16|clicktorun' | cut -c1-120
  kill -0 $pid 2>/dev/null && echo "AVVIO $n: acceso dopo $t s" || { wait $pid; echo "AVVIO $n: chiuso, uscita $?"; }
  riassunto wine "$R/$n.log" 25; pkill -9 -f "$e.EXE"; pkill -9 -f "$e.exe"; sleep 3
}
echo "== caratteri"; F="$C/Program Files/Microsoft Office/root/vfs/Fonts/private"; K='HKLM\Software\Microsoft\Windows NT\CurrentVersion\Fonts'
wine reg query "$K" 2>/dev/null | tr -d '\r' > "$R/caratteri.txt"; echo "nel registro $(grep -c REG_SZ "$R/caratteri.txt"), di Office $(ls "$F" 2>/dev/null | wc -l)"
grep -iE 'tahoma|segoe|aptos|calibri|arial' "$R/caratteri.txt" | sed 's/REG_SZ//' | cut -c1-150 | head -20; ls "$F" 2>/dev/null | grep -iE '^(tahoma|segoe|segui|aptos|calibri|arial)' | tr '\n' ' ' | cut -c1-900; echo
# Il controllo: testo disegnato con GDI. Se la misura non lo legge, a sbagliare è la misura
printf 'CONTROLLO HackMate documento di prova\r\nuno due tre\r\n' > "$C/controllo.txt"
ATTESE=20 apri controllo notepad 'C:\controllo.txt'
WINEDEBUG=err+all,fixme+all,warn+d2d,warn+dwrite,warn+dxgi,warn+d3d11,+dxgi ATTESE='20 25 45 120' apri word-documento WINWORD 'C:\prova.rtf'
riassunto disegno "$R/word-documento.log"
# I caratteri che Office installa per sé, detti anche a DirectWrite: restano dove li ha messi Office
{ printf 'REGEDIT4\n\n[HKEY_LOCAL_MACHINE\\Software\\Microsoft\\Windows NT\\CurrentVersion\\Fonts]\n'
  ls "$F" 2>/dev/null | grep -iE '^(tahoma|segoe|segui|aptos|calibri|cambria|arial|times|cour|consola|verdana|wingding|symbol|webding)[^.]*\.tt[fc]$' | while read -r x; do
    printf '"HML %s (TrueType)"="C:\\\\Program Files\\\\Microsoft Office\\\\root\\\\vfs\\\\Fonts\\\\private\\\\%s"\n' "$x" "$x"; done; } > "$W/caratteri.reg"
echo "caratteri di Office aggiunti: $(grep -c '^"HML' "$W/caratteri.reg")"; sed -n 4p "$W/caratteri.reg"; passo caratteri 120 wine regedit /S "Z:$W/caratteri.reg"; spegni
sicurezza; entro 90 wine net start ClickToRunSvc > /dev/null 2>&1
apri word-caratteri WINWORD 'C:\prova.rtf'
# Con la composizione di Office affidata alla scheda grafica
wine reg add 'HKCU\Software\Microsoft\Office\16.0\Common\Graphics' /v DisableHardwareAcceleration /t REG_DWORD /d 0 /f > /dev/null 2>&1
WINEDEBUG=err+all,fixme+all,warn+d2d,warn+dwrite,warn+dxgi,warn+d3d11,+dxgi apri word-scheda WINWORD 'C:\prova.rtf'; riassunto disegno "$R/word-scheda.log"
wine reg add 'HKCU\Software\Microsoft\Office\16.0\Common\Graphics' /v DisableHardwareAcceleration /t REG_DWORD /d 1 /f > /dev/null 2>&1
apri excel-documento EXCEL 'C:\prova.csv'; apri powerpoint POWERPNT
riassunto office "$C/users" "$C/windows/temp" | tail -40; spegni
