#!/bin/bash
# Prende i pezzi fatti sugli altri rami, sempre dal commit scritto qui, senza cambiarli.   prendi.sh CARTELLA
set -euo pipefail
OFFICE=841a30499c1e88097899c97b2c8a1b87cda8ef90      # prova/office-patch
MINORI=deda9ab7152bd59e552f691e0827c9a4fefb0891      # prova/office-minori
FINESTRE=0f7cbe81c8abd8c474750f2319642b0c275ba601    # prova/wine-finestre
mkdir -p "$1"
for x in $OFFICE:tools/office-patch $MINORI:tools/office-minori $FINESTRE:tools/wine-finestre; do
    for i in 1 2 3; do git fetch -q --depth 1 origin "${x%%:*}" && break; sleep 10; done
    git archive "${x%%:*}" "${x#*:}" | tar x -C "$1" --strip-components=1
done
ls "$1"; ls "$1"/office-{patch,minori}/patches/* | wc -l
