#!/bin/bash
# Su un Mac: quanto ci mette un programma di Windows ad aprire la finestra, con l'app di prima e con quella nuova (F40b:
# Wine tenuto pronto, preparazione all'apertura dell'app, ambienti nuovi copiati da un modello). Stessa macchina, stesso
# ambiente, stessi programmi: cambia solo l'app.
#   misura.sh PRIMA.dmg DOPO.dmg NOSTRI ELENCO [RIPETIZIONI] [PROGRAMMI]
#     NOSTRI     i programmi di prova (prove/compila.sh);  ELENCO  freeware/elenco.tsv (indirizzi e impronte fissati)
#     PROGRAMMI  id fra «prova 7zip notepadpp libreoffice sumatra» (di base i primi quattro)
# Scenari, ognuno RIPETIZIONI volte, per ogni programma (si apre dalla sua icona con «open», come il doppio clic):
#   freddo       Wine spento (wineserver chiuso) da qualche secondo, disco già letto: la prima apertura della giornata dopo una pausa
#   riapertura   chiuso il programma, si riapre dopo 15 secondi (con l'app di prima Wine si è già spento, con la nuova è pronto)
#   purge        Wine spento e la memoria dei file svuotata («purge»): come dopo un riavvio del Mac
#   app-aperta   Wine spento, si apre Programmi Windows e si aspetta che finisca di prepararsi (o 20 s), poi il programma
# Il tempo è dalla partenza di «open» alla prima finestra del programma (orologio.m): «finestra» almeno 200x150, «grande»
# almeno 600x380 (per LibreOffice la prima è il riquadro di avvio). Nei registri solo testo, niente fotografie.
set -uo pipefail
PRIMA=$(cd "$(dirname "$1")" && pwd)/$(basename "$1"); DOPO=$(cd "$(dirname "$2")" && pwd)/$(basename "$2"); N=$(cd "$3" && pwd); L=$(cd "$(dirname "$4")" && pwd)/$(basename "$4")
REP=${5:-3}; SCELTI=" ${6:-prova 7zip notepadpp libreoffice} "; Q=$(cd "$(dirname "$0")" && pwd)
R=$PWD/registri; P=$R/prova; mkdir -p "$P"; D=$P/diario.txt; : > "$D"; E=$R/esiti.txt; : > "$E"; RIS=$R/tempi.tsv; T=$(mktemp -d)
APP="/Applications/Programmi Windows.app"; W="$APP/Contents/Resources/motore/bin/wineserver"
B="$HOME/Library/Application Support/Programmi Windows"; AV="/Applications/Programmi Windows"; PFX=$B/Programmi
mkdir -p "$HOME/Downloads" "$HOME/Desktop" "$HOME/Documents"
clang -fobjc-arc -O2 -o "$T/orologio" "$Q/orologio.m" -framework Cocoa || exit 1
ok() { echo "ok   $1" | tee -a "$E"; }
no() { echo "NO   $1" | tee -a "$E"; }
aspetta() { local t=$1 i=0; shift; while ! "$@" > /dev/null 2>&1; do sleep 1; i=$((i + 1)); [ $i -lt "$t" ] || return 1; done; }
segna() { SEGNO=$(wc -l < "$D" | tr -d ' '); }
dopo() { tail -n +$((SEGNO + 1)) "$D" | grep -E -- "$1" > /dev/null; }
rispondi() { printf '%s\n' "avviatore=Chiudi" "guaio=OK" "licenza=Non ora" "$@" > "$P/risposte.txt"; }
chiudi_app() { osascript -e 'quit app "Programmi Windows"' > /dev/null 2>&1 || true; pkill -f 'MacOS/Programmi Windows' 2>/dev/null; aspetta 15 test -z "$(pgrep -f 'MacOS/Programmi Windows')" || true; }
spegni() { for a in Programmi Giochi; do [ ! -d "$B/$a" ] || { WINEPREFIX="$B/$a" "$W" -k 2>/dev/null; WINEPREFIX="$B/$a" "$W" -w 2>/dev/null; }; done; pkill -f 'Contents/MacOS/avvia' 2>/dev/null; sleep 2; }
metti_app() { # dmg: l'app in Applicazioni, al posto di quella che c'è (Wine spento prima)
  chiudi_app; spegni; rm -rf "$APP"; hdiutil attach -quiet -nobrowse -mountpoint "$T/dmg" "$1" && ditto "$T/dmg/Programmi Windows.app" "$APP" && hdiutil detach -quiet "$T/dmg" || exit 1
  /System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP"; echo "app: $1, motore $(cat "$APP/Contents/Resources/motore/versione.txt")"; }
avvio() { printf '%s\n' "$1" > "$B/impostazioni-avvio.json"; }   # impostazioni di avvio dell'app nuova (quella di prima non le legge)
riposo() { # id: aperto e chiuso il programma, quanto processore usano i processi di Wine nel minuto dopo (Wine tenuto pronto)
  local o; o=$("$T/orologio" "$(proc "$1")" 180 -- /usr/bin/open "$AV/$(nome "$1").app"); sleep 5; chiudi "$1"; sleep 5
  ps -axo pid=,time=,command= > "$T/r1"; sleep 60; ps -axo pid=,time=,command= > "$T/r2"
  echo "  riposo dopo $1${2:+ ($2)}: $(python3 -I "$Q/riposo.py" "$T/r1" "$T/r2" 60)" | tee -a "$E"; }
memoria() { ps -axo rss=,command= | grep -E 'wineserver|C:\\windows' | grep -v grep | awk '{s += $1; n++} END {printf "%d processi, %.0f MB", n, s / 1024}'; }

# programmi: id, icona (regex fra le icone nuove), finestra e processi (regex negli argomenti)
# (senza array associativi: il bash di macOS è il 3.2)
icona() { case $1 in prova) echo '^Prova Programma$' ;; 7zip) echo '7-Zip' ;; notepadpp) echo 'Notepad\+\+' ;; libreoffice) echo '^LibreOffice' ;; sumatra) echo '^SumatraPDF' ;; esac; }
proc() { case $1 in prova) echo 'Prova Programma.programma\.exe' ;; 7zip) echo '7zfm\.exe' ;; notepadpp) echo 'notepad\+\+\.exe' ;; libreoffice) echo 'soffice\.(bin|exe)' ;; sumatra) echo 'SumatraPDF\.exe' ;; esac; }
nome() { eval "printf '%s' \"\${NOME_$1:-}\""; }
chiudi() { pkill -9 -if "$(proc "$1")" 2>/dev/null; aspetta 30 test -z "$(pgrep -if "$(proc "$1")")"; aspetta 30 test -z "$(pgrep -f 'Contents/MacOS/avvia')" || pkill -f 'Contents/MacOS/avvia'; sleep 1; }
misura() { # fase id scenario ripetizione
  local o f g; o=$("$T/orologio" "$(proc "$2")" 180 -- /usr/bin/open "$AV/$(nome "$2").app"); f=$(awk '$1 == "finestra" {print $2}' <<< "$o"); g=$(awk '$1 == "grande" {print $2}' <<< "$o")
  printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$4" "${f:-niente}" "${g:--}" | tee -a "$RIS"; }
fine() {
  [ -n "${FATTO:-}" ] || no "misure interrotte prima della fine"
  chiudi_app; spegni; launchctl unsetenv HML_PROVA
  for f in "$B"/Registri/*.log; do [ ! -f "$f" ] || cp "$f" "$R/$(basename "$f" | tr '?*"<>|: ' '-------_')"; done 2>/dev/null
  python3 -I "$Q/riassunto.py" "$RIS" "$R/riassunto.md" && cat "$R/riassunto.md" >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
  { echo '```'; cat "$E"; echo '```'; } >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
  find "$R" -type f -name '*.log' -exec env LC_ALL=C sed -i '' "s|$HOME|~|g" {} + 2>/dev/null
  echo "== esiti"; cat "$E"; ! grep -q '^NO' "$E"; exit $?; }
trap fine EXIT

sw_vers | tr '\n' ' '; sysctl -n machdep.cpu.brand_string hw.ncpu hw.memsize | tr '\n' ' '; uname -m; echo
printf 'fase\tprogramma\tscenario\tripetizione\tfinestra_ms\tgrande_ms\n' > "$RIS"
launchctl setenv HML_PROVA "$P"; cp "$N/Installa Prova Programma.exe" "$HOME/Downloads/"; cp "$N/portatile.exe" "$HOME/Desktop/"

crea() { # fase: Programmi (installando Prova Programma) e Giochi (aprendo portatile.exe) creati da zero, con i tempi
  local t o
  rispondi "ambiente=Programmi"; segna; t=$(date +%s); open "$HOME/Downloads/Installa Prova Programma.exe"
  if aspetta 900 dopo 'finito Installa Prova Programma.exe'; then ok "$1: Programmi creato e Prova Programma installato in $(( $(date +%s) - t )) s"; printf '%s\tambienti\tcrea-programmi+installa\t1\t%s\t-\n' "$1" "$(( ($(date +%s) - t) * 1000 ))" >> "$RIS"
  else no "$1: Programmi non creato"; tail -15 "$D"; exit 1; fi
  rispondi "ambiente=Giochi"; segna; o=$("$T/orologio" 'portatile\.exe' 900 -- /usr/bin/open "$HOME/Desktop/portatile.exe")
  if grep -q '^finestra' <<< "$o"; then ok "$1: Giochi creato e programma aperto in $(awk '$1 == "finestra" {print $2}' <<< "$o") ms"; printf '%s\tambienti\tcrea-giochi+apri\t1\t%s\t-\n' "$1" "$(awk '$1 == "finestra" {print $2}' <<< "$o")" >> "$RIS"
  else no "$1: Giochi non creato"; tail -15 "$D"; fi
  pkill -f 'portatile\.exe'; aspetta 60 dopo 'finito portatile.exe' || true
  grep -E 'modello|wineboot --init di|copiato' "$D" | tail -4 | sed 's/^/  diario: /'; }

if [ "${7:-}" = riposo ]; then   # solo il processore a riposo, con SDL spento (base dell'app nuova) e acceso, a Wine giovane e vecchio
  metti_app "$DOPO"; open "$APP"; aspetta 60 grep -q 'app pronta' "$D"; crea dopo; NOME_prova="Prova Programma"; chiudi_app
  sdl() { spegni; WINEPREFIX="$PFX" WINEDEBUG=-all "$APP/Contents/Resources/motore/bin/wine" reg add 'HKLM\System\CurrentControlSet\Services\winebus' /v 'Enable SDL' /t REG_DWORD /d "$1" /f > /dev/null 2>&1; spegni; }
  for giro in 1 2; do for x in 0 1; do
    sdl $x; t0=$(date +%s); riposo prova "SDL $x, Wine appena acceso, giro $giro"
    sleep $((240 - ($(date +%s) - t0))); ps -axo pid=,time=,command= > "$T/r1"; sleep 60; ps -axo pid=,time=,command= > "$T/r2"
    echo "  riposo (SDL $x, Wine acceso da 4 minuti, giro $giro): $(python3 -I "$Q/riposo.py" "$T/r1" "$T/r2" 60)" | tee -a "$E"
  done; done
  FATTO=1; exit 0
fi
echo "== app di prima: ambienti da zero"
metti_app "$PRIMA"; open "$APP"; aspetta 60 grep -q 'app pronta' "$D"; crea prima
NOME_prova="Prova Programma"

echo "== programmi gratuiti, installati con l'app di prima"
while IFS=$'\t' read -r -u 3 id nome bit tipo fonte ver url sha arg exe fin azione controllo note; do
  case $id in ''|'#'*) continue ;; esac
  case "$SCELTI" in *" $id "*) ;; *) continue ;; esac
  f=$(basename "$url" | sed 's/%20/ /g')
  if ! curl -fsSL --retry 4 -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64)" -o "$HOME/Downloads/$f" "$url" || [ "$(shasum -a 256 "$HOME/Downloads/$f" | cut -c1-64)" != "$sha" ]; then no "$id: scaricamento"; continue; fi
  prima=$(ls "$AV"); rispondi "ambiente=Programmi" "argomenti=$([ "$arg" = - ] || echo "$arg")"; segna; t=$(date +%s); open "$HOME/Downloads/$f"
  aspetta 1200 dopo "finito $f in" || { echo "  $id: l'installatore non finisce, chiudo Wine"; spegni; }
  rm -f "$HOME/Downloads/$f"; nuove=$(comm -13 <(echo "$prima") <(ls "$AV") | sed 's/\.app$//')
  ic=$(echo "$nuove" | grep -E -- "$(icona "$id")" | grep -viE 'safe|reset|uninst|disinst|leggimi|readme|help' | awk '{print length, $0}' | sort -n | cut -d' ' -f2- | head -1)
  if [ -n "$ic" ]; then printf -v "NOME_$id" '%s' "$ic"; ok "$id $ver installato in $(( $(date +%s) - t )) s, icona «${ic}»"; else no "$id: nessuna icona ($(echo "$nuove" | tr '\n' ';'))"; fi
done 3< "$L"
spegni

# la prima apertura di ogni programma non si conta: LibreOffice e altri preparano il profilo dell'utente
for id in $SCELTI; do [ -n "$(nome "$id")" ] || continue; o=$("$T/orologio" "$(proc "$id")" 240 -- /usr/bin/open "$AV/$(nome "$id").app"); echo "  prima apertura di $id (non contata): $(echo "$o" | tr '\n' ' ')"; sleep 3; chiudi "$id"; done

giro() { # fase [scenari]
  local f=$1 sc=" ${2:-freddo riapertura purge app-aperta} " id r
  echo "== giro «${f}»: $(cat "$B/impostazioni-avvio.json" 2>/dev/null || echo 'impostazioni di base')"
  for r in $(seq 1 "$REP"); do for id in $SCELTI; do
    [ -n "$(nome "$id")" ] || continue
    case $sc in *" freddo "*) chiudi_app; spegni; sleep 3; misura "$f" "$id" freddo "$r"; sleep 2; chiudi "$id" ;; esac
    case $sc in *" riapertura "*) sleep 15; [ "$r$id" != "1prova" ] || echo "  Wine in attesa: $(memoria)" | tee -a "$E"; misura "$f" "$id" riapertura "$r"; sleep 2; chiudi "$id" ;; esac
    case $sc in *" purge "*) spegni; sync; sudo purge; sleep 3; misura "$f" "$id" purge "$r"; sleep 2; chiudi "$id" ;; esac
    case $sc in *" app-aperta "*) spegni; segna; open "$APP"; aspetta 60 dopo 'app pronta'; aspetta 20 dopo 'preavvio Programmi' || true; misura "$f" "$id" app-aperta "$r"; sleep 2; chiudi "$id"; chiudi_app ;; esac
  done; done; }

giro prima
echo "== app nuova, impostazioni di base"
metti_app "$DOPO"; rm -f "$B/impostazioni-avvio.json"
# un'apertura qualsiasi, non contata: se il motore fosse diverso qui l'app aggiornerebbe l'ambiente
o=$("$T/orologio" "$(proc prova)" 600 -- /usr/bin/open "$AV/Prova Programma.app"); echo "  apertura di controllo: $(echo "$o" | tr '\n' ' ')"; chiudi prova
if grep -q 'aggiornato Programmi' "$D"; then echo "  motori diversi: l'ambiente è stato aggiornato, questa apertura non si conta" | tee -a "$E"; fi
# la prima apertura dell'app nuova sistema una volta l'ambiente di prima (SDL spento in Programmi): non si conta
segna; open "$APP"; aspetta 60 dopo 'app pronta'; aspetta 120 dopo 'preavvio Programmi' || true; grep -E 'SDL|preavvio' "$D" | tail -3 | sed 's/^/  diario: /'; chiudi_app
giro dopo
echo "== Wine tenuto pronto: processore a riposo nel minuto dopo la chiusura"
for id in $SCELTI; do [ -n "$(nome "$id")" ] && riposo "$id"; done
# lo stesso con SDL acceso in Programmi (com'era prima), per vedere quanto conta
spegni; WINEPREFIX="$PFX" WINEDEBUG=-all "$APP/Contents/Resources/motore/bin/wine" reg add 'HKLM\System\CurrentControlSet\Services\winebus' /v 'Enable SDL' /t REG_DWORD /d 1 /f > /dev/null 2>&1; spegni
for id in prova libreoffice; do [ -n "$(nome "$id")" ] && riposo "$id" "SDL acceso"; done
spegni; WINEPREFIX="$PFX" WINEDEBUG=-all "$APP/Contents/Resources/motore/bin/wine" reg add 'HKLM\System\CurrentControlSet\Services\winebus' /v 'Enable SDL' /t REG_DWORD /d 0 /f > /dev/null 2>&1; spegni
echo "== app nuova, Wine tenuto pronto spento (deve andare come quella di prima)"
avvio '{"serverAcceso": 0, "preavvio": false, "modello": true}'; giro dopo-spento "freddo riapertura"; rm -f "$B/impostazioni-avvio.json"
grep -E 'server pronto|preavvio|spento' "$D" | sort | uniq -c | sort -rn | head -8 | sed 's/^/  diario: /'
n=$(cat "$B"/Registri/*.log 2>/dev/null | grep -c 'has been updated'); echo "aggiornamenti automatici di Wine (wineboot) nei registri: $n" | tee -a "$E"

echo "== app nuova: ambienti da zero (Programmi da zero e modello salvato, Giochi dal modello)"
chiudi_app; spegni; mv "$B" "$T/ambienti-prima"; mv "$AV" "$T/icone-prima"; mkdir -p "$B"; open "$APP"; aspetta 60 grep -q 'app pronta' "$D"; crea dopo
if grep -q 'ambiente Giochi copiato dal modello' "$D"; then ok "Giochi copiato dal modello"; else no "Giochi non copiato dal modello"; fi
du -sm "$B/Modello" "$B/Programmi" "$B/Giochi" 2>/dev/null | sed 's/^/  MB (senza contare la condivisione di APFS): /'
df -m "$HOME" | tail -1 | awk '{print "  spazio libero adesso: " $4 " MB"}'
FATTO=1
