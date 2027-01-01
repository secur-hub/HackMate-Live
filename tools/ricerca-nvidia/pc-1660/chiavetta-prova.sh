#!/bin/sh
# La chiavetta della prova NVIDIA: la live di HackMate-Live e due partizioni in più. Niente macOS e niente di NVIDIA: il
# pacchetto ce lo copia il proprietario da Windows, nella prima.
#
#   chiavetta-prova.sh ISO DATI PER-LA-PROVA IMMAGINE
#     ISO           la ISO della live di questo ramo (ibrida: si scrive com'è all'inizio dell'immagine)
#     DATI          DATI/alpine con gli attrezzi, DATI/alpine/work/metal/anathema-media, DATI/alpine/work/nvidia (manifesto e collezione)
#     PER-LA-PROVA  file da mettere nella partizione che si vede da Windows (istruzioni; per la fase di Metal anche la cartella «metal»)
#     IMMAGINE      il file .img da creare
#
#   HML-PROVA   FAT32, 2 GiB: cartella NVIDIA per il pacchetto (550 MB), cartella Registri per i risultati
#   HML-NVIDIA  ext4: Alpine con anathema-media e la collezione di prova
# Servono sgdisk, mkfs.ext4, mkfs.vfat e mtools. Non monta nulla.
set -eu
ISO=$1; DATI=$2; FILE=$3; IMG=$4
MIB=1048576; FAT=$((2048 * MIB))
[ -f "$ISO" ] && [ -f "$DATI/alpine/etc/alpine-release" ] || { echo "mancano la ISO o l'Alpine" >&2; exit 2; }
for f in metal/anathema-media nvidia/manifesto.json; do [ -s "$DATI/alpine/work/$f" ] || { echo "manca work/$f" >&2; exit 2; }; done
# niente di NVIDIA nell'immagine, nemmeno per sbaglio: né il pacchetto né i due file
if find "$DATI" "$FILE" \( -iname '*.run' -o -iname 'gsp_*.bin' -o -iname 'ucodes_*.bin' \) | grep .; then echo "file di NVIDIA fra i pezzi: ci si ferma" >&2; exit 3; fi
inizio=$(( ($(stat -c %s "$ISO") + MIB - 1) / MIB * MIB ))
serve=$(du -sb "$DATI" | cut -f1); ext=$(( (serve + serve / 20 + 256 * MIB + MIB - 1) / MIB * MIB ))
rm -f "$IMG" "$IMG.fat"; truncate -s $((inizio + FAT + ext + MIB)) "$IMG"
dd if="$ISO" of="$IMG" bs=4M conv=notrunc status=none
sgdisk -e "$IMG" >/dev/null
n=$(sgdisk -p "$IMG" | awk '/^ +[0-9]+ /{n=$1} END{print n+1}')
# 0700: dati, così Windows le dà una lettera
sgdisk -n "$n:$((inizio / 512)):$(((inizio + FAT) / 512 - 1))" -t "$n:0700" -c "$n:HML-PROVA" \
	-n "$((n + 1)):$(((inizio + FAT) / 512)):$(((inizio + FAT + ext) / 512 - 1))" -t "$((n + 1)):8300" -c "$((n + 1)):HML-NVIDIA" "$IMG" >/dev/null
truncate -s $FAT "$IMG.fat"; mkfs.vfat -F 32 -n HML-PROVA "$IMG.fat" >/dev/null
MTOOLS_SKIP_CHECK=1; export MTOOLS_SKIP_CHECK
mmd -i "$IMG.fat" ::/NVIDIA ::/Registri
[ -z "$(ls -A "$FILE")" ] || mcopy -s -i "$IMG.fat" "$FILE"/* ::/
dd if="$IMG.fat" of="$IMG" bs=4M seek=$inizio oflag=seek_bytes conv=notrunc,sparse status=none; rm -f "$IMG.fat"
mkfs.ext4 -q -F -m 0 -L HML-NVIDIA -d "$DATI" -E "offset=$((inizio + FAT)),nodiscard" "$IMG" "$((ext / 1024))k"
sgdisk -v "$IMG" | tail -1
echo "immagine: $IMG ($(($(stat -c %s "$IMG") / MIB)) MiB)"
