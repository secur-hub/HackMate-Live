#!/bin/bash
# Su un Mac Intel: i componenti di Windows con il Wine dell'app, provati con i nostri programmi.
#   prova.sh IMMAGINE.dmg PROGRAMMI COMPONENTI
#     IMMAGINE.dmg  l'app «Programmi Windows» («-» se è già in Applicazioni, come in macOS 27 nel simulatore);  PROGRAMMI  i programmi fatti da compila.sh;
#     COMPONENTI    tools/programmi-windows/componenti (catalogo e installa-componente.sh)
# Si parte SOLO se HML_LICENZE_MICROSOFT=AGREE: installa-componente.sh scarica i componenti dai server di Microsoft e
# accetta le loro licenze. I file scaricati restano in questa macchina e spariscono con lei: nei registri (./registri)
# va solo testo, controllato alla fine con controlla.sh.
# 1. ambiente nuovo; 2. ogni programma deve fallire (PRIMA); 3. si installano i componenti; 4. ogni programma deve riuscire (DOPO).
set -uo pipefail
[ "${HML_LICENZE_MICROSOFT:-}" = AGREE ] || { echo "Senza HML_LICENZE_MICROSOFT=AGREE non si installa niente di Microsoft."; exit 2; }
DMG=$1; [ "$DMG" = - ] || DMG=$(cd "$(dirname "$1")" && pwd)/$(basename "$1"); N=$(cd "$2" && pwd); K=$(cd "$3" && pwd); Q=$(cd "$(dirname "$0")" && pwd)
R=$PWD/registri; mkdir -p "$R/programmi" "$R/installazioni"; E=$R/esiti.txt; : > "$E"; T=$(mktemp -d)
APP="/Applications/Programmi Windows.app"; MO="$APP/Contents/Resources/motore"; WINE=$MO/bin/wine
B="$HOME/Library/Application Support/Programmi Windows"; AMB=Componenti; P="$B/$AMB"
export WINEPREFIX="$P" WINEDEBUG=-all WINEMSYNC=1 WINEDLLOVERRIDES="winemenubuilder.exe=d"
# per installa-componente.sh: il Wine dell'app, un ambiente come «Programmi», la cache dei download fuori dai registri
# PW_WINEDEBUG: gli errori di Wine (non i fixme) finiscono nel registro di ogni installazione, che è solo testo
export PW_WINE="$WINE" PW_AMBIENTE=Programmi PW_REGISTRI="$R/installazioni" PW_CACHE="${PW_CACHE:-$T/cache}" PW_WINEDEBUG="${PW_WINEDEBUG:-err+all,fixme-all}"
ok() { echo "ok   $1" | tee -a "$E"; }
no() { echo "NO   $1" | tee -a "$E"; }
fine() { echo "== esiti"; cat "$E"
  { echo "### componenti"; echo '```'; cat "$E"; echo '```'; } >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
  "$MO/bin/wineserver" -k 2>/dev/null; ! grep -q '^NO' "$E"; exit $?; }
trap fine EXIT
entro() { perl -e 'alarm shift; exec @ARGV or exit 127' "$@"; }   # entro SECONDI comando...: macOS non ha timeout
# quando un'installazione non riesce: la coda del suo registro (con i messaggi di Wine) e i registri di testo che gli
# installatori di Microsoft lasciano nella cartella temporanea (.NET, Visual C++), copiati senza i caratteri nulli
racconta() { # componente file-con-l-uscita segno-del-tempo
  local reg f d="$R/installazioni/temp-$1"
  reg=$(sed -n 's/^REGISTRO //p' "$2" | head -1)
  if [ -f "$reg" ]; then echo "     -- coda del registro ($(wc -l < "$reg" | tr -d ' ') righe)"; grep -av '^"' "$reg" | tail -60 | cut -c1-300 | sed 's/^/     | /'; fi
  while IFS= read -r -d '' f; do
    mkdir -p "$d"; LC_ALL=C tr -d '\000' < "$f" | head -c 3000000 > "$d/$(basename "$f" | tr -c 'A-Za-z0-9._\n-' _).txt"
    echo "     -- registro dell'installatore: ${f#"$P/drive_c/"}"
    LC_ALL=C tr -d '\000\r' < "$f" | grep -aiE 'error|errore|fail|0x8|exit code|return|result|abort|rollback' | tail -25 | cut -c1-300 | sed 's/^/     | /'
  done < <(find "$P/drive_c/users" "$P/drive_c/windows/temp" -type f -newer "$3" \( -iname '*.log' -o -iname '*.txt' -o -iname '*.htm*' \) -print0 2>/dev/null)
}

sw_vers | tr '\n' ' '; sysctl -n machdep.cpu.brand_string hw.ncpu | tr '\n' ' '; echo
if [ "$DMG" != - ]; then hdiutil attach -quiet -nobrowse -mountpoint "$T/dmg" "$DMG" && ditto "$T/dmg/Programmi Windows.app" "$APP" && hdiutil detach -quiet "$T/dmg" || exit 1; fi
cat "$MO/versione.txt"

# il programma di una riga di attese.txt: esce con il suo codice, l'uscita va in registri/programmi
lancia() { # fase programma argomenti
  local p=$2 a=$3 r="$R/programmi/$1-${2#dotnet:}${3#-}.txt" c=() e
  case $p in dotnet:*) c=("$WINE" 'C:\Program Files\dotnet\dotnet.exe' "Z:$(echo "$N/${p#dotnet:}" | tr / '\\')") ;; *) c=("$WINE" "$N/$p") ;; esac
  [ "$a" = - ] || c+=("$a")
  entro 300 "${c[@]}" > "$r" 2>&1 < /dev/null; e=$?
  tr -d '\r' < "$r" | grep -E '^(ok|NO|==|   )' | sed 's/^/     /' | head -20
  return $e; }
giro() { # fase colonna-dell-esito-atteso
  local c p a pr dp atteso fatti=0 giusti=0
  while read -r c p a pr dp; do
    case $c in ''|'#'*) continue ;; esac
    [ "$2" = prima ] && atteso=$pr || atteso=$dp
    if lancia "$1" "$p" "$a"; then e=ok; else e=NO; fi
    fatti=$((fatti + 1)); n="$1: $c, $p ${a#-} -> $e (atteso $atteso)"
    if [ "$e" = "$atteso" ]; then giusti=$((giusti + 1)); ok "$n"; else no "$n"; fi
  done < "$Q/attese.txt"
  echo "== $1: $giusti su $fatti come atteso" | tee -a "$R/conti.txt"; }

echo "== ambiente nuovo"
t=$(date +%s); rm -rf "$P"; mkdir -p "$B"
if entro 900 "$WINE" wineboot --init > "$R/wineboot.txt" 2>&1; then ok "ambiente creato in $(( $(date +%s) - t )) s"; else no "ambiente non creato"; exit 1; fi
"$MO/bin/wineserver" -w

echo "== PRIMA: senza componenti ogni programma deve fallire"
giro prima prima

echo "== componenti"
"$K/elenco-componenti.sh" "$P" > "$R/elenco-prima.txt" 2>&1 || true; head -c 600 "$R/elenco-prima.txt"; echo
for c in $(awk '!/^#/ && NF {print $1}' "$Q/attese.txt" | awk '!visto[$0]++'); do
  t=$(date +%s); touch "$T/segno-$c"; sleep 1
  if entro 2400 "$K/installa-componente.sh" "$P" "$c" --accetto-licenza > "$R/installazioni/$c.txt" 2>&1 < /dev/null
  then ok "installato $c in $(( $(date +%s) - t )) s"; else no "installazione di $c, $(( $(date +%s) - t )) s"; tail -15 "$R/installazioni/$c.txt" | sed 's/^/     /'; racconta "$c" "$R/installazioni/$c.txt" "$T/segno-$c"; fi
  "$MO/bin/wineserver" -w
done
# una seconda volta non deve rifare niente né rompere niente
c=vcrun2022; if entro 600 "$K/installa-componente.sh" "$P" "$c" --accetto-licenza > "$R/installazioni/$c-di-nuovo.txt" 2>&1 < /dev/null
then ok "$c installato una seconda volta senza errori"; else no "$c installato una seconda volta"; fi

echo "== DOPO: con i componenti ogni programma deve riuscire"
giro dopo dopo
du -sm "$P" | sed 's/^/MB dell ambiente: /'
"$K/elenco-componenti.sh" "$P" > "$R/elenco-dopo.txt" 2>&1 || true
for c in $(awk '!/^#/ && NF {print $1}' "$Q/attese.txt" | sort -u); do
  if tr -d ' \n' < "$R/elenco-dopo.txt" | grep "\"id\":\"$c\",\"installato\":true" > /dev/null; then ok "elenco-componenti: $c installato"; else no "elenco-componenti: $c non risulta"; fi
done

# nei registri solo testo nostro; l'ambiente con i file di Microsoft resta qui e sparisce con la macchina
find "$R" -type f -exec env LC_ALL=C sed -i '' "s|$HOME|~|g" {} +
if bash "$Q/controlla.sh" registri "$R"; then ok "nei registri nessun file di Microsoft"; else no "nei registri c'e' un file che non e' testo"; fi
