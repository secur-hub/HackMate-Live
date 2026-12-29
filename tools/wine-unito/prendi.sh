#!/bin/bash
# Prende i pezzi fatti sugli altri rami, sempre dal commit scritto qui, senza cambiarli.   prendi.sh CARTELLA
set -euo pipefail
OFFICE=63e8a76f3d841cb6283a5bb3acc33a7bc9195333      # prova/office-patch
MINORI=fd4b66bc5ec85518dd0555ab06bb66e725526bf5      # prova/office-minori
FINESTRE=47e20728357ea44d8d8c1bd753e160e0234fec45    # prova/wine-finestre
DISEGNO=c84423c21ec51ce2a82a1ea39829b03464defa3a     # prova/disegno-wined3d
PROVE=9bdd208afa12f381533a4581f496b50cd5bdeba0       # prova/disegno-prove
mkdir -p "$1"
for x in $OFFICE:tools/office-patch $MINORI:tools/office-minori $FINESTRE:tools/wine-finestre $DISEGNO:tools/disegno-wined3d $PROVE:tools/disegno-prove; do
    for i in 1 2 3; do git fetch -q --depth 1 origin "${x%%:*}" && break; sleep 10; done
    git archive "${x%%:*}" "${x#*:}" | tar x -C "$1" --strip-components=1
done
ls "$1"; ls "$1"/office-{patch,minori}/patches/* | wc -l
