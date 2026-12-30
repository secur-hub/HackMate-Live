#!/bin/bash
# Su un Mac Intel: i programmi freeware più comuni nell'app «Programmi Windows», installati e aperti come farebbe una persona.
#   prova.sh GIRO IMMAGINE.dmg NOSTRI ELENCO [id...]
#     GIRO     senza: nessun componente di Microsoft (l'app risponde «Non ora» e non deve scaricare niente)
#              con:   l'app installa da sola i componenti che un programma chiede (serve HML_LICENZE_MICROSOFT=AGREE)
#     NOSTRI   finestre.exe e file-prova/ (fatti sul computer Linux);  ELENCO  elenco.tsv con versioni e impronte fissate
# Per ogni programma: lo scarica dal sito ufficiale (impronta controllata), lo installa con «open» come il doppio clic
# (le risposte di prova dell'app gli passano i parametri per installare senza domande), lo apre dalla sua icona,
# guarda il titolo della finestra e le parole dei controlli (finestre.exe, da dentro Wine), fa un'azione semplice.
# Gli installatori restano in una cartella temporanea di questa macchina: nei registri va solo testo. Le foto dello
# schermo vanno in ./foto e si caricano solo cifrate.
set -uo pipefail
G=$1 DMG=$2; [ "$DMG" = - ] || DMG=$(cd "$(dirname "$2")" && pwd)/$(basename "$2"); N=$(cd "$3" && pwd); L=$(cd "$(dirname "$4")" && pwd)/$(basename "$4"); shift 4; SOLO=" $* "
Q=$(cd "$(dirname "$0")" && pwd); C=$(cd "$Q/../componenti" && pwd)
case $G in senza) ;; con) [ "${HML_LICENZE_MICROSOFT:-}" = AGREE ] || { echo "Il giro «con» vuole HML_LICENZE_MICROSOFT=AGREE."; exit 2; } ;; *) echo "giro: senza | con"; exit 2 ;; esac
R=$PWD/registri; P=$R/prova; mkdir -p "$P" foto; D=$P/diario.txt; : > "$D"; E=$R/esiti.txt; : > "$E"; RIS=$R/risultati.tsv; T=$(mktemp -d)
APP="/Applications/Programmi Windows.app"; MO="$APP/Contents/Resources/motore"; WINE=$MO/bin/wine
B="$HOME/Library/Application Support/Programmi Windows"; PFX=$B/Programmi
AV="/Applications/Programmi Windows"   # dove l'app mette le icone: come Posti.avviatori
if [ -e "$AV" ] || [ -L "$AV" ]; then [ -d "$AV" ] && [ ! -L "$AV" ] && [ -O "$AV" ] && [ -w "$AV" ] && [ -x "$AV" ] || AV="$HOME/Applications/Programmi Windows"
elif ! { [ -w /Applications ] && [ -x /Applications ]; }; then AV="$HOME/Applications/Programmi Windows"; fi
CACHE=$T/cache-componenti; mkdir -p "$CACHE" "$T/scaricati" "$HOME/Downloads" "$HOME/Desktop/portatili" "$HOME/Documents"
ok() { echo "ok   $1" | tee -a "$E"; }
no() { echo "NO   $1" | tee -a "$E"; }
aspetta() { local t=$1 i=0; shift; while ! "$@" > /dev/null 2>&1; do sleep 1; i=$((i + 1)); [ $i -lt "$t" ] || return 1; done; }
entro() { perl -e 'alarm shift; exec @ARGV or exit 127' "$@"; }   # macOS non ha timeout
segna() { SEGNO=$(wc -l < "$D" | tr -d ' '); }
dopo() { tail -n +$((SEGNO + 1)) "$D" | grep -E -- "$1" > /dev/null; }
win() { echo "Z:$1" | tr / '\\'; }
vino() { WINEPREFIX="$PFX" WINEMSYNC=1 WINEDLLOVERRIDES="winemenubuilder.exe=d" WINEDEBUG=fixme-all WINEDLLPATH_FIRST="$MO/lib/wine-wined3d" "$WINE" "$@"; }
finestre() { entro 60 env WINEPREFIX="$PFX" WINEMSYNC=1 WINEDEBUG=-all "$WINE" "$N/finestre.exe" 2>/dev/null | tr -d '\r' | grep -v '|finestre.exe|'; }
spegni() { [ ! -d "$PFX" ] || WINEPREFIX="$PFX" "$MO/bin/wineserver" -k 2>/dev/null; pkill -f 'Contents/MacOS/avvia' 2>/dev/null; sleep 3; }
if [ $G = senza ]; then BASE=("licenza=Non ora" "avviatore=Chiudi" "guaio=OK"); else BASE=("licenza=Accetto" "licenza.casella=1" "avviatore=Chiudi" "guaio=OK"); fi
rispondi() { printf '%s\n' "${BASE[@]}" "$@" > "$P/risposte.txt"; }
fine() {
  spegni; pkill -f 'MacOS/Programmi Windows' 2>/dev/null
  launchctl unsetenv HML_PROVA; launchctl unsetenv HML_COMPONENTI; launchctl unsetenv PW_CACHE
  echo "== giro $G: esiti"; cat "$E"
  { echo "### Programmi freeware, giro «${G}» ($(sw_vers -productVersion))"; echo
    echo "| programma | versione | bit | installato | si apre | azione | componenti chiesti | note |"; echo "|---|---|---|---|---|---|---|---|"
    awk -F'\t' 'NR>1 {printf "| %s | %s | %s | %s | %s | %s | %s | %s |\n", $2, $3, $4, $6, $8, $10, $11, $12}' "$RIS"; echo; echo '```'; cat "$E"; echo '```'; } >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
  find "$R" -type f -exec env LC_ALL=C sed -i '' "s|$HOME|~|g" {} + 2>/dev/null
  if bash "$Q/../componenti/controlla.sh" registri "$R"; then ok "nei registri solo testo"; else no "nei registri c'è un file che non è testo"; fi
  ! grep -q '^NO' "$E"; exit $?; }
trap fine EXIT

sw_vers | tr '\n' ' '; sysctl -n machdep.cpu.brand_string hw.ncpu | tr '\n' ' '; echo
if [ "$DMG" != - ]; then hdiutil attach -quiet -nobrowse -mountpoint "$T/dmg" "$DMG" && ditto "$T/dmg/Programmi Windows.app" "$APP" && hdiutil detach -quiet "$T/dmg" || exit 1; fi
cat "$MO/versione.txt"
[ -f "$APP/Contents/Resources/componenti/catalogo.json" ] || { no "l'app non ha il catalogo dei componenti"; exit 1; }
# il catalogo vero dell'app; nel giro «senza» la risposta è sempre «Non ora», e la cache deve restare vuota
launchctl setenv HML_PROVA "$P"; launchctl setenv HML_COMPONENTI "$APP/Contents/Resources/componenti"; launchctl setenv PW_CACHE "$CACHE"
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP"; sleep 3
cp -R "$N/file-prova" "$HOME/Documents/"; F=$(win "$HOME/Documents/file-prova")
printf 'id\tnome\tversione\tbit\tscaricato\tinstallato\ts_installazione\tsi_apre\ts_apertura\tazione\tcomponenti\tnote\n' > "$RIS"

echo "== ambiente Programmi, creato dall'app"
cp "$N/finestre.exe" "$HOME/Desktop/finestre.exe"; rispondi "ambiente=Programmi"; segna; t=$(date +%s); open "$HOME/Desktop/finestre.exe"
if aspetta 900 dopo 'finito finestre.exe'; then ok "ambiente creato e primo programma aperto in $(( $(date +%s) - t )) s"; else no "ambiente non creato"; tail -20 "$D"; exit 1; fi
rm -f "$HOME/Desktop/finestre.exe"

# trova il programma installato: prima in drive_c, poi nella cartella dei portatili; stampa il percorso del Mac
trova() { local d l=("$PFX/drive_c/Program Files" "$PFX/drive_c/Program Files (x86)" "$PFX/drive_c/users" "$PFX/drive_c" "$HOME/Desktop/portatili/$1"); [ -z "${3:-}" ] || l=("$HOME/Desktop/portatili/$1"); for d in "${l[@]}"; do
    [ -d "$d" ] || continue; find "$d" -type f -iname "$2" 2>/dev/null | grep -viE 'uninst|/windows/|\.tmp/|/temp/' | awk '{print length, $0}' | sort -n | cut -d' ' -f2- | head -1 | grep . && return 0; done; return 1; }
winc() { case $1 in "$PFX/drive_c/"*) local r=${1#"$PFX/drive_c/"}; echo "C:\\$(echo "$r" | tr / '\\')" ;; *) win "$1" ;; esac; }
# aspetta una finestra con il titolo (o il programma) giusto; stampa la riga di finestre.exe
# le finestre d'errore (debugger di Wine, «manca .NET», «Errors») non contano come programma aperto
errore() { grep -qiE -- '^(winedbg|conhost)\.exe$' <<< "$2" || grep -qiE -- 'error|errore' <<< "$3" || grep -qiE -- 'must install|serious problem|cannot continue|is not installed|non può' <<< "$5"; }
titolo() { local re=$1 pid pr ti di pa; while IFS='|' read -r pid pr ti di pa; do errore "$pid" "$pr" "$ti" "$di" "$pa" && continue; grep -qiE -- "$re" <<< "$pr|$ti" && { echo "$pid|$pr|$ti|$di|$pa"; return 0; }; done; return 1; }
finestra() { local re=$1 t=$2 i=0 w; while [ $i -lt "$t" ]; do w=$(finestre | titolo "$re")
    [ -n "$w" ] && { echo "$w"; return 0; }; sleep 5; i=$((i + 5))
    # nel giro «con» l'app può star installando un componente: allora si aspetta di più
    if [ $i -ge "$t" ] && [ -z "${ESTESO:-}" ] && dopo 'componente .* comincio|consenso già dato|risposta licenza: Accetto'; then ESTESO=1; t=$((t + 1500)); echo "  (componente in installazione: aspetto ancora)" >&2; fi
  done; return 1; }

while IFS=$'\t' read -r -u 3 id nome bit tipo fonte ver url sha arg exe fin azione controllo note; do
  case $id in ''|'#'*) continue ;; esac
  [ "$SOLO" = "  " ] || case "$SOLO" in *" $id "*) ;; *) continue ;; esac
  echo; echo "== $nome $ver ($bit bit, $tipo)"; X=$R/$id; mkdir -p "$X"; O=$T/uscite/$id; mkdir -p "$O"; touch "$T/segno"; ESTESO=
  INIZIO=$(wc -l < "$D" | tr -d ' '); sc=no ins=no ti=- ap=- ta=- az=- comp=- nota=""
  riga() { printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$id" "$nome" "$ver" "$bit" "$sc" "$ins" "$ti" "$ap" "$ta" "$az" "$comp" "${nota:--}" >> "$RIS"; }
  if [ "$sha" = - ] || [ "$url" = - ]; then nota="senza impronta fissata: non provato"; riga; no "$id: senza impronta"; continue; fi
  f=$(basename "$url" | sed 's/%20/ /g'); s=$T/scaricati/$f
  if ! curl -fsSL --retry 4 -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64)" -o "$s" "$url" || [ "$(shasum -a 256 "$s" | cut -c1-64)" != "$sha" ]; then
    nota="non scaricato o impronta diversa"; riga; no "$id: scaricamento"; rm -f "$s"; continue; fi
  sc=si
  # dove va il file e che cosa si apre con «open»
  apri=""; inst=""
  case $tipo in
    exe|msi) cp "$s" "$HOME/Downloads/$f"; inst="$HOME/Downloads/$f" ;;
    zipexe:*) mkdir -p "$HOME/Downloads/$id"; unzip -qo "$s" -d "$HOME/Downloads/$id"; inst=$(find "$HOME/Downloads/$id" -type f | grep -E "${tipo#zipexe:}" | head -1) ;;
    zip) mkdir -p "$HOME/Desktop/portatili/$id"; unzip -qo "$s" -d "$HOME/Desktop/portatili/$id"; apri=$(trova "$id" "$exe" portatile) ;;
    file) mkdir -p "$HOME/Desktop/portatili/$id"; cp "$s" "$HOME/Desktop/portatili/$id/$f"; apri="$HOME/Desktop/portatili/$id/$f" ;;
  esac
  rm -f "$s"
  prima=$(ls "$AV" 2>/dev/null)
  if [ -n "$inst" ]; then
    pronto=""; n=$(basename "$inst"); rispondi "ambiente=Programmi" "argomenti=$([ "$arg" = - ] || echo "$arg")"; segna; t=$(date +%s); open "$inst"; fatto=no
    for _ in $(seq 1 180); do    # al massimo 30 minuti
      sleep 10; dopo "finito $n in" && { fatto=si; break; }
      # programma e icone ci sono da due minuti, ma l'app aspetta ancora: l'installatore ha lasciato processi aperti
      if [ -z "${pronto:-}" ] && [ -n "$(comm -13 <(echo "$prima") <(ls "$AV" 2>/dev/null))" ] && [ -n "$(trova "$id" "$exe")" ]; then pronto=$(date +%s); fi
      if [ -n "${pronto:-}" ] && [ $(( $(date +%s) - pronto )) -ge 120 ]; then
        entro 60 env WINEPREFIX="$PFX" WINEDEBUG=-all "$WINE" tasklist 2>/dev/null | tr -d '\r' > "$X/processi-rimasti.txt"
        r=$(awk 'NR>3 {print $1}' "$X/processi-rimasti.txt" | grep -viE '^(services|winedevice|plugplay|svchost|rpcss|explorer|tasklist|conhost|start|lsass)\.exe$' | sort -u | tr '\n' ' ')
        echo "  programma e icone pronti da 2 minuti, l'app aspetta ancora: processi rimasti ${r:-solo quelli di Wine}"; nota+="l'installatore lascia aperti: ${r:-processi di Wine (explorer)}; "; fatto=processi; spegni; aspetta 60 dopo "finito $n in"; break; fi
      # alcuni installatori aprono il programma alla fine: lo si chiude, altrimenti l'installazione non finisce mai
      w=$(finestre | awk -F'|' -v e="$exe" 'tolower($2) == tolower(e) {print $1}' | head -1); [ -z "$w" ] || { echo "  l'installatore ha aperto il programma: lo chiudo"; nota+="aperto dall'installatore; "; vino taskkill /F /PID "$w" > /dev/null 2>&1; }
    done
    ti=$(( $(date +%s) - t )); cod=$(tail -n +$((SEGNO + 1)) "$D" | grep "finito $n in" | tail -1 | sed 's/.*codice //')
    [ $fatto != no ] || { nota+="installazione non finita in 30 minuti; "; finestre | sed 's/^/  aperta: /' | tee "$X/finestre-installazione.txt"; spegni; }
    sleep 3; nuove=$(comm -13 <(echo "$prima") <(ls "$AV" 2>/dev/null) | sed 's/\.app$//' | tr '\n' ';')
    pe=$(trova "$id" "$exe")
    if [ -z "$pe" ] && [ -n "$nuove" ] && [ -f "$PFX/programmi.json" ]; then   # il .exe ha un altro nome: lo dice l'elenco dell'app
      w=$(python3 -I -c 'import json,sys; l=json.load(open(sys.argv[1])); l=l if isinstance(l,list) else l.get("programmi",[]); n=[p.get("programma","") for p in l if p.get("nome","") in sys.argv[2].split(";")]; print(n[0] if n else "")' "$PFX/programmi.json" "$nuove" 2>/dev/null)
      [ -z "$w" ] || { pe="$PFX/drive_c/$(echo "${w#?:\\}" | tr '\\' /)"; [ -f "$pe" ] && nota+="il programma è $(basename "$pe"); " || pe=""; }
    fi
    if [ -n "$pe" ]; then ins="si (codice ${cod:-?})"; ok "$id installato in $ti s, icone: ${nuove:-nessuna}"; else ins="no (codice ${cod:-?})"; no "$id non installato (codice ${cod:-?})"; fi
    [ -n "$nuove" ] || nota+="nessuna icona; "
  else pe=$apri; ti=0; if [ -n "$pe" ]; then ins="portatile"; ok "$id: portatile pronto"; else ins=no; no "$id: nello zip non c'è $exe"; fi; nuove=""; fi
  echo "  programma: ${pe#"$HOME"/}"; echo "  icone nuove: ${nuove:--}"

  # aprirlo: dall'icona se c'è, altrimenti il file con «open» (l'app lo apre senza installarlo)
  if [ -n "$pe" ] && [ "$fin" != - ]; then
    # l'icona del programma: la più corta fra quelle giuste, senza le varianti (ripristino, modalità sicura, anonima...)
    ic=$(echo "$nuove" | tr ';' '\n' | grep . | grep -viE 'reset|troubleshoot|anonim|private|safe|skinned|\(Programmi\)' | awk '{print length, $0}' | sort -n | cut -d' ' -f2- > "$T/icone"; grep -iE -- "$fin" "$T/icone" | head -1)
    [ -n "$ic" ] || ic=$(head -1 "$T/icone"); [ -n "$ic" ] || ic=$(echo "$nuove" | tr ';' '\n' | grep . | head -1)
    rispondi "ambiente=Programmi"; segna; t=$(date +%s)
    if [ -n "$ic" ]; then echo "  apro l'icona «${ic}»"; open "$AV/$ic.app"; else echo "  apro il file"; open "$pe"; fi
    if w=$(finestra "$fin" 240); then ta=$(( $(date +%s) - t )); ap="si"; ok "$id si apre in $ta s: $(echo "$w" | cut -d'|' -f2-4)"; nota+="finestra «$(echo "$w" | cut -d'|' -f3)»; "
      echo "$w" | cut -d'|' -f5 | sed 's/^/  parole: /'
    else ap=no; ta=$(( $(date +%s) - t )); no "$id non si apre in $ta s"
      if entro 60 env WINEPREFIX="$PFX" WINEDEBUG=-all "$WINE" tasklist 2>/dev/null | tr -d '\r' | grep -i -- "${exe//\*/}" > /dev/null; then ap="solo processo"; nota+="acceso, ma senza finestre visibili; "; fi; fi
    sleep 5; finestre > "$X/finestre.txt"; sed 's/^/  aperta: /' "$X/finestre.txt" | head -8
    screencapture -x "foto/$G-$id.png" 2>/dev/null || true
  fi

  # l'azione semplice, con il Wine dell'app nello stesso ambiente
  if [ -n "$pe" ] && [ "$azione" != - ]; then
    spegni   # da zero: senza la finestra aperta prima (Notepad++ e LibreOffice passerebbero il lavoro a quella)
    a=$(E="$(winc "$pe")" FF="$F" OO="$(win "$O")" perl -pe 's/\{E\}/$ENV{E}/g; s/\{F\}/$ENV{FF}/g; s/\{O\}/$ENV{OO}/g' <<< "$azione")
    eval "set -- $a"; echo "  azione: $*" > "$X/azione.txt"
    case $controllo in
      esiste:*) entro 300 env WINEPREFIX="$PFX" WINEMSYNC=1 WINEDLLOVERRIDES="winemenubuilder.exe=d" WINEDEBUG=fixme-all WINEDLLPATH_FIRST="$MO/lib/wine-wined3d" "$WINE" "$@" >> "$X/azione.txt" 2>&1 < /dev/null
                aspetta 20 test -s "$O/${controllo#esiste:}" && az=si || az=no ;;
      stampa:*) entro 120 env WINEPREFIX="$PFX" WINEMSYNC=1 WINEDLLOVERRIDES="winemenubuilder.exe=d" WINEDEBUG=fixme-all WINEDLLPATH_FIRST="$MO/lib/wine-wined3d" "$WINE" "$@" >> "$X/azione.txt" 2>&1 < /dev/null
                tr -d '\r' < "$X/azione.txt" | grep -E -- "${controllo#stampa:}" > /dev/null && az=si || az=no ;;
      finestra:*) vino "$@" >> "$X/azione.txt" 2>&1 < /dev/null & w=$(finestra "${controllo#finestra:}" 90) && { az=si; nota+="con il file: «$(echo "$w" | cut -d'|' -f3)»; "; } || az=no ;;
    esac
    if [ $az = si ]; then ok "$id azione: ${controllo}"; else no "$id azione: ${controllo}"; tr -d '\r' < "$X/azione.txt" | tail -5 | sed 's/^/  /'; fi
  fi

  # che cosa ha chiesto e installato l'app da sola (dal diario di questo programma)
  spegni
  find "$B/Registri" -name '*.log' -newer "$T/segno" -exec cp {} "$X/" \; 2>/dev/null
  for r in "$X"/*.log; do [ -f "$r" ] || continue; mv "$r" "$X/$(basename "$r" | tr '?*"<>|: ' '-------_')"; done
  cat "$X"/*.log 2>/dev/null | tr -d '\r' | grep -hE 'err:|Unimplemented|unimplemented|not found|wine: |Call from|mscoree|exception|c0000|Unhandled|could not load|Library .* not found|\.NET' \
    | sed -E 's/^[0-9a-f]{4}:[0-9a-f]{4}://; s/0x[0-9a-f]+/0x…/g' | sort | uniq -c | sort -rn | head -12 > "$X/righe-importanti.txt"
  [ -s "$X/righe-importanti.txt" ] && { echo "  righe di Wine:"; head -6 "$X/righe-importanti.txt" | cut -c1-200 | sed 's/^/    /'; nota+="Wine: $(head -2 "$X/righe-importanti.txt" | sed -E 's/^ *[0-9]+ //' | cut -c1-110 | tr '\n\t|' '   ')"; }
  # che cosa ha riconosciuto, chiesto e installato l'app da sola: solo le righe del diario di questo programma
  comp=$(tail -n +$((INIZIO + 1)) "$D" | grep -oE 'installato da solo [^ ]+|riconosciuto .* -> [^ ]+|componente [^ ]+ in Programmi: codice [0-9]+|risposta licenza: [A-Za-z]+( [A-Za-z]+)?' | sort -u | tr '\n' ';')
  [ -n "$comp" ] || comp=nessuno; echo "  componenti (diario dell'app): $comp"
  ch=$(tail -n +$((INIZIO + 1)) "$D" | grep -oE 'chiuso .* codice -?[0-9]+' | tail -1); [ -z "$ch" ] || nota+="; avviatore: $ch"
  riga
done 3< "$L"

echo; echo "== componenti"
"$C/elenco-componenti.sh" "$PFX" > "$R/componenti-installati.txt" 2>&1 || true
tr -d ' \n' < "$R/componenti-installati.txt" | grep -oE '"id":"[^"]+","installato":true' | cut -d'"' -f4 | tr '\n' ' ' | sed 's/^/installati nell ambiente: /'; echo
if [ $G = senza ]; then
  if grep -q 'installato da solo' "$D"; then no "senza consenso l'app ha installato un componente"; else ok "senza consenso nessun componente installato"; fi
  if [ -z "$(find "$CACHE" -type f | head -1)" ]; then ok "senza consenso niente scaricato da Microsoft"; else no "senza consenso c'è qualcosa nella cache dei componenti"; fi
else
  grep -oE 'installato da solo .* per .*' "$D" | sort | uniq -c | sed 's/^/  /'
fi
du -sm "$PFX" | sed 's/^/MB dell ambiente: /'
