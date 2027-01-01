#!/bin/sh
# La chiavetta per la fase di Metal, da quella già consegnata: stessi attrezzi, stessa collezione e stesso manifesto (il disco di macOS 27
# della prova non si rifà), con la live di adesso e la cartella «metal» nella parte HML-PROVA.
#   chiavetta-metal.sh VECCHIA.img ISO METAL FOGLI NUOVA.img      come root; METAL: la cartella costruita da gtx1660-metal-livello
set -eu
V=$1; ISO=$2; METAL=$3; FOGLI=$4; N=$5; QUI=$(cd "$(dirname "$0")" && pwd)
(cd "$METAL" && sha256sum -c --quiet SHA256) || { echo "la cartella metal non è intera" >&2; exit 2; }
T=$(mktemp -d); L=; trap 'umount "$T/dati" 2>/dev/null || true; [ -z "$L" ] || losetup -d "$L"; rm -rf "$T/foglio"; rmdir "$T/dati" "$T" 2>/dev/null || true' EXIT
mkdir "$T/dati" "$T/foglio"; cp -R "$FOGLI"/. "$T/foglio/"; cp -R "$METAL" "$T/foglio/metal"; cp "$QUI"/comandi-metal/*.command "$T/foglio/"
n=$(sgdisk -p "$V" | awk '$NF == "HML-NVIDIA" {print $1}'); [ -n "$n" ] || { echo "nell'immagine non c'è la parte HML-NVIDIA" >&2; exit 2; }
da=$(sgdisk -i "$n" "$V" | sed -n 's/^First sector: \([0-9]*\).*/\1/p')
L=$(losetup --find --show -r -o $((da * 512)) "$V"); mount -t ext4 -o ro,noload "$L" "$T/dati"
sh "$QUI/chiavetta-prova.sh" "$ISO" "$T/dati" "$T/foglio" "$N"
