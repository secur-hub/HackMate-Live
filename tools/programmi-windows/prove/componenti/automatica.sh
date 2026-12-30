#!/bin/bash
# Su un Mac Intel, dopo prova.sh: l'app riconosce da sola il componente che manca a un programma e lo installa.
#   automatica.sh IMMAGINE.dmg PROGRAMMI       (IMMAGINE «-» se l'app è già in Applicazioni)
# Si parte SOLO se HML_LICENZE_MICROSOFT=AGREE. Il consenso alla licenza lo dà la prova al posto dell'utente, con le
# risposte di prova dell'app (HML_PROVA): vale solo dentro questa macchina, che poi sparisce.
# chiede.exe importa msvbvm60.dll, che Wine non ha: l'app deve trovare «vb6run» nel catalogo vero, chiedere la licenza,
# installarlo e far ripartire il programma, che scrive «== chiede: ok» in chiede.txt.
set -uo pipefail
[ "${HML_LICENZE_MICROSOFT:-}" = AGREE ] || { echo "Senza HML_LICENZE_MICROSOFT=AGREE non si installa niente di Microsoft."; exit 2; }
DMG=$1; N=$(cd "$2" && pwd); Q=$(cd "$(dirname "$0")" && pwd)
R=$PWD/registri/automatica; P=$R/prova; mkdir -p "$P"; D=$P/diario.txt; : > "$D"; E=$PWD/registri/esiti-automatica.txt; : > "$E"; T=$(mktemp -d)
APP="/Applications/Programmi Windows.app"; B="$HOME/Library/Application Support/Programmi Windows"; X="$HOME/Desktop/chiede"
ok() { echo "ok   $1" | tee -a "$E"; }
no() { echo "NO   $1" | tee -a "$E"; }
aspetta() { local t=$1 i=0; shift; while ! "$@" > /dev/null 2>&1; do sleep 1; i=$((i + 1)); [ $i -lt "$t" ] || return 1; done; }
prova() { local n=$1; shift; if "$@"; then ok "$n"; else no "$n"; fi; }
rispondi() { printf '%s\n' "$@" > "$P/risposte.txt"; }
fine() { echo "== esiti"; cat "$E"; { echo "### riconoscimento automatico"; echo '```'; cat "$E"; echo '```'; } >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
  grep -E 'riconosciuto|licenza|installato da solo|component[ei]|guaio' "$D" | tail -40 | sed 's/^/  diario /'
  for f in "$B"/Registri/*.log "$B"/Programmi/hackmate-componenti/registri/*.log; do [ ! -f "$f" ] || cp "$f" "$R/$(basename "$f" | tr '?*"<>|:' -)"; done
  # i registri delle installazioni fatte dall'app: le righe che dicono com'è andata
  grep -ahE '^(ERRORE|FATTO)|^uscita |^fermato|^-- |err:' "$R"/*.log 2>/dev/null | tail -40 | cut -c1-300 | sed 's/^/  registro /'
  pkill -f 'MacOS/Programmi Windows' 2>/dev/null; [ ! -d "$B/Programmi" ] || WINEPREFIX="$B/Programmi" "$APP/Contents/Resources/motore/bin/wineserver" -k 2>/dev/null
  launchctl unsetenv HML_PROVA; launchctl unsetenv HML_COMPONENTI; launchctl unsetenv PW_CACHE
  find "$R" -type f -exec env LC_ALL=C sed -i '' "s|$HOME|~|g" {} +
  bash "$Q/controlla.sh" registri "$R" || no "nei registri c'e' un file che non e' testo"
  ! grep -q '^NO' "$E"; exit $?; }
trap fine EXIT

if [ "$DMG" != - ]; then
  pkill -f 'MacOS/Programmi Windows' 2>/dev/null; sleep 2
  hdiutil attach -quiet -nobrowse -mountpoint "$T/dmg" "$DMG" && ditto "$T/dmg/Programmi Windows.app" "$APP" && hdiutil detach -quiet "$T/dmg" || exit 1
fi
prova "l'app porta il catalogo vero dei componenti" test -f "$APP/Contents/Resources/componenti/catalogo.json"
# un ambiente «Programmi» nuovo, creato dall'app; il catalogo è quello vero dentro l'app
[ ! -d "$B/Programmi" ] || { WINEPREFIX="$B/Programmi" "$APP/Contents/Resources/motore/bin/wineserver" -k 2>/dev/null; rm -rf "$B/Programmi" "$B/componenti-di-microsoft.json"; }
launchctl setenv HML_PROVA "$P"; launchctl setenv HML_COMPONENTI "$APP/Contents/Resources/componenti"
[ -z "${PW_CACHE:-}" ] || launchctl setenv PW_CACHE "$PW_CACHE"   # in macOS 27 i download sono già pronti
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP"; sleep 3
mkdir -p "$HOME/Desktop"; cp "$N/chiede.exe" "$X.exe"; rm -f "$X.txt"
rispondi "ambiente=Programmi" "licenza=Accetto" "licenza.casella=1" "avviatore=Chiudi"
t=$(date +%s); open "$X.exe"
prova "msvbvm60.dll riconosciuta e portata a vb6run" aspetta 900 grep -qE 'riconosciut.*msvbvm60' "$D"
prova "chiede la licenza di Microsoft (risposta della prova: Accetto)" aspetta 120 grep -q 'risposta licenza: Accetto' "$D"
prova "vb6run installato da solo" aspetta 1500 grep -qE 'installato da solo .*vb6run' "$D"
echo "  $(( $(date +%s) - t )) s dal doppio clic"
if aspetta 180 test -s "$X.txt"; then ok "il programma e' ripartito da solo"
else no "il programma non e' ripartito da solo: lo si apre ancora una volta"; open "$X.exe"; aspetta 180 test -s "$X.txt"; fi
cat "$X.txt" 2>/dev/null
prova "e funziona con la msvbvm60 vera" grep -qs '== chiede: ok' "$X.txt"
"$APP/Contents/Resources/componenti/elenco-componenti.sh" "$B/Programmi" > "$R/elenco.txt" 2>&1
prova "elenco-componenti: vb6run installato" eval "tr -d ' \n' < '$R/elenco.txt' | grep '\"id\":\"vb6run\",\"installato\":true' > /dev/null"
