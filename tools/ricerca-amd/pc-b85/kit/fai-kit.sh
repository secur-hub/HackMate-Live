#!/bin/sh
# Costruisce RX570-correzione.command (un solo file di testo, niente di Apple dentro) dalla correzione calcolata da
# kc-patch.py sulla collezione vera del disco USB di C (correzione-v1.txt: impronte e righe «cambia»).
# Uso: fai-kit.sh [CORREZIONE] [CARTELLA_DI_USCITA]
set -eu
QUI=$(cd "$(dirname "$0")" && pwd); C=${1:-$QUI/correzione-v1.txt}; out=${2:-$QUI}
P=$(awk '$1 == "prima" {print $2}' "$C"); D=$(awk '$1 == "dopo" {print $2}' "$C")
[ ${#P} = 64 ] && [ ${#D} = 64 ] && grep -q '^cambia ' "$C" || { echo "correzione incompleta: $C"; exit 1; }
V=$(git -C "$QUI" log -1 --format=%h -- . 2>/dev/null || true); [ -n "$V" ] || V=locale
grep '^cambia ' "$C" > "$out/.righe.tmp"
awk -v P="$P" -v D="$D" -v V="$V" -v R="$out/.righe.tmp" '
	/^@CORREZIONE@$/ {while ((getline l < R) > 0) print l; next}
	{gsub(/@SHA_PRIMA@/, P); gsub(/@SHA_DOPO@/, D); gsub(/@VERSIONE@/, V); print}' "$QUI/RX570-correzione.in" > "$out/RX570-correzione.command"
rm -f "$out/.righe.tmp"; chmod 755 "$out/RX570-correzione.command"
! grep -q '@[A-Z_]*@' "$out/RX570-correzione.command" || { echo "segnaposto rimasti"; exit 1; }
sh -n "$out/RX570-correzione.command"
echo "kit $V: $(grep -c '^cambia ' "$out/RX570-correzione.command") cambi, $(sha256sum < "$out/RX570-correzione.command" | cut -c1-64)"
