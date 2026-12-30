#!/bin/bash
# Trova sul sito ufficiale gli MSI a 64 bit di LibreOffice da provare e scrive la matrice dei giri (JSON) su stdout.
#   versioni.sh "26.8.4 25.8 25.2 24.8 7.6"     (versione intera = quella, due numeri = l'ultima di quella serie)
# Per ogni versione un giro col motore wine-unito; per la prima anche uno col Wine 11.23 originale di Gcenx.
set -euo pipefail
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
S=https://download.documentfoundation.org/libreoffice/stable A=https://downloadarchive.documentfoundation.org/libreoffice/old
elenco() { curl -sSL --retry 3 -A "$UA" -w '\n%{http_code}\n' "$1/" | tee >(tail -1 | sed "s|^|$1: HTTP |" >&2) | grep -oE 'href="[0-9]+\.[0-9]+\.[0-9]+(\.[0-9]+)?/"' | cut -d'"' -f2 | tr -d / | sort -uV; }
stabili=$(elenco $S || true); vecchie=$(elenco $A || true)
echo "stabili: $(echo $stabili)" >&2
righe=()
for v in $1; do
  if s=$(grep -xF "$v" <<< "$stabili"); then u="$S/$s/win/x86_64/LibreOffice_${s}_Win_x86-64.msi"
  else
    s=$(grep -E "^${v//./\\.}(\.|$)" <<< "$stabili" | tail -1 || true)
    if [ -n "$s" ]; then u="$S/$s/win/x86_64/LibreOffice_${s}_Win_x86-64.msi"
    else s=$(grep -E "^${v//./\\.}(\.|$)" <<< "$vecchie" | tail -1 || true); [ -n "$s" ] || { echo "nessuna versione $v" >&2; continue; }
      u="$A/$s/win/x86_64/LibreOffice_${s}_Win_x86-64.msi"; curl -fsI -A "$UA" "$u" > /dev/null || u="$A/$s/win/x86_64/LibreOffice_${s%.*}_Win_x86-64.msi"; fi
  fi
  curl -fsI -A "$UA" "$u" > /dev/null || { echo "manca $u" >&2; continue; }
  echo "$s -> $u" >&2
  righe+=("{\"motore\":\"unito\",\"versione\":\"$s\",\"url\":\"$u\"}")
  [ ${#righe[@]} -gt 1 ] || righe+=("{\"motore\":\"gcenx\",\"versione\":\"$s\",\"url\":\"$u\"}")
done
( IFS=,; echo "{\"include\":[${righe[*]}]}" )
