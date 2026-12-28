#!/bin/bash
# Controllo dei diritti dei pezzi preparati (metal-pezzi.sh, gl-pezzi.sh, video-pezzi.sh), solo con un Anathema che li
# controlla all'avvio (AnathemaAMFI con b473d35b, #415, nel main d7a1104; non nella 0.1.x): compila il giudice con il
# devid.c di quella versione e dice, per ogni Mach-O, se AnathemaAMFI lo rifiuterebbe. Con le versioni vecchie non fa
# niente. Solo nomi e numeri.
#   controlla.sh CARTELLA_DI_ANATHEMA FILE_O_CARTELLA...
# HML_DIRITTI_SEVERO=1: si ferma (codice 3) se un pezzo sarebbe rifiutato.
# HML_DIRITTI_VOCI=FILE: scrive anche i CDHash dei pezzi (diritti-amfi.py --voci), per metterli nella lista della
# chiavetta (chiavetta-intel.sh, HML_LISTA_VOCI). Si possono passare altre opzioni di diritti-amfi.py prima dei file
# (per esempio --lista trustcache.bin).
set -euo pipefail
QUI=$(cd "$(dirname "$0")" && pwd)
A=$1; shift
K=$A/tools/m27/kext/AnathemaAMFI
OPZ=() S=()
if [ ! -f "$K/devid.c" ]; then
	echo "  diritti: mancano i sorgenti di AnathemaAMFI ($K), controllo NON fatto"
	exit 4
elif grep -q '^int anx_ents_check(' "$K/devid.c"; then      # da installer-v0.1.3: rifiutati anche gli altri diritti riservati
	OPZ=(-DHML_ENTS_CHECK); S=(--riservati)
elif ! grep -q anx_ents_platform_check "$K/devid.c"; then
	echo "  diritti: questa versione di AnathemaAMFI non rifiuta i diritti riservati, nessun controllo"
	exit 0
fi
CC=${CC:-$(command -v cc || command -v clang)}
G=$(mktemp)
trap 'rm -f "$G"' EXIT
"$CC" -O1 "${OPZ[@]}" -I"$K" -o "$G" "$QUI/giudice.c" "$K/devid.c" "$K/trustcache.c"
[ "${HML_DIRITTI_SEVERO:-0}" = 1 ] && S+=(--severo)
[ -n "${HML_DIRITTI_VOCI:-}" ] && S+=(--voci "$HML_DIRITTI_VOCI")
python3 -I "$QUI/../diritti-amfi.py" --giudice "$G" "${S[@]}" "$@" | sed 's/^/  /'
