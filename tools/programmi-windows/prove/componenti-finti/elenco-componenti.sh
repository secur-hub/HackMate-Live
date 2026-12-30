#!/bin/bash
# FINTO, per le prove: stessa interfaccia di componenti/elenco-componenti.sh. Scrive il JSON dei componenti finti installati.
set -u
A=${1:?cartella}; s=""
for f in "$A"/componenti-finti/*; do [ -f "$f" ] || continue; s="$s${s:+,}{\"id\":\"$(basename "$f")\"}"; done
echo "[$s]"
