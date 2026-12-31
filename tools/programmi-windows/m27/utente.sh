#!/bin/bash
# In macOS 27, come l'utente della scrivania: l'app usata con «open» al posto del doppio clic, nell'ordine d'importanza.
# Qui dentro lo schermo non si fotografa: la riga «VEDI n colore nome» chiede a fuori.py di contare i colori dal simulatore.
W=/Users/Shared/hml-programmi R=$W/registri; P=$R/prova; mkdir -p "$P"; T=$(mktemp -d); APP="/Applications/Programmi Windows.app"
B="$HOME/Library/Application Support/Programmi Windows"; D=$P/diario.txt; : > "$D"; NV=0
AV="/Applications/Programmi Windows"   # dove l'app mette le icone: come Posti.avviatori
if [ -e "$AV" ] || [ -L "$AV" ]; then [ -d "$AV" ] && [ ! -L "$AV" ] && [ -O "$AV" ] && [ -w "$AV" ] && [ -x "$AV" ] || AV="$HOME/Applications/Programmi Windows"
elif ! { [ -w /Applications ] && [ -x /Applications ]; }; then AV="$HOME/Applications/Programmi Windows"; fi
PP="$B/Programmi/drive_c/Program Files/Prova Programma"
g() { "$W/guarda" "$@"; }
aspetta() { local t=$1 i=0; shift; while ! "$@" > /dev/null 2>&1; do sleep 1; i=$((i + 1)); [ $i -lt "$t" ] || return 1; done; }
prova() { local n=$1 t; shift; t=$(date +%s); if "$@"; then echo "ok $n, $(($(date +%s) - t)) s"; else echo "NO $n, $(($(date +%s) - t)) s"; guaio; fi; }
guaio() { tail -8 "$D" | sed 's/^/  diario /'; g elenco x | sort | uniq -c | sed 's/^/  finestra /'
  ps -axo pid,etime,args | grep -iE '\.exe|wineserver|avvia|Programmi Windows' | grep -vE 'grep|hml-programmi' | cut -c1-170 | head -12 | sed 's/^/  processo /'; }
segna() { SEGNO=$(wc -l < "$D" | tr -d ' '); }
dopo() { tail -n +$((SEGNO + 1)) "$D" | grep -qE -- "$1"; }
rispondi() { printf '%s\n' "$@" > "$P/risposte.txt"; }
comando() { echo "$*" > "$P/comando.txt"; }
vedi() { NV=$((NV + 1)); echo "VEDI $NV $1 $2"; sleep 30; echo "BASTA $NV"; sleep 4; }     # colore nome
app() { open "$APP"; aspetta 180 grep -q 'app pronta' "$D"; }
chiudi_app() { pkill -f 'MacOS/Programmi Windows'; aspetta 20 eval '! pgrep -f "MacOS/Programmi Windows"'; }
spegni() { for a in Programmi Giochi; do [ ! -d "$B/$a" ] || WINEPREFIX="$B/$a" "$APP/Contents/Resources/motore/bin/wineserver" -k; done; pkill -f 'Contents/MacOS/avvia'; sleep 4; }
installa() { rispondi "ambiente=$2"; segna; open "$HOME/Downloads/$1"; aspetta 900 dopo "finito $1" && [ -d "$AV/$3.app" ]; }
avviato() { [ "$(cat "$1" 2>/dev/null | wc -l)" -gt "$2" ]; }
apri() { # nome colore cartella-del-programma
  local f="$3/avvii.txt" n; n=$(cat "$f" 2>/dev/null | wc -l); open "$AV/$1.app"; aspetta 240 avviato "$f" "$n"; local e=$?; sleep 6; [ $e = 0 ] && vedi "$2" "$1"; return $e; }

echo "immagine .dmg: $(hdiutil attach -nobrowse -mountpoint "$T/dmg" "$W"/*.dmg 2>&1 | tail -1 | cut -c1-150)"; hdiutil detach -quiet "$T/dmg" 2>/dev/null
if ditto -x -k "$W"/*.zip /Applications; then echo "ok app aperta dal file .zip"
elif hdiutil attach -quiet -nobrowse -mountpoint "$T/dmg" "$W"/*.dmg; then echo "ok immagine aperta"; ditto "$T/dmg/Programmi Windows.app" "$APP"; hdiutil detach -quiet "$T/dmg"
else echo "NO immagine .dmg non aperta: si usa la copia dell'app"; tar xzf "$W/app.tgz" -C /Applications; fi
prova "firma intera in Applicazioni" codesign --verify --strict "$APP"; du -sm "$APP" | cut -f1 | sed 's/^/MB dell app: /'
mkdir -p "$HOME/Downloads" "$HOME/Documents"; cp "$W"/nostri/Installa*.exe "$W"/nostri/*.msi "$HOME/Downloads/"
launchctl setenv HML_PROVA "$P"
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP"; sleep 5
echo "exe: $(g predefinita exe); msi: $(g predefinita msi); docx: $(g predefinita docx)"; DOCX=$(g predefinita docx)
# solo se il pacchetto porta i componenti (licenze_microsoft=AGREE): al posto delle prove di sempre
if [ -d "$W/componenti" ]; then
  C=$W/componenti; launchctl unsetenv HML_PROVA; echo "== componenti"
  (cd "$R" && HML_LICENZE_MICROSOFT=AGREE PW_CACHE="$C/cache" bash "$C/prove/prova.sh" - "$C/programmi" "$C/script")
  echo "== riconoscimento automatico"
  (cd "$R" && HML_LICENZE_MICROSOFT=AGREE PW_CACHE="$C/cache" bash "$C/prove/automatica.sh" - "$C/programmi")
  df -g / | tail -1; echo "== finito"; exit 0
fi
vedi niente "scrivania vuota"

echo "== 1 apertura"; prova "l'app si apre" app; sleep 5; prova "e mostra la sua finestra" test "$(g finestre "Programmi Windows")" -ge 1
g elenco x | sort | uniq -c | sed 's/^/  finestra /'
disposta() { segna; comando "foto $R/$1.png"; aspetta 20 dopo 'disposizione giusta'; }
prova "finestra vuota in ordine" disposta vuota
echo "== 2 ambienti e installazioni"
prova "Programmi creato e .exe installato" installa "Installa Prova Programma.exe" Programmi "Prova Programma"
prova "Giochi creato e .exe installato" installa "Installa Prova Gioco.exe" Giochi "Prova Gioco"
prova ".msi installato" installa "Prova Pacchetto.msi" Programmi "Prova Pacchetto"
prova "le icone sono in Applicazioni, accanto all'app, e niente in ~/Applications" test -d "$AV" -a -d "$APP/Contents" -a ! -e "$HOME/Applications/Programmi Windows"
LSR=/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister
prova "macOS le conosce come applicazioni" eval '[ "$("$LSR" -dump | grep -c "path:.*$AV/Prova .*[.]app")" -ge 3 ]'
if aspetta 60 eval 'mdfind -onlyin "$AV" "kMDItemContentType == com.apple.application-bundle" | grep -q "Prova Programma.app"'; then echo "Spotlight: le trova ($(mdfind -onlyin "$AV" "kMDItemContentType == com.apple.application-bundle" | wc -l | tr -d ' '))"; else echo "Spotlight: non le trova; $(mdutil -s / 2>&1 | tail -1 | tr -d '\t')"; fi
ls "$AV" | sed 's/^/  icona /'; du -sm "$B/Programmi" "$B/Giochi" | sed "s|$B/|MB |"; df -g / | tail -1
prova "finestra con i programmi in ordine" disposta con-programmi
echo "== 3 avviatori ad app chiusa"
chiudi_app; spegni; prova "l'app è chiusa" test -z "$(pgrep -f 'MacOS/Programmi Windows')"
prova "Prova Programma" apri "Prova Programma" ff00ff "$PP"; pkill -f 'Prova Programma.programma.exe'; sleep 5
prova "Prova Gioco" apri "Prova Gioco" 0000ff "$B/Giochi/drive_c/Program Files/Prova Gioco"; pkill -f 'Prova Gioco.programma.exe'; sleep 5
prova "Prova Pacchetto, 32 bit" apri "Prova Pacchetto" ffff00 "$B/Programmi/drive_c/Program Files (x86)/Prova Pacchetto"; pkill -f 'Prova Pacchetto.programma.exe'; sleep 5
tail -qn 1 "$PP/avvii.txt" "$B/Giochi/drive_c/Program Files/Prova Gioco/avvii.txt" | tr -d '\r'
if [ ! -f "$W/breve" ]; then     # il controllo breve salta documenti e «Ripara»
echo "== 4 documento con Apri con"
mkdir -p "$HOME/Documents/Cartella d'è prova"; X="$HOME/Documents/Cartella d'è prova/Perché no.docx"; printf mio > "$X"
prova "Apri con propone il programma" eval 'g apri-con docx | grep -q "Prova Programma.app"'
open -a "$AV/Prova Programma.app" "$X"; prova "il documento arriva al programma" aspetta 120 grep -q "Perché no.docx.*ultimo argomento trovato" "$PP/avvii.txt"
prova "il predefinito dei .docx non cambia" test "$(g predefinita docx)" = "$DOCX"; vedi ff00ff "documento aperto"
echo "== 5 Ripara"
spegni; : > "$B/Programmi/system.reg"; rm -f "$B/Programmi/drive_c/windows/system32/user32.dll"; mv "$AV/Prova Programma.app" "$T/"; : > "$D"
prova "l'app si riapre" app; rispondi "ripara=Ripara" "forza=Chiudi di forza"; segna; comando "ripara Programmi"
prova "Ripara riesce" eval "aspetta 900 dopo 'elenco Programmi|guaio Programmi'; dopo 'riparato Programmi'"
prova "registro rimesso dalla copia" dopo 'registro rimesso'; prova "l'icona buttata è tornata" test -d "$AV/Prova Programma.app"
prova "dopo Ripara si apre" apri "Prova Programma" ff00ff "$PP"
fi
echo "== 6 come appena scaricata"      # con il segno di macOS per i file presi da Internet. Se compare un avviso non si preme niente
chiudi_app; spegni; xattr -w com.apple.quarantine "0083;$(printf %x "$(date +%s)");Safari;" "$APP"; : > "$D"; open "$APP" 2>&1 | head -3
if aspetta 60 grep -q 'app pronta' "$D"; then echo "si apre senza avvisi"; else echo "non si apre da sola"; fi; g elenco x | sort | uniq -c | sed 's/^/  finestra /'
cp "$B"/Registri/*.log "$R/" 2>/dev/null; chiudi_app; spegni; launchctl unsetenv HML_PROVA; echo "== finito"
