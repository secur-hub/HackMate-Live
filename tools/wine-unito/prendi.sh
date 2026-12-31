#!/bin/bash
# Prende i pezzi fatti sugli altri rami, sempre dal commit scritto qui, senza cambiarli.   prendi.sh CARTELLA
set -euo pipefail
OFFICE=63e8a76f3d841cb6283a5bb3acc33a7bc9195333      # prova/office-patch
MINORI=fd4b66bc5ec85518dd0555ab06bb66e725526bf5      # prova/office-minori
FINESTRE=47e20728357ea44d8d8c1bd753e160e0234fec45    # prova/wine-finestre
DISEGNO=c84423c21ec51ce2a82a1ea39829b03464defa3a     # prova/disegno-wined3d
PROVE=9bdd208afa12f381533a4581f496b50cd5bdeba0       # prova/disegno-prove
PICCOLI=803f280021b5cbd915afc44215b70c149aac4da8     # prova/office-patch, solo per la 58, la 60 e le loro prove
CURVE=111a3a327b66e9ce58c081442de915fc1cd9db16       # prova/office-installa, solo per la 59 e la sua prova
mkdir -p "$1/d2d1"
for x in $OFFICE:tools/office-patch $MINORI:tools/office-minori $FINESTRE:tools/wine-finestre $DISEGNO:tools/disegno-wined3d $PROVE:tools/disegno-prove $PICCOLI:tools/office-patch:d2d1 $CURVE:tools/office-installa:d2d1; do
    for i in 1 2 3; do git fetch -q --depth 1 origin "${x%%:*}" && break; sleep 10; done
    IFS=: read -r c p d <<< "$x"; git archive "$c" "$p" | tar x -C "$1/${d:-.}" --strip-components=1      # gli ultimi due stanno a parte, in d2d1
done
# il motore ha anche una cartella che nel Wine di Gcenx non c'è, quella con la scheda di MoltenVK: va creata
python3 - "$1/wine-finestre/motore.sh" <<'P'
import sys; p = sys.argv[1]; s = open(p).read(); a = 'cp "$p/$f" "$m/$f.nuovo"'; assert s.count(a) == 1; open(p, "w").write(s.replace(a, 'mkdir -p "$m/${f%/*}"; ' + a))
P
ls "$1"; ls "$1"/office-{patch,minori}/patches/* | wc -l
