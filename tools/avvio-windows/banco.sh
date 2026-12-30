#!/bin/bash
# Banco di prova dell'avvio dei programmi Windows nell'app «Programmi Windows» (su un Mac, Intel o Apple Silicon).
#   banco.sh IMMAGINE.dmg ATTREZZI ELENCO [id...]
#     IMMAGINE  il .dmg dell'app (con dentro il motore);  ATTREZZI  ciao.exe fatto sul computer Linux
#     ELENCO    programmi.tsv;  id  solo questi programmi (vuoto = tutti)
# Variabili (tutte facoltative, i valori sono quelli di base):
#   RIPETIZIONI=3  SCENARI="a b c d"  MODI="diretto app"  LIMITE=240 (secondi per avvio)  DOPO=45 (secondi dopo la finestra)
#   VARIABILI=""     variabili in più per Wine, «A=1 B=2» (nel modo «diretto»; l'app passa a Wine solo quelle che non
#                    cominciano con WINE, DYLD_, DXMT, ARRACK, HML_)
#   RISPOSTE=""      righe in più per le risposte di prova dell'app, separate da «;»
#   PRIMA=""         comando bash eseguito una volta, dopo aver messo l'app e prima di tutto il resto
#   PREPARAZIONE=""  comando bash eseguito dopo l'installazione di ogni programma, prima delle misure
#                    (variabili utili: PFX WINE WS MO APP PROGRAMMA EXE)
#   ANALISI=si       scomposizione (prefisso, server, DLL caricate, caratteri, registro, Rosetta)
#   HML_LICENZE_MICROSOFT=AGREE  giro «con»: l'app installa i componenti di Microsoft che un programma chiede (HandBrake)
# Scenari: a = primo avvio (prefisso appena creato o programma appena installato); b = wineserver e servizi già accesi;
#          c = dopo «wineserver -k» (prefisso pronto, file nella cache del Mac); d = come c ma dopo «purge» (cache dei file vuota).
# Modi: diretto = wine lanciato con le stesse variabili dell'app; app = dall'icona creata dall'app (o «open» del .exe).
# Risultati in ./risultati: misure.jsonl, scomposizione.jsonl, risultati.json, riassunto.md (formato in LEGGIMI.md).
set -uo pipefail
DMG=$(cd "$(dirname "$1")" && pwd)/$(basename "$1"); ATT=$(cd "$2" && pwd); L=$(cd "$(dirname "$3")" && pwd)/$(basename "$3"); shift 3; SOLO=" $* "
Q=$(cd "$(dirname "$0")" && pwd)
RIPETIZIONI=${RIPETIZIONI:-3} SCENARI=${SCENARI:-a b c d} MODI=${MODI:-diretto app} LIMITE=${LIMITE:-240} DOPO=${DOPO:-45}
VARIABILI=${VARIABILI:-} RISPOSTE=${RISPOSTE:-} PRIMA=${PRIMA:-} PREPARAZIONE=${PREPARAZIONE:-} ANALISI=${ANALISI:-si}
G=senza; [ "${HML_LICENZE_MICROSOFT:-}" = AGREE ] && G=con
R=$PWD/risultati; mkdir -p "$R/registri"; M=$R/misure.jsonl S=$R/scomposizione.jsonl; : > "$M"; : > "$S"
P=$R/registri/app; mkdir -p "$P"; D=$P/diario.txt; : > "$D"; T=$(mktemp -d)
APP="/Applications/Programmi Windows.app"; MO=$APP/Contents/Resources/motore; WINE=$MO/bin/wine WS=$MO/bin/wineserver
B="$HOME/Library/Application Support/Programmi Windows"; PFX=$B/Programmi
AVS=("$HOME/Applications/Programmi Windows" "/Applications/Programmi Windows")   # dove l'app mette le icone (prima e dopo D)
OROLOGIO=$T/orologio; AN=(python3 -I "$Q/analizza.py")
mkdir -p "$HOME/Downloads" "$HOME/Desktop/portatili" "$HOME/Documents/avvio" "$T/scaricati"
export PFX WINE WS MO APP

ora_ms() { perl -MTime::HiRes=time -e 'printf "%.0f\n", time * 1000'; }
cronometra() { local t; t=$(ora_ms); "$@" > /dev/null 2>&1 < /dev/null; echo $(( $(ora_ms) - t )); }
aspetta() { local t=$1 i=0; shift; while ! "$@" > /dev/null 2>&1; do sleep 1; i=$((i + 1)); [ $i -lt "$t" ] || return 1; done; }
segna() { SEGNO=$(wc -l < "$D" | tr -d ' '); }
dopo() { tail -n +$((SEGNO + 1)) "$D" | grep -E -- "$1" > /dev/null; }
win() { echo "Z:$1" | tr / '\\'; }
winc() { case $1 in "$2/drive_c/"*) local r=${1#"$2/drive_c/"}; echo "C:\\$(echo "$r" | tr / '\\')" ;; *) win "$1" ;; esac; }
scrivi() { "${AN[@]}" unisci "$@"; }    # FILE JSON chiave=valore...
# le variabili di Motore.variabili() per l'ambiente Programmi, più quelle da provare
vino() { local p=$1; shift; # shellcheck disable=SC2086
  env WINEPREFIX="$p" WINEMSYNC=1 WINEDLLOVERRIDES="winemenubuilder.exe=d" WINEDEBUG="${DEBUG:-fixme-all}" DOTNET_DISABLE_GUI_ERRORS=1 HML_AMBIENTE=Programmi \
      WINEDLLPATH_FIRST="$MO/lib/wine-wined3d" $VARIABILI "$@"; }
# tutto spento: anche l'app, che dopo un .exe aperto da lei fa partire strumento.exe (e quindi il server) per vedere che cosa è cambiato
spegni() { local p=${1:-$PFX} i
  pkill -f 'MacOS/Programmi Windows' 2>/dev/null; pkill -f 'Contents/MacOS/avvia' 2>/dev/null
  for i in 1 2 3; do
    [ ! -d "$p" ] || { WINEPREFIX="$p" "$WS" -k 2>/dev/null; WINEPREFIX="$p" "$WS" -w 2>/dev/null; }
    "$OROLOGIO" chiudi "$p" tutti > /dev/null; sleep 1
    [ -n "$("$OROLOGIO" processi "$p")" ] || break
  done
  aspetta 15 bash -c "! pgrep -f 'Contents/MacOS/avvia|MacOS/Programmi Windows'"; sleep 1; }
# dopo un giro di b: si aspetta che l'app abbia finito i suoi conti (strumento.exe) e si scrive chi usa ancora il processore
dopo_b() { local p=$1 id=$2 sc=$3 g=$4
  chiudi_programma "$p"; aspetta 60 bash -c "! '$OROLOGIO' processi '$p' | grep -qi strumento"; sleep 2
  "$OROLOGIO" processi "$p" > "$R/registri/$id/processi-$sc-$g.txt"; sort -k2 -rn "$R/registri/$id/processi-$sc-$g.txt" | head -3 | sed 's/^/    acceso: /'; }
server_vivo() { grep -q wineserver <<< "$("$OROLOGIO" processi "${1:-$PFX}")"; }
persistente() { spegni "$1"; WINEPREFIX="$1" "$WS" -p; aspetta 10 server_vivo "$1"; }
if [ $G = senza ]; then BASE=("licenza=Non ora" "avviatore=Chiudi" "guaio=OK"); else BASE=("licenza=Accetto" "licenza.casella=1" "avviatore=Chiudi" "guaio=OK"); fi
rispondi() { { printf '%s\n' "${BASE[@]}" "ambiente=Programmi" "$@"; [ -z "$RISPOSTE" ] || tr ';' '\n' <<< "$RISPOSTE"; } > "$P/risposte.txt"; }
icone() { local a; for a in "${AVS[@]}"; do ls "$a" 2>/dev/null | sed "s|^|$a/|"; done | sort; }
fine() {
  spegni; pkill -f 'MacOS/Programmi Windows' 2>/dev/null
  launchctl unsetenv HML_PROVA; launchctl unsetenv HML_COMPONENTI; launchctl unsetenv PW_CACHE
  "${AN[@]}" riassunto "$R" > /dev/null && cat "$R/riassunto.md" >> "${GITHUB_STEP_SUMMARY:-/dev/null}"; cat "$R/riassunto.md" 2>/dev/null
  find "$R" -type f \( -name '*.txt' -o -name '*.log' -o -name '*.json*' \) -exec env LC_ALL=C sed -i '' "s|$HOME|~|g" {} + 2>/dev/null
  if find "$R" -type f ! \( -name '*.txt' -o -name '*.json' -o -name '*.jsonl' -o -name '*.md' -o -name '*.log' \) | grep .; then echo "::error::nei risultati c'è un file che non è testo"; exit 1; fi
}
trap fine EXIT

# ---------------------------------------------------------------- la macchina e l'app
uname -m; sw_vers | tr '\n' ' '; sysctl -n machdep.cpu.brand_string hw.model hw.ncpu hw.memsize | tr '\n' ' '; echo
clang -O2 -fobjc-arc -Wall -o "$OROLOGIO" "$Q/orologio.m" -framework Foundation -framework CoreGraphics -framework Vision || exit 1
hdiutil attach -quiet -nobrowse -mountpoint "$T/dmg" "$DMG" && ditto "$T/dmg/Programmi Windows.app" "$APP" && hdiutil detach -quiet "$T/dmg" || exit 1
MOTORE=$(cat "$MO/versione.txt"); echo "motore: $MOTORE"
TIPO=intel; [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = 1 ] && TIPO=apple
"${AN[@]}" meta "$R/meta.json" mac="$TIPO" modello="$(sysctl -n hw.model)" processore="$(sysctl -n machdep.cpu.brand_string)" nucleo="$(sysctl -n hw.ncpu)" \
  memoria_gb="$(( $(sysctl -n hw.memsize) / 1073741824 ))" macos="$(sw_vers -productVersion)" motore="$MOTORE" giro="$G" ripetizioni="$RIPETIZIONI" \
  scenari="$SCENARI" modi="$MODI" variabili="$VARIABILI" risposte="$RISPOSTE" prima="$PRIMA" preparazione="$PREPARAZIONE" \
  etichetta="${ETICHETTA:-}" app_da="${APP_DA:-}" unito_da="${UNITO_DA:-}" run="${GITHUB_RUN_ID:-}" sha="${GITHUB_SHA:-}" ramo="${GITHUB_REF_NAME:-}"

# Rosetta e primo eseguibile: la prima volta che il Mac esegue il motore contro la seconda
if [ "$ANALISI" = si ]; then
  a1=$(cronometra "$WINE" --version); a2=$(cronometra "$WINE" --version); s1=$(cronometra "$WS" --version); s2=$(cronometra "$WS" --version)
  scrivi "$S" '{}' tipo=primo_eseguibile mac="$TIPO" wine_version_1_ms="$a1" wine_version_2_ms="$a2" wineserver_version_1_ms="$s1" wineserver_version_2_ms="$s2"
  echo "primo eseguibile: wine --version $a1 ms poi $a2 ms; wineserver --version $s1 ms poi $s2 ms"
fi
launchctl setenv HML_PROVA "$P"; launchctl setenv HML_COMPONENTI "$APP/Contents/Resources/componenti"; launchctl setenv PW_CACHE "$T/cache-componenti"; mkdir -p "$T/cache-componenti"
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP"; sleep 3
if [ -n "$PRIMA" ]; then echo "== prima: $PRIMA"; bash -c "$PRIMA" 2>&1 | tee "$R/registri/prima.txt"; fi

# ---------------------------------------------------------------- una misura
# misura ID SCENARIO MODO GIRO PREFISSO  (usa EXE, EXEW, ICONA, TESTI, CARTELLA)
misura() {
  local id=$1 sc=$2 mo=$3 g=$4 p=$5 acc=false out log; local -a c extra; c=(); extra=()
  server_vivo "$p" && acc=true
  mkdir -p "$R/registri/$id"; log=$R/registri/$id/$sc-$mo-$g.log
  if [ "$mo" = diretto ]; then
    c=(env AVVIO_SEGNO="$id-$sc-$g"); [ "$id" != ciao ] || { c+=(CIAO_USCITA="$log.ciao.txt"); : > "$log.ciao.txt"; }
    c+=(env WINEPREFIX="$p" WINEMSYNC=1 WINEDLLOVERRIDES="winemenubuilder.exe=d" WINEDEBUG="${DEBUG:-fixme-all}" DOTNET_DISABLE_GUI_ERRORS=1 HML_AMBIENTE=Programmi WINEDLLPATH_FIRST="$MO/lib/wine-wined3d")
    # shellcheck disable=SC2206
    c+=($VARIABILI "$WINE" "$EXEW")
  else
    rispondi; if [ -n "$ICONA" ]; then c=(open "$ICONA"); else c=(open "$EXE"); fi
  fi
  out=$(cd "$CARTELLA" && "$OROLOGIO" misura "$p" "$LIMITE" "$TESTI" "$DOPO" "$log" -- "${c[@]}" 2> "$log.orologio.txt")
  [ -s "$log.orologio.txt" ] && head -40 "$log.orologio.txt" | sed 's/^/    /' || rm -f "$log.orologio.txt"
  [ -n "$out" ] || out='{"esito":"orologio senza risposta"}'
  [ ! -s "$log.ciao.txt" ] || extra=(ciao=@"$log.ciao.txt")
  scrivi "$M" "$out" programma="$id" scenario="$sc" modo="$mo" giro="$g" server_acceso_prima="$acc" ${extra[@]+"${extra[@]}"}
  echo "  $id $sc $mo $g: $(tail -1 "$M" | "${AN[@]}" breve)"
}
# dopo 3 secondi, per 8 secondi, sample del processo del prefisso che ha usato più processore (wineserver escluso)
campiona() { local p=$1 f=$2 pid; sleep 3
  pid=$("$OROLOGIO" processi "$p" | grep -v wineserver | sort -k2 -rn | awk 'NR==1 {print $1}'); [ -n "$pid" ] || return 0
  { echo "processo: $("$OROLOGIO" processi "$p" | awk -v p="$pid" '$1 == p')"; sudo sample "$pid" 8 -mayDie 2>&1; } > "$f"; }
chiudi_programma() { "$OROLOGIO" chiudi "$1" > /dev/null; aspetta 15 bash -c "! pgrep -f 'Contents/MacOS/avvia'"; sleep 1; }

# gli scenari b, c, d (e a con un modello del prefisso) per un programma già pronto
scenari() { # ID PREFISSO MODELLO(vuoto = niente scenario a)
  local id=$1 p=$2 m=$3 sc mo g
  for sc in $SCENARI; do for mo in $MODI; do
    [ "$sc" != a ] || [ -n "$m" ] || continue
    if [ "$sc" = b ]; then persistente "$p"; misura "$id" b "$mo" 0 "$p"; dopo_b "$p" "$id" "$mo" 0; fi   # giro 0: l'innesco, non conta
    for g in $(seq 1 "$RIPETIZIONI"); do
      case $sc in
        a) spegni "$p"; rm -rf "$p" || { sleep 5; spegni "$p"; rm -rf "$p"; }; ditto "$m" "$p" ;;
        c) spegni "$p" ;;
        d) spegni "$p"; sync; sudo purge ;;
      esac
      misura "$id" "$sc" "$mo" "$g" "$p"
      if [ "$sc" = b ]; then dopo_b "$p" "$id" "$mo" "$g"; else spegni "$p"; fi
    done
    spegni "$p"
  done; done
}

# la scomposizione per un programma: registro, server a freddo e a caldo, DLL caricate con i tempi
scomponi() { # ID PREFISSO
  local id=$1 p=$2 f k; local -a c1 c2; c1=(); c2=()
  [ "$ANALISI" = si ] || return 0
  for k in 1 2 3; do spegni "$p"; c1+=("$(cronometra vino "$p" "$WINE" cmd /c exit 0)"); done
  persistente "$p"; for k in 1 2 3; do c2+=("$(cronometra vino "$p" "$WINE" cmd /c exit 0)"); done; spegni "$p"
  f=$R/registri/$id/loaddll.log; spegni "$p"
  if [ "$id" = ciao ] || [ -n "$EXEW" ]; then
    campiona "$p" "$R/registri/$id/campione.txt" &
    DEBUG="+timestamp,+pid,+loaddll,+process,err+all" misura "$id" analisi diretto 1 "$p" > /dev/null; mv "$R/registri/$id/analisi-diretto-1.log" "$f"; wait; spegni "$p"
    "${AN[@]}" loaddll "$f" > "$T/loaddll.json" || echo '{}' > "$T/loaddll.json"
    echo "  registro con i tempi: $(wc -l < "$f" | tr -d ' ') righe, $(grep -c ':loaddll:' "$f") di loaddll"; grep -m3 ':loaddll:' "$f" | cut -c1-160 | sed 's/^/    /' 
  else echo '{}' > "$T/loaddll.json"; fi
  [ -s "$R/registri/$id/campione.txt" ] && { echo "  dove lavora il processo più impegnato (sample, in cima alla pila):"; "${AN[@]}" campione "$R/registri/$id/campione.txt" | head -12 | sed 's/^/    /'; }
  scrivi "$S" "$(cat "$T/loaddll.json")" tipo=programma campione=@@"$R/registri/$id/campione.txt" programma="$id" system_reg_kb="$(( $(stat -f%z "$p/system.reg" 2>/dev/null || echo 0) / 1024 ))" \
    user_reg_kb="$(( $(stat -f%z "$p/user.reg" 2>/dev/null || echo 0) / 1024 ))" prefisso_mb="$(du -sm "$p" | cut -f1)" \
    cmd_freddo_ms="$(printf '%s\n' "${c1[@]}" | sort -n | sed -n 2p)" cmd_caldo_ms="$(printf '%s\n' "${c2[@]}" | sort -n | sed -n 2p)"
  tail -1 "$S" | cut -c1-400
}

# ---------------------------------------------------------------- ciao finestra: prefisso nuovo, ambiente dell'app, scenari
cp "$ATT/ciao.exe" "$HOME/Documents/avvio/ciao.exe"
EXE=$HOME/Documents/avvio/ciao.exe; EXEW=$(win "$EXE"); ICONA=""; TESTI=5; CARTELLA=$HOME/Documents/avvio
case "$SOLO" in "  "|*" ciao "*) FARE_CIAO=si ;; *) FARE_CIAO=no ;; esac
echo "== creazione del prefisso, pezzo per pezzo (come creaDaZero dell'app)"
if [ "$ANALISI" = si ]; then
  for g in $(seq 1 "$RIPETIZIONI"); do
    x=$T/pfx-pezzi; spegni "$x"; rm -rf "$x"
    w=$(cronometra vino "$x" "$WINE" wineboot --init); v=$(cronometra vino "$x" "$WINE" winecfg -v win11)
    r=$(cronometra vino "$x" "$WINE" regedit /S "$(win "$APP/Contents/Resources/office.reg")"); k=$(cronometra bash -c "WINEPREFIX='$x' '$WS' -k; WINEPREFIX='$x' '$WS' -w")
    scrivi "$S" '{}' tipo=prefisso giro="$g" wineboot_ms="$w" winecfg_ms="$v" regedit_ms="$r" server_chiuso_ms="$k" prefisso_mb="$(du -sm "$x" | cut -f1)"
    echo "  giro $g: wineboot $w ms, winecfg $v ms, regedit $r ms, chiusura $k ms"
  done
  spegni "$T/pfx-pezzi"; rm -rf "$T/pfx-pezzi"
fi
if [ $FARE_CIAO = si ] && [[ " $SCENARI " = *" a "* ]]; then
  echo "== ciao: primissimo avvio con un prefisso che non c'è (wine lo crea da solo)"
  for g in $(seq 1 "$RIPETIZIONI"); do x=$T/pfx-nuovo; spegni "$x"; rm -rf "$x"; LIMITE=300 misura ciao a diretto "$g" "$x"; spegni "$x"; done; rm -rf "$x"
fi
echo "== ciao: l'app crea l'ambiente Programmi e apre il programma"
for g in $(seq 1 "$RIPETIZIONI"); do
  spegni; rm -rf "$PFX" "$B/.Programmi.acceso.json" "$B/Copie del registro/Programmi"
  if [ $FARE_CIAO = si ] && [[ " $SCENARI " = *" a "* ]] && [[ " $MODI " = *" app "* ]]; then LIMITE=300 misura ciao a app "$g" "$PFX"
  else rispondi; segna; open "$EXE"; aspetta 600 test -f "$PFX/system.reg"; aspetta 120 server_vivo; sleep 5; fi
  spegni; [ $FARE_CIAO = si ] && [[ " $SCENARI " = *" a "* ]] && [[ " $MODI " = *" app "* ]] || break
done
[ -f "$PFX/system.reg" ] || { echo "::error::l'app non ha creato l'ambiente Programmi"; tail -30 "$D"; exit 1; }
if [ $FARE_CIAO = si ]; then
  scenari ciao "$PFX" ""   # lo scenario «a» di ciao è sopra
  scomponi ciao "$PFX"
fi

# ---------------------------------------------------------------- i programmi
trova() { local d; for d in "$PFX/drive_c/Program Files" "$PFX/drive_c/Program Files (x86)" "$PFX/drive_c/users" "$HOME/Desktop/portatili/$1"; do
    [ -d "$d" ] || continue; find "$d" -type f -iname "$2" 2>/dev/null | grep -viE 'uninst|/windows/|\.tmp/|/temp/' | awk '{print length, $0}' | sort -n | cut -d' ' -f2- | head -1 | grep . && return 0; done; return 1; }
scarica() { # url sha file: stampa l'impronta usata
  local u=$1 s=$2 f=$3 r a
  if [[ $u = gh:* ]]; then r=${u#gh:}; a=${r#*:}; r=${r%%:*}
    read -r u s < <(gh api "repos/${r%@*}/releases/tags/${r#*@}" --jq '.assets[] | [.browser_download_url, (.digest // "-")] | @tsv' | python3 -I -c 'import re,sys; a=sys.argv[1]; [print(l.strip().replace("\t"," ").replace("sha256:","")) or sys.exit(0) for l in sys.stdin if re.search(a, l.split("\t")[0].rsplit("/",1)[-1])]' "$a")
    [ -n "${u:-}" ] && [ "${s:--}" != - ] || return 1
  fi
  curl -fsSL --retry 4 -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64)" -o "$f" "$u" || return 1
  [ "$(shasum -a 256 "$f" | cut -c1-64)" = "$s" ] || return 1; echo "$s $u"
}

while IFS=$'\t' read -r -u 3 id nome tipo url sha arg exe icona testi serve; do
  case $id in ''|'#'*|ciao) continue ;; esac
  [ "$SOLO" = "  " ] || case "$SOLO" in *" $id "*) ;; *) continue ;; esac
  echo; echo "== $nome"; mkdir -p "$R/registri/$id"
  if [ "$serve" != - ] && [ $G = senza ]; then
    scrivi "$M" '{"esito":"saltato"}' programma="$id" scenario=- modo=- giro=0 nota="serve $serve: solo nel giro con licenze_microsoft=AGREE"; echo "  saltato: serve $serve (giro AGREE)"; continue; fi
  f=$T/scaricati/$(basename "${url#gh:}" | sed 's/[^A-Za-z0-9._-]/_/g'); [[ $url != gh:* ]] || f=$T/scaricati/$id.zip
  if ! imp=$(scarica "$url" "$sha" "$f"); then scrivi "$M" '{"esito":"non scaricato"}' programma="$id" scenario=- modo=- giro=0; echo "  non scaricato"; continue; fi
  echo "  scaricato: $imp"
  prima=$(icone); t=$(ora_ms)
  case $tipo in
    exe|msi)
      n=$(basename "$url"); cp "$f" "$HOME/Downloads/$n"; rispondi "argomenti=$([ "$arg" = - ] || echo "$arg")"; segna; open "$HOME/Downloads/$n"; pronto=""
      for _ in $(seq 1 180); do
        sleep 10; dopo "finito $n in" && break
        "$OROLOGIO" chiudi "$PFX" "$exe" > /dev/null 2>&1   # se l'installatore apre il programma alla fine, lo si chiude
        if [ -z "$pronto" ] && [ -n "$(comm -13 <(echo "$prima") <(icone))" ] && trova "$id" "$exe" > /dev/null; then pronto=$(date +%s); fi
        if [ -n "$pronto" ] && [ $(( $(date +%s) - pronto )) -ge 120 ]; then echo "  programma e icone pronti da 2 minuti: chiudo quello che resta"; spegni; aspetta 60 dopo "finito $n in"; break; fi
      done ;;
    zip) mkdir -p "$HOME/Desktop/portatili/$id"; unzip -qo "$f" -d "$HOME/Desktop/portatili/$id" ;;
  esac
  rm -f "$f"; spegni
  EXE=$(trova "$id" "$exe") || { scrivi "$M" '{"esito":"non installato"}' programma="$id" scenario=- modo=- giro=0; echo "  $exe non trovato"; continue; }
  EXEW=$(winc "$EXE" "$PFX"); CARTELLA=$(dirname "$EXE"); TESTI=$testi; ICONA=""
  [ "$icona" = - ] || ICONA=$(comm -13 <(echo "$prima") <(icone) | while read -r a; do grep -qE -- "$icona" <<< "$(basename "$a" .app)" && echo "$a" && break; done)
  echo "  installato in $(( ($(ora_ms) - t) / 1000 )) s: ${EXEW}; icona: ${ICONA:-nessuna (si apre il .exe)}"
  if [ "$serve" != - ]; then   # giro «con»: il primo avvio dall'app installa il componente; poi si misura
    echo "  innesco: l'app installa $serve"; LIMITE=1800 DOPO=5 TESTI=0 misura "$id" innesco app 0 "$PFX"; spegni
    grep -E "installato da solo|riconosciuto" "$D" | tail -3 | sed 's/^/  /'
  fi
  if [ -n "$PREPARAZIONE" ]; then echo "  preparazione: $PREPARAZIONE"; PROGRAMMA=$id EXE=$EXE bash -c "$PREPARAZIONE" 2>&1 | tee "$R/registri/$id/preparazione.txt"; spegni; fi
  modello=""; if [[ " $SCENARI " = *" a "* ]]; then modello=$T/modello; rm -rf "$modello"; ditto "$PFX" "$modello"; fi
  scenari "$id" "$PFX" "$modello"
  [ -z "$modello" ] || { spegni; rm -rf "$PFX"; ditto "$modello" "$PFX"; rm -rf "$modello"; }   # il prefisso torna com'era dopo l'installazione
  scomponi "$id" "$PFX"
  cp "$B/Registri/"*.log "$R/registri/$id/" 2>/dev/null; rm -f "$B/Registri/"*.log
done 3< "$L"
echo; echo "== fine"; du -sm "$PFX" | sed 's/^/MB dell ambiente: /'
