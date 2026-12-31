#!/bin/bash
# Mette in un ambiente di Programmi Windows un componente gratuito di Microsoft (Visual C++, .NET, DirectX, caratteri...).
# Nessun file di Microsoft è dentro l'app: si scaricano dai server di Microsoft, solo con il consenso dell'utente alle licenze.
#
#   installa-componente.sh CARTELLA_AMBIENTE ID_O_GRUPPO... [--accetto-licenza] [--solo-scarica] [--forza]
#
#   CARTELLA_AMBIENTE  la cartella dell'ambiente (quella che contiene drive_c), es. ~/Library/Application Support/Programmi Windows/Programmi
#   ID_O_GRUPPO        un id di catalogo.json (vcrun2022, d3dx9, dotnet48...) o un gruppo (essenziali, dotnet); anche più di uno
#   --accetto-licenza  l'utente ha già accettato le licenze di Microsoft: si scarica e si installa senza domande.
#                      Senza, non si scarica e non si installa niente: si stampano le licenze e si esce con 2.
#   --solo-scarica     scarica e controlla soltanto (con --accetto-licenza), senza toccare l'ambiente
#   --forza            reinstalla anche se c'è già (solo quelli chiesti, non le dipendenze)
#
# Le dipendenze si mettono da sole, prima. Quello che c'è già si salta subito.
# Uscita: 0 tutto a posto, 1 errore d'uso (id sconosciuto, ambiente che non c'è, ambiente occupato), 2 licenza non accettata,
#         3 download non riuscito, 4 impronta sha256 diversa (file rifiutato e cancellato), 5 installazione non riuscita.
# Sullo standard output, una riga per fatto, con la prima parola fissa (per l'app):
#   PIANO id1 id2 ...             che cosa si farà, nell'ordine
#   LICENZA id url                licenza da accettare (solo senza --accetto-licenza)
#   GIA id                        c'era già, saltato
#   COMPONENTE id n/tot           comincia
#   SCARICO id nome byte          scarica (CACHE id nome: c'era già nella cache)
#   INSTALLO id verbo n/tot       un passo dell'installazione
#   FATTO id                      finito e controllato
#   ERRORE codice id messaggio    non riuscito
#   REGISTRO percorso             il registro con tutti i particolari
# Variabili (per l'app e per le prove): PW_WINE (il wine da usare), PW_CACHE (la cache dei download), PW_CATALOGO, PW_REGISTRI,
#   PW_AMBIENTE (Programmi o Giochi, se il nome della cartella non lo dice), PW_JS (comando per piano.js invece di osascript),
#   PW_WINEDEBUG (i messaggi di Wine nel registro, es. «err+all,fixme-all»; di solito nessuno),
#   PW_STRUMENTO (strumento.exe dell'app, se non è accanto alla cartella dei componenti o al motore).
# Le ricette vengono dalle informazioni di winetricks (LGPL-2.1, https://github.com/Winetricks/winetricks): il codice è nostro.
set -u
QUI=$(cd "$(dirname "$0")" && pwd)
CATALOGO=${PW_CATALOGO:-$QUI/catalogo.json}
US=$(printf '\037'); RS=$(printf '\036')

uso() { echo "uso: $(basename "$0") CARTELLA_AMBIENTE ID_O_GRUPPO... [--accetto-licenza] [--solo-scarica] [--forza]" >&2; exit 1; }
[ $# -ge 2 ] || uso
AMB=$1; shift
CONSENSO=0; SOLO_SCARICA=0; FORZA=0; CHIESTI=()
for a in "$@"; do
  case "$a" in
    --accetto-licenza) CONSENSO=1 ;;
    --solo-scarica) SOLO_SCARICA=1 ;;
    --forza) FORZA=1 ;;
    -*) uso ;;
    *) CHIESTI+=("$a") ;;
  esac
done
[ ${#CHIESTI[@]} -gt 0 ] || uso

esci() { # codice id messaggio
  echo "ERRORE $1 $2 $3"; [ -n "${REG:-}" ] && echo "ERRORE $1 $2 $3" >> "$REG"
  pulisci; exit "$1"
}
pulisci() {
  [ -n "${TMPW:-}" ] && [ -d "$TMPW" ] && rm -rf "$TMPW"
  [ -n "${SERRATURA:-}" ] && [ -d "$SERRATURA" ] && rm -rf "$SERRATURA"
  return 0
}
trap 'pulisci; exit 5' INT TERM

piano_js() {
  if [ -n "${PW_JS:-}" ]; then $PW_JS "$QUI/piano.js" "$@"
  elif command -v osascript > /dev/null; then osascript -l JavaScript "$QUI/piano.js" "$@"
  else node "$QUI/piano.js" "$@"; fi
}

impronta() { if command -v shasum > /dev/null; then shasum -a 256 "$1" | cut -d' ' -f1; else sha256sum "$1" | cut -d' ' -f1; fi; }
dimensione() { wc -c < "$1" | tr -d ' '; }
# un file di Wine (finto o vero) porta la sua firma subito dopo l'intestazione
di_wine() { head -c 160 "$1" 2>/dev/null | LC_ALL=C grep -aq -e 'Wine builtin DLL' -e 'Wine placeholder DLL'; }

[ -d "$AMB/drive_c/windows/system32" ] || { echo "ERRORE 1 - l'ambiente $AMB non c'è o non è pronto: lo crea l'app"; exit 1; }
AMB=$(cd "$AMB" && pwd)

# --- il piano: che cosa mettere, in che ordine
PIANO_TXT=$(piano_js "$CATALOGO" piano "${CHIESTI[@]}" 2>&1) || { echo "ERRORE 1 - ${PIANO_TXT//$'\n'/ }"; exit 1; }
RIGHE=(); IDS=()
while IFS= read -r r; do
  [ -n "$r" ] || continue
  RIGHE+=("$r")
  case "$r" in C"$US"*) x=${r#C"$US"}; IDS+=("${x%%"$US"*}") ;; esac
done <<< "$PIANO_TXT"
echo "PIANO ${IDS[*]}"

campo() { # riga n  -> il campo n (da 1)
  local r=$1 n=$2 i=1
  while [ $i -lt "$n" ]; do r=${r#*"$US"}; i=$((i + 1)); done
  printf '%s' "${r%%"$US"*}"
}

shopt -s nullglob
segni_ok() { # id -> 0 se tutti i segni ci sono
  local id=$1 r p v f trovato n=0 IFS=$'\n'
  for r in "${RIGHE[@]}"; do
    case "$r" in S"$US$id$US"*) ;; *) continue ;; esac
    p=$(campo "$r" 3); v=$(campo "$r" 4); n=$((n + 1)); trovato=0
    for f in "$AMB/drive_c/"$p; do
      [ -s "$f" ] || continue
      if [ "$v" = 1 ] && di_wine "$f"; then continue; fi
      trovato=1; break
    done
    [ $trovato = 1 ] || return 1
  done
  [ $n -gt 0 ]
}
chiesto() { local x; for x in "${CHIESTI[@]}"; do [ "$x" = "$1" ] && return 0; done; return 1; }

DA_FARE=()
for id in "${IDS[@]}"; do
  if [ $FORZA = 1 ] && chiesto "$id"; then DA_FARE+=("$id"); continue; fi
  if segni_ok "$id"; then echo "GIA $id"; else DA_FARE+=("$id"); fi
done
[ ${#DA_FARE[@]} -gt 0 ] || exit 0

if [ $CONSENSO != 1 ]; then
  for id in "${DA_FARE[@]}"; do
    for r in "${RIGHE[@]}"; do case "$r" in C"$US$id$US"*) echo "LICENZA $id $(campo "$r" 4)" ;; esac; done
  done
  echo "Per installarli serve il consenso alle licenze di Microsoft qui sopra: rilancia con --accetto-licenza." >&2
  exit 2
fi

# --- dove si scrive
CACHE=${PW_CACHE:-$HOME/Library/Caches/Programmi Windows/componenti}
if [ -n "${PW_REGISTRI:-}" ]; then REGDIR=$PW_REGISTRI
elif [ -d "$(dirname "$AMB")/Registri" ]; then REGDIR="$(dirname "$AMB")/Registri"
else REGDIR="$AMB/hackmate-componenti"; fi
mkdir -p "$CACHE" "$REGDIR" || { echo "ERRORE 1 - non riesco a creare $CACHE o $REGDIR"; exit 1; }
REG="$REGDIR/$(date +%Y%m%d-%H%M%S)-000 Componenti $(echo "${CHIESTI[*]}" | tr -c 'A-Za-z0-9_.\n-' ' ' | cut -c1-60).log"
echo "REGISTRO $REG"
{ echo "Componenti per $AMB: ${DA_FARE[*]}"; echo "catalogo: $CATALOGO"; date; echo "bash $BASH_VERSION, file aperti al massimo $(ulimit -n)"; } >> "$REG"

# --- scaricare e controllare
scarica() { # id nome url sha dim -> percorso nella cache, o esce
  local id=$1 nome=$2 url=$3 sha=$4 dim=$5 dir="$CACHE/$4" f
  f="$dir/$nome"; mkdir -p "$dir"
  if [ -f "$f" ] && [ "$(impronta "$f")" = "$sha" ]; then echo "CACHE $id $nome" >&3; echo "$f"; return 0; fi
  rm -f "$f"
  local tentativo
  for tentativo in 1 2; do
    if [ -f "$f.parte" ] && [ "$(dimensione "$f.parte")" -ge "$dim" ] 2>/dev/null; then :; else
      echo "SCARICO $id $nome $dim" >&3; echo "scarico $url" >> "$REG"
      curl -fL --retry 5 --retry-delay 5 --connect-timeout 30 -sS -C - -o "$f.parte" "$url" >> "$REG" 2>&1 \
        || curl -fL --retry 3 --connect-timeout 30 -sS -o "$f.parte" "$url" >> "$REG" 2>&1 \
        || { rm -f "$f.parte"; esci 3 "$id" "non riesco a scaricare $nome da $url" >&3; }
    fi
    if [ "$(impronta "$f.parte")" = "$sha" ]; then mv "$f.parte" "$f"; echo "$f"; return 0; fi
    echo "impronta diversa per $nome (tentativo $tentativo): $(impronta "$f.parte")" >> "$REG"; rm -f "$f.parte"
  done
  esci 4 "$id" "$nome non ha l'impronta giusta: rifiutato e cancellato" >&3
}

FILE_IDS=(); FILE_NOMI=(); FILE_PERCORSI=()
exec 3>&1
for id in "${DA_FARE[@]}"; do
  for r in "${RIGHE[@]}"; do
    case "$r" in F"$US$id$US"*) ;; *) continue ;; esac
    p=$(scarica "$id" "$(campo "$r" 3)" "$(campo "$r" 4)" "$(campo "$r" 5)" "$(campo "$r" 6)") || exit $?
    FILE_IDS+=("$id"); FILE_NOMI+=("$(campo "$r" 3)"); FILE_PERCORSI+=("$p")
  done
done
if [ $SOLO_SCARICA = 1 ]; then for id in "${DA_FARE[@]}"; do echo "SCARICATO $id"; done; exit 0; fi

# --- Wine, come lo avvia l'app
# prima si tolgono le variabili di Wine che arrivano da fuori (l'app passa anche WINE e WINESERVER): se si toglievano
# dopo, sparivano anche WINE e WINESERVER di questo script, rimasti esportati, e il primo passo con Wine si fermava
for v in $(env | grep -E '^(WINE|DYLD_|DXMT|ARRACK)[A-Za-z0-9_]*=' | cut -d= -f1); do unset "$v"; done
if [ -n "${PW_WINE:-}" ]; then WINE=$PW_WINE
elif [ -x "$QUI/../motore/bin/wine" ]; then WINE="$QUI/../motore/bin/wine"
else WINE="/Applications/Programmi Windows.app/Contents/Resources/motore/bin/wine"; fi
[ -x "$WINE" ] || esci 5 - "non trovo il motore Wine dell'app ($WINE)"
WINESERVER="$(dirname "$WINE")/wineserver"
# strumento.exe dell'app (nostro): apre i .cab che bsdtar non sa leggere
STRUMENTO=${PW_STRUMENTO:-}
for x in "$QUI/../strumento.exe" "$(dirname "$(dirname "$(dirname "$WINE")")")/strumento.exe"; do [ -n "$STRUMENTO" ] || [ ! -f "$x" ] || STRUMENTO=$x; done
export WINEPREFIX="$AMB" WINEDEBUG="${PW_WINEDEBUG:--all}" WINEMSYNC=1
BASE_OVERRIDES="winemenubuilder.exe=d"
TIPO=${PW_AMBIENTE:-$(basename "$AMB")}
W3D="$(dirname "$(dirname "$WINE")")/lib/wine-wined3d"
if [ "$TIPO" = Programmi ] && [ -d "$W3D" ]; then export WINEDLLPATH_FIRST="$W3D"; fi

# un solo lavoro alla volta per ambiente
SERRATURA="$AMB/.componenti-in-corso"
if ! mkdir "$SERRATURA" 2>/dev/null; then
  if [ -f "$SERRATURA/pid" ] && ! kill -0 "$(cat "$SERRATURA/pid")" 2>/dev/null; then rm -rf "$SERRATURA"; mkdir "$SERRATURA"
  else SERRATURA=""; esci 1 - "c'è già un'altra installazione di componenti in questo ambiente"; fi
fi
echo $$ > "$SERRATURA/pid"
TMPW="$AMB/drive_c/windows/temp/hackmate-componenti-$$"; mkdir -p "$TMPW"
TMPW_WIN="C:\\windows\\temp\\hackmate-componenti-$$"

con_tempo() { # secondi comando... : aspetta al massimo i secondi dati
  local t=$1; shift
  "$@" >> "$REG" 2>&1 < /dev/null &
  local p=$! s=0
  while kill -0 $p 2>/dev/null; do
    sleep 1; s=$((s + 1))
    if [ $s -ge "$t" ]; then kill $p 2>/dev/null; sleep 2; kill -9 $p 2>/dev/null; echo "fermato dopo $t secondi: $*" >> "$REG"; return 124; fi
  done
  wait $p
}
wine_() { echo "+ wine $*" >> "$REG"; con_tempo "${TEMPO:-600}" env WINEDLLOVERRIDES="$BASE_OVERRIDES${EXTRA_OV:+;$EXTRA_OV}" "$WINE" "$@"; }

cartella() { case "$1" in 32) echo "$AMB/drive_c/windows/syswow64" ;; 64) echo "$AMB/drive_c/windows/system32" ;; *) echo "$AMB/drive_c/windows/temp" ;; esac; }
percorso_file() { # id nome -> percorso (tmp:nome = estratto prima)
  case "$2" in tmp:*) echo "$TMPW/${2#tmp:}"; return ;; esac
  local i=0
  while [ $i -lt ${#FILE_NOMI[@]} ]; do
    if [ "${FILE_NOMI[$i]}" = "$2" ]; then echo "${FILE_PERCORSI[$i]}"; return; fi
    i=$((i + 1))
  done
  # un file di un altro componente (es. il pacchetto DirectX già scaricato)
  local f; for f in "$CACHE"/*/"$2"; do echo "$f"; return; done
  echo ""
}
# un percorso del Mac come lo vede Wine: dentro l'ambiente C:\..., fuori Z:\...
percorso_win() { local x; case "$1" in "$AMB/drive_c/"*) x=${1#"$AMB/drive_c/"}; printf 'C:\\%s' "${x//\//\\}" ;; *) printf 'Z:%s' "${1//\//\\}" ;; esac; }
minuscolo() { echo "$1" | tr 'A-Z' 'a-z'; }
somiglia() { # nome modello (senza badare a maiuscole)
  local n m; n=$(minuscolo "$1"); m=$(minuscolo "$2")
  # shellcheck disable=SC2254  # qui il modello è voluto
  case "$n" in $m) return 0 ;; esac; return 1
}
# i nomi dentro un pacchetto (.cab, .exe che contiene un .cab, .zip)
nomi_in() { bsdtar -tf "$1" 2>> "$REG" || tar -tf "$1" 2>> "$REG"; }
# i nomi (uno per riga, dallo stdin) che somigliano a uno dei modelli dati (uno per riga negli argomenti), senza badare alle
# maiuscole, come somiglia. Un solo awk per tutto l'elenco: con un ciclo di bash (tr e <( ) per ogni nome) le migliaia di
# nomi di Windows XP SP3 facevano finire bash 3.2 di macOS in «Abort trap: 6» (vb6run, run 52788131035)
filtra() {
  MODELLI="$(printf '%s\n' "$@")" awk 'BEGIN { n = split(ENVIRON["MODELLI"], m, "\n"); k = 0
      for (i = 1; i <= n; i++) { if (m[i] == "") continue; r = tolower(m[i]); gsub(/[.+^${}()|\\]/, "\\\\&", r); gsub(/\*/, ".*", r); gsub(/\?/, ".", r); re[++k] = "^" r "$" } }
    { x = tolower($0); for (i = 1; i <= k; i++) if (x ~ re[i]) { print; next } }'
}
nomi_scelti() { # pacchetto modelli -> i nomi dentro il pacchetto che somigliano ai modelli; quanti nel registro
  local t="$TMPW/nomi-$RANDOM.txt"; nomi_in "$1" > "$t"
  filtra "$2" < "$t" > "$t.scelti"; echo "nomi in $(basename "$1"): $(wc -l < "$t" | tr -d ' '), scelti: $(wc -l < "$t.scelti" | tr -d ' ')" >> "$REG"
  cat "$t.scelti"; rm -f "$t" "$t.scelti"
}
estrai() { # pacchetto destinazione nome...
  local p=$1 d=$2 c; shift 2; mkdir -p "$d"
  bsdtar -xf "$p" -C "$d" "$@" >> "$REG" 2>&1 && return 0
  # un .msi (o un pacchetto che si estrae da solo) con dentro i .cab: si tirano fuori e si prova con ognuno, come fa
  # cabextract; se bsdtar non sa leggerli (Quantum, o l'LZX grande di XP SP3 con il bsdtar di macOS) li apre
  # strumento.exe dell'app con cabinet.dll di Wine, solo con i nomi chiesti
  if [ $# -gt 0 ] && cab_dentro "$p" "$d/.cab-dentro"; then
    for c in "$d/.cab-dentro"/*.cab; do
      bsdtar -xf "$c" -C "$d" "$@" >> "$REG" 2>&1 && { rm -rf "$d/.cab-dentro"; return 0; }
    done
    if [ -n "${STRUMENTO:-}" ]; then
      for c in "$d/.cab-dentro"/*.cab; do
        echo "provo con strumento.exe (cabinet.dll di Wine): $(basename "$c"), $(dimensione "$c") byte" >> "$REG"
        TEMPO=900 wine_ "$STRUMENTO" cab "$(percorso_win "$c")" "$(percorso_win "$d")" "$@" && { rm -rf "$d/.cab-dentro"; return 0; }
      done
    fi
    rm -rf "$d/.cab-dentro"
  fi
  tar -xf "$p" -C "$d" "$@" >> "$REG" 2>&1
}
# i .cab dentro un file (un .msi li ha in un flusso tutto di fila): uno per ogni intestazione «MSCF» con la sua lunghezza
cab_dentro() { # file cartella
  mkdir -p "$2"
  perl -e 'open(F, "<:raw", $ARGV[0]) or exit 1; local $/; my $d = <F>; my ($i, $n) = (0, 0);
    while (($i = index($d, "MSCF\0\0\0\0", $i)) >= 0) {
      my $l = unpack("V", substr($d, $i + 8, 4));
      if ($l > 36 && $i + $l <= length($d) && substr($d, $i + 24, 2) eq "\x03\x01") { open(O, ">:raw", "$ARGV[1]/" . $n++ . ".cab") or exit 1; print O substr($d, $i, $l); close O; }
      $i += 4; }
    exit($n ? 0 : 1)' "$1" "$2" 2>> "$REG"
}
command -v bsdtar > /dev/null || bsdtar() { tar "$@"; }
# apre un pacchetto che si estrae da solo: prima con bsdtar, se non va con il pacchetto stesso in Wine (/Q /T:), che estrae soltanto
apri() { # pacchetto destinazione(sotto TMPW)
  local p=$1 d=$2
  mkdir -p "$d"
  if bsdtar -xf "$p" -C "$d" >> "$REG" 2>&1 && [ -n "$(ls -A "$d")" ]; then return 0; fi
  rm -rf "$d"; mkdir -p "$d"
  TEMPO=600 wine_ "$p" /Q "/T:$TMPW_WIN\\$(basename "$d")" /C
  [ -n "$(ls -A "$d")" ]
}

regedit_() { # righe REGEDIT4 sullo stdin
  local f="$TMPW/r$RANDOM.reg"
  { printf 'REGEDIT4\n\n'; cat; } > "$f"
  cat "$f" >> "$REG"
  TEMPO=180 wine_ regedit /S "$TMPW_WIN\\$(basename "$f")"
}
reg_str() { printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'; }
leggi_winver() { # la versione di Windows scritta da winecfg nel registro dell'utente
  local v
  v=$(awk 'BEGIN{s=0} /^\[/{s=($0 ~ /^\[Software\\\\Wine\]/)} s && /^"Version"=/{sub(/^"Version"="/,""); sub(/"$/,""); print; exit}' "$AMB/user.reg" 2>/dev/null)
  [ -n "$v" ] && { echo "$v"; return; }
  # se non c'è, Wine usa quella scritta in HKLM (CurrentBuildNumber): la si legge, perché winecfg -v la cambia e
  # togliere soltanto «Version» lascerebbe l'ambiente con la versione dell'installazione (per esempio Windows 7)
  v=$(awk 'BEGIN{s=0} /^\[/{s=($0 ~ /^\[Software\\\\Microsoft\\\\Windows NT\\\\CurrentVersion\]/)} s && /^"CurrentBuildNumber"=/{gsub(/[^0-9]/,""); print; exit}' "$AMB/system.reg" 2>/dev/null)
  case "$v" in
    '') ;; 2600) echo winxp ;; 3790) echo winxp64 ;; 600[0-2]) echo vista ;; 7600|7601) echo win7 ;; 9200) echo win8 ;; 9600) echo win81 ;;
    *) if [ "$v" -ge 22000 ] 2>/dev/null; then echo win11; elif [ "$v" -ge 10240 ] 2>/dev/null; then echo win10; fi ;;
  esac
}

opzione() { # riga chiave -> valore
  local r=$1 k=$2 x
  while :; do
    x=${r%%"$US"*}
    case "$x" in "$k="*) printf '%s' "${x#"$k="}"; return 0 ;; esac
    [ "$r" = "$x" ] && return 1
    r=${r#*"$US"}
  done
}
elenco() { # un valore per riga (i modelli con * restano come sono)
  local r=$1 x
  [ -n "$r" ] || return 0
  while :; do x=${r%%"$RS"*}; printf '%s\n' "$x"; [ "$r" = "$x" ] && return 0; r=${r#*"$RS"}; done
}

passo() { # id riga
  local id=$1 r=$2 verbo d f x n m dir tmp
  verbo=$(campo "$r" 3)
  echo "-- $id: $verbo ${r#*"$US"*"$US"*"$US"}" | tr "$US$RS" ' ,' >> "$REG"
  case "$verbo" in
    override)
      m=$(opzione "$r" modo)
      { echo '[HKEY_CURRENT_USER\Software\Wine\DllOverrides]'; elenco "$(opzione "$r" dll)" | while IFS= read -r d; do echo "\"$d\"=\"$m\""; done; } | regedit_ ;;
    togli_finti)
      while IFS= read -r x; do dir=$(cartella "$x")
        while IFS= read -r d; do f="$dir/$d.dll"; if [ -f "$f" ] && di_wine "$f"; then rm -f "$f"; echo "tolto il finto $f" >> "$REG"; fi; done < <(elenco "$(opzione "$r" dll)")
      done < <(elenco "$(opzione "$r" dove)") ;;
    esegui|msi)
      f=$(percorso_file "$id" "$(opzione "$r" file)"); [ -f "$f" ] || return 1
      local args=() ok v
      while IFS= read -r x; do [ -n "$x" ] && args+=("$x"); done <<< "$(elenco "$(opzione "$r" argomenti)")"
      EXTRA_OV=""
      if v=$(opzione "$r" variabili); then while IFS= read -r x; do case "$x" in WINEDLLOVERRIDES=*) EXTRA_OV=${x#WINEDLLOVERRIDES=} ;; esac; done < <(elenco "$v"); fi
      if [ "$verbo" = msi ]; then TEMPO=$(opzione "$r" tempo || echo 600) wine_ msiexec /i "$(percorso_win "$f")" ${args[@]+"${args[@]}"}; x=$?
      else (cd "$(dirname "$f")" && TEMPO=$(opzione "$r" tempo || echo 1200) wine_ "$f" ${args[@]+"${args[@]}"}); x=$?; fi
      EXTRA_OV=""
      echo "uscita $x" >> "$REG"
      while IFS= read -r ok; do [ "$x" = $((ok % 256)) ] && return 0; done < <(elenco "$(opzione "$r" codici_ok)")
      return 1 ;;
    estrai_cab)
      f=$(percorso_file "$id" "$(opzione "$r" file)"); dir=$(cartella "$(opzione "$r" dove)")
      tmp="$TMPW/cab-$RANDOM"; mkdir -p "$tmp"
      local cabs=() voluti=() pat
      pat=$(opzione "$r" cab)
      while IFS= read -r x; do [ -n "$x" ] && cabs+=("$x"); done <<< "$(nomi_scelti "$f" "$pat")"
      [ ${#cabs[@]} -gt 0 ] || { echo "nessun $pat dentro $f" >> "$REG"; return 1; }
      estrai "$f" "$tmp" "${cabs[@]}" || return 1
      n=0
      for x in "${cabs[@]}"; do
        voluti=()
        while IFS= read -r m; do [ -n "$m" ] && voluti+=("$m"); done <<< "$(nomi_scelti "$tmp/$x" "$(elenco "$(opzione "$r" membri)")")"
        [ ${#voluti[@]} -gt 0 ] || continue
        estrai "$tmp/$x" "$tmp/fuori" "${voluti[@]}" || return 1
        for m in "${voluti[@]}"; do cp -f "$tmp/fuori/$m" "$dir/$(minuscolo "$(basename "$m")")" || return 1; n=$((n + 1)); done
      done
      echo "copiati $n file in $dir" >> "$REG"; [ $n -gt 0 ] ;;
    estrai_file)
      f=$(percorso_file "$id" "$(opzione "$r" file)"); dir=$(cartella "$(opzione "$r" dove)")
      tmp="$TMPW/f-$RANDOM"; m=$(opzione "$r" membro)
      estrai "$f" "$tmp" "$m" && cp -f "$tmp/$m" "$dir/$(opzione "$r" come)" ;;
    estrai_tmp)
      f=$(percorso_file "$id" "$(opzione "$r" file)")
      local voluti=() pat
      while IFS= read -r x; do [ -n "$x" ] && voluti+=("$x"); done <<< "$(nomi_scelti "$f" "$(elenco "$(opzione "$r" membri)")")"
      if [ ${#voluti[@]} -gt 0 ]; then estrai "$f" "$TMPW" "${voluti[@]}" || return 1
      else apri "$f" "$TMPW/sfx" || return 1; cp -R "$TMPW/sfx/." "$TMPW/"; fi
      # i nomi voluti, anche se dentro c'erano con le maiuscole
      while IFS= read -r pat; do
        if [ ! -f "$TMPW/$pat" ]; then
          x=$(find "$TMPW" -type f -iname "$(basename "$pat")" | head -1)
          [ -n "$x" ] && { mkdir -p "$(dirname "$TMPW/$pat")"; cp -f "$x" "$TMPW/$pat"; }
        fi
        [ -f "$TMPW/$pat" ] || { echo "manca $pat" >> "$REG"; return 1; }
      done < <(elenco "$(opzione "$r" membri)") ;;
    copia_tmp)
      dir=$(cartella "$(opzione "$r" dove)"); cp -f "$TMPW/$(opzione "$r" da)" "$dir/$(opzione "$r" come)" ;;
    caratteri)
      f=$(percorso_file "$id" "$(opzione "$r" file)"); tmp="$TMPW/c-$RANDOM"; dir="$AMB/drive_c/windows/Fonts"; mkdir -p "$dir"
      local voluti=()
      while IFS= read -r x; do [ -n "$x" ] && voluti+=("$x"); done <<< "$(nomi_scelti "$f" '*.tt[fc]')"
      [ ${#voluti[@]} -gt 0 ] && estrai "$f" "$tmp" "${voluti[@]}" || return 1
      for x in "${voluti[@]}"; do cp -f "$tmp/$x" "$dir/$(minuscolo "$(basename "$x")")" || return 1; done
      { echo '[HKEY_LOCAL_MACHINE\Software\Microsoft\Windows NT\CurrentVersion\Fonts]'
        elenco "$(opzione "$r" registra)" | while IFS= read -r x; do echo "\"$(reg_str "${x#*=}") (TrueType)\"=\"${x%%=*}\""; done; } | regedit_ ;;
    reg)
      local tipo dato nome; tipo=$(opzione "$r" tipo); dato=$(opzione "$r" dato); nome=$(opzione "$r" nome)
      case "$tipo" in dword) dato=$(printf 'dword:%08x' "$dato") ;; *) dato="\"$(reg_str "$dato")\"" ;; esac
      { x=$(opzione "$r" chiave); x=${x/#HKLM\\/HKEY_LOCAL_MACHINE\\}; x=${x/#HKCU\\/HKEY_CURRENT_USER\\}; echo "[$x]"; echo "\"$(reg_str "$nome")\"=$dato"; } | regedit_ ;;
    regsvr32)
      x=$(opzione "$r" dove); dir=$(cartella "$x")
      while IFS= read -r m; do
        for f in "$dir"/$m; do
          if [ "$x" = 32 ]; then TEMPO=120 wine_ 'C:\windows\syswow64\regsvr32.exe' /s "$(basename "$f")"; else TEMPO=120 wine_ regsvr32 /s "$(basename "$f")"; fi
        done
      done < <(elenco "$(opzione "$r" dll)"); return 0 ;;
    togli_mono)
      local u
      for u in $(env WINEDEBUG=-all WINEDLLOVERRIDES="$BASE_OVERRIDES" "$WINE" uninstaller --list 2>&1 < /dev/null | tr -d '\r' | grep -i 'Wine Mono' | sed -n 's/^\({[^}]*}\).*/\1/p'); do
        echo "tolgo Wine Mono $u" >> "$REG"; TEMPO=600 wine_ uninstaller --remove "$u"
      done
      TEMPO=60 wine_ reg delete 'HKLM\Software\Microsoft\NET Framework Setup\NDP\v3.5' /f
      TEMPO=60 wine_ reg delete 'HKLM\Software\Microsoft\NET Framework Setup\NDP\v4' /f
      for f in "$(cartella 32)/mscoree.dll" "$(cartella 64)/mscoree.dll"; do
        if [ -f "$f" ] && LC_ALL=C grep -aq WINE_MONO_OVERRIDES "$f"; then rm -f "$f"; echo "tolto $f" >> "$REG"; fi
      done; return 0 ;;
    winver)
      [ -n "${WINVER_PRIMA+x}" ] || WINVER_PRIMA=$(leggi_winver)
      x=$(opzione "$r" versione)
      [ "$x" = winxp ] && [ -d "$AMB/drive_c/windows/syswow64" ] && x=winxp64   # in un ambiente a 64 bit XP è winxp64
      TEMPO=180 wine_ winecfg -v "$x" ;;
    winver_ripristina)
      if [ -n "${WINVER_PRIMA:-}" ]; then TEMPO=180 wine_ winecfg -v "$WINVER_PRIMA"
      else TEMPO=180 wine_ winecfg -v win10; fi   # non si sapeva: quella di Wine per gli ambienti nuovi
      unset WINVER_PRIMA; return 0 ;;
    segna)
      f="$AMB/drive_c/$(opzione "$r" file)"; mkdir -p "$(dirname "$f")"; : > "$f"; echo "segnato dai componenti di Programmi Windows" > "$f" ;;
    *) echo "passo sconosciuto: $verbo" >> "$REG"; return 1 ;;
  esac
}

STATO="$AMB/hackmate-componenti.tsv"
segna_stato() { # id
  local t="$STATO.nuovo"
  { [ -f "$STATO" ] && grep -v "^$1	" "$STATO"; printf '%s\t%s\tnostro\n' "$1" "$(date -u +%Y-%m-%dT%H:%M:%SZ)"; } > "$t"; mv "$t" "$STATO"
}

TOT=${#DA_FARE[@]}; k=0
for id in "${DA_FARE[@]}"; do
  k=$((k + 1)); echo "COMPONENTE $id $k/$TOT"
  np=0; tp=0
  for r in "${RIGHE[@]}"; do case "$r" in P"$US$id$US"*) tp=$((tp + 1)) ;; esac; done
  for r in "${RIGHE[@]}"; do
    case "$r" in P"$US$id$US"*) ;; *) continue ;; esac
    np=$((np + 1)); echo "INSTALLO $id $(campo "$r" 3) $np/$tp"
    passo "$id" "$r" || { [ -n "${WINVER_PRIMA+x}" ] && passo "$id" "P$US$id${US}winver_ripristina"; con_tempo 60 "$WINESERVER" -w; esci 5 "$id" "passo $np ($(campo "$r" 3)) non riuscito"; }
  done
  con_tempo 300 "$WINESERVER" -w
  segni_ok "$id" || esci 5 "$id" "installato, ma i file del componente non ci sono"
  segna_stato "$id"; echo "FATTO $id"; echo "FATTO $id" >> "$REG"
done
pulisci
exit 0
