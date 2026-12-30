#!/bin/bash
# Quali componenti di Microsoft ci sono in un ambiente di Programmi Windows. Non scarica e non cambia niente.
#   elenco-componenti.sh CARTELLA_AMBIENTE
# Scrive un JSON sullo standard output, per esempio:
#   {"formato":1,"ambiente":"/Users/x/Library/Application Support/Programmi Windows/Programmi","componenti":[
#     {"id":"vcrun2022","installato":true,"come":"nostro","quando":"2026-12-30T10:00:00Z","segni":"4/4"},
#     {"id":"d3dx9","installato":false,"come":null,"quando":null,"segni":"0/2"}, ...]}
#   come: «nostro» se l'ha messo installa-componente.sh, «trovato» se c'è ma l'ha messo un altro (per esempio l'installatore
#   di un programma), null se non c'è. Un componente c'è quando ci sono tutti i suoi segni (segni_installato nel catalogo).
# Uscita: 0, oppure 1 se l'ambiente non c'è o il catalogo non si legge.
set -u
QUI=$(cd "$(dirname "$0")" && pwd)
CATALOGO=${PW_CATALOGO:-$QUI/catalogo.json}
US=$(printf '\037')
[ $# -eq 1 ] || { echo "uso: $(basename "$0") CARTELLA_AMBIENTE" >&2; exit 1; }
AMB=$1
[ -d "$AMB/drive_c" ] || { echo "l'ambiente $AMB non c'è" >&2; exit 1; }
AMB=$(cd "$AMB" && pwd)

piano_js() {
  if [ -n "${PW_JS:-}" ]; then $PW_JS "$QUI/piano.js" "$@"
  elif command -v osascript > /dev/null; then osascript -l JavaScript "$QUI/piano.js" "$@"
  else node "$QUI/piano.js" "$@"; fi
}
di_wine() { head -c 160 "$1" 2>/dev/null | LC_ALL=C grep -aq -e 'Wine builtin DLL' -e 'Wine placeholder DLL'; }
campo() { local r=$1 n=$2 i=1; while [ $i -lt "$n" ]; do r=${r#*"$US"}; i=$((i + 1)); done; printf '%s' "${r%%"$US"*}"; }
js() { printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'; }

TUTTI=$(piano_js "$CATALOGO" tutti) || exit 1
STATO="$AMB/hackmate-componenti.tsv"
shopt -s nullglob
IDS=(); RIGHE=()
while IFS= read -r r; do
  [ -n "$r" ] || continue; RIGHE+=("$r")
  case "$r" in C"$US"*) x=${r#C"$US"}; IDS+=("${x%%"$US"*}") ;; esac
done <<< "$TUTTI"

printf '{"formato":1,"ambiente":"%s","componenti":[' "$(js "$AMB")"
primo=1
for id in "${IDS[@]}"; do
  n=0; buoni=0
  for r in "${RIGHE[@]}"; do
    case "$r" in S"$US$id$US"*) ;; *) continue ;; esac
    n=$((n + 1)); p=$(campo "$r" 3); v=$(campo "$r" 4)
    IFS=$'\n'
    for f in "$AMB/drive_c/"$p; do
      [ -s "$f" ] || continue
      if [ "$v" = 1 ] && di_wine "$f"; then continue; fi
      buoni=$((buoni + 1)); break
    done
    unset IFS
  done
  quando=""; [ -f "$STATO" ] && quando=$(awk -F'\t' -v i="$id" '$1 == i {q = $2} END {print q}' "$STATO")
  if [ $n -gt 0 ] && [ $buoni = $n ]; then
    inst=true; if [ -n "$quando" ]; then come='"nostro"'; quando="\"$quando\""; else come='"trovato"'; quando=null; fi
  else inst=false; come=null; quando=null; fi
  [ $primo = 1 ] || printf ','; primo=0
  printf '\n {"id":"%s","installato":%s,"come":%s,"quando":%s,"segni":"%s/%s"}' "$id" "$inst" "$come" "$quando" "$buoni" "$n"
done
printf '\n]}\n'
