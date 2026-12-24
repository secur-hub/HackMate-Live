#!/bin/sh
# Prova a tavolino di AnathemaHDA su un codec registrato da Linux, senza macOS.
# Uso: prova-codec.sh FILE_CODEC [CARTELLA_ANATHEMA] [REV]
#   FILE_CODEC: /proc/asound/card*/codec#* copiato da Linux, oppure sys/audio-codec.txt
#               di raccogli.sh (tutti i codec in fila, separati da righe «== /proc/...»).
#   CARTELLA_ANATHEMA: un clone di github.com/summythq/anathema (predefinito: ./anathema)
#   REV: commit di Anathema da provare (predefinito: d7a1104, il loro main del 24/12)
# Serve clang (gcc si ferma su azalia_codec.c). Non usa i sanitizer di run.sh,
# così basta clang anche senza compiler-rt. Il clone non viene toccato (git archive).
set -eu
CODEC=$1; ANA=${2:-./anathema}; REV=${3:-d7a1104}
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
git -C "$ANA" archive "$REV" tools/m27/kext/AnathemaHDA | tar -x -C "$T"
H=$T/tools/m27/kext/AnathemaHDA
mkdir -p "$T/inc/IOKit"
printf '#include <stdint.h>\n#include <stdio.h>\n#define IOLog (printf)\n#define IODelay(x) (void)(x)\n' >"$T/inc/IOKit/IOLib.h"
${CC:-clang} -w -D_GNU_SOURCE -I"$T/inc" -I"$H/azalia" -o "$T/t" \
  "$H/test/codec_dump.c" "$H/azalia/azalia_codec.c" "$H/azalia/azalia_widget.c"
# il programma di Anathema legge un codec solo: si tengono i codec analogici
# (non HDMI, cioè Vendor Id che non comincia con 0x8086) uno per volta
awk -v d="$T" '
  /^Codec:/ { n++; f = d "/codec" n ".txt" }
  f { print > f }' "$CODEC"
[ -e "$T/codec1.txt" ] || { echo "nessun «Codec:» in $CODEC" >&2; exit 1; }
for f in "$T"/codec*.txt; do
  head -1 "$f"; grep -m1 '^Vendor Id' "$f"; grep -m1 '^Subsystem Id' "$f" || true
  if grep -q '^Vendor Id: 0x8086' "$f"; then echo "  (codec HDMI della grafica: AnathemaHDA lo salta)"; continue; fi
  "$T/t" "$f" | grep -v ' - class'
done
