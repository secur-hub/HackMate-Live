#!/bin/sh
# F27b, solo per le prove (spento di base: lo chiama tools/ricerca-desktop/a39/Dockerfile con HML_IWL_ITLWM=1, che
# passa rete=wifi9560 di prova-igpu-macos). Due cose della Wi-Fi 9000 finta del QEMU di Anthem (hw/net/iwl-9000.c) che
# il firmware vero fa diversamente e che contano per itlwm (iwm di OpenBSD), non per Linux:
#  - i comandi: il modello li riconosce solo nel gruppo LONG_GROUP (1), come li manda Linux; itlwm li manda nel gruppo 0
#    con l'intestazione corta, che il firmware vero tratta come lo stesso gruppo (prova 52184278541: NVM non letta);
#  - la calibrazione dell'immagine INIT: il modello mandava i risultati subito, insieme alla risposta; il firmware vero
#    ci mette un po'. itlwm comincia ad aspettarli solo dopo la risposta e, se sono già arrivati, aspetta 2 secondi e
#    si arrende (prova 52193832716). Qui arrivano 30 ms dopo.
# Uso: iwl-9000-itlwm.sh CARTELLA_DI_QEMU (un checkout git di anthem-qemu al commit fissato)
set -eu
p=$(cd "$(dirname "$0")" && pwd)/iwl-9000-itlwm.patch
git -C "$1" apply --check "$p" || { echo "iwl-9000.c non è quello atteso"; exit 1; }
git -C "$1" apply "$p"
[ "$(grep -c 'HackMate' "$1/hw/net/iwl-9000.c")" -ge 4 ] || { echo "correzioni per itlwm non messe"; exit 1; }
echo "iwl-9000: gruppo 0 come LONG_GROUP, calibrazione dopo 30 ms"
